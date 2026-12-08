"""L0 batch 26 screen (Claude): SBREG-1, EVRP-1 (H1 + S1) and CTACRD-1 on the sleeve track.

Cards: ``research/signals/L0/batch_2026-12-08_b26_scout.md`` (binding). Sleeve gates and book
admission: ``research/signals/L0/batch_2026-12-07_b16_sleeves.md`` ("The sleeve track"), plus the
b26 addition for ``recent``. Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b26/screen_b26.py

Every variant is a signal function ``f(window) -> target units per leg`` run once through the shared
harness ``ustalpha.screen.run_card`` on development 2010-06-07..2018-12-31 (decides L0), validation
2019-2022 and recent 2023-2024 (book admission). Nothing dated 2025-01-01 or later is read. Writes
``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price level, no
trade ledger, no cost parameter.

Rulings (written 2026-12-08 before any return of these cards was computed)
---------------------------------------------------------------------------
Common
- R1 Harness conventions unchanged (``ustalpha.screen.engine``): 15:00 New York marks, execution
  at the first mark strictly after the decision time, no return across a roll, every leg USD 3k
  DV01 per unit (GSW synthetic-CTD DV01), ``desk-v1`` per order, each window flat to flat.
- R2 Decision day. "Every Friday (Monday) at the 15:00 mark" = every marked session of the
  traded (first) leg that falls on a Friday (Monday). A week whose Friday (Monday) has no mark
  (Good Friday, a holiday Monday, a vendor gap) makes no decision; no substitute day is added.
  The decision time is that session's mark time minus one second, so the harness executes it at
  that same 15:00 mark, and every input must be public by then (R3).
- R3 Inputs are public before the decision. ES: CME daily settlement of the front contract
  (``marks.settlement_marks``), known at its ``available_at`` (running maximum over rows). VIX:
  FRED VIXCLS close of date d, known at 24:00 New York of d (b16b C3). ZN: the 15:00 mark of
  session d, known at its ``available_at``. CFTC report: its ``available_at`` (15:30 New York on
  the release date, holiday and shutdown delays included, ``ustalpha.data.positioning``). A
  decision on session F uses the latest input date d < F whose (running-max) known time is at or
  before the decision time: normally Thursday for a Friday card ("closes of the previous
  session"); if Thursday's ES settlement were not yet public, Wednesday's.
- R4 Hold. "Hold N sessions" counts marked sessions of the first leg: a trigger executed at mark
  k is held after marks k..k+N-1 and closed at mark k+N (b16b C2). Each decision day on which
  the condition holds is a trigger; a new trigger restarts the N-session hold from its own mark
  and the latest trigger's side wins. "Otherwise flat" = no new trigger; a running hold is not
  cut by a later non-trigger. Rows decided after a window's last day are dropped (b16b C4).
- R5 ZN "price return" of session d = (mark_d - prev_d) / prev_d of the contract held into d
  (harness ``prev_px``; never two contracts). A roll gap (missing prev) counts as a zero return.
  An N-session return is the sum of the last N daily price returns (only its sign is used).
- R6 Rolling statistics include the current row and need the full window (no shorter fallback):
  standard deviations are sample sds (ddof 1); z-scores are (x - rolling mean) / rolling sd.
- R7 Verdicts. L0 = the harness development gates. Book admission = the harness
  ``sleeve_admission`` on development + validation AND, on recent, mean daily net > 0 and mean
  without the five best days > 0 (the card's text; the recent largest-year share is reported but
  not deciding). Correlation with the EOM-1 H1 proxy is the harness's per window and pooled
  development + validation (deciding, < 0.3); pooled over all three windows is reported. H1
  decides a card; EVRP-1 S1 is reported with Holm over {H1, S1} per window (two-sided normal p
  of the daily net NW t) and is never admitted alone.
- R8 Candidate ids ``SBREG-1/H1/fri10``, ``EVRP-1/H1/zb20``, ``EVRP-1/S1/flat`` and (R13)
  ``CTACRD-1/P1/levfunds``; run id ``claude-r0-20261208``.
- R9 Data start. ZN marks and ES settlements start 2010-06-08 (vendor start); no earlier
  lookback exists, so each card is flat until its longest window is full: SBREG-1 from about
  June 2011 (252 ES sessions), EVRP-1 from about mid-2013 (156 weekly values), CTACRD-1 from
  about late 2010 (126 ZN sessions; the CFTC series starts 2006). Flat sessions count as zero
  in every statistic (harness).

SBREG-1 H1 (``fri10``)
- R10 rho = sample correlation of the last 63 dates on which both an ES settlement log return
  (same contract) and a ZN 15:00 price return (R5) exist, the two paired by date (ES settlement of
  trade date d with ZN's 15:00 return into d). The card says "15:00-to-15:00" for both, but no ES
  15:00 mark exists in the harness and the brief fixes ES at its settlement ("ES closes of the
  previous session"); the one-hour offset is accepted and stated. z = (sum of the last 10 ES log
  returns) / (sd of the last 252 ES log returns x sqrt(10)), on ES dates. Trigger when |z| >= 1.0
  and rho > +0.20 (ZN +sign(z)) or rho < -0.20 (ZN -sign(z)); both strict as written. Hold 10.

EVRP-1 H1 (``zb20``) and S1 (``flat``)
- R11 EVRP on date d = (VIX_d / 100)^2 - (252 / 21) x sum of the last 21 squared ES settlement
  log returns through d (annualised realised variance, not demeaned: the variance-premium
  convention). d = the latest date with both a VIX close and an ES settlement public before the
  decision (R3). The weekly series is the EVRP picked on each decision Friday; z = its z-score
  over the trailing 156 weekly values (current included, all 156 required). z >= +1.0: H1 long
  ZB 20 sessions; z <= -1.0: short ZB. S1: the DV01-neutral flattener (ZB +1, ZT -1) on z >= +1,
  steepener (ZB -1, ZT +1) on z <= -1, held 20 ZB sessions; ZB is the first leg, so the harness's
  long side (+1) is the flattener.

CTACRD-1 (proxy, see R13)
- R12 Monday decisions (R2) use ZN marks of sessions before Monday (normally Friday's mark) and
  the latest CFTC report public by the decision time (normally the one released Friday 15:30;
  a report delayed to Monday 15:30 or later waits a week). S = sign(r21) + sign(r63) + sign(r126)
  of ZN price returns (R5). vol10 = sd of the last 10 daily price returns; its "63-session
  median" = median of vol10 over the last 63 sessions; the vol rule is vol10 > median (strict).
  zc = z-score of the positioning share over the trailing 156 weekly reports (current included,
  all required). S = +3, zc >= +1.5, vol rule: ZN -1 for 10 sessions; S = -3, zc <= -1.5, vol
  rule: ZN +1.
- R13 The card's input is not held. ``data/cftc/cot_legacy_futures.csv`` (the only legacy COT
  table) stores open interest only, with no non-commercial long or short; fetching the legacy files
  is outside this screen's brief (data are read-only; nothing outside this folder is touched).
  So ``CTACRD-1/H1/fade10`` is NOT run and stays unscreened. As a clearly labelled stand-in, the
  same rule is run with the CFTC TFF futures-only report for ZN (contract 043602, same Tuesday
  as-of, same Friday 15:30 release): share = (leveraged funds long - leveraged funds short) /
  open interest, the TFF category closest to the trend-following funds of the mechanism. It is
  logged as ``CTACRD-1/P1/levfunds``, decides nothing and cannot admit the card: a pass would only
  justify fetching the legacy data and running H1 as written. TFF leveraged funds also carry the
  cash-futures basis short (large from about 2018), which legacy non-commercials share in part.
"""

