#!/usr/bin/env python3
"""STIR-1 round 1 (Claude): the SOFR-EFFR funding basis in SR1-ZQ futures.

Usage: uv run --locked python research/signals/STIR-1/claude/study.py

Implements ``research/signals/STIR-1/README.md`` (with Amendments 1 and 2) on the study extract
(``ustalpha.studies.stir1``; nothing after 2024-11-29). The spread S(m) = 100 x (SR1 - ZQ
settlement) of contract month m, in bp, prices the month's average EFFR minus average SOFR.
H1 holds a long spread to its final value; H2 and H3 are short-spread calendar trades. Final
values are rebuilt from FRED fixings (calendar-day averages, non-business days take the previous
business day's rate) and checked against exchange finals where present. Writes ``results.json``
and ``trades.csv`` (derived spreads and returns only, never settlement prices) next to this file.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ustalpha.studies import stir1

HERE = Path(__file__).resolve().parent
USD_PER_BP = 41.67  # per contract, SR1 and ZQ
FEE_USD = 2.50  # per contract per trade
DV01_USD = 3000.0  # per leg (decision size)
RRP_GATE_BN = 100.0
WINDOWS = {
    "development": (pd.Period("2018-05", "M"), pd.Period("2022-11", "M")),
    "validation": (pd.Period("2022-12", "M"), pd.Period("2024-11", "M")),
}
LAST_DAY = dt.date(2024, 11, 29)
SR1_LAUNCH = dt.date(2018, 5, 7)  # first trading day; earlier rows are placeholders (Amendment 2)
TAX_MONTHS = (3, 4, 6, 9, 12)


# ---------------------------------------------------------------- data


@dataclass(frozen=True)
class Market:
    """Settlement spreads, ticks, fixings and the business-day calendar."""

    px: pd.DataFrame  # index trade_date, columns (root, month) -> settlement price
    tick: dict[tuple[str, pd.Period], float]
    final_px: dict[tuple[str, pd.Period], float]
    sofr: pd.Series  # business date -> percent
    effr: pd.Series
    rrp: pd.Series  # USD billion
    bdays: list[dt.date]  # SOFR publication dates

    def spread(self, month: pd.Period, d: dt.date) -> float:
        """S(month) on settlement date d in bp (NaN if a leg did not settle)."""
        try:
            a = self.px.loc[d, ("SR1", month)]
            b = self.px.loc[d, ("ZQ", month)]
        except KeyError:
            return math.nan
        return float(100.0 * (a - b))

    def leg_cost_bp(self, month: pd.Period, ticks: float = 1.0) -> float:
        """Research cost of one spread trade (both legs) in bp of rate."""
        fee_bp = FEE_USD / USD_PER_BP
        return sum(ticks * 100.0 * self.tick[(r, month)] + fee_bp for r in ("SR1", "ZQ"))


def contract_month(expiration: pd.Series) -> pd.Series:
    """SR1 and ZQ expire on the last business day of their contract month."""
    return pd.to_datetime(expiration).dt.to_period("M")


def load() -> Market:
    """Read the extract into one Market."""
    frames = []
    tick: dict[tuple[str, pd.Period], float] = {}
    final_px: dict[tuple[str, pd.Period], float] = {}
    for root in ("SR1", "ZQ"):
        s = stir1.settle(root)
        if root == "SR1":
            s = s[s["trade_date"] >= SR1_LAUNCH]
        s["month"] = contract_month(s["expiration"])
        for m, t in s[["month", "tick"]].drop_duplicates().itertuples(index=False):
            tick[(root, m)] = max(float(t), tick.get((root, m), 0.0))
        fin = s[s["is_final"]]
        final_px |= {
            (root, m): float(p) for m, p in zip(fin["month"], fin["settle_px"], strict=True)
        }
        live = s[~s["is_final"]]
        frames.append(live.assign(root=root)[["trade_date", "root", "month", "settle_px"]])
    allpx = pd.concat(frames)
    px = allpx.pivot_table(index="trade_date", columns=["root", "month"], values="settle_px")
    series = {
        k: stir1.macro(k).set_index("date")["value"].dropna() for k in ("sofr", "effr", "rrp")
    }
    for k, v in series.items():
        v.index = v.index.date
        series[k] = v
    bdays = sorted(series["sofr"].index)
    return Market(px, tick, final_px, series["sofr"], series["effr"], series["rrp"], bdays)


# ---------------------------------------------------------------- final values


def month_average(fix: pd.Series, month: pd.Period) -> float:
    """Calendar-day average of a fixing over month (previous business day's rate on other days)."""
    days = pd.date_range(month.start_time, month.end_time, freq="D").date
    known = fix[fix.index <= days[-1]]
    if known.empty or known.index.max() < days[-1] - dt.timedelta(days=4):
        return math.nan
    vals = [
        known[known.index <= d].iloc[-1] if (known.index <= d).any() else math.nan for d in days
    ]
    return float(np.mean(vals))


def final_spread(mk: Market, month: pd.Period) -> float:
    """Rebuilt S_final(month) = 100 x (average EFFR - average SOFR), bp."""
    return 100.0 * (month_average(mk.effr, month) - month_average(mk.sofr, month))


def final_value_check(mk: Market, months: Sequence[pd.Period]) -> dict[str, object]:
    """Rebuilt versus exchange finals per leg (rate in bp), every difference > 0.5 bp listed."""
    rows = []
    for m in months:
        for root, fix in (("SR1", mk.sofr), ("ZQ", mk.effr)):
            if (root, m) in mk.final_px:
                ex = 100.0 * (100.0 - mk.final_px[(root, m)])
                rb = 100.0 * month_average(fix, m)
                rows.append({"root": root, "month": str(m), "diff_bp": rb - ex})
    d = pd.DataFrame(rows)
    big = d[d["diff_bp"].abs() > 0.5]
    return {"n_checked": len(d), "max_abs_diff_bp": float(d["diff_bp"].abs().max()),
            "n_over_0_5bp": len(big), "over_0_5bp": big.round(3).to_dict("records")}  # fmt: skip


# ---------------------------------------------------------------- calendar


def bday_index(mk: Market, d: dt.date) -> int:
    """Index of the last business day on or before d."""
    return int(np.searchsorted(np.array(mk.bdays), d, side="right")) - 1


def last_bday(mk: Market, month: pd.Period) -> dt.date | None:
    """Last business day of month."""
    days = [d for d in mk.bdays if pd.Period(d, "M") == month]
    return days[-1] if days else None


def first_bdays(mk: Market, month: pd.Period, n: int) -> list[dt.date]:
    """The first n business days of month."""
    return [d for d in mk.bdays if pd.Period(d, "M") == month][:n]


def inherited_days(mk: Market, month: pd.Period) -> int:
    """k(month): calendar days of month+1 before its first business day."""
    nxt = first_bdays(mk, month + 1, 1)
    if not nxt:
        return -1
    return (nxt[0] - (month + 1).start_time.date()).days


def settle_on_or_before(mk: Market, month: pd.Period, d: dt.date) -> tuple[dt.date, float] | None:
    """Last date <= d on which both legs of month settled, with its spread."""
    for t in reversed(mk.px.index[mk.px.index <= d][-5:]):
        s = mk.spread(month, t)
        if math.isfinite(s):
            return t, s
    return None


def settle_on_or_after(mk: Market, month: pd.Period, d: dt.date) -> tuple[dt.date, float] | None:
    """First date >= d on which both legs of month settled, with its spread."""
    for t in mk.px.index[mk.px.index >= d][:5]:
        s = mk.spread(month, t)
        if math.isfinite(s):
            return t, s
    return None


def last_trading_day(mk: Market, month: pd.Period, contract: pd.Period) -> dt.date | None:
    """Last date in month on which both legs of contract settled."""
    idx = [t for t in mk.px.index if pd.Period(t, "M") == month]
    for t in reversed(idx):
        if math.isfinite(mk.spread(contract, t)):
            return t
    return None


# ---------------------------------------------------------------- trades


def trade_row(
    mk: Market,
    hyp: str,
    window_month: pd.Period,
    contract: pd.Period,
    *,
    side: int,
    entry: tuple[dt.date, float],
    exit_: tuple[dt.date, float],
) -> dict[str, object]:
    """One trade: gross = side x (exit - entry) in bp; costs on both legs."""
    gross = side * (exit_[1] - entry[1])
    cost, stress = mk.leg_cost_bp(contract), mk.leg_cost_bp(contract, 1.5)
    rrp = mk.rrp[mk.rrp.index < entry[0]]
    return {"hyp": hyp, "window_month": str(window_month), "contract": str(contract), "side": side,
            "entry_date": entry[0], "exit_date": exit_[0], "entry_spread_bp": entry[1],
            "exit_spread_bp": exit_[1], "gross_bp": gross, "cost_bp": cost, "net_bp": gross - cost,
            "net_stress_bp": gross - stress,
            "rrp_prev_bn": float(rrp.iloc[-1]) if len(rrp) else math.nan,
            "quarter_end": contract.month in (3, 6, 9, 12)}  # fmt: skip


def h1_trades(mk: Market, ahead: int = 1) -> list[dict[str, object]]:
    """Long S(m) at the last trading day of m - ahead, held to the rebuilt final value."""
    out = []
    first, last = WINDOWS["development"][0], WINDOWS["validation"][1]
    m = first
    while m <= last:
        t = last_trading_day(mk, m - ahead, m)
        fin = final_spread(mk, m)
        if t is not None and math.isfinite(fin):
            out.append(
                trade_row(
                    mk,
                    f"H1_n{ahead}",
                    m,
                    m,
                    side=+1,
                    entry=(t, mk.spread(m, t)),
                    exit_=(m.end_time.date(), fin),
                )
            )
        m += 1
    return out


def h2_trades(mk: Market, min_k: int = 1) -> list[dict[str, object]]:
    """Short S(m+1) from 5 business days before m's last business day to m+1's 2nd business day."""
    out = []
    m = WINDOWS["development"][0]
    while m <= WINDOWS["validation"][1]:
        k = inherited_days(mk, m)
        lb = last_bday(mk, m)
        nxt = first_bdays(mk, m + 1, 2)
        if k >= min_k and lb is not None and len(nxt) == 2:
            i = bday_index(mk, lb)
            ent = settle_on_or_before(mk, m + 1, mk.bdays[i - 5])
            ext = settle_on_or_after(mk, m + 1, nxt[1])
            if ent and ext:
                out.append(trade_row(mk, f"H2_k{min_k}", m, m + 1, side=-1, entry=ent, exit_=ext))
        m += 1
    return out


def h3_trades(mk: Market, exit_after: int = 1) -> list[dict[str, object]]:
    """Short S(m) from 5 business days before the tax date to exit_after business days after it."""
    out = []
    for y in range(2018, 2025):
        for mo in TAX_MONTHS:
            month = pd.Period(f"{y}-{mo:02d}", "M")
            if not WINDOWS["development"][0] <= month <= WINDOWS["validation"][1]:
                continue
            d = dt.date(y, mo, 15)
            i = bday_index(mk, d)
            if mk.bdays[i] != d:
                i += 1  # holiday or weekend: next business day
            if i + exit_after >= len(mk.bdays):
                continue
            ent = settle_on_or_before(mk, month, mk.bdays[i - 5])
            ext = settle_on_or_after(mk, month, mk.bdays[i + exit_after])
            if ent and ext:
                out.append(
                    trade_row(mk, f"H3_x{exit_after}", month, month, side=-1, entry=ent, exit_=ext)
                )
    return out


def assign_window(t: pd.DataFrame, by_contract: bool) -> pd.Series:
    """Window label; H2/H3 events whose exit falls after a window's end move to the next window."""
    m = pd.PeriodIndex(t["contract" if by_contract else "window_month"], freq="M")
    exit_m = pd.PeriodIndex(pd.to_datetime(t["exit_date"]), freq="M")
    lab = pd.Series("holdout", index=t.index)
    for name, (a, b) in WINDOWS.items():
        ok = (m >= a) & (m <= b)
        if not by_contract:
            ok &= exit_m <= b
        lab[ok] = name
    if not by_contract:  # an event that spills over a window end belongs to the next window
        dev_end = WINDOWS["development"][1]
        spill = (m <= dev_end) & (exit_m > dev_end)
        lab[spill] = "validation"
    return lab


# ---------------------------------------------------------------- statistics


def nw_t(x: np.ndarray) -> tuple[float, int]:
    """Newey-West t of the mean, lag max(floor(4 (T/100)^(2/9)), 1)."""
    n = len(x)
    if n < 3:
        return math.nan, 0
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 1)
    e = x - x.mean()
    v = float(e @ e) / n
    for k in range(1, lag + 1):
        v += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else math.nan, lag


