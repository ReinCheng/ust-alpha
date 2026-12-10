"""L0 batch 50 screen J (Claude, second build): FEDALIGN-1, Board speeches aligned with the Chair.

Binding text: card FEDALIGN-1 and "Common rules" of
``research/signals/L0/batch_2026-12-10_b50_advisers2.md`` and the "Common rules" of
``research/signals/L0/batch_2026-12-08_b31_clocks.md``; the rulings (C1-C12, F1-F10) are in
``REPORT.md`` of this folder and were written before any return was computed. Run from the repo
root::

    uv run --locked python research/signals/L0/claude/b50j/run_b50j.py

Default: data loaded through 2024-12-31 only; writes ``results.json`` and ``trials.jsonl``
(aggregates only: no price level, no trade ledger, no cost parameter). ``--post-pass-read`` is the
batch's single frozen read after a pass: refused unless ``results.json`` records ``h1_pass: true``
and no post-pass file exists; it loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only.
"""

import argparse
import bisect
import hashlib
import importlib.util
import io
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from bs4 import BeautifulSoup
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import STIR_SWITCH, pack_legs
from ustalpha.units import spec as futures_spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Bars = Mapping[tuple[date, int], tuple[IntArray, FloatArray]]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
CARD: Final = "FEDALIGN-1"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1"
TAG: Final = "b50j"
SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
DATA_START: Final = date(2010, 6, 7)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END)
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"

NS: Final = 1_000_000_000
MIN_NS: Final = 60 * NS
STALE_NS: Final = 15 * MIN_NS
MARK_HOUR: Final = 14
MARK_MINUTE: Final = 15 * 60
ITEM_FROM: Final = 8 * 60
ITEM_TO: Final = 14 * 60 + 30
CLOCK_RELEASES: Final = (8 * 60 + 30, 10 * 60, 14 * 60)
REL_BEFORE: Final = 10
REL_AFTER: Final = 35
MOVE_PRE: Final = 5
MOVE_POST: Final = 30
ENTRY_MIN: Final = 31
HIST_N: Final = 40
HOLD: Final = 3
S3_LAST_ENTRY: Final = 14 * 60 + 59
PACK: Final = (1, 4)
LEGS: Final = (("ZT", -1.0), ("ZN", 1.0))  # flattener (direction +1): short ZT, long ZN
DV01_K: Final = 3.0
FEE_USD_SIDE: Final = 1.25
ITEM_ROLES: Final = frozenset({"Governor", "Vice Chair", "Vice Chair for Supervision"})
ITEM_KINDS: Final = frozenset({"speech", "testimony"})
CHAIR_TERMS: Final = (
    ("Bernanke", date(2006, 2, 1), date(2014, 1, 31)),
    ("Yellen", date(2014, 2, 3), date(2018, 2, 3)),
    ("Powell", date(2018, 2, 5), date(2099, 12, 31)),
)
MIN_BODY: Final = 500
SPEECH_DIR: Final = DATA_DIR / "speeches"

T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CW_YEARS: Final = tuple(range(2019, 2025))
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
HOLM_ARMS: Final = ("H1", "S1", "S2", "S3")
LOADED: dict[str, str] = {}  # input -> latest date loaded (seal record)


# ------------------------------------------------------------------ configuration and seal


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was asked for without a recorded H1 pass."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RunConfig:
    """Last readable date, reported windows and output file of one run."""

    data_end: date
    windows: Mapping[str, tuple[date, date]]
    post_pass: bool
    out_name: str


def make_config(*, post_pass: bool = False) -> RunConfig:
    """The default sealed run, or the batch's single post-pass read."""
    if post_pass:
        return RunConfig(
            data_end=POSTPASS_END, windows=POSTPASS_WINDOWS, post_pass=True, out_name=OUT_POSTPASS
        )
    return RunConfig(data_end=SEAL_END, windows=WINDOWS, post_pass=False, out_name=OUT_DEFAULT)


def check_post_pass(results_path: Path, postpass_path: Path) -> None:
    """Raise ``PostPassRefusedError`` unless the sealed results record an H1 pass (ruling C1).

    The read is refused when the results file is missing, when it does not record
    ``h1_pass: true``, or when a post-pass file already exists (the read is single).
    """
    if postpass_path.exists():
        msg = f"{postpass_path.name} exists: the post-pass read is single"
        raise PostPassRefusedError(msg)
    if not results_path.exists():
        msg = f"{results_path.name} missing: run the sealed screen first"
        raise PostPassRefusedError(msg)
    res = json.loads(results_path.read_text())
    if res.get("h1_pass") is not True:
        msg = "results.json records no H1 pass: the post-pass read is refused"
        raise PostPassRefusedError(msg)


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


# ------------------------------------------------------------------ time helpers


