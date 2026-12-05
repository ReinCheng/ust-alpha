"""Replay the registered COI-1 rules on the holdout-free extract."""

import hashlib
import json
import math
import runpy
import tomllib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import coi1
from ustalpha.units import spec

type Floats = npt.NDArray[np.float64]
type Rows = npt.NDArray[np.intp]
type Report = dict[str, object]

HERE = Path(__file__).resolve().parent
RUN_ID = "codex-r1-20261204"
NY = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
HOUR = pd.Timedelta(hours=1)
DV01_USD = desk_cost.DECISION_K * 1_000
DURATION = {"ZN": 6.3, "ZT": 1.9, "ZF": 4.1}
OHLC = ["open", "high", "low", "close"]
CONTRACT = ["instrument_id", "symbol"]
ZT_FINE_TICK = pd.Timestamp("2019-01-14")
SECTORS = {
    "energy": ("CL", "HO", "RB", "NG"),
    "metals": ("GC", "SI", "HG", "PL", "PA"),
    "agriculture": ("ZC", "ZS", "ZW", "KE", "ZL", "ZM", "ZO"),
    "livestock": ("LE", "HE", "GF"),
}
COMMODITIES = tuple(root for roots in SECTORS.values() for root in roots)
TREASURIES = ("ZT", "ZF", "ZN", "ZB", "UB")


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """Registered identity, signal column and traded Treasury futures root."""

    candidate_id: str
    signal: str
    root: str = "ZN"


