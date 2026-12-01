#!/usr/bin/env python3
"""OFI-1 study (Claude): trade-flow imbalance predicting the next minutes, per the pre-registration.

Usage: uv run --locked python research/signals/OFI-1/claude/study.py

Reads only the study extract (``ustalpha.studies.ofi1``). Steps:
1. Per contract, a dense grid of minutes 07:00-15:59 New York for every trading day in the traded
   contract (front, or second from its first notice day): open, close, signed and total volume.
2. Clock k (minutes after 07:00) is a decision at the end of minute k-1: imbalance over minutes
   k-L..k-1, entry at the open of minute k, exit at the open of minute k+h (else the last close).
3. H1 (ZN, L 5, h 5, continuation, 80th percentile), H2, the 336-cell family, conditioners,
   flow beyond price, placebo, desk view, the calibration year with true flow. Writes results.json.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import ofi1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET = ("ZF", "ZN", "ZB", "UB")
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "TN": 100_000, "ZB": 100_000, "UB": 100_000}
TICK = {"ZT": 1 / 128, "ZF": 1 / 128, "ZN": 1 / 64, "TN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
TN_FROM = dt.date(2016, 1, 12)
SIZE_K = 3.0
N_MIN = 540  # 07:00 .. 15:59
K0, K1 = 95, 475  # decision clocks 08:35 .. 14:55 (minutes after 07:00)
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
    "calibration": (dt.date(2025, 12, 1), dt.date(2026, 11, 27)),
}
MONTH_CODE = {"H": 3, "M": 6, "U": 9, "Z": 12}


def window_of(d: dt.date) -> str | None:
    """The window a session belongs to."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def nw_t(x: np.ndarray | pd.Series) -> float:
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


def trading_days() -> list[dt.date]:
    """Regular sessions with a bar at or after 14:59 on their own date."""
    s = ofi1.sessions()
    ok = s["regular"] & (s["last_hm_own_date"] >= "14:59")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Last weekday of the month before the contract's expiry month."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def traded_contract(root: str, days: list[dt.date]) -> pd.Series:
    """Instrument id traded on each day: the front, or the second from the front's first notice."""
    r = pd.read_parquet(ofi1.study_dir() / "rolls.parquet")
    r = r[r["root"] == root].copy()
    r["session_date"] = pd.to_datetime(r["session_date"]).dt.date
    r = r.set_index("session_date")
    out = {}
    for d in days:
        if d not in r.index or pd.isna(r.loc[d, "front_id"]):
            continue
        sym = str(r.loc[d, "front_symbol"])
        iid = r.loc[d, "front_id"]
        if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
            iid = r.loc[d, "second_id"]
        if not pd.isna(iid):
            out[d] = int(iid)
    return pd.Series(out, name="iid")


