"""L0 batch 23 screen (Claude): card MINUTES-1, the FOMC minutes clock.

Card: ``research/signals/L0/batch_2026-12-08_b23_minutes.md`` (binding): harness
``ustalpha.screen`` (development 2010-06-07..2018-12-31, validation 2019-2022 for book admission,
2023+ sealed), ``desk-v1`` at USD 3k DV01, L0 gates and book admission as batch 16
(``research/signals/L0/batch_2026-12-07_b16_sleeves.md``, "The sleeve track"). Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b23/screen_b23.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file (no price
level, no trade ledger, no cost parameter). Each variant reads development and validation once
through ``run_card``; nothing dated 2023-01-01 or later is read (the harness refuses it).

Rulings (written 2026-12-08 before any return of this card was computed; the only data read
before them was the marked-session calendar of ZN and ZF, dates only: every minutes day in both
windows is a marked session, and the two roots share one calendar)
------------------------------------------------------------------------------------------------
- R1 Release day D = every ``kind = minutes`` date of ``configs/calendars/fomc_dates.csv`` (14:00
  New York release). Sessions are the harness's marked sessions of the traded root
  (``marks.session_calendar``). D's anchor = the first marked session on or after D. If D had no
  15:00 mark, PROCESS 2b (C1) applies: the hold runs to the next marked session (the return spans
  the unmarked day) and the event is kept. No minutes day 2010-2022 needs this (checked on dates),
  but the code implements it and a test covers it.
- R2 H1 hold: from the mark of the last marked session strictly before D to the mark of D's
  anchor (one return; the 14:00 release lies inside it). S1 hold: from the anchor's mark to the
  next marked session's mark. S2 = H1 on ZF. +1 unit (USD 3k DV01, front contract, rolled by the
  harness: a roll at the entry or exit mark is charged as the harness does).
- R3 Hold clock. "From the 15:00 mark of X to the 15:00 mark of Y" = the position is held after
  the marks of X .. Y-1 (it earns the returns into X+1 .. Y) and is flat after Y's mark. Date
  labels: the position held after session s's mark is the decision labelled with the previous
  marked session (known by 24:00 New York, executed at s's mark by the harness).
- R4 An event is kept only when its entry and exit sessions are both marked sessions inside the
  window. Releases outside a window are not read. No other event is dropped; coincident events
  stay in every variant.
- R5 Trades, round trips, NW t (lag 10), Sharpe (252 sessions), USD/day, L0 gates, book admission
  and the EOM-1 correlation are the harness's. H1 alone decides; S1 and S2 get Holm inside the
  card over {H1, S1, S2} (two-sided normal p of the daily net NW t, per window) and are never
  admitted on their own. A variant with fewer than 100 development trades is labelled
  ``underpowered``: it cannot pass on t alone, and the label is reported beside the gates. Run id
  ``claude-r0-20261208``.
- R6 Coincident events (diagnostic only). Payrolls (``empsit``) and CPI (``cpi``) release dates
  from ``ustalpha.data.events`` (BLS archive); scheduled FOMC statement days
  (``configs/calendars/fomc_events.csv``, ``scheduled = 1``); month-end = the last marked session
  of each calendar month (the EOM-1 proxy's ME). Each event date maps to the first marked session
  on or after it. A release day is coincident when its anchor is within two marked sessions
  (|distance| <= 2) of any such event session. Per-trade gross and net (simple t, sd ddof 1) for
  coincident and isolated events, and per event type (one event can carry several types).
- R7 FOMC-1 reference. The harness has no FOMC-1 reference series (``reference.py`` holds only
  the always-long benchmark and the EOM-1 proxy), so a simple proxy is built as the brief says:
  +1 ZN from the mark of the last marked session before each scheduled statement day T to T's
  anchor mark (same clock as H1), simulated by the harness at ``desk-v1``. Reported beside it,
  information only: a proxy of the registered FOMC-1 H1 window (+1 ZN from the mark two marked
  sessions before T to the mark one session after T) and the book ledger's exit-booked
  ``FOMC-1 H1`` stream (``data/book/v1/daily_streams.parquet``), compared with this card's trades
  booked on exit. EOM-1 reference = the harness proxy (``reference.eom1_mtm``). Correlations of
  daily net per window and pooled, and the number of sessions where both are active (PROCESS 9).
- R8 By year: the harness's daily by-year table and per-trade statistics by entry year.
- R9 Benchmark (descriptive): the mean long return of the traded root over every marked session
  of the window (the drift any one-session long earns), with the Welch t of H1's per-trade gross
  against it.
- R10 Event-time path (PROCESS 2c, descriptive): mean cumulative long return of ZN and ZF from
  D-5 to D+5 marked sessions (offset 0 = after the return into D), each window, with one
  standard error.
- Fix (2026-12-08, after the first run; code only, no ruling changed): the first run anchored
  releases dated before a window's first session on that session, which gave S1 one extra trade
  in each window (the February and April 2010 minutes held 2010-06-08..09; the 2018-11-29
  minutes held 2019-01-02..03).
  R4 says such releases are not read; the code now drops them. H1 and S2 were unaffected.
"""

