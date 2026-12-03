"""Score the seven registered VOL-1 rules using the pre-holdout extract."""

import csv
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from itertools import batched, pairwise
from pathlib import Path
from runpy import run_path
from typing import TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy import stats

from ustalpha.config import REPO_ROOT
from ustalpha.eval.desk_cost import DECISION_K, DeskCost, load
from ustalpha.studies import vol1
from ustalpha.units import spec

type FloatArray = NDArray[np.float64]

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
DEV_START = "2010-07"
DEV_END = "2018-12"
VAL_START = "2019-01"
VAL_END = "2022-11"  # Amendment 1 takes precedence over the extract's original windows.
EXTRACT_END = pd.Timestamp("2023-01-01", tz="UTC")
MIN_HISTORY = 24
THRESHOLD = 0.84
OPTION_DAYS = 5
RV_DAYS = 21
TRADING_DAYS = 252
DV01_USD = DECISION_K * 1000
STRESS_FEE_USD = 2.50
DURATIONS = {"ZN": 6.3, "ZF": 4.1}  # CRV-1 pre-registration and ZN IV data report.
DELIVERY_MONTH = {"H": 3, "M": 6, "U": 9, "Z": 12}
WING_FLAGS = ("call25_stale", "put25_stale", "call25_zero_oi", "put25_zero_oi")
PRICE_COLUMNS = ["open", "high", "low", "close"]
METRICS = ("gross", "desk_net", "stress")


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Registered direction, futures root and horizon in calendar months."""

    key: str
    label: str
    root: str = "ZN"
    horizon_months: int = 1
    position: str = "h1"


PRIMARY = Variant(key="H1", label="ZN 25-delta risk reversal")
SECONDARIES = (
    Variant(key="S1", label="ZF instead of ZN", root="ZF"),
    Variant(key="S2", label="Always in the market", position="always"),
    Variant(key="S3", label="Three overlapping monthly tranches", horizon_months=3),
    Variant(key="S4", label="ISK residualized on ATM IV", position="residual"),
    Variant(key="S5", label="H1 below the expanding ATM IV median", position="low_iv"),
    Variant(key="S6", label="High implied-minus-realized variance", position="variance_premium"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """Joint identity of a dated futures contract in the extract."""

    symbol: str
    instrument_id: int

    def first_notice(self, session: date) -> date:
        """Return the last business day before this contract's delivery month."""
        month = DELIVERY_MONTH[self.symbol[2]]
        year_code = self.symbol[3:]
        cycle = 10 ** len(year_code)
        year = session.year + (int(year_code) - session.year) % cycle
        if year - session.year > cycle // 2:
            year -= cycle
        notice = date(year, month, 1) - timedelta(days=1)
        # February, August and November month-ends fall after their legal holidays.
        # The May month-end can be Memorial Day when May 31 is a Monday.
        while notice.weekday() >= 5 or (notice.month == 5 and notice.weekday() == 0):
            notice -= timedelta(days=1)
        return notice


@dataclass(frozen=True, slots=True, kw_only=True)
class Futures:
    """All OHLC values in points and indexed same-session closing marks."""

    root: str
    end_times: pd.DatetimeIndex = field(repr=False)
    ohlc_px: FloatArray = field(repr=False)
    index_by_day: dict[date, int]
    sessions: tuple[date, ...]
    front: dict[date, Contract]
    second: dict[date, Contract]
    active: dict[date, Contract | None]
    marks: dict[tuple[date, Contract], int] = field(repr=False)

    def mark(self, day: date, contract: Contract, *, exact: bool) -> int | None:
        """Get the last completed close by 15:00, optionally requiring the clock minute."""
        row = self.marks.get((day, contract))
        if row is not None and (not exact or self.end_times[row] == _clock(day)):
            return row
        return None


class FillIssue(TypedDict):
    """A required fill that has no contract assignment or clock mark."""

    date: str
    reason: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PathReturn:
    """Priced same-contract segments in long yield-equivalent bp."""

    gross_long_bp: float = math.nan
    stress_cost_bp: float = math.nan
    roll_days: tuple[date, ...] = ()
    issues: tuple[FillIssue, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Toolkit:
    """Established research skill calculations at monthly frequency."""

    nw_t_mean: Callable[[FloatArray, int], float]
    holm: Callable[[Sequence[float], str], list[float]]
    dsr: Callable[[FloatArray, int, float], dict[str, object]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Stats:
    """Statistics on the chosen trade or monthly P&L series at USD 3k DV01."""

    n: int
    mean_bp: float
    mean_usd: float
    nw_t: float
    nw_lag: int
    hit_rate: float
    sharpe: float


def _clock(day: date) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, time(15), tzinfo=NY)).tz_convert("UTC").as_unit("ns")


def _session_dates(sessions: pd.DataFrame) -> pd.Series:
    days = pd.to_datetime(sessions["session_date"]).dt.date
    if days.empty or days.duplicated().any() or days.isna().any():
        raise ValueError("Expected a unique date for each CME session")
    return days


