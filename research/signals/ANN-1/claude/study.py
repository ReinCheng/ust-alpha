#!/usr/bin/env python3
"""ANN-1 study (Claude, round 1): the announcement-day premium in ZN, per the pre-registration.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/ANN-1/claude/study.py

Reads only ``ustalpha.studies.ann1`` (the ATT-1 extract; nothing from 2024-01-01 on) and
``configs/calendars/fomc_dates.csv``. Steps:

1. Marks (TSM-1 section 1, item 1): per root, session and contract, the close of the last 1-minute
   bar starting between 14:00 and 14:59 New York on the session's own date (normally the 14:59
   bar). The pre-release mark (S6) is the last bar starting 08:00-08:29 (normally the 08:29 bar).
2. Holds (TSM-1 item 2): the grid is the sessions whose front contract has a mark. The 15:00-to-
   15:00 return of grid session d is measured in d's front contract from the previous grid
   session's mark to d's mark, yield bp per unit long DV01, ``1e4 (P_d / P_prev - 1) / D``. When
   the front switches on d, d's front is the new contract, which already traded the day before; a
   hold whose entry contract has no mark is dropped and listed. No return spans two contracts.
3. Events: every release day of ``empsit``, ``cpi`` or ``ppi`` in the windows. Exclusions (rule 3):
   (a) inside FOMC-1 H1's hold (trading days T-2..T+1 around a scheduled statement) or an FOMC
   statement day of any kind; (b) one of the last three trading days of the month. Trading days:
   regular sessions (more than 300 ZN bars) whose last own-date bar starts at or after 13:00 New
   York (EOM-1 amendment 1).
4. H1: long ZN at USD 3k DV01 over each event's hold, two orders at the desk's cost (``desk-v1``);
   stress ``tick-v1``. Secondary family S1-S6 (development only, Holm) and the non-release
   benchmark (every other marked session not a release day of any series and not excluded).
5. Statistics per event, development and validation separately; concentration; deflated Sharpe;
   kill criteria; a causality self-check that corrupts every price from each entry's 15:00 mark on.
   Writes ``results.json``, ``events.csv`` and ``trials.jsonl`` next to this file. Never writes the
   desk-cost parameters, any result at another order size or any raw price.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import ann1

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZN", "ZF", "ZB")
DURATION: Final = {"ZN": 6.3, "ZF": 4.1, "ZB": 13.5}  # pre-registered fixed duration proxies
FACE: Final = 100_000  # contract face value, USD (ZN, ZF, ZB)
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST: Final = 14 * 60  # a session with no bar from 14:00 on has no 15:00 mark
MARK_LAST: Final = 14 * 60 + 59  # the bar starting 14:59 completes at 15:00
PRE_FIRST: Final = 8 * 60  # pre-release mark: last bar starting 08:00-08:29
PRE_LAST: Final = 8 * 60 + 29  # the bar starting 08:29 completes at 08:30, the release time
TRADING_MIN_BARS: Final = 300
TRADING_LAST_MINUTE: Final = 13 * 60
MAIN_SERIES: Final = ("empsit", "cpi", "ppi")
ALL_SERIES: Final = ("empsit", "cpi", "ppi", "eci", "ximpim")
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2023, 12, 31)),
}
EXTRACT_END: Final = dt.date(2024, 1, 1)  # every bar from here on is physically absent
FOMC_ANY: Final = ("statement", "unscheduled_statement")
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204
SECONDARY: Final = ("S1_nfp", "S2_cpi", "S3_zf", "S4_zb", "S5_noexcl", "S6_prerelease")
CANDIDATE: Final = {
    "H1": "ANN-1/H1/base",
    "S1_nfp": "ANN-1/S1/nfp",
    "S2_cpi": "ANN-1/S2/cpi",
    "S3_zf": "ANN-1/S3/zf",
    "S4_zb": "ANN-1/S4/zb",
    "S5_noexcl": "ANN-1/S5/noexcl",
    "S6_prerelease": "ANN-1/S6/prerelease",
    "B": "ANN-1/B/nonrelease",
}
NOTE: Final = {
    "H1": "long ZN 15:00 before to 15:00 on NFP/CPI/PPI release days, rule-3 exclusions",
    "S1_nfp": "H1 events with an Employment Situation release",
    "S2_cpi": "H1 events with a CPI release",
    "S3_zf": "H1 events, ZF instead of ZN (D = 4.1)",
    "S4_zb": "H1 events, ZB instead of ZN (D = 13.5)",
    "S5_noexcl": "every release day, rule 3 dropped",
    "S6_prerelease": "H1 events, exit at the 08:29 bar close of the release day",
    "B": "benchmark, not a test: same hold on non-release, non-excluded sessions",
}


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class PriceBars:
    """One root's price-relevant bars (mark and pre-release windows) and its front per session."""

    root: str
    frame: pd.DataFrame  # session, symbol, instrument_id, close, ts (naive UTC), minute, kind
    fronts: pd.Series  # session -> front symbol (from ``is_front``, no prices)


