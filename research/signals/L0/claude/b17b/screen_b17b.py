"""L0 batch 17 screen (Claude agent D): cards N6 BEMOM-1 to N9 QTRBILL-1, sleeve track.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_b17_sleeves.md`` (N6-N9) and the
sleeve-track section of ``research/signals/L0/batch_2026-12-07_b16_sleeves.md`` (binding). The
shared harness ``ustalpha.screen`` does the marks, execution clock, rolls, costs, verdicts and
trial rows; this file only turns public inputs into target units. Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b17b/screen_b17b.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price
level, no trade ledger, no desk-cost parameter. Nothing dated 2023-01-01 or later is read: every
input is filtered at read time and the run asserts the last date read per source.

Rulings (written before any return was computed; the most literal reading where a card is open)
---------------------------------------------------------------------------------------------------
Common
- R1 Engine. ``ustalpha.screen.run_card`` with its conventions unchanged: 15:00 New York marks of
  the front contract (the close of the last 14:00-14:59 bar), execution at the first mark strictly
  after the decision time, rolls carried at the roll session's mark (one exit and one entry order;
  a return never spans two contracts), every leg USD 3k DV01 per unit, ``desk-v1`` for Treasury
  legs and ``tick-v1`` for STIR packs, development 2010-06-07..2018-12-31 and validation
  2019-01-01..2022-12-31 read once each, each window simulated flat to flat (a position in force
  at a window's first mark is entered there; everything is closed at its last mark).
- R2 Sessions. A "session" is a marked session of the traded leg's root (``marks.treasury_marks``
  rows). Holding "N sessions" = held after the entry mark and the next N-1 marks, closed at the
  N-th mark after entry (N session returns).
- R3 Entry clock (the ruling already used for N1-N5, ``L0/claude/b17a``): the entry is the first
  mark strictly after the latest input is public. A signal computed from a session's own 15:00
  mark is public at that mark, so it trades at the NEXT session's mark; this binds N7, whose card
  says "from that day's 15:00 mark". Breakevens (N6) are public at their ``available_at`` (next
  federal business day 16:15 New York, the H.15 posting), so they trade at the first mark after.
  Calendar rules (N8, N9) use dates known in advance and trade exactly at the card's marks.
- R4 Targets. A card builds the units held after each mark of its root's sessions and stamps the
  decision for session k at 12:00 New York of session k (``positions_to_target``), which the
  engine executes at session k's mark (Treasury marks close at or after 14:00; STIR settlements
  are at 15:00). For N6 and N7 the run asserts that every entry's stamp is after its input's
  public time (``assert_causal_entries``).
- R5 One trade at a time (N6, N7; the b17a N3/N4 convention, applied to cards whose signal can
  repeat while a trade is open): a signal whose entry session is at or before the open trade's
  exit session is ignored (no stacking, no extension). N8 and N9 trades never overlap.
- R6 Windows. A trade belongs to the window whose marks it is booked on (the harness: a
  development trade open on 2018-12-31 is closed there; a December 2018 signal still open on
  2019-01-02 is entered at validation's first mark). The signal state (R5) runs on the full
  2010-2022 path in each run, so both windows see the same trades.
- R7 Statistics and verdicts are the harness's (``l0_verdict``, ``sleeve_admission``). Holm inside
  each card over {H1, secondary}: two-sided normal p of the development daily net NW t. H1 alone
  decides; the secondary is reported, never admitted.
- R8 Trial rows: the harness rows, run id ``claude-d-r0-20261207``; a row whose value is undefined
  (e.g. a share when the total net is <= 0) is written with status ``failed`` and value 0 so the
  ledger format stays valid, as in b17a.

N6 BEMOM-1 (breakeven momentum)
- B1 Input: FRED T10YIE (H1) or T5YIE (secondary), percent, from ``data/macro/tips_fred`` read
  with partitions before 2023, one row per observation date, at its ``available_at``. Rows public
  after the run's window end are not read.
- B2 21-session change = value minus the value 21 observation rows earlier, in bp. z = (change -
  mean) / sd (ddof 1) of the last 252 changes, current included (252 defined changes required).
- B3 z >= +1 -> ZN short (-1) for 10 sessions; z <= -1 -> ZN long (+1) for 10 sessions; entry at
  the first ZN mark strictly after ``available_at`` (R3); one trade at a time (R5).

N7 NFPREV-1 (payroll-day fade)
- P1 Events: ``ustalpha.data.events.load_events(["empsit"])`` (H1) or ``["cpi"]`` (secondary),
  release dates before 2023 (later rows of the schedule file are dropped at load). The event day
  is the New York date of the 08:30 release; an event day without a ZN 15:00 mark is skipped
  (counted: Good Friday early closes and vendor gaps).
- P2 Change = ZN ``dy_bp`` of the event session (yield bp, prior mark to the day's mark, inside one
  contract, GSW DV01 at the prior mark); NaN (roll gap) -> skipped. Scale = sd (ddof 1) of the
  60 most recent defined ``dy_bp`` of the sessions BEFORE the event session ("trailing": the event
  day itself is not in its own yardstick).
- P3 |change| >= 2 x scale -> trade against it: yield up -> ZN long, yield down -> ZN short, entered
  at the next session's mark (R3), held 5 sessions.

N8 HOLI-1 (pre-holiday duration)
- H1 Holidays. The repo holds no SIFMA calendar, so full bond-market closes are derived (the
  coordinator's fallback rule) from ZN one-minute bars, read to the window end: a weekday from
  2010-06-07 is a full close when (a) ZN has no 15:00 mark on it, (b) it has no ZN bar dated that
  New York day, or its last bar starts 12:45-13:00 New York (the 12:00 Chicago holiday halt;
  early closes end 13:14 and Good Friday early closes 11:14, and are not full closes), and (c) it
  is a scheduled CBOT holiday by rule (``ustalpha.studies.roll2.cbot_holidays``) or the
  2018-12-05 national day of mourning. Condition (c) removes vendor gaps (e.g. a weekday with no
  rows at all on a normal trading day). Known difference to SIFMA: Columbus Day, Veterans Day and
  2012-10-30 (Sandy) were SIFMA closes on which CME traded; they have marks and are not in the
  set. A holiday after the window end cannot be derived without reading past it and is dropped
  (2019-01-01 for development, 2023-01-02 for validation).
- H2 For holiday h with S[i] the last session before h: ZN (H1) or ZB (secondary) long from the
  mark of S[i-1] (two sessions before) to the mark of S[i]: one session return.

N9 QTRBILL-1 (quarter-end front-end richening)
- Q1 E = the last ZT session of March, June, September and December. H1: long ZT from the mark of
  the session five sessions before E (E-5) to the mark of E (five session returns).
- Q2 Secondary: the white pack (``stir_pack(1, 4)``, forward positions 1-4, contracts fixed at
  entry, GE then SR3 after the strip's switch) long over the same ZT sessions: decisions stamped
  12:00 New York of E-5 (enter) and E (exit) execute at those dates' 15:00 STIR settlements.

Post-run notes (added after the first run; no ruling changed)
- See ``results.json`` ``diagnostics`` for event counts, skips and the derived holiday list.
"""