def _decisions(sessions: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, date]]:
    days = _session_dates(sessions).sort_values()
    months = days.groupby(pd.to_datetime(days).dt.strftime("%Y-%m")).last()
    expected = pd.period_range(DEV_START, "2022-12", freq="M").astype(str)
    if list(months.index) != list(expected):
        raise ValueError("CME sessions do not span the expected VOL-1 months")
    entries = months.loc[DEV_START:VAL_END]
    return (
        pd.DataFrame({"entry_date": entries, "cutoff_at": entries.map(_clock) - MINUTE}),
        {str(month): day for month, day in months.items()},
    )


def _futures(root: str, bars: pd.DataFrame, sessions: tuple[date, ...]) -> Futures:
    times = pd.DatetimeIndex(bars["ts"])
    if (
        len(times) == 0
        or str(times.tz) != "UTC"
        or times.hasnans
        or not times.is_monotonic_increasing
        or times[-1] >= EXTRACT_END
    ):
        raise ValueError(f"Invalid timestamp range for {root} futures")
    if not bars.index.equals(pd.RangeIndex(len(bars))):
        raise ValueError(f"Expected positional row index for {root} futures")
    if bars.duplicated(["ts", "symbol", "instrument_id"]).any():
        raise ValueError(f"Duplicate dated-contract minute bars for {root}")
    ohlc_px = bars[PRICE_COLUMNS].to_numpy(dtype=np.float64, copy=True)
    if not np.isfinite(ohlc_px).all() or (ohlc_px <= 0).any():
        raise ValueError(f"Invalid OHLC prices for {root}")
    identity = ["session_date", "symbol", "instrument_id"]
    roster = bars[[*identity, "is_front"]].drop_duplicates()
    if roster.duplicated(["session_date", "is_front"]).any():
        raise ValueError(f"Multiple contracts assigned to a session role for {root}")
    roles = {
        (cast(date, row.session_date), bool(row.is_front)): Contract(
            symbol=cast(str, row.symbol), instrument_id=cast(int, row.instrument_id)
        )
        for row in roster.itertuples(index=False)
    }
    front = {day: contract for (day, is_front), contract in roles.items() if is_front}
    second = {day: contract for (day, is_front), contract in roles.items() if not is_front}
    local_times = times.tz_convert(NY)
    # Globex evening starts at 18:00. Only same-date, completed daytime bars can mark 15:00.
    latest = bars.loc[local_times.hour < 15, identity].drop_duplicates(identity, keep="last")
    if list(local_times[latest.index].date) != latest["session_date"].tolist():
        raise ValueError(f"Local date mismatch at the mark for {root}")
    marks = {
        (
            cast(date, row.session_date),
            Contract(symbol=cast(str, row.symbol), instrument_id=cast(int, row.instrument_id)),
        ): cast(int, row.Index)
        for row in latest.itertuples()
    }
    return Futures(
        root=root,
        end_times=times + MINUTE,
        ohlc_px=ohlc_px,
        index_by_day={day: i for i, day in enumerate(sessions)},
        sessions=sessions,
        front=front,
        second=second,
        active={
            day: (second.get(day) if contract.first_notice(day) <= day else contract)
            for day, contract in front.items()
        },
        marks=marks,
    )


