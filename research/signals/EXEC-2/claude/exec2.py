"""EXEC-2: all-in execution cost at the near misses' clocks on the public CME tape.

Plan: ``research/signals/EXEC-2/README.md`` (pushed before this ran). Buy and sell orders of USD 3k
DV01 at fixed clocks; three policies (P0 cross now, P1 rest 30 s with a capped trade-through rule,
P2 imbalance-gated); cost = side x (average fill - decision mid) in yield bp. Writes aggregates only
(``results.json``, ``REPORT.md``); no price level is written.

Run: ``uv run --locked python research/signals/EXEC-2/claude/exec2.py``
"""

import csv
import json
import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
TAPE = REPO / "data" / "norm" / "v1"
CAL = REPO / "data" / "studies" / "exec1_conf"
OUT = Path(__file__).resolve().parent

START = date(2025, 12, 1)
END = date(2026, 11, 30)
CLOSED = frozenset({date(2025, 12, 25), date(2026, 1, 1)})
NY = ZoneInfo("America/New_York")
NS = 1_000_000_000
NS_MIN = 60 * NS
LATENCY_NS = 100_000_000
REST_NS = 30 * NS
QUOTE_AGE_NS = 30 * NS
MARKOUT_S = (10, 60, 300)
SIZE_DV01_USD = 3_000.0
IMBALANCE = 0.3
ROOTS = ("ZT", "ZF", "ZN", "UB")
# Minimum price increments in points (CME contract specs): ZT 1/8 of 1/32, ZF 1/4 of 1/32,
# ZN 1/2 of 1/32, UB 1/32. Checked against every quote below (a misfit quote is invalid).
TICK = {"ZT": 1 / 256, "ZF": 1 / 128, "ZN": 1 / 64, "UB": 1 / 32}
USD_PER_POINT = {"ZT": 2_000.0, "ZF": 1_000.0, "ZN": 1_000.0, "UB": 1_000.0}
# Book ledger duration proxies (ustalpha.book.mtm_sources.DURATION), restated to keep the script
# standalone; a test checks they match.
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "UB": 18.5}
POLICIES = ("P0", "P1", "P2")
AUCTION_ROOT = {
    "2-Year": "ZT",
    "3-Year": "ZF",
    "5-Year": "ZF",
    "7-Year": "ZN",
    "10-Year": "ZN",
    "20-Year": "UB",
    "30-Year": "UB",
}

type Ints = npt.NDArray[np.int64]
type Floats = npt.NDArray[np.float64]
type Side = Literal[1, -1]


@dataclass(frozen=True, slots=True)
class Quotes:
    """Interval-end top of book (bbo-1s), UTC ns on ``ts_recv``."""

    t: Ints
    bid: Floats
    ask: Floats
    bq: Ints
    aq: Ints
    ok: npt.NDArray[np.bool_]

    def at(self, t_ns: int) -> int:
        """Index of the last valid, fresh quote at or before ``t_ns``; -1 if none."""
        i = int(self.t.searchsorted(t_ns, side="right")) - 1
        if i < 0 or t_ns - int(self.t[i]) > QUOTE_AGE_NS or not bool(self.ok[i]):
            return -1
        return i

    def mid(self, i: int) -> float:
        """Midpoint of quote ``i`` in points."""
        return 0.5 * (float(self.bid[i]) + float(self.ask[i]))


@dataclass(frozen=True, slots=True)
class Trades:
    """Trades ordered by ``ts_event`` (UTC ns); aggressor +1 buy, -1 sell, 0 unspecified."""

    t: Ints
    px: Floats
    qty: Ints
    aggr: Ints


@dataclass(frozen=True, slots=True)
class Result:
    """One simulated order: cost in price points (signed so positive = paid) and fill detail."""

    cost_points: float
    passive_qty: int
    qty: int


