"""EQS-1H L0: EQS-1's frozen rule on 1990-2008 with a GSW forward-rate proxy for the STIR leg.

Pre-registration: ``research/signals/EQS-1H/L0/README.md`` (rule, windows and pass rule fixed before
this script ran). Two steps:

- ``fetch`` downloads the public inputs (S&P 500 daily closes from Yahoo via yfinance; FRED DFF and
  DFEDTAR; the Federal Reserve's target-change tables and historical FOMC pages) into
  ``<data-root>/eqs1h/`` with a manifest (URL, UTC time, SHA-256). Nothing there is committed.
- ``run`` computes every statistic of the README and writes ``results.json`` beside this file. The
  GSW curve is parsed row by row and parsing stops at the first row after the last exit.

Units: bp of rate x units (1 unit = USD 3k DV01). Prices are futures-like, P = 100 - F, so a long
gains when the forward rate F falls.

Usage: uv run --locked python research/signals/EQS-1H/L0/eqs1h_l0.py {fetch,run} [--data-root P]
"""

import argparse
import bisect
import csv
import hashlib
import html
import json
import math
import re
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.gsw import zero_yield

HERE = Path(__file__).resolve().parent
FIRST_DECISION, LAST_DECISION = pd.Period("1990-01", "M"), pd.Period("2008-12", "M")
FIRST_MARK, LAST_MARK = FIRST_DECISION - 1, LAST_DECISION + 3
CURVE_STOP = date(2009, 4, 1)  # no curve row on or after this date is parsed (last exit 2009-03-31)
STATEMENT_ERA = date(1994, 2, 4)  # last day of the first meeting with a released statement
WINDOWS = {
    "full": (pd.Period("1990-01", "M"), pd.Period("2008-12", "M")),
    "1990-1999": (pd.Period("1990-01", "M"), pd.Period("1999-12", "M")),
    "2000-2008": (pd.Period("2000-01", "M"), pd.Period("2008-12", "M")),
}
PARAMS = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
DAYS_PER_YEAR = 365.25
COST_BP = 0.6  # tick-v1 at the 0.005 deferred Eurodollar tick (EQS-1 Amendment 2), per unit weight
STRESS_BP = 0.85  # 1.5 ticks + fee
UNIT_USD = 3000.0
CAP_FALL = 0.10
G1_FLOOR = 1.00
G2_LEVEL = 3.0
HIKE_DAYS = 183
N_PERM = 20_000
SEED = 20261206
HOLD = 3
CM_MATURITY = {False: 1.25, True: 2.25}  # constant-maturity proxy, by routed
FETCH_HEADERS = {"User-Agent": "Mozilla/5.0 (research data download)"}
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
FED = "https://www.federalreserve.gov/monetarypolicy/"
MONTHS = {
    name: i + 1
    for i, name in enumerate([
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ])
}  # fmt: skip


# ---------------------------------------------------------------------------------------- fetch
def fetch(root: Path) -> None:
    """Download every public input into ``root / 'eqs1h'`` and write ``manifest.json``."""
    import yfinance as yf  # noqa: PLC0415 - only the fetch step needs the network client

    out = root / "eqs1h"
    out.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, str]] = []

    def save(name: str, url: str, payload: bytes) -> None:
        (out / name).write_bytes(payload)
        manifest.append({"file": name, "url": url, "downloaded_utc": _now(),
                         "sha256": hashlib.sha256(payload).hexdigest()})  # fmt: skip

    hist = yf.Ticker("^GSPC").history(
        start="1989-11-01", end="2009-05-01", interval="1d", auto_adjust=False
    )
    if hist.empty:
        msg = "Yahoo returned no ^GSPC rows"
        raise RuntimeError(msg)
    frame = pd.DataFrame(
        {"date": [ts.date().isoformat() for ts in hist.index], "close": hist["Close"].to_numpy()}
    )
    save(
        "gspc_yahoo.csv",
        "yfinance Ticker('^GSPC').history(1989-11-01..2009-05-01, 1d, auto_adjust=False)",
        frame.to_csv(index=False).encode(),
    )
    for series in ("DFF", "DFEDTAR"):
        save(f"{series.lower()}.csv", FRED.format(series), _get(FRED.format(series)))
    for page in ("openmarket.htm", "openmarket_archive.htm"):
        save(page, FED + page, _get(FED + page))
    for year in range(1989, 2010):
        page = f"fomchistorical{year}.htm"
        save(page, FED + page, _get(FED + page))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers=FETCH_HEADERS)
    with urllib.request.urlopen(request, timeout=60) as response:
        return bytes(response.read())


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------------------- inputs
def read_spx(path: Path) -> pd.Series:
    """S&P 500 closes by session date (ascending, positive, unique)."""
    frame = pd.read_csv(path, dtype={"date": "str", "close": "float64"})
    closes = pd.Series(
        frame["close"].to_numpy(), index=[date.fromisoformat(d) for d in frame["date"]]
    )
    if closes.index.has_duplicates or not closes.index.is_monotonic_increasing:
        msg = "S&P dates must be unique and ascending"
        raise ValueError(msg)
    if closes.isna().any() or (closes <= 0).any():
        msg = "S&P closes must be positive"
        raise ValueError(msg)
    return closes