import itertools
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

from ustalpha.book import ledger
from ustalpha.config import DATA_DIR
from ustalpha.data.positioning import tff
from ustalpha.screen import CardResult, LegSpec, Window, dumps_rows, marks, run_card, treasury
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import eom1_booked
from ustalpha.screen.windows import HOLDOUT_START, window

mpl.use("Agg")
import matplotlib.pyplot as plt

LOG = logging.getLogger("screen_b26")
NY: Final = "America/New_York"
OUT_DIR: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLES: Final = ("development", "validation", "recent")
VIX_PATH: Final = DATA_DIR / "macro" / "vix.csv"
FRIDAY: Final = 4
MONDAY: Final = 0
DAYS_PER_YEAR: Final = 252
CORR_MAX: Final = 0.30
TFF_ZN_CODE: Final = "043602"
SERIES: Final = ("#257de0", "#f47230", "#00b894", "#f2a600")
INK: Final = "#2b2b2b"
INK_2: Final = "#6b6b6b"
GRID: Final = "#e4e4e4"


# ------------------------------------------------------------------ pure helpers: time


def ny_at(days: Sequence[date], hour: int = 15) -> pd.DatetimeIndex:
    """``hour``:00 New York on each date, as UTC timestamps."""
    local = pd.DatetimeIndex(pd.to_datetime(list(days))) + pd.Timedelta(hours=hour)
    return local.tz_localize(NY).tz_convert("UTC")


def end_of_day(days: Sequence[date]) -> pd.DatetimeIndex:
    """24:00 New York of each date (known by the end of the day), as UTC timestamps."""
    nxt = pd.DatetimeIndex(pd.to_datetime([d + timedelta(days=1) for d in days]))
    return nxt.tz_localize(NY).tz_convert("UTC")