class Grid:
    """Dense day x minute arrays of one contract (rows = trading days, columns = minutes)."""

    def __init__(self, root: str, days: list[dt.date], flow: str = "tick") -> None:
        if root == "TN":
            days = [d for d in days if d >= TN_FROM]
        iid = traded_contract(root, days)
        bars = ofi1.bars_1m(root)
        fl = ofi1.tickflow_1m(root) if flow == "tick" else ofi1.flow_1m(root)
        fl = fl[["ts", "instrument_id", "buy_volume", "sell_volume"]]
        b = bars.merge(fl, on=["ts", "instrument_id"], how="left")
        b["day"] = pd.to_datetime(b["session_date"]).dt.date
        b = b[b["day"].map(iid.to_dict()) == b["instrument_id"]]
        ny = pd.to_datetime(b["ts"], utc=True).dt.tz_convert(NY)
        b["k"] = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
        b = b[(b["k"] >= 0) & (b["k"] < N_MIN) & (ny.dt.date == b["day"])]
        self.days = [d for d in days if d in iid.index]
        self.root = root
        row = {d: i for i, d in enumerate(self.days)}
        b = b[b["day"].isin(row)]
        ri, ci = b["day"].map(row).to_numpy(), b["k"].to_numpy()
        shape = (len(self.days), N_MIN)
        self.open = np.full(shape, np.nan)
        self.close = np.full(shape, np.nan)
        self.net = np.zeros(shape)
        self.vol = np.zeros(shape)
        self.open[ri, ci] = b["open"].to_numpy()
        self.close[ri, ci] = b["close"].to_numpy()
        bv, sv = b["buy_volume"].fillna(0).to_numpy(), b["sell_volume"].fillna(0).to_numpy()
        self.net[ri, ci], self.vol[ri, ci] = bv - sv, bv + sv
        self.window = np.array([window_of(d) for d in self.days], dtype=object)
        ins = pd.read_parquet(ofi1.study_dir() / "instruments.parquet")
        ins = ins[ins["root"] == root] if "root" in ins.columns else ins
        tick = []
        for d in self.days:
            m = ins[(ins["instrument_id"] == iid[d])
                    & (pd.to_datetime(ins["first_seen"]).dt.date <= d)
                    & (pd.to_datetime(ins["last_seen"]).dt.date >= d)]  # fmt: skip
            tick.append(float(m["min_price_increment"].iloc[0]) if len(m) else TICK[root])
        self.tick = np.array(tick)
        # last close at or before each minute (for exits on a missing bar and for past returns)
        self.ffclose = pd.DataFrame(self.close).ffill(axis=1).to_numpy()

    def imbalance(self, lb: int) -> np.ndarray:
        """I_L at clock k = sum of minutes k-L..k-1 (NaN without volume)."""
        cn = np.cumsum(np.pad(self.net, ((0, 0), (1, 0))), axis=1)
        cv = np.cumsum(np.pad(self.vol, ((0, 0), (1, 0))), axis=1)
        k = np.arange(N_MIN)
        lo = np.clip(k - lb, 0, None)
        n, v = cn[:, k] - cn[:, lo], cv[:, k] - cv[:, lo]
        with np.errstate(invalid="ignore", divide="ignore"):
            out = np.where(v > 0, n / v, np.nan)
        out[:, :lb] = np.nan
        return out

    def past_return(self, lb: int) -> np.ndarray:
        """Return from the last close at or before minute k-L-1 to the last close of minute k-1."""
        out = np.full(self.close.shape, np.nan)
        out[:, lb + 1 :] = self.ffclose[:, lb:-1] / self.ffclose[:, : -lb - 1] - 1
        return out

    def forward_bp(self, h: int) -> np.ndarray:
        """Yield bp per unit long from the open of minute k to the open of minute k+h."""
        ex = np.full(self.close.shape, np.nan)
        op_next = np.full(self.close.shape, np.nan)
        op_next[:, : N_MIN - h] = self.open[:, h:]
        ff_prev = np.full(self.close.shape, np.nan)
        ff_prev[:, : N_MIN - h] = self.ffclose[:, h - 1 : N_MIN - 1]
        ex = np.where(np.isfinite(op_next), op_next, ff_prev)
        return 1e4 * (ex / self.open - 1) / DURATION[self.root]

    def stress_bp(self) -> np.ndarray:
        """One tick + USD 2.50 per round trip, yield bp per unit, at the entry price."""
        p = self.open
        return (1e4 * self.tick[:, None] / p + 1e4 * 2.5 / (p / 100 * FACE[self.root])) / DURATION[
            self.root
        ]


def threshold(x: np.ndarray, q: float, days: int = 20, min_days: int = 10) -> np.ndarray:
    """Per day: the q-quantile of |x| at the decision clocks of the previous ``days`` days."""
    a = np.abs(x[:, K0 : K1 + 1])
    out = np.full(len(x), np.nan)
    for i in range(min_days, len(x)):
        w = a[max(0, i - days) : i]
        w = w[np.isfinite(w)]
        if w.size:
            out[i] = np.quantile(w, q)
    return out


def simulate(pos: np.ndarray, h: int) -> np.ndarray:
    """Keep one position at a time: an entry at clock k blocks clocks k+1..k+h-1 of that day."""
    taken = np.zeros_like(pos)
    for i in range(pos.shape[0]):
        nxt = K0
        for k in np.flatnonzero(pos[i, K0 : K1 + 1]) + K0:
            if k >= nxt:
                taken[i, k] = pos[i, k]
                nxt = k + h
    return taken