import json
import logging
import math
from bisect import bisect_left
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data.events import load_events
from ustalpha.screen import CardResult, LegSpec, Window, dumps_rows, marks, run_card, treasury
from ustalpha.screen.engine import simulate
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import booked_on_exit, newey_west_t
from ustalpha.screen.windows import window

LOG = logging.getLogger(__name__)
HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLES: Final = ("development", "validation")
FOMC_DATES: Final = CONFIG_DIR / "calendars" / "fomc_dates.csv"
FOMC_EVENTS: Final = CONFIG_DIR / "calendars" / "fomc_events.csv"
BOOK_STREAMS: Final = DATA_DIR / "book" / "v1" / "daily_streams.parquet"
FOMC1_SLEEVE: Final = "FOMC-1 H1"
COINCIDENT_SESSIONS: Final = 2
UNDERPOWERED_TRADES: Final = 100
PATH_BEFORE: Final = 5
PATH_AFTER: Final = 5
DAYS_PER_YEAR: Final = 252
MIN_CORR_OBS: Final = 250
COLORS: Final = ("#257de0", "#f47230", "#00b894", "#7a7a7a", "#191919")

type SignalFn = Callable[[Window], pd.DataFrame]
type Interval = tuple[date, date]  # (entry session, exit session): held after entry..exit-1


# ------------------------------------------------------------------ calendars (pure + readers)


def minutes_days() -> list[date]:
    """Minutes release dates (``kind = minutes``) of the FOMC calendar, ascending (R1)."""
    f = pd.read_csv(FOMC_DATES, dtype=str)
    if not {"date", "kind"} <= set(f.columns):
        msg = f"{FOMC_DATES} needs columns date and kind"
        raise ValueError(msg)
    days = pd.to_datetime(f.loc[f["kind"].eq("minutes"), "date"], format="%Y-%m-%d").dt.date
    out = sorted(set(days))
    if not out:
        msg = f"no minutes rows in {FOMC_DATES}"
        raise ValueError(msg)
    return out


def statement_days() -> list[date]:
    """Scheduled FOMC statement dates (``scheduled = 1``), ascending (R6, R7)."""
    f = pd.read_csv(FOMC_EVENTS, dtype=str)
    days = pd.to_datetime(f.loc[f["scheduled"].eq("1"), "date"], format="%Y-%m-%d").dt.date
    return sorted(set(days))


def anchor_index(cal: Sequence[date], day: date) -> int:
    """Index of the first marked session on or after ``day`` (``len(cal)`` if none; R1)."""
    return bisect_left(cal, day)


def event_intervals(
    cal: Sequence[date], days: Iterable[date], *, before: int, after: int
) -> list[tuple[date, Interval]]:
    """(event day, (entry, exit)) with entry = anchor - ``before``, exit = anchor + ``after``.

    ``cal`` is the window's ascending marked calendar. H1: ``before=1, after=0``; S1:
    ``before=0, after=1``. Releases outside ``cal``'s first..last session, and events whose
    entry or exit falls outside ``cal``, are dropped (R4).
    """
    if before + after < 1:
        msg = "a hold needs at least one return (before + after >= 1)"
        raise ValueError(msg)
    days_cal = sorted(cal)
    out: list[tuple[date, Interval]] = []
    for d in sorted(set(days)):
        if not days_cal or not days_cal[0] <= d <= days_cal[-1]:
            continue  # the release lies outside the calendar's window (R4)
        a = anchor_index(days_cal, d)
        i, j = a - before, a + after
        if i >= 0 and j < len(days_cal):
            out.append((d, (days_cal[i], days_cal[j])))
    return out


