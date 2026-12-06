"""EQS-1 round 1 (Claude): equity sell-offs and unpriced Fed easing in STIR futures.

Implements `research/signals/EQS-1/README.md` (pre-registration, definitions 1-13, sections 3-7)
on the study extract read through `ustalpha.studies.eqs1`. Development and validation only; the
holdout rows are absent from the extract.

Run: `USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/EQS-1/claude/study.py`.
Writes results.json, events.csv, book.csv, trials.jsonl and cum_book_eqs1.png next to this file.

Units: STIR prices are 100 minus a rate in percent, so 100 x (price change) is bp of rate. All
P&L is bp of rate x units (1 unit = USD 3k DV01); USD = 3,000 x bp. Times: CME session dates;
bar times converted from UTC to America/New_York. Every decision uses data up to its 15:00 mark.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import eqs1

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
RUN_ID = "claude-r1-20261205"
MARK_MIN = 14 * 60 + 59  # bar starting 14:59 New York: the C1 mark
LATENCY_MIN = 14 * 60 + 29  # diagnostic 6: the signal ends at the 14:29 bar close
FIRST_MIN = 14 * 60
UNIT_USD = 3000.0  # USD per bp of rate at 1 unit (USD 3k DV01)
FEE_USD = 2.50  # USD per contract per round trip (tick-v1)
USD_PER_BP = {"GE": 25.0, "SR3": 25.0, "ZQ": 41.67}
ZT_DURATION = 1.9  # secondary 5: price return -> bp of yield per unit of DV01
CAP_FALL = 0.10
TRANCHE_DIV = 3.0
HIKE_DAYS = 183
SEED = 20261205
N_BOOT = 5000
LAST_MONTH = pd.Period("2022-12", "M")
FIRST_DECISION = pd.Period("2010-07", "M")
BUFFER = (pd.Period("2022-10", "M"), pd.Period("2022-12", "M"))
WINDOWS = ("development", "validation")
GE_MONTH_CODE = {3: "H", 6: "M", 9: "U", 12: "Z"}


# ----------------------------------------------------------------------------------------------
# Small statistics
# ----------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Newey-West lag of the brief: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: Sequence[float] | np.ndarray, lag: int | None = None) -> float:
    """Newey-West (Bartlett) t of the mean; the brief's lag unless given."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 3:
        return math.nan
    q = nw_lag(n) if lag is None else lag
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(q, n - 1) + 1):
        s += 2 * (1 - k / (q + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def plain_t(x: Sequence[float] | np.ndarray) -> float:
    """Ordinary t of the mean (iid)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 2:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def circ_block_indices(n: int, block: int, rng: np.random.Generator) -> np.ndarray:
    """One circular block bootstrap draw of n indices."""
    starts = rng.integers(0, n, size=math.ceil(n / block))
    idx = (starts[:, None] + np.arange(block)[None, :]) % n
    return idx.ravel()[:n]


def boot_mean_ci(x: np.ndarray, block: int = 3) -> dict[str, float]:
    """Circular block bootstrap of the mean: 90% interval and P(mean <= 0)."""
    rng = np.random.default_rng(SEED)
    n = len(x)
    if n < 2 * block:
        return {"ci90_lo": math.nan, "ci90_hi": math.nan, "p_le_0": math.nan}
    means = np.array([x[circ_block_indices(n, block, rng)].mean() for _ in range(N_BOOT)])
    return {
        "ci90_lo": float(np.quantile(means, 0.05)),
        "ci90_hi": float(np.quantile(means, 0.95)),
        "p_le_0": float((means <= 0).mean()),
    }


def r6(x: float) -> float | None:
    """Round for JSON; NaN becomes null."""
    if x is None or not np.isfinite(x):
        return None
    return round(float(x), 6)


def max_drawdown(x: np.ndarray) -> float:
    """Largest peak-to-trough fall of the cumulative sum (positive number)."""
    c = np.concatenate([[0.0], np.cumsum(x)])
    return float((np.maximum.accumulate(c) - c).max())


# ----------------------------------------------------------------------------------------------
# Marks (definition 1 and 8)
# ----------------------------------------------------------------------------------------------


def quality_excluded(root: str) -> set[dt.date]:
    """Sessions excluded for ``root`` in quality.csv (action exclude, schema * or ohlcv-1m)."""
    q = pd.read_csv(eqs1.study_dir() / "quality.csv", dtype=str)
    q = q[(q["action"] == "exclude") & q["root"].isin(["*", root])]
    q = q[q["schema"].isin(["*", "ohlcv-1m"])]
    out: set[dt.date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        out.update(d.date() for d in pd.date_range(a, b, freq="D"))
    return out


def as_date(s: pd.Series) -> pd.Series:
    """Session dates as ``datetime.date``."""
    return pd.to_datetime(s).dt.date


def bar_marks(bars: pd.DataFrame, cutoff: int, root: str) -> pd.DataFrame:
    """Close of the last bar starting 14:00..cutoff (New York) per session, id and symbol.

    ``src`` is ``bar_mark`` when that bar starts exactly at ``cutoff`` and ``bar_fallback``
    otherwise. Sessions excluded in quality.csv for ``root`` have no mark.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    b = bars.assign(minute=minute, session=as_date(bars["session_date"]))
    b = b[(b["minute"] >= FIRST_MIN) & (b["minute"] <= cutoff)].sort_values("ts")
    last = b.groupby(["session", "instrument_id", "symbol"], sort=False).tail(1)
    last = last[~last["session"].isin(quality_excluded(root))]
    src = np.where(last["minute"] == cutoff, "bar_mark", "bar_fallback")
    return pd.DataFrame(
        {
            "session": last["session"].to_numpy(),
            "instrument_id": last["instrument_id"].astype("int64").to_numpy(),
            "symbol": last["symbol"].astype(str).to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
            "src": src,
        }
    )


# ----------------------------------------------------------------------------------------------
# Front-contract daily returns (definitions 1-2; ES and ZT)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class FrontSeries:
    """Daily C1 returns of a front-contract root on its grid G."""

    root: str
    grid: list[dt.date]
    ret: dict[dt.date, float]  # return ending at the session's mark
    contract: dict[dt.date, int]  # contract of that return (front on the session)
    marks: dict[tuple[dt.date, int], float]  # C1 mark by (session, id)
    roll_returns: int  # returns whose previous mark is the contract's second-contract mark
    stale_prev: list[str]  # returns whose previous mark came from an earlier session (listed)
    switches: list[dt.date]  # sessions on which the front changed


def front_series(root: str, bars: pd.DataFrame, rolls: pd.DataFrame) -> FrontSeries:
    """Build G, the C1 marks and single-contract daily returns of ES or ZT (definition 2)."""
    mk = bar_marks(bars, MARK_MIN, root)
    marks = {
        (s, i): p for s, i, p in zip(mk["session"], mk["instrument_id"], mk["price"], strict=True)
    }
    syms = {
        (s, i): y for s, i, y in zip(mk["session"], mk["instrument_id"], mk["symbol"], strict=True)
    }
    r = rolls[rolls["root"] == root].copy()
    r["session"] = as_date(r["session_date"])
    r = r.dropna(subset=["front_id"]).sort_values("session")
    front = {
        s: (int(i), str(y))
        for s, i, y in zip(r["session"], r["front_id"], r["front_symbol"], strict=True)
    }
    grid = [s for s, (i, y) in front.items() if marks.get((s, i)) is not None and syms[(s, i)] == y]
    by_contract: dict[int, list[dt.date]] = {}
    for s, i in sorted(marks):
        by_contract.setdefault(i, []).append(s)
    ret: dict[dt.date, float] = {}
    contract: dict[dt.date, int] = {}
    stale: list[str] = []
    n_roll = 0
    for prev, cur in pairwise(grid):
        c = front[cur][0]
        p_prev = marks.get((prev, c))
        if p_prev is None:
            earlier = [s for s in by_contract.get(c, []) if s < cur]
            if not earlier:
                msg = f"{root}: no earlier mark of contract {c} before {cur}"
                raise ValueError(msg)
            p_prev = marks[(earlier[-1], c)]
            stale.append(f"{cur}: previous mark of {front[cur][1]} from {earlier[-1]}")
        if front[prev][0] != c:
            n_roll += 1
        ret[cur] = marks[(cur, c)] / p_prev - 1.0
        contract[cur] = c
    switches = [b for a, b in pairwise(grid) if front[a][0] != front[b][0]]
    return FrontSeries(
        root=root,
        grid=grid,
        ret=ret,
        contract=contract,
        marks=marks,
        roll_returns=n_roll,
        stale_prev=stale,
        switches=switches,
    )


# ----------------------------------------------------------------------------------------------
# Decisions, signal and gates (definitions 3-5)
# ----------------------------------------------------------------------------------------------


def month_of(d: dt.date) -> pd.Period:
    """Calendar month of a date."""
    return pd.Period(year=d.year, month=d.month, freq="M")


def decision_sessions(grid: Sequence[dt.date]) -> dict[pd.Period, dt.date]:
    """d_m = the last G session of each calendar month (definition 3)."""
    out: dict[pd.Period, dt.date] = {}
    for s in grid:
        out[month_of(s)] = s
    return out


def fomc_excluded(grid: Sequence[dt.date], events: pd.DataFrame) -> set[dt.date]:
    """Sessions whose returns definition 4 removes.

    T* is the first G session on or after each statement date; the G session before T* goes too.
    """
    g = np.array(grid, dtype="datetime64[D]")
    out: set[dt.date] = set()
    for tau in pd.to_datetime(events["date"]).dt.date:
        i = int(np.searchsorted(g, np.datetime64(tau, "D"), side="left"))
        if i >= len(grid):
            continue
        out.add(grid[i])
        if i > 0:
            out.add(grid[i - 1])
    return out


def signal(
    es: FrontSeries, a: dt.date, b: dt.date, excluded: set[dt.date], last: float | None = None
) -> float:
    """Compounded ES return over G sessions a < j <= b, without the sessions in ``excluded``.

    ``last`` replaces the return of session b (diagnostic 6: ending at the 14:29 bar).
    """
    acc = 1.0
    for j in es.grid:
        if j <= a or j > b or j in excluded:
            continue
        acc *= 1.0 + (last if (last is not None and j == b) else es.ret[j])
    return acc - 1.0


def latency_last_return(
    es: FrontSeries, lat: dict[tuple[dt.date, int], float], d: dt.date
) -> float | None:
    """Return of session d ending at the 14:29 bar close of d's return contract (diagnostic 6)."""
    c = es.contract.get(d)
    if c is None or (d, c) not in lat:
        return None
    prev = es.grid[es.grid.index(d) - 1]
    p_prev = es.marks.get((prev, c))
    if p_prev is None:
        return None
    return lat[(d, c)] / p_prev - 1.0


@dataclass(frozen=True, slots=True, kw_only=True)
class Macro:
    """Gate inputs as read from the extract."""

    effr: pd.DataFrame
    cpi: pd.Series  # index Period (reference month) -> core CPI index
    hikes: list[dt.date]  # effective dates of target-range increases


def load_macro() -> Macro:
    """EFFR, core CPI and target-range increases from the extract."""
    e = eqs1.effr().dropna(subset=["effr"]).sort_values("date")
    c = eqs1.core_cpi().dropna(subset=["core_cpi"])
    cpi = pd.Series(
        c["core_cpi"].to_numpy(dtype=float), index=pd.PeriodIndex(c["date"], freq="M")
    ).sort_index()
    tr = eqs1.target_range()
    hikes = sorted(tr.loc[tr["direction"] == "increase", "effective_date"].dt.date)
    return Macro(effr=e, cpi=cpi, hikes=hikes)


def yoy(cpi: pd.Series, k: pd.Period) -> float:
    """pi_k = 100 (I_k / I_{k-12} - 1)."""
    return 100.0 * (cpi[k] / cpi[k - 12] - 1.0)


def gates(macro: Macro, d: dt.date, m: pd.Period) -> dict[str, Any]:
    """G1 and G2 inputs and states at decision session d of month m (definition 5)."""
    e = macro.effr[macro.effr["date"].dt.date < d]
    e_m = float(e["effr"].iloc[-1])
    e_date = e["date"].iloc[-1].date()
    avail = [k for k in macro.cpi.index if k <= m - 2]
    k = max(avail)
    pi_k = yoy(macro.cpi, k)
    pi_k6 = yoy(macro.cpi, k - 6)
    rising = pi_k > pi_k6
    recent = [h for h in macro.hikes if d - dt.timedelta(days=HIKE_DAYS) < h <= d]
    hiking = bool(recent)
    high = pi_k > eqs1.CORE_CPI_LIMIT_PCT
    return {
        "e_m": e_m,
        "effr_date": e_date,
        "cpi_ref": k,
        "pi_k": pi_k,
        "pi_k6": pi_k6,
        "rising": rising,
        "hiking": hiking,
        "last_hike": recent[-1] if recent else None,
        "g2_on": not (high and (rising or hiking)),
        "g2_rising_only_on": not (high and rising),
        "g2_hiking_only_on": not (high and hiking),
    }


def window_of(d: dt.date) -> str:
    """Window of a decision session (by d_m, `manifest()["windows"]`); buffer otherwise."""
    w = eqs1.manifest()["windows"]
    for name in ("development", "validation", "holdout"):
        a, b = (dt.date.fromisoformat(x) for x in w[name])
        if a <= d <= b:
            return name
    return "buffer"


def decision_table(
    es: FrontSeries, es_bars: pd.DataFrame, macro: Macro, events: pd.DataFrame
) -> pd.DataFrame:
    """One row per month-end decision 2010-07 .. 2022-12 with signals and gates."""
    dsess = decision_sessions(es.grid)
    excl = fomc_excluded(es.grid, events)
    lm = bar_marks(es_bars, LATENCY_MIN, "ES")
    lat_marks = dict(
        zip(zip(lm["session"], lm["instrument_id"], strict=True), lm["price"], strict=True)
    )
    rows = []
    for m in pd.period_range(FIRST_DECISION, LAST_MONTH, freq="M"):
        d, a = dsess[m], dsess[m - 1]
        lat = latency_last_return(es, lat_marks, d)
        g = gates(macro, d, m)
        rows.append(
            {
                "month": m,
                "d": d,
                "d_prev": a,
                "window": window_of(d),
                "r_h1": signal(es, a, d, excl),
                "r_full": signal(es, a, d, set()),
                "r_lat": signal(es, a, d, excl, last=lat) if lat is not None else math.nan,
                "n_fomc_excluded": sum(1 for j in es.grid if a < j <= d and j in excl),
                **g,
            }
        )
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------------------------
# Contract map and STIR marks (definitions 7-8)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """A resolved outright definition (or the ZT front-contract index)."""

    root: str
    instrument_id: int
    symbol: str
    tick: float
    named: str
    resolved_by: str


class Definitions:
    """Outright definitions, matched on id, symbol and date together."""

    def __init__(self, inst: pd.DataFrame) -> None:
        """Keep the definitions with their lives as dates."""
        i = inst.copy()
        i["first"] = i["first_seen"].dt.date
        i["last"] = i["last_seen"].dt.date
        i["exp_ym"] = i["expiration"].dt.year * 12 + i["expiration"].dt.month - 1
        self.inst = i
        self.lives: dict[tuple[int, str], list[tuple[dt.date, dt.date]]] = {}
        for iid, sym, a, b in zip(
            i["instrument_id"], i["raw_symbol"], i["first"], i["last"], strict=True
        ):
            self.lives.setdefault((int(iid), str(sym)), []).append((a, b))

    def valid(self, iid: int, sym: str, d: dt.date) -> bool:
        """True if a definition with this id and symbol covers session d."""
        return any(a <= d <= b for a, b in self.lives.get((iid, sym), []))

    def resolve(self, root: str, named: tuple[int, int], d: dt.date) -> Contract:
        """The definition of root with the named month's expiry month and a life covering d.

        GE definitions of contracts that were still listed in April 2023 carry the conversion
        date 2023-04-14 as their expiration; for them the symbol (GE + month code + year digit)
        is used instead, with the same life condition (flagged ``symbol``).
        """
        y, mth = eqs1.expiry_month(root, named)
        i = self.inst
        hit = i[
            (i["root"] == root)
            & (i["exp_ym"] == y * 12 + mth - 1)
            & (i["first"] <= d)
            & (i["last"] >= d)
        ]
        how = "expiry"
        if hit.empty and root == "GE":
            sym = f"GE{GE_MONTH_CODE[named[1]]}{named[0] % 10}"
            hit = i[
                (i["root"] == root)
                & (i["raw_symbol"] == sym)
                & (i["first"] <= d)
                & (i["last"] >= d)
            ]
            how = "symbol"
        if len(hit) != 1:
            msg = f"{root} named {named} at {d}: {len(hit)} definitions"
            raise ValueError(msg)
        h = hit.iloc[0]
        return Contract(
            root=root,
            instrument_id=int(h["instrument_id"]),
            symbol=str(h["raw_symbol"]),
            tick=float(h["min_price_increment"]),
            named=f"{named[0]}-{named[1]:02d}",
            resolved_by=how,
        )


class MarkStore:
    """STIR marks by (root, id, session): bar mark, bar fallback, settlement (definition 8)."""

    def __init__(self, defs: Definitions) -> None:
        """Empty store; call ``add_root`` for each STIR root."""
        self.defs = defs
        self.bars: dict[tuple[int, dt.date], tuple[float, str]] = {}
        self.settle: dict[tuple[int, dt.date], float] = {}
        self.rejected: dict[str, int] = {}

    def add_root(self, root: str, bars: pd.DataFrame, settles: pd.DataFrame) -> None:
        """Add the bar marks and settlements of a root, keeping rows valid on id+symbol+date."""
        mk = bar_marks(bars, MARK_MIN, root)
        ok = [
            self.defs.valid(i, y, s)
            for i, y, s in zip(mk["instrument_id"], mk["symbol"], mk["session"], strict=True)
        ]
        self.rejected[f"{root}_bar_marks"] = len(ok) - sum(ok)
        mk = mk[ok]
        for i, s, p, src in zip(
            mk["instrument_id"], mk["session"], mk["price"], mk["src"], strict=True
        ):
            self.bars[(int(i), s)] = (float(p), str(src))
        st = settles.assign(session=as_date(settles["trade_date"]))
        st = st[~st["session"].isin(quality_excluded(root))]
        st = (
            st.sort_values(["settle_final", "settle_at"])
            .groupby(["session", "instrument_id", "symbol"], sort=False)
            .tail(1)
        )
        ok2 = [
            self.defs.valid(int(i), str(y), s)
            for i, y, s in zip(st["instrument_id"], st["symbol"], st["session"], strict=True)
        ]
        self.rejected[f"{root}_settlements"] = len(ok2) - sum(ok2)
        st = st[ok2]
        for i, s, p in zip(st["instrument_id"], st["session"], st["settle_px"], strict=True):
            self.settle[(int(i), s)] = float(p)

    def mark(self, iid: int, d: dt.date, mode: str) -> tuple[float, str] | None:
        """Mark of contract iid on session d: hierarchy (``hier``) or settlement only."""
        if mode == "hier":
            b = self.bars.get((iid, d))
            if b is not None:
                return b
        s = self.settle.get((iid, d))
        return (s, "settlement") if s is not None else None


class ZtIndex:
    """ZT front-contract cumulative P&L index (bp of yield per unit DV01), as a price/100."""

    def __init__(self, zt: FrontSeries) -> None:
        """Cumulate the C1 returns of the ZT grid; the index is 0 on the first session."""
        acc = 0.0
        self.level: dict[dt.date, float] = {zt.grid[0]: 0.0}
        for s in zt.grid[1:]:
            acc += zt.ret[s] * 1e4 / ZT_DURATION
            self.level[s] = acc / 100.0
        self.switches = zt.switches
        self.grid = zt.grid

    def mark(self, d: dt.date) -> tuple[float, str] | None:
        """Index level at session d if ZT has a C1 mark there."""
        v = self.level.get(d)
        return (v, "zt_c1") if v is not None else None

    def rolls_inside(self, entry: dt.date, exit_: dt.date) -> int:
        """Roll sessions inside a hold.

        Counts switches j <= exit whose previous ZT grid session (the roll at 15:00) is after
        the entry session.
        """
        n = 0
        for j in self.switches:
            i = self.grid.index(j)
            if entry < self.grid[i - 1] and j <= exit_:
                n += 1
        return n


# ----------------------------------------------------------------------------------------------
# Rules, tranches and the monthly book (definitions 6, 9-13)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One evaluated variant."""

    cid: str
    signal: str = "r_h1"
    weight: str = "fall"  # fall | rally | sym | uncond | quintile | fall_full
    gate: str = "g2_on"  # g2_on | g2_rising_only_on | g2_hiking_only_on | none
    floor: float = eqs1.EFFR_FLOOR_PCT
    strict: bool = False
    near: tuple[int, ...] = eqs1.FOUR_QUARTERS
    far: tuple[int, ...] = eqs1.EIGHT_QUARTERS
    hold: int = 3
    instrument: str = "stir"  # stir | sr3 | zq | zt
    marks: str = "hier"  # hier | settle
    note: str = ""


@dataclass(slots=True, kw_only=True)
class Outcome:
    """One decision under one rule: tranche, zero or exclusion."""

    month: pd.Period
    d: dt.date
    window: str
    outcome: str
    reason: str
    r_m: float
    q: float = 0.0
    root: str = ""
    contract: str = ""
    named: str = ""
    horizon: str = ""
    resolved_by: str = ""
    entry: dt.date | None = None
    exit: dt.date | None = None
    entry_src: str = ""
    exit_src: str = ""
    mid_srcs: list[str] = field(default_factory=list)
    d_rate_bp: float = math.nan  # full-unit 100 x (P_exit - P_entry)
    path: list[float] = field(default_factory=list)  # book increments, months m+1..m+hold
    gross: float = 0.0
    cost: float = 0.0
    stress_cost: float = 0.0
    tick: float = math.nan
    zt_roll_orders: int = 0

    @property
    def net(self) -> float:
        """Gross minus the decision cost."""
        return self.gross - self.cost


def weight(rule: Rule, row: pd.Series, history: Sequence[float]) -> tuple[float, str]:
    """Signed weight and the reason for a zero (definition 6 and the variants)."""
    r = float(row[rule.signal])
    q, why = 0.0, ""
    if not np.isfinite(r):
        why = "no signal"
    elif rule.weight in {"fall", "fall_full"}:
        q = min(-r / CAP_FALL, 1.0) if r < 0 else 0.0
        q = q if rule.weight == "fall_full" else q / TRANCHE_DIV
        why = "" if r < 0 else "r_m >= 0"
    elif rule.weight == "rally":
        q, why = (min(r / CAP_FALL, 1.0) / TRANCHE_DIV, "") if r > 0 else (0.0, "r_m <= 0")
    elif rule.weight == "sym":
        q = float(np.sign(-r)) * min(abs(r) / CAP_FALL, 1.0) / TRANCHE_DIV
        why = "" if r != 0 else "r_m = 0"
    elif rule.weight == "uncond":
        q = 1.0 / TRANCHE_DIV
    elif rule.weight == "quintile":
        if len(history) < 24:
            why = "fewer than 24 earlier decisions"
        elif r <= float(np.quantile(np.asarray(history), 0.20)):
            q = 1.0 / TRANCHE_DIV
        else:
            why = "r_m above 20th percentile"
    else:
        msg = f"unknown weight {rule.weight}"
        raise ValueError(msg)
    return q, why


@dataclass(frozen=True, slots=True, kw_only=True)
class World:
    """Everything a rule needs."""

    dec: pd.DataFrame
    dsess: dict[pd.Period, dt.date]
    grid: list[dt.date]
    defs: Definitions
    store: MarkStore
    zt: ZtIndex
    zt_order_bp: float


def pick_contract(rule: Rule, w: World, row: pd.Series) -> tuple[Contract, str] | tuple[None, str]:
    """The traded contract and horizon label, or None with a reason.

    Routing never turns a trade off except under the strict floor (secondary 2).
    """
    d: dt.date = row["d"]
    m: pd.Period = row["month"]
    if rule.instrument == "zt":
        return Contract(root="ZT", instrument_id=0, symbol="ZT front", tick=math.nan,
                        named="", resolved_by="front"), "zt"  # fmt: skip
    if rule.instrument == "zq":
        y, mm0 = divmod(m.year * 12 + m.month - 1 + 5, 12)
        return w.defs.resolve("ZQ", (y, mm0 + 1), d), "zq5"
    near = row["e_m"] >= rule.floor
    if not near and rule.strict:
        return None, "e_m below floor (strict)"
    offsets = rule.near if near else rule.far
    named = eqs1.named_month(m.year, m.month, offsets)
    root = "SR3" if rule.instrument == "sr3" else eqs1.stir_root(d)
    q_out = (offsets[0] + 3) // 3
    return w.defs.resolve(root, named, d), f"{q_out}q" if near else f"{q_out}q_routed"


def stir_mark(rule: Rule, w: World, c: Contract, d: dt.date) -> tuple[float, str] | None:
    """Mark under the rule's mark mode."""
    if c.root == "ZT":
        return w.zt.mark(d)
    return w.store.mark(c.instrument_id, d, rule.marks)


def unit_cost(rule: Rule, w: World, c: Contract, ticks: float) -> float:
    """Round-trip cost per unit of weight, bp of rate (tick-v1; ZT: desk entry + exit)."""
    if c.root == "ZT":
        return 2.0 * w.zt_order_bp
    return 100.0 * c.tick * ticks + FEE_USD / USD_PER_BP[c.root]


def exit_mark(
    rule: Rule, w: World, c: Contract, target: dt.date
) -> tuple[dt.date, tuple[float, str]] | None:
    """Exit at the target session, else the next G session with a mark (listed)."""
    for s in w.grid:
        if s < target:
            continue
        mk = stir_mark(rule, w, c, s)
        if mk is not None:
            return s, mk
    return None


def run_decision(rule: Rule, w: World, row: pd.Series, history: Sequence[float]) -> Outcome:
    """Apply one rule at one decision (exclusion order of definition 13)."""
    m: pd.Period = row["month"]
    base = Outcome(month=m, d=row["d"], window=row["window"], outcome="zero", reason="",
                   r_m=float(row[rule.signal]))  # fmt: skip
    if rule.gate != "none" and not bool(row[rule.gate]):
        base.outcome, base.reason = "zero", "G2 off"
        return base
    q, why = weight(rule, row, history)
    if q == 0:
        base.reason = why
        return base
    c, horizon = pick_contract(rule, w, row)
    if c is None:
        base.reason = horizon
        return base
    if m + rule.hold > LAST_MONTH:
        base.outcome, base.reason = "excluded", "outside the extract"
        return base
    entry_s = row["d"]
    em = stir_mark(rule, w, c, entry_s)
    if em is None and c.root == "ZT":
        nxt = exit_mark(rule, w, c, entry_s)
        if nxt is not None:
            entry_s, em = nxt
    if em is None:
        base.outcome, base.reason = "excluded", "no entry mark"
        return base
    return fill_tranche(rule, w=w, out=base, c=c, horizon=horizon, q=q, entry_s=entry_s, em=em)


def fill_tranche(
    rule: Rule,
    *,
    w: World,
    out: Outcome,
    c: Contract,
    horizon: str,
    q: float,
    entry_s: dt.date,
    em: tuple[float, str],
) -> Outcome:
    """Marks through the hold, the book path, P&L and costs of one tranche."""
    m = out.month
    prev = em[0]
    path: list[float] = []
    mids: list[str] = []
    ex = None
    for h in range(1, rule.hold + 1):
        target = w.dsess[m + h]
        if h < rule.hold:
            mk = stir_mark(rule, w, c, target)
            if mk is None:
                mids.append("carried")
                path.append(0.0)
                continue
            mids.append(mk[1])
        else:
            ex = exit_mark(rule, w, c, target)
            if ex is None:
                out.outcome, out.reason = "excluded", "no exit mark in the extract"
                return out
            mk = ex[1]
        path.append(q * 100.0 * (mk[0] - prev))
        prev = mk[0]
    assert ex is not None
    rolls = w.zt.rolls_inside(entry_s, ex[0]) if c.root == "ZT" else 0
    out.outcome, out.reason, out.q = "tranche", "", q
    out.root, out.contract, out.named, out.horizon = c.root, c.symbol, c.named, horizon
    out.resolved_by, out.tick = c.resolved_by, c.tick
    out.entry, out.exit = entry_s, ex[0]
    out.entry_src = em[1] if entry_s == out.d else f"{em[1]} (next session {entry_s})"
    out.exit_src = ex[1][1] if ex[0] == w.dsess[m + rule.hold] else f"{ex[1][1]} (late {ex[0]})"
    out.mid_srcs = mids
    out.d_rate_bp = 100.0 * (ex[1][0] - em[0])
    out.path = path
    out.gross = q * out.d_rate_bp
    if c.root == "ZT":
        out.zt_roll_orders = 2 * rolls
        out.cost = abs(q) * w.zt_order_bp * (2 + 2 * rolls)
        out.stress_cost = out.cost
    else:
        out.cost = abs(q) * unit_cost(rule, w, c, 1.0)
        out.stress_cost = abs(q) * unit_cost(rule, w, c, 1.5)
    if not math.isclose(sum(path), out.gross, rel_tol=1e-9, abs_tol=1e-9):
        msg = f"book path does not telescope for {out.d}"
        raise AssertionError(msg)
    return out


def run_rule(rule: Rule, w: World) -> list[Outcome]:
    """All decisions 2010-07 .. 2022-12 under a rule."""
    outs = []
    history: list[float] = []
    for _, row in w.dec.iterrows():
        outs.append(run_decision(rule, w, row, history))
        history.append(float(row["r_h1"]))
    return outs


def book(outs: Sequence[Outcome], window: str, hold: int, stress: bool = False) -> pd.DataFrame:
    """Monthly book of a window: months first decision + 1 .. last decision + hold, zeros kept.

    Costs are booked in the tranche's first book month (definition 11).
    """
    dec = [o for o in outs if o.window == window]
    months = pd.period_range(dec[0].month + 1, dec[-1].month + hold, freq="M")
    df_ = pd.DataFrame(
        0.0, index=months, columns=["open_tranches", "exposure", "gross", "cost", "net"]
    )
    for o in dec:
        if o.outcome != "tranche":
            continue
        for h, inc in enumerate(o.path, start=1):
            k = o.month + h
            df_.loc[k, "open_tranches"] += 1
            df_.loc[k, "exposure"] += abs(o.q)
            df_.loc[k, "gross"] += inc
        df_.loc[o.month + 1, "cost"] += o.stress_cost if stress else o.cost
    df_["net"] = df_["gross"] - df_["cost"]
    return df_


# ----------------------------------------------------------------------------------------------
# Summaries
# ----------------------------------------------------------------------------------------------


def book_stats(b: pd.DataFrame) -> dict[str, Any]:
    """Book-series statistics (section 3)."""
    net = b["net"].to_numpy()
    nz = net[b["exposure"].to_numpy() > 0]
    sd = float(net.std(ddof=1))
    expo = float(b["exposure"].sum())
    return {
        "book_months": len(net),
        "active_months": len(nz),
        "mean_gross_bp": r6(b["gross"].mean()),
        "mean_cost_bp": r6(b["cost"].mean()),
        "mean_net_bp": r6(net.mean()),
        "mean_net_usd": r6(net.mean() * UNIT_USD),
        "sd_net_bp": r6(sd),
        "nw_lag": nw_lag(len(net)),
        "nw_t": r6(nw_t(net)),
        "plain_t": r6(plain_t(net)),
        "active_mean_net_bp": r6(nz.mean()) if len(nz) else None,
        "active_nw_t": r6(nw_t(nz)) if len(nz) > 2 else None,
        "hit_rate_active": r6((nz > 0).mean()) if len(nz) else None,
        "sharpe_annual": r6(net.mean() / sd * math.sqrt(12)) if sd > 0 else None,
        "worst_month_bp": r6(net.min()),
        "best_month_bp": r6(net.max()),
        "max_drawdown_bp": r6(max_drawdown(net)),
        "exposure_unit_months": r6(expo),
        "net_bp_per_unit_month": r6(net.sum() / expo) if expo > 0 else None,
        "gross_bp_per_unit_month": r6(b["gross"].sum() / expo) if expo > 0 else None,
        "block_bootstrap_mean": boot_mean_ci(net),
    }


def tranches(outs: Sequence[Outcome], window: str) -> list[Outcome]:
    """Tranches of a window."""
    return [o for o in outs if o.window == window and o.outcome == "tranche"]


def without(outs: Sequence[Outcome], drop: Outcome) -> list[Outcome]:
    """Outcomes with one tranche turned into a zero (for concentration)."""
    return [replace(o, outcome="zero", reason="dropped") if o is drop else o for o in outs]


def concentration(outs: Sequence[Outcome], window: str, hold: int) -> dict[str, Any]:
    """Best/worst tranche, mean without each, top-3 share, leave-one-year-out t range."""
    tr = tranches(outs, window)
    if not tr:
        return {}
    b = book(outs, window, hold)
    best = max(tr, key=lambda o: o.net)
    worst = min(tr, key=lambda o: o.net)
    total = sum(o.net for o in tr)
    top3 = sorted((o.net for o in tr), reverse=True)[:3]
    loyo = {}
    for y in sorted({k.year for k in b.index}):
        rest = b.loc[[k.year != y for k in b.index], "net"].to_numpy()
        loyo[str(y)] = r6(nw_t(rest))
    vals = [v for v in loyo.values() if v is not None]
    return {
        "best_tranche": {"d": str(best.d), "net_bp": r6(best.net), "r_m": r6(best.r_m)},
        "worst_tranche": {"d": str(worst.d), "net_bp": r6(worst.net), "r_m": r6(worst.r_m)},
        "mean_net_without_best_bp": r6(book(without(outs, best), window, hold)["net"].mean()),
        "nw_t_without_best": r6(nw_t(book(without(outs, best), window, hold)["net"].to_numpy())),
        "mean_net_without_worst_bp": r6(book(without(outs, worst), window, hold)["net"].mean()),
        "share_of_net_from_top3": r6(sum(top3) / total) if total != 0 else None,
        "leave_one_year_out_nw_t": loyo,
        "loyo_t_range": [min(vals), max(vals)] if vals else None,
    }


def tranche_summary(outs: Sequence[Outcome], window: str) -> dict[str, Any]:
    """Per-tranche statistics of a window."""
    tr = tranches(outs, window)
    if not tr:
        return {"n": 0}
    net = np.array([o.net for o in tr])
    gross = np.array([o.gross for o in tr])
    qs = np.array([abs(o.q) for o in tr])
    return {
        "n": len(tr),
        "mean_q": r6(qs.mean()),
        "mean_gross_bp": r6(gross.mean()),
        "mean_net_bp": r6(net.mean()),
        "hit_rate": r6((net > 0).mean()),
        "net_per_unit_weight_bp": r6(net.sum() / qs.sum()),
        "gross_per_unit_weight_bp": r6(gross.sum() / qs.sum()),
        "sum_net_bp": r6(net.sum()),
        "by_root": {k: sum(1 for o in tr if o.root == k) for k in sorted({o.root for o in tr})},
        "by_horizon": {
            k: sum(1 for o in tr if o.horizon == k) for k in sorted({o.horizon for o in tr})
        },
        "resolved_by_symbol": sum(1 for o in tr if o.resolved_by == "symbol"),
    }


def marks_by_source(outs: Sequence[Outcome], window: str) -> dict[str, int]:
    """Counts of entry, month-end and exit marks by source (definition 8)."""
    cnt: dict[str, int] = {}
    for o in tranches(outs, window):
        for s in [o.entry_src, *o.mid_srcs, o.exit_src]:
            key = s.split(" (")[0] + (" (late/next)" if " (" in s else "")
            cnt[key] = cnt.get(key, 0) + 1
    return dict(sorted(cnt.items()))


def split_stats(outs: Sequence[Outcome], window: str, hold: int) -> dict[str, Any]:
    """Routed (e < floor) and four-quarters tranches separately (kill 4)."""
    out: dict[str, Any] = {}
    for label, routed in (("four_quarters", False), ("routed", True)):
        sub = [
            o
            if (o.outcome != "tranche" or o.horizon.endswith("routed") == routed)
            else replace(o, outcome="zero", reason="other split")
            for o in outs
        ]
        tr = tranches(sub, window)
        b = book(sub, window, hold)
        expo = float(b["exposure"].sum())
        out[label] = {
            "n_tranches": len(tr),
            "mean_net_per_tranche_bp": r6(np.mean([o.net for o in tr])) if tr else None,
            "sum_net_bp": r6(sum(o.net for o in tr)),
            "net_bp_per_unit_month": r6(b["net"].sum() / expo) if expo > 0 else None,
            "book_mean_net_bp": r6(b["net"].mean()),
            "book_nw_t": r6(nw_t(b["net"].to_numpy())),
            "decisions": [str(o.d) for o in tr],
        }
    return out


def by_year(outs: Sequence[Outcome], window: str, hold: int) -> dict[str, Any]:
    """Book net by calendar year and tranches by decision year."""
    b = book(outs, window, hold)
    yrs = sorted({k.year for k in b.index})
    tr = tranches(outs, window)
    return {
        str(y): {
            "book_net_bp": r6(b.loc[[k.year == y for k in b.index], "net"].sum()),
            "book_months": sum(1 for k in b.index if k.year == y),
            "tranches": sum(1 for o in tr if o.d.year == y),
            "tranche_net_bp": r6(sum(o.net for o in tr if o.d.year == y)),
        }
        for y in yrs
    }


def exclusion_table(outs: Sequence[Outcome]) -> dict[str, dict[str, int]]:
    """Decisions by window and outcome/reason; asserts that none drops silently."""
    tab: dict[str, dict[str, int]] = {}
    for o in outs:
        key = "tranche" if o.outcome == "tranche" else f"{o.outcome}: {o.reason}"
        tab.setdefault(o.window, {})
        tab[o.window][key] = tab[o.window].get(key, 0) + 1
    for wname, t in tab.items():
        n = sum(1 for o in outs if o.window == wname)
        if sum(t.values()) != n:
            msg = f"decisions do not add up in {wname}"
            raise AssertionError(msg)
    return tab


def compact(outs: Sequence[Outcome], window: str, hold: int) -> dict[str, Any]:
    """Headline numbers of a variant in a window."""
    b = book(outs, window, hold)
    bs = book_stats(b)
    tr = tranches(outs, window)
    return {
        "n_tranches": len(tr),
        "n_resolved_by_symbol": sum(1 for o in tr if o.resolved_by == "symbol"),
        "book_months": bs["book_months"],
        "mean_net_bp": bs["mean_net_bp"],
        "mean_gross_bp": bs["mean_gross_bp"],
        "nw_t": bs["nw_t"],
        "plain_t": bs["plain_t"],
        "net_bp_per_unit_month": bs["net_bp_per_unit_month"],
        "sharpe_annual": bs["sharpe_annual"],
        "monthly_sharpe": r6(b["net"].mean() / b["net"].std(ddof=1))
        if b["net"].std(ddof=1) > 0
        else None,
    }


def full_report(outs: Sequence[Outcome], window: str, hold: int) -> dict[str, Any]:
    """Every H1 statistic of section 3 for one window."""
    b = book(outs, window, hold)
    bs = book(outs, window, hold, stress=True)
    return {
        "book": book_stats(b),
        "stress_tick_1_5": {
            "mean_net_bp": r6(bs["net"].mean()),
            "nw_t": r6(nw_t(bs["net"].to_numpy())),
        },
        "tranches": tranche_summary(outs, window),
        "concentration": concentration(outs, window, hold),
        "by_year": by_year(outs, window, hold),
        "split": split_stats(outs, window, hold),
        "marks_by_source": marks_by_source(outs, window),
    }


# ----------------------------------------------------------------------------------------------
# Diagnostics
# ----------------------------------------------------------------------------------------------


def sss_design(r_pct: np.ndarray) -> np.ndarray:
    """SSS equation 11 regressors: 1{r<=0}, r 1{r<=0}, 1{r>0}, r 1{r>0} (r in percent)."""
    neg = (r_pct <= 0).astype(float)
    pos = 1.0 - neg
    return np.column_stack([neg, r_pct * neg, pos, r_pct * pos])


def ols(y: np.ndarray, x: np.ndarray, hac: int | None = None) -> dict[str, Any] | None:
    """OLS coefficients and t (HAC Bartlett with ``hac`` lags if given)."""
    if len(y) <= x.shape[1] or np.linalg.matrix_rank(x) < x.shape[1]:
        return None
    fit = sm.OLS(y, x).fit(
        cov_type="HAC" if hac else "nonrobust", cov_kwds={"maxlags": hac} if hac else None
    )
    names = ["a_neg", "b_neg", "a_pos", "b_pos"]
    return {
        "n": len(y),
        "coef": {n: r6(v) for n, v in zip(names, fit.params, strict=True)},
        "t": {n: r6(v) for n, v in zip(names, fit.tvalues, strict=True)},
    }


def diag_slopes(outs_b: Sequence[Outcome], window: str) -> dict[str, Any]:
    """Diagnostic 1: full-unit three-month change on SSS's asymmetric design, three inferences."""
    tr = tranches(outs_b, window)
    y = np.array([o.d_rate_bp for o in tr])
    r = np.array([o.r_m * 100.0 for o in tr])
    mi = np.array([o.month.year * 12 + o.month.month - 1 for o in tr])
    x = sss_design(r)
    res: dict[str, Any] = {
        "note": "y = 100 x (P_exit - P_entry), full unit, H1 contract, every G2-on decision; "
        "slope in bp per 1% of ES; SSS sign: negative b_neg = falls predict rate declines",
        "n_down": int((r <= 0).sum()),
        "n_up": int((r > 0).sum()),
        "nw_lag2": ols(y, x, hac=2),
        "nonoverlapping": {f"m_mod3_{j}": ols(y[mi % 3 == j], x[mi % 3 == j]) for j in range(3)},
    }
    dn = r <= 0
    k = float((-r[dn]) @ y[dn] / (r[dn] @ r[dn]))
    resid = y[dn] - k * (-r[dn])
    se = math.sqrt(float(resid @ resid) / (dn.sum() - 1) / float(r[dn] @ r[dn]))
    res["k_through_origin_down_months"] = {
        "k_bp_per_1pct_fall": r6(k), "ols_t": r6(k / se), "n": int(dn.sum()),
        "mean_d_rate_bp_down": r6(y[dn].mean()), "mean_d_rate_bp_up": r6(y[~dn].mean()),
        "mean_d_rate_bp_all": r6(y.mean()),
    }  # fmt: skip
    rng = np.random.default_rng(SEED)
    n = len(y)
    draws = []
    for _ in range(N_BOOT):
        idx = circ_block_indices(n, 3, rng)
        xb = x[idx]
        if np.linalg.matrix_rank(xb) < 4:
            continue
        draws.append(np.linalg.lstsq(xb, y[idx], rcond=None)[0])
    if draws:
        dr = np.array(draws)
        base = np.linalg.lstsq(x, y, rcond=None)[0]
        se = dr.std(axis=0, ddof=1)
        names = ["a_neg", "b_neg", "a_pos", "b_pos"]
        res["block_bootstrap"] = {
            "draws": len(dr),
            "t": {k: r6(b / s) for k, b, s in zip(names, base, se, strict=True)},
            "ci90": {
                k: [r6(np.quantile(dr[:, i], 0.05)), r6(np.quantile(dr[:, i], 0.95))]
                for i, k in enumerate(names)
            },
            "p_b_neg_ge_0": r6(float((dr[:, 1] >= 0).mean())),
        }
    return res


def diag_marks(w: World, h1: Sequence[Outcome]) -> dict[str, Any]:
    """Diagnostic 3: bar marks of 2010-2015 that differ from the settlement by > one tick."""
    n_cmp = n_diff = 0
    diffs = []
    for o in h1:
        if o.outcome != "tranche" or o.d > dt.date(2015, 12, 31) or o.root == "ZT":
            continue
        c = w.defs.resolve(o.root, (int(o.named[:4]), int(o.named[5:])), o.d)
        assert o.exit is not None
        sessions = [o.d, *(w.dsess[o.month + h] for h in range(1, 3)), o.exit]
        for s in sessions:
            b = w.store.bars.get((c.instrument_id, s))
            st = w.store.settle.get((c.instrument_id, s))
            if b is None or st is None:
                continue
            n_cmp += 1
            dif = abs(b[0] - st)
            diffs.append(dif / c.tick)
            n_diff += int(dif > c.tick + 1e-9)
    return {
        "compared_marks_2010_2015": n_cmp,
        "differ_by_more_than_one_tick": n_diff,
        "median_abs_diff_ticks": r6(float(np.median(diffs))) if diffs else None,
        "max_abs_diff_ticks": r6(float(np.max(diffs))) if diffs else None,
    }


def diag_shadow(w: World, h1: Sequence[Outcome]) -> dict[str, Any]:
    """Diagnostic 4: GE tranches from 2018-06 on against the same-named SR3, settlement marks."""
    rows = []
    for o in h1:
        if o.outcome != "tranche" or o.root != "GE" or o.d < dt.date(2018, 6, 1):
            continue
        named = (int(o.named[:4]), int(o.named[5:]))
        ge = w.defs.resolve("GE", named, o.d)
        sr = w.defs.resolve("SR3", named, o.d)
        assert o.exit is not None
        vals = {}
        for lab, c in (("ge", ge), ("sr3", sr)):
            a = w.store.settle.get((c.instrument_id, o.d))
            b = w.store.settle.get((c.instrument_id, o.exit))
            vals[lab] = (
                o.q * 100.0 * (b - a) - abs(o.q) * (100 * c.tick + FEE_USD / 25.0)
                if a is not None and b is not None
                else math.nan
            )
        rows.append(
            {
                "d": str(o.d),
                "window": o.window,
                "q": r6(o.q),
                "ge": ge.symbol,
                "sr3": sr.symbol,
                "ge_net_bp_settle": r6(vals["ge"]),
                "sr3_net_bp_settle": r6(vals["sr3"]),
                "ge_minus_sr3_bp": r6(vals["ge"] - vals["sr3"]),
                "ge_net_bp_h1_marks": r6(o.net),
            }
        )
    out: dict[str, Any] = {"tranches": rows}
    for wname in WINDOWS:
        dd = [
            r["ge_minus_sr3_bp"]
            for r in rows
            if r["window"] == wname and r["ge_minus_sr3_bp"] is not None
        ]
        out[wname] = {
            "n": len(dd),
            "sum_ge_minus_sr3_bp": r6(sum(dd)),
            "mean_ge_minus_sr3_bp": r6(float(np.mean(dd))) if dd else None,
            "sum_sr3_net_bp": r6(
                sum(
                    r["sr3_net_bp_settle"]
                    for r in rows
                    if r["window"] == wname and r["sr3_net_bp_settle"] is not None
                )
            ),
            "sum_ge_net_bp_settle": r6(
                sum(
                    r["ge_net_bp_settle"]
                    for r in rows
                    if r["window"] == wname and r["ge_net_bp_settle"] is not None
                )
            ),
        }
    return out


def diag_events(w: World, h1: Sequence[Outcome], events: pd.DataFrame) -> list[dict[str, Any]]:
    """Diagnostic 9: the five largest tranches (by absolute net) with the FOMC actions inside."""
    tr = sorted([o for o in h1 if o.outcome == "tranche"], key=lambda o: -abs(o.net))[:5]
    tg = eqs1.target_range()
    ev = pd.to_datetime(events["date"]).dt.date
    out = []
    for o in tr:
        assert o.exit is not None
        acts = [
            f"{e.date()} {dr} to {lo:.2f}-{hi:.2f}"
            for e, dr, lo, hi in zip(
                tg["effective_date"], tg["direction"], tg["lower_pct"], tg["upper_pct"], strict=True
            )
            if o.d < e.date() <= o.exit
        ]
        uns = [
            str(d)
            for d, s in zip(ev, events["scheduled"], strict=True)
            if o.d < d <= o.exit and s == "0"
        ]
        out.append(
            {
                "d": str(o.d),
                "window": o.window,
                "r_m_pct": r6(o.r_m * 100),
                "contract": o.contract,
                "horizon": o.horizon,
                "q": r6(o.q),
                "d_rate_bp": r6(o.d_rate_bp),
                "net_bp": r6(o.net),
                "target_changes_in_hold": acts,
                "unscheduled_statements_in_hold": uns,
            }
        )
    return out


def monthly_external(path: Path, date_col: str, val_col: str) -> pd.Series:
    """Monthly sum of a published trade log's net (bp), by calendar month of ``date_col``."""
    t = pd.read_csv(path)
    t = t[t["window"].isin(WINDOWS)]
    mon = pd.PeriodIndex(pd.to_datetime(t[date_col].astype(str)), freq="M")
    return t.groupby(mon)[val_col].sum()


def diag_portfolio(outs: Sequence[Outcome], dec: pd.DataFrame) -> dict[str, Any]:
    """Diagnostic 8: correlation of the H1 book with FOMC-1 H1 and EOM-1 (Claude r1 logs)."""
    root = OUT.parents[1]
    src = {
        "FOMC-1 H1 (ZN)": monthly_external(
            root / "FOMC-1" / "claude" / "events_h1.csv", "date", "net_bp"
        ),
        "EOM-1 (ZN)": monthly_external(
            root / "EOM-1" / "claude" / "events_zn.csv", "month", "net_bp"
        ),
    }
    rsig = dict(zip(dec["month"], dec["r_h1"], strict=True))
    out: dict[str, Any] = {}
    for wname in WINDOWS:
        b = book(outs, wname, 3)["net"]
        for name, s in src.items():
            x = s.reindex(b.index).fillna(0.0)
            down = [k for k in b.index if rsig.get(k, 0.0) < 0]
            out[f"{wname}: {name}"] = {
                "corr_all_months": r6(float(np.corrcoef(b, x)[0, 1])),
                "n_all": len(b),
                "corr_down_equity_months": r6(float(np.corrcoef(b[down], x[down])[0, 1]))
                if len(down) > 2
                else None,
                "n_down": len(down),
            }
    return out


# ----------------------------------------------------------------------------------------------
# Multiple testing
# ----------------------------------------------------------------------------------------------


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    n = len(items)
    adj: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (n - i) * p))
        adj[k] = run
    return adj