def stats(t: pd.DataFrame) -> dict[str, object]:
    """Per-trade statistics of one window."""
    if t.empty:
        return {"n_trades": 0}
    x = t["net_bp"].to_numpy(float)
    tt, lag = nw_t(x)
    i_w, i_b = int(np.argmin(x)), int(np.argmax(x))
    loo = [nw_t(np.delete(x, i))[0] for i in range(len(x))] if len(x) > 3 else []
    return {
        "n_trades": len(x), "mean_net_bp": float(x.mean()),
        "mean_gross_bp": float(t["gross_bp"].mean()),
        "mean_cost_bp": float(t["cost_bp"].mean()), "median_net_bp": float(np.median(x)),
        "nw_t": tt, "nw_lag": lag, "hit_rate": float((x > 0).mean()),
        "skew": float(pd.Series(x).skew()), "worst_bp": float(x[i_w]),
        "worst_contract": str(t["contract"].iloc[i_w]), "best_bp": float(x[i_b]),
        "best_contract": str(t["contract"].iloc[i_b]),
        "mean_without_worst_bp": float(np.delete(x, i_w).mean()),
        "mean_without_best_bp": float(np.delete(x, i_b).mean()),
        "loo_t_range": [float(np.nanmin(loo)), float(np.nanmax(loo))] if loo else None,
        "stress_mean_net_bp": float(t["net_stress_bp"].mean()),
        "stress_nw_t": nw_t(t["net_stress_bp"].to_numpy(float))[0],
        "usd_per_trade_3k": float(x.mean() * DV01_USD),
    }  # fmt: skip