def ny_ns(day: date, minute: int) -> int:
    """UTC ns of New York wall-clock ``minute`` after midnight on ``day``."""
    t = datetime.combine(day, time(minute // 60, minute % 60), tzinfo=NY)
    return int(pd.Timestamp(t).tz_convert("UTC").value)


def ny_minute(ts_ns: int) -> tuple[date, int]:
    """New York date and minute of day of a UTC ns timestamp."""
    t = datetime.fromtimestamp(ts_ns / NS, tz=UTC).astimezone(NY)
    return t.date(), t.hour * 60 + t.minute


def _dates(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col).dt.date


# ------------------------------------------------------------------ speeches and text


def read_speech_table(path: Path, end: date) -> pd.DataFrame:
    """Rows of the speech table dated on or before ``end``; later lines are never parsed (C1).

    The first line is the ``# source`` comment and the second the header. Every data line must
    start with ``speech,`` or ``testimony,`` (so the date is the second field and no quoted field
    spans lines); later lines are dropped as text before ``pandas`` sees them.
    """
    lines = path.read_text().splitlines()
    if len(lines) < 2 or not lines[0].startswith("# source"):
        msg = f"{path.name}: expected a '# source' first line and a header"
        raise ValueError(msg)
    keep = []
    for ln in lines[2:]:
        if not ln.strip():
            continue
        parts = ln.split(",", 2)
        if parts[0] not in ITEM_KINDS or len(parts) < 3:
            msg = f"{path.name}: unexpected line start {ln[:20]!r}"
            raise ValueError(msg)
        if parts[1] <= end.isoformat():
            keep.append(ln)
    df = pd.read_csv(io.StringIO("\n".join([lines[1], *keep])), dtype={"url": str})
    df = df.assign(date=_dates(df["date"]))
    guard("speeches", df["date"], end)
    t0 = pd.to_datetime(df["ts_utc"], utc=True).dt.as_unit("ns").astype("int64")
    return df.assign(t0_ns=t0.to_numpy()).sort_values("t0_ns", kind="stable").reset_index(drop=True)


def body_text_html(html: str) -> str:
    """Article body of a Board speech or testimony page (ruling F3); empty when not found."""
    soup = BeautifulSoup(html, "lxml")
    art = soup.find("div", id="article")
    if art is None:
        return ""
    body = None
    for div in art.find_all("div"):
        cls = set(div.get("class") or [])
        if {"col-xs-12", "col-sm-8", "col-md-8"} <= cls and "heading" not in cls:
            body = div
            break
    if body is None:
        return ""
    for sup in body.find_all("sup"):
        sup.decompose()
    for p in body.find_all("p"):
        if "Return to text" in p.get_text():
            p.decompose()
    lines = [ln.strip() for ln in body.get_text("\n").splitlines()]
    out: list[str] = []
    for ln in lines:
        if len(ln) < 40 and ln.startswith(("Reference", "Related Content")):
            break
        if ln:
            out.append(ln)
    return " ".join(" ".join(out).split())


def pdf_text(path: Path) -> str:
    """Text of a PDF with pypdf, whitespace collapsed."""
    reader = PdfReader(path)
    return " ".join(" ".join((pg.extract_text() or "") for pg in reader.pages).split())


def item_text(url: Any) -> tuple[str, str]:
    """(text, source) of one row: the HTML body, the PDF when the body is short, else empty."""
    if not isinstance(url, str) or not url.strip():
        return "", "none"
    parts = url.strip().split("/")
    folder, name = parts[-2], parts[-1]
    page = SPEECH_DIR / "raw" / "pages" / folder / name
    text = body_text_html(page.read_text(errors="replace")) if page.exists() else ""
    if len(text) >= MIN_BODY:
        return text, "html"
    pdf = SPEECH_DIR / "raw" / "pdf" / folder / f"{Path(name).stem}.pdf"
    if pdf.exists():
        alt = pdf_text(pdf)
        if alt:
            return alt, "pdf"
    return (text, "html_short") if text else ("", "none")


def chair_name(speaker: str) -> str:
    """Last name of a Chair row's speaker (one of the terms in ``CHAIR_TERMS``)."""
    hits = [n for n, _, _ in CHAIR_TERMS if n in speaker]
    if len(hits) != 1:
        msg = f"cannot map Chair speaker {speaker!r}"
        raise ValueError(msg)
    return hits[0]


def sitting_chair(day: date) -> str | None:
    """The Chair in office on ``day`` from the public terms (ruling F4)."""
    for name, a, b in CHAIR_TERMS:
        if a <= day <= b:
            return name
    return None


def latest_before(ts: IntArray, t0: int) -> int:
    """Index of the last element of sorted ``ts`` strictly before ``t0``; -1 when none."""
    return int(np.searchsorted(ts, t0, side="left")) - 1


# ------------------------------------------------------------------ TF-IDF alignment


def make_vectorizer() -> TfidfVectorizer:
    """The card's TF-IDF: unigrams and bigrams, English stop words, sublinear tf (ruling F5)."""
    return TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)


def year_start_ns(year: int) -> int:
    """UTC ns of 1 January ``year`` 00:00 New York."""
    return ny_ns(date(year, 1, 1), 0)


def corpus_for_year(doc_ts: IntArray, usable: BoolArray, year: int) -> IntArray:
    """Indices of the usable documents released before 1 January ``year`` New York."""
    return np.flatnonzero(usable & (doc_ts < year_start_ns(year))).astype(np.int64)


def alignment(
    doc_ts: IntArray,
    texts: Sequence[str],
    usable: BoolArray,
    pairs: Sequence[tuple[int, int, int]],
) -> FloatArray:
    """Cosine similarity of (item, reference) document pairs under each year's own fit.

    Args:
        doc_ts: release time (UTC ns) of every document.
        texts: document texts.
        usable: documents allowed in the fitting corpus (text present, corpus rule).
        pairs: (item document, reference document, year of the item) per item.

    Returns:
        a per pair; NaN when the year has no earlier document to fit on.
    """
    out = np.full(len(pairs), np.nan)
    for year in sorted({y for _, _, y in pairs}):
        idx = corpus_for_year(doc_ts, usable, year)
        if len(idx) == 0:
            continue
        vec = make_vectorizer().fit([texts[int(i)] for i in idx])
        rows = [k for k, (_, _, y) in enumerate(pairs) if y == year]
        xi = vec.transform([texts[pairs[k][0]] for k in rows])
        xr = vec.transform([texts[pairs[k][1]] for k in rows])
        dots = np.asarray(xi.multiply(xr).sum(axis=1), dtype=float).ravel()
        out[rows] = dots
    return out


def prior_median(t0: Sequence[int], vals: FloatArray, n: int = HIST_N) -> FloatArray:
    """Median of the previous ``n`` finite values with a strictly earlier t0; NaN before ``n``."""
    t = np.asarray(t0, dtype=np.int64)
    order = np.argsort(t, kind="stable")
    out = np.full(len(vals), np.nan)
    hist: list[float] = []
    k = 0
    while k < len(order):
        j = k
        while j < len(order) and t[order[j]] == t[order[k]]:
            j += 1
        group = order[k:j].tolist()
        if len(hist) >= n:
            med = float(np.median(hist[-n:]))
            for g in group:
                out[g] = med
        hist.extend(float(vals[g]) for g in group if np.isfinite(vals[g]))
        k = j
    return out


# ------------------------------------------------------------------ items


@dataclass(frozen=True, slots=True, kw_only=True)
class Docs:
    """Every speech-table row with its text (chronological)."""

    table: pd.DataFrame
    texts: list[str]
    source: list[str]
    ts: IntArray


def load_docs(end: date) -> Docs:
    """Speech table to ``end`` and the text of every row (ruling F3)."""
    df = read_speech_table(SPEECH_DIR / "fed_board_speeches.csv", end)
    got = [item_text(u) for u in df["url"]]
    return Docs(
        table=df,
        texts=[g[0] for g in got],
        source=[g[1] for g in got],
        ts=df["t0_ns"].to_numpy(dtype=np.int64),
    )


def release_clock_hit(minute: int) -> bool:
    """A clock release minute (08:30, 10:00, 14:00) in [t0 - 10m, t0 + 35m] (ruling F2)."""
    return any(minute - REL_BEFORE <= r <= minute + REL_AFTER for r in CLOCK_RELEASES)


def fomc_statement_ns(end: date) -> IntArray:
    """UTC ns of every FOMC statement on file (scheduled or not), to ``end``."""
    fe = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv", dtype=str)
    fe = fe.assign(date=_dates(fe["date"]))
    fe = fe.loc[fe["date"] <= end]
    guard("fomc_events", fe["date"], end)
    out = []
    for d, t in zip(fe["date"], fe["statement_et"], strict=True):
        h, m = (int(x) for x in str(t).split(":"))
        out.append(ny_ns(d, h * 60 + m))
    return np.array(sorted(out), dtype=np.int64)


def dated_releases(end: date) -> dict[date, set[int]]:
    """Dated 08:30 / 10:00 / 14:00 releases on disk (diagnostic X1, ruling F2)."""
    out: dict[date, set[int]] = {}
    ev = REPO_ROOT / "configs" / "events"
    bls = pd.read_csv(ev / "us_bls_0830_2009_2026.csv", comment="#", dtype=str)
    ten = pd.read_csv(ev / "us_1000_rule_releases.csv", comment="#", dtype=str)
    fd = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_dates.csv", dtype=str)
    for frame, mask, minute in (
        (bls, bls["time_et"].eq("08:30"), 8 * 60 + 30),
        (ten, ten["time_et"].eq("10:00"), 10 * 60),
        (fd, fd["kind"].eq("minutes"), 14 * 60),
    ):
        for d in _dates(frame.loc[mask, "date"]):
            if d <= end:
                out.setdefault(d, set()).add(minute)
    return out


def statement_hit(t0_ns: int, statements: IntArray) -> bool:
    """An FOMC statement in [t0 - 10m, t0 + 35m] (ruling F2)."""
    lo = int(np.searchsorted(statements, t0_ns - REL_BEFORE * MIN_NS, side="left"))
    return lo < len(statements) and statements[lo] <= t0_ns + REL_AFTER * MIN_NS


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemSets:
    """Row indices of the card's items (clock rule) and of the X1 items (dated rule)."""

    clock: list[int]
    dated: list[int]
    steps: dict[str, dict[str, int]]


def select_items(docs: Docs, sessions: set[date], end: date) -> ItemSets:
    """Items of rulings F1 and F2; counts at each step by window of the New York date."""
    df = docs.table
    statements = fomc_statement_ns(end)
    dated = dated_releases(end)
    steps: dict[str, dict[str, int]] = {}

    def count(step: str, rows: Sequence[int]) -> None:
        per = {}
        for w, (lo, hi) in WINDOWS.items():
            per[w] = sum(1 for r in rows if lo <= ny_minute(int(docs.ts[r]))[0] <= hi)
        steps[step] = per

    kind, role = df["kind"].tolist(), df["role"].tolist()
    usable = df["time_usable"].astype(bool).tolist()
    prerec = df["prerecorded"].astype(bool).tolist()
    blackout = df["in_blackout"].astype(bool).tolist()
    rows = [i for i in range(len(df)) if kind[i] in ITEM_KINDS and role[i] in ITEM_ROLES]
    count("role_and_kind", rows)
    rows = [i for i in rows if usable[i]]
    count("time_usable", rows)
    rows = [i for i in rows if not prerec[i]]
    count("not_prerecorded", rows)
    rows = [i for i in rows if not blackout[i]]
    count("outside_blackout", rows)
    rows = [i for i in rows if ITEM_FROM <= ny_minute(int(docs.ts[i]))[1] <= ITEM_TO]
    count("0800_1430", rows)
    rows = [i for i in rows if ny_minute(int(docs.ts[i]))[0] in sessions]
    count("on_session", rows)
    no_fomc = [i for i in rows if not statement_hit(int(docs.ts[i]), statements)]
    clock = [i for i in no_fomc if not release_clock_hit(ny_minute(int(docs.ts[i]))[1])]
    count("release_filter_clock", clock)

    def dated_ok(i: int) -> bool:
        d, m = ny_minute(int(docs.ts[i]))
        return not any(m - REL_BEFORE <= r <= m + REL_AFTER for r in dated.get(d, set()))

    dat = [i for i in no_fomc if dated_ok(i)]
    count("release_filter_dated_x1", dat)
    return ItemSets(clock=clock, dated=dat, steps=steps)


def chair_refs(docs: Docs) -> dict[str, IntArray]:
    """Row indices of each Chair's rows with text, sorted by release time (ruling F4)."""
    role, speaker = docs.table["role"].tolist(), docs.table["speaker"].tolist()
    out: dict[str, list[int]] = {}
    for i, (r, sp) in enumerate(zip(role, speaker, strict=True)):
        if r == "Chair" and docs.texts[i]:
            out.setdefault(chair_name(str(sp)), []).append(i)
    return {
        k: np.array(sorted(v, key=lambda r: docs.ts[r]), dtype=np.int64) for k, v in out.items()
    }


def reference_of(docs: Docs, refs: Mapping[str, IntArray], row: int) -> int:
    """The sitting Chair's latest row with text released strictly before the item; -1 if none."""
    t0 = int(docs.ts[row])
    name = sitting_chair(ny_minute(t0)[0])
    if name is None or name not in refs:
        return -1
    rows = refs[name]
    k = latest_before(docs.ts[rows], t0)
    return int(rows[k]) if k >= 0 else -1


# ------------------------------------------------------------------ market data


def bar_files(root: str, end: date) -> list[str]:
    """1-minute partition files of a root for years up to ``end.year`` (later never opened)."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    out = [
        str(p)
        for y in range(DATA_START.year, end.year + 1)
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    if not out:
        msg = f"no 1-minute bars for {root}"
        raise FileNotFoundError(msg)
    return out


_MARK_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($files)
WHERE session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = 14
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_BARS_SQL: Final = """
SELECT b.session_date, b.instrument_id, b.ts_event, b.close
FROM read_parquet($files) b
JOIN want w ON b.session_date = w.d AND b.instrument_id = w.iid
WHERE b.session_date <= $d1
    AND hour(timezone('America/New_York', b.ts_event)) BETWEEN 7 AND 15
    AND CAST(timezone('America/New_York', b.ts_event) AS DATE) = b.session_date
"""


def read_marks(root: str, end: date) -> dict[tuple[date, int], float]:
    """15:00 marks (last bar starting 14:00-14:59 New York) of every contract (ruling C3)."""
    with connect_utc() as con:
        df = con.execute(
            _MARK_SQL, {"files": bar_files(root, end), "d0": DATA_START, "d1": end}
        ).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(df["session_date"], df["instrument_id"], df["px"], strict=True)
    }


def read_bars(root: str, want: Sequence[tuple[date, int]], end: date) -> dict[Any, Any]:
    """Bars 07:00-15:59 New York of the wanted (session, contract) pairs: ts (ns) and close."""
    if not want:
        return {}
    w = pd.DataFrame(
        {
            "d": pd.Series([a for a, _ in want], dtype="object"),
            "iid": pd.Series([b for _, b in want], dtype="int64"),
        }
    ).drop_duplicates()
    with connect_utc() as con:
        con.register("want", w)
        df = con.execute(_BARS_SQL, {"files": bar_files(root, end), "d1": end}).df()
    df["session_date"] = _dates(df["session_date"])
    guard(f"bars:{root}", df["session_date"], end)
    ts = pd.to_datetime(df["ts_event"], utc=True).dt.as_unit("ns").astype("int64").to_numpy()
    df = df.assign(ts=ts).sort_values(["session_date", "instrument_id", "ts"])
    out: dict[tuple[date, int], tuple[IntArray, FloatArray]] = {}
    for (d, i), g in df.groupby(["session_date", "instrument_id"], sort=False):
        out[(d, int(i))] = (g["ts"].to_numpy(dtype=np.int64), g["close"].to_numpy(dtype=float))
    return out


def read_fronts(roots: Sequence[str], end: date) -> dict[tuple[str, date], int]:
    """(root, session) -> front contract from ``rolls_volume`` (ruling C4)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"].isin(list(roots)) & r["front_id"].notna()]
    r = r.assign(session_date=_dates(r["session_date"]))
    r = r.loc[r["session_date"] <= end]
    guard("rolls_volume", r["session_date"], end)
    return {
        (str(a), d): int(f)
        for a, d, f in zip(r["root"], r["session_date"], r["front_id"], strict=True)
    }


def pack_ids(sessions: Sequence[date], end: date) -> dict[date, tuple[str, list[int]]]:
    """Session -> (root, instrument ids of forward positions 1-4) from the previous strip date."""
    strips: dict[str, pd.DataFrame] = {}
    for root, lo, hi in (
        ("GE", date(2010, 1, 1), min(end, STIR_SWITCH)),
        ("SR3", date(2022, 1, 1), end),
    ):
        if hi < lo:
            continue
        s = read_stir_strip(root, lo, hi + timedelta(days=1))
        s = s.loc[s["family"].eq("quarterly")].assign(root=root)
        s = s.assign(
            trade_date=_dates(s["trade_date"]), last_trade_date=_dates(s["last_trade_date"])
        )
        guard(f"stir_strip:{root}", s["trade_date"], end)
        strips[root] = s
    out: dict[date, tuple[str, list[int]]] = {}
    for root, s in strips.items():
        legs = pack_legs(s, *PACK)
        ids = {
            (d, str(k)): int(i)
            for d, k, i in zip(s["trade_date"], s["contract_key"], s["instrument_id"], strict=True)
        }
        days = sorted({d for (r, d) in legs if r == root})
        for sess in sessions:
            if (root == "GE") != (sess <= STIR_SWITCH):
                continue
            k = bisect.bisect_left(days, sess) - 1
            if k < 0:
                continue
            prev = days[k]
            got = [ids.get((prev, key)) for key in legs[(root, prev)]]
            if all(g is not None for g in got):
                out[sess] = (root, [int(g) for g in got if g is not None])
    return out


def price_before(bars: Bars, sess: date, iid: int, t_ns: int) -> float:
    """Close of the contract's last bar starting in [t - 15 min, t) (ruling C3); NaN when none."""
    got = bars.get((sess, iid))
    if got is None:
        return math.nan
    ts, cl = got
    i = int(np.searchsorted(ts, t_ns, side="left")) - 1
    if i < 0 or ts[i] < t_ns - STALE_NS:
        return math.nan
    return float(cl[i])


def pack_move(bars: Bars, sess: date, legs: Sequence[int], t0_ns: int) -> float:
    """dR: mean rate change of the pack legs from t0 - 5m to t0 + 30m, bp (ruling F7)."""
    a, b = t0_ns - MOVE_PRE * MIN_NS, t0_ns + MOVE_POST * MIN_NS
    ch = []
    for iid in legs:
        p0, p1 = price_before(bars, sess, iid, a), price_before(bars, sess, iid, b)
        if not (np.isfinite(p0) and np.isfinite(p1)):
            return math.nan
        ch.append(-(p1 - p0) * 100.0)
    return float(np.mean(ch)) if len(ch) == PACK[1] - PACK[0] + 1 else math.nan


# ------------------------------------------------------------------ calendar and ledger


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Sessions with a ZN front 15:00 mark (ruling C3)."""

    days: list[date]
    pos: dict[date, int]


def make_calendar(days: Iterable[date]) -> Calendar:
    """Calendar of sorted unique sessions."""
    ds = sorted(set(days))
    return Calendar(days=ds, pos={d: i for i, d in enumerate(ds)})


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Marks by root and contract, fronts, bars around items, costs and dv01."""

    marks: Mapping[str, Mapping[int, tuple[IntArray, FloatArray]]]
    fronts: Mapping[tuple[str, date], int]
    bars: Mapping[str, Bars]
    rt_bp: Mapping[str, float]
    dv01: Mapping[str, FloatArray]


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg: root, contract, side (+1 long), entry price and dv01 of the item's session."""

    root: str
    iid: int
    side: float
    entry_px: float
    dv01_bp: float


@dataclass(slots=True, kw_only=True)
class Book:
    """Trades and daily ledger entries of one arm."""

    trades: list[dict[str, Any]] = field(default_factory=list)
    entries: list[tuple[int, int, float, float, float]] = field(default_factory=list)
    dropped: dict[str, int] = field(default_factory=dict)

    def drop(self, why: str) -> None:
        """Count a trade not taken."""
        self.dropped[why] = self.dropped.get(why, 0) + 1


def marks_by_contract(
    marks: Mapping[tuple[date, int], float], cal: Calendar
) -> dict[int, tuple[IntArray, FloatArray]]:
    """Marks of each contract on calendar sessions, sorted by session index."""
    tmp: dict[int, list[tuple[int, float]]] = {}
    for (d, iid), px in marks.items():
        i = cal.pos.get(d)
        if i is not None:
            tmp.setdefault(iid, []).append((i, px))
    out: dict[int, tuple[IntArray, FloatArray]] = {}
    for iid, rows in tmp.items():
        rows.sort()
        out[iid] = (
            np.array([r[0] for r in rows], dtype=np.int64),
            np.array([r[1] for r in rows], dtype=float),
        )
    return out


def leg_points(
    entry_px: float, idx: IntArray, px: FloatArray, first: int, last: int
) -> tuple[IntArray, FloatArray] | None:
    """Points gained by a long leg at each mark in [first, last]; None without the exit mark."""
    sel = (idx >= first) & (idx <= last)
    i, p = idx[sel], px[sel]
    if len(i) == 0 or int(i[-1]) != last:
        return None
    return i, p - np.concatenate([[entry_px], p[:-1]])


def stress_side_bp(root: str, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, one side, bp of yield per 3k unit (ruling C6)."""
    s = futures_spec(root)
    dv01_usd = dv01_bp * 1e-4 * s.face_usd
    return s.tick * 100.0 / dv01_bp + FEE_USD_SIDE / dv01_usd


def add_trade(
    book: Book,
    mkt: Market,
    legs: Sequence[Leg],
    *,
    first: int,
    last: int,
    item_idx: int,
    info: Mapping[str, Any],
) -> bool:
    """Mark a two-leg trade to market and book it (rulings C5-C7); False (counted) when unpriced."""
    parts = []
    cost = stress = 0.0
    for leg in legs:
        got = mkt.marks[leg.root].get(leg.iid)
        led = None if got is None else leg_points(leg.entry_px, *got, first, last)
        if led is None or not (np.isfinite(leg.dv01_bp) and leg.dv01_bp > 0):
            book.drop("no_exit_mark")
            return False
        i, pts = led
        parts.append((i, leg.side * pts * 100.0 / leg.dv01_bp))
        cost += mkt.rt_bp[leg.root]
        stress += 2.0 * stress_side_bp(leg.root, leg.dv01_bp)
    daily: dict[int, float] = {}
    for i, g in parts:
        for k, v in zip(i.tolist(), g.tolist(), strict=True):
            daily[k] = daily.get(k, 0.0) + v
    tid = len(book.trades)
    lo, hi = min(daily), max(daily)
    for k, gk in daily.items():
        c = (0.5 if k == lo else 0.0) + (0.5 if k == hi else 0.0)
        book.entries.append((tid, k, gk, c * cost, c * stress))
    book.trades.append(
        {"tid": tid, "item_idx": item_idx, "gross": sum(daily.values()), "cost": cost}
        | {"stress": stress}
        | dict(info)
    )
    return True


# ------------------------------------------------------------------ signal table and arms


def signal_table(
    docs: Docs,
    *,
    rows: Sequence[int],
    refs: Mapping[str, IntArray],
    corpus_usable: BoolArray,
    packs: Mapping[date, tuple[str, list[int]]],
    stir: Bars,
) -> pd.DataFrame:
    """Per item: t0, reference, a, the alignment threshold, dR, its threshold (F4-F8)."""
    recs = []
    for r in rows:
        t0 = int(docs.ts[r])
        d, m = ny_minute(t0)
        ref = reference_of(docs, refs, r) if docs.texts[r] else -1
        leg = packs.get(d)
        d_r = math.nan if leg is None else pack_move(stir, d, leg[1], t0)
        recs.append(
            {
                "row": r,
                "t0": t0,
                "day": d,
                "minute": m,
                "ref": ref,
                "ref_age_days": (t0 - int(docs.ts[ref])) / (86400 * NS) if ref >= 0 else math.nan,
                "dR": d_r,
                "has_text": bool(docs.texts[r]),
            }
        )
    tab = pd.DataFrame(recs)
    pairs = [
        (int(row), int(ref), day.year)
        for row, ref, day in zip(tab["row"], tab["ref"], tab["day"], strict=True)
        if ref >= 0
    ]
    a = np.full(len(tab), np.nan)
    has = (tab["ref"] >= 0).to_numpy()
    if pairs:
        a[has] = alignment(docs.ts, docs.texts, corpus_usable, pairs)
    t0s = tab["t0"].tolist()
    a_thr = prior_median(t0s, a)
    d_r = tab["dR"].to_numpy(dtype=float)
    r_thr = prior_median(t0s, np.abs(d_r))
    aligned = np.isfinite(a) & np.isfinite(a_thr) & (a > a_thr)
    size_ok = np.isfinite(d_r) & np.isfinite(r_thr) & (np.abs(d_r) >= r_thr) & (d_r != 0)
    signal = np.isfinite(a) & np.isfinite(a_thr) & size_ok
    direction = np.where(signal, np.sign(d_r) * np.where(aligned, 1.0, -1.0), 0.0)
    return tab.assign(
        a=a, a_thr=a_thr, aligned=aligned, r_thr=r_thr, size_ok=size_ok, signal=signal
    ).assign(direction=direction)


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One FEDALIGN-1 arm (ruling F10)."""

    name: str
    table: str  # which signal table: h1, d1 (items-only corpus) or x1 (dated releases)
    hold: int
    only: str  # all, aligned or not_aligned


ARMS: Final = (
    Arm(name="H1", table="h1", hold=HOLD, only="all"),
    Arm(name="S1", table="h1", hold=HOLD, only="aligned"),
    Arm(name="S2", table="h1", hold=HOLD, only="not_aligned"),
    Arm(name="S3", table="h1", hold=0, only="all"),
    Arm(name="D1", table="d1", hold=HOLD, only="all"),
    Arm(name="X1", table="x1", hold=HOLD, only="all"),
)


def run_arm(arm: Arm, tab: pd.DataFrame, cal: Calendar, mkt: Market) -> Book:
    """Trades of one arm (rulings F9 and C4-C7)."""
    book = Book()
    n = len(cal.days)
    sel = tab.loc[tab["signal"]]
    if arm.only == "aligned":
        sel = sel.loc[sel["aligned"]]
    elif arm.only == "not_aligned":
        sel = sel.loc[~sel["aligned"]]
    for rec in sel.itertuples(index=False):
        i = cal.pos[rec.day]
        t_in = int(rec.t0) + ENTRY_MIN * MIN_NS
        entry_minute = int(rec.minute) + ENTRY_MIN
        if arm.hold == 0 and entry_minute > S3_LAST_ENTRY:
            book.drop("entry_after_1459")
            continue
        last = i + arm.hold
        if last >= n:
            book.drop("exit_after_end")
            continue
        legs = []
        for root, side in LEGS:
            f = mkt.fronts.get((root, rec.day))
            px = math.nan if f is None else price_before(mkt.bars[root], rec.day, f, t_in)
            legs.append(
                Leg(
                    root=root,
                    iid=-1 if f is None else f,
                    side=side * float(rec.direction),
                    entry_px=px,
                    dv01_bp=float(mkt.dv01[root][i]),
                )
            )
        if any(not np.isfinite(lg.entry_px) for lg in legs):
            book.drop("no_entry_price")
            continue
        first = i if entry_minute <= MARK_MINUTE else i + 1
        add_trade(
            book,
            mkt,
            legs,
            first=first,
            last=last,
            item_idx=i,
            info={
                "side": float(rec.direction),
                "aligned": bool(rec.aligned),
                "a": float(rec.a),
                "dR": float(rec.dR),
            },
        )
    return book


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling C8)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series."""
    sd = float(x.std(ddof=1)) if len(x) > 1 else 0.0
    return float(x.mean()) / sd * math.sqrt(252.0) if sd > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if np.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items() if np.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Frames:
    """Trades and ledger entries of one arm as frames."""

    trades: pd.DataFrame
    entries: pd.DataFrame


def frames(book: Book, cal: Calendar) -> Frames:
    """Trade and ledger frames with item dates."""
    cols = ["tid", "item_idx", "gross", "cost", "stress", "side", "aligned", "a", "dR"]
    tr = pd.DataFrame(book.trades, columns=cols) if book.trades else pd.DataFrame(columns=cols)
    tr = tr.assign(
        day=[cal.days[int(i)] for i in tr["item_idx"]],
        net=tr["gross"].astype(float) - tr["cost"].astype(float),
        net_stress=tr["gross"].astype(float) - tr["stress"].astype(float),
    )
    en = pd.DataFrame(book.entries, columns=["tid", "idx", "gross", "cost", "stress"])
    return Frames(trades=tr, entries=en)


def daily_series(
    fr: Frames, cal: Calendar, lo: date, hi: date, col: str = "net"
) -> tuple[IntArray, FloatArray]:
    """Daily ledger of the trades of items in [lo, hi] (ruling C7): session indices and values."""
    tids = fr.trades.loc[fr.trades["day"].between(lo, hi), "tid"]
    en = fr.entries.loc[fr.entries["tid"].isin(tids)]
    i0 = bisect.bisect_left(cal.days, lo)
    i1 = bisect.bisect_right(cal.days, hi) - 1
    if len(en):
        i1 = max(i1, int(en["idx"].max()))
    vals = {
        "net": en["gross"] - en["cost"],
        "gross": en["gross"],
        "net_stress": en["gross"] - en["stress"],
    }[col]
    s = vals.groupby(en["idx"]).sum()
    idx = np.arange(i0, i1 + 1, dtype=np.int64)
    return idx, np.asarray(s.reindex(idx, fill_value=0.0).to_numpy(), dtype=float)


def _mean(x: pd.Series) -> float:
    return float(x.mean()) if len(x) else math.nan


def window_stats(fr: Frames, cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    tr = fr.trades.loc[fr.trades["day"].between(lo, hi)]
    n = len(tr)
    out: dict[str, Any] = {"trades": n}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    _, daily = daily_series(fr, cal, lo, hi)
    _, d_gross = daily_series(fr, cal, lo, hi, "gross")
    _, d_stress = daily_series(fr, cal, lo, hi, "net_stress")
    yrs = np.array([d.year for d in tr["day"]])
    total = float(tr["net"].sum())
    by_year = tr.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    srt = np.sort(daily)
    ex5 = srt[: max(len(srt) - BEST_N, 0)]
    span_years = ((hi - lo).days + 1) / 365.25
    flat, steep = tr["side"] > 0, tr["side"] < 0
    al = tr["aligned"].astype(bool)
    return out | {
        "gross": r4(_mean(tr["gross"])),
        "net": r4(_mean(tr["net"])),
        "net_stress": r4(_mean(tr["net_stress"])),
        "gross_over_rt": r4(_mean(tr["gross"]) / _mean(tr["cost"])),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(d_gross)),
        "t_floored_stress": r4(floored_t(d_stress)),
        "sharpe_daily": r4(sharpe(daily)),
        "sd_net_trade": r4(float(tr["net"].std(ddof=1))) if n > 1 else math.nan,
        "hit_rate": r4(float((tr["net"] > 0).mean())),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
        "trades_per_year": r4(n / span_years),
        "flattener": {"n": int(flat.sum()), "net": r4(_mean(tr.loc[flat, "net"]))},
        "steepener": {"n": int(steep.sum()), "net": r4(_mean(tr.loc[steep, "net"]))},
        "aligned": {"n": int(al.sum()), "net": r4(_mean(tr.loc[al, "net"]))},
        "not_aligned": {"n": int((~al).sum()), "net": r4(_mean(tr.loc[~al, "net"]))},
        "mean_alignment": r4(_mean(tr["a"].astype(float))),
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
    }


def l0_gates(dev: Mapping[str, Any], fr: Frames) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling C9)."""
    lo, hi = WINDOWS["development"]
    tr = fr.trades.loc[fr.trades["day"].between(lo, hi)]
    if len(tr) == 0:
        return {"pass": False, "underpowered": True, "verdict": "no trades"}
    yrs = np.array([d.year for d in tr["day"]])
    sub = {}
    for k, (a, b) in SUBPERIODS.items():
        m = (yrs >= a) & (yrs <= b)
        sub[k] = r4(float(tr.loc[m, "net"].mean())) if m.any() else math.nan
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    sd = float(tr["net"].std(ddof=1)) if len(tr) > 1 else math.nan
    mde = 2.0 * sd / math.sqrt(4.0 * dev["trades_per_year"])
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(np.isfinite(mde) and mde <= dev["net"]),
    }
    under = dev["trades"] < UNDERPOWERED_N
    ok = all(g.values())
    return {
        "gates": g,
        "subperiod_net": sub,
        "subperiods_positive": pos,
        "val_mde": r4(mde),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": ("pass, underpowered" if under else "pass") if ok else "fail",
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], corr: float) -> dict[str, Any]:
    """Batch 16 admission with the CLOCKWF-1 correlation, plus recent net > 0 (ruling C10)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(np.isfinite(x) and x > 0)

    c = {
        "dev_net_gt_0": pos(dev.get("net", math.nan)),
        "val_net_gt_0": pos(val.get("net", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "clockwf1_corr_lt_0p3": bool(np.isfinite(corr) and corr < ADMIT_CORR),
    }
    admitted = all(c.values())
    recent = pos(rec.get("net", math.nan))
    return {
        "checks": c,
        "batch16_admitted": admitted,
        "recent_net_gt_0": recent,
        "book_candidate": admitted and recent,
    }


# ------------------------------------------------------------------ CLOCKWF-1


def load_frozen() -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash (ruling C11)."""
    sha = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if sha != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b50j", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, dict[str, Any]]:
    """CLOCKWF-1's 2019-2024 daily net from the frozen functions (test years 2019-2024)."""
    f = load_frozen()
    cfg = f.make_config(CW_YEARS, post_pass=False)
    inp = f.load_inputs(cfg)
    m = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=CW_YEARS,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    sel = np.isin(inp.cal.year, list(CW_YEARS))
    days = [d for d, s in zip(inp.cal.days, sel, strict=True) if s]
    net = pd.Series(m.net["full"][sel], index=days)
    info = {
        "sessions": len(days),
        "sharpe_2019_2024": r4(f.sharpe(net.to_numpy())),
        "latest_date_loaded": max(f.LOADED.values()),
    }
    return net, info