def read_fred(path: Path) -> pd.Series:
    """A FRED graph CSV as a float Series by date (missing values '.' dropped)."""
    frame = pd.read_csv(path, dtype="str")
    values = pd.to_numeric(frame.iloc[:, 1], errors="coerce")
    out = pd.Series(values.to_numpy(), index=[date.fromisoformat(d) for d in frame.iloc[:, 0]])
    return out.dropna()


def read_macro(path: Path) -> pd.Series:
    """A ``data/macro`` CSV (comment lines start with '#') as a float Series by date."""
    frame = pd.read_csv(path, comment="#", dtype="str")
    values = pd.to_numeric(frame.iloc[:, 1], errors="coerce")
    out = pd.Series(values.to_numpy(), index=[date.fromisoformat(d) for d in frame.iloc[:, 0]])
    return out.dropna()


def read_curve(path: Path) -> pd.DataFrame:
    """GSW rows before ``CURVE_STOP`` with all six parameters; stops at the first later row."""
    keep = (*PARAMS, "SVENY01", "SVENY02")
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        header = next((r for r in reader if r and r[0].strip().upper() == "DATE"), None)
        if header is None:
            msg = f"no Date header in {path}"
            raise ValueError(msg)
        cols = {name.strip().upper(): i for i, name in enumerate(header)}
        if missing := set(keep) - set(cols):
            msg = f"missing columns {sorted(missing)}"
            raise ValueError(msg)
        last: date | None = None
        for raw in reader:
            day = date.fromisoformat(raw[0])
            if day >= CURVE_STOP:
                break
            if last is not None and day <= last:
                msg = f"curve dates do not rise at {day}"
                raise ValueError(msg)
            last = day
            if day >= date(1989, 10, 1):
                rows.append({"date": day} | {k: _num(raw[cols[k]]) for k in keep})
    frame = pd.DataFrame(rows)
    ok = frame.loc[:, list(PARAMS)].notna().all(axis=1)
    return frame.loc[ok].reset_index(drop=True)


def _num(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return math.nan


def _page_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"<script.*?</script>", " ", raw, flags=re.DOTALL)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def target_changes(root: Path) -> list[tuple[date, int]]:
    """Target changes 1990-2008 from the Fed's tables: (date, +1 increase / -1 decrease)."""
    text = _page_text(root / "openmarket.htm") + " " + _page_text(root / "openmarket_archive.htm")
    out: set[tuple[date, int]] = set()
    for year in range(1990, 2009):
        block = re.search(rf"\b{year} Date Increase Decrease Level \(%\)(.*?)Back to", text)
        if block is None:
            if year == 1993:  # no change in 1993: the archive has no 1993 table
                continue
            msg = f"no target table for {year}"
            raise ValueError(msg)
        for month, day, up, down in re.findall(
            r"([A-Z][a-z]+) (\d{1,2}) (\S+) (\S+) [\d.\-]+", block.group(1)
        ):
            sign = 1 if up != "..." else -1
            if (up == "...") == (down == "..."):
                msg = f"ambiguous change row {year} {month} {day}"
                raise ValueError(msg)
            out.add((date(year, MONTHS[month], int(day)), sign))
    return sorted(out)


@dataclass(frozen=True, slots=True, kw_only=True)
class FomcEntry:
    """One heading of a Fed historical FOMC page."""

    last_day: date
    scheduled: bool
    statement: date | None


def fomc_entries(root: Path) -> list[FomcEntry]:
    """Meetings and conference calls 1989-2009 with their last day and statement link date."""
    entries: list[FomcEntry] = []
    for year in range(1989, 2010):
        raw = (root / f"fomchistorical{year}.htm").read_text(encoding="utf-8", errors="replace")
        for part in re.split(r"<h5[^>]*>", raw)[1:]:
            head_html, _, body = part.partition("</h5>")
            head = html.unescape(re.sub(r"<[^>]+>", "", head_html)).strip()
            found = re.fullmatch(r"(.+?) (Meeting|Conference Call) - (\d{4})", head)
            if found is None:
                continue
            links = re.findall(r"<a[^>]*href=\"([^\"]*)\"[^>]*>(.*?)</a>", body, flags=re.DOTALL)
            stamp = next(
                (re.search(r"(19|20)\d{6}", h) for h, text in links
                 if "Statement" in text or "Press" in text),
                None,
            )  # fmt: skip
            statement = datetime.strptime(stamp.group(0), "%Y%m%d").date() if stamp else None
            entries.append(
                FomcEntry(
                    last_day=_last_day(found.group(1), int(found.group(3))),
                    scheduled=found.group(2) == "Meeting",
                    statement=statement,
                )
            )
    return entries


