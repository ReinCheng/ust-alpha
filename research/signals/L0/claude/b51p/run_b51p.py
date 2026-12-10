"""RULEWF-1 screen P (Claude, run ``claude-r1-20261210``): CLOCKWF-1 machine on price rules.

Binding text: card RULEWF-1 of ``research/signals/L0/batch_2026-12-10_b51_ruleflows.md`` and its
rule in ``research/ideas/round51_2026-12-10/SCOUT_RULEFLOWS.md`` (section "RULEWF-1"). The
instrument marks, DV01 units, desk-v1 / tick-v1 costs, roll flags, per-event leg statistics, OPS-1
footprint and the CLOCKWF-1 comparison book come from the frozen CLOCKWF-1 machine
(``../b42_recon/clockwf1_frozen.py``, pinned by sha256); the STATEWF-1 comparison book comes from
screen U (``../b48u/run_b48u.py``, pinned). The 12 price-rule triggers, the cells, the walk-forward
selection, sizing, book and placebo are built here. From the repo root::

    uv run --locked python research/signals/L0/claude/b51p/run_b51p.py

Default: test years 2014-2024, nothing dated 2025-01-01 or later is read (``guard`` raises on a
later row; 1-minute queries and parquet scans are cut inside the query). Writes ``results.json`` and
``trials.jsonl`` (aggregates only: no price level, no trade ledger, no cost parameter).
``--post-pass-read`` is the card's single read of 2025-01-01..2026-11-30 with this frozen code; it
is refused unless ``results.json`` records a pass of gates 1 and 2 with a clean seal, the lead
confirms that both builds agree (``--confirm-builds-agree``) and no post-pass output exists.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
STATEWF_PATH: Final = HERE.parent / "b48u" / "run_b48u.py"
STATEWF_SHA256: Final = "aab279a2041449ddc3b77514be644f61c864c0a05b27004ef08287975e30f460"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def code_hash(path: Path) -> str:
    """sha256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


F: Final = _load_module("clockwf1_frozen_for_b51p", FROZEN_PATH)

CARD: Final = "RULEWF-1"
CANDIDATE: Final = "RULEWF-1/H1/b51p"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
OUT_RESULTS: Final = "results.json"
OUT_TRIALS: Final = "trials.jsonl"
OUT_POSTPASS: Final = "postpass.json"
SEAL: Final = date(2025, 1, 1)  # first unreadable date of the default run
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
TRAIN_START: Final = date(2011, 6, 1)
FIRST_TEST_YEAR: Final = 2014
DEFAULT_YEARS: Final = tuple(range(2014, 2025))
POSTPASS_YEARS: Final = (2025, 2026)
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2014-2018": tuple(range(2014, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
    "2025-2026": (2025, 2026),
}
DECISION: Final = "2019-2024"
DEVELOPMENT: Final = "2014-2018"
T_MIN: Final = 2.5
MIN_TRAIN: Final = 30
N_PLACEBO: Final = 200
MIN_SHIFT: Final = 250
SEED: Final = 20261210
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 95.0
PASS_CORR: Final = 0.3
DAY: Final = F.DAY
MARK_MIN: Final = F.MARK_MIN
BASES: Final = F.BASES
INSTRUMENTS: Final = tuple(F.INSTRUMENTS)
TREASURY: Final = frozenset(F.TREASURY)
WINDOWS: Final[dict[str, tuple[int, int]]] = {"W1": (0, 1), "W2": (1, 3), "W3": (3, 10)}
CTA_LOOKBACKS: Final = (21, 63, 252)
BLEND4_LOOKBACKS: Final = (20, 60, 120, 250)
RV_N: Final = 20
RV_PCT_WINDOW: Final = 250
VOLSCALE_HI: Final = 1.25
VOLSCALE_LO: Final = 0.8
VOLSCALE_SPAN: Final = 5
TRIGGERS: Final = (
    "zn_cta_flip",
    "zb_cta_flip",
    "zf_cta_flip",
    "es_cta_flip",
    "zn_blend4_flip",
    "zn_donchian20",
    "zn_donchian55",
    "es_donchian20",
    "es_donchian55",
    "bond_volscale",
    "zn_rv_cross",
    "es_rv_cross",
)
# Scout's pre-registered event counts (2011-06..2018 | 2019-2024), computed before any return; used
# only to check that this build reads the trigger rules the same way (reported, not a gate).
SCOUT_COUNTS: Final[dict[str, tuple[int, int]]] = {
    "zn_cta_flip": (122, 99),
    "zb_cta_flip": (106, 99),
    "zf_cta_flip": (124, 103),
    "es_cta_flip": (104, 64),
    "zn_blend4_flip": (97, 71),
    "zn_donchian20": (89, 61),
    "zn_donchian55": (53, 39),
    "es_donchian20": (78, 54),
    "es_donchian55": (49, 36),
    "bond_volscale": (56, 48),
    "zn_rv_cross": (44, 34),
    "es_rv_cross": (39, 35),
}
NY: Final = "America/New_York"

