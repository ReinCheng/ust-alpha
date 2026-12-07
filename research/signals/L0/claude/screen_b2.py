"""L0 batch screen 2 (Claude): PEX-1 on the development-only extract ``l0b2``.

Card and rules: ``research/signals/L0/batch_2026-12-06b.md`` (rules inherited from
``batch_2026-12-06.md``); brief: ``research/briefs/l0_screen_b1.md`` read for batch 2.
Development sessions only (2010-06-07..2018-12-31).

Run: ``USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/L0/claude/screen_b2.py``.
Writes ``results_b2.json`` and ``trials_b2.jsonl`` next to this file: aggregates only, no per-row
price levels, no ledger on disk.

Units and timing. Bars are stamped at their UTC start; the 15:00 New York mark is the close of the
last bar starting in 14:00..14:59 of the session, per contract (PROCESS 2b, C1: the 14:59 bar, else
the last bar of that hour). ES is the front contract by volume; its monthly return chains its
session-to-session 15:00 returns within one contract, a contract change counting as a zero step
(skipped and counted). ZQ bars hold every listed contract: the traded contract is the outright for
calendar month m + 4, picked by symbol (``ZQ`` + month code + last digit of the year) and checked to
be a single instrument on the entry session; entry and exit marks are of that one instrument, so no
return spans two contracts. Yield bp of a long ZQ position = 100 x price change (the futures rate is
100 - price, so the rate change is -100 x price change and a long gains when it falls). Cost: the
extract's ``desk_cost.toml`` has no ZQ entry, so one tick of 0.25 bp of rate per order is used
(0.5 bp a round trip); a ZQ entry in the file would be used instead. Every position uses data up to
its entry mark only.
"""

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261206"
BATCH: Final = "l0b2"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DECISION_K: Final = 3.0  # USD k DV01 per order
ZQ_TICK_BP: Final = 0.25  # one ZQ tick (0.0025 of price) = 0.25 bp of rate, cost per order
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
# Validation windows for the expected-N MDE: the project's usual window (decides) and the batch
# file's "2019-2023" read as five full years (reported beside it).
VALIDATION_YEARS: Final[dict[str, float]] = {"2019-2022": 4.0, "2019-2023": 5.0}
DECISION_VALIDATION: Final = "2019-2022"
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
NW_LAG: Final = 1  # one-month holds, one trade per month at most: lag = hold length = 1
HORIZON: Final = 10  # impulse path: sessions 0..10 after the entry
Z95: Final = 1.959963984540054

# PEX-1
MIN_HISTORY: Final = 24  # prior month-end returns needed before a quintile is read
Q_LO: Final = 0.2
Q_HI: Final = 0.8
AHEAD: Final = 4  # traded contract: calendar month m + 4
MONTH_CODES: Final = "FGHJKMNQUVXZ"
OUTRIGHT: Final = r"ZQ[FGHJKMNQUVXZ]\d"

BAR_COLS: Final = ("ts", "session_date", "instrument_id", "close")
ZQ_COLS: Final = (*BAR_COLS, "symbol")
RULE_KEYS: Final = (
    "net_t_ge_2",
    "same_sign_2_of_3",
    "gross_ge_3x_round_trip",
    "validation_mde_le_dev_mean",
)


# ---------------------------------------------------------------------------------------------
# Marks and returns
# ---------------------------------------------------------------------------------------------


def _check(frame: pd.DataFrame, cols: Sequence[str], name: str) -> None:
    missing = [c for c in cols if c not in frame.columns]
    if missing:
        msg = f"{name}: missing columns {missing}"
        raise KeyError(msg)
    if frame.empty:
        msg = f"{name}: no rows"
        raise ValueError(msg)


def _hour_rows(bars: pd.DataFrame, hour: int) -> pd.DataFrame:
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    return bars.loc[(minute >= (hour - 1) * 60) & (minute < hour * 60)]


def marks(bars: pd.DataFrame, hour: int) -> pd.DataFrame:
    """Mark at New York ``hour``:00 of each session (one contract per session).

    Args:
        bars: 1-minute bars with ``ts`` (UTC bar start), ``session_date``, ``instrument_id``,
            ``close``.
        hour: New York hour of the mark (15 = the close of the last bar starting 14:00..14:59).

    Returns:
        One row per session with a mark: ``session_date`` (date), ``instrument_id``, ``price``;
        sorted by session.
    """
    _check(bars, BAR_COLS, "bars")
    last = _hour_rows(bars, hour).sort_values("ts").groupby("session_date", sort=True).tail(1)
    out = pd.DataFrame(
        {
            "session_date": pd.to_datetime(last["session_date"]).dt.date.to_numpy(),
            "instrument_id": last["instrument_id"].to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
        }
    )
    return out.sort_values("session_date").reset_index(drop=True)


