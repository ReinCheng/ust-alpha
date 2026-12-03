#!/usr/bin/env python3
"""FOMC-1 holdout run (Claude), exactly as fixed in ``HOLDOUT.md`` and ``README.md``; run once.

Usage:
    uv run --locked python research/signals/FOMC-1/holdout_fomc1.py --check-development
    uv run --locked python research/signals/FOMC-1/holdout_fomc1.py            # the one run

Reads the main data store (not a study extract). ``--check-development`` reads only sessions up to
2018-12-31 and must reproduce the round-1/2 development numbers (69 meetings, +9.89 price bps,
NW t 1.031) before the holdout is run; the holdout run reads 2022-11-01..2026-11-30 (the 20-day
trend before the first 2023 meeting needs late-2022 sessions; no 2022 meeting is scored).
- trading days: ZN 1-minute panel sessions with more than 300 bars that trade to at least 13:00
  New York on their own date;
- T: statement day of each scheduled meeting (``configs/calendars/fomc_events.csv``);
- contract: the entry session's front (``rolls_volume``) unless its first notice day (last trading
  day of the month before its expiry month) is on or before the exit day, then the entry
  session's second; never spliced; an event without an entry or exit price is excluded;
- price at 15:00 = close of the last 1-minute bar starting before 15:00 New York (``ohlcv-1m``);
- decision: ZN long from 15:00 on T-2 to 15:00 on T+1 (H1 primary); reported beside it, never
  deciding: the merged round-2 refinement, the non-overlapping meetings, concentration lines,
  1.5-tick costs, the other-days placebo, by year, and a quote replay (bbo-1s, 2025-11-30 on).
Writes ``holdout_fomc1.json`` (aggregates) and ``holdout_fomc1_events.csv`` (no prices).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT

HERE = Path(__file__).resolve().parent
DATA = REPO_ROOT / "data"
NY = ZoneInfo("America/New_York")
DEV = (dt.date(2010, 6, 7), dt.date(2018, 12, 31))
HOLD = (dt.date(2023, 1, 1), dt.date(2026, 10, 31))
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "ZB": 100_000, "UB": 100_000}
TICK_FALLBACK = {"ZT": 1 / 128, "ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
FEES_USD = 2.50
MONTH_CODE = {"F": 1, "G": 2, "H": 3, "J": 4, "K": 5, "M": 6, "N": 7, "Q": 8, "U": 9, "V": 10,
              "X": 11, "Z": 12}  # fmt: skip
# The merged round-2 refinement (HOLDOUT.md); reported, never deciding.
REFINEMENT = {"contract": "ZN", "entry": "15:00 T-2", "exit": "15:00 T+1",
              "filter": "sum of the 20 one-day ZT returns ending at entry > 0"}  # fmt: skip


def lit(p: object) -> str:
    """Quote a path or value as a SQL string literal."""
    return "'" + str(p).replace("'", "''") + "'"


def nw_t(x: np.ndarray | pd.Series | list[float]) -> float:
    """Newey-West t of the mean, Bartlett weights, lag floor(4 (T/100)^(2/9)); NaN under 10."""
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


def trading_days(con: duckdb.DuckDBPyConnection, lo: dt.date, hi: dt.date) -> list[dt.date]:
    """Regular ZN sessions trading to at least 13:00 New York on their own date."""
    g = DATA / "panels" / "rates_1m" / "v1" / "root=ZN" / "**" / "*.parquet"
    s = con.execute(
        f"""SELECT session_date, count(*) AS n,
                   max(strftime(timezone('America/New_York', ts), '%H:%M')) AS last_hm
            FROM read_parquet({lit(g)}, hive_partitioning = true)
            WHERE session_date BETWEEN DATE '{lo}' AND DATE '{hi}'
              AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
            GROUP BY 1"""
    ).df()
    ok = (s["n"] > 300) & (s["last_hm"] >= "13:00")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


class Book:
    """1-minute bars (all outright contracts) and the roll table of one root."""

    def __init__(self, con: duckdb.DuckDBPyConnection, root: str, lo: dt.date, hi: dt.date) -> None:
        src = DATA / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
        b = con.execute(
            f"""SELECT ts_event AS ts, session_date, instrument_id, symbol, close
                FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true)
                WHERE session_date BETWEEN DATE '{lo}' AND DATE '{hi}'
                  AND strftime(timezone('America/New_York', ts_event), '%H:%M') BETWEEN '11:00'
                      AND '16:59'
                  AND symbol NOT LIKE '%-%'
                ORDER BY ts_event"""
        ).df()
        b["ts"] = pd.to_datetime(b["ts"], utc=True)
        b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
        self.root = root
        self.groups = {
            (k[0], int(k[1])): g
            for k, g in b.groupby(["session_date", "instrument_id"], sort=False)
        }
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
        h, m = (int(x) for x in hm.split(":"))
        c = pd.Timestamp(dt.datetime(d.year, d.month, d.day, h, m, tzinfo=NY)).tz_convert("UTC")
        w = g[g["ts"] < c]
        if w.empty:
            return math.nan, None
        return float(w["close"].iloc[-1]), str(w["symbol"].iloc[-1])

    def first_notice(self, sym: str, ref: dt.date, days: list[dt.date]) -> dt.date | None:
        """Last trading day of the month before the contract's expiry month."""
        code, digit = sym[len(self.root) : len(self.root) + 1], sym[len(self.root) + 1 :]
        if code not in MONTH_CODE or not digit.isdigit():
            return None
        year = ref.year + ((int(digit[-1]) - ref.year % 10) % 10)
        month = MONTH_CODE[code] - 1
        if month == 0:
            year, month = year - 1, 12
        in_month = [d for d in days if d.year == year and d.month == month]
        if in_month:
            return in_month[-1]
        return (pd.Timestamp(year, month, 1) + pd.offsets.BMonthEnd(0)).date()

    def contract(self, d_in: dt.date, d_out: dt.date, days: list[dt.date]) -> int | None:
        """The entry session's front, or its second if the front's first notice day <= exit."""
        iid = self.front.get(d_in)
        if iid is None or (isinstance(iid, float) and math.isnan(iid)):
            return None
        fnd = self.first_notice(str(self.front_sym.get(d_in) or ""), d_in, days)
        if fnd is not None and fnd <= d_out:
            nxt = self.second.get(d_in)
            return None if nxt is None or (isinstance(nxt, float) and math.isnan(nxt)) else int(nxt)
        return int(iid)

    def hold(
        self, days: list[dt.date], d_in: dt.date, d_out: dt.date, n_ticks: float = 1.0
    ) -> dict[str, object] | None:
        """Long from 15:00 on d_in to 15:00 on d_out; gross, cost and net in price bps."""
        iid = self.contract(d_in, d_out, days)
        if iid is None:
            return None
        p0, sym = self.price(d_in, iid)
        p1, _ = self.price(d_out, iid)
        if not (p0 > 0 and p1 > 0) or sym is None:
            return None
        k = self.ticks
        t = k[(k["instrument_id"] == iid) & (k["raw_symbol"] == sym)
              & (k["first_seen"] <= d_in) & (k["last_seen"] >= d_in)]  # fmt: skip
        tick = float(t["min_price_increment"].iloc[0]) if len(t) else TICK_FALLBACK[self.root]
        cost = 1e4 * n_ticks * tick / p0 + 1e4 * FEES_USD / (p0 / 100 * FACE[self.root])
        r = 1e4 * (p1 - p0) / p0
        return {"gross_pbps": r, "cost_pbps": cost, "net_pbps": r - cost, "contract": sym,
                "iid": iid}  # fmt: skip


