"""XA-1 round 2: twenty pre-declared catch-up variants, scored after the list is on disk.

Run from the repo root, in this order:

    uv run --locked python research/signals/XA-1/grok/round2.py declare
    uv run --locked python research/signals/XA-1/grok/round2.py score

``declare`` writes ``round2_declared`` into results.json and does not read a price.
``score`` refuses to start unless that block matches the list in this file.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import core
import numpy as np
import pandas as pd
import stats as metrics
from scipy import stats as scipy_stats

from ustalpha.eval.desk_cost import load

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
RESULTS = HERE / "results.json"
REPORT = HERE / "REPORT.md"
DEV = (dt.date(2010, 6, 7), dt.date(2018, 12, 31))
VAL = (dt.date(2019, 1, 1), dt.date(2022, 12, 31))
SIZE_K = 3.0
SESSION_CLOSE_K = 480  # 15:00 New York, minutes after 07:00
GATE_T = 2.5
BAD_TEXT = ("c1_bp", "c2_bp", "cost1", "cost2", "round_trip", "dv01_min", "dv01_max")
ROUND2_KEYS = ("round2_declared", "round2_development_locked", "round2_followup")


def _piece(*parts: str) -> str:
    """Concatenate pieces of one sentence. No extra character is inserted."""
    return "".join(parts)


SPEC = " ".join(
    [
        "Round 2 of XA-1, written before any round-2 score.",
        _piece(
            "Each variant is the pre-registered catch-up: position sign(gap) ",
            "when |z| is at least the cut, one position at a time.",
        ),
        _piece(
            "Clocks, beta and z match round 1: 08:35-14:55 New York, ",
            "13:59-14:30 removed on scheduled FOMC statement days, ",
            "OLS with an intercept on the non-overlapping L-minute clocks ",
            "of the previous 20 sessions, at least 10 sessions, today excluded.",
        ),
        _piece(
            "L is 15 for every variant, because every development-positive ",
            "family cell in round 1 had L = 15.",
        ),
        _piece(
            "Leaders are 6J, GC and 6E. Targets are ZF and UB. ",
            "Holds are 15 or 30 minutes. Cuts are |z| = 3 or |z| = 4.",
        ),
        _piece(
            "The grid is every leader-target pair at |z| = 3 for both holds (12), ",
            "every pair at |z| = 4 with a 15-minute hold (6), ",
            "and 6J into ZF and into UB at |z| = 4 with a 30-minute hold (2).",
        ),
        "GC and 6E at |z| = 4 with a 30-minute hold are left out so the list stays at 20.",
        _piece(
            "Entry is the open of the decision minute. Exit is the open h minutes later, ",
            "or the last close before it when that open is missing.",
        ),
        "A missing entry open drops the signal before it can block a later minute.",
        _piece(
            "An exit may fall after 15:00 when the decision is late. ",
            "That is the round-1 engine, and it is not filtered.",
        ),
        _piece(
            "P&L is yield bp per unit long at USD 3k DV01 per order. ",
            "The daily series sums the day's net trades and records zero ",
            "when the day has no trade.",
        ),
        _piece(
            "Development is 2010-06-07 through 2018-12-31. ",
            "Validation is 2019-01-01 through 2022-12-31. ",
            "The windows are never pooled. The holdout is not in this extract and is not read.",
        ),
    ]
)
EXPECTED = " ".join(
    [
        "Rejected.",
        _piece(
            "Round 1's gross H1 edge is about +0.025 yield bp a trade, ",
            "smaller than the desk round trip, and the best development family cell ",
            "(6J leading ZF, L 15, h 15, |z| >= 2.5) has a desk-net t near 1.1 ",
            "and a negative validation mean.",
        ),
        _piece(
            "These 20 variants ask whether a larger gap or a 30-minute hold ",
            "raises the edge per trade by enough to clear a development ",
            "Newey-West t of 2.5 and a positive validation mean.",
        ),
        _piece(
            "The likely result is that the trade count falls faster than the edge rises, ",
            "development t stays below 2.5, and the gate fails.",
        ),
        _piece(
            "Clearing the gate would still sit below the desk's annual Sharpe target ",
            "of 2-3: on about 2,100 development days a Sharpe of 2 is a t near 6 ",
            "when days are weakly dependent.",
        ),
    ]
)
PICK_RULE = " ".join(
    [
        "Highest development Newey-West t of the daily desk-net series.",
        "Ties break toward the higher development daily net, then the earlier variant id.",
        _piece(
            "Validation, the stress, the one-minute delay, concentration ",
            "and the by-year split are not inputs to the pick.",
        ),
        "A non-finite t cannot win a tie against a finite t.",
    ]
)
DELAY_DEF = " ".join(
    [
        "Reported for the picked rule only.",
        _piece(
            "The position decided at clock k is entered at the open of clock k+1 ",
            "and exited at the original exit, the open of clock k+h.",
        ),
        "The hold shortens by one minute.",
        _piece(
            "This is a latency check. It is not a searched variant ",
            "and it does not change the pick or the gate.",
        ),
    ]
)
GATE_DEF = _piece(
    "Pass when the development desk-net Newey-West t is at least 2.5 ",
    "and the validation desk-net daily mean is positive.",
)


@dataclass(frozen=True, slots=True)
class Variant:
    """One catch-up rule. The field values are fixed before any score."""

    variant_id: str
    leader: str
    target: str
    lag: int
    hold: int
    z_cut: float

    def to_json(self) -> dict[str, object]:
        """The declared parameter row."""
        return {
            "id": self.variant_id,
            "leader": self.leader,
            "target": self.target,
            "L": self.lag,
            "h": self.hold,
            "z": self.z_cut,
        }


def _v(variant_id: str, leader: str, target: str, hold: int, z_cut: float) -> Variant:
    """Build one L=15 variant."""
    return Variant(variant_id, leader, target, 15, hold, z_cut)


# Declaration order is the tie-break order. Do not sort this list after seeing a score.
VARIANTS: tuple[Variant, ...] = (
    _v("R01", "6J", "ZF", 15, 3.0),
    _v("R02", "6J", "ZF", 30, 3.0),
    _v("R03", "6J", "ZF", 15, 4.0),
    _v("R04", "6J", "ZF", 30, 4.0),
    _v("R05", "6J", "UB", 15, 3.0),
    _v("R06", "6J", "UB", 30, 3.0),
    _v("R07", "6J", "UB", 15, 4.0),
    _v("R08", "6J", "UB", 30, 4.0),
    _v("R09", "GC", "ZF", 15, 3.0),
    _v("R10", "GC", "ZF", 30, 3.0),
    _v("R11", "GC", "UB", 15, 3.0),
    _v("R12", "GC", "UB", 30, 3.0),
    _v("R13", "6E", "ZF", 15, 3.0),
    _v("R14", "6E", "ZF", 30, 3.0),
    _v("R15", "6E", "UB", 15, 3.0),
    _v("R16", "6E", "UB", 30, 3.0),
    _v("R17", "GC", "ZF", 15, 4.0),
    _v("R18", "GC", "UB", 15, 4.0),
    _v("R19", "6E", "ZF", 15, 4.0),
    _v("R20", "6E", "UB", 15, 4.0),
)


def digest(rows: list[dict[str, object]]) -> str:
    """SHA-256 of the canonical variant list."""
    raw = json.dumps(rows, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()


def declaration_body() -> dict[str, object]:
    """The block written before scoring. It has no performance number."""
    rows = [v.to_json() for v in VARIANTS]
    return {
        "spec": SPEC,
        "expected_outcome": EXPECTED,
        "pick_rule": PICK_RULE,
        "delay_definition": DELAY_DEF,
        "gate": GATE_DEF,
        "variants": rows,
        "n_variants": len(rows),
        "sha256": digest(rows),
    }


def assert_grid() -> None:
    """The list is 20 unique cells and matches the coverage named in the spec."""
    rows = [v.to_json() for v in VARIANTS]
    if len(rows) != 20 or len({r["id"] for r in rows}) != 20:
        msg = "round 2 must declare exactly 20 unique ids"
        raise RuntimeError(msg)
    keys = {(r["leader"], r["target"], r["h"], r["z"]) for r in rows}
    if len(keys) != 20:
        msg = "two variants share a parameter cell"
        raise RuntimeError(msg)
    leaders = ("6J", "GC", "6E")
    targets = ("ZF", "UB")
    for leader in leaders:
        for target in targets:
            for hold in (15, 30):
                if (leader, target, hold, 3.0) not in keys:
                    msg = f"missing |z|=3 cell {leader} {target} h={hold}"
                    raise RuntimeError(msg)
            if (leader, target, 15, 4.0) not in keys:
                msg = f"missing |z|=4 h=15 cell {leader} {target}"
                raise RuntimeError(msg)
            if leader != "6J" and (leader, target, 30, 4.0) in keys:
                msg = f"omitted cell was included {leader} {target} h=30 |z|=4"
                raise RuntimeError(msg)
    for target in targets:
        if ("6J", target, 30, 4.0) not in keys:
            msg = f"missing 6J {target} h=30 |z|=4"
            raise RuntimeError(msg)
    for v in VARIANTS:
        if v.lag != 15 or v.leader not in leaders or v.target not in targets:
            msg = f"variant {v.variant_id} leaves the declared universe"
            raise RuntimeError(msg)


def delay_one_minute(desired: np.ndarray) -> np.ndarray:
    """Move each decision to the next minute. Column 0 stays flat."""
    out = np.zeros_like(desired)
    out[:, 1:] = desired[:, :-1]
    return out


def assert_delay_algebra() -> None:
    """A known shift: the decision at index 2 is entered at index 3."""
    desired = np.zeros((1, 6))
    desired[0, 2] = 1.0
    desired[0, 3] = -1.0
    got = delay_one_minute(desired)[0]
    want = np.array([0.0, 0.0, 0.0, 1.0, -1.0, 0.0])
    if not np.array_equal(got, want):
        msg = f"delay shift {got}"
        raise RuntimeError(msg)


def _finite(value: object) -> float | None:
    """A finite float, or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    out = float(value)
    if not math.isfinite(out):
        return None
    return out


