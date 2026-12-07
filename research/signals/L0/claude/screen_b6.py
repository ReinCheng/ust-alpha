"""L0 batch screen 6 (Claude): CSR-1 calendar-spread residual mean reversion on extract ``l0b6``.

Card and fixed rules: ``research/signals/L0/batch_2026-12-06f.md`` (sizing in ``power_b6.md``).
Development sessions only (2010-06-07..2018-12-31, filtered on load); ZN (H1, S2) and ZB (S1).

Run: ``USTALPHA_DATA_DIR=<repo>/data/studies/l0b6 .venv/bin/python
research/signals/L0/claude/screen_b6.py``. Writes ``results_b6.json`` and ``trials_b6.jsonl`` next
to this file: aggregates only, no price levels, no cost parameters, no ledger on disk.

Clock. Bars are stamped at their UTC start and converted to America/New_York (``zoneinfo``). The
exchange calendar of a root is every session with a front-outright bar. The pair of a session
(front, next, listed front-next spread) is the extract's ``fnd`` column (exchange calendar, as
ROLL-2).

Mark. A session's spread mark is the close of the listed spread's last bar starting 14:00-14:59
New York; a session without one is unmarked. The front and neighbour 14:59 marks are the same rule
on the front outright bars (PROCESS 2b C1: the 14:59 bar, else the last bar 14:00-14:59).

Changes (PROCESS 2b C1). On each marked session t the 1-session change is taken from the previous
marked session (unmarked sessions are skipped, the change counts as one), and only inside one pair:
the spread mark, the front mark and the neighbour mark must exist on both dates and the front and
the neighbour contract must be the same on both. y = spread change in front-leg yield bp; x1 = the
front yield change; x2 = the neighbour's yield change minus the front's (each in its own yield bp).

Units (card). bp = points x 100 / duration (ZF 4.4, ZN 6.3, ZB 15): a point of price is 1% of par,
so this is the yield move of the front leg per unit DV01; USD at 3k DV01 = 3,000 x bp. Spread P&L
= side x spread change; the listed spread is front minus next.

Residual. OLS with intercept of y on (x1, x2) over the previous 20 marked sessions (t-20..t-1 in
marked-session order) whose change exists (at least 12); e_t = y_t - fitted. z_t = e_t / sd(e over
the previous 60 marked sessions, finite only, at least 30, ddof 1). Both use rows before t only.

Trade. |z_t| > 2: side = -sign(z_t) (H1, S1) or +sign(z_t) (S2). Entry fill = close of the first
spread bar starting 15:00-15:14 on t; else the first spread bar starting 14:00-14:59 of the next
exchange session in the same pair; else no trade. No entry on a session at or after FND-2 of its
pair ("within two sessions of FND"). Exit: walking the marked sessions after the entry session in
the same pair: the first whose z has crossed zero (z x sign(z_t) <= 0) exits at its mark; else the
FND-1 session (or, if FND-1 is unmarked, the first marked session after it) forces an exit at its
mark; else the third marked session exits at its mark. A trade without an exit (data end) is
censored and counted. Triggers are not netted: an entry while an earlier trade is open is its own
event (counted as overlapping).

Cost. ``spread-v1``: one listed-spread tick of the pair plus USD 2.50 per contract per leg per round
trip (USD 5 a spread = 0.005 points), in bp with the front duration. Stress (H1): the same trades
priced by legging the outrights (front and next close of the last bar at or before the spread fill
minute in the same session) at four ``desk-v1`` orders at USD 3k DV01 (two a leg).

Statistics: per-event net series in entry order, Newey-West t lag 5; sub-periods by entry year;
MDE = 2 x sd(net) / sqrt(4 x events per year), events per year over the span from the first session
with a z to 2018-12-31.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost


def _load_b1() -> ModuleType:
    path = Path(__file__).with_name("screen.py")
    spec = importlib.util.spec_from_file_location("l0b1_claude_screen", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


B1: Final = _load_b1()
nw_t = B1.nw_t

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261206"
COST_ID: Final = "spread-v1"
STRESS_COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final[date] = B1.DEV_START
DEV_END: Final[date] = B1.DEV_END
SUBPERIODS: Final[dict[str, tuple[int, int]]] = B1.SUBPERIODS
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {"ZF": 4.4, "ZN": 6.3, "ZB": 15.0}
NEIGHBOUR: Final[dict[str, str]] = {"ZN": "ZF", "ZB": "ZN"}
FEE_POINTS_RT: Final = 2 * 2.50 / 1000.0  # USD 2.50 per contract per leg per round trip
NW_LAG: Final = 5
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0
BEST_REMOVED: Final = 5
REG_WINDOW: Final = 20
REG_MIN: Final = 12
Z_WINDOW: Final = 60
Z_MIN: Final = 30
Z_ENTRY: Final = 2.0
HOLD_MARKS: Final = 3
LEGS: Final = ("front", "next", "spread")
BAR_COLS: Final = ("ts", "session_date", "close", "leg", "fnd")


def hm(text: str) -> int:
    """Minutes after New York midnight of ``"HH:MM"``."""
    h, m = text.split(":")
    return int(h) * 60 + int(m)


MARK_FROM: Final = hm("14:00")
MARK_TO: Final = hm("14:59")
ENTRY_FROM: Final = hm("15:00")
ENTRY_TO: Final = hm("15:14")


# ---------------------------------------------------------------------------------------------
# Bars and marks
# ---------------------------------------------------------------------------------------------


def prepare(bars: pd.DataFrame) -> pd.DataFrame:
    """Sort by time and add ``minute`` (New York minutes after midnight of the bar start).

    Args:
        bars: 1-minute bars with ``ts`` (tz-aware UTC bar start), ``session_date`` (date),
            ``close``, ``leg`` (front | next | spread) and ``fnd`` (the pair's first notice day).

    Returns:
        A sorted copy with ``minute``.
    """
    missing = [c for c in BAR_COLS if c not in bars.columns]
    if missing:
        msg = f"bars: missing columns {missing}"
        raise KeyError(msg)
    if bars.empty:
        msg = "bars: no rows"
        raise ValueError(msg)
    if getattr(bars["ts"].dt, "tz", None) is None:
        msg = "bars: ts must be tz-aware UTC"
        raise ValueError(msg)
    out = bars.sort_values("ts", kind="stable").reset_index(drop=True)
    ny = out["ts"].dt.tz_convert(NY)
    return out.assign(minute=(ny.dt.hour * 60 + ny.dt.minute).to_numpy())


def window_bar(bars: pd.DataFrame, lo: int, hi: int, *, last: bool) -> pd.DataFrame:
    """Per session, the last (or first) bar starting in New York minutes ``lo..hi`` inclusive.

    Returns:
        Indexed by ``session_date`` (sessions with such a bar only): ``price`` (its close),
        ``minute`` and ``fnd``. Uses bars of that session inside the window only.
    """
    sel = bars.loc[(bars["minute"] >= lo) & (bars["minute"] <= hi)]
    g = sel.groupby("session_date", sort=True)
    pick = g.tail(1) if last else g.head(1)
    return pd.DataFrame(
        {
            "price": pick["close"].to_numpy(dtype=float),
            "minute": pick["minute"].to_numpy(),
            "fnd": pick["fnd"].to_numpy(),
        },
        index=pd.Index(pick["session_date"].to_numpy(), name="session_date"),
    ).sort_index()


def build_panel(bars: pd.DataFrame, nb_bars: pd.DataFrame) -> pd.DataFrame:
    """One row per exchange session of the root: pair, spread, front and neighbour 14:59 marks.

    Args:
        bars: ``prepare`` output for the root (all three legs).
        nb_bars: ``prepare`` output for the curve neighbour (its front leg is used).

    Returns:
        Indexed by ``session_date`` (sessions with a front bar): ``fnd`` (pair), ``s_mark``,
        ``s_minute``, ``f_mark``, ``nb_mark``, ``nb_fnd``. A mark at t uses bars of t up to 14:59.
    """
    front = bars.loc[bars["leg"] == "front"]
    spread = bars.loc[bars["leg"] == "spread"]
    nb = nb_bars.loc[nb_bars["leg"] == "front"]
    sessions = pd.Index(sorted(front["session_date"].unique()), name="session_date")
    pair = front.groupby("session_date", sort=True)["fnd"].first().reindex(sessions)
    s = window_bar(spread, MARK_FROM, MARK_TO, last=True).reindex(sessions)
    f = window_bar(front, MARK_FROM, MARK_TO, last=True).reindex(sessions)
    n = window_bar(nb, MARK_FROM, MARK_TO, last=True).reindex(sessions)
    return pd.DataFrame(
        {
            "fnd": pair.to_numpy(),
            "s_mark": s["price"].to_numpy(),
            "s_minute": s["minute"].to_numpy(),
            "f_mark": f["price"].to_numpy(),
            "nb_mark": n["price"].to_numpy(),
            "nb_fnd": n["fnd"].to_numpy(),
        },
        index=sessions,
    )


def marked_changes(panel: pd.DataFrame, d: float, d_nb: float) -> pd.DataFrame:
    """Marked sessions with the C1 change from the previous marked session (yield bp).

    Args:
        panel: ``build_panel`` output.
        d: front duration proxy.
        d_nb: the neighbour's duration proxy.

    Returns:
        Rows of the marked sessions (in order): ``fnd``, ``s_mark``, ``y`` (spread change, front-leg
        yield bp), ``x1`` (front yield change, bp), ``x2`` (neighbour minus front yield change, bp).
        A change is NaN across a pair change, a neighbour contract change, or a missing front or
        neighbour mark on either date.
    """
    m = panel.loc[panel["s_mark"].notna()]
    same = m["fnd"].eq(m["fnd"].shift(1))
    same_nb = m["nb_fnd"].eq(m["nb_fnd"].shift(1))
    y = (100.0 * m["s_mark"].diff() / d).where(same)
    dy_f = (-100.0 * m["f_mark"].diff() / d).where(same)
    dy_nb = (-100.0 * m["nb_mark"].diff() / d_nb).where(same & same_nb)
    return pd.DataFrame(
        {
            "fnd": m["fnd"].to_numpy(),
            "s_mark": m["s_mark"].to_numpy(),
            "y": y.to_numpy(),
            "x1": dy_f.to_numpy(),
            "x2": (dy_nb - dy_f).to_numpy(),
        },
        index=m.index,
    )


def trailing_residuals(
    y: np.ndarray, x: np.ndarray, window: int = REG_WINDOW, min_obs: int = REG_MIN
) -> np.ndarray:
    """Out-of-sample OLS residual (with intercept) at each row, fitted on rows t-window..t-1.

    Rows with a NaN are skipped in the fit; the residual is NaN when fewer than ``min_obs`` of the
    ``window`` previous rows are usable or row t has a NaN. Row t uses rows <= t only.
    """
    n = len(y)
    out = np.full(n, np.nan)
    design = np.column_stack([np.ones(n), x])
    ok = np.isfinite(y) & np.isfinite(design).all(axis=1)
    for t in range(n):
        if not ok[t]:
            continue
        lo = max(t - window, 0)
        rows = np.arange(lo, t)[ok[lo:t]]
        if len(rows) < min_obs:
            continue
        beta, *_ = np.linalg.lstsq(design[rows], y[rows], rcond=None)
        out[t] = y[t] - design[t] @ beta
    return out


def trailing_z(e: np.ndarray, window: int = Z_WINDOW, min_obs: int = Z_MIN) -> np.ndarray:
    """``e[t]`` over the sd (ddof 1) of the finite values among ``e[t-window..t-1]``."""
    s = pd.Series(np.asarray(e, dtype=float))
    sd = s.shift(1).rolling(window, min_periods=min_obs).std()
    return np.asarray(s / sd.where(sd > 0))


def signal_table(panel: pd.DataFrame, d: float, d_nb: float) -> pd.DataFrame:
    """Marked sessions with change, residual ``e`` and ``z`` (see ``marked_changes``)."""
    ch = marked_changes(panel, d, d_nb)
    e = trailing_residuals(ch["y"].to_numpy(), ch[["x1", "x2"]].to_numpy())
    return ch.assign(e=e, z=trailing_z(e))


# ---------------------------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------------------------


def entry_fill(
    t: date, pair: date, panel: pd.DataFrame, first_after: pd.DataFrame, first_mark: pd.DataFrame
) -> tuple[date, int, float, str] | str:
    """Entry fill of a signal on marked session ``t`` of ``pair`` (card rule).

    Args:
        t: signal session.
        pair: the FND of the signal session's pair.
        panel: ``build_panel`` output (exchange calendar and pairs).
        first_after: first spread bar starting 15:00-15:14 per session (``window_bar``).
        first_mark: first spread bar starting 14:00-14:59 per session.

    Returns:
        (entry session, bar minute, close, how) or ``"no_fill"``. The fill bar starts after the
        14:59 mark of ``t`` (15:00 or later on t, or the next exchange session of the same pair).
    """
    if t in first_after.index and first_after.loc[t, "fnd"] == pair:
        return t, int(first_after.loc[t, "minute"]), float(first_after.loc[t, "price"]), "fill_1500"
    i = panel.index.get_loc(t)
    if not isinstance(i, int) or i + 1 >= len(panel):
        return "no_fill"
    nxt = panel.index[i + 1]
    if panel["fnd"].iloc[i + 1] != pair or nxt not in first_mark.index:
        return "no_fill"
    if first_mark.loc[nxt, "fnd"] != pair:
        return "no_fill"
    row = first_mark.loc[nxt]
    return nxt, int(row["minute"]), float(row["price"]), "fill_next_session"


def exit_session(
    sig: pd.DataFrame, t: date, ent_day: date, *, pair: date, fpd: date, sgn: float
) -> tuple[date, str] | None:
    """Exit session and reason, walking the marked sessions after the entry session (card rule).

    Args:
        sig: ``signal_table`` output.
        t: signal session.
        ent_day: entry session.
        pair: the pair's FND.
        fpd: the pair's FND-1 session.
        sgn: sign of the entry z.

    Returns:
        (session, ``z_cross`` | ``fnd_forced`` | ``fnd_forced_after`` | ``third_mark``), or None
        when the data or the pair ends first (censored).
    """
    after = sig.loc[(sig.index > ent_day) & (sig.index > t)]
    for k, (s, row) in enumerate(after.iterrows(), start=1):
        if row["fnd"] != pair:
            return None
        zs = float(row["z"])
        if math.isfinite(zs) and zs * sgn <= 0:
            return s, "z_cross"
        if s >= fpd:
            return s, "fnd_forced" if s == fpd else "fnd_forced_after"
        if k == HOLD_MARKS:
            return s, "third_mark"
    return None


def simulate(
    sig: pd.DataFrame,
    panel: pd.DataFrame,
    spread_bars: pd.DataFrame,
    rolls: pd.DataFrame,
    *,
    reverse: bool = False,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """CSR-1 trades from the signal table (card rules; see the module docstring).

    Args:
        sig: ``signal_table`` output.
        panel: ``build_panel`` output (exchange calendar, pairs).
        spread_bars: ``prepare`` output, listed-spread rows.
        rolls: the extract's roll schedule (``fnd``, ``fnd_m2``, ``fpd``, ``spread_tick``) of the
            root.
        reverse: S2 control (momentum side).

    Returns:
        (trades: ``signal``, ``z``, ``side``, ``entry_session``, ``entry_minute``, ``entry_px``,
        ``exit_session``, ``exit_minute``, ``exit_px``, ``reason``, ``fnd``, ``tick``,
        ``overlap``; counts of the funnel).
    """
    r = rolls.set_index("fnd")
    first_after = window_bar(spread_bars, ENTRY_FROM, ENTRY_TO, last=False)
    first_mark = window_bar(spread_bars, MARK_FROM, MARK_TO, last=False)
    counts = dict.fromkeys(
        ("near_fnd", "no_fill", "near_fnd_fallback", "censored", "fill_1500", "fill_next_session"),
        0,
    )
    rows: list[dict[str, Any]] = []
    hits = sig.loc[sig["z"].abs() > Z_ENTRY]
    counts["z_gt_2"] = len(hits)
    for t, row in hits.iterrows():
        pair = row["fnd"]
        fnd_m2, fpd = r.loc[pair, "fnd_m2"], r.loc[pair, "fpd"]
        if t >= fnd_m2:
            counts["near_fnd"] += 1
            continue
        fill = entry_fill(t, pair, panel, first_after, first_mark)
        if isinstance(fill, str):
            counts[fill] += 1
            continue
        ent_day, ent_min, ent_px, how = fill
        if ent_day >= fnd_m2:
            counts["near_fnd_fallback"] += 1
            continue
        sgn = float(np.sign(row["z"]))
        exit_ = exit_session(sig, t, ent_day, pair=pair, fpd=fpd, sgn=sgn)
        if exit_ is None:
            counts["censored"] += 1
            continue
        counts[how] += 1
        ex_day, reason = exit_
        rows.append(
            {
                "signal": t,
                "z": float(row["z"]),
                "side": sgn if reverse else -sgn,
                "entry_session": ent_day,
                "entry_minute": ent_min,
                "entry_px": ent_px,
                "exit_session": ex_day,
                "exit_minute": int(panel.loc[ex_day, "s_minute"]),
                "exit_px": float(sig.loc[ex_day, "s_mark"]),
                "reason": reason,
                "fnd": pair,
                "tick": float(r.loc[pair, "spread_tick"]),
            }
        )
    tr = pd.DataFrame(rows)
    if tr.empty:
        counts |= {"traded": 0, "overlapping": 0}
        return tr, counts
    exits = pd.to_datetime(tr["exit_session"])
    prev_exit = exits.cummax().shift(1)
    tr = tr.assign(overlap=(pd.to_datetime(tr["entry_session"]) <= prev_exit).to_numpy())
    counts |= {"traded": len(tr), "overlapping": int(tr["overlap"].sum())}
    for reason in ("z_cross", "third_mark", "fnd_forced", "fnd_forced_after"):
        counts[f"exit_{reason}"] = int((tr["reason"] == reason).sum())
    return tr, counts


def spread_v1_bp(tick: np.ndarray | float, d: float) -> np.ndarray:
    """``spread-v1`` round trip, front-leg yield bp: (tick + USD 5 of fees in points) x 100 / d."""
    return np.asarray((np.asarray(tick, dtype=float) + FEE_POINTS_RT) * 100.0 / d)


def gross_bp(tr: pd.DataFrame, d: float) -> np.ndarray:
    """Side x spread change from entry to exit, front-leg yield bp."""
    return np.asarray(tr["side"] * (tr["exit_px"] - tr["entry_px"]) * 100.0 / d, dtype=float)


def price_asof(bars: pd.DataFrame, day: date, minute: int) -> tuple[float, float]:
    """Close of the last bar of ``bars`` in session ``day`` starting at or before ``minute``.

    Returns:
        (close, minutes between that bar's start and ``minute``); (NaN, NaN) without such a bar.
    """
    b = bars.loc[(bars["session_date"] == day) & (bars["minute"] <= minute)]
    if b.empty:
        return math.nan, math.nan
    return float(b["close"].iloc[-1]), float(minute - b["minute"].iloc[-1])


def legged_gross_bp(
    tr: pd.DataFrame, bars: pd.DataFrame, d: float
) -> tuple[np.ndarray, np.ndarray]:
    """The trades priced by legging: side x change of (front - next) closes at the fill minutes.

    Each leg's price is the close of its last bar at or before the spread fill minute in the same
    session (NaN when the leg has no bar by then).

    Returns:
        (gross bp per trade, the largest staleness in minutes of the four leg prices per trade).
    """
    legs = {leg: bars.loc[bars["leg"] == leg] for leg in ("front", "next")}
    out = np.full(len(tr), np.nan)
    stale = np.full(len(tr), np.nan)
    for i, row in enumerate(tr.itertuples()):
        px = [
            price_asof(legs[leg], day, minute)
            for day, minute in ((row.entry_session, row.entry_minute),
                                (row.exit_session, row.exit_minute))
            for leg in ("front", "next")
        ]  # fmt: skip
        (f0, _), (n0, _), (f1, _), (n1, _) = px
        out[i] = row.side * ((f1 - n1) - (f0 - n0)) * 100.0 / d
        stale[i] = max(m for _, m in px)
    return out, stale


# ---------------------------------------------------------------------------------------------
# Statistics and rules
# ---------------------------------------------------------------------------------------------


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else math.nan


def arm_stats(
    years: np.ndarray, g: np.ndarray, cost: np.ndarray, span_years: float
) -> dict[str, Any]:
    """Per-event statistics of one arm (yield bp per trade; events in entry order).

    Args:
        years: entry year of each event.
        g: gross bp per event.
        cost: round-trip cost bp per event.
        span_years: years from the first session with a z to the end of development.

    Returns:
        Counts, means, Newey-West t (lag 5), hit rate, sub-periods, best-5-removed, the four-year
        validation MDE (t 2) and the average cost.
    """
    net = g - cost
    n = len(g)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    per_year = n / span_years
    sub = {}
    for name, (y0, y1) in SUBPERIODS.items():
        s = (years >= y0) & (years <= y1)
        sub[name] = {"n": int(s.sum()), "mean_gross_bp": _mean(g[s]), "mean_net_bp": _mean(net[s]),
                     "nw_t_net": nw_t(net[s], NW_LAG)}  # fmt: skip
    keep = np.ones(n, dtype=bool)
    keep[np.argsort(-net, kind="stable")[:BEST_REMOVED]] = False
    exp_n = per_year * VALIDATION_YEARS
    mean_cost = _mean(cost)
    return {
        "events": n,
        "span_years": span_years,
        "events_per_year": per_year,
        "mean_gross_bp": _mean(g),
        "mean_net_bp": _mean(net),
        "mean_cost_bp": mean_cost,
        "sd_net_bp": sd,
        "nw_lag": NW_LAG,
        "nw_t_gross": nw_t(g, NW_LAG),
        "nw_t_net": nw_t(net, NW_LAG),
        "hit_rate_net": float((net > 0).mean()) if n else math.nan,
        "gross_over_round_trip": _mean(g) / mean_cost if mean_cost > 0 else math.nan,
        "usd_per_trade_net": _mean(net) * 1000.0 * DECISION_K,
        "best5_removed_mean_net_bp": _mean(net[keep]),
        "best5_removed_nw_t_net": nw_t(net[keep], NW_LAG),
        "subperiods": sub,
        "validation_expected_n_4y": exp_n,
        "validation_mde_bp": T_GATE * sd / math.sqrt(exp_n) if exp_n > 0 else math.nan,
    }


RULE_KEYS: Final = ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                    "validation_mde_le_dev_mean")  # fmt: skip


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four L0 pass rules of the card (net readings, as earlier screens)."""
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["mean_net_bp"] > 0)
    mde = st["validation_mde_bp"]
    out = {
        "net_t_ge_2": bool(st["nw_t_net"] >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= st["mean_net_bp"]),
    }
    out["all_pass"] = all(out[k] for k in RULE_KEYS)
    return out


# ---------------------------------------------------------------------------------------------
# Logging, output and the run
# ---------------------------------------------------------------------------------------------


def trial_row(
    cand: str, st: Mapping[str, Any], rl: Mapping[str, Any], code: str, *, cost_id: str, extra: str
) -> dict[str, Any]:
    """One trials row (b5 format): the decision metric, event net NW t."""
    t = float(st["nw_t_net"])
    ok = math.isfinite(t)
    failed = [k for k in RULE_KEYS if not rl[k]]
    note = (
        f"{extra}event net NW t (lag {NW_LAG}); mean gross {st['mean_gross_bp']:.3f} bp "
        f"(gross t {st['nw_t_gross']:.2f}), net {st['mean_net_bp']:.3f} bp, "
        f"{st['events_per_year']:.1f} events/yr, MDE {st['validation_mde_bp']:.3f} bp; "
        f"rules failed: {', '.join(failed) or 'none'}; "
        + ("passes to L1" if rl["all_pass"] else "stops at L0")
    )
    if not ok:
        note += "; not computable (too few events)"
    return {"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE, "metric": "nw_t",
            "value": round(t, 6) if ok else None, "unit": "t", "n_obs": int(st["events"]),
            "cost_id": cost_id, "code": code, "status": "ok" if ok else "failed",
            "note": note}  # fmt: skip


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def read_bars(root: str) -> pd.DataFrame:
    """Development rows of one root from the extract (sessions outside are never loaded)."""
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    filt = [("session_date", ">=", DEV_START), ("session_date", "<=", DEV_END)]
    bars = pd.read_parquet(path, columns=list(BAR_COLS), filters=filt)
    return prepare(bars.assign(session_date=pd.to_datetime(bars["session_date"]).dt.date))


def run_root(
    root: str, bars: Mapping[str, pd.DataFrame], rolls: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, int], float]:
    """Panel, signal table, H1-side trades, funnel counts and the span in years of one root."""
    b = bars[root]
    panel = build_panel(b, bars[NEIGHBOUR[root]])
    sig = signal_table(panel, DURATION[root], DURATION[NEIGHBOUR[root]])
    tr, counts = simulate(sig, panel, b.loc[b["leg"] == "spread"], rolls[rolls["root"] == root])
    with_z = sig.index[np.isfinite(sig["z"].to_numpy())]
    first = min(with_z) if len(with_z) else DEV_END
    funnel = {
        "sessions": len(panel),
        "marked_sessions": len(sig),
        "marked_share": len(sig) / len(panel),
        "with_change": int(np.isfinite(sig[["y", "x1", "x2"]].to_numpy()).all(axis=1).sum()),
        "with_residual": int(np.isfinite(sig["e"]).sum()),
        "with_z": len(with_z),
    } | counts
    return panel, sig, tr, funnel, ((DEV_END - first).days + 1) / 365.25