def held_from_intervals(cal: Sequence[date], intervals: Iterable[Interval]) -> pd.Series:
    """1.0 on sessions held after their mark (entry <= s < exit for some interval), else 0.0."""
    days = sorted(cal)
    held = np.zeros(len(days), dtype=float)
    pos = {d: i for i, d in enumerate(days)}
    for entry, exit_ in intervals:
        if entry in pos and exit_ in pos and pos[exit_] > pos[entry]:
            held[pos[entry] : pos[exit_]] = 1.0
    return pd.Series(held, index=pd.Index(days))


def to_labels(held: pd.DataFrame) -> pd.DataFrame:
    """Date-labelled target: the position held after session s's mark is labelled s-1 (R3)."""
    days = list(held.index)
    labels = [days[0] - timedelta(days=1), *days[:-1]]
    return pd.DataFrame(held.to_numpy(dtype=float), index=pd.Index(labels), columns=held.columns)


def event_target(
    cal: Sequence[date], days: Iterable[date], root: str, *, before: int, after: int
) -> pd.DataFrame:
    """+1 ``root`` over each event's hold, flat elsewhere (date labels, R2-R3)."""
    iv = [x for _, x in event_intervals(cal, days, before=before, after=after)]
    return to_labels(held_from_intervals(cal, iv).to_frame(root))


def calendar(w: Window, root: str) -> list[date]:
    """Marked sessions of ``root`` inside the window."""
    return list(marks.session_calendar(w.sample, root=root).index)


def event_signal(
    days: Sequence[date], root: str, *, before: int, after: int, name: str
) -> SignalFn:
    """Signal of one variant: long ``root`` around each day of ``days``."""

    def signal(w: Window) -> pd.DataFrame:
        return event_target(calendar(w, root), days, root, before=before, after=after)

    signal.__name__ = name
    return signal


def month_ends(cal: Sequence[date]) -> list[date]:
    """Last marked session of each calendar month in ``cal`` (R6)."""
    last: dict[tuple[int, int], date] = {}
    for d in sorted(cal):
        last[(d.year, d.month)] = d
    return sorted(last.values())


def coincidence(
    cal: Sequence[date],
    days: Sequence[date],
    events: Mapping[str, Sequence[date]],
    k: int = COINCIDENT_SESSIONS,
) -> pd.DataFrame:
    """Per release day: anchor session and, per event type, whether one is within ``k`` sessions.

    Every date (release and event) maps to its anchor (first marked session on or after it);
    distance counts marked sessions. Rows only for release days anchored inside ``cal`` (R6).
    """
    days_cal = sorted(cal)
    n = len(days_cal)
    pos = {t: sorted({anchor_index(days_cal, d) for d in ev}) for t, ev in events.items()}
    rows = []
    for d in days:
        a = anchor_index(days_cal, d)
        if a >= n:
            continue
        row: dict[str, Any] = {"day": d, "anchor": days_cal[a]}
        for t, p in pos.items():
            arr = np.array(p, dtype=np.int64)
            row[t] = bool(len(arr) and (np.abs(arr - a) <= k).any())
        rows.append(row)
    out = pd.DataFrame(rows)
    if len(out):
        out = out.assign(coincident=out[list(events)].any(axis=1))
    return out


@cache
def macro_days(kind: str) -> tuple[date, ...]:
    """Release dates of a BLS 08:30 event (``empsit`` or ``cpi``) before 2023 (R6)."""
    ev = load_events([kind])
    days = ev["time_utc"].dt.tz_convert("America/New_York").dt.date
    return tuple(sorted({d for d in days if d < date(2023, 1, 1)}))