RULINGS: Final = (
    "1 Price series: ZN, ZB and ZF use the frozen machine's harness 15:00 New York marks "
    "(close of the last 1-minute bar starting 14:00-14:59 of the panel front; rolls at the "
    "same mark); the daily return is log(mark / previous mark of the same contract) and is "
    "never taken across two contracts. ES uses the front of ref/v1/rolls_volume "
    "(previous-session volume leader) and the close of its last 1-minute bar starting "
    "14:00-14:59 New York (norm/v1/ohlcv-1m, volume > 0); the return of session t is "
    "log(px[t, c] / px[t', c]) with c the front of t and t' the previous ES session. The "
    "back-adjusted level is the cumulative sum of these returns; a missing same-contract "
    "return (roll gap) counts as 0. Every trigger value on session D uses only marks on or "
    "before D (tests).",
    "2 Triggers (card list, each on its own root's sessions; d = +1 price-up flow, -1 "
    "otherwise): CTA-1 blend S = mean(sign r21, sign r63, sign r252) of the back-adjusted "
    "level; an event when sign(S) differs from the previous session's sign(S), d = sign(S) "
    "or, when S = 0, the sign of the change in S. 4-lookback blend S4 over 20/60/120/250: an "
    "event when sign(S4) is non-zero and differs from the previous session's sign(S4). "
    "Donchian-n: level at or above the maximum (d = +1) or at or below the minimum (d = -1) "
    "of the previous n sessions. 'First in k' = a raw hit is an event only when no raw hit of "
    "the same direction lies in the previous k-1 sessions (so a run of new highs gives one "
    "event). RV20 = sd (ddof 1) of the last 20 daily log returns. RV crossing: RV20 above the "
    "80th percentile of the previous 250 RV20 values while the session before was not (d = "
    "-1), or below the 20th percentile while the session before was not (d = +1); first in 20 "
    "per direction. Bond vol-scaling (pooled ZN/ZB/ZF): on a root, S equal and non-zero on "
    "all of the last 6 sessions (unchanged over 5 sessions) and RV20 / RV20 five sessions "
    "earlier >= 1.25 (d = -sign S) or <= 0.8 (d = +sign S); dates pooled across the roots, a "
    "date with opposite d skipped, then first in 10 master sessions (any direction). The "
    "'first in k' reading was chosen, before any return, as the one that reproduces the "
    "scout's pre-registered counts (REPORT.md table); the CTA flips follow the card literally "
    "and differ from the scout's counts by up to a quarter (reported).",
    "3 Events: a trigger date is mapped to the master calendar (sessions with a ZN 15:00 "
    "mark, the frozen machine's); a date that is not a master session is dropped (counted). "
    "Events dated before 2011-06-01 are never used.",
    "4 Windows (15:00 marks, master sessions): W1 mark D to mark D+1; W2 mark D+1 to mark "
    "D+3; W3 mark D+3 to mark D+10. The card's 'lag fixed at 0' is read as no extra entry "
    "lag: W1 enters at the mark that fires the trigger. That fill is optimistic (the trigger "
    "is known only at that mark), so the book without W1 cells is reported beside the "
    "decision book (information).",
    "5 Instruments and validity: the frozen machine's twelve (ZT, ZF, ZN, TN from 2016-01-11, "
    "ZB, UB; ZT/ZF, ZF/ZN, ZN/ZB, ZB/UB, ZT/ZN DV01-neutral 0.5 / 0.5; GE/SR3 reds pack, "
    "tick-v1). An event is valid in an instrument when every leg has a mark on entry and exit "
    "and no unknown return in between (frozen leg_stats, KIND_MM). 12 triggers x 3 windows x "
    "12 instruments = 432 cells.",
    "6 Cell position: on each session the cell holds the average of d x sign over its open "
    "events (open over session t when entry < t <= exit), so it holds at most one unit and "
    "opposite overlapping events net toward zero. Daily cell P&L = position x the "
    "instrument's mark-to-mark return minus its own netted order cost: |change of position| x "
    "per-order cost at each mark (desk-v1 at USD 3k DV01 per Treasury leg, tick-v1 for the "
    "pack, never written) plus a roll (sell old + buy new) on the units carried across a roll "
    "mark.",
    "7 Training for test year Y: events dated on or after 2011-06-01 whose exit session is "
    "before 1 January Y (frozen ruling 6). Direction = sign of the training mean of d x gross "
    "per event (>= 0 gives +1). The NW t is on the cell's daily net (card: 'on the cell's "
    "daily P&L') over every master session from 2011-06-01 to 31 December Y-1 (flat = 0), "
    "automatic lag floor(4 (m/100)^(2/9)) (desk_cost.nw_t; the batch file's 'automatic lag'; "
    "the scout's 'lag fixed at 0' is read as the entry lag of ruling 4). Eligible when >= 30 "
    "training events, t >= 2.5 and the per-event net mean (direction x d x gross - standalone "
    "entry + exit + roll cost) > 0 in both halves (first floor(k/2) events, rest; frozen "
    "train_screen). Per trigger the eligible cell with the highest training t is held (at "
    "most 12 cells a year).",
    "8 Size (frozen size_year): weight = r_Y / sd, sd = training sd of the per-event net; one "
    "scale per test year r_Y = min over held cells of sd / c with c = 1, because averaging "
    "caps every cell at one unit; so every held cell has equal per-event risk and none holds "
    "more than one USD 3k DV01 unit.",
    "9 Book: a year-Y cell trades the events whose entry session is in Y (frozen ruling 6; W3 "
    "events entered in late December run into January); Treasury-futures events whose holding "
    "interval overlaps the OPS-1 buyback footprint (operations from 2024-05-01, frozen ruling "
    "9) are not traded. Positions of all held cells net per base instrument before cost (a "
    "roll = sell old + buy new on the carried units). Daily ledger on every master session "
    "(flat = 0); Sharpe = mean / sd x sqrt(252); NW t of the daily net at lag 10 (frozen "
    "ruling 8; automatic lag reported); a year is positive when its summed net > 0.",
    "10 Placebo: 200 runs (seed 20261210 + k). In each, every trigger's (date, d) sequence on "
    "the master sessions from 2011-06-01 to the last loaded session is shifted circularly by "
    "its own offset drawn uniformly from [250, L - 250] sessions (L = the span's sessions), "
    "then the same machine runs. Percentile = share of placebo 2019-2024 Sharpes below the "
    "real one (ties half).",
    "11 Comparison books (2019-2024 master sessions): CLOCKWF-1 = the frozen machine (sha256 "
    "pinned), primary lag, full book; STATEWF-1 = screen U's machine (b48u, sha256 pinned) on "
    "the same frozen inputs. Both run on their own default test years 2013-2024 (so positions "
    "opened by 2018 cells that run into January 2019 are kept) and are cut to 2019-2024. "
    "Correlation = Pearson of daily nets; the equal-risk sum divides each daily net by its "
    "own 2019-2024 sd.",
    "12 Pass (card): (1) 2019-2024 Sharpe >= 0.7, NW t >= 2.0, >= 4 of 6 years positive, "
    "above the placebo's 95th percentile; (2) daily correlation < 0.3 with both CLOCKWF-1 and "
    "STATEWF-1 and the equal-risk sum with CLOCKWF-1 above CLOCKWF-1 alone; (3) both builds "
    "agree (the lead).",
    "13 Seal: nothing dated 2025-01-01 or later is read by the default run (1-minute and "
    "parquet reads are cut inside the scan; guard() raises on a later row; every source's "
    "latest loaded date is written to results.json and a test asserts it). --post-pass-read "
    "loads through 2026-11-30 and tests 2025 and 2026 with this code, only after a recorded "
    "pass of gates 1 and 2, with --confirm-builds-agree, and only once (postpass.json must "
    "not exist). Not run.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was requested without its preconditions."""


# ------------------------------------------------------------------ configuration and seal


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Test years, the last readable date and the output file of one run."""

    test_years: tuple[int, ...]
    data_end: date
    post_pass: bool
    out_name: str


def make_config(test_years: Sequence[int] | None, *, post_pass: bool) -> RunConfig:
    """Validate the request: any year from 2025 needs ``post_pass``.

    Raises:
        ValueError: a sealed year without the flag, a year before 2014 or after 2026, or no year.
    """
    years = tuple(sorted(set(test_years))) if test_years else None
    if years is None:
        years = POSTPASS_YEARS if post_pass else DEFAULT_YEARS
    if not years:
        msg = "no test year requested"
        raise ValueError(msg)
    if years[0] < FIRST_TEST_YEAR:
        msg = f"test years start in {FIRST_TEST_YEAR}; got {years[0]}"
        raise ValueError(msg)
    if years[-1] >= SEAL.year and not post_pass:
        msg = f"test year {years[-1]} is sealed; only the card's post-pass read may use it"
        raise ValueError(msg)
    if years[-1] > POSTPASS_END.year:
        msg = f"no data after {POSTPASS_END}; got test year {years[-1]}"
        raise ValueError(msg)
    return RunConfig(
        test_years=years,
        data_end=POSTPASS_END if post_pass else SEAL_END,
        post_pass=post_pass,
        out_name=OUT_POSTPASS if post_pass else OUT_RESULTS,
    )


def check_post_pass_allowed(results_path: Path, out_path: Path, *, builds_agree: bool) -> None:
    """Raise unless the post-pass read is allowed (refused by default).

    Raises:
        PostPassRefusedError: no recorded pass of gates 1 and 2, an unclean seal record, gate 3 not
            confirmed by the lead, or the single read already used.
    """
    if not results_path.is_file():
        msg = f"post-pass read refused: no default-run results ({results_path.name})"
        raise PostPassRefusedError(msg)
    res = json.loads(results_path.read_text())
    v = res.get("verdict", {})
    if not (v.get("gate1_pass") is True and v.get("gate2_pass") is True):
        msg = "post-pass read refused: results.json does not record a pass of gates 1 and 2"
        raise PostPassRefusedError(msg)
    if str(res.get("seal", {}).get("max_latest", "9999")) >= SEAL.isoformat():
        msg = "post-pass read refused: the default run's seal record is not clean"
        raise PostPassRefusedError(msg)
    if not builds_agree:
        msg = "post-pass read refused: gate 3 (both builds agree) not confirmed by the lead"
        raise PostPassRefusedError(msg)
    if out_path.exists():
        msg = f"post-pass read refused: the single read was already used ({out_path.name})"
        raise PostPassRefusedError(msg)


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date seen per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


# ------------------------------------------------------------------ price series


@dataclass(frozen=True, slots=True, kw_only=True)
class Series:
    """Daily same-contract log returns of one root on its own sessions (ascending)."""

    root: str
    days: tuple[date, ...]
    ret: FloatArray  # NaN on the first session and on a roll gap

    @property
    def level(self) -> FloatArray:
        """Back-adjusted log level: cumulative sum of the returns (a missing return = 0)."""
        return np.cumsum(np.nan_to_num(self.ret))


def treasury_series(tm: pd.DataFrame, root: str) -> Series:
    """Same-contract daily log returns of a Treasury root from the harness 15:00 marks."""
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date")
    if rows.empty:
        msg = f"no marks for {root}"
        raise ValueError(msg)
    ret = np.log(rows["mark_px"].to_numpy(dtype=float) / rows["prev_px"].to_numpy(dtype=float))
    return Series(root=root, days=tuple(rows["session_date"]), ret=ret)


_PX15_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date <= $end AND volume > 0
    AND hour(timezone('America/New_York', ts_event)) = 14
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""


def es_fronts(end: date) -> pd.Series:
    """ES front instrument per session (rolls_volume), filtered on the date inside the scan."""
    dset = ds.dataset(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", format="parquet")
    typ = dset.schema.field("session_date").type
    bound = pa.scalar(datetime.combine(end + timedelta(days=1), time(0)), type=typ)
    flt = (ds.field("session_date") < bound) & (ds.field("root") == "ES")
    df = dset.to_table(columns=["session_date", "front_id"], filter=flt).to_pandas()
    df = df.dropna(subset=["front_id"])
    days = list(pd.to_datetime(df["session_date"]).dt.date)
    guard("rolls_volume:ES", days, end)
    return pd.Series(df["front_id"].astype(np.int64).to_numpy(), index=days).sort_index()


def es_prices(end: date) -> pd.DataFrame:
    """15:00 New York price of every ES contract (year partitions up to ``end`` only)."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ES"
    files = [str(base / f"year={y}" / "*.parquet") for y in range(2010, end.year + 1)]
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        out = con.execute(_PX15_SQL, {"files": files, "end": end}).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    guard("ohlcv-1m:ES", out["session_date"], end)
    return out


def front_series(root: str, px: pd.DataFrame, front: pd.Series) -> Series:
    """Same-contract log returns: session t uses the front of t on t and on the previous session."""
    look = px.set_index(["session_date", "instrument_id"])["px"]
    look = look[~look.index.duplicated()]
    days = sorted(set(px["session_date"]) & set(front.index))
    ret = np.full(len(days), np.nan)
    for j in range(1, len(days)):
        c = int(front[days[j]])
        a = look.get((days[j - 1], c))
        b = look.get((days[j], c))
        if a is not None and b is not None and a > 0 and b > 0:
            ret[j] = math.log(b / a)
    return Series(root=root, days=tuple(days), ret=ret)


# ------------------------------------------------------------------ triggers (pure)


def lookback_sign(level: FloatArray, k: int) -> FloatArray:
    """sign(level[t] - level[t-k]); NaN for t < k. Uses values up to t only."""
    out = np.full(len(level), np.nan)
    if len(level) > k:
        out[k:] = np.sign(level[k:] - level[:-k])
    return out


def blend(level: FloatArray, lookbacks: Sequence[int]) -> FloatArray:
    """Mean of the lookback signs (NaN until the longest lookback is available)."""
    return np.mean(np.column_stack([lookback_sign(level, k) for k in lookbacks]), axis=1)


def cta_flips(s: FloatArray) -> tuple[IntArray, IntArray]:
    """Sessions where sign(S) differs from the previous session's; d = new sign (or sign of change).

    A move into or out of S = 0 counts as a change; then d = sign(S[t] - S[t-1]).
    """
    sg = np.sign(s)
    ok = np.isfinite(s[1:]) & np.isfinite(s[:-1])
    t = np.flatnonzero(ok & (sg[1:] != sg[:-1])) + 1
    d = np.where(sg[t] != 0, sg[t], np.sign(s[t] - s[t - 1]))
    return t.astype(np.int64), d.astype(np.int64)


def blend_flips(s: FloatArray) -> tuple[IntArray, IntArray]:
    """Sessions where sign(S) is non-zero and differs from the previous session's sign; d = sign."""
    sg = np.sign(s)
    ok = np.isfinite(s[1:]) & np.isfinite(s[:-1])
    t = np.flatnonzero(ok & (sg[1:] != 0) & (sg[1:] != sg[:-1])) + 1
    return t.astype(np.int64), sg[t].astype(np.int64)


def debounce(t: IntArray, d: IntArray, k: int) -> tuple[IntArray, IntArray]:
    """First in ``k``: keep a hit only if no other hit lies in the previous ``k - 1`` sessions.

    ``t`` are the session indices of the raw hits (ascending, unique); a run of hits closer than
    ``k`` sessions apart yields only its first hit.
    """
    if len(t) == 0:
        return t, d
    gap = np.diff(t, prepend=t[0] - k)
    keep = gap >= k
    return t[keep], d[keep]


def first_per_direction(t: IntArray, d: IntArray, k: int) -> tuple[IntArray, IntArray]:
    """``debounce`` applied to the +1 and -1 hits separately, merged in time order."""
    tu, du = debounce(t[d > 0], d[d > 0], k)
    td, dd = debounce(t[d < 0], d[d < 0], k)
    tt = np.r_[tu, td].astype(np.int64)
    o = np.argsort(tt, kind="stable")
    return tt[o], np.r_[du, dd].astype(np.int64)[o]


def donchian(level: FloatArray, n: int, k: int = 10) -> tuple[IntArray, IntArray]:
    """Level at or above the max (+1) / at or below the min (-1) of the previous ``n`` sessions."""
    m = len(level)
    if m <= n:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    win = np.lib.stride_tricks.sliding_window_view(level[:-1], n)  # rows end at t-1, t = n..m-1
    hi = win.max(axis=1)
    lo = win.min(axis=1)
    x = level[n:]
    up = x >= hi
    dn = x <= lo
    hit = up | dn
    t = np.flatnonzero(hit) + n
    d = np.where(up[hit], 1, -1)
    both = up[hit] & dn[hit]  # a flat window: no direction
    t, d = t[~both], d[~both]
    return first_per_direction(t.astype(np.int64), d.astype(np.int64), k)


def rv(ret: FloatArray, n: int = RV_N) -> FloatArray:
    """Standard deviation (ddof 1) of the last ``n`` daily returns (NaN until ``n`` are in).

    A missing return (roll gap) makes the window undefined.
    """
    out = np.full(len(ret), np.nan)
    if len(ret) >= n:
        win = np.lib.stride_tricks.sliding_window_view(ret, n)
        sd = win.std(axis=1, ddof=1)
        out[n - 1 :] = np.where(np.isfinite(win).all(axis=1), sd, np.nan)
    return out


def rv_crossings(
    v: FloatArray, window: int = RV_PCT_WINDOW, k: int = 20
) -> tuple[IntArray, IntArray]:
    """RV above the p80 of its previous ``window`` values (d = -1) / below the p20 (d = +1).

    The percentile at t uses the ``window`` values t-window..t-1 (all finite). A crossing needs the
    previous session to be on the other side of its own band. First in ``k`` per direction.
    """
    m = len(v)
    p80 = np.full(m, np.nan)
    p20 = np.full(m, np.nan)
    if m > window:
        win = np.lib.stride_tricks.sliding_window_view(v[:-1], window)
        full = np.isfinite(win).all(axis=1)
        p80[window:] = np.where(full, np.percentile(win, 80, axis=1), np.nan)
        p20[window:] = np.where(full, np.percentile(win, 20, axis=1), np.nan)
    with np.errstate(invalid="ignore"):
        above = v > p80
        below = v < p20
    ok = np.isfinite(v) & np.isfinite(p80)
    ok_prev = np.r_[False, ok[:-1]]
    up = np.flatnonzero(ok & ok_prev & above & ~np.r_[False, above[:-1]])
    dn = np.flatnonzero(ok & ok_prev & below & ~np.r_[False, below[:-1]])
    t = np.r_[up, dn].astype(np.int64)
    d = np.r_[np.full(len(up), -1), np.full(len(dn), 1)].astype(np.int64)
    o = np.argsort(t, kind="stable")
    return first_per_direction(t[o], d[o], k)


def volscale_hits(
    s: FloatArray, v: FloatArray, span: int = VOLSCALE_SPAN
) -> tuple[IntArray, IntArray]:
    """One root's vol-scaling hits: S unchanged and non-zero over ``span`` sessions, RV ratio band.

    d = -sign(S) when RV20 / RV20 ``span`` sessions earlier >= 1.25 (de-gross), +sign(S) when
    <= 0.8 (re-lever).
    """
    m = len(s)
    out_t: list[int] = []
    out_d: list[int] = []
    for t in range(span, m):
        w = s[t - span : t + 1]
        if not (np.isfinite(w).all() and w[0] != 0 and (w == w[0]).all()):
            continue
        if not (np.isfinite(v[t]) and np.isfinite(v[t - span]) and v[t - span] > 0):
            continue
        ratio = v[t] / v[t - span]
        if ratio >= VOLSCALE_HI:
            out_t.append(t)
            out_d.append(-int(np.sign(w[0])))
        elif ratio <= VOLSCALE_LO:
            out_t.append(t)
            out_d.append(int(np.sign(w[0])))
    return np.array(out_t, dtype=np.int64), np.array(out_d, dtype=np.int64)


type DatedEvents = tuple[list[date], IntArray]


def dated(series: Series, t: IntArray, d: IntArray) -> DatedEvents:
    """Session indices of a root's own calendar as dates."""
    return [series.days[i] for i in t.tolist()], d


def pooled_volscale(
    parts: Sequence[DatedEvents], master: Sequence[date], k: int = 10
) -> DatedEvents:
    """Pool the roots' hits by date, skip a date with opposite d, first in ``k`` master sessions."""
    by_day: dict[date, set[int]] = {}
    for days, d in parts:
        for day, di in zip(days, d.tolist(), strict=True):
            by_day.setdefault(day, set()).add(int(di))
    pos = {x: i for i, x in enumerate(master)}
    rows = sorted((pos[x], next(iter(s))) for x, s in by_day.items() if len(s) == 1 and x in pos)
    if not rows:
        return [], np.zeros(0, dtype=np.int64)
    t = np.array([r[0] for r in rows], dtype=np.int64)
    d = np.array([r[1] for r in rows], dtype=np.int64)
    t, d = debounce(t, d, k)  # pooled: any direction
    return [master[i] for i in t.tolist()], d


def build_triggers(series: Mapping[str, Series], master: Sequence[date]) -> dict[str, DatedEvents]:
    """The card's 12 triggers as (dates, d), each from its own root's sessions."""
    out: dict[str, DatedEvents] = {}
    s_cta = {r: blend(series[r].level, CTA_LOOKBACKS) for r in ("ZN", "ZB", "ZF", "ES")}
    for r in ("ZN", "ZB", "ZF", "ES"):
        out[f"{r.lower()}_cta_flip"] = dated(series[r], *cta_flips(s_cta[r]))
    out["zn_blend4_flip"] = dated(
        series["ZN"], *blend_flips(blend(series["ZN"].level, BLEND4_LOOKBACKS))
    )
    for r in ("ZN", "ES"):
        for n in (20, 55):
            out[f"{r.lower()}_donchian{n}"] = dated(series[r], *donchian(series[r].level, n))
    parts = [
        dated(series[r], *volscale_hits(s_cta[r], rv(series[r].ret))) for r in ("ZN", "ZB", "ZF")
    ]
    out["bond_volscale"] = pooled_volscale(parts, master)
    for r in ("ZN", "ES"):
        out[f"{r.lower()}_rv_cross"] = dated(series[r], *rv_crossings(rv(series[r].ret)))
    return {k: out[k] for k in TRIGGERS}


@dataclass(frozen=True, slots=True, kw_only=True)
class Events:
    """One trigger's events on the master calendar (ascending session index)."""

    d_idx: IntArray
    sign: IntArray


def to_master(ev: DatedEvents, pos: Mapping[date, int], first: int) -> tuple[Events, int]:
    """Map dated events to master sessions from index ``first`` on; count dates off the master."""
    days, d = ev
    keep_i: list[int] = []
    keep_d: list[int] = []
    dropped = 0
    for day, di in zip(days, d.tolist(), strict=True):
        i = pos.get(day)
        if i is None:
            dropped += 1
            continue
        if i >= first:
            keep_i.append(i)
            keep_d.append(int(di))
    o = np.argsort(keep_i, kind="stable")
    return Events(
        d_idx=np.asarray(keep_i, dtype=np.int64)[o], sign=np.asarray(keep_d, dtype=np.int64)[o]
    ), dropped


# ------------------------------------------------------------------ market, event cells


@dataclass(frozen=True, slots=True, kw_only=True)
class Ctx:
    """Master calendar arrays and per-instrument arrays (n sessions, I instruments, B bases)."""

    year: IntArray
    first: int  # first master session on or after 2011-06-01
    bases: Mapping[str, Any]  # frozen Base objects
    footprints: Sequence[tuple[int, int]]
    legs: FloatArray  # (I, B)
    inst_r: FloatArray  # (n, I) long unit return, NaN as 0
    inst_side: FloatArray  # (n, I)
    inst_roll: FloatArray  # (n, I)
    base_r: FloatArray  # (n, B)
    base_side: FloatArray
    base_roll: FloatArray
    treasury_inst: BoolArray  # (I,)

    @property
    def n(self) -> int:
        """Number of master sessions."""
        return len(self.year)


def make_ctx(
    bases: Mapping[str, Any], year: IntArray, first: int, footprints: Sequence[tuple[int, int]]
) -> Ctx:
    """Context from the frozen machine's base instruments."""
    legs = np.zeros((len(INSTRUMENTS), len(BASES)))
    for i, inst in enumerate(INSTRUMENTS):
        for b, f in F.INSTRUMENTS[inst]:
            legs[i, BASES.index(b)] = f
    base_r = np.column_stack([np.nan_to_num(bases[b].r) for b in BASES])
    base_side = np.column_stack([np.nan_to_num(bases[b].side) for b in BASES])
    base_roll = np.column_stack([np.nan_to_num(bases[b].roll_unit) for b in BASES])
    return Ctx(
        year=year,
        first=first,
        bases=bases,
        footprints=footprints,
        legs=legs,
        inst_r=base_r @ legs.T,
        inst_side=base_side @ np.abs(legs).T,
        inst_roll=base_roll @ np.abs(legs).T,
        base_r=base_r,
        base_side=base_side,
        base_roll=base_roll,
        treasury_inst=np.array([inst != "PACK" for inst in INSTRUMENTS]),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class EvCell:
    """Events of one (trigger, window) and their per-instrument unit-long figures (E, I)."""

    d_idx: IntArray
    sign: IntArray
    a: IntArray
    b: IntArray
    gross: FloatArray  # long unit, entry mark to exit mark
    cost: FloatArray  # standalone entry + exit + roll (frozen leg_stats)
    valid: BoolArray
    footprint: BoolArray  # (E,) overlaps the OPS-1 footprint


def event_cell(ev: Events, offsets: tuple[int, int], ctx: Ctx) -> EvCell:
    """Per-event, per-instrument gross, standalone cost and validity (frozen leg_stats)."""
    n = ctx.n
    d = ev.d_idx
    a, b = d + offsets[0], d + offsets[1]
    sp = F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=d,
        slot=np.full(len(d), -1, dtype=np.int64),
        ok=(a >= 0) & (b < n),
        entry_t=a * DAY + MARK_MIN,
        exit_t=b * DAY + MARK_MIN,
    )
    per_base = {bn: F.leg_stats(ctx.bases[bn], sp) for bn in BASES}
    e = len(d)
    gross = np.zeros((e, len(INSTRUMENTS)))
    cost = np.zeros((e, len(INSTRUMENTS)))
    valid = np.repeat(sp.ok[:, None], len(INSTRUMENTS), axis=1)
    for i, inst in enumerate(INSTRUMENTS):
        for bn, f in F.INSTRUMENTS[inst]:
            g, c, v = per_base[bn]
            gross[:, i] += f * np.nan_to_num(g)
            cost[:, i] += abs(f) * np.nan_to_num(c)
            valid[:, i] &= v
    fp = F.ops_excluded(sp, ctx.footprints) if len(ctx.footprints) else np.zeros(e, dtype=bool)
    return EvCell(
        d_idx=d, sign=ev.sign, a=a, b=b, gross=gross, cost=cost, valid=valid, footprint=fp
    )


def avg_position(cell: EvCell, include: BoolArray, n: int) -> FloatArray:
    """Position held over each session (n, I): average of d over the included open events.

    An event is open over session t when entry a < t <= exit b.
    """
    ni = include.shape[1]
    cnt = np.zeros((n + 2, ni))
    sm = np.zeros((n + 2, ni))
    inc = include.astype(float)
    lo = np.clip(cell.a + 1, 0, n + 1)
    hi = np.clip(cell.b + 1, 0, n + 1)
    np.add.at(cnt, lo, inc)
    np.add.at(cnt, hi, -inc)
    sgn = cell.sign[:, None].astype(float) * inc
    np.add.at(sm, lo, sgn)
    np.add.at(sm, hi, -sgn)
    c = np.cumsum(cnt, axis=0)[:n]
    s = np.cumsum(sm, axis=0)[:n]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0.5, s / np.where(c > 0.5, c, 1.0), 0.0)


