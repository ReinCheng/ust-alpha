"""XMOM-1, Claude's independent study: equity-to-bond cross-asset momentum in Treasury futures.

Implements ``research/signals/XMOM-1/README.md`` (the pre-registration) on the REB-1 study extract
(sessions 2010-06-07..2023-03-17), read only through ``ustalpha.studies.xmom1``.

Marks and returns:

- Signal mark: the close of the 14:54 New York bar (the 14:55 mark); fill mark: the open of the
  15:00 bar, on the decision session.
- Rates roots: the extract's ``is_front`` contract. The old contract has no bars on the session the
  front switches, so each roll is made at the 15:00 mark of the latest earlier session on which both
  the old and the new contract have a 15:00 bar. The active contract changes exactly at that mark.
- ES: one contract a session (the previous day's most traded). At a contract change the chain links
  the old contract's last close of its last session to the new contract's first open; the overnight
  gap between them is lost (treated as zero), never bridged across contracts.
- Every return is a product of pieces each computed inside one contract (a ratio-adjusted log index;
  ``hold_returns`` recomputes every hold piece by piece and asserts the two agree).

Run (from the worktree root)::

    USTALPHA_DATA_DIR=<extract dir> uv run --locked python research/signals/XMOM-1/claude/study.py

Writes ``results.json`` beside this file. It prints and writes no prices and no desk cost parameter;
the monthly table carries dates, positions, signal signs and derived returns (bp of yield) only.
"""

import itertools
import json
import math
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.studies import xmom1

type Arr = npt.NDArray[np.float64]

OUT = Path(__file__).resolve().parent / "results.json"
NY = "America/New_York"
SIG_BAR = 14 * 60 + 54  # minute (NY) of the bar whose close is the 14:55 signal mark
SIG_MARK = 14 * 60 + 55  # time of the signal mark
FILL_BAR = 15 * 60  # minute (NY) of the bar whose open is the 15:00 fill mark
DURATION = {"ZF": 4.1, "ZN": 6.3}  # the project's fixed durations (pre-registration §1.7, §5.6)
TICK_USD = {"ZF": 1000.0 / 128.0, "ZN": 1000.0 / 64.0}  # one tick, USD per contract
FEE_USD_RT = 2.50  # stress: USD per contract per round trip, on top of one tick
DECISION_K = 3.0  # USD k DV01 per order
DEV_END = date(2018, 12, 31)
VAL_START, VAL_END = date(2019, 1, 1), date(2023, 3, 17)
FIRST_DECISION = pd.Period("2011-06", "M")
LOOKBACK = 12
WEEKS_PER_YEAR = 52
VOL_DAYS = 252
DAYS_PER_MONTH = 21
SEED = 20261203
PRICE_COLS = ["open", "high", "low", "close"]
EULER_GAMMA = 0.5772156649015329
# Paper, Table 1 Panel B (pooled 20 countries, 1980-2016; monthly bond excess return, %; annual SR)
PAPER_PANEL_B = {
    "bond+ equity-": {"index_months": 1856, "mean_pct": 0.31, "sharpe": 0.29},
    "bond- equity+": {"index_months": 1357, "mean_pct": -0.07, "sharpe": -0.09},
    "bond+ equity+": {"index_months": 2980, "mean_pct": 0.20, "sharpe": 0.24},
    "bond- equity-": {"index_months": 711, "mean_pct": 0.36, "sharpe": 0.32},
}


# ---------------------------------------------------------------- data: marks and chains


def prepare(bars: pd.DataFrame) -> pd.DataFrame:
    """Add the New York minute of day (``mod``) and New York date of each bar (time only)."""
    ny = bars["ts"].dt.tz_convert(NY)
    return bars.assign(mod=ny.dt.hour * 60 + ny.dt.minute, ny_date=ny.dt.date)