def as_dates(values: Sequence[Any] | pd.Index | pd.Series) -> list[date]:
    """Python dates of date-like values (dates, naive or aware timestamps as given)."""
    return [pd.Timestamp(v).date() for v in values]


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Execution calendar of one leg: marked sessions and their mark times (UTC)."""

    mark_times: pd.DatetimeIndex
    session_dates: tuple[date, ...]


def decision_days(cal: Calendar, weekday: int) -> pd.DataFrame:
    """Marked sessions on ``weekday`` and their decision times (mark minus one second), R2.

    Returns:
        Columns ``session`` (date) and ``decision_at`` (UTC); one row per such session.
    """
    keep = [i for i, d in enumerate(cal.session_dates) if d.weekday() == weekday]
    at = cal.mark_times[keep] - pd.Timedelta(seconds=1)
    return pd.DataFrame({"session": [cal.session_dates[i] for i in keep], "decision_at": at})


def asof_positions(dates: Sequence[date], known: pd.Series, decisions: pd.DataFrame) -> np.ndarray:
    """Row of the latest input usable by each decision (R3), or -1 when none is.

    Args:
        dates: input dates, strictly ascending.
        known: time (UTC) each row became public, aligned with ``dates``.
        decisions: ``decision_days`` frame (``session``, ``decision_at``).

    Returns:
        Integer positions into ``dates``: the last row with date < session and running-max known
        time <= decision time.
    """
    if not all(a < b for a, b in itertools.pairwise(dates)):
        msg = "input dates must be strictly ascending"
        raise ValueError(msg)
    run = pd.DatetimeIndex(pd.Series(pd.DatetimeIndex(known).tz_convert("UTC")).cummax())
    run_ns = run.as_unit("ns").asi8
    cut_ns = pd.DatetimeIndex(decisions["decision_at"]).tz_convert("UTC").as_unit("ns").asi8
    by_time = np.searchsorted(run_ns, cut_ns, side="right") - 1
    d_ns = pd.DatetimeIndex(pd.to_datetime(list(dates))).as_unit("ns").asi8
    s_ns = pd.DatetimeIndex(pd.to_datetime(list(decisions["session"]))).as_unit("ns").asi8
    by_date = np.searchsorted(d_ns, s_ns, side="left") - 1
    return np.minimum(by_time, by_date).astype(np.int64)


def hold_target(
    triggers: pd.DataFrame,
    n_hold: int,
    mark_times: pd.DatetimeIndex,
    session_dates: Sequence[date],
) -> pd.DataFrame:
    """Target rows that hold each trigger's leg vector for ``n_hold`` reference sessions (R4).

    Args:
        triggers: index = tz-aware decision times, columns = legs, values = units at entry.
        n_hold: sessions held (returns earned) per trigger.
        mark_times: execution times of the reference leg's marks (ascending, UTC).
        session_dates: the session date of each mark.

    Returns:
        Target frame (UTC index, columns = legs): a row at each trigger time and a row dated 15:00
        New York of session k+N-1 where a hold expires. Triggers executing after the last mark are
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
    exit_times = ny_at(list(session_dates))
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


def drop_after(target: pd.DataFrame, w: Window) -> pd.DataFrame:
    """Rows decided by the window's last day (New York date), R4."""
    days = pd.Index(pd.DatetimeIndex(target.index).tz_convert(NY).date)
    return target.loc[days <= w.end]


# ------------------------------------------------------------------ pure helpers: features


def rolling_z(x: pd.Series, n: int) -> pd.Series:
    """(x - mean of the last n rows) / sd (ddof 1) of the last n rows; current row included."""
    r = x.rolling(n, min_periods=n)
    return (x - r.mean()) / r.std(ddof=1)


def sbreg_features(es_ret: pd.Series, zn_ret: pd.Series) -> pd.DataFrame:
    """SBREG-1 inputs on dates with both returns (R10).

    Args:
        es_ret: ES same-contract settlement log returns by date (ascending).
        zn_ret: ZN 15:00 price returns by date (ascending).

    Returns:
        Index = common dates; ``z`` (ES 10-session return over its 252-session sd x sqrt(10),
        computed on ES dates) and ``rho`` (63-date correlation on common dates).
    """
    es = es_ret.dropna().sort_index()
    z = es.rolling(10, min_periods=10).sum() / (
        es.rolling(252, min_periods=252).std(ddof=1) * math.sqrt(10)
    )
    joint = pd.concat([es.rename("es"), zn_ret.dropna().rename("zn")], axis=1, join="inner")
    joint = joint.sort_index()
    rho = joint["es"].rolling(63, min_periods=63).corr(joint["zn"])
    return pd.DataFrame({"z": z.reindex(joint.index), "rho": rho})


def sbreg_side(
    z: np.ndarray, rho: np.ndarray, z_thr: float = 1.0, rho_thr: float = 0.20
) -> np.ndarray:
    """ZN units: +sign(z) when rho > +thr, -sign(z) when rho < -thr, |z| >= z_thr; else 0."""
    z = np.asarray(z, dtype=float)
    rho = np.asarray(rho, dtype=float)
    ok = np.isfinite(z) & np.isfinite(rho) & (np.abs(z) >= z_thr)
    sgn = np.sign(np.nan_to_num(z))
    out = np.where(ok & (rho > rho_thr), sgn, np.where(ok & (rho < -rho_thr), -sgn, 0.0))
    return np.asarray(out, dtype=float)


def evrp_daily(vix: pd.Series, es_ret: pd.Series, n: int = 21) -> pd.Series:
    """EVRP by date: (VIX/100)^2 - (252/n) x sum of the last n squared ES log returns (R11).

    Args:
        vix: VIX close by date.
        es_ret: ES same-contract settlement log returns by date.
        n: realised-variance window in ES sessions.

    Returns:
        EVRP (annualised variance units) on dates with both inputs.
    """
    es = es_ret.dropna().sort_index()
    rv = (es**2).rolling(n, min_periods=n).sum() * (DAYS_PER_YEAR / n)
    joint = pd.concat([vix.rename("vix"), rv.rename("rv")], axis=1, join="inner").sort_index()
    return ((joint["vix"] / 100.0) ** 2 - joint["rv"]).rename("evrp")


