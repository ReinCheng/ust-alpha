"""L0 batch 16 screen (Claude agent B): cards M10-M14 on the sleeve track.

Cards M10 JPY-1, M11 OILCRV-1, M12 VIXREV-1, M13 STIRCARRY-1 and M14 STIRMR-1.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_b16_sleeves.md`` (binding; its "sleeve
track" section fixes windows, clock, costs and both verdicts). Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b16b/screen_b16b.py

Every card is a signal function ``f(window) -> target units per leg`` run through the shared
harness ``ustalpha.screen.run_card`` (development 2010-06-07..2018-12-31, validation 2019-2022;
nothing dated 2023-01-01 or later is read). Writes ``results.json``, ``trials.jsonl`` and two
aggregate figures next to this file: no price level, no trade ledger, no cost parameter.

Rulings (written before any return was computed; the most literal reading where a card is open)
------------------------------------------------------------------------------------------------
Common
- C1 Harness conventions apply unchanged (``ustalpha.screen.engine``): 15:00 New York marks,
  execution at the first mark strictly after the decision time, no return across a roll, every leg
  USD 3k DV01 per unit (Treasury DV01 from the GSW synthetic CTD), ``desk-v1`` Treasury orders,
  ``tick-v1`` STIR orders, each window simulated flat to flat.
- C2 "Hold N sessions" counts the marked sessions of the card's first leg (the reference calendar):
  a trigger executed at mark k is held after marks k..k+N-1 and closed at mark k+N, so it earns N
  session returns. The exit row is dated 15:00 New York of session k+N-1, which every leg executes
  at its next mark. Each observation on which the condition holds is a trigger (not only the first
  crossing); a new trigger restarts the N-session hold from its own execution mark, so a run of
  triggers extends the position, and the latest trigger's side wins when two overlap.
- C3 Decision times: settlement inputs (6J, CL) at their ``available_at`` (running maximum over
  rows, so a change never precedes the earlier settlements it uses); the STIR strip at its
  ``available_at`` (snapshot cutoff, about 12:00-13:00 New York the next day); VIX (FRED close of
  date d) at 24:00 New York of d, i.e. the next session's 15:00 mark, as the card says.
- C4 Rows whose decision time lies after the window's last mark never execute and are dropped
  before the harness sees them (this also keeps a 2022-12-30 input published on 2023-01-03 out of
  the target). Lookback rows before the window start are kept: the harness enters the position in
  force at the window's first mark.
- C5 Secondaries: one per card, as written. Holm inside the card over the family {H1, S1}: p is the
  two-sided normal p of the development daily-net Newey-West t (lag 10), adjusted by Holm (m = 2);
  the same is reported for validation. H1 alone decides; secondaries are never admitted.
- C6 Long/short apart: the harness's trade ``direction`` is the sign of the first leg at entry. Leg
  order is chosen so that +1 is the card's named first trade: M10/M12 long/short ZN (or ZT);
  M11 ``ZT`` first, so +1 = steepener (long ZT / short ZN); M13 ``REDS`` first, so +1 = long reds;
  M14 ``GREENS`` first, so +1 = flattener (long greens / short reds).

M10 JPY-1 (H1 threshold 2.5%, S1 2.0%)
- J1 6J (USD per JPY; a rise is yen strength) from ``marks.settlement_marks``. The 5-session change
  at settlement row d is ``exp(sum of the last five same-contract log returns) - 1`` (rows = 6J
  settlement trade dates; the harness's ``log_ret`` never spans two contracts, so the chain does not
  cross a roll). "Above +2.5%" is strict: change > 0.025. Trigger: ZN +1 for 5 ZN sessions.

M11 OILCRV-1 (H1 15%, S1 20%)
- O1 CL front settlement, ``log_ret`` chained over the last ten CL settlement rows (a log change, as
  the card says). Change > +0.15: steepener (ZT +1, ZN -1) for 10 ZN sessions; change < -0.15:
  flattener (ZT -1, ZN +1). "2s10s" = ZT / ZN, DV01-neutral (one unit each), as card M5 defines it.

M12 VIXREV-1 (H1 ZN, S1 ZT)
- V1 ``data/macro/vix.csv`` (FRED VIXCLS close), missing values dropped; "5 sessions" = five VIX
  observations back. Trigger when ``vix_d / vix_{d-5} - 1 > 0.40`` and ``vix_d > 20`` (both
  strict): short one unit for 10 sessions of the traded leg's own calendar, from the first 15:00
  mark after 24:00 New York of d.

M13 STIRCARRY-1 (H1 long-short, S1 long-only)
- S1 Packs (harness ``stir_pack``): whites (1, 4), reds (5, 8), greens (9, 12); pack rate =
  ``level_bp`` (mean rate of the legs held after the settlement).
- S2 "Its rate minus the rate of the adjacent nearer pack, per quarter of roll": the adjacent nearer
  pack of reds is whites and of greens is reds; adjacent packs are four quarters apart, so
  roll-down = (rate - nearer pack rate) / 4. **Whites have no nearer pack in the strip** (forward
  position 1 is the front quarterly; there is no futures pack before it), so their roll-down is
  undefined and they are never ranked: the ranking is over reds and greens only, and no input the
  card does not name (spot or fed funds) is added. Positive roll-down = the pack's rate is expected
  to fall toward the nearer pack's = a gain for a long position.
- S3 Volatility = sample sd (ddof 1) of the pack's daily same-contract rate change (``change_bp``)
  over the last 63 strip trade dates on which all three packs are marked (current included; 63
  rows required). Score = roll-down / volatility.
- S4 "Every Friday": for each calendar Friday the inputs are the latest strip trade date whose
  ``available_at`` is before 15:00 New York that Friday (normally Thursday's settlement), and the
  decision time is that ``available_at``; it executes at the next pack settlement mark (Friday
  15:00, or the next session if Friday has none). Long the highest score, short the lowest (one
  unit each, DV01-neutral; tie or a missing score: flat). "Hold one week" = 5 sessions of the
  reds calendar; the next Friday's decision replaces it. S1 long-only: +1 the highest-score pack,
  nothing short.

M14 STIRMR-1 (H1 |z| >= 2, S1 |z| >= 1.5)
- R1 Slope = greens ``level_bp`` minus reds ``level_bp`` on common strip trade dates; z = (slope -
  rolling 126-row mean) / rolling 126-row sd (ddof 1), current row included, 126 rows required.
  Pack re-formations and the GE -> SR3 switch (2022-06-06) move the level as the card's slope
  definition implies; nothing is adjusted. z >= +2: flatten (GREENS +1, REDS -1) for 15 sessions of
  the greens calendar; z <= -2: steepen (GREENS -1, REDS +1). Decision time = the strip
  ``available_at`` of the trade date.
"""

