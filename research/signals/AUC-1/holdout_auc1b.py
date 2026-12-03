#!/usr/bin/env python3
"""AUC-1b holdout run (Claude), exactly as fixed in ``AUC-1b.md``; run once.

Usage: uv run --locked python research/signals/AUC-1/holdout_auc1b.py

Reads the main data store (not a study extract) for 2024-08-01..2026-11-20 only:
- events from ``configs/calendars`` (nominal, original term 5/10/20/30 years, 13:00 close);
- exclusions: FOMC statement days, early closes (no ZN 1-minute bar from 14:00 New York),
  Databento degraded days, ``configs/data_quality.csv`` exclude rows, offerings below USD 1 bn;
- UB front contract (``rolls_volume``) 1-second trade bars; ticks from ``instruments``;
- control days per the AUC-1 round-2 conventions, same clocks and contract;
- quote replay from bbo-1s (from 2025-11-28): the displayed bid/offer at the four clocks.
Writes ``holdout_auc1b.json`` (aggregates) and ``holdout_auc1b_events.csv`` (derived per-auction
columns only, no prices).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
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
START, END = dt.date(2024, 8, 1), dt.date(2026, 11, 20)
TENORS = (5, 10, 20, 30)
D_UB = 18.5
FACE = 100_000
FEES_USD = 2.50
PRE, POST = (-180, -1), (5, 55)  # minutes from the competitive close


def lit(p: object) -> str:
    """Quote a path or value as a SQL string literal."""
    return "'" + str(p).replace("'", "''") + "'"


def nw_t(x: pd.Series) -> float:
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


def tenor_years(term: str) -> int:
    """'9-Year 10-Month' -> 10: the term rounded to whole years."""
    y = re.search(r"(\d+)-Year", term)
    m = re.search(r"(\d+)-Month", term)
    return round((int(y.group(1)) if y else 0) + (int(m.group(1)) if m else 0) / 12)


def calendar() -> pd.DataFrame:
    """Every note/bond auction (all kinds) with derived fields."""
    a = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    a["auction_date"] = pd.to_datetime(a["auction_date"]).dt.date
    term = a["original_security_term"].where(
        (a["reopening"] == "Yes") & a["original_security_term"].notna(), a["security_term"]
    )
    a["tenor_years"] = term.map(tenor_years)
    a["nominal"] = (a["inflation_index_security"] != "Yes") & (a["floating_rate"] != "Yes")
    a["close_et"] = pd.to_datetime(a["closing_time_comp"], format="%I:%M %p").dt.strftime("%H:%M")
    a["offering_amt"] = pd.to_numeric(a["offering_amt"], errors="coerce")
    a["reopening"] = a["reopening"] == "Yes"
    return a


def session_info(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Per session: last ZN 1-minute bar time in New York (early close if before 14:00)."""
    g = DATA / "panels" / "rates_1m" / "v1" / "root=ZN" / "**" / "*.parquet"
    s = con.execute(
        f"SELECT session_date, max(strftime(timezone('America/New_York', ts), '%H:%M')) AS last_hm "
        f"FROM read_parquet({lit(g)}, hive_partitioning = true) "
        f"WHERE session_date BETWEEN DATE '{START}' AND DATE '{END}' "
        f"AND dayofweek(timezone('America/New_York', ts)) BETWEEN 1 AND 5 GROUP BY 1"
    ).df()
    s["session_date"] = pd.to_datetime(s["session_date"]).dt.date
    s["early_close"] = s["last_hm"] < "14:00"
    return s.set_index("session_date")


def excluded_days() -> tuple[set[dt.date], set[dt.date], set[dt.date], set[dt.date]]:
    """(FOMC statement days, minutes days, degraded days, quality-excluded days)."""
    f = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    f["date"] = pd.to_datetime(f["date"]).dt.date
    stmt = set(f.loc[f["kind"].isin(["statement", "unscheduled_statement"]), "date"])
    mins = set(f.loc[f["kind"] == "minutes", "date"])
    c = pd.read_parquet(DATA / "meta" / "dataset_condition.parquet")
    deg = set(pd.to_datetime(c.loc[c["condition"] != "available", "date"]).dt.date)
    q = pd.read_csv(CONFIG_DIR / "data_quality.csv")
    qual: set[dt.date] = set()
    for _, r in q.iterrows():
        if r["action"] == "exclude" and r["root"] in ("*", "UB"):
            qual |= set(pd.date_range(r["date_from"], r["date_to"]).date)
    return stmt, mins, deg, qual


def close_utc(d: dt.date) -> pd.Timestamp:
    """13:00 New York on ``d`` in UTC."""
    return pd.Timestamp(dt.datetime(d.year, d.month, d.day, 13, 0, tzinfo=NY)).tz_convert("UTC")