# ------------------------------------------------------------------ variants


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated variant of the card."""

    role: str
    card_id: str
    root: str
    before: int
    after: int
    text: str

    @property
    def legs(self) -> dict[str, LegSpec]:
        """Harness legs."""
        return {self.root: treasury(self.root)}

    @property
    def signal(self) -> SignalFn:
        """Signal function."""
        name = f"minutes_{self.role.lower()}_{self.root.lower()}"
        return event_signal(
            minutes_days(), self.root, before=self.before, after=self.after, name=name
        )

    def release_of(self, cal: Sequence[date]) -> dict[date, date]:
        """Entry session -> release day, for the trades of this variant."""
        iv = event_intervals(cal, minutes_days(), before=self.before, after=self.after)
        return {entry: d for d, (entry, _) in iv}


def variants() -> list[Variant]:
    """H1, S1, S2 (R2)."""
    return [
        Variant(role="H1", card_id="MINUTES-1/H1/pre", root="ZN", before=1, after=0,
                text="+1 ZN from the mark of the session before the minutes day to its mark"),
        Variant(role="S1", card_id="MINUTES-1/S1/post", root="ZN", before=0, after=1,
                text="+1 ZN from the minutes day's mark to the next session's mark"),
        Variant(role="S2", card_id="MINUTES-1/S2/zf", root="ZF", before=1, after=0,
                text="+1 ZF from the mark of the session before the minutes day to its mark"),
    ]  # fmt: skip


# ------------------------------------------------------------------ statistics (pure)


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p values (NaN p stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def trade_stats(trades: pd.DataFrame) -> dict[str, Any]:
    """Per-trade gross and net with a simple t of the net (sd ddof 1)."""
    n = len(trades)
    if n == 0:
        return {"trades": 0}
    net = trades["net_bp"].astype(float)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    return {
        "trades": n,
        "gross_per_trade_bp": float(trades["gross_bp"].mean()),
        "net_per_trade_bp": float(net.mean()),
        "net_sum_bp": float(net.sum()),
        "t_net": float(net.mean() / (sd / math.sqrt(n))) if n > 1 and sd > 0 else math.nan,
        "hit_rate": float((net > 0).mean()),
    }


def year_split(trades: pd.DataFrame) -> dict[str, Any]:
    """Per-trade statistics by the entry session's calendar year (R8)."""
    year = pd.Series([d.year for d in trades["entry"]], index=trades.index)
    return {str(y): trade_stats(trades.loc[year == y]) for y in sorted(set(year))}


def coincident_split(
    trades: pd.DataFrame, release_of: Mapping[date, date], flags: pd.DataFrame
) -> dict[str, Any]:
    """R6: per-trade statistics for coincident and isolated releases and per event type."""
    day = trades["entry"].map(dict(release_of))
    if day.isna().any():
        msg = "a trade's entry is not the entry of a minutes hold"
        raise ValueError(msg)
    f = flags.set_index("day")
    types = [c for c in f.columns if c not in {"anchor", "coincident"}]
    coin = day.map(f["coincident"].to_dict()).astype(bool)
    out: dict[str, Any] = {
        "coincident": trade_stats(trades.loc[coin]),
        "isolated": trade_stats(trades.loc[~coin]),
    }
    for t in types:
        out[f"near_{t}"] = trade_stats(trades.loc[day.map(f[t].to_dict()).astype(bool)])
    return out


def welch_t(a: np.ndarray, b: np.ndarray) -> float:
    """Welch t of mean(a) - mean(b)."""
    if len(a) < 2 or len(b) < 2:
        return math.nan
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float((a.mean() - b.mean()) / se) if se > 0 else math.nan