def next_row(p: FloatArray) -> FloatArray:
    """Position held over the next session (the position after each mark); zeros last."""
    out = np.zeros_like(p)
    out[:-1] = p[1:]
    return out


def daily_pnl(p: FloatArray, r: FloatArray, side: FloatArray, roll: FloatArray) -> FloatArray:
    """Daily net of positions ``p`` held over each session: gross minus netted order cost.

    Gross of session t = p[t] x r[t]. Cost at the mark of t = |p[t+1] - p[t]| x side[t] plus the
    roll on the units carried across the mark (same sign on both sides).
    """
    pn = next_row(p)
    carried = np.where(p * pn > 0, np.minimum(np.abs(p), np.abs(pn)), 0.0)
    return p * r - (np.abs(pn - p) * side + carried * roll)


def daily_gross_cost(
    p: FloatArray, r: FloatArray, side: FloatArray, roll: FloatArray
) -> tuple[FloatArray, FloatArray]:
    """Gross and cost parts of ``daily_pnl``."""
    pn = next_row(p)
    carried = np.where(p * pn > 0, np.minimum(np.abs(p), np.abs(pn)), 0.0)
    return p * r, np.abs(pn - p) * side + carried * roll


# ------------------------------------------------------------------ training and selection


def nw_auto_cols(x: FloatArray) -> FloatArray:
    """Column-wise Newey-West t of the mean, lag floor(4 (m/100)^(2/9)) (= desk_cost.nw_t)."""
    m = x.shape[0]
    if m < 10:
        return np.full(x.shape[1], np.nan)
    lag = math.floor(4 * (m / 100) ** (2 / 9))
    mean = x.mean(0)
    e = x - mean
    s = (e * e).sum(0) / m
    for j in range(1, lag + 1):
        s = s + 2 * (1 - j / (lag + 1)) * (e[j:] * e[:-j]).sum(0) / m
    with np.errstate(invalid="ignore", divide="ignore"):
        t = mean / np.sqrt(s / m)
    return np.where(s > 0, t, np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class Held:
    """A cell held in one test year."""

    trigger: int
    window: str
    inst: int
    year: int
    sign: int
    t: float
    k: int
    sd: float
    weight: float

    @property
    def key(self) -> str:
        """Readable cell label."""
        return f"{TRIGGERS[self.trigger]}/{self.window}/{INSTRUMENTS[self.inst]}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Candidate:
    """Training statistics of the 12 instruments of one (trigger, window)."""

    sign: IntArray
    t: FloatArray
    k: IntArray
    sd: FloatArray
    eligible: BoolArray


def train_cell(cell: EvCell, ctx: Ctx, e: int) -> Candidate:
    """Walk-forward training on events that closed before session ``e`` (first of the test year)."""
    ni = len(INSTRUMENTS)
    inc = cell.valid & (cell.d_idx >= ctx.first)[:, None] & (cell.b < e)[:, None]
    k = inc.sum(0).astype(np.int64)
    dd = cell.sign[:, None] * cell.gross
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_dd = np.where(inc, dd, 0.0).sum(0) / k
    sign = np.where(np.nan_to_num(mean_dd) >= 0, 1, -1).astype(np.int64)
    net_ev = sign[None, :] * dd - cell.cost
    halves = np.zeros(ni, dtype=bool)
    sd = np.full(ni, np.nan)
    for i in range(ni):
        x = net_ev[inc[:, i], i]
        if len(x) < MIN_TRAIN:
            continue
        h = len(x) // 2
        halves[i] = float(x[:h].mean()) > 0 and float(x[h:].mean()) > 0
        sd[i] = float(x.std(ddof=1))
    t = np.full(ni, np.nan)
    cand = (k >= MIN_TRAIN) & halves
    if cand.any():
        sl = slice(ctx.first, e)
        p = avg_position(cell, inc, ctx.n)[sl] * sign[None, :]
        net = daily_pnl(p, ctx.inst_r[sl], ctx.inst_side[sl], ctx.inst_roll[sl])
        t[cand] = nw_auto_cols(net[:, cand])
    eligible = cand & np.isfinite(t) & (t >= T_MIN) & (sd > 0)
    return Candidate(sign=sign, t=t, k=k, sd=sd, eligible=eligible)


type CellMap = dict[tuple[int, str], EvCell]


def select_year(cells: CellMap, ctx: Ctx, y: int) -> list[Held]:
    """Per trigger the eligible cell with the highest training t; equal risk, one scale a year."""
    e = int(np.searchsorted(ctx.year, y))
    picks: list[Held] = []
    for ti in range(len(TRIGGERS)):
        best: Held | None = None
        for w in WINDOWS:
            c = train_cell(cells[ti, w], ctx, e)
            for i in np.flatnonzero(c.eligible).tolist():
                if best is None or c.t[i] > best.t:
                    best = Held(
                        trigger=ti,
                        window=w,
                        inst=i,
                        year=y,
                        sign=int(c.sign[i]),
                        t=float(c.t[i]),
                        k=int(c.k[i]),
                        sd=float(c.sd[i]),
                        weight=math.nan,
                    )
        if best is not None:
            picks.append(best)
    if not picks:
        return []
    r_y = min(h.sd / 1 for h in picks)  # frozen size_year with concurrency 1 (averaged cells)
    return [
        Held(
            trigger=h.trigger,
            window=h.window,
            inst=h.inst,
            year=h.year,
            sign=h.sign,
            t=h.t,
            k=h.k,
            sd=h.sd,
            weight=r_y / h.sd,
        )
        for h in picks
    ]


def test_include(cell: EvCell, ctx: Ctx, y: int, inst: int) -> BoolArray:
    """Events traded by a year-``y`` cell in instrument ``inst`` (one column)."""
    entry_year = ctx.year[np.clip(cell.a, 0, ctx.n - 1)]
    m = cell.valid[:, inst] & (entry_year == y) & (cell.d_idx >= ctx.first)
    if ctx.treasury_inst[inst]:
        m &= ~cell.footprint
    return m


def book_positions(cells: CellMap, ctx: Ctx, held: Iterable[Held]) -> FloatArray:
    """Signed units per base instrument held over each session (n, B)."""
    q = np.zeros((ctx.n, len(BASES)))
    for h in held:
        cell = cells[h.trigger, h.window]
        inc = np.zeros(cell.valid.shape, dtype=bool)
        inc[:, h.inst] = test_include(cell, ctx, h.year, h.inst)
        p = avg_position(cell, inc, ctx.n)[:, h.inst]
        q += (h.sign * h.weight) * p[:, None] * ctx.legs[h.inst][None, :]
    return q


def book_ledger(q: FloatArray, ctx: Ctx) -> tuple[FloatArray, FloatArray]:
    """Daily gross and netted cost of base positions (all cells net per base before cost)."""
    g, c = daily_gross_cost(q, ctx.base_r, ctx.base_side, ctx.base_roll)
    return g.sum(1), c.sum(1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run: cells held per test year and the daily books."""

    held: dict[int, list[Held]]
    gross: dict[str, FloatArray]
    cost: dict[str, FloatArray]

    def net(self, book: str = "full") -> FloatArray:
        """Daily net (bp per USD 3k DV01 unit) of a book."""
        return self.gross[book] - self.cost[book]


BOOKS: Final[dict[str, frozenset[str]]] = {
    "full": frozenset(),
    "ex_w1": frozenset({"W1"}),
}


def build_cells(events: Mapping[str, Events], ctx: Ctx) -> CellMap:
    """Every (trigger, window) event cell."""
    return {
        (ti, w): event_cell(events[name], WINDOWS[w], ctx)
        for ti, name in enumerate(TRIGGERS)
        for w in WINDOWS
    }


def run_machine(
    events: Mapping[str, Events],
    ctx: Ctx,
    years: Sequence[int],
    books: Mapping[str, frozenset[str]] = BOOKS,
) -> Machine:
    """Cells, walk-forward selection, sizes and the netted daily books."""
    cells = build_cells(events, ctx)
    held = {y: select_year(cells, ctx, y) for y in years}
    every = [h for hs in held.values() for h in hs]
    gross: dict[str, FloatArray] = {}
    cost: dict[str, FloatArray] = {}
    for book, drop in books.items():
        q = book_positions(cells, ctx, [h for h in every if h.window not in drop])
        gross[book], cost[book] = book_ledger(q, ctx)
    return Machine(held=held, gross=gross, cost=cost)


def shift_events(ev: Events, first: int, n: int, rng: np.random.Generator) -> Events:
    """Circular shift of the (date, d) sequence inside sessions first..n-1 by >= 250 sessions."""
    span = n - first
    off = int(rng.integers(MIN_SHIFT, span - MIN_SHIFT + 1))
    new = first + (ev.d_idx - first + off) % span
    o = np.argsort(new, kind="stable")
    return Events(d_idx=new[o].astype(np.int64), sign=ev.sign[o])


# ------------------------------------------------------------------ statistics


def fin(x: float) -> float | None:
    """Rounded finite float or None."""
    return round(float(x), 6) if math.isfinite(float(x)) else None


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series (frozen convention; 0 when flat)."""
    return float(F.sharpe(x))


def period_stats(net: FloatArray, year: IntArray, years: Sequence[int]) -> dict[str, Any]:
    """Daily-ledger statistics of the sessions in ``years`` (frozen conventions)."""
    m = np.isin(year, list(years))
    x = net[m]
    by_year = {int(y): float(net[year == y].sum()) for y in years}
    flat = float(x.std()) == 0.0
    t10 = 0.0 if flat else float(newey_west_t(x, F.BOOK_NW_LAG))
    ta = 0.0 if flat else float(desk_cost.nw_t(x))
    return {
        "years": [int(y) for y in years],
        "sessions": int(m.sum()),
        "active_sessions": int((x != 0).sum()),
        "sharpe": fin(sharpe(x)),
        "nw_t_lag10": fin(t10),
        "nw_t_auto": fin(ta),
        "mean_daily_net_bp": fin(float(x.mean())),
        "years_positive": int(sum(v > 0 for v in by_year.values())),
        "sharpe_by_year": {str(y): fin(sharpe(net[year == y])) for y in years},
    }


def pct_rank(values: FloatArray, x: float) -> float:
    """Share of ``values`` below ``x`` (ties half), in percent."""
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def periods_for(years: Sequence[int]) -> dict[str, list[int]]:
    """Each named period's years that are test years of this run."""
    out: dict[str, list[int]] = {}
    for name, ys in PERIODS.items():
        sel = [y for y in years if y in ys]
        if sel:
            out[name] = sel
    return out


def held_summary(mach: Machine) -> dict[str, Any]:
    """Cells held per year, W3 fade share, and how often each cell was held."""
    per_year = {
        str(y): [
            {
                "cell": h.key,
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_events": h.k,
                "relative_weight": round(h.weight, 4),
            }
            for h in hs
        ]
        for y, hs in mach.held.items()
    }
    every = [h for hs in mach.held.values() for h in hs]

    def fade_share(hs: Sequence[Held]) -> float | None:
        return fin(sum(h.window == "W3" and h.sign < 0 for h in hs) / len(hs)) if hs else None

    def top(xs: Iterable[str], k: int = 15) -> list[list[Any]]:
        return [[a, b] for a, b in Counter(xs).most_common(k)]

    out: dict[str, Any] = {
        "per_year": per_year,
        "n_cells_per_year": {y: len(v) for y, v in per_year.items()},
        "w3_fade_share_per_year": {str(y): fade_share(hs) for y, hs in mach.held.items()},
        "fade_share_per_year": {
            str(y): fin(sum(h.sign < 0 for h in hs) / len(hs)) if hs else None
            for y, hs in mach.held.items()
        },
    }
    for p, ys in PERIODS.items():
        sel = [h for h in every if h.year in ys]
        if not sel:
            continue
        out[p] = {
            "cell_years": len(sel),
            "w3_fade_share": fade_share(sel),
            "windows": top((h.window for h in sel), 3),
            "most_held_cells": top(f"{h.key} ({h.sign:+d})" for h in sel),
            "triggers": top((TRIGGERS[h.trigger] for h in sel), 12),
            "instruments": top((INSTRUMENTS[h.inst] for h in sel), 12),
        }
    return out


def fixed_cell(ev: Events, offsets: tuple[int, int], inst: str, direction: int, ctx: Ctx) -> Any:
    """A fixed cell (no selection): position = direction x d averaged; daily net, all events."""
    cell = event_cell(ev, offsets, ctx)
    i = INSTRUMENTS.index(inst)
    inc = np.zeros(cell.valid.shape, dtype=bool)
    m = cell.valid[:, i] & (cell.d_idx >= ctx.first)
    if ctx.treasury_inst[i]:
        m &= ~cell.footprint
    inc[:, i] = m
    p = direction * avg_position(cell, inc, ctx.n)[:, i]
    net = daily_pnl(p, ctx.inst_r[:, i], ctx.inst_side[:, i], ctx.inst_roll[:, i])
    ev_net = direction * cell.sign * cell.gross[:, i] - cell.cost[:, i]
    return net, ev_net, m, cell


def report_row(
    ev: Events, offsets: tuple[int, int], inst: str, direction: int, ctx: Ctx
) -> dict[str, Any]:
    """Declared report row: daily-book and per-event statistics by period (no gate)."""
    net, ev_net, m, cell = fixed_cell(ev, offsets, inst, direction, ctx)
    ey = ctx.year[np.clip(cell.a, 0, ctx.n - 1)]
    out: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        if p == "2025-2026":
            continue
        sel = m & np.isin(ey, ys)
        x = ev_net[sel]
        out[p] = {
            **{k: v for k, v in period_stats(net, ctx.year, ys).items() if k != "sharpe_by_year"},
            "events": int(sel.sum()),
            "mean_net_per_event_bp": fin(float(x.mean())) if len(x) else None,
            "per_event_nw_t_auto": fin(desk_cost.nw_t(x)) if len(x) >= 10 else None,
        }
    return out


def corr_and_sum(a: FloatArray, b: FloatArray) -> dict[str, Any]:
    """Pearson correlation of two daily nets and the equal-risk sum's Sharpe."""
    sa, sb = float(a.std(ddof=1)), float(b.std(ddof=1))
    corr = float(np.corrcoef(a, b)[0, 1]) if sa > 0 and sb > 0 else math.nan
    combo = (a / sa if sa > 0 else 0 * a) + (b / sb if sb > 0 else 0 * b)
    return {"daily_corr": fin(corr), "equal_risk_sum_sharpe": fin(sharpe(combo))}


# ------------------------------------------------------------------ loading


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs, the trigger events and the context of one run."""

    inp: Any
    ctx: Ctx
    events: dict[str, Events]
    dated: dict[str, DatedEvents]
    dropped: dict[str, int]
    series_info: dict[str, Any]


def load_all(cfg: RunConfig) -> Loaded:
    """Frozen inputs (marks, costs, OPS-1 footprint), the price series and the 12 triggers."""
    if code_hash(FROZEN_PATH) != FROZEN_SHA256:
        msg = f"frozen machine changed: {code_hash(FROZEN_PATH)}"
        raise RuntimeError(msg)
    fcfg = F.make_config(
        F.POSTPASS_YEARS if cfg.post_pass else tuple(range(2019, 2025)), post_pass=cfg.post_pass
    )
    inp = F.load_inputs(fcfg)
    tm = F.load_treasury_marks(fcfg)
    series = {r: treasury_series(tm, r) for r in ("ZN", "ZB", "ZF")}
    series["ES"] = front_series("ES", es_prices(cfg.data_end), es_fronts(cfg.data_end))
    cal = inp.cal
    trig = build_triggers(series, cal.days)
    first = int(np.searchsorted(np.array(cal.days, dtype=object), TRAIN_START))
    events: dict[str, Events] = {}
    dropped: dict[str, int] = {}
    for name, ev in trig.items():
        events[name], dropped[name] = to_master(ev, cal.pos, first)
    ctx = make_ctx(inp.bases, np.asarray(cal.year, dtype=np.int64), first, inp.footprints)
    info = {
        r: {
            "sessions": len(s.days),
            "first": s.days[0].isoformat(),
            "last": s.days[-1].isoformat(),
            "missing_returns": int(np.isnan(s.ret[1:]).sum()),
        }
        for r, s in series.items()
    }
    seal = seal_record()
    if max(seal.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    return Loaded(inp=inp, ctx=ctx, events=events, dated=trig, dropped=dropped, series_info=info)


def seal_record(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    """Latest loaded date of every source (this script, the frozen machine, screen U)."""
    out = {**LOADED, **{f"frozen:{k}": v for k, v in F.LOADED.items()}}
    if extra:
        out.update(extra)
    return out


def event_counts(ld: Loaded, years: Sequence[int]) -> dict[str, Any]:
    """Per-trigger master events per year, scout-window totals and the scout's counts."""
    cal_days = ld.inp.cal.days
    out: dict[str, Any] = {}
    for name, ev in ld.events.items():
        yrs = ld.ctx.year[ev.d_idx]
        dev = int(((yrs <= 2018) & (ev.d_idx >= ld.ctx.first)).sum())
        val = int(((yrs >= 2019) & (yrs <= 2024)).sum())
        out[name] = {
            "per_year": {str(y): int((yrs == y).sum()) for y in range(2011, max(years) + 1)},
            "up": int((ev.sign > 0).sum()),
            "down": int((ev.sign < 0).sum()),
            "2011-06..2018": dev,
            "2019-2024": val,
            "scout_2011-06..2018": SCOUT_COUNTS[name][0],
            "scout_2019-2024": SCOUT_COUNTS[name][1],
            "dropped_not_master_session": ld.dropped[name],
            "first_event": cal_days[int(ev.d_idx[0])].isoformat() if len(ev.d_idx) else "",
        }
    return out


# ------------------------------------------------------------------ comparison books


def clockwf1_book(inp: Any) -> FloatArray:
    """CLOCKWF-1's full daily book from the frozen machine, test years 2013-2024 (its default)."""
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=list(F.DEFAULT_YEARS),
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    return np.asarray(wf.net["full"], dtype=float)


def statewf1_book(inp: Any, end: date) -> tuple[FloatArray, dict[str, str]]:
    """STATEWF-1's daily book: screen U's machine (pinned) on the same frozen inputs, 2013-2024."""
    if code_hash(STATEWF_PATH) != STATEWF_SHA256:
        msg = f"screen U changed: {code_hash(STATEWF_PATH)}"
        raise RuntimeError(msg)
    sw = _load_module("run_b48u_for_b51p", STATEWF_PATH)
    year = np.asarray(inp.cal.year, dtype=np.int64)
    panel = sw.build_states(inp.cal.days, inp.bases, end)
    mkt = sw.make_market(inp.bases, year, inp.footprints)
    lab, dfn = sw.panel_labels(panel)
    mach = sw.run_machine(lab, dfn, mkt, list(sw.DEFAULT_YEARS))
    return np.asarray(mach.net, dtype=float), {f"b48u:{k}": v for k, v in sw.LOADED.items()}


def verdict(dec: Mapping[str, Any], pl_pct: float, cmp: Mapping[str, Any]) -> dict[str, Any]:
    """Gates 1 and 2 of the card (gate 3 is the lead's comparison of builds)."""
    g1 = {
        "sharpe_ge_0.7": (dec["sharpe"] or 0.0) >= PASS_SHARPE,
        "nw_t_ge_2": (dec["nw_t_lag10"] or 0.0) >= PASS_T,
        "years_positive_ge_4": dec["years_positive"] >= PASS_YEARS,
        "above_placebo_p95": pl_pct > PASS_PLACEBO_PCT,
    }
    cw, sw = cmp["clockwf1"]["daily_corr"], cmp["statewf1"]["daily_corr"]
    g2 = {
        "corr_clockwf1_lt_0.3": cw is not None and cw < PASS_CORR,
        "corr_statewf1_lt_0.3": sw is not None and sw < PASS_CORR,
        "equal_risk_sum_above_clockwf1": bool(cmp["clockwf1"]["equal_risk_sum_above_clockwf1"]),
    }
    return {
        "gate1": g1,
        "gate1_pass": all(g1.values()),
        "gate2": g2,
        "gate2_pass": all(g2.values()),
        "gate3": "both builds agree: judged by the lead against screen O",
        "pass_this_build": all(g1.values()) and all(g2.values()),
    }


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """One row per (sample, metric); finite values only, status ok."""
    rows: list[dict[str, Any]] = []
    for sample, period in (("development", DEVELOPMENT), ("validation", DECISION)):
        st = res["book"][period]
        metrics: list[tuple[str, Any, str]] = [
            ("sharpe", st["sharpe"], "ratio"),
            ("nw_t_lag10", st["nw_t_lag10"], "t"),
            ("nw_t_auto", st["nw_t_auto"], "t"),
            ("mean_daily_net_bp", st["mean_daily_net_bp"], "bp"),
            ("years_positive", st["years_positive"], "count"),
            ("placebo_percentile", res["placebo"][period]["percentile"], "pct"),
            ("placebo_p95_sharpe", res["placebo"][period]["p95"], "ratio"),
        ]
        if sample == "validation":
            cmp = res["comparison_2019_2024"]
            metrics += [
                ("corr_clockwf1_daily", cmp["clockwf1"]["daily_corr"], "ratio"),
                ("corr_statewf1_daily", cmp["statewf1"]["daily_corr"], "ratio"),
                (
                    "equal_risk_sum_clockwf1_sharpe",
                    cmp["clockwf1"]["equal_risk_sum_sharpe"],
                    "ratio",
                ),
                ("clockwf1_sharpe", cmp["clockwf1"]["sharpe"], "ratio"),
                ("gate1_pass", float(res["verdict"]["gate1_pass"]), "bool"),
                ("gate2_pass", float(res["verdict"]["gate2_pass"]), "bool"),
            ]
        for metric, value, unit in metrics:
            if value is None or not math.isfinite(float(value)):
                continue
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": round(float(value), 6),
                    "unit": unit,
                    "n_obs": int(st["sessions"]),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": f"L0 b51 screen P (Claude), {CARD} H1 {period}; see b51p/REPORT.md",
                }
            )
    return rows