def deflated_sharpe(net: np.ndarray, trial_srs: Sequence[float]) -> dict[str, Any]:
    """Bailey-Lopez de Prado deflated Sharpe of a monthly series against the trials' Sharpes."""
    t = len(net)
    sr = float(net.mean() / net.std(ddof=1))
    srs = np.array([s for s in trial_srs if s is not None and np.isfinite(s)])
    n = len(srs)
    var = float(srs.var(ddof=1))
    g = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - g) * stats.norm.ppf(1 - 1 / n) + g * stats.norm.ppf(1 - 1 / (n * math.e))
    )
    sk = float(stats.skew(net))
    ku = float(stats.kurtosis(net, fisher=False))
    den = math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr**2)
    z = (sr - sr0) * math.sqrt(t - 1) / den
    return {
        "monthly_sharpe": r6(sr),
        "n_trials": n,
        "var_trial_sharpe": r6(var),
        "sr0_expected_max": r6(sr0),
        "skew": r6(sk),
        "kurtosis": r6(ku),
        "dsr": r6(float(stats.norm.cdf(z))),
        "psr_vs_0": r6(float(stats.norm.cdf(sr * math.sqrt(t - 1) / den))),
    }


# ----------------------------------------------------------------------------------------------
# Causality self-checks
# ----------------------------------------------------------------------------------------------