def contract_marks(bars: pd.DataFrame, hour: int) -> pd.DataFrame:
    """Mark at New York ``hour``:00 of every outright ZQ contract on every session it trades.

    Args:
        bars: ZQ 1-minute bars of every listed contract (``symbol`` column; spreads ignored).
        hour: New York hour of the mark.

    Returns:
        One row per (session, instrument) with a bar in the hour before the mark:
        ``session_date``, ``instrument_id``, ``symbol``, ``price``.
    """
    _check(bars, ZQ_COLS, "zq_bars")
    out = bars.loc[bars["symbol"].astype(str).str.fullmatch(OUTRIGHT)]
    last = (
        _hour_rows(out, hour)
        .sort_values("ts")
        .groupby(["session_date", "instrument_id"], sort=True)
        .tail(1)
    )
    res = pd.DataFrame(
        {
            "session_date": pd.to_datetime(last["session_date"]).dt.date.to_numpy(),
            "instrument_id": last["instrument_id"].to_numpy(),
            "symbol": last["symbol"].astype(str).to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
        }
    )
    return res.sort_values(["session_date", "instrument_id"]).reset_index(drop=True)


def zq_symbol(year: int, month: int) -> str:
    """CME ZQ outright symbol of a contract month (single-digit year, as in the extract)."""
    return f"ZQ{MONTH_CODES[month - 1]}{year % 10}"


def month_ahead(d: date, ahead: int) -> tuple[int, int]:
    """(year, month) of the calendar month ``ahead`` months after ``d``'s month."""
    k = d.year * 12 + d.month - 1 + ahead
    return k // 12, k % 12 + 1


def month_end_returns(es_bars: pd.DataFrame) -> pd.DataFrame:
    """ES month-end 15:00 marks and the return since the previous month-end mark.

    A month's last session is its last session with an ES 15:00 mark (C1). The return chains the
    session-to-session 15:00 returns in between, each within one contract; a contract change is a
    zero step, counted in ``roll_zero_steps``. The return is NaN when the previous month-end is
    not the previous calendar month (the first month of the sample).

    Args:
        es_bars: ES 1-minute bars (front contract by volume).

    Returns:
        One row per calendar month: ``session_date`` (month's last marked session), ``period``
        (``pandas.Period``, monthly), ``ret`` (simple), ``roll_zero_steps``.
    """
    mk = marks(es_bars, 15)
    same = mk["instrument_id"].eq(mk["instrument_id"].shift(1))
    step = (mk["price"] / mk["price"].shift(1)).where(same, 1.0).fillna(1.0)
    growth = np.cumprod(step.to_numpy())
    roll = (~same & mk["instrument_id"].shift(1).notna()).astype(int).cumsum().to_numpy()
    period = pd.PeriodIndex(pd.to_datetime(mk["session_date"]), freq="M")
    last = pd.Series(np.arange(len(mk))).groupby(period.to_numpy()).max().to_numpy()
    per = period[last]
    g = growth[last]
    r = roll[last]
    mnum = np.asarray(per.year * 12 + per.month)
    contiguous = np.r_[False, np.diff(mnum) == 1]
    ret = np.where(contiguous, np.r_[np.nan, g[1:] / g[:-1] - 1.0], np.nan)
    rz = np.where(contiguous, np.r_[0, np.diff(r)], 0)
    return pd.DataFrame(
        {
            "session_date": mk["session_date"].to_numpy()[last],
            "period": per,
            "ret": ret,
            "roll_zero_steps": rz,
        }
    )


# ---------------------------------------------------------------------------------------------
# PEX-1: stress-conditioned policy-expectation errors in ZQ
# ---------------------------------------------------------------------------------------------


