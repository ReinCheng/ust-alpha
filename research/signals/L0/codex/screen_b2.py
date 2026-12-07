"""Run the frozen FTQ-1 and CUST-1 development screens and write aggregate results."""

import hashlib
import json
import math
import os
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from statsmodels.stats.sandwich_covariance import S_hac_simple

from ustalpha.eval import desk_cost

DEV_START = date(2010, 6, 7)
DEV_STOP = date(2019, 1, 1)
VALIDATION_YEARS = 5
NY = ZoneInfo("America/New_York")
ZN_DURATION = 6.3
RUN_ID = "codex-r0-20261206"
COST_ID = "desk-v1"
SUBPERIODS = (("2010-12", 2010, 2013), ("2013-15", 2013, 2016), ("2016-18", 2016, 2019))
PATH_SESSIONS = range(11)
GATE_LABELS = {
    "net_t_ge_2": "net Newey-West t of at least 2.0",
    "same_sign_2_of_3": "positive net means in at least two sub-periods",
    "gross_ge_3x_round_trip": "gross mean of at least three desk round trips",
    "validation_mde_le_dev_mean": "validation MDE at or below the development net mean",
}


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """Per-trade statistics in yield bp on a session-spaced Newey-West grid."""

    n: int
    n_eff: float | None
    gross_bp_per_trade: float | None
    net_bp_per_trade: float | None
    sd_net_bp: float | None
    gross_nw_t: float | None
    nw_t: float | None
    hit_rate_net: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PathPoint:
    """Cumulative gross yield-bp response and pointwise 95% band at one offset."""

    n: int
    mean_bp: float | None
    lo_bp: float | None
    hi_bp: float | None
    skipped_roll: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateResult:
    """Development summaries, power projection and rule outcomes for one declared leg."""

    hold_sessions: int
    summary: Summary
    subperiods: dict[str, Summary]
    impulse_path: dict[str, PathPoint]
    gross_over_round_trip: float | None
    largest_day_share_net: float | None
    expected_validation_n: float
    expected_validation_n_eff: float | None
    validation_mde_bp: float | None
    positive_subperiods: int
    events: int
    skipped_roll: int
    skipped_missing_mark: int
    skipped_window_end: int
    rules: dict[str, bool]