def summary(x: pd.DataFrame, duration: float, col: str = "net_pbps") -> dict[str, float]:
    """Per-event statistics in price bps and yield-equivalent bp."""
    x = x.dropna(subset=[col])
    if x.empty:
        return {"n_events": 0}
    return {
        "n_events": len(x),
        "mean_net_pbps": float(x[col].mean()),
        "mean_net_bp": float(x[col].mean() / duration),
        "median_net_pbps": float(x[col].median()),
        "nw_t": nw_t(x[col]),
        "hit_rate": float((x[col] > 0).mean()),
        "mean_gross_pbps": float(x["gross_pbps"].mean()),
        "gross_nw_t": nw_t(x["gross_pbps"]),
        "mean_cost_pbps": float(x["cost_pbps"].mean()),
    }


def concentration(v: pd.Series) -> dict[str, object]:
    """Median, 5% winsorised mean, the largest event and the mean without it (C5)."""
    v = v.dropna()
    if len(v) < 3:
        return {}
    w = v.clip(v.quantile(0.05), v.quantile(0.95))
    top = v.idxmax()
    loo = [t for t in (nw_t(v.drop(k)) for k in v.index) if math.isfinite(t)] or [math.nan]
    return {"median_net_pbps": float(v.median()),
            "winsorised_5pct_mean_net_pbps": float(w.mean()), "winsorised_5pct_nw_t": nw_t(w),
            "largest_event_net_pbps": float(v.max()), "largest_event_key": str(top),
            "mean_without_largest_net_pbps": float(v.drop(top).mean()),
            "nw_t_without_largest": nw_t(v.drop(top)),
            "leave_one_out_nw_t_min": min(loo), "leave_one_out_nw_t_max": max(loo)}  # fmt: skip