def cross(side: Side, qty: int, q: Quotes, i: int, tick: float) -> tuple[float, int]:
    """Cross at the touch for its displayed size, one tick worse for the rest: (notional, qty)."""
    px, depth = (float(q.ask[i]), int(q.aq[i])) if side == 1 else (float(q.bid[i]), int(q.bq[i]))
    at_touch = min(qty, depth)
    rest = qty - at_touch
    return at_touch * px + rest * (px + side * tick), qty


def passive_fills(
    tr: Trades, side: Side, qty: int, *, limit: float, ahead: int, start_ns: int, end_ns: int
) -> int:
    """Contracts filled while resting at ``limit`` from ``start_ns`` (exclusive) to ``end_ns``.

    At the limit, only prints by an aggressor on the other side count, and they first use up the
    ``ahead`` contracts displayed before us. A print through the limit (any specified side) fills us
    only up to that print's size. Unspecified-side prints are ignored.
    """
    lo = int(tr.t.searchsorted(start_ns, side="right"))
    hi = int(tr.t.searchsorted(end_ns, side="right"))
    filled = 0
    for k in range(lo, hi):
        a = int(tr.aggr[k])
        if a == 0:
            continue
        px = float(tr.px[k])
        size = int(tr.qty[k])
        if px == limit and a == -side:
            use = min(size, ahead)
            ahead -= use
            filled += min(size - use, qty - filled)
        elif side * (px - limit) < 0:
            ahead = 0
            filled += min(size, qty - filled)
        if filled >= qty:
            return qty
    return filled


def simulate(
    policy: str, side: Side, qty: int, *, t0: int, q: Quotes, tr: Trades, tick: float
) -> Result | None:
    """Simulate one order at decision time ``t0``; None if a needed quote is missing."""
    i0 = q.at(t0)
    if i0 < 0:
        return None
    mid0 = q.mid(i0)
    bq, aq = int(q.bq[i0]), int(q.aq[i0])
    if policy == "P0" or (policy == "P2" and side * (bq - aq) / (bq + aq) > IMBALANCE):
        notional, _ = cross(side, qty, q, i0, tick)
        return Result(side * (notional / qty - mid0), 0, qty)
    limit, ahead = (float(q.bid[i0]), bq) if side == 1 else (float(q.ask[i0]), aq)
    got = passive_fills(
        tr, side, qty, limit=limit, ahead=ahead, start_ns=t0 + LATENCY_NS, end_ns=t0 + REST_NS
    )
    notional = got * limit
    if got < qty:
        i1 = q.at(t0 + REST_NS)
        if i1 < 0:
            return None
        rest_notional, _ = cross(side, qty - got, q, i1, tick)
        notional += rest_notional
    return Result(side * (notional / qty - mid0), got, qty)


def to_bp(points: float, mid: float, root: str) -> float:
    """Price points to yield bp with the root's duration proxy."""
    return points / mid * 1e4 / DURATION[root]


def contracts(mid: float, root: str) -> int:
    """Contracts for USD 3k DV01 at this mid."""
    dv01 = mid * USD_PER_POINT[root] * DURATION[root] / 1e4
    return max(1, round(SIZE_DV01_USD / dv01))


# ---------------------------------------------------------------- data


def ny_ns(day: date, clock: time) -> int:
    """UTC nanoseconds of a New York wall-clock time."""
    return pd.Timestamp(datetime.combine(day, clock, NY).astimezone(UTC)).value


def load_fronts(root: str) -> dict[date, tuple[int, str, bool]]:
    """Volume front per session: (instrument id, symbol, roll day or front change)."""
    frame = pd.read_parquet(
        CAL / "rolls_volume.parquet",
        columns=["session_date", "front_id", "front_symbol", "rolled"],
        filters=[("root", "==", root)],
    ).sort_values("session_date")
    out: dict[date, tuple[int, str, bool]] = {}
    prev: tuple[int, str] | None = None
    for raw, fid, sym, rolled in frame.itertuples(index=False, name=None):
        if pd.isna(fid):
            prev = None
            continue
        cur = (int(fid), str(sym))
        changed = prev is not None and cur != prev
        out[pd.Timestamp(raw).date()] = (cur[0], cur[1], bool(rolled) or changed)
        prev = cur
    return out