def corr_full(a: pd.Series, b: pd.Series, min_obs: int = MIN_CORR_OBS) -> dict[str, Any]:
    """Full-sample correlation and the sessions where both are nonzero."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").fillna(0.0)
    joint = (j["a"] != 0) & (j["b"] != 0)
    ok = len(j) >= min_obs and j["a"].std() > 0 and j["b"].std() > 0
    jj = j.loc[joint]
    ok_joint = len(jj) >= 3 and jj["a"].std() > 0 and jj["b"].std() > 0
    return {
        "sessions": len(j),
        "corr": float(j["a"].corr(j["b"])) if ok else math.nan,
        "joint_nonzero_sessions": int(joint.sum()),
        "corr_joint": float(jj["a"].corr(jj["b"])) if ok_joint else math.nan,
    }


# ------------------------------------------------------------------ data-backed diagnostics


def long_returns(sample: str, root: str) -> pd.Series:
    """Daily long return of ``root`` (yield bp per unit; roll gap or first row -> 0) by session."""
    m = marks.treasury_marks([root], sample=sample)
    return pd.Series(
        m["long_ret_bp"].fillna(0.0).to_numpy(dtype=float), index=pd.Index(m["session_date"])
    )


@cache
def fomc_proxy(sample: str, before: int = 1, after: int = 0) -> pd.Series:
    """Daily net of the FOMC-1 proxy (+1 ZN around scheduled statements, harness, R7)."""
    w = window(sample)
    tgt = event_target(calendar(w, "ZN"), statement_days(), "ZN", before=before, after=after)
    sim = simulate(tgt, {"ZN": treasury("ZN")}, sample=sample)
    return sim.daily["net_bp"].rename(f"fomc_proxy_{before}_{after}")


def fomc1_booked(sample: str) -> pd.Series:
    """The book ledger's exit-booked FOMC-1 H1 stream inside the window (empty if absent)."""
    if not BOOK_STREAMS.is_file():
        return pd.Series(dtype=float)
    w = window(sample)
    s = pd.read_parquet(BOOK_STREAMS, filters=[("sleeve", "=", FOMC1_SLEEVE)])
    s = s.loc[(s["session_date"] >= w.start) & (s["session_date"] <= w.end)]
    out = pd.Series(s["net_bp"].to_numpy(dtype=float), index=pd.Index(s["session_date"]))
    return out.sort_index()


def benchmark(sample: str, root: str, trades: pd.DataFrame) -> dict[str, Any]:
    """R9: mean one-session long return of ``root`` vs the variant's per-trade gross."""
    w = window(sample)
    ret = long_returns(sample, root)
    r = ret.loc[[w.contains(d) for d in ret.index]].to_numpy(dtype=float)[1:]
    g = trades["gross_bp"].to_numpy(dtype=float)
    return {
        "all_session_mean_long_bp": float(r.mean()),
        "all_session_sd_bp": float(r.std(ddof=1)),
        "sessions": len(r),
        "variant_gross_per_trade_bp": float(g.mean()) if len(g) else math.nan,
        "welch_t_gross_vs_all_sessions": welch_t(g, r),
    }


def event_path(sample: str, root: str) -> dict[str, Any]:
    """R10: mean cumulative long return of ``root`` from D-5 to D+5 (bp per unit, +/- 1 se)."""
    w = window(sample)
    ret = long_returns(sample, root)
    idx = list(ret.index)
    vals = ret.to_numpy(dtype=float)
    rows = []
    for d in minutes_days():
        a = anchor_index(idx, d)
        if a >= len(idx) or a - PATH_BEFORE < 1 or a + PATH_AFTER >= len(idx):
            continue
        if not (w.contains(idx[a - PATH_BEFORE]) and w.contains(idx[a + PATH_AFTER])):
            continue
        seg = vals[a - PATH_BEFORE + 1 : a + PATH_AFTER + 1]
        rows.append(np.r_[0.0, np.cumsum(seg)])
    arr = np.array(rows)
    return {
        "offsets": list(range(-PATH_BEFORE, PATH_AFTER + 1)),
        "mean_cum_bp": arr.mean(axis=0).tolist(),
        "se_bp": (arr.std(axis=0, ddof=1) / math.sqrt(len(arr))).tolist(),
        "events": len(arr),
    }


def event_flags(sample: str, root: str) -> pd.DataFrame:
    """R6 flags for the release days of the window."""
    cal = calendar(window(sample), root)
    events = {
        "payrolls": macro_days("empsit"),
        "cpi": macro_days("cpi"),
        "fomc": tuple(statement_days()),
        "month_end": tuple(month_ends(cal)),
    }
    days = [d for d in minutes_days() if cal[0] <= d <= cal[-1]]
    return coincidence(cal, days, events)