def evrp_side(z: np.ndarray, thr: float = 1.0) -> np.ndarray:
    """+1 when z >= thr, -1 when z <= -thr, else 0."""
    z = np.asarray(z, dtype=float)
    return np.where(z >= thr, 1.0, np.where(z <= -thr, -1.0, 0.0))


def trend_vol_features(ret: pd.Series) -> pd.DataFrame:
    """CTACRD-1 ZN features by session (R5, R12).

    Args:
        ret: ZN daily price returns by session (NaN = roll gap, counted as zero).

    Returns:
        ``S`` (sum of signs of the 21, 63 and 126-session returns; NaN until 126 rows), ``vol10``
        and ``vol_med`` (median of vol10 over the last 63 sessions).
    """
    r = ret.sort_index().fillna(0.0)
    signs = [np.sign(r.rolling(k, min_periods=k).sum()) for k in (21, 63, 126)]
    score = signs[0] + signs[1] + signs[2]
    vol10 = r.rolling(10, min_periods=10).std(ddof=1)
    med = vol10.rolling(63, min_periods=63).median()
    return pd.DataFrame({"S": score, "vol10": vol10, "vol_med": med})


def ctacrd_side(
    score: np.ndarray, zc: np.ndarray, vol: np.ndarray, vol_med: np.ndarray, thr: float = 1.5
) -> np.ndarray:
    """ZN units: -1 on S = +3, zc >= thr, vol > median; +1 on S = -3, zc <= -thr, same vol rule."""
    score = np.asarray(score, dtype=float)
    zc = np.asarray(zc, dtype=float)
    hot = np.asarray(vol, dtype=float) > np.asarray(vol_med, dtype=float)
    short = (score == 3) & (zc >= thr) & hot
    long = (score == -3) & (zc <= -thr) & hot
    return np.where(short, -1.0, np.where(long, 1.0, 0.0))


def weekly_pick(
    frame: pd.DataFrame, known: pd.Series, decisions: pd.DataFrame
) -> tuple[pd.DataFrame, np.ndarray]:
    """Rows of ``frame`` used by each decision (R3); returns them indexed by decision time.

    Returns:
        (picked rows with ``input_date`` and ``decision_at`` columns, the used-row mask over
        ``decisions``).
    """
    pos = asof_positions(as_dates(frame.index), known, decisions)
    ok = pos >= 0
    picked = frame.iloc[pos[ok]].copy()
    picked = picked.assign(
        input_date=as_dates(picked.index),
        decision_at=pd.DatetimeIndex(decisions["decision_at"])[ok],
        session=list(decisions["session"].to_numpy()[ok]),
    )
    return picked.reset_index(drop=True), ok


# ------------------------------------------------------------------ data readers


def treasury_calendar(root: str, w: Window) -> Calendar:
    """15:00 marks (``available_at``) of a Treasury root from the data start to the window end."""
    m = marks.treasury_marks([root], sample=w.sample)
    return Calendar(
        mark_times=pd.DatetimeIndex(m["available_at"]).tz_convert("UTC"),
        session_dates=tuple(as_dates(m["session_date"])),
    )


def zn_returns(w: Window) -> tuple[pd.Series, pd.Series]:
    """ZN 15:00 price returns by session (R5) and each mark's ``available_at``."""
    m = marks.treasury_marks(["ZN"], sample=w.sample)
    idx = pd.Index(as_dates(m["session_date"]))
    ret = (m["mark_px"].astype(float) - m["prev_px"].astype(float)) / m["prev_px"].astype(float)
    known = pd.Series(pd.DatetimeIndex(m["available_at"]).tz_convert("UTC"), index=idx)
    return pd.Series(ret.to_numpy(dtype=float), index=idx), known


def es_returns(w: Window) -> tuple[pd.Series, pd.Series]:
    """ES settlement log returns by trade date and their running-max publish times (R3)."""
    s = marks.settlement_marks(["ES"], sample=w.sample).sort_values("trade_date", kind="stable")
    idx = pd.Index(as_dates(s["trade_date"]))
    known = pd.Series(pd.DatetimeIndex(s["available_at"]).tz_convert("UTC"), index=idx)
    return pd.Series(s["log_ret"].to_numpy(dtype=float), index=idx), known.cummax()


@cache
def _vix_all() -> pd.Series:
    raw = pd.read_csv(VIX_PATH, comment="#")
    raw["vix"] = pd.to_numeric(raw["vix"], errors="coerce")
    raw = raw.dropna(subset=["vix"])
    days = pd.Index(as_dates(raw["date"]))
    keep = days < HOLDOUT_START
    return pd.Series(raw.loc[keep, "vix"].to_numpy(dtype=float), index=days[keep]).sort_index()


def vix_upto(w: Window) -> pd.Series:
    """VIX close by date (FRED VIXCLS), 2010 to the window's end; never 2025 or later."""
    v = _vix_all()
    days = pd.Index(v.index)
    return v.loc[(days >= date(2010, 1, 1)) & (days <= w.end)]


@cache
def _tff_zn() -> pd.DataFrame:
    t = tff("futures_only", groups=("treasury_10y",))
    t = t.loc[t["contract_code"].eq(TFF_ZN_CODE)].sort_values("report_date")
    t = t.loc[t["report_date"] < pd.Timestamp(HOLDOUT_START, tz="UTC")]
    share = (t["lev_money_long_contracts"] - t["lev_money_short_contracts"]) / t[
        "open_interest_contracts"
    ]
    return pd.DataFrame(
        {
            "share": share.to_numpy(dtype=float),
            "available_at": pd.DatetimeIndex(t["available_at"]).tz_convert("UTC"),
        },
        index=pd.Index(as_dates(t["report_date"])),
    )