def prepare_bars(root: str) -> PriceBars:
    """Read ``root``'s bars; keep the own-date 14:00-14:59 and 08:00-08:29 bars (timestamps only).

    Every other bar is never read by any variant, so dropping it here changes no result.
    """
    raw = ann1.bars_1m(root)
    if (raw["ts"] >= pd.Timestamp(EXTRACT_END, tz="UTC")).any():
        msg = f"{root}: bars on or after {EXTRACT_END} exist; the holdout must be absent"
        raise AssertionError(msg)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    in_mark = same_day & (minute >= MARK_FIRST) & (minute <= MARK_LAST)
    in_pre = same_day & (minute >= PRE_FIRST) & (minute <= PRE_LAST)
    keep = in_mark | in_pre
    f = raw.loc[raw["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if f["session_date"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    fronts = f.set_index("session_date")["symbol"].sort_index()
    frame = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy()[keep],
            "symbol": raw["symbol"].to_numpy()[keep],
            "instrument_id": raw["instrument_id"].to_numpy()[keep].astype(np.int64),
            "close": raw["close"].to_numpy(dtype=float)[keep],
            "ts": raw["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()[keep],
            "minute": minute[keep],
            "kind": np.where(in_mark[keep], "mark", "pre"),
        }
    )
    if not frame["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    return PriceBars(root=root, frame=frame, fronts=fronts)


def marks_of(frame: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Per (session, symbol): close, minute and instrument id of the last bar of ``kind``."""
    sub = frame.loc[
        frame["kind"] == kind, ["session", "symbol", "instrument_id", "close", "minute"]
    ]
    return sub.groupby(["session", "symbol"], sort=True).last()


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment (points) per (instrument id, symbol) with its definition dates.

    Databento reuses instrument ids and CME reuses symbols a decade apart, so a tick is looked up
    by id, symbol and date (``tick_of``), never by id alone.
    """
    table = pq.read_table(
        ann1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[("instrument_id", "in", sorted(ids))],
    ).to_pandas()
    book: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in table.itertuples(index=False):
        key = (int(row.instrument_id), str(row.raw_symbol))
        span = (pd.Timestamp(row.first_seen).date(), pd.Timestamp(row.last_seen).date())
        book.setdefault(key, []).append((*span, float(row.min_price_increment)))
    return book


def tick_of(book: TickBook, iid: int, symbol: str, day: dt.date) -> float:
    """Tick of contract ``symbol`` (id ``iid``) on ``day``: the definition nearest that date."""
    rows = book.get((iid, symbol))
    if not rows:
        msg = f"no instrument definition for {symbol} ({iid})"
        raise KeyError(msg)

    def gap(r: tuple[dt.date, dt.date, float]) -> int:
        return max((r[0] - day).days, (day - r[1]).days, 0)

    best = min(rows, key=gap)
    if gap(best) > 400:
        msg = f"{symbol} ({iid}): no definition within 400 days of {day}"
        raise KeyError(msg)
    return float(best[2])


# ------------------------------------------------------------------------------------- calendars
@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Published calendars only: sessions, trading days, FOMC and BLS dates, rule-3 sets."""

    sessions: list[dt.date]  # every CME session in the extract
    trading_days: list[dt.date]  # regular sessions trading to at least 13:00 New York
    release: dict[dt.date, frozenset[str]]  # BLS 08:30 release day -> series released
    excl_fomc: frozenset[dt.date]  # rule 3(a)
    excl_eom: frozenset[dt.date]  # rule 3(b)
    fomc_t2_only: frozenset[dt.date]  # in 3(a) only as T-2 (hold starts at T-2's 15:00 mark)
    scheduled_statements: list[dt.date]
    statements_any: list[dt.date]


def load_calendars() -> Calendars:
    """Build the calendars and the rule-3 exclusion sets from published dates only."""
    s = ann1.sessions()
    sessions = sorted(s["session_date"].tolist())
    last = s["last_bar_ny"]
    own = last.dt.date.to_numpy() == s["session_date"].to_numpy()
    last_min = (last.dt.hour * 60 + last.dt.minute).to_numpy()
    ok = (s["n_bars"].to_numpy() > TRADING_MIN_BARS) & own & (last_min >= TRADING_LAST_MINUTE)
    trading = sorted(s.loc[ok, "session_date"].tolist())

    ev = ann1.events()
    release: dict[dt.date, set[str]] = {}
    for d, name in zip(ev["date"], ev["event"], strict=True):
        release.setdefault(d, set()).add(str(name))

    f = pd.read_csv(REPO / "configs" / "calendars" / "fomc_dates.csv")
    f["date"] = pd.to_datetime(f["date"]).dt.date
    sched = sorted(f.loc[f["kind"] == "statement", "date"].tolist())
    any_ = sorted(f.loc[f["kind"].isin(FOMC_ANY), "date"].tolist())

    lo, hi = trading[0], trading[-1]
    pos = {d: i for i, d in enumerate(trading)}
    fomc: set[dt.date] = set(any_)
    core: set[dt.date] = set(any_)
    for t in sched:
        if not lo <= t <= hi:
            continue
        if t not in pos:
            msg = f"scheduled FOMC statement {t} is not a trading day"
            raise AssertionError(msg)
        i = pos[t]
        if i < 2 or i + 1 >= len(trading):
            msg = f"FOMC-1 hold around {t} runs outside the extract"
            raise AssertionError(msg)
        a, b = trading[i - 2], trading[i + 1]
        fomc.update(d for d in sessions if a <= d <= b)
        core.update(d for d in sessions if trading[i - 1] <= d <= b)
    month = pd.Series([(d.year, d.month) for d in trading])
    eom = {trading[i] for i in month.groupby(month).tail(3).index}
    return Calendars(
        sessions=sessions,
        trading_days=trading,
        release={d: frozenset(v) for d, v in release.items()},
        excl_fomc=frozenset(fomc),
        excl_eom=frozenset(eom),
        fomc_t2_only=frozenset(fomc - core),
        scheduled_statements=sched,
        statements_any=any_,
    )


def window_of(d: dt.date) -> str | None:
    """Window of a release (or session) date, None outside both."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def release_days(cal: Calendars) -> pd.DataFrame:
    """NFP, CPI or PPI release days in the windows, with series flags and rule-3 flags."""
    days = sorted(
        d for d, v in cal.release.items() if v & set(MAIN_SERIES) and window_of(d) is not None
    )
    return pd.DataFrame(
        {
            "date": days,
            "window": [window_of(d) for d in days],
            "series": ["+".join(s for s in MAIN_SERIES if s in cal.release[d]) for d in days],
            "nfp": ["empsit" in cal.release[d] for d in days],
            "cpi": ["cpi" in cal.release[d] for d in days],
            "ppi": ["ppi" in cal.release[d] for d in days],
            "excl_fomc": [d in cal.excl_fomc for d in days],
            "excl_eom": [d in cal.excl_eom for d in days],
        }
    ).assign(excluded=lambda x: x["excl_fomc"] | x["excl_eom"])


def benchmark_days(cal: Calendars) -> list[dt.date]:
    """Sessions in the windows that are no release day of any series and not excluded by rule 3."""
    return [
        d
        for d in cal.sessions
        if window_of(d) is not None
        and not (cal.release.get(d, frozenset()) & set(ALL_SERIES))
        and d not in cal.excl_fomc
        and d not in cal.excl_eom
    ]


# ------------------------------------------------------------------------------------------ holds
def hold_table(
    root: str, frame: pd.DataFrame, fronts: pd.Series, sessions: Sequence[dt.date]
) -> pd.DataFrame:
    """Per calendar session d: the hold into d's 15:00 mark (and 08:29 mark) in d's front.

    Columns: front, on_grid, entry_session (previous grid session), span (calendar sessions
    covered), status ("ok" or the drop reason), entry_iid, entry/exit/pre closes (internal, never
    written), ret_bp and pre_ret_bp (yield bp per unit long DV01).
    """
    mk, pre = marks_of(frame, "mark"), marks_of(frame, "pre")
    close: dict[tuple[dt.date, str], float] = {
        (k[0], k[1]): float(v) for k, v in zip(mk.index, mk["close"], strict=True)
    }
    iid: dict[tuple[dt.date, str], int] = {
        (k[0], k[1]): int(v) for k, v in zip(mk.index, mk["instrument_id"], strict=True)
    }
    minute: dict[tuple[dt.date, str], int] = {
        (k[0], k[1]): int(v) for k, v in zip(mk.index, mk["minute"], strict=True)
    }
    pclose: dict[tuple[dt.date, str], float] = {
        (k[0], k[1]): float(v) for k, v in zip(pre.index, pre["close"], strict=True)
    }
    pminute: dict[tuple[dt.date, str], int] = {
        (k[0], k[1]): int(v) for k, v in zip(pre.index, pre["minute"], strict=True)
    }
    front = fronts.to_dict()
    dur = DURATION[root]
    rows = []
    prev_grid: dt.date | None = None
    for k, d in enumerate(sessions):
        f = front.get(d)
        on_grid = f is not None and (d, f) in close
        row: dict[str, object] = {
            "session": d,
            "front": f,
            "on_grid": on_grid,
            "entry_session": prev_grid,
            "span": np.nan,
            "status": "ok",
            "entry_iid": np.nan,
            "entry_close": np.nan,
            "exit_close": np.nan,
            "pre_close": np.nan,
            "exit_minute": np.nan,
            "pre_minute": np.nan,
            "ret_bp": np.nan,
            "pre_ret_bp": np.nan,
        }
        if f is None:
            row["status"] = f"no {root} front-contract bars in the session"
        elif not on_grid:
            row["status"] = f"no {root} 15:00 mark on the release day (no bar 14:00-14:59)"
        elif prev_grid is None:
            row["status"] = "no earlier marked session in the extract"
        elif (prev_grid, f) not in close:
            row["status"] = f"no {root} entry mark in the release day's front {f}"
        else:
            p0, p1 = close[prev_grid, f], close[d, f]
            if iid[prev_grid, f] != iid[d, f]:
                msg = f"{root} {d}: entry and exit marks of {f} carry different instrument ids"
                raise AssertionError(msg)
            row.update(
                span=k - sessions.index(prev_grid),
                entry_iid=iid[prev_grid, f],
                entry_close=p0,
                exit_close=p1,
                exit_minute=minute[d, f],
                ret_bp=1e4 * (p1 / p0 - 1) / dur,
            )
            if (d, f) in pclose:
                pc = pclose[d, f]
                row.update(
                    pre_close=pc, pre_minute=pminute[d, f], pre_ret_bp=1e4 * (pc / p0 - 1) / dur
                )
        rows.append(row)
        if on_grid:
            prev_grid = d
    return pd.DataFrame(rows).set_index("session", drop=False)


def stress_bp(
    root: str, ticks: TickBook, *, iid: int, symbol: str, day: dt.date, p: float
) -> float:
    """One tick + USD 2.50 per contract per round trip, bp of yield per unit DV01, at price p."""
    tick = tick_of(ticks, iid, symbol, day)
    return 1e4 * (tick / p + STRESS_FEE_USD / (p / 100 * FACE)) / DURATION[root]


# ------------------------------------------------------------------------------------- variants
@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """One evaluated rule: its days, root, exit clock and whether rule 3 applies."""

    name: str
    root: str
    exit: str  # close | pre
    select: Callable[[pd.DataFrame], pd.Series]  # release-day rows -> bool (series filter)
    exclusions: bool


SPECS: Final = {
    "H1": Spec(name="H1", root="ZN", exit="close", select=lambda r: r["date"].notna(),
               exclusions=True),
    "S1_nfp": Spec(name="S1_nfp", root="ZN", exit="close", select=lambda r: r["nfp"],
                   exclusions=True),
    "S2_cpi": Spec(name="S2_cpi", root="ZN", exit="close", select=lambda r: r["cpi"],
                   exclusions=True),
    "S3_zf": Spec(name="S3_zf", root="ZF", exit="close", select=lambda r: r["date"].notna(),
                  exclusions=True),
    "S4_zb": Spec(name="S4_zb", root="ZB", exit="close", select=lambda r: r["date"].notna(),
                  exclusions=True),
    "S5_noexcl": Spec(name="S5_noexcl", root="ZN", exit="close",
                      select=lambda r: r["date"].notna(), exclusions=False),
    "S6_prerelease": Spec(name="S6_prerelease", root="ZN", exit="pre",
                          select=lambda r: r["date"].notna(), exclusions=True),
}  # fmt: skip


def event_rows(spec: Spec, rel: pd.DataFrame, holds: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Every selected release day with its status: traded, excluded by rule 3, or a data drop.

    Uses only the published calendars and which bars exist (never a price): the event list,
    exclusions and positions (+1 when traded, 0 otherwise).
    """
    r = rel.loc[spec.select(rel).to_numpy(dtype=bool)].reset_index(drop=True)
    h = holds[spec.root]
    status: list[str] = []
    entry: list[dt.date | None] = []
    front: list[str | None] = []
    span: list[float] = []
    for d, excl in zip(r["date"], r["excluded"], strict=True):
        if spec.exclusions and excl:
            status.append("excluded by rule 3")
            entry.append(None)
            front.append(None)
            span.append(np.nan)
            continue
        if d not in h.index:
            status.append("release day is not a CME session in the extract")
            entry.append(None)
            front.append(None)
            span.append(np.nan)
            continue
        row = h.loc[d]
        st = str(row["status"])
        if st == "ok" and spec.exit == "pre" and not np.isfinite(float(row["pre_close"])):
            st = f"no {spec.root} bar 08:00-08:29 on the release day"
        status.append("traded" if st == "ok" else st)
        e = row["entry_session"]
        entry.append(e if isinstance(e, dt.date) else None)
        front.append(str(row["front"]) if isinstance(row["front"], str) else None)
        span.append(row["span"])
    out = r.assign(
        status=status,
        entry_session=pd.Series(entry, index=r.index, dtype=object),
        contract=pd.Series(front, index=r.index, dtype=object),
        span=span,
    )
    out["position"] = (out["status"] == "traded").astype(int)
    return out


def bench_rows(days: Sequence[dt.date], holds: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """The non-release benchmark sessions (ZN) with status and position (no prices)."""
    h = holds["ZN"].reindex(pd.Index(list(days), dtype=object))
    st = h["status"].fillna("not a session").astype(str)
    return pd.DataFrame(
        {
            "date": list(days),
            "window": [window_of(d) for d in days],
            "status": np.where(st == "ok", "traded", st),
            "entry_session": h["entry_session"].to_numpy(),
            "contract": h["front"].to_numpy(),
            "span": h["span"].to_numpy(dtype=float),
        }
    ).assign(position=lambda x: (x["status"] == "traded").astype(int))


def add_returns(
    ev: pd.DataFrame,
    hold: pd.DataFrame,
    *,
    root: str,
    exit_kind: str,
    cost_bp: float,
    ticks: TickBook,
) -> pd.DataFrame:
    """Gross, desk net (two orders at USD 3k DV01) and stress net of the traded rows."""
    t = ev.loc[ev["position"] == 1].copy()
    h = hold.loc[t["date"]]
    col = "ret_bp" if exit_kind == "close" else "pre_ret_bp"
    gross = h[col].to_numpy(dtype=float)
    if not np.isfinite(gross).all():
        msg = f"{root}: a traded row has no return"
        raise AssertionError(msg)
    stress = np.array(
        [
            stress_bp(root, ticks, iid=int(i), symbol=str(s), day=e, p=float(p))
            for i, s, e, p in zip(
                h["entry_iid"], h["front"], h["entry_session"], h["entry_close"], strict=True
            )
        ]
    )
    return t.assign(
        gross=gross,
        net=gross - 2 * cost_bp,
        net_stress=gross - stress,
        year=[d.year for d in t["date"]],
    ).reset_index(drop=True)


# ------------------------------------------------------------------------------------ statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * float((n / 100) ** (2 / 9))), 2)


def nw_t(x: np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean, observations in date order; NaN under 10."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = nw_lag(n)
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, lag + 1):
        s += 2 * (1 - j / (lag + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def concentration(x: np.ndarray, years: np.ndarray, dates: Sequence[dt.date]) -> dict[str, object]:
    """Best and worst event, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = {str(y): nw_t(x[years != y]) for y in np.unique(years)}
    return {
        "best_bp": float(x[i_best]),
        "best_date": str(dates[i_best]),
        "worst_bp": float(x[i_worst]),
        "worst_date": str(dates[i_worst]),
        "mean_without_best_bp": float(np.delete(x, i_best).mean()),
        "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
        "loyo_nw_t_min": float(np.nanmin(list(loyo.values()))),
        "loyo_nw_t_max": float(np.nanmax(list(loyo.values()))),
        "loyo_nw_t": loyo,
    }


def basic(x: np.ndarray) -> dict[str, float | int]:
    """Count, mean and NW t."""
    return {"n": len(x), "mean_net_bp": float(x.mean()) if len(x) else math.nan, "nw_t": nw_t(x)}


def summarize(t: pd.DataFrame, days_in_window: int, years_in_window: float) -> dict[str, object]:
    """Headline statistics of one window's traded events (net at desk-v1, USD 3k DV01/order)."""
    t = t.sort_values("date")
    net, gross, ns = (t[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    m = float(net.mean())
    daily = np.zeros(days_in_window)
    daily[: len(net)] = net  # zero on every other trading day; order is irrelevant for the SR
    sd_daily = float(daily.std(ddof=1))
    by_year = {
        str(y): {
            "events": len(g),
            "mean_gross_bp": float(g["gross"].mean()),
            "mean_net_bp": float(g["net"].mean()),
            "nw_t_net": nw_t(g["net"].to_numpy()),
            "hit_rate_net": float((g["net"] > 0).mean()),
            "usd_3k": float(g["net"].sum()) * USD_PER_BP,
        }
        for y, g in t.groupby("year")
    }
    by_series = {}
    for label, col in (("NFP", "nfp"), ("CPI", "cpi"), ("PPI", "ppi")):
        if col in t:
            g = t.loc[t[col]]
            by_series[label] = {
                "events": len(g),
                "mean_gross_bp": float(g["gross"].mean()) if len(g) else math.nan,
                "mean_net_bp": float(g["net"].mean()) if len(g) else math.nan,
                "nw_t_net": nw_t(g["net"].to_numpy()),
                "hit_rate_net": float((g["net"] > 0).mean()) if len(g) else math.nan,
            }
    ev_per_year = len(t) / years_in_window
    return {
        "events": len(t),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "median_net_bp": float(np.median(net)),
        "sd_net_bp": float(net.std(ddof=1)),
        "hit_rate_net": float((net > 0).mean()),
        "sharpe_annual_daily_net": float(daily.mean() / sd_daily * math.sqrt(252)),
        "trading_days_in_window": days_in_window,
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "usd_per_event_3k": m * USD_PER_BP,
        "events_per_year": ev_per_year,
        "usd_per_year_3k": m * USD_PER_BP * ev_per_year,
        **concentration(net, t["year"].to_numpy(), t["date"].tolist()),
        "by_year": by_year,
        "by_series": by_series,
    }


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def deflated_sharpe(x: np.ndarray, trial_srs: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) on per-event Sharpe across this study's candidates."""
    n, trials = len(x), len(trial_srs)
    sr = float(x.mean() / x.std(ddof=1))
    var = float(np.var(trial_srs, ddof=1))
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {
        "sr_event": sr,
        "sr0_event": float(sr0),
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def num(d: Mapping[str, object], key: str) -> float:
    """A numeric field of a statistics dict, as float."""
    v = d[key]
    if not isinstance(v, int | float):
        msg = f"{key} is not numeric"
        raise TypeError(msg)
    return float(v)


# ----------------------------------------------------------------------------------- pipeline
@dataclass(frozen=True, slots=True, kw_only=True)
class Positions:
    """Everything the rule decides before any return: events, statuses and positions."""

    holds: dict[str, pd.DataFrame]
    events: dict[str, pd.DataFrame]  # variant -> rows (no returns)
    bench: pd.DataFrame


def run_positions(frames: Mapping[str, PriceBars], cal: Calendars) -> Positions:
    """Holds per root, then every variant's event list, exclusions and positions."""
    holds = {r: hold_table(r, frames[r].frame, frames[r].fronts, cal.sessions) for r in ROOTS}
    rel = release_days(cal)
    events = {n: event_rows(s, rel, holds) for n, s in SPECS.items()}
    return Positions(holds=holds, events=events, bench=bench_rows(benchmark_days(cal), holds))


POSITION_COLS: Final = ("date", "window", "series", "excl_fomc", "excl_eom", "status",
                        "entry_session", "contract", "span", "position")  # fmt: skip


def mark_utc(day: dt.date, minute: int) -> np.datetime64:
    """``minute`` (minutes after midnight New York) on ``day`` as a naive UTC datetime64."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC").tz_localize(None).to_datetime64()


def corrupt_from(
    frames: Mapping[str, PriceBars], cut: np.datetime64, rng: np.random.Generator
) -> dict[str, PriceBars]:
    """Copies whose close is random for every bar starting at or after ``cut``."""
    out = {}
    for r, pb in frames.items():
        after = pb.frame["ts"].to_numpy() >= cut
        close = pb.frame["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        out[r] = PriceBars(root=r, frame=pb.frame.assign(close=close), fronts=pb.fronts)
    return out


def same_positions(a: Positions, b: Positions) -> bool:
    """Event lists, exclusions, statuses and positions of every variant and the benchmark."""
    for n in a.events:
        cols = [c for c in POSITION_COLS if c in a.events[n]]
        if not a.events[n][cols].equals(b.events[n][cols]):
            return False
    bc = ["date", "status", "entry_session", "contract", "position"]
    return a.bench[bc].equals(b.bench[bc])


def causality_check(
    frames: Mapping[str, PriceBars], cal: Calendars, base: Positions
) -> dict[str, object]:
    """Corrupt every price from each entry's 15:00 mark on; the decisions must not change.

    Cutoffs: every entry session of a traded event of H1 or S1-S6. Prices of all bars of ZN, ZF
    and ZB starting at or after 15:00 New York on the cutoff get random values and the event list,
    exclusions, statuses and positions of every variant and the benchmark are rebuilt from the
    bars. They must be identical. Positive control: corrupting from the 14:59 bar (the entry mark
    itself) must change the entry price of the hold that starts there, so the check can fail.
    """
    rng = np.random.default_rng(SEED)
    cuts = sorted(
        {
            d
            for e in base.events.values()
            for d in e.loc[e["position"] == 1, "entry_session"].tolist()
        }
    )
    for cut in cuts:
        new = run_positions(corrupt_from(frames, mark_utc(cut, 15 * 60), rng), cal)
        if not same_positions(base, new):
            msg = f"causality violated: positions changed when prices from {cut} 15:00 changed"
            raise AssertionError(msg)
    h1 = base.events["H1"]
    traded = h1.loc[h1["position"] == 1]
    controls = traded.iloc[::25]
    for d, e in zip(controls["date"], controls["entry_session"], strict=True):
        new = run_positions(corrupt_from(frames, mark_utc(e, MARK_LAST), rng), cal)
        if new.holds["ZN"].loc[d, "entry_close"] == base.holds["ZN"].loc[d, "entry_close"]:
            msg = f"positive control failed at {d}: corrupting the entry bar left the entry price"
            raise AssertionError(msg)
    return {
        "cutoffs": len(cuts),
        "passed": True,
        "corrupted": "close of every ZN, ZF and ZB bar starting at or after 15:00 NY on the cutoff",
        "compared": "event list, rule-3 flags, status, entry session, contract, span and position "
        "of H1, S1-S6 and the benchmark",
        "positive_control_events": len(controls),
        "positive_control": "corrupting from the 14:59 entry bar changes the entry price: passed",
    }


# ----------------------------------------------------------------------------------- reporting
def window_days(cal: Calendars, w: str) -> tuple[int, float]:
    """Trading days in window ``w`` (inside the extract) and its length in years."""
    a, b = WINDOWS[w]
    b = min(b, cal.sessions[-1])
    n = sum(1 for d in cal.trading_days if a <= d <= b)
    return n, ((b - a).days + 1) / 365.25


def accounting(ev: pd.DataFrame) -> dict[str, object]:
    """Release days = traded + excluded by rule + listed data drops, per window (asserted)."""
    out: dict[str, object] = {}
    for w in WINDOWS:
        e = ev.loc[ev["window"] == w]
        traded = int((e["status"] == "traded").sum())
        excl = e.loc[e["status"] == "excluded by rule 3"]
        drops = e.loc[~e["status"].isin(["traded", "excluded by rule 3"])]
        if len(e) != traded + len(excl) + len(drops):
            msg = f"{w}: an event dropped silently"
            raise AssertionError(msg)
        out[w] = {
            "release_days": len(e),
            "traded": traded,
            "excluded_by_rule": len(excl),
            "excluded_fomc_3a": int(excl["excl_fomc"].sum()),
            "excluded_eom_3b": int(excl["excl_eom"].sum()),
            "excluded_both": int((excl["excl_fomc"] & excl["excl_eom"]).sum()),
            "data_drops": len(drops),
            "data_drop_list": [
                {"date": str(d), "series": s, "reason": r}
                for d, s, r in zip(drops["date"], drops["series"], drops["status"], strict=True)
            ],
            "identity": f"{len(e)} = {traded} traded + {len(excl)} excluded + {len(drops)} drops",
        }
    return out


def trial_rows(scored: Mapping[str, pd.DataFrame], code: str) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
    for name, t in scored.items():
        wins = ("development", "validation") if name in {"H1", "B"} else ("development",)
        metric = "net_bp_per_session" if name == "B" else "net_bp_per_event"
        for w in wins:
            x = t.loc[t["window"] == w].sort_values("date")["net"].to_numpy()
            for met, value, unit in ((metric, float(x.mean()), "bp"), ("nw_t", nw_t(x), "t")):
                rows.append(
                    {
                        "candidate_id": CANDIDATE[name],
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": met,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": NOTE[name],
                    }
                )
    return rows


def events_table(pos: Positions, scored: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Release-day table: dates, flags, status, position and derived returns only (no prices)."""
    h1 = pos.events["H1"]
    out = pd.DataFrame(
        {
            "release_date": h1["date"].astype("str"),
            "window": h1["window"],
            "series": h1["series"],
            "excl_fomc_3a": h1["excl_fomc"],
            "excl_eom_3b": h1["excl_eom"],
            "h1_status": h1["status"],
            "h1_position": h1["position"],
            "entry_session": h1["entry_session"].astype("str").replace("None", ""),
            "contract": h1["contract"].fillna(""),
            "sessions_spanned": h1["span"],
        }
    )
    for name in ("H1", "S3_zf", "S4_zb", "S5_noexcl", "S6_prerelease"):
        t = scored[name].set_index(scored[name]["date"].astype("str"))
        if name == "H1":
            out["h1_gross_bp"] = t["gross"].reindex(out["release_date"]).round(3).to_numpy()
        out[f"{name.lower()}_net_bp"] = t["net"].reindex(out["release_date"]).round(3).to_numpy()
    out["h1_net_stress_bp"] = (
        scored["H1"]
        .set_index(scored["H1"]["date"].astype("str"))["net_stress"]
        .reindex(out["release_date"])
        .round(3)
        .to_numpy()
    )
    return out


def data_checks(
    pos: Positions, cal: Calendars, scored: Mapping[str, pd.DataFrame]
) -> dict[str, object]:
    """Spans, mark timing, roll sessions, bench drops and the trading-day calendar."""
    h1 = scored["H1"]
    zn = pos.holds["ZN"]
    sw = zn["front"].ne(zn["front"].shift(1)).to_numpy().copy()
    sw[0] = False
    absr = zn["ret_bp"].abs().to_numpy()
    b = pos.bench
    nontrading = [d for d in cal.sessions if d not in set(cal.trading_days)]
    return {
        "calendar_sessions": len(cal.sessions),
        "trading_days": len(cal.trading_days),
        "sessions_not_trading_days": [str(d) for d in nontrading],
        "h1_holds_spanning_an_unmarked_session": [
            {"date": str(d), "entry_session": str(e), "sessions_spanned": int(s)}
            for d, e, s in zip(h1["date"], h1["entry_session"], h1["span"], strict=True)
            if s > 1
        ],
        "h1_exit_marks_not_14_59": [
            str(d) for d in h1["date"] if zn.loc[d, "exit_minute"] != MARK_LAST
        ],
        "s6_pre_marks_not_08_29": [
            str(d) for d in scored["S6_prerelease"]["date"] if zn.loc[d, "pre_minute"] != PRE_LAST
        ],
        "h1_events_held_across_front_switch_day": int(
            sum(1 for d in h1["date"] if bool(sw[zn.index.get_loc(d)]))
        ),
        "zn_median_abs_return_bp_switch_sessions": float(np.nanmedian(absr[sw])),
        "zn_median_abs_return_bp_other_sessions": float(np.nanmedian(absr[~sw])),
        "zn_max_abs_h1_gross_bp": float(h1["gross"].abs().max()),
        "benchmark_sessions_listed": len(b),
        "benchmark_dropped_by_reason": b.loc[b["position"] == 0, "status"].value_counts().to_dict(),
        "benchmark_spanning_an_unmarked_session": int((b["span"] > 1).sum()),
    }


def main() -> None:
    """Run the study and write results.json, events.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cal = load_calendars()
    frames = {r: prepare_bars(r) for r in ROOTS}
    ids = {int(i) for pb in frames.values() for i in pb.frame["instrument_id"].unique()}
    ticks = load_ticks(ids)
    table = desk_cost.load(ann1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    pos = run_positions(frames, cal)

    scored: dict[str, pd.DataFrame] = {}
    for name, spec in SPECS.items():
        scored[name] = add_returns(
            pos.events[name],
            pos.holds[spec.root],
            root=spec.root,
            exit_kind=spec.exit,
            cost_bp=cost[spec.root],
            ticks=ticks,
        )
    scored["B"] = add_returns(
        pos.bench, pos.holds["ZN"], root="ZN", exit_kind="close", cost_bp=cost["ZN"], ticks=ticks
    )

    acct = {n: accounting(pos.events[n]) for n in SPECS}
    win = tuple(WINDOWS)
    wd = {w: window_days(cal, w) for w in win}
    h1 = scored["H1"]
    h1_rep = {w: summarize(h1.loc[h1["window"] == w], *wd[w]) for w in win}
    for w in win:
        h1_rep[w]["accounting"] = acct["H1"][w]

    bench, diff = {}, {}
    for w in win:
        bn = scored["B"].loc[scored["B"]["window"] == w].sort_values("date")
        x = bn["net"].to_numpy()
        rel = h1.loc[h1["window"] == w, "net"].to_numpy()
        welch = stats.ttest_ind(rel, x, equal_var=False)
        bench[w] = {
            "sessions": len(x),
            "mean_gross_bp": float(bn["gross"].mean()),
            "mean_net_bp": float(x.mean()),
            "nw_t_net": nw_t(x),
            "sd_net_bp": float(x.std(ddof=1)),
            "hit_rate_net": float((x > 0).mean()),
            "by_year_mean_net_bp": {str(y): float(g["net"].mean()) for y, g in bn.groupby("year")},
        }
        diff[w] = {
            "release_minus_nonrelease_bp": float(rel.mean() - x.mean()),
            "welch_t": float(welch.statistic),
            "welch_p_two_sided": float(welch.pvalue),
            "sd_release_bp": float(rel.std(ddof=1)),
            "sd_nonrelease_bp": float(x.std(ddof=1)),
        }

    sec: dict[str, dict[str, object]] = {}
    for name in SECONDARY:
        t = scored[name].loc[scored[name]["window"] == "development"]
        s = summarize(t, *wd["development"])
        s["accounting"] = acct[name]["development"]
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        sec[name] = s
    for s, a in zip(sec.values(), holm([num(s, "p_one_sided") for s in sec.values()]), strict=True):
        s["holm_p"] = a
        s["pass_holm_5pct"] = bool(a < 0.05 and num(s, "mean_net_bp") > 0)

    dev = h1.loc[h1["window"] == "development"].sort_values("date")["net"].to_numpy()
    trial_srs = [float(dev.mean() / dev.std(ddof=1))]
    for name in SECONDARY:
        x = scored[name].loc[scored[name]["window"] == "development", "net"].to_numpy()
        trial_srs.append(float(x.mean() / x.std(ddof=1)))
    dsr = deflated_sharpe(dev, trial_srs)

    dv, va = h1_rep["development"], h1_rep["validation"]
    k1 = not (num(dv, "mean_net_bp") <= 0 or num(dv, "nw_t_net") < 1.5)
    k2 = num(va, "mean_net_bp") > 0
    kill = {
        "1_development": {
            "rule": "mean net per event <= 0 or NW t < 1.5 -> reject",
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t_net"],
            "verdict": "pass" if k1 else "reject",
        },
        "2_validation": {
            "rule": "mean net per event <= 0 -> reject",
            "mean_net_bp": va["mean_net_bp"],
            "verdict": "pass" if k2 else "reject",
        },
        "3_l1_to_l2": "only if 1 and 2 pass: Grok and Antigravity blind studies, then a holdout",
        "3_verdict": "triggered" if (k1 and k2) else "not triggered",
        "overall": "pass development and validation (L1 -> L2)" if (k1 and k2) else "reject",
    }

    causal = causality_check(frames, cal, pos)
    results = {
        "study": "ANN-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per event: yield bp per unit DV01 (x 3,000 = USD at USD 3k DV01); net = gross - "
        "two desk-v1 orders at USD 3k DV01",
        "h1": h1_rep,
        "benchmark_nonrelease": bench,
        "release_minus_nonrelease": diff,
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": 1 + len(SECONDARY),
        "benchmark_note": "reported, not a test; not counted in Holm or the deflated Sharpe",
        "causality_check": causal,
        "data_checks": data_checks(pos, cal, scored),
        "exclusion_sets": {
            "fomc_3a_sessions": len(cal.excl_fomc),
            "eom_3b_sessions": len(cal.excl_eom),
            "h1_release_days_excluded_only_as_fomc_t_minus_2": {
                w: [
                    str(d)
                    for d, ww in zip(
                        pos.events["H1"]["date"], pos.events["H1"]["window"], strict=True
                    )
                    if ww == w and d in cal.fomc_t2_only and d not in cal.excl_eom
                ]
                for w in win
            },
            "scheduled_statements_in_extract": sum(
                1 for d in cal.scheduled_statements if cal.sessions[0] <= d <= cal.sessions[-1]
            ),
        },
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    events_table(pos, scored).to_csv(HERE / "events.csv", index=False)
    rows = trial_rows(scored, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    brief = {
        "h1": {
            w: {
                k: h1_rep[w][k]
                for k in ("events", "mean_gross_bp", "mean_net_bp", "nw_t_net", "hit_rate_net")
            }
            for w in win
        },
        "accounting": {w: h1_rep[w]["accounting"] for w in win},
        "bench": {w: (bench[w]["sessions"], bench[w]["mean_net_bp"]) for w in win},
        "diff": diff,
        "kill": kill["overall"],
        "secondary": {
            k: (
                v["events"],
                round(num(v, "mean_net_bp"), 3),
                round(num(v, "nw_t_net"), 2),
                round(num(v, "holm_p"), 3),
            )
            for k, v in sec.items()
        },
        "dsr": dsr,
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