def corr_with(fr: Frames, cal: Calendar, cw: pd.Series) -> float:
    """Daily correlation of an arm (items 2019-2024) with CLOCKWF-1 on its sessions."""
    idx, vals = daily_series(fr, cal, date(2019, 1, 1), date(2024, 12, 31))
    mine = pd.Series(vals, index=[cal.days[int(i)] for i in idx])
    x = mine.reindex(cw.index, fill_value=0.0).to_numpy(dtype=float)
    y = cw.to_numpy(dtype=float)
    if x.std() == 0 or y.std() == 0:
        return math.nan
    return float(np.corrcoef(x, y)[0, 1])


# ------------------------------------------------------------------ item diagnostics


def item_counts(tab: pd.DataFrame, windows: Mapping[str, tuple[date, date]]) -> dict[str, Any]:
    """Counts at each signal step and alignment means (traded counts are in the arm stats)."""
    out: dict[str, Any] = {}
    for w, (lo, hi) in windows.items():
        t = tab.loc[tab["day"].between(lo, hi)]
        scored = t.loc[np.isfinite(t["a"])]
        past = scored.loc[np.isfinite(scored["a_thr"])]
        valid = t.loc[np.isfinite(t["dR"])]
        sig = t.loc[t["signal"]]
        out[w] = {
            "items": len(t),
            "with_text": int(t["has_text"].sum()),
            "with_reference": int((t["ref"] >= 0).sum()),
            "scored": len(scored),
            "past_alignment_burn_in": len(past),
            "aligned_of_past_burn_in": int(past["aligned"].sum()),
            "valid_dR": len(valid),
            "past_size_burn_in": int(np.isfinite(valid["r_thr"]).sum()),
            "signals": len(sig),
            "signals_aligned": int(sig["aligned"].sum()),
            "signals_not_aligned": int((~sig["aligned"]).sum()),
            "mean_a_scored": r4(_mean(scored["a"])),
            "median_a_scored": r4(float(scored["a"].median())) if len(scored) else math.nan,
            "mean_a_signals": r4(_mean(sig["a"])),
            "median_ref_age_days": r4(float(t["ref_age_days"].median()))
            if t["ref_age_days"].notna().any()
            else math.nan,
            "median_abs_dR_bp": r4(float(valid["dR"].abs().median())) if len(valid) else math.nan,
            "signals_hawkish_move": int((sig["dR"] > 0).sum()),
        }
    return out