def quintile_flags(ret: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Expanding-window quintile flags of month-end returns, from prior months only.

    Month j is eligible when at least ``MIN_HISTORY`` finite returns precede it; it is bottom
    (top) when its return is at or below (at or above) the 20th (80th) percentile of those prior
    returns (numpy linear interpolation).

    Returns:
        (eligible, bottom, top) boolean arrays.
    """
    r = np.asarray(ret, dtype=float)
    n = len(r)
    elig = np.zeros(n, dtype=bool)
    lo = np.zeros(n, dtype=bool)
    hi = np.zeros(n, dtype=bool)
    for j in range(n):
        prior = r[:j][np.isfinite(r[:j])]
        if not math.isfinite(r[j]) or len(prior) < MIN_HISTORY:
            continue
        elig[j] = True
        lo[j] = r[j] <= np.quantile(prior, Q_LO)
        hi[j] = r[j] >= np.quantile(prior, Q_HI)
    return elig, lo, hi


def pex1_ledger(es_bars: pd.DataFrame, zq_bars: pd.DataFrame) -> pd.DataFrame:
    """PEX-1 month-end rows: signal, traded contract and the one-month ZQ hold (both sides' legs).

    For each month m whose ES return is eligible and whose next calendar month has a month-end
    mark: the ZQ contract for month m + 4 is entered at m's last-session 15:00 mark and exited at
    the next month's last-session 15:00 mark, same instrument. A missing entry mark skips the
    month (counted); a missing exit mark falls back to that instrument's last 15:00 mark in
    between (C1, counted), else the month is skipped.

    Args:
        es_bars: ES 1-minute bars (front contract by volume).
        zq_bars: ZQ 1-minute bars of every listed contract.

    Returns:
        One row per eligible month: ``session_date``, ``exit_date``, ``es_ret``, ``bottom``,
        ``top``, ``symbol``, ``instrument_id``, ``long_bp`` (100 x price change of a long; NaN when
        skipped), ``skip`` ("" or the reason), ``exit_fallback``, ``es_roll_zero_steps``.
    """
    me = month_end_returns(es_bars)
    elig, lo, hi = quintile_flags(me["ret"].to_numpy())
    cm = contract_marks(zq_bars, 15)
    by_day = dict(list(cm.groupby("session_date", sort=False)))
    by_inst = {i: g.set_index("session_date")["price"] for i, g in cm.groupby("instrument_id")}
    rows: list[dict[str, Any]] = []
    for j in np.flatnonzero(elig):
        if j + 1 >= len(me) or me["period"].iloc[j + 1] != me["period"].iloc[j] + 1:
            continue  # no next month-end inside the extract: no exit, not a trade
        d0 = me["session_date"].iloc[j]
        d1 = me["session_date"].iloc[j + 1]
        sym = zq_symbol(*month_ahead(d0, AHEAD))
        row: dict[str, Any] = {
            "session_date": d0,
            "exit_date": d1,
            "es_ret": float(me["ret"].iloc[j]),
            "bottom": bool(lo[j]),
            "top": bool(hi[j]),
            "symbol": sym,
            "instrument_id": -1,
            "long_bp": math.nan,
            "skip": "",
            "exit_fallback": False,
            "es_roll_zero_steps": int(me["roll_zero_steps"].iloc[j]),
        }
        day = by_day.get(d0)
        hit = day.loc[day["symbol"] == sym] if day is not None else None
        if hit is None or hit.empty:
            row["skip"] = "no entry mark"
            rows.append(row)
            continue
        if len(hit) > 1:
            msg = f"{sym} on {d0}: {len(hit)} instruments share the symbol"
            raise ValueError(msg)
        iid = int(hit["instrument_id"].iloc[0])
        p0 = float(hit["price"].iloc[0])
        px = by_inst[iid]
        held = px.loc[(px.index > d0) & (px.index <= d1)]
        row["instrument_id"] = iid
        if held.empty:
            row["skip"] = "no exit mark"
            rows.append(row)
            continue
        row["exit_fallback"] = bool(held.index[-1] != d1)
        row["long_bp"] = 100.0 * (float(held.iloc[-1]) - p0)
        rows.append(row)
    cols = ["session_date", "exit_date", "es_ret", "bottom", "top", "symbol", "instrument_id",
            "long_bp", "skip", "exit_fallback", "es_roll_zero_steps"]  # fmt: skip
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_t(x: np.ndarray, lag: int) -> float:
    """Newey-West t of the mean with Bartlett weights and a fixed ``lag``; NaN under 3 values."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def n_eff(entry: Sequence[date], exit_: Sequence[date]) -> float:
    """Trades divided by their mean concurrency (holds [entry, exit) overlapping in time)."""
    if len(entry) == 0:
        return 0.0
    a = pd.to_datetime(pd.Series(entry)).to_numpy()
    b = pd.to_datetime(pd.Series(exit_)).to_numpy()
    b = np.maximum(b, a + np.timedelta64(1, "D"))
    conc = ((a[None, :] < b[:, None]) & (a[:, None] < b[None, :])).sum(axis=1)
    return float(len(a) / conc.mean())


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else math.nan


def trade_stats(
    gross: np.ndarray,
    dates: Sequence[date],
    exits: Sequence[date],
    rt: float,
    years_observed: float,
) -> dict[str, Any]:
    """Statistics of one per-trade gross series (yield bp) at round-trip cost ``rt``.

    ``years_observed`` is the span in which a trade could occur (eligible months / 12); it sets
    the trade rate behind the validation window's expected N.
    """
    g = np.asarray(gross, dtype=float)
    ok = np.isfinite(g)
    g = g[ok]
    dts = [d for d, k in zip(dates, ok, strict=True) if k]
    exs = [d for d, k in zip(exits, ok, strict=True) if k]
    net = g - rt
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    total = float(net.sum())
    years = np.array([d.year for d in dts])
    sub: dict[str, dict[str, float]] = {}
    for name, (y0, y1) in SUBPERIODS.items():
        sel = (years >= y0) & (years <= y1)
        sub[name] = {
            "n": int(sel.sum()),
            "mean_gross_bp": _mean(g[sel]),
            "mean_net_bp": _mean(net[sel]),
            "nw_t_net": nw_t(net[sel], NW_LAG),
        }
    per_year = len(g) / years_observed
    exp_n = {k: per_year * yrs for k, yrs in VALIDATION_YEARS.items()}
    mde = {k: T_GATE * sd / math.sqrt(n) if n > 0 else math.nan for k, n in exp_n.items()}
    return {
        "n": len(g),
        "n_eff": n_eff(dts, exs),
        "trades_per_year": per_year,
        "mean_gross_bp": _mean(g),
        "mean_net_bp": _mean(net),
        "sd_net_bp": sd,
        "nw_lag": NW_LAG,
        "nw_t_gross": nw_t(g, NW_LAG),
        "nw_t_net": nw_t(net, NW_LAG),
        "hit_rate_net": float((net > 0).mean()) if len(net) else math.nan,
        "gross_over_round_trip": float(g.mean() / rt) if len(g) else math.nan,
        "usd_per_trade_net": float(net.mean()) * 1000.0 * DECISION_K if len(g) else math.nan,
        "largest_day_share_net": float(net.max() / total) if total > 0 else math.nan,
        "subperiods": sub,
        "validation_expected_n": exp_n,
        "validation_mde_bp": mde,
    }


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four pass rules of the batch file on one statistics block (net-mean readings).

    Same sign in 2 of 3 sub-periods is read as positive net means (the traded direction).
    """
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["mean_net_bp"] > 0)
    mde = st["validation_mde_bp"][DECISION_VALIDATION]
    out: dict[str, Any] = {
        "net_t_ge_2": bool(math.isfinite(st["nw_t_net"]) and st["nw_t_net"] >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= st["mean_net_bp"]),
    }
    out["all_pass"] = all(out[k] for k in RULE_KEYS)
    out["failing"] = [k for k in RULE_KEYS if not out[k]]
    return out


def impulse_path(
    cm: pd.DataFrame,
    calendar: Sequence[date],
    events: Sequence[date],
    insts: Sequence[int],
    sides: Sequence[float],
) -> list[dict[str, float]]:
    """Mean cumulative yield bp in the trade direction from the entry mark to +k sessions (0..10).

    Each event follows its own contract; the k-th session is the k-th session after the entry in
    the ZQ calendar, and a session without that contract's 15:00 mark is NaN at that k (C1:
    reported by ``n``).

    Args:
        cm: ``contract_marks`` output.
        calendar: sorted ZQ session dates.
        events: entry sessions.
        insts: traded instrument per event.
        sides: +1 long, -1 short per event.

    Returns:
        One dict per k: ``k``, ``n``, ``mean_bp``, ``lo_bp``, ``hi_bp`` (mean +- 1.96 s.e., events
        treated as independent).
    """
    cal = np.asarray(calendar)
    px = cm.set_index(["instrument_id", "session_date"])["price"]
    paths = np.full((len(events), HORIZON + 1), np.nan)
    for j, (d, iid, s) in enumerate(zip(events, insts, sides, strict=True)):
        p = int(np.searchsorted(cal, d))
        p0 = px.get((iid, d), math.nan)
        for k in range(HORIZON + 1):
            if p + k < len(cal):
                paths[j, k] = s * 100.0 * (px.get((iid, cal[p + k]), math.nan) - p0)
    out = []
    for k in range(HORIZON + 1):
        v = paths[:, k]
        v = v[np.isfinite(v)]
        se = float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else 0.0
        m = _mean(v)
        out.append({"k": k, "n": len(v), "mean_bp": m, "lo_bp": m - Z95 * se,
                    "hi_bp": m + Z95 * se})  # fmt: skip
    return out


# ---------------------------------------------------------------------------------------------
# Main: read the extract, compute, write aggregates
# ---------------------------------------------------------------------------------------------


class Trials:
    """Collects one trials row per computed number (status "ok", or "failed" when undefined)."""

    def __init__(self, code: str) -> None:
        """Start an empty log for code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, n: int, *, note: str = ""
    ) -> None:
        """Log one number; an undefined (non-finite) value is logged as null, status "failed"."""
        fin = isinstance(value, bool) or math.isfinite(float(value))
        self.rows.append(
            {
                "candidate_id": f"{cand}/{BATCH}",
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": float(value) if fin else None,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if fin else "failed",
                "note": note
                if fin
                else f"undefined (n = {int(n)}, or a share of a total <= 0); {note}",
            }
        )

    def add_stats(self, cand: str, st: Mapping[str, Any], note: str = "") -> None:
        """Log every number of a ``trade_stats`` block."""
        n = int(st["n"])
        for key, unit in (("n", "count"), ("n_eff", "count"), ("trades_per_year", "count"),
                          ("mean_gross_bp", "bp"), ("mean_net_bp", "bp"), ("sd_net_bp", "bp"),
                          ("nw_t_gross", "t"), ("nw_t_net", "t"), ("hit_rate_net", "share"),
                          ("gross_over_round_trip", "ratio"), ("usd_per_trade_net", "USD"),
                          ("largest_day_share_net", "share")):  # fmt: skip
            metric = {"mean_gross_bp": "gross_bp_per_trade", "mean_net_bp": "net_bp_per_trade",
                      "nw_t_gross": "gross_nw_t", "nw_t_net": "nw_t"}.get(key, key)  # fmt: skip
            self.add(cand, metric, st[key], unit, n, note=note)
        for name, v in st["subperiods"].items():
            for key, unit in (("n", "count"), ("mean_gross_bp", "bp"), ("mean_net_bp", "bp"),
                              ("nw_t_net", "t")):  # fmt: skip
                self.add(cand, f"sub_{name}_{key}", v[key], unit, int(v["n"]), note=note)
        for k in VALIDATION_YEARS:
            self.add(
                cand, f"val_{k}_expected_n", st["validation_expected_n"][k], "count", n, note=note
            )
            self.add(cand, f"val_{k}_mde_bp", st["validation_mde_bp"][k], "bp", n, note=note)

    def add_rules(self, cand: str, rl: Mapping[str, Any], n: int) -> None:
        """Log each rule's pass/fail as 1/0."""
        for key in (*RULE_KEYS, "all_pass"):
            self.add(cand, f"rule_{key}", float(rl[key]), "pass", n)
        self.add(cand, "rule_subperiods_positive", float(rl["subperiods_positive"]), "count", n)

    def add_path(self, cand: str, path: Sequence[Mapping[str, float]]) -> None:
        """Log the impulse path."""
        for p in path:
            for key in ("mean_bp", "lo_bp", "hi_bp"):
                self.add(cand, f"path_s{int(p['k'])}_{key}", p[key], "bp", int(p["n"]))


