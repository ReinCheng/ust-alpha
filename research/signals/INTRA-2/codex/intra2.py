"""INTRA-2 round 1, confined to development sessions through 2018-12-31.

Market lookups are indexed by the UTC close time of the one-minute bar. Calendar
events use New York wall time. Forecasts and targets are signed yield changes.
"""

import csv
import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Literal, TypedDict, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import rankdata
from sklearn.linear_model import Ridge

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars
from ustalpha.ta.stats import nw_t

type Floats = npt.NDArray[np.float64]
type Ints = npt.NDArray[np.int64]
type Dates = npt.NDArray[np.object_]
type EventType = Literal["bls", "auction", "fomc"]

START = date(2010, 6, 7)
END = date(2018, 12, 31)
YEARS = (2016, 2017, 2018)
HORIZONS = (15, 30)
PENALTIES = (0.001, 0.01, 0.1, 1.0, 10.0)
EVENT_TYPES: tuple[EventType, ...] = ("bls", "auction", "fomc")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}
CROSS = ("ES", "NQ", "CL", "GC", "6E", "6J")
BLS_KINDS = frozenset({"empsit", "cpi", "ppi", "ximpim", "eci"})
REPLICAS = ("ZF", "ZB")
MINUTE = pd.Timedelta(minutes=1)
LAST_EXIT = time(14, 59)
BOOT_DRAWS = 2_000
SEED = 20261207
IMPULSE_OFFSETS = (-30, -15, -5, -1, 0, 1, 2, 5, 10, 17, 25, 32, 40, 45)
FEATURES = (
    "rx_ZN",
    "rx_ZT",
    "rx_ZF",
    "rx_ZB",
    "rx_ZN_abs",
    "agree_TFN",
    "twist_TB",
    "vol_rx_rel",
    "rx_ES",
    "rx_NQ",
    "rx_CL",
    "rx_GC",
    "rx_6E",
    "rx_6J",
    "pre30_ZN",
    "presett_ZN",
    "pre30_ES",
    "rv60_rel",
    "on_range_bp",
    "is_bls",
    "is_auction",
    "is_fomc",
    "is_nfp",
    "is_cpi",
    "auc_tenor_y",
    "auc_reopen",
    "fomc_sep",
    "fomc_pc",
    "n_prior_events",
    "rx_ZN_x_bls",
    "rx_ZN_x_auction",
    "rx_ZN_x_fomc",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One calendar row at a UTC event minute, with fields known by the decision."""

    e: pd.Timestamp
    type: EventType
    kind: str
    auc_tenor_y: float = 0.0
    auc_reopen: bool = False
    fomc_sep: bool = False
    fomc_pc: bool = False

    @property
    def event_id(self) -> str:
        """Return the audit key at New York minute resolution."""
        return f"{self.e.tz_convert(tabars.NY):%Y%m%d-%H%M}-{self.type}"


def _calendar_rows(path: Path, date_col: str) -> list[tuple[date, dict[str, str]]]:
    with path.open(newline="") as file:
        return [
            (day, row)
            for row in csv.DictReader(file)
            if START <= (day := date.fromisoformat(row[date_col])) <= END
        ]


def _at_ny(day: date, clock: time) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(day, clock, tzinfo=tabars.NY)).tz_convert("UTC")


def _tenor_years(term: str) -> float:
    units = {unit: int(count) for count, unit in (part.split("-") for part in term.split())}
    return units.get("Year", 0) + units.get("Month", 0) / 12


def load_events(data_dir: Path) -> pd.DataFrame:
    """Read the three registered calendars using only eligible development dates."""
    calendars = data_dir / "calendars"
    bls = [
        Event(e=_at_ny(day, time(8, 30)), type="bls", kind=row["event"])
        for day, row in _calendar_rows(calendars / "us_bls_0830.csv", "date")
        if row["event"] in BLS_KINDS and row["time_et"] == "08:30"
    ]
    auctions = [
        Event(
            e=_at_ny(day, time(13)),
            type="auction",
            kind=row["security_term"],
            auc_tenor_y=_tenor_years(row["security_term"]),
            auc_reopen=row["reopening"] == "Yes",
        )
        for day, row in _calendar_rows(calendars / "coupon_auctions_to_2018.csv", "auction_date")
        if row["security_type"] in {"Note", "Bond"}
        and row["closing_time_comp"] == "01:00 PM"
        and row["inflation_index_security"] == row["floating_rate"] == "No"
    ]
    fomc = [
        Event(
            e=_at_ny(day, time.fromisoformat(row["statement_et"])),
            type="fomc",
            kind="fomc",
            fomc_sep=row["sep"] == "1",
            fomc_pc=bool(row["press_conference_et"]),
        )
        for day, row in _calendar_rows(calendars / "fomc_events.csv", "date")
        if row["scheduled"] == "1"
    ]
    return event_frame([*bls, *auctions, *fomc])


def event_frame(events: Sequence[Event]) -> pd.DataFrame:
    """Sort known events by UTC minute, preserving calendar order for clock ties."""
    ordered = sorted(events, key=lambda event: event.e)
    frame = pd.DataFrame([asdict(event) for event in ordered])
    e_ny = frame["e"].dt.tz_convert(tabars.NY)
    return frame.assign(
        event_id=[event.event_id for event in ordered],
        e_ny=e_ny,
        day=e_ny.dt.date,
        year=e_ny.dt.year,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One root's minute bars, indexed by UTC close, with its session front schedule."""

    bars: pd.DataFrame
    front: Mapping[date, int]
    roll_days: frozenset[date] = frozenset()

    def at(
        self,
        closes: pd.DatetimeIndex,
        days: Dates,
        *,
        field: str = "close",
        carry: bool = False,
    ) -> Floats:
        """Read a field at each UTC close, optionally carrying forward within the session."""
        available = pd.DatetimeIndex(self.bars.index).asi8
        query = closes.as_unit("ns").asi8
        pos = np.searchsorted(available, query, side="right") - 1
        safe = np.maximum(pos, 0)
        valid = (pos >= 0) & (self.bars["session_date"].to_numpy()[safe] == days)
        if not carry:
            valid &= available[safe] == query
        return np.where(valid, self.bars[field].to_numpy(dtype=float)[safe], np.nan)


def load_market(data_dir: Path, rolls: pd.DataFrame, root: str) -> Market:
    """Load one root's development front with the TA minute-bar clock."""
    rows = rolls.loc[rolls["root"].eq(root)].sort_values("session_date")
    days = rows["session_date"].dt.date
    front = dict(zip(days, rows["front_id"].astype(int), strict=True))
    if len(front) != len(rows) or not front:
        msg = f"{root}: empty or duplicate sessions in front schedule"
        raise ValueError(msg)
    bars = pd.read_parquet(
        data_dir / "bars_1m" / f"root={root}" / "part.parquet",
        columns=list(tabars.RAW_COLS),
        filters=[("session_date", ">=", START), ("session_date", "<=", END)],
    )
    raw = bars.assign(session_date=pd.to_datetime(bars["session_date"]).dt.date)
    minutes = tabars.minute_bars(tabars.front_only(raw, front))
    prices = minutes[["open", "high", "low", "close"]].to_numpy(dtype=float)
    if not (np.isfinite(prices).all() and (prices > 0).all()):
        msg = f"{root}: nonfinite or nonpositive OHLC in front bars"
        raise ValueError(msg)
    prior = rows["front_id"].shift(1)
    rolled = rows["rolled"] | (prior.notna() & rows["front_id"].ne(prior))
    return Market(bars=minutes, front=front, roll_days=frozenset(days.loc[rolled]))


def _closes(calendar: pd.DataFrame, start_offset: int) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(calendar["e"]) + (start_offset + 1) * MINUTE


def _returns(root: str, start: Floats, end: Floats) -> Floats:
    if root in DURATION:
        # The registered price-return scale converts to a yield *increase* with the inverse sign.
        return (1.0 - end / start) * (1e4 / DURATION[root])
    return np.log(end / start) * 1e4


def _reaction(
    calendar: pd.DataFrame, market: Market, root: str, *, carry: bool = False
) -> pd.DataFrame:
    days = calendar["day"].to_numpy()
    carry_reaction = carry and root != "ZN"
    prior = market.at(_closes(calendar, -1), days, carry=carry_reaction)
    decision = market.at(_closes(calendar, 1), days, carry=carry_reaction)
    block = pd.DataFrame({f"rx_{root}": _returns(root, prior, decision)}, index=calendar.index)
    if root in {"ZN", "ES"}:
        pre = market.at(_closes(calendar, -30), days, carry=carry)
        block[f"pre30_{root}"] = _returns(root, pre, prior)
    return block


def _settlement_return(calendar: pd.DataFrame, market: Market) -> Floats:
    days = calendar["day"].to_numpy()
    sessions = sorted(market.front)
    previous = dict(zip(sessions[1:], sessions[:-1], strict=True))
    # The sentinel uses an in-window date. The result is masked without a same-contract predecessor.
    prev_days = [previous.get(day, START) for day in days]
    same = np.array(
        [
            day in previous and market.front[day] == market.front[prior]
            for day, prior in zip(days, prev_days, strict=True)
        ]
    )
    marks = pd.DatetimeIndex([_at_ny(day, time(15)) for day in prev_days])
    start = market.at(marks, np.asarray(prev_days, dtype=object))
    end = market.at(_closes(calendar, -1), days)
    return np.where(same, _returns("ZN", start, end), np.nan)


def _event_volume(calendar: pd.DataFrame, market: Market) -> pd.Series:
    days = calendar["day"].to_numpy()
    decision = _closes(calendar, 1)
    minute_volumes = np.column_stack(
        [market.at(close, days, field="volume") for close in (decision - MINUTE, decision)]
    )
    # Distinguish no prints in the reaction window from no session observed by the decision.
    has_session = np.isfinite(market.at(decision, days, carry=True))
    volume = np.where(has_session, np.nansum(minute_volumes, axis=1), np.nan)
    unique = calendar.assign(volume=volume).drop_duplicates("event_id")
    med = unique.groupby("type")["volume"].transform(
        lambda values: values.shift(1).rolling(20, min_periods=1).median()
    )
    rel = (unique["volume"] / med.where(med.gt(0))).set_axis(unique["event_id"])
    return calendar["event_id"].map(rel)


def _relative_volatility(calendar: pd.DataFrame, market: Market) -> tuple[pd.Series, pd.Series]:
    sessions = sorted(market.front)
    session_days = np.asarray(sessions, dtype=object)
    event_minutes = calendar["e_ny"].dt.hour * 60 + calendar["e_ny"].dt.minute
    baseline = []
    for hhmm in sorted(set(event_minutes)):
        end = pd.DatetimeIndex([_at_ny(day, time(hhmm // 60, hhmm % 60)) for day in sessions])
        grid_ns = end.as_unit("ns").asi8[:, None] + np.arange(-60, 1) * MINUTE.value
        grid = pd.DatetimeIndex(grid_ns.ravel(), tz="UTC")
        dense = market.at(grid, np.repeat(session_days, 61), carry=True).reshape(-1, 61)
        changes_bp = _returns("ZN", dense[:, :-1], dense[:, 1:])
        vol_bp = np.sqrt(np.nansum(np.square(changes_bp), axis=1))
        observed = np.isfinite(changes_bp).any(axis=1)
        rv = pd.Series(np.where(observed, vol_bp, np.nan), index=end)
        # Keep the exact-endpoint view for the pre-carry missingness diagnostic.
        exact = np.isfinite(market.at(end - 60 * MINUTE, session_days)) & np.isfinite(
            market.at(end, session_days)
        )
        vols = pd.DataFrame({"raw": rv.where(exact), "carried": rv})
        med = vols.shift(1).rolling(20, min_periods=1).median()
        baseline.append(vols / med.where(med.gt(0)))
    by_time = pd.concat(baseline)
    return calendar["e"].map(by_time["raw"]), calendar["e"].map(by_time["carried"])


def _overnight_range(calendar: pd.DataFrame, market: Market) -> pd.Series:
    bars = market.bars
    local = pd.DatetimeIndex(bars.index).tz_convert(tabars.NY)
    clock = local.hour * 60 + local.minute
    dates = pd.DatetimeIndex(local.date)
    sessions = pd.DatetimeIndex(bars["session_date"])
    previous_evening = (clock > 18 * 60) & (dates + pd.Timedelta(days=1) == sessions)
    through_0820 = (dates == sessions) & (clock <= 8 * 60 + 20)
    overnight = bars.loc[previous_evening | through_0820, ["session_date", "high", "low"]]
    extrema = overnight.groupby("session_date").agg(high=("high", "max"), low=("low", "min"))
    bounds_bp = (extrema["high"] / extrema["low"] - 1.0) * (1e4 / DURATION["ZN"])
    return calendar["day"].map(bounds_bp)


def feature_block(
    calendar: pd.DataFrame, market: Market, root: str
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build a root's raw and as-of-filled input blocks using bars known at decision close."""
    raw = _reaction(calendar, market, root)
    filled = _reaction(calendar, market, root, carry=True)
    if root != "ZN":
        return raw, filled
    raw_rv, filled_rv = _relative_volatility(calendar, market)
    state = {
        "presett_ZN": _settlement_return(calendar, market),
        "vol_rx_rel": _event_volume(calendar, market),
        "on_range_bp": _overnight_range(calendar, market),
    }
    return raw.assign(**state, rv60_rel=raw_rv), filled.assign(**state, rv60_rel=filled_rv)


def assemble_features(calendar: pd.DataFrame, blocks: Sequence[pd.DataFrame]) -> pd.DataFrame:
    """Assemble the canonical pre-standardization inputs in registration order."""
    inputs = pd.concat(blocks, axis=1)
    signs = np.sign(inputs[["rx_ZT", "rx_ZF", "rx_ZN"]].to_numpy(dtype=float))
    same_sign = (signs == 1).all(axis=1) | (signs == -1).all(axis=1)
    agree = np.where(np.isfinite(signs).all(axis=1), same_sign, np.nan)
    kinds = calendar["kind"]
    unique = calendar.drop_duplicates("event_id")
    preceding = unique.groupby("day")["e"].rank(method="min").set_axis(unique["event_id"]) - 1
    dummies = {f"is_{kind}": calendar["type"].eq(kind).astype(float) for kind in EVENT_TYPES}
    interactions = {
        f"rx_ZN_x_{kind}": inputs["rx_ZN"] * dummies[f"is_{kind}"] for kind in EVENT_TYPES
    }
    inputs = inputs.assign(
        rx_ZN_abs=inputs["rx_ZN"].abs(),
        agree_TFN=agree,
        twist_TB=inputs["rx_ZT"] - inputs["rx_ZB"],
        is_nfp=(calendar["type"].eq("bls") & kinds.eq("empsit")).astype(float),
        is_cpi=(calendar["type"].eq("bls") & kinds.eq("cpi")).astype(float),
        auc_tenor_y=calendar["auc_tenor_y"],
        auc_reopen=calendar["auc_reopen"].astype(float),
        fomc_sep=calendar["fomc_sep"].astype(float),
        fomc_pc=calendar["fomc_pc"].astype(float),
        n_prior_events=calendar["event_id"].map(preceding),
        **dummies,
        **interactions,
    )
    return inputs.loc[:, list(FEATURES)].astype(float)


def outcomes(calendar: pd.DataFrame, market: Market, root: str) -> pd.DataFrame:
    """Measure exact-minute yield labels and separate one-minute execution sensitivity."""
    days = calendar["day"].to_numpy()
    fill = market.at(_closes(calendar, 2), days)
    delay_fill = market.at(_closes(calendar, 3), days)
    reaction = np.column_stack([market.at(_closes(calendar, k), days) for k in (-1, 0, 1)])
    labels = pd.DataFrame(
        {"has_reaction": np.isfinite(reaction).all(axis=1), "has_fill": np.isfinite(fill)},
        index=calendar.index,
    )
    for h in HORIZONS:
        labels[f"y_{h}"] = _returns(root, fill, market.at(_closes(calendar, 2 + h), days))
        after_cutoff = (_closes(calendar, 3 + h) - MINUTE).tz_convert(tabars.NY).time > LAST_EXIT
        delayed = _returns(root, delay_fill, market.at(_closes(calendar, 3 + h), days))
        labels[f"late_y_{h}"] = np.where(after_cutoff, np.nan, delayed)
    return labels


def select_events(calendar: pd.DataFrame, market: Market, labels: pd.DataFrame) -> pd.DataFrame:
    """Audit candidates on the common sample of exact 15- and 30-minute labels."""
    last = market.bars.loc[market.bars["on_day"]].groupby("session_date")["tod_ny"].max()
    e_ny = pd.DatetimeIndex(calendar["e_ny"])
    fills = e_ny + 2 * MINUTE
    exits = fills + max(HORIZONS) * MINUTE
    end_of_hold: pd.Timestamp | None = None
    reasons: list[str] = []
    for day, fill, exit_, has_rx, has_fill, exit15, exit30 in zip(
        calendar["day"],
        fills,
        exits,
        labels["has_reaction"],
        labels["has_fill"],
        labels["y_15"],
        labels["y_30"],
        strict=True,
    ):
        if day not in market.front or day not in last.index:
            reason = "no_session"
        elif day in market.roll_days:
            reason = "roll_day"
        elif last[day] < 15 * 60:
            reason = "half_day"
        elif exit_.time() > LAST_EXIT:
            reason = "late_exit"
        elif not has_rx:
            reason = "missing_reaction"
        elif not has_fill:
            reason = "missing_fill"
        elif not (math.isfinite(exit15) and math.isfinite(exit30)):
            reason = "missing_exit"
        elif end_of_hold is not None and fill < end_of_hold:
            reason = "overlap"
        else:
            reason = ""
            end_of_hold = exit_
        reasons.append(reason)
    return calendar[["event_id", "type", "kind", "e_ny"]].assign(
        kept=[reason == "" for reason in reasons], drop_reason=reasons
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Standardizer:
    """Winsorization and z-score parameters estimated on one annual training set."""

    low: pd.Series
    high: pd.Series
    mean: pd.Series
    sd: pd.Series

    @classmethod
    def fit(cls, features: pd.DataFrame) -> Standardizer:
        """Estimate 1/99 percentile bounds and population moments on training rows."""
        low = features.quantile(0.01)
        high = features.quantile(0.99)
        clipped = features.clip(low, high, axis=1)
        return cls(low=low, high=high, mean=clipped.mean(), sd=clipped.std(ddof=0))

    def transform(self, features: pd.DataFrame) -> pd.DataFrame:
        """Clip and rescale using saved parameters, then replace unavailable scores with zero."""
        clipped = features.clip(self.low, self.high, axis=1)
        return ((clipped - self.mean) / self.sd.where(self.sd.gt(0), 1.0)).fillna(0.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fit:
    """One annual ridge fit, with its latest training label availability in UTC."""

    predicted_year: int
    n_train: int
    first_train_event_utc: str
    last_train_event_utc: str
    last_train_label_close_utc: str
    alpha: float
    type_target_sd_bp: dict[str, float]
    intercept_scaled: float
    coefficients_scaled: dict[str, float]
    primary_threshold_bp: float
    standardized_test_sha256: str


@dataclass(frozen=True, slots=True, kw_only=True)
class WalkForward:
    """Chronological held-out forecasts with their threshold, label and event metadata."""

    rows: pd.DataFrame
    fits: tuple[Fit, ...]


def _standardized_digest(x: pd.DataFrame, event_ids: pd.Series) -> str:
    rounded = (x.round(12) + 0.0).assign(event_id=event_ids)
    ordered = rounded.loc[:, ["event_id", *x.columns]]
    body = ordered.to_csv(index=False, float_format="%.12f", lineterminator="\n")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def walk_forward(
    frame: pd.DataFrame,
    h: int,
    c: float,
    inputs: Sequence[str] = FEATURES,
    years: Sequence[int] = YEARS,
) -> WalkForward:
    """Fit on events and labels available before January 1 of each forecast year."""
    y_col = f"y_{h}"
    fields = ["event_id", "day", "year", "type"]
    label_close = _closes(frame, 2 + h)
    rows = []
    fits = []
    for year in years:
        cutoff = _at_ny(date(year, 1, 1), time())
        train = frame.loc[frame["year"].lt(year) & (label_close < cutoff)]
        test = frame.loc[frame["year"].eq(year)]
        if train.empty or test.empty:
            msg = f"{year}: no training or test events"
            raise ValueError(msg)
        standardizer = Standardizer.fit(train[list(inputs)])
        train_x = standardizer.transform(train[list(inputs)])
        test_x = standardizer.transform(test[list(inputs)])
        type_sd = train.groupby("type")[y_col].std(ddof=0)
        train_scale = train["type"].map(type_sd).to_numpy(dtype=float)
        test_scale = test["type"].map(type_sd).to_numpy(dtype=float)
        scales = np.concatenate([train_scale, test_scale])
        if not (np.isfinite(scales).all() and (scales > 0).all()):
            msg = f"{year}: training target sd unavailable or zero for an event type"
            raise ValueError(msg)
        alpha = c * len(train)
        model = Ridge(alpha=alpha, fit_intercept=True).fit(
            train_x.to_numpy(dtype=float), train[y_col].to_numpy(dtype=float) / train_scale
        )
        fitted_bp = model.predict(train_x.to_numpy(dtype=float)) * train_scale
        forecast_bp = model.predict(test_x.to_numpy(dtype=float)) * test_scale
        primary_threshold = float(np.median(np.abs(fitted_bp)))
        rows.append(
            test[fields].assign(
                forecast_bp=forecast_bp,
                target_bp=test[y_col],
                delayed_target_bp=test[f"late_y_{h}"],
                primary_threshold_bp=primary_threshold,
            )
        )
        fits.append(
            Fit(
                predicted_year=year,
                n_train=len(train),
                first_train_event_utc=train["e"].min().isoformat(),
                last_train_event_utc=train["e"].max().isoformat(),
                last_train_label_close_utc=_closes(train, 2 + h).max().isoformat(),
                alpha=alpha,
                type_target_sd_bp={str(k): float(v) for k, v in type_sd.items()},
                intercept_scaled=float(model.intercept_),
                coefficients_scaled=dict(zip(inputs, map(float, model.coef_), strict=True)),
                primary_threshold_bp=primary_threshold,
                standardized_test_sha256=_standardized_digest(test_x, test["event_id"]),
            )
        )
    return WalkForward(rows=pd.concat(rows), fits=tuple(fits))


def week_resamples(days: Sequence[date]) -> Ints:
    """Draw complete nonempty New York Monday-to-Sunday weeks with replacement."""
    weeks = np.asarray([(day.toordinal() - 1) // 7 for day in days])
    blocks = [np.flatnonzero(weeks == week) for week in np.unique(weeks)]
    rng = np.random.default_rng(SEED)
    groups = rng.integers(0, len(blocks), size=(BOOT_DRAWS, len(blocks)))
    draws = [np.concatenate([blocks[i] for i in group]) for group in groups]
    padded = np.full((BOOT_DRAWS, max(map(len, draws))), -1, dtype=np.int64)
    for i, draw in enumerate(draws):
        padded[i, : len(draw)] = draw
    return padded


def _rank_correlations(x: Floats, y: Floats) -> Floats:
    rx = np.asarray(rankdata(x, axis=1, nan_policy="omit"), dtype=float)
    ry = np.asarray(rankdata(y, axis=1, nan_policy="omit"), dtype=float)
    a = np.nan_to_num(rx - np.nanmean(rx, axis=1, keepdims=True))
    b = np.nan_to_num(ry - np.nanmean(ry, axis=1, keepdims=True))
    scale = np.sqrt(np.square(a).sum(axis=1) * np.square(b).sum(axis=1))
    result = np.divide((a * b).sum(axis=1), scale, out=np.full(len(a), np.nan), where=scale > 0)
    return np.asarray(result, dtype=float)


def _point_ic(rows: pd.DataFrame) -> float:
    if len(rows) < 2:
        return math.nan
    x = rows["forecast_bp"].to_numpy(dtype=float)[None, :]
    y = rows["target_bp"].to_numpy(dtype=float)[None, :]
    return float(_rank_correlations(x, y)[0])


@dataclass(frozen=True, slots=True, kw_only=True)
class Ic:
    """Held-out Spearman IC with a calendar-week bootstrap standard error."""

    n: int
    ic: float
    bootstrap_se: float
    bootstrap_t: float


def _boot_ic(rows: pd.DataFrame, draws: Ints) -> Ic:
    x = np.where(draws >= 0, rows["forecast_bp"].to_numpy(dtype=float)[draws], np.nan)
    y = np.where(draws >= 0, rows["target_bp"].to_numpy(dtype=float)[draws], np.nan)
    boots = _rank_correlations(x, y)
    finite = boots[np.isfinite(boots)]
    se = float(finite.std(ddof=1)) if len(finite) >= 2 else math.nan
    ic = _point_ic(rows)
    return Ic(n=len(rows), ic=ic, bootstrap_se=se, bootstrap_t=ic / se if se > 0 else math.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class IcScores:
    """IC estimates for the tuning window and each held-out year."""

    pooled: Ic
    by_year: dict[int, Ic]


def _score_ic(rows: pd.DataFrame, weeks: Mapping[str, Ints]) -> IcScores:
    return IcScores(
        pooled=_boot_ic(rows, weeks["pooled"]),
        by_year={
            cast(int, year): _boot_ic(part, weeks[str(year)]) for year, part in rows.groupby("year")
        },
    )


def pnl(
    rows: pd.DataFrame,
    round_trip_bp: float,
    *,
    secondary: bool = False,
    cost_multiple: float = 1.0,
    target: str = "target_bp",
) -> pd.DataFrame:
    """Apply the registered rule, expressing the full event ledger in round-trip multiples.

    A positive yield forecast opens a short futures position. A long earns minus the yield move.
    """
    forecast = rows["forecast_bp"].to_numpy(dtype=float)
    threshold = 3 * round_trip_bp if secondary else rows["primary_threshold_bp"].to_numpy(float)
    side_yield = np.where(np.abs(forecast) >= threshold, np.sign(forecast), 0.0)
    traded = side_yield != 0
    gross = side_yield * rows[target].to_numpy(dtype=float) / round_trip_bp
    return rows.assign(
        side_yield=side_yield, traded=traded, gross_rt=gross, net_rt=gross - cost_multiple * traded
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Money:
    """Aggregated P&L in decision-cost round trips, retaining flat eligible days."""

    n_events: int
    n_days: int
    trades: int
    trades_per_year: float
    gross_per_trade_rt: float
    gross_trade_nw_t: float
    net_per_trade_rt: float
    net_per_event_rt: float
    hit_rate_net: float
    gross_per_event_day_rt: float
    gross_event_day_nw_t: float
    net_per_event_day_rt: float
    net_event_day_nw_t: float


def _daily(ledger: pd.DataFrame) -> pd.DataFrame:
    return ledger.groupby("day", sort=True)[["gross_rt", "net_rt"]].sum()


def _money(ledger: pd.DataFrame) -> Money:
    trades = ledger.loc[ledger["traded"]]
    daily = _daily(ledger)
    years = ledger["year"].nunique()
    return Money(
        n_events=len(ledger),
        n_days=len(daily),
        trades=len(trades),
        trades_per_year=len(trades) / years if years else math.nan,
        gross_per_trade_rt=float(trades["gross_rt"].mean()),
        gross_trade_nw_t=nw_t(trades["gross_rt"].to_numpy(dtype=float)),
        net_per_trade_rt=float(trades["net_rt"].mean()),
        net_per_event_rt=float(ledger["net_rt"].mean()),
        hit_rate_net=float(trades["net_rt"].gt(0).mean()),
        gross_per_event_day_rt=float(daily["gross_rt"].mean()),
        gross_event_day_nw_t=nw_t(daily["gross_rt"].to_numpy(dtype=float)),
        net_per_event_day_rt=float(daily["net_rt"].mean()),
        net_event_day_nw_t=nw_t(daily["net_rt"].to_numpy(dtype=float)),
    )


class Quintile(TypedDict):
    """Mean signed forecast and realization in yield bp within a forecast quintile."""

    quintile: int
    n: int
    forecast_bp: float
    target_bp: float


def _quintiles(rows: pd.DataFrame) -> list[Quintile]:
    ordered = rows.sort_values("forecast_bp", kind="stable")
    numbered = ordered.assign(quintile=np.arange(len(ordered)) * 5 // len(ordered) + 1)
    return [
        {
            "quintile": cast(int, group),
            "n": len(part),
            "forecast_bp": float(part["forecast_bp"].mean()),
            "target_bp": float(part["target_bp"].mean()),
        }
        for group, part in numbered.groupby("quintile")
    ]


class Concentration(TypedDict):
    """Leave-out checks for P&L concentration on the original eligible sample."""

    best_day: str
    best_day_net_rt: float
    worst_day: str
    worst_day_net_rt: float
    best_event: str
    best_event_net_rt: float
    best_day_share_of_positive_total: float
    best_event_share_of_positive_total: float
    ex_best_5_days_net_per_event_day_rt: float
    ex_best_5_days_nw_t: float
    ex_best_1pct_trades: Money
    without_year: dict[int, Money]


def _concentration(ledger: pd.DataFrame) -> Concentration:
    daily = _daily(ledger)["net_rt"]
    event_net = ledger["net_rt"]
    best = ledger.iloc[int(event_net.to_numpy(dtype=float).argmax())]
    total = float(daily.sum())
    without_days = daily.drop(daily.nlargest(5).index)
    traded = ledger.loc[ledger["traded"], "net_rt"]
    top = traded.nlargest(math.ceil(len(traded) / 100)).index
    neutral = ~ledger.index.isin(top)
    without_top = ledger.assign(
        traded=ledger["traded"] & neutral,
        gross_rt=ledger["gross_rt"].where(neutral, 0.0),
        net_rt=ledger["net_rt"].where(neutral, 0.0),
    )
    return {
        "best_day": str(daily.idxmax()),
        "best_day_net_rt": float(daily.max()),
        "worst_day": str(daily.idxmin()),
        "worst_day_net_rt": float(daily.min()),
        "best_event": str(best["event_id"]),
        "best_event_net_rt": float(best["net_rt"]),
        "best_day_share_of_positive_total": float(daily.max() / total) if total > 0 else math.nan,
        "best_event_share_of_positive_total": float(best["net_rt"] / total)
        if total > 0
        else math.nan,
        "ex_best_5_days_net_per_event_day_rt": float(without_days.mean()),
        "ex_best_5_days_nw_t": nw_t(without_days.to_numpy(dtype=float)),
        "ex_best_1pct_trades": _money(without_top),
        "without_year": {
            int(year): _money(ledger.loc[ledger["year"].ne(year)])
            for year in sorted(set(ledger["year"]))
        },
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class IcMoney:
    """IC and primary-rule money statistics for one slice of the tuning events."""

    ic: float
    money: Money


@dataclass(frozen=True, slots=True, kw_only=True)
class Trial:
    """One registered ZN grid trial, including its gross edge."""

    horizon: int
    model: str
    c: float
    score: IcScores
    primary: Money


@dataclass(frozen=True, slots=True, kw_only=True)
class HorizonResult:
    """Tuning statistics for the chosen ZN penalty and its frozen replications."""

    chosen_c: float
    full_ic: IcScores
    m0_ic: IcScores
    full_minus_m0_ic: float
    primary: Money
    m0_primary: Money
    stress: Money
    secondary: Money
    by_type: dict[str, IcMoney]
    by_year: dict[int, IcMoney]
    quintiles: list[Quintile]
    concentration: Concentration
    execution_matched_primary: Money
    execution_one_minute_later: Money
    full_fits: tuple[Fit, ...]
    m0_fits: tuple[Fit, ...]


def _summarize_horizon(
    c: float,
    full: WalkForward,
    m0: WalkForward,
    full_ic: IcScores,
    m0_ic: IcScores,
    *,
    round_trip_bp: float,
) -> HorizonResult:
    rows = full.rows
    ledger = pnl(rows, round_trip_bp)
    matched = rows.loc[rows["delayed_target_bp"].notna()]
    return HorizonResult(
        chosen_c=c,
        full_ic=full_ic,
        m0_ic=m0_ic,
        full_minus_m0_ic=full_ic.pooled.ic - m0_ic.pooled.ic,
        primary=_money(ledger),
        m0_primary=_money(pnl(m0.rows, round_trip_bp)),
        stress=_money(pnl(rows, round_trip_bp, cost_multiple=2.0)),
        secondary=_money(pnl(rows, round_trip_bp, secondary=True)),
        by_type={
            str(kind): IcMoney(ic=_point_ic(part), money=_money(part))
            for kind, part in ledger.groupby("type")
        },
        by_year={
            cast(int, year): IcMoney(ic=_point_ic(part), money=_money(part))
            for year, part in ledger.groupby("year")
        },
        quintiles=_quintiles(rows),
        concentration=_concentration(ledger),
        execution_matched_primary=_money(ledger.loc[matched.index]),
        execution_one_minute_later=_money(pnl(matched, round_trip_bp, target="delayed_target_bp")),
        full_fits=full.fits,
        m0_fits=m0.fits,
    )


def _evaluate(
    frame: pd.DataFrame, round_trip_bp: float, selected: Mapping[int, float] | None = None
) -> tuple[dict[int, HorizonResult], list[Trial]]:
    test = frame.loc[frame["year"].isin(YEARS)]
    weeks = {str(year): week_resamples(part["day"].tolist()) for year, part in test.groupby("year")}
    weeks["pooled"] = week_resamples(test["day"].tolist())
    results = {}
    trials: list[Trial] = []
    for h in HORIZONS:
        penalties = PENALTIES if selected is None else (selected[h],)
        fits = {
            (model, c): walk_forward(frame, h, c, inputs)
            for c in penalties
            for model, inputs in (("full", FEATURES), ("M0", ("rx_ZN",)))
        }
        scores = {key: _score_ic(fit.rows, weeks) for key, fit in fits.items()}
        # Selection uses signed pooled IC. Prefer stronger regularization only on an exact tie.
        chosen = max(penalties, key=lambda c: (scores["full", c].pooled.ic, c))
        full, m0 = ("full", chosen), ("M0", chosen)
        results[h] = _summarize_horizon(
            chosen, fits[full], fits[m0], scores[full], scores[m0], round_trip_bp=round_trip_bp
        )
        if selected is None:
            trials.extend(
                Trial(
                    horizon=h,
                    model=model,
                    c=c,
                    score=scores[model, c],
                    primary=_money(pnl(fit.rows, round_trip_bp)),
                )
                for (model, c), fit in fits.items()
            )
    return results, trials


class ImpulsePoint(TypedDict):
    """Calendar-week bootstrap bands for a mean ZN yield change."""

    bar_start_offset: int
    n: int
    mean_bp: float
    lower_95_bp: float
    upper_95_bp: float


def _impulse(calendar: pd.DataFrame, zn: Market) -> pd.DataFrame:
    days = calendar["day"].to_numpy()
    anchor = zn.at(_closes(calendar, -30), days)
    return pd.DataFrame(
        {k: _returns("ZN", anchor, zn.at(_closes(calendar, k), days)) for k in IMPULSE_OFFSETS},
        index=calendar.index,
    )


def _impulse_summary(calendar: pd.DataFrame, path: pd.DataFrame) -> list[ImpulsePoint]:
    draws = week_resamples(calendar["day"].tolist())
    points: list[ImpulsePoint] = []
    for offset in IMPULSE_OFFSETS:
        values = path[offset].to_numpy(dtype=float)
        draws_bp = np.where(draws >= 0, values[draws], np.nan)
        counts = np.isfinite(draws_bp).sum(axis=1)
        means = np.divide(
            np.nansum(draws_bp, axis=1), counts, out=np.full(len(draws), np.nan), where=counts > 0
        )
        lower, upper = np.nanquantile(means, [0.025, 0.975])
        points.append(
            {
                "bar_start_offset": offset,
                "n": int(np.isfinite(values).sum()),
                "mean_bp": float(np.nanmean(values)),
                "lower_95_bp": float(lower),
                "upper_95_bp": float(upper),
            }
        )
    return points


def _matrix_summary(
    calendar: pd.DataFrame, raw: pd.DataFrame, filled: pd.DataFrame
) -> pd.DataFrame:
    summary: list[dict[str, str | int | float]] = []
    for year, group in calendar.groupby("year"):
        before = raw.loc[group.index]
        values = filled.loc[group.index]
        summary.extend(
            {
                "input": feature,
                "year": cast(int, year),
                "n": int(values[feature].count()),
                "n_kept": len(group),
                "mean": values[feature].mean(),
                "sd": values[feature].std(ddof=1),
                "share_missing": before[feature].isna().mean(),
                "share_missing_after_bar_carry": values[feature].isna().mean(),
            }
            for feature in FEATURES
        )
    return pd.DataFrame(summary)


class EventCounts(TypedDict):
    """Candidate and kept counts, by New York year and exclusion reason."""

    candidates_by_year: dict[int, int]
    kept_by_year: dict[int, int]
    kept_by_type: dict[str, int]
    dropped: dict[str, int]


def _event_counts(calendar: pd.DataFrame, audit: pd.DataFrame) -> EventCounts:
    return {
        "candidates_by_year": dict(Counter(calendar["year"])),
        "kept_by_year": dict(Counter(calendar.loc[audit["kept"], "year"])),
        "kept_by_type": dict(Counter(audit.loc[audit["kept"], "type"])),
        "dropped": dict(Counter(audit.loc[~audit["kept"], "drop_reason"])),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Replication:
    """Frozen full and M0 fits to another Treasury tenor's exact yield labels."""

    events: EventCounts
    horizons: dict[int, HorizonResult]


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """Serializable round-one statistics and data for the Markdown report."""

    study: str
    sample: str
    bootstrap_draws: int
    bootstrap_seed: int
    events: EventCounts
    extra_auction: str
    grid: list[Trial]
    horizons: dict[int, HorizonResult]
    replications: dict[str, Replication]
    zn_impulse: dict[str, list[ImpulsePoint]]


def _reconciliation() -> str:
    return """## Reconciliation with Claude

The two round-1 builds agreed on the eligible event IDs. The reconciled inputs use the
registration and the brief's last-bar rule.
[Claude's reconciliation](../claude/REPORT.md#reconciliation-with-codex)
[Pre-registration, section 1](../README.md#1-definitions)

- `pre30_ZN` uses the last close of the same session at or before the e-30 bar's close. The
  pre-event anchor is a feature bar. This recovers `20110912-1300-auction` and
  `20180828-1300-auction`.
- `rv60_rel` is the square root of the sum of squared simple one-minute yield changes, using the
  registered ZN duration to convert price returns to yield bp. Each close on the e-60 through e
  grid carries the last completed bar of that session, including both endpoints. The normaliser is
  the median available RV at the same New York minute over the preceding 20 sessions, using the
  history available during warm-up.
- Each fit scales its target by the population SD (`ddof=0`) of the event type in its training
  window and multiplies the forecasts by that same SD. The registration leaves the divisor open,
  so the target uses the same convention as the inputs.
- `vol_rx_rel` counts a missing minute as zero volume when a ZN session has been observed by the
  decision. The sum for bars starting at e and e+1 is divided by the median available volume of
  the preceding 20 candidate events of the same type, with available history during warm-up.
- The matrix summary reports `n`, mean and sample SD of the values after the
  last-bar carry, before winsorisation. `share_missing` tracks missingness before the carry, and
  `share_missing_after_bar_carry` tracks missingness after it. [Matrix summary](matrix_summary.csv)

### Standardised matrix comparison

The SHA-256 comparison uses the frozen extract and the same 12-decimal CSV format for both
horizons. [Claude's reference hashes](../claude/results.json)

| Forecast year | Full | M0 |
|---:|---|---|
| 2016 | Equal | Equal |
| 2017 | Different | Equal |
| 2018 | Equal | Equal |

The 2017 full matrix differs in one serialized cell, `on_range_bp` for `20170727-1300-auction`.
Codex multiplies the simple price range by `10_000 / 6.3`. Claude multiplies by `10_000` and then
divides by `6.3`. The z-scores differ by 2.2e-16 and straddle the 12-decimal rounding boundary,
giving `-0.598293285016` and `-0.598293285015`, respectively. The Codex standardiser reproduces
Claude's hash on Claude's inputs. Both builds follow the registered yield-bp conversion.

Pooled IC agrees to floating-point precision across all 20 grid trials. The 30-minute fit
selects `c = 0.01` with IC 0.07168, close to 0.07166 at `c = 0.1`.
"""


def _readings() -> str:
    return """## Readings

- The [registration](../README.md) governs the build. The calibrated period 2016-2018 is seen
  and supplies no confirmatory evidence. The shared calendar, bars and fixed-size desk-cost
  extract are the only study inputs. The referenced sister study and sleeve outputs were outside
  this independent build. The FOMC-1, AUC-1 and OPS-1 daily correlations remain open.
  [Signal research process](../../PROCESS.md)
- Candidate rows are the five registered BLS codes at 08:30, 13:00 nominal Note and Bond auctions,
  and scheduled FOMC statements timed by the extract. Auction `kind` preserves the calendar term.
  The tenor converts the stated remaining years and months to decimal years. The first calendar
  row wins a tie at a shared auction minute. Both calendar rows retain the canonical identifier in
  `events.csv`, with the second marked as an overlap if both have usable bars. For same-day counts
  and reaction-volume history the calendar counts that identifier once.
- All market lookups use UTC close timestamps. From an event at e, the reaction starts at the
  close of e-1 and ends at the close of e+1, the decision. Fill at the close of e+2 and exit at the
  close of e+2+h. The 14:59 limit refers to the exit bar's start. The qualifying 14:59 bar closes
  at 15:00. The event audit and the two horizons use the same sample, requiring both exact exit
  bars. For overlap the longer holding window governs. An earlier exit and later fill can share
  a close. The first applicable exclusion is missing session, roll, half day, late exit, missing
  reaction, missing fill, missing exit, then overlap. The half-day proxy is the absence of any
  same-day front bar closing at or after 15:00 in the frozen extract. It is an eligibility check
  on historical coverage, with no role in an input or a forecast. The roll schedule chooses the
  front by the previous session's volume.
  [Volume-front construction](../../../../src/ustalpha/data/reference.py)
- A rates move is the inverse simple price return multiplied by 10,000 and divided by the
  registered duration. The registration's displayed price-return formula omits the inverse
  sign specified by its yield target and the brief. A positive forecast shorts the futures, so gross
  P&L in yield-bp-equivalent units is forecast sign x realized yield change. A long earns minus
  the yield change. Cross-asset inputs use log price returns x 10,000.
- The overnight range converts the ratio of the observed session high and low from 18:00 up to
  the 08:20 close.
- `presett_ZN` uses the exact 15:00 close of the immediately preceding listed session and requires
  the same contract. It is the registered return across two sessions. Missing same-contract marks
  leave it undefined. The count of prior events includes strictly earlier scheduled event minutes
  of any registered type, including dates with missing data. BLS other is represented by `is_bls`
  with both `is_nfp` and `is_cpi` equal to zero, using the brief's canonical column set.
- Other-root feature endpoints can carry the most recent completed bar of that session forward
  to the requested endpoint. Agreement and twist propagate missing constituents.
- Each fit uses only the expanding pre-year training window to estimate linear 1% and 99%
  quantiles, clipped means and population input SDs. Constant training inputs are centered with
  scale one. Unavailable standardized inputs become zero. Annual expansion follows the
  registration and freezes the transform for a whole predicted year.
- The selected c maximizes pooled signed tuning IC separately for each horizon. An exact tie goes
  to the larger c. M0 is shown at the selected c and across the registered grid. Spearman uses
  average ranks, recomputed in each of 2,000 resamples of complete observed Monday-to-Sunday New
  York weeks with RNG seed 20261207. The bootstrap t is IC divided by the sample SD of those
  draws. Forecast quintiles have equal counts up to rounding, with time-order ties.
- The primary threshold uses each fit's median absolute training forecast in yield bp. Money is
  normalized by the applicable root's two desk orders at USD 3k DV01. The stress doubles the
  deducted cost on each original trade. The secondary rule uses three round trips as its entry
  threshold and deducts one round trip. Flat eligible events contribute zero. Event-day sums are
  ordered by New York day and Newey-West uses five event-day lags. Hit rate is the fraction of
  trades with positive net P&L. Concentration shares divide by total net only when it is positive.
  The best 1% of trades is rounded up and those trades count as flat in that diagnostic.
- ZF and ZB reuse the ZN feature panel, calendar sample, clock and selected c. Each re-estimates the
  annual model with its own signed yield label, duration, event-type target SD and fixed-size
  desk cost on the root's own eligible intersection. This diagnoses a different traded tenor
  with the same inputs. One-bar-later sensitivity holds positions and holding lengths fixed on
  the common exact-bar sample. The extract supplies OHLCV, so event-minute spread and depth are
  unmeasured. The cost double is the registered execution stress.
- The standardized matrix hashes include the canonical feature order, ordered event IDs and
  their out-of-sample standardized inputs rounded to 12 decimals. The input to SHA-256 is UTF-8
  CSV with a header, LF line endings and 12 decimal places. The impulse diagnostic averages ZN
  yield changes from the e-30 bar close on kept events with both endpoints. The 95% pointwise
  bands resample calendar weeks. Impulse offsets label bar starts, so e+2 is the registered fill.

Reproduce with `uv run --locked python research/signals/INTRA-2/codex/intra2.py` and
`USTALPHA_DATA_DIR` pointing to the frozen development extract.
"""


def _fmt(value: float, places: int = 3) -> str:
    return f"{value:+.{places}f}" if math.isfinite(value) else "—"


def _table_row(values: Sequence[object]) -> str:
    return "| " + " | ".join(map(str, values)) + " |"


def _money_row(name: str, stats: Money) -> str:
    return _table_row(
        [
            name,
            stats.n_events,
            stats.n_days,
            stats.trades,
            f"{stats.trades_per_year:.1f}",
            _fmt(stats.gross_per_trade_rt),
            _fmt(stats.net_per_trade_rt),
            _fmt(stats.net_per_event_rt),
            _fmt(stats.net_per_event_day_rt),
            _fmt(stats.net_event_day_nw_t),
            f"{stats.hit_rate_net:.1%}" if math.isfinite(stats.hit_rate_net) else "—",
        ]
    )


def _money_table() -> list[str]:
    return [
        "| Rule | Events | Days | Trades | Trades/year | Gross/trade RT | Net/trade RT | "
        "Net/event RT | Net/day RT | NW t | Net hit rate |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]


def _concentration_lines(stats: Concentration) -> list[str]:
    best, worst = stats["best_day_net_rt"], stats["worst_day_net_rt"]
    event = stats["best_event_net_rt"]
    days = stats["ex_best_5_days_net_per_event_day_rt"]
    day_share = _fmt(100 * stats["best_day_share_of_positive_total"], 1)
    event_share = _fmt(100 * stats["best_event_share_of_positive_total"], 1)
    omitted_t = _fmt(stats["ex_best_5_days_nw_t"])
    return [
        f"Best day {stats['best_day']}, {_fmt(best)} RT. Worst day {stats['worst_day']}, "
        f"{_fmt(worst)} RT. Best event {stats['best_event']}, {_fmt(event)} RT. "
        f"Best-day and best-event shares of positive pooled net in percent are {day_share} and "
        f"{event_share}. Excluding the five best days gives {_fmt(days)} RT per day "
        f"with NW t {omitted_t}.",
        "",
        *_money_table(),
        _money_row("Best 1% of trades flattened", stats["ex_best_1pct_trades"]),
        *[_money_row(f"Excluding {year}", money) for year, money in stats["without_year"].items()],
        "",
    ]


def _horizon_lines(horizon: int, result: HorizonResult) -> list[str]:
    return [
        f"### {horizon} minutes",
        "",
        f"Selected c = {result.chosen_c:g}. Pooled IC is {_fmt(result.full_ic.pooled.ic, 4)} "
        f"against {_fmt(result.m0_ic.pooled.ic, 4)} for M0 at the same c, a difference of "
        f"{_fmt(result.full_minus_m0_ic, 4)}.",
        "",
        *_money_table(),
        _money_row("Primary", result.primary),
        _money_row("Stress 2x cost", result.stress),
        _money_row("Secondary 3x entry threshold", result.secondary),
        _money_row("M0 primary", result.m0_primary),
        _money_row("Primary on delay comparison sample", result.execution_matched_primary),
        _money_row("Entry and exit one minute later", result.execution_one_minute_later),
        "",
        f"Primary gross mean is {_fmt(result.primary.gross_per_event_day_rt)} RT per event-day "
        f"with NW t {_fmt(result.primary.gross_event_day_nw_t)}. The trade-level gross NW t is "
        f"{_fmt(result.primary.gross_trade_nw_t)}.",
        "",
        "| Slice | Events | Trades | IC | Net/trade RT | Net/day RT | NW t |",
        "|---|---:|---:|---:|---:|---:|---:|",
        *[
            _table_row(
                [
                    name,
                    s.money.n_events,
                    s.money.trades,
                    _fmt(s.ic, 4),
                    _fmt(s.money.net_per_trade_rt),
                    _fmt(s.money.net_per_event_day_rt),
                    _fmt(s.money.net_event_day_nw_t),
                ]
            )
            for name, s in (*result.by_type.items(), *result.by_year.items())
        ],
        "",
        "| Forecast quintile | Events | Mean forecast yield bp | Mean realized yield bp |",
        "|---:|---:|---:|---:|",
        *[
            _table_row([q["quintile"], q["n"], _fmt(q["forecast_bp"]), _fmt(q["target_bp"])])
            for q in result.quintiles
        ],
        "",
        *_concentration_lines(result.concentration),
    ]


def _fit_lines(horizon: int, result: HorizonResult) -> list[str]:
    fits = (*result.full_fits, *result.m0_fits)
    return [
        f"### {horizon} minutes",
        "",
        _table_row(
            [
                "Coefficient",
                *[f"Full {fit.predicted_year}" for fit in result.full_fits],
                *[f"M0 {fit.predicted_year}" for fit in result.m0_fits],
            ]
        ),
        "|---|---:|---:|---:|---:|---:|---:|",
        _table_row(["Training events", *[fit.n_train for fit in fits]]),
        _table_row(["Intercept", *[_fmt(fit.intercept_scaled, 6) for fit in fits]]),
        *[
            _table_row(
                [
                    f"`{feature}`",
                    *[_fmt(fit.coefficients_scaled.get(feature, math.nan), 6) for fit in fits],
                ]
            )
            for feature in FEATURES
        ],
        "",
        *[
            f"- Full {fit.predicted_year} standardized matrix SHA-256 "
            f"`{fit.standardized_test_sha256}`."
            for fit in result.full_fits
        ],
        "",
    ]


def _report(study: Study) -> str:
    counts = study.events
    total = sum(counts["candidates_by_year"].values())
    kept = sum(counts["kept_by_year"].values())
    lines = [
        "# INTRA-2 round 1 · Codex",
        "",
        f"The development extract produced {total} candidate calendar rows and {kept} eligible ZN "
        "events. **2016-2018 is seen and supplies no confirmatory evidence.**",
        "",
        "| Year | Candidates | Kept |",
        "|---:|---:|---:|",
        *[
            _table_row([year, n, counts["kept_by_year"].get(year, 0)])
            for year, n in counts["candidates_by_year"].items()
        ],
        "",
        "The excluded rows were "
        + ", ".join(f"{n} `{reason}`" for reason, n in sorted(counts["dropped"].items()))
        + ".",
        study.extra_auction,
        "",
        "## Tuning IC grid",
        "",
        "Each cell is Spearman IC (calendar-week bootstrap t). Full-model pooled IC chooses c.",
        "",
        "| Hold min | Model | c | 2016 | 2017 | 2018 | Pooled |",
        "|---:|---|---:|---:|---:|---:|---:|",
        *[
            _table_row(
                [
                    trial.horizon,
                    trial.model,
                    f"{trial.c:g}",
                    *[
                        f"{_fmt(ic.ic, 4)} ({_fmt(ic.bootstrap_t, 2)})"
                        for ic in (*trial.score.by_year.values(), trial.score.pooled)
                    ],
                ]
            )
            for trial in study.grid
        ],
        "",
        "## Selected ZN fits and trading rules",
        "",
        *[
            line
            for horizon, result in study.horizons.items()
            for line in _horizon_lines(horizon, result)
        ],
        "## Frozen ZF and ZB replications",
        "",
        "| Root | Hold min | c | Events | 2016 IC | 2017 IC | 2018 IC | Pooled IC | "
        "Bootstrap t | M0 IC | Trades/year | Net/trade RT | Net/day RT | NW t | 2x net/trade RT |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        *[
            _table_row(
                [
                    root,
                    h,
                    f"{r.chosen_c:g}",
                    r.primary.n_events,
                    *[_fmt(ic.ic, 4) for ic in r.full_ic.by_year.values()],
                    _fmt(r.full_ic.pooled.ic, 4),
                    _fmt(r.full_ic.pooled.bootstrap_t),
                    _fmt(r.m0_ic.pooled.ic, 4),
                    f"{r.primary.trades_per_year:.1f}",
                    _fmt(r.primary.net_per_trade_rt),
                    _fmt(r.primary.net_per_event_day_rt),
                    _fmt(r.primary.net_event_day_nw_t),
                    _fmt(r.stress.net_per_trade_rt),
                ]
            )
            for root, replication in study.replications.items()
            for h, r in replication.horizons.items()
        ],
        "",
        "[Replication breakdowns and annual fits](results.json) include root-specific attrition, "
        "both rules, stress, slicing and coefficients.",
        "",
        "## ZN impulse by development regime",
        "",
        "Mean cumulative yield bp from the e-30 bar close with pointwise 95% week-bootstrap bands.",
        "",
        "| Bar start relative to e | Training n | Training mean [95% band] | Tuning n | "
        "Tuning mean [95% band] |",
        "|---:|---:|---:|---:|---:|",
        *[
            _table_row(
                [
                    train["bar_start_offset"],
                    train["n"],
                    _impulse_cell(train),
                    tune["n"],
                    _impulse_cell(tune),
                ]
            )
            for train, tune in zip(
                study.zn_impulse["2010-2015"], study.zn_impulse["2016-2018"], strict=True
            )
        ],
        "",
        "## Annual ZN coefficients",
        "",
        "Coefficients map standardized inputs to the event-type-scaled target. Full-precision "
        "values, training label cutoffs and type scales are in [results.json](results.json).",
        "",
        *[line for h, result in study.horizons.items() for line in _fit_lines(h, result)],
        _reconciliation(),
        _readings(),
    ]
    return "\n".join(lines)


def _impulse_cell(point: ImpulsePoint) -> str:
    return (
        f"{_fmt(point['mean_bp'], 3)} "
        f"[{_fmt(point['lower_95_bp'], 3)}, {_fmt(point['upper_95_bp'], 3)}]"
    )


def _json_value(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return _json_value(asdict(value))
    if isinstance(value, dict):
        return {k: _json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _trial_lines(study: Study) -> str:
    rows = []
    for trial in study.grid:
        chosen = study.horizons[trial.horizon]
        row = {
            "study": study.study,
            "sample": study.sample,
            "root": "ZN",
            "cost_id": "desk-v1",
            "at_selected_full_c": trial.c == chosen.chosen_c,
        } | asdict(trial)
        if trial.model == "full" and trial.c == chosen.chosen_c:
            row.update(stress=chosen.stress, secondary=chosen.secondary)
        rows.append(row)
    return "".join(
        json.dumps(_json_value(row), allow_nan=False, sort_keys=True) + "\n" for row in rows
    )


def _duplicate_auction_note(audit: pd.DataFrame) -> str:
    tied = audit.loc[audit["type"].eq("auction") & audit["event_id"].duplicated(keep=False)]
    notes = [
        f"{event_id} listed {', '.join(rows['kind'])} in source order. "
        f"The first calendar row's term is used if eligible."
        for event_id, rows in tied.groupby("event_id")
    ]
    return " ".join(notes)


def run(data_dir: Path, output: Path) -> None:
    """Run the development study on the registered extract and write the five artifacts."""
    calendar = load_events(data_dir)
    rolls = pd.read_parquet(
        data_dir / "rolls.parquet",
        columns=["root", "session_date", "front_id", "rolled"],
        filters=[
            ("session_date", ">=", pd.Timestamp(START)),
            ("session_date", "<=", pd.Timestamp(END)),
        ],
    )
    raw_blocks, carried_blocks = [], []
    all_labels: dict[str, pd.DataFrame] = {}
    audits: dict[str, pd.DataFrame] = {}
    for root in ("ZN", "ZT", *REPLICAS, *CROSS):
        market = load_market(data_dir, rolls, root)
        raw, carried = feature_block(calendar, market, root)
        raw_blocks.append(raw)
        carried_blocks.append(carried)
        if root in ("ZN", *REPLICAS):
            labels = outcomes(calendar, market, root)
            all_labels[root] = labels
            sample = calendar if root == "ZN" else calendar.loc[audits["ZN"]["kept"]]
            audits[root] = select_events(sample, market, labels.loc[sample.index])
        if root == "ZN":
            paths = _impulse(calendar, market)
        del market

    audit = audits["ZN"]
    eligible = calendar.loc[audit["kept"]]
    raw_inputs = assemble_features(calendar, raw_blocks)
    filled_inputs = assemble_features(calendar, carried_blocks)
    summary = _matrix_summary(eligible, raw_inputs, filled_inputs)
    market_inputs = eligible[["event_id", "e", "day", "year", "type"]].join(filled_inputs)

    costs = desk_cost.load(data_dir / "desk_cost.toml")
    model_rows = market_inputs.join(all_labels["ZN"])
    horizons, grid = _evaluate(model_rows, costs["ZN"].round_trip_bp(3.0))
    selected = {h: result.chosen_c for h, result in horizons.items()}
    replications = {}
    for root in REPLICAS:
        own = audits[root]
        root_rows = market_inputs.loc[own["kept"]].join(all_labels[root])
        replica, _ = _evaluate(root_rows, costs[root].round_trip_bp(3.0), selected)
        replications[root] = Replication(events=_event_counts(eligible, own), horizons=replica)

    training = eligible.loc[eligible["year"].lt(YEARS[0])]
    tuning = eligible.loc[eligible["year"].isin(YEARS)]
    study = Study(
        study="INTRA-2",
        sample="2016-2018 tuning, seen",
        bootstrap_draws=BOOT_DRAWS,
        bootstrap_seed=SEED,
        events=_event_counts(calendar, audit),
        extra_auction=_duplicate_auction_note(audit),
        grid=grid,
        horizons=horizons,
        replications=replications,
        zn_impulse={
            "2010-2015": _impulse_summary(training, paths.loc[training.index]),
            "2016-2018": _impulse_summary(tuning, paths.loc[tuning.index]),
        },
    )

    audit.to_csv(output / "events.csv", index=False)
    summary.to_csv(output / "matrix_summary.csv", index=False, float_format="%.12g")
    (output / "results.json").write_text(
        json.dumps(_json_value(study), indent=2, allow_nan=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (output / "trials.jsonl").write_text(_trial_lines(study), encoding="utf-8")
    (output / "REPORT.md").write_text(_report(study), encoding="utf-8")


if __name__ == "__main__":
    run(DATA_DIR, Path(__file__).resolve().parent)