def _last_day(span: str, year: int) -> date:
    """'February 6-7' -> Feb 7; 'January 31-February 1' -> Feb 1; 'March 27' -> Mar 27."""
    tail = span.rsplit("-", maxsplit=1)[-1].strip()
    parts = tail.split()
    if len(parts) == 2:
        return date(year, MONTHS[parts[0]], int(parts[1]))
    return date(year, MONTHS[span.split(maxsplit=1)[0]], int(parts[0]))


def fomc_events(entries: Sequence[FomcEntry], changes: Sequence[tuple[date, int]]) -> list[date]:
    """Event days of README definition 4 (before the statement era: the day after a meeting)."""
    meeting_days = {e.last_day for e in entries if e.scheduled}
    events: set[date] = set()
    for e in entries:
        if e.scheduled:
            events.add(e.last_day if e.last_day >= STATEMENT_ERA else e.last_day + timedelta(1))
        elif e.statement is not None and e.statement >= STATEMENT_ERA:
            events.add(e.statement)
    events |= {d for d, _ in changes if d not in meeting_days}
    return sorted(events)


# ---------------------------------------------------------------------------------------- calendar
def third_wednesday(month: pd.Period) -> date:
    """Third Wednesday of a calendar month."""
    first = date(month.year, month.month, 1)
    return first + timedelta(days=(2 - first.weekday()) % 7 + 14)


def imm_month(decision: pd.Period, *, routed: bool) -> pd.Period:
    """EQS-1 definition 7: the IMM month in {m+9..m+11} (or {m+21..m+23} when routed)."""
    base = 21 if routed else 9
    found = [decision + k for k in range(base, base + 3) if (decision + k).month % 3 == 0]
    if len(found) != 1:
        msg = f"no unique IMM month for {decision}"
        raise ValueError(msg)
    return found[0]


@dataclass(frozen=True, slots=True, kw_only=True)
class Decision:
    """One month-end decision with its gates and full-unit outcomes (bp of rate)."""

    month: pd.Period
    session: date
    r_main: float
    r_latency: float
    r_full: float
    effr: float
    core_yoy: float
    core_yoy_lag6: float
    hike_recent: bool
    g2_on: bool
    routed: bool
    imm: pd.Period
    inc: tuple[float, float, float]  # 100 x (F(d_{m+j-1}) - F(d_{m+j})), j = 1..3
    inc_cm: tuple[float, float, float]  # constant-maturity proxy, same sign
    rolldown: float  # 100 x (F_{S,E} - F_{S-3m,E-3m}) at entry

    @property
    def gross3(self) -> float:
        """Full-unit three-month gain of a long (bp)."""
        return sum(self.inc)


class Curves:
    """Month-end curve marks: the latest valid GSW row on or before a session."""

    def __init__(self, curve: pd.DataFrame) -> None:
        self.curve = curve
        self.dates = list(curve["date"])
        self.stale: list[dict[str, str]] = []

    def row(self, session: date) -> pd.DataFrame:
        """One-row frame of the mark for ``session`` (stale marks are recorded)."""
        i = bisect.bisect_right(self.dates, session) - 1
        if i < 0:
            msg = f"no curve on or before {session}"
            raise ValueError(msg)
        if self.dates[i] != session:
            self.stale.append({"session": session.isoformat(), "curve": self.dates[i].isoformat()})
        return self.curve.iloc[[i]].reset_index(drop=True)


def zy(row: pd.DataFrame, maturity: float) -> float:
    """Svensson zero yield (continuously compounded percent) of a one-row curve frame."""
    return float(zero_yield(row, maturity).iloc[0])


def forward(row: pd.DataFrame, asof: date, start: date, end: date) -> float:
    """Continuously compounded forward rate (percent) for [start, end] on the curve of ``asof``."""
    u1 = (start - asof).days / DAYS_PER_YEAR
    u2 = (end - asof).days / DAYS_PER_YEAR
    if u1 <= 0:
        msg = f"reference period starts before {asof}"
        raise ValueError(msg)
    return (zy(row, u2) * u2 - zy(row, u1) * u1) / (u2 - u1)