def positioning_upto(w: Window) -> pd.DataFrame:
    """ZN leveraged-funds net share of open interest by as-of date, public by the window's end."""
    t = _tff_zn()
    public = pd.Index(pd.DatetimeIndex(t["available_at"]).tz_convert(NY).date)
    return t.loc[public <= w.end]


# ------------------------------------------------------------------ signals


def sbreg_signal(w: Window) -> pd.DataFrame:
    """SBREG-1 H1: weekly Friday, ZN 10 sessions by the stock-bond regime and ES z (R10)."""
    es, es_known = es_returns(w)
    zn, zn_known = zn_returns(w)
    feat = sbreg_features(es, zn)
    known = pd.concat([es_known.reindex(feat.index), zn_known.reindex(feat.index)], axis=1).max(
        axis=1
    )
    cal = treasury_calendar("ZN", w)
    picked, _ = weekly_pick(feat, known, decision_days(cal, FRIDAY))
    side = sbreg_side(picked["z"].to_numpy(), picked["rho"].to_numpy())
    hit = side != 0
    trig = pd.DataFrame({"ZN": side[hit]}, index=pd.DatetimeIndex(picked["decision_at"])[hit])
    return drop_after(hold_target(trig, 10, cal.mark_times, cal.session_dates), w)


def evrp_weekly(w: Window, root: str = "ZB") -> pd.DataFrame:
    """EVRP picked on each Friday of ``root``'s calendar and its 156-week z (R11)."""
    es, es_known = es_returns(w)
    vix = vix_upto(w)
    ev = evrp_daily(vix, es).to_frame()
    vix_known = pd.Series(end_of_day(list(ev.index)), index=ev.index)
    known = pd.concat([es_known.reindex(ev.index), vix_known], axis=1).max(axis=1)
    cal = treasury_calendar(root, w)
    picked, _ = weekly_pick(ev, known, decision_days(cal, FRIDAY))
    return picked.assign(z=rolling_z(picked["evrp"], 156))


def evrp_triggers(side: np.ndarray, at: pd.DatetimeIndex, *, flattener: bool) -> pd.DataFrame:
    """Trigger rows of EVRP-1: H1 ZB = side; S1 ZB = side, ZT = -side (flattener on +1)."""
    side = np.asarray(side, dtype=float)
    hit = side != 0
    cols = {"ZB": side[hit], "ZT": -side[hit]} if flattener else {"ZB": side[hit]}
    return pd.DataFrame(cols, index=pd.DatetimeIndex(at)[hit])


def evrp_signal(*, flattener: bool) -> Callable[[Window], pd.DataFrame]:
    """EVRP-1: H1 ZB long/short 20 sessions, or S1 the ZB/ZT flattener/steepener."""

    def signal(w: Window) -> pd.DataFrame:
        wk = evrp_weekly(w)
        side = evrp_side(wk["z"].to_numpy())
        trig = evrp_triggers(side, pd.DatetimeIndex(wk["decision_at"]), flattener=flattener)
        cal = treasury_calendar("ZB", w)
        return drop_after(hold_target(trig, 20, cal.mark_times, cal.session_dates), w)

    return signal


def ctacrd_weekly(w: Window) -> pd.DataFrame:
    """Monday decisions with the ZN features and the positioning z they use (R12, R13)."""
    zn, zn_known = zn_returns(w)
    feat = trend_vol_features(zn)
    cal = treasury_calendar("ZN", w)
    dec = decision_days(cal, MONDAY)
    pz, _ = weekly_pick(feat, zn_known.reindex(feat.index), dec)
    pos = positioning_upto(w)
    cot = pd.DataFrame({"zc": rolling_z(pos["share"], 156)}, index=pos.index)
    pc, _ = weekly_pick(cot, pos["available_at"], dec)
    a = pz.set_index("decision_at")
    b = pc.set_index("decision_at")[["zc", "input_date"]].rename(
        columns={"input_date": "report_date"}
    )
    out = a.join(b, how="inner").reset_index()
    if out.empty:
        msg = "no Monday decision has both ZN and positioning inputs"
        raise ValueError(msg)
    return out


def ctacrd_signal(w: Window) -> pd.DataFrame:
    """CTACRD-1 P1: fade trend-and-positioning exhaustion, ZN 10 sessions (R12, R13)."""
    wk = ctacrd_weekly(w)
    side = ctacrd_side(
        wk["S"].to_numpy(), wk["zc"].to_numpy(), wk["vol10"].to_numpy(), wk["vol_med"].to_numpy()
    )
    hit = side != 0
    trig = pd.DataFrame({"ZN": side[hit]}, index=pd.DatetimeIndex(wk["decision_at"])[hit])
    cal = treasury_calendar("ZN", w)
    return drop_after(hold_target(trig, 10, cal.mark_times, cal.session_dates), w)