def corrupt_after(bars: pd.DataFrame, d: dt.date, rng: np.random.Generator) -> pd.DataFrame:
    """Bars with every price on sessions after d scaled by a random factor."""
    late = (as_date(bars["session_date"]) > d).to_numpy()
    f = np.where(late, rng.uniform(0.5, 1.5, len(bars)), 1.0)
    return bars.assign(close=bars["close"].to_numpy() * f)


def check_signal_causality(
    es_bars: pd.DataFrame, *, rolls: pd.DataFrame, macro: Macro, events: pd.DataFrame,
    dec: pd.DataFrame, w: World,
) -> dict[str, Any]:  # fmt: skip
    """Corrupt every ES price and gate input after each decision; nothing may change.

    ES prices on sessions after d_m, EFFR dated d_m or later, CPI reference months after m - 2 and
    a fake hike effective the day after d_m: r_m, the gates, the contract and q must not move.
    """
    rng = np.random.default_rng(SEED)
    rule = Rule(cid="EQS-1/H1/base")
    n_ok = 0
    for _, row in dec[dec["window"].isin(WINDOWS)].iterrows():
        d, m = row["d"], row["month"]
        eb = corrupt_after(es_bars, d, rng)
        es2 = front_series("ES", eb, rolls)
        e2 = macro.effr.assign(
            effr=np.where(
                macro.effr["date"].dt.date >= d, macro.effr["effr"] + 5.0, macro.effr["effr"]
            )
        )
        cpi2 = macro.cpi.copy()
        cpi2[cpi2.index > m - 2] *= 1.1
        m2 = Macro(effr=e2, cpi=cpi2, hikes=[*macro.hikes, d + dt.timedelta(days=1)])
        dsess = decision_sessions(es2.grid)
        excl = fomc_excluded(es2.grid, events)
        if dsess[m] != d:
            msg = f"decision session moved under corruption at {d}"
            raise AssertionError(msg)
        r2 = signal(es2, dsess[m - 1], d, excl)
        g2 = gates(m2, d, m)
        row2 = row.copy()
        row2["r_h1"] = r2
        for k in ("e_m", "pi_k", "rising", "hiking", "g2_on"):
            row2[k] = g2[k]
        same = math.isclose(r2, row["r_h1"], rel_tol=0, abs_tol=1e-15) and all(
            g2[k] == row[k] for k in ("e_m", "pi_k", "rising", "hiking", "g2_on")
        )
        q1, _ = weight(rule, row, [])
        q2, _ = weight(rule, row2, [])
        c1, _ = pick_contract(rule, w, row)
        c2, _ = pick_contract(rule, w, row2)
        if not (same and q1 == q2 and c1 == c2):
            msg = f"signal not causal at {d}"
            raise AssertionError(msg)
        n_ok += 1
    return {"decisions_checked": n_ok, "unchanged": True}