# ---------------------------------------------------------------------------------------- build
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything ``build_decisions`` needs."""

    spx: pd.Series
    events: list[date]
    dff: pd.Series
    core: pd.Series
    hikes: list[date]
    curves: Curves


def session_grid(spx: pd.Series) -> dict[pd.Period, date]:
    """Last S&P session of each month 1989-12 .. 2009-03."""
    last: dict[pd.Period, date] = {}
    for s in spx.index:  # ascending, so the last write per month is its last session
        last[pd.Period(s, freq="M")] = s
    months = pd.period_range(FIRST_MARK, LAST_MARK, freq="M")
    if missing := [str(m) for m in months if m not in last]:
        msg = f"months without S&P sessions: {missing}"
        raise ValueError(msg)
    return {m: last[m] for m in months}


def excluded_sessions(sessions: Sequence[date], events: Iterable[date]) -> set[date]:
    """T* (first session on or after the event) and the session before it, for every event."""
    out: set[date] = set()
    for ev in events:
        i = bisect.bisect_left(sessions, ev)
        if 0 < i < len(sessions):
            out |= {sessions[i], sessions[i - 1]}
    return out


def build_decisions(inp: Inputs) -> tuple[list[Decision], dict[str, Any]]:
    """One ``Decision`` per month 1990-01 .. 2008-12 plus data checks."""
    grid = session_grid(inp.spx)
    sessions = list(inp.spx.index)
    rets = inp.spx.pct_change()
    skip = excluded_sessions(sessions, inp.events)
    marks = {m: inp.curves.row(s) for m, s in grid.items()}
    out: list[Decision] = []
    for m in pd.period_range(FIRST_DECISION, LAST_DECISION, freq="M"):
        d, prev = grid[m], grid[m - 1]
        window = [s for s in sessions if prev < s <= d]
        kept = [s for s in window if s not in skip]
        r_main = float(np.prod([1 + rets[s] for s in kept]) - 1)
        r_lat = float(np.prod([1 + rets[s] for s in kept if s < d]) - 1)
        r_full = float(inp.spx[d] / inp.spx[prev] - 1)
        effr = float(inp.dff.loc[[t for t in inp.dff.index if t < d][-1]])
        yoy, yoy6 = _core(inp.core, m - 2)
        hike = any(d - timedelta(HIKE_DAYS) <= h <= d for h in inp.hikes)
        g2_on = not (yoy > G2_LEVEL and (yoy > yoy6 or hike))
        routed = effr < G1_FLOOR
        imm = imm_month(m, routed=routed)
        start, end = third_wednesday(imm), third_wednesday(imm + 3)
        f = [forward(marks[m + j], grid[m + j], start, end) for j in range(HOLD + 1)]
        cm = [zy(marks[m + j], CM_MATURITY[routed]) for j in range(HOLD + 1)]
        near = forward(marks[m], d, third_wednesday(imm - 3), start)
        out.append(
            Decision(
                month=m, session=d, r_main=r_main, r_latency=r_lat, r_full=r_full, effr=effr,
                core_yoy=yoy, core_yoy_lag6=yoy6, hike_recent=hike, g2_on=g2_on, routed=routed,
                imm=imm,
                inc=_steps(f), inc_cm=_steps(cm),
                rolldown=100 * (f[0] - near),
            )
        )  # fmt: skip
    checks = {
        "excluded_sessions": len(skip),
        "sveny_max_abs_diff_pctpt": max(
            max(abs(zy(r, 1.0) - float(r["SVENY01"].iloc[0])),
                abs(zy(r, 2.0) - float(r["SVENY02"].iloc[0])))
            for r in marks.values()
        ),
        "stale_curve_marks": inp.curves.stale,
    }  # fmt: skip
    return out, checks


def _steps(level: Sequence[float]) -> tuple[float, float, float]:
    """Monthly gains of a long, 100 x (level[j-1] - level[j]) for j = 1..3 (bp)."""
    a, b, c, d = level
    return 100 * (a - b), 100 * (b - c), 100 * (c - d)


def _core(core: pd.Series, k: pd.Period) -> tuple[float, float]:
    """Core CPI year-on-year at the latest month <= k and six months before it (percent)."""
    by_month = {
        pd.Period(t, freq="M"): float(v) for t, v in zip(core.index, core.to_numpy(), strict=True)
    }
    latest = max(p for p in by_month if p <= k)

    def yoy(p: pd.Period) -> float:
        return 100 * (by_month[p] / by_month[p - 12] - 1)

    return yoy(latest), yoy(latest - 6)


# ---------------------------------------------------------------------------------------- books
type Weights = dict[pd.Period, float]
type Incs = Callable[[Decision], Sequence[float]]


def _incs(d: Decision) -> Sequence[float]:
    return d.inc


def book(
    decs: Mapping[pd.Period, Decision],
    weights: Weights,
    *,
    window: tuple[pd.Period, pd.Period],
    hold: int = HOLD,
    cost: float = COST_BP,
    incs: Incs = _incs,
) -> pd.DataFrame:
    """Monthly book (gross, cost, net, exposure) over the window's book months."""
    first, last = window
    months = pd.period_range(first + 1, last + hold, freq="M")
    gross = dict.fromkeys(months, 0.0)
    costs = dict.fromkeys(months, 0.0)
    expo = dict.fromkeys(months, 0.0)
    for m, w in weights.items():
        if w == 0 or not first <= m <= last:
            continue
        path = incs(decs[m])
        for j in range(1, hold + 1):
            gross[m + j] += w * path[j - 1]
            expo[m + j] += w
        costs[m + 1] += w * cost
    frame = pd.DataFrame({"gross": gross, "cost": costs, "exposure": expo})
    return frame.assign(net=frame["gross"] - frame["cost"])