def mark_time(sessions: pd.Series, minute: int) -> pd.Series:
    """UTC timestamp of ``minute`` (NY minute of day) on each session date."""
    base = pd.to_datetime(sessions.astype(str)) + pd.to_timedelta(minute, unit="min")
    return base.dt.tz_localize(NY).dt.tz_convert("UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class Chain:
    """Ratio-adjusted log-price index of one root at its marks.

    ``marks``: one row per (session_date, kind) with kind ``sig`` (14:55) or ``fill`` (15:00): UTC
    time ``t``, active ``contract``, raw ``logp`` and adjusted ``lx`` (differences of ``lx`` are
    chained within-contract log returns). ``rolls``: time ``t`` from which the new contract is
    active, ``old``, ``new``, ``logp_old``, ``logp_new`` (the linking prices), ``gap_h`` (hours
    between the two linking prices; 0 for rates).
    """

    root: str
    marks: pd.DataFrame
    rolls: pd.DataFrame

    def roll_times(self) -> npt.NDArray[np.int64]:
        """Roll times as int64 nanoseconds (UTC), sorted."""
        return self.rolls["t"].astype("int64").to_numpy()


def _adjust(contracts: list[str], rolls: pd.DataFrame) -> Arr:
    """Log adjustment of each chain position (symbols repeat across decades: index by position)."""
    steps = (rolls["logp_old"] - rolls["logp_new"]).to_numpy()
    if len(contracts) != len(steps) + 1:
        msg = "rolls and contracts disagree"
        raise ValueError(msg)
    if any(a == b for a, b in itertools.pairwise(contracts)):
        msg = "a roll does not change the contract"
        raise ValueError(msg)
    return np.concatenate([[0.0], np.cumsum(steps)])


def rates_chain(bars: pd.DataFrame, root: str) -> Chain:
    """Chain of a rates root: front contract, rolled at the last common 15:00 mark before a switch.

    Args:
        bars: ``prepare``-d 1-minute bars (front and second contract) of ``root``.
        root: CME root (``ZF``, ``ZN``).

    Returns:
        The root's ``Chain``. Prices at a mark use only that bar (no later data).
    """
    sub = bars.loc[bars["mod"].isin([SIG_BAR, FILL_BAR])]
    if not (sub["ny_date"] == sub["session_date"]).all():
        msg = f"{root}: a 14:54 or 15:00 bar falls outside its session date"
        raise ValueError(msg)
    if sub.duplicated(["session_date", "symbol", "mod"]).any():
        msg = f"{root}: duplicate bars"
        raise ValueError(msg)
    sig = sub.loc[sub["mod"] == SIG_BAR, ["session_date", "symbol", "close"]]
    fill = sub.loc[sub["mod"] == FILL_BAR, ["session_date", "symbol", "open"]]
    px = pd.concat(
        [
            sig.rename(columns={"close": "price"}).assign(kind="sig"),
            fill.rename(columns={"open": "price"}).assign(kind="fill"),
        ]
    )
    fronts = bars.loc[bars["is_front"]].groupby("session_date")["symbol"].unique()
    if (fronts.map(len) != 1).any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    front = fronts.map(lambda v: str(v[0])).sort_index()
    fills = set(zip(fill["session_date"], fill["symbol"], strict=True))
    sessions = list(front.index)
    rows = []
    prev_roll = -1
    for i in range(1, len(sessions)):
        old, new = front.iloc[i - 1], front.iloc[i]
        if old == new:
            continue
        j = i - 1
        while j > prev_roll and not {(sessions[j], old), (sessions[j], new)} <= fills:
            j -= 1
        if j <= prev_roll or i - j > 5:
            msg = f"{root}: no common 15:00 mark before the switch on {sessions[i]}"
            raise ValueError(msg)
        prev_roll = j
        rows.append({"session_date": sessions[j], "switch": sessions[i], "old": old, "new": new})
    rolls = pd.DataFrame(rows)
    fpx = fill.set_index(["session_date", "symbol"])["open"]
    rolls = rolls.assign(
        t=mark_time(rolls["session_date"], FILL_BAR),
        logp_old=np.log(
            fpx.loc[list(zip(rolls["session_date"], rolls["old"], strict=True))]
        ).to_numpy(),
        logp_new=np.log(
            fpx.loc[list(zip(rolls["session_date"], rolls["new"], strict=True))]
        ).to_numpy(),
        gap_h=0.0,
    )
    contracts = [front.iloc[0], *rolls["new"].tolist()]
    if rolls["old"].tolist() != contracts[:-1]:
        msg = f"{root}: rolls do not form one chain"
        raise ValueError(msg)
    grid = pd.DataFrame(
        [(s, k, m) for s in sessions for k, m in (("sig", SIG_MARK), ("fill", FILL_BAR))],
        columns=["session_date", "kind", "minute"],
    )
    grid["t"] = pd.concat(
        [mark_time(g["session_date"], m) for m, g in grid.groupby("minute", sort=False)]
    ).sort_index()
    k = np.searchsorted(rolls["t"].astype("int64").to_numpy(), grid["t"].astype("int64"), "right")
    grid["contract"] = np.asarray(contracts, dtype=object)[k]
    grid["ci"] = k
    marks = grid.merge(
        px.rename(columns={"symbol": "contract"}), on=["session_date", "contract", "kind"]
    )
    adj = _adjust(contracts, rolls)
    logp = np.log(marks["price"].to_numpy())
    marks = marks.assign(logp=logp, lx=logp + adj[marks["ci"].to_numpy()])
    marks = marks.drop(columns=["price", "minute"]).sort_values("t", ignore_index=True)
    return Chain(root=root, marks=marks, rolls=rolls)


def es_chain(bars: pd.DataFrame) -> Chain:
    """Chain of ES at its 14:55 signal marks; contract changes linked last close to first open.

    Args:
        bars: ``prepare``-d ES 1-minute bars (one contract a session, 07:00-16:00 New York).

    Returns:
        The ES ``Chain`` (kind ``sig`` only).
    """
    if bars.drop_duplicates(["session_date", "symbol"])["session_date"].duplicated().any():
        msg = "ES: more than one contract in a session"
        raise ValueError(msg)
    ordered = bars.sort_values("ts")
    per = ordered.groupby("session_date").agg(
        symbol=("symbol", "first"),
        first_ts=("ts", "first"),
        first_open=("open", "first"),
        last_ts=("ts", "last"),
        last_close=("close", "last"),
    )
    per = per.sort_index()
    change = per["symbol"] != per["symbol"].shift()
    change.iloc[0] = False
    prev = per.shift()
    sw = per.loc[change]
    pv = prev.loc[change]
    rolls = pd.DataFrame(
        {
            "session_date": sw.index,
            "t": sw["first_ts"].to_numpy(),
            "old": pv["symbol"].to_numpy(),
            "new": sw["symbol"].to_numpy(),
            "logp_old": np.log(pv["last_close"].to_numpy(dtype=float)),
            "logp_new": np.log(sw["first_open"].to_numpy(dtype=float)),
            "gap_h": (
                (sw["first_ts"] - (pv["last_ts"] + pd.Timedelta(minutes=1))).dt.total_seconds()
                / 3600.0
            ).to_numpy(),
        }
    )
    contracts = [str(per["symbol"].iloc[0]), *rolls["new"].tolist()]
    sig = ordered.loc[ordered["mod"] == SIG_BAR, ["session_date", "symbol", "close", "ny_date"]]
    if not (sig["ny_date"] == sig["session_date"]).all() or sig["session_date"].duplicated().any():
        msg = "ES: bad 14:54 bars"
        raise ValueError(msg)
    adj = _adjust(contracts, rolls)
    ci = np.cumsum(change.to_numpy()).astype(np.int64)
    ci_sig = pd.Series(ci, index=per.index).loc[sig["session_date"]].to_numpy()
    logp = np.log(sig["close"].to_numpy())
    marks = pd.DataFrame(
        {
            "session_date": sig["session_date"].to_numpy(),
            "kind": "sig",
            "t": mark_time(sig["session_date"], SIG_MARK).to_numpy(),
            "contract": sig["symbol"].to_numpy(),
            "ci": ci_sig,
            "logp": logp,
            "lx": logp + adj[ci_sig],
        }
    )
    return Chain(root="ES", marks=marks.sort_values("t", ignore_index=True), rolls=rolls)


# ---------------------------------------------------------------- decisions


def calendar(x: Chain, es: Chain, freq: str) -> pd.DataFrame:
    """Decision sessions: the last session of each month (``M``) or week (``W``) with all marks.

    A session qualifies when ``x`` has its 14:55 and 15:00 marks and ES its 14:55 mark (early
    closes and data gaps fall back to the previous qualifying session). Each hold ends at the next
    decision's 15:00 mark; the last row (the extract's final, incomplete period) only supplies the
    end of the previous hold and is dropped.

    Returns:
        Columns ``period``, ``session_date``, ``t_sig``, ``t_fill``, ``t_end``, ``lx_sig``,
        ``lx_es``, ``lx_fill``, ``lx_end``, ``logp_fill``.
    """
    if x.marks.duplicated(["session_date", "kind"]).any():
        msg = f"{x.root}: duplicate marks"
        raise ValueError(msg)
    xs = x.marks.pivot_table(
        index="session_date", columns="kind", values=["lx", "t", "logp"], aggfunc="first"
    )
    es_lx = es.marks.set_index("session_date")["lx"]
    ok = xs.dropna().index.intersection(es_lx.index)
    days = pd.Series(pd.to_datetime(pd.Index(ok).astype(str)), index=ok).sort_index()
    per = days.dt.to_period(freq)
    last = days.groupby(per).idxmax()
    sess = list(last.to_numpy())
    dec = pd.DataFrame(
        {
            "period": last.index.astype(str),
            "session_date": sess,
            "t_sig": xs.loc[sess, ("t", "sig")].to_numpy(),
            "t_fill": xs.loc[sess, ("t", "fill")].to_numpy(),
            "lx_sig": xs.loc[sess, ("lx", "sig")].to_numpy(dtype=float),
            "lx_es": es_lx.loc[sess].to_numpy(dtype=float),
            "lx_fill": xs.loc[sess, ("lx", "fill")].to_numpy(dtype=float),
            "logp_fill": xs.loc[sess, ("logp", "fill")].to_numpy(dtype=float),
        }
    )
    dec = dec.assign(t_end=dec["t_fill"].shift(-1), lx_end=dec["lx_fill"].shift(-1))
    pidx = pd.PeriodIndex(last.index)
    if not (np.diff(pidx.asi8) == 1).all():
        msg = f"{x.root}: a {freq} period has no decision session"
        raise ValueError(msg)
    return dec.iloc[:-1].reset_index(drop=True)


def hold_returns(dec: pd.DataFrame, x: Chain) -> Arr:
    """Price return of each hold (fill to next fill), chained piece by piece inside each contract.

    Recomputes every hold from raw linking prices and asserts it equals the adjusted-index return.
    """
    by_idx = np.exp(dec["lx_end"].to_numpy() - dec["lx_fill"].to_numpy()) - 1.0
    marks = x.marks.loc[x.marks["kind"] == "fill"].set_index("t")
    rt = x.rolls["t"]
    out = np.empty(len(dec))
    for i, (t0, t1) in enumerate(zip(dec["t_fill"], dec["t_end"], strict=True)):
        start = marks.loc[t0]
        cur, logp0, growth = int(start["ci"]), float(start["logp"]), 1.0
        inside = x.rolls.loc[(rt > t0) & (rt <= t1)]
        for j, lo, ln in zip(inside.index, inside["logp_old"], inside["logp_new"], strict=True):
            if j != cur:  # roll j links chain position j to j + 1
                msg = f"{x.root}: roll chain broken at roll {j}"
                raise AssertionError(msg)
            growth *= math.exp(float(lo) - logp0)
            cur, logp0 = j + 1, float(ln)
        end = marks.loc[t1]
        if int(end["ci"]) != cur:
            msg = f"{x.root}: hold {t0}..{t1} would cross a roll"
            raise AssertionError(msg)
        out[i] = growth * math.exp(float(end["logp"]) - logp0) - 1.0
    if not np.allclose(out, by_idx, rtol=0, atol=1e-12):
        msg = f"{x.root}: piecewise and index returns differ"
        raise AssertionError(msg)
    return out


def momentum_sign(lx: Arr, k: int, skip: int = 0) -> Arr:
    """Sign of the k-period return to period ``i - skip`` (NaN until ``k`` periods exist)."""
    out = np.full(len(lx), np.nan)
    n = len(lx)
    out[k:] = np.sign(lx[k - skip : n - skip] - lx[: n - k])
    return out


def rule_h1(sx: Arr, se: Arr) -> Arr:
    """The paper's bond leg: long if own > 0 and equity < 0, short in the mirror, else flat."""
    w = np.where((sx > 0) & (se < 0), 1.0, np.where((sx < 0) & (se > 0), -1.0, 0.0))
    return np.where(np.isfinite(sx) & np.isfinite(se), w, np.nan)


def rule_h1b(se: Arr) -> Arr:
    """Equity only: long if equity < 0, short if equity > 0."""
    return -se


def rule_h1c(se: Arr) -> Arr:
    """Long only: long if equity < 0, flat otherwise."""
    return np.where(np.isfinite(se), (se < 0).astype(float), np.nan)


def rule_tsmom(sx: Arr) -> Arr:
    """Own-bond time-series momentum: long if own > 0, short otherwise."""
    return np.where(np.isfinite(sx), np.where(sx > 0, 1.0, -1.0), np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class Costs:
    """Per-order costs in bp of yield at USD 3k DV01 (desk) and the stress model's inputs."""

    desk_order_bp: dict[str, float]

    @staticmethod
    def stress_order_bp(root: str, logp: Arr) -> Arr:
        """Half of (one tick + USD 2.50) per contract over one contract's DV01 (fixed duration)."""
        dv01_usd = 0.1 * np.exp(logp) * DURATION[root]  # USD 1000 per point x price x D x 1e-4
        return (TICK_USD[root] + FEE_USD_RT) / 2.0 / dv01_usd


def backtest(dec: pd.DataFrame, w: Arr, x: Chain, costs: Costs) -> pd.DataFrame:
    """Monthly (or weekly) P&L of positions ``w`` (DV01 units of USD 3k) held fill to next fill.

    Orders: per contract traded, |change| in one contract, |old| + |new| across a roll at the fill,
    2|w| for each roll strictly inside a hold. Gross bp = w x return x 1e4 / duration.

    Returns:
        Per decision: ``w``, ``ret``, ``gross_bp``, ``orders``, ``net_bp``, ``stress_bp``.
    """
    if not np.isfinite(w).all():
        msg = "positions must be finite inside the evaluated range"
        raise ValueError(msg)
    root = x.root
    dur = DURATION[root]
    ret = hold_returns(dec, x)
    rt = x.roll_times()
    t0 = dec["t_fill"].astype("int64").to_numpy()
    t1 = dec["t_end"].astype("int64").to_numpy()
    before = np.searchsorted(rt, t0, "left")
    at = np.searchsorted(rt, t0, "right")
    w_prev = np.concatenate([[0.0], w[:-1]])
    entry = np.where(before == at, np.abs(w - w_prev), np.abs(w_prev) + np.abs(w))
    n_inside = np.searchsorted(rt, t1, "left") - at
    roll_orders = 2.0 * np.abs(w) * n_inside
    orders = entry + roll_orders
    desk = orders * costs.desk_order_bp[root]
    # stress: entry at the fill price; inside rolls at the roll's new-contract price
    stress = entry * Costs.stress_order_bp(root, dec["logp_fill"].to_numpy())
    roll_stress = Costs.stress_order_bp(root, x.rolls["logp_new"].to_numpy())
    for i in np.flatnonzero(n_inside > 0):
        stress[i] += 2.0 * abs(w[i]) * roll_stress[at[i] : at[i] + n_inside[i]].sum()
    gross = w * ret * 1e4 / dur
    return pd.DataFrame(
        {
            "period": dec["period"].to_numpy(),
            "session_date": dec["session_date"].to_numpy(),
            "w": w,
            "ret": ret,
            "gross_bp": gross,
            "orders": orders,
            "net_bp": gross - desk,
            "stress_bp": gross - stress,
        }
    )


# ---------------------------------------------------------------- statistics


def nw_lag(n: int) -> int:
    """Newey-West lag of the pre-registration: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: Arr) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 3 observations or zero variance."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    lag = nw_lag(n)
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def _r(v: float, nd: int = 4) -> float | None:
    return None if not math.isfinite(v) else round(float(v), nd)


def concentration(net: Arr, dates: list[str]) -> dict[str, Any]:
    """Best and worst month, mean without each, leave-one-out NW t range."""
    i_best, i_worst = int(np.argmax(net)), int(np.argmin(net))
    loo = [nw_t(np.delete(net, j)) for j in range(len(net))]
    return {
        "best": {"period": dates[i_best], "net_bp": _r(net[i_best])},
        "worst": {"period": dates[i_worst], "net_bp": _r(net[i_worst])},
        "mean_without_best_bp": _r(float(np.delete(net, i_best).mean())),
        "mean_without_worst_bp": _r(float(np.delete(net, i_worst).mean())),
        "loo_nw_t_min": _r(min(loo)),
        "loo_nw_t_max": _r(max(loo)),
    }


def by_year(bt: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Per calendar year of the decision: months, active months, mean and sum of net bp."""
    years = bt["period"].str[:4]
    out: dict[str, dict[str, Any]] = {}
    for y, g in bt.groupby(years):
        out[str(y)] = {
            "months": len(g),
            "active": int((g["w"] != 0).sum()),
            "mean_gross_bp": _r(float(g["gross_bp"].mean())),
            "mean_net_bp": _r(float(g["net_bp"].mean())),
            "sum_net_bp": _r(float(g["net_bp"].sum())),
        }
    return out


def summarize(bt: pd.DataFrame) -> dict[str, Any]:
    """Statistics of one window's monthly series (flat months count as zero P&L)."""
    net = bt["net_bp"].to_numpy()
    gross = bt["gross_bp"].to_numpy()
    stress = bt["stress_bp"].to_numpy()
    w = bt["w"].to_numpy()
    active = w != 0
    sd = float(net.std(ddof=1))
    mean = float(net.mean())
    changes = int((np.diff(np.concatenate([[0.0], w])) != 0).sum())
    return {
        "months": len(bt),
        "first": str(bt["period"].iloc[0]),
        "last": str(bt["period"].iloc[-1]),
        "active": int(active.sum()),
        "long": int((w > 0).sum()),
        "short": int((w < 0).sum()),
        "flat": int((~active).sum()),
        "position_changes_incl_initial_entry": changes,
        "orders": _r(float(bt["orders"].sum())),
        "gross": {"mean_bp": _r(float(gross.mean())), "nw_t": _r(nw_t(gross))},
        "net": {
            "mean_bp": _r(mean),
            "nw_t": _r(nw_t(net)),
            "sharpe_annual": _r(mean / sd * math.sqrt(12) if sd > 0 else math.nan),
            "hit_rate_active": _r(float((net[active] > 0).mean()) if active.any() else math.nan),
            "mean_active_bp": _r(float(net[active].mean()) if active.any() else math.nan),
            "usd_per_month": _r(mean * 1000 * DECISION_K, 0),
            "usd_per_day": _r(mean * 1000 * DECISION_K / DAYS_PER_MONTH, 1),
        },
        "stress": {"mean_bp": _r(float(stress.mean())), "nw_t": _r(nw_t(stress))},
        "concentration": concentration(net, bt["period"].astype(str).tolist()),
        "by_year": by_year(bt),
    }


def window_of(d: date) -> str:
    """``development``, ``validation`` or ``outside`` by decision date."""
    if d <= DEV_END:
        return "development"
    if VAL_START <= d <= VAL_END:
        return "validation"
    return "outside"


def psr(sr: float, n: int, skew: float, kurt: float, sr_star: float) -> float:
    """Probabilistic Sharpe ratio (Bailey and Lopez de Prado 2012), per-period inputs."""
    den = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if n < 2 or den <= 0:
        return math.nan
    return float(sps.norm.cdf((sr - sr_star) * math.sqrt(n - 1) / math.sqrt(den)))


def deflated_sharpe(series: dict[str, Arr]) -> dict[str, Any]:
    """Deflated Sharpe ratio of each trial against the expected best of ``len(series)`` trials."""
    srs = {k: float(v.mean() / v.std(ddof=1)) for k, v in series.items()}
    n_trials = len(series)
    sd = float(np.std(list(srs.values()), ddof=1))
    q1 = sps.norm.ppf(1 - 1 / n_trials)
    q2 = sps.norm.ppf(1 - 1 / (n_trials * math.e))
    sr0 = sd * ((1 - EULER_GAMMA) * q1 + EULER_GAMMA * q2)
    out: dict[str, Any] = {
        "n_trials": n_trials,
        "sd_of_monthly_sharpe_across_trials": _r(sd),
        "sr0_monthly": _r(sr0),
    }
    for k, v in series.items():
        skew = float(sps.skew(v))
        kurt = float(sps.kurtosis(v, fisher=False))
        out[k] = {
            "sharpe_monthly": _r(srs[k]),
            "psr_vs_0": _r(psr(srs[k], len(v), skew, kurt, 0.0)),
            "dsr": _r(psr(srs[k], len(v), skew, kurt, sr0)),
        }
    return out


def holm(p: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    keys = sorted(p, key=lambda k: p[k])
    m = len(keys)
    out: dict[str, float] = {}
    running = 0.0
    for j, k in enumerate(keys):
        running = max(running, min(1.0, (m - j) * p[k]))
        out[k] = running
    return out


# ---------------------------------------------------------------- the study


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Chains and decision calendars built from the (possibly corrupted) bars."""

    zf: Chain
    zn: Chain
    es: Chain
    m_zf: pd.DataFrame
    m_zn: pd.DataFrame
    w_zf: pd.DataFrame
    vol_zf: Arr  # trailing 12-month volatility (bp/month) at each monthly ZF decision


def trailing_vol(x: Chain, dec: pd.DataFrame) -> Arr:
    """Trailing 252-session volatility of daily 14:55-to-14:55 returns, bp of yield per month."""
    sig = x.marks.loc[x.marks["kind"] == "sig"].sort_values("t")
    d_bp = np.diff(sig["lx"].to_numpy()) * 1e4 / DURATION[x.root]
    ends = sig["session_date"].to_numpy()[1:]
    pos = np.searchsorted(ends, dec["session_date"].to_numpy(), "right")
    out = np.full(len(dec), np.nan)
    for i, p in enumerate(pos):
        if p >= VOL_DAYS:
            out[i] = float(d_bp[p - VOL_DAYS : p].std(ddof=1)) * math.sqrt(DAYS_PER_MONTH)
    return out


def build(bars: dict[str, pd.DataFrame], *, bridge_es: bool = False) -> Market:
    """Chains, monthly and weekly calendars, and trailing volatility from prepared bars.

    ``bridge_es`` (diagnostic only, never a decision input): ES signals from raw prices, so the
    old-close-to-new-open link at each ES contract change (overnight move plus calendar spread) is
    kept instead of dropped. This crosses contracts on purpose, to bound the lost-gap effect.
    """
    zf = rates_chain(bars["ZF"], "ZF")
    zn = rates_chain(bars["ZN"], "ZN")
    es = es_chain(bars["ES"])
    if bridge_es:
        es = Chain(root="ES", marks=es.marks.assign(lx=es.marks["logp"]), rolls=es.rolls)
    m_zf = calendar(zf, es, "M")
    return Market(
        zf=zf,
        zn=zn,
        es=es,
        m_zf=m_zf,
        m_zn=calendar(zn, es, "M"),
        w_zf=calendar(zf, es, "W"),
        vol_zf=trailing_vol(zf, m_zf),
    )


def positions(mk: Market) -> dict[str, pd.DataFrame]:
    """Positions of every rule at its decisions: frames with ``t_sig`` and ``w`` (NaN = no signal).

    Uses only ``lx_sig`` / ``lx_es`` (14:55 marks) and the trailing volatility (14:55 marks).
    """
    m, n = mk.m_zf, mk.m_zn
    sx = {k: momentum_sign(m["lx_sig"].to_numpy(), k) for k in (1, 3, 6, 9, 12, 24)}
    se = {k: momentum_sign(m["lx_es"].to_numpy(), k) for k in (1, 3, 6, 9, 12, 24)}
    h1 = rule_h1(sx[12], se[12])
    vol = mk.vol_zf
    first = int(np.flatnonzero(pd.PeriodIndex(m["period"], freq="M") == FIRST_DECISION)[0])
    med = np.full(len(vol), np.nan)
    for i in range(first, len(vol)):
        med[i] = float(np.median(vol[first : i + 1]))
    scale = np.minimum(1.0, med / vol)
    wk = mk.w_zf
    rules: dict[str, tuple[pd.DataFrame, Arr]] = {
        "H1": (m, h1),
        "H1b": (m, rule_h1b(se[12])),
        "H1c": (m, rule_h1c(se[12])),
        "TSMOM": (m, rule_tsmom(sx[12])),
        "BUY_HOLD": (m, np.ones(len(m))),
        "S01_lookback1": (m, rule_h1(sx[1], se[1])),
        "S02_lookback3": (m, rule_h1(sx[3], se[3])),
        "S03_lookback6": (m, rule_h1(sx[6], se[6])),
        "S04_lookback9": (m, rule_h1(sx[9], se[9])),
        "S05_lookback24": (m, rule_h1(sx[24], se[24])),
        "S06_ZN": (
            n,
            rule_h1(
                momentum_sign(n["lx_sig"].to_numpy(), LOOKBACK),
                momentum_sign(n["lx_es"].to_numpy(), LOOKBACK),
            ),
        ),
        "S07_12minus1": (
            m,
            rule_h1(
                momentum_sign(m["lx_sig"].to_numpy(), LOOKBACK, 1),
                momentum_sign(m["lx_es"].to_numpy(), LOOKBACK, 1),
            ),
        ),
        "S08_weekly": (
            wk,
            rule_h1(
                momentum_sign(wk["lx_sig"].to_numpy(), WEEKS_PER_YEAR),
                momentum_sign(wk["lx_es"].to_numpy(), WEEKS_PER_YEAR),
            ),
        ),
        "S09_volscaled": (m, h1 * scale),
        "S10_H1b_es3": (m, rule_h1b(se[3])),
    }
    return {
        k: pd.DataFrame(
            {"t_sig": d["t_sig"].to_numpy(), "session_date": d["session_date"].to_numpy(), "w": w}
        )
        for k, (d, w) in rules.items()
    }


SECONDARY = [
    "S01_lookback1",
    "S02_lookback3",
    "S03_lookback6",
    "S04_lookback9",
    "S05_lookback24",
    "S06_ZN",
    "S07_12minus1",
    "S08_weekly",
    "S09_volscaled",
    "S10_H1b_es3",
]


def run_rule(
    name: str, mk: Market, pos: dict[str, pd.DataFrame], costs: Costs, *, dev_only: bool
) -> pd.DataFrame:
    """Backtest one rule from its first decision with a signal at or after 2011-06; monthly rows."""
    w = pos[name]["w"].to_numpy()
    if name == "S08_weekly":
        return weekly_monthly(mk, w, costs, dev_only=dev_only)
    x, dec = (mk.zn, mk.m_zn) if name == "S06_ZN" else (mk.zf, mk.m_zf)
    per = pd.PeriodIndex(dec["period"], freq="M")
    keep = (per >= FIRST_DECISION) & np.isfinite(w)
    if dev_only:
        keep &= np.array([d <= DEV_END for d in dec["session_date"]])
    idx = np.flatnonzero(keep)
    if not (np.diff(idx) == 1).all():
        msg = f"{name}: evaluated decisions are not contiguous"
        raise ValueError(msg)
    sub = dec.iloc[idx].reset_index(drop=True)
    bt = backtest(sub, w[idx], x, costs)
    return bt.assign(window=[window_of(d) for d in bt["session_date"]])


def weekly_monthly(mk: Market, w: Arr, costs: Costs, *, dev_only: bool) -> pd.DataFrame:
    """Weekly H1 holds summed into the monthly hold periods of the ZF calendar (by start time).

    A weekly hold belongs to month m when its 15:00 fill lies in [fill of m, fill of m + 1).
    """
    m = mk.m_zf
    mt = m["t_fill"].astype("int64").to_numpy()
    wk = mk.w_zf
    bucket = np.searchsorted(mt, wk["t_fill"].astype("int64").to_numpy(), "right") - 1
    month_per = pd.PeriodIndex(m["period"], freq="M")
    month_dev = np.array([d <= DEV_END for d in m["session_date"]])
    inside = bucket >= 0
    keep = inside & np.isfinite(w)
    keep[inside] &= month_per[bucket[inside]] >= FIRST_DECISION
    if dev_only:
        keep[inside] &= month_dev[bucket[inside]]
    idx = np.flatnonzero(keep)
    if not (np.diff(idx) == 1).all():
        msg = "S08_weekly: evaluated weeks are not contiguous"
        raise ValueError(msg)
    sub = wk.iloc[idx].reset_index(drop=True)
    bt = backtest(sub, w[idx], mk.zf, costs)
    b = bucket[idx]
    bt = bt.assign(month=m["period"].to_numpy()[b], msess=m["session_date"].to_numpy()[b])
    agg = bt.groupby(["month", "msess"], as_index=False).agg(
        gross_bp=("gross_bp", "sum"),
        net_bp=("net_bp", "sum"),
        stress_bp=("stress_bp", "sum"),
        orders=("orders", "sum"),
        w=("w", lambda v: float(np.abs(v).mean())),
        weeks=("w", "size"),
    )
    agg = agg.rename(columns={"month": "period", "msess": "session_date"})
    return agg.assign(window=[window_of(d) for d in agg["session_date"]])


def regime_table(mk: Market, bt_h1: pd.DataFrame) -> dict[str, Any]:
    """Months and next-month ZF return in each (ZF 12m sign, ES 12m sign) regime, per window."""
    m = mk.m_zf
    sx = momentum_sign(m["lx_sig"].to_numpy(), LOOKBACK)
    se = momentum_sign(m["lx_es"].to_numpy(), LOOKBACK)
    frame = pd.DataFrame({"period": m["period"], "sx": sx, "se": se}).merge(
        bt_h1[["period", "ret", "window"]], on="period"
    )
    out: dict[str, Any] = {}
    for win, g in frame.groupby("window"):
        cells: dict[str, Any] = {}
        for bs, es_ in ((1, -1), (-1, 1), (1, 1), (-1, -1)):
            c = g.loc[(g["sx"] == bs) & (g["se"] == es_), "ret"].to_numpy()
            key = f"bond{'+' if bs > 0 else '-'} equity{'+' if es_ > 0 else '-'}"
            sd = float(c.std(ddof=1)) if len(c) > 1 else math.nan
            cells[key] = {
                "months": len(c),
                "mean_ret_pct": _r(float(c.mean()) * 100 if len(c) else math.nan),
                "mean_long_zf_bp": _r(
                    float(c.mean()) * 1e4 / DURATION["ZF"] if len(c) else math.nan
                ),
                "sharpe_annual": _r(float(c.mean()) / sd * math.sqrt(12) if sd > 0 else math.nan),
                "nw_t": _r(nw_t(c * 1e4 / DURATION["ZF"]) if len(c) >= 10 else math.nan),
            }
        out[str(win)] = cells
    return out


def kill(stats: dict[str, Any]) -> dict[str, Any]:
    """Kill criteria 1 and 2 of the pre-registration (section 7) from per-window statistics."""
    d, v = stats["development"]["net"], stats["validation"]["net"]
    dev_pass = d["mean_bp"] > 0 and d["nw_t"] >= 1.5
    val_pass = v["mean_bp"] > 0
    if not dev_pass:
        verdict = "reject (development: mean net <= 0 or NW t < 1.5)"
    elif not val_pass:
        verdict = "reject (validation: mean net <= 0)"
    else:
        verdict = "passes development and validation: holdout to be run once by Claude"
    return {
        "1_development": {
            "mean_net_bp": d["mean_bp"],
            "nw_t": d["nw_t"],
            "rule": "reject if mean net <= 0 or NW t < 1.5",
            "pass": dev_pass,
        },
        "2_validation": {
            "mean_net_bp": v["mean_bp"],
            "rule": "reject if mean net <= 0",
            "pass": val_pass,
            "binding": dev_pass,
        },
        "3_holdout": "not run (no holdout data in the extract; Claude runs it once if 1-2 pass)",
        "verdict": verdict,
    }


def corrupt(bars: dict[str, pd.DataFrame], cut: pd.Timestamp, seed: int) -> dict[str, pd.DataFrame]:
    """Copies of the bars with every price of a bar starting at or after ``cut`` scrambled."""
    rng = np.random.default_rng(seed)
    out = {}
    for k, b in bars.items():
        after = (b["ts"] >= cut).to_numpy()
        noise = rng.uniform(0.5, 2.0, size=(int(after.sum()), 1))
        vals = b[PRICE_COLS].to_numpy(copy=True)
        vals[after] *= noise
        out[k] = b.assign(**{c: vals[:, j] for j, c in enumerate(PRICE_COLS)})
    return out


def causality_check(
    bars: dict[str, pd.DataFrame], clean: dict[str, pd.DataFrame], cuts: list[pd.Timestamp]
) -> dict[str, Any]:
    """Scramble every price after each 14:55 signal mark; every signal up to it must not move.

    Also a positive control: scrambling from 14:50 (the 14:54 bar included) must move some signal.
    """
    checked = 0
    for i, cut in enumerate(cuts):
        pos = positions(build(corrupt(bars, cut, SEED + i)))
        for k, frame in clean.items():
            mask = (frame["t_sig"] <= cut).to_numpy()
            a, b = frame["w"].to_numpy()[mask], pos[k]["w"].to_numpy()[mask]
            if not np.array_equal(a, b, equal_nan=True):
                msg = f"causality: {k} changed at or before {cut}"
                raise AssertionError(msg)
            checked += int(mask.sum())
    moved = 0
    for i, cut in enumerate(cuts[::10]):
        pos = positions(build(corrupt(bars, cut - pd.Timedelta(minutes=5), SEED - i)))
        hit = any(
            not np.array_equal(
                f["w"].to_numpy()[(f["t_sig"] <= cut).to_numpy()],
                pos[k]["w"].to_numpy()[(f["t_sig"] <= cut).to_numpy()],
                equal_nan=True,
            )
            for k, f in clean.items()
        )
        moved += int(hit)
    return {
        "cutoffs": len(cuts),
        "signal_values_compared": checked,
        "all_unchanged": True,
        "positive_control_cutoffs": len(cuts[::10]),
        "positive_control_cutoffs_where_a_signal_moved": moved,
    }


def data_notes(mk: Market, sessions: pd.DataFrame) -> dict[str, Any]:
    """Decision-session substitutions, roll fallbacks and ES chain gaps."""
    s = sessions.assign(m=pd.to_datetime(sessions["session_date"].astype(str)).dt.to_period("M"))
    last = s.groupby("m")["session_date"].max()
    subs = []
    for root, dec in (("ZF", mk.m_zf), ("ZN", mk.m_zn)):
        for p, d in zip(dec["period"], dec["session_date"], strict=True):
            cal = last.loc[pd.Period(p, "M")]
            if cal != d:
                subs.append({"root": root, "period": p, "calendar_last": str(cal), "used": str(d)})
    rolls = {}
    for x in (mk.zf, mk.zn):
        r = x.rolls
        late = r.loc[
            [
                sessions["session_date"].tolist().index(sw)
                - sessions["session_date"].tolist().index(sd)
                > 1
                for sd, sw in zip(r["session_date"], r["switch"], strict=True)
            ]
        ]
        rolls[x.root] = {
            "n_rolls": len(r),
            "rolled_earlier_than_the_session_before_the_switch": [
                {"switch": str(a), "rolled": str(b)}
                for a, b in zip(late["switch"], late["session_date"], strict=True)
            ],
        }
    er = mk.es.rolls
    link = np.expm1(er["logp_new"] - er["logp_old"]) * 100
    return {
        "decision_session_substitutions": subs,
        "rolls": rolls,
        "es_contract_changes": len(er),
        "es_link_gap_hours": {
            "min": _r(float(er["gap_h"].min()), 2),
            "median": _r(float(er["gap_h"].median()), 2),
            "max": _r(float(er["gap_h"].max()), 2),
        },
        "es_dropped_link_pct_sd": _r(float(link.std(ddof=1)), 3),
        "es_dropped_links_over_1pct": [
            {"session": str(d), "link_pct": _r(float(v), 2)}
            for d, v in zip(er["session_date"], link, strict=True)
            if abs(v) > 1
        ],
    }


def monthly_table(bts: dict[str, pd.DataFrame], mk: Market) -> list[dict[str, Any]]:
    """Per-month rows: dates, signal signs, positions and derived returns (no prices)."""
    m = mk.m_zf
    sx = momentum_sign(m["lx_sig"].to_numpy(), LOOKBACK)
    se = momentum_sign(m["lx_es"].to_numpy(), LOOKBACK)
    lx, le = m["lx_sig"].to_numpy(), m["lx_es"].to_numpy()
    pad = np.full(LOOKBACK, np.nan)
    signs = pd.DataFrame(
        {
            "period": m["period"],
            "sign_zf12": sx,
            "sign_es12": se,
            "zf12_pct": np.concatenate([pad, np.expm1(lx[LOOKBACK:] - lx[:-LOOKBACK]) * 100]),
            "es12_pct": np.concatenate([pad, np.expm1(le[LOOKBACK:] - le[:-LOOKBACK]) * 100]),
        }
    )
    base = bts["H1"][["period", "session_date", "window", "ret"]].merge(signs, on="period")
    base = base.assign(zf_long_gross_bp=base["ret"] * 1e4 / DURATION["ZF"]).drop(columns="ret")
    for k in ("H1", "H1b", "H1c", "TSMOM"):
        b = bts[k][["period", "w", "net_bp"]].rename(
            columns={"w": f"{k}_w", "net_bp": f"{k}_net_bp"}
        )
        base = base.merge(b, on="period")
    base = base.assign(session_date=base["session_date"].astype(str))
    return [
        {k: (_r(v) if isinstance(v, float) else v) for k, v in row.items()}
        for row in base.to_dict(orient="records")
    ]


def main() -> None:
    """Run the study and write ``results.json``."""
    t_start = time.time()
    raw = {r: prepare(xmom1.bars_1m(r)) for r in ("ZF", "ZN")}
    raw["ES"] = prepare(xmom1.xbars_1m("ES"))
    table = desk_cost.load(xmom1.study_dir() / "desk_cost.toml")
    costs = Costs(desk_order_bp={r: table[r].order_cost_bp(DECISION_K) for r in ("ZF", "ZN")})
    mk = build(raw)
    pos = positions(mk)

    bts: dict[str, pd.DataFrame] = {}
    for name in ("H1", "H1b", "H1c", "TSMOM", "BUY_HOLD"):
        bts[name] = run_rule(name, mk, pos, costs, dev_only=False)
    for name in SECONDARY:
        bts[name] = run_rule(name, mk, pos, costs, dev_only=True)

    n_months = len(bts["H1"])
    by_win = bts["H1"].groupby("window").size().to_dict()
    exclusions: list[str] = []
    if by_win.get("outside", 0) or sum(by_win.values()) != n_months:
        msg = "H1 months outside the two windows"
        raise AssertionError(msg)
    stats: dict[str, dict[str, Any]] = {}
    for name in ("H1", "H1b", "H1c", "TSMOM", "BUY_HOLD"):
        stats[name] = {}
        for win, g in bts[name].groupby("window"):
            s = summarize(g.reset_index(drop=True))
            if s["months"] != s["active"] + s["flat"] + len(exclusions):
                msg = f"{name} {win}: months != active + flat + exclusions"
                raise AssertionError(msg)
            stats[name][str(win)] = s
    expected = {
        "development": len(pd.period_range(FIRST_DECISION, "2018-12", freq="M")),
        "validation": len(pd.period_range("2019-01", "2023-02", freq="M")),
    }
    for name in ("H1", "H1b", "H1c", "TSMOM", "BUY_HOLD"):
        for win, n_exp in expected.items():
            if stats[name][win]["months"] != n_exp:
                msg = f"{name} {win}: {stats[name][win]['months']} months, expected {n_exp}"
                raise AssertionError(msg)

    comparisons = compare(bts)
    secondary = secondary_family(bts)
    dsr = deflated_sharpe(
        {
            k: bts[k].loc[bts[k]["window"] == "development", "net_bp"].to_numpy()
            for k in ("H1", "H1b", "H1c", *SECONDARY)
        }
    )
    cuts = [pd.Timestamp(t) for t in bts["H1"].merge(mk.m_zf, on="period")["t_sig"]]
    t_chk = time.time()
    causal = causality_check(raw, pos, cuts)
    causal["seconds"] = round(time.time() - t_chk, 1)

    sens = es_link_sensitivity(raw, mk, costs)

    last = bts["H1"].iloc[-1]
    results: dict[str, Any] = {
        "study": "XMOM-1",
        "researcher": "claude",
        "preregistration": "research/signals/XMOM-1/README.md",
        "data": {
            "extract": xmom1.EXTRACT,
            "sessions": [str(mk.zf.marks["session_date"].min()), str(VAL_END)],
        },
        "conventions": {
            "size": "USD 3k DV01 per order when active; P&L in yield bp = return x 1e4 / duration",
            "duration": DURATION,
            "nw_lag": "max(floor(4 (T/100)^(2/9)), 2)",
            "windows_by_decision_date": {
                "development": ["2011-06", "2018-12"],
                "validation": ["2019-01", "2023-02"],
            },
            "short_last_month": {
                "period": str(last["period"]),
                "decision": str(last["session_date"]),
                "hold_ends": str(VAL_END),
            },
            "exclusions": exclusions,
            "costs": "desk all-in cost per order at USD 3k DV01 (parameters private, not shown); "
            "stress: one tick + USD 2.50 per contract per round trip at the fixed duration",
        },
        "hypotheses": {k: stats[k] for k in ("H1", "H1b", "H1c")},
        "kill_criteria": {k: kill(stats[k]) for k in ("H1", "H1b", "H1c")},
        "benchmarks": {"TSMOM": stats["TSMOM"], "BUY_HOLD": stats["BUY_HOLD"], **comparisons},
        "regime_table": regime_table(mk, bts["H1"]),
        "paper_table1_panelB": PAPER_PANEL_B,
        "secondary_family": secondary,
        "deflated_sharpe_development_net": dsr,
        "n_variants_evaluated": 1 + 2 + len(SECONDARY),
        "variants_evaluated": ["H1", "H1b", "H1c", *SECONDARY],
        "not_counted": ["TSMOM", "BUY_HOLD", "stress", "by_year", "regime_table"],
        "causality_check": causal,
        "data_notes": data_notes(mk, xmom1.sessions()),
        "es_link_sensitivity": sens,
        "monthly": monthly_table(bts, mk),
        "runtime_seconds": round(time.time() - t_start, 1),
    }
    OUT.write_text(json.dumps(results, indent=1, default=str) + "\n")
    report(results)


def es_link_sensitivity(raw: dict[str, pd.DataFrame], mk: Market, costs: Costs) -> dict[str, Any]:
    """Diagnostic (not a decision, not a counted variant): ES signals with contract links kept."""
    mk_b = build(raw, bridge_es=True)
    pos_b = positions(mk_b)
    se = momentum_sign(mk.m_zf["lx_es"].to_numpy(), LOOKBACK)
    se_b = momentum_sign(mk_b.m_zf["lx_es"].to_numpy(), LOOKBACK)
    per = pd.PeriodIndex(mk.m_zf["period"], freq="M")
    flips = [
        str(p)
        for p, a, b in zip(per, se, se_b, strict=True)
        if p >= FIRST_DECISION and np.isfinite(a) and a != b
    ]
    out: dict[str, Any] = {
        "note": "ES 12m return with the old-close-to-new-open links kept (crosses contracts; "
        "includes the calendar spread); signals only, P&L in the clean ZF chain",
        "es12_sign_flips": flips,
    }
    for name in ("H1", "H1b", "H1c"):
        bt = run_rule(name, mk_b, pos_b, costs, dev_only=False)
        out[name] = {
            str(win): {
                "mean_net_bp": _r(float(g["net_bp"].mean())),
                "nw_t": _r(nw_t(g["net_bp"].to_numpy())),
                "active": int((g["w"] != 0).sum()),
            }
            for win, g in bt.groupby("window")
        }
    return out


def compare(bts: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """H1 minus TSMOM per window, and correlations of each hypothesis's net with comparators."""
    out: dict[str, Any] = {"H1_minus_TSMOM": {}, "correlations": {}}
    for win in ("development", "validation"):
        sel = {k: bts[k].loc[bts[k]["window"] == win].set_index("period") for k in bts}
        diff = (sel["H1"]["net_bp"] - sel["TSMOM"]["net_bp"]).dropna().to_numpy()
        out["H1_minus_TSMOM"][win] = {
            "months": len(diff),
            "mean_net_bp": _r(float(diff.mean())),
            "nw_t": _r(nw_t(diff)),
        }
        dy = -sel["BUY_HOLD"]["ret"] * 1e4 / DURATION["ZF"]  # ZF-implied 5-year yield change, bp
        out["correlations"][win] = {
            k: {
                "with_TSMOM_net": _r(
                    float(np.corrcoef(sel[k]["net_bp"], sel["TSMOM"]["net_bp"])[0, 1])
                ),
                "with_zf_implied_5y_yield_change": _r(
                    float(np.corrcoef(sel[k]["net_bp"], dy)[0, 1])
                ),
                "with_EOM1_monthly_trade": None,
            }
            for k in ("H1", "H1b", "H1c")
        }
    return out


def secondary_family(bts: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """The ten development-only secondary tests: net statistics, one-sided p, Holm."""
    rows: dict[str, Any] = {}
    p: dict[str, float] = {}
    for k in SECONDARY:
        g = bts[k].loc[bts[k]["window"] == "development"].reset_index(drop=True)
        net = g["net_bp"].to_numpy()
        t = nw_t(net)
        p[k] = float(sps.t.sf(t, df=len(net) - 1))
        sd = float(net.std(ddof=1))
        rows[k] = {
            "months": len(g),
            "first": str(g["period"].iloc[0]),
            "active": int((g["w"] != 0).sum()),
            "mean_gross_bp": _r(float(g["gross_bp"].mean())),
            "mean_net_bp": _r(float(net.mean())),
            "nw_t": _r(t),
            "sharpe_annual": _r(float(net.mean()) / sd * math.sqrt(12)),
            "mean_stress_bp": _r(float(g["stress_bp"].mean())),
            "p_one_sided": _r(p[k]),
            "concentration": concentration(net, g["period"].astype(str).tolist()),
        }
    for k, v in holm(p).items():
        rows[k]["p_holm"] = _r(v)
    return {
        "window": "development",
        "test": "one-sided, H0: mean monthly desk net <= 0; NW t vs Student t(T-1); Holm over 10",
        "tests": rows,
    }


def report(res: dict[str, Any]) -> None:
    """Print the headline lines (derived statistics only)."""
    for h in ("H1", "H1b", "H1c"):
        for win in ("development", "validation"):
            s = res["hypotheses"][h][win]
            n = s["net"]
            print(
                f"{h:4s} {win:11s} T={s['months']:3d} act={s['active']:3d} "
                f"gross={s['gross']['mean_bp']:+.3f} net={n['mean_bp']:+.3f} t={n['nw_t']:+.2f} "
                f"SR={n['sharpe_annual']:+.2f} stress={s['stress']['mean_bp']:+.3f} "
                f"USD/m={n['usd_per_month']:+.0f}"
            )
        print("  ", res["kill_criteria"][h]["verdict"])
    for k, v in res["secondary_family"]["tests"].items():
        print(f"{k:16s} net={v['mean_net_bp']:+.3f} t={v['nw_t']:+.2f} holm={v['p_holm']:.3f}")
    print("causality:", res["causality_check"])


if __name__ == "__main__":
    main()