def check_gate_inputs(dec: pd.DataFrame) -> dict[str, Any]:
    """Gates use EFFR dated before d_m, CPI reference months <= m - 2, hikes effective <= d_m."""
    sub = dec[dec["window"].isin(WINDOWS)]
    ok_e = all(e < d for e, d in zip(sub["effr_date"], sub["d"], strict=True))
    ok_c = all(k <= m - 2 for k, m in zip(sub["cpi_ref"], sub["month"], strict=True))
    ok_h = all(h is None or h <= d for h, d in zip(sub["last_hike"], sub["d"], strict=True))
    if not (ok_e and ok_c and ok_h):
        msg = "gate inputs not causal"
        raise AssertionError(msg)
    lag = sub.apply(lambda r: (r["month"] - r["cpi_ref"]).n, axis=1)
    return {
        "effr_strictly_before_d": ok_e,
        "cpi_ref_le_m_minus_2": ok_c,
        "hikes_effective_le_d": ok_h,
        "cpi_lag_months_distribution": {
            str(k): int(v) for k, v in lag.value_counts().sort_index().items()
        },
    }


def check_stir_causality(
    rule: Rule, w: World, outs: Sequence[Outcome], raw: dict[str, tuple[pd.DataFrame, pd.DataFrame]]
) -> dict[str, Any]:
    """Corrupt every STIR price (bars and settlements) after each tranche's exit; P&L unchanged."""
    rng = np.random.default_rng(SEED + 1)
    n = 0
    for o in outs:
        if o.outcome != "tranche" or o.window not in WINDOWS:
            continue
        assert o.exit is not None
        bars, st = raw[o.root]
        cid = w.defs.resolve(o.root, (int(o.named[:4]), int(o.named[5:])), o.d).instrument_id
        sid = bars["instrument_id"] == cid
        b2 = corrupt_after(bars[sid], o.exit, rng)
        late = (as_date(st["trade_date"]) > o.exit).to_numpy()
        s2 = st.assign(settle_px=np.where(late, st["settle_px"] * 1.3, st["settle_px"]))
        store = MarkStore(w.defs)
        store.add_root(o.root, b2, s2[s2["instrument_id"] == cid])
        w2 = replace(w, store=store)
        row = w.dec[w.dec["month"] == o.month].iloc[0]
        o2 = run_decision(rule, w2, row, [])
        if not math.isclose(o2.net, o.net, abs_tol=1e-12) or o2.path != o.path:
            msg = f"STIR P&L not causal at {o.d}"
            raise AssertionError(msg)
        n += 1
    return {"tranches_checked": n, "unchanged": True}