def _rank_key(rows: list[dict[str, object]], index: int) -> tuple[float, float, int]:
    """Sort key: higher t, then higher daily net, then earlier declaration index."""
    t = _finite(rows[index]["nw_t"])
    m = _finite(rows[index]["daily_net_bp"])
    return (t if t is not None else -math.inf, m if m is not None else -math.inf, -index)


def choose(rows: list[dict[str, object]]) -> int:
    """Index of the pick. The rows carry development fields only."""
    for row in rows:
        banned = [k for k in row if "valid" in k or "stress" in k]
        if banned:
            msg = f"development row has a post-selection field {banned}"
            raise RuntimeError(msg)
    return max(range(len(rows)), key=lambda i: _rank_key(rows, i))


def passes_gate(dev: dict[str, object], val: dict[str, object]) -> bool:
    """Amendment 1 holdout gate, at the desk cost."""
    t = _finite(dev["nw_t"])
    m = _finite(val["daily_net_bp"])
    if t is None or m is None:
        return False
    return t >= GATE_T and m > 0.0


def assert_selection_algebra() -> None:
    """The pick rule and the gate, on hand-written numbers, before any market score."""
    rows: list[dict[str, object]] = [
        {"nw_t": 1.0, "daily_net_bp": 0.2},
        {"nw_t": 1.0, "daily_net_bp": 0.3},
        {"nw_t": 2.0, "daily_net_bp": -1.0},
        {"nw_t": math.nan, "daily_net_bp": 9.0},
    ]
    if choose(rows) != 2:
        msg = "highest finite t did not win"
        raise RuntimeError(msg)
    tied: list[dict[str, object]] = [
        {"nw_t": 1.0, "daily_net_bp": 0.2},
        {"nw_t": 1.0, "daily_net_bp": 0.2},
    ]
    if choose(tied) != 0:
        msg = "an earlier id lost a pure tie"
        raise RuntimeError(msg)
    ok_dev: dict[str, object] = {"nw_t": 2.5, "daily_net_bp": 0.01}
    ok_val: dict[str, object] = {"nw_t": 0.1, "daily_net_bp": 0.01}
    if not passes_gate(ok_dev, ok_val):
        msg = "t of 2.5 with a positive validation mean must pass"
        raise RuntimeError(msg)
    low_dev: dict[str, object] = {"nw_t": 2.499, "daily_net_bp": 0.01}
    if passes_gate(low_dev, ok_val):
        msg = "t below 2.5 must fail"
        raise RuntimeError(msg)
    flat_val: dict[str, object] = {"nw_t": 3.0, "daily_net_bp": 0.0}
    if passes_gate(ok_dev, flat_val):
        msg = "a zero validation mean must fail"
        raise RuntimeError(msg)


