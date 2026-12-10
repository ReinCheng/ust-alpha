# ruff: noqa: PLR0915
"""CLOCKEXEC-1 build Z: CLOCKWF-1's release legs filled at a quiet minute (L0 batch 52).

Binding text: card CLOCKEXEC-1 of ``research/signals/L0/batch_2026-12-10_b52_reaction.md`` and its
rule ``research/ideas/round52_2026-12-10/SCOUT_EXECUTION.md`` (section 2); the rulings are
``RULINGS`` below and in ``REPORT.md``. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (sha256 checked)
and selects, signs and sizes every cell from its own k = 1 fills. Only the fill minute of the
release-adjacent legs changes: timed W2 exits at the last price known at T-k (frozen: T-1) and W3
entries at the close of the first bar starting at or after T+k-1 (frozen: T+1), k = 5 deciding,
k = 2 and 10 reported. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b52z/run_b52z.py

Step 0 reads top-of-book spread and depth only (``bbo-1s``, ``tbbo``) on 2025-12-01..2026-11-30:
no price change and no return is computed there. The backtest reads nothing dated after
2024-12-31. Writes ``results.json`` and ``trials.jsonl``: aggregates only (no price level, no trade
ledger, no cost parameter, no cost level).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.book.mtm_sources import DURATION
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
L0_CLAUDE: Final = HERE.parent
FROZEN_PATH: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
FROZEN_RESULTS: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen_results.json"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final[Any] = _load_module("clockwf1_frozen_b52z", FROZEN_PATH)

CARD: Final = "CLOCKEXEC-1"
BUILD: Final = "b52z"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLES: Final[dict[str, tuple[int, ...]]] = {
    "development": tuple(range(2013, 2019)),
    "validation": tuple(range(2019, 2023)),
    "recent": (2023, 2024),
}
KS: Final = (1, 2, 5, 10)
K_MAIN: Final = 5
GATE_MAX_DROP: Final = 0.05
GATE_MIN_GAIN: Final = 0.10
FIXED_TICKS: Final[dict[int, float]] = {1: 0.5, 2: 0.5, 5: 0.25, 10: 0.25}
# Minimum price increments in points (CME specs, as EXEC-2 and the CLOCKWF-1 red team).
TICK_PTS: Final[dict[str, float]] = {
    "ZT": 1 / 256,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
USD_PER_POINT: Final[dict[str, float]] = {
    "ZT": 2_000.0,
    "ZF": 1_000.0,
    "ZN": 1_000.0,
    "TN": 1_000.0,
    "ZB": 1_000.0,
    "UB": 1_000.0,
}
TAG_MARK, TAG_PRE, TAG_POST = 0, 1, 2

# Step 0 (tape measurement)
TAPE: Final = DATA_DIR / "norm" / "v1"
ROLLS: Final = DATA_DIR / "studies" / "exec1_conf" / "rolls_volume.parquet"
STEP0_START: Final = date(2025, 12, 1)
STEP0_END: Final = date(2026, 11, 30)
CLOSED: Final = frozenset({date(2025, 12, 25), date(2026, 1, 1)})
NY: Final = ZoneInfo("America/New_York")
NS: Final = 1_000_000_000
QUOTE_AGE_NS: Final = 30 * NS
TBBO_AGE_NS: Final = 60 * NS
OFFSETS: Final = (-10, -5, -2, -1, 1, 2, 5, 10)
GRID_MINUTES: Final = tuple(range(8 * 60, 15 * 60, 5))
GRID_EXCLUDE_MIN: Final = 15
CLOSE_CHECK_MIN: Final = 14 * 60 + 55
MIN_EVENTS: Final = 30
MIN_GRID: Final = 500

RULINGS: Final = (
    "1 Selection: cells, signs, weights and traded events always come from the frozen machine "
    "run unchanged on its own k = 1 fills (F.run_machine); the k fills enter only the book "
    "ledger. The held lists of 2013-2024 are asserted equal, field by field, to the frozen "
    "results file, and the k = 1 book reproduces 0.5792 / 1.0405 exactly.",
    "2 Fill prices: W2 timed exit = last close of the bars starting T-60..T-(k+1), i.e. the last "
    "price known at T-k (frozen k = 1: T-60..T-2); W3 entry = close of the first bar starting "
    "T+(k-1)..T+29, i.e. the price at T+k (frozen: T..T+29). The frozen SQL is reused with only "
    "these two bounds changed; k = 1 is the frozen text. The same rule applies to the red-pack "
    "legs (their own minute bars). Untimed W2, W1, W4 and every 15:00 mark are unchanged.",
    "3 Missing k price: when the k price of a traded event is missing but its k = 1 price exists, "
    "the leg fills at the frozen k = 1 price (the event stays traded; counts reported).",
    "4 Netting as frozen (same root, contract and minute) with the release orders time-stamped "
    "at T-k and T+k; for k = 1 the ledger equals the frozen ledger (tested).",
    "5 Step 0 data: bbo-1s top of book (EXEC-2's method and file; snapshot = last valid quote "
    "with ts_recv at or before the instant, at most 30 s old), tbbo pre-trade BBO as a "
    "cross-check (last record at most 60 s old). The raw mbo files are not used: they cover "
    "only the last weeks of the window and add nothing at the top of book.",
    "6 Step 0 window and sample: sessions 2025-12-01..2026-11-30 (EXEC-2's window); weekdays, "
    "not 2025-12-25 / 2026-01-01, volume front of exec1_conf rolls_volume, roll and "
    "front-change days dropped, early closes dropped (no fresh quote at 14:55 New York). "
    "Instants are T-10, T-5, T-2, T-1, T+1, T+2, T+5, T+10 (second 0) for every event of the "
    "18 timed CLOCKWF-1 clocks (frozen raw calendars), one instant per (session, release "
    "minute) when clocks coincide. Ordinary minutes = 08:00-14:55 every 5 minutes, minus "
    "minutes within 15 minutes of any book release or any entry of the 08:30 BLS and 10:00 "
    "release files.",
    "7 Step 0 measures per instant: quoted spread and half-spread in ticks, touch depth (min and "
    "mean of bid and ask size, contracts), and the P0 cross cost in ticks of a USD 3k DV01 "
    "order (EXEC-2: touch for the displayed size, one tick worse for the rest; contracts = "
    "round(3000 / DV01), DV01 = mid x USD per point x D / 1e4, D the book-ledger duration "
    "proxies), buy and sell averaged. Ratios are clock mean / ordinary-minute mean (depth: "
    "medians).",
    "8 Measured release stress: per root and side, extra ticks at T-k (W2 exits) and T+k (W3 "
    "entries) = max(0, mean P0 ticks at that offset - mean P0 ticks on ordinary minutes), "
    "pooled over all event instants of the window; applied to every 2013-2024 release order "
    "of that root (tape of 2025-26 taken as representative; ticks converted to yield bp with "
    "each session's GSW DV01 as the red team's M4). The tape is 'too thin' when any root has "
    "fewer than 30 instants at T-1, T+1, T-5 or T+5, or fewer than 500 ordinary minutes; then "
    "the fixed stress decides (half a tick at T+-1, a quarter at T+-5; k = 2 takes the T+-1 "
    "figure and k = 10 the T+-5 figure, reported only).",
    "9 The red SR3/GE pack is not stressed (as the red team's M4; it is not in the step-0 "
    "roots); its release legs still move to T+-k. Both the frozen book and each k variant are "
    "stressed with the figure of their own offset. A third view, desk-v1 at release orders "
    "multiplied by the tape's P0 ratio (floored at 1), is reported, never deciding.",
    "10 Statistics as frozen: daily net on every session, Sharpe x sqrt(252), NW t lag 10. "
    "Periods 2013-2018 and 2019-2024 decide. Trials: development = 2013-2018, validation = "
    "2019-2022, recent = 2023-2024 (per-sample rows), plus the two decision periods as metrics "
    "suffixed _2013_2018 (sample development) and _2019_2024 (sample validation).",
    "11 Gates: (1) desk-v1 net Sharpe of k = 5 >= frozen - 0.05 in each period; (2) stressed "
    "net Sharpe of k = 5 >= frozen stressed + 0.10 in each period, measured stress unless the "
    "tape is thin; (3) selection identical (asserted); (4) both builds agree to 0.01 of Sharpe "
    "(judged at intake). This build's pass = (1) and (2) and (3).",
)


# ------------------------------------------------------------------ fills at T-k / T+k


PRE_BOUND: Final = "m BETWEEN slot - 60 AND slot - 2)"
POST_BOUND: Final = "WHERE m BETWEEN slot AND slot + 29)"


def slot_sql(k: int) -> str:
    """The frozen slot SQL with the W2 exit at T-k and the W3 entry at T+k (k = 1: frozen text)."""
    sql: str = F._SLOT_SQL
    if k < 1 or k > 28:
        msg = f"k must be 1..28, got {k}"
        raise ValueError(msg)
    if sql.count(PRE_BOUND) != 1 or sql.count(POST_BOUND) != 1:
        msg = "frozen slot SQL changed: bounds not found exactly once"
        raise ValueError(msg)
    if k == 1:
        return sql
    return sql.replace(PRE_BOUND, f"m BETWEEN slot - 60 AND slot - {k + 1})").replace(
        POST_BOUND, f"WHERE m BETWEEN slot + {k - 1} AND slot + 29)"
    )


@contextmanager
def fills_at(k: int) -> Iterator[None]:
    """Swap the frozen module's slot SQL for the T+-k version while inside the block."""
    old = F._SLOT_SQL
    F._SLOT_SQL = slot_sql(k)
    try:
        yield
    finally:
        F._SLOT_SQL = old