# ----------------------------------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------------------------------


def events_frame(outs: Sequence[Outcome], dec: pd.DataFrame) -> pd.DataFrame:
    """events.csv: one row per decision (no prices; derived rate changes and P&L only)."""
    g = dec.set_index("month")
    rows = []
    for o in outs:
        r = g.loc[o.month]
        rows.append(
            {
                "date": str(o.d),
                "month": str(o.month),
                "window": o.window,
                "e_m_pct": r["e_m"],
                "pi_k_pct": round(float(r["pi_k"]), 4),
                "cpi_ref_month": str(r["cpi_ref"]),
                "rising": bool(r["rising"]),
                "hiking": bool(r["hiking"]),
                "g2_on": bool(r["g2_on"]),
                "r_m_pct": round(o.r_m * 100, 4),
                "r_full_month_pct": round(float(r["r_full"]) * 100, 4),
                "fomc_sessions_excluded": int(r["n_fomc_excluded"]),
                "outcome": o.outcome,
                "reason": o.reason,
                "root": o.root,
                "contract": o.contract,
                "named_month": o.named,
                "horizon": o.horizon,
                "resolved_by": o.resolved_by,
                "entry_session": str(o.entry or ""),
                "exit_session": str(o.exit or ""),
                "entry_src": o.entry_src,
                "mid_srcs": "|".join(o.mid_srcs),
                "exit_src": o.exit_src,
                "q_units": round(o.q, 6),
                "d_rate_bp": round(o.d_rate_bp, 4) if np.isfinite(o.d_rate_bp) else "",
                "gross_bp": round(o.gross, 6),
                "cost_bp": round(o.cost, 6),
                "net_bp": round(o.net, 6),
            }
        )
    return pd.DataFrame(rows)