class Trial(TypedDict):
    """One metric for the repository's structured trial log."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def _clock(dates: pd.Index | pd.Series, clock: time) -> pd.DatetimeIndex:
    local = pd.DatetimeIndex(dates) + pd.Timedelta(hours=clock.hour, minutes=clock.minute)
    return local.tz_localize(NY).tz_convert(UTC)


def _front_marks(
    bars: pd.DataFrame, rolls: pd.DataFrame, root: str, hours: tuple[int, ...]
) -> pd.DataFrame:
    ids = ["front_id", "front_symbol"]
    front = rolls.loc[rolls["root"].eq(root), ["session_date", *ids]].assign(
        session_date=lambda f: pd.to_datetime(f["session_date"]).dt.normalize()
    )
    front = front.set_index("session_date").sort_index()
    if front.empty or front.index.has_duplicates or front[ids].isna().any(axis=None):
        raise ValueError(f"{root} needs a complete, unique front-contract calendar")
    if bars.empty or bars["ts"].dt.tz is None:
        raise ValueError(f"{root} needs nonempty timezone-aware minute bars")
    segment = front[ids].ne(front[ids].shift()).any(axis="columns").cumsum()
    marks = front.assign(segment=segment, session_no=np.arange(len(front)))
    ts_local = bars["ts"].dt.tz_convert(NY)
    minute = ts_local.dt.hour * 60 + ts_local.dt.minute
    for hour in hours:
        # The timestamp is the start of the minute. C1 allows a fallback only at 15:00.
        last_minute = hour * 60 - 1
        first_minute = 14 * 60 if hour == 15 else last_minute
        sample = bars.loc[
            minute.between(first_minute, last_minute),
            ["ts", "session_date", "instrument_id", "symbol", "close"],
        ].assign(session_date=lambda f: pd.to_datetime(f["session_date"]).dt.normalize())
        sample = sample.loc[
            sample["ts"].dt.tz_convert(NY).dt.date.eq(sample["session_date"].dt.date)
        ]
        if sample.duplicated(["session_date", "ts"]).any():
            raise ValueError(f"{root} has duplicate minute bars eligible for the {hour:02}:00 mark")
        last = sample.sort_values("ts").drop_duplicates("session_date", keep="last")
        last = last.set_index("session_date").join(front[ids])
        front_matches = last["instrument_id"].eq(last["front_id"]) & last["symbol"].eq(
            last["front_symbol"]
        )
        if not front_matches.all():
            raise ValueError(f"{root} bars and roll calendar disagree at the {hour:02}:00 mark")
        if not (np.isfinite(last["close"]) & last["close"].gt(0)).all():
            raise ValueError(f"{root} has an invalid {hour:02}:00 close")
        marks[f"close_{hour:02}"] = last["close"]
    return marks


def _yield_change_bp(start: pd.Series, finish: pd.Series) -> pd.Series:
    return -(finish / start - 1.0) * (10_000.0 / ZN_DURATION)


def _ftq_signal(aligned: pd.DataFrame) -> pd.DataFrame:
    es_roll = aligned["es_segment"].ne(aligned["es_segment"].shift())
    zn_roll = aligned["zn_segment"].ne(aligned["zn_segment"].shift())
    equity_ret = aligned["es_close"].pct_change(fill_method=None).mask(es_roll)
    zn_move = _yield_change_bp(aligned["zn_close"].shift(), aligned["zn_close"]).mask(zn_roll)
    baseline = (
        zn_move.abs()
        .groupby(aligned["zn_segment"])
        .transform(lambda moves: moves.shift().rolling(20).mean())
    )
    qualifies = equity_ret.lt(-0.015) & zn_move.lt(-1.5 * baseline)
    return pd.DataFrame(
        {
            "position": -qualifies.astype(int),
            "roll_pair": (es_roll | zn_roll) & aligned["zn_segment"].shift().notna(),
        },
        index=aligned.index,
    )


def _custody_signal(weekly_levels: pd.DataFrame) -> pd.Series:
    change = weekly_levels["holdings_usd_millions"].pct_change(periods=4, fill_method=None)
    prior = change.shift().rolling(156)
    return change.gt(prior.quantile(0.8)).astype(int) - change.lt(prior.quantile(0.2)).astype(int)


def _impulse(events: pd.DataFrame, marked: pd.DataFrame) -> pd.DataFrame:
    anchor = marked.reindex(events.index)
    columns: dict[str, pd.Series] = {}
    for offset in PATH_SESSIONS:
        endpoint = marked.shift(-offset).reindex(events.index)
        available = anchor["close"].notna() & endpoint["close"].notna()
        roll = available & anchor["segment"].ne(endpoint["segment"])
        move_bp = _yield_change_bp(anchor["close"], endpoint["close"])
        columns[f"path_{offset}_bp"] = (-events["position"] * move_bp).where(available & ~roll)
        columns[f"path_{offset}_roll"] = roll
    return pd.DataFrame(columns, index=events.index)


def _trade_rows(
    events: pd.DataFrame,
    marked_entry: pd.DataFrame,
    marked_exit: pd.DataFrame,
    *,
    entry_clock: time,
    exit_clock: time,
    cost_bp: float,
) -> pd.DataFrame:
    entry = marked_entry.reindex(events["entry_session"]).set_axis(events.index)
    exit_ = marked_exit.reindex(events["exit_session"]).set_axis(events.index)
    entry_ts = _clock(events["entry_session"], entry_clock)
    exit_ts = _clock(events["exit_session"], exit_clock)
    if (events["available_at"] >= entry_ts).any():
        raise ValueError("a signal must be available before the intended entry mark")
    window_end = events["exit_session"].isna() | events["exit_session"].ge(pd.Timestamp(DEV_STOP))
    missing = entry["close"].isna() | exit_["close"].isna()
    roll = entry["segment"].ne(exit_["segment"])
    status = np.select(
        [window_end, missing, roll], ["window_end", "missing_mark", "roll"], default="traded"
    )
    gross_bp = (-events["position"] * _yield_change_bp(entry["close"], exit_["close"])).where(
        status == "traded"
    )
    return events.assign(
        entry_ts=entry_ts,
        exit_ts=exit_ts,
        entry_no=entry["session_no"],
        status=status,
        gross_bp=gross_bp,
        net_bp=gross_bp - cost_bp,
    )


def ftq_ledger(
    es: pd.DataFrame, zn: pd.DataFrame, rolls: pd.DataFrame, round_trip_bp: float
) -> pd.DataFrame:
    """Return FTQ intent and realized outcomes in yield bp, using UTC minute starts.

    Feature returns use joint NY 15:00 marks and trailing ZN changes within the current contract.
    H1 enters at the next session's 07:00 mark. S1 enters that session at 15:00 for three marked
    sessions. The ledger retains the intended position when a later exit is unscorable.
    """
    eq = _front_marks(es, rolls, "ES", (15,))
    rates = _front_marks(zn, rolls, "ZN", (7, 15))
    am = rates.rename(columns={"close_07": "close"})
    pm = rates.rename(columns={"close_15": "close"}).dropna(subset=["close"])
    es_pm = eq[["close_15", "segment"]].rename(
        columns={"close_15": "es_close", "segment": "es_segment"}
    )
    zn_pm = pm[["close", "segment"]].rename(columns={"close": "zn_close", "segment": "zn_segment"})
    aligned = es_pm.join(zn_pm, how="inner").dropna(subset=["es_close"])
    signals = _ftq_signal(aligned)
    events = signals.loc[signals["position"].ne(0), ["position"]]
    events = events.assign(
        available_at=_clock(events.index, time(15)),
        event_no=rates["session_no"].reindex(events.index),
        entry_session=rates.index.to_series().shift(-1).reindex(events.index),
    )
    h1 = _trade_rows(
        events.assign(exit_session=events["entry_session"], hypothesis="H1"),
        am,
        pm,
        entry_clock=time(7),
        exit_clock=time(15),
        cost_bp=round_trip_bp,
    )
    s1_exit = pm.index.to_series().shift(-3).reindex(events["entry_session"]).set_axis(events.index)
    # A missing 15:00 entry is an absent mark, even if the marked-session exit can't be located.
    s1_exit = s1_exit.where(events["entry_session"].isin(pm.index), events["entry_session"])
    s1 = _trade_rows(
        events.assign(exit_session=s1_exit, hypothesis="S1"),
        pm,
        pm,
        entry_clock=time(15),
        exit_clock=time(15),
        cost_bp=round_trip_bp,
    )
    impulse = _impulse(events, pm)
    ledger = pd.concat([h1.join(impulse), s1.join(impulse)])
    ledger.attrs["signal_pairs_skipped_roll"] = int(signals["roll_pair"].sum())
    return ledger


def custody_ledger(
    custody: pd.DataFrame, zn: pd.DataFrame, rolls: pd.DataFrame, round_trip_bp: float
) -> pd.DataFrame:
    """Return weekly custody intent and outcomes in yield bp at exact Fri 07:00 NY marks.

    The frozen Wednesday level is available under the card's Thursday 16:30 NY clock. The
    quintiles use the previous 156 weekly changes. Long futures have position +1, shorts -1.
    """
    dates = pd.DatetimeIndex(pd.to_datetime(custody["observation_date"])).normalize()
    levels = pd.to_numeric(custody["WMTSECL1"], errors="raise")
    if dates.has_duplicates or not (dates.day_of_week == 2).all():
        raise ValueError("custody observations must have unique Wednesday dates")
    if not levels.gt(0).any() or not (np.isfinite(levels) & levels.ge(0)).all():
        raise ValueError(
            "the custody extract needs finite, nonnegative levels and positive coverage"
        )
    # Zero-filled history cannot supply the denominator or enter the quintile window.
    positive = levels.where(levels.gt(0))
    weekly = pd.DataFrame({"holdings_usd_millions": positive.to_numpy()}, index=dates)
    weekly = weekly.sort_index().asfreq("W-WED")
    wednesdays = pd.DatetimeIndex(weekly.index)
    available_at = _clock(wednesdays + pd.Timedelta(days=1), time(16, 30))
    friday = wednesdays + pd.Timedelta(days=2)
    positions = _custody_signal(weekly).set_axis(friday)
    in_dev = (friday >= pd.Timestamp(DEV_START)) & (friday < pd.Timestamp(DEV_STOP))
    am = _front_marks(zn, rolls, "ZN", (7,)).rename(columns={"close_07": "close"})
    events = pd.DataFrame(
        {
            "position": positions,
            "available_at": available_at,
            "event_no": am["session_no"].reindex(friday),
            "entry_session": friday,
            "exit_session": friday + pd.Timedelta(days=7),
            "hypothesis": np.where(positions.lt(0), "H1", "S1"),
        },
        index=friday,
    ).loc[in_dev & positions.ne(0)]
    ledger = _trade_rows(
        events, am, am, entry_clock=time(7), exit_clock=time(7), cost_bp=round_trip_bp
    )
    ledger = ledger.join(_impulse(events, am))
    ledger.attrs["zero_levels_masked"] = int(levels.eq(0).sum())
    return ledger


def _nw_se(values: pd.Series, session_no: pd.Series, lag: int) -> float | None:
    n = len(values)
    if n < 2:
        return None
    slots = session_no.to_numpy(dtype=np.int64)
    scores = np.bincount(slots - slots.min(), weights=values.to_numpy() - values.mean())
    covariance = float(S_hac_simple(scores[:, None], nlags=lag)[0, 0])
    return math.sqrt(max(covariance, 0.0)) / n


def _summary(trades: pd.DataFrame, lag: int) -> Summary:
    net = trades["net_bp"]
    n = len(net)
    se = _nw_se(net, trades["entry_no"], lag)
    sd = float(net.std()) if n > 1 else None
    net_mean = float(net.mean()) if n else None
    gross_mean = float(trades["gross_bp"].mean()) if n else None
    return Summary(
        n=n,
        n_eff=min(float(n), float(net.var(ddof=0)) / se**2) if se else None,
        gross_bp_per_trade=gross_mean,
        net_bp_per_trade=net_mean,
        sd_net_bp=sd,
        gross_nw_t=gross_mean / se if gross_mean is not None and se else None,
        nw_t=net_mean / se if net_mean is not None and se else None,
        hit_rate_net=float(net.gt(0).mean()) if n else None,
    )


def _path_point(events: pd.DataFrame, offset: int) -> PathPoint:
    values = events[f"path_{offset}_bp"].dropna()
    mean = float(values.mean()) if len(values) else None
    se = _nw_se(values, events.loc[values.index, "event_no"], offset)
    half_band = 0.0 if offset == 0 else (1.96 * se if se is not None else None)
    return PathPoint(
        n=len(values),
        mean_bp=mean,
        lo_bp=mean - half_band if mean is not None and half_band is not None else None,
        hi_bp=mean + half_band if mean is not None and half_band is not None else None,
        skipped_roll=int(events[f"path_{offset}_roll"].sum()),
    )


def _candidate(events: pd.DataFrame, lag: int, round_trip_bp: float) -> CandidateResult:
    trades = events.loc[events["status"].eq("traded")]
    summary = _summary(trades, lag)
    years = trades["entry_ts"].dt.tz_convert(NY).dt.year
    subs = {
        name: _summary(trades.loc[years.between(start, end, inclusive="left")], lag)
        for name, start, end in SUBPERIODS
    }
    positive = sum(
        sub.net_bp_per_trade is not None and sub.net_bp_per_trade > 0 for sub in subs.values()
    )
    dev_years = (DEV_STOP - DEV_START).days / 365.2425
    validation_scale = VALIDATION_YEARS / dev_years
    expected_n_eff = summary.n_eff * validation_scale if summary.n_eff else None
    sd = summary.sd_net_bp
    mde = 2.0 * sd / math.sqrt(expected_n_eff) if sd is not None and expected_n_eff else None
    daily = trades.groupby("entry_session")["net_bp"].sum()
    total = float(daily.sum())
    share = float((daily / total).max()) if total else None
    gross = summary.gross_bp_per_trade
    mean = summary.net_bp_per_trade
    return CandidateResult(
        hold_sessions=lag,
        summary=summary,
        subperiods=subs,
        impulse_path={str(offset): _path_point(events, offset) for offset in PATH_SESSIONS},
        gross_over_round_trip=(
            gross / round_trip_bp if gross is not None and round_trip_bp else None
        ),
        largest_day_share_net=share,
        expected_validation_n=summary.n * validation_scale,
        expected_validation_n_eff=expected_n_eff,
        validation_mde_bp=mde,
        positive_subperiods=positive,
        events=len(events),
        skipped_roll=int(events["status"].eq("roll").sum()),
        skipped_missing_mark=int(events["status"].eq("missing_mark").sum()),
        skipped_window_end=int(events["status"].eq("window_end").sum()),
        rules={
            "net_t_ge_2": summary.nw_t is not None and summary.nw_t >= 2.0,
            "same_sign_2_of_3": positive >= 2,
            "gross_ge_3x_round_trip": gross is not None and gross >= 3.0 * round_trip_bp,
            "validation_mde_le_dev_mean": mde is not None and mean is not None and mde <= mean,
        },
    )


def _trial_rows(card: str, hypothesis: str, result: CandidateResult, code: str) -> list[Trial]:
    n = result.summary.n

    def row(metric: str, value: float | None, unit: str, n_obs: int = n) -> Trial:
        return {
            "candidate_id": f"{card}/{hypothesis}/l0b2",
            "run_id": RUN_ID,
            "sample": "development",
            "metric": metric,
            "value": float(value) if value is not None else None,
            "unit": unit,
            "n_obs": n_obs,
            "cost_id": COST_ID,
            "code": code,
            "status": "ok" if value is not None else "failed",
            "note": "" if value is not None else "undefined for this sample",
        }

    units = {
        "n": "count",
        "n_eff": "count",
        "gross_bp_per_trade": "bp",
        "net_bp_per_trade": "bp",
        "sd_net_bp": "bp",
        "gross_nw_t": "t",
        "nw_t": "t",
        "hit_rate_net": "share",
    }
    out = [row(key, value, units[key]) for key, value in asdict(result.summary).items()]
    out += [
        row(f"sub_{period}_{key}", value, units[key], summary.n)
        for period, summary in result.subperiods.items()
        for key, value in asdict(summary).items()
    ]
    out += [
        row(f"path_s{offset}_{key}", value, "bp" if key.endswith("_bp") else "count", point.n)
        for offset, point in result.impulse_path.items()
        for key, value in asdict(point).items()
    ]
    out += [
        row("hold_sessions", result.hold_sessions, "count"),
        row("gross_over_round_trip", result.gross_over_round_trip, "ratio"),
        row("largest_day_share_net", result.largest_day_share_net, "share"),
        row("val_2019-2023_expected_n", result.expected_validation_n, "count"),
        row("val_2019-2023_expected_n_eff", result.expected_validation_n_eff, "count"),
        row("val_2019-2023_mde_bp", result.validation_mde_bp, "bp"),
        row("rule_subperiods_positive", result.positive_subperiods, "count"),
        row("events", result.events, "count", result.events),
        row("skipped_roll", result.skipped_roll, "count", result.events),
        row("skipped_missing_mark", result.skipped_missing_mark, "count", result.events),
        row("skipped_window_end", result.skipped_window_end, "count", result.events),
        *(row(f"rule_{key}", passed, "pass") for key, passed in result.rules.items()),
        row("rule_all_pass", all(result.rules.values()), "pass"),
    ]
    return out


def _read_bars(extract: Path, root: str) -> pd.DataFrame:
    return pd.read_parquet(
        extract / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "symbol", "close"],
        filters=[("session_date", ">=", DEV_START), ("session_date", "<", DEV_STOP)],
    )


def _fmt(value: float | None, precision: str = "+.2f") -> str:
    return format(value, precision) if value is not None else "—"


def _report(
    cards: dict[str, dict[str, CandidateResult]], signal_roll_skips: int, custody_zeros: int
) -> str:
    lines = [
        "# L0 batch 2 · Codex",
        "",
        "Development sessions from 2010-06-07 through 2018-12-31. Returns are signed yield bp "
        "using the ZN duration proxy of 6.3 and desk-v1 at USD 3k DV01 per order. "
        "[Frozen cards](../batch_2026-12-06b.md) · [Screen and mark rules](../../PROCESS.md)",
    ]
    for name, candidates in cards.items():
        h1 = candidates["H1"]
        failed = [GATE_LABELS[key] for key, passed in h1.rules.items() if not passed]
        verdict = (
            f"**stops at L0.** H1 missed {', '.join(failed)}." if failed else "**passes to L1.**"
        )
        lines += [
            "",
            f"## {name}",
            "",
            verdict,
            "",
            "| Rule | N | N_eff | Gross bp | Net bp | NW t | Net hit rate | Validation MDE bp |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for hypothesis, result in candidates.items():
            summary = result.summary
            lines.append(
                f"| {hypothesis} | {summary.n} | {_fmt(summary.n_eff, '.1f')} | "
                f"{_fmt(summary.gross_bp_per_trade)} | {_fmt(summary.net_bp_per_trade)} | "
                f"{_fmt(summary.nw_t)} | {_fmt(summary.hit_rate_net, '.1%')} | "
                f"{_fmt(result.validation_mde_bp, '.2f')} |"
            )
        subperiods = " / ".join(_fmt(sub.net_bp_per_trade) for sub in h1.subperiods.values())
        lines += [
            "",
            f"H1 net means for 2010-12, 2013-15 and 2016-18 were {subperiods} bp. "
            f"Gross was {_fmt(h1.gross_over_round_trip, '.2f')} times the round trip. "
            f"The largest entry-day share of net P&L was {_fmt(h1.largest_day_share_net, '.1%')}. "
            f"Expected validation N was {_fmt(h1.expected_validation_n, '.1f')} "
            f"({_fmt(h1.expected_validation_n_eff, '.1f')} effective).",
            "",
        ]
        if name == "FTQ-1":
            lines += [
                f"FTQ dropped {signal_roll_skips} joint 15:00 signal-return pairs at an ES or ZN "
                "front switch. The 20-return ZN baseline restarts at each ZN switch. S1 starts "
                "at the same next session's 15:00 mark and holds for three marked sessions.",
            ]
        else:
            lines += [
                "CUST used pre-development custody levels to warm up the 156-week prior-quintile "
                f"window and treated {custody_zeros} zero levels as missing. The frozen series has "
                "weekly levels and observation dates. First-release "
                "vintages and holiday publication times are unverified under the card's Thursday "
                "16:30 NY clock. [FRED WMTSECL1](https://fred.stlouisfed.org/series/WMTSECL1)",
            ]
        lines += [
            "",
            "Trade skips by roll, missing mark and development end, respectively, were "
            + " and ".join(
                f"{hypothesis} {r.skipped_roll}/{r.skipped_missing_mark}/{r.skipped_window_end}"
                for hypothesis, r in candidates.items()
            )
            + ".",
        ]
    lines += [
        "",
        "## Conventions",
        "",
        "The 15:00 mark follows C1, using the 14:59 NY bar close or the last close in the prior "
        "hour. The 07:00 mark requires the 06:59 bar. Multi-session returns stay within the same "
        "front-contract segment. The impulse starts at the signal's 15:00 mark for FTQ and the "
        "entry Friday's 07:00 mark for CUST. Each horizon uses its available same-contract events "
        "with a pointwise 95% Newey-West band.",
        "",
        "Newey-West lags are in trading sessions, using one for FTQ H1, three for FTQ S1 and "
        "five for the weekly CUST holds. The effective count compares ordinary and HAC variance "
        "and is capped at the trade count. The 2019-2023 MDE projects the realized development "
        "sample rate and dependence into five years at development volatility. The sign gate "
        "counts positive net means and the MDE gate compares to the development net mean. "
        "The largest day uses the largest share in the direction of the full-sample net result, "
        "which can exceed 100% if other days offset it.",
        "",
        "[Aggregate results and impulse paths](results_b2.json) · [Trial log](trials_b2.jsonl)",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    """Read the development-only extract and write the aggregate JSON and trial log beside code."""
    folder = Path(__file__).resolve().parent
    extract = Path(os.environ["USTALPHA_DATA_DIR"])
    if extract.resolve().name != "l0b2":
        raise ValueError("USTALPHA_DATA_DIR must point to the frozen l0b2 extract")
    rolls = pd.read_parquet(
        extract / "rolls.parquet",
        filters=[
            ("root", "in", ["ES", "ZN"]),
            ("session_date", ">=", datetime.combine(DEV_START, time())),
            ("session_date", "<", datetime.combine(DEV_STOP, time())),
        ],
    )
    round_trip_bp = desk_cost.parse((extract / "desk_cost.toml").read_text())["ZN"].round_trip_bp(
        desk_cost.DECISION_K
    )
    zn = _read_bars(extract, "ZN")
    es = _read_bars(extract, "ES")
    custody = pd.read_csv(extract / "custody_foreign_official.csv")
    if pd.to_datetime(custody["observation_date"]).ge(pd.Timestamp(DEV_STOP)).any():
        raise ValueError("custody dates extend past development")
    ftq = ftq_ledger(es, zn, rolls, round_trip_bp)
    cust = custody_ledger(custody, zn, rolls, round_trip_bp)
    cards = {
        name: {
            hypothesis: _candidate(
                ledger.loc[ledger["hypothesis"].eq(hypothesis)], lag, round_trip_bp
            )
            for hypothesis, lag in zip(("H1", "S1"), lags, strict=True)
        }
        for name, ledger, lags in (("FTQ-1", ftq, (1, 3)), ("CUST-1", cust, (5, 5)))
    }
    signal_roll_skips = ftq.attrs["signal_pairs_skipped_roll"]
    custody_zeros = cust.attrs["zero_levels_masked"]
    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "development_sessions": [DEV_START.isoformat(), "2018-12-31"],
        "validation_projection_years": "2019-2023",
        "cards": {
            name: {
                **{hypothesis: asdict(result) for hypothesis, result in candidates.items()},
                "verdict": "passes to L1"
                if all(candidates["H1"].rules.values())
                else "stops at L0",
                "failed_h1_rules": [
                    key for key, passed in candidates["H1"].rules.items() if not passed
                ],
            }
            for name, candidates in cards.items()
        },
        "ftq_signal_pairs_skipped_roll": signal_roll_skips,
        "custody_zero_levels_masked": custody_zeros,
    }
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    trials = [
        trial
        for name, candidates in cards.items()
        for hypothesis, result in candidates.items()
        for trial in _trial_rows(name, hypothesis, result, code)
    ]
    trials += [
        {
            "candidate_id": candidate_id,
            "run_id": RUN_ID,
            "sample": "development",
            "metric": metric,
            "value": float(count),
            "unit": "count",
            "n_obs": count,
            "cost_id": COST_ID,
            "code": code,
            "status": "ok",
            "note": "shared by both hypotheses",
        }
        for candidate_id, metric, count in (
            ("FTQ-1/H1/l0b2", "signal_pairs_skipped_roll", signal_roll_skips),
            ("CUST-1/H1/l0b2", "zero_levels_masked", custody_zeros),
        )
    ]
    (folder / "results_b2.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    (folder / "trials_b2.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    )
    (folder / "REPORT_b2.md").write_text(_report(cards, signal_roll_skips, custody_zeros))


if __name__ == "__main__":
    main()