def diagnostics(v: Variant, r: CardResult) -> dict[str, Any]:
    """R6-R9 for one variant, per window and pooled."""
    out: dict[str, Any] = {}
    for s in SAMPLES:
        sim = r.results[s].simulation
        trades = sim.trades
        cal = calendar(window(s), v.root)
        flags = event_flags(s, v.root)
        net = sim.daily["net_bp"]
        booked = booked_on_exit(trades, pd.Index(sim.daily.index))
        out[s] = {
            "trade_stats": trade_stats(trades),
            "by_year_trades": year_split(trades),
            "coincident": coincident_split(trades, v.release_of(cal), flags),
            "coincident_count": int(flags["coincident"].sum()),
            "flag_counts": {
                c: int(flags[c].sum()) for c in ("payrolls", "cpi", "fomc", "month_end")
            },
            "corr_fomc1_proxy": corr_full(net, fomc_proxy(s)),
            "corr_fomc1_registered_window_proxy": corr_full(net, fomc_proxy(s, 2, 1)),
            "corr_fomc1_ledger_booked": corr_full(booked, fomc1_booked(s)),
            "corr_eom1_proxy": corr_full(net, eom1_mtm(s)),
            "benchmark": benchmark(s, v.root, trades),
        }
    pooled = pd.concat([r.results[s].simulation.daily["net_bp"] for s in SAMPLES])
    out["pooled"] = {
        "corr_fomc1_proxy": corr_full(pooled, pd.concat([fomc_proxy(s) for s in SAMPLES])),
        "corr_fomc1_registered_window_proxy": corr_full(
            pooled, pd.concat([fomc_proxy(s, 2, 1) for s in SAMPLES])
        ),
        "corr_eom1_proxy": corr_full(pooled, pd.concat([eom1_mtm(s) for s in SAMPLES])),
    }
    out["underpowered"] = r.dev.verdict.trades < UNDERPOWERED_TRADES
    return out


# ------------------------------------------------------------------ the run


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, np.floating | np.integer | np.bool_):
        return _clean(obj.item())
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def _row(
    cid: str, sample: str, metric: str, value: float, *, unit: str, n: int, **kw: Any
) -> dict[str, Any]:
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": float(value),
        "unit": unit,
        "n_obs": int(n),
        **kw,
        "status": "ok",
    }


def extra_rows(items: Sequence[tuple[Variant, CardResult]]) -> tuple[dict[str, Any], list[Any]]:
    """Holm inside the card per window, and the underpowered flag (finite values only)."""
    summary: dict[str, Any] = {}
    rows: list[Any] = []
    for sample in SAMPLES:
        ps = {v.card_id: two_sided_p(r.results[sample].verdict.nw_t_net) for v, r in items}
        adj = holm(ps)
        summary[sample] = {k: {"p_two_sided": ps[k], "p_holm": adj[k]} for k in ps}
        for v, r in items:
            vd = r.results[sample].verdict
            if math.isfinite(adj[v.card_id]):
                rows.append(
                    _row(v.card_id, sample, "holm_p_net", adj[v.card_id], unit="p", n=vd.sessions,
                         cost_id=vd.cost_id, code=r.code,
                         note=f"Holm over {len(items)} variants of MINUTES-1")
                )  # fmt: skip
    for v, r in items:
        vd = r.dev.verdict
        rows.append(
            _row(v.card_id, "development", "underpowered", float(vd.trades < UNDERPOWERED_TRADES),
                 unit="pass", n=vd.trades, cost_id=vd.cost_id, code=r.code,
                 note=f"1 = fewer than {UNDERPOWERED_TRADES} development trades")
        )  # fmt: skip
    return summary, rows


def run_all() -> dict[str, Any]:
    """Run every variant on development and validation; write results, trials and figures."""
    results: dict[str, Any] = {"variants": {}}
    rows: list[dict[str, Any]] = []
    items: list[tuple[Variant, CardResult]] = []
    for v in variants():
        LOG.info("running %s", v.card_id)
        res = run_card(v.signal, v.legs, v.card_id, run_id=RUN_ID)
        items.append((v, res))
        rows += res.trial_rows(note=f"b23 {v.role}: {v.text}")
        results["variants"][v.card_id] = {
            "role": v.role,
            "rule": v.text,
            **res.to_json(),
            "diagnostics": diagnostics(v, res),
        }
    summary, xrows = extra_rows(items)
    rows += xrows
    results["holm"] = summary
    paths = {f"{root}_{s}": event_path(s, root) for root in ("ZN", "ZF") for s in SAMPLES}
    results["event_path"] = paths
    results["fomc1_proxy"] = {
        s: {
            "mean_daily_net_bp": float(fomc_proxy(s).mean()),
            "nw_t": newey_west_t(fomc_proxy(s)),
            "active_sessions": int((fomc_proxy(s) != 0).sum()),
        }
        for s in SAMPLES
    }
    results["_meta"] = {
        "run_id": RUN_ID,
        "batch": "research/signals/L0/batch_2026-12-08_b23_minutes.md",
        "units": "yield bp per USD 3k DV01 unit; usd_per_day at 1 unit",
        "windows": {
            "development": "2010-06-07..2018-12-31",
            "validation": "2019-01-01..2022-12-31",
        },
        "fomc1_reference": "proxy built here (harness has none): +1 ZN, T-1 mark to T mark",
        "eom1_reference": "ustalpha.screen.reference.eom_last3 (ZN, last three marked sessions)",
    }
    if any(r["value"] is None for r in rows):
        msg = "a trial row has a null value"
        raise ValueError(msg)
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    (HERE / "trials.jsonl").write_text(dumps_rows(rows))
    figures(items, paths)
    return results