def _read(root: str, cols: Sequence[str]) -> pd.DataFrame:
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    bars = pd.read_parquet(path, columns=list(cols))
    sd = pd.to_datetime(bars["session_date"]).dt.date
    if sd.min() < DEV_START or sd.max() > DEV_END:
        msg = f"{root}: sessions outside development ({DEV_START}..{DEV_END}) in the extract"
        raise ValueError(msg)
    return bars


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def zq_cost(cost_text: str) -> tuple[desk_cost.DeskCost, str]:
    """ZQ cost model: the extract's ZQ entry if present, else one tick (0.25 bp) per order."""
    table = desk_cost.parse(cost_text)
    if "ZQ" in table:
        return table["ZQ"], "desk_cost.toml ZQ entry"
    model = desk_cost.DeskCost(name="ZQ", c1_bp=ZQ_TICK_BP, c2_bp_per_k=0.0,
                               dv01_min_k=DECISION_K, dv01_max_k=DECISION_K, root="ZQ")  # fmt: skip
    return model, "no ZQ entry in desk_cost.toml: one tick of 0.25 bp of rate per order"


def screen_pex1(es: pd.DataFrame, zq: pd.DataFrame, rt: float, log: Trials) -> dict[str, Any]:
    """PEX-1: H1 (bottom quintile, long), S1 (top quintile, short), paths, rules, counts."""
    led = pex1_ledger(es, zq)
    years_obs = len(led) / 12.0  # eligible months with an exit inside development
    out: dict[str, Any] = {}
    cm = contract_marks(zq, 15)
    cal = sorted(pd.to_datetime(zq["session_date"].unique()).date)
    for cand, flag, side in (("H1", "bottom", 1.0), ("S1", "top", -1.0)):
        ev = led.loc[led[flag]]
        tr = ev.loc[ev["long_bp"].notna()]
        st = trade_stats(side * ev["long_bp"].to_numpy(), list(ev["session_date"]),
                         list(ev["exit_date"]), rt, years_obs)  # fmt: skip
        rl = rules(st)
        path = impulse_path(cm, cal, list(tr["session_date"]), list(tr["instrument_id"]),
                            [side] * len(tr))  # fmt: skip
        counts = {
            "signals": len(ev),
            "skipped_no_entry_mark": int((ev["skip"] == "no entry mark").sum()),
            "skipped_no_exit_mark": int((ev["skip"] == "no exit mark").sum()),
            "exit_fallback_marks": int(ev["exit_fallback"].sum()),
            "signals_with_es_roll_zero_step": int((ev["es_roll_zero_steps"] > 0).sum()),
            "mean_es_month_return_pct": 100.0 * float(ev["es_ret"].mean()),
        }
        cid = f"PEX-1/{cand}"
        note = "bottom quintile, long ZQ m+4" if cand == "H1" else "top quintile, short ZQ m+4"
        log.add_stats(cid, st, note)
        log.add_rules(cid, rl, st["n"])
        log.add_path(cid, path)
        for k, v in counts.items():
            log.add(cid, f"count_{k}", v, "pct" if k.endswith("_pct") else "count", len(ev))
        out[cand] = {"stats": st, "rules": rl, "impulse_path": path, "counts": counts,
                     "verdict": "passes to L1" if rl["all_pass"] else "stops at L0"}  # fmt: skip
    # Benchmark (not a rule input): long ZQ m+4 every eligible month, the unconditional drift.
    allm = led.loc[led["long_bp"].notna()]
    bench = trade_stats(allm["long_bp"].to_numpy(), list(allm["session_date"]),
                        list(allm["exit_date"]), rt, years_obs)  # fmt: skip
    log.add_stats("PEX-1/H1", bench, "benchmark: long ZQ m+4 in every eligible month")
    out["benchmark_all_months_long"] = bench
    out["counts_all"] = {
        "eligible_months_with_exit": len(led),
        "first_eligible_month": str(led["session_date"].min()),
        "last_eligible_month": str(led["session_date"].max()),
        "skipped_no_entry_mark": int((led["skip"] == "no entry mark").sum()),
        "skipped_no_exit_mark": int((led["skip"] == "no exit mark").sum()),
        "exit_fallback_marks": int(led["exit_fallback"].sum()),
    }
    for k, v in out["counts_all"].items():
        if isinstance(v, int):
            log.add("PEX-1/H1", f"count_all_{k}", v, "count", len(led))
    return out


def main() -> int:
    """Read the extract, screen PEX-1, write results_b2.json and trials_b2.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cost, cost_note = zq_cost((DATA_DIR / "desk_cost.toml").read_text())
    rt = cost.round_trip_bp(DECISION_K)
    log = Trials(code)
    es = _read("ES", BAR_COLS)
    zq = _read("ZQ", ZQ_COLS)
    pex = screen_pex1(es, zq, rt, log)
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "cost_note": cost_note,
        "round_trip_bp": rt,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "decision_validation_window": DECISION_VALIDATION,
        "units": "bp of ZQ rate per trade (100 x price change), USD at 3k DV01 = 3,000 x bp",
        "PEX-1": pex,
    }
    (OUT / "results_b2.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials_b2.jsonl").open("w") as f:
        f.writelines(json.dumps(_clean(row)) + "\n" for row in log.rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