def daily(
    taken: np.ndarray, fwd: np.ndarray, cost: np.ndarray | float
) -> tuple[np.ndarray, np.ndarray]:
    """Daily net yield bp (sum of trades) and per-trade net array (flattened, NaN-free)."""
    net = taken * fwd - np.abs(taken) * cost
    net = np.where(taken != 0, net, 0.0)
    ok = (taken != 0) & np.isfinite(net)
    return np.where(np.isfinite(net), net, 0.0).sum(axis=1), net[ok]


def summary(day_net: np.ndarray, trades: np.ndarray, n_days: int) -> dict[str, float]:
    """Daily and per-trade statistics of one window."""
    sd = float(np.std(day_net, ddof=1)) if len(day_net) > 1 else math.nan
    m = float(np.mean(day_net)) if len(day_net) else math.nan
    return {"n_days": n_days, "n_trades": len(trades),
            "trades_per_day": len(trades) / n_days if n_days else math.nan,
            "mean_net_per_trade_bp": float(trades.mean()) if len(trades) else math.nan,
            "hit_rate": float((trades > 0).mean()) if len(trades) else math.nan,
            "daily_net_bp": m, "nw_t": nw_t(day_net),
            "sharpe_annual": m / sd * math.sqrt(252) if sd and sd > 0 else math.nan,
            "usd_per_day_3k": m * 1000 * SIZE_K}  # fmt: skip


def concentration(v: np.ndarray, days: list[dt.date]) -> dict[str, object]:
    """Median day, 5% winsorised mean, the largest day and the mean without it, leave-one-out t."""
    s = pd.Series(v, index=days)
    w = s.clip(s.quantile(0.05), s.quantile(0.95))
    top = s.abs().idxmax()
    loo = [nw_t(s.drop(d).to_numpy()) for d in s.abs().nlargest(20).index]
    return {"median_bp": float(s.median()), "winsorised_mean_bp": float(w.mean()),
            "largest_abs_day": str(top), "largest_abs_day_bp": float(s[top]),
            "mean_without_it": float(s.drop(top).mean()),
            "loo_t_range_top20": [float(min(loo)), float(max(loo))]}  # fmt: skip


def by_window(g: Grid, day_net: np.ndarray, taken: np.ndarray, net_tr: np.ndarray
              ) -> dict[str, dict[str, float]]:  # fmt: skip
    """Statistics per window."""
    out = {}
    for w in WINDOWS:
        m = g.window == w
        if not m.any():
            continue
        t = taken[m]
        nt = net_tr[m]
        trades = nt[(t != 0) & np.isfinite(nt)]
        out[w] = summary(day_net[m], trades, int(m.sum()))
    return out


def run_cell(  # noqa: PLR0917
    g: Grid, sig: np.ndarray, gate: np.ndarray, q: float, h: int, direction: int,
             cost: float, cost_arr: np.ndarray | None = None) -> dict[str, object]:  # fmt: skip
    """One rule: position direction*sign(sig) where |gate| >= its trailing q-quantile."""
    thr = threshold(gate, q)
    fire = np.abs(gate) >= thr[:, None]
    pos = np.where(fire & np.isfinite(sig), direction * np.sign(sig), 0.0)
    pos[:, :K0] = 0
    pos[:, K1 + 1 :] = 0
    taken = simulate(pos, h)
    fwd = g.forward_bp(h)
    c = cost if cost_arr is None else cost_arr
    net_tr = taken * fwd - np.abs(taken) * c
    day_net = np.where((taken != 0) & np.isfinite(net_tr), net_tr, 0.0).sum(axis=1)
    return {"taken": taken, "net_tr": net_tr, "day_net": day_net,
            "stats": by_window(g, day_net, taken, net_tr)}  # fmt: skip