def bars(con: duckdb.DuckDBPyConnection, days: list[dt.date]) -> pd.DataFrame:
    """UB front-contract 1-second bars 09:55-14:00 New York on ``days``."""
    rolls = DATA / "ref" / "v1" / "rolls_volume.parquet"
    src = DATA / "norm" / "v1" / "ohlcv-1s" / "root=UB" / "**" / "*.parquet"
    con.register("d", pd.DataFrame({"session_date": days}))
    b = con.execute(
        f"""SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol, b.open, b.close
            FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
            JOIN (SELECT * FROM read_parquet({lit(rolls)}) WHERE root = 'UB') f
              ON f.session_date = b.session_date AND f.front_id = b.instrument_id
            JOIN d ON d.session_date = b.session_date
            WHERE strftime(timezone('America/New_York', b.ts_event), '%H:%M') >= '09:55'
              AND strftime(timezone('America/New_York', b.ts_event), '%H:%M') < '14:00'
            ORDER BY b.ts_event"""
    ).df()
    b["ts"] = pd.to_datetime(b["ts"], utc=True)
    b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
    return b


def ticks() -> pd.DataFrame:
    """UB tick size by (instrument_id, raw_symbol) with validity dates."""
    i = pd.read_parquet(DATA / "ref" / "v1" / "instruments.parquet")
    i = i[i["root"] == "UB"][["instrument_id", "raw_symbol", "min_price_increment",
                              "first_seen", "last_seen"]].copy()  # fmt: skip
    i["first_seen"] = pd.to_datetime(i["first_seen"]).dt.date
    i["last_seen"] = pd.to_datetime(i["last_seen"]).dt.date
    return i


def leg(b: pd.DataFrame, c: pd.Timestamp, span: tuple[int, int]) -> tuple[float, float]:
    """(entry, exit): first trade at or after c+span[0], last trade before c+span[1]."""
    a, z = c + pd.Timedelta(minutes=span[0]), c + pd.Timedelta(minutes=span[1])
    w = b[(b["ts"] >= a) & (b["ts"] < z)]
    if w.empty:
        return math.nan, math.nan
    return float(w["open"].iloc[0]), float(w["close"].iloc[-1])


def day_pnl(b: pd.DataFrame, d: dt.date, tk: pd.DataFrame) -> dict[str, float] | None:
    """AUC-1b P&L on one session (yield-equivalent bp) or None if a leg has no trade."""
    x = b[b["session_date"] == d]
    if x.empty or (x["instrument_id"] != x["instrument_id"].iloc[0]).any():
        return None
    c = close_utc(d)
    a, bb = leg(x, c, PRE)
    cc, dd = leg(x, c, POST)
    if not all(v > 0 for v in (a, bb, cc, dd)):
        return None
    iid, sym = int(x["instrument_id"].iloc[0]), str(x["symbol"].iloc[0])
    m = tk[(tk["instrument_id"] == iid) & (tk["raw_symbol"] == sym)
           & (tk["first_seen"] <= d) & (tk["last_seen"] >= d)]  # fmt: skip
    tick = float(m["min_price_increment"].iloc[0]) if len(m) else 1 / 32

    def cost(p: float, n_ticks: float) -> float:
        return (1e4 * n_ticks * tick / p + 1e4 * FEES_USD / (p / 100 * FACE)) / D_UB

    pre = -1e4 * (bb - a) / a / D_UB
    post = 1e4 * (dd - cc) / cc / D_UB
    return {"pre_leg_bp": pre, "post_leg_bp": post, "gross_bp": pre + post,
            "cost_bp": cost(a, 1) + cost(cc, 1), "cost15_bp": cost(a, 1.5) + cost(cc, 1.5),
            "tick": tick, "instrument_id": iid}  # fmt: skip


def summary(x: pd.DataFrame, net: str = "net_bp") -> dict[str, float]:
    """Headline statistics of per-auction P&L (column ``net`` as the net)."""
    if x.empty:
        return {"n_auctions": 0}
    return {
        "n_auctions": len(x),
        "mean_net_bp": float(x[net].mean()),
        "nw_t": nw_t(x[net]),
        "median_net_bp": float(x[net].median()),
        "hit_rate": float((x[net] > 0).mean()),
        "mean_gross_bp": float(x["gross_bp"].mean()),
        "gross_nw_t": nw_t(x["gross_bp"]),
        "mean_pre_leg_bp": float(x["pre_leg_bp"].mean()),
        "pre_leg_nw_t": nw_t(x["pre_leg_bp"]),
        "mean_post_leg_bp": float(x["post_leg_bp"].mean()),
        "post_leg_nw_t": nw_t(x["post_leg_bp"]),
        "mean_cost_bp": float(x["cost15_bp" if net == "net15_bp" else "cost_bp"].mean()),
    }