def checks() -> None:
    """Algebra that does not read a price."""
    assert_grid()
    assert_delay_algebra()
    assert_selection_algebra()
    core.assert_algebra()


def _refuse_private(text: str) -> None:
    """Stop if a private cost parameter would be written."""
    for bad in BAD_TEXT:
        if bad in text:
            msg = f"refusing to write {bad}"
            raise RuntimeError(msg)


def _write(payload: dict[str, object]) -> None:
    """Replace results.json. A round-trip of the previous file is stable."""
    text = json.dumps(metrics.clean(payload), indent=1) + "\n"
    _refuse_private(text)
    tmp = RESULTS.with_suffix(".json.writing")
    try:
        tmp.write_text(text)
        tmp.replace(RESULTS)
    finally:
        if tmp.exists():
            tmp.unlink()


def declare() -> None:
    """Write the variant list. Does not load a bar or a cost."""
    checks()
    payload = json.loads(RESULTS.read_text())
    body = declaration_body()
    if "round2_followup" in payload and payload.get("round2_declared") != body:
        msg = "declaration is frozen because scores already exist"
        raise RuntimeError(msg)
    payload["round2_declared"] = body
    if "round2_followup" not in payload:
        payload.pop("round2_development_locked", None)
    _write(payload)
    print(f"declared {body['n_variants']} {body['sha256']}", flush=True)


def catchup(z: np.ndarray, z_cut: float) -> np.ndarray:
    """Position sign(z) when |z| is at least the cut. sign(z) is the sign of the gap."""
    return np.where(np.isfinite(z) & (np.abs(z) >= z_cut), np.sign(z), 0.0)