import json
import logging
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.events import load_events
from ustalpha.data.funding import TIPS_DIR
from ustalpha.decisions import validate_trial
from ustalpha.screen import CardResult, LegSpec, Window, marks, run_card, stir_pack, treasury
from ustalpha.screen.engine import execution_index
from ustalpha.studies.roll2 import cbot_holidays

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type SignalFn = Callable[[Window], pd.DataFrame]
type Entry = tuple[int, int]  # (entry session index, side)

LOG: Final = logging.getLogger("screen_b17b")
OUT: Final = Path(__file__).resolve().parent
NY: Final = "America/New_York"
RUN_ID: Final = "claude-d-r0-20261207"
CUTOFF: Final = date(2023, 1, 1)
CUTOFF_TS: Final = pd.Timestamp("2023-01-01", tz=NY)
STAMP: Final = time(12, 0)
DEV_START: Final = date(2010, 6, 7)
MOURNING_2018: Final = date(2018, 12, 5)
HALT_FIRST: Final = time(12, 45)
HALT_LAST: Final = time(13, 0)

BE_LAG: Final = 21
BE_Z_WINDOW: Final = 252
BE_Z: Final = 1.0
BE_HOLD: Final = 10
NFP_SD_WINDOW: Final = 60
NFP_K_SD: Final = 2.0
NFP_HOLD: Final = 5
QTR_MONTHS: Final = (3, 6, 9, 12)
QTR_HOLD: Final = 5

