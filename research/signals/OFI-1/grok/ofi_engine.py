"""Rules on a causal panel: thresholds, one position at a time, and P&L packs.

A threshold at a session uses only earlier sessions in the same history segment.
The position is flat while a trade is open. Costs stay out of the returned packs
except through net yield bp.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from ofi_panel import BASKET, CLOCKS, N_CLOCK, Panel
from ofi_stats import pack_performance

MIN_HIST = 10
TRAIL = 20


def rolling_stat(
    values: np.ndarray,
    segment: np.ndarray,
    window: int,
    minimum: int,
    how: str,
    *,
    quantile: float,
) -> np.ndarray:
    """One number per session from earlier sessions only. ``values`` is ``(days, clocks)``."""
    out = np.full(values.shape[0], np.nan, dtype=np.float64)
    for seg in np.unique(segment):
        if int(seg) < 0:
            continue
        idx = np.flatnonzero(segment == seg)
        block = values[idx]
        n_hist = len(idx)
        for i in range(minimum, n_hist):
            sample = block[max(0, i - window) : i].ravel()
            sample = sample[np.isfinite(sample)]
            if sample.size < 2:
                continue
            if how == "quantile":
                out[idx[i]] = float(np.quantile(sample, quantile))
            elif how == "std":
                out[idx[i]] = float(sample.std(ddof=1))
            else:
                out[idx[i]] = float(np.median(sample))
    return out


def hold_positions(raw: np.ndarray, block: int) -> np.ndarray:
    """Keep the first fire and drop entries until ``block`` clocks have passed."""
    out = np.zeros_like(raw)
    n_days = raw.shape[0]
    for day in range(n_days):
        nxt = 0
        for clock in np.flatnonzero(raw[day]).tolist():
            if clock < nxt:
                continue
            out[day, clock] = raw[day, clock]
            nxt = clock + block
    return out


def clock_mask(name: str) -> np.ndarray:
    """Decision clocks included by a time-of-day filter. ``name`` is known at t."""
    minute = CLOCKS
    if name == "all":
        return np.ones(N_CLOCK, dtype=bool)
    if name == "morning":
        return (minute >= 8 * 60 + 35) & (minute < 10 * 60 + 30)
    if name == "midday":
        return (minute >= 10 * 60 + 30) & (minute < 13 * 60 + 30)
    if name == "afternoon":
        return (minute >= 13 * 60 + 30) & (minute <= 14 * 60 + 55)
    if name == "settle":
        return (minute >= 14 * 60 + 50) & (minute <= 14 * 60 + 55)
    if name == "fomc_hour":
        return (minute >= 14 * 60) & (minute <= 14 * 60 + 55)
    msg = f"unknown clock filter {name}"
    raise ValueError(msg)


def _mean_finite(mats: list[np.ndarray]) -> np.ndarray:
    """Equal-weight mean. A clock is NaN unless every leg is finite."""
    stack = np.stack(mats, axis=0)
    out = np.full(mats[0].shape, np.nan, dtype=np.float64)
    ok = np.isfinite(stack).all(axis=0)
    out[ok] = stack[:, ok].mean(axis=0)
    return out


def _features(
    panel: Panel, spec: dict[str, Any]
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    """Flow level, past yield bp, forward yield bp, stress yield bp, desk round-trip yield bp."""
    length = int(spec["L"])
    horizon = int(spec["h"])
    if spec.get("_level") is not None:
        book = str(spec["book"])
        level = np.asarray(spec["_level"], dtype=np.float64)
        move = panel.past_return(book, length)
        fwd = panel.forward(book, horizon)
        return level, move, fwd, panel.stress_bp(book), panel.cost_bp[book]
    kind = str(spec["structure"])
    if kind == "basket":
        level = _mean_finite([panel.imbalance(root, length) for root in BASKET])
        move = _mean_finite([panel.past_return(root, length) for root in BASKET])
        fwd = _mean_finite([panel.forward(root, horizon) for root in BASKET])
        stress = _mean_finite([panel.stress_bp(root) for root in BASKET])
        cost = float(np.mean([panel.cost_bp[root] for root in BASKET]))
        return level, move, fwd, stress, cost
    if kind == "curve":
        leg_a, leg_b = str(spec["leg_a"]), str(spec["leg_b"])
        level = panel.imbalance(leg_a, length) - panel.imbalance(leg_b, length)
        move = panel.past_return(leg_a, length) - panel.past_return(leg_b, length)
        fwd = panel.forward(leg_a, horizon) - panel.forward(leg_b, horizon)
        stress = panel.stress_bp(leg_a) + panel.stress_bp(leg_b)
        cost = panel.cost_bp[leg_a] + panel.cost_bp[leg_b]
        return level, move, fwd, stress, cost
    if kind == "cross":
        level = panel.imbalance(str(spec["predictor"]), length)
        book = str(spec["book"])
        move = panel.past_return(book, length)
        return level, move, panel.forward(book, horizon), panel.stress_bp(book), panel.cost_bp[book]
    book = str(spec["book"])
    if kind == "momentum":
        move = panel.past_return(book, length)
        return move, move, panel.forward(book, horizon), panel.stress_bp(book), panel.cost_bp[book]
    level = panel.imbalance(book, length)
    move = panel.past_return(book, length)
    return level, move, panel.forward(book, horizon), panel.stress_bp(book), panel.cost_bp[book]


def _threshold(
    cache: dict[tuple[Any, ...], np.ndarray],
    key: tuple[Any, ...],
    values: np.ndarray,
    segment: np.ndarray,
    spec: dict[str, Any],
) -> np.ndarray:
    """Cached causal percentile of ``values`` (already absolute) or a z-score scale."""
    if key in cache:
        return cache[key]
    window = int(spec.get("trail", TRAIL))
    minimum = int(spec.get("min_hist", MIN_HIST))
    if spec.get("scale") == "z":
        stat = rolling_stat(values, segment, window, minimum, "std", quantile=0.0)
    else:
        stat = rolling_stat(
            np.abs(values),
            segment,
            window,
            minimum,
            "quantile",
            quantile=float(spec["q"]),
        )
    cache[key] = stat
    return stat


def _scaled_level(
    panel: Panel,
    spec: dict[str, Any],
    level: np.ndarray,
    cache: dict[tuple[Any, ...], np.ndarray],
) -> np.ndarray:
    """Signed flow times its volume over the trailing median volume. Other scales pass through."""
    if str(spec.get("scale", "percentile")) != "trail_volume":
        return level
    vol = panel.window_volume(str(spec["book"]), int(spec["L"]))
    trail = int(spec.get("trail", TRAIL))
    med_key = ("volmed", spec["thr_key"], trail)
    if med_key not in cache:
        cache[med_key] = rolling_stat(
            vol,
            panel.segment,
            trail,
            int(spec.get("min_hist", MIN_HIST)),
            "median",
            quantile=0.0,
        )
    med = cache[med_key][:, None]
    wide = np.broadcast_to(med, level.shape)
    scaled = np.full_like(level, np.nan)
    usable = np.isfinite(wide) & (wide > 0.0) & np.isfinite(level) & np.isfinite(vol)
    scaled[usable] = level[usable] * vol[usable] / wide[usable]
    return scaled


def _gate_parts(
    level: np.ndarray, move: np.ndarray, direction: str, scale: str, gate: str
) -> tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    """Series the cut uses, the gate, the trade sign, and the threshold cache name."""
    if direction == "reversal" or gate == "move":
        return move, np.abs(move), -np.sign(level), "move"
    if scale == "z":
        return level, level, np.sign(level), "z"
    return level, np.abs(level), np.sign(level), "level"


def _fired_and_size(
    level: np.ndarray, gate_on: np.ndarray, thr: np.ndarray, scale: str, zcut: float
) -> tuple[np.ndarray, np.ndarray]:
    """Fire mask and the magnitude used when size is not a pure sign."""
    if scale == "z":
        usable = np.isfinite(thr) & (thr > 0.0)
        z_score = np.full_like(level, np.nan)
        z_score[usable] = level[usable] / thr[usable, None]
        return np.isfinite(z_score) & (np.abs(z_score) >= zcut), z_score
    finite_thr = np.isfinite(thr)[:, None]
    fired = np.isfinite(gate_on) & finite_thr & (gate_on >= thr[:, None])
    return fired, level


def _agree_and_side(
    fired: np.ndarray,
    level: np.ndarray,
    move: np.ndarray,
    sign: np.ndarray,
    spec: dict[str, Any],
) -> np.ndarray:
    """Keep fires that agree with the past return, and the requested side."""
    agree = spec.get("agree")
    if agree == "with":
        fired = fired & (np.sign(level) == np.sign(move)) & (np.abs(move) > 0.0)
    elif agree == "against":
        fired = fired & (np.sign(level) == -np.sign(move)) & (np.abs(move) > 0.0)
    side = str(spec.get("side", "both"))
    if side == "long":
        return fired & (sign > 0.0)
    if side == "short":
        return fired & (sign < 0.0)
    return fired


def _sized(
    fired: np.ndarray, sign: np.ndarray, magnitude: np.ndarray, size_name: str
) -> np.ndarray:
    """Position before the one-at-a-time hold. ``zclip`` is the magnitude clipped to [-1, 1]."""
    raw = np.zeros(sign.shape, dtype=np.float64)
    if size_name == "sign":
        raw[fired] = sign[fired]
    elif size_name == "imbalance":
        raw[fired] = magnitude[fired]
    else:
        raw[fired] = (np.clip(magnitude, -2.0, 2.0) / 2.0)[fired]
    return raw


def positions(
    panel: Panel,
    spec: dict[str, Any],
    day_ok: np.ndarray,
    cache: dict[tuple[Any, ...], np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float, np.ndarray]:
    """Signed held positions, forward yield bp, stress, desk round trip, and the threshold."""
    level, move, fwd, stress, cost = _features(panel, spec)
    direction = str(spec.get("direction", "continuation"))
    origin = str(spec.get("scale", "percentile"))
    level = _scaled_level(panel, spec, level, cache)
    scale = "percentile" if origin == "trail_volume" else origin
    source, gate_on, sign, key_name = _gate_parts(
        level, move, direction, scale, str(spec.get("gate", ""))
    )
    passed = source if scale == "z" else gate_on
    thr_key = (
        spec["thr_key"],
        key_name,
        float(spec.get("q", 0.0)),
        origin,
        int(spec.get("trail", TRAIL)),
    )
    thr = _threshold(cache, thr_key, passed, panel.segment, spec)
    fired, magnitude = _fired_and_size(level, gate_on, thr, scale, float(spec.get("zcut", 1.0)))
    fired = fired & np.isfinite(sign) & (np.abs(sign) == 1.0)
    fired = fired & day_ok[:, None] & clock_mask(str(spec.get("clocks", "all")))[None, :]
    entry_ok = spec.get("_entry_ok")
    if entry_ok is not None:
        fired = fired & np.asarray(entry_ok, dtype=bool)
    fired = _agree_and_side(fired, level, move, sign, spec)
    raw = _sized(fired, sign, magnitude, str(spec.get("size", "sign")))
    tradable = np.isfinite(fwd) & np.isfinite(stress)
    raw = np.where(tradable, raw, 0.0)
    return hold_positions(raw, int(spec.get("block", spec["h"]))), fwd, stress, cost, thr


def shift_days(level: np.ndarray, segment: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Same-clock flow from one earlier session drawn from the previous 20 in-segment days."""
    out = np.full_like(level, np.nan)
    for seg in np.unique(segment):
        if int(seg) < 0:
            continue
        idx = np.flatnonzero(segment == seg)
        for i, day in enumerate(idx):
            if i < 1:
                continue
            donor = int(rng.integers(max(0, i - TRAIL), i))
            out[day] = level[idx[donor]]
    return out


def window_packs(
    pos: np.ndarray,
    fwd: np.ndarray,
    stress: np.ndarray,
    cost: float,
    thr: np.ndarray,
    *,
    rows: np.ndarray,
) -> dict[str, Any]:
    """Desk and stress packs on sessions whose threshold exists. Flat sessions stay in the mean."""
    use = rows & np.isfinite(thr)
    weight = np.abs(pos)
    active = weight > 1e-12
    gross = np.where(active, pos * fwd, 0.0)
    desk = np.where(active, gross - weight * cost, 0.0)
    stress_net = np.where(active, gross - weight * stress, 0.0)
    taken = weight[use] > 1e-12
    weights = weight[use][taken]
    gross_taken = gross[use][taken]
    unit_gross = float(gross_taken.sum() / weights.sum()) if weights.size else math.nan
    return {
        "desk": pack_performance(desk.sum(axis=1)[use], desk[use][taken]),
        "stress": pack_performance(stress_net.sum(axis=1)[use], stress_net[use][taken]),
        "daily_desk": desk.sum(axis=1)[use],
        "daily_gross": gross.sum(axis=1)[use],
        "daily_abs": weight.sum(axis=1)[use],
        "unit_gross_bp": unit_gross,
        "use": use,
    }