def holm(p: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def deflated_sharpe(sr: float, n: int, trials: int, skew: float, kurt: float, var: float) -> float:  # noqa: PLR0917
    """Bailey and Lopez de Prado (2014), per-observation Sharpe."""
    emc = 0.5772156649
    sr0 = math.sqrt(var) * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                            + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))


class Basket:
    """Equal-DV01 basket of BASKET on the ZN grid's days: mean signal, mean return, mean cost."""

    def __init__(self, grids: dict[str, Grid]) -> None:
        base = grids["ZN"]
        self.days, self.window, self.root = base.days, base.window, "basket"
        self.legs = []
        for r in BASKET:
            g = grids[r]
            idx = {d: i for i, d in enumerate(g.days)}
            rows = np.array([idx.get(d, -1) for d in self.days])
            self.legs.append((g, rows))

    def _take(self, arrs: list[np.ndarray]) -> np.ndarray:
        out = []
        for (_, rows), a in zip(self.legs, arrs, strict=True):
            x = np.full((len(rows), N_MIN), np.nan)
            x[rows >= 0] = a[rows[rows >= 0]]
            out.append(x)
        return np.nanmean(np.stack(out), axis=0) if out else np.array([])

    def imbalance(self, lb: int) -> np.ndarray:
        """Mean of the legs' imbalances."""
        return self._take([g.imbalance(lb) for g, _ in self.legs])

    def past_return(self, lb: int) -> np.ndarray:
        """Mean of the legs' past returns in yield bp (comparable across durations)."""
        return self._take([g.past_return(lb) * 1e4 / DURATION[g.root] for g, _ in self.legs])

    def forward_bp(self, h: int) -> np.ndarray:
        """Mean of the legs' forward yield-bp returns (equal DV01)."""
        return self._take([g.forward_bp(h) for g, _ in self.legs])

    def stress_bp(self) -> np.ndarray:
        """Mean of the legs' one-tick stress."""
        return self._take([g.stress_bp() for g, _ in self.legs])


def cost_of(root: str, cost: dict[str, desk_cost.DeskCost]) -> float:
    """Desk round trip per unit (USD 3k DV01), yield bp; the basket splits it into four orders."""
    if root == "basket":
        return float(np.mean([cost[r].round_trip_bp(SIZE_K / 4) for r in BASKET]))
    return cost[root].round_trip_bp(SIZE_K)


def cell(  # noqa: PLR0917
    g: Grid | Basket, lb: int, h: int, q: float, direction: str, c: float
) -> dict[str, object]:
    """A family cell: continuation gates on |I_L|; reversal gates on |past L-minute return|."""
    i = g.imbalance(lb)
    if direction == "continuation":
        return run_cell(g, i, i, q, h, 1, c)  # type: ignore[arg-type]
    return run_cell(g, i, g.past_return(lb), q, h, -1, c)  # type: ignore[arg-type]


def strip(r: dict[str, object]) -> dict[str, object]:
    """The JSON-safe part of a cell result."""
    return {k: v for k, v in r.items() if k == "stats"}


def stats_dev(r: dict[str, object]) -> dict[str, float]:
    """Development statistics of a cell."""
    return r["stats"]["development"]  # type: ignore[index,no-any-return]


def conditioners(g: Grid, r: dict[str, object], cal: dict[str, set[dt.date]]) -> dict[str, object]:
    """Two-sided Welch contrasts of H1 development trades: subset versus the rest."""
    taken, net = r["taken"], r["net_tr"]
    dev = g.window == "development"
    rows, cols = np.nonzero((taken != 0) & np.isfinite(net) & dev[:, None])  # type: ignore[operator]
    v = net[rows, cols]  # type: ignore[index]
    day = np.array(g.days, dtype=object)[rows]
    vol20 = pd.Series(np.nanstd(g.forward_bp(1)[:, K0:K1], axis=1)).rolling(20, min_periods=10)
    hi = pd.Series(np.nanstd(g.forward_bp(1)[:, K0:K1], axis=1)).shift(1) > vol20.median().shift(1)
    masks = {
        "08:35-10:30": cols < 210,
        "10:30-13:30": (cols >= 210) & (cols < 390),
        "13:30-14:55": cols >= 390,
        "release_day": np.array([d in cal["release"] for d in day]),
        "fomc_1400_1455": np.array([d in cal["fomc"] for d in day]) & (cols >= 420),
        "high_vol": hi.to_numpy()[rows],
        "settlement_1450_1455": cols >= 470,
    }
    out = {}
    for name, m in masks.items():
        a, b = v[m], v[~m]
        t, p = (
            stats.ttest_ind(a, b, equal_var=False)
            if len(a) > 2 and len(b) > 2
            else (math.nan, math.nan)
        )
        out[name] = {"n": int(m.sum()), "mean_in": float(a.mean()) if len(a) else math.nan,
                     "mean_out": float(b.mean()) if len(b) else math.nan,
                     "t": float(t), "p_two_sided": float(p)}  # fmt: skip
    return out