def figures(items: Sequence[tuple[Variant, CardResult]], paths: Mapping[str, Any]) -> None:
    """Fig 1: cumulative daily net (variants, FOMC-1 proxy). Fig 2: event path around D."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting loaded only when figures are drawn

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    fig, ax = plt.subplots(figsize=(10, 5.5))
    for k, (v, r) in enumerate(items):
        net = pd.concat([r.results[s].simulation.daily["net_bp"] for s in SAMPLES])
        x = pd.to_datetime(pd.Index(net.index))
        lw = 1.8 if v.role == "H1" else 1.0
        ax.plot(x, net.cumsum().to_numpy(), lw=lw, color=COLORS[k], label=v.card_id)
    fomc = pd.concat([fomc_proxy(s) for s in SAMPLES])
    ax.plot(pd.to_datetime(pd.Index(fomc.index)), fomc.cumsum().to_numpy(), lw=1.0, ls="--",
            color=COLORS[3], label="FOMC-1 proxy (+ZN, T-1 to T)")  # fmt: skip
    ax.axvline(date(2019, 1, 1), color="#666666", ls=":", lw=0.8)  # type: ignore[arg-type]  # dates are valid x values on a date axis
    ax.axhline(0, color="#191919", lw=0.5)
    ax.grid(alpha=0.2)
    ax.set_title("MINUTES-1: cumulative net (desk-v1), development | validation from 2019")
    ax.set_xlabel("session date")
    ax.set_ylabel("cumulative net, yield bp (USD 3k DV01 units)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=110)
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True)
    for ax, s in zip(axes, SAMPLES, strict=True):
        for j, root in enumerate(("ZN", "ZF")):
            p = paths[f"{root}_{s}"]
            xo = np.array(p["offsets"])
            y, se = np.array(p["mean_cum_bp"]), np.array(p["se_bp"])
            ax.plot(xo, y, color=COLORS[j], lw=1.6, marker="o", ms=4,
                    label=f"{root} long ({p['events']} releases)")  # fmt: skip
            ax.fill_between(xo, y - se, y + se, color=COLORS[j], alpha=0.12, lw=0)
        ax.axvspan(-1, 0, color="#00b894", alpha=0.10)
        ax.axvspan(0, 1, color="#f47230", alpha=0.08)
        ax.axhline(0, color="#191919", lw=0.5)
        ax.grid(alpha=0.2)
        ax.set_title(s)
        ax.set_xlabel("marked sessions relative to minutes day D (green: H1; orange: S1)")
    axes[0].set_ylabel("mean cumulative long return, yield bp per unit (+/- 1 se)")
    axes[1].legend(fontsize=8)
    fig.suptitle("Treasury futures around FOMC minutes releases (gross, before cost)")
    fig.tight_layout()
    fig.savefig(HERE / "fig2_event_path.png", dpi=110)
    plt.close(fig)


def main() -> None:
    """Run the screen and log a one-line summary per variant."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run_all()
    for cid, v in res["variants"].items():
        d, val = v["samples"]["development"], v["samples"]["validation"]
        LOG.info(
            "%s l0=%s book=%s dev n=%s t=%s net/tr=%s | val n=%s t=%s net/tr=%s",
            cid, v["l0_passed"], v["book_candidate"], d["trades"], d["nw_t_net"],
            d["net_per_trade_bp"], val["trades"], val["nw_t_net"], val["net_per_trade_bp"],
        )  # fmt: skip


if __name__ == "__main__":
    main()
