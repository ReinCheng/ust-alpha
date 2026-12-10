"""L0 batch 51 screen Q: MPS-1, fade the predictable FOMC surprise in the statement window.

Binding text: ``research/signals/L0/batch_2026-12-10_b51_ruleflows.md`` (card MPS-1 and its common
rules), ``research/ideas/round51_2026-12-10/SCOUT_LITERATURE.md`` section 3 ("Exact rule") and the
common rules of ``batch_2026-12-08_b31_clocks.md``. Where the text is silent the numbered
``RULINGS`` below decide (written into ``REPORT.md`` before any result). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b51q/run_b51q.py

Default: every input is cut at 2024-12-31 (development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024) and the CLOCKWF-1 2019-2024 book is rebuilt with the frozen machine
for the correlation. ``--post-pass-read`` is the card's single later read: it is refused unless
``results.json`` records an H1 pass; it loads through 2026-11-30 and reports 2025-01-01..2026-11-30
only. Outputs are aggregates (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks
from ustalpha.screen.reference import eom1_mtm

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261210"
VARIANT: Final = "b51q"
CARD: Final = "MPS-1"
ARMS: Final = ("H1", "S1", "S2", "S3")
COST_ID: Final = "desk-v1"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"
TRIALS: Final = "trials.jsonl"

SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END)
}
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
CORR_YEARS: Final = tuple(range(2019, 2025))
S3_START: Final = date(2016, 1, 1)

# Gates (PROCESS section 1; batch 16 admission; batch 31 recent rule)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
CORR_CAP: Final = 0.30
BEST_N: Final = 5

# Signal and trade
NEWS_ROOTS: Final = ("ES", "CL", "HG", "GC")
COM_ROOTS: Final = ("CL", "HG", "GC")
SD_WINDOWS: Final = 16
PRE_MIN: Final = 10
POST_MIN: Final = 20
STALE_MIN: Final = 60
MARK_HOUR: Final = 14
S2_HOLD: Final = 3
PACK_FIRST: Final = 5
PACK_LAST: Final = 8
INDEX_POINTS_PER_BP: Final = 0.01
STIR_SWITCH: Final = marks.STIR_SWITCH

# Costs (desk-v1 parameters are read, never printed)
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per order
ZT_POINT_USD: Final = 2000.0
ZT_TICK_OLD: Final = 1 / 128
ZT_TICK_NEW: Final = 1 / 256
ZT_TICK_CHANGE: Final = date(2019, 1, 14)
FEE_USD_SIDE: Final = 1.25

FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

RULINGS: Final = (
    "R1 calendar: master sessions are the sessions with a ZN 15:00 New York mark (harness "
    "marks.treasury_marks; the CLOCKWF-1 calendar); data begin 2010-06-07. 'Session after' and "
    "'session before' count master sessions.",
    "R2 events: scheduled statements (scheduled = 1) of configs/calendars/fomc_events.csv at "
    "statement_et New York, on a master session; unscheduled statements are excluded and never "
    "start or end a news window (the window runs from the previous scheduled statement).",
    "R3 news marks: for ES, CL, HG and GC, the 15:00 mark of a root session = close of the last "
    "1-minute bar with volume starting 14:00-14:59 New York on the session date, of the front = "
    "the previous root session's volume leader (first session: its own leader). Return into a "
    "marked root session = log(front mark / the same contract's mark at the previous marked "
    "root session): never two contracts. A missing same-contract previous mark gives 0 (counted). "
    "Cumulative log index L per root; a master date reads L as of its latest root mark on or "
    "before that date.",
    "R4 news window of statement k: from the 15:00 mark of the first master session after the "
    "previous scheduled statement's date to the 15:00 mark of the last master session before "
    "statement k's date. r_ES = L_ES(end) - L_ES(start); r_COM = mean of the CL, HG, GC changes; "
    "all four roots must have a mark on or before the start session inside the data.",
    "R5 trailing sd: z_ES = r_ES / sd(r_ES of the 16 previous scheduled windows, k-16..k-1, "
    "sample sd ddof 1); z_COM the same on r_COM. All 16 must exist (data begin 2010-06-07: the "
    "first full window ends before 2010-08-10, so the first signal is the 17th window). Strictly "
    "earlier windows only.",
    "R6 signal: c = (z_ES + z_COM) / 2; position w = -clip(c, -1, 1) units of USD 3k DV01; long "
    "w > 0 gains when prices rise (yields fall).",
    "R7 intraday price at T = close of the last 1-minute bar with volume (labelled by start) "
    "starting before T (start <= T - 1m) and at or after T - 60m, same session date and New York "
    "date, of the held contract; else the event is dropped (counted). Entry T = t0 - 10m (the "
    "bar ending 10 minutes before the statement), exit T = t0 + 20m (the bar ending 20 minutes "
    "after).",
    "R8 H1: ZT, held contract = the instrument of the harness ZT 15:00 mark of the event session "
    "(the rates_1m panel front); bars from norm/v1/ohlcv-1m. Gross = w x (exit - entry) x 100 / "
    "DV01 of the event session (harness RISK-1 DV01, GSW curve cut at the data end first), yield "
    "bp per USD 3k DV01.",
    "R9 costs: desk-v1 ZT round trip (two orders) times |w|, charged at the larger per-bp rate of "
    "an order of 3|w|k and of 3k DV01 (never below the decision-size rate; parameters never "
    "printed). Stress (one tick): one ZT tick per side plus USD 1.25 per contract per side, times "
    "|w|, in yield bp via the event DV01; ZT tick 1/128 point before 2019-01-14, 1/256 from then.",
    "R10 S1: the red pack = quarterly contracts ranked 5-8 by forward_position in the STIR strip "
    "of the latest trade date strictly before the event date, skipping a contract whose last "
    "trade date is on or before the event date; GE through 2022-06-06 (marks.STIR_SWITCH), SR3 "
    "after. Prices per leg as R7; all four legs required. Gross = w x mean leg (exit - entry) / "
    "0.01 (rate bp per USD 3k DV01 of pack, equal DV01 per leg). tick-v1: per leg one side = "
    "marks.stir_outright_order_cost_bp(root, tick_bp), round trip twice that, pack = mean of "
    "legs, times |w|; stress = one full tick per side (tick_multiple 2).",
    "R11 S2: same entry as H1; exit at the harness ZT 15:00 mark of the third master session "
    "after the event session, marked to market at every ZT mark in between (first piece: event "
    "session mark - entry). If the ZT mark instrument changes before the exit (a roll) or the "
    "exit session has no ZT mark, the event is skipped (counted). A trade exiting after the data "
    "end is dropped.",
    "R12 S3: H1 restricted to statements dated 2016-01-01 or later (outside the zero lower bound "
    "from the first hike).",
    "R13 daily series: master sessions of the window; P&L on the session it is realised (H1, S1, "
    "S3: the event session; S2: each mark, half the cost at the event session and half at the "
    "exit); an event belongs to the window of its date; a window's series adds its events' exit "
    "sessions; flat sessions are 0.",
    "R14 floored daily t = mean / max(iid SE, Newey-West lag 10 SE, lag 21 SE) of the daily net.",
    "R15 L0 on development: floored t >= 2; net per event > 0 in at least 2 of the 3 sub-periods "
    "2010-12, 2013-15, 2016-18 (empty counts as not positive); mean gross >= 3 x mean round trip; "
    "validation MDE = 2 x development sd per event / sqrt(4 x development events per year) <= "
    "development mean net; at least 100 development events (batch 31: below 100 a card cannot "
    "pass L0; applied as a gate as in the batch 49 screens).",
    "R16 batch 16 admission: development and validation net per event > 0; development floored t "
    ">= 1; daily mean without the five best days > 0 in both; top calendar-year share of net <= "
    "40% (development) and <= 60% (validation); daily correlation with the harness EOM-1 H1 MTM "
    "proxy (ustalpha.screen.reference.eom1_mtm) < 0.3 on pooled development + validation. Plus "
    "recent net > 0 (batch 31).",
    "R17 card pass = H1 alone: every L0 gate, admission, recent net > 0 and daily correlation < "
    "0.3 with the CLOCKWF-1 full book over 2019-2024 (frozen machine, sha256 checked, test years "
    "2019-2024). Holm within the card across H1, S1, S2, S3 per window (two-sided normal p of the "
    "floored t); a secondary never passes the card. Both builds must agree (outside this file).",
    "R18 information check (no gate): per window, Pearson and Spearman correlation of c with the "
    "ZT statement-window yield change (-(exit - entry) x 100 / DV01, bp) over the H1 events; the "
    "paper's sign is positive (a rally predicts a hawkish surprise). Also the share of events "
    "where sign(c) matches the yield change sign.",
    "R19 seal: every reader is cut at 2024-12-31 (GSW curve before any DV01, the strip, every "
    "bar read filtered on partition year and session date) and the latest date loaded is "
    "recorded; the run fails if it is 2025-01-01 or later.",
    "R20 --post-pass-read: refused unless results.json records an H1 pass; loads to 2026-11-30 "
    "and reports 2025-01-01..2026-11-30 only (trailing sd may use earlier windows).",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """A row dated after the run's last readable date was loaded."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was requested without a recorded H1 pass."""


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on a date after ``end``; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