# ------------------------------------------------------------------ main


def load_market(
    cfg: RunConfig, item_days: Sequence[date]
) -> tuple[Calendar, Market, dict[date, tuple[str, list[int]]]]:
    """Calendar, marks, fronts, bars around items, costs, dv01 and the STIR pack map."""
    end = cfg.data_end
    roots = ("ZT", "ZN")
    fronts = read_fronts(roots, end)
    raw = {r: read_marks(r, end) for r in roots}
    cal = make_calendar(d for (d, i) in raw["ZN"] if fronts.get(("ZN", d)) == i)
    days = sorted({d for d in item_days if d in cal.pos})
    packs = pack_ids(days, end)
    stir: dict[Any, Any] = {}
    for root in ("GE", "SR3"):
        want = [(d, iid) for d in days if d in packs and packs[d][0] == root for iid in packs[d][1]]
        stir |= read_bars(root, want, end)
    bars = {
        r: read_bars(r, [(d, fronts[(r, d)]) for d in days if (r, d) in fronts], end) for r in roots
    }
    bars["STIR"] = stir
    desk = desk_cost.load()
    curve = load_gsw_curve()
    curve = curve.loc[curve["date"].dt.date <= end].reset_index(drop=True)
    guard("gsw_curve", curve["date"].dt.date, end)
    mkt = Market(
        marks={r: marks_by_contract(raw[r], cal) for r in roots},
        fronts=fronts,
        bars=bars,
        rt_bp={r: float(desk[r].round_trip_bp(DV01_K)) for r in roots},
        dv01={
            r: futures_dv01_bp_series(r, list(cal.days), curve=curve).to_numpy(dtype=float)
            for r in roots
        },
    )
    return cal, mkt, packs


