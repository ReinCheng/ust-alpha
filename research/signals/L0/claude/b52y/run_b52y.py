"""CLOCKEXEC-1 build Y: the frozen CLOCKWF-1 book with its release legs filled at a quiet minute.

Binding text: card CLOCKEXEC-1 of ``research/signals/L0/batch_2026-12-10_b52_reaction.md`` and its
rule ``research/ideas/round52_2026-12-10/SCOUT_EXECUTION.md`` (section 2); the rulings are listed
in ``RULINGS`` below and in ``REPORT.md`` in this folder. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (its sha256 is
checked): calendar, clocks, the six Treasury roots and the red pack, cells, walk-forward
selection, sizing, the netted ledger and the statistics. New here:

- the slot prices at offset k (W2 exits at the price at T-k, W3 entries at the price at T+k), read
  with the frozen slot query whose two bar windows are moved by k (k = 1 is the frozen query);
- an execution ledger that feeds the frozen ``ledger`` an expanded slot table, so every order sits
  at its own minute and netting stays the frozen same-root, same-contract, same-minute rule;
- the release stress: extra slippage in ticks on netted Treasury orders at T-k / T+k;
- step 0: quoted spread and top-of-book depth at T-10..T+10 around the book's timed clocks against
  ordinary minutes on the 2025-12..2026-11 ``bbo-1s`` tape (EXEC-2's P0 method; quotes only, no
  return and no mid change is computed there).

Run from the repo root::

    uv run --locked python research/signals/L0/claude/b52y/run_b52y.py

Writes ``results.json`` and ``trials.jsonl`` here. Returns are read through 2024-12-31 only
(the frozen machine's own guards); the 2025-26 tape is read for quotes only. Outputs are
aggregates (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.book.mtm_sources import DURATION
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.decisions import validate_trial
from ustalpha.units import spec

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
L0_CLAUDE: Final = HERE.parent
FROZEN_PATH: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen.py"
FROZEN_RESULTS: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen_results.json"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def _load_module(name: str, path: Path) -> ModuleType:
    spec_ = importlib.util.spec_from_file_location(name, path)
    if spec_ is None or spec_.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec_)
    sys.modules[spec_.name] = mod
    spec_.loader.exec_module(mod)
    return mod


F: Final = _load_module("clockwf1_frozen_b52y", FROZEN_PATH)
F.OUT = HERE  # nothing is ever written next to the frozen script

CARD: Final = "CLOCKEXEC-1"
BUILD: Final = "b52y"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
K_PRIMARY: Final = 5
KS: Final = (1, 2, 5, 10)  # 1 = the frozen fills; 2 and 10 reported, never deciding
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SUBPERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2019-2022": tuple(range(2019, 2023)),
    "2023-2024": (2023, 2024),
}
SAMPLE_OF: Final = {
    "2013-2018": "development",
    "2019-2024": "validation",
    "2019-2022": "validation",
    "2023-2024": "recent",
}
FROZEN_SHARPE: Final = {"2013-2018": 0.5792, "2019-2024": 1.0405}
PASS_MAX_DROP: Final = 0.05
PASS_STRESS_GAIN: Final = 0.10
# Fixed release stress of the card (ticks per order): half a tick at T+-1, a quarter at T+-5.
# k = 2 and 10 are not in the card; ruling 9 gives them the quarter tick (reported only).
FIXED_STRESS_TICKS: Final = {1: 0.5, 2: 0.25, 5: 0.25, 10: 0.25}
OFFSETS: Final = (-10, -5, -2, -1, 1, 2, 5, 10)  # step-0 decision minutes relative to T

# step 0 (EXEC-2 method on bbo-1s)
TAPE: Final = DATA_DIR / "norm" / "v1"
ROLLS: Final = DATA_DIR / "studies" / "exec1_conf" / "rolls_volume.parquet"
S0_START: Final = date(2025, 12, 1)
S0_END: Final = date(2026, 11, 30)
S0_CLOSED: Final = frozenset({date(2025, 12, 25), date(2026, 1, 1)})
NY: Final = ZoneInfo("America/New_York")
NS: Final = 1_000_000_000
NS_MIN: Final = 60 * NS
QUOTE_AGE_NS: Final = 30 * NS
SIZE_DV01_USD: Final = 3_000.0
GRID_EXCLUDE_MIN: Final = 11  # grid minutes within +-11 of any release are not ordinary
MIN_EVENT_DAYS: Final = 30  # pooled (root, offset) cell: fewer and the tape is "too thin"
MIN_GROUP_DAYS: Final = 20  # (root, offset, release minute) cell used on its own from this count
EVENT_FILES: Final = ("us_bls_0830_2009_2026.csv", "us_1000_rule_releases.csv")

RULINGS: Final = (
    "1 Machine: clockwf1_frozen.py imported unchanged (sha256 checked); default sealed run (test "
    "years 2013-2024, data through 2024-12-31), primary training lag, full book. Selection, signs, "
    "weights, concurrency and the traded-event masks (OPS-1 footprint included) are the frozen "
    "machine's; the held list is asserted equal, field by field, to clockwf1_frozen_results.json, "
    "and k = 1 must reproduce the frozen daily net exactly.",
    "2 Fill bars: price at T-k = last close of bars starting T-60..T-(k+1) (k = 1: the frozen "
    "T-60..T-2); price at T+k = close of the first bar starting T+(k-1)..T+29 (k = 1: the frozen "
    "T..T+29). This is the frozen slot query with only those two bar windows moved; the pack legs "
    "use the same query on their own bars.",
    "3 Order minutes: W2 exits at T-k and W3 entries at T+k (time codes in the frozen ledger); "
    "netting stays the frozen same root, contract and minute rule. Implemented by passing the "
    "frozen ledger an expanded slot table (rows T-k, T+k, then T-1, T+1 as fallbacks); no ledger "
    "code is copied.",
    "4 Missing quiet-minute price: if an event traded by the frozen book has no price at T-k (or "
    "T+k) for a leg, that leg keeps its frozen T-1 (T+1) price and minute. Counts are reported.",
    "5 Step 0 source: the local tape has bbo-1s (top of book each second, from 2025-11-30) and "
    "tbbo but no mbo; EXEC-2's method reads bbo-1s, so bbo-1s is used (with trades only to detect "
    "half days, as EXEC-2). Window 2025-12-01..2026-11-30 (EXEC-2's), volume front from "
    "exec1_conf/rolls_volume, roll days, half days, 2025-12-25 and 2026-01-01 skipped. Quotes "
    "only: no mid change or return is computed on this window.",
    "6 Step 0 clocks: every event of the frozen machine's 18 timed clocks in the window, one "
    "observation per root per distinct (date, release minute); decision instants T-10, T-5, T-2, "
    "T-1, T+1, T+2, T+5, T+10 at second :00 of that New York minute (the instant the fill bar "
    "closes). Ordinary minutes: EXEC-2's 5-minute grid 08:00-14:55 minus minutes within +-11 of "
    "any event in the two release files, any auction or FOMC time or any of the 18 clocks.",
    "7 Step 0 measure: EXEC-2 policy P0 (cross at the touch for its displayed size, one more tick "
    "for the rest) for a buy and a sell of USD 3k DV01 (contracts = round(3000 / (mid x USD per "
    "point x D / 1e4)), D = ustalpha.book.mtm_sources.DURATION); quote fresh within 30 s, on the "
    "tick grid, both sizes > 0. Reported in ticks: half-spread, P0 cost, top depth (mean of bid "
    "and ask size), share of orders larger than the touch; and each as a ratio to the root's "
    "ordinary minutes.",
    "8 Measured stress: extra ticks per order at T-k (T+k) = mean P0 cost at that offset minus "
    "mean P0 cost on ordinary minutes, floored at 0, per root and release minute when that cell "
    "has >= 20 event-days, else pooled over release minutes for the root and offset. It is the "
    "decision stress when every pooled (root, offset) cell at T-1, T+1, T-5, T+5 has >= 30 "
    "event-days with a valid quote; otherwise the tape is too thin and the card's fixed stress "
    "decides. Both are always reported.",
    "9 Fixed stress: half a tick per netted order at T+-1 and a quarter tick at T+-5 (the card); "
    "k = 2 and 10 get a quarter tick (reported only). A fallback leg (ruling 4) is stressed at "
    "its T+-1 rate.",
    "10 Stress scope: Treasury legs only (the red pack is not on the step-0 tape and is not "
    "stressed, as in the red team's M4); ticks from ustalpha.units.spec converted to yield bp "
    "with the marks' DV01 (tick x 100 / dv01_bp, forward- then back-filled over sessions), the "
    "red team's M4 conversion; marks orders get no stress. When two stressed orders net at one "
    "minute the larger rate applies.",
    "11 Gates (both periods 2013-2018 and 2019-2024, unrounded Sharpe): (1) k5 net Sharpe at "
    "desk-v1 >= frozen - 0.05; (2) k5 stressed Sharpe >= frozen stressed + 0.10; (3) held list "
    "identical (asserted). The build-agreement gate (to 0.01 of Sharpe) is judged at intake.",
    "12 Trials: 2013-2018 = development, 2019-2024 = validation (the decision.json convention for "
    "CLOCKWF-1 and batch 51's builds); 2019-2022 (validation) and 2023-2024 (recent) Sharpe rows "
    "are written beside them. candidate ids CLOCKEXEC-1/K<k>/b52y (desk-v1) and "
    "CLOCKEXEC-1/K<k>S/b52y (under the decision stress); K1 = the frozen book.",
)


# ------------------------------------------------------------------ fills at offset k

_PRE_FROZEN: Final = "FILTER (WHERE m BETWEEN slot - 60 AND slot - 2) AS pre_px"
_POST_FROZEN: Final = "FILTER (WHERE m BETWEEN slot AND slot + 29) AS post_px"


def slot_sql(k: int) -> str:
    """The frozen slot query with the price at T-k and the price at T+k (ruling 2)."""
    if k < 1:
        msg = f"k must be >= 1, got {k}"
        raise ValueError(msg)
    sql: str = F._SLOT_SQL
    for old in (_PRE_FROZEN, _POST_FROZEN):
        if sql.count(old) != 1:
            msg = f"frozen slot query changed: {old!r} not found once"
            raise ValueError(msg)
    if k == 1:
        return sql  # the frozen query itself
    pre = f"FILTER (WHERE m BETWEEN slot - 60 AND slot - {k + 1}) AS pre_px"
    post = f"FILTER (WHERE m BETWEEN slot + {k - 1} AND slot + 29) AS post_px"
    return sql.replace(_PRE_FROZEN, pre).replace(_POST_FROZEN, post)


@contextmanager
def fills_at(k: int) -> Iterator[None]:
    """Make the frozen ``slot_prices`` read the prices at T-k and T+k inside the block."""
    old = F._SLOT_SQL
    F._SLOT_SQL = slot_sql(k)
    try:
        yield
    finally:
        F._SLOT_SQL = old


@dataclass(frozen=True, slots=True, kw_only=True)
class Fills:
    """Per base: long P&L from the previous mark to T-k and from T+k to the mark (slots x n)."""

    k: int
    pre: dict[str, FloatArray]
    post: dict[str, FloatArray]


def load_fills(inp: Any, cfg: Any, tm: pd.DataFrame, k: int) -> Fills:
    """Slot P&L at offset k for the six roots and the pack, from the frozen loaders."""
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    pre: dict[str, FloatArray] = {}
    post: dict[str, FloatArray] = {}
    with fills_at(k):
        for root in F.TREASURY:
            panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
            intr = F.slot_prices(panel, "ts", inp.slots, cfg.data_end)
            b = F.treasury_base(
                root, tm, intr, inp.cal, cost_side=float(inp.bases[root].side[0]), slots=inp.slots
            )
            pre[root], post[root] = b.pre, b.post
        pk = F.load_pack(inp.cal, cfg, inp.slots)
        pre["PACK"], post["PACK"] = pk.pre, pk.post
    return Fills(k=k, pre=pre, post=post)


# ------------------------------------------------------------------ execution ledger


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecBook:
    """Daily gross, netted desk cost, and the release stress of one fill offset."""

    k: int
    gross: FloatArray
    cost: FloatArray
    stress_fixed: FloatArray
    stress_measured: FloatArray
    fallback_pre: int
    fallback_post: int
    legs_pre: int
    legs_post: int

    @property
    def net(self) -> FloatArray:
        """Net at desk-v1 (no extra slippage)."""
        return self.gross - self.cost


def expanded(bases: Mapping[str, Any], slots: Any, fills: Fills) -> tuple[dict[str, Any], Any, int]:
    """Bases with 4S slot rows (T-k, T+k, T-1, T+1) and the matching slot table (ruling 3)."""
    k = fills.k
    smin = slots.array
    s = len(smin)
    minutes = np.concatenate([smin - (k - 1), smin + (k - 1), smin, smin])
    xs = F.Slots(tuple(int(m) for m in minutes))
    out: dict[str, Any] = {}
    for name, b in bases.items():
        nan = np.full_like(b.pre, np.nan)
        pre = np.vstack([fills.pre[name], nan, b.pre, nan])
        post = np.vstack([nan, fills.post[name], nan, b.post])
        out[name] = replace(b, pre=pre, post=post)
    return out, xs, s


def exec_legs(legs: Any, fills: Fills, s: int) -> tuple[Any, dict[str, int]]:
    """Leg events with slot rows pointing at the T-k / T+k fills (frozen T+-1 when missing)."""
    slot = legs.slot.copy()
    counts = {"fallback_pre": 0, "fallback_post": 0, "legs_pre": 0, "legs_post": 0}
    for bi, name in enumerate(F.BASES):
        for kind, mat, off_ok, off_fb, tag in (
            (F.KIND_PRE, fills.pre[name], 0, 2 * s, "pre"),
            (F.KIND_POST, fills.post[name], s, 3 * s, "post"),
        ):
            m = (legs.base == bi) & (legs.kind == kind)
            if not m.any():
                continue
            sl, d = legs.slot[m], legs.d[m]
            ok = np.isfinite(mat[sl, d])
            slot[m] = np.where(ok, sl + off_ok, sl + off_fb)
            counts[f"legs_{tag}"] += int(m.sum())
            counts[f"fallback_{tag}"] += int((~ok).sum())
    return replace(legs, slot=slot), counts


def tick_bp_by_session(tm: pd.DataFrame, cal: Any) -> dict[str, FloatArray]:
    """One tick in yield bp per USD 3k DV01 unit per session (ruling 10; the red team's M4)."""
    out: dict[str, FloatArray] = {}
    for r in F.TREASURY:
        rows = tm.loc[tm["root"].eq(r)]
        idx = rows["session_date"].map(cal.pos)
        ok = idx.notna().to_numpy()
        arr = np.full(cal.n, np.nan)
        arr[idx.to_numpy()[ok].astype(np.int64)] = (
            spec(r).tick * 100.0 / rows["dv01_bp"].to_numpy(dtype=float)[ok]
        )
        out[r] = pd.Series(arr).ffill().bfill().to_numpy()
    return out


def release_stress(
    bases: Sequence[Any],
    legs: Any,
    n: int,
    slots: Any,
    *,
    rate: Mapping[str, FloatArray],
    tick_bp: Mapping[str, FloatArray],
) -> FloatArray:
    """Daily extra cost of netted Treasury orders at release offsets (bp per USD 3k DV01 unit).

    ``rate[root][row]``: extra ticks per order for an order on expanded slot row ``row``. The
    orders are those the frozen ledger places for W2 exits and W3 entries, at the same minutes,
    netted by root, contract and minute.
    """
    smin = slots.array
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    tr: list[FloatArray] = []
    for bi, base in enumerate(bases):
        if base.name == "PACK":
            continue
        for kind, sgn, off in ((F.KIND_PRE, -1.0, -1), (F.KIND_POST, 1.0, 1)):
            m = (legs.base == bi) & (legs.kind == kind)
            if not m.any():
                continue
            d, sl = legs.d[m], legs.slot[m]
            tb.append(np.full(len(d), bi, dtype=np.int64))
            tc.append(base.into[d, 0])
            tt.append(d * F.DAY + smin[sl] + off)
            tq.append(sgn * legs.size[m])
            tr.append(rate[base.name][sl])
    out = np.zeros(n)
    if not tb:
        return out
    trades = pd.DataFrame(
        {
            "base": np.concatenate(tb),
            "contract": np.concatenate(tc),
            "time": np.concatenate(tt),
            "qty": np.concatenate(tq),
            "rate": np.concatenate(tr),
        }
    )
    net = trades.groupby(["base", "contract", "time"], sort=False).agg(
        qty=("qty", "sum"), rate=("rate", "max")
    )
    net = net.reset_index()
    q = net["qty"].abs().to_numpy()
    sess = (net["time"].to_numpy() // F.DAY).astype(np.int64)
    tbp = np.empty(len(net))
    for bi, base in enumerate(bases):
        sel = net["base"].to_numpy() == bi
        if sel.any():
            tbp[sel] = tick_bp[base.name][sess[sel]]
    np.add.at(out, sess, np.where(q > 1e-12, q * net["rate"].to_numpy() * tbp, 0.0))
    return out


def stress_rows(
    rates: Mapping[tuple[str, int], Mapping[int, float]], k: int, slots: Any
) -> dict[str, FloatArray]:
    """Per-root rate by expanded slot row from per (root, offset) rates by release minute."""
    smin = slots.array
    out: dict[str, FloatArray] = {}
    for r in F.TREASURY:
        parts = [
            [rates[(r, off)][int(m)] for m in smin] for off in (-k, k, -1, 1)
        ]  # rows T-k, T+k, then the T-1, T+1 fallbacks
        out[r] = np.array([x for p in parts for x in p], dtype=float)
    return out


def exec_book(
    inp: Any,
    held: Mapping[int, Sequence[Any]],
    fills: Fills,
    *,
    fixed: Mapping[tuple[str, int], Mapping[int, float]],
    measured: Mapping[tuple[str, int], Mapping[int, float]],
    tick_bp: Mapping[str, FloatArray],
) -> ExecBook:
    """The frozen book with W2 exits at T-k and W3 entries at T+k, and its release stress."""
    bases_x, slots_x, s = expanded(inp.bases, inp.slots, fills)
    every = [h for hs in held.values() for h in hs]
    legs, counts = exec_legs(F.book_legs(every), fills, s)
    base_list = [bases_x[b] for b in F.BASES]
    gross, cost = F.ledger(base_list, legs, inp.cal.n, slots_x)
    stress = {
        name: release_stress(
            base_list,
            legs,
            inp.cal.n,
            slots_x,
            rate=stress_rows(rt, fills.k, inp.slots),
            tick_bp=tick_bp,
        )
        for name, rt in (("fixed", fixed), ("measured", measured))
    }
    return ExecBook(
        k=fills.k,
        gross=gross,
        cost=cost,
        stress_fixed=stress["fixed"],
        stress_measured=stress["measured"],
        **counts,
    )


def fixed_rates(slots: Any) -> dict[tuple[str, int], dict[int, float]]:
    """The card's fixed stress by (root, offset) and release minute (ruling 9)."""
    return {
        (r, sgn * k): {int(m): FIXED_STRESS_TICKS[k] for m in slots.array}
        for r in F.TREASURY
        for k in KS
        for sgn in (-1, 1)
    }


# ------------------------------------------------------------------ held list identity


def held_summary(held: Mapping[int, Sequence[Any]]) -> dict[str, list[dict[str, Any]]]:
    """The frozen summary's ``cells_held`` fields, per year."""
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


def assert_held_identical(held: Mapping[int, Sequence[Any]], frozen: Mapping[str, Any]) -> int:
    """Raise unless the held cells equal the frozen results byte for byte; return the count."""
    mine = held_summary(held)
    theirs = {y: frozen["primary_lag_auto"]["years"][y]["cells_held"] for y in mine}
    if json.dumps(mine, sort_keys=True) != json.dumps(theirs, sort_keys=True):
        msg = "held cells differ from clockwf1_frozen_results.json"
        raise AssertionError(msg)
    return sum(len(v) for v in mine.values())


# ------------------------------------------------------------------ step 0: spreads and depth


@dataclass(frozen=True, slots=True)
class Quotes:
    """Top of book (bbo-1s) of one front contract, UTC ns on ``ts_recv``."""

    t: IntArray
    bid: FloatArray
    ask: FloatArray
    bq: IntArray
    aq: IntArray
    ok: npt.NDArray[np.bool_]

    def at(self, t_ns: int) -> int:
        """Index of the last quote at or before ``t_ns`` if valid and fresh, else -1."""
        i = int(self.t.searchsorted(t_ns, side="right")) - 1
        if i < 0 or t_ns - int(self.t[i]) > QUOTE_AGE_NS or not bool(self.ok[i]):
            return -1
        return i


def make_quotes(qf: pd.DataFrame, tick: float) -> Quotes:
    """Quotes from bbo-1s rows; a quote off the tick grid or crossed is invalid (EXEC-2)."""
    qf = qf.sort_values("ts_recv", kind="stable")
    bid = qf["bid_px_00"].to_numpy(np.float64)
    ask = qf["ask_px_00"].to_numpy(np.float64)
    bq = qf["bid_sz_00"].to_numpy(np.int64)
    aq = qf["ask_sz_00"].to_numpy(np.int64)
    with np.errstate(invalid="ignore"):
        on_grid = (np.abs(bid / tick - np.round(bid / tick)) < 1e-6) & (
            np.abs(ask / tick - np.round(ask / tick)) < 1e-6
        )
        ok = np.isfinite(bid) & np.isfinite(ask) & (bid > 0) & (ask < 1e6) & (ask > bid)
    ok &= on_grid & (bq > 0) & (aq > 0)
    t = pd.DatetimeIndex(qf["ts_recv"]).as_unit("ns").asi8.astype(np.int64)
    return Quotes(t, bid, ask, bq, aq, ok)


def n_contracts(mid: float, root: str) -> int:
    """Contracts for USD 3k DV01 at this mid (EXEC-2's sizing)."""
    sp = spec(root)
    dv01 = mid * (sp.tick_usd / sp.tick) * DURATION[root] / 1e4
    return max(1, round(SIZE_DV01_USD / dv01))


def p0_ticks(side: int, qty: int, q: Quotes, i: int, tick: float) -> float:
    """EXEC-2 P0: cross at the touch for its size, one tick worse for the rest; cost in ticks."""
    mid = 0.5 * (float(q.bid[i]) + float(q.ask[i]))
    px, depth = (float(q.ask[i]), int(q.aq[i])) if side == 1 else (float(q.bid[i]), int(q.bq[i]))
    at_touch = min(qty, depth)
    avg = (at_touch * px + (qty - at_touch) * (px + side * tick)) / qty
    return side * (avg - mid) / tick


def quote_row(q: Quotes, i: int, root: str) -> dict[str, float] | None:
    """Spread, depth and P0 cost (buy and sell averaged) in ticks at quote ``i``."""
    if i < 0:
        return None
    tick = spec(root).tick
    mid = 0.5 * (float(q.bid[i]) + float(q.ask[i]))
    qty = n_contracts(mid, root)
    touch = min(int(q.bq[i]), int(q.aq[i]))
    return {
        "half_spread_ticks": 0.5 * (float(q.ask[i]) - float(q.bid[i])) / tick,
        "p0_ticks": 0.5 * (p0_ticks(1, qty, q, i, tick) + p0_ticks(-1, qty, q, i, tick)),
        "depth": 0.5 * (int(q.bq[i]) + int(q.aq[i])),
        "over_touch": float(qty > touch),
        "contracts": float(qty),
    }


def ny_ns(day: date, minute: int) -> int:
    """UTC nanoseconds of a New York minute of the day (second :00)."""
    t = datetime.combine(day, time(minute // 60, minute % 60), NY).astimezone(UTC)
    return int(pd.Timestamp(t).value)


def step0_events() -> tuple[list[tuple[date, int]], dict[date, set[int]]]:
    """Distinct (date, release minute) of the 18 timed clocks in the window; minutes to exclude.

    Reads the calendar files through the frozen loader with the window's end; the frozen seal
    record (``F.LOADED``) is restored afterwards (calendar dates are not returns).
    """
    saved = dict(F.LOADED)
    try:
        raw = F.raw_calendars(REPO_ROOT, S0_END)
    finally:
        F.LOADED.clear()
        F.LOADED.update(saved)
    events: set[tuple[date, int]] = set()
    for days, minutes in raw.values():
        events.update((d, int(m)) for d, m in zip(days, minutes, strict=True))
    excl: dict[date, set[int]] = {}
    for d, m in events:
        excl.setdefault(d, set()).add(m)
    ev_dir = REPO_ROOT / "configs" / "events"
    for name in EVENT_FILES:
        f = pd.read_csv(ev_dir / name, comment="#", dtype=str)
        for d_s, t_s in zip(f["date"], f["time_et"], strict=True):
            d = date.fromisoformat(d_s)
            if S0_START <= d <= S0_END:
                excl.setdefault(d, set()).add(F._hhmm(t_s))
    win = sorted((d, m) for d, m in events if S0_START <= d <= S0_END)
    return win, excl


def load_fronts(root: str) -> dict[date, tuple[int, bool]]:
    """Volume front per session: (instrument id, roll day or front change) (EXEC-2)."""
    frame = pd.read_parquet(
        ROLLS,
        columns=["session_date", "front_id", "rolled"],
        filters=[("root", "==", root)],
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


def _read_day(schema: str, root: str, day: date, fid: int, cols: list[str]) -> pd.DataFrame | None:
    files = sorted((TAPE / schema / f"root={root}" / f"date={day}").glob("*.parquet"))
    if not files:
        return None
    flt = [("instrument_id", "==", fid)]
    return pd.concat([pd.read_parquet(f, columns=cols, filters=flt) for f in files])


def day_rows(
    root: str, day: date, fid: int, *, releases: Sequence[int], excl: set[int]
) -> list[dict[str, Any]]:
    """Grid and release-offset rows of one root on one session (empty on a half day)."""
    tf = _read_day("trades", root, day, fid, ["ts_event"])
    if tf is None or tf.empty:
        return []
    tt = pd.DatetimeIndex(tf["ts_event"]).as_unit("ns").asi8
    if not ((tt >= ny_ns(day, 14 * 60 + 55)) & (tt < ny_ns(day, 15 * 60))).any():
        return []  # half day (EXEC-2)
    qcols = ["ts_recv", "bid_px_00", "ask_px_00", "bid_sz_00", "ask_sz_00"]
    qf = _read_day("bbo-1s", root, day, fid, qcols)
    if qf is None or qf.empty:
        return []
    q = make_quotes(qf, spec(root).tick)
    clocks = [
        ("grid", -1, 0, m)
        for m in range(8 * 60, 15 * 60, 5)
        if all(abs(m - e) > GRID_EXCLUDE_MIN for e in excl)
    ]
    clocks += [("event", m, off, m + off) for m in releases for off in OFFSETS]
    rows: list[dict[str, Any]] = []
    for kind, slot, off, minute in clocks:
        r = quote_row(q, q.at(ny_ns(day, minute)), root)
        if r is not None:
            rows.append({"root": root, "day": day, "kind": kind, "slot": slot, "off": off, **r})
    return rows


def step0_rows() -> pd.DataFrame:
    """One row per (root, day, clock kind, offset or grid minute): spread, depth, P0 in ticks."""
    events, excl = step0_events()
    by_day: dict[date, list[int]] = {}
    for d, m in events:
        by_day.setdefault(d, []).append(m)
    rows: list[dict[str, Any]] = []
    days = [S0_START + timedelta(days=i) for i in range((S0_END - S0_START).days + 1)]
    for root in F.TREASURY:
        fronts = load_fronts(root)
        for day in days:
            front = fronts.get(day)
            if day.weekday() >= 5 or day in S0_CLOSED or front is None or front[1]:
                continue
            rows += day_rows(
                root, day, front[0], releases=by_day.get(day, []), excl=excl.get(day, set())
            )
        print(f"step 0: {root} done", file=sys.stderr)
    return pd.DataFrame(rows)


METRICS: Final = ("half_spread_ticks", "p0_ticks", "depth", "over_touch")


def step0_summary(df: pd.DataFrame, slot_minutes: Sequence[int]) -> dict[str, Any]:
    """Tables in ticks and ratios to ordinary minutes; the measured stress (ruling 8)."""
    grid = df[df["kind"].eq("grid")].groupby("root")[list(METRICS)].mean()
    grid_n = df[df["kind"].eq("grid")].groupby("root").size()
    ev = df[df["kind"].eq("event")]
    pooled: list[dict[str, Any]] = []
    for (root, off), g in ev.groupby(["root", "off"], sort=True):
        row: dict[str, Any] = {"root": root, "offset_min": int(off), "event_days": len(g)}
        for mt in METRICS:
            row[mt] = round(float(g[mt].mean()), 4)
            base = float(grid.loc[root, mt])
            row[f"{mt}_ratio"] = round(float(g[mt].mean()) / base, 3) if base > 0 else math.nan
        row["extra_p0_ticks"] = round(
            max(float(g["p0_ticks"].mean()) - grid.loc[root, "p0_ticks"], 0.0), 4
        )
        pooled.append(row)
    by_minute: list[dict[str, Any]] = []
    for (root, off, slot), g in ev.groupby(["root", "off", "slot"], sort=True):
        by_minute.append(
            {
                "root": root,
                "offset_min": int(off),
                "release_minute": int(slot),
                "event_days": len(g),
                "half_spread_ticks": round(float(g["half_spread_ticks"].mean()), 4),
                "p0_ticks": round(float(g["p0_ticks"].mean()), 4),
                "depth_ratio": round(float(g["depth"].mean()) / float(grid.loc[root, "depth"]), 3),
                "extra_p0_ticks": round(
                    max(float(g["p0_ticks"].mean()) - float(grid.loc[root, "p0_ticks"]), 0.0), 4
                ),
            }
        )
    grid_rows = [
        {
            "root": r,
            "minutes": int(grid_n[r]),
            **{mt: round(float(grid.loc[r, mt]), 4) for mt in METRICS},
        }
        for r in grid.index
    ]
    pool_map = {(p["root"], p["offset_min"]): p for p in pooled}
    min_map = {(b["root"], b["offset_min"], b["release_minute"]): b for b in by_minute}
    measured: dict[str, dict[str, dict[str, float]]] = {}
    thin: list[str] = []
    for r in F.TREASURY:
        for off in OFFSETS:
            p = pool_map.get((r, off))
            if abs(off) in {1, 5} and (p is None or p["event_days"] < MIN_EVENT_DAYS):
                thin.append(f"{r} {off:+d}")
            per_min: dict[str, float] = {}
            for m in slot_minutes:
                b = min_map.get((r, off, int(m)))
                if b is not None and b["event_days"] >= MIN_GROUP_DAYS:
                    per_min[str(int(m))] = float(b["extra_p0_ticks"])
                elif p is not None:
                    per_min[str(int(m))] = float(p["extra_p0_ticks"])
                else:
                    per_min[str(int(m))] = FIXED_STRESS_TICKS[abs(off)]
            measured.setdefault(r, {})[str(off)] = per_min
    return {
        "window": [S0_START.isoformat(), S0_END.isoformat()],
        "source": "bbo-1s top of book, EXEC-2 P0, quotes only",
        "grid": grid_rows,
        "pooled": pooled,
        "by_release_minute": by_minute,
        "thin_cells": thin,
        "measured_decides": not thin,
        "measured_extra_ticks": measured,
    }


def measured_rates(s0: Mapping[str, Any]) -> dict[tuple[str, int], dict[int, float]]:
    """Measured stress as (root, offset) -> release minute -> extra ticks."""
    return {
        (r, int(off)): {int(m): float(v) for m, v in per.items()}
        for r, offs in s0["measured_extra_ticks"].items()
        for off, per in offs.items()
    }


# ------------------------------------------------------------------ statistics and output


def stats(x: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics plus Sharpe by year."""
    out: dict[str, Any] = F.period_stats(x, cal, years)
    out["sharpe_unrounded"] = float(F.sharpe(x[np.isin(cal.year, list(years))]))
    out["by_year"] = {str(y): round(F.sharpe(x[cal.year == y]), 3) for y in years}
    return out


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run(*, skip_step0: bool = False) -> dict[str, Any]:
    """Frozen machine, fills at k = 1, 2, 5, 10, step 0, stresses and gates."""
    if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
        msg = "clockwf1_frozen.py changed"
        raise RuntimeError(msg)
    cfg = F.make_config(None, post_pass=False)
    years = cfg.test_years
    inp = F.load_inputs(cfg)
    cal = inp.cal
    mach = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=years,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    frozen = json.loads(FROZEN_RESULTS.read_text())
    n_held = assert_held_identical(mach.held, frozen)
    tm = F.load_treasury_marks(cfg)
    tick_bp = tick_bp_by_session(tm, cal)
    fills = {k: load_fills(inp, cfg, tm, k) for k in KS}
    seal = {
        "latest_date_loaded": dict(F.LOADED),
        "last_readable": cfg.data_end.isoformat(),
        "step0_tape": "2025-12..2026-11 bbo-1s quotes and trade times only (no return)",
    }
    if max(F.LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    for name, b in inp.bases.items():  # k = 1 reads exactly the frozen prices
        for got, want in ((fills[1].pre[name], b.pre), (fills[1].post[name], b.post)):
            if not np.array_equal(got, want, equal_nan=True):
                msg = f"k = 1 fills differ from the frozen prices for {name}"
                raise AssertionError(msg)
    if skip_step0:
        s0: dict[str, Any] = {
            "skipped": True,
            "measured_decides": False,
            "measured_extra_ticks": {
                r: {str(o): {str(int(m)): FIXED_STRESS_TICKS[abs(o)] for m in inp.slots.array}
                    for o in OFFSETS}
                for r in F.TREASURY
            },
        }  # fmt: skip
    else:
        s0 = step0_summary(step0_rows(), inp.slots.array)
    fixed = fixed_rates(inp.slots)
    measured = measured_rates(s0)
    books = {
        k: exec_book(inp, mach.held, fills[k], fixed=fixed, measured=measured, tick_bp=tick_bp)
        for k in KS
    }
    diff = float(np.abs(books[1].net - mach.net["full"]).max())
    if diff > 1e-12:
        msg = f"k = 1 does not reproduce the frozen daily net (max diff {diff})"
        raise AssertionError(msg)
    decide = "measured" if s0["measured_decides"] else "fixed"
    allp = {**PERIODS, **SUBPERIODS}
    variants: dict[str, Any] = {}
    for k, bk in books.items():
        series = {
            "net": bk.net,
            "gross": bk.gross,
            "net_stress_fixed": bk.net - bk.stress_fixed,
            "net_stress_measured": bk.net - bk.stress_measured,
        }
        variants[f"k{k}"] = {
            "k": k,
            "legs_w2": bk.legs_pre,
            "legs_w3": bk.legs_post,
            "fallback_w2_to_t_minus_1": bk.fallback_pre,
            "fallback_w3_to_t_plus_1": bk.fallback_post,
            **{
                name: {p: stats(x, cal, ys) for p, ys in allp.items()} for name, x in series.items()
            },
        }
    gates: dict[str, Any] = {}
    stressed = f"net_stress_{decide}"
    for p in PERIODS:
        f0 = variants["k1"]["net"][p]["sharpe_unrounded"]
        f5 = variants[f"k{K_PRIMARY}"]["net"][p]["sharpe_unrounded"]
        s0f = variants["k1"][stressed][p]["sharpe_unrounded"]
        s5 = variants[f"k{K_PRIMARY}"][stressed][p]["sharpe_unrounded"]
        gates[p] = {
            "frozen_sharpe": round(f0, 4),
            "k5_sharpe": round(f5, 4),
            "change": round(f5 - f0, 4),
            "gate1_drop_le_0.05": bool(f5 >= f0 - PASS_MAX_DROP),
            "frozen_stressed_sharpe": round(s0f, 4),
            "k5_stressed_sharpe": round(s5, 4),
            "stress_gain": round(s5 - s0f, 4),
            "gate2_gain_ge_0.10": bool(s5 >= s0f + PASS_STRESS_GAIN),
        }
    verdict = {
        "decision_stress": decide,
        "gate1_both_periods": all(g["gate1_drop_le_0.05"] for g in gates.values()),
        "gate2_both_periods": all(g["gate2_gain_ge_0.10"] for g in gates.values()),
        "gate3_selection_identical": True,
        "gate4_builds_agree": "judged at intake (build Z)",
    }
    verdict["pass_this_build"] = bool(
        verdict["gate1_both_periods"] and verdict["gate2_both_periods"]
    )
    results: dict[str, Any] = {
        "card": CARD,
        "build": BUILD,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_sha256": FROZEN_SHA,
        "rulings": list(RULINGS),
        "seal": seal,
        "held": {"cells_held_total": n_held, "identical_to_frozen": True},
        "k1_reproduces_frozen_max_abs_diff": diff,
        "step0": s0,
        "variants": variants,
        "gates": gates,
        "verdict": verdict,
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_trials(results)
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows: per k, unstressed (K<k>) and under the decision stress (K<k>S)."""
    rows: list[dict[str, Any]] = []
    note = (
        "L0 batch 52 build Y (Claude), CLOCKEXEC-1; K1 = frozen fills; "
        f"stress = {res['verdict']['decision_stress']}; rulings in L0/claude/b52y/REPORT.md"
    )
    stressed = f"net_stress_{res['verdict']['decision_stress']}"
    for k in KS:
        v = res["variants"][f"k{k}"]
        for suffix, series in (("", "net"), ("S", stressed)):
            cid = f"{CARD}/K{k}{suffix}/{BUILD}"
            for p, sample in SAMPLE_OF.items():
                st = v[series][p]
                metrics: list[tuple[str, float, str]] = [("sharpe", st["sharpe"], "ratio")]
                if p in PERIODS:
                    metrics += [
                        ("nw_t_lag10", st["nw_t_lag10"], "t"),
                        ("mean_bp_per_session", st["mean_daily_net_bp"], "bp"),
                        ("years_positive", st["years_positive"], "count"),
                    ]
                    if suffix == "":
                        metrics.append(("gross_sharpe", v["gross"][p]["sharpe"], "ratio"))
                if k == K_PRIMARY and suffix == "" and p == "2019-2024":
                    metrics.append(("pass", float(res["verdict"]["pass_this_build"]), "bool"))
                for metric, value, unit in metrics:
                    val = float(value)
                    if not math.isfinite(val):
                        msg = f"non-finite trial value {cid} {metric}"
                        raise ValueError(msg)
                    rows.append(
                        {
                            "candidate_id": cid,
                            "run_id": RUN_ID,
                            "sample": sample,
                            "metric": metric,
                            "value": val,
                            "unit": unit,
                            "n_obs": int(st["sessions"]),
                            "cost_id": COST_ID,
                            "code": res["code_sha256"],
                            "status": "ok",
                            "note": note,
                        }
                    )
    for r in rows:
        problems = validate_trial(r)
        if problems:
            msg = f"invalid trial row: {problems}"
            raise ValueError(msg)
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in trial_rows(res)))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--skip-step0`` (fixed stress only; for a quick check)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--skip-step0", action="store_true")
    args = ap.parse_args(argv)
    res = run(skip_step0=args.skip_step0)
    show = {
        "gates": res["gates"],
        "verdict": res["verdict"],
        "headline": {
            f"k{k}": {
                s: {p: res["variants"][f"k{k}"][s][p]["sharpe"] for p in PERIODS}
                for s in ("net", "gross", "net_stress_fixed", "net_stress_measured")
            }
            for k in KS
        },
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