@dataclass(frozen=True, slots=True, kw_only=True)
class Config:
    """Last readable date and the windows reported."""

    end: date
    windows: dict[str, tuple[date, date]]
    post_pass: bool
    out_name: str


def make_config(*, post_pass: bool = False) -> Config:
    """Default sealed run, or the post-pass read (only with the explicit flag)."""
    if post_pass:
        return Config(
            end=POSTPASS_END, windows=dict(POSTPASS_WINDOWS), post_pass=True, out_name=OUT_POSTPASS
        )
    return Config(end=SEAL_END, windows=dict(WINDOWS), post_pass=False, out_name=OUT_DEFAULT)


def check_post_pass_allowed(results_path: Path) -> None:
    """Refuse the post-pass read unless ``results_path`` records an H1 pass (ruling R20)."""
    if not results_path.exists():
        msg = f"{results_path.name} missing: run the sealed screen first; post-pass read refused"
        raise PostPassRefusedError(msg)
    res = json.loads(results_path.read_text())
    h1 = res.get("cards", {}).get(CARD, {}).get("H1", {})
    if res.get("post_pass_read") or h1.get("all_gates_pass") is not True:
        msg = f"{results_path.name} records no H1 pass: post-pass read refused"
        raise PostPassRefusedError(msg)


# ------------------------------------------------------------------ calendar and Treasury marks


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Master sessions (ZN 15:00 marks), ascending."""

    days: tuple[date, ...]
    pos: dict[date, int]

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)

    def after(self, d: date) -> int:
        """Index of the first master session strictly after ``d`` (n if none)."""
        return int(np.searchsorted(np.array(self.days), d, side="right"))

    def before(self, d: date) -> int:
        """Index of the last master session strictly before ``d`` (-1 if none)."""
        return int(np.searchsorted(np.array(self.days), d, side="left")) - 1


def make_calendar(days: Sequence[date]) -> Calendar:
    """Calendar from unique dates."""
    ds = tuple(sorted(set(days)))
    return Calendar(days=ds, pos={d: i for i, d in enumerate(ds)})


@dataclass(frozen=True, slots=True, kw_only=True)
class ZtMarks:
    """ZT 15:00 marks on the master calendar (NaN / -1 where absent)."""

    inst: IntArray
    mark: FloatArray
    dv01: FloatArray


def load_treasury(cfg: Config) -> tuple[Calendar, ZtMarks]:
    """Master calendar (ZN) and ZT marks; the GSW curve is cut at the data end first (R8, R19)."""
    gsw = load_gsw_curve()
    cut = pd.Timestamp(cfg.end + timedelta(days=1), tz="UTC")
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < cut]
    guard("gsw", gsw["date"], cfg.end)
    marks._gsw = lambda: gsw  # DV01s only from the cut curve
    version = str(marks.store.latest_version("rates_1m", DATA_DIR))
    raw: dict[str, pd.DataFrame] = {}
    for root in ("ZN", "ZT"):
        if cfg.post_pass:
            tm = marks._treasury_root(root, cfg.end, version)
        else:
            tm = marks.treasury_marks([root], sample="recent")
        tm = tm.loc[tm["session_date"] <= cfg.end].reset_index(drop=True)
        guard(f"marks:{root}", tm["session_date"], cfg.end)
        raw[root] = tm
    cal = make_calendar(list(raw["ZN"]["session_date"]))
    zt = raw["ZT"]
    n = cal.n
    inst = np.full(n, -1, dtype=np.int64)
    mark = np.full(n, np.nan)
    dv01 = np.full(n, np.nan)
    idx = zt["session_date"].map(cal.pos)
    on = idx.notna().to_numpy()
    i = idx.to_numpy()[on].astype(np.int64)
    inst[i] = zt.loc[on, "instrument_id"].to_numpy(dtype=np.int64)
    mark[i] = zt.loc[on, "mark_px"].to_numpy(dtype=float)
    dv01[i] = zt.loc[on, "dv01_bp"].to_numpy(dtype=float)
    return cal, ZtMarks(inst=inst, mark=mark, dv01=dv01)


# ------------------------------------------------------------------ news futures (R3)

_DAILY_SQL: Final = """
SELECT session_date, instrument_id, sum(volume) AS vol,
    arg_max(close, ts_event) FILTER (
        WHERE hour(timezone('America/New_York', ts_event)) = $hour AND volume > 0
            AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
    ) AS px14
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
GROUP BY session_date, instrument_id
"""


def bar_path(root: str) -> Path:
    """Glob of one root's 1-minute bars."""
    return DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"


