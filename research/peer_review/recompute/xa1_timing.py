"""Replay the four XA-1 Round 2 picks and H1 with a common decision and fill clock."""

import json
import math
from dataclasses import asdict, dataclass
from datetime import date
from runpy import run_path
from typing import Any

import numpy as np
import pandas as pd
from seas2_h2 import (
    SIGNALS,
    BoolArray,
    FloatArray,
    IntArray,
    fixed_desk_bp,
    require_extract,
    score_windows,
    stress_bp,
    window_masks,
)

from ustalpha.config import CONFIG_DIR
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import xa1

FIRST_DECISION = 95  # 08:35 ET, measured from 07:00
LAST_DECISION = 475  # 14:55 ET
BLACKOUT_START = 419  # 13:59 ET
BLACKOUT_END = 450  # 14:30 ET
CUTOFF = 480  # 15:00 ET
MINUTES = 540


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """Frozen XA-1 gap rule."""

    leader: str
    target: str
    lookback_min: int
    hold_min: int
    threshold_abs_z: float


H1 = Rule(leader="ES", target="ZN", lookback_min=5, hold_min=5, threshold_abs_z=2.0)
CLAUDE = Rule(leader="GC", target="ZF", lookback_min=15, hold_min=15, threshold_abs_z=3.0)
ANTIGRAVITY = Rule(leader="6J", target="ZF", lookback_min=15, hold_min=15, threshold_abs_z=4.0)
CODEX_AND_GROK = Rule(leader="GC", target="ZF", lookback_min=15, hold_min=15, threshold_abs_z=4.0)
PICKS = {
    "h1": H1,
    "claude_v07": CLAUDE,
    "antigravity_r2_03": ANTIGRAVITY,
    "codex_gc_zf_z4": CODEX_AND_GROK,
    "grok_r17": CODEX_AND_GROK,
}


@dataclass(frozen=True, slots=True, kw_only=True)
class DayFills:
    """Scorable trips and missing exact opens on one session's target tape."""

    trips: list[tuple[int, int, float]]
    missing_entries: int
    missing_exits: int
    unresolved_exits: int


def fills(
    desired: FloatArray, opens: FloatArray, *, hold_min: int, is_statement_day: bool
) -> DayFills:
    """Use an exact next-minute open and an exact h-minute exit on the same contract.

    An absent entry print cancels the order. An absent exit print leaves inventory occupied
    until the next print (or cutoff); the trip has no exact-timing P&L and is counted separately.
    """
    decisions = np.flatnonzero(desired[FIRST_DECISION : LAST_DECISION + 1]) + FIRST_DECISION
    entries = decisions + 1
    valid = entries + hold_min <= CUTOFF
    if is_statement_day:
        valid &= (entries < BLACKOUT_START) | (decisions > BLACKOUT_END)
    trips: list[tuple[int, int, float]] = []
    missing_entries = missing_exits = unresolved_exits = 0
    flat_at = FIRST_DECISION
    for entry in entries[valid]:
        if entry < flat_at:
            continue
        if not np.isfinite(opens[entry]):
            missing_entries += 1
            continue
        exit_ = int(entry) + hold_min
        flat_at = exit_
        if np.isfinite(opens[exit_]):
            trips.append((int(entry), exit_, float(desired[entry - 1])))
            continue
        missing_exits += 1
        later = np.flatnonzero(np.isfinite(opens[exit_ + 1 : CUTOFF + 1]))
        if len(later):
            flat_at = exit_ + 1 + int(later[0])
        else:
            flat_at = CUTOFF + 1
            unresolved_exits += 1
    return DayFills(
        trips=trips,
        missing_entries=missing_entries,
        missing_exits=missing_exits,
        unresolved_exits=unresolved_exits,
    )


def _fill_checks() -> None:
    desired = np.zeros(MINUTES)
    opens = np.full(MINUTES, 100.0)
    desired[[95, 96, 98, 99, 101, 418, 419, 450, 451, 474, 475]] = 1.0
    opens[[96, 100, 101]] = np.nan
    filled = fills(desired, opens, hold_min=3, is_statement_day=True)
    assert [(a, b) for a, b, _ in filled.trips] == [(102, 105), (452, 455), (475, 478)]
    assert filled.missing_entries == filled.missing_exits == 1
    desired[:] = 0.0
    desired[[474, 475]] = -1.0
    assert fills(desired, opens, hold_min=5, is_statement_day=False).trips == [(475, 480, -1.0)]


def _feature_check(core: dict[str, Any]) -> None:
    rng = np.random.default_rng(12)
    a = 100.0 + rng.normal(0, 0.03, (50, MINUTES))
    b = a + rng.normal(0, 0.01, a.shape)
    days = pd.date_range("2022-01-03", periods=len(a), tz="UTC")
    panel = pd.DataFrame(np.column_stack((a, b)), index=days)

    def signal(frame: pd.DataFrame) -> pd.DataFrame:
        x, y = np.split(frame.to_numpy(), 2, axis=1)
        z = core["features"](x, y, 6.3, np.zeros(len(x), dtype=bool), 5)[1]
        return pd.DataFrame(z, index=frame.index)

    assert_causal(signal, panel, atol=1e-9)
    before = signal(panel)
    changed = panel.copy()
    minute = 300
    changed.iloc[35, minute:MINUTES] = 200.0
    changed.iloc[35, MINUTES + minute :] = 300.0
    np.testing.assert_allclose(
        before.iloc[35, : minute + 1], signal(changed).iloc[35, : minute + 1]
    )