# ------------------------------------------------------------------ variants


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule."""

    card: str
    card_id: str
    role: str  # H1, S1 or P1 (proxy)
    label: str
    signal: Callable[[Window], pd.DataFrame]
    legs: Mapping[str, LegSpec]


def variants() -> list[Variant]:
    """The four rules run (R8; CTACRD-1 H1 is not run, R13)."""
    zn = {"ZN": treasury("ZN")}
    return [
        Variant(card="SBREG-1", card_id="SBREG-1/H1/fri10", role="H1",
                label="Fri: |z_ES| >= 1, rho_63 > |0.2|: ZN by sign(rho) x sign(z), 10 sessions",
                signal=sbreg_signal, legs=zn),
        Variant(card="EVRP-1", card_id="EVRP-1/H1/zb20", role="H1",
                label="Fri: EVRP 156w z >= |1|: ZB with z, 20 sessions",
                signal=evrp_signal(flattener=False), legs={"ZB": treasury("ZB")}),
        Variant(card="EVRP-1", card_id="EVRP-1/S1/flat", role="S1",
                label="Fri: EVRP 156w z >= |1|: ZB/ZT flattener with z, 20 sessions",
                signal=evrp_signal(flattener=True),
                legs={"ZB": treasury("ZB"), "ZT": treasury("ZT")}),
        Variant(card="CTACRD-1", card_id="CTACRD-1/P1/levfunds", role="P1",
                label="Mon: S = +/-3, TFF lev-funds z >= |1.5|, vol10 > median: fade ZN 10 "
                "(proxy for legacy non-commercials)",
                signal=ctacrd_signal, legs=zn),
    ]  # fmt: skip


# ------------------------------------------------------------------ statistics


def ex_best5(net: pd.Series) -> float:
    """Mean daily net without the five best days."""
    v = np.sort(net.dropna().to_numpy(dtype=float))[:-5]
    return float(v.mean()) if len(v) else math.nan


def corr(a: pd.Series, b: pd.Series, min_obs: int = 250) -> float:
    """Daily correlation on shared sessions (NaN under ``min_obs`` or a constant series)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def eom1_corr_all(res: CardResult) -> dict[str, float]:
    """Correlation with EOM-1 H1 (MTM proxy and booked stream) pooled over all three windows."""
    sims = [res.results[s].simulation for s in SAMPLES]
    net = pd.concat([s.daily["net_bp"] for s in sims])
    trades = [s.trades for s in sims if len(s.trades)]
    cal = pd.Index(net.index)
    booked = (
        pd.concat(trades).groupby("exit")["net_bp"].sum().reindex(cal, fill_value=0.0)
        if trades
        else pd.Series(0.0, index=cal)
    )
    mtm = pd.concat([eom1_mtm(s) for s in SAMPLES])
    book = pd.concat([eom1_booked(s) for s in SAMPLES])
    c_mtm = corr(net, mtm)
    c_book = corr(booked, book) if len(book) else math.nan
    finite = [c for c in (c_mtm, c_book) if math.isfinite(c)]
    return {"mtm": c_mtm, "booked": c_book, "max": max(finite) if finite else math.nan}


def recent_checks(res: CardResult) -> dict[str, tuple[float, bool]]:
    """Recent-window book checks (R7): mean > 0 and mean without the best five days > 0."""
    net = res.results["recent"].simulation.daily["net_bp"].astype(float)
    share, _ = ledger.year_share(net)
    return {
        "rec_mean_net_gt_0": (float(net.mean()), float(net.mean()) > 0),
        "rec_mean_ex_best5_gt_0": (ex_best5(net), ex_best5(net) > 0),
        "rec_year_share_info": (share, True),
    }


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


type RowSpec = tuple[str, float | bool, str, int]  # metric, value, unit, n_obs


def row(candidate: str, sample: str, spec: RowSpec, code: str, note: str) -> dict[str, Any] | None:
    """One ``trials.jsonl`` row; None when the value is not finite (the ledger has no nulls)."""
    metric, value, unit, n_obs = spec
    x = float(value)
    if not math.isfinite(x):
        return None
    return {
        "candidate_id": candidate,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": x,
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": "desk-v1",
        "code": code,
        "status": "ok",
        "note": note,
    }


def keep(rows: Sequence[dict[str, Any] | None]) -> list[dict[str, Any]]:
    """Drop undefined rows."""
    return [r for r in rows if r is not None]