def chain_index(daily: pd.DataFrame) -> tuple[pd.Series, int]:
    """Cumulative same-contract log index of the volume front at 15:00 marks (ruling R3).

    Args:
        daily: one row per (session_date, instrument_id) with ``vol`` and ``px14`` (the 15:00
            mark of that contract, NaN when it has no 14:00-14:59 bar).

    Returns:
        The index L on marked root sessions (ascending date index; first value 0) and the
        number of sessions whose return was set to 0 (no same-contract previous mark).
    """
    days = sorted(set(daily["session_date"]))
    lead = (
        daily.sort_values(["session_date", "vol", "instrument_id"], ascending=[True, False, True])
        .drop_duplicates("session_date")
        .set_index("session_date")["instrument_id"]
        .reindex(days)
    )
    front = lead.shift(1)
    front.iloc[0] = lead.iloc[0]
    px = {
        (d, int(i)): float(p)
        for d, i, p in zip(
            daily["session_date"], daily["instrument_id"], daily["px14"], strict=True
        )
        if np.isfinite(p)
    }
    vals: list[float] = []
    out_days: list[date] = []
    level = 0.0
    prev_day: date | None = None
    gaps = 0
    for d in days:
        f = int(front[d])
        now = px.get((d, f))
        if now is None:
            continue  # the front has no mark: no root mark this session
        if prev_day is not None:
            then = px.get((prev_day, f))
            if then is None or then <= 0 or now <= 0:
                gaps += 1
            else:
                level += math.log(now / then)
        vals.append(level)
        out_days.append(d)
        prev_day = d
    return pd.Series(vals, index=pd.Index(out_days)), gaps


def load_news(cfg: Config) -> tuple[dict[str, pd.Series], dict[str, int]]:
    """Log index per news root (ruling R3)."""
    out: dict[str, pd.Series] = {}
    gaps: dict[str, int] = {}
    for root in NEWS_ROOTS:
        with connect_utc() as con:
            df = con.execute(
                _DAILY_SQL,
                {
                    "path": str(bar_path(root)),
                    "y1": cfg.end.year,
                    "end": cfg.end,
                    "hour": MARK_HOUR,
                },
            ).df()
        df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
        guard(f"bars1m:{root}:daily", df["session_date"], cfg.end)
        out[root], gaps[root] = chain_index(df)
    return out, gaps


def asof(index: pd.Series, d: date) -> float:
    """Value of the log index at its latest mark on or before ``d`` (NaN before the first)."""
    k = int(np.searchsorted(np.array(index.index), d, side="right")) - 1
    return float(index.iloc[k]) if k >= 0 else math.nan


# ------------------------------------------------------------------ events and signal