# ------------------------------------------------------------------ the run


def declared_rows(ld: Loaded) -> dict[str, Any]:
    """The card's declared report rows (no gate)."""
    ctx = ld.ctx
    cta = [ld.events[k] for k in ("zn_cta_flip", "zb_cta_flip", "zf_cta_flip")]
    allv = np.concatenate([e.d_idx for e in cta])
    alls = np.concatenate([e.sign for e in cta])
    o = np.argsort(allv, kind="stable")
    pooled = Events(d_idx=allv[o], sign=alls[o])
    w23 = (WINDOWS["W2"][0], WINDOWS["W3"][1])
    out: dict[str, Any] = {
        "ctarev_pooled_triggers_1_3_W2W3_against_d": {
            inst: report_row(pooled, w23, inst, -1, ctx) for inst in ("ZN", "ZB")
        },
        "ctarev_own_root_W2W3_against_d": {
            "ZN": report_row(ld.events["zn_cta_flip"], w23, "ZN", -1, ctx),
            "ZB": report_row(ld.events["zb_cta_flip"], w23, "ZB", -1, ctx),
        },
        "trigger10_W3_ZN_with_d": report_row(
            ld.events["bond_volscale"], WINDOWS["W3"], "ZN", 1, ctx
        ),
    }
    out["note"] = (
        "fixed cells over every event from 2011-06 (no selection, no sizing); position = direction "
        "x d, overlapping events averaged; desk-v1 costs; the decision row is 2019-2024"
    )
    return out