import json
import logging
import math
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import matplotlib as mpl
import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.screen import (
    CardResult,
    LegSpec,
    Window,
    dumps_rows,
    marks,
    run_card,
    stir_pack,
    treasury,
    window,
)

mpl.use("Agg")
import matplotlib.pyplot as plt

LOG = logging.getLogger("screen_b16b")
NY: Final = "America/New_York"
OUT_DIR: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-b16b-r0-20261207"
VIX_PATH: Final = DATA_DIR / "macro" / "vix.csv"
WHITES: Final = (1, 4)
REDS: Final = (5, 8)
GREENS: Final = (9, 12)
SERIES_BLUE: Final = "#257de0"
INK: Final = "#2b2b2b"
INK_2: Final = "#6b6b6b"
GRID: Final = "#e4e4e4"


# ------------------------------------------------------------------ pure helpers


def ny_at(days: Sequence[date], hour: int = 15) -> pd.DatetimeIndex:
    """``hour``:00 New York on each date, as UTC timestamps."""
    local = pd.DatetimeIndex(pd.to_datetime(list(days))) + pd.Timedelta(hours=hour)
    return local.tz_localize(NY).tz_convert("UTC")


def end_of_day(days: Sequence[date]) -> pd.DatetimeIndex:
    """24:00 New York of each date (the harness meaning of a date label), as UTC timestamps."""
    nxt = pd.DatetimeIndex(pd.to_datetime([d + timedelta(days=1) for d in days]))
    return nxt.tz_localize(NY).tz_convert("UTC")