def arm_results(
    books: Mapping[str, Book], cal: Calendar, cfg: RunConfig, cw: pd.Series | None
) -> dict[str, Any]:
    """Statistics, gates, admission, correlation and Holm of every arm."""
    out: dict[str, Any] = {"arms": {}}
    for a, b in books.items():
        fr = frames(b, cal)
        st = {w: window_stats(fr, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        res: dict[str, Any] = {"stats": st, "not_taken": dict(b.dropped)}
        if not cfg.post_pass and cw is not None:
            corr = corr_with(fr, cal, cw)
            res["clockwf1_corr_2019_2024"] = r4(corr)
            res["l0"] = l0_gates(st["development"], fr)
            res["book"] = book_checks(st, corr)
        out["arms"][a] = res
    out["holm"] = {
        w: holm(
            {a: p_two(out["arms"][a]["stats"][w].get("t_floored", math.nan)) for a in HOLM_ARMS}
        )
        for w in cfg.windows
    }
    return out


def run(cfg: RunConfig) -> dict[str, Any]:
    """The card on one calendar; writes the results file (and trials on the sealed run)."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    end = cfg.data_end
    docs = load_docs(end)
    # sessions are needed for the item filter; the ZN marks define them (ruling C3)
    fronts_zn = read_fronts(("ZN",), end)
    zn_marks = read_marks("ZN", end)
    sessions = {d for (d, i) in zn_marks if fronts_zn.get(("ZN", d)) == i}
    items = select_items(docs, sessions, end)
    cal, mkt, packs = load_market(cfg, [ny_minute(int(docs.ts[r]))[0] for r in items.dated])
    refs = chair_refs(docs)
    has_text = np.array([bool(t) for t in docs.texts])
    in_items = np.zeros(len(docs.texts), dtype=bool)
    in_items[items.clock] = True
    stir = mkt.bars["STIR"]
    tables = {
        "h1": signal_table(
            docs, rows=items.clock, refs=refs, corpus_usable=has_text, packs=packs, stir=stir
        ),
        "d1": signal_table(
            docs,
            rows=items.clock,
            refs=refs,
            corpus_usable=has_text & in_items,
            packs=packs,
            stir=stir,
        ),
        "x1": signal_table(
            docs, rows=items.dated, refs=refs, corpus_usable=has_text, packs=packs, stir=stir
        ),
    }
    books = {arm.name: run_arm(arm, tables[arm.table], cal, mkt) for arm in ARMS}
    cw, cw_info = (None, {}) if cfg.post_pass else clockwf1_book()
    card = arm_results(books, cal, cfg, cw)
    card["items"] = {
        "filter_steps": items.steps,
        "signal_steps_h1": item_counts(tables["h1"], cfg.windows),
        "signal_steps_x1": item_counts(tables["x1"], cfg.windows),
        "text_source": {s: docs.source.count(s) for s in sorted(set(docs.source))},
        "h1_vs_d1_aligned_agreement": r4(
            float((tables["h1"]["aligned"] == tables["d1"]["aligned"]).mean())
        ),
    }
    h1 = card["arms"]["H1"]
    h1_pass = bool(
        not cfg.post_pass and h1.get("l0", {}).get("pass") and h1["book"]["book_candidate"]
    )
    results: dict[str, Any] = {
        "screen": "L0 batch 50 screen J",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "config": {
            "data_end": end.isoformat(),
            "post_pass_read": cfg.post_pass,
            "windows": {w: [a.isoformat(), b.isoformat()] for w, (a, b) in cfg.windows.items()},
        },
        "seal": {"latest_date_loaded": dict(LOADED)},
        "calendar": {
            "sessions": len(cal.days),
            "first": cal.days[0].isoformat(),
            "last": cal.days[-1].isoformat(),
        },
        "clockwf1": cw_info,
        "h1_pass": h1_pass,
        CARD: card,
    }
    if max(LOADED.values()) > end.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    (HERE / cfg.out_name).write_text(json.dumps(clean(results), indent=1) + "\n")
    if not cfg.post_pass:
        write_trials(results, code)
    return results


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


METRICS: Final[tuple[tuple[str, str, str], ...]] = (
    ("trades", "count", "trades"),
    ("gross", "bp", "mean gross bp/trade (two legs, 3k DV01 each)"),
    ("net", "bp", "mean net bp/trade, desk-v1 3k per leg"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("net_stress", "bp", "mean net bp/trade, one tick per side + fees"),
    ("gross_over_rt", "ratio", "mean gross / mean desk-v1 round trip"),
    ("sharpe_daily", "ratio", "annualised Sharpe of the daily net ledger"),
    ("mean_alignment", "ratio", "mean TF-IDF cosine alignment of traded items"),
)


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """One row per arm x sample x metric (finite values only)."""
    rows: list[dict[str, Any]] = []

    def row(
        cid: str, sample: str, metric: str, *, value: Any, unit: str, n: int, note: str
    ) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": f"L0 batch 50 screen J (Claude): {note}; rulings in b50j/REPORT.md",
            }
        )

    for arm, res in results[CARD]["arms"].items():
        cid = f"{CARD}/{arm}/{TAG}"
        st = res["stats"]
        for w, s in st.items():
            n = int(s["trades"])
            for key, unit, note in METRICS:
                row(cid, w, key, value=s.get(key), unit=unit, n=n, note=note)
        n_of = {w: int(st[w]["trades"]) for w in ("development", "validation", "recent")}
        extra = (
            ("development", "l0_pass", float(res["l0"]["pass"]), "pass",
             f"L0 verdict {res['l0']['verdict']}"),
            ("validation", "batch16_admitted", float(res["book"]["batch16_admitted"]), "pass",
             "batch 16 admission with the CLOCKWF-1 correlation"),
            ("recent", "recent_net_gt_0", float(res["book"]["recent_net_gt_0"]), "pass",
             "recent net > 0"),
            ("validation", "corr_clockwf1_2019_2024", res["clockwf1_corr_2019_2024"], "ratio",
             "daily correlation with CLOCKWF-1's 2019-2024 book (items 2019-2024)"),
        )  # fmt: skip
        for sample, metric, val, unit, note in extra:
            row(cid, sample, metric, value=val, unit=unit, n=n_of[sample], note=note)
    return rows


def write_trials(results: Mapping[str, Any], code: str) -> None:
    """Write ``trials.jsonl`` (JSON-cleaned results)."""
    rows = trial_rows(clean(results), code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: the sealed run, or ``--post-pass-read`` (refused without an H1 pass)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument(
        "--post-pass-read",
        action="store_true",
        help="single frozen read after an H1 pass: load to 2026-11-30, report 2025-2026",
    )
    args = ap.parse_args(argv)
    if args.post_pass_read:
        try:
            check_post_pass(HERE / OUT_DEFAULT, HERE / OUT_POSTPASS)
        except PostPassRefusedError as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
    cfg = make_config(post_pass=args.post_pass_read)
    res = run(cfg)
    show: dict[str, Any] = {"out": cfg.out_name, "latest_date_loaded": max(LOADED.values())}
    show[CARD] = {
        a: {
            w: {k: s.get(k) for k in ("trades", "gross", "net", "t_floored")}
            for w, s in r["stats"].items()
        }
        for a, r in res[CARD]["arms"].items()
    }
    print(json.dumps(clean(show), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