def _count_trips(executed: list[DayFills]) -> tuple[IntArray, IntArray, IntArray, FloatArray]:
    rows = np.repeat(np.arange(len(executed)), [len(day.trips) for day in executed])
    trips = [trip for day in executed for trip in day.trips]
    a, b, s = np.asarray(trips, dtype=float).reshape(-1, 3).T
    return rows, a.astype(np.int64), b.astype(np.int64), s


def _common_replay(
    core: dict[str, Any],
    dates: list[date],
    fomc: BoolArray,
    leader: FloatArray,
    target: Any,
    *,
    cost_bp: float | None,
    rule: Rule,
) -> dict[str, object]:
    dur, face_usd = core["DURATION"][rule.target], core["FACE"][rule.target]
    _, z, _, _, _ = core["features"](leader, target.ffclose, dur, fomc, rule.lookback_min)
    desired = np.where(np.isfinite(z) & (np.abs(z) >= rule.threshold_abs_z), np.sign(z), 0.0)
    executed = [
        fills(s, o, hold_min=rule.hold_min, is_statement_day=bool(event))
        for s, o, event in zip(desired, target.open, fomc, strict=True)
    ]
    rows, entries, exits, side = _count_trips(executed)
    entry = target.open[rows, entries]
    trade_gross = side * 1e4 * (target.open[rows, exits] / entry - 1) / dur
    trade_stress = stress_bp(entry, target.tick[rows], face_usd=face_usd, duration=dur)
    gross = np.bincount(rows, weights=trade_gross, minlength=len(dates))
    stress_net = np.bincount(rows, weights=trade_gross - trade_stress, minlength=len(dates))
    count = np.bincount(rows, minlength=len(dates))
    desk = gross - count * cost_bp if cost_bp is not None else None
    full = np.ones(len(dates), dtype=bool)
    scores = score_windows(
        dates, full, full, count, gross_bp=gross, desk_bp=desk, stress_net_bp=stress_net
    )
    audit = {
        window: {
            field: sum(
                getattr(day, field) for day, keep in zip(executed, mask, strict=True) if keep
            )
            for field in ("missing_entries", "missing_exits", "unresolved_exits")
        }
        for window, mask in window_masks(dates).items()
    }
    return {"specification": asdict(rule), "windows": scores, "fill_audit": audit}


def _published_h1(
    dates: list[date], fomc: BoolArray, es: FloatArray, zn: Any, cost_bp: float | None
) -> dict[str, object]:
    base = SIGNALS / "XA-1" / "claude"
    old = run_path(str(base / "study.py"))
    excluded = np.zeros(zn.open.shape, dtype=bool)
    excluded[fomc, BLACKOUT_START:BLACKOUT_END] = True
    windows = window_masks(dates)
    labels = np.where(windows["development"], "development", "validation")
    pair = old["Pair"](es, zn.open, zn.ffclose, "ZN", labels, excluded)
    replay = pair.run(5, 5, 2.0, 0.0)
    filled = replay["ok"]
    rr, cc = np.nonzero(filled)
    gross = replay["day_net"]
    trades = filled.sum(axis=1)
    stress = stress_bp(zn.open[rr, cc], zn.tick[rr], face_usd=100_000, duration=6.3)
    day_stress = gross - np.bincount(rr, weights=stress, minlength=len(dates))
    desk = gross - trades * cost_bp if cost_bp is not None else None
    full = np.ones(len(dates), dtype=bool)
    score = score_windows(
        dates, full, full, trades, gross_bp=gross, desk_bp=desk, stress_net_bp=day_stress
    )
    saved = json.loads((base / "results.json").read_text(encoding="utf-8"))["h1"]
    for window, row in score.items():
        assert row["trades"] == saved["gross"][window]["n_trades"]
        mean = row["gross"]["mean_bp_per_day"]
        assert mean is not None
        assert math.isclose(mean, saved["gross"][window]["daily_net_bp"])
        if row["desk"] is not None:
            net = row["desk"]["mean_bp_per_day"]
            assert net is not None
            assert math.isclose(net, saved["desk"][window]["daily_net_bp"])
    return {"specification": asdict(H1), "windows": score}


def compute() -> dict[str, object]:
    """Compute five requested comparison rows and stress on Claude's published H1 trips."""
    require_extract(xa1.study_dir(), "XA-1")
    core = run_path(str(SIGNALS / "XA-1" / "grok" / "core.py"))
    _fill_checks()
    _feature_check(core)
    days = core["trading_days"]()
    window_masks(days)
    calendar = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    statement_days = set(pd.to_datetime(calendar.loc[calendar["scheduled"].eq(1), "date"]).dt.date)
    fomc = np.array([day in statement_days for day in days])
    rates = {
        root: core["build_rate"](root, days) for root in sorted({r.target for r in PICKS.values()})
    }
    leads = {
        root: core["build_leader"](root, days).ffclose
        for root in sorted({r.leader for r in PICKS.values()})
    }
    costs = {root: fixed_desk_bp(root) for root in rates}
    if any(panel.n_dup or panel.n_fallback_tick for panel in rates.values()):
        msg = "Duplicate target minutes or missing dated tick metadata"
        raise ValueError(msg)
    unique = {
        rule: _common_replay(
            core,
            days,
            fomc,
            leads[rule.leader],
            rates[rule.target],
            cost_bp=costs[rule.target],
            rule=rule,
        )
        for rule in dict.fromkeys(PICKS.values())
    }
    return {
        "common_clock": {name: unique[rule] for name, rule in PICKS.items()},
        "published_claude_h1": _published_h1(days, fomc, leads["ES"], rates["ZN"], costs["ZN"]),
    }


if __name__ == "__main__":
    print(json.dumps(compute(), indent=2, allow_nan=False))