def by_year(t: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Mean net and trades by year of the window month."""
    y = pd.PeriodIndex(t["window_month"], freq="M").year
    return {
        str(k): {"n": len(g), "mean_net_bp": float(g["net_bp"].mean())} for k, g in t.groupby(y)
    }


def kill(dev: dict[str, object], val: dict[str, object]) -> dict[str, object]:
    """Section 7 kill criteria 1-3 (the holdout is not in the extract)."""

    def f(d: dict[str, object], k: str) -> float:
        v = d.get(k, math.nan)
        return float(v) if isinstance(v, (int, float)) else math.nan

    k1 = not (f(dev, "mean_net_bp") > 0 and f(dev, "nw_t") >= 1.0)
    k2 = not f(val, "mean_net_bp") > 0
    k3 = not f(dev, "stress_mean_net_bp") > 0
    verdict = "rejected" if (k1 or k2 or k3) else "eligible for the holdout"
    return {"1_development": k1, "2_validation": k2, "3_stress": k3, "verdict": verdict}


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(p.items(), key=lambda kv: kv[1])
    n, out, run = len(items), {}, 0.0
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (n - i) * v))
        out[k] = run
    return out


def one_sided_p(t: float) -> float:
    """P(Z > t) for a strategy cell whose sign the rule fixes."""
    return 0.5 * math.erfc(t / math.sqrt(2)) if math.isfinite(t) else 1.0


# ---------------------------------------------------------------- self-check


def causality_check(mk: Market, trades: pd.DataFrame) -> dict[str, object]:
    """Entries recomputed from settlements truncated at each entry date are unchanged."""
    bad = 0
    for r in trades.itertuples():
        cut = Market(
            mk.px[mk.px.index <= r.entry_date], mk.tick, {}, mk.sofr, mk.effr, mk.rrp, mk.bdays
        )
        if not math.isclose(
            cut.spread(pd.Period(r.contract, "M"), r.entry_date), r.entry_spread_bp
        ):
            bad += 1
    return {"n_checked": len(trades), "n_changed": bad, "passed": bad == 0}


# ---------------------------------------------------------------- main


def evaluate(
    trades: list[dict[str, object]], by_contract: bool
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Window labels, statistics per window, by year and kill criteria."""
    t = pd.DataFrame(trades)
    t["window"] = assign_window(t, by_contract)
    t = t[t["window"] != "holdout"]
    w = {n: stats(t[t["window"] == n]) for n in WINDOWS}
    out: dict[str, object] = dict(w)
    out["by_year"] = by_year(t)
    out["kill_criteria"] = kill(w["development"], w["validation"])
    return t, out


def main() -> int:
    """Run H1-H3, the secondary family and checks; write results.json and trades.csv."""
    mk = load()
    res: dict[str, object] = {
        "study": "STIR-1",
        "researcher": "claude",
        "dv01_usd_per_leg": DV01_USD,
    }
    months = list(pd.period_range(WINDOWS["development"][0], WINDOWS["validation"][1], freq="M"))
    res["final_value_check"] = final_value_check(mk, months)
    t1, res["h1"] = evaluate(h1_trades(mk), by_contract=True)
    t2, res["h2"] = evaluate(h2_trades(mk), by_contract=False)
    t3, res["h3"] = evaluate(h3_trades(mk), by_contract=False)
    dev1 = t1[t1["window"] == "development"]
    res["h1"]["development_without_2019_09"] = stats(dev1[dev1["contract"] != "2019-09"])  # type: ignore[index]
    res["h1"]["development_2018_2019"] = stats(dev1[dev1["contract"] < "2020-01"])  # type: ignore[index]
    res["h1"]["development_2020_2022"] = stats(dev1[dev1["contract"] >= "2020-01"])  # type: ignore[index]
    for n in WINDOWS:
        tw = t1[t1["window"] == n]
        res["h1"][f"{n}_quarter_end"] = stats(tw[tw["quarter_end"]])  # type: ignore[index]
        res["h1"][f"{n}_other_months"] = stats(tw[~tw["quarter_end"]])  # type: ignore[index]

    # secondary family (development only; 17 cells; one-sided Holm)
    cells: dict[str, pd.DataFrame] = {}
    for n_ahead in (1, 2, 3):
        t, _ = evaluate(h1_trades(mk, n_ahead), by_contract=True)
        d = t[t["window"] == "development"]
        cells[f"H1_n{n_ahead}_all"] = d
        cells[f"H1_n{n_ahead}_quarter_end"] = d[d["quarter_end"]]
        cells[f"H1_n{n_ahead}_other"] = d[~d["quarter_end"]]
    gate: Callable[[pd.DataFrame], pd.DataFrame] = lambda d: d[d["rrp_prev_bn"] < RRP_GATE_BN]  # noqa: E731
    for k in (1, 2):
        t, _ = evaluate(h2_trades(mk, k), by_contract=False)
        d = t[t["window"] == "development"]
        cells[f"H2_k{k}_nogate"], cells[f"H2_k{k}_rrp_gate"] = d, gate(d)
    for x in (1, 3):
        t, _ = evaluate(h3_trades(mk, x), by_contract=False)
        d = t[t["window"] == "development"]
        cells[f"H3_exit{x}_nogate"], cells[f"H3_exit{x}_rrp_gate"] = d, gate(d)
    sec = {k: stats(v) for k, v in cells.items()}
    p = {k: one_sided_p(float(v.get("nw_t", math.nan))) for k, v in sec.items()}  # type: ignore[arg-type]
    hp = holm(p)
    for k, v in sec.items():
        v["p_one_sided"], v["holm_p"] = p[k], hp[k]
    res["secondary"] = sec
    res["n_variants_evaluated"] = 3 + len(sec)
    alltr = pd.concat([t1, t2, t3], ignore_index=True)
    res["causality_check"] = causality_check(mk, alltr)
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    alltr.round(4).to_csv(HERE / "trades.csv", index=False)
    for h in ("h1", "h2", "h3"):
        r = res[h]
        keys = ("n_trades", "mean_net_bp", "mean_gross_bp", "nw_t", "skew", "stress_mean_net_bp")
        show = {n: {k: v for k, v in r[n].items() if k in keys} for n in WINDOWS}  # type: ignore[index]
        print(h, show, r["kill_criteria"])  # type: ignore[index]
    print("final check", res["final_value_check"], "causality", res["causality_check"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