def summarise(res: CardResult) -> dict[str, Any]:
    """Compact per-sample numbers for the report (the full verdict is kept beside it)."""
    out: dict[str, Any] = {}
    for s, r in res.results.items():
        v = r.verdict
        out[s] = {
            "trades": v.trades,
            "active_sessions": v.active_sessions,
            "sessions": v.sessions,
            "gross_per_trade_bp": v.gross_per_trade_bp,
            "net_per_trade_bp": v.net_per_trade_bp,
            "round_trip_bp": v.round_trip_bp,
            "gross_over_round_trip": v.gross_over_round_trip,
            "net_per_day_bp": v.net_per_day_bp,
            "nw_t_net": v.nw_t_net,
            "sharpe_annual": v.sharpe_annual,
            "usd_per_day": v.usd_per_day,
            "top5_trade_share": v.top5_trade_share,
            "mde_per_trade_bp": v.mde_per_trade_bp,
            "long": {"trades": v.long.trades, "net_per_trade_bp": v.long.net_per_trade_bp,
                     "net_sum_bp": v.long.net_sum_bp},
            "short": {"trades": v.short.trades, "net_per_trade_bp": v.short.net_per_trade_bp,
                      "net_sum_bp": v.short.net_sum_bp},
            "subperiods_mean_daily_net_bp": {p.name: p.mean_daily_net_bp for p in v.subperiods},
            "by_year": {p.name: {"net_bp": p.net_bp, "trades": p.trades,
                                 "net_per_trade_bp": p.net_per_trade_bp} for p in v.by_year},
            "corr_eom1_mtm": v.corr_eom1_mtm,
            "corr_eom1_booked": v.corr_eom1_booked,
            "gates": v.gates,
            "passed": v.passed,
        }  # fmt: skip
    return out


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    if isinstance(obj, float | np.floating):
        x = float(obj)
        return x if math.isfinite(x) else None
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def trigger_counts(v: Variant, sample: str) -> dict[str, int]:
    """Target rows inside the window and rows that open or restart a nonzero position."""
    w = window(sample)
    tgt = v.signal(w)
    days = pd.Index(pd.DatetimeIndex(tgt.index).tz_convert(NY).date)
    inside = tgt.loc[days >= w.start]
    return {
        "target_rows": len(inside),
        "nonzero_rows": int((inside.abs().sum(axis=1) > 0).sum()),
    }


def regime_diagnostics() -> dict[str, Any]:
    """Input-only diagnostics per window (no returns of the rules): decision counts and regimes."""
    out: dict[str, Any] = {}
    for s in SAMPLES:
        w = window(s)
        es, es_known = es_returns(w)
        zn, zn_known = zn_returns(w)
        feat = sbreg_features(es, zn)
        known = pd.concat([es_known.reindex(feat.index), zn_known.reindex(feat.index)], axis=1).max(
            axis=1
        )
        picked, _ = weekly_pick(feat, known, decision_days(treasury_calendar("ZN", w), FRIDAY))
        picked = picked.loc[[w.contains(d) for d in picked["session"]]]
        rho = picked["rho"]
        ev = evrp_weekly(w)
        ev = ev.loc[[w.contains(d) for d in ev["session"]]]
        ct = ctacrd_weekly(w)
        ct = ct.loc[[w.contains(d) for d in ct["session"]]]
        out[s] = {
            "sbreg_fridays": len(picked),
            "sbreg_share_rho_gt_0.2": float((rho > 0.2).mean()),
            "sbreg_share_rho_lt_-0.2": float((rho < -0.2).mean()),
            "sbreg_share_abs_z_ge_1": float((picked["z"].abs() >= 1).mean()),
            "sbreg_input_lag_days_max": int(
                max((a - b).days for a, b in zip(picked["session"], picked["input_date"],
                                                  strict=True))
            ),
            "evrp_fridays_with_z": int(ev["z"].notna().sum()),
            "evrp_share_z_ge_1": float((ev["z"] >= 1).mean()),
            "evrp_share_z_le_-1": float((ev["z"] <= -1).mean()),
            "ctacrd_mondays": len(ct),
            "ctacrd_share_S_pm3": float((ct["S"].abs() == 3).mean()),
            "ctacrd_share_abs_zc_ge_1.5": float((ct["zc"].abs() >= 1.5).mean()),
            "ctacrd_share_vol_hot": float((ct["vol10"] > ct["vol_med"]).mean()),
        }  # fmt: skip
    return out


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
    """Two aggregate figures: cumulative daily net, and net by calendar year (all windows)."""
    names = list(results)
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for i, name in enumerate(names):
        res = results[name]
        net = pd.concat([res.results[s].simulation.daily["net_bp"] for s in SAMPLES])
        x = pd.to_datetime(list(net.index))
        ax.plot(x, net.cumsum().to_numpy(dtype=float), color=SERIES[i], linewidth=1.5, label=name)
    for d in ("2019-01-01", "2023-01-01"):
        ax.axvline(pd.Timestamp(d), color=INK_2, linewidth=0.8, linestyle="--")
    ax.axhline(0.0, color=INK_2, linewidth=0.6)
    ax.set_title(
        "Batch 26: cumulative net, development / validation / recent", fontsize=10, color=INK
    )
    ax.set_ylabel("yield bp per USD 3k DV01 unit", fontsize=8, color=INK_2)
    ax.set_xlabel("session date (dashes: validation 2019, recent 2023)", fontsize=8, color=INK_2)
    ax.legend(fontsize=7, frameon=False, loc="upper left")
    _style(ax)
    fig.tight_layout()
    p1 = OUT_DIR / "fig1_cumulative_net.png"
    fig.savefig(p1, dpi=130)
    plt.close(fig)

    fig, axes = plt.subplots(len(names), 1, figsize=(8.5, 1.9 * len(names)), sharex=True)
    for i, (ax, name) in enumerate(zip(np.atleast_1d(axes), names, strict=True)):
        res = results[name]
        years = [p for s in SAMPLES for p in res.results[s].verdict.by_year]
        ax.bar([int(p.name) for p in years], [p.net_bp for p in years], color=SERIES[i], width=0.7)
        ax.axhline(0.0, color=INK_2, linewidth=0.6)
        for x in (2018.5, 2022.5):
            ax.axvline(x, color=INK_2, linewidth=0.8, linestyle="--")
        ax.set_title(f"{name}: net by calendar year", loc="left", fontsize=9, color=INK)
        ax.set_ylabel("bp per unit", fontsize=8, color=INK_2)
        _style(ax)
    np.atleast_1d(axes)[-1].set_xlabel("year (dashes: validation 2019, recent 2023)")
    np.atleast_1d(axes)[-1].set_xticks(range(2010, 2025))
    fig.suptitle("Batch 26: net P&L by year (yield bp per unit)", fontsize=10, color=INK)
    fig.tight_layout()
    p2 = OUT_DIR / "fig2_net_by_year.png"
    fig.savefig(p2, dpi=130)
    plt.close(fig)
    return [p1, p2]