def trial_rows(name: str, outs: Sequence[Outcome], *, hold: int, cost_id: str, code: str,
               note: str) -> list[dict[str, Any]]:  # fmt: skip
    """trials.jsonl records of one variant, per window."""
    rows = []
    for wname in WINDOWS:
        b = book(outs, wname, hold)
        bs = book_stats(b)
        for metric, val, unit in (
            ("net_bp_per_book_month", bs["mean_net_bp"], "bp of rate x units per month"),
            ("gross_bp_per_book_month", bs["mean_gross_bp"], "bp of rate x units per month"),
            ("nw_t", bs["nw_t"], "t"),
            ("net_bp_per_unit_month", bs["net_bp_per_unit_month"], "bp of rate per unit-month"),
        ):
            rows.append(
                {
                    "candidate_id": name,
                    "run_id": RUN_ID,
                    "sample": wname,
                    "metric": metric,
                    "value": val,
                    "unit": unit,
                    "n_obs": bs["book_months"],
                    "cost_id": cost_id,
                    "code": code,
                    "status": "ok" if val is not None else "failed",
                    "note": note,
                }
            )
    return rows


def figure(h1: Sequence[Outcome], bench: Sequence[Outcome]) -> None:
    """Cumulative net book of H1 and benchmark (b), development and validation."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for ax, wname in zip(axes, WINDOWS, strict=True):
        for outs, lab in ((h1, "H1 (falls, sized)"), (bench, "(b) unconditional long")):
            b = book(outs, wname, 3)
            ax.plot(b.index.to_timestamp(), b["net"].cumsum(), label=lab)
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_title(f"EQS-1 {wname}: cumulative net book")
        ax.set_ylabel("bp of rate x units (1 unit = USD 3k DV01)")
        ax.set_xlabel("book month")
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "cum_book_eqs1.png", dpi=110)
    plt.close(fig)


# ----------------------------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------------------------


def variants() -> list[Rule]:
    """H1, secondaries, benchmarks and diagnostics (every evaluated variant)."""
    return [
        Rule(cid="EQS-1/H1/base"),
        Rule(cid="EQS-1/S1/zq5", instrument="zq"),
        Rule(cid="EQS-1/S2/strict-floor", strict=True),
        Rule(cid="EQS-1/S3/hold1", weight="fall_full", hold=1),
        Rule(cid="EQS-1/S4/quintile", weight="quintile"),
        Rule(cid="EQS-1/S5/zt", instrument="zt"),
        Rule(cid="EQS-1/S6/full-month", signal="r_full"),
        Rule(cid="EQS-1/B/unconditional", weight="uncond"),
        Rule(cid="EQS-1/B/rally", weight="rally"),
        Rule(cid="EQS-1/B/symmetric", weight="sym"),
        Rule(cid="EQS-1/D/settlement-marks", marks="settle"),
        Rule(cid="EQS-1/D/sr3-shadow", instrument="sr3", marks="settle",
             note="same rule on SR3 from its listing; GE-era decisions before 2018-05 impossible"),
        Rule(cid="EQS-1/D/no-g2", gate="none"),
        Rule(cid="EQS-1/D/g2-rising", gate="g2_rising_only_on"),
        Rule(cid="EQS-1/D/g2-hiking", gate="g2_hiking_only_on"),
        Rule(cid="EQS-1/D/floor025", floor=0.25),
        Rule(cid="EQS-1/D/floor200", floor=2.00),
        Rule(cid="EQS-1/D/latency30", signal="r_lat"),
        Rule(cid="EQS-1/D/quarters2", near=(3, 4, 5),
             note="four-quarters leg moved to two quarters out; routed leg unchanged"),
        Rule(cid="EQS-1/D/quarters6", near=(15, 16, 17),
             note="four-quarters leg moved to six quarters out; routed leg unchanged"),
        Rule(cid="EQS-1/D/quarters2-shifted", near=(3, 4, 5), far=(15, 16, 17),
             note="both legs two quarters nearer (routed: six quarters out)"),
        Rule(cid="EQS-1/D/quarters6-shifted", near=(15, 16, 17), far=(27, 28, 29),
             note="both legs two quarters further (routed: ten quarters out)"),
        Rule(cid="EQS-1/D/hold6", hold=6, note="six-month hold, same q (up to 2 units open)"),
    ]  # fmt: skip


def shadow_run(rule: Rule, w: World) -> list[Outcome]:
    """SR3 shadow: only decisions with an SR3 definition alive at d_m (from 2018-05)."""
    outs = []
    for _, row in w.dec.iterrows():
        if row["d"] < dt.date(2018, 6, 1):
            o = Outcome(month=row["month"], d=row["d"], window=row["window"], outcome="zero",
                        reason="before SR3 listing", r_m=float(row["r_h1"]))  # fmt: skip
            outs.append(o)
            continue
        outs.append(run_decision(rule, w, row, []))
    return outs


def build_world() -> tuple[World, dict[str, Any]]:
    """Load the extract and build the decision table, marks and indices."""
    es_bars = eqs1.bars_1m("ES")
    rolls = eqs1.rolls()
    events = eqs1.fomc_events()
    es = front_series("ES", es_bars, rolls)
    zt = front_series("ZT", eqs1.bars_1m("ZT"), rolls)
    macro = load_macro()
    dec = decision_table(es, es_bars, macro, events)
    defs = Definitions(eqs1.instruments())
    store = MarkStore(defs)
    raw: dict[str, tuple[pd.DataFrame, pd.DataFrame]] = {}
    for root in eqs1.STIR_ROOTS:
        b, s = eqs1.bars_1m(root), eqs1.settlements(root)
        store.add_root(root, b, s)
        raw[root] = (b, s)
    dcost = desk_cost.load(eqs1.study_dir() / "desk_cost.toml")["ZT"]
    w = World(
        dec=dec,
        dsess=decision_sessions(es.grid),
        grid=es.grid,
        defs=defs,
        store=store,
        zt=ZtIndex(zt),
        zt_order_bp=dcost.order_cost_bp(desk_cost.DECISION_K),
    )
    side = {
        "es_bars": es_bars,
        "rolls": rolls,
        "events": events,
        "macro": macro,
        "raw": raw,
        "data_checks": {
            "es_grid_sessions": len(es.grid),
            "es_roll_returns": es.roll_returns,
            "es_stale_previous_marks": es.stale_prev,
            "zt_grid_sessions": len(zt.grid),
            "zt_roll_returns": zt.roll_returns,
            "zt_stale_previous_marks": zt.stale_prev,
            "stir_rows_rejected_by_id_symbol_date": store.rejected,
            "fomc_sessions_excluded_total": len(fomc_excluded(es.grid, events)),
        },
    }
    return w, side


def kill_criteria(res: dict[str, Any]) -> dict[str, Any]:
    """Section 7 verdicts."""
    dev, val = res["H1"]["development"], res["H1"]["validation"]
    b_dev = res["benchmarks"]["b_unconditional"]["development"]
    k1 = dev["book"]["mean_net_bp"] > 0 and dev["book"]["nw_t"] >= 1.5
    k2 = (dev["book"]["net_bp_per_unit_month"] or -1e9) > (b_dev["net_bp_per_unit_month"] or -1e9)
    k3 = val["book"]["mean_net_bp"] > 0
    four_dev = dev["split"]["four_quarters"]["mean_net_per_tranche_bp"]
    four_val = val["split"]["four_quarters"]["mean_net_per_tranche_bp"]
    k4 = (four_dev or 0) > 0 and (four_val or 0) > 0
    k5 = dev["concentration"]["mean_net_without_best_bp"] > 0
    k6 = dev["stress_tick_1_5"]["mean_net_bp"] > 0
    passed = k1 and k2 and k3
    cap = passed and not (k4 and k5 and k6)
    verdict = "reject" if not passed else ("watch (capped)" if cap else "pass L1 -> L2 (kill 7)")
    return {
        "k1_development_mean_and_nw_t": {
            "pass": k1, "mean_net_bp": dev["book"]["mean_net_bp"], "nw_t": dev["book"]["nw_t"],
        },
        "k2_against_unconditional_long": {
            "pass": k2,
            "h1_net_per_unit_month": dev["book"]["net_bp_per_unit_month"],
            "b_net_per_unit_month": b_dev["net_bp_per_unit_month"],
        },
        "k3_validation_mean": {"pass": k3, "mean_net_bp": val["book"]["mean_net_bp"]},
        "k4_use_regime_cap": {
            "pass": k4, "dev_four_quarters_mean_net_per_tranche": four_dev,
            "val_four_quarters_mean_net_per_tranche": four_val,
            "applies": passed,
        },
        "k5_concentration_cap": {
            "pass": k5,
            "dev_mean_net_without_best": dev["concentration"]["mean_net_without_best_bp"],
            "applies": passed,
        },
        "k6_stress_cap": {
            "pass": k6, "dev_stress_mean_net": dev["stress_tick_1_5"]["mean_net_bp"],
            "applies": passed,
        },
        "k7_next_step": "L2: Grok, Antigravity, round 2, holdout" if passed and not cap
        else "none",
        "round1_verdict": verdict,
    }  # fmt: skip


def tick_sensitivity(h1: Sequence[Outcome]) -> dict[str, Any]:
    """H1 if every GE/SR3 tranche paid the pre-registration's expected deferred tick (0.005)."""
    alt = [
        replace(
            o,
            cost=abs(o.q) * (100 * 0.005 + FEE_USD / USD_PER_BP[o.root]),
            stress_cost=abs(o.q) * (100 * 0.0075 + FEE_USD / USD_PER_BP[o.root]),
        )
        if o.outcome == "tranche"
        else o
        for o in h1
    ]
    out = {}
    for wn in WINDOWS:
        b, bs = book(alt, wn, 3), book(alt, wn, 3, stress=True)
        out[wn] = {
            "mean_net_bp": r6(b["net"].mean()),
            "nw_t": r6(nw_t(b["net"].to_numpy())),
            "stress_mean_net_bp": r6(bs["net"].mean()),
        }
    return out