def nw_t(x: Sequence[float] | np.ndarray) -> float:
    """Newey-West t of the mean, Bartlett weights, lag max(floor(4 (T/100)^(2/9)), 2)."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 10:
        return math.nan
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def series_stats(x: pd.Series) -> dict[str, float]:
    """Mean, sd, NW t, plain t, Sharpe, hit rate, worst month, max drawdown of a monthly series."""
    v = x.to_numpy(dtype=float)
    sd = float(v.std(ddof=1))
    nz = v[v != 0]
    cum = np.cumsum(v)
    return {
        "n_months": len(v), "mean_bp": float(v.mean()), "mean_usd": float(v.mean() * UNIT_USD),
        "sd_bp": sd, "nw_t": nw_t(v), "plain_t": float(v.mean() / (sd / math.sqrt(len(v)))),
        "sharpe_annual": float(v.mean() / sd * math.sqrt(12)),
        "hit_rate_nonzero": float((nz > 0).mean()) if len(nz) else math.nan,
        "worst_month_bp": float(v.min()),
        "max_drawdown_bp": float((np.maximum.accumulate(np.r_[0.0, cum]) - np.r_[0.0, cum]).max()),
    }  # fmt: skip


# ---------------------------------------------------------------------------------------- rules
type Signal = Callable[[Decision], float]
type Cell = Callable[[Decision], tuple[bool, ...]]


def r_main(d: Decision) -> float:
    """The registered signal (FOMC sessions excluded)."""
    return d.r_main


def by_routing(d: Decision) -> tuple[bool, ...]:
    """Cell of the matched benchmark: routing only (G2-on decisions)."""
    return (d.routed,)


def h1_weights(
    decs: Iterable[Decision], *, signal: Signal = r_main, gate: bool = True, scale: float = 3.0
) -> Weights:
    """min(-r / 0.10, 1) / scale after falls (G2 on unless ``gate`` is False); zero otherwise."""
    return {
        d.month: (min(-signal(d) / CAP_FALL, 1.0) / scale
                  if signal(d) < 0 and (d.g2_on or not gate) else 0.0)
        for d in decs
    }  # fmt: skip


def matched(
    decs: Iterable[Decision], weights: Weights, *, eligible: Callable[[Decision], bool], cell: Cell
) -> tuple[Weights, set[tuple[bool, ...]]]:
    """Amendment 2's benchmark: each cell's H1 weight spread evenly over its non-trigger months.

    Returns the benchmark weights and the orphan cells (H1 weight but no non-trigger month), which
    have no benchmark and are left out of the contrast (README Amendment 1).
    """
    total: dict[tuple[bool, ...], float] = {}
    idle: dict[tuple[bool, ...], list[pd.Period]] = {}
    for d in decs:
        if not eligible(d):
            continue
        c = cell(d)
        total[c] = total.get(c, 0.0) + weights[d.month]
        if weights[d.month] == 0:
            idle.setdefault(c, []).append(d.month)
    out: Weights = {}
    orphans: set[tuple[bool, ...]] = set()
    for c, w in total.items():
        if w > 0 and not idle.get(c):
            orphans.add(c)
            continue
        out |= dict.fromkeys(idle.get(c, []), w / len(idle[c]) if w > 0 else 0.0)
    return out, orphans


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """A rule to score: signal, gate use, hold and proxy."""

    signal: Signal = r_main
    gate: bool = True
    hold: int = HOLD
    scale: float = 3.0
    incs: Incs = _incs
    cost: float = COST_BP


def score(
    decs: Sequence[Decision], spec: Spec, window: tuple[pd.Period, pd.Period]
) -> dict[str, Any]:
    """H1 book, matched benchmark book and the timing contrast for one rule and window."""
    inside = [d for d in decs if window[0] <= d.month <= window[1]]
    by_m = {d.month: d for d in inside}
    w = h1_weights(inside, signal=spec.signal, gate=spec.gate, scale=spec.scale)
    eligible: Callable[[Decision], bool] = (lambda d: d.g2_on) if spec.gate else (lambda _d: True)
    cell: Cell = by_routing if spec.gate else (lambda d: (d.g2_on, d.routed))
    bench, orphans = matched(inside, w, eligible=eligible, cell=cell)
    paired = {
        m: (0.0 if eligible(by_m[m]) and cell(by_m[m]) in orphans else q) for m, q in w.items()
    }
    h1, mb, h1p = (
        book(by_m, x, window=window, hold=spec.hold, cost=spec.cost, incs=spec.incs)
        for x in (w, bench, paired)
    )
    contrast = h1p["net"] - mb["net"]
    elig = [d.month for d in inside if eligible(d)]
    return {"weights": w, "bench": bench, "h1": h1, "matched": mb, "contrast": contrast,
            "eligible": elig, "cell": cell, "by_m": by_m,
            "orphan_tranches": sum(q > 0 and paired[m] == 0 for m, q in w.items())}  # fmt: skip


def permutation_p(res: dict[str, Any], spec: Spec, rng: np.random.Generator) -> float:
    """One-sided p: H1 weights shuffled within cells over eligible decisions (book mean net)."""
    by_m, w = res["by_m"], res["weights"]
    t_months = len(res["h1"])
    cells: dict[tuple[bool, ...], list[pd.Period]] = {}
    for m in res["eligible"]:
        cells.setdefault(res["cell"](by_m[m]), []).append(m)
    obs = float(res["h1"]["net"].mean())
    draws = np.zeros(N_PERM)
    for members in cells.values():
        q = np.array([w[m] for m in members])
        pay = np.array([sum(spec.incs(by_m[m])[: spec.hold]) - spec.cost for m in members])
        perms = rng.permuted(np.tile(q, (N_PERM, 1)), axis=1)
        draws += perms @ pay
    draws /= t_months
    return float((1 + np.sum(draws >= obs - 1e-12)) / (N_PERM + 1))


def summarize(res: dict[str, Any], spec: Spec, rng: np.random.Generator | None) -> dict[str, Any]:
    """Statistics of H1, the matched benchmark and the contrast for one scored rule."""
    w = res["weights"]
    tr = [m for m, q in w.items() if q > 0]
    out: dict[str, Any] = {
        "tranches": len(tr),
        "tranches_routed": sum(res["by_m"][m].routed for m in tr),
        "mean_q": float(np.mean([w[m] for m in tr])) if tr else math.nan,
        "unit_months": float(res["h1"]["exposure"].sum()),
        "h1": series_stats(res["h1"]["net"]),
        "h1_gross_bp": float(res["h1"]["gross"].mean()),
        "h1_cost_bp": float(res["h1"]["cost"].mean()),
        "h1_per_unit_month_bp": float(res["h1"]["net"].sum() / res["h1"]["exposure"].sum())
        if tr else math.nan,
        "matched_mean_bp": float(res["matched"]["net"].mean()),
        "orphan_tranches_outside_contrast": res["orphan_tranches"],
        "contrast": series_stats(res["contrast"]),
    }  # fmt: skip
    if rng is not None:
        out["contrast"]["perm_p"] = permutation_p(res, spec, rng)
    return out


# ---------------------------------------------------------------------------------------- report
def full_report(decs: list[Decision], rng: np.random.Generator) -> dict[str, Any]:
    """Primary, halves and every reported line of README section 4."""
    out: dict[str, Any] = {}
    base = Spec()
    for name, win in WINDOWS.items():
        res = score(decs, base, win)
        sec: dict[str, Any] = {"H1": summarize(res, base, rng)}
        sec["H1"] |= _extras(decs, res, win)
        sec["stress_tick_1_5"] = summarize(score(decs, Spec(cost=STRESS_BP), win), base, None)
        for label, cell_routed in (("cell_effr_ge_1", False), ("cell_routed", True)):
            sec[label] = _cell(decs, win, routed=cell_routed, rng=rng)
        sec["benchmark_b_unconditional"] = _uncond(decs, win)
        variants = {
            "S3_one_month_hold": Spec(hold=1, scale=1.0),
            "no_G2": Spec(gate=False),
            "latency_signal_to_session_before": Spec(signal=lambda d: d.r_latency),
            "S6_full_month_signal": Spec(signal=lambda d: d.r_full),
            "constant_maturity_proxy": Spec(incs=lambda d: d.inc_cm),
        }
        for label, spec in variants.items():
            sec[label] = summarize(score(decs, spec, win), spec, rng)
        sec["g2_audit"] = _g2_audit(decs, win)
        out[name] = sec
    return out


def _extras(
    decs: list[Decision], res: dict[str, Any], win: tuple[pd.Period, pd.Period]
) -> dict[str, Any]:
    by_m, w, bench = res["by_m"], res["weights"], res["bench"]
    tr = sorted((m for m, q in w.items() if q > 0), key=lambda m: by_m[m].r_main)
    nets = {m: w[m] * (by_m[m].gross3 - COST_BP) for m in tr}
    best = max(nets, key=nets.__getitem__) if nets else None
    t_months = len(res["h1"])
    roll = sum(w[m] * by_m[m].rolldown for m in tr) / t_months

    def profile(weights: Weights) -> list[float]:
        tot = sum(weights.values())
        return [sum(q * by_m[m].inc[j] for m, q in weights.items()) / tot for j in range(3)]

    loyo = []
    for year in sorted({m.year for m in by_m}):
        keep = [d for d in decs if win[0] <= d.month <= win[1] and d.month.year != year]
        r = score(keep, Spec(), win)
        loyo.append(nw_t(r["contrast"].to_numpy()))
    thirds = [list(a) for a in np.array_split(np.array(tr, dtype=object), 3)] if tr else []
    outcomes = [by_m[m] for m in by_m]
    return {
        "decisions": len(outcomes),
        "zero_up_month": sum(d.g2_on and d.r_main >= 0 for d in outcomes),
        "zero_g2_off": sum(not d.g2_on for d in outcomes),
        "best_tranche": {"month": str(best), "net_bp_units": nets[best]} if best else None,
        "mean_without_best_bp": (res["h1"]["net"].sum() - nets[best]) / t_months if best else None,
        "rolldown_per_book_month_bp": roll,
        "h1_net_minus_rolldown_bp": float(res["h1"]["net"].mean()) - roll,
        "hold_profile_h1_bp_per_unit": profile({m: w[m] for m in tr}) if tr else None,
        "hold_profile_matched_bp_per_unit": profile({m: q for m, q in bench.items() if q > 0})
        if tr else None,
        "dose_thirds": [
            {"mean_r_pct": float(np.mean([by_m[m].r_main for m in t]) * 100),
             "mean_full_unit_3m_bp": float(np.mean([by_m[m].gross3 for m in t])), "n": len(t)}
            for t in thirds
        ],
        "loyo_contrast_nw_t_range": [float(np.nanmin(loyo)), float(np.nanmax(loyo))],
        "months_0_to_0p3pct_g2_on": sum(d.g2_on and 0 <= d.r_main < 0.003 for d in outcomes),
    }  # fmt: skip


def _cell(
    decs: list[Decision], win: tuple[pd.Period, pd.Period], *, routed: bool,
    rng: np.random.Generator,
) -> dict[str, Any]:  # fmt: skip
    inside = [d for d in decs if d.routed == routed]
    if not any(d.g2_on and d.r_main < 0 and win[0] <= d.month <= win[1] for d in inside):
        return {"tranches": 0}
    return summarize(score(inside, Spec(), win), Spec(), rng)


def _uncond(decs: list[Decision], win: tuple[pd.Period, pd.Period]) -> dict[str, Any]:
    by_m = {d.month: d for d in decs if win[0] <= d.month <= win[1]}
    w = {m: (1 / 3 if d.g2_on else 0.0) for m, d in by_m.items()}
    b = book(by_m, w, window=win)
    return {"book": series_stats(b["net"]),
            "per_unit_month_bp": float(b["net"].sum() / b["exposure"].sum())}  # fmt: skip


def _g2_audit(decs: list[Decision], win: tuple[pd.Period, pd.Period]) -> dict[str, Any]:
    inside = [d for d in decs if win[0] <= d.month <= win[1] and d.r_main < 0]
    out: dict[str, Any] = {}
    for label, on in (("down_g2_on", True), ("down_g2_off", False)):
        group = [d for d in inside if d.g2_on == on]
        q = np.array([min(-d.r_main / CAP_FALL, 1.0) / 3 for d in group])
        g = np.array([d.gross3 for d in group])
        out[label] = {
            "n": len(group),
            "gross_3m_bp_per_unit_weight": float(q @ g / q.sum()) if group else None,
            "months": [str(d.month) for d in group] if not on else None,
        }
    return out


def gate_counts(decs: list[Decision]) -> dict[str, Any]:
    """Gate states over all decisions (for the report)."""
    return {
        "g2_off_months": [str(d.month) for d in decs if not d.g2_on],
        "routed_months": [str(d.month) for d in decs if d.routed],
    }


def decision_rows(decs: list[Decision], weights: Weights) -> list[dict[str, Any]]:
    """Per-decision public record (S&P returns in percent, gates, contract, rate changes in bp)."""
    return [
        {"month": str(d.month), "session": d.session.isoformat(),
         "r_pct": round(100 * d.r_main, 4), "r_full_pct": round(100 * d.r_full, 4),
         "effr": d.effr, "core_yoy": round(d.core_yoy, 3),
         "core_yoy_lag6": round(d.core_yoy_lag6, 3),
         "hike_183d": d.hike_recent, "g2_on": d.g2_on, "routed": d.routed, "imm": str(d.imm),
         "q": round(weights[d.month], 6), "inc_bp": [round(x, 4) for x in d.inc],
         "rolldown_bp": round(d.rolldown, 4)}
        for d in decs
    ]  # fmt: skip


def run(root: Path, curve_path: Path) -> None:
    """Compute everything in README sections 3-4 and write ``results.json``."""
    raw = root / "eqs1h"
    spx = read_spx(raw / "gspc_yahoo.csv")
    dff = read_fred(raw / "dff.csv")
    tar = read_fred(raw / "dfedtar.csv")
    effr = read_macro(root / "macro" / "effr.csv")
    core = read_macro(root / "macro" / "core_cpi.csv")
    changes = target_changes(raw)
    entries = fomc_entries(raw)
    events = fomc_events(entries, changes)
    hikes = [d for d, prev, cur in zip(tar.index[1:], tar.to_numpy()[:-1], tar.to_numpy()[1:],
                                         strict=True) if cur > prev]  # fmt: skip
    table_hikes = {d for d, s in changes if s > 0}
    dfed_hikes = {h for h in hikes if 1990 <= h.year <= 2008}
    if dfed_hikes != table_hikes:
        msg = f"DFEDTAR hikes differ from the Fed table: {sorted(dfed_hikes ^ table_hikes)}"
        raise ValueError(msg)
    curves = Curves(read_curve(curve_path))
    inp = Inputs(spx=spx, events=events, dff=dff, core=core, hikes=hikes, curves=curves)
    decs, checks = build_decisions(inp)
    common = [
        t for t in effr.index if t in dff.index and date(2000, 7, 1) <= t <= date(2008, 12, 31)
    ]
    checks |= {
        "dff_vs_effr_csv_max_abs_diff": float(max(abs(dff[t] - effr[t]) for t in common)),
        "dff_vs_effr_csv_n": len(common),
        "dfedtar_hikes_1990_2008_match_fed_table": True,
        "hikes_used": [h.isoformat() for h in hikes if h.year >= 1989],
        "spx_sessions": [spx.index[0].isoformat(), spx.index[-1].isoformat(), len(spx)],
    }
    rng = np.random.default_rng(SEED)
    weights = h1_weights(decs)
    results = {
        "study": "EQS-1H L0",
        "run_utc": _now(),
        "units": "bp of rate x units; 1 unit = USD 3k DV01; cost tick-v1 0.6 bp per unit weight",
        "windows": {k: [str(a), str(b)] for k, (a, b) in WINDOWS.items()},
        "fomc_events": [e.isoformat() for e in events],
        "target_changes": [[d.isoformat(), s] for d, s in changes],
        "data_checks": checks,
        "gates": gate_counts(decs),
        "results": full_report(decs, rng),
        "decisions": decision_rows(decs, weights),
        "trials": [
            {"candidate_id": f"EQS-1H/{c}", "run_id": "claude-l0-20261206", "sample": "historical"}
            for c in ("H1/base", "S3/one_month", "D/no_G2", "D/latency", "D/S6_full_month",
                      "D/constant_maturity", "B/unconditional")
        ],
    }  # fmt: skip
    path = HERE / "results.json"
    path.write_text(json.dumps(_clean(results), indent=1, default=str) + "\n")
    print(f"wrote {path}")


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float):
        return None if not math.isfinite(obj) else round(obj, 6)
    if isinstance(obj, np.generic):
        return _clean(obj.item())
    return obj


def main() -> None:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("fetch", "run"))
    parser.add_argument("--data-root", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    root: Path = args.data_root
    if args.step == "fetch":
        fetch(root)
    else:
        run(root, root / "curves" / "feds200628.csv")


if __name__ == "__main__":
    main()