# ------------------------------------------------------------------ main


def main() -> None:
    """Run every variant once on all three windows; write results, trials and figures."""
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    out: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-08_b26_scout.md",
        "run_id": RUN_ID,
        "units": "yield bp per USD 3k DV01 unit (Treasury legs), desk-v1",
        "not_run": {
            "CTACRD-1/H1/fade10": "legacy COT non-commercial positions not held (R13); "
            "proxy CTACRD-1/P1/levfunds run instead, non-deciding"
        },
        "variants": {},
    }
    rows: list[dict[str, Any]] = []
    results: dict[str, CardResult] = {}
    for v in variants():
        LOG.info("== %s", v.card_id)
        res = run_card(v.signal, v.legs, v.card_id, samples=SAMPLES, run_id=RUN_ID)
        results[v.card_id] = res
        note = f"L0 batch 26 {v.card} {v.role}: {v.label}"
        rows += res.trial_rows(note=note)
        rec = recent_checks(res)
        eom_all = eom1_corr_all(res)
        dev_val = bool(res.admission.book_candidate) if res.admission is not None else False
        deciding = [ok for k, (_, ok) in rec.items() if not k.endswith("_info")]
        book = dev_val and all(deciding)
        n_rec = res.results["recent"].verdict.sessions
        n_all = sum(res.results[s].verdict.sessions for s in SAMPLES)
        r7 = "R7: recent checks (b26 card); corr pooled dev+val+recent (info)"
        rows += keep(
            [row(v.card_id, "recent", (f"adm_{k}", val, "share" if "share" in k else "bp", n_rec),
                 res.code, r7) for k, (val, _) in rec.items()]
            + [row(v.card_id, "recent", (f"adm_{k}_pass", ok, "pass", n_rec), res.code, r7)
               for k, (_, ok) in rec.items() if not k.endswith("_info")]
            + [row(v.card_id, "recent", (f"corr_eom1_all_{k}", c, "corr", n_all), res.code, r7)
               for k, c in eom_all.items()]
            + [row(v.card_id, "recent", ("book_candidate_dev_val_recent", book, "pass", n_all),
                   res.code, "R7: harness dev+val admission AND recent checks"
                   + ("; proxy, cannot admit (R13)" if v.role == "P1" else ""))]
        )  # fmt: skip
        d, va, rc = (res.results[s].verdict for s in SAMPLES)
        LOG.info(
            "%s dev %d tr %.2f bp/tr t %.2f | val %d tr %.2f t %.2f | rec %d tr %.2f t %.2f | "
            "L0 %s book %s",
            v.card_id, d.trades, d.net_per_trade_bp, d.nw_t_net, va.trades, va.net_per_trade_bp,
            va.nw_t_net, rc.trades, rc.net_per_trade_bp, rc.nw_t_net, res.l0_passed, book,
        )  # fmt: skip
        out["variants"][v.card_id] = {
            "card": v.card,
            "role": v.role,
            "label": v.label,
            "legs": list(v.legs),
            "triggers": {s: trigger_counts(v, s) for s in SAMPLES},
            "summary": summarise(res),
            "recent_checks": {k: {"value": val, "passed": ok} for k, (val, ok) in rec.items()},
            "eom1_corr_all_windows": eom_all,
            "book_candidate_dev_val": dev_val,
            "book_candidate_dev_val_recent": book if v.role != "P1" else False,
            "harness": res.to_json(),
        }
    holm_out: dict[str, Any] = {}
    evrp = {k: r for k, r in results.items() if k.startswith("EVRP-1/")}
    for s in SAMPLES:
        pv = {k: two_sided_p(r.results[s].verdict.nw_t_net) for k, r in evrp.items()}
        adj = holm(pv)
        holm_out[s] = {k: {"p_two_sided": pv[k], "p_holm": adj[k]} for k in pv}
        rows += keep(
            [row(k, s, ("holm_p_net", adj[k], "p", r.results[s].verdict.sessions), r.code,
                 "Holm over EVRP-1 {H1, S1}") for k, r in evrp.items()]
        )  # fmt: skip
    out["holm_evrp"] = holm_out
    out["input_diagnostics"] = regime_diagnostics()
    (OUT_DIR / "results.json").write_text(json.dumps(_clean(out), indent=1) + "\n")
    (OUT_DIR / "trials.jsonl").write_text(dumps_rows(rows))
    for p in figures(results):
        LOG.info("figure %s", p.name)
    LOG.info("wrote results.json and %d trial rows", len(rows))


if __name__ == "__main__":
    main()