H1 = Candidate(candidate_id="COI-1/H1/base", signal="cftc")
STATIC = Candidate(candidate_id="COI-1/B/always-long", signal="static")
COMMODITY_RETURN = Candidate(candidate_id="COI-1/B/commodity-return", signal="commodity_return")
SECONDARY = (
    Candidate(candidate_id="COI-1/S1/treasury-oi", signal="treasury"),
    Candidate(candidate_id="COI-1/S2/zt", signal="cftc", root="ZT"),
    Candidate(candidate_id="COI-1/S3/cme-oi", signal="cme"),
    Candidate(candidate_id="COI-1/S4/oi-plus-ret", signal="combo"),
    Candidate(candidate_id="COI-1/S5/zf", signal="cftc", root="ZF"),
    Candidate(candidate_id="COI-1/S6/energy-metals", signal="energy_metals"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Named monthly sample with UTC bounds, closed on the left."""

    name: str
    start: pd.Timestamp
    stop: pd.Timestamp

    def select(self, index: pd.DatetimeIndex) -> npt.NDArray[np.bool_]:
        """Select month-end decisions within the registered New York dates."""
        return np.asarray((index >= self.start) & (index < self.stop))


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Raw extract inputs used to form month-end signals."""

    cftc: pd.DataFrame
    cme: pd.DataFrame
    commodity: pd.DataFrame
    gsw: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Features:
    """Causal z-scores and derived, dimensionless monthly growth diagnostics."""

    z: pd.DataFrame
    cftc_growth: pd.DataFrame
    cme_growth: pd.DataFrame
    aggregate: pd.DataFrame
    gsw_level_bp: pd.Series[float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Marks:
    """Row pointers for outgoing and incoming closes at a UTC 15:00 mark."""

    dates: pd.DatetimeIndex
    clock: pd.DatetimeIndex
    outgoing: Rows
    incoming: Rows
    rolls: npt.NDArray[np.bool_]
    shifted_roll_dates: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Toolkit:
    """Tested statistics from the quant-alpha-research skill."""

    nw_lags: Callable[[int], int]
    long_run_var: Callable[[Floats, int], float]
    dsr: Callable[[Floats, int, float], dict[str, float]]
    holm: Callable[[Sequence[float], str], list[float]]


class Metrics(TypedDict):
    """Distribution of one monthly yield-bp return series."""

    months: int
    mean_bp_per_month: float | None
    mean_usd_per_month: float | None
    nw_lag: int
    nw_t: float | None
    annual_sharpe: float | None
    hit_rate: float | None
    nw_ci95_bp: list[float] | None


class MonthlySummary(TypedDict):
    """Statistics and coverage for one candidate in one window."""

    scheduled_months: int
    months: int
    exclusions: list[dict[str, str]]
    mean_abs_w: float | None
    mean_w: float | None
    long_share: float | None
    short_share: float | None
    flat_share: float | None
    rebalance_months: int
    rolls_held: int
    mean_rebalanced_units_per_month: float | None
    mean_order_units_per_month: float | None
    by_year: dict[str, Report]
    gross: Metrics
    desk_net: Metrics
    tick_stress: Metrics
    concentration: dict[str, Report]


class ExtractManifest(TypedDict):
    """Manifest fields used by the study."""

    study: str
    span: list[str]
    counts: dict[str, int]
    cot_codes: dict[str, str]
    cot_predecessors: dict[str, str]


type Summaries = Mapping[str, Mapping[str, MonthlySummary]]


def require(condition: bool | np.bool_, message: str) -> None:
    """Fail closed on a data, timing or accounting invariant."""
    if not condition:
        raise ValueError(message)


def ny_midnight(day: str | pd.Timestamp) -> pd.Timestamp:
    """Return the UTC instant for midnight on a New York date."""
    return pd.Timestamp(day).tz_localize(NY).tz_convert("UTC")


def mark_clock(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Map exchange date labels to 15:00 New York in UTC, including DST."""
    return (dates + 15 * HOUR).tz_localize(NY).tz_convert("UTC").as_unit("ns")


def local_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Get New York calendar date labels from UTC instants."""
    return index.tz_convert(NY).tz_localize(None).normalize()


def stamp_strings(index: pd.DatetimeIndex) -> list[str]:
    """Format civil date labels for publication."""
    return index.strftime("%Y-%m-%d").tolist()


def read_windows() -> tuple[Window, Window, dict[str, list[str]]]:
    """Read the decision-date split declared before the study."""
    raw = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["coi1"]
    bounds = {name: raw[name] for name in ("development", "validation", "holdout")}
    dev, val = (
        Window(
            name=name,
            start=ny_midnight(bounds[name][0]),
            stop=ny_midnight(pd.Timestamp(bounds[name][1]) + pd.Timedelta(days=1)),
        )
        for name in ("development", "validation")
    )
    return dev, val, bounds


def read_clock(cftc: pd.DataFrame, stop: pd.Timestamp) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Check that the historical OI clock and the exchange month-ends agree."""
    dates = pd.DatetimeIndex(pd.to_datetime(coi1.sessions()["session_date"]))
    require(dates.is_unique and dates.is_monotonic_increasing, "Invalid COI-1 session calendar")
    weekdays = dates[dates.day_of_week < 5]
    months = weekdays.to_period("M")
    traded = mark_clock(weekdays[~months.duplicated(keep="last")])
    history = pd.DatetimeIndex(cftc["decision_time"].drop_duplicates()).sort_values()
    date_labels = local_dates(history)
    historical_months = date_labels.to_period("M")
    expected = pd.period_range("1990-01", historical_months[-1], freq="M")
    require(
        historical_months.equals(expected)
        and history.equals(mark_clock(date_labels))
        and history[history >= traded[0]].equals(traded)
        and traded[-1] < stop,
        "CFTC decisions disagree with the frozen exchange month-end calendar",
    )
    return dates, history.as_unit("ns")


def with_utc(frame: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    """Verify source instants are UTC and normalize their comparison precision."""
    out = {name: pd.DatetimeIndex(frame[name]) for name in columns}
    require(all(str(index.tz) == "UTC" for index in out.values()), "Source clock must be UTC")
    return frame.assign(**{name: index.as_unit("ns") for name, index in out.items()})


def read_inputs(manifest: ExtractManifest, stop: pd.Timestamp) -> Inputs:
    """Validate availability, domains and keys without revealing source levels."""
    cftc = with_utc(coi1.monthly_oi(), ("decision_time", "release_time"))
    cme = with_utc(coi1.daily_oi(), ("available_at",))
    commodity = with_utc(coi1.month_end_marks(), ("decision_time", "mark_ts"))
    gsw = with_utc(coi1.gsw()[["date", "available_at", "SVENY10"]], ("date", "available_at"))
    tables = {
        "cot/monthly_oi": (cftc, ["root", "decision_time"], "release_time", "open_interest"),
        "cme/daily_oi": (cme, ["root", "trade_date"], "available_at", "open_interest"),
        "cme/month_end_marks": (commodity, ["root", "decision_time"], "mark_ts", "close"),
        "curves/gsw": (gsw, ["date"], "available_at", "SVENY10"),
    }
    counts = manifest["counts"]
    for name, (table, keys, ready_at, value) in tables.items():
        populated = table[value].notna()
        require(
            len(table) == counts[name]
            and not table.duplicated(keys).any()
            and table.loc[populated, ready_at].notna().all()
            and table[ready_at].max() < stop
            and np.isfinite(table.loc[populated, value].to_numpy(dtype=float)).all(),
            f"Invalid keys, availability or snapshot count for {name}",
        )
    release, mark = cftc["release_time"], commodity["mark_ts"]
    require(
        (release.isna() | release.lt(cftc["decision_time"])).all()
        and (mark.isna() | mark.add(MINUTE).le(commodity["decision_time"])).all()
        and gsw["date"].lt(gsw["available_at"]).all(),
        "Input availability disagrees with the extract contract",
    )
    require(
        cme["open_interest"].dropna().ge(0).all()
        and cftc["open_interest"].dropna().gt(0).all()
        and commodity["close"].dropna().gt(0).all(),
        "Unexpected domain in open interest or commodity marks",
    )
    require(set(cftc["root"]) == set(COMMODITIES + TREASURIES), "Unexpected CFTC universe")
    for root, primary in manifest["cot_codes"].items():
        allowed = {primary, manifest["cot_predecessors"].get(root)}
        codes = cftc.loc[cftc["root"].eq(root), "code"].dropna()
        require(codes.isin(allowed).all(), f"Unexpected CFTC code for {root}")
    require(manifest["study"] == "COI-1", "Expected the COI-1 extract")
    return Inputs(cftc=cftc, cme=cme, commodity=commodity, gsw=gsw)


def cme_asof(cme: pd.DataFrame, decisions: pd.DatetimeIndex) -> pd.DataFrame:
    """Latest outright total by trade date among rows published strictly before each decision."""
    rows = cme.dropna(subset=["open_interest", "available_at"]).sort_values(
        ["available_at", "trade_date", "root"]
    )
    rows = rows.assign(trade_day=pd.to_datetime(rows["trade_date"]))
    newest = rows.groupby("root")["trade_day"].cummax()
    rows = rows.loc[rows["trade_day"].eq(newest)]
    clock = pd.DataFrame({"decision_time": decisions})
    panel = pd.merge_asof(
        clock.merge(pd.DataFrame({"root": COMMODITIES}), how="cross"),
        rows[["root", "available_at", "open_interest"]],
        by="root",
        left_on="decision_time",
        right_on="available_at",
        allow_exact_matches=False,
    )
    return panel.pivot_table(
        index="decision_time", columns="root", values="open_interest", aggfunc="first", dropna=False
    )


def log_growth(levels: pd.DataFrame, periods: int) -> pd.DataFrame:
    """Dimensionless log change of positive levels on the unbroken decision grid."""
    positive = levels.astype(float).where(levels.gt(0)).to_numpy(dtype=float)
    log_levels = pd.DataFrame(np.log(positive), index=levels.index, columns=levels.columns)
    return log_levels.diff(periods)


def sector_mean(growth: pd.DataFrame, sectors: Sequence[str]) -> pd.Series[float]:
    """Equally weight the same-month medians of the available sectors."""
    medians = {sector: growth[list(SECTORS[sector])].median(axis=1) for sector in sectors}
    return pd.DataFrame(medians).mean(axis=1)


def expanding_z(values: pd.Series[float], min_prior: int) -> pd.Series[float]:
    """Standardize against strictly earlier decisions using sample standard deviation."""
    prior = values.shift(1).expanding(min_periods=min_prior)
    deviation = prior.std(ddof=1)
    return (values - prior.mean()).div(deviation.where(deviation.gt(0)))


def build_features(data: Inputs, decisions: pd.DatetimeIndex, cme_start: pd.Timestamp) -> Features:
    """Build the registered monthly features using only information available at each cutoff."""
    cftc = data.cftc.assign(
        level=data.cftc["open_interest"].where(
            data.cftc["release_time"] < data.cftc["decision_time"]
        )
    ).pivot_table(
        index="decision_time", columns="root", values="level", aggfunc="first", dropna=False
    )
    cftc = cftc.reindex(index=decisions, columns=COMMODITIES + TREASURIES)
    seasoned = cftc.notna().cumsum().ge(13)
    cftc_growth = log_growth(cftc, 1).where(seasoned)
    cme_levels = cme_asof(data.cme, decisions[decisions >= cme_start]).reindex(decisions)
    cme_growth = log_growth(cme_levels, 1).where(seasoned[list(COMMODITIES)])
    commodity = data.commodity.assign(
        mark=data.commodity["close"].where(
            data.commodity["mark_ts"] + MINUTE <= data.commodity["decision_time"]
        )
    ).pivot_table(
        index="decision_time", columns="root", values="mark", aggfunc="first", dropna=False
    )
    commodity = commodity.reindex(index=decisions, columns=COMMODITIES)
    g_cftc = sector_mean(cftc_growth, list(SECTORS)).rolling(12).mean()
    g_cme = sector_mean(cme_growth, list(SECTORS)).rolling(12).mean()
    g_treasury = cftc_growth[list(TREASURIES)].median(axis=1).rolling(12).mean()
    g_energy_metals = sector_mean(cftc_growth, ("energy", "metals")).rolling(12).mean()
    aggregate = pd.DataFrame({"cftc": g_cftc, "cme": g_cme})
    cme_seeded = g_cme.where(decisions >= cme_start, g_cftc)
    from_1991 = decisions >= ny_midnight("1991-01-01")
    z = pd.DataFrame(
        {
            "cftc": expanding_z(g_cftc.where(from_1991), 60),
            "treasury": expanding_z(g_treasury.where(from_1991), 60),
            "energy_metals": expanding_z(g_energy_metals.where(from_1991), 60),
            "cme": expanding_z(cme_seeded.where(from_1991), 60).where(decisions >= cme_start),
            "commodity_return": expanding_z(
                sector_mean(log_growth(commodity, 12), list(SECTORS)), 12
            ),
        }
    )
    z = z.assign(combo=(z["cftc"] + z["commodity_return"]) / 2)
    known_gsw = pd.merge_asof(
        pd.DataFrame({"decision_time": decisions}),
        data.gsw.dropna(subset=["SVENY10"]).sort_values("available_at"),
        left_on="decision_time",
        right_on="available_at",
    ).set_index("decision_time")["SVENY10"]
    level_bp = 100 * (known_gsw - known_gsw.shift(1).expanding(min_periods=1).mean())
    return Features(
        z=z,
        cftc_growth=cftc_growth,
        cme_growth=cme_growth,
        aggregate=aggregate,
        gsw_level_bp=level_bp,
    )


def hold_positions(target: pd.Series[float], deadband: float = 0.25) -> pd.Series[float]:
    """Replay signed units starting flat, retaining the held weight on missing targets."""
    held = 0.0
    positions = np.empty(len(target))
    for i, proposed in enumerate(target.to_numpy(dtype=float)):
        if math.isfinite(proposed) and abs(proposed - held) >= deadband:
            held = float(proposed)
        positions[i] = held
    return pd.Series(positions, index=target.index, name="w")


def perturb(
    data: pd.DataFrame, column: str, ready: pd.Series[pd.Timestamp], cut: pd.Timestamp
) -> pd.DataFrame:
    """Corrupt every numeric payload with a publication time after the UTC cutoff."""
    original = data[column].astype(float)
    return data.assign(**{column: original.where(ready.le(cut), original * 3.7 + 1024.0)})


def feature_state(features: Features, traded: pd.DatetimeIndex) -> pd.DataFrame:
    """Collect z-scores and the corresponding decision positions for the causal check."""
    z = features.z.reindex(traded)
    positions = z.apply(lambda values: hold_positions((-values).clip(-1, 1)))
    return pd.concat([z, positions.add_prefix("w_"), features.gsw_level_bp.reindex(traded)], axis=1)


def check_information_causality(
    data: Inputs, decisions: pd.DatetimeIndex, traded: pd.DatetimeIndex, baseline: Features
) -> Report:
    """Prove historical decisions and position requests survive future-data changes and removal."""
    start = traded[0]
    state = feature_state(baseline, traded)
    commodity_ready = data.commodity["mark_ts"] + MINUTE
    for cut in traded:
        changed = Inputs(
            cftc=perturb(data.cftc, "open_interest", data.cftc["release_time"], cut),
            cme=perturb(data.cme, "open_interest", data.cme["available_at"], cut),
            commodity=perturb(data.commodity, "close", commodity_ready, cut),
            gsw=perturb(data.gsw, "SVENY10", data.gsw["available_at"], cut),
        )
        truncated = Inputs(
            cftc=data.cftc.loc[data.cftc["decision_time"].le(cut)],
            cme=data.cme.loc[data.cme["available_at"].le(cut)],
            commodity=data.commodity.loc[data.commodity["decision_time"].le(cut)],
            gsw=data.gsw.loc[data.gsw["available_at"].le(cut)],
        )
        past_decisions = traded[traded <= cut]
        for source, clock in ((changed, decisions), (truncated, decisions[decisions <= cut])):
            replay = feature_state(build_features(source, clock, start), past_decisions)
            pd.testing.assert_frame_equal(state.loc[past_decisions], replay, check_exact=True)
    sources = {
        "cftc_oi": data.cftc["release_time"],
        "cme_oi": data.cme["available_at"],
        "commodity_marks": commodity_ready,
        "gsw_yields": data.gsw["available_at"],
    }
    return {
        "status": "passed",
        "month_end_cutoffs": len(traded),
        "future_input_cutoff_pairs": {
            name: sum(int(clock.gt(cut).sum()) for cut in traded) for name, clock in sources.items()
        },
    }


def match_mark_rows(
    keys: pd.DataFrame, sessions: pd.DatetimeIndex, day_rows: Rows, ends: pd.DatetimeIndex
) -> pd.Series[int]:
    """Index the last completed close in 14:00-14:59 for each contract and date."""
    clock = mark_clock(sessions).take(day_rows)
    usable = (ends > clock - HOUR) & (ends <= clock) & (sessions.day_of_week.take(day_rows) < 5)
    mark_keys = ["day_row", *CONTRACT]
    last = keys.loc[usable].assign(day_row=day_rows[usable]).drop_duplicates(mark_keys, keep="last")
    return pd.Series(
        last.index.to_list(), index=pd.MultiIndex.from_frame(last[mark_keys]), dtype="int64"
    )


def make_mark_plan(
    bars: pd.DataFrame, sessions: pd.DatetimeIndex, front: pd.DataFrame
) -> tuple[Marks, pd.DatetimeIndex, Rows]:
    """Select same-contract endpoints and roll on the last marked session before a switch."""
    starts = pd.DatetimeIndex(bars["ts"])
    ends = starts.as_unit("ns") + MINUTE
    day_rows = sessions.get_indexer(pd.DatetimeIndex(pd.to_datetime(bars["session_date"])))
    require(
        str(starts.tz) == "UTC" and starts.is_monotonic_increasing and np.all(day_rows >= 0),
        "Bar time or exchange-date labels disagree with the session clock",
    )
    require(not bars.duplicated(["ts", *CONTRACT]).any(), "Duplicate dated-contract minute")
    observed = bars.loc[bars["is_front"], CONTRACT].assign(day_row=day_rows[bars["is_front"]])
    observed = observed.drop_duplicates()
    expected = front.iloc[observed["day_row"]].set_axis(observed.index)
    weekdays = sessions.day_of_week.take(observed["day_row"].to_numpy(dtype=np.intp)) < 5
    require(
        observed.loc[weekdays, CONTRACT].eq(expected.loc[weekdays, CONTRACT]).all().all(),
        "Front bar flags disagree with the extract's dated roll key",
    )
    rows = match_mark_rows(bars[CONTRACT], sessions, day_rows, ends)
    front_keys = pd.MultiIndex.from_arrays(
        [np.arange(len(front)), front["instrument_id"], front["symbol"]]
    )
    front_rows = np.asarray(rows.reindex(front_keys, fill_value=-1), dtype=np.intp)
    marked = np.asarray(np.flatnonzero(front_rows >= 0), dtype=np.intp)
    after = front_rows.copy()
    shift_dates = carry_rolls(front, rows, marked, after, sessions)
    out_rows, in_rows = front_rows[marked], after[marked]
    require(
        bars.iloc[in_rows[:-1]][CONTRACT]
        .reset_index(drop=True)
        .eq(bars.iloc[out_rows[1:]][CONTRACT].reset_index(drop=True))
        .all()
        .all(),
        "A return would span two dated contracts",
    )
    plan = Marks(
        dates=sessions[marked],
        clock=mark_clock(sessions[marked]),
        outgoing=out_rows,
        incoming=in_rows,
        rolls=out_rows != in_rows,
        shifted_roll_dates=shift_dates,
    )
    return plan, ends, day_rows


def carry_rolls(
    front: pd.DataFrame, rows: pd.Series[int], marked: Rows, after: Rows, sessions: pd.DatetimeIndex
) -> tuple[str, ...]:
    """Set incoming mark row pointers and return dates moved for C1 coverage."""
    populated = front.dropna()
    switch = populated.ne(populated.shift()).any(axis=1)
    new = populated.loc[switch].iloc[1:]
    switch_rows = sessions.get_indexer(pd.DatetimeIndex(new.index))
    preceding = np.searchsorted(marked, switch_rows) - 1
    require(np.all(preceding >= 0), "First roll has no earlier eligible mark")
    roll_rows = marked[preceding]
    require(len(np.unique(roll_rows)) == len(roll_rows), "Multiple tape switches between marks")
    keys = pd.MultiIndex.from_arrays([roll_rows, new["instrument_id"], new["symbol"]])
    incoming = rows.reindex(keys, fill_value=-1).to_numpy(dtype=np.intp)
    require(np.all(incoming >= 0), "A C1 roll lacks the incoming same-session mark")
    after[roll_rows] = incoming
    weekday_rows = np.flatnonzero(sessions.day_of_week < 5)
    prior_weekday = weekday_rows[np.searchsorted(weekday_rows, switch_rows) - 1]
    return tuple(stamp_strings(sessions[roll_rows[roll_rows != prior_weekday]]))


def tick_bp(
    root: str, marks: pd.DataFrame, dates: pd.DatetimeIndex, definitions: pd.DataFrame
) -> Floats:
    """Compute half of tick-v1 per order in yield bp using the dated contract tick and DV01."""
    terms = (
        marks.reset_index(drop=True)
        .assign(day=dates)
        .merge(definitions, on=CONTRACT, how="left", validate="many_to_one")
    )
    covered = terms["day"].between(
        terms["first_seen"].dt.normalize(), terms["last_seen"].dt.normalize()
    )
    require(covered.all(), f"Missing dated instrument definition for {root}")
    tick_points = np.asarray(terms["min_price_increment"], dtype=np.float64)
    contract = spec(root)
    if root == "ZT":
        # Compact reference data can carry the later ZTH9 increment back into December 2018.
        require(np.isin(tick_points, [1 / 128, 1 / 256]).all(), "Unexpected ZT tick in reference")
        tick_points = np.where(dates < ZT_FINE_TICK, 1 / 128, 1 / 256)
    require(np.all(tick_points > 0), f"Missing dated tick increment for {root}")
    close_points = np.asarray(terms["close"], dtype=np.float64)
    contract_dv01_usd = close_points * contract.point_usd * DURATION[root] / 10_000
    return (tick_points * contract.point_usd + 2.50) / (2 * contract_dv01_usd)


def prices_to_bp(prices_points: Floats, plan: Marks, duration: float) -> Floats:
    """Consecutive marked gains for a long in the same contract, in yield bp."""
    closes_points = prices_points[:, -1]
    gains = closes_points[plan.outgoing[1:]] / closes_points[plan.incoming[:-1]] - 1
    return np.concatenate((np.zeros(1), gains * 10_000 / duration))


def check_price_causality(
    prices_points: Floats,
    ends: pd.DatetimeIndex,
    plan: Marks,
    decisions: pd.DatetimeIndex,
    duration: float,
) -> Report:
    """Corrupt all future OHLC and verify every already available mark and return."""
    original = prices_to_bp(prices_points, plan, duration)
    changed = prices_points.copy()
    past_rows = ends.searchsorted(decisions, side="right")
    end = len(ends)
    for cut, start in zip(decisions[::-1], past_rows[::-1], strict=True):
        changed[start:end] = prices_points[start:end] * 2.3 + 1024.0
        present = plan.clock <= cut
        for rows in (plan.outgoing[present], plan.incoming[present]):
            require(np.all(rows < start), "A mark uses an unfinished minute")
            np.testing.assert_array_equal(changed[rows, -1], prices_points[rows, -1])
        np.testing.assert_array_equal(
            prices_to_bp(changed, plan, duration)[present], original[present]
        )
        end = start
    return {
        "status": "passed",
        "bars": len(ends),
        "future_ohlc_value_cutoff_pairs": int(((len(ends) - past_rows) * len(OHLC)).sum()),
    }


def front_clock_audit(
    bars: pd.DataFrame, ends: pd.DatetimeIndex, day_rows: Rows, plan: Marks
) -> int:
    """Count supplied roll days when the incoming expiry trails the outgoing at 15:00."""
    roll_clock = pd.Series(plan.clock[plan.rolls], index=plan.dates[plan.rolls])
    bar_clock = pd.DatetimeIndex(
        roll_clock.reindex(pd.DatetimeIndex(pd.to_datetime(bars["session_date"])))
    )
    known = ends <= bar_clock
    traded = bars.loc[known, ["is_front", "volume"]].assign(day_row=day_rows[known])
    volumes = traded.pivot_table(
        index="day_row", columns="is_front", values="volume", aggfunc="sum"
    )
    return int(volumes[False].lt(volumes[True]).sum())


def replay_market(
    root: str,
    sessions: pd.DatetimeIndex,
    decisions: pd.DatetimeIndex,
    front: pd.DataFrame,
    *,
    expected_rows: int,
    stop: pd.Timestamp,
    definitions: pd.DataFrame,
) -> tuple[pd.DataFrame, Report]:
    """Read one root and price its same-contract gains and dated stress costs."""
    bars = coi1.bars_1m(root).reset_index(drop=True)
    plan, ends, day_rows = make_mark_plan(bars, sessions, front)
    require(len(bars) == expected_rows and ends[-1] < stop, f"{root} violates the extract cutoff")
    prices_points = bars[OHLC].to_numpy(dtype=float, copy=True)
    require(np.isfinite(prices_points).all() and np.all(prices_points > 0), f"Invalid {root} bars")
    if root == "ZT":
        coarse = prices_points[:, -1] * 128
        finer = np.flatnonzero(coarse != np.rint(coarse))
        require(
            sessions[day_rows[finer[0]]] == ZT_FINE_TICK,
            "ZT fine grid starts on an unexpected date",
        )
    roll_order_bp = tick_bp(root, bars.iloc[plan.outgoing], plan.dates, definitions)
    active_order_bp = tick_bp(root, bars.iloc[plan.incoming], plan.dates, definitions)
    outcomes = pd.DataFrame(
        {
            "long_bp": prices_to_bp(prices_points, plan, DURATION[root]),
            "roll": plan.rolls,
            "roll_stress_bp": np.where(plan.rolls, roll_order_bp + active_order_bp, 0),
            "order_stress_bp": active_order_bp,
        },
        index=plan.clock,
    )
    audit = check_price_causality(prices_points, ends, plan, decisions, DURATION[root])
    weekday = sessions[sessions.day_of_week < 5]
    audit.update(
        {
            "missing_15h_session_marks": len(weekday.difference(plan.dates)),
            "fallback_front_marks": int((ends.take(plan.outgoing) < plan.clock).sum()),
            "fallback_incoming_roll_marks": int(
                (ends.take(plan.incoming[plan.rolls]) < plan.clock[plan.rolls]).sum()
            ),
            "non_weekday_session_labels": stamp_strings(sessions.difference(weekday)),
            "rolls": int(plan.rolls.sum()),
            "rolls_moved_to_last_marked_session": list(plan.shifted_roll_dates),
            "mapped_rolls_trailing_at_15h": front_clock_audit(bars, ends, day_rows, plan),
            "month_ends_without_mark": stamp_strings(local_dates(decisions.difference(plan.clock))),
        }
    )
    return outcomes, audit


def load_markets(
    sessions: pd.DatetimeIndex,
    decisions: pd.DatetimeIndex,
    stop: pd.Timestamp,
    counts: Mapping[str, int],
) -> tuple[dict[str, pd.DataFrame], dict[str, Report]]:
    """Load C1 market paths one root at a time to bound memory."""
    path = coi1.study_dir()
    rolls = pd.read_parquet(path / "rolls.parquet").assign(
        day=lambda frame: pd.to_datetime(frame["session_date"])
    )
    definitions = pd.read_parquet(
        path / "instruments.parquet",
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "min_price_increment",
        ],
        filters=[
            ("root", "in", list(DURATION)),
            ("instrument_class", "==", "F"),
            ("first_seen", "<", stop.tz_localize(None)),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    by_root = {
        str(root): replay_market(
            str(root),
            sessions,
            decisions,
            roll_group.set_index("day")[["front_id", "front_symbol"]]
            .set_axis(CONTRACT, axis=1)
            .reindex(sessions),
            expected_rows=counts[f"bars_1m/{root}"],
            stop=stop,
            definitions=definitions.loc[definitions["root"].eq(root)],
        )
        for root, roll_group in rolls.loc[rolls["root"].isin(DURATION)].groupby("root")
    }
    return (
        {root: pair[0] for root, pair in by_root.items()},
        {root: pair[1] for root, pair in by_root.items()},
    )


def pnl_by_month(
    market: pd.DataFrame,
    target: pd.Series[float],
    calendar: pd.DatetimeIndex,
    order_cost_bp: float,
    *,
    constant: bool = False,
) -> pd.DataFrame:
    """Price each decision's holding interval, booking rolls before rebalances at shared marks."""
    decisions = pd.DatetimeIndex(target.index)
    clock = pd.DatetimeIndex(market.index)
    # An absent 15:00 mark leaves the prior position in force until the first valid mark.
    due = calendar.searchsorted(decisions)
    require(calendar.take(due).equals(decisions), "Target time is outside the decision calendar")
    settlements = clock.searchsorted(calendar)
    begin = settlements[due]
    end = np.r_[settlements[1:], len(clock)][due]
    in_tape = (begin < len(clock)) & (end < len(clock))
    require(np.all(end[in_tape] > begin[in_tape]), "Two decisions share the same execution mark")
    held = hold_positions(target, deadband=0.0 if constant else 0.25)
    abs_dw = held.diff().fillna(held).abs().to_numpy(dtype=float)
    live = target.notna().cummax().to_numpy(dtype=bool)
    scored = in_tape & live
    weight = held.to_numpy(dtype=float)[scored]
    abs_units = np.abs(weight)
    first, last = begin[scored], end[scored]
    cumulative = market[["long_bp", "roll", "roll_stress_bp"]].astype(float).cumsum().to_numpy()
    gross_bp, rolls, stress_roll_bp = (cumulative[last] - cumulative[first]).T
    trade_units = abs_dw[scored]
    turnover = trade_units + 2 * abs_units * rolls
    gross_bp = weight * gross_bp
    stress_cost_bp = (
        abs_units * stress_roll_bp + trade_units * market["order_stress_bp"].to_numpy()[first]
    )
    net_bp = gross_bp - turnover * order_cost_bp
    reason = np.select([~in_tape, ~live], ["no_next_mark_in_extract", "signal_warmup"], default="")
    ledger = pd.DataFrame(
        {
            "entry_time": clock.take(first),
            "exit_time": clock.take(last),
            "w": weight,
            "rebalanced_units": trade_units,
            "turnover_units": turnover,
            "held_rolls": np.where(abs_units > 0, rolls, 0).astype(int),
            "gross_bp": gross_bp,
            "net_bp": net_bp,
            "stress_bp": gross_bp - stress_cost_bp,
        },
        index=decisions[scored],
    )
    return ledger.reindex(decisions).assign(exclusion=reason)


def optional(value: float) -> float | None:
    """Represent an unidentified statistic as JSON null."""
    return float(value) if math.isfinite(value) else None


def statistics(series_bp: pd.Series[float], toolkit: Toolkit) -> Metrics:
    """Report monthly P&L statistics with Bartlett autocovariances at calendar-month lags."""
    values_bp = series_bp.to_numpy(dtype=float)
    n = len(values_bp)
    require(np.isfinite(values_bp).all(), "Nonfinite observation escaped monthly accounting")
    lag = max(toolkit.nw_lags(n), 2)
    mean_bp = float(values_bp.mean()) if n else math.nan
    sd_bp = float(values_bp.std(ddof=1)) if n > 1 else math.nan
    se_bp = math.nan
    if n >= 3:
        months = local_dates(pd.DatetimeIndex(series_bp.index)).to_period("M")
        scores = pd.Series(values_bp - mean_bp, index=months)
        scores = scores.reindex(pd.period_range(months[0], months[-1], freq="M"), fill_value=0)
        lrv = toolkit.long_run_var(scores.to_numpy(dtype=float), lag) * len(scores) / n
        if lrv > 0:
            se_bp = math.sqrt(lrv / n)
    ci = [mean_bp - 1.95996398454 * se_bp, mean_bp + 1.95996398454 * se_bp]
    return {
        "months": n,
        "mean_bp_per_month": optional(mean_bp),
        "mean_usd_per_month": optional(mean_bp * DV01_USD),
        "nw_lag": lag,
        "nw_t": optional(mean_bp / se_bp) if se_bp > 0 else None,
        "annual_sharpe": optional(mean_bp / sd_bp * math.sqrt(12)) if sd_bp > 0 else None,
        "hit_rate": float(np.mean(values_bp > 0)) if n else None,
        "nw_ci95_bp": ci if math.isfinite(se_bp) else None,
    }


def concentration(series_bp: pd.Series[float], toolkit: Toolkit) -> Report:
    """Describe extreme months and leave-one-calendar-year-out inference."""
    if series_bp.empty:
        return {}
    index = pd.DatetimeIndex(series_bp.index)
    dates = local_dates(index)
    values = series_bp.to_numpy(dtype=float)
    extremes = (("best", int(values.argmax())), ("worst", int(values.argmin())))
    years = sorted(set(dates.year))
    loo = {
        str(year): statistics(series_bp.loc[dates.year != year], toolkit)["nw_t"] for year in years
    }
    defined = [value for value in loo.values() if value is not None]
    return {
        **{
            label: {
                "month": str(dates[i].date()),
                "pnl_bp": float(values[i]),
                "mean_without_bp": (
                    float(series_bp.drop(index[i]).mean()) if len(series_bp) > 1 else None
                ),
            }
            for label, i in extremes
        },
        "leave_one_year_out_nw_t_range": [min(defined), max(defined)] if defined else None,
        "leave_one_year_out_nw_t": loo,
    }


def analyze_months(ledger: pd.DataFrame, toolkit: Toolkit) -> MonthlySummary:
    """Score the complete month roster and list any forward return exclusions."""
    names = {"gross": "gross_bp", "desk_net": "net_bp", "tick_stress": "stress_bp"}
    scored = ledger.loc[ledger["exclusion"].eq("")]
    exclusions = ledger.loc[ledger["exclusion"].ne(""), ["exclusion"]]
    dates = stamp_strings(local_dates(pd.DatetimeIndex(exclusions.index)))
    require(len(ledger) == len(scored) + len(exclusions), "Month coverage does not reconcile")
    require(scored[list(names.values())].notna().all().all(), "An eligible month has missing P&L")
    by_year: dict[str, Report] = {
        str(year): {
            "months": len(group),
            "mean_w": float(group["w"].mean()),
            "mean_abs_w": float(group["w"].abs().mean()),
            **{
                f"{name}_bp_per_month": float(group[column].mean())
                for name, column in names.items()
            },
        }
        for year, group in scored.groupby(local_dates(pd.DatetimeIndex(scored.index)).year)
    }
    return {
        "scheduled_months": len(ledger),
        "months": len(scored),
        "exclusions": [
            {"decision_date": day, "reason": reason}
            for day, reason in zip(dates, exclusions["exclusion"], strict=True)
        ],
        "mean_abs_w": optional(float(scored["w"].abs().mean())),
        "mean_w": optional(float(scored["w"].mean())),
        "long_share": optional(float(scored["w"].gt(0).mean())),
        "short_share": optional(float(scored["w"].lt(0).mean())),
        "flat_share": optional(float(scored["w"].eq(0).mean())),
        "rebalance_months": int(scored["rebalanced_units"].gt(0).sum()),
        "rolls_held": int(scored["held_rolls"].sum()),
        "mean_rebalanced_units_per_month": optional(float(scored["rebalanced_units"].mean())),
        "mean_order_units_per_month": optional(float(scored["turnover_units"].mean())),
        "by_year": by_year,
        "gross": statistics(scored["gross_bp"], toolkit),
        "desk_net": statistics(scored["net_bp"], toolkit),
        "tick_stress": statistics(scored["stress_bp"], toolkit),
        "concentration": {
            name: concentration(scored[column], toolkit) for name, column in names.items()
        },
    }


def correlation(left: pd.Series[float], right: pd.Series[float]) -> Report:
    """Pearson correlation with pairwise coverage on identical decision timestamps."""
    common = pd.concat([left, right], axis=1).dropna()
    value = float(common.iloc[:, 0].corr(common.iloc[:, 1])) if len(common) >= 3 else math.nan
    return {"pearson_r": optional(value), "months": len(common)}


def market_diagnostics(features: Features, h1: pd.DataFrame, decisions: pd.DatetimeIndex) -> Report:
    """Report point-in-time level overlap and cross-vendor growth agreement in one sample."""
    return {
        "h1_w_vs_gsw_10y_demeaned": correlation(h1["w"], features.gsw_level_bp.reindex(decisions)),
        "cftc_vs_cme_g": correlation(
            features.aggregate["cftc"].reindex(decisions),
            features.aggregate["cme"].reindex(decisions),
        ),
        "cftc_vs_cme_x_by_root": {
            root: correlation(
                features.cftc_growth[root].reindex(decisions),
                features.cme_growth[root].reindex(decisions),
            )
            for root in COMMODITIES
        },
    }


def benchmark_difference(h1: pd.DataFrame, bench: pd.DataFrame, toolkit: Toolkit) -> Report:
    """Score the paired H1 minus commodity-price rule, by decision month."""
    delta = (h1["net_bp"] - bench["net_bp"]).dropna()
    return {
        "net_difference": statistics(delta, toolkit),
        "concentration": concentration(delta, toolkit),
        "by_year": {
            str(year): {"months": len(group), "mean_bp_per_month": float(group.mean())}
            for year, group in delta.groupby(local_dates(pd.DatetimeIndex(delta.index)).year)
        },
    }


def trial_rows(summaries: Summaries, code: str) -> list[Report]:
    """Serialize each registered candidate, window and metric at the decision cost."""
    rows: list[Report] = []
    for candidate_id, samples in summaries.items():
        for sample, stats in samples.items():
            net = stats["desk_net"]
            for metric, value, unit in (
                ("net_bp_per_month", net["mean_bp_per_month"], "bp"),
                ("nw_t", net["nw_t"], "1"),
            ):
                rows.append(
                    {
                        "candidate_id": candidate_id,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": stats["months"],
                        "cost_id": "desk-v1",
                        "code": code,
                        "status": "ok" if value is not None else "failed",
                        "note": "See results.json for scheduled months and exclusions.",
                    }
                )
    return rows


def h1_month_rows(ledger: pd.DataFrame, z: pd.Series[float]) -> list[Report]:
    """Provide derived H1 rows using dates, weights, z-scores and monthly P&L only."""
    scored = ledger.loc[ledger["exclusion"].eq("")]
    dates = [
        stamp_strings(local_dates(pd.DatetimeIndex(clock)))
        for clock in (scored.index, scored["entry_time"], scored["exit_time"])
    ]
    return [
        {
            "decision_date": day,
            "entry_mark_date": entry,
            "exit_mark_date": exit_,
            "w": row.w,
            "z": optional(float(z_value)),
            "gross_bp": row.gross_bp,
            "desk_net_bp": row.net_bp,
            "tick_stress_bp": row.stress_bp,
        }
        for day, entry, exit_, z_value, row in zip(
            *dates,
            z.reindex(scored.index).to_numpy(dtype=float),
            scored.itertuples(index=False),
            strict=True,
        )
    ]


def kill_criteria(dev_net: Metrics, val_net: Metrics) -> Report:
    """Apply the registered L1 gates to H1 alone."""
    dev_mean, dev_t = dev_net["mean_bp_per_month"], dev_net["nw_t"]
    val_mean = val_net["mean_bp_per_month"]
    dev_pass = dev_mean is not None and dev_t is not None and dev_mean > 0 and dev_t >= 1.5
    val_pass = val_mean is not None and val_mean > 0
    eligible = dev_pass and val_pass
    return {
        "1_development": {
            "pass": dev_pass,
            "mean_bp_per_month": dev_mean,
            "nw_t": dev_t,
            "minimum_nw_t": 1.5,
        },
        "2_validation": {"pass": val_pass, "mean_bp_per_month": val_mean},
        "3_l1_to_l2": {
            "eligible_for_blind_l2_replication": eligible,
            "holdout_status": "declared_unrun",
        },
        "verdict": "eligible_for_l2" if eligible else "reject",
    }


def registered_books(
    features: Features,
    markets: Mapping[str, pd.DataFrame],
    calendar: pd.DatetimeIndex,
    dev: Window,
    costs_bp: Mapping[str, float],
) -> dict[str, pd.DataFrame]:
    """Run H1 and both benchmarks in both windows, plus exactly six development tests."""
    require(features.z["cftc"].reindex(calendar).notna().all(), "H1 did not complete its burn-in")
    dev_clock = calendar[dev.select(calendar)]
    books = {
        candidate.candidate_id: pnl_by_month(
            markets[candidate.root],
            (-features.z[candidate.signal].reindex(clock)).clip(-1, 1),
            calendar,
            costs_bp[candidate.root],
        )
        for candidate, clock in (
            (H1, calendar),
            (COMMODITY_RETURN, calendar),
            *((s, dev_clock) for s in SECONDARY),
        )
    }
    dev_h1 = books[H1.candidate_id].loc[dev_clock, "w"]
    require(dev_h1.notna().all(), "Always-long benchmark needs all development H1 weights")
    books[STATIC.candidate_id] = pnl_by_month(
        markets[STATIC.root],
        pd.Series(float(dev_h1.abs().mean()), index=calendar),
        calendar,
        costs_bp[STATIC.root],
        constant=True,
    )
    return books


def skill_metrics() -> Toolkit:
    """Load the statistical functions used in the validated skill toolkit."""
    toolkit = runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))
    return Toolkit(
        nw_lags=toolkit["nw_lags"],
        long_run_var=toolkit["long_run_var"],
        dsr=toolkit["dsr"],
        holm=toolkit["adjust_pvalues"],
    )


def secondary_tests(summaries: Summaries, toolkit: Toolkit) -> dict[str, Report]:
    """Apply one-sided Holm to all six development tests, counting undefined tests as p=1."""
    raw: dict[str, float] = {}
    for candidate in SECONDARY:
        net = summaries[candidate.candidate_id]["development"]["desk_net"]
        raw[candidate.candidate_id] = (
            float(norm.sf(net["nw_t"])) if net["nw_t"] is not None else 1.0
        )
    return {
        candidate_id: {
            **summaries[candidate_id]["development"],
            "p_one_sided": p,
            "p_holm": adjusted,
        }
        for (candidate_id, p), adjusted in zip(
            raw.items(), toolkit.holm(list(raw.values()), "holm"), strict=True
        )
    }


def deflated_sharpe(
    books: Mapping[str, pd.DataFrame], dev_clock: pd.DatetimeIndex, toolkit: Toolkit
) -> Report:
    """Apply DSR to the seven searched rules, with their development Sharpe dispersion."""
    trials = {
        candidate.candidate_id: books[candidate.candidate_id]
        .reindex(dev_clock)["net_bp"]
        .dropna()
        .to_numpy(dtype=float)
        for candidate in (H1, *SECONDARY)
    }
    sharpes = [
        values.mean() / values.std(ddof=1)
        for values in trials.values()
        if len(values) >= 3 and values.std(ddof=1) > 0
    ]
    require(len(sharpes) == len(trials), "Cannot estimate registered cross-trial Sharpe dispersion")
    dispersion = float(np.std(sharpes, ddof=1))
    return {
        "n_trials": len(trials),
        "sample": "development",
        "by_candidate": {
            candidate_id: toolkit.dsr(values, len(trials), dispersion)
            for candidate_id, values in trials.items()
        },
    }


def assert_known_answers() -> None:
    """Run boundary and hand-ledger checks without private inputs."""
    idx = mark_clock(pd.DatetimeIndex(["2020-01-30", "2020-01-31", "2020-02-03", "2020-02-28"]))
    market = pd.DataFrame(
        {
            "long_bp": [0.0, 2.0, 3.0],
            "roll": [False, False, True],
            "roll_stress_bp": [0, 0, 0.6],
            "order_stress_bp": [0.2, 0.2, 0.4],
        },
        index=idx[[0, 2, 3]],
    )
    target = pd.Series([1.0, 0.75, -1.0], index=idx[[0, 1, 3]])
    book = pnl_by_month(market, target, pd.DatetimeIndex(target.index), 0.1)
    require(book["entry_time"].iloc[1] == idx[2], "Missing mark did not defer the rebalance")
    require(book["exclusion"].iloc[-1] == "no_next_mark_in_extract", "Tape end was scored")
    np.testing.assert_allclose(book["gross_bp"].iloc[:2], [2.0, 2.25])
    np.testing.assert_allclose(book["net_bp"].iloc[:2], [1.90, 2.075])
    np.testing.assert_allclose(book["stress_bp"].iloc[:2], [1.80, 1.75])
    pd.testing.assert_series_equal(
        hold_positions(pd.Series([0.25, 0.49, math.nan, 0.50, -0.25])),
        pd.Series([0.25, 0.25, 0.25, 0.50, -0.25], name="w"),
    )
    levels = pd.DataFrame(
        {"value": np.linspace(100, 111, 12)},
        index=mark_clock(pd.date_range("2019-01-31", periods=12, freq="ME")),
    )
    assert_causal(lambda frame: expanding_z(log_growth(frame, 1)["value"], 3), levels)
    assert_roll_fixture()
    assert_publication_fixture()


def assert_roll_fixture() -> None:
    """Check C1 gap accounting, boundary minutes and a changed symbol on the same ID."""
    dates = pd.DatetimeIndex(["2020-01-29", "2020-01-30", "2020-01-31", "2020-02-03"])
    clock = mark_clock(dates)
    front = pd.DataFrame(
        {"instrument_id": [7, 7, 7, 7], "symbol": ["A", "A", "A", "B"]}, index=dates
    )
    bars = pd.DataFrame(
        {
            "ts": clock.take([0, 1, 1, 1, 2, 3]) - pd.to_timedelta([1, 2, 1, 0, 61, 1], unit="min"),
            "session_date": dates.take([0, 1, 1, 1, 2, 3]),
            "instrument_id": [7] * 6,
            "symbol": ["A", "A", "B", "A", "A", "B"],
            "is_front": [True, True, False, True, True, True],
        }
    )
    plan, ends, _ = make_mark_plan(bars, dates, front)
    require(plan.clock.equals(clock[[0, 1, 3]]), "Incorrect C1 marked-session roster")
    np.testing.assert_array_equal(plan.outgoing, [0, 1, 5])
    np.testing.assert_array_equal(plan.incoming, [0, 2, 5])
    np.testing.assert_array_equal(plan.rolls, [False, True, False])
    prices = np.tile(np.array([[100.0, 101.0, 200.0, 1_000.0, 120.0, 202.0]]).T, (1, 4))
    np.testing.assert_allclose(prices_to_bp(prices, plan, 2.0), [0.0, 50.0, 50.0])
    check_price_causality(prices, ends, plan, clock, 2.0)


def assert_publication_fixture() -> None:
    """Test strict publication cutoff and a late publication for an older trade date."""
    dates = pd.DatetimeIndex(["2020-02-28", "2020-03-31"])
    clock = mark_clock(dates)
    require(list(clock.hour) == [20, 19], "Wrong daylight-saving conversion")
    cme = pd.DataFrame(
        {
            "root": ["CL"] * 4,
            "trade_date": pd.DatetimeIndex(
                ["2020-02-26", "2020-02-25", "2020-02-27", "2020-03-30"]
            ),
            "available_at": clock.take([0, 0, 0, 1]) - pd.to_timedelta([60, 5, 0, 1], unit="min"),
            "open_interest": [80, 999, 100, 125],
        }
    )
    np.testing.assert_array_equal(cme_asof(cme, clock)["CL"], [80, 125])


def main() -> None:
    """Run, verify and write the private-input-safe round-one artifacts."""
    assert_known_answers()
    toolkit = skill_metrics()
    dev, val, windows = read_windows()
    manifest = cast(ExtractManifest, coi1.manifest())
    require(
        manifest["span"] == [windows["development"][0], windows["holdout"][0]],
        "COI-1 extract dates disagree with registration",
    )
    inputs = read_inputs(manifest, val.stop)
    sessions, decisions = read_clock(inputs.cftc, val.stop)
    traded = decisions[dev.select(decisions) | val.select(decisions)]
    dev_clock = traded[dev.select(traded)]
    features = build_features(inputs, decisions, traded[0])
    causal = check_information_causality(inputs, decisions, traded, features)
    markets, market_audit = load_markets(sessions, traded, val.stop, manifest["counts"])
    try:
        cost = desk_cost.load(coi1.study_dir() / "desk_cost.toml")
        costs_bp = {root: cost[root].order_cost_bp(desk_cost.DECISION_K) for root in DURATION}
    except FileNotFoundError, ValueError, KeyError:
        msg = "Desk cost could not be loaded or used at the registered order size"
        raise ValueError(msg) from None
    books = registered_books(features, markets, traded, dev, costs_bp)
    samples = {
        candidate_id: {
            sample.name: analyze_months(
                book.loc[sample.select(pd.DatetimeIndex(book.index))], toolkit
            )
            for sample in (
                (dev, val)
                if candidate_id
                in {H1.candidate_id, STATIC.candidate_id, COMMODITY_RETURN.candidate_id}
                else (dev,)
            )
        }
        for candidate_id, book in books.items()
    }
    h1 = books[H1.candidate_id]
    h1_summary = samples[H1.candidate_id]
    dev_net = h1_summary[dev.name]["desk_net"]
    val_net = h1_summary[val.name]["desk_net"]
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result = {
        "study": "COI-1",
        "run_id": RUN_ID,
        "code_sha256": code,
        "extract_manifest_sha256": hashlib.sha256(
            (coi1.study_dir() / "MANIFEST.json").read_bytes()
        ).hexdigest(),
        "windows_by_decision_date": windows,
        "decision_cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "decision_dv01_usd": DV01_USD,
        "n_variants_evaluated": 1 + len(SECONDARY),
        "n_benchmarks": 2,
        "h1": h1_summary,
        "h1_monthly": h1_month_rows(h1, features.z["cftc"]),
        "benchmarks": {
            candidate.candidate_id: samples[candidate.candidate_id]
            for candidate in (STATIC, COMMODITY_RETURN)
        },
        "h1_minus_commodity_return": {
            sample.name: benchmark_difference(
                h1.loc[sample.select(traded)],
                books[COMMODITY_RETURN.candidate_id].loc[sample.select(traded)],
                toolkit,
            )
            for sample in (dev, val)
        },
        "secondary_tests": secondary_tests(samples, toolkit),
        "deflated_sharpe": deflated_sharpe(books, dev_clock, toolkit),
        "diagnostics": {
            sample.name: market_diagnostics(features, h1, traded[sample.select(traded)])
            for sample in (dev, val)
        },
        "coverage": market_audit,
        "causality": {"information": causal, "known_answer_checks": "passed"},
        "kill_criteria": kill_criteria(dev_net, val_net),
    }
    trials = trial_rows(samples, code)
    require(len(trials) == 2 * (3 * 2 + len(SECONDARY)), "Incomplete registered trial ledger")
    result_body = json.dumps(result, allow_nan=False, indent=2, sort_keys=True) + "\n"
    trials_body = "".join(json.dumps(row, allow_nan=False, sort_keys=True) + "\n" for row in trials)
    (HERE / "results.json").write_text(result_body)
    (HERE / "trials.jsonl").write_text(trials_body)


if __name__ == "__main__":
    main()