DIAG: dict[str, dict[str, Any]] = {}  # diagnostics per variant and sample (counts, no prices)
LAST_READ: dict[str, date] = {}  # last date read per source


def _note_read(source: str, last: date) -> None:
    if last >= CUTOFF:
        msg = f"{source}: read a row dated {last} (>= {CUTOFF})"
        raise AssertionError(msg)
    LAST_READ[source] = max(LAST_READ.get(source, last), last)


# ------------------------------------------------------------------ pure helpers


def ny_ns(days: Iterable[date], clock: time = STAMP) -> IntArray:
    """UTC ns of ``clock`` New York on each date."""
    local = pd.DatetimeIndex([pd.Timestamp.combine(d, clock) for d in days]).tz_localize(NY)
    return np.asarray(local.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def positions_to_target(sessions: Sequence[date], units: FloatArray, leg: str) -> pd.DataFrame:
    """Decisions stamped 12:00 New York of each session with the units to hold after its mark."""
    if len(sessions) != len(units):
        msg = "one unit value per session"
        raise ValueError(msg)
    idx = pd.DatetimeIndex(pd.to_datetime(ny_ns(sessions), utc=True)).tz_convert(NY)
    return pd.DataFrame({leg: np.asarray(units, dtype=float)}, index=idx)


def hold_positions(n: int, entries: Iterable[Entry], hold: int) -> tuple[FloatArray, list[Entry]]:
    """Units after each of ``n`` marks: each kept entry holds ``side`` for ``hold`` marks.

    Entries are taken in session order; one whose entry index is at or before the open trade's
    exit index is ignored (no stacking, no extension). An entry outside ``0..n-1`` is ignored.

    Returns:
        Units per mark and the kept entries.
    """
    units = np.zeros(n)
    kept: list[Entry] = []
    last_exit = -1
    for k, side in sorted(entries, key=lambda e: e[0]):
        if k < 0 or k >= n or k <= last_exit or side == 0:
            continue
        units[k : min(k + hold, n)] = side
        last_exit = k + hold
        kept.append((k, side))
    return units, kept


def rolling_z(x: pd.Series, window: int) -> pd.Series:
    """(x - rolling mean) / rolling sd (ddof 1) of the last ``window`` values, current in."""
    m = x.rolling(window, min_periods=window).mean()
    s = x.rolling(window, min_periods=window).std(ddof=1)
    return (x - m) / s


def breakeven_z(values_pct: pd.Series, lag: int = BE_LAG, window: int = BE_Z_WINDOW) -> pd.Series:
    """Z-score of the ``lag``-row change (bp) over the last ``window`` changes (rows = obs)."""
    chg = (values_pct - values_pct.shift(lag)) * 100.0
    return rolling_z(chg, window)


def side_from_z(z: pd.Series, threshold: float = BE_Z) -> pd.Series:
    """Momentum in yields: breakeven up (z >= thr) -> short ZN (-1); down (z <= -thr) -> long."""
    return pd.Series(np.where(z >= threshold, -1, np.where(z <= -threshold, 1, 0)), index=z.index)


def entry_indices(mark_ns: IntArray, public_ns: IntArray) -> IntArray:
    """Index of the first mark strictly after each input's public time (the engine's clock)."""
    return execution_index(mark_ns, public_ns)


def assert_causal_entries(public_ns: IntArray, session_stamp_ns: IntArray) -> None:
    """Every entry is stamped after its input was public (R4)."""
    if len(public_ns) and not (session_stamp_ns > public_ns).all():
        msg = "an entry is stamped before its input was public"
        raise AssertionError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class FadeEvents:
    """Event-day fades: entries plus counts."""

    entries: list[Entry]
    public_ns: list[int]
    events: int
    no_mark: int
    no_change: int
    fired: int


def fade_entries(
    sessions: Sequence[date],
    dy_bp: FloatArray,
    mark_ns: IntArray,
    event_days: Iterable[date],
    *,
    sd_window: int = NFP_SD_WINDOW,
    k_sd: float = NFP_K_SD,
) -> FadeEvents:
    """N7 rule: on event session e, |dy_e| >= k x sd(previous ``sd_window`` defined dy) -> fade.

    Yield up (dy > 0) -> long (+1); the entry is the next session (index e + 1).
    """
    pos = {d: i for i, d in enumerate(sessions)}
    entries: list[Entry] = []
    public: list[int] = []
    n_ev = no_mark = no_chg = fired = 0
    for d in sorted(set(event_days)):
        n_ev += 1
        i = pos.get(d)
        if i is None:
            no_mark += 1
            continue
        change = dy_bp[i]
        past = dy_bp[:i][np.isfinite(dy_bp[:i])][-sd_window:]
        if not np.isfinite(change) or len(past) < sd_window:
            no_chg += 1
            continue
        scale = float(np.std(past, ddof=1))
        if abs(change) >= k_sd * scale:
            fired += 1
            entries.append((i + 1, 1 if change > 0 else -1))
            public.append(int(mark_ns[i]))
    return FadeEvents(
        entries=entries,
        public_ns=public,
        events=n_ev,
        no_mark=no_mark,
        no_change=no_chg,
        fired=fired,
    )


def is_scheduled_close(d: date) -> bool:
    """Scheduled CBOT full-holiday by rule, or the 2018-12-05 national day of mourning."""
    return d == MOURNING_2018 or d in cbot_holidays(d.year)


def full_closes(
    summary: pd.DataFrame,
    start: date,
    end: date,
    scheduled: Callable[[date], bool] = is_scheduled_close,
) -> list[date]:
    """Weekdays in ``start..end`` that are full bond-market closes by rule H1 (module docstring).

    Args:
        summary: one row per ZN session date (index), columns ``has_mark`` (a 14:00-14:59 bar)
            and ``last_bar_ny`` (``datetime.time`` of the last bar dated that New York day,
            or None).
        start: first weekday considered.
        end: last weekday considered.
        scheduled: the schedule filter (c).
    """
    out = []
    for ts in pd.bdate_range(start, end):
        d = ts.date()
        if d in summary.index:
            row = summary.loc[d]
            if bool(row["has_mark"]):
                continue
            last = row["last_bar_ny"]
            closed = bool(pd.isna(last)) or HALT_FIRST <= last <= HALT_LAST
        else:
            closed = True
        if closed and scheduled(d):
            out.append(d)
    return out


def pre_holiday_entries(sessions: Sequence[date], holidays: Iterable[date]) -> list[Entry]:
    """N8 rule: enter at S[i-1], S[i] the last session before each holiday (one-session hold)."""
    s = pd.Index(sessions)
    out: set[Entry] = set()
    for h in holidays:
        i = int(s.searchsorted(h, side="left")) - 1  # last session strictly before h
        if i >= 1 and i < len(s):
            out.add((i - 1, 1))
    return sorted(out)


def quarter_end_entries(
    sessions: Sequence[date], months: Sequence[int] = QTR_MONTHS, hold: int = QTR_HOLD
) -> list[Entry]:
    """N9 rule: enter ``hold`` sessions before the last session E of each quarter-end month."""
    keys = [d.year * 12 + d.month for d in sessions]
    out = []
    for i, d in enumerate(sessions):
        last_of_month = i + 1 == len(sessions) or keys[i + 1] != keys[i]
        if last_of_month and d.month in months and i - hold >= 0:
            out.append((i - hold, 1))
    return out


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (NaN kept as NaN)."""
    items = sorted(((k, v) for k, v in pvals.items() if math.isfinite(v)), key=lambda kv: kv[1])
    m = len(items)
    out = dict.fromkeys(pvals, math.nan)
    running = 0.0
    for r, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - r) * p))
        out[k] = running
    return out


def p_two_sided(t: float) -> float:
    """Two-sided normal p of a t statistic."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


# ------------------------------------------------------------------ inputs (read-time guards)


def _window_end_ts(w: Window) -> pd.Timestamp:
    return min(pd.Timestamp(w.end + timedelta(days=1), tz=NY), CUTOFF_TS)


def root_sessions(root: str, w: Window) -> tuple[list[date], IntArray, FloatArray]:
    """Marked sessions of ``root`` 2010..window end, their mark clocks (UTC ns) and ``dy_bp``."""
    m = marks.treasury_marks([root], sample=w.sample)
    days = list(m["session_date"])
    _note_read(f"rates_1m {root} marks", max(days))
    ns = np.asarray(pd.DatetimeIndex(m["available_at"]).as_unit("ns").asi8, dtype=np.int64)
    return days, ns, m["dy_bp"].to_numpy(dtype=float)


def breakevens(column: str, w: Window) -> pd.DataFrame:
    """FRED breakeven rows (``date``, value, ``available_at``) public by the window end."""
    years = [str(y) for y in range(2003, CUTOFF.year)]
    t = pd.read_parquet(TIPS_DIR, filters=[("year", "in", years)])
    t = t.loc[t["date"] < pd.Timestamp(CUTOFF, tz="UTC")]
    t = t.loc[t["available_at"] < _window_end_ts(w).tz_convert("UTC")]
    t = t.loc[t[column].notna(), ["date", column, "available_at"]].sort_values("date")
    _note_read(f"tips_fred {column} (available_at)", t["available_at"].max().tz_convert(NY).date())
    return t.reset_index(drop=True)


def event_days(kind: str, w: Window) -> list[date]:
    """New York dates of the scheduled releases of ``kind`` up to the window end."""
    ev = load_events([kind])
    ev = ev.loc[ev["time_utc"] < _window_end_ts(w).tz_convert("UTC")]
    days = sorted({t.date() for t in ev["time_utc"].dt.tz_convert(NY)})
    _note_read(f"events {kind}", max(days))
    return days


_BAR_SQL: Final = """
SELECT session_date,
    bool_or(hour(timezone('America/New_York', ts)) = 14
        AND CAST(timezone('America/New_York', ts) AS DATE) = session_date) AS has_mark,
    max(CASE WHEN CAST(timezone('America/New_York', ts) AS DATE) = session_date
        THEN CAST(timezone('America/New_York', ts) AS TIME) END) AS last_bar_ny
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1 AND session_date BETWEEN $d0 AND $d1
GROUP BY session_date ORDER BY session_date
"""


def zn_bar_summary(w: Window) -> pd.DataFrame:
    """Per ZN session date to the window end: a 14:00-14:59 bar, and the last bar's NY time."""
    version = store.latest_version("rates_1m", DATA_DIR)
    if version is None:
        msg = "no rates_1m panel"
        raise FileNotFoundError(msg)
    path = DATA_DIR / "panels" / "rates_1m" / version / "root=ZN" / "**" / "*.parquet"
    end = min(w.end, CUTOFF - timedelta(days=1))
    params = {"path": str(path), "y0": 2010, "y1": end.year, "d0": date(2010, 1, 1), "d1": end}
    with connect_utc() as con:
        df = con.execute(_BAR_SQL, params).df()
    days = [pd.Timestamp(d).date() for d in df["session_date"]]
    _note_read("rates_1m ZN bars (holiday rule)", max(days))
    last = [None if pd.isna(v) else pd.Timestamp(str(v)).time() for v in df["last_bar_ny"]]
    return pd.DataFrame(
        {"has_mark": df["has_mark"].astype(bool).to_numpy(), "last_bar_ny": last},
        index=pd.Index(days),
    )


# ------------------------------------------------------------------ card signals


def _record(name: str, w: Window, info: dict[str, Any]) -> None:
    DIAG.setdefault(name, {})[w.sample] = info


def bemom(column: str, name: str) -> SignalFn:
    """N6: breakeven 21-row change z -> ZN short (z >= 1) / long (z <= -1), 10 sessions."""

    def signal(w: Window) -> pd.DataFrame:
        days, mark_ns, _ = root_sessions("ZN", w)
        be = breakevens(column, w)
        z = breakeven_z(be[column])
        side = side_from_z(z)
        live = side.ne(0) & z.notna()
        pub = np.asarray(
            pd.DatetimeIndex(be.loc[live, "available_at"]).as_unit("ns").asi8, dtype=np.int64
        )
        k = entry_indices(mark_ns, pub)
        entries = list(zip(k.tolist(), side[live].astype(int).tolist(), strict=True))
        units, kept = hold_positions(len(days), entries, BE_HOLD)
        first_pub: dict[Entry, int] = {}
        for p, e in zip(pub.tolist(), entries, strict=True):
            first_pub.setdefault(e, p)  # the earliest input that gives this entry
        kept_pub = [first_pub[e] for e in kept]
        assert_causal_entries(
            np.asarray(kept_pub, dtype=np.int64), ny_ns([days[e[0]] for e in kept])
        )
        in_win = [e for e in kept if w.start <= days[e[0]] <= w.end]
        _record(
            name,
            w,
            {
                "signal_rows": int(live.sum()),
                "z_defined_rows": int(z.notna().sum()),
                "share_rows_signal": float(live.sum() / max(1, z.notna().sum())),
                "trades_kept_2010_to_end": len(kept),
                "trades_entered_in_window": len(in_win),
                "short_entries_in_window": sum(1 for e in in_win if e[1] < 0),
                "first_z_date": str(be.loc[z.notna(), "date"].min().date()),
            },
        )
        return positions_to_target(days, units, "ZN")

    return signal


def nfprev(kind: str, name: str) -> SignalFn:
    """N7: fade a >= 2 sd ZN 15:00 move on event days, next session's mark, 5 sessions."""

    def signal(w: Window) -> pd.DataFrame:
        days, mark_ns, dy = root_sessions("ZN", w)
        ev = [d for d in event_days(kind, w) if d >= date(2010, 1, 1)]
        fe = fade_entries(days, dy, mark_ns, ev)
        units, kept = hold_positions(len(days), fe.entries, NFP_HOLD)
        pub_of = dict(zip(fe.entries, fe.public_ns, strict=True))
        assert_causal_entries(
            np.asarray([pub_of[e] for e in kept], dtype=np.int64),
            ny_ns([days[e[0]] for e in kept]),
        )
        in_win_ev = [d for d in ev if w.start <= d <= w.end]
        skipped_in_win = [d for d in in_win_ev if d not in set(days)]
        in_win = [e for e in kept if w.start <= days[e[0]] <= w.end]
        _record(
            name,
            w,
            {
                "events_2010_to_end": fe.events,
                "events_in_window": len(in_win_ev),
                "event_days_without_mark_in_window": [str(d) for d in skipped_in_win],
                "no_change_or_short_history": fe.no_change,
                "fired_2010_to_end": fe.fired,
                "trades_kept_2010_to_end": len(kept),
                "trades_entered_in_window": len(in_win),
                "long_entries_in_window": sum(1 for e in in_win if e[1] > 0),
            },
        )
        return positions_to_target(days, units, "ZN")

    return signal


def holi(root: str, name: str) -> SignalFn:
    """N8: long ``root`` from two sessions before each full close to the last session before it."""

    def signal(w: Window) -> pd.DataFrame:
        days, _, _ = root_sessions(root, w)
        hols = full_closes(zn_bar_summary(w), DEV_START, min(w.end, CUTOFF - timedelta(days=1)))
        entries = pre_holiday_entries(days, hols)
        units, kept = hold_positions(len(days), entries, 1)
        in_win_h = [h for h in hols if w.start <= h <= w.end]
        _record(
            name,
            w,
            {
                "holidays_in_window": [str(h) for h in in_win_h],
                "n_holidays_in_window": len(in_win_h),
                "trades_kept_since_2010_06": len(kept),
                "trades_entered_in_window": sum(1 for e in kept if w.start <= days[e[0]] <= w.end),
            },
        )
        return positions_to_target(days, units, root)

    return signal


def qtrbill(leg: str, name: str) -> SignalFn:
    """N9: long from the mark five ZT sessions before the quarter's last session to that mark."""

    def signal(w: Window) -> pd.DataFrame:
        days, _, _ = root_sessions("ZT", w)
        entries = quarter_end_entries(days)
        units, kept = hold_positions(len(days), entries, QTR_HOLD)
        _record(
            name,
            w,
            {
                "trades_kept_2010_to_end": len(kept),
                "trades_entered_in_window": sum(1 for e in kept if w.start <= days[e[0]] <= w.end),
            },
        )
        return positions_to_target(days, units, leg)

    return signal


# ------------------------------------------------------------------ run


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated variant of a card."""

    card: str
    role: str  # H1 or the secondary's label
    candidate_id: str
    signal: SignalFn
    legs: dict[str, LegSpec]
    description: str


def variants() -> list[Variant]:
    """H1 and the one secondary of each card, as written on the card."""
    zn = {"ZN": treasury("ZN")}
    return [
        Variant(card="BEMOM-1", role="H1", candidate_id="BEMOM-1/H1/be10y",
                signal=bemom("t10yie_pct", "BEMOM-1/H1"), legs=zn,
                description="10y breakeven 21-row change z (252) >= +1 -> ZN short, <= -1 -> long, "
                "10 sessions"),
        Variant(card="BEMOM-1", role="Sa", candidate_id="BEMOM-1/Sa/be5y",
                signal=bemom("t5yie_pct", "BEMOM-1/Sa"), legs=zn,
                description="5y breakeven instead of 10y"),
        Variant(card="NFPREV-1", role="H1", candidate_id="NFPREV-1/H1/empsit",
                signal=nfprev("empsit", "NFPREV-1/H1"), legs=zn,
                description="employment day ZN 15:00 change >= 2 sd(60 prior) -> fade, next mark, "
                "5 sessions"),
        Variant(card="NFPREV-1", role="Sa", candidate_id="NFPREV-1/Sa/cpi",
                signal=nfprev("cpi", "NFPREV-1/Sa"), legs=zn,
                description="CPI days instead of employment days"),
        Variant(card="HOLI-1", role="H1", candidate_id="HOLI-1/H1/zn",
                signal=holi("ZN", "HOLI-1/H1"), legs=zn,
                description="ZN long from the mark two sessions before each derived full close "
                "to the last session's mark"),
        Variant(card="HOLI-1", role="Sa", candidate_id="HOLI-1/Sa/zb",
                signal=holi("ZB", "HOLI-1/Sa"), legs={"ZB": treasury("ZB")},
                description="ZB instead of ZN"),
        Variant(card="QTRBILL-1", role="H1", candidate_id="QTRBILL-1/H1/zt",
                signal=qtrbill("ZT", "QTRBILL-1/H1"), legs={"ZT": treasury("ZT")},
                description="ZT long from E-5 to E, E = last ZT session of Mar/Jun/Sep/Dec"),
        Variant(card="QTRBILL-1", role="Sa", candidate_id="QTRBILL-1/Sa/whites",
                signal=qtrbill("WHITE", "QTRBILL-1/Sa"), legs={"WHITE": stir_pack(1, 4)},
                description="white pack (forward positions 1-4) instead of ZT, tick-v1"),
    ]  # fmt: skip


def clean_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Undefined values -> status failed, value 0 (R8); every row validated."""
    out = []
    for r in rows:
        row = dict(r)
        if row["value"] is None:
            row["status"] = "failed"
            row["value"] = 0.0
            row["note"] = (row.get("note") or "") + " undefined value (e.g. total net <= 0)"
        problems = validate_trial(row)
        if problems:
            msg = f"invalid trial row {row}: {problems}"
            raise ValueError(msg)
        out.append(row)
    return out


def _year_net(r: CardResult, sample: str) -> dict[str, float]:
    return {p.name: p.net_bp for p in r.results[sample].verdict.by_year}


def summarize(v: Variant, r: CardResult) -> dict[str, Any]:
    """Compact JSON summary of one variant (plus the harness's full JSON)."""
    out: dict[str, Any] = {"role": v.role, "description": v.description}
    for s in ("development", "validation"):
        vd = r.results[s].verdict
        sim = r.results[s].simulation
        out[s] = {
            "trades": vd.trades,
            "gross_bp_per_trade": vd.gross_per_trade_bp,
            "net_bp_per_trade": vd.net_per_trade_bp,
            "nw_t_net": vd.nw_t_net,
            "sharpe": vd.sharpe_annual,
            "gross_over_round_trip": vd.gross_over_round_trip,
            "active_share": vd.active_sessions / vd.sessions,
            "top5_trade_share": vd.top5_trade_share,
            "net_by_year_bp": _year_net(r, s),
            "long": {"trades": vd.long.trades, "net_per_trade_bp": vd.long.net_per_trade_bp},
            "short": {"trades": vd.short.trades, "net_per_trade_bp": vd.short.net_per_trade_bp},
            "corr_eom1_mtm": vd.corr_eom1_mtm,
            "corr_eom1_booked": vd.corr_eom1_booked,
            "roll_orders": sim.roll_orders,
            "roll_gaps": sim.roll_gaps,
        }
    out["development"]["gates"] = r.dev.verdict.gates
    out["development"]["l0_passed"] = r.dev.verdict.passed
    out["development"]["mde_per_trade_bp"] = r.dev.verdict.mde_per_trade_bp
    out["development"]["subperiods"] = {
        p.name: {"net_bp": p.net_bp, "mean_daily_net_bp": p.mean_daily_net_bp}
        for p in r.dev.verdict.subperiods
    }
    adm = r.admission
    out["admission"] = (
        None
        if adm is None
        else {
            "book_candidate": adm.book_candidate,
            "checks": {c.name: {"value": c.value, "passed": c.passed} for c in adm.checks},
        }
    )
    out["harness"] = r.to_json()
    return out


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 6)
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def figures(h1: dict[str, CardResult]) -> None:
    """Two aggregate figures: cumulative daily net and net by year of the four H1s (no prices)."""
    fig, ax = plt.subplots(figsize=(10, 5))
    for card, r in h1.items():
        net = pd.concat(
            [r.dev.simulation.daily["net_bp"], r.val.simulation.daily["net_bp"]]
        ).sort_index()
        ax.plot(pd.to_datetime(net.index), net.cumsum().to_numpy(), label=card, lw=1.2)
    ax.axvline(pd.Timestamp("2019-01-01"), color="grey", ls="--", lw=0.8)
    ax.axhline(0, color="black", lw=0.5)
    ax.set_title("Batch 17 N6-N9 H1: cumulative net (development | validation)")
    ax.set_xlabel("session")
    ax.set_ylabel("cumulative net, yield bp per USD 3k DV01 unit")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=110)
    plt.close(fig)

    years = list(range(2010, 2023))
    fig, ax = plt.subplots(figsize=(10, 5))
    width = 0.2
    for j, (card, r) in enumerate(h1.items()):
        by = {**_year_net(r, "development"), **_year_net(r, "validation")}
        ax.bar(
            np.arange(len(years)) + (j - 1.5) * width,
            [by.get(str(y), 0.0) for y in years],
            width,
            label=card,
        )
    ax.axhline(0, color="black", lw=0.5)
    ax.set_xticks(np.arange(len(years)), [str(y) for y in years])
    ax.set_title("Batch 17 N6-N9 H1: net by calendar year")
    ax.set_xlabel("year (2019-2022 validation)")
    ax.set_ylabel("net, yield/rate bp per USD 3k DV01 unit")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "fig2_net_by_year.png", dpi=110)
    plt.close(fig)