def _option_inputs(expiries: pd.DataFrame, cm: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    panels = (
        expiries[[
            "trade_date", "available_at", "option_root", "family", "time_to_expiry_days",
            "expiry_at", "series", "underlying", "underlying_id", "rr25_iv_ann", *WING_FLAGS,
        ]],
        cm[["trade_date", "available_at", "target_days", "atm_iv_ann"]],
    )  # fmt: skip
    for name, panel in zip(("expiry", "30-day ATM"), panels, strict=True):
        timestamps = panel["available_at"]
        if (
            panel.empty
            or str(timestamps.dt.tz) != "UTC"
            or timestamps.isna().any()
            or timestamps.max() >= EXTRACT_END
            or panel["trade_date"].isna().any()
        ):
            raise ValueError(f"Unexpected availability for {name} options")
        expected = pd.to_datetime(panel["trade_date"], utc=True) + pd.Timedelta(days=1, hours=17)
        if timestamps.ne(expected).any():
            raise ValueError(f"Invalid next-calendar-day release clock for {name} options")
        releases = panel[["trade_date", "available_at"]].drop_duplicates().sort_values("trade_date")
        if (
            releases["trade_date"].duplicated().any()
            or not releases["available_at"].is_monotonic_increasing
        ):
            raise ValueError(
                f"Expected one chronological release per trade date for {name} options"
            )
    if (
        panels[0]
        .duplicated(["trade_date", "option_root", "series", "expiry_at", "underlying_id"])
        .any()
    ):
        raise ValueError("Duplicate expiry chains")
    if panels[1].duplicated(["trade_date", "target_days"]).any():
        raise ValueError("Duplicate constant-maturity observation")
    return panels[0].astype({"available_at": "datetime64[ns, UTC]"}), panels[1].astype(
        {"available_at": "datetime64[ns, UTC]"}
    )


def _oz_candidates(expiries: pd.DataFrame) -> pd.DataFrame:
    return expiries.loc[
        expiries["option_root"].eq("OZN")
        & expiries["family"].isin(["quarterly", "serial_monthly"])
        & expiries["time_to_expiry_days"].between(14, 60)
    ]


def _nearest_oz(candidates: pd.DataFrame) -> pd.DataFrame:
    return (
        candidates.assign(distance_days=candidates["time_to_expiry_days"].sub(30).abs())
        .sort_values(
            ["trade_date", "distance_days", "expiry_at", "series", "underlying", "underlying_id"]
        )
        .drop_duplicates("trade_date")
    )


def _clean_wings(candidates: pd.DataFrame) -> pd.Series:
    valid_rr = pd.Series(np.isfinite(candidates["rr25_iv_ann"]), index=candidates.index)
    return valid_rr & ~candidates[list(WING_FLAGS)].any(axis="columns")


def _asof(decisions: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
    return pd.merge_asof(
        decisions[["cutoff_at"]],
        daily.sort_values("available_at"),
        left_on="cutoff_at",
        right_on="available_at",
        direction="backward",
        allow_exact_matches=True,
    ).set_axis(decisions.index)


def _option_months(
    decisions: pd.DataFrame, expiries: pd.DataFrame, atm: pd.DataFrame
) -> pd.DataFrame:
    nearest = _nearest_oz(_oz_candidates(expiries))
    good = nearest.loc[_clean_wings(nearest), ["available_at", "trade_date", "rr25_iv_ann"]]
    skew = _asof(
        decisions,
        good.assign(
            isk_iv_ann=-good["rr25_iv_ann"].rolling(OPTION_DAYS).mean(),
            first_isk_date=good["trade_date"].shift(OPTION_DAYS - 1),
        ).drop(columns="rr25_iv_ann"),
    )
    atm_months = _asof(decisions, atm.loc[atm["target_days"].eq(30)])
    return decisions.assign(
        isk_iv_ann=skew["isk_iv_ann"],
        first_isk_date=skew["first_isk_date"],
        last_isk_date=skew["trade_date"],
        isk_available_at=skew["available_at"],
        atm_iv_ann=atm_months["atm_iv_ann"],
        atm_available_at=atm_months["available_at"],
    )


def _realized_pairs(book: Futures) -> pd.DataFrame:
    # Use the currently active dated contract on both sides, even on a roll day.
    return pd.DataFrame.from_records(
        [
            (
                _clock(day),
                book.mark(previous, contract, exact=False) if contract is not None else None,
                book.mark(day, contract, exact=False) if contract is not None else None,
            )
            for previous, day in pairwise(book.sessions)
            for contract in [book.active.get(day)]
        ],
        columns=["available_at", "previous_bar", "current_bar"],
    )


def _realized_variance(pairs: pd.DataFrame, closes_px: FloatArray) -> pd.DataFrame:
    valid = pairs[["previous_bar", "current_bar"]].notna().all(axis="columns")
    open_idx = pairs.loc[valid, "previous_bar"].to_numpy(dtype=np.intp)
    close_idx = pairs.loc[valid, "current_bar"].to_numpy(dtype=np.intp)
    ret = pd.Series(np.nan, index=pairs.index)
    ret.loc[valid] = np.log(closes_px[close_idx] / closes_px[open_idx])
    return pairs[["available_at"]].assign(
        realized_variance_ann=ret.pow(2).rolling(RV_DAYS).mean() * TRADING_DAYS
    )


def _expanding_z(months: pd.Series) -> pd.Series:
    history = months.shift().expanding(min_periods=MIN_HISTORY)
    spread = history.std(ddof=1)
    return (months - history.mean()) / spread.where(spread.gt(0))


def _residual_z(isk: pd.Series, atm: pd.Series) -> pd.Series:
    y, x = isk.to_numpy(dtype=float), atm.to_numpy(dtype=float)
    z = np.full(len(x), np.nan)
    valid = np.isfinite(x) & np.isfinite(y)
    for i in np.flatnonzero(valid):
        a, b = x[:i][valid[:i]], y[:i][valid[:i]]
        if len(a) < MIN_HISTORY:
            continue
        a_mean, b_mean = a.mean(), b.mean()
        dx, dy = a - a_mean, b - b_mean
        if dx @ dx > 0:
            beta = (dx @ dy) / (dx @ dx)
            spread = (dy - beta * dx).std(ddof=1)
            if spread > 0:
                z[i] = (y[i] - b_mean - beta * (x[i] - a_mean)) / spread
    return pd.Series(z, index=isk.index)


def _direction(z: pd.Series) -> pd.Series:
    return pd.Series(
        np.select([z.ge(THRESHOLD), z.le(-THRESHOLD)], [-1.0, 1.0]), index=z.index
    ).where(z.notna())


def _signals(
    decisions: pd.DataFrame, expiries: pd.DataFrame, atm: pd.DataFrame, realized: pd.DataFrame
) -> pd.DataFrame:
    months = _option_months(decisions, expiries, atm)
    z = _expanding_z(months["isk_iv_ann"])
    h1 = _direction(z)
    dev = months.loc[:DEV_END]
    atm_dev = dev["atm_iv_ann"]
    atm_median = atm_dev.shift().expanding(min_periods=MIN_HISTORY).median()
    low_iv = (
        h1.loc[:DEV_END]
        .where(atm_dev.lt(atm_median), 0)
        .where(atm_dev.notna() & atm_median.notna() & z.loc[:DEV_END].notna())
    )
    rvar = _asof(dev, realized)["realized_variance_ann"]
    premium = atm_dev.pow(2) - rvar
    premium_z = _expanding_z(premium)
    residual_z = _residual_z(dev["isk_iv_ann"], atm_dev)
    return months.assign(
        isk_z=z,
        h1=h1,
        always=-np.sign(z.loc[:DEV_END]),
        residual_z=residual_z,
        residual=_direction(residual_z),
        atm_prior_median_iv_ann=atm_median,
        low_iv=low_iv,
        realized_variance_ann=rvar,
        variance_premium_ann=premium,
        variance_premium_z=premium_z,
        variance_premium=premium_z.ge(THRESHOLD).astype(float).where(premium_z.notna()),
    )


def _poison_options(
    panel: pd.DataFrame, cutoff: pd.Timestamp, fields: Sequence[str]
) -> tuple[pd.DataFrame, int]:
    future = panel["available_at"].gt(cutoff)
    changed = panel.copy(deep=False)
    changed.loc[future, list(fields)] = panel.loc[future, list(fields)].fillna(0) * -13.0 + 31.0
    if "rr25_iv_ann" in fields:
        changed.loc[future, list(WING_FLAGS)] = ~panel.loc[future, list(WING_FLAGS)]
    return changed, int(future.sum())


def _check_causality(
    decisions: pd.DataFrame,
    expiries: pd.DataFrame,
    atm: pd.DataFrame,
    books: dict[str, Futures],
    pairs: pd.DataFrame,
    *,
    baseline: pd.DataFrame,
) -> dict[str, object]:
    # The poisoned tails are nested. Restore each newly available prefix in place, leaving
    # every unavailable OHLC value altered for each cutoff without reallocating all bars.
    shocked = {
        root: book.ohlc_px * 3.7 + (17 + np.arange(len(book.end_times)) % 31)[:, None]
        for root, book in books.items()
    }
    counts = dict.fromkeys(books, 0)
    restored = dict.fromkeys(books, 0)
    n_expiries = n_atm = 0
    for i, cutoff in enumerate(decisions["cutoff_at"], start=1):
        ex, n = _poison_options(expiries, cutoff, ["rr25_iv_ann", "time_to_expiry_days"])
        n_expiries += n
        cm, n = _poison_options(atm, cutoff, ["atm_iv_ann"])
        n_atm += n
        for root, book in books.items():
            observed = int(book.end_times.searchsorted(cutoff, side="right"))
            shocked[root][restored[root] : observed] = book.ohlc_px[restored[root] : observed]
            restored[root] = observed
            counts[root] += len(book.end_times) - observed
        actual = _signals(
            decisions.iloc[:i], ex, cm, _realized_variance(pairs, shocked["ZN"][:, 3])
        )
        pd.testing.assert_frame_equal(baseline.iloc[:i], actual, check_exact=True)
    return {
        "passed": True,
        "decision_cutoffs": len(decisions),
        "expiry_row_perturbations": n_expiries,
        "constant_maturity_row_perturbations": n_atm,
        "futures_ohlc_row_perturbations_by_root": counts,
        "futures_ohlc_value_perturbations": len(PRICE_COLUMNS) * sum(counts.values()),
    }


def _marks_to_return(book: Futures, start_bar: int, end_bar: int) -> tuple[float, float]:
    p0, p1 = book.ohlc_px[[start_bar, end_bar], 3]
    root_spec = spec(book.root)
    dv01_usd = p0 * DURATIONS[book.root] * 1e-4 * root_spec.point_usd
    gross_bp = (p1 - p0) * root_spec.point_usd / dv01_usd
    stress_bp = (root_spec.tick_usd + STRESS_FEE_USD) / dv01_usd
    return float(gross_bp), float(stress_bp)


def _path_return(book: Futures, start: date, end: date) -> PathReturn:
    held = book.sessions[book.index_by_day[start] : book.index_by_day[end]]
    assignments = [(day, book.active.get(day)) for day in held]
    changes = [
        (day, contract)
        for i, (day, contract) in enumerate(assignments)
        if i == 0 or contract != assignments[i - 1][1]
    ]
    rolls = tuple(day for day, _ in changes[1:])
    gaps: tuple[FillIssue, ...] = tuple(
        {"date": day.isoformat(), "reason": "active_contract_missing"}
        for day, contract in assignments
        if contract is None
    )
    if gaps:
        return PathReturn(roll_days=rolls, issues=gaps)

    orders: list[tuple[date, Contract, str]] = [
        order
        for i, ((day, selected), last_day) in enumerate(zip(changes, (*rolls, end), strict=True))
        for contract in [cast(Contract, selected)]
        for order in (
            (day, contract, "incoming_roll" if i else "entry"),
            (last_day, contract, "exit" if last_day == end else "outgoing_roll"),
        )
    ]
    marks = [book.mark(day, contract, exact=True) for day, contract, _ in orders]
    missing: tuple[FillIssue, ...] = tuple(
        {"date": day.isoformat(), "reason": f"{role}_15_00_mark_missing"}
        for (day, _, role), mark in zip(orders, marks, strict=True)
        if mark is None
    )
    if missing:
        return PathReturn(roll_days=rolls, issues=missing)

    mark_rows = [cast(int, mark) for mark in marks]
    legs = [_marks_to_return(book, a, b) for a, b in batched(mark_rows, 2, strict=True)]
    return PathReturn(
        gross_long_bp=math.fsum(gross for gross, _ in legs),
        stress_cost_bp=math.fsum(stress for _, stress in legs),
        roll_days=rolls,
    )


def _trade_row(
    book: Futures, entry: date, exit_: date, position: float, desk: DeskCost
) -> dict[str, object]:
    core = {"entry_date": entry, "exit_date": exit_, "position": position}
    if not math.isfinite(position):
        return core | {"status": "signal_unavailable"}
    if position == 0:
        return core | {"status": "flat", "gross_bp": 0.0, "desk_net_bp": 0.0, "stress_bp": 0.0}
    path = _path_return(book, entry, exit_)
    if path.issues:
        return core | {
            "status": "unpriced_trade",
            "roll_days": path.roll_days,
            "issues": path.issues,
        }
    gross_bp = position * path.gross_long_bp
    n_orders = 2 * (1 + len(path.roll_days))
    return core | {
        "status": "priced_trade",
        "orders": n_orders,
        "roll_days": path.roll_days,
        "gross_bp": gross_bp,
        "desk_net_bp": gross_bp - n_orders * desk.order_cost_bp(DECISION_K),
        "stress_bp": gross_bp - path.stress_cost_bp,
    }


def _ledger(
    variant: Variant,
    features: pd.DataFrame,
    book: Futures,
    month_ends: dict[str, date],
    desk: DeskCost,
) -> pd.DataFrame:
    records = [
        _trade_row(
            book,
            entry,
            month_ends[str(pd.Period(str(month), freq="M") + variant.horizon_months)],
            float(position),
            desk,
        )
        for month, entry, position in zip(
            features.index, features["entry_date"], features[variant.position], strict=True
        )
    ]
    return pd.DataFrame.from_records(records, index=features.index).reindex(
        columns=[
            "entry_date",
            "exit_date",
            "position",
            "status",
            "orders",
            "roll_days",
            "issues",
            "gross_bp",
            "desk_net_bp",
            "stress_bp",
        ]
    )


def _nw_lag(n: int) -> int:
    automatic = math.floor(4 * (n / 100) ** (2 / 9))
    return int(max(automatic, 2))


def _stats(values: FloatArray, toolkit: Toolkit) -> Stats:
    n = len(values)
    lag = _nw_lag(n)
    mean = float(values.mean()) if n else math.nan
    sd = float(values.std(ddof=1)) if n > 1 else math.nan
    return Stats(
        n=n,
        mean_bp=mean,
        mean_usd=mean * DV01_USD,
        nw_t=toolkit.nw_t_mean(values, lag),
        nw_lag=lag,
        hit_rate=float((values > 0).mean()) if n else math.nan,
        sharpe=mean / sd if sd > 0 else math.nan,
    )


def _concentration(trades: pd.DataFrame, col: str, toolkit: Toolkit) -> dict[str, object]:
    values = trades[col].to_numpy(dtype=float)
    if not len(values):
        return {}
    loo = [_stats(np.delete(values, i), toolkit) for i in range(len(values))]
    t_series = [s.nw_t for s in loo if math.isfinite(s.nw_t)]
    extremes = {"best": int(values.argmax()), "worst": int(values.argmin())}
    return {
        **{
            name: {
                "entry_date": trades["entry_date"].iloc[i],
                "exit_date": trades["exit_date"].iloc[i],
                "pnl_bp": values[i],
                "mean_without_bp": loo[i].mean_bp,
            }
            for name, i in extremes.items()
        },
        "leave_one_out_nw_t_min": min(t_series, default=math.nan),
        "leave_one_out_nw_t_max": max(t_series, default=math.nan),
    }


def _coverage(ledger: pd.DataFrame) -> dict[str, int]:
    status = ledger["status"].value_counts()
    return {
        "months_scheduled": len(ledger),
        "months_with_signal": len(ledger) - int(status.get("signal_unavailable", 0)),
        "months_with_observed_pnl": int(status.get("flat", 0) + status.get("priced_trade", 0)),
        "flat_months": int(status.get("flat", 0)),
        "trades_signaled": int(status.get("priced_trade", 0) + status.get("unpriced_trade", 0)),
        "trades_priced": int(status.get("priced_trade", 0)),
        "trades_unpriced": int(status.get("unpriced_trade", 0)),
    }


def _summary(ledger: pd.DataFrame, toolkit: Toolkit) -> dict[str, object]:
    trades = ledger.loc[ledger["status"].eq("priced_trade")]
    observed = ledger.loc[ledger["status"].isin(["priced_trade", "flat"])]
    return _coverage(ledger) | {
        "priced_rolls": int(sum(len(days) for days in trades["roll_days"])),
        "per_trade": {
            key: asdict(_stats(trades[f"{key}_bp"].to_numpy(dtype=float), toolkit))
            for key in METRICS
        },
        "per_observed_month": {
            key: asdict(_stats(observed[f"{key}_bp"].to_numpy(dtype=float), toolkit))
            for key in METRICS
        },
        "concentration": {key: _concentration(trades, f"{key}_bp", toolkit) for key in METRICS},
        "by_entry_year": {
            year: _year_summary(rows)
            for year, rows in ledger.groupby(ledger["entry_date"].map(lambda day: day.year))
        },
        "unpriced_trades": ledger.loc[
            ledger["status"].eq("unpriced_trade"), ["entry_date", "exit_date", "position", "issues"]
        ].to_dict(orient="records"),
    }


def _year_summary(rows: pd.DataFrame) -> dict[str, object]:
    trades = rows.loc[rows["status"].eq("priced_trade")]
    means = {key: float(trades[f"{key}_bp"].mean()) for key in METRICS}
    return _coverage(rows) | {
        "mean_bp_per_trade": means,
        "mean_usd_per_trade": {key: val * DV01_USD for key, val in means.items()},
        "mean_bp_per_observed_month": {key: float(rows[f"{key}_bp"].mean()) for key in METRICS},
    }


def _switch_diagnostics(book: Futures) -> dict[str, int]:
    changes = [
        (day, old)
        for (previous_day, old), (day, new) in pairwise(sorted(book.front.items()))
        if old != new and previous_day < day
    ]
    active_switches = [
        (day, old)
        for (a, old), (day, new) in pairwise(sorted(book.active.items()))
        if old is not None and new is not None and old != new and a < day
    ]
    return {
        "volume_switches": len(changes),
        "volume_switches_outgoing_absent_from_both_roles": sum(
            old not in (book.front.get(day), book.second.get(day)) for day, old in changes
        ),
        "active_contract_switches": len(active_switches),
        "active_switches_missing_outgoing_clock_mark": sum(
            book.mark(day, old, exact=True) is None for day, old in active_switches
        ),
    }


def _option_diagnostics(
    expiries: pd.DataFrame, cm: pd.DataFrame, features: pd.DataFrame
) -> dict[str, object]:
    candidates = _oz_candidates(expiries)
    nearest = _nearest_oz(candidates)
    dropped = nearest.loc[~_clean_wings(nearest)]
    alternative_days = candidates.loc[_clean_wings(candidates), "trade_date"]
    atm = cm.loc[cm["target_days"].eq(30)]
    atm_ok = atm["atm_iv_ann"].notna()
    stale = atm["near_atm_iv_stale"].eq(True) | atm["far_atm_iv_stale"].eq(True)
    zero_oi = atm["near_atm_iv_zero_oi"].eq(True) | atm["far_atm_iv_zero_oi"].eq(True)
    window_days = (
        pd.to_datetime(features["entry_date"]) - pd.to_datetime(features["first_isk_date"])
    ).dt.days
    latest_days = (
        pd.to_datetime(features["entry_date"]) - pd.to_datetime(features["last_isk_date"])
    ).dt.days
    return {
        "option_expiry_rows": len(expiries),
        "ozn_expiry_rows_14_to_60_days": len(candidates),
        "days_with_nearest_ozn": len(nearest),
        "days_with_no_finite_nearest_rr25": int((~np.isfinite(nearest["rr25_iv_ann"])).sum()),
        "days_with_either_nearest_wing_stale": int(
            nearest[["call25_stale", "put25_stale"]].any(axis=1).sum()
        ),
        "days_with_either_nearest_wing_zero_oi": int(
            nearest[["call25_zero_oi", "put25_zero_oi"]].any(axis=1).sum()
        ),
        "days_with_excluded_nearest_ozn": len(dropped),
        "excluded_nearest_days_with_clean_alternate": int(
            dropped["trade_date"].isin(alternative_days).sum()
        ),
        "atm_30d_rows": len(atm),
        "atm_30d_missing_iv": int((~atm_ok).sum()),
        "atm_30d_stale_endpoint_with_iv": int((stale & atm_ok).sum()),
        "atm_30d_zero_oi_endpoint_with_iv": int((zero_oi & atm_ok).sum()),
        "atm_30d_cross_underlying": int(atm["cross_underlying"].sum()),
        "atm_30d_decreasing_total_variance": int(atm["total_variance_decreases"].sum()),
        "decisions_missing_five_isk_dates": int(features["isk_iv_ann"].isna().sum()),
        "decisions_missing_atm_30d": int(features["atm_iv_ann"].isna().sum()),
        "entry_minus_oldest_isk_date_days_median": float(window_days.median()),
        "entry_minus_oldest_isk_date_days_max": float(window_days.max()),
        "entry_minus_latest_isk_date_days_median": float(latest_days.median()),
        "entry_minus_latest_isk_date_days_max": float(latest_days.max()),
    }


def _variance_premium_diagnostics(features: pd.DataFrame) -> dict[str, object]:
    dev = features.loc[:DEV_END]
    z = dev["variance_premium_z"].dropna()
    largest_z_date = dev.loc[str(z.idxmax()), "entry_date"] if len(z) else None
    return {
        "development_months_with_variance_premium": int(dev["variance_premium_ann"].count()),
        "development_months_with_positive_variance_premium": int(
            dev["variance_premium_ann"].gt(0).sum()
        ),
        "development_months_with_missing_realized_variance": int(
            dev["realized_variance_ann"].isna().sum()
        ),
        "largest_development_z": float(z.max()),
        "largest_development_z_entry_date": largest_z_date,
    }


def _eom_leg(book: Futures, start: date, end: date) -> float:
    contract = book.front.get(start)
    if contract is not None and contract.first_notice(start) <= end:
        contract = book.second.get(start)
    if contract is None:
        return math.nan
    a = book.mark(start, contract, exact=False)
    b = book.mark(end, contract, exact=False)
    if a is None or b is None:
        return math.nan
    gross_bp, round_trip_bp = _marks_to_return(book, a, b)
    return gross_bp - round_trip_bp


def _eom_net(book: Futures, sessions: pd.DataFrame) -> pd.Series:
    # EOM-1 FINAL uses its amended calendar and last-print mark, including on early closes.
    days = _session_dates(sessions)
    last_bar = sessions["last_bar_ny"]  # Session metadata is already New York wall time.
    regular = days.loc[
        sessions["n_bars"].gt(300) & last_bar.dt.date.eq(days) & last_bar.dt.hour.ge(13)
    ].sort_values()
    by_month = regular.groupby(pd.to_datetime(regular).dt.strftime("%Y-%m")).last()
    dates = regular.tolist()
    number = {day: i for i, day in enumerate(dates)}
    return pd.Series(
        {
            month: _eom_leg(book, dates[number[end] - 3], end)
            for month, end in by_month.items()
            if number[end] >= 3
        },
        name="eom_net_bp",
    )


def _eom_correlation(ledger: pd.DataFrame, eom_net: pd.Series) -> dict[str, object]:
    exit_month = pd.to_datetime(ledger["exit_date"]).dt.strftime("%Y-%m")
    paired = ledger[["desk_net_bp"]].assign(eom_net_bp=exit_month.map(eom_net)).dropna()
    return {
        "paired_months": len(paired),
        "pearson_r": float(paired["desk_net_bp"].corr(paired["eom_net_bp"])),
    }


def _toolkit() -> Toolkit:
    path = REPO_ROOT / ".claude" / "skills" / "quant-alpha-research" / "scripts" / "qar.py"
    metrics = run_path(str(path))
    return Toolkit(
        nw_t_mean=metrics["nw_t_mean"], holm=metrics["adjust_pvalues"], dsr=metrics["dsr"]
    )


def _desk_trades(ledger: pd.DataFrame) -> FloatArray:
    return ledger.loc[ledger["status"].eq("priced_trade"), "desk_net_bp"].to_numpy(dtype=float)


def _kill_criteria(
    dev: pd.DataFrame, val: pd.DataFrame, toolkit: Toolkit
) -> tuple[str, dict[str, object]]:
    a, b = (_stats(_desk_trades(window), toolkit) for window in (dev, val))
    dev_fail = a.mean_bp <= 0 or a.nw_t < 1.5
    val_fail = b.mean_bp <= 0
    dev_priced, val_priced = (
        not frame["status"].eq("unpriced_trade").any() for frame in (dev, val)
    )
    eligible = dev_priced and val_priced and math.isfinite(a.nw_t) and math.isfinite(b.mean_bp)
    verdict = (
        "reject" if dev_fail or val_fail else "eligible_for_holdout" if eligible else "blocked"
    )
    return verdict, {
        "development": {
            "rule": "Reject for mean desk net per trade <= 0 or Newey-West t < 1.5",
            "mean_desk_net_bp": a.mean_bp,
            "nw_t": a.nw_t,
            "priced_subset_status": "triggered"
            if dev_fail
            else "passed"
            if math.isfinite(a.nw_t)
            else "unresolved",
            "all_signaled_trades_priced": dev_priced,
        },
        "validation": {
            "rule": "Reject for mean desk net per trade <= 0",
            "mean_desk_net_bp": b.mean_bp,
            "priced_subset_status": "triggered"
            if val_fail
            else "passed"
            if math.isfinite(b.mean_bp)
            else "unresolved",
            "all_signaled_trades_priced": val_priced,
        },
        "holdout": {
            "rule": (
                "Requires gates 1 and 2. Reject at mean <= 0. "
                "For positive mean, validate at t >= 1 and watch below that threshold."
            ),
            "status": "not_run",
        },
    }


def _secondary_family(
    ledgers: dict[str, pd.DataFrame], toolkit: Toolkit
) -> list[dict[str, object]]:
    t_stats = [_stats(_desk_trades(ledgers[cell.key]), toolkit).nw_t for cell in SECONDARIES]
    p_values = [float(stats.norm.sf(t)) if math.isfinite(t) else math.nan for t in t_stats]
    holm = toolkit.holm([p if math.isfinite(p) else 1.0 for p in p_values], "holm")
    return [
        asdict(cell) | {"one_sided_p": p, "holm_p": adj} | _summary(ledgers[cell.key], toolkit)
        for cell, p, adj in zip(SECONDARIES, p_values, holm, strict=True)
    ]


def _deflated_sharpe(ledgers: dict[str, pd.DataFrame], toolkit: Toolkit) -> dict[str, object]:
    sample = {key: _desk_trades(ledger) for key, ledger in ledgers.items()}
    sharpes = {key: _stats(values, toolkit).sharpe for key, values in sample.items()}
    finite = {key: sharpe for key, sharpe in sharpes.items() if math.isfinite(sharpe)}
    if len(finite) < 2:
        return {"n_trials": len(ledgers), "trial_sharpes": sharpes, "status": "insufficient_trials"}
    winner = max(finite, key=lambda key: finite[key])
    sd = float(np.std(list(finite.values()), ddof=1))
    return {
        "trial_sharpes": sharpes,
        "highest_development_sharpe": winner,
        "H1": toolkit.dsr(sample[PRIMARY.key], len(ledgers), sd),
        "highest_sharpe_trial_dsr": toolkit.dsr(sample[winner], len(ledgers), sd),
    }


def _h1_rows(ledger: pd.DataFrame, features: pd.DataFrame) -> list[dict[str, object]]:
    records = (
        ledger[
            [
                "entry_date",
                "exit_date",
                "position",
                "status",
                "gross_bp",
                "desk_net_bp",
                "stress_bp",
            ]
        ]
        .assign(
            isk_iv_ann=features["isk_iv_ann"],
            isk_z=features["isk_z"],
            first_isk_date=features["first_isk_date"],
            last_isk_date=features["last_isk_date"],
            isk_available_at=features["isk_available_at"],
        )
        .to_dict(orient="records")
    )
    return [{str(key): val for key, val in row.items()} for row in records]


def _json_ready(value: object) -> object:
    if value is pd.NaT or value is pd.NA:
        value = None
    elif isinstance(value, dict):
        return {str(key): _json_ready(val) for key, val in value.items()}
    elif isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    elif isinstance(value, date):
        return value.isoformat()
    elif isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(value) else None
    elif isinstance(value, np.generic):
        return value.item()
    return value


def _write_trials(
    ledgers: dict[str, pd.DataFrame],
    family: list[dict[str, object]],
    toolkit: Toolkit,
    decision: str,
) -> None:
    rows = []
    for cell, holm_p in zip(
        (PRIMARY, *SECONDARIES), (math.nan, *(row["holm_p"] for row in family)), strict=True
    ):
        stat = _stats(_desk_trades(ledgers[cell.key]), toolkit)
        rows.append(
            {
                "date": "2026-12-03",
                "signal": "VOL-1",
                "version": cell.key,
                "params": cell.label,
                "target": cell.root,
                "h": f"{cell.horizon_months}mo",
                "ic": "",
                "ic_t": "",
                "net_bp_per_trade": f"{stat.mean_bp:.10g}",
                "sharpe": f"{stat.sharpe:.10g}",
                "n_obs": stat.n,
                "gate_reached": "H1 development and validation"
                if cell.key == PRIMARY.key
                else "development Holm",
                "decision": decision if cell.key == PRIMARY.key else "secondary",
                "notes": f"Priced trades only. Holm p {holm_p:.10g}"
                if isinstance(holm_p, float) and math.isfinite(holm_p)
                else "Priced trades only",
            }
        )
    with (HERE / "trials.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run the preregistered study and publish derived P&L and audit information only."""
    manifest = vol1.manifest()
    if manifest["study"] != "VOL-1" or manifest["span"] != ["2010-07-01", "2023-01-01"]:
        raise ValueError("Expected the Amendment 1 pre-holdout VOL-1 extract")
    sessions = vol1.sessions()
    decisions, month_ends = _decisions(sessions)
    dates = tuple(sorted(_session_dates(sessions)))
    books = {root: _futures(root, vol1.bars_1m(root), dates) for root in vol1.ROOTS}
    cm = vol1.constant_maturity()
    expiries, atm = _option_inputs(vol1.expiries(), cm)
    pairs = _realized_pairs(books["ZN"])
    features = _signals(
        decisions, expiries, atm, _realized_variance(pairs, books["ZN"].ohlc_px[:, 3])
    )
    causality = _check_causality(decisions, expiries, atm, books, pairs, baseline=features)
    desk = load(vol1.study_dir() / "desk_cost.toml")
    stats_toolkit = _toolkit()
    primary = _ledger(PRIMARY, features, books[PRIMARY.root], month_ends, desk[PRIMARY.root])
    windows = {"development": primary.loc[:DEV_END], "validation": primary.loc[VAL_START:]}
    verdict, gates = _kill_criteria(windows["development"], windows["validation"], stats_toolkit)
    dev_ledgers = {PRIMARY.key: windows["development"]} | {
        cell.key: _ledger(
            cell, features.loc[:DEV_END], books[cell.root], month_ends, desk[cell.root]
        )
        for cell in SECONDARIES
    }
    family = _secondary_family(dev_ledgers, stats_toolkit)
    eom = _eom_net(books["ZN"], sessions)
    result = {
        "signal": "VOL-1",
        "protocol": "v1, Amendment 1",
        "decision_risk_usd_dv01": DV01_USD,
        "verdict": verdict,
        "n_variants_evaluated": len(dev_ledgers),
        "window_entry_months": {
            "development": [DEV_START, DEV_END],
            "validation": [VAL_START, VAL_END],
        },
        "H1": {name: _summary(window, stats_toolkit) for name, window in windows.items()},
        "secondary": family,
        "deflated_sharpe": _deflated_sharpe(dev_ledgers, stats_toolkit),
        "eom_1_correlation": {
            "alignment": "VOL-1 exit calendar month and EOM-1 P&L earned that calendar month",
            **{name: _eom_correlation(window, eom) for name, window in windows.items()},
        },
        "kill_criteria": gates,
        "checks": {
            "causality": causality,
            "extract_rows": manifest["counts"],
            "options": _option_diagnostics(expiries, cm, features),
            "contracts": {root: _switch_diagnostics(book) for root, book in books.items()},
            "variance_premium": _variance_premium_diagnostics(features),
        },
        "H1_months": _h1_rows(primary, features),
    }
    (HERE / "results.json").write_text(
        json.dumps(_json_ready(result), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    _write_trials(dev_ledgers, family, stats_toolkit, verdict)


if __name__ == "__main__":
    main()