def flow_beyond_price(g: Grid, c: float) -> dict[str, object]:
    """The momentum twin of H1, and daily Fama-MacBeth slopes of r(t, t+5) on I_5 and r_5."""
    r5 = g.past_return(5)
    mom = run_cell(g, r5, r5, 0.8, 5, 1, c)
    i5, fwd = g.imbalance(5), g.forward_bp(5)
    ks = np.arange(K0, K1 + 1, 5)
    coefs = []
    for d in range(len(g.days)):
        y, x1, x2 = fwd[d, ks], i5[d, ks], r5[d, ks] * 1e4
        ok = np.isfinite(y) & np.isfinite(x1) & np.isfinite(x2)
        if ok.sum() < 20:
            coefs.append((np.nan, np.nan, g.window[d]))
            continue
        x = np.column_stack([np.ones(ok.sum()), x1[ok], x2[ok]])
        b = np.linalg.lstsq(x, y[ok], rcond=None)[0]
        coefs.append((b[1], b[2], g.window[d]))
    cf = pd.DataFrame(coefs, columns=["b_flow", "b_ret", "window"])
    reg = {w: {k: {"mean": float(cf.loc[cf.window == w, k].mean()),
                   "nw_t": nw_t(cf.loc[cf.window == w, k].to_numpy())} for k in ("b_flow", "b_ret")}
           for w in WINDOWS}  # fmt: skip
    return {"momentum_twin": mom["stats"], "fama_macbeth_next5_on_flow_and_return": reg}


def placebo(g: Grid, c: float, seed: int = 7) -> dict[str, object]:
    """H1 with the imbalance of a random earlier day (1-20 days back) at the same clock."""
    rng = np.random.default_rng(seed)
    i5 = g.imbalance(5)
    back = rng.integers(1, 21, size=len(g.days))
    idx = np.clip(np.arange(len(g.days)) - back, 0, None)
    return run_cell(g, i5[idx], i5[idx], 0.8, 5, 1, c)["stats"]  # type: ignore[return-value]


def self_check(root: str, days: list[dt.date]) -> bool:
    """Corrupting every minute from clock k on leaves I_5(k) and the day's threshold unchanged."""
    g = Grid(root, days)
    i5 = g.imbalance(5)
    thr = threshold(i5, 0.8)
    ok = True
    for d, k in ((500, 200), (1500, 300), (2500, 470)):
        g2 = Grid.__new__(Grid)
        g2.__dict__.update(
            {a: (v.copy() if isinstance(v, np.ndarray) else v) for a, v in g.__dict__.items()}
        )
        g2.net[d, k:] = 9e9
        g2.vol[d, k:] = 1.0
        i5b = g2.imbalance(5)
        ok &= bool(np.isclose(i5b[d, k], i5[d, k], equal_nan=True))
        ok &= bool(np.isclose(threshold(i5b, 0.8)[d], thr[d], equal_nan=True))
    return ok


def by_year(g: Grid, day_net: np.ndarray) -> dict[str, float]:
    """Mean daily net by calendar year."""
    s = pd.Series(day_net, index=[d.year for d in g.days])
    return {str(y): float(v) for y, v in s.groupby(level=0).mean().items()}