def quote_replay(con: duckdb.DuckDBPyConnection, ev: pd.DataFrame) -> dict[str, object]:
    """Replay each leg against the displayed UB bid/offer (bbo-1s) at the four clocks."""
    src = DATA / "norm" / "v1" / "bbo-1s" / "root=UB" / "**" / "*.parquet"
    rolls = DATA / "ref" / "v1" / "rolls_volume.parquet"
    rows = []
    for _, e in ev[ev["auction_date"] >= dt.date(2025, 11, 28)].iterrows():
        c = close_utc(e["auction_date"])
        q = con.execute(
            f"""SELECT q.ts_recv, q.bid_px_00, q.ask_px_00
                FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) q
                JOIN (SELECT * FROM read_parquet({lit(rolls)}) WHERE root = 'UB') f
                  ON f.session_date = q.session_date AND f.front_id = q.instrument_id
                WHERE q.session_date = ? AND q.ts_recv >= ? AND q.ts_recv < ?
                ORDER BY q.ts_recv""",
            [e["auction_date"], c - pd.Timedelta(minutes=181), c + pd.Timedelta(minutes=56)],
        ).df()
        if q.empty:
            continue
        q["ts_recv"] = pd.to_datetime(q["ts_recv"], utc=True)
        q = q[(q["bid_px_00"] > 0) & (q["ask_px_00"] > q["bid_px_00"])]

        def at(t: pd.Timestamp, q: pd.DataFrame = q) -> tuple[float, float]:
            w = q[q["ts_recv"] <= t]
            return (
                (float(w["bid_px_00"].iloc[-1]), float(w["ask_px_00"].iloc[-1]))
                if len(w)
                else (math.nan, math.nan)
            )

        b0, _ = at(c + pd.Timedelta(minutes=PRE[0]))  # sell at the bid
        _, a1 = at(c + pd.Timedelta(minutes=PRE[1]))  # buy back at the offer
        _, a2 = at(c + pd.Timedelta(minutes=POST[0]))  # buy at the offer
        b3, _ = at(c + pd.Timedelta(minutes=POST[1]))  # sell at the bid
        if not all(v > 0 for v in (b0, a1, a2, b3)):
            continue
        fee = 1e4 * FEES_USD / (a2 / 100 * FACE) / D_UB * 2
        net = (-1e4 * (a1 - b0) / b0 + 1e4 * (b3 - a2) / a2) / D_UB - fee
        sp = [at(c + pd.Timedelta(minutes=m)) for m in (PRE[0], PRE[1], POST[0], POST[1])]
        spread_ticks = float(np.mean([(a - b) * 32 for b, a in sp]))
        rows.append(
            {"auction_date": str(e["auction_date"]), "replay_net_bp": net,
             "mean_spread_ticks": spread_ticks}
        )  # fmt: skip
    r = pd.DataFrame(rows)
    if r.empty:
        return {"n_auctions": 0}
    return {"n_auctions": len(r), "mean_replay_net_bp": float(r["replay_net_bp"].mean()),
            "replay_nw_t": nw_t(r["replay_net_bp"]),
            "mean_quoted_spread_ticks": float(r["mean_spread_ticks"].mean()),
            "max_quoted_spread_ticks": float(r["mean_spread_ticks"].max())}  # fmt: skip