def run_default(cfg: RunConfig, n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """The screen: real machine, placebo, comparisons, report rows; writes results and trials."""
    ld = load_all(cfg)
    ctx, years = ld.ctx, cfg.test_years
    mach = run_machine(ld.events, ctx, years)
    per = periods_for(years)
    book = {p: period_stats(mach.net(), ctx.year, ys) for p, ys in per.items()}
    pl: dict[str, list[float]] = {p: [] for p in per}
    for k in range(n_placebo):
        rng = np.random.default_rng(SEED + k)
        fake = {name: shift_events(ld.events[name], ctx.first, ctx.n, rng) for name in TRIGGERS}
        m = run_machine(fake, ctx, years, books={"full": frozenset()})
        for p, ys in per.items():
            pl[p].append(sharpe(m.net()[np.isin(ctx.year, ys)]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    placebo: dict[str, Any] = {"n": n_placebo, "seed": SEED, "min_shift_sessions": MIN_SHIFT}
    for p, ys in per.items():
        v = np.array(pl[p]) if pl[p] else np.zeros(1)
        placebo[p] = {
            "percentile": fin(pct_rank(v, sharpe(mach.net()[np.isin(ctx.year, ys)]))),
            "p50": fin(float(np.percentile(v, 50))),
            "p95": fin(float(np.percentile(v, 95))),
            "p99": fin(float(np.percentile(v, 99))),
        }
    dm = np.isin(ctx.year, PERIODS[DECISION])
    wf = clockwf1_book(ld.inp)
    sw, sw_loaded = statewf1_book(ld.inp, cfg.data_end)
    a = mach.net()[dm]
    cw_cmp = corr_and_sum(a, wf[dm])
    cw_cmp |= {
        "sharpe": fin(sharpe(wf[dm])),
        "equal_risk_sum_above_clockwf1": bool(
            (cw_cmp["equal_risk_sum_sharpe"] or -9.0) > sharpe(wf[dm])
        ),
    }
    sw_cmp = corr_and_sum(a, sw[dm]) | {"sharpe": fin(sharpe(sw[dm]))}
    three = (a / a.std(ddof=1)) + wf[dm] / wf[dm].std(ddof=1) + sw[dm] / sw[dm].std(ddof=1)
    cmp = {
        "sessions": int(dm.sum()),
        "rulewf1_sharpe": fin(sharpe(a)),
        "clockwf1": cw_cmp,
        "statewf1": sw_cmp,
        "clockwf1_vs_statewf1_corr": fin(float(np.corrcoef(wf[dm], sw[dm])[0, 1])),
        "equal_risk_sum_of_three_sharpe": fin(sharpe(three)),
    }
    seal = seal_record(sw_loaded)
    max_latest = max(seal.values())
    if max_latest >= SEAL.isoformat():
        msg = f"seal breached: {max_latest}"
        raise SealError(msg)
    gross_dec = float(mach.gross["full"][dm].sum())
    res: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "code_sha256": code_hash(Path(__file__)),
        "frozen_sha256": FROZEN_SHA256,
        "statewf1_screen_u_sha256": STATEWF_SHA256,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "train_start": TRAIN_START.isoformat(),
            "post_pass_read": cfg.post_pass,
            "windows": {k: list(v) for k, v in WINDOWS.items()},
            "t_min": T_MIN,
            "min_train_events": MIN_TRAIN,
            "book_nw_lag": F.BOOK_NW_LAG,
        },
        "seal": {
            "latest_date_loaded": seal,
            "max_latest": max_latest,
            "first_unreadable": SEAL.isoformat(),
        },
        "data": {
            "master_sessions": ctx.n,
            "first_session": ld.inp.cal.days[0].isoformat(),
            "last_session": ld.inp.cal.days[-1].isoformat(),
            "first_training_session": ld.inp.cal.days[ctx.first].isoformat(),
            "cells": len(TRIGGERS) * len(WINDOWS) * len(INSTRUMENTS),
            "ops1_operations": ld.inp.n_ops,
            "price_series": ld.series_info,
        },
        "events": event_counts(ld, years),
        "book": book,
        "book_ex_w1": {p: period_stats(mach.net("ex_w1"), ctx.year, ys) for p, ys in per.items()},
        "gross_2019_2024": {
            "gross_sharpe": fin(sharpe(mach.gross["full"][dm])),
            "gross_sum_bp": fin(gross_dec),
            "cost_sum_bp": fin(float(mach.cost["full"][dm].sum())),
        },
        "held": held_summary(mach),
        "placebo": placebo,
        "comparison_2019_2024": cmp,
        "declared_rows": declared_rows(ld),
    }
    res["verdict"] = verdict(book[DECISION], placebo[DECISION]["percentile"] or 0.0, cmp)
    (HERE / OUT_RESULTS).write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res, res["code_sha256"])
    (HERE / OUT_TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return res


def run_post_pass(cfg: RunConfig) -> dict[str, Any]:
    """The card's single frozen read of 2025-2026 (never run by this screen)."""
    ld = load_all(cfg)
    mach = run_machine(ld.events, ld.ctx, cfg.test_years)
    per = periods_for(cfg.test_years)
    res = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "code_sha256": code_hash(Path(__file__)),
        "config": {"test_years": list(cfg.test_years), "data_end": cfg.data_end.isoformat()},
        "seal": {"latest_date_loaded": seal_record()},
        "book": {p: period_stats(mach.net(), ld.ctx.year, ys) for p, ys in per.items()},
        "book_ex_w1": {
            p: period_stats(mach.net("ex_w1"), ld.ctx.year, ys) for p, ys in per.items()
        },
        "held": held_summary(mach),
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (HERE / OUT_POSTPASS).write_text(json.dumps(res, indent=1, default=str) + "\n")
    return res


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo``, ``--post-pass-read`` (refused unless a pass is recorded)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument("--post-pass-read", action="store_true", help="single read of 2025-2026")
    ap.add_argument("--confirm-builds-agree", action="store_true", help="gate 3, by the lead")
    args = ap.parse_args(argv)
    if args.post_pass_read:
        check_post_pass_allowed(
            HERE / OUT_RESULTS, HERE / OUT_POSTPASS, builds_agree=args.confirm_builds_agree
        )
        res = run_post_pass(make_config(None, post_pass=True))
        print(json.dumps(res["book"], indent=1))
        return 0
    res = run_default(make_config(None, post_pass=False), args.placebo)
    show = {
        "book": res["book"],
        "book_ex_w1": {p: res["book_ex_w1"][p]["sharpe"] for p in res["book_ex_w1"]},
        "placebo": res["placebo"],
        "comparison": res["comparison_2019_2024"],
        "verdict": res["verdict"],
        "n_cells_per_year": res["held"]["n_cells_per_year"],
        "max_latest": res["seal"]["max_latest"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