def load_bases_k(cfg: Any, cal: Any, slots: Any, tm: pd.DataFrame, k: int) -> dict[str, Any]:
    """Six Treasury roots and the red pack with release fills at T+-k (frozen loaders)."""
    desk = desk_cost.load()
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    bases: dict[str, Any] = {}
    with fills_at(k):
        for root in F.TREASURY:
            panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
            intr = F.slot_prices(panel, "ts", slots, cfg.data_end)
            side = desk[root].order_cost_bp(F.K_DV01)
            bases[root] = F.treasury_base(root, tm, intr, cal, cost_side=side, slots=slots)
        bases["PACK"] = F.load_pack(cal, cfg, slots)
    return bases


def with_fallback(b1: Any, bk: Any) -> Any:
    """``bk`` with missing T+-k prices filled from the frozen k = 1 prices (ruling 3).

    Raises:
        ValueError: when anything other than the release prices differs from the frozen base.
    """
    for name in ("r", "side", "roll_unit"):
        if not np.array_equal(getattr(b1, name), getattr(bk, name), equal_nan=True):
            msg = f"{b1.name}: {name} differs between k fills"
            raise ValueError(msg)
    for name in ("has_mark", "into", "after"):
        if not np.array_equal(getattr(b1, name), getattr(bk, name)):
            msg = f"{b1.name}: {name} differs between k fills"
            raise ValueError(msg)
    pre = np.where(np.isnan(bk.pre) & np.isfinite(b1.pre), b1.pre, bk.pre)
    post = np.where(np.isnan(bk.post) & np.isfinite(b1.post), b1.post, bk.post)
    return replace(bk, pre=pre, post=post)