def main() -> int:  # noqa: PLR0915  (one-shot script; steps follow the docstring)
    """Run the holdout once and write the results."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    cal = calendar()
    stmt, mins, deg, qual = excluded_days()
    sess = session_info(con)
    ev = cal[cal["nominal"] & cal["tenor_years"].isin(TENORS)
             & (cal["auction_date"] >= START) & (cal["auction_date"] <= END)].copy()  # fmt: skip
    reasons = []
    for _, e in ev.iterrows():
        d = e["auction_date"]
        r = ("close " + e["close_et"] if e["close_et"] != "13:00"
             else "small-value test" if e["offering_amt"] < 1e9
             else "FOMC statement day" if d in stmt
             else "no session" if d not in sess.index
             else "early close" if bool(sess.loc[d, "early_close"])
             else "degraded" if d in deg
             else "quality exclude" if d in qual else "")  # fmt: skip
        reasons.append(r)
    ev["excluded"] = reasons
    ev["minutes_day"] = ev["auction_date"].isin(mins)
    elig = ev[ev["excluded"] == ""].copy()

    all_auction_days = set(cal["auction_date"])
    trading = set(sess.index)
    early = set(sess.index[sess["early_close"]])

    def ok(d: dt.date) -> bool:
        return (d in trading and d not in all_auction_days and d not in stmt and d not in early
                and d not in deg and d not in qual and START <= d <= END)  # fmt: skip

    ctrl_pairs = []
    for _, e in elig.iterrows():
        for step in (-1, 1):
            d = e["auction_date"] + dt.timedelta(days=7 * step)
            while not ok(d) and START <= d <= END:
                d += dt.timedelta(days=step)
            if ok(d):
                ctrl_pairs.append((e["auction_date"], d))
    days = sorted(set(elig["auction_date"]) | {c for _, c in ctrl_pairs})
    b = bars(con, days)
    tk = ticks()
    rows = []
    for _, e in elig.iterrows():
        p = day_pnl(b, e["auction_date"], tk)
        if p is not None:
            meta = {
                "auction_date": e["auction_date"],
                "tenor_years": int(e["tenor_years"]),
                "reopening": bool(e["reopening"]),
                "minutes_day": bool(e["minutes_day"]),
            }
            rows.append({**meta, **p})  # fmt: skip
    x = pd.DataFrame(rows).sort_values("auction_date", ignore_index=True)
    x["net_bp"] = x["gross_bp"] - x["cost_bp"]
    x["net15_bp"] = x["gross_bp"] - x["cost15_bp"]
    cp = {}
    for a, c in ctrl_pairs:
        p = day_pnl(b, c, tk)
        if p is not None:
            cp.setdefault(a, []).append(p["gross_bp"])
    x["control_gross_bp"] = x["auction_date"].map(
        lambda d: float(np.mean(cp[d])) if d in cp else math.nan
    )

    years = pd.to_datetime(x["auction_date"]).dt.year
    res: dict[str, object] = {
        "window": [str(START), str(END)],
        "n_events_calendar": len(ev),
        "excluded": ev.loc[ev["excluded"] != "", ["auction_date", "tenor_years", "excluded"]]
        .astype(str).to_dict("records"),
        "no_trade_or_contract_issue": int(len(elig) - len(x)),
        "holdout": summary(x),
        "ex_minutes": summary(x[~x["minutes_day"]]),
        "cost_1_5_ticks": summary(x, "net15_bp"),
        "by_tenor": {f"{t}y": summary(g) for t, g in x.groupby("tenor_years")},
        "by_year": {str(y): summary(g) for y, g in x.groupby(years)},
        "new_vs_reopening": {
            ("reopening" if k else "new_issue"): summary(g) for k, g in x.groupby("reopening")
        },
    }  # fmt: skip
    cx = x.dropna(subset=["control_gross_bp"])
    res["placebo"] = {"n": len(cx), "control_mean_gross_bp": float(cx["control_gross_bp"].mean()),
                      "control_gross_nw_t": nw_t(cx["control_gross_bp"]),
                      "auction_minus_control_bp": float(
                          (cx["gross_bp"] - cx["control_gross_bp"]).mean()),
                      "diff_nw_t": nw_t(cx["gross_bp"] - cx["control_gross_bp"])}  # fmt: skip
    res["quote_replay_from_2025_11_28"] = quote_replay(con, x)
    h, plc = res["holdout"], res["placebo"]
    kills = {
        "1_mean_net_le_0": h["mean_net_bp"] <= 0,
        "2_pre_leg_le_0": h["mean_pre_leg_bp"] <= 0,
        "3_ex_minutes_net_le_0": res["ex_minutes"]["mean_net_bp"] <= 0,  # type: ignore[index]
        "4_placebo": (plc["control_mean_gross_bp"] >= 0.5 * h["mean_gross_bp"]
                      and plc["control_gross_nw_t"] >= 2)
        or plc["auction_minus_control_bp"] <= 0,
        "5_cost_1_5_ticks_le_0": res["cost_1_5_ticks"]["mean_net_bp"] <= 0,  # type: ignore[index]
    }  # fmt: skip
    res["kill_criteria"] = {k: bool(v) for k, v in kills.items()}
    if any(kills.values()):
        status = "rejected"
    elif h["mean_net_bp"] >= 0.15 and h["nw_t"] >= 1.0:
        status = "validated"
    else:
        status = "watch"
    res["status"] = status
    x.drop(columns=["instrument_id", "tick"]).to_csv(HERE / "holdout_auc1b_events.csv", index=False)
    (HERE / "holdout_auc1b.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    show = (
        "holdout",
        "ex_minutes",
        "cost_1_5_ticks",
        "placebo",
        "quote_replay_from_2025_11_28",
        "kill_criteria",
        "status",
    )
    print(json.dumps({k: res[k] for k in show}, indent=1, default=str))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