def _read(
    schema: str, root: str, days: Sequence[date], fid: int, cols: list[str]
) -> pd.DataFrame | None:
    """Read UTC-date partitions (the tape is partitioned by UTC date, not session)."""
    files = [
        f
        for d in days
        for f in sorted((TAPE / schema / f"root={root}" / f"date={d}").glob("*.parquet"))
    ]
    if not files:
        return None
    flt = [("instrument_id", "==", fid)]
    return pd.concat([pd.read_parquet(f, columns=cols, filters=flt) for f in files])


def load_session(root: str, day: date, fid: int) -> tuple[Quotes, Trades] | None:
    """Quotes and trades of one front for UTC date ``day`` (plus the day before for ZN evenings)."""
    days = [day - timedelta(days=1), day] if root == "ZN" else [day]
    qcols = ["ts_recv", "bid_px_00", "ask_px_00", "bid_sz_00", "ask_sz_00"]
    qf = _read("bbo-1s", root, days, fid, qcols)
    tf = _read("trades", root, days, fid, ["ts_event", "price", "size", "side", "action"])
    if qf is None or tf is None or qf.empty or tf.empty:
        return None
    qf = qf.sort_values("ts_recv")
    t = pd.DatetimeIndex(qf["ts_recv"]).as_unit("ns").asi8.astype(np.int64)
    bid = qf["bid_px_00"].to_numpy(np.float64)
    ask = qf["ask_px_00"].to_numpy(np.float64)
    bq = qf["bid_sz_00"].to_numpy(np.int64)
    aq = qf["ask_sz_00"].to_numpy(np.int64)
    tick = TICK[root]
    on_grid = (np.abs(bid / tick - np.round(bid / tick)) < 1e-6) & (
        np.abs(ask / tick - np.round(ask / tick)) < 1e-6
    )
    ok = np.isfinite(bid) & np.isfinite(ask) & (bid > 0) & (ask < 1e6) & (ask > bid)
    ok &= on_grid & (bq > 0) & (aq > 0)
    tf = tf[tf["action"].eq("T")].sort_values("ts_event", kind="stable")
    aggr = tf["side"].map({"B": 1, "A": -1, "N": 0}).fillna(0).to_numpy(np.int64)
    trades = Trades(
        t=pd.DatetimeIndex(tf["ts_event"]).as_unit("ns").asi8.astype(np.int64),
        px=tf["price"].to_numpy(np.float64),
        qty=tf["size"].to_numpy(np.int64),
        aggr=aggr,
    )
    return Quotes(t, bid, ask, bq, aq, ok), trades


def _dates(path: Path, col: str) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if START <= date.fromisoformat(r[col]) <= END]


def calendars() -> tuple[dict[date, list[int]], set[date], dict[date, set[str]]]:
    """Event exclusion windows (ns) by day, BLS 08:30 dates, auction roots by day."""
    excl: dict[date, list[int]] = defaultdict(list)
    bls: set[date] = set()
    for r in _dates(CAL / "us_bls_0830.csv", "date"):
        d = date.fromisoformat(r["date"])
        bls.add(d)
        excl[d].append(ny_ns(d, time(8, 30)))
    for r in _dates(CAL / "us_1000_releases.csv", "date"):
        d = date.fromisoformat(r["date"])
        if r["time_et"] == "10:00":
            excl[d].append(ny_ns(d, time(10)))
    auctions: dict[date, set[str]] = defaultdict(set)
    for r in _dates(CAL / "treasury_auctions_notes_bonds.csv", "auction_date"):
        d = date.fromisoformat(r["auction_date"])
        if r["closing_time_comp"] != "01:00 PM":
            continue
        excl[d].append(ny_ns(d, time(13)))
        root = AUCTION_ROOT.get(r["original_security_term"])
        if (
            root
            and r["security_type"] in {"Note", "Bond"}
            and r["inflation_index_security"] == "No"
            and r["floating_rate"] == "No"
        ):
            auctions[d].add(root)
    for r in _dates(CAL / "fomc_events.csv", "date"):
        if r.get("scheduled") == "1":
            d = date.fromisoformat(r["date"])
            hh, mm = r["statement_et"].split(":")
            excl[d].append(ny_ns(d, time(int(hh), int(mm))))
    return excl, bls, auctions