def main() -> int:
    """Read the extract, screen CSR-1 (H1 ZN, S1 ZB, S2 reversed ZN), write results and trials."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    code_b1 = hashlib.sha256(Path(__file__).with_name("screen.py").read_bytes()).hexdigest()
    desk = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    bars = {r: read_bars(r) for r in ("ZF", "ZN", "ZB")}
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    log: list[dict[str, Any]] = []
    arms: dict[str, Any] = {}
    trades: dict[str, pd.DataFrame] = {}
    for root in ("ZN", "ZB"):
        _, _, tr, funnel, span = run_root(root, bars, rolls)
        trades[root] = tr
        d = DURATION[root]
        g = gross_bp(tr, d)
        cost = spread_v1_bp(tr["tick"].to_numpy(), d)
        yrs = np.array([s.year for s in tr["entry_session"]])
        sides = [("H1", 1.0), ("S2", -1.0)] if root == "ZN" else [("S1", 1.0)]
        for arm, sign in sides:
            st = arm_stats(yrs, sign * g, cost, span)
            rl = rules(st)
            log.append(trial_row(f"CSR-1/{arm}/l0b6", st, rl, code, cost_id=COST_ID, extra=""))
            arms[arm] = {"root": root, "neighbour": NEIGHBOUR[root], "stats": st, "rules": rl,
                         "funnel": funnel,
                         "z_gt_2_per_year": funnel["z_gt_2"] / span}  # fmt: skip
    # Legged stress for H1: same trades, outright prices, four desk-v1 orders at 3k.
    tr = trades["ZN"]
    lg, stale = legged_gross_bp(tr, bars["ZN"], DURATION["ZN"])
    ok = np.isfinite(lg)
    order = desk["ZN"].order_cost_bp(DECISION_K)
    cost4 = np.full(int(ok.sum()), 4.0 * order)
    yrs = np.array([s.year for s in tr["entry_session"]])[ok]
    st = arm_stats(yrs, lg[ok], cost4, arms["H1"]["stats"]["span_years"])
    rl = rules(st)
    listed_g = gross_bp(tr, DURATION["ZN"])
    log.append(trial_row("CSR-1/H1/l0b6", st, rl, code, cost_id=STRESS_COST_ID,
                         extra="stress: H1 legged at desk-v1 (4 orders at 3k); "))  # fmt: skip
    stress = {
        "events_priced": int(ok.sum()),
        "events_dropped_no_leg_price": int((~ok).sum()),
        "orders_per_trade": 4,
        "leg_price_stale_over_5min_share": float((stale[ok] > 5).mean()),
        "leg_price_stale_over_60min_share": float((stale[ok] > 60).mean()),
        "leg_price_stale_median_min": float(np.median(stale[ok])),
        "sd_listed_gross_bp_same_trades": float(np.std(listed_g[ok], ddof=1)),
        "stats": st,
        "rules": rl,
        "listed_gross_at_desk_cost_mean_net_bp": _mean(listed_g - 4.0 * order),
        "legged_minus_listed_gross_mean_bp": _mean(lg[ok] - listed_g[ok]),
    }
    verdict = "passes to L1" if arms["H1"]["rules"]["all_pass"] else "stops at L0"
    s2_note = (
        "H1 and S2 both positive: not mean reversion"
        if arms["H1"]["stats"]["mean_net_bp"] > 0 and arms["S2"]["stats"]["mean_net_bp"] > 0
        else "H1 and S2 not both positive"
    )
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "stress_cost_id": STRESS_COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "helpers_screen_py_sha256": code_b1,
        "units": "front-leg yield bp per trade at USD 3k DV01 of the front leg "
        "(bp = points x 100 / duration; ZN 6.3, ZB 15, ZF 4.4); USD = 3,000 x bp",
        "CSR-1": {
            "H1": arms["H1"],
            "S1": arms["S1"],
            "S2": arms["S2"],
            "stress_H1_legged": stress,
            "control": s2_note,
            "verdict": verdict,
        },
    }
    (OUT / "results_b6.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials_b6.jsonl").open("w") as f:
        f.writelines(json.dumps(row) + "\n" for row in log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
