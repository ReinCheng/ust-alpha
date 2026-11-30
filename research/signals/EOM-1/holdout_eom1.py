#!/usr/bin/env python3
"""EOM-1 holdout run (Claude), exactly as fixed in ``HOLDOUT.md`` and ``README.md``; run once.

Usage: uv run --locked python research/signals/EOM-1/holdout_eom1.py

Reads the main data store (not a study extract) for 2022-07-01..2026-10-31 only:
- trading days: ZN 1-minute panel sessions with more than 300 bars that trade to at least 13:00
  New York on their own date (amendment 1); E = the last trading day of each month;
- contract: the entry session's front (``rolls_volume``) unless its first notice day (last business
  day of the month before its expiry month) is on or before E, then the entry session's second
  (amendment 2); never spliced; a month without an entry or exit price is excluded (amendment 3);
- price at 15:00 = close of the last 1-minute bar starting before 15:00 New York (``ohlcv-1m``);
- decision: ZN, last 3 trading days; reported beside it: ZF, last 3 trading days (merged
  refinement); placebo: 3-day holds ending on the 6th trading day .. E-6; 1.5-tick costs;
- quote replay from bbo-1s (2025-11-30 on): buy at the offer, sell at the bid at the clocks.
Writes ``holdout_eom1.json`` (aggregates) and ``holdout_eom1_months.csv`` (no prices).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import pandas as pd

from ustalpha.config import REPO_ROOT

HERE = Path(__file__).resolve().parent
DATA = REPO_ROOT / "data"
NY = ZoneInfo("America/New_York")
START, END = dt.date(2022, 7, 1), dt.date(2026, 10, 31)
FACE = 100_000
FEES_USD = 2.50
DURATION = {"ZN": 6.3, "ZF": 4.1}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}


def lit(p: object) -> str:
    """Quote a path or value as a SQL string literal."""
    return "'" + str(p).replace("'", "''") + "'"


def nw_t(x: np.ndarray | pd.Series) -> float:
    """Newey-West t of the mean, Bartlett weights, lag floor(4 (T/100)^(2/9))."""
    v = np.asarray(x, float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = math.floor(4 * (n / 100) ** (2 / 9))
    e = v - v.mean()
    s = e @ e / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def trading_days(con: duckdb.DuckDBPyConnection) -> list[dt.date]:
    """Amendment 1: regular ZN sessions trading to at least 13:00 New York on their own date."""
    g = DATA / "panels" / "rates_1m" / "v1" / "root=ZN" / "**" / "*.parquet"
    s = con.execute(
        f"""SELECT session_date, count(*) AS n,
                   max(strftime(timezone('America/New_York', ts), '%H:%M')) AS last_hm
            FROM read_parquet({lit(g)}, hive_partitioning = true)
            WHERE session_date BETWEEN DATE '{START - dt.timedelta(days=10)}' AND DATE '{END}'
              AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
            GROUP BY 1"""
    ).df()
    ok = (s["n"] > 300) & (s["last_hm"] >= "13:00")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


class Book:
    """1-minute bars (all contracts) and the roll table of one root."""

    def __init__(self, con: duckdb.DuckDBPyConnection, root: str) -> None:
        src = DATA / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
        b = con.execute(
            f"""SELECT ts_event AS ts, session_date, instrument_id, symbol, close
                FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true)
                WHERE session_date BETWEEN DATE '{START - dt.timedelta(days=10)}' AND DATE '{END}'
                  AND strftime(timezone('America/New_York', ts_event), '%H:%M') BETWEEN '11:00'
                      AND '16:59'
                  AND symbol NOT LIKE '%-%'
                ORDER BY ts_event"""
        ).df()
        b["ts"] = pd.to_datetime(b["ts"], utc=True)
        b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
        self.root = root
        self.groups = {k: g for k, g in b.groupby(["session_date", "instrument_id"], sort=False)}
        r = pd.read_parquet(DATA / "ref" / "v1" / "rolls_volume.parquet")
        r = r[r["root"] == root].copy()
        r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
        self.front = dict(zip(r["session_date"], r["front_id"], strict=True))
        self.front_sym = dict(zip(r["session_date"], r["front_symbol"], strict=True))
        self.second = dict(zip(r["session_date"], r["second_id"], strict=True))
        i = pd.read_parquet(DATA / "ref" / "v1" / "instruments.parquet")
        i = i[i["root"] == root].copy()
        i["first_seen"] = pd.to_datetime(i["first_seen"]).dt.date
        i["last_seen"] = pd.to_datetime(i["last_seen"]).dt.date
        self.ticks = i[["instrument_id", "raw_symbol", "min_price_increment", "first_seen",
                        "last_seen"]]  # fmt: skip

    def price(self, d: dt.date, iid: int, hm: str = "15:00") -> tuple[float, str | None]:
        """Close of the last bar starting before the clock on ``d`` (the day's last if earlier)."""
        g = self.groups.get((d, iid))
        if g is None:
            return math.nan, None
        c = pd.Timestamp(dt.datetime(d.year, d.month, d.day, *map(int, hm.split(":")), tzinfo=NY))
        w = g[g["ts"] < c.tz_convert("UTC")]
        return (
            (float(w["close"].iloc[-1]), str(w["symbol"].iloc[-1])) if len(w) else (math.nan, None)
        )

    def contract(self, d_in: dt.date, d_out: dt.date) -> int | None:
        """Amendment 2: the front, or the second if the front's first notice day is in the hold."""
        iid, sym = self.front.get(d_in), str(self.front_sym.get(d_in) or "")
        if iid is None or (isinstance(iid, float) and math.isnan(iid)):
            return None
        code = MONTH_CODE.get(sym[len(self.root) : len(self.root) + 1], 0)
        if code and d_out.month == code - 1:
            nxt = self.second.get(d_in)
            return None if nxt is None or (isinstance(nxt, float) and math.isnan(nxt)) else int(nxt)
        return int(iid)

    def hold(self, d_in: dt.date, d_out: dt.date, n_ticks: float = 1.0) -> dict[str, object] | None:
        """Long from 15:00 on d_in to 15:00 on d_out; gross, cost and net in price bps."""
        iid = self.contract(d_in, d_out)
        if iid is None:
            return None
        p0, sym = self.price(d_in, iid)
        p1, _ = self.price(d_out, iid)
        if not (p0 > 0 and p1 > 0) or sym is None:
            return None
        k = self.ticks
        t = k[(k["instrument_id"] == iid) & (k["raw_symbol"] == sym)
              & (k["first_seen"] <= d_in) & (k["last_seen"] >= d_in)]  # fmt: skip
        tick = (
            float(t["min_price_increment"].iloc[0])
            if len(t)
            else (1 / 64 if self.root == "ZN" else 1 / 128)
        )
        cost = 1e4 * n_ticks * tick / p0 + 1e4 * FEES_USD / (p0 / 100 * FACE)
        r = 1e4 * (p1 - p0) / p0
        return {"gross_pbps": r, "cost_pbps": cost, "net_pbps": r - cost, "contract": sym,
                "iid": iid}  # fmt: skip


def summary(x: pd.DataFrame, root: str, col: str = "net_pbps") -> dict[str, float]:
    """Per-month statistics in price bps and yield-equivalent bp."""
    x = x.dropna(subset=[col])
    if x.empty:
        return {"n_months": 0}
    sd = x[col].std(ddof=1)
    return {
        "n_months": len(x),
        "mean_net_pbps": float(x[col].mean()),
        "mean_net_bp": float(x[col].mean() / DURATION[root]),
        "median_net_pbps": float(x[col].median()),
        "nw_t": nw_t(x[col]),
        "hit_rate": float((x[col] > 0).mean()),
        "sharpe_ann": float(x[col].mean() / sd * math.sqrt(12)) if sd > 0 else math.nan,
        "mean_gross_pbps": float(x["gross_pbps"].mean()),
        "gross_nw_t": nw_t(x["gross_pbps"]),
        "mean_cost_pbps": float(x["cost_pbps"].mean()),
    }


def quote_replay(con: duckdb.DuckDBPyConnection, rows: pd.DataFrame, root: str) -> dict[str, float]:
    """Buy at the displayed offer at entry, sell at the bid at exit (bbo-1s, from 2025-11-30)."""
    src = DATA / "norm" / "v1" / "bbo-1s" / f"root={root}" / "**" / "*.parquet"
    out = []
    for _, m in rows[rows["entry_day"] >= dt.date(2025, 11, 30)].iterrows():
        vals = []
        for d in (m["entry_day"], m["month_end"]):
            c = pd.Timestamp(dt.datetime(d.year, d.month, d.day, 15, 0, tzinfo=NY)).tz_convert(
                "UTC"
            )
            q = con.execute(
                f"""SELECT bid_px_00, ask_px_00 FROM read_parquet({lit(src)},
                        hive_partitioning = true, union_by_name = true)
                    WHERE session_date = ? AND instrument_id = ? AND ts_recv <= ?
                      AND ts_recv > ? AND ask_px_00 > bid_px_00 AND bid_px_00 > 0
                    ORDER BY ts_recv DESC LIMIT 1""",
                [d, int(m["iid"]), c, c - pd.Timedelta(minutes=5)],
            ).fetchone()
            vals.append(q)
        if all(v is not None for v in vals):
            (_, ask0), (bid1, _) = vals[0], vals[1]  # type: ignore[misc]
            fee = 1e4 * FEES_USD / (ask0 / 100 * FACE)
            spread_ticks = np.mean([(v[1] - v[0]) * (64 if root == "ZN" else 128) for v in vals])  # type: ignore[index]
            out.append({"net_pbps": 1e4 * (bid1 - ask0) / ask0 - fee, "spread_ticks": spread_ticks})
    r = pd.DataFrame(out)
    if r.empty:
        return {"n_months": 0}
    return {"n_months": len(r), "mean_replay_net_pbps": float(r["net_pbps"].mean()),
            "mean_quoted_spread_ticks": float(r["spread_ticks"].mean())}  # fmt: skip


def main() -> int:
    """Run the holdout once and write the results."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    days = trading_days(con)
    per = pd.Series([pd.Period(d, "M") for d in days])
    idx = pd.Series(range(len(days)))
    ends = idx.groupby(per.to_numpy()).max()
    firsts = idx.groupby(per.to_numpy()).min()
    books = {r: Book(con, r) for r in ("ZN", "ZF")}
    res: dict[str, object] = {"window": [str(START), str(END)]}
    for root in ("ZN", "ZF"):
        rows, rows15, plc, excl = [], [], [], []
        for p, i_e in ends.items():
            e = days[i_e]
            if not (START <= e <= END) or i_e - 3 < 0:
                continue
            h = books[root].hold(days[i_e - 3], e)
            h15 = books[root].hold(days[i_e - 3], e, n_ticks=1.5)
            if h is None:
                excl.append({"month": str(p), "reason": "no entry or exit price in the contract"})
                continue
            rows.append({"month": str(p), "month_end": e, "entry_day": days[i_e - 3], **h})
            if h15 is not None:
                rows15.append(h15)
            other = [books[root].hold(days[k - 3], days[k]) for k in range(firsts[p] + 5, i_e - 5)]
            other = [o["gross_pbps"] for o in other if o is not None]
            if other:
                plc.append(float(np.mean(other)))
        x = pd.DataFrame(rows)
        x15 = pd.DataFrame(rows15)
        years = pd.to_datetime(x["month_end"]).dt.year
        res[root] = {
            "role": "decision" if root == "ZN" else "merged refinement (reported, never decides)",
            "holdout": summary(x, root),
            "cost_1_5_ticks": summary(x15, root),
            "by_year": {str(y): summary(g, root) for y, g in x.groupby(years)},
            "placebo_other_days_gross": {"n_months": len(plc),
                                         "mean_gross_pbps": float(np.mean(plc)),
                                         "nw_t": nw_t(np.array(plc))},
            "excluded_months": excl,
            "quote_replay_from_2025_11_30": quote_replay(con, x, root),
        }  # fmt: skip
        x.drop(columns=["iid"]).to_csv(HERE / f"holdout_eom1_months_{root}.csv", index=False)
    h = res["ZN"]["holdout"]  # type: ignore[index]
    if h["mean_net_pbps"] <= 0:
        status = "rejected"
    elif h["nw_t"] >= 1.0:
        status = "validated"
    else:
        status = "watch"
    res["status"] = status
    (HERE / "holdout_eom1.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    keys = (
        "holdout",
        "cost_1_5_ticks",
        "placebo_other_days_gross",
        "quote_replay_from_2025_11_30",
        "excluded_months",
    )
    show = {r: {k: res[r][k] for k in keys} for r in ("ZN", "ZF")}  # type: ignore[index]
    print(json.dumps(show | {"status": status}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