def hold_target(
    triggers: pd.DataFrame,
    n_hold: int,
    mark_times: pd.DatetimeIndex,
    session_dates: Sequence[date],
) -> pd.DataFrame:
    """Target rows that hold each trigger's leg vector for ``n_hold`` reference sessions (C2).

    Args:
        triggers: index = tz-aware decision times, columns = legs, values = units at entry.
        n_hold: sessions held (returns earned) per trigger.
        mark_times: execution times of the reference leg's marks (ascending, UTC).
        session_dates: the session date of each mark.

    Returns:
        Target frame (tz-aware UTC index, columns = legs) for ``engine.simulate``: one row at each
        trigger time whose execution changes or restarts the position, and one row dated 15:00 New
        York of session k+N-1 where a hold expires. Triggers executing after the last mark are
        dropped.
    """
    if n_hold < 1:
        msg = "n_hold must be >= 1"
        raise ValueError(msg)
    legs = list(triggers.columns)
    trig = triggers.sort_index(kind="stable")
    if len(trig) and pd.DatetimeIndex(trig.index).tz is None:
        msg = "trigger times must be tz-aware"
        raise ValueError(msg)
    m_ns = pd.DatetimeIndex(mark_times).tz_convert("UTC").as_unit("ns").asi8
    n = len(m_ns)
    if n == 0:
        return pd.DataFrame(columns=legs, dtype=float)
    t_ns = pd.DatetimeIndex(trig.index).tz_convert("UTC").as_unit("ns").asi8
    k_exec = np.searchsorted(m_ns, t_ns, side="right")
    values = trig.to_numpy(dtype=float)
    pos = np.zeros((n, len(legs)))
    entry: dict[int, pd.Timestamp] = {}
    for i, k in enumerate(k_exec):
        if k >= n:
            continue
        pos[k : k + n_hold] = values[i]
        entry[int(k)] = pd.Timestamp(trig.index[i])
    exit_times = ny_at([session_dates[j - 1] for j in range(1, n)])
    rows: dict[pd.Timestamp, np.ndarray] = {}
    prev = np.zeros(len(legs))
    for j in range(n):
        if j in entry:
            rows[entry[j].tz_convert("UTC")] = pos[j]
        elif not np.array_equal(pos[j], prev):
            rows[pd.Timestamp(exit_times[j - 1])] = pos[j]
        prev = pos[j]
    out = pd.DataFrame.from_dict(rows, orient="index", columns=legs)
    out.index = pd.DatetimeIndex(out.index).tz_convert("UTC")
    return out.sort_index(kind="stable").astype(float)


def chained_change(log_ret: pd.Series, n: int) -> pd.Series:
    """Sum of the last ``n`` same-contract log returns (current row included; NaN before n rows)."""
    return log_ret.rolling(n, min_periods=n).sum()


