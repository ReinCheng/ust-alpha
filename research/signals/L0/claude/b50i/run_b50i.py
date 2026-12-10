"""L0 batch 50 screen I: FEDALIGN-1 (follow speeches aligned with the Chair, fade the others).

Binding text: ``research/signals/L0/batch_2026-12-10_b50_advisers2.md`` (card FEDALIGN-1 and its
common rules) and the common rules of ``batch_2026-12-08_b31_clocks.md``; text extraction as rule
T2 of ``claude/b46m/REPORT.md``. Where the text is silent the numbered ``RULINGS`` decide (written
into ``REPORT.md`` before any return was computed). Run from the repository root::

    uv run --locked python research/signals/L0/claude/b50i/run_b50i.py --signals   # no price
    uv run --locked python research/signals/L0/claude/b50i/run_b50i.py             # full screen

Default: every input is cut at 2024-12-31 (development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024) and the CLOCKWF-1 2019-2024 book is rebuilt with the frozen machine.
``--post-pass-read`` is the card's single later read (Claude only): it is refused unless
``results.json`` records an H1 pass, loads through 2026-11-30 and reports 2025-01-01..2026-11-30
only. Outputs are aggregates (no price level, no trade ledger, no cost parameter).
"""

import argparse
import csv
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from bs4 import BeautifulSoup
from sklearn.feature_extraction.text import TfidfVectorizer

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
CARD: Final = "FEDALIGN-1"
BUILD: Final = "b50i"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1"
OUT_DEFAULT: Final = "results.json"
OUT_SIGNALS: Final = "signals.json"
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

# Gates (PROCESS section 1; batch 16 admission; batch 31 recent rule)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
DAYS_PER_YEAR: Final = 252.0

# Speech items
ITEM_ROLES: Final = frozenset({"Governor", "Vice Chair", "Vice Chair for Supervision"})
CHAIR: Final = "Chair"
SPEECH_CSV: Final = DATA_DIR / "speeches" / "fed_board_speeches.csv"
PAGES: Final = DATA_DIR / "speeches" / "raw" / "pages"
MIN_TEXT: Final = 200
T0_FIRST: Final = 8 * 60
T0_LAST: Final = 14 * 60 + 30
EXCL_BEFORE: Final = 10
EXCL_AFTER: Final = 35
LOOKBACK: Final = 40

# Prices
MOVE_PRE: Final = 5  # dR from t0 - 5m
MOVE_POST: Final = 30  # to t0 + 30m
ENTRY_MIN: Final = 31  # entry at t0 + 31m
STALE_MIN: Final = 60
MARK_MIN: Final = 15 * 60
PACK_N: Final = 4
STIR_SWITCH: Final = marks.STIR_SWITCH
HOLD_H1: Final = 3
TRADED: Final = ("ZT", "ZN")
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per order
POINT_USD: Final[dict[str, float]] = {"ZT": 2000.0, "ZN": 1000.0}
TICK: Final[dict[str, float]] = {"ZT": 1 / 256, "ZN": 1 / 64}
ZT_OLD_TICK: Final = 1 / 128
ZT_TICK_CHANGE: Final = date(2019, 1, 14)  # first 1/256-only ZT price in the panel
FEE_USD_SIDE: Final = 1.25

ARMS: Final = ("H1", "S1", "S2", "S3")
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