def family(
    units: dict[str, Grid | Basket], cost: dict[str, desk_cost.DeskCost]
) -> dict[str, object]:
    """The 336 registered cells with Holm (one-sided) and the deflated Sharpe of the best."""
    fam, p_dev, srs = [], [], []
    for unit, g in units.items():
        c = cost_of(unit, cost)
        for lb in (1, 5, 15):
            for h in (1, 5, 15, 30):
                for q in (0.8, 0.95):
                    for direction in ("continuation", "reversal"):
                        r = cell(g, lb, h, q, direction, c)
                        s = r["stats"]
                        t = s["development"]["nw_t"]  # type: ignore[index]
                        p_dev.append(1 - stats.norm.cdf(t) if np.isfinite(t) else 1.0)
                        v = r["day_net"][g.window == "development"]  # type: ignore[index]
                        sd = v.std(ddof=1)
                        sr = (v.mean() / sd if sd > 0 else 0.0, len(v), float(stats.skew(v)),
                              float(stats.kurtosis(v, fisher=False)))  # fmt: skip
                        srs.append(sr)
                        fam.append(
                            {
                                "unit": unit,
                                "L": lb,
                                "h": h,
                                "q": q,
                                "direction": direction,
                                **{w: s.get(w) for w in WINDOWS},
                            }
                        )  # type: ignore[union-attr]
    for f, a in zip(fam, holm(p_dev), strict=True):
        f["holm_p"] = a
    var_sr = float(np.var([s[0] for s in srs], ddof=1))
    i = int(np.argmax([f["development"]["nw_t"] for f in fam]))
    sr, n, sk, ku = srs[i]
    pos = sum(1 for f in fam if f["development"]["daily_net_bp"] > 0
              and f["validation"]["daily_net_bp"] > 0)  # fmt: skip
    return {"n_cells": len(fam), "cells": fam, "best": fam[i],
            "best_deflated_sharpe": deflated_sharpe(sr, n, len(fam), sk, ku, var_sr),
            "n_positive_dev_and_val": pos}  # fmt: skip


def desk_view(
    fam: list[dict[str, object]], cost: dict[str, desk_cost.DeskCost]
) -> dict[str, object]:
    """Max-P&L size for every single-contract cell positive in development and validation."""
    out = {}
    for f in fam:
        d, v = f["development"], f["validation"]
        if f["unit"] == "basket" or not (d["daily_net_bp"] > 0 and v["daily_net_bp"] > 0):  # type: ignore[index]
            continue
        g_bp = d["mean_net_per_trade_bp"] + cost_of(str(f["unit"]), cost)  # type: ignore[index]
        k, usd = cost[str(f["unit"])].max_pnl_size(g_bp)
        out[f"{f['unit']}|L{f['L']}|h{f['h']}|q{f['q']}|{f['direction']}"] = {
            "gross_per_trade_bp_dev": g_bp, "max_pnl_size_k": k, "usd_per_trade_at_k": usd,
            "usd_per_day_at_k": usd * d["trades_per_day"]}  # type: ignore[index]  # fmt: skip
    return out


def calibration(days: list[dt.date], cost: dict[str, desk_cost.DeskCost]) -> dict[str, object]:
    """The calibration year: H1 on true and tick flow, and the family grid on true flow."""
    cal_days = [d for d in days if window_of(d) == "calibration"]
    c_zn = cost_of("ZN", cost)
    tz, kz = Grid("ZN", cal_days, flow="true"), Grid("ZN", cal_days, flow="tick")
    a, b = tz.imbalance(5)[:, K0 : K1 + 1].ravel(), kz.imbalance(5)[:, K0 : K1 + 1].ravel()
    ok = np.isfinite(a) & np.isfinite(b)
    out: dict[str, object] = {
        "corr_I5_true_vs_tick": float(np.corrcoef(a[ok], b[ok])[0, 1]),
        "h1_true_flow": run_cell(tz, tz.imbalance(5), tz.imbalance(5), 0.8, 5, 1, c_zn)["stats"],
        "h1_tick_flow": run_cell(kz, kz.imbalance(5), kz.imbalance(5), 0.8, 5, 1, c_zn)["stats"],
    }
    cells = []
    for r in ROOTS:
        g = Grid(r, cal_days, flow="true")
        for lb in (1, 5, 15):
            for h in (1, 5, 15, 30):
                for q in (0.8, 0.95):
                    for direction in ("continuation", "reversal"):
                        s = cell(g, lb, h, q, direction, cost_of(r, cost))["stats"]
                        cells.append(
                            {
                                "unit": r,
                                "L": lb,
                                "h": h,
                                "q": q,
                                "direction": direction,
                                **s.get("calibration", {}),
                            }
                        )  # type: ignore[union-attr]
    out["true_flow_grid_best10"] = sorted(cells, key=lambda x: -x.get("nw_t", -1e9))[:10]
    out["true_flow_grid_n"] = len(cells)
    return out