def run_book(
    desired: np.ndarray,
    hold: int,
    fwd: np.ndarray,
    cost: float | np.ndarray,
    open_: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One position at a time. A missing open drops the signal before it can block."""
    pos0 = np.where(np.isfinite(open_) & np.isfinite(desired), desired, 0.0)
    pos = core.simulate(pos0, hold)
    day, panel = core.day_pnl(pos, fwd, cost)
    return day, panel, pos


def public_window(summary: dict[str, float], stress_daily: float) -> dict[str, float]:
    """The eight fields the round-2 result object requires for one window."""
    return {
        "n_days": summary["n_days"],
        "n_trades": summary["n_trades"],
        "trades_per_day": summary["trades_per_day"],
        "daily_net_bp": summary["daily_net_bp"],
        "nw_t": summary["nw_t"],
        "sharpe_annual": summary["sharpe_annual"],
        "usd_per_day": summary["usd_per_day_3k"],
        "stress_daily_net_bp": stress_daily,
    }


def grid_row(variant: Variant, summary: dict[str, float]) -> dict[str, object]:
    """Development fields only. Validation is not in this row."""
    return variant.to_json() | {
        "n_days": summary["n_days"],
        "n_trades": summary["n_trades"],
        "trades_per_day": summary["trades_per_day"],
        "daily_net_bp": summary["daily_net_bp"],
        "nw_t": summary["nw_t"],
        "sharpe_annual": summary["sharpe_annual"],
        "usd_per_day": summary["usd_per_day_3k"],
    }


@dataclass
class Cache:
    """Feature arrays filled as variants are scored. Values at day i use days before i."""

    z: dict[tuple[str, str, int], np.ndarray]
    fwd: dict[tuple[str, int], np.ndarray]


def z_of(
    variant: Variant,
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    cache: Cache,
) -> np.ndarray:
    """Gap z-score for one leader, target and lag. Computed once."""
    key = (variant.leader, variant.target, variant.lag)
    if key not in cache.z:
        cache.z[key] = core.features(
            leaders[variant.leader].ffclose,
            rates[variant.target].ffclose,
            core.DURATION[variant.target],
            fomc,
            variant.lag,
        )[1]
    return cache.z[key]


def fwd_of(target: str, hold: int, rates: dict[str, core.Panel], cache: Cache) -> np.ndarray:
    """Forward yield bp from each minute's open, for one target and hold."""
    key = (target, hold)
    if key not in cache.fwd:
        panel = rates[target]
        cache.fwd[key] = core.forward_bp(panel.open, panel.ffclose, hold, core.DURATION[target])
    return cache.fwd[key]


def causal_ok(x_close: np.ndarray, y_close: np.ndarray, fomc: np.ndarray, duration: float) -> bool:
    """Leave z unchanged when bars from the decision on are corrupted."""

    def z_only(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        xf = np.asarray(pd.DataFrame(x).ffill(axis=1))
        yf = np.asarray(pd.DataFrame(y).ffill(axis=1))
        return core.features(xf, yf, duration, fomc, 15)[1]

    z = z_only(x_close, y_close)
    finite = np.argwhere(np.isfinite(z))
    if len(finite) < 10:
        return False
    d = int(finite[len(finite) // 2, 0])
    k = int(finite[len(finite) // 2, 1])
    if k < 2:
        return False
    x2, y2 = x_close.copy(), y_close.copy()
    x2[d, k:] = 250.0
    y2[d, k:] = 150.0
    intact = bool(np.isclose(z[d, k], z_only(x2, y2)[d, k], equal_nan=True))
    x3 = x_close.copy()
    x3[d, k - 1] = 250.0
    changed = not bool(np.isclose(z[d, k], z_only(x3, y_close)[d, k], equal_nan=True))
    return intact and changed


def load_market() -> tuple[
    list[dt.date],
    np.ndarray,
    np.ndarray,
    np.ndarray,
    dict[str, core.Panel],
    dict[str, core.Panel],
    dict[str, float],
]:
    """Trading days, masks, panels and the USD 3k desk round trip. The cost stays in memory."""
    days = core.trading_days()
    dev = np.array([(DEV[0] <= d <= DEV[1]) for d in days])
    val = np.array([(VAL[0] <= d <= VAL[1]) for d in days])
    if int(dev.sum()) + int(val.sum()) != len(days):
        msg = "a trading day sits outside development and validation"
        raise RuntimeError(msg)
    fomc_set, _releases = core.calendar_sets(str(REPO))
    fomc = np.array([d in fomc_set for d in days])
    print("loading ZF UB 6J GC 6E", len(days), flush=True)
    rates = {root: core.build_rate(root, days) for root in ("ZF", "UB")}
    leaders = {root: core.build_leader(root, days) for root in ("6J", "GC", "6E")}
    table = load(core.xa1.study_dir() / "desk_cost.toml")
    cost = {root: table[root].round_trip_bp(SIZE_K) for root in ("ZF", "UB")}
    return days, dev, val, fomc, rates, leaders, cost


def development_pass(
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    dev: np.ndarray,
    cost: dict[str, float],
    *,
    cache: Cache,
) -> tuple[list[dict[str, object]], list[float]]:
    """Score every declared variant on development. Validation is not summarised."""
    rows: list[dict[str, object]] = []
    sharpes: list[float] = []
    for variant in VARIANTS:
        z = z_of(variant, rates, leaders, fomc, cache)
        fwd = fwd_of(variant.target, variant.hold, rates, cache)
        day, panel, _pos = run_book(
            catchup(z, variant.z_cut),
            variant.hold,
            fwd,
            cost[variant.target],
            rates[variant.target].open,
        )
        summary = metrics.summarize(day, panel, dev)
        rows.append(grid_row(variant, summary))
        sharpes.append(metrics.daily_sr(day, dev))
        print(
            f"dev {variant.variant_id} t={summary['nw_t']:.3f} bp={summary['daily_net_bp']:.4f}",
            flush=True,
        )
    return rows, sharpes


def exit_after_share(pos: np.ndarray, hold: int) -> float:
    """Share of entries whose exit minute is after 15:00 New York."""
    ks = np.nonzero(pos != 0)[1]
    if ks.size == 0:
        return math.nan
    return float(np.mean(ks + hold > SESSION_CLOSE_K))


def deflated(day: np.ndarray, mask: np.ndarray, sharpes: list[float]) -> float:
    """Bailey and Lopez de Prado deflated Sharpe of the pick, using the 20 development Sharpes."""
    d = day[mask]
    sr = metrics.daily_sr(day, mask)
    var = float(np.var(np.asarray(sharpes, dtype=float), ddof=1))
    return metrics.deflated_sharpe(
        sr,
        int(mask.sum()),
        len(sharpes),
        float(scipy_stats.skew(d)),
        float(scipy_stats.kurtosis(d, fisher=False)),
        var,
    )


def _book_variant(
    variant: Variant,
    hold: int,
    desired: np.ndarray,
    rates: dict[str, core.Panel],
    cost: float | np.ndarray,
    *,
    cache: Cache,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Run one already-built desired position at the given hold."""
    fwd = fwd_of(variant.target, hold, rates, cache)
    return run_book(desired, hold, fwd, cost, rates[variant.target].open)


def evaluate_pick(
    variant: Variant,
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
    fomc: np.ndarray,
    dev: np.ndarray,
    *,
    val: np.ndarray,
    cost: dict[str, float],
    cache: Cache,
    sharpes: list[float],
    locked_bp: float,
) -> dict[str, object]:
    """Validation, stress, delay and gross for the one picked rule."""
    z = z_of(variant, rates, leaders, fomc, cache)
    desired = catchup(z, variant.z_cut)
    desk = cost[variant.target]
    day, panel, pos = _book_variant(variant, variant.hold, desired, rates, desk, cache=cache)
    again = float(metrics.summarize(day, panel, dev)["daily_net_bp"])
    if abs(again - locked_bp) > 1e-9:
        msg = f"recomputed development mean {again} != locked {locked_bp}"
        raise RuntimeError(msg)
    panel_r = rates[variant.target]
    stress = core.stress_bp(
        panel_r.open,
        panel_r.tick,
        core.FACE[variant.target],
        core.DURATION[variant.target],
    )
    day_s, _panel_s, _pos_s = _book_variant(
        variant, variant.hold, desired, rates, stress, cache=cache
    )
    day_g, panel_g, _pos_g = _book_variant(variant, variant.hold, desired, rates, 0.0, cache=cache)
    delayed = delay_one_minute(desired)
    day_d, panel_d, _pos_d = _book_variant(
        variant, variant.hold - 1, delayed, rates, desk, cache=cache
    )
    dev_s = metrics.summarize(day, panel, dev)
    val_s = metrics.summarize(day, panel, val)
    stress_dev = float(metrics.summarize(day_s, _panel_s, dev)["daily_net_bp"])
    stress_val = float(metrics.summarize(day_s, _panel_s, val)["daily_net_bp"])
    return {
        "day": day,
        "panel": panel,
        "development": public_window(dev_s, stress_dev),
        "validation": public_window(val_s, stress_val),
        "gross_development": metrics.summarize(day_g, panel_g, dev),
        "gross_validation": metrics.summarize(day_g, panel_g, val),
        "delay_development": metrics.summarize(day_d, panel_d, dev),
        "delay_validation": metrics.summarize(day_d, panel_d, val),
        "hit_rate": {"development": dev_s["hit_rate"], "validation": val_s["hit_rate"]},
        "mean_net_per_trade_bp": {
            "development": dev_s["mean_net_per_trade_bp"],
            "validation": val_s["mean_net_per_trade_bp"],
        },
        "exit_after_1500_share": {
            "development": exit_after_share(pos[dev], variant.hold),
            "validation": exit_after_share(pos[val], variant.hold),
        },
        "deflated_sharpe_development": deflated(day, dev, sharpes),
    }


def data_notes(rates: dict[str, core.Panel], leaders: dict[str, core.Panel]) -> dict[str, object]:
    """Duplicate minutes and tick fallbacks for the panels this round loads."""
    return {
        "n_dup": {root: panel.n_dup for root, panel in (rates | leaders).items()},
        "n_fallback_tick": {root: panel.n_fallback_tick for root, panel in rates.items()},
    }


def _slim_summary(summary: dict[str, float]) -> dict[str, float]:
    """Daily desk or gross statistics without a stress field."""
    keys = (
        "n_days",
        "n_trades",
        "trades_per_day",
        "mean_net_per_trade_bp",
        "hit_rate",
        "daily_net_bp",
        "nw_t",
        "sharpe_annual",
        "usd_per_day_3k",
    )
    return {k: summary[k] for k in keys}


def conclusion_text(
    variant: Variant,
    dev: dict[str, object],
    val: dict[str, object],
    delay_dev: dict[str, object],
    delay_val: dict[str, object],
    *,
    gross_dev: dict[str, object],
    gross_val: dict[str, object],
    n_positive: int,
    second_id: str,
    second_t: object,
    passed: bool,
) -> str:
    """One paragraph: what round 2 shows, and the recommendation."""
    gate = "passes the holdout gate" if passed else "fails the holdout gate"
    if passed:
        recommendation = (
            "Amendment 1 says the holdout may be run once. "
            "The development Sharpe is the number to set beside the desk's target of 2-3."
        )
    else:
        recommendation = (
            "The holdout stays unspent. This is the outcome written down before the scores."
        )
    return " ".join(
        [
            f"Round 2 declared 20 variants before scoring and selected {variant.variant_id}",
            (
                f"({variant.leader} leading {variant.target}, L {variant.lag}, "
                f"h {variant.hold}, |z| >= {variant.z_cut:g})"
            ),
            f"as the highest development desk-net t ({_fmt(dev['nw_t'], '.2f')}).",
            f"{n_positive} of the 20 have a positive development daily net.",
            f"The next development t is {_fmt(second_t, '.2f')} on {second_id}.",
            f"The pick earns {_fmt(dev['daily_net_bp'], '.4f')} bp a day in development",
            (
                f"(Sharpe {_fmt(dev['sharpe_annual'], '.2f')}, "
                f"{_fmt(dev['usd_per_day'], '.0f')} USD a day at USD 3k DV01,"
            ),
            f"{_fmt(dev['trades_per_day'], '.2f')} trades a day, t {_fmt(dev['nw_t'], '.2f')})",
            f"and {_fmt(val['daily_net_bp'], '.4f')} bp a day in validation",
            f"(Sharpe {_fmt(val['sharpe_annual'], '.2f')}, t {_fmt(val['nw_t'], '.2f')},",
            f"{_fmt(val['usd_per_day'], '.0f')} USD a day).",
            (
                "Before cost the same trades earn "
                f"{_fmt(gross_dev['daily_net_bp'], '.4f')} bp a day in development"
            ),
            (
                f"(t {_fmt(gross_dev['nw_t'], '.2f')}) and "
                f"{_fmt(gross_val['daily_net_bp'], '.4f')} bp a day in validation"
            ),
            f"(t {_fmt(gross_val['nw_t'], '.2f')}).",
            (
                "One tick plus USD 2.50 changes the daily net to "
                f"{_fmt(dev['stress_daily_net_bp'], '.4f')} bp in development"
            ),
            f"and {_fmt(val['stress_daily_net_bp'], '.4f')} bp in validation.",
            (
                "Entering one minute later, and keeping the original exit, "
                "changes the development daily net"
            ),
            f"to {_fmt(delay_dev['daily_net_bp'], '.4f')} bp (t {_fmt(delay_dev['nw_t'], '.2f')})",
            f"and the validation daily net to {_fmt(delay_val['daily_net_bp'], '.4f')} bp",
            f"(t {_fmt(delay_val['nw_t'], '.2f')}).",
            f"The rule {gate}.",
            recommendation,
        ]
    )


def _fmt(value: object, spec: str) -> str:
    """Format a finite number, or the word undefined."""
    number = _finite(value)
    if number is None:
        return "undefined"
    return format(number, spec)


def _window_table(row: dict[str, object]) -> list[str]:
    """One markdown row of the decision statistics."""
    return [
        _fmt(row["n_days"], ".0f"),
        _fmt(row["n_trades"], ".0f"),
        _fmt(row["trades_per_day"], ".2f"),
        _fmt(row["daily_net_bp"], ".4f"),
        _fmt(row["nw_t"], ".2f"),
        _fmt(row["sharpe_annual"], ".2f"),
        _fmt(row["usd_per_day"], ".0f"),
        _fmt(row["stress_daily_net_bp"], ".4f"),
    ]


def _md_table(header: list[str], rows: list[list[str]]) -> str:
    """A GitHub-flavoured table."""
    sep = "| " + " | ".join("---" for _ in header) + " |"
    lines = ["| " + " | ".join(header) + " |", sep]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def _conc_sentence(label: str, row: dict[str, object]) -> str:
    """One concentration sentence."""
    loo = row["loo_t_range_top20"]
    if not isinstance(loo, list) or len(loo) != 2:
        msg = "leave-one-out range is missing"
        raise RuntimeError(msg)
    day = row["largest_abs_day"]
    day_bp = _fmt(row["largest_abs_day_bp"], ".2f")
    loo_lo = _fmt(loo[0], ".2f")
    loo_hi = _fmt(loo[1], ".2f")
    return (
        f"{label}: median {_fmt(row['median_bp'], '.4f')} bp, "
        f"5% winsorised mean {_fmt(row['winsorised_mean_bp'], '.4f')} bp, "
        f"largest absolute day {day} at {day_bp} bp, "
        f"mean without that day {_fmt(row['mean_without_it'], '.4f')} bp, "
        f"leave-one-out t on the 20 largest days from {loo_lo} to {loo_hi}."
    )


def _grid_rows(pick_id: object, grid: list[object]) -> list[list[str]]:
    """Development rows in declaration order. The pick is bold."""
    body: list[list[str]] = []
    for row in grid:
        if not isinstance(row, dict):
            msg = "grid row is not an object"
            raise RuntimeError(msg)
        mark = f"**{row['id']}**" if row["id"] == pick_id else str(row["id"])
        body.append(
            [
                mark,
                str(row["leader"]),
                str(row["target"]),
                str(row["h"]),
                _fmt(row["z"], ".0f"),
                _fmt(row["trades_per_day"], ".2f"),
                _fmt(row["daily_net_bp"], ".4f"),
                _fmt(row["nw_t"], ".2f"),
                _fmt(row["sharpe_annual"], ".2f"),
                _fmt(row["usd_per_day"], ".0f"),
            ]
        )
    return body


def _field_rows(block: dict[str, object], fields: tuple[tuple[str, str], ...]) -> list[list[str]]:
    """Development and validation rows for one diagnostic block."""
    rows: list[list[str]] = []
    for label in ("development", "validation"):
        row = block[label]
        if not isinstance(row, dict):
            msg = "diagnostic window missing"
            raise RuntimeError(msg)
        rows.append([label, *(_fmt(row[key], spec) for key, spec in fields)])
    return rows


def _year_rows(years: object) -> list[list[str]]:
    """Mean daily bp by calendar year."""
    if not isinstance(years, dict):
        msg = "by_year missing"
        raise RuntimeError(msg)
    return [[str(year), _fmt(years[year], ".4f")] for year in sorted(years)]


def _hit_sentence(diag: dict[str, object]) -> str:
    """Hit rate and mean net per trade, both windows."""
    hit = diag["hit_rate"]
    mean = diag["mean_net_per_trade_bp"]
    if not isinstance(hit, dict) or not isinstance(mean, dict):
        msg = "hit rate missing"
        raise RuntimeError(msg)
    return (
        f"Hit rate (development, validation): {_fmt(hit['development'], '.3f')}, "
        f"{_fmt(hit['validation'], '.3f')}. "
        f"Mean net per trade: {_fmt(mean['development'], '.4f')} bp, "
        f"{_fmt(mean['validation'], '.4f')} bp."
    )


def _tail_notes(diag: dict[str, object], notes: dict[str, object]) -> tuple[str, str, str]:
    """Exit-after-the-close share, deflated Sharpe, and data notes."""
    exit_share = diag["exit_after_1500_share"]
    if not isinstance(exit_share, dict):
        msg = "exit share missing"
        raise RuntimeError(msg)
    share = (
        "Share of trades whose exit is after 15:00: "
        f"development {_fmt(exit_share['development'], '.3f')}, "
        f"validation {_fmt(exit_share['validation'], '.3f')}."
    )
    sharpe = _fmt(diag["deflated_sharpe_development"], ".4f")
    deflated = (
        "Deflated Sharpe of the pick on the 20 development daily Sharpes: "
        f"{sharpe}. The amendment's gate does not use this number. "
        "It is the multiple-testing diagnostic for a pick that is the maximum of 20."
    )
    dups = (
        f"Duplicate minutes (ZF, UB, 6J, GC, 6E): {notes['n_dup']}. "
        f"Tick fallbacks (ZF, UB): {notes['n_fallback_tick']}."
    )
    return share, deflated, dups


def render_report(follow: dict[str, object], declared: dict[str, object]) -> str:
    """The Round 2 section. Numbers come from the same object that is written to JSON."""
    dev = follow["development"]
    val = follow["validation"]
    diag = follow["diagnostics"]
    grid = follow["development_grid"]
    conc = follow["concentration"]
    if not isinstance(dev, dict) or not isinstance(val, dict):
        msg = "windows missing"
        raise RuntimeError(msg)
    if not isinstance(diag, dict) or not isinstance(grid, list) or not isinstance(conc, dict):
        msg = "report inputs missing"
        raise RuntimeError(msg)
    passed = bool(follow["passes_gate"])
    verdict = "eligible for the holdout" if passed else "reject"
    header = [
        "id",
        "leader",
        "target",
        "h",
        "|z|",
        "trades/day",
        "bp/day",
        "t",
        "Sharpe",
        "USD/day",
    ]
    body = _grid_rows(follow["pick_id"], grid)
    decision_header = [
        "window",
        "days",
        "trades",
        "trades/day",
        "daily net bp",
        "t",
        "Sharpe",
        "USD/day",
        "stress bp/day",
    ]
    decision_rows = [
        ["development", *_window_table(dev)],
        ["validation", *_window_table(val)],
    ]
    delay = diag["delay_1m"]
    gross = diag["gross"]
    if not isinstance(delay, dict) or not isinstance(gross, dict):
        msg = "diagnostics missing"
        raise RuntimeError(msg)
    delay_fields = (
        ("n_trades", ".0f"),
        ("trades_per_day", ".2f"),
        ("daily_net_bp", ".4f"),
        ("nw_t", ".2f"),
        ("sharpe_annual", ".2f"),
        ("usd_per_day_3k", ".0f"),
    )
    gross_fields = (
        ("n_trades", ".0f"),
        ("mean_net_per_trade_bp", ".4f"),
        ("daily_net_bp", ".4f"),
        ("nw_t", ".2f"),
        ("sharpe_annual", ".2f"),
        ("usd_per_day_3k", ".0f"),
    )
    cdev = conc["development"]
    cval = conc["validation"]
    if not isinstance(cdev, dict) or not isinstance(cval, dict):
        msg = "concentration missing"
        raise RuntimeError(msg)
    notes = diag["data"]
    if not isinstance(notes, dict):
        msg = "data notes missing"
        raise RuntimeError(msg)
    share, deflated, dups = _tail_notes(diag, notes)
    expected = (
        "Expected outcome, written in `round2_declared` before the scoring process: "
        f"{declared['expected_outcome']}"
    )
    frozen = (
        "The list below is the development score of that frozen list. "
        "Validation was summarised only for the pick, after this table was written "
        "to `round2_development_locked`. The bold row is the pick. "
        "Rows stay in declaration order."
    )
    gross_note = (
        "Gross, same trades, zero cost. This is a diagnostic. "
        "It was not a variant and it did not enter the pick."
    )
    scope = (
        "Every figure in this section is at USD 3k DV01 per order. "
        "Desk-cost parameters are not written. The holdout was not read."
    )
    lines = [
        "## Round 2",
        "",
        f"**Verdict: {verdict}.** {follow['conclusion']}",
        "",
        "### Declared before any score",
        "",
        str(declared["spec"]),
        "",
        expected,
        "",
        f"Pick rule: {declared['pick_rule']}",
        "",
        f"Gate: {declared['gate']}",
        "",
        f"One-minute-later entry: {declared['delay_definition']}",
        "",
        frozen,
        "",
        _md_table(header, body),
        "",
        "### The pick, desk cost, USD 3k DV01 per order",
        "",
        _md_table(decision_header, decision_rows),
        "",
        _hit_sentence(diag),
        "",
        gross_note,
        "",
        _md_table(
            ["window", "trades", "mean bp/trade", "daily bp", "t", "Sharpe", "USD/day"],
            _field_rows(gross, gross_fields),
        ),
        "",
        "One-minute-later entry at the desk cost. The exit clock stays the original one.",
        "",
        _md_table(
            ["window", "trades", "trades/day", "daily net bp", "t", "Sharpe", "USD/day"],
            _field_rows(delay, delay_fields),
        ),
        "",
        "### Concentration, by year, and how far this goes",
        "",
        _conc_sentence("Development", cdev),
        "",
        _conc_sentence("Validation", cval),
        "",
        _md_table(["year", "mean daily bp"], _year_rows(follow["by_year"])),
        "",
        share,
        "",
        deflated,
        "",
        dups,
        "",
        scope,
        "",
    ]
    return "\n".join(lines)


def write_report(section: str) -> None:
    """Put the Round 2 section at the top of REPORT.md, above the round-1 text."""
    text = REPORT.read_text()
    block = "<!-- ROUND2 -->\n" + section.rstrip() + "\n<!-- /ROUND2 -->\n"
    start = text.find("<!-- ROUND2 -->")
    end = text.find("<!-- /ROUND2 -->")
    if start != -1 and end != -1 and end > start:
        text = text[:start] + block + text[end + len("<!-- /ROUND2 -->") :]
        REPORT.write_text(text)
        return
    title = "# XA-1 · Grok\n"
    if not text.startswith(title):
        msg = "REPORT.md does not start with the expected title"
        raise RuntimeError(msg)
    rest = text[len(title) :]
    if "## Round 1" not in rest:
        rest = "\n## Round 1\n\n" + rest.lstrip("\n")
    REPORT.write_text(title + "\n" + block + "\n" + rest)


def _as_dict(obj: object, label: str) -> dict[str, object]:
    """Require a JSON object."""
    if not isinstance(obj, dict):
        msg = f"{label} is not an object"
        raise RuntimeError(msg)
    return obj


def _positive_days(rows: list[dict[str, object]]) -> int:
    """How many development rows have a positive daily net."""
    return sum(
        1
        for row in rows
        if _finite(row["daily_net_bp"]) is not None and float(row["daily_net_bp"]) > 0
    )


def _diagnostic_block(
    detail: dict[str, object],
    gross_dev: dict[str, object],
    gross_val: dict[str, object],
    delay_dev: dict[str, object],
    delay_val: dict[str, object],
    *,
    n_positive: int,
    second: dict[str, object],
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
) -> dict[str, object]:
    """Gross, delay, concentration inputs and the multiple-testing diagnostic."""
    return {
        "gross": {
            "development": _slim_summary(gross_dev),
            "validation": _slim_summary(gross_val),
        },
        "delay_1m": {
            "development": _slim_summary(delay_dev),
            "validation": _slim_summary(delay_val),
        },
        "hit_rate": detail["hit_rate"],
        "mean_net_per_trade_bp": detail["mean_net_per_trade_bp"],
        "exit_after_1500_share": detail["exit_after_1500_share"],
        "deflated_sharpe_development": detail["deflated_sharpe_development"],
        "n_positive_development": n_positive,
        "second_id": second["id"],
        "second_nw_t": second["nw_t"],
        "data": data_notes(rates, leaders),
    }


def _build_followup(
    variant: Variant,
    rows: list[dict[str, object]],
    second_i: int,
    detail: dict[str, object],
    *,
    days: list[dt.date],
    dev: np.ndarray,
    val: np.ndarray,
    rates: dict[str, core.Panel],
    leaders: dict[str, core.Panel],
) -> tuple[dict[str, object], bool, str]:
    """The round2_followup object. Validation enters only here, after the lock."""
    day = detail.pop("day")
    detail.pop("panel")
    if not isinstance(day, np.ndarray):
        msg = "daily series missing"
        raise RuntimeError(msg)
    dev_w = _as_dict(detail["development"], "development")
    val_w = _as_dict(detail["validation"], "validation")
    passed = passes_gate(dev_w, val_w)
    gross_dev = _as_dict(detail["gross_development"], "gross development")
    gross_val = _as_dict(detail["gross_validation"], "gross validation")
    delay_dev = _as_dict(detail["delay_development"], "delay development")
    delay_val = _as_dict(detail["delay_validation"], "delay validation")
    n_positive = _positive_days(rows)
    second = rows[second_i]
    text = conclusion_text(
        variant,
        dev_w,
        val_w,
        delay_dev,
        delay_val,
        gross_dev=gross_dev,
        gross_val=gross_val,
        n_positive=n_positive,
        second_id=str(second["id"]),
        second_t=second["nw_t"],
        passed=passed,
    )
    follow: dict[str, object] = {
        "spec": {
            "text": SPEC,
            "expected_outcome": EXPECTED,
            "pick_rule": PICK_RULE,
            "delay_definition": DELAY_DEF,
            "gate": GATE_DEF,
            "pick_id": variant.variant_id,
            "leader": variant.leader,
            "target": variant.target,
            "L": variant.lag,
            "h": variant.hold,
            "z": variant.z_cut,
        },
        "variants_declared": [v.to_json() for v in VARIANTS],
        "n_variants": len(VARIANTS),
        "pick_id": variant.variant_id,
        "development": dev_w,
        "validation": val_w,
        "concentration": {
            "development": metrics.concentration(day, days, dev),
            "validation": metrics.concentration(day, days, val),
        },
        "by_year": metrics.by_year(day, days),
        "passes_gate": passed,
        "conclusion": text,
        "development_grid": rows,
        "diagnostics": _diagnostic_block(
            detail,
            gross_dev,
            gross_val,
            delay_dev,
            delay_val,
            n_positive=n_positive,
            second=second,
            rates=rates,
            leaders=leaders,
        ),
    }
    return follow, passed, text


def score() -> None:
    """Score the declared list. Development chooses the pick. Validation is read after that."""
    checks()
    payload = _as_dict(json.loads(RESULTS.read_text()), "results")
    if "round2_declared" not in payload:
        msg = "run declare before score"
        raise RuntimeError(msg)
    body = declaration_body()
    if payload["round2_declared"] != body:
        msg = "the code no longer matches the declaration on disk"
        raise RuntimeError(msg)
    days, dev, val, fomc, rates, leaders, cost = load_market()
    if not causal_ok(leaders["6J"].ffclose, rates["ZF"].ffclose, fomc, core.DURATION["ZF"]):
        msg = "causal self-check failed"
        raise RuntimeError(msg)
    print("causal self-check passed", flush=True)
    cache = Cache({}, {})
    rows, sharpes = development_pass(rates, leaders, fomc, dev, cost, cache=cache)
    ranked = sorted(range(len(rows)), key=lambda i: _rank_key(rows, i), reverse=True)
    pick_i = ranked[0]
    second_i = ranked[1]
    variant = VARIANTS[pick_i]
    payload["round2_development_locked"] = {
        "pick_id": variant.variant_id,
        "pick_rule": PICK_RULE,
        "rows": rows,
        "validation": "not computed yet",
    }
    _write(payload)
    print(f"development locked {variant.variant_id}", flush=True)
    locked_bp = float(rows[pick_i]["daily_net_bp"])
    detail = evaluate_pick(
        variant,
        rates,
        leaders,
        fomc,
        dev,
        val=val,
        cost=cost,
        cache=cache,
        sharpes=sharpes,
        locked_bp=locked_bp,
    )
    follow, passed, text = _build_followup(
        variant,
        rows,
        second_i,
        detail,
        days=days,
        dev=dev,
        val=val,
        rates=rates,
        leaders=leaders,
    )
    # The lock recorded that validation was unread. Replace that marker now that it has been read.
    locked = _as_dict(payload["round2_development_locked"], "lock")
    locked["validation"] = "computed after the lock, for the pick only"
    payload["round2_development_locked"] = locked
    payload["round2_followup"] = follow
    _write(payload)
    written = _as_dict(json.loads(RESULTS.read_text()), "reread")
    follow_out = _as_dict(written["round2_followup"], "followup")
    declared = _as_dict(written["round2_declared"], "declared")
    write_report(render_report(follow_out, declared))
    print(f"pick {variant.variant_id} passes_gate {passed}", flush=True)
    print(text, flush=True)


def main() -> None:
    """Dispatch declare or score. There is no default that scores."""
    phase = sys.argv[1] if len(sys.argv) > 1 else ""
    if phase == "declare":
        declare()
        return
    if phase == "score":
        score()
        return
    msg = "usage: round2.py declare|score"
    raise SystemExit(msg)


if __name__ == "__main__":
    main()