RULINGS: Final = (
    "R1 Seal. Nothing dated 2025-01-01 or later is read. The speech CSV is streamed row by row and "
    "rows dated after the last readable date are dropped before any frame is built; a speech page "
    "is opened only through body_text(), which refuses an item dated after that date. Parquet and "
    "calendar inputs are cut on their dates at read time (the GSW curve before any DV01). Every "
    "input passes guard(); results.json records the latest date loaded per input and the run "
    "fails if any is 2025-01-01 or later.",
    "R2 Corpus and text. Text = the article body of the item's page (b46m rule T2: the <p> "
    "paragraphs of div col-xs-12 col-sm-8 col-md-8 inside id=article, stopping at a References, "
    "Footnotes or Notes heading, skipping 'Return to text' paragraphs), joined by spaces. A page "
    "with under 200 characters of body (or a row without a url) has no text. The TF-IDF corpus is "
    "every Board item with text (every role: Chair, Vice Chairs, Governors, staff).",
    "R3 TF-IDF. sklearn TfidfVectorizer(ngram_range=(1, 2), stop_words='english', "
    "sublinear_tf=True; defaults otherwise: lowercase, l2 norm, smoothed idf, min_df 1). For an "
    "item of calendar year Y the vectorizer is fitted on the corpus items dated before Y-01-01 "
    "only. The corpus starts in 2010, so 2010 items have no vectorizer and no score. a = cosine "
    "of the item's and the reference's l2-normalised vectors (the dot product).",
    "R4 Chair reference. The latest corpus item with role Chair whose release time ts_utc is "
    "strictly before the item's ts_utc, whoever held the Chair then (after a change of Chair the "
    "outgoing Chair's last text stays the reference until the new Chair's first Chair item). No "
    "other filter applies to the reference (blackout, clock, prerecorded are item filters).",
    "R5 Items. Board speech or testimony dated within the run, role Governor, Vice Chair or Vice "
    "Chair for Supervision; time usable = time_usable True and time_source = pdf (the cover "
    "time; feed-only clocks often record the posting time, as SPK-1 and b46m T6); not "
    "prerecorded; not in_blackout; t0 = time_et (New York) with 08:00 <= t0 <= 14:30; no release "
    "with its time in [t0 - 10m, t0 + 35m] among: BLS 08:30 releases "
    "(us_bls_0830_2009_2026.csv), the 10:00 releases (us_1000_rule_releases.csv, any rule "
    "status), FOMC minutes (fomc_dates.csv kind minutes, 14:00) and every FOMC statement "
    "(fomc_events.csv, scheduled or not, at statement_et). Other 14:00 releases (Beige Book, "
    "Treasury statement) and auctions are not held in the calendars and are not excluded.",
    "R6 Aligned. Scored items = items (R5) with a score a (R3, R4). An item is aligned when a > "
    "the median a of the previous 40 scored items with ts_utc strictly before its own; with fewer "
    "than 40 such items it has no flag and does not trade. Equal times are not 'previous'.",
    "R7 Move. Pack = the first four quarterly contracts by forward_position in the STIR strip "
    "(features stir_strip) of the latest trade date strictly before the item date, skipping a "
    "contract whose last_trade_date is on or before the item date; GE through 2022-06-06 "
    "(marks.STIR_SWITCH), SR3 after. Price at T = close of the last 1-minute bar (norm "
    "ohlcv-1m, labelled by start) ending at or before T (start <= T - 1m), same New York date "
    "as the session, starting at or after T - 60m; else missing. dR (bp) = mean over the four "
    "legs of -(P(t0+30m) - P(t0-5m)) x 100 (rate = 100 - price); all four legs required. No bar "
    "ending after t0 + 30m is read by the signal (asserted).",
    "R8 Size. The item trades only if |dR| >= the median |dR| of the previous 40 items (R5) with "
    "a dR and ts_utc strictly before its own (fewer than 40: no trade) and dR != 0.",
    "R9 Direction. d = sign(dR) if aligned else -sign(dR). d = +1: 2s10s flattener, short ZT and "
    "long ZN; d = -1: steepener, long ZT and short ZN; USD 3k DV01 per leg (DV01-neutral).",
    "R10 Calendar and marks. Master sessions = sessions with a ZN 15:00 mark (harness "
    "marks.treasury_marks: close of the last 1-minute bar starting 14:00-14:59 New York of the "
    "panel front). The item date must be a master session with a ZT mark. Each leg trades the "
    "panel front of the item session (the contract of that session's 15:00 mark). Entry = close of "
    "the last rates_1m panel bar of that contract ending at or before t0 + 31m (the bar starting "
    "t0 + 30m), not older than 60 minutes; missing: listed, not traded.",
    "R11 Exit. H1, S1, S2: the 15:00 mark of the third master session after the item session. "
    "S3: the 15:00 mark of the item session; S3 trades only items with t0 + 31m < 15:00 (t0 <= "
    "14:28), so the entry precedes the mark. In H1 an entry at or after 15:00 is first marked on "
    "the next session.",
    "R12 P&L. Leg P&L = side x (mark - previous price) x 100 / dv01_bp, dv01_bp = RISK-1 DV01 "
    "of the item session (harness column), price bp per yield bp; yield bp per USD 3k DV01 per "
    "leg, a trade's gross = the sum of its two legs (flattener gross = the fall of the ZT-ZN "
    "yield spread change in bp). Marked to market at every 15:00 mark. No trade across a roll: a "
    "leg whose contract rolls out (roll_out) before its exit mark, or lacks a mark, voids the "
    "trade (counted). A trade whose exit is after the data end is dropped (seal).",
    "R13 Costs. desk-v1 round trip per leg at USD 3k DV01 (ustalpha.eval.desk_cost, never "
    "printed); a trade pays ZT + ZN. Stress (one tick): one tick plus USD 1.25 per contract per "
    "side on each leg instead of desk-v1, converted with the entry DV01; ticks ZT 1/128 point "
    "before 2019-01-14 and 1/256 from then (first 1/256-only ZT price in the panel), ZN 1/64.",
    "R14 Daily series. MTM pieces on mark sessions; half the round trip at the first mark, half at "
    "the exit mark. A trade belongs to the window of its item session; a window's daily series "
    "covers its master sessions plus its trades' exit sessions; flat = 0. Floored t = mean / "
    "max(iid SE, Newey-West lag 10 SE, lag 21 SE) of the daily net.",
    "R15 L0 (development): floored t >= 2.0; net per trade > 0 in 2 of the 3 sub-periods "
    "(2010-06-07..2012, 2013-15, 2016-18); gross >= 3x the round trip (mean gross / mean desk-v1 "
    "round trip per trade); validation MDE = 2.0 x sd(net per trade) / sqrt(4 x development "
    "trades a year) <= development mean net; at least 100 development trades (batch 31).",
    "R16 Admission (batch 16 + batch 31): development and validation net per trade > 0; "
    "development floored t >= 1; daily mean without the five best days > 0 in both; the largest "
    "calendar year <= 40% of development net and <= 60% of validation net; daily correlation with "
    "the EOM-1 proxy (long ZN, harness 15:00-to-15:00 return, on the last three master sessions of "
    "each month) < 0.3 on pooled development + validation sessions; and recent net per trade > 0.",
    "R17 CLOCKWF-1. Its 2019-2024 full-book daily net is rebuilt with the frozen "
    "b42_recon/clockwf1_frozen.py (sha256 asserted; make_config(test years 2019-2024), "
    "load_inputs, run_machine with the primary lag). Correlation = Pearson of the two daily nets "
    "on the CLOCKWF-1 sessions (this card 0 where flat). A pass needs < 0.3.",
    "R18 Holm within the card over H1, S1, S2, S3 per window (two-sided normal p of the floored "
    "t). The card passes this build only if H1 passes L0, admission, recent net > 0 and the "
    "CLOCKWF-1 correlation; a secondary never passes the card.",
    "R19 Post-pass read. --post-pass-read is refused unless results.json records an H1 pass. It "
    "loads every input through 2026-11-30 (the TF-IDF and the 40-item histories use all earlier "
    "items) and reports 2025-01-01..2026-11-30 only. Not run by this build.",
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
    """Refuse the post-pass read unless ``results_path`` records an H1 pass (ruling R19)."""
    if not results_path.exists():
        msg = "post-pass read refused: no results.json"
        raise PostPassRefusedError(msg)
    res = json.loads(results_path.read_text())
    h1 = res.get("card", {}).get("arms", {}).get("H1", {})
    if res.get("post_pass_read") is not False or h1.get("all_gates_pass") is not True:
        msg = "post-pass read refused: results.json records no H1 pass"
        raise PostPassRefusedError(msg)


# ------------------------------------------------------------------ speeches


def read_speech_table(end: date, path: Path = SPEECH_CSV) -> pd.DataFrame:
    """Speech rows dated on or before ``end`` (streamed; later rows never enter a frame)."""
    with path.open(encoding="utf-8", newline="") as src:
        first = src.readline()
        if not first.startswith("# source"):
            msg = f"{path.name}: expected a '# source' first line"
            raise ValueError(msg)
        rows = [r for r in csv.DictReader(src) if date.fromisoformat(r["date"]) <= end]
    df = pd.DataFrame(rows)
    guard("speeches", df["date"], end)
    for c in ("time_usable", "prerecorded", "in_blackout"):
        df[c] = df[c].eq("True")
    df["date"] = [date.fromisoformat(x) for x in df["date"]]
    df["ts"] = pd.to_datetime(df["ts_utc"], utc=True)
    local = df["ts"].dt.tz_convert(NY)
    df["t0"] = (local.dt.hour * 60 + local.dt.minute).astype(np.int64)
    if (local.dt.date != df["date"]).any():
        msg = "a release time falls on another New York date than its row"
        raise ValueError(msg)
    return df.sort_values(["ts", "url"], kind="stable").reset_index(drop=True)


def page_path(url: str) -> Path:
    """Local page of a Board url (``/newsevents/<kind>/<file>``)."""
    parts = url.strip("/").split("/")
    return Path(PAGES) / parts[-2] / parts[-1]


def body_text(path: Path, day: date, end: date) -> str:
    """Article body of one Board page (b46m rule T2); refuses an item dated after ``end``."""
    if day > end:
        msg = f"{path.name}: item dated {day} after the last readable date {end}"
        raise SealError(msg)
    soup = BeautifulSoup(path.read_bytes(), "lxml")
    art = soup.find(id="article")
    if art is None:
        return ""
    bodies = art.find_all("div", class_="col-xs-12 col-sm-8 col-md-8")
    if not bodies:
        return ""
    out: list[str] = []
    for el in bodies[-1].find_all(["p", "h2", "h3", "h4", "h5"]):
        t = " ".join(el.get_text(" ").split())
        if t.lower().rstrip(":") in {"references", "footnotes", "notes"}:
            break
        if el.name != "p" or not t or "return to text" in t.lower():
            continue
        out.append(t)
    return " ".join(out)


def attach_texts(df: pd.DataFrame, end: date) -> pd.DataFrame:
    """Add ``text`` ('' when missing or under 200 characters; ruling R2)."""
    texts: list[str] = []
    for url, day in zip(df["url"], df["date"], strict=True):
        if not isinstance(url, str) or not url:
            texts.append("")
            continue
        t = body_text(page_path(url), day, end)
        texts.append(t if len(t) >= MIN_TEXT else "")
    return df.assign(text=texts)


def fit_vectorizer(texts: Sequence[str]) -> TfidfVectorizer:
    """The card's TF-IDF (ruling R3)."""
    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    vec.fit(list(texts))
    return vec


def corpus_mask(days: Sequence[date], has_text: Sequence[bool], year: int) -> BoolArray:
    """Corpus rows usable for items of ``year``: text and dated before ``year``-01-01."""
    return np.array(
        [bool(t) and d < date(year, 1, 1) for d, t in zip(days, has_text, strict=True)], dtype=bool
    )


def chair_reference(item_ts: Sequence[pd.Timestamp], chair_ts: Sequence[pd.Timestamp]) -> IntArray:
    """Index into ``chair_ts`` (ascending) of the latest time strictly before each item; -1 none."""
    c = np.array([pd.Timestamp(x).value for x in chair_ts], dtype=np.int64)
    if len(c) and np.any(np.diff(c) < 0):
        msg = "chair times must be ascending"
        raise ValueError(msg)
    it = np.array([pd.Timestamp(x).value for x in item_ts], dtype=np.int64)
    return (np.searchsorted(c, it, side="left") - 1).astype(np.int64)


def alignment_scores(df: pd.DataFrame, items: BoolArray) -> tuple[FloatArray, IntArray]:
    """Cosine a per row (NaN unless an item with text, a vectorizer and a Chair reference).

    Returns ``(a, ref_row)`` with ``ref_row`` the row index of the Chair reference (-1 none).
    """
    has_text = (df["text"].str.len() > 0).to_numpy()
    chair_rows = np.flatnonzero(df["role"].eq(CHAIR).to_numpy() & has_text)
    ref_pos = chair_reference(list(df["ts"]), list(df["ts"].iloc[chair_rows]))
    ref_row = np.where(ref_pos >= 0, chair_rows[np.maximum(ref_pos, 0)], -1).astype(np.int64)
    a = np.full(len(df), np.nan)
    years = np.array([d.year for d in df["date"]])
    for y in sorted(set(years[items & has_text].tolist())):
        mask = corpus_mask(list(df["date"]), list(has_text), y)
        if not mask.any():
            continue
        vec = fit_vectorizer(df["text"].to_numpy()[mask].tolist())
        rows = np.flatnonzero(items & has_text & (years == y) & (ref_row >= 0))
        if len(rows) == 0:
            continue
        xi = vec.transform(df["text"].to_numpy()[rows].tolist())
        xr = vec.transform(df["text"].to_numpy()[ref_row[rows]].tolist())
        a[rows] = np.asarray(xi.multiply(xr).sum(axis=1)).ravel()
    return a, ref_row


def prior_median(ts: Sequence[pd.Timestamp], values: FloatArray, n: int = LOOKBACK) -> FloatArray:
    """Median of the last ``n`` finite values with time strictly before each row (NaN if < n).

    Rows must be in ascending time order.
    """
    t = np.array([pd.Timestamp(x).value for x in ts], dtype=np.int64)
    if np.any(np.diff(t) < 0):
        msg = "rows must be in ascending time order"
        raise ValueError(msg)
    ok = np.isfinite(values)
    vt, vv = t[ok], values[ok]
    out = np.full(len(values), np.nan)
    for k in range(len(values)):
        m = int(np.searchsorted(vt, t[k], side="left"))
        if m >= n:
            out[k] = float(np.median(vv[m - n : m]))
    return out


def _hhmm(text: str) -> int:
    h, m = (int(x) for x in str(text).strip().split(":")[:2])
    return h * 60 + m


def _read_rows(path: Path, date_col: str, end: date) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as src:
        rows = [r for r in csv.DictReader(src) if date.fromisoformat(r[date_col]) <= end]
    guard(f"calendar:{path.name}", [r[date_col] for r in rows], end)
    return rows


def release_minutes(end: date) -> dict[date, list[int]]:
    """Release minutes (New York) per date from the calendars named in ruling R5."""
    ev, cal = REPO_ROOT / "configs" / "events", REPO_ROOT / "configs" / "calendars"
    out: dict[date, list[int]] = {}
    for f in ("us_bls_0830_2009_2026.csv", "us_1000_rule_releases.csv"):
        for r in _read_rows(ev / f, "date", end):
            out.setdefault(date.fromisoformat(r["date"]), []).append(_hhmm(r["time_et"]))
    for r in _read_rows(cal / "fomc_events.csv", "date", end):
        out.setdefault(date.fromisoformat(r["date"]), []).append(_hhmm(r["statement_et"]))
    for r in _read_rows(cal / "fomc_dates.csv", "date", end):
        if r["kind"] == "minutes":
            out.setdefault(date.fromisoformat(r["date"]), []).append(14 * 60)
    return out


def release_conflict(day: date, t0: int, rel: Mapping[date, Sequence[int]]) -> bool:
    """A held release in [t0 - 10m, t0 + 35m] (ruling R5)."""
    return any(t0 - EXCL_BEFORE <= r <= t0 + EXCL_AFTER for r in rel.get(day, ()))


def item_filter(
    df: pd.DataFrame, rel: Mapping[date, Sequence[int]]
) -> tuple[BoolArray, dict[str, int]]:
    """Item mask (ruling R5) and the count removed at each step, in order."""
    steps: list[tuple[str, BoolArray]] = [
        ("role", df["role"].isin(ITEM_ROLES).to_numpy()),
        ("time_not_usable_or_feed", (df["time_usable"] & df["time_source"].eq("pdf")).to_numpy()),
        ("prerecorded", (~df["prerecorded"]).to_numpy()),
        ("blackout", (~df["in_blackout"]).to_numpy()),
        ("outside_0800_1430", df["t0"].between(T0_FIRST, T0_LAST).to_numpy()),
        (
            "release_in_window",
            np.array(
                [
                    not release_conflict(d, int(t), rel)
                    for d, t in zip(df["date"], df["t0"], strict=True)
                ],
                dtype=bool,
            ),
        ),
    ]
    keep = np.ones(len(df), dtype=bool)
    counts: dict[str, int] = {}
    for name, m in steps:
        counts[name] = int((keep & ~m).sum())
        keep &= m
    counts["items"] = int(keep.sum())
    return keep, counts


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """Item table with scores and flags (no price)."""

    frame: pd.DataFrame
    filter_counts: dict[str, int]
    loaded_rows: int


def build_signals(cfg: Config) -> Signals:
    """Speech items, Chair references, alignment and the aligned flag (rulings R2-R6)."""
    df = attach_texts(read_speech_table(cfg.end), cfg.end)
    rel = release_minutes(cfg.end)
    items, counts = item_filter(df, rel)
    a, ref_row = alignment_scores(df, items)
    it = df.loc[items].copy()
    it["a"] = a[items]
    it["ref_row"] = ref_row[items]
    it["ref_lag_days"] = [
        (ts - df["ts"].iloc[r]).total_seconds() / 86400.0 if r >= 0 else math.nan
        for ts, r in zip(it["ts"], it["ref_row"], strict=True)
    ]
    it["ref_speaker"] = [df["speaker"].iloc[r] if r >= 0 else "" for r in it["ref_row"]]
    it["a_med"] = prior_median(list(it["ts"]), it["a"].to_numpy(dtype=float))
    it["aligned"] = np.where(
        np.isfinite(it["a_med"]) & np.isfinite(it["a"]), it["a"] > it["a_med"], np.nan
    )
    counts["no_text"] = int((it["text"].str.len() == 0).sum())
    counts["no_vectorizer_2010"] = int(
        ((it["text"].str.len() > 0) & np.array([d.year == 2010 for d in it["date"]])).sum()
    )
    counts["no_chair_reference"] = int((it["ref_row"] < 0).sum())
    counts["scored"] = int(np.isfinite(it["a"]).sum())
    counts["flagged"] = int(it["aligned"].notna().sum())
    return Signals(frame=it.reset_index(drop=True), filter_counts=counts, loaded_rows=len(df))


def signal_summary(sig: Signals, windows: Mapping[str, tuple[date, date]]) -> dict[str, Any]:
    """Counts and alignment distribution per window (no price)."""
    f = sig.frame
    out: dict[str, Any] = {"filters": sig.filter_counts, "rows_loaded": sig.loaded_rows}
    for w, (lo, hi) in windows.items():
        s = f.loc[[lo <= d <= hi for d in f["date"]]]
        sc = s.loc[np.isfinite(s["a"])]
        out[w] = {
            "items": len(s),
            "scored": len(sc),
            "flagged": int(s["aligned"].notna().sum()),
            "aligned": int(s["aligned"].eq(1.0).sum()),
            "mean_a": r4(float(sc["a"].mean())) if len(sc) else math.nan,
            "sd_a": r4(float(sc["a"].std(ddof=1))) if len(sc) > 1 else math.nan,
            "median_ref_lag_days": r4(float(sc["ref_lag_days"].median())) if len(sc) else math.nan,
        }
    by_role = {
        role: r4(float(g.loc[np.isfinite(g["a"]), "a"].mean()))
        for role, g in f.groupby("role", sort=True)
    }
    out["mean_a_by_role"] = by_role
    return out


# ------------------------------------------------------------------ calendar and marks


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Master sessions (ZN 15:00 marks), ascending."""

    days: tuple[date, ...]
    pos: dict[date, int] = field(repr=False)
    month_rank: IntArray  # 0 = last session of its month

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)


def make_calendar(days: Sequence[date]) -> Calendar:
    """Calendar with month-end ranks from ascending unique dates."""
    ds = tuple(days)
    if any(b <= a for a, b in itertools.pairwise(ds)):
        msg = "sessions must be ascending and unique"
        raise ValueError(msg)
    month = np.array([d.year * 12 + d.month for d in ds], dtype=np.int64)
    rank = np.zeros(len(ds), dtype=np.int64)
    for i in range(len(ds) - 2, -1, -1):
        rank[i] = rank[i + 1] + 1 if month[i] == month[i + 1] else 0
    return Calendar(days=ds, pos={d: i for i, d in enumerate(ds)}, month_rank=rank)


@dataclass(frozen=True, slots=True, kw_only=True)
class RootMarks:
    """One root's 15:00 marks on the master calendar (NaN / -1 where absent)."""

    root: str
    has: BoolArray
    inst: IntArray
    mark: FloatArray
    roll_out: BoolArray
    dv01: FloatArray
    long_ret_bp: FloatArray


def root_marks(rows: pd.DataFrame, cal: Calendar, root: str) -> RootMarks:
    """Align one root's harness marks to the master calendar."""
    n = cal.n
    has = np.zeros(n, dtype=bool)
    inst = np.full(n, -1, dtype=np.int64)
    mark, dv01, lr = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    roll = np.zeros(n, dtype=bool)
    idx = rows["session_date"].map(cal.pos)
    on = idx.notna().to_numpy()
    i = idx.to_numpy()[on].astype(np.int64)
    r = rows.loc[on]
    has[i] = True
    inst[i] = r["instrument_id"].to_numpy(dtype=np.int64)
    mark[i] = r["mark_px"].to_numpy(dtype=float)
    roll[i] = r["roll_out"].to_numpy(dtype=bool)
    dv01[i] = r["dv01_bp"].to_numpy(dtype=float)
    lr[i] = r["long_ret_bp"].to_numpy(dtype=float)
    return RootMarks(
        root=root, has=has, inst=inst, mark=mark, roll_out=roll, dv01=dv01, long_ret_bp=lr
    )


def load_treasury(cfg: Config) -> dict[str, pd.DataFrame]:
    """Harness 15:00 marks of ZT and ZN; the GSW curve is cut at the data end first (R1)."""
    gsw = load_gsw_curve()
    gsw = gsw.loc[pd.to_datetime(gsw["date"]).dt.date <= cfg.end]
    guard("gsw", gsw["date"], cfg.end)
    marks._gsw = lambda: gsw  # DV01s only from the cut curve
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    out: dict[str, pd.DataFrame] = {}
    for root in TRADED:
        if cfg.post_pass:
            tm = marks._treasury_root(root, cfg.end, str(version))
        else:
            tm = marks.treasury_marks([root], sample="recent")
        tm = tm.loc[tm["session_date"] <= cfg.end].reset_index(drop=True)
        guard(f"marks:{root}", tm["session_date"], cfg.end)
        out[root] = tm
    return out


def load_strips(cfg: Config) -> pd.DataFrame:
    """Quarterly GE / SR3 strip identities through the data end."""
    parts = []
    for root, a, b in (
        ("GE", date(2010, 1, 1), STIR_SWITCH + timedelta(days=1)),
        ("SR3", date(2022, 1, 1), cfg.end + timedelta(days=1)),
    ):
        s = read_stir_strip(root, a, b)
        s = s.loc[s["family"].eq("quarterly")]
        s = s.assign(
            trade_date=pd.to_datetime(s["trade_date"]).dt.date,
            last_trade_date=pd.to_datetime(s["last_trade_date"]).dt.date,
            root=root,
        )
        s = s.loc[s["trade_date"] <= cfg.end]
        guard(f"strip:{root}", s["trade_date"], cfg.end)
        parts.append(
            s[["root", "trade_date", "instrument_id", "forward_position", "last_trade_date"]]
        )
    out: pd.DataFrame = pd.concat(parts, ignore_index=True)
    return out


def pack_for(strips: pd.DataFrame, day: date) -> tuple[str, list[int]] | None:
    """Front-year pack of ``day`` from the latest strip date strictly before it (ruling R7)."""
    root = "GE" if day <= STIR_SWITCH else "SR3"
    s = strips.loc[strips["root"].eq(root) & (strips["trade_date"] < day)]
    if s.empty:
        return None
    prev = s["trade_date"].max()
    live = s["last_trade_date"].isna() | (s["last_trade_date"] > day)
    q = s.loc[s["trade_date"].eq(prev) & s["forward_position"].notna() & live]
    ids = q.sort_values("forward_position")["instrument_id"].astype(np.int64).tolist()[:PACK_N]
    return (root, ids) if len(ids) == PACK_N else None


type BarKey = tuple[date, int]


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """1-minute bars keyed by (session date, instrument): bar-start minute (New York), close."""

    data: dict[BarKey, tuple[IntArray, FloatArray]]


_BARS_SQL: Final = """
SELECT b.session_date, b.instrument_id,
    60 * hour(timezone('America/New_York', b.{ts})) + minute(timezone('America/New_York', b.{ts}))
        AS m,
    b.close
FROM read_parquet($path, hive_partitioning = true) b
SEMI JOIN need USING (session_date, instrument_id)
WHERE b.year BETWEEN 2010 AND $y1 AND b.session_date <= $end
    AND CAST(timezone('America/New_York', b.{ts}) AS DATE) = b.session_date
    AND hour(timezone('America/New_York', b.{ts})) BETWEEN 6 AND 16
"""


def load_bars(path: Path, ts: str, need: pd.DataFrame, end: date) -> Bars:
    """Bars (06:00-16:59 New York) of the (session_date, instrument_id) pairs in ``need``."""
    if need.empty:
        return Bars(data={})
    need = need.assign(instrument_id=need["instrument_id"].astype(np.uint32)).drop_duplicates()
    with connect_utc() as con:
        con.register("need", need)
        df = con.execute(
            _BARS_SQL.format(ts=ts),
            {"path": str(path / "**" / "*.parquet"), "y1": end.year, "end": end},
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard(f"bars:{path.parent.name}/{path.name}", df["session_date"], end)
    df = df.sort_values(["session_date", "instrument_id", "m"], kind="stable")
    data: dict[BarKey, tuple[IntArray, FloatArray]] = {}
    for (d, i), g in df.groupby(["session_date", "instrument_id"], sort=False):
        data[(d, int(i))] = (g["m"].to_numpy(dtype=np.int64), g["close"].to_numpy(dtype=float))
    return Bars(data=data)


def price_at(bars: Bars, day: date, inst: int, t: int) -> tuple[float, int]:
    """Close of the last bar ending at or before minute ``t`` (start <= t - 1), <= 60 min old.

    Returns ``(price, bar_start_minute)``; ``(nan, -1)`` when missing.
    """
    got = bars.data.get((day, inst))
    if got is None:
        return math.nan, -1
    m, c = got
    k = int(np.searchsorted(m, t - 1, side="right")) - 1
    if k < 0 or m[k] < t - STALE_MIN:
        return math.nan, -1
    return float(c[k]), int(m[k])


def pack_move(bars: Bars, day: date, t0: int, legs: Sequence[int]) -> tuple[float, int]:
    """Pack move dR in bp, t0 - 5m to t0 + 30m, and the latest bar start read (ruling R7)."""
    changes: list[float] = []
    latest = -1
    for leg in legs:
        p0, a = price_at(bars, day, leg, t0 - MOVE_PRE)
        p1, b = price_at(bars, day, leg, t0 + MOVE_POST)
        latest = max(latest, a, b)
        if math.isfinite(p0) and math.isfinite(p1):
            changes.append(-(p1 - p0) * 100.0)
    if len(changes) != PACK_N:
        return math.nan, latest
    return float(np.mean(changes)), latest


def direction(d_r: float, aligned: float, size_ok: bool) -> int:
    """+1 flattener / -1 steepener / 0 no trade (rulings R8, R9)."""
    if not size_ok or not math.isfinite(d_r) or d_r == 0 or not math.isfinite(aligned):
        return 0
    s = 1 if d_r > 0 else -1
    return s if aligned == 1.0 else -s


# ------------------------------------------------------------------ trades


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg: MTM pieces by session index and costs."""

    root: str
    pieces: dict[int, float]
    first_mark: int
    exit_idx: int
    cost: float
    stress: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One trade: the item session, direction, aligned flag and two legs."""

    entry_idx: int
    side: int  # +1 flattener, -1 steepener
    aligned: bool
    a: float
    legs: tuple[Leg, ...]

    @property
    def gross(self) -> float:
        """Gross yield bp (sum of legs)."""
        return float(sum(sum(leg.pieces.values()) for leg in self.legs))

    @property
    def cost(self) -> float:
        """desk-v1 round trip, both legs."""
        return float(sum(leg.cost for leg in self.legs))

    @property
    def stress(self) -> float:
        """Stress round trip, both legs."""
        return float(sum(leg.stress for leg in self.legs))


def tick_points(root: str, day: date) -> float:
    """Minimum tick in price points on ``day`` (ruling R13)."""
    if root == "ZT" and day < ZT_TICK_CHANGE:
        return ZT_OLD_TICK
    return TICK[root]


def stress_rt(root: str, day: date, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, each side, round trip, yield bp (ruling R13)."""
    per_side = tick_points(root, day) + FEE_USD_SIDE / POINT_USD[root]
    return 2.0 * per_side * 100.0 / dv01_bp


def mtm_pieces(
    rm: RootMarks,
    *,
    side: float,
    inst: int,
    entry_px: float,
    dv01_bp: float,
    first_mark: int,
    exit_idx: int,
) -> dict[int, float] | None:
    """MTM pieces from the entry to the exit mark in one contract; None if it rolls (R12)."""
    if not (math.isfinite(entry_px) and math.isfinite(dv01_bp) and dv01_bp > 0):
        return None
    if exit_idx >= len(rm.has) or first_mark > exit_idx:
        return None
    pieces: dict[int, float] = {}
    prev = entry_px
    for j in range(first_mark, exit_idx + 1):
        if not rm.has[j] or rm.inst[j] != inst:
            return None
        if j < exit_idx and rm.roll_out[j]:
            return None
        pieces[j] = side * (rm.mark[j] - prev) * 100.0 / dv01_bp
        prev = rm.mark[j]
    return pieces


def build_trade(
    *,
    idx: int,
    t0: int,
    side: int,
    aligned: bool,
    a: float,
    hold: int,
    entries: Mapping[str, float],
    tm: Mapping[str, RootMarks],
    rts: Mapping[str, float],
    cal: Calendar,
) -> Trade | None:
    """Flattener (+1: short ZT, long ZN) or steepener (-1) of one item (rulings R9-R13)."""
    exit_idx = idx + hold
    first = idx if t0 + ENTRY_MIN <= MARK_MIN else idx + 1
    if hold == 0 and t0 + ENTRY_MIN >= MARK_MIN:
        return None
    legs: list[Leg] = []
    for root, leg_side in (("ZT", -float(side)), ("ZN", float(side))):
        rm = tm[root]
        dv = float(rm.dv01[idx])
        p = mtm_pieces(
            rm,
            side=leg_side,
            inst=int(rm.inst[idx]),
            entry_px=float(entries[root]),
            dv01_bp=dv,
            first_mark=first,
            exit_idx=exit_idx,
        )
        if p is None:
            return None
        legs.append(
            Leg(
                root=root,
                pieces=p,
                first_mark=first,
                exit_idx=exit_idx,
                cost=rts[root],
                stress=stress_rt(root, cal.days[idx], dv),
            )
        )
    return Trade(entry_idx=idx, side=side, aligned=aligned, a=a, legs=tuple(legs))


def booked(trade: Trade, cost_col: str = "cost") -> dict[int, float]:
    """Daily P&L of one trade by session index (ruling R14)."""
    out: dict[int, float] = {}
    for leg in trade.legs:
        c = {"cost": leg.cost, "stress": leg.stress}.get(cost_col, 0.0)
        for j, v in leg.pieces.items():
            out[j] = out.get(j, 0.0) + v
        out[leg.first_mark] = out.get(leg.first_mark, 0.0) - c / 2
        out[leg.exit_idx] = out.get(leg.exit_idx, 0.0) - c / 2
    return out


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def r4(x: float) -> float:
    """Round to 4 decimals (NaN stays NaN; written as null)."""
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


def corr(a: npt.NDArray[np.floating[Any]], b: npt.NDArray[np.floating[Any]]) -> float:
    """Pearson correlation (NaN when either is constant)."""
    if len(a) < 3 or np.std(a) == 0 or np.std(b) == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def daily_series(
    trades: Sequence[Trade], sessions: IntArray, n: int, cost_col: str = "cost"
) -> FloatArray:
    """Daily P&L on ``sessions`` plus the trades' booking sessions (ruling R14)."""
    full = np.zeros(n)
    used = np.zeros(n, dtype=bool)
    used[sessions] = True
    for t in trades:
        for j, v in booked(t, cost_col).items():
            full[j] += v
            used[j] = True
    return full[used]


def full_daily(trades: Sequence[Trade], n: int) -> FloatArray:
    """Daily net of all trades on the whole calendar."""
    out = np.zeros(n)
    for t in trades:
        for j, v in booked(t).items():
            out[j] += v
    return out


def _mean(x: FloatArray) -> float:
    return float(x.mean()) if len(x) else math.nan


def window_stats(trades: Sequence[Trade], cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Per-window statistics of one arm (aggregates only)."""
    sess = np.array([i for i, d in enumerate(cal.days) if lo <= d <= hi], dtype=np.int64)
    tr = [t for t in trades if lo <= cal.days[t.entry_idx] <= hi]
    n = len(tr)
    aligned = np.array([t.aligned for t in tr], dtype=bool)
    out: dict[str, Any] = {
        "trades": n,
        "sessions": len(sess),
        "aligned_trades": int(aligned.sum()),
        "not_aligned_trades": int((~aligned).sum()),
        "mean_alignment_traded": r4(_mean(np.array([t.a for t in tr]))),
    }
    if n == 0 or len(sess) == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    gross = np.array([t.gross for t in tr])
    cost = np.array([t.cost for t in tr])
    stress = np.array([t.stress for t in tr])
    net = gross - cost
    daily = daily_series(tr, sess, cal.n)
    years = np.array([cal.days[t.entry_idx].year for t in tr])
    total = float(net.sum())
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    ex5 = np.sort(daily)[: max(len(daily) - BEST_N, 0)]
    side = np.array([t.side for t in tr])
    sd_daily = float(daily.std(ddof=1)) if len(daily) > 1 else 0.0
    return out | {
        "gross": r4(gross.mean()),
        "net": r4(net.mean()),
        "gross_over_rt": r4(gross.mean() / cost.mean()),
        "net_stress": r4((gross - stress).mean()),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(daily_series(tr, sess, cal.n, "none"))),
        "t_floored_stress": r4(floored_t(daily_series(tr, sess, cal.n, "stress"))),
        "sd_net_trade": r4(float(net.std(ddof=1))) if n > 1 else math.nan,
        "hit_rate": r4(float((net > 0).mean())),
        "daily_sessions": len(daily),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(ex5.mean()) if len(ex5) else math.nan,
        "sharpe_annual": r4(daily.mean() / sd_daily * math.sqrt(DAYS_PER_YEAR))
        if sd_daily > 0
        else math.nan,
        "trades_per_year": r4(n / (len(sess) / DAYS_PER_YEAR)),
        "max_year_share": r4(max(shares)) if shares else math.nan,
        "net_by_year": {str(y): r4(net[years == y].mean()) for y in sorted(set(years.tolist()))},
        "trades_by_year": {str(y): int((years == y).sum()) for y in sorted(set(years.tolist()))},
        "net_aligned": r4(_mean(net[aligned])),
        "net_not_aligned": r4(_mean(net[~aligned])),
        "flattener": {"n": int((side > 0).sum()), "net": r4(_mean(net[side > 0]))},
        "steepener": {"n": int((side < 0).sum()), "net": r4(_mean(net[side < 0]))},
    }


def subperiods(trades: Sequence[Trade], cal: Calendar) -> dict[str, float]:
    """Development net per trade by sub-period (item session)."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        v = [t.gross - t.cost for t in trades if a <= cal.days[t.entry_idx] <= b]
        out[k] = r4(float(np.mean(v))) if v else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float]) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling R15)."""
    if dev["trades"] == 0:
        return {"pass": False, "gates": {}, "val_mde": math.nan}
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    tpy = dev["trades_per_year"]
    sd = dev.get("sd_net_trade", math.nan)
    mde = 2.0 * sd / math.sqrt(4.0 * tpy) if tpy and math.isfinite(sd) else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net"]),
        "trades_ge_100": dev["trades"] >= UNDERPOWERED_N,
    }
    return {"gates": g, "val_mde": r4(mde), "pass": all(g.values())}


def admission(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling R16)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return isinstance(x, float | int) and math.isfinite(x) and x > 0

    def le(x: Any, cap: float) -> bool:
        return isinstance(x, float | int) and math.isfinite(x) and x <= cap

    c = {
        "dev_net_gt_0": pos(dev.get("net")),
        "val_net_gt_0": pos(val.get("net")),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5")),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5")),
        "dev_year_share_le_40": le(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": le(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
    }
    return {
        "checks": c,
        "batch16_admitted": all(c.values()),
        "recent_net_gt_0": pos(rec.get("net")),
        "eom_corr_devval": r4(eom_corr),
    }


# ------------------------------------------------------------------ CLOCKWF-1


def _load_frozen() -> ModuleType:
    if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b50i", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> pd.Series:
    """CLOCKWF-1 full-book daily net 2019-2024, frozen machine (sealed run; ruling R17)."""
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


# ------------------------------------------------------------------ run


@dataclass(frozen=True, slots=True, kw_only=True)
class Built:
    """Calendar, ZN marks, trades per arm and the data census."""

    cal: Calendar
    zn: RootMarks
    arms: dict[str, list[Trade]]
    census: dict[str, Any]
    items: pd.DataFrame


def build(cfg: Config, sig: Signals) -> Built:  # noqa: PLR0912, PLR0915
    """Prices, moves, flags and trades of every arm."""
    raw = load_treasury(cfg)
    cal = make_calendar(sorted(set(raw["ZN"]["session_date"])))
    tm = {r: root_marks(raw[r], cal, r) for r in TRADED}
    desk = desk_cost.load()
    rts = {r: float(desk[r].round_trip_bp(K_DV01)) for r in TRADED}
    it = sig.frame.copy()
    strips = load_strips(cfg)
    packs = {d: pack_for(strips, d) for d in sorted(set(it["date"]))}
    need: dict[str, list[tuple[date, int]]] = {"GE": [], "SR3": []}
    for d, p in packs.items():
        if p is not None:
            need[p[0]].extend((d, i) for i in p[1])
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    pack_bars = {
        root: load_bars(
            norm / f"root={root}",
            "ts_event",
            pd.DataFrame(rows, columns=["session_date", "instrument_id"]),
            cfg.end,
        )
        for root, rows in need.items()
    }
    d_r, last_bar = [], []
    for d, t0 in zip(it["date"], it["t0"], strict=True):
        p = packs[d]
        if p is None:
            d_r.append(math.nan)
            last_bar.append(-1)
            continue
        v, lb = pack_move(pack_bars[p[0]], d, int(t0), p[1])
        d_r.append(v)
        last_bar.append(lb)
    it["d_r"] = d_r
    it["last_bar"] = last_bar
    if (it["last_bar"] > it["t0"] + MOVE_POST - 1).any():
        msg = "the move read a bar ending after t0 + 30m"
        raise AssertionError(msg)
    it["abs_dr_med"] = prior_median(list(it["ts"]), np.abs(it["d_r"].to_numpy(dtype=float)))
    it["size_ok"] = (np.abs(it["d_r"]) >= it["abs_dr_med"]).to_numpy() & np.isfinite(
        it["abs_dr_med"]
    ).to_numpy()
    it["dir"] = [
        direction(float(r), float(a), bool(s))
        for r, a, s in zip(it["d_r"], it["aligned"], it["size_ok"], strict=True)
    ]
    it["idx"] = [cal.pos.get(d, -1) for d in it["date"]]
    it["on_session"] = (it["idx"] >= 0) & np.array(
        [i >= 0 and bool(tm["ZT"].has[i]) for i in it["idx"]]
    )
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    on = it.loc[it["on_session"]]
    for root in TRADED:
        rm = tm[root]
        need_e = pd.DataFrame(
            {"session_date": on["date"], "instrument_id": [int(rm.inst[i]) for i in on["idx"]]}
        )
        bars = load_bars(
            DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}", "ts", need_e, cfg.end
        )
        it[f"entry_{root}"] = [
            price_at(bars, d, int(rm.inst[i]), int(t) + ENTRY_MIN)[0] if ok else math.nan
            for d, i, t, ok in zip(it["date"], it["idx"], it["t0"], it["on_session"], strict=True)
        ]
    arms: dict[str, list[Trade]] = {a: [] for a in ARMS}
    counts = {a: {"signals": 0, "not_session": 0, "no_entry": 0, "roll_or_gap": 0} for a in ARMS}
    last_idx = cal.n - 1
    for _, e in it.loc[it["dir"].ne(0)].iterrows():
        al = bool(e["aligned"] == 1.0)
        for arm in ARMS:
            if (arm == "S1" and not al) or (arm == "S2" and al):
                continue
            hold = 0 if arm == "S3" else HOLD_H1
            if arm == "S3" and int(e["t0"]) + ENTRY_MIN >= MARK_MIN:
                continue
            c = counts[arm]
            c["signals"] += 1
            if not e["on_session"]:
                c["not_session"] += 1
                continue
            if int(e["idx"]) + hold > last_idx:
                c["dropped_after_data_end"] = c.get("dropped_after_data_end", 0) + 1
                continue
            entries = {r: float(e[f"entry_{r}"]) for r in TRADED}
            if not all(math.isfinite(v) for v in entries.values()):
                c["no_entry"] += 1
                continue
            tr = build_trade(
                idx=int(e["idx"]),
                t0=int(e["t0"]),
                side=int(e["dir"]),
                aligned=al,
                a=float(e["a"]),
                hold=hold,
                entries=entries,
                tm=tm,
                rts=rts,
                cal=cal,
            )
            if tr is None:
                c["roll_or_gap"] += 1
                continue
            arms[arm].append(tr)
    census = {
        "sessions": cal.n,
        "items_with_pack": int(sum(packs[d] is not None for d in it["date"])),
        "items_with_dr": int(np.isfinite(it["d_r"]).sum()),
        "items_dr_zero": int((it["d_r"] == 0).sum()),
        "items_size_ok": int(it["size_ok"].sum()),
        "items_with_direction": int(it["dir"].ne(0).sum()),
        "items_on_session": int(it["on_session"].sum()),
        "same_time_items": int(it["ts"].duplicated(keep=False).sum()),
        "arm_counts": counts,
    }
    return Built(cal=cal, zn=tm["ZN"], arms=arms, census=census, items=it)


def item_census(it: pd.DataFrame, windows: Mapping[str, tuple[date, date]]) -> dict[str, Any]:
    """Per-window item counts through the price filters (no price level)."""
    out: dict[str, Any] = {}
    for w, (lo, hi) in windows.items():
        s = it.loc[[lo <= d <= hi for d in it["date"]]]
        out[w] = {
            "items": len(s),
            "scored": int(np.isfinite(s["a"]).sum()),
            "flagged": int(s["aligned"].notna().sum()),
            "with_dr": int(np.isfinite(s["d_r"]).sum()),
            "size_ok": int(s["size_ok"].sum()),
            "with_direction": int(s["dir"].ne(0).sum()),
            "median_abs_dr_bp": r4(float(np.nanmedian(np.abs(s["d_r"])))) if len(s) else math.nan,
        }
    return out


def run(cfg: Config) -> dict[str, Any]:
    """The full screen (sealed run or the post-pass read)."""
    sig = build_signals(cfg)
    b = build(cfg, sig)
    cal = b.cal
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "build": BUILD,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_id": COST_ID,
        "unit": "yield bp per USD 3k DV01 per leg, trade = ZT leg + ZN leg",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "signals": signal_summary(sig, cfg.windows),
        "census": b.census | {"by_window": item_census(b.items, cfg.windows)},
    }
    arms_out: dict[str, Any] = {}
    eom = np.where(
        cal.month_rank <= 2, np.nan_to_num(b.zn.long_ret_bp, nan=0.0, posinf=0.0, neginf=0.0), 0.0
    )
    cw = None if cfg.post_pass else clockwf1_book()
    for arm, trades in b.arms.items():
        st = {w: window_stats(trades, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        a: dict[str, Any] = {"windows": st}
        if not cfg.post_pass:
            assert cw is not None
            full = full_daily(trades, cal.n)
            sub = subperiods(trades, cal)
            a["subperiods_dev"] = sub
            a["l0"] = l0_gates(st["development"], sub)
            dv = np.array(
                [WINDOWS["development"][0] <= d <= WINDOWS["validation"][1] for d in cal.days]
            )
            a["admission"] = admission(st, corr(full[dv], eom[dv]))
            mine = pd.Series(full, index=list(cal.days)).reindex(cw.index).fillna(0.0)
            c = corr(mine.to_numpy(), cw.to_numpy(dtype=float))
            a["clockwf1_corr_2019_2024"] = r4(c)
            a["all_gates_pass"] = bool(
                a["l0"]["pass"]
                and a["admission"]["batch16_admitted"]
                and a["admission"]["recent_net_gt_0"]
                and math.isfinite(c)
                and c < ADMIT_CORR
            )
        arms_out[arm] = a
    for w in cfg.windows:
        ps = {arm: p_two(arms_out[arm]["windows"][w].get("t_floored", math.nan)) for arm in ARMS}
        adj = holm(ps)
        for arm in ARMS:
            arms_out[arm]["windows"][w]["holm_p"] = adj.get(arm, math.nan)
    results["card"] = {"id": CARD, "arms": arms_out}
    if not cfg.post_pass:
        results["card"]["card_pass"] = bool(arms_out["H1"]["all_gates_pass"])
        assert cw is not None
        results["clockwf1_sessions"] = len(cw)
        sd = float(cw.std(ddof=1))
        results["clockwf1_sharpe_2019_2024"] = r4(
            float(cw.mean()) / sd * math.sqrt(DAYS_PER_YEAR) if sd > 0 else math.nan
        )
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
    if isinstance(obj, date | datetime):
        return obj.isoformat()
    return obj


TRIAL_METRICS: Final = (
    ("trades", "count", "trades"),
    ("gross", "bp", "mean gross bp/trade (ZT + ZN legs, USD 3k DV01 each)"),
    ("net", "bp", "mean net bp/trade desk-v1 3k"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("gross_over_rt", "ratio", "mean gross / mean desk-v1 round trip"),
    ("net_stress", "bp", "mean net bp/trade, one tick + USD 1.25 per side stress"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok)."""
    rows: list[dict[str, Any]] = []
    for arm, a in results["card"]["arms"].items():
        for w, st in a["windows"].items():
            for metric, unit, note in TRIAL_METRICS:
                v = st.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                rows.append(
                    {
                        "candidate_id": f"{CARD}/{arm}/{BUILD}",
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": float(v),
                        "unit": unit,
                        "n_obs": int(st["trades"]),
                        "cost_id": COST_ID,
                        "code": results["code_sha256"],
                        "status": "ok",
                        "note": f"L0 batch 50 screen I: {note}",
                    }
                )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--signals", action="store_true", help="text and alignment only, no price")
    g.add_argument(
        "--post-pass-read",
        action="store_true",
        help="single later read 2025-01-01..2026-11-30; refused without a recorded H1 pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Signals-only pass, the sealed screen, or the post-pass read."""
    args = parse_args(argv)
    if args.post_pass_read:
        check_post_pass_allowed(HERE / OUT_DEFAULT)
    cfg = make_config(post_pass=args.post_pass_read)
    if args.signals:
        sig = build_signals(cfg)
        out = signal_summary(sig, cfg.windows) | {
            "loaded_max_date": max(LOADED.values()),
            "loaded": dict(sorted(LOADED.items())),
        }
        (HERE / OUT_SIGNALS).write_text(json.dumps(_clean(out), indent=1) + "\n")
        print(f"wrote {OUT_SIGNALS}", file=sys.stderr)
        return 0
    results = _clean(run(cfg))
    (HERE / cfg.out_name).write_text(json.dumps(results, indent=1) + "\n")
    if not cfg.post_pass:
        rows = trial_rows(results)
        (HERE / TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {cfg.out_name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