def run_all(
    w: World, side: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, list[Outcome]], list[dict[str, Any]]]:
    """Every variant, the H1 report, benchmarks, diagnostics and secondaries."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    outs: dict[str, list[Outcome]] = {}
    trials: list[dict[str, Any]] = []
    for rule in variants():
        o = shadow_run(rule, w) if rule.instrument == "sr3" else run_rule(rule, w)
        outs[rule.cid] = o
        cost_id = "desk-v1" if rule.instrument == "zt" else "tick-v1"
        trials += trial_rows(
            rule.cid, o, hold=rule.hold, cost_id=cost_id, code=code, note=rule.note
        )
    h1 = outs["EQS-1/H1/base"]
    res: dict[str, Any] = {"H1": {wn: full_report(h1, wn, 3) for wn in WINDOWS}}
    res["H1"]["exclusion_table"] = exclusion_table(h1)
    bench: dict[str, Any] = {}
    for key, cid in (("b_unconditional", "EQS-1/B/unconditional"), ("c_rally", "EQS-1/B/rally"),
                     ("c_prime_symmetric", "EQS-1/B/symmetric")):  # fmt: skip
        bench[key] = {wn: compact(outs[cid], wn, 3) for wn in WINDOWS}
    for wn in WINDOWS:
        d1 = book(h1, wn, 3)["net"] - book(outs["EQS-1/B/rally"], wn, 3)["net"]
        d2 = book(outs["EQS-1/B/symmetric"], wn, 3)["net"] - book(h1, wn, 3)["net"]
        bench.setdefault("h1_minus_c", {})[wn] = {
            "mean_bp": r6(d1.mean()), "nw_t": r6(nw_t(d1.to_numpy())),
            "plain_t": r6(plain_t(d1.to_numpy())),
        }  # fmt: skip
        bench.setdefault("c_prime_minus_h1", {})[wn] = {
            "mean_bp": r6(d2.mean()), "nw_t": r6(nw_t(d2.to_numpy())),
        }  # fmt: skip
    b_outs0 = outs["EQS-1/B/unconditional"]
    for wn in WINDOWS:
        hb, bb = book(h1, wn, 3), book(b_outs0, wn, 3)
        scale = hb["exposure"].sum() / bb["exposure"].sum()
        d3 = hb["net"] - scale * bb["net"]
        bench.setdefault("h1_minus_exposure_matched_b", {})[wn] = {
            "scale_on_b": r6(scale), "mean_bp": r6(d3.mean()), "nw_t": r6(nw_t(d3.to_numpy())),
            "plain_t": r6(plain_t(d3.to_numpy())), "block_bootstrap": boot_mean_ci(d3.to_numpy()),
        }  # fmt: skip
    res["benchmarks"] = bench
    res["H1_cost_at_tick_0_005"] = tick_sensitivity(h1)
    sec = {
        cid: {wn: compact(outs[cid], wn, r.hold) for wn in WINDOWS}
        for r in variants()
        if (cid := r.cid).startswith("EQS-1/S")
    }
    pv = {
        cid: float(1 - stats.norm.cdf(v["development"]["nw_t"]))
        if v["development"]["nw_t"] is not None
        else 1.0
        for cid, v in sec.items()
    }
    adj = holm(pv)
    for cid, v in sec.items():
        v["one_sided_p_dev"] = r6(pv[cid])
        v["holm_p_dev"] = r6(adj[cid])
    res["secondaries"] = sec
    diags = {
        r.cid: {wn: compact(outs[r.cid], wn, r.hold) for wn in WINDOWS} | {"note": r.note}
        for r in variants()
        if r.cid.startswith("EQS-1/D")
    }
    b_outs = outs["EQS-1/B/unconditional"]
    res["diagnostics"] = {
        "variants": diags,
        "d1_sss_slopes": {wn: diag_slopes(b_outs, wn) for wn in WINDOWS},
        "d3_marks": diag_marks(w, h1),
        "d4_sr3_shadow": diag_shadow(w, h1),
        "d8_portfolio_fit": diag_portfolio(h1, w.dec),
        "d9_events": diag_events(w, h1, side["events"]),
    }
    dev_srs = [
        compact(o, "development", r.hold)["monthly_sharpe"]
        for r in variants()
        if (o := outs[r.cid]) is not None
    ]
    res["deflated_sharpe_h1_dev"] = deflated_sharpe(
        book(h1, "development", 3)["net"].to_numpy(), dev_srs
    )
    res["n_variants_evaluated"] = len(variants())
    return res, outs, trials


def main() -> None:
    """Run the study and write the deliverables."""
    w, side = build_world()
    res, outs, trials = run_all(w, side)
    h1 = outs["EQS-1/H1/base"]
    res["kill_criteria"] = kill_criteria(res)
    res["causality"] = {
        "signal_and_gates": check_signal_causality(
            side["es_bars"],
            rolls=side["rolls"],
            macro=side["macro"],
            events=side["events"],
            dec=w.dec,
            w=w,
        ),
        "gate_inputs": check_gate_inputs(w.dec),
        "stir_after_exit": check_stir_causality(Rule(cid="EQS-1/H1/base"), w, h1, side["raw"]),
        "returns_never_cross_a_roll": "by construction: each return uses one contract's marks "
        "(front on the session; its previous mark as second contract)",
    }
    res["data_checks"] = side["data_checks"]
    res["decisions"] = {
        wn: {
            "n": int((w.dec["window"] == wn).sum()),
            "g2_on": int(((w.dec["window"] == wn) & w.dec["g2_on"]).sum()),
            "e_ge_floor": int(
                ((w.dec["window"] == wn) & w.dec["g2_on"] & (w.dec["e_m"] >= 1)).sum()
            ),
        }
        for wn in (*WINDOWS, "buffer")
    }
    res["meta"] = {
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_decision": "tick-v1 (definition tick of the entry definition + USD 2.50 / RT)",
        "cost_stress": "tick-1.5",
        "s5_cost": "desk-v1 at USD 3k DV01 per order, scaled by q (value not written)",
        "unit": "bp of rate x units; 1 unit = USD 3k DV01; USD = 3000 x bp",
    }
    ev = events_frame(h1, w.dec)
    ev.to_csv(OUT / "events.csv", index=False)
    bk = (
        pd.concat([book(h1, wn, 3).assign(window=wn) for wn in WINDOWS])
        .rename_axis("month")
        .reset_index()
    )
    bk["month"] = bk["month"].astype(str)
    bk[["window", "month", "open_tranches", "exposure", "gross", "cost", "net"]].round(6).to_csv(
        OUT / "book.csv", index=False
    )
    with (OUT / "trials.jsonl").open("w") as fh:
        for t in trials:
            fh.write(json.dumps(t) + "\n")
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    figure(h1, outs["EQS-1/B/unconditional"])
    print(json.dumps(res["H1"]["exclusion_table"], indent=1))
    print(json.dumps(res["kill_criteria"], indent=1))


if __name__ == "__main__":
    main()