def zt_trend(zt: Book, days: list[dt.date], i_entry: int) -> float:
    """Sum of the 20 one-day ZT returns ending at the entry clock (C2); NaN if a link is missing."""
    if i_entry < 20:
        return math.nan
    total = 0.0
    for k in range(i_entry - 20, i_entry):
        h = zt.hold(days, days[k], days[k + 1])
        if h is None:
            return math.nan
        total += float(h["gross_pbps"])  # type: ignore[arg-type]
    return total


def month_end_days(days: list[dt.date]) -> set[int]:
    """Indices of E-2, E-1 and E of every month (EOM-1 earned days)."""
    per = pd.Series([pd.Period(d, "M") for d in days])
    last = per.groupby(per).apply(lambda s: int(s.index.max()))
    return {int(i) - k for i in last.to_numpy() for k in range(3) if int(i) - k >= 0}


def quote_replay(
    con: duckdb.DuckDBPyConnection, rows: pd.DataFrame, root: str, days: list[dt.date]
) -> dict[str, float]:
    """Buy at the displayed offer at entry, sell at the bid at exit (bbo-1s, from 2025-11-30)."""
    src = DATA / "norm" / "v1" / "bbo-1s" / f"root={root}" / "**" / "*.parquet"
    out = []
    per_tick = 1 / TICK_FALLBACK[root]
    for _, m in rows[rows["entry_day"] >= dt.date(2025, 11, 30)].iterrows():
        vals = []
        for d in (m["entry_day"], m["exit_day"]):
            c = pd.Timestamp(dt.datetime(d.year, d.month, d.day, 15, 0, tzinfo=NY))
            q = con.execute(
                f"""SELECT bid_px_00, ask_px_00 FROM read_parquet({lit(src)},
                        hive_partitioning = true, union_by_name = true)
                    WHERE session_date = ? AND instrument_id = ? AND ts_recv <= ?
                      AND ts_recv > ? AND ask_px_00 > bid_px_00 AND bid_px_00 > 0
                    ORDER BY ts_recv DESC LIMIT 1""",
                [
                    d,
                    int(m["iid"]),
                    c.tz_convert("UTC"),
                    c.tz_convert("UTC") - pd.Timedelta(minutes=5),
                ],
            ).fetchone()
            vals.append(q)
        if all(v is not None for v in vals):
            (_, ask0), (bid1, _) = vals[0], vals[1]  # type: ignore[misc]
            fee = 1e4 * FEES_USD / (ask0 / 100 * FACE[root])
            spread = float(np.mean([(v[1] - v[0]) * per_tick for v in vals]))  # type: ignore[index]
            out.append({"net_pbps": 1e4 * (bid1 - ask0) / ask0 - fee, "spread_ticks": spread})
    del days
    r = pd.DataFrame(out)
    if r.empty:
        return {"n_events": 0}
    return {"n_events": len(r), "mean_replay_net_pbps": float(r["net_pbps"].mean()),
            "mean_quoted_spread_ticks": float(r["spread_ticks"].mean())}  # fmt: skip


def scheduled(lo: dt.date, hi: dt.date) -> list[dt.date]:
    """Statement days of scheduled meetings in [lo, hi]."""
    e = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv", dtype=str)
    e["date"] = pd.to_datetime(e["date"]).dt.date
    e = e[(e["scheduled"] == "1") & (e["date"] >= lo) & (e["date"] <= hi)]
    return sorted(e["date"])


def all_statements() -> list[dt.date]:
    """Every statement day (scheduled or not), for the placebo blackout."""
    e = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv", dtype=str)
    return sorted(pd.to_datetime(e["date"]).dt.date)