def _hhmm(text: str) -> int:
    h, m = (int(x) for x in str(text).strip().split(":"))
    return h * 60 + m


def load_statements(end: date) -> pd.DataFrame:
    """Scheduled FOMC statements (date, t0 minute) up to ``end`` (ruling R2)."""
    fe = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv", dtype=str)
    fe["date"] = pd.to_datetime(fe["date"]).dt.date
    fe = fe.loc[fe["scheduled"].eq("1") & (fe["date"] <= end)]
    guard("csv:fomc_events", fe["date"], end)
    return (
        pd.DataFrame({"day": fe["date"], "t0": [_hhmm(t) for t in fe["statement_et"]]})
        .sort_values("day")
        .reset_index(drop=True)
    )


def news_windows(stmts: pd.DataFrame, cal: Calendar) -> pd.DataFrame:
    """Start and end master sessions of each statement's news window (ruling R4).

    The end is the last master session strictly before the statement date; the start is the
    first master session strictly after the previous scheduled statement's date. The first
    statement has no window, nor has one whose previous statement precedes the calendar (its
    start session would be truncated).
    """
    rows = []
    for k, d in enumerate(stmts["day"]):
        prev = stmts["day"].iloc[k - 1] if k > 0 else None
        if prev is None or prev < cal.days[0]:
            rows.append((-1, -1))
            continue
        a = cal.after(prev)
        b = cal.before(d)
        rows.append((a, b) if 0 <= a <= b < cal.n else (-1, -1))
    return stmts.assign(start_idx=[r[0] for r in rows], end_idx=[r[1] for r in rows])


def window_changes(
    win: pd.DataFrame, cal: Calendar, news: Mapping[str, pd.Series]
) -> tuple[FloatArray, FloatArray]:
    """r_ES and r_COM per statement (NaN when the window or a root is missing; ruling R4)."""
    n = len(win)
    r_es = np.full(n, np.nan)
    r_com = np.full(n, np.nan)
    for k, (a, b) in enumerate(zip(win["start_idx"], win["end_idx"], strict=True)):
        if a < 0:
            continue
        ch: dict[str, float] = {}
        for root in NEWS_ROOTS:
            idx = news[root]
            if not len(idx) or idx.index[0] > cal.days[a]:
                ch[root] = math.nan
                continue
            ch[root] = asof(idx, cal.days[b]) - asof(idx, cal.days[a])
        r_es[k] = ch["ES"]
        com = [ch[r] for r in COM_ROOTS]
        r_com[k] = float(np.mean(com)) if all(math.isfinite(x) for x in com) else math.nan
    return r_es, r_com


def trailing_z(x: FloatArray, n_prev: int = SD_WINDOWS) -> FloatArray:
    """x[k] / sd(x[k-n_prev..k-1]) with all n_prev finite (ruling R5); NaN otherwise."""
    out = np.full(len(x), np.nan)
    for k in range(n_prev, len(x)):
        prev = x[k - n_prev : k]
        if not np.isfinite(prev).all() or not math.isfinite(x[k]):
            continue
        sd = float(np.std(prev, ddof=1))
        if sd > 0:
            out[k] = x[k] / sd
    return out


def composite(r_es: FloatArray, r_com: FloatArray) -> FloatArray:
    """Composite c = (z_ES + z_COM) / 2 (ruling R6)."""
    return (trailing_z(r_es) + trailing_z(r_com)) / 2.0


# ------------------------------------------------------------------ intraday bars (R7)

_BARS_SQL: Final = """
SELECT b.session_date, b.instrument_id,
    60 * hour(timezone('America/New_York', b.ts_event))
        + minute(timezone('America/New_York', b.ts_event)) AS m,
    b.close
FROM read_parquet($path, hive_partitioning = true) b
SEMI JOIN need USING (session_date, instrument_id)
WHERE b.year BETWEEN 2010 AND $y1 AND b.session_date <= $end AND b.volume > 0
    AND CAST(timezone('America/New_York', b.ts_event) AS DATE) = b.session_date
    AND hour(timezone('America/New_York', b.ts_event)) BETWEEN 10 AND 15
"""

type Bars = dict[tuple[date, int], tuple[IntArray, FloatArray]]


def load_bars(root: str, need: pd.DataFrame, end: date) -> Bars:
    """Bars (bar-start minute, close) of the (session_date, instrument_id) pairs in ``need``."""
    need = need.loc[need["instrument_id"] >= 0].drop_duplicates()
    need = need.assign(instrument_id=need["instrument_id"].astype(np.uint32))
    with connect_utc() as con:
        con.register("need", need)
        df = con.execute(_BARS_SQL, {"path": str(bar_path(root)), "y1": end.year, "end": end}).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard(f"bars1m:{root}:intraday", df["session_date"], end)
    df = df.sort_values(["session_date", "instrument_id", "m"], kind="stable")
    return {
        (d, int(i)): (g["m"].to_numpy(dtype=np.int64), g["close"].to_numpy(dtype=float))
        for (d, i), g in df.groupby(["session_date", "instrument_id"], sort=False)
    }


def price_at(bars: Bars, day: date, inst: int, t: int) -> float:
    """Close of the last bar starting in [t - 60m, t - 1m] (ruling R7); NaN when none."""
    got = bars.get((day, inst))
    if got is None:
        return math.nan
    m, c = got
    k = int(np.searchsorted(m, t - 1, side="right")) - 1
    if k < 0 or m[k] < t - STALE_MIN:
        return math.nan
    return float(c[k])


# ------------------------------------------------------------------ STIR pack (R10)