def fallback_counts(bases_k: Mapping[str, Any], legs: Any) -> dict[str, int]:
    """Traded release legs whose T+-k price was missing (filled at k = 1)."""
    out = {"pre": 0, "post": 0, "pre_legs": 0, "post_legs": 0}
    for bi, b in enumerate(F.BASES):
        base = bases_k[b]
        for kind, arr, key in ((F.KIND_PRE, base.pre, "pre"), (F.KIND_POST, base.post, "post")):
            m = (legs.base == bi) & (legs.kind == kind)
            out[f"{key}_legs"] += int(m.sum())
            out[key] += int(np.isnan(arr[legs.slot[m], legs.d[m]]).sum())
    return out


# ------------------------------------------------------------------ ledger with T+-k order times


@dataclass(frozen=True, slots=True, kw_only=True)
class Release:
    """Charge on release orders of one base: extra bp per unit by session, and a desk multiplier."""

    pre_bp: FloatArray
    post_bp: FloatArray
    pre_mult: float = 1.0
    post_mult: float = 1.0


def ledger_k(
    bases: Sequence[Any],
    legs: Any,
    n: int,
    slots: Any,
    k: int,
    *,
    release: Mapping[str, Release] | None = None,
) -> tuple[FloatArray, FloatArray]:
    """Daily gross and netted cost: ``F.ledger`` with release orders at T-k / T+k and a stress.

    Identical to the frozen ledger for k = 1 without ``release`` (test). Orders are netted per
    (root, contract, minute); a netted order's tag (mark, pre, post) selects its stress.
    """
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    tg: list[IntArray] = []
    smin = slots.array

    def add(bi: int, contracts: IntArray, t: IntArray, qty: FloatArray, tag: int) -> None:
        width = contracts.shape[1]
        for j in range(width):
            tb.append(np.full(len(t), bi, dtype=np.int64))
            tc.append(contracts[:, j])
            tt.append(t)
            tq.append(qty / width)
            tg.append(np.full(len(t), tag, dtype=np.int64))

    for bi, base in enumerate(bases):
        m = legs.base == bi
        if not m.any():
            continue
        r0 = np.nan_to_num(base.r)
        mm = m & (legs.kind == F.KIND_MM)
        if mm.any():
            a, b, s = legs.a[mm], legs.b[mm], legs.size[mm]
            for off in range(1, int((b - a).max()) + 1):
                keep = a + off <= b
                np.add.at(gross, (a + off)[keep], s[keep] * r0[(a + off)[keep]])
                inner = keep & (a + off < b)
                inner &= base.has_mark[np.minimum(a + off, n - 1)]
                if inner.any():
                    j = (a + off)[inner]
                    add(bi, base.into[j], j * F.DAY + F.MARK_MIN, -s[inner], TAG_MARK)
                    add(bi, base.after[j], j * F.DAY + F.MARK_MIN, s[inner], TAG_MARK)
            add(bi, base.after[a], a * F.DAY + F.MARK_MIN, s, TAG_MARK)
            add(bi, base.into[b], b * F.DAY + F.MARK_MIN, -s, TAG_MARK)
        pre = m & (legs.kind == F.KIND_PRE)
        if pre.any():
            a, d, sl, s = legs.a[pre], legs.d[pre], legs.slot[pre], legs.size[pre]
            np.add.at(gross, d, s * base.pre[sl, d])
            add(bi, base.after[a], a * F.DAY + F.MARK_MIN, s, TAG_MARK)
            add(bi, base.into[d], d * F.DAY + smin[sl] - k, -s, TAG_PRE)
        post = m & (legs.kind == F.KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * F.DAY + smin[sl] + k, s, TAG_POST)
            add(bi, base.into[d], d * F.DAY + F.MARK_MIN, -s, TAG_MARK)
    if tb:
        trades = pd.DataFrame(
            {
                "base": np.concatenate(tb),
                "contract": np.concatenate(tc),
                "time": np.concatenate(tt),
                "qty": np.concatenate(tq),
                "tag": np.concatenate(tg),
            }
        )
        g = trades.groupby(["base", "contract", "time"], sort=False)
        net = g["qty"].sum().reset_index()
        tag_lo = g["tag"].min().to_numpy()
        tag_hi = g["tag"].max().to_numpy()
        if (tag_lo != tag_hi).any():
            msg = "a netted order mixes mark and release legs"
            raise ValueError(msg)
        q = net["qty"].abs().to_numpy()
        sess = (net["time"].to_numpy() // F.DAY).astype(np.int64)
        bidx = net["base"].to_numpy()
        per_unit = np.empty(len(net))
        for bi, base in enumerate(bases):
            sel = bidx == bi
            per_unit[sel] = base.side[sess[sel]]
            rel = release.get(base.name) if release else None
            if rel is None:
                continue
            for tag, mult, extra in (
                (TAG_PRE, rel.pre_mult, rel.pre_bp),
                (TAG_POST, rel.post_mult, rel.post_bp),
            ):
                st = sel & (tag_lo == tag)
                per_unit[st] = per_unit[st] * mult + extra[sess[st]]
        np.add.at(cost, sess, np.where(q > 1e-12, q * per_unit, 0.0))
    return gross, cost


def legs_subset(legs: Any, mask: BoolArray) -> Any:
    """LegEvents restricted to ``mask``."""
    return F.LegEvents(
        base=legs.base[mask],
        kind=legs.kind[mask],
        a=legs.a[mask],
        b=legs.b[mask],
        d=legs.d[mask],
        slot=legs.slot[mask],
        size=legs.size[mask],
    )


# ------------------------------------------------------------------ step 0: the tape


@dataclass(frozen=True, slots=True, kw_only=True)
class TopBook:
    """Top of book of one contract on one UTC date, ordered by ``ts_recv`` (UTC ns)."""

    t: IntArray
    bid: FloatArray
    ask: FloatArray
    bq: IntArray
    aq: IntArray
    ok: BoolArray

    def at(self, t_ns: int, max_age_ns: int) -> int:
        """Index of the last record at or before ``t_ns`` if valid and fresh; -1 otherwise."""
        i = int(self.t.searchsorted(t_ns, side="right")) - 1
        if i < 0 or t_ns - int(self.t[i]) > max_age_ns or not bool(self.ok[i]):
            return -1
        return i


def ny_ns(day: date, minute: int) -> int:
    """UTC nanoseconds of New York wall-clock ``minute`` (minutes after midnight) on ``day``."""
    dt = datetime.combine(day, time(minute // 60, minute % 60), NY)
    return int(pd.Timestamp(dt).value)


def contracts_for(mid: float, root: str) -> int:
    """Contracts for USD 3k DV01 at this mid (EXEC-2 sizing, book-ledger duration proxies)."""
    dv01: float = mid * USD_PER_POINT[root] * DURATION[root] / 1e4
    return max(1, round(1000.0 * float(F.K_DV01) / dv01))


def p0_ticks(half_ticks: float, bq: int, aq: int, n: int) -> float:
    """P0 cross cost in ticks from mid, buy and sell averaged (one tick worse beyond the touch)."""
    rest = max(n - aq, 0) + max(n - bq, 0)
    return half_ticks + 0.5 * rest / n


def read_top(schema: str, root: str, day: date, fid: int) -> TopBook | None:
    """Top of book of instrument ``fid`` from one UTC-date partition (None when empty)."""
    files = sorted((TAPE / schema / f"root={root}" / f"date={day}").glob("*.parquet"))
    if not files:
        return None
    cols = ["ts_recv", "bid_px_00", "ask_px_00", "bid_sz_00", "ask_sz_00"]
    flt = [("instrument_id", "==", fid)]
    df = pd.concat([pd.read_parquet(f, columns=cols, filters=flt) for f in files])
    if df.empty:
        return None
    df = df.sort_values("ts_recv", kind="stable")
    bid = df["bid_px_00"].to_numpy(np.float64)
    ask = df["ask_px_00"].to_numpy(np.float64)
    bq = df["bid_sz_00"].to_numpy(np.int64)
    aq = df["ask_sz_00"].to_numpy(np.int64)
    tick = TICK_PTS[root]
    with np.errstate(invalid="ignore"):
        on_grid = (np.abs(bid / tick - np.round(bid / tick)) < 1e-6) & (
            np.abs(ask / tick - np.round(ask / tick)) < 1e-6
        )
        ok = np.isfinite(bid) & np.isfinite(ask) & (bid > 0) & (ask < 1e6) & (ask > bid)
    ok &= on_grid & (bq > 0) & (aq > 0)
    t = pd.DatetimeIndex(df["ts_recv"]).as_unit("ns").asi8.astype(np.int64)
    return TopBook(t=t, bid=bid, ask=ask, bq=bq, aq=aq, ok=ok)


def load_fronts(root: str) -> dict[date, tuple[int, bool]]:
    """Volume front per session: (instrument id, roll day or front change)."""
    frame = pd.read_parquet(
        ROLLS, columns=["session_date", "front_id", "rolled"], filters=[("root", "==", root)]
    ).sort_values("session_date")
    out: dict[date, tuple[int, bool]] = {}
    prev: int | None = None
    for raw, fid, rolled in frame.itertuples(index=False, name=None):
        if pd.isna(fid):
            prev = None
            continue
        cur = int(fid)
        out[pd.Timestamp(raw).date()] = (cur, bool(rolled) or (prev is not None and cur != prev))
        prev = cur
    return out


def step0_events() -> tuple[dict[date, dict[int, list[str]]], dict[date, set[int]]]:
    """Release minutes of the 18 timed clocks by session (and every minute to keep off the grid).

    Uses the frozen calendar reader on calendar files only (dates and times, no prices); the
    frozen module's seal record is restored afterwards.
    """
    saved_loaded = dict(F.LOADED)
    saved_dropped = list(F.DROPPED_STATEMENTS)
    try:
        raw = F.raw_calendars(REPO_ROOT, STEP0_END)
    finally:
        F.LOADED.clear()
        F.LOADED.update(saved_loaded)
        F.DROPPED_STATEMENTS[:] = saved_dropped
    events: dict[date, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for clock, (days, minutes) in raw.items():
        for d, m in zip(days, minutes, strict=True):
            if STEP0_START <= d <= STEP0_END:
                events[d][m].append(clock)
    excl: dict[date, set[int]] = defaultdict(set)
    for d, by_min in events.items():
        excl[d].update(by_min)
    ev_dir = REPO_ROOT / "configs" / "events"
    for name in ("us_bls_0830_2009_2026.csv", "us_1000_rule_releases.csv"):
        df = pd.read_csv(ev_dir / name, comment="#", dtype=str)
        for ds, ts in zip(df["date"], df["time_et"], strict=True):
            d = date.fromisoformat(ds)
            if STEP0_START <= d <= STEP0_END:
                excl[d].add(F._hhmm(ts))
    return {d: dict(v) for d, v in events.items()}, dict(excl)


def measure_rows(
    root: str,
    day: date,
    q: TopBook,
    tb: TopBook | None,
    instants: Sequence[tuple[str, str, int, int]],
) -> list[dict[str, Any]]:
    """One row per instant (set, clocks, release minute, offset) with a valid fresh quote."""
    tick = TICK_PTS[root]
    rows: list[dict[str, Any]] = []
    for kind, clocks, minute, off in instants:
        t0 = ny_ns(day, minute + off)
        i = q.at(t0, QUOTE_AGE_NS)
        if i < 0:
            continue
        bid, ask = float(q.bid[i]), float(q.ask[i])
        bq, aq = int(q.bq[i]), int(q.aq[i])
        spread = (ask - bid) / tick
        n = contracts_for(0.5 * (bid + ask), root)
        tb_spread = math.nan
        if tb is not None:
            j = tb.at(t0, TBBO_AGE_NS)
            if j >= 0:
                tb_spread = (float(tb.ask[j]) - float(tb.bid[j])) / tick
        rows.append(
            {
                "root": root,
                "day": day,
                "set": kind,
                "clocks": clocks,
                "minute": minute,
                "offset": off,
                "spread_ticks": spread,
                "half_ticks": 0.5 * spread,
                "depth_min": min(bq, aq),
                "depth_mean": 0.5 * (bq + aq),
                "p0_ticks": p0_ticks(0.5 * spread, bq, aq, n),
                "over_touch": float(n > min(bq, aq)),
                "tbbo_spread_ticks": tb_spread,
            }
        )
    return rows


def step0_rows() -> pd.DataFrame:
    """Measure every root on every eligible session of the step-0 window."""
    events, excl = step0_events()
    rows: list[dict[str, Any]] = []
    for root in F.TREASURY:
        fronts = load_fronts(root)
        d = STEP0_START
        while d <= STEP0_END:
            day, d = d, d + timedelta(days=1)
            front = fronts.get(day)
            if day.weekday() >= 5 or day in CLOSED or front is None or front[1]:
                continue
            q = read_top("bbo-1s", root, day, front[0])
            if q is None or q.at(ny_ns(day, CLOSE_CHECK_MIN), QUOTE_AGE_NS) < 0:
                continue
            tb = read_top("tbbo", root, day, front[0])
            avoid = excl.get(day, set())
            inst: list[tuple[str, str, int, int]] = [
                ("grid", "", m, 0)
                for m in GRID_MINUTES
                if all(abs(m - e) > GRID_EXCLUDE_MIN for e in avoid)
            ]
            for minute, clocks in sorted(events.get(day, {}).items()):
                label = "+".join(sorted(set(clocks)))
                inst.extend(("event", label, minute, off) for off in OFFSETS)
            rows.extend(measure_rows(root, day, q, tb, inst))
    return pd.DataFrame(rows)


def _agg(x: pd.DataFrame) -> dict[str, Any]:
    n = len(x)
    se = float(x["p0_ticks"].std(ddof=1) / math.sqrt(n)) if n > 1 else math.nan
    return {
        "n": n,
        "sessions": int(x["day"].nunique()),
        "half_spread_ticks_mean": float(x["half_ticks"].mean()),
        "spread_ticks_median": float(x["spread_ticks"].median()),
        "depth_min_median": float(x["depth_min"].median()),
        "depth_min_mean": float(x["depth_min"].mean()),
        "depth_mean_median": float(x["depth_mean"].median()),
        "p0_ticks_mean": float(x["p0_ticks"].mean()),
        "p0_ticks_se": se,
        "over_touch_share": float(x["over_touch"].mean()),
        "tbbo_spread_ticks_mean": float(x["tbbo_spread_ticks"].mean()),
    }


def _r(x: float, nd: int = 4) -> float | None:
    return round(x, nd) if math.isfinite(x) else None


def step0_summary(rows: pd.DataFrame) -> dict[str, Any]:
    """Per root: ordinary minutes, each offset with ratios and excess ticks; thinness; stresses."""
    out: dict[str, Any] = {"roots": {}, "by_clock": {}}
    thin_reasons: list[str] = []
    pre_ticks: dict[str, dict[int, float]] = {}
    post_ticks: dict[str, dict[int, float]] = {}
    pre_ratio: dict[str, dict[int, float]] = {}
    post_ratio: dict[str, dict[int, float]] = {}
    for root in F.TREASURY:
        rr = rows.loc[rows["root"].eq(root)]
        grid = _agg(rr.loc[rr["set"].eq("grid")])
        if grid["n"] < MIN_GRID:
            thin_reasons.append(f"{root}: {grid['n']} ordinary minutes")
        per_off: dict[str, Any] = {}
        pre_ticks[root], post_ticks[root], pre_ratio[root], post_ratio[root] = {}, {}, {}, {}
        for off in OFFSETS:
            ev = rr.loc[rr["set"].eq("event") & rr["offset"].eq(off)]
            a = _agg(ev)
            if abs(off) in {1, 5} and a["n"] < MIN_EVENTS:
                thin_reasons.append(f"{root} T{off:+d}: {a['n']} instants")
            ratio_p0 = a["p0_ticks_mean"] / grid["p0_ticks_mean"]
            excess = a["p0_ticks_mean"] - grid["p0_ticks_mean"]
            a |= {
                "ratio_half_spread": a["half_spread_ticks_mean"] / grid["half_spread_ticks_mean"],
                "ratio_depth_min_median": a["depth_min_median"] / grid["depth_min_median"],
                "ratio_depth_min_mean": a["depth_min_mean"] / grid["depth_min_mean"],
                "ratio_p0": ratio_p0,
                "excess_half_spread_ticks": a["half_spread_ticks_mean"]
                - grid["half_spread_ticks_mean"],
                "excess_p0_ticks": excess,
            }
            per_off[f"T{off:+d}"] = {key: _r(float(v)) for key, v in a.items()}
            side_ticks, side_ratio = (pre_ticks, pre_ratio) if off < 0 else (post_ticks, post_ratio)
            side_ticks[root][abs(off)] = max(0.0, excess) if math.isfinite(excess) else math.nan
            side_ratio[root][abs(off)] = max(1.0, ratio_p0) if math.isfinite(ratio_p0) else 1.0
        out["roots"][root] = {
            "ordinary": {key: _r(float(v)) for key, v in grid.items()},
            "offsets": per_off,
        }
    ev = rows.loc[rows["set"].eq("event") & rows["offset"].abs().isin([1, 5])]
    ev = ev.assign(clock=ev["clocks"].str.split("+")).explode("clock")
    grid_p0 = rows.loc[rows["set"].eq("grid")].groupby("root")["p0_ticks"].mean()
    grid_half = rows.loc[rows["set"].eq("grid")].groupby("root")["half_ticks"].mean()
    ev = ev.assign(
        p0_ratio=ev["p0_ticks"] / ev["root"].map(grid_p0),
        half_ratio=ev["half_ticks"] / ev["root"].map(grid_half),
    )
    for key, g in ev.groupby(["clock", "offset"], sort=True):
        clock_name, clock_off = key
        out["by_clock"].setdefault(str(clock_name), {})[f"T{int(str(clock_off)):+d}"] = {
            "n": len(g),
            "half_spread_ratio_mean_over_roots": _r(float(g["half_ratio"].mean())),
            "p0_ratio_mean_over_roots": _r(float(g["p0_ratio"].mean())),
            "zn_half_spread_ticks_mean": _r(float(g.loc[g["root"].eq("ZN"), "half_ticks"].mean())),
        }
    thin = bool(thin_reasons)
    out["thin"] = thin
    out["thin_reasons"] = thin_reasons
    out["stress_used"] = "fixed" if thin else "measured"
    out["measured_extra_ticks"] = {
        root: {
            f"k{k}": {"pre": _r(pre_ticks[root][k]), "post": _r(post_ticks[root][k])} for k in KS
        }
        for root in F.TREASURY
    }
    out["p0_ratio_floored"] = {
        root: {
            f"k{k}": {"pre": _r(pre_ratio[root][k]), "post": _r(post_ratio[root][k])} for k in KS
        }
        for root in F.TREASURY
    }
    out["fixed_extra_ticks"] = {f"k{k}": FIXED_TICKS[k] for k in KS}
    out["instants"] = {
        "event_instants_per_root": {
            r: int(
                rows.loc[rows["root"].eq(r) & rows["set"].eq("event"), ["day", "minute"]]
                .drop_duplicates()
                .shape[0]
            )
            for r in F.TREASURY
        },
        "sessions_per_root": {
            r: int(rows.loc[rows["root"].eq(r), "day"].nunique()) for r in F.TREASURY
        },
    }
    out["_pre_ticks"] = pre_ticks
    out["_post_ticks"] = post_ticks
    out["_pre_ratio"] = pre_ratio
    out["_post_ratio"] = post_ratio
    return out


# ------------------------------------------------------------------ stress objects


def tick_bp_by_session(tm: pd.DataFrame, cal: Any) -> dict[str, FloatArray]:
    """One tick in yield bp per USD 3k DV01 unit on each session (GSW DV01; red team M4)."""
    out: dict[str, FloatArray] = {}
    for r in F.TREASURY:
        rows = tm.loc[tm["root"].eq(r)]
        idx = rows["session_date"].map(cal.pos)
        ok = idx.notna().to_numpy()
        arr = np.full(cal.n, np.nan)
        arr[idx.to_numpy()[ok].astype(np.int64)] = (
            TICK_PTS[r] * 100.0 / rows["dv01_bp"].to_numpy(dtype=float)[ok]
        )
        filled: FloatArray = np.asarray(pd.Series(arr).ffill().bfill(), dtype=np.float64)
        out[r] = filled
    return out


def stress_ticks(
    tick_bp: Mapping[str, FloatArray], pre: Mapping[str, float], post: Mapping[str, float]
) -> dict[str, Release]:
    """Additive release stress of ``pre`` / ``post`` ticks per root (the pack is not stressed)."""
    return {r: Release(pre_bp=pre[r] * tick_bp[r], post_bp=post[r] * tick_bp[r]) for r in tick_bp}


def stress_ratio(n: int, pre: Mapping[str, float], post: Mapping[str, float]) -> dict[str, Release]:
    """Desk-v1 at release orders multiplied by the tape's P0 ratio (sensitivity only)."""
    z = np.zeros(n)
    return {r: Release(pre_bp=z, post_bp=z, pre_mult=pre[r], post_mult=post[r]) for r in F.TREASURY}


# ------------------------------------------------------------------ statistics and gates


def stats(net: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics plus the per-year Sharpe."""
    out: dict[str, Any] = dict(F.period_stats(net, cal, years))
    out["sharpe_by_year"] = {str(y): round(F.sharpe(net[cal.year == y]), 3) for y in years}
    return out


def held_rows(held: Mapping[int, Sequence[Any]]) -> dict[str, list[dict[str, Any]]]:
    """Held lists in the frozen results file's format."""
    return {
        str(y): [
            {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_n": h.n_train,
                "relative_weight": round(h.weight, 4),
                "test_events": int(h.test.sum()),
            }
            for h in hs
        ]
        for y, hs in held.items()
    }


def assert_held_identical(held: Mapping[int, Sequence[Any]]) -> int:
    """Assert the held lists equal the frozen results file; return the held cell-years.

    Raises:
        AssertionError: any difference in cell, sign, training t or n, weight or test events.
    """
    ref = json.loads(FROZEN_RESULTS.read_text())["primary_lag_auto"]["years"]
    mine = held_rows(held)
    for y, rows in mine.items():
        if rows != ref[y]["cells_held"]:
            msg = f"held list of {y} differs from the frozen machine"
            raise AssertionError(msg)
    return sum(len(v) for v in mine.values())


def gates(s: Mapping[str, Mapping[str, float]], stress: str) -> dict[str, Any]:
    """Pass rules 1-3 of the card on Sharpe table ``s[view][period]``."""
    g1 = {p: s["k5_desk_v1"][p] >= s["k1_desk_v1"][p] - GATE_MAX_DROP for p in PERIODS}
    g2 = {
        p: s[f"k5_stress_{stress}"][p] >= s[f"k1_stress_{stress}"][p] + GATE_MIN_GAIN
        for p in PERIODS
    }
    out = {
        "g1_desk_v1_drop_le_0.05": {"by_period": g1, "pass": all(g1.values())},
        f"g2_stress_{stress}_gain_ge_0.10": {"by_period": g2, "pass": all(g2.values())},
        "g3_selection_identical": {"pass": True},
        "g4_builds_agree_0.01": {"pass": None, "note": "judged at intake"},
    }
    out["pass_this_build"] = bool(all(g1.values()) and all(g2.values()))
    return out


# ------------------------------------------------------------------ run


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def frozen_hash() -> str:
    """sha256 of the frozen machine (must equal ``FROZEN_SHA``)."""
    return hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()


def run(*, with_step0: bool = True) -> dict[str, Any]:
    """Step 0, the frozen machine, the k fills, every stress view, gates; write the outputs."""
    if frozen_hash() != FROZEN_SHA:
        msg = "frozen machine changed"
        raise RuntimeError(msg)
    cfg = F.make_config(list(TEST_YEARS), post_pass=False)
    s0 = step0_summary(step0_rows()) if with_step0 else None
    inp = F.load_inputs(cfg)
    cal, slots = inp.cal, inp.slots
    mach = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=slots,
        years=TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    n_held = assert_held_identical(mach.held)
    frozen_ref = json.loads(FROZEN_RESULTS.read_text())["primary_lag_auto"]["periods"]["full"]
    every = [h for hs in mach.held.values() for h in hs]
    legs = F.book_legs(every)
    tm = F.load_treasury_marks(cfg)
    tick_bp = tick_bp_by_session(tm, cal)
    bases_by_k: dict[int, dict[str, Any]] = {1: inp.bases}
    fallbacks: dict[str, dict[str, int]] = {}
    for k in KS[1:]:
        raw_k = load_bases_k(cfg, cal, slots, tm, k)
        fallbacks[f"k{k}"] = fallback_counts(raw_k, legs)
        bases_by_k[k] = {b: with_fallback(inp.bases[b], raw_k[b]) for b in F.BASES}
    if max(F.LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)

    views: dict[str, dict[str, Any]] = {}
    sharpe_tab: dict[str, dict[str, float]] = {}
    gross_tab: dict[str, dict[str, Any]] = {}
    frozen_net: FloatArray | None = None
    nets: dict[str, FloatArray] = {}
    for k in KS:
        bl = [bases_by_k[k][b] for b in F.BASES]
        stress_views: dict[str, Mapping[str, Release] | None] = {"desk_v1": None}
        fixed = dict.fromkeys(F.TREASURY, FIXED_TICKS[k])
        stress_views["stress_fixed"] = stress_ticks(tick_bp, fixed, fixed)
        if s0 is not None:
            pre = {r: s0["_pre_ticks"][r][k] for r in F.TREASURY}
            post = {r: s0["_post_ticks"][r][k] for r in F.TREASURY}
            stress_views["stress_measured"] = stress_ticks(tick_bp, pre, post)
            pre_r = {r: s0["_pre_ratio"][r][k] for r in F.TREASURY}
            post_r = {r: s0["_post_ratio"][r][k] for r in F.TREASURY}
            stress_views["stress_ratio_sensitivity"] = stress_ratio(cal.n, pre_r, post_r)
        gross_k: FloatArray | None = None
        for view, rel in stress_views.items():
            gross, cost = ledger_k(bl, legs, cal.n, slots, k, release=rel)
            net = gross - cost
            if k == 1 and view == "desk_v1":
                if not np.array_equal(net, mach.net["full"]):
                    msg = "k = 1 ledger differs from the frozen ledger"
                    raise AssertionError(msg)
                frozen_net = net
            gross_k = gross
            name = f"k{k}_{view}"
            nets[name] = net
            views[name] = {p: stats(net, cal, ys) for p, ys in PERIODS.items()} | {
                s: stats(net, cal, ys) for s, ys in SAMPLES.items()
            }
            sharpe_tab[name] = {p: views[name][p]["sharpe"] for p in PERIODS}
        assert gross_k is not None
        by_kind = {}
        for kind, label in ((F.KIND_PRE, "w2_timed_legs"), (F.KIND_POST, "w3_legs")):
            sub = legs_subset(legs, legs.kind == kind)
            g_sub, _ = ledger_k(bl, sub, cal.n, slots, k)
            by_kind[label] = {
                p: round(float(g_sub[np.isin(cal.year, ys)].sum()), 2) for p, ys in PERIODS.items()
            }
        gross_tab[f"k{k}"] = {
            "gross_sharpe": {
                p: round(F.sharpe(gross_k[np.isin(cal.year, ys)]), 4) for p, ys in PERIODS.items()
            },
            "gross_sum_bp_units_by_leg_kind": by_kind,
        }
    assert frozen_net is not None
    reproduced = {
        p: {"this_build": sharpe_tab["k1_desk_v1"][p], "frozen_file": frozen_ref[p]["sharpe"]}
        for p in PERIODS
    }
    if any(v["this_build"] != v["frozen_file"] for v in reproduced.values()):
        msg = f"frozen Sharpe not reproduced: {reproduced}"
        raise AssertionError(msg)
    stress_used = s0["stress_used"] if s0 is not None else "fixed"
    gate = gates(sharpe_tab, stress_used)
    k5 = nets[f"k{K_MAIN}_desk_v1"]
    corr = {
        p: round(float(np.corrcoef(frozen_net[m], k5[m])[0, 1]), 4)
        for p, ys in PERIODS.items()
        for m in [np.isin(cal.year, ys)]
    }
    step0_public = (
        {k: v for k, v in s0.items() if not k.startswith("_")} if s0 is not None else None
    )
    results: dict[str, Any] = {
        "card": CARD,
        "build": BUILD,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": frozen_hash(),
        "rulings": list(RULINGS),
        "seal": {
            "backtest_latest_date_loaded": dict(F.LOADED),
            "backtest_last_readable": cfg.data_end.isoformat(),
            "step0_window": [STEP0_START.isoformat(), STEP0_END.isoformat()],
            "step0_reads": "top-of-book spread and depth only (bbo-1s, tbbo); no return",
        },
        "selection": {
            "held_identical_to_frozen": True,
            "held_cell_years": n_held,
            "frozen_reproduced": reproduced,
            "release_legs_traded": {
                "w2_timed": int((legs.kind == F.KIND_PRE).sum()),
                "w3": int((legs.kind == F.KIND_POST).sum()),
            },
            "fallback_to_k1_price": fallbacks,
        },
        "step0": step0_public,
        "sharpe_table": sharpe_tab,
        "gross": gross_tab,
        "daily_corr_k5_vs_frozen_desk_v1": corr,
        "views": views,
        "gates": gate,
        "verdict": "PASS (this build; agreement judged at intake)"
        if gate["pass_this_build"]
        else "FAIL",
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_trials(results)
    return results


# ------------------------------------------------------------------ trials


ARMS: Final[dict[str, str]] = {
    "K1": "k1_desk_v1",
    "K1S": "k1_stress_measured",
    "K1SF": "k1_stress_fixed",
    "K2": "k2_desk_v1",
    "K2S": "k2_stress_measured",
    "K5": "k5_desk_v1",
    "K5S": "k5_stress_measured",
    "K5SF": "k5_stress_fixed",
    "K10": "k10_desk_v1",
    "K10S": "k10_stress_measured",
}


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only), format of ``b51o/trials.jsonl``."""
    rows: list[dict[str, Any]] = []
    note = (
        f"L0 batch 52 build Z (Claude), {CARD}; rulings in L0/claude/{BUILD}/REPORT.md; "
        "stressed arms end in S (measured tape stress) or SF (fixed stress)"
    )
    stress = res["gates"]
    for arm, view in ARMS.items():
        if view not in res["views"]:
            continue
        v = res["views"][view]
        blocks: list[tuple[str, str, str]] = [(s, s, "") for s in SAMPLES]
        blocks += [
            ("development", "2013-2018", "_2013_2018"),
            ("validation", "2019-2024", "_2019_2024"),
        ]
        for sample, key, suffix in blocks:
            st = v[key]
            metrics: list[tuple[str, float, str]] = [
                (f"sharpe{suffix}", st["sharpe"], "ratio"),
                (f"nw_t_lag10{suffix}", st["nw_t_lag10"], "t"),
                (f"mean_bp_per_session{suffix}", st["mean_daily_net_bp"], "bp"),
                (f"years_positive{suffix}", st["years_positive"], "count"),
            ]
            if arm == "K5" and key == "2019-2024":
                metrics.append(("l0_pass", float(stress["pass_this_build"]), "bool"))
            for metric, value, unit in metrics:
                x = float(value)
                if not math.isfinite(x):
                    msg = f"non-finite trial value {metric}"
                    raise ValueError(msg)
                rows.append(
                    {
                        "candidate_id": f"{CARD}/{arm}/{BUILD}",
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": x,
                        "unit": unit,
                        "n_obs": int(st["sessions"]),
                        "cost_id": COST_ID,
                        "code": res["code_sha256"],
                        "status": "ok",
                        "note": note,
                    }
                )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--no-step0`` skips the tape (fixed stress only; for debugging)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--no-step0", action="store_true")
    args = ap.parse_args(argv)
    res = run(with_step0=not args.no_step0)
    show = {
        "sharpe_table": res["sharpe_table"],
        "gates": res["gates"],
        "verdict": res["verdict"],
        "fallbacks": res["selection"]["fallback_to_k1_price"],
    }
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