def run(window: tuple[dt.date, dt.date], *, full: bool) -> dict[str, object]:  # noqa: PLR0915
    """Score every scheduled meeting in ``window``; ``full`` adds the reported extras."""
    lo, hi = window
    read_lo = lo - dt.timedelta(days=60)
    read_hi = min(hi + dt.timedelta(days=30), dt.date(2026, 11, 30))
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    days = trading_days(con, read_lo, read_hi)
    idx = {d: i for i, d in enumerate(days)}
    roots = ("ZN",) if not full else ("ZT", "ZN")
    books = {r: Book(con, r, read_lo, read_hi) for r in roots}
    me = month_end_days(days)
    rows, excl = [], []
    for t in scheduled(lo, hi):
        if t not in idx:
            excl.append({"date": str(t), "reason": "T is not a trading day"})
            continue
        i = idx[t]
        d_in, d_out = days[i - 2], days[i + 1]
        h = books["ZN"].hold(days, d_in, d_out)
        if h is None:
            excl.append({"date": str(t), "reason": "no entry or exit price in the contract"})
            continue
        row: dict[str, object] = {"date": t, "entry_day": d_in, "exit_day": d_out, **h,
                                  "month_end_overlap": bool({i - 1, i, i + 1} & me)}  # fmt: skip
        if full:
            h15 = books["ZN"].hold(days, d_in, d_out, n_ticks=1.5)
            row["net_pbps_1_5_ticks"] = h15["net_pbps"] if h15 else math.nan
            trend = zt_trend(books["ZT"], days, i - 2)
            row["zt_trend_up"] = (trend > 0) if math.isfinite(trend) else None
        rows.append(row)
    x = pd.DataFrame(rows)
    out: dict[str, object] = {"window": [str(lo), str(hi)], "primary_ZN": summary(x, 6.3),
                              "excluded": excl}  # fmt: skip
    if not full:
        return out
    out["concentration"] = concentration(x.set_index(x["date"].astype(str))["net_pbps"])
    out["non_overlapping"] = summary(x[~x["month_end_overlap"]], 6.3)
    out["overlapping"] = summary(x[x["month_end_overlap"]], 6.3)
    stressed = x.assign(net_pbps=x["net_pbps_1_5_ticks"],
                        cost_pbps=x["gross_pbps"] - x["net_pbps_1_5_ticks"])  # fmt: skip
    out["cost_1_5_ticks"] = summary(stressed, 6.3)
    out["by_year"] = {
        str(y): summary(g, 6.3) for y, g in x.groupby(pd.to_datetime(x["date"]).dt.year)
    }
    sel = x[x["zt_trend_up"] == True]  # noqa: E712
    per_meeting = x["net_pbps"].where(x["zt_trend_up"] == True, 0.0)  # noqa: E712
    out["refinement_zn_trend"] = {
        "spec": REFINEMENT,
        "per_trade": summary(sel, 6.3),
        "per_eligible_meeting_mean_net_pbps": float(per_meeting.mean()),
        "per_eligible_meeting_nw_t": nw_t(per_meeting),
        "n_trend_unknown": int(x["zt_trend_up"].isna().sum()),
        "concentration": concentration(sel.set_index(sel["date"].astype(str))["net_pbps"]),
    }
    out["zn_when_trend_not_up"] = summary(x[x["zt_trend_up"] == False], 6.3)  # noqa: E712
    stmts = [next((i for i, d in enumerate(days) if d >= s), None) for s in all_statements()]
    anchors = {i for i in stmts if i is not None}
    plc = []
    for j in range(len(days) - 3):
        if not (lo <= days[j] and days[j + 3] <= hi):
            continue
        if any(abs(k - a) <= 2 for k in range(j, j + 4) for a in anchors if abs(k - a) <= 2):
            continue
        h = books["ZN"].hold(days, days[j], days[j + 3])
        if h is not None:
            plc.append(float(h["gross_pbps"]))  # type: ignore[arg-type]
    out["placebo_other_days_gross"] = {"n": len(plc), "mean_gross_pbps": float(np.mean(plc)),
                                       "nw_t": nw_t(plc)}  # fmt: skip
    out["quote_replay_from_2025_11_30"] = quote_replay(con, x, "ZN", days)
    x.drop(columns=["iid"]).to_csv(HERE / "holdout_fomc1_events.csv", index=False,
                                   float_format="%.4f")  # fmt: skip
    return out


def main() -> int:
    """``--check-development`` reproduces development; otherwise the single holdout run."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-development", action="store_true")
    a = ap.parse_args()
    if a.check_development:
        r = run(DEV, full=False)
        print(json.dumps(r, indent=1, default=str))
        return 0
    res = run(HOLD, full=True)
    h = res["primary_ZN"]  # type: ignore[assignment]
    if h["mean_net_pbps"] <= 0:  # type: ignore[index]
        status = "rejected"
    elif h["nw_t"] >= 1.0:  # type: ignore[index]
        status = "validated"
    else:
        status = "watch"
    res["status"] = status
    (HERE / "holdout_fomc1.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