def load_strips(cfg: Config) -> pd.DataFrame:
    """Quarterly GE / SR3 strip rows (identities and ticks) through the data end."""
    parts = []
    for root, a, b in (
        ("GE", date(2010, 1, 1), STIR_SWITCH + timedelta(days=1)),
        ("SR3", date(2022, 1, 1), cfg.end + timedelta(days=1)),
    ):
        s = read_stir_strip(root, a, b)
        s = s.loc[s["family"].eq("quarterly")].copy()
        s["trade_date"] = pd.to_datetime(s["trade_date"]).dt.date
        s["last_trade_date"] = pd.to_datetime(s["last_trade_date"]).dt.date
        s = s.loc[s["trade_date"] <= cfg.end]
        guard(f"strip:{root}", s["trade_date"], cfg.end)
        parts.append(
            s[
                ["trade_date", "instrument_id", "forward_position", "last_trade_date", "tick_px"]
            ].assign(root=root)
        )
    return pd.concat(parts, ignore_index=True)


def red_pack(strips: pd.DataFrame, d: date) -> tuple[str, list[int], list[float]] | None:
    """Root, instrument ids and ticks (rate bp) of the red pack for event date ``d`` (R10)."""
    root = "GE" if d <= STIR_SWITCH else "SR3"
    s = strips.loc[strips["root"].eq(root) & (strips["trade_date"] < d)]
    if s.empty:
        return None
    prev = s["trade_date"].max()
    q = s.loc[
        s["trade_date"].eq(prev)
        & s["forward_position"].notna()
        & (s["last_trade_date"].isna() | (s["last_trade_date"] > d))
    ].sort_values("forward_position")
    q = q.iloc[PACK_FIRST - 1 : PACK_LAST]
    if len(q) != PACK_LAST - PACK_FIRST + 1:
        return None
    ticks = (q["tick_px"].astype(float) / INDEX_POINTS_PER_BP).tolist()
    return root, q["instrument_id"].astype(np.int64).tolist(), ticks


# ------------------------------------------------------------------ trades


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One event trade: signed position, daily pieces, costs."""

    idx: int  # event session
    exit_idx: int
    w: float
    c: float
    pieces: dict[int, float]  # session -> gross bp
    cost: float
    stress: float
    move_bp: float = math.nan  # ZT statement-window yield change (H1 only; information check)

    @property
    def gross(self) -> float:
        """Gross bp per USD 3k DV01."""
        return float(sum(self.pieces.values()))


def zt_stress_rt(day: date, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, each side, round trip, yield bp per unit (R9)."""
    tick = ZT_TICK_OLD if day < ZT_TICK_CHANGE else ZT_TICK_NEW
    return 2.0 * (tick + FEE_USD_SIDE / ZT_POINT_USD) * 100.0 / dv01_bp


def zt_cost_rate(desk: desk_cost.DeskCost, w: float) -> float:
    """desk-v1 round trip per unit, the larger of the 3|w|k and 3k rates (ruling R9)."""
    return max(desk.round_trip_bp(K_DV01), desk.round_trip_bp(K_DV01 * abs(w)))


@dataclass(frozen=True, slots=True, kw_only=True)
class EventRow:
    """One scheduled statement with its signal."""

    day: date
    t0: int
    idx: int
    c: float


def build_events(cfg: Config, cal: Calendar) -> tuple[list[EventRow], pd.DataFrame, dict[str, Any]]:
    """Statements with their signal c (rulings R2-R6) and diagnostic counts."""
    stmts = load_statements(cfg.end)
    win = news_windows(stmts, cal)
    news, gaps = load_news(cfg)
    r_es, r_com = window_changes(win, cal, news)
    c = composite(r_es, r_com)
    win = win.assign(r_es=r_es, r_com=r_com, c=c)
    events: list[EventRow] = []
    counts: dict[str, Any] = {"scheduled_to_end": len(stmts), "news_zero_return_sessions": gaps}
    for row in win.itertuples(index=False):
        if row.day < WINDOWS["development"][0]:
            counts["before_data"] = counts.get("before_data", 0) + 1
            continue
        if row.day not in cal.pos:
            counts["not_session"] = counts.get("not_session", 0) + 1
            continue
        if not math.isfinite(row.c):
            counts["no_signal_warmup_or_missing"] = counts.get("no_signal_warmup_or_missing", 0) + 1
            continue
        events.append(EventRow(day=row.day, t0=int(row.t0), idx=cal.pos[row.day], c=float(row.c)))
    counts["with_signal"] = len(events)
    counts["first_signal"] = events[0].day.isoformat() if events else ""
    for e in events:
        if cal.days[int(win.loc[win["day"].eq(e.day), "end_idx"].iloc[0])] >= e.day:
            msg = "a news window ends on or after its statement date"
            raise AssertionError(msg)
    return events, win, counts


