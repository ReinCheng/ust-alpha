"""Reproduce the fixed CTA-1, CVX-1 and RPV-1 development screens."""

import hashlib
import json
import math
import os
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from statsmodels.stats.sandwich_covariance import S_hac_simple

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent
RUN_ID = "codex-l0b1-20261206"
COST_ID = "desk-v1"
DEVELOPMENT_START = date(2010, 6, 7)
DEVELOPMENT_STOP = date(2019, 1, 1)
VALIDATION_YEARS = 5
NY = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
SUBPERIODS = {"2010-12": (2010, 2012), "2013-15": (2013, 2015), "2016-18": (2016, 2018)}
# Duration proxies and fixed hypotheses in ../batch_2026-12-06.md.
DURATION = {"ZN": 6.3, "ZF": 4.1, "ZB": 15.5}
BAR_COLUMNS = ["ts", "session_date", "instrument_id", "symbol", "close"]
ROLL_COLUMNS = ["root", "session_date", "front_id", "front_symbol"]
GATE_LABELS = {
    "net_t_ge_2": "net Newey-West t ≥ 2.0",
    "sign_in_two_subperiods": "same net sign in at least two sub-periods",
    "gross_ge_3x_desk_round_trip": "gross at least three times the desk round trip",
    "validation_mde_le_development_net": "validation MDE ≤ development net mean",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Hold:
    """Entry and exit offsets in marked sessions, and sign relative to H1."""

    end: int
    start: int = 0
    sign: int = 1


CTA_HOLDS = {"H1": Hold(end=1), "S1": Hold(start=1, end=10, sign=-1)}
CVX_HOLDS = {"H1": Hold(end=3), "S1": Hold(end=1), "S2": Hold(end=5)}
RPV_HOLDS = {"H1": Hold(end=5), "S1": Hold(start=5, end=15)}


def _require(frame: pd.DataFrame, columns: list[str], label: str) -> None:
    missing = set(columns).difference(frame.columns)
    if frame.empty or missing:
        raise ValueError(
            f"{label} must contain rows and columns {columns}. Missing {sorted(missing)}"
        )


def daily_marks(bars: pd.DataFrame, rolls: pd.DataFrame) -> pd.DataFrame:
    """Select one front-contract close per session under PROCESS 2b.

    Args:
        bars: One root's minute bars with UTC start timestamps and closes in price points.
        rolls: The same root's session calendar with front instrument IDs and symbols.

    Returns:
        UTC 15:00 decision timestamps indexed to each session's close and bar end.
        Sessions without an eligible bar retain a missing close. The segment changes
        on every dated front switch, even if the switch session lacks a mark.
    """
    _require(bars, BAR_COLUMNS, "bars")
    _require(rolls, ROLL_COLUMNS[1:], "rolls")
    calendar = (
        rolls.assign(session_date=pd.to_datetime(rolls["session_date"]))
        .set_index("session_date")
        .sort_index()
    )
    if not calendar.index.is_unique or calendar.index.hasnans:
        raise ValueError("Roll calendar needs unique, nonmissing session dates")
    if calendar[["front_id", "front_symbol"]].isna().any().any():
        raise ValueError("Roll calendar has missing front contracts")
    switched = calendar["front_id"].ne(calendar["front_id"].shift()) | calendar["front_symbol"].ne(
        calendar["front_symbol"].shift()
    )
    sessions = pd.DatetimeIndex(calendar.index)
    mark_ts = (sessions + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")

    starts = pd.DatetimeIndex(bars["ts"])
    ends = starts + MINUTE
    session_rows = sessions.get_indexer(pd.DatetimeIndex(bars["session_date"]))
    if str(starts.tz) != "UTC" or starts.hasnans or (session_rows < 0).any():
        raise ValueError("Bars need UTC minute starts and dates in the roll calendar")
    cutoff = mark_ts.take(session_rows)
    eligible = (starts >= cutoff - pd.Timedelta(hours=1)) & (ends <= cutoff)
    rows = session_rows[eligible]
    afternoon = bars.loc[eligible, ["instrument_id", "symbol", "close"]].assign(
        session_date=sessions.take(rows), bar_end_ts=ends[eligible]
    )
    front = afternoon.merge(
        calendar[["front_id", "front_symbol"]], left_on="session_date", right_index=True
    )
    front = front.loc[
        front["instrument_id"].eq(front["front_id"]) & front["symbol"].eq(front["front_symbol"])
    ]
    if front.duplicated(["session_date", "bar_end_ts"]).any():
        raise ValueError("Duplicate front-contract minute bars in the mark window")
    last = (
        front.sort_values("bar_end_ts")
        .drop_duplicates("session_date", keep="last")
        .set_index("session_date")[["close", "bar_end_ts"]]
    )
    closes = last["close"].to_numpy(dtype=float)
    if last.empty or not (np.isfinite(closes) & (closes > 0)).all():
        raise ValueError("Expected finite positive closes for the selected marks")
    marked = calendar.assign(segment=switched.cumsum()).join(last)
    marked.index = mark_ts.rename("mark_ts")
    return marked


def _same_contract_day(marks: pd.DataFrame) -> pd.Series[bool]:
    return marks["segment"].eq(marks["segment"].shift())


def _marked_prices(marks: pd.DataFrame) -> pd.Series[float]:
    _require(marks, ["close", "segment"], "available daily marks")
    clock = marks.index
    if (
        not isinstance(clock, pd.DatetimeIndex)
        or str(clock.tz) != "UTC"
        or not clock.is_monotonic_increasing
        or not clock.is_unique
    ):
        raise ValueError("Daily marks must have unique and increasing UTC timestamps")
    prices = marks["close"]
    points = prices.to_numpy(dtype=float)
    if not (np.isfinite(points) & (points > 0)).all() or marks["segment"].isna().any():
        raise ValueError("Daily marks must have positive prices and known contract segments")
    return prices


def _adjusted_close(marks: pd.DataFrame) -> pd.Series[float]:
    # The front-only extract has no bridge price. Carry the adjusted level over
    # the switch and accumulate only observed same-contract point changes.
    prices = _marked_prices(marks)
    points = prices.diff().where(_same_contract_day(marks))
    return points.fillna(0.0).cumsum() + float(prices.iloc[0])


def _first_in_window(
    condition: pd.Series[bool], known: pd.Series[bool], days: int
) -> pd.Series[bool]:
    flags = condition.where(known).astype(float)
    previous = flags.shift().rolling(days - 1).sum()
    return condition & known & previous.eq(0)


def _score_hold(
    marks: pd.DataFrame,
    positions: pd.Series[float],
    hold: Hold,
    duration: float,
    round_trip_bp: float,
) -> pd.DataFrame:
    events = positions.index
    times = marks.index.to_series()
    entry_ts = times.shift(-hold.start).loc[events]
    exit_ts = times.shift(-hold.end).loc[events]
    entry_segment = marks["segment"].shift(-hold.start).loc[events]
    exit_segment = marks["segment"].shift(-hold.end).loc[events]
    same_contract = entry_segment.eq(exit_segment)
    status = np.select([exit_ts.isna(), ~same_contract], ["right_edge", "roll"], default="scored")
    entry_price = marks["close"].shift(-hold.start).loc[events]
    exit_price = marks["close"].shift(-hold.end).loc[events]
    side = positions * hold.sign
    gross_bp = side * (exit_price.div(entry_price).where(same_contract) - 1) * 10_000 / duration
    return pd.DataFrame(
        {
            "position": side,
            "entry_ts": entry_ts,
            "exit_ts": exit_ts,
            "status": status,
            "gross_bp": gross_bp,
            "net_bp": gross_bp - round_trip_bp,
        },
        index=events.rename("event_ts"),
    )


def _ledger(
    marks: pd.DataFrame,
    signal: pd.Series[float],
    holds: Mapping[str, Hold],
    duration: float,
    round_trip_bp: float,
) -> pd.DataFrame:
    positions = signal.loc[signal.ne(0)]
    return pd.concat(
        [
            _score_hold(marks, positions, hold, duration, round_trip_bp).assign(variant=variant)
            for variant, hold in holds.items()
        ]
    )


def cta_1(marks: pd.DataFrame, duration: float, round_trip_bp: float) -> pd.DataFrame:
    """Return the CTA flip trade ledger for one root, including skipped holds.

    Args:
        marks: Available daily marks from `daily_marks`, ordered by UTC decision timestamp.
        duration: The card's price-return-to-yield-bp duration proxy.
        round_trip_bp: Two desk orders in yield bp for USD 3k DV01.

    Returns:
        Positions known at each flip mark, and outcomes in signed yield bp per trade.
    """
    close = _adjusted_close(marks)
    signs = [np.sign(close.diff(days).to_numpy(dtype=float)) for days in (21, 63, 252)]
    trend = pd.Series(np.sign(np.sum(signs, axis=0)), index=marks.index)
    flip = trend.notna() & trend.shift().notna() & trend.ne(trend.shift())
    return _ledger(marks, trend.where(flip, 0), CTA_HOLDS, duration, round_trip_bp)


def cvx_1(marks: pd.DataFrame, duration: float, round_trip_bp: float) -> pd.DataFrame:
    """Return the convexity extreme ledger for ordered ZN marks.

    Args:
        marks: Available daily marks from `daily_marks`, indexed by UTC decision timestamp.
        duration: The card's price-return-to-yield-bp duration proxy.
        round_trip_bp: Two desk orders in yield bp for USD 3k DV01.

    Returns:
        Positions known at each record mark, and outcomes in signed yield bp per trade.
    """
    close = _adjusted_close(marks)
    prior = close.shift().rolling(252)
    low, high = prior.min(), prior.max()
    # With a fixed duration, a record price high is a record proxy-yield low.
    long, short = close.gt(high), close.lt(low)
    event = _first_in_window(long | short, low.notna(), 10)
    position = (long.astype(float) - short.astype(float)).where(event, 0.0)
    return _ledger(marks, position, CVX_HOLDS, duration, round_trip_bp)


def rpv_1(marks: pd.DataFrame, duration: float, round_trip_bp: float) -> pd.DataFrame:
    """Return the volatility-target ledger for ordered ZN marks.

    Args:
        marks: Available daily marks from `daily_marks`, indexed by UTC decision timestamp.
        duration: The card's price-return-to-yield-bp duration proxy.
        round_trip_bp: Two desk orders in yield bp for USD 3k DV01.

    Returns:
        Short positions known at each jump mark, and outcomes in signed yield bp per trade.
    """
    prices = _marked_prices(marks)
    daily_bp = (prices.pct_change() * 10_000 / duration).where(_same_contract_day(marks))
    vol_bp = daily_bp.rolling(20, min_periods=2).std().where(np.arange(len(marks)) >= 20)
    threshold_bp = vol_bp.shift().rolling(250).quantile(0.8)
    known = threshold_bp.notna() & vol_bp.notna()
    above = vol_bp.gt(threshold_bp)
    crossing = above & ~above.shift(fill_value=False)
    event = _first_in_window(crossing, known & known.shift(fill_value=False), 20)
    return _ledger(marks, -event.astype(float), RPV_HOLDS, duration, round_trip_bp)


@dataclass(frozen=True, slots=True, kw_only=True)
class Card:
    """A fixed card and its Day-0 annual event forecast."""

    title: str
    run: Callable[[pd.DataFrame, float, float], pd.DataFrame]
    holds: Mapping[str, Hold]
    annual_events: int
    description: str
    roots: tuple[str, ...] = ("ZN",)


CARDS = {
    "CTA-1": Card(
        title="Trend-follower signal flips",
        run=cta_1,
        holds=CTA_HOLDS,
        annual_events=15,
        description="ZF and ZB each use their own trend flips. S1 trades the reversal from "
        "+1 to +10, covering returns ending at +2 through +10.",
        roots=("ZN", "ZF", "ZB"),
    ),
    "CVX-1": Card(
        title="Mortgage convexity hedging",
        run=cvx_1,
        holds=CVX_HOLDS,
        annual_events=20,
        description="The first strict record requires nine prior marks without either kind "
        "of record. S1 and S2 use one- and five-session holds.",
    ),
    "RPV-1": Card(
        title="Volatility-target de-risking",
        run=rpv_1,
        holds=RPV_HOLDS,
        annual_events=8,
        description="The first upward volatility crossing requires 19 prior marks without "
        "a crossing. S1 stays short from +5 to +15, covering returns ending at +6 through +15.",
    ),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Estimate:
    """Mean estimate with yield-bp standard error on the marked-session clock."""

    n: int
    mean_bp: float | None = None
    sd_bp: float | None = None
    se_bp: float | None = None

    @property
    def t(self) -> float | None:
        """Return the Newey-West t-statistic, when defined."""
        return self.mean_bp / self.se_bp if self.mean_bp is not None and self.se_bp else None

    @property
    def n_eff(self) -> float | None:
        """Return the variance-ratio effective trade count, capped at observed N."""
        if self.sd_bp and self.se_bp:
            return min(float(self.n), (self.sd_bp / self.se_bp) ** 2)
        return None


def _estimate(values_bp: pd.Series[float], lag: int) -> Estimate:
    # Non-event days contribute zero to the centered estimating equation. They
    # affect session spacing, while N and the mean use scored events only.
    n = int(values_bp.count())
    if n == 0:
        return Estimate(n=0)
    mean_bp = float(values_bp.mean())
    if n == 1:
        return Estimate(n=n, mean_bp=mean_bp)
    residuals = values_bp.sub(mean_bp).fillna(0.0).to_numpy(dtype=float)
    hac = float(S_hac_simple(residuals, nlags=lag)[0, 0])
    return Estimate(
        n=n,
        mean_bp=mean_bp,
        sd_bp=float(values_bp.std()),
        se_bp=math.sqrt(max(0.0, hac) / (n * (n - 1))),
    )


class Performance(TypedDict):
    """Aggregate performance of scored trades in a window."""

    n: int
    n_eff: float | None
    mean_gross_bp: float | None
    mean_net_bp: float | None
    sd_net_bp: float | None
    nw_t: float | None
    hit_rate: float | None


class Impulse(TypedDict):
    """Gross event-aligned mean and pointwise 95% band at one horizon."""

    n: int
    n_events: int
    n_skipped_roll: int
    n_skipped_right_edge: int
    mean_gross_bp: float | None
    lower_95_bp: float | None
    upper_95_bp: float | None


class Variant(Performance):
    """Public aggregate results of one declared hold in one root."""

    entry_offset_sessions: int
    exit_offset_sessions: int
    nw_lag_sessions: int
    n_events: int
    n_skipped_roll: int
    n_skipped_right_edge: int
    subperiods: dict[str, Performance]
    matching_subperiods: int
    largest_single_day_share: float | None
    expected_validation_n: int
    expected_validation_n_eff: float | None
    validation_mde_bp: float | None
    impulse: dict[str, Impulse]
    gates: dict[str, bool]


def _performance(trades: pd.DataFrame, clock: pd.DatetimeIndex, lag: int) -> Performance:
    net_bp = trades["net_bp"].reindex(clock)
    scored = net_bp.dropna()
    estimate = _estimate(net_bp, lag)
    return {
        "n": estimate.n,
        "n_eff": estimate.n_eff,
        "mean_gross_bp": float(trades["gross_bp"].mean()) if estimate.n else None,
        "mean_net_bp": estimate.mean_bp,
        "sd_net_bp": estimate.sd_bp,
        "nw_t": estimate.t,
        "hit_rate": float(scored.gt(0).mean()) if estimate.n else None,
    }


def _impulse(
    marks: pd.DataFrame, positions: pd.Series[float], duration: float
) -> dict[str, Impulse]:
    clock = pd.DatetimeIndex(marks.index)
    path: dict[str, Impulse] = {}
    for horizon in range(11):
        frame = _score_hold(marks, positions, Hold(end=horizon), duration, 0)
        fit = _estimate(frame["gross_bp"].reindex(clock), horizon)
        mean = fit.mean_bp
        band = 1.959963984540054 * fit.se_bp if fit.se_bp is not None else None
        path[str(horizon)] = {
            "n": fit.n,
            "n_events": len(frame),
            "n_skipped_roll": int(frame["status"].eq("roll").sum()),
            "n_skipped_right_edge": int(frame["status"].eq("right_edge").sum()),
            "mean_gross_bp": mean,
            "lower_95_bp": mean - band if mean is not None and band is not None else None,
            "upper_95_bp": mean + band if mean is not None and band is not None else None,
        }
    return path


def _summarize(
    marks: pd.DataFrame,
    trades: pd.DataFrame,
    hold: Hold,
    *,
    duration: float,
    round_trip_bp: float,
    expected_n: int,
) -> Variant:
    clock = pd.DatetimeIndex(marks.index)
    years = clock.tz_convert(NY).year
    event_years = pd.DatetimeIndex(trades.index).tz_convert(NY).year
    lag = hold.end - hold.start
    perf = _performance(trades, clock, lag)
    parts = {
        label: _performance(
            trades.loc[(event_years >= first) & (event_years <= last)],
            clock[(years >= first) & (years <= last)],
            lag,
        )
        for label, (first, last) in SUBPERIODS.items()
    }
    mean_net_bp, mean_gross_bp, nw_t = perf["mean_net_bp"], perf["mean_gross_bp"], perf["nw_t"]
    matching = sum(
        part_mean * mean_net_bp > 0
        for part in parts.values()
        if (part_mean := part["mean_net_bp"]) is not None and mean_net_bp is not None
    )
    n_eff, sd_bp = perf["n_eff"], perf["sd_net_bp"]
    validation_n_eff = expected_n * n_eff / perf["n"] if n_eff is not None else None
    mde_bp = 2.0 * sd_bp / math.sqrt(validation_n_eff) if validation_n_eff and sd_bp else None
    daily_net_bp = trades["net_bp"].dropna().groupby(level=0).sum()
    total_bp = float(daily_net_bp.sum())
    share = float(daily_net_bp.abs().max()) / abs(total_bp) if total_bp else None
    return {
        **perf,
        "entry_offset_sessions": hold.start,
        "exit_offset_sessions": hold.end,
        "nw_lag_sessions": lag,
        "n_events": len(trades),
        "n_skipped_roll": int(trades["status"].eq("roll").sum()),
        "n_skipped_right_edge": int(trades["status"].eq("right_edge").sum()),
        "subperiods": parts,
        "matching_subperiods": matching,
        "largest_single_day_share": share,
        "expected_validation_n": expected_n,
        "expected_validation_n_eff": validation_n_eff,
        "validation_mde_bp": mde_bp,
        "impulse": _impulse(marks, trades["position"], duration),
        "gates": {
            "net_t_ge_2": nw_t is not None and nw_t >= 2.0,
            "sign_in_two_subperiods": matching >= 2,
            "gross_ge_3x_desk_round_trip": mean_gross_bp is not None
            and mean_gross_bp >= 3 * round_trip_bp,
            "validation_mde_le_development_net": mde_bp is not None
            and mean_net_bp is not None
            and mde_bp <= mean_net_bp,
        },
    }


class Coverage(TypedDict):
    """Calendar and mark coverage counts for one root."""

    n_sessions: int
    n_marks: int
    n_fallback_marks: int
    n_missing_marks: int
    n_skipped_roll_returns: int


class CardResult(TypedDict):
    """The primary verdict and all declared readouts."""

    verdict: str
    failed_rules: list[str]
    variants: dict[str, dict[str, Variant]]


class Trial(TypedDict):
    """One aggregate metric under the PROCESS 5 trial schema."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | int | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def _unit(key: str, gate: bool) -> str:
    if gate:
        return "pass (1) or fail (0)"
    if key.endswith("_bp"):
        return "yield bp per trade"
    if key.endswith("_sessions") and key != "n_sessions":
        return "marked sessions"
    if key.endswith("n_eff"):
        return "effective trades"
    if key in {"hit_rate", "largest_single_day_share"}:
        return "fraction"
    return "t-statistic" if key == "nw_t" else "count"


def _trial_rows(
    metrics: Mapping[str, object], candidate: str, prefix: str, code: str, n_obs: int
) -> Iterator[Trial]:
    n = metrics.get("n", n_obs)
    if not isinstance(n, int):
        raise TypeError("Trial observation count must be an integer")
    for name, value in metrics.items():
        metric = f"{prefix}/{name}"
        if isinstance(value, dict):
            yield from _trial_rows(value, candidate, metric, code, n)
        elif value is None or isinstance(value, (int, float)):
            gate = isinstance(value, bool)
            failed = value is None or value is False
            yield {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": "development",
                "metric": metric,
                "value": int(value) if isinstance(value, bool) else value,
                "unit": _unit(name, gate),
                "n_obs": n,
                "cost_id": COST_ID,
                "code": code,
                "status": "failed" if failed else "ok",
                "note": "Undefined on this sample." if value is None else GATE_LABELS.get(name, ""),
            }


def _read_marks(extract: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Coverage]]:
    manifest = json.loads((extract / "MANIFEST.json").read_text())
    if manifest["span"] != [DEVELOPMENT_START.isoformat(), DEVELOPMENT_STOP.isoformat()]:
        raise ValueError("Expected the frozen L0 batch 1 development span")
    rolls = pd.read_parquet(
        extract / "rolls.parquet",
        columns=ROLL_COLUMNS,
        filters=[
            ("root", "in", list(DURATION)),
            ("session_date", ">=", pd.Timestamp(DEVELOPMENT_START)),
            ("session_date", "<", pd.Timestamp(DEVELOPMENT_STOP)),
        ],
    )
    marks_by_root: dict[str, pd.DataFrame] = {}
    coverage: dict[str, Coverage] = {}
    for root in DURATION:
        bars = pd.read_parquet(
            extract / "bars_1m" / f"root={root}" / "part.parquet",
            columns=BAR_COLUMNS,
            filters=[
                ("session_date", ">=", DEVELOPMENT_START),
                ("session_date", "<", DEVELOPMENT_STOP),
            ],
        )
        calendar = daily_marks(bars, rolls.loc[rolls["root"].eq(root)])
        marks = calendar.dropna(subset=["close"])
        marks_by_root[root] = marks
        coverage[root] = {
            "n_sessions": len(calendar),
            "n_marks": len(marks),
            "n_fallback_marks": int(marks["bar_end_ts"].ne(marks.index.to_series()).sum()),
            "n_missing_marks": len(calendar) - len(marks),
            "n_skipped_roll_returns": int((~_same_contract_day(marks)).iloc[1:].sum()),
        }
    return marks_by_root, coverage


def _display(value: float | None, *, percent: bool = False) -> str:
    if value is None:
        return "—"
    return f"{value:.1%}" if percent else f"{value:.2f}"


def _report(results: Mapping[str, CardResult]) -> str:
    lines = [
        "# L0 batch screen 1",
        "",
        "Development spans 2010-06-07 through 2018-12-31. The screen uses desk-v1 at "
        "USD 3k DV01 and a single round trip for each scored hold. The ZN H1 row decides "
        "each card. [Fixed cards](../batch_2026-12-06.md)",
        "",
        "The 15:00 New York mark uses the 14:59 bar close or the last close in the preceding "
        "hour. Sessions without a mark are skipped. The front-only extract has no same-contract "
        "roll bridge. Adjusted price levels carry forward across the switch, volatility omits "
        "the unavailable return within its 20-mark window, and holds spanning a switch are "
        "excluded. Entries and exits use the stipulated marks. "
        "[Daily mark conventions](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-"
        "from-the-tsm-1-hlw-1-and-ann-1-reviews)",
        "",
        "Newey-West uses Bartlett weights with the hold length in marked sessions. Impulse "
        "bands are pointwise and gross from the event in each row's trade direction. The "
        "validation MDE uses five years at the card's forecast event rate, scaled by development "
        "N_eff/N, and is compared with the development net mean. The CVX-1 and RPV-1 power "
        "estimates assume higher event rates than observed in development. The sub-period gate "
        "compares net signs with the full development net sign. The largest single-day share "
        "divides the largest absolute entry-day net total by the absolute sample net total. "
        "[Aggregates and skip counts](results.json)",
        "",
    ]
    for name, result in results.items():
        card = CARDS[name]
        failed = [GATE_LABELS[key] for key in result["failed_rules"]]
        verdict = f"**{result['verdict']}**."
        if failed:
            verdict += f" Failed rules were {' and '.join(failed)}."
        lines.extend(
            [
                f"## {name} {card.title}",
                "",
                verdict,
                "",
                card.description,
                "",
                "| Hold | Root | N | N_eff | Gross bp | Net bp | NW t | Hit rate | "
                "Validation MDE bp |",
                "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for variant, roots in result["variants"].items():
            lines.extend(
                f"| {variant} | {root} | {r['n']} | {_display(r['n_eff'])} | "
                f"{_display(r['mean_gross_bp'])} | {_display(r['mean_net_bp'])} | "
                f"{_display(r['nw_t'])} | {_display(r['hit_rate'], percent=True)} | "
                f"{_display(r['validation_mde_bp'])} |"
                for root, r in roots.items()
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    """Read the frozen extract and write only the three aggregate artifacts beside this script."""
    extract = Path(os.environ["USTALPHA_DATA_DIR"])
    marks_by_root, coverage = _read_marks(extract)
    costs = desk_cost.parse((extract / "desk_cost.toml").read_text())
    round_trips_bp = {root: costs[root].round_trip_bp(desk_cost.DECISION_K) for root in DURATION}
    results: dict[str, CardResult] = {}
    trials: list[Trial] = []
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    for card_id, card in CARDS.items():
        variants: dict[str, dict[str, Variant]] = {name: {} for name in card.holds}
        expected_n = card.annual_events * VALIDATION_YEARS
        for root in card.roots:
            marks = marks_by_root[root]
            duration, rt_bp = DURATION[root], round_trips_bp[root]
            ledger = card.run(marks, duration, rt_bp)
            for name, hold in card.holds.items():
                trades = ledger.loc[ledger["variant"].eq(name)]
                summary = _summarize(
                    marks,
                    trades,
                    hold,
                    duration=duration,
                    round_trip_bp=rt_bp,
                    expected_n=expected_n,
                )
                variants[name][root] = summary
                trials.extend(_trial_rows(summary, f"{card_id}/{name}", root, code, summary["n"]))
        failed = [rule for rule, passed in variants["H1"]["ZN"]["gates"].items() if not passed]
        results[card_id] = {
            "verdict": "stops at L0" if failed else "passes to L1",
            "failed_rules": failed,
            "variants": variants,
        }
    for root, counts in coverage.items():
        trials.extend(
            _trial_rows(counts, "CTA-1/H1", f"{root}/coverage", code, counts["n_sessions"])
        )
    payload = {
        "run_id": RUN_ID,
        "sample": "development",
        "cost_id": COST_ID,
        "coverage_by_root": coverage,
        "cards": results,
    }
    (HERE / "results.json").write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    (HERE / "REPORT.md").write_text(_report(results))
    (HERE / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    )


if __name__ == "__main__":
    main()