def jpy_triggers(settle: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """M10: ZN +1 where 6J's 5-row chained simple change exceeds ``threshold`` (J1, C3).

    Args:
        settle: 6J rows of ``settlement_marks`` (``trade_date``, ``log_ret``, ``available_at``).
        threshold: e.g. 0.025.

    Returns:
        Trigger frame (column ``ZN``), index = decision time (running max of ``available_at``).
    """
    s = settle.sort_values("trade_date", kind="stable")
    change = np.expm1(chained_change(s["log_ret"].astype(float), 5))
    known = pd.DatetimeIndex(s["available_at"]).tz_convert("UTC")
    known = pd.DatetimeIndex(pd.Series(known).cummax())
    hit = (change > threshold).to_numpy(dtype=bool)
    return pd.DataFrame({"ZN": 1.0}, index=known[hit])


def oil_triggers(settle: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """M11: steepener (ZT +1, ZN -1) when CL's 10-row log change > ``threshold``; flattener < -.

    Returns:
        Trigger frame (columns ``ZT``, ``ZN``), index = decision time.
    """
    s = settle.sort_values("trade_date", kind="stable")
    change = chained_change(s["log_ret"].astype(float), 10).to_numpy(dtype=float)
    known = pd.DatetimeIndex(
        pd.Series(pd.DatetimeIndex(s["available_at"]).tz_convert("UTC")).cummax()
    )
    side = np.where(change > threshold, 1.0, np.where(change < -threshold, -1.0, 0.0))
    hit = side != 0
    return pd.DataFrame({"ZT": side[hit], "ZN": -side[hit]}, index=known[hit])


def vix_triggers(vix: pd.Series, leg: str, rise: float = 0.40, level: float = 20.0) -> pd.DataFrame:
    """M12: short ``leg`` after a VIX surge (rise over 5 observations, level above ``level``).

    Args:
        vix: VIX close indexed by date (``datetime.date``), missing values already dropped.
        leg: traded leg name (``ZN`` or ``ZT``).
        rise: relative rise over five observations that must be exceeded (0.40).
        level: VIX level that must be exceeded (20).

    Returns:
        Trigger frame (column ``leg``, value -1), index = 24:00 New York of the VIX date (C3).
    """
    v = vix.sort_index().astype(float)
    hit = ((v / v.shift(5) - 1.0 > rise) & (v > level)).to_numpy(dtype=bool)
    days = [d for d, h in zip(v.index, hit, strict=True) if h]
    return pd.DataFrame({leg: -1.0}, index=end_of_day(days))


def carry_scores(level: pd.DataFrame, change: pd.DataFrame, vol_n: int = 63) -> pd.DataFrame:
    """M13: roll-down per quarter over 63-row volatility for reds and greens (S2, S3).

    Args:
        level: pack rates (rate bp), index trade date, columns ``WHITES``, ``REDS``, ``GREENS``.
        change: same-contract daily rate changes (rate bp), same shape.
        vol_n: rows of the trailing volatility (63).

    Returns:
        Columns ``REDS``, ``GREENS``: (rate - nearer pack rate) / 4 / sd(last ``vol_n`` changes).
    """
    roll = pd.DataFrame(
        {
            "REDS": (level["REDS"] - level["WHITES"]) / 4.0,
            "GREENS": (level["GREENS"] - level["REDS"]) / 4.0,
        }
    )
    vol = change[["REDS", "GREENS"]].rolling(vol_n, min_periods=vol_n).std(ddof=1)
    return roll / vol


def rank_positions(scores: pd.DataFrame, *, long_only: bool = False) -> pd.DataFrame:
    """Long the highest score, short the lowest (one unit each); flat on a tie or a NaN (S4)."""
    vals = scores.to_numpy(dtype=float)
    out = np.zeros_like(vals)
    for i, row in enumerate(vals):
        if not np.isfinite(row).all() or np.unique(row).size < len(row):
            continue
        out[i, int(np.argmax(row))] = 1.0
        if not long_only:
            out[i, int(np.argmin(row))] = -1.0
    return pd.DataFrame(out, index=scores.index, columns=scores.columns)


def friday_asof(avail: pd.Series, first: date, last: date) -> pd.DataFrame:
    """For each Friday in ``first..last``: the latest trade date published before 15:00 New York.

    Args:
        avail: ``available_at`` (UTC) indexed by trade date (ascending).
        first: first calendar day searched for Fridays.
        last: last calendar day searched for Fridays.

    Returns:
        Columns ``friday``, ``trade_date``, ``decision_at`` (= that row's ``available_at``); Fridays
        without a published row are absent; duplicates (same trade date) keep the latest Friday.
    """
    a = avail.sort_index()
    fridays = pd.date_range(first, last, freq="W-FRI")
    cut = ny_at([f.date() for f in fridays])
    times = pd.DatetimeIndex(a.to_numpy()).tz_convert("UTC") if len(a) else pd.DatetimeIndex([])
    running = pd.DatetimeIndex(pd.Series(times).cummax())
    idx = np.searchsorted(running.as_unit("ns").asi8, cut.as_unit("ns").asi8, side="left") - 1
    rows = [(f.date(), a.index[i], running[i]) for f, i in zip(fridays, idx, strict=True) if i >= 0]
    out = pd.DataFrame(rows, columns=["friday", "trade_date", "decision_at"])
    return out.drop_duplicates("trade_date", keep="last").reset_index(drop=True)


def slope_triggers(
    greens: pd.Series, reds: pd.Series, known: pd.Series, z_thr: float, n: int = 126
) -> pd.DataFrame:
    """M14: z of (greens - reds) over ``n`` rows; z >= thr flatten, z <= -thr steepen (R1).

    Args:
        greens: greens rate (rate bp) by trade date.
        reds: reds rate (rate bp) by trade date.
        known: decision time (UTC) by trade date.
        z_thr: 2.0 (H1) or 1.5 (S1).
        n: rows of the rolling mean and sd (126).

    Returns:
        Trigger frame (columns ``GREENS``, ``REDS``), index = decision time.
    """
    df = pd.concat([greens.rename("g"), reds.rename("r"), known.rename("t")], axis=1, join="inner")
    df = df.sort_index()
    slope = df["g"] - df["r"]
    z = (slope - slope.rolling(n, min_periods=n).mean()) / slope.rolling(n, min_periods=n).std(
        ddof=1
    )
    side = np.where(z >= z_thr, 1.0, np.where(z <= -z_thr, -1.0, 0.0))
    hit = side != 0
    t = pd.DatetimeIndex(pd.Series(pd.DatetimeIndex(df["t"]).tz_convert("UTC")).cummax())
    return pd.DataFrame({"GREENS": side[hit], "REDS": -side[hit]}, index=t[hit])


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (NaN p stays NaN and is left out of the family)."""
    finite = sorted((p, k) for k, p in pvals.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(pvals, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    if not math.isfinite(t):
        return math.nan
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def drop_after(target: pd.DataFrame, w: Window) -> pd.DataFrame:
    """Rows decided by the window's last day (New York date), C4."""
    days = pd.Index(pd.DatetimeIndex(target.index).tz_convert(NY).date)
    return target.loc[days <= w.end]


# ------------------------------------------------------------------ data readers


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Reference execution calendar of one leg."""

    mark_times: pd.DatetimeIndex
    session_dates: tuple[date, ...]


def treasury_calendar(root: str, w: Window) -> Calendar:
    """15:00 marks (``available_at``) of a Treasury root from 2010 to the window end."""
    m = marks.treasury_marks([root], sample=w.sample)
    return Calendar(
        mark_times=pd.DatetimeIndex(m["available_at"]).tz_convert("UTC"),
        session_dates=tuple(m["session_date"]),
    )


def pack_frame(pack: tuple[int, int], w: Window) -> pd.DataFrame:
    """Pack settlements (``stir_pack_marks``) indexed by trade date."""
    return marks.stir_pack_marks(pack, sample=w.sample).set_index("trade_date")


def pack_calendar(pack: tuple[int, int], w: Window) -> Calendar:
    """Settlement marks (``mark_at``) of a pack from 2010 to the window end."""
    p = pack_frame(pack, w)
    return Calendar(
        mark_times=pd.DatetimeIndex(p["mark_at"]).tz_convert("UTC"),
        session_dates=tuple(p.index),
    )


@cache
def vix_series() -> pd.Series:
    """VIX close by date (FRED VIXCLS); rows dated 2023 or later are never returned."""
    raw = pd.read_csv(VIX_PATH, comment="#")
    raw["vix"] = pd.to_numeric(raw["vix"], errors="coerce")
    raw = raw.dropna(subset=["vix"])
    days = pd.to_datetime(raw["date"]).dt.date
    keep = days < date(2023, 1, 1)
    return pd.Series(raw.loc[keep, "vix"].to_numpy(dtype=float), index=pd.Index(days[keep]))


def vix_upto(w: Window) -> pd.Series:
    """VIX rows dated up to the window's end (lookback from 2010)."""
    v = vix_series()
    days = pd.Index(v.index)
    return v.loc[(days >= date(2010, 1, 1)) & (days <= w.end)]


# ------------------------------------------------------------------ signals


def m10_signal(threshold: float) -> Callable[[Window], pd.DataFrame]:
    """M10 JPY-1: ZN long 5 sessions after a 5-session 6J rise above ``threshold``."""

    def signal(w: Window) -> pd.DataFrame:
        s = marks.settlement_marks(["6J"], sample=w.sample)
        cal = treasury_calendar("ZN", w)
        tgt = hold_target(jpy_triggers(s, threshold), 5, cal.mark_times, cal.session_dates)
        return drop_after(tgt, w)

    return signal


def m11_signal(threshold: float) -> Callable[[Window], pd.DataFrame]:
    """M11 OILCRV-1: 2s10s steepener (flattener) 10 sessions after a CL 10-session log move."""

    def signal(w: Window) -> pd.DataFrame:
        s = marks.settlement_marks(["CL"], sample=w.sample)
        cal = treasury_calendar("ZN", w)
        tgt = hold_target(oil_triggers(s, threshold), 10, cal.mark_times, cal.session_dates)
        return drop_after(tgt, w)

    return signal


def m12_signal(leg: str) -> Callable[[Window], pd.DataFrame]:
    """M12 VIXREV-1: short ``leg`` 10 sessions after a VIX surge above 20."""

    def signal(w: Window) -> pd.DataFrame:
        cal = treasury_calendar(leg, w)
        tgt = hold_target(vix_triggers(vix_upto(w), leg), 10, cal.mark_times, cal.session_dates)
        return drop_after(tgt, w)

    return signal


def m13_inputs(w: Window) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """Pack levels and changes (common trade dates) and their publish times."""
    packs = {"WHITES": WHITES, "REDS": REDS, "GREENS": GREENS}
    frames = {k: pack_frame(p, w) for k, p in packs.items()}
    level = pd.concat({k: f["level_bp"] for k, f in frames.items()}, axis=1, join="inner")
    change = pd.concat({k: f["change_bp"] for k, f in frames.items()}, axis=1).reindex(level.index)
    avail = pd.concat({k: f["available_at"] for k, f in frames.items()}, axis=1).reindex(
        level.index
    )
    known = avail.max(axis=1)
    return level.sort_index(), change.sort_index(), known.sort_index()


def m13_signal(*, long_only: bool) -> Callable[[Window], pd.DataFrame]:
    """M13 STIRCARRY-1: weekly long the best roll-down/vol pack, short the worst (S1-S4)."""

    def signal(w: Window) -> pd.DataFrame:
        level, change, known = m13_inputs(w)
        scores = carry_scores(level, change)
        pos = rank_positions(scores, long_only=long_only)
        fri = friday_asof(known, date(2010, 1, 1), w.end)
        trig = pos.reindex(list(fri["trade_date"]))
        trig.index = pd.DatetimeIndex(fri["decision_at"]).tz_convert("UTC")
        trig = trig.fillna(0.0)[["REDS", "GREENS"]]
        cal = pack_calendar(REDS, w)
        return drop_after(hold_target(trig, 5, cal.mark_times, cal.session_dates), w)

    return signal


def m14_signal(z_thr: float) -> Callable[[Window], pd.DataFrame]:
    """M14 STIRMR-1: red-green slope z reversion, 15 sessions."""

    def signal(w: Window) -> pd.DataFrame:
        g, r = pack_frame(GREENS, w), pack_frame(REDS, w)
        known = pd.concat([g["available_at"], r["available_at"]], axis=1, join="inner").max(axis=1)
        trig = slope_triggers(g["level_bp"], r["level_bp"], known, z_thr)
        cal = pack_calendar(GREENS, w)
        return drop_after(hold_target(trig, 15, cal.mark_times, cal.session_dates), w)

    return signal


# ------------------------------------------------------------------ cards


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule of a card."""

    card_id: str
    role: str  # "H1" or "S1"
    label: str
    signal: Callable[[Window], pd.DataFrame]
    legs: Mapping[str, LegSpec]


def card_variants() -> dict[str, list[Variant]]:
    """The five cards' H1 and secondary rules (exactly as written; rulings above)."""
    zn = {"ZN": treasury("ZN")}
    curve = {"ZT": treasury("ZT"), "ZN": treasury("ZN")}
    stir = {"REDS": stir_pack(*REDS), "GREENS": stir_pack(*GREENS)}
    slope = {"GREENS": stir_pack(*GREENS), "REDS": stir_pack(*REDS)}
    return {
        "M10 JPY-1": [
            Variant(card_id="JPY-1/H1/b16b", role="H1", label="6J 5d > +2.5%: ZN long 5",
                    signal=m10_signal(0.025), legs=zn),
            Variant(card_id="JPY-1/S1/thr2", role="S1", label="threshold 2.0%",
                    signal=m10_signal(0.020), legs=zn),
        ],
        "M11 OILCRV-1": [
            Variant(card_id="OILCRV-1/H1/b16b", role="H1", label="CL 10d log > |15%|: 2s10s 10",
                    signal=m11_signal(0.15), legs=curve),
            Variant(card_id="OILCRV-1/S1/thr20", role="S1", label="threshold 20%",
                    signal=m11_signal(0.20), legs=curve),
        ],
        "M12 VIXREV-1": [
            Variant(card_id="VIXREV-1/H1/b16b", role="H1", label="VIX 5d > +40%, > 20: ZN short 10",
                    signal=m12_signal("ZN"), legs=zn),
            Variant(card_id="VIXREV-1/S1/zt", role="S1", label="ZT instead of ZN",
                    signal=m12_signal("ZT"), legs={"ZT": treasury("ZT")}),
        ],
        "M13 STIRCARRY-1": [
            Variant(card_id="STIRCARRY-1/H1/b16b", role="H1", label="weekly roll-down/vol L/S",
                    signal=m13_signal(long_only=False), legs=stir),
            Variant(card_id="STIRCARRY-1/S1/longonly", role="S1", label="long-only the highest",
                    signal=m13_signal(long_only=True), legs=stir),
        ],
        "M14 STIRMR-1": [
            Variant(card_id="STIRMR-1/H1/b16b", role="H1", label="slope z >= |2|: revert 15",
                    signal=m14_signal(2.0), legs=slope),
            Variant(card_id="STIRMR-1/S1/z15", role="S1", label="z threshold 1.5",
                    signal=m14_signal(1.5), legs=slope),
        ],
    }  # fmt: skip


def trigger_counts(v: Variant, sample: str) -> dict[str, int]:
    """Number of target rows that open or restart a nonzero position, and of target rows."""
    w = window(sample)
    tgt = v.signal(w)
    days = pd.Index(pd.DatetimeIndex(tgt.index).tz_convert(NY).date)
    inside = tgt.loc[days >= w.start]
    nonzero = int((inside.abs().sum(axis=1) > 0).sum())
    return {"target_rows": len(inside), "nonzero_rows": nonzero}


def summarise(res: CardResult) -> dict[str, Any]:
    """Compact per-sample numbers for the report (the full verdict is kept beside it)."""
    out: dict[str, Any] = {}
    for s, r in res.results.items():
        v = r.verdict
        out[s] = {
            "trades": v.trades,
            "gross_per_trade_bp": v.gross_per_trade_bp,
            "net_per_trade_bp": v.net_per_trade_bp,
            "round_trip_bp": v.round_trip_bp,
            "gross_over_round_trip": v.gross_over_round_trip,
            "net_per_day_bp": v.net_per_day_bp,
            "nw_t_net": v.nw_t_net,
            "sharpe_annual": v.sharpe_annual,
            "usd_per_day": v.usd_per_day,
            "top5_trade_share": v.top5_trade_share,
            "turnover_units_per_year": v.turnover_units_per_year,
            "active_sessions": v.active_sessions,
            "sessions": v.sessions,
            "long": {"trades": v.long.trades, "net_per_trade_bp": v.long.net_per_trade_bp},
            "short": {"trades": v.short.trades, "net_per_trade_bp": v.short.net_per_trade_bp},
            "subperiods": {p.name: p.mean_daily_net_bp for p in v.subperiods},
            "by_year_net_bp": {p.name: p.net_bp for p in v.by_year},
            "corr_eom1_mtm": v.corr_eom1_mtm,
            "corr_eom1_booked": v.corr_eom1_booked,
            "gates": v.gates,
            "passed": v.passed,
            "mde_per_trade_bp": v.mde_per_trade_bp,
        }
    return json.loads(json.dumps(out, default=_nan_none), parse_constant=lambda _: None)


def _nan_none(x: Any) -> Any:
    if isinstance(x, np.integer | np.bool_):
        return x.item()
    if isinstance(x, np.floating):
        return float(x)
    return str(x)


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def holm_rows(
    card_id: str, sample: str, raw: float, adj: float, *, n: int, cost_id: str, code: str
) -> list[dict[str, Any]]:
    """Trial rows of the in-card Holm family (same format as the harness rows)."""
    base = {
        "candidate_id": card_id,
        "run_id": RUN_ID,
        "sample": sample,
        "unit": "p",
        "n_obs": n,
        "cost_id": cost_id,
        "code": code,
        "status": "ok",
        "note": "two-sided normal p of the daily net NW t; Holm over {H1, S1} inside the card",
    }
    return [
        {**base, "metric": "p_net_two_sided", "value": raw if math.isfinite(raw) else None},
        {**base, "metric": "holm_p_net", "value": adj if math.isfinite(adj) else None},
    ]


# ------------------------------------------------------------------ figures


def _style(ax: Any) -> None:
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK_2)
    ax.tick_params(colors=INK_2, labelsize=8)


def figures(results: Mapping[str, CardResult]) -> list[Path]:
    """Two aggregate figures of the H1 rules: cumulative daily net, and net by calendar year."""
    names = list(results)
    paths = []
    fig, axes = plt.subplots(len(names), 1, figsize=(8.5, 2.1 * len(names)), sharex=True)
    for ax, name in zip(np.atleast_1d(axes), names, strict=True):
        res = results[name]
        net = pd.concat([res.dev.simulation.daily["net_bp"], res.val.simulation.daily["net_bp"]])
        cum = net.cumsum()
        x = pd.to_datetime(list(cum.index))
        ax.plot(x, cum.to_numpy(dtype=float), color=SERIES_BLUE, linewidth=1.6)
        ax.axvline(pd.Timestamp("2019-01-01"), color=INK_2, linewidth=0.8, linestyle="--")
        ax.axhline(0.0, color=INK_2, linewidth=0.6)
        ax.set_title(f"{name} H1: cumulative net", loc="left", fontsize=9, color=INK)
        ax.set_ylabel("bp per USD 3k DV01", fontsize=8, color=INK_2)
        _style(ax)
    np.atleast_1d(axes)[0].text(
        pd.Timestamp("2019-02-01"), 0, "validation", fontsize=7, color=INK_2, va="bottom"
    )
    np.atleast_1d(axes)[-1].set_xlabel("session date (development to 2018, validation 2019-22)")
    fig.suptitle(
        "Batch 16 M10-M14, H1 rules: cumulative daily net (yield or rate bp per unit)",
        fontsize=10,
        color=INK,
    )
    fig.tight_layout()
    p1 = OUT_DIR / "fig1_cumulative_net.png"
    fig.savefig(p1, dpi=130)
    plt.close(fig)
    paths.append(p1)

    fig, axes = plt.subplots(len(names), 1, figsize=(8.5, 2.0 * len(names)), sharex=True)
    for ax, name in zip(np.atleast_1d(axes), names, strict=True):
        res = results[name]
        years = [*res.dev.verdict.by_year, *res.val.verdict.by_year]
        labels = [int(p.name) for p in years]
        vals = [p.net_bp for p in years]
        ax.bar(labels, vals, color=SERIES_BLUE, width=0.7)
        ax.axhline(0.0, color=INK_2, linewidth=0.6)
        ax.axvline(2018.5, color=INK_2, linewidth=0.8, linestyle="--")
        ax.set_title(f"{name} H1: net by calendar year", loc="left", fontsize=9, color=INK)
        ax.set_ylabel("bp per unit", fontsize=8, color=INK_2)
        _style(ax)
    np.atleast_1d(axes)[-1].set_xlabel("year (dashed line: validation starts 2019)")
    np.atleast_1d(axes)[-1].set_xticks(range(2010, 2023))
    fig.suptitle("Batch 16 M10-M14, H1 rules: net P&L by year", fontsize=10, color=INK)
    fig.tight_layout()
    p2 = OUT_DIR / "fig2_net_by_year.png"
    fig.savefig(p2, dpi=130)
    plt.close(fig)
    paths.append(p2)
    return paths


# ------------------------------------------------------------------ main


def main() -> None:
    """Run every variant on development and validation; write results, trials and figures."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    results_json: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-07_b16_sleeves.md",
        "cards": "M10-M14",
        "run_id": RUN_ID,
        "units": "yield bp (Treasury legs) or rate bp (STIR legs) per USD 3k DV01 unit",
        "cards_detail": {},
    }
    rows: list[dict[str, Any]] = []
    h1_results: dict[str, CardResult] = {}
    for card, variants in card_variants().items():
        LOG.info("== %s", card)
        res: dict[str, CardResult] = {}
        for v in variants:
            r = run_card(v.signal, v.legs, v.card_id, run_id=RUN_ID)
            res[v.role] = r
            rows += r.trial_rows(note=f"L0 batch 16 {card} {v.role}: {v.label}")
            d, val = r.dev.verdict, r.val.verdict
            LOG.info(
                "%s %s dev: trades %d net/tr %.3f t %.2f | val: trades %d net/tr %.3f t %.2f | "
                "L0 %s book %s",
                v.role, v.card_id, d.trades, d.net_per_trade_bp, d.nw_t_net, val.trades,
                val.net_per_trade_bp, val.nw_t_net, r.l0_passed,
                None if r.admission is None else r.admission.book_candidate,
            )  # fmt: skip
        h1_results[card] = res["H1"]
        holm_out: dict[str, Any] = {}
        for sample in ("development", "validation"):
            raw = {k: two_sided_p(r.results[sample].verdict.nw_t_net) for k, r in res.items()}
            adj = holm(raw)
            holm_out[sample] = {k: {"p": raw[k], "holm_p": adj[k]} for k in raw}
            for k, r in res.items():
                rows += holm_rows(
                    r.card_id,
                    sample,
                    raw[k],
                    adj[k],
                    n=r.results[sample].verdict.sessions,
                    cost_id=r.dev.verdict.cost_id,
                    code=r.code,
                )
        variants_by_role = {v.role: v for v in variants}
        results_json["cards_detail"][card] = {
            "h1_id": res["H1"].card_id,
            "l0_passed": res["H1"].l0_passed,
            "book_candidate": res["H1"].admission.book_candidate if res["H1"].admission else None,
            "holm_in_card": holm_out,
            "variants": {
                role: {
                    "card_id": r.card_id,
                    "label": variants_by_role[role].label,
                    "legs": list(variants_by_role[role].legs),
                    "triggers": {
                        s: trigger_counts(variants_by_role[role], s)
                        for s in ("development", "validation")
                    },
                    "summary": summarise(r),
                    "harness": r.to_json(),
                }
                for role, r in res.items()
            },
        }
    (OUT_DIR / "results.json").write_text(
        json.dumps(_clean(results_json), indent=1, default=_nan_none) + "\n"
    )
    (OUT_DIR / "trials.jsonl").write_text(dumps_rows(rows))
    for p in figures(h1_results):
        LOG.info("figure %s", p.name)
    LOG.info("wrote results.json and %d trial rows", len(rows))


if __name__ == "__main__":
    main()