def zt_trades(
    events: Sequence[EventRow],
    cal: Calendar,
    zt: ZtMarks,
    bars: Bars,
    desk: desk_cost.DeskCost,
    *,
    hold: int,
) -> tuple[list[Trade], dict[str, int]]:
    """ZT trades: hold 0 = exit at t0 + 20m (H1); hold 3 = exit at the third mark (S2)."""
    out: list[Trade] = []
    counts = {"no_zt_mark": 0, "no_price": 0, "roll_or_gap": 0, "after_data_end": 0}
    for e in events:
        i = e.idx
        inst, dv = int(zt.inst[i]), float(zt.dv01[i])
        if inst < 0 or not (math.isfinite(dv) and dv > 0):
            counts["no_zt_mark"] += 1
            continue
        p0 = price_at(bars, e.day, inst, e.t0 - PRE_MIN)
        p1 = price_at(bars, e.day, inst, e.t0 + POST_MIN)
        if not (math.isfinite(p0) and math.isfinite(p1)):
            counts["no_price"] += 1
            continue
        w = -float(np.clip(e.c, -1.0, 1.0))
        move = -(p1 - p0) * 100.0 / dv
        rt = abs(w) * zt_cost_rate(desk, w)
        st = abs(w) * zt_stress_rt(e.day, dv)
        if hold == 0:
            pieces = {i: w * (p1 - p0) * 100.0 / dv}
            out.append(
                Trade(
                    idx=i, exit_idx=i, w=w, c=e.c, pieces=pieces, cost=rt, stress=st, move_bp=move
                )
            )
            continue
        j_exit = i + hold
        if j_exit >= cal.n:
            counts["after_data_end"] += 1
            continue
        pieces, prev, ok = {}, p0, True
        for j in range(i, j_exit + 1):
            if zt.inst[j] < 0:
                if j == j_exit:
                    ok = False
                continue
            if zt.inst[j] != inst:
                ok = False
                break
            pieces[j] = w * (zt.mark[j] - prev) * 100.0 / dv
            prev = float(zt.mark[j])
        if not ok:
            counts["roll_or_gap"] += 1
            continue
        out.append(
            Trade(
                idx=i, exit_idx=j_exit, w=w, c=e.c, pieces=pieces, cost=rt, stress=st, move_bp=move
            )
        )
    return out, counts


def pack_trades(
    events: Sequence[EventRow],
    packs: Mapping[date, tuple[str, list[int], list[float]]],
    bars: Mapping[str, Bars],
) -> tuple[list[Trade], dict[str, int]]:
    """Red-pack trades (ruling R10)."""
    out: list[Trade] = []
    counts = {"no_pack": 0, "no_price": 0}
    for e in events:
        pk = packs.get(e.day)
        if pk is None:
            counts["no_pack"] += 1
            continue
        root, ids, ticks = pk
        moves = []
        for inst in ids:
            p0 = price_at(bars[root], e.day, inst, e.t0 - PRE_MIN)
            p1 = price_at(bars[root], e.day, inst, e.t0 + POST_MIN)
            moves.append((p1 - p0) / INDEX_POINTS_PER_BP)
        if not all(math.isfinite(m) for m in moves):
            counts["no_price"] += 1
            continue
        w = -float(np.clip(e.c, -1.0, 1.0))
        rt = float(np.mean([2.0 * marks.stir_outright_order_cost_bp(root, t) for t in ticks]))
        st = float(
            np.mean(
                [2.0 * marks.stir_outright_order_cost_bp(root, t, tick_multiple=2.0) for t in ticks]
            )
        )
        out.append(
            Trade(
                idx=e.idx,
                exit_idx=e.idx,
                w=w,
                c=e.c,
                pieces={e.idx: w * float(np.mean(moves))},
                cost=abs(w) * rt,
                stress=abs(w) * st,
            )
        )
    return out, counts


# ------------------------------------------------------------------ statistics


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling R14)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept; written as null)."""
    return round(float(x), 4) if math.isfinite(float(x)) else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (finite inputs only)."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN when either is constant or too short)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def spearman(a: FloatArray, b: FloatArray) -> float:
    """Spearman rank correlation."""
    ra = pd.Series(a).rank().to_numpy(dtype=float)
    rb = pd.Series(b).rank().to_numpy(dtype=float)
    return corr(ra, rb)


def booked(t: Trade, which: str) -> dict[int, float]:
    """Daily pieces of one trade: gross, net (desk/tick-v1) or stress (ruling R13)."""
    out = dict(t.pieces)
    c = {"gross": 0.0, "net": t.cost, "stress": t.stress}[which]
    out[t.idx] = out.get(t.idx, 0.0) - c / 2
    out[t.exit_idx] = out.get(t.exit_idx, 0.0) - c / 2
    return out


def daily_series(
    trades: Sequence[Trade], sessions: IntArray, n: int, which: str = "net"
) -> FloatArray:
    """Daily series on ``sessions`` plus the trades' booked sessions (ruling R13)."""
    full = np.zeros(n)
    used = np.zeros(n, dtype=bool)
    used[sessions] = True
    for t in trades:
        for j, v in booked(t, which).items():
            full[j] += v
            used[j] = True
    return full[used]


def full_daily(trades: Sequence[Trade], n: int) -> FloatArray:
    """Net daily series on the whole calendar."""
    out = np.zeros(n)
    for t in trades:
        for j, v in booked(t, "net").items():
            out[j] += v
    return out