def in_event(excl: Sequence[int], t_ns: int) -> bool:
    """Inside e-1..e+5 minutes of any excluded event."""
    return any(e - NS_MIN <= t_ns < e + 6 * NS_MIN for e in excl)


# ---------------------------------------------------------------- replay


@dataclass(frozen=True, slots=True)
class Order:
    """A decision clock: its set, label and UTC ns time."""

    set: str
    clock: str
    t0: int


def grid_orders(day: date, excl: Sequence[int]) -> list[Order]:
    """The 5-minute 08:00-14:55 grid minus event minutes."""
    out = []
    for m in range(8 * 60, 15 * 60, 5):
        t = ny_ns(day, time(m // 60, m % 60))
        if not in_event(excl, t):
            out.append(Order("grid", "grid", t))
    return out


def stress_clock(q: Quotes, day: date) -> int | None:
    """End of the day's most volatile 10-minute window on the 08:05-14:55 grid, in ns."""
    best, best_t = -1.0, None
    for m in range(8 * 60 + 5, 14 * 60 + 56, 5):
        t = ny_ns(day, time(m // 60, m % 60))
        i, j = q.at(t), q.at(t - 10 * NS_MIN)
        if i < 0 or j < 0:
            continue
        move = abs(q.mid(i) - q.mid(j))
        if move > best:
            best, best_t = move, t
    return best_t


def day_orders(
    root: str,
    day: date,
    q: Quotes,
    *,
    excl: Sequence[int],
    bls: set[date],
    auc: dict[date, set[str]],
) -> list[Order]:
    """All decision clocks of one root on one session (README "Clocks")."""
    o = grid_orders(day, excl)
    if root == "ZN":
        o += [Order("SEAS-1", "14:30:00", ny_ns(day, time(14, 30))),
              Order("SEAS-1", "15:00:00", ny_ns(day, time(15)))]  # fmt: skip
        eve = day - timedelta(days=1)
        o += [Order("SEAS-2", "18:00:05", ny_ns(eve, time(18, 0, 5))),
              Order("SEAS-2", "19:00:00", ny_ns(eve, time(19)))]  # fmt: skip
    if root in {"ZN", "ZT"} and day in bls:
        o += [Order("EVCRV-1", "08:37:00", ny_ns(day, time(8, 37))),
              Order("EVCRV-1", "10:01:00", ny_ns(day, time(10, 1)))]  # fmt: skip
    if root in auc.get(day, set()):
        o += [Order("AUC-3R", "13:06:00", ny_ns(day, time(13, 6))),
              Order("AUC-3R", "14:56:00", ny_ns(day, time(14, 56)))]  # fmt: skip
    if root == "ZF":
        s = stress_clock(q, day)
        if s is not None:
            o += [
                Order("OFI-1b", "stress+1m", s + NS_MIN),
                Order("OFI-1b", "stress+11m", s + 11 * NS_MIN),
            ]
    return o


def order_rows(root: str, day: date, od: Order, q: Quotes, tr: Trades) -> list[dict[str, object]]:
    """Buy and sell orders under every policy at one decision clock (empty if no fresh quote)."""
    i0 = q.at(od.t0)
    if i0 < 0:
        return []
    mid0 = q.mid(i0)
    n = contracts(mid0, root)
    touch = min(int(q.bq[i0]), int(q.aq[i0]))
    half_spread_bp = to_bp(0.5 * (float(q.ask[i0]) - float(q.bid[i0])), mid0, root)
    marks = {}
    for h in MARKOUT_S:
        j = q.at(od.t0 + h * NS)
        marks[h] = q.mid(j) - mid0 if j >= 0 else math.nan
    rows: list[dict[str, object]] = []
    for side in (1, -1):
        for pol in POLICIES:
            res = simulate(pol, side, n, t0=od.t0, q=q, tr=tr, tick=TICK[root])
            if res is None:
                continue
            row: dict[str, object] = {
                "root": root, "day": day, "set": od.set, "clock": od.clock,
                "side": side, "policy": pol, "qty": n,
                "cost_bp": to_bp(res.cost_points, mid0, root),
                "passive_share": res.passive_qty / n,
                "half_spread_bp": half_spread_bp,
                "over_touch": n > touch,
            }  # fmt: skip
            for h in MARKOUT_S:
                row[f"mk{h}_bp"] = to_bp(side * marks[h], mid0, root)
            rows.append(row)
    return rows


def run() -> pd.DataFrame:
    """Replay every eligible session of every root (README "Data and exposure")."""
    excl, bls, auc = calendars()
    rows: list[dict[str, object]] = []
    for root in ROOTS:
        fronts = load_fronts(root)
        d = START
        while d <= END:
            day, d = d, d + timedelta(days=1)
            front = fronts.get(day)
            if day.weekday() >= 5 or day in CLOSED or front is None or front[2]:
                continue
            sess = load_session(root, day, front[0])
            if sess is None:
                continue
            q, tr = sess
            if not ((tr.t >= ny_ns(day, time(14, 55))) & (tr.t < ny_ns(day, time(15)))).any():
                continue  # half day: no front trade 14:55-15:00
            for od in day_orders(root, day, q, excl=excl.get(day, []), bls=bls, auc=auc):
                rows += order_rows(root, day, od, q, tr)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- aggregates


def clustered(values: pd.Series, days: pd.Series) -> tuple[float, float]:
    """Mean and day-clustered standard error."""
    v = values.to_numpy(np.float64)
    n = len(v)
    mean = float(v.mean())
    sums = pd.Series(v - mean).groupby(days.to_numpy()).sum().to_numpy()
    se = float(math.sqrt((sums**2).sum()) / n) if n > 1 else math.nan
    return mean, se


def summarise(df: pd.DataFrame) -> dict[str, object]:
    """Per set, root, clock and policy: cost, spread, fills, markouts; clock ratios to the grid."""
    cells = []
    for (s, root, clock, pol), g in df.groupby(["set", "root", "clock", "policy"], sort=True):
        mean, se = clustered(g["cost_bp"], g["day"])
        cell: dict[str, object] = {
            "set": s, "root": root, "clock": clock, "policy": pol,
            "orders": len(g), "days": int(g["day"].nunique()),
            "mean_bp": round(mean, 4), "se_bp": round(se, 4),
            "median_bp": round(float(g["cost_bp"].median()), 4),
            "half_spread_bp": round(float(g["half_spread_bp"].mean()), 4),
            "over_touch_share": round(float(g["over_touch"].mean()), 4),
            "passive_share": round(float(g["passive_share"].mean()), 4),
        }  # fmt: skip
        if pol == "P1":
            filled = g[g["passive_share"] > 0]
            unfilled = g[g["passive_share"] == 0]
            for h in MARKOUT_S:
                cell[f"mk{h}_filled_bp"] = round(float(filled[f"mk{h}_bp"].mean()), 4)
                cell[f"mk{h}_unfilled_bp"] = round(float(unfilled[f"mk{h}_bp"].mean()), 4)
        cells.append(cell)
    table = pd.DataFrame(cells)
    grid = table[table["set"] == "grid"].set_index(["root", "policy"])["mean_bp"]
    ratios = []
    for c in cells:
        if c["set"] == "grid":
            continue
        base = float(grid[(c["root"], c["policy"])])
        c["ratio_vs_grid"] = round(float(c["mean_bp"]) / base, 3)
        if c["policy"] in {"P0", "P2"}:
            ratios.append({k: c[k] for k in ("set", "root", "clock", "policy", "ratio_vs_grid")})
    return {"window": [str(START), str(END)], "cells": cells, "ratios": ratios}


def _cost(p: pd.DataFrame, pol: str) -> str:
    return f"{p.loc[pol, 'mean_bp']:.4f} ({p.loc[pol, 'se_bp']:.4f})"


def report(res: dict[str, object]) -> str:
    """Markdown report of the aggregates."""
    cells = pd.DataFrame(res["cells"])  # type: ignore[arg-type]
    window = res["window"]
    assert isinstance(window, list)
    lines = [
        "# EXEC-2 · Execution cost at the near misses' clocks (Claude, public tape)",
        "",
        f"Plan: `../README.md`. Window {window[0]}..{window[1]}; buy and sell "
        "orders of USD 3k DV01; cost = side x (average fill - decision mid), yield bp per order, "
        "positive = paid; standard errors clustered by day. Aggregates only.",
        "",
        "## Cost per order by clock and policy",
        "",
        "| Set | Root | Clock | Orders | P0 | P1 (rest 30 s) | P2 | Half-spread | Over touch "
        "| P1 passive share | P0 ratio to grid | P2 ratio to grid |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    order = ["grid", "SEAS-1", "SEAS-2", "EVCRV-1", "AUC-3R", "OFI-1b"]
    for s in order:
        sub = cells[cells["set"] == s]
        for (root, clock), g in sub.groupby(["root", "clock"], sort=True):
            p = g.set_index("policy")
            r0 = "" if s == "grid" else f"{p.loc['P0', 'ratio_vs_grid']:.2f}"
            r2 = "" if s == "grid" else f"{p.loc['P2', 'ratio_vs_grid']:.2f}"
            lines.append(
                f"| {s} | {root} | {clock} | {int(p.loc['P0', 'orders'])} | {_cost(p, 'P0')} | "
                f"{_cost(p, 'P1')} | {_cost(p, 'P2')} | {p.loc['P0', 'half_spread_bp']:.4f} | "
                f"{p.loc['P0', 'over_touch_share']:.2f} | {p.loc['P1', 'passive_share']:.2f} | "
                f"{r0} | {r2} |"
            )
    lines += [
        "",
        "## Adverse selection of resting orders (P1): mid move from the decision, signed to "
        "the order",
        "",
        "Negative = the mid moved against the order's side (the buyer's price fell). Orders",
        "with any passive fill against orders with none.",
        "",
        "| Set | Root | Clock | +10 s filled | +10 s unfilled | +60 s filled | +60 s unfilled "
        "| +300 s filled | +300 s unfilled |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    p1 = cells[cells["policy"] == "P1"]
    for s in order:
        for _, c in p1[p1["set"] == s].sort_values(["root", "clock"]).iterrows():
            marks = " | ".join(
                f"{c[f'mk{h}_{kind}_bp']:.4f}" for h in MARKOUT_S for kind in ("filled", "unfilled")
            )
            lines.append(f"| {s} | {c['root']} | {c['clock']} | {marks} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    """Replay, aggregate, write results.json and REPORT.md."""
    df = run()
    res = summarise(df)
    (OUT / "results.json").write_text(
        json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8"
    )
    (OUT / "REPORT.md").write_text(report(res), encoding="utf-8")
    print(report(res))


if __name__ == "__main__":
    main()
