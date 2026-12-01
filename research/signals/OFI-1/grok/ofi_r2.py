"""Round-2 path: same-minute strip z, fades, and the C1 entry mask.

A value at a session uses only earlier sessions in the same segment. The entry
is the open at the decision clock plus the declared delay. Costs stay out of
the returned packs except as net yield bp.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from ofi_engine import _mean_finite, hold_positions, window_packs
from ofi_panel import BASKET, CLOCKS, N_CLOCK, Panel
from ofi_r2_spec import MIN_HIST, STRIP, TRAIL
from ofi_stats import annual_sharpe

from ustalpha.eval.desk_cost import DeskCost, nw_t

PRESETTLE = 14 * 60 + 31
FOMC_BLOCK = 13 * 60 + 59


def same_minute_rms(
    values: np.ndarray, segment: np.ndarray, window: int, minimum: int
) -> np.ndarray:
    """RMS at each clock from earlier same-clock values in the segment. NaN until ``minimum``."""
    out = np.full(values.shape, np.nan, dtype=np.float64)
    n_clock = values.shape[1]
    for seg in np.unique(segment):
        if int(seg) < 0:
            continue
        idx = np.flatnonzero(segment == seg)
        block = values[idx]
        finite = np.isfinite(block)
        sq = np.where(finite, block * block, 0.0)
        cnt = finite.astype(np.float64)
        csq = np.vstack([np.zeros((1, n_clock)), np.cumsum(sq, axis=0)])
        ccnt = np.vstack([np.zeros((1, n_clock)), np.cumsum(cnt, axis=0)])
        i = np.arange(idx.size)
        start = np.maximum(0, i - window)
        sum_sq = csq[i] - csq[start]
        sum_n = ccnt[i] - ccnt[start]
        rms = np.full((idx.size, n_clock), np.nan, dtype=np.float64)
        ok = (i >= minimum)[:, None] & (sum_n >= minimum)
        rms[ok] = np.sqrt(sum_sq[ok] / sum_n[ok])
        out[idx] = rms
    return out


def strip_z(panel: Panel, length: int, norm: str) -> np.ndarray:
    """Equal-weight mean of five root z-scores. NaN unless every root is finite."""
    parts: list[np.ndarray] = []
    for root in STRIP:
        if norm == "sv":
            series = panel.signed_volume(root, length)
        elif norm == "imb":
            series = panel.imbalance(root, length)
        else:
            msg = f"unknown norm {norm}"
            raise ValueError(msg)
        rms = same_minute_rms(series, panel.segment, TRAIL, MIN_HIST)
        z = np.full(series.shape, np.nan, dtype=np.float64)
        ok = np.isfinite(series) & np.isfinite(rms) & (rms > 0.0)
        z[ok] = series[ok] / rms[ok]
        parts.append(z)
    stack = np.stack(parts, axis=0)
    out = np.full(parts[0].shape, np.nan, dtype=np.float64)
    finite = np.isfinite(stack).all(axis=0)
    out[finite] = stack[:, finite].mean(axis=0)
    return out


def entry_positions(
    level: np.ndarray,
    zcut: float,
    direction: str,
    delay: int,
    horizon: int,
    *,
    fomc: np.ndarray,
    tradable: np.ndarray,
) -> np.ndarray:
    """Signed entry. One position at a time. Blackout clocks are not entries."""
    if level.shape[1] != N_CLOCK:
        msg = "level must sit on the decision clock grid"
        raise ValueError(msg)
    sign = np.sign(level)
    if direction == "fade":
        sign = -sign
    elif direction != "continuation":
        msg = f"unknown direction {direction}"
        raise ValueError(msg)
    fired = np.isfinite(level) & (np.abs(level) >= zcut) & (np.abs(sign) == 1.0)
    raw = np.zeros(level.shape, dtype=np.float64)
    if delay == 0:
        raw[fired] = sign[fired]
    else:
        raw[:, delay:] = np.where(fired[:, :-delay], sign[:, :-delay], 0.0)
    blocked = CLOCKS >= PRESETTLE
    raw[:, blocked] = 0.0
    if bool(np.any(fomc)):
        raw[np.ix_(fomc, CLOCKS >= FOMC_BLOCK)] = 0.0
    raw = np.where(tradable, raw, 0.0)
    return hold_positions(raw, horizon)


def _legs(book: str) -> tuple[str, ...]:
    """Roots of one book. The basket is ZF, ZN, ZB and UB."""
    if book == "basket4":
        return BASKET
    return (book,)


def book_market(panel: Panel, book: str, horizon: int) -> tuple[np.ndarray, np.ndarray, float]:
    """Forward yield bp, stress yield bp, and the desk round trip at USD 3k DV01."""
    if book == "basket4":
        fwd = _mean_finite([panel.forward(root, horizon) for root in BASKET])
        stress = _mean_finite([panel.stress_bp(root) for root in BASKET])
        cost = float(np.mean([panel.cost_bp[root] for root in BASKET]))
        return fwd, stress, cost
    return panel.forward(book, horizon), panel.stress_bp(book), float(panel.cost_bp[book])


def score_level(
    panel: Panel,
    level: np.ndarray,
    variant: dict[str, Any],
    fomc: np.ndarray,
    windows: tuple[str, ...],
) -> dict[str, Any]:
    """Desk and stress packs. ``level`` is the strip z known at the decision clock."""
    horizon = int(variant["h"])
    fwd, stress, cost = book_market(panel, str(variant["book"]), horizon)
    tradable = np.isfinite(fwd) & np.isfinite(stress)
    pos = entry_positions(
        level,
        float(variant["zcut"]),
        str(variant["direction"]),
        int(variant["delay"]),
        horizon,
        fomc=fomc,
        tradable=tradable,
    )
    thr = np.where(np.isfinite(level).any(axis=1), 0.0, np.nan)
    out: dict[str, Any] = {"pos": pos, "fwd": fwd, "stress": stress, "cost": cost}
    for window in windows:
        out[window] = window_packs(pos, fwd, stress, cost, thr, rows=panel.window == window)
    return out


def window_row(pack: dict[str, Any]) -> dict[str, float | int]:
    """Headline keys for one window. Stress sits beside the desk decision."""
    desk = pack["desk"]
    stress = pack["stress"]
    return {
        "n_days": desk["n_days"],
        "n_trades": desk["n_trades"],
        "trades_per_day": desk["trades_per_day"],
        "mean_net_per_trade_bp": desk["mean_net_bp_per_trade"],
        "daily_net_bp": desk["daily_net_bp"],
        "nw_t": desk["nw_t"],
        "sharpe_annual": desk["annual_sharpe"],
        "usd_per_day": desk["usd_per_day_at_3k_dv01"],
        "stress_daily_net_bp": stress["daily_net_bp"],
        "stress_nw_t": stress["nw_t"],
        "stress_sharpe_annual": stress["annual_sharpe"],
        "stress_usd_per_day": stress["usd_per_day_at_3k_dv01"],
        "hit_rate": desk["hit_rate"],
    }


def _mask_entry(pos: np.ndarray, fomc: np.ndarray, *, presettle: bool) -> np.ndarray:
    """Zero entries in the C1 blackout. Pre-settlement is optional and stated by the caller."""
    out = np.array(pos, copy=True)
    if presettle:
        out[:, CLOCKS >= PRESETTLE] = 0.0
    if bool(np.any(fomc)):
        out[np.ix_(fomc, CLOCKS >= FOMC_BLOCK)] = 0.0
    return out


def bounce_pack(
    panel: Panel,
    pos: np.ndarray,
    book: str,
    horizon: int,
    cost: float,
    *,
    use: np.ndarray,
    fomc: np.ndarray,
    presettle: bool,
) -> dict[str, Any]:
    """Same exit, entry one minute later. The hold is ``horizon - 1`` minutes."""
    if horizon < 2:
        msg = "a one-minute hold has no later entry"
        raise ValueError(msg)
    moved = np.zeros_like(pos)
    moved[:, 1:] = pos[:, :-1]
    moved = _mask_entry(moved, fomc, presettle=presettle)
    fwd, stress, _ignored = book_market(panel, book, horizon - 1)
    del _ignored
    moved = np.where(np.isfinite(fwd) & np.isfinite(stress), moved, 0.0)
    thr = np.where(use, 0.0, np.nan)
    return window_packs(moved, fwd, stress, cost, thr, rows=np.ones(pos.shape[0], dtype=bool))


def gross_split(
    pos: np.ndarray, fwd_h: np.ndarray, fwd_1: np.ndarray, use: np.ndarray
) -> dict[str, float | int]:
    """Split the headline gross at the first minute. Both legs use the entry price at t."""
    both = (np.abs(pos) > 1e-12) & np.isfinite(fwd_h) & np.isfinite(fwd_1)
    first = np.where(both, pos * fwd_1, 0.0)
    rest = np.where(both, pos * (fwd_h - fwd_1), 0.0)
    full = np.where(both, pos * fwd_h, 0.0)
    residual = float(np.max(np.abs(first + rest - full))) if both.any() else 0.0
    taken_a = first[use][both[use]]
    taken_b = rest[use][both[use]]
    days = use
    return {
        "n_trades": int(both[days].sum()) if days.any() else 0,
        "mean_gross_0_1_bp": float(taken_a.mean()) if taken_a.size else math.nan,
        "mean_gross_1_h_bp": float(taken_b.mean()) if taken_b.size else math.nan,
        "daily_gross_0_1_bp": float(first.sum(axis=1)[days].mean()) if days.any() else math.nan,
        "daily_gross_1_h_bp": float(rest.sum(axis=1)[days].mean()) if days.any() else math.nan,
        "add_up_residual_bp": residual,
        "note": "legs use the headline entry price and add to the headline gross",
    }


def select_variant(rows: list[dict[str, Any]], floor: int) -> dict[str, Any]:
    """Max design-window Newey-West t. The row must not carry the other window."""
    finite = [row for row in rows if math.isfinite(float(row["nw_t"]))]
    eligible = [row for row in finite if int(row["n_trades"]) >= floor]
    pool = eligible or finite
    if not pool:
        msg = "no finite design-window t"
        raise RuntimeError(msg)

    def key(row: dict[str, Any]) -> tuple[float, float, int, int, int]:
        return (
            float(row["nw_t"]),
            float(row["zcut"]),
            int(row["h"]),
            int(row["delay"]),
            -int(str(row["id"])[1:]),
        )

    return max(pool, key=key)


def _reprice(
    gross: np.ndarray, weight: np.ndarray, cost: float, k: float
) -> tuple[float, float, float]:
    """Annual Sharpe and USD/day of a daily gross series after a round-trip yield bp."""
    net = gross - weight * cost
    usd = float(np.mean(net) * 1000.0 * k) if net.size else math.nan
    return annual_sharpe(net), usd if math.isfinite(usd) else math.nan, float(nw_t(net))


def desk_view(
    models: dict[str, DeskCost],
    book: str,
    gross: np.ndarray,
    weight: np.ndarray,
    unit_gross: float,
) -> dict[str, Any]:
    """USD/day and Sharpe inside the fitted range. A bound is named, not numbered."""
    if not (unit_gross > 0.0):
        return {
            "note": (
                "Mean gross yield bp per trade is not positive, so every size loses. "
                "No size grid is published."
            ),
        }
    legs = _legs(book)
    lo = max(float(models[root].dv01_min_k) for root in legs)
    hi = min(float(models[root].dv01_max_k) for root in legs)
    view: dict[str, Any] = {}
    if lo < 3.0 < hi:
        cost3 = _cost_at(models, book, 3.0)
        sharpe, usd, t_stat = _reprice(gross, weight, cost3, 3.0)
        view["decision_3k"] = {"sharpe_annual": sharpe, "usd_per_day": usd, "nw_t": t_stat}
    mid = round((lo + hi) / 2.0)
    if lo < mid < hi and mid != 3:
        cost_m = _cost_at(models, book, float(mid))
        sharpe, usd, t_stat = _reprice(gross, weight, cost_m, float(mid))
        view["interior"] = {
            "dv01_k": mid,
            "sharpe_annual": sharpe,
            "usd_per_day": usd,
            "nw_t": t_stat,
        }
    cost_hi = _cost_at(models, book, hi)
    sharpe, usd, t_stat = _reprice(gross, weight, cost_hi, hi)
    view["largest_fitted_size"] = {"sharpe_annual": sharpe, "usd_per_day": usd, "nw_t": t_stat}
    if book != "basket4":
        k_star, pnl = models[book].max_pnl_size(unit_gross, orders=2)
        view["closed_form_usd_per_trade"] = pnl
        if k_star > 0.0 and lo < k_star < hi:
            view["closed_form_dv01_k"] = k_star
        elif k_star > 0.0:
            view["closed_form_size"] = "a bound of the fitted range"
    return view


def _cost_at(models: dict[str, DeskCost], book: str, k: float) -> float:
    """Round-trip yield bp at size ``k``. Not for serialisation."""
    if book == "basket4":
        return float(np.mean([models[root].round_trip_bp(k) for root in BASKET]))
    return float(models[book].round_trip_bp(k))


def assert_round2() -> None:
    """Causal RMS, fade sign, delay, and the pre-settlement block. No market data."""
    values = np.array([[1.0], [2.0], [3.0], [4.0]], dtype=np.float64)
    segment = np.zeros(4, dtype=np.int16)
    got = same_minute_rms(values, segment, 2, 2)
    assert not np.isfinite(got[0, 0])
    assert not np.isfinite(got[1, 0])
    assert math.isclose(float(got[2, 0]), math.sqrt(2.5))
    assert math.isclose(float(got[3, 0]), math.sqrt(6.5))
    shocked = np.array(values, copy=True)
    shocked[2, 0] = 100.0
    again = same_minute_rms(shocked, segment, 2, 2)
    assert math.isclose(float(again[2, 0]), float(got[2, 0]))
    assert not math.isclose(float(again[3, 0]), float(got[3, 0]))
    level = np.zeros((1, N_CLOCK), dtype=np.float64)
    morning = int(np.flatnonzero(CLOCKS == 10 * 60)[0])
    level[0, morning] = 5.0
    tradable = np.ones_like(level, dtype=bool)
    fomc = np.zeros(1, dtype=bool)
    pos = entry_positions(level, 3.0, "fade", 0, 10, fomc=fomc, tradable=tradable)
    assert pos[0, morning] == -1.0
    delayed = entry_positions(level, 3.0, "fade", 1, 10, fomc=fomc, tradable=tradable)
    assert delayed[0, morning] == 0.0
    assert delayed[0, morning + 1] == -1.0
    late = np.zeros_like(level)
    late_i = int(np.flatnonzero(CLOCKS == 14 * 60 + 40)[0])
    late[0, late_i] = 5.0
    blocked = entry_positions(late, 3.0, "fade", 0, 10, fomc=fomc, tradable=tradable)
    assert blocked[0, late_i] == 0.0
    edge = np.zeros_like(level)
    edge_i = int(np.flatnonzero(CLOCKS == 14 * 60 + 30)[0])
    edge[0, edge_i] = 5.0
    slipped = entry_positions(edge, 3.0, "fade", 1, 10, fomc=fomc, tradable=tradable)
    assert float(np.abs(slipped).sum()) == 0.0