def window_stats(trades: Sequence[Trade], cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Per-window statistics of one arm (aggregates only)."""
    sess = np.array([i for i, d in enumerate(cal.days) if lo <= d <= hi], dtype=np.int64)
    tr = [t for t in trades if lo <= cal.days[t.idx] <= hi]
    n = len(tr)
    out: dict[str, Any] = {"events": n, "sessions": len(sess)}
    if n == 0 or len(sess) == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    gross = np.array([t.gross for t in tr])
    cost = np.array([t.cost for t in tr])
    stress = np.array([t.stress for t in tr])
    net = gross - cost
    daily = daily_series(tr, sess, cal.n)
    years = np.array([cal.days[t.idx].year for t in tr])
    total = float(net.sum())
    yrs = sorted(set(years.tolist()))
    shares = [float(net[years == y].sum()) / total for y in yrs] if total > 0 else []
    ex5 = np.sort(daily)[: max(len(daily) - BEST_N, 0)]
    w = np.array([t.w for t in tr])
    sd_d = float(daily.std(ddof=1))
    out |= {
        "gross": r4(float(gross.mean())),
        "net": r4(float(net.mean())),
        "gross_over_rt": r4(float(gross.mean() / cost.mean())) if cost.mean() > 0 else math.nan,
        "net_stress": r4(float((gross - stress).mean())),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(daily_series(tr, sess, cal.n, "gross"))),
        "t_floored_stress": r4(floored_t(daily_series(tr, sess, cal.n, "stress"))),
        "sd_net_event": r4(float(net.std(ddof=1))) if n > 1 else math.nan,
        "hit_rate": r4(float((net > 0).mean())),
        "mean_abs_w": r4(float(np.abs(w).mean())),
        "share_clipped": r4(float((np.abs(w) >= 1.0).mean())),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "sharpe_annual": r4(float(daily.mean() / sd_d * math.sqrt(252))) if sd_d > 0 else math.nan,
        "events_per_year": r4(n / (len(sess) / 252.0)),
        "max_year_share": r4(max(shares)) if shares else math.nan,
        "by_year": {
            str(y): {"n": int((years == y).sum()), "net_sum": r4(float(net[years == y].sum()))}
            for y in yrs
        },
        "long": {
            "n": int((w > 0).sum()),
            "net": r4(float(net[w > 0].mean())) if (w > 0).any() else math.nan,
        },
        "short": {
            "n": int((w < 0).sum()),
            "net": r4(float(net[w < 0].mean())) if (w < 0).any() else math.nan,
        },
    }
    return out


def info_check(trades: Sequence[Trade], cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """IC of c with the ZT statement-window yield change (ruling R18)."""
    tr = [t for t in trades if lo <= cal.days[t.idx] <= hi and math.isfinite(t.move_bp)]
    if len(tr) < 3:
        return {"n": len(tr)}
    c = np.array([t.c for t in tr])
    m = np.array([t.move_bp for t in tr])
    nz = m != 0
    return {
        "n": len(tr),
        "ic_pearson": r4(corr(c, m)),
        "ic_spearman": r4(spearman(c, m)),
        "sign_match": r4(float((np.sign(c[nz]) == np.sign(m[nz])).mean()))
        if nz.any()
        else math.nan,
        "sd_move_bp": r4(float(m.std(ddof=1))),
    }


def subperiods(trades: Sequence[Trade], cal: Calendar) -> dict[str, float]:
    """Development net per event by sub-period."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        v = [t.gross - t.cost for t in trades if a <= cal.days[t.idx] <= b]
        out[k] = r4(float(np.mean(v))) if v else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float]) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling R15)."""
    if dev["events"] == 0:
        return {"pass": False, "gates": {}}
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    epy = dev["events_per_year"]
    sd = dev.get("sd_net_event", math.nan)
    mde = 2.0 * sd / math.sqrt(4.0 * epy) if epy and math.isfinite(sd) else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net"]),
        "events_ge_100": dev["events"] >= UNDERPOWERED_N,
    }
    return {"gates": g, "val_mde": r4(mde), "pass": all(g.values())}


def _pos(x: Any) -> bool:
    return bool(isinstance(x, float | int) and math.isfinite(x) and x > 0)


def _le(x: Any, cap: float) -> bool:
    return bool(isinstance(x, float | int) and math.isfinite(x) and x <= cap)


def admission(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling R16)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]
    c = {
        "dev_net_gt_0": _pos(dev.get("net")),
        "val_net_gt_0": _pos(val.get("net")),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": _pos(dev.get("daily_mean_ex_best5")),
        "val_ex_best5_gt_0": _pos(val.get("daily_mean_ex_best5")),
        "dev_year_share_le_40": _le(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": _le(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom1_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < CORR_CAP),
    }
    return {
        "checks": c,
        "batch16_admitted": all(c.values()),
        "recent_net_gt_0": _pos(rec.get("net")),
        "eom1_corr_devval": r4(eom_corr),
    }


# ------------------------------------------------------------------ references


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b51q", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> pd.Series:
    """CLOCKWF-1 full-book daily net, test years 2019-2024, frozen machine (sealed run)."""
    if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    f = _load_frozen()
    cfg = f.make_config(CORR_YEARS, post_pass=False)
    inp = f.load_inputs(cfg)
    m = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=CORR_YEARS,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    for k, v in f.LOADED.items():
        LOADED[f"clockwf1:{k}"] = v
    s = pd.Series(m.net["full"], index=list(inp.cal.days))
    return s.loc[[d.year in CORR_YEARS for d in s.index]]


def eom1_reference() -> pd.Series:
    """EOM-1 H1 MTM proxy, development + validation (harness reference)."""
    s = pd.concat([eom1_mtm("development"), eom1_mtm("validation")])
    s.index = [pd.Timestamp(d).date() for d in s.index]
    guard("eom1_reference", s.index, WINDOWS["validation"][1])
    return s


# ------------------------------------------------------------------ run


def arm_trades(cfg: Config) -> tuple[Calendar, dict[str, list[Trade]], dict[str, Any]]:
    """Load every input and build the trades of the four arms."""
    cal, zt = load_treasury(cfg)
    events, _, ev_counts = build_events(cfg, cal)
    desk = desk_cost.load()["ZT"]
    need = pd.DataFrame(
        {
            "session_date": [e.day for e in events],
            "instrument_id": [int(zt.inst[e.idx]) for e in events],
        }
    )
    zt_bars = load_bars("ZT", need, cfg.end)
    h1, c_h1 = zt_trades(events, cal, zt, zt_bars, desk, hold=0)
    s2, c_s2 = zt_trades(events, cal, zt, zt_bars, desk, hold=S2_HOLD)
    s3 = [t for t in h1 if cal.days[t.idx] >= S3_START]
    strips = load_strips(cfg)
    packs = {e.day: p for e in events if (p := red_pack(strips, e.day)) is not None}
    pack_bars: dict[str, Bars] = {}
    for root in ("GE", "SR3"):
        rows = [(d, i) for d, (r, ids, _) in packs.items() if r == root for i in ids]
        pack_bars[root] = load_bars(
            root, pd.DataFrame(rows, columns=["session_date", "instrument_id"]), cfg.end
        )
    s1, c_s1 = pack_trades(events, packs, pack_bars)
    info = {
        "sessions": cal.n,
        "events": ev_counts,
        "drops": {"H1": c_h1, "S1": c_s1, "S2": c_s2},
        "events_by_statement_time": {
            f"{e.t0 // 60:02d}:{e.t0 % 60:02d}": sum(1 for x in events if x.t0 == e.t0)
            for e in events
        },
    }
    return cal, {"H1": h1, "S1": s1, "S2": s2, "S3": s3}, info


def run(cfg: Config) -> dict[str, Any]:
    """The screen (default sealed run or the post-pass read)."""
    cal, arms, info = arm_trades(cfg)
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_id": COST_ID,
        "unit": "bp per USD 3k DV01 (ZT yield bp; S1 pack rate bp), position |w| <= 1",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "data": info,
        "cards": {},
    }
    cres: dict[str, Any] = {}
    cw = None if cfg.post_pass else clockwf1_book()
    eom = None if cfg.post_pass else eom1_reference()
    for arm, trades in arms.items():
        st = {w: window_stats(trades, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        a: dict[str, Any] = {"windows": st}
        if arm == "H1":
            a["information_check"] = {
                w: info_check(trades, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()
            }
        if not cfg.post_pass:
            assert cw is not None
            assert eom is not None
            full = pd.Series(full_daily(trades, cal.n), index=list(cal.days))
            sub = subperiods(trades, cal)
            a["subperiods_dev"] = sub
            a["l0"] = l0_gates(st["development"], sub)
            ec = corr(full.reindex(eom.index).fillna(0.0).to_numpy(), eom.to_numpy(dtype=float))
            a["admission"] = admission(st, ec)
            c = corr(full.reindex(cw.index).fillna(0.0).to_numpy(), cw.to_numpy(dtype=float))
            a["clockwf1_corr_2019_2024"] = r4(c)
            a["all_gates_pass"] = bool(
                a["l0"]["pass"]
                and a["admission"]["batch16_admitted"]
                and a["admission"]["recent_net_gt_0"]
                and math.isfinite(c)
                and c < CORR_CAP
            )
        cres[arm] = a
    for w in cfg.windows:
        adj = holm({arm: p_two(cres[arm]["windows"][w].get("t_floored", math.nan)) for arm in ARMS})
        for arm in ARMS:
            cres[arm]["windows"][w]["holm_p"] = adj.get(arm, math.nan)
    if not cfg.post_pass:
        cres["card_pass"] = bool(cres["H1"]["all_gates_pass"])  # H1 alone decides (R17)
    results["cards"][CARD] = cres
    results["loaded_max_date"] = max(LOADED.values())
    results["loaded"] = dict(sorted(LOADED.items()))
    if not cfg.post_pass and results["loaded_max_date"] >= "2025-01-01":
        msg = "seal breached"
        raise SealError(msg)
    return results


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else float(obj)
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    return obj


TRIAL_METRICS: Final = (
    ("events", "count", "events traded"),
    ("gross", "bp", "mean gross bp/event per USD 3k DV01"),
    ("net", "bp", "mean net bp/event, desk-v1 (S1 tick-v1)"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("gross_over_rt", "ratio", "mean gross / mean round trip"),
    ("net_stress", "bp", "mean net bp/event, one-tick stress"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok)."""
    rows: list[dict[str, Any]] = []
    for arm in ARMS:
        a = results["cards"][CARD][arm]
        for w, st in a["windows"].items():
            for metric, unit, note in TRIAL_METRICS:
                v = st.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                rows.append(
                    {
                        "candidate_id": f"{CARD}/{arm}/{VARIANT}",
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": float(v),
                        "unit": unit,
                        "n_obs": int(st["events"]),
                        "cost_id": "tick-v1" if arm == "S1" else COST_ID,
                        "code": results["code_sha256"],
                        "status": "ok",
                        "note": f"L0 batch 51 screen Q: {note}",
                    }
                )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--post-pass-read`` (default off)."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single later read (2025-01-01..2026-11-30); refused without an H1 pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the default screen, or the post-pass read when its flag is given and allowed."""
    args = parse_args(argv)
    if args.post_pass_read:
        check_post_pass_allowed(HERE / OUT_DEFAULT)
    cfg = make_config(post_pass=args.post_pass_read)
    results = _clean(run(cfg))
    (HERE / cfg.out_name).write_text(json.dumps(results, indent=1) + "\n")
    if not cfg.post_pass:
        rows = trial_rows(results)
        (HERE / TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {cfg.out_name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