def main() -> int:
    """Run every step of the pre-registration and write results.json."""
    cost = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")
    days = trading_days()
    grids = {r: Grid(r, days) for r in ROOTS}
    units: dict[str, Grid | Basket] = {**grids, "basket": Basket(grids)}
    zn = grids["ZN"]
    c_zn = cost_of("ZN", cost)
    i5 = zn.imbalance(5)
    h1 = run_cell(zn, i5, i5, 0.8, 5, 1, c_zn)
    dev, val = zn.window == "development", zn.window == "validation"
    zdays = np.array(zn.days, dtype=object)
    res: dict[str, object] = {
        "study": "OFI-1", "researcher": "claude", "size_k_dv01": SIZE_K,
        "causal_selfcheck": self_check("ZN", days),
        "h1": {"desk": h1["stats"],
               "stress_1_tick": run_cell(zn, i5, i5, 0.8, 5, 1, c_zn, zn.stress_bp())["stats"],
               "gross": run_cell(zn, i5, i5, 0.8, 5, 1, 0.0)["stats"],
               "concentration": {"development": concentration(h1["day_net"][dev], list(zdays[dev])),  # type: ignore[index]
                                 "validation": concentration(h1["day_net"][val], list(zdays[val]))},  # type: ignore[index]
               "by_year": by_year(zn, h1["day_net"])},  # type: ignore[arg-type]
        "h2": run_cell(zn, i5, zn.past_return(5), 0.9, 5, -1, c_zn)["stats"],
    }  # fmt: skip
    fam = family(units, cost)
    res["family"] = {k: v for k, v in fam.items()}
    root = Path(__file__).resolve().parents[4]
    cal = {"release": set(pd.to_datetime(pd.read_csv(
               root / "configs" / "events" / "us_bls_0830_2009_2026.csv")["date"]).dt.date),
           "fomc": set(pd.to_datetime(pd.read_csv(
               root / "configs" / "calendars" / "fomc_events.csv")["date"]).dt.date)}  # fmt: skip
    res["conditioners"] = conditioners(zn, h1, cal)
    res["flow_beyond_price"] = flow_beyond_price(zn, c_zn)
    res["placebo"] = placebo(zn, c_zn)
    res["desk_view"] = desk_view(fam["cells"], cost)  # type: ignore[arg-type]
    res["calibration_true_flow"] = calibration(days, cost)
    kd, kv = h1["stats"]["development"], h1["stats"]["validation"]  # type: ignore[index]
    res["kill_criteria"] = {
        "1_development": "fires" if kd["daily_net_bp"] <= 0 or kd["nw_t"] < 2.0 else "passes",
        "2_validation": "fires" if kv["daily_net_bp"] <= 0 else "passes",
    }
    res["n_variants_evaluated"] = 4 + int(fam["n_cells"]) + 7 + 2 + 2 + 288  # type: ignore[call-overload]
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
    print(json.dumps({"h1": {w: h1["stats"][w] for w in ("development", "validation")},  # type: ignore[index]
                      "best": fam["best"], "dsr": fam["best_deflated_sharpe"],
                      "pos_dev_val": fam["n_positive_dev_and_val"]},
                     indent=1, default=float))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