def main() -> None:
    """Run the eight variants and write the outputs."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    results: dict[str, Any] = {"run_id": RUN_ID, "cards": {}}
    rows: list[dict[str, Any]] = []
    h1: dict[str, CardResult] = {}
    by_card: dict[str, dict[str, CardResult]] = {}
    vs = variants()
    for v in vs:
        LOG.info("running %s", v.candidate_id)
        r = run_card(v.signal, v.legs, v.candidate_id, run_id=RUN_ID)
        by_card.setdefault(v.card, {})[v.role] = r
        results["cards"].setdefault(v.card, {})[v.candidate_id] = summarize(v, r)
        rows += r.trial_rows(note=f"L0 batch 17 {v.card} {v.role} (Claude agent D)")
        if v.role == "H1":
            h1[v.card] = r
    for card, rs in by_card.items():
        ps = {role: p_two_sided(r.dev.verdict.nw_t_net) for role, r in rs.items()}
        adj = holm(ps)
        results["cards"][card]["holm"] = {"p_raw": ps, "p_holm": adj}
        for role, r in rs.items():
            base = {
                "candidate_id": r.card_id,
                "run_id": RUN_ID,
                "sample": "development",
                "unit": "p",
                "n_obs": r.dev.verdict.sessions,
                "cost_id": r.dev.verdict.cost_id,
                "code": r.code,
                "status": "ok",
                "note": "two-sided normal p of the development daily net NW t; Holm over H1+Sa",
            }
            rows.append({**base, "metric": "p_net", "value": ps[role]})
            rows.append({**base, "metric": "holm_p_net", "value": adj[role]})
    results["diagnostics"] = DIAG
    results["last_date_read"] = {k: str(v) for k, v in sorted(LAST_READ.items())}
    if any(v >= CUTOFF for v in LAST_READ.values()):
        msg = "a source was read past 2022"
        raise AssertionError(msg)
    rows = clean_rows(rows)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (OUT / "results.json").write_text(
        json.dumps(_jsonable(results), indent=1, allow_nan=False) + "\n"
    )
    figures(h1)
    LOG.info("wrote %d trial rows; last dates read: %s", len(rows), results["last_date_read"])


if __name__ == "__main__":
    main()
