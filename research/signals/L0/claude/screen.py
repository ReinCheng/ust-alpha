"""L0 batch screen 1 (Claude): THR-1 and WKD-1 on the development-only extract ``l0b1``.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-06.md``; brief:
``research/briefs/l0_screen_b1.md``. Development sessions only (2010-06-07..2018-12-31).

Run: ``USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/L0/claude/screen.py``.
Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no per-row price
levels, no ledger on disk.

Units and timing. Bars are stamped at their UTC start; a mark at New York time H:00 is the close
of the bar starting at (H-1):59, falling back to the last bar starting in (H-1):00..(H-1):59 of
the same session (PROCESS 2b, C1); a session without that bar has no mark and is skipped. The
extract holds one contract per session (the front by volume), so a return between two sessions is
computed only when both marks carry the same ``instrument_id``; otherwise it is skipped and
counted (no chaining across a contract change). Yield bp = side x 10^4 x (P1 / P0 - 1) / duration
(ZF 4.1, ZN 6.3). Net = gross - two orders at the desk-v1 cost per order at USD 3k DV01
(``desk_cost.toml``; never written). Every position uses data up to its entry mark only.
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
RUN_ID: Final = "claude-l0b1-20261206"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 15.5, "UB": 22.0}
DECISION_K: Final = 3.0  # USD k DV01 per order
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
DEV_YEARS: Final = ((DEV_END - DEV_START).days + 1) / 365.25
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
HORIZON: Final = 10  # impulse path: sessions 0..10 after the event
Z95: Final = 1.959963984540054

# THR-1
STOCK_W: Final = 0.6
BAND: Final = 0.025  # 2.5 percentage points of stock weight
LAST_EXCLUDED: Final = 3  # the month's last three sessions are never an event

# WKD-1
CLOSED_GAP_DAYS: Final = 3  # next session at least 3 calendar days later: closed >= 2 days

BAR_COLS: Final = ("ts", "session_date", "instrument_id", "close")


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


def marks(bars: pd.DataFrame, hour: int) -> pd.DataFrame:
    """Mark at New York ``hour``:00 of each session: close of the last bar in the hour before it.

    Args:
        bars: 1-minute bars with ``ts`` (UTC bar start), ``session_date``, ``instrument_id``,
            ``close``; one contract per session.
        hour: New York hour of the mark (15 = the 15:00 mark, the 14:59 bar's close).

    Returns:
        One row per session that has a mark: ``session_date`` (date), ``instrument_id``, ``ts``
        (UTC start of the bar used), ``price``; sorted by session. Uses bars of that session only.
    """
    _check(bars, BAR_COLS, "bars")
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    lo = (hour - 1) * 60
    sel = bars.loc[(minute >= lo) & (minute < hour * 60)]
    last = sel.sort_values("ts").groupby("session_date", sort=True).tail(1)
    out = pd.DataFrame(
        {
            "session_date": pd.to_datetime(last["session_date"]).dt.date.to_numpy(),
            "instrument_id": last["instrument_id"].to_numpy(),
            "ts": last["ts"].to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
        }
    )
    return out.sort_values("session_date").reset_index(drop=True)


def step_returns(mk: pd.DataFrame) -> pd.DataFrame:
    """Simple return from each marked session to the next, within one contract only.

    Args:
        mk: output of ``marks``.

    Returns:
        ``mk`` with ``next_date``, ``ret`` (simple return to the next mark; NaN when the next mark
        is another contract or there is none) and ``roll_skip`` (True when skipped for a contract
        change). Row i uses marks at i and i+1 only.
    """
    nxt_inst = mk["instrument_id"].shift(-1)
    nxt_px = mk["price"].shift(-1)
    same = nxt_inst.eq(mk["instrument_id"])
    ret = (nxt_px / mk["price"] - 1.0).where(same)
    return mk.assign(
        next_date=mk["session_date"].shift(-1),
        ret=ret,
        roll_skip=nxt_inst.notna() & ~same,
    )


def yield_bp(simple_ret: pd.Series | np.ndarray, duration: float) -> np.ndarray:
    """Price return to yield bp per unit position: 10^4 x return / duration."""
    return np.asarray(simple_ret, dtype=float) * 1e4 / duration


# ---------------------------------------------------------------------------------------------
# THR-1: threshold rebalancing of a 60/40 ES/ZF portfolio within the month
# ---------------------------------------------------------------------------------------------


def thr1_ledger(es_bars: pd.DataFrame, zf_bars: pd.DataFrame) -> pd.DataFrame:
    """THR-1 events and trades (card in ``batch_2026-12-06.md``).

    Drift: from the 15:00 mark of the last session of the previous month (both ES and ZF marked),
    the stock weight of a 60/40 ES/ZF portfolio left to drift, w = 0.6 g_ES / (0.6 g_ES + 0.4 g_ZF),
    with g the growth chained over consecutive sessions with both marks, a contract change counting
    as a zero return (skipped). Event: the first session in the month, not among its last three
    sessions with both marks, with |w - 0.6| > 2.5 pp. H1: side = -sign(drift) (short ZF after an
    equity-up breach), ZF 15:00 mark of the event session to the next ZF 15:00 mark, same contract
    only. S1: side = +sign(drift) (the bond flow), ZF 14:00 to 15:00 mark of the event session (a
    diagnostic: the breach is known only at 15:00).

    Args:
        es_bars: ES 1-minute bars (extract format).
        zf_bars: ZF 1-minute bars (extract format).

    Returns:
        One row per event: ``session_date``, ``exit_date``, ``drift_pp``, ``side``, ``h1_gross_bp``
        (NaN on a roll), ``h1_roll_skip``, ``s1_side``, ``s1_gross_bp``, ``es_skips``, ``zf_skips``
        (zero-return roll steps inside the month's drift chain up to the event).
    """
    dur = DURATION["ZF"]
    es = marks(es_bars, 15)
    zf15 = marks(zf_bars, 15)
    zf14 = marks(zf_bars, 14)
    both = es.merge(zf15, on="session_date", suffixes=("_es", "_zf"), how="inner")
    both = both.sort_values("session_date").reset_index(drop=True)
    for leg in ("es", "zf"):
        prev_inst = both[f"instrument_id_{leg}"].shift(1)
        same = prev_inst.eq(both[f"instrument_id_{leg}"])
        r = (both[f"price_{leg}"] / both[f"price_{leg}"].shift(1) - 1.0).where(same, 0.0)
        both[f"r_{leg}"] = r
        both[f"skip_{leg}"] = (prev_inst.notna() & ~same).astype(int)
    month = pd.PeriodIndex(pd.to_datetime(both["session_date"]), freq="M")
    both["month"] = month
    prev_month = pd.Series(month, index=both.index).shift(1)
    rows: list[dict[str, Any]] = []
    zf_steps = step_returns(zf15).set_index("session_date")
    zf14_idx = zf14.set_index("session_date")
    for m, g in both.groupby("month", sort=True):
        first = g.index[0]
        if first == 0 or prev_month.loc[first] != m - 1:  # no previous month-end anchor
            continue
        g_es = (1.0 + g["r_es"]).cumprod()
        g_zf = (1.0 + g["r_zf"]).cumprod()
        w = STOCK_W * g_es / (STOCK_W * g_es + (1.0 - STOCK_W) * g_zf)
        drift = w - STOCK_W
        eligible = np.arange(len(g)) < len(g) - LAST_EXCLUDED
        hit = eligible & (drift.abs() > BAND).to_numpy()
        if not hit.any():
            continue
        pos = int(np.flatnonzero(hit)[0])
        i = g.index[pos]
        d = both.loc[i, "session_date"]
        sign = float(np.sign(drift.iloc[pos]))
        step = zf_steps.loc[d]
        h1 = -sign * float(yield_bp(np.array([step["ret"]]), dur)[0])
        s1 = math.nan
        if d in zf14_idx.index and zf14_idx.loc[d, "instrument_id"] == step["instrument_id"]:
            s1 = sign * float(
                yield_bp(np.array([step["price"] / zf14_idx.loc[d, "price"] - 1.0]), dur)[0]
            )
        rows.append(
            {
                "session_date": d,
                "exit_date": step["next_date"],
                "drift_pp": 100.0 * float(drift.iloc[pos]),
                "side": -sign,
                "h1_gross_bp": h1,
                "h1_roll_skip": bool(step["roll_skip"]),
                "s1_side": sign,
                "s1_gross_bp": s1,
                "es_skips": int(g["skip_es"].iloc[: pos + 1].sum()),
                "zf_skips": int(g["skip_zf"].iloc[: pos + 1].sum()),
            }
        )
    cols = ["session_date", "exit_date", "drift_pp", "side", "h1_gross_bp", "h1_roll_skip",
            "s1_side", "s1_gross_bp", "es_skips", "zf_skips"]  # fmt: skip
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------------------------
# WKD-1: closed-market premium before weekends and holidays
# ---------------------------------------------------------------------------------------------


def wkd1_ledger(zn_bars: pd.DataFrame) -> pd.DataFrame:
    """WKD-1 nights: every ZN 15:00 mark to the next, classified by the market closure after it.

    The session calendar is every ``session_date`` with any ZN bar. Night after marked session s:
    ``event`` when the next session (any bar) is at least 3 calendar days later (the market is
    closed two or more days: weekends, long weekends, Good Friday); ``ordinary`` when the next
    session is the next calendar day and has a 15:00 mark (Monday-Thursday nights); ``other``
    otherwise (a one-day mid-week holiday, or a next session without a 15:00 mark), excluded from
    both and counted. H1: long ZN, s's 15:00 mark to the next 15:00 mark (C1), same contract only.
    S1: short ZN from s's 12:00 mark to its 15:00 mark (the cheapening).

    Args:
        zn_bars: ZN 1-minute bars (extract format).

    Returns:
        One row per marked session with a later mark: ``session_date``, ``exit_date``, ``kind``,
        ``gap_days`` (to the next session with any bar), ``weekday``, ``h1_gross_bp`` (NaN on a
        roll), ``h1_roll_skip``, ``s1_gross_bp`` (NaN without a 12:00 mark).
    """
    dur = DURATION["ZN"]
    _check(zn_bars, BAR_COLS, "zn_bars")
    cal = np.array(sorted(pd.to_datetime(zn_bars["session_date"].unique()).date))
    m15 = step_returns(marks(zn_bars, 15))
    m12 = marks(zn_bars, 12).set_index("session_date")
    m15 = m15.loc[m15["next_date"].notna()].reset_index(drop=True)
    sd = m15["session_date"].to_numpy()
    nxt_any = cal[np.searchsorted(cal, sd, side="right")]
    gap = np.array([(b - a).days for a, b in zip(sd, nxt_any, strict=True)])
    next_marked_is_next = m15["next_date"].to_numpy() == nxt_any
    kind = np.where(
        gap >= CLOSED_GAP_DAYS,
        "event",
        np.where((gap == 1) & next_marked_is_next, "ordinary", "other"),
    )
    p12 = m12["price"].reindex(sd).to_numpy()
    i12 = m12["instrument_id"].reindex(sd).to_numpy()
    s1_ret = np.where(
        i12 == m15["instrument_id"].to_numpy(), m15["price"].to_numpy() / p12 - 1.0, np.nan
    )
    return pd.DataFrame(
        {
            "session_date": sd,
            "exit_date": m15["next_date"].to_numpy(),
            "kind": kind,
            "gap_days": gap,
            "weekday": [d.weekday() for d in sd],
            "h1_gross_bp": yield_bp(m15["ret"], dur),
            "h1_roll_skip": m15["roll_skip"].to_numpy(),
            "s1_gross_bp": -yield_bp(s1_ret, dur),
        }
    )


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


def hac_dummy_t(y: np.ndarray, d: np.ndarray, lag: int) -> tuple[float, float]:
    """OLS of ``y`` on [1, d] in time order; return (slope, Newey-West t of the slope).

    The slope is the difference of means between d = 1 and d = 0 rows.
    """
    y = np.asarray(y, dtype=float)
    x = np.column_stack([np.ones(len(y)), np.asarray(d, dtype=float)])
    xtx_inv = np.linalg.inv(x.T @ x)
    beta = xtx_inv @ (x.T @ y)
    u = y - x @ beta
    g = x * u[:, None]
    s = g.T @ g
    for k in range(1, lag + 1):
        w = 1.0 - k / (lag + 1)
        gk = g[k:].T @ g[:-k]
        s += w * (gk + gk.T)
    v = xtx_inv @ s @ xtx_inv
    return float(beta[1]), float(beta[1] / math.sqrt(v[1, 1]))


def n_eff(entry: Sequence[date], exit_: Sequence[date]) -> float:
    """Trades divided by their mean concurrency (holds [entry, exit) overlapping in time).

    A hold inside one session (exit on the entry date) counts as one day long.
    """
    a = pd.to_datetime(pd.Series(entry)).to_numpy()
    b = pd.to_datetime(pd.Series(exit_)).to_numpy()
    b = np.maximum(b, a + np.timedelta64(1, "D"))
    if len(a) == 0:
        return 0.0
    conc = ((a[None, :] < b[:, None]) & (a[:, None] < b[None, :])).sum(axis=1)
    return float(len(a) / conc.mean())


def _mean(v: np.ndarray) -> float:
    return float(v.mean()) if len(v) else math.nan


def trade_stats(
    gross: np.ndarray, dates: Sequence[date], exits: Sequence[date], rt: float, lag: int
) -> dict[str, Any]:
    """H1-style statistics of one per-trade gross series (yield bp) at round-trip cost ``rt``."""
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
            "nw_t_net": nw_t(net[sel], lag),
        }
    per_year = len(g) / DEV_YEARS
    mde = {k: T_GATE * sd / math.sqrt(per_year * yrs) for k, yrs in VALIDATION_YEARS.items()}
    return {
        "n": len(g),
        "n_eff": n_eff(dts, exs),
        "trades_per_year": per_year,
        "mean_gross_bp": _mean(g),
        "mean_net_bp": _mean(net),
        "sd_net_bp": sd,
        "nw_lag": lag,
        "nw_t_gross": nw_t(g, lag),
        "nw_t_net": nw_t(net, lag),
        "hit_rate_net": float((net > 0).mean()) if len(net) else math.nan,
        "gross_over_round_trip": float(g.mean() / rt) if len(g) else math.nan,
        "usd_per_trade_net": float(net.mean()) * 1000.0 * DECISION_K if len(g) else math.nan,
        "largest_day_share_net": float(net.max() / total) if total > 0 else math.nan,
        "subperiods": sub,
        "validation_expected_n": {k: per_year * yrs for k, yrs in VALIDATION_YEARS.items()},
        "validation_mde_bp": mde,
    }


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four pass rules of the batch file on one statistics block (net-mean readings)."""
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["mean_net_bp"] > 0)
    mde = st["validation_mde_bp"][DECISION_VALIDATION]
    out = {
        "net_t_ge_2": bool(st["nw_t_net"] >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= st["mean_net_bp"]),
    }
    keys = (
        "net_t_ge_2",
        "same_sign_2_of_3",
        "gross_ge_3x_round_trip",
        "validation_mde_le_dev_mean",
    )
    out["all_pass"] = all(out[k] for k in keys)
    out["failing"] = [k for k in keys if not out[k]]
    return out


def impulse_path(
    daily: pd.DataFrame, events: Sequence[date], sides: Sequence[float], duration: float
) -> list[dict[str, float]]:
    """Mean cumulative yield bp in the trade direction from the event mark to +k sessions (0..10).

    Args:
        daily: ``step_returns`` output of the traded root's 15:00 marks.
        events: event sessions (each must have a mark).
        sides: +1 long, -1 short per event.
        duration: duration proxy of the root.

    Returns:
        One dict per k: ``k``, ``n``, ``mean_bp``, ``lo_bp``, ``hi_bp`` (mean +- 1.96 s.e., events
        treated as independent), ``roll_zeros`` (steps skipped for a contract change, set to 0).
    """
    r = daily.set_index("session_date")
    ret = yield_bp(r["ret"].fillna(0.0), duration)
    skip = r["roll_skip"].to_numpy()
    pos = r.index.get_indexer(list(events))
    if (pos < 0).any():
        msg = "an event session has no mark"
        raise ValueError(msg)
    n_rows = len(r)
    paths = np.full((len(pos), HORIZON + 1), np.nan)
    zeros = np.zeros(HORIZON + 1, dtype=int)
    for j, (p, s) in enumerate(zip(pos, sides, strict=True)):
        paths[j, 0] = 0.0
        for k in range(1, HORIZON + 1):
            q = p + k - 1  # step from mark p+k-1 to p+k
            if p + k >= n_rows:
                break
            paths[j, k] = paths[j, k - 1] + s * ret[q]
            zeros[k] += int(skip[q])
    out = []
    for k in range(HORIZON + 1):
        v = paths[:, k]
        v = v[np.isfinite(v)]
        se = float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else 0.0
        m = _mean(v)
        out.append({"k": k, "n": len(v), "mean_bp": m, "lo_bp": m - Z95 * se,
                    "hi_bp": m + Z95 * se, "roll_zeros": int(zeros[k])})  # fmt: skip
    return out


# ---------------------------------------------------------------------------------------------
# Main: read the extract, compute, write aggregates
# ---------------------------------------------------------------------------------------------


class Trials:
    """Collects one trials.jsonl row per computed number."""

    def __init__(self, code: str) -> None:
        """Start an empty log for code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, n: int, *, note: str = ""
    ) -> None:
        """Log one number (NaN is logged as null with status ``nan``)."""
        fin = isinstance(value, bool) or math.isfinite(float(value))
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": (float(value) if not isinstance(value, bool) else value) if fin else None,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if fin else "nan",
                "note": note,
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
        for key in ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                    "validation_mde_le_dev_mean", "all_pass"):  # fmt: skip
            self.add(cand, f"rule_{key}", float(rl[key]), "pass", n)
        self.add(cand, "rule_subperiods_positive", float(rl["subperiods_positive"]), "count", n)

    def add_path(self, cand: str, path: Sequence[Mapping[str, float]]) -> None:
        """Log the impulse path."""
        for p in path:
            for key in ("mean_bp", "lo_bp", "hi_bp", "roll_zeros"):
                unit = "count" if key == "roll_zeros" else "bp"
                self.add(cand, f"path_s{int(p['k'])}_{key}", p[key], unit, int(p["n"]))


def _read(root: str) -> pd.DataFrame:
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    bars = pd.read_parquet(path, columns=list(BAR_COLS))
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


def premium_stats(
    both: pd.DataFrame, h1: Mapping[str, Any], bench: Mapping[str, Any], rt: float
) -> tuple[dict[str, Any], dict[str, Any]]:
    """WKD-1 premium reading: event minus ordinary nights (gross yield bp) and its four rules.

    Args:
        both: event and ordinary nights with a finite H1 gross, in time order.
        h1: ``trade_stats`` of the event holds.
        bench: ``trade_stats`` of the ordinary nights.
        rt: desk round trip, yield bp (the costs of both holds cancel in the difference).

    Returns:
        (statistics, rules): slope and Newey-West t (lag 1) of the event dummy, sub-periods,
        the validation MDE of a difference of two means, and the rules as in ``rules``.
    """
    dmy = (both["kind"] == "event").to_numpy()
    diff, diff_t = hac_dummy_t(both["h1_gross_bp"].to_numpy(), dmy, lag=1)
    sd_e = h1["sd_net_bp"]
    sd_o = bench["sd_net_bp"]
    diff_mde = {
        k: T_GATE * math.sqrt(sd_e**2 / (h1["trades_per_year"] * yrs)
                              + sd_o**2 / (bench["trades_per_year"] * yrs))
        for k, yrs in VALIDATION_YEARS.items()
    }  # fmt: skip
    years = np.array([d.year for d in both["session_date"]])
    yb = both["h1_gross_bp"].to_numpy()
    diff_sub = {}
    for name, (y0, y1) in SUBPERIODS.items():
        sel = (years >= y0) & (years <= y1)
        b, t = hac_dummy_t(yb[sel], dmy[sel], lag=1)
        diff_sub[name] = {"n_event": int((sel & dmy).sum()), "diff_gross_bp": b, "nw_t": t}
    pos = sum(1 for v in diff_sub.values() if v["diff_gross_bp"] > 0)
    premium = {
        "diff_gross_bp": diff,
        "diff_nw_t": diff_t,
        "diff_over_round_trip": diff / rt,
        "subperiods": diff_sub,
        "validation_mde_bp": diff_mde,
    }
    rl_prem = {
        "net_t_ge_2": bool(diff_t >= T_GATE),
        "same_sign_2_of_3": bool(pos >= 2),
        "subperiods_positive": pos,
        "gross_ge_3x_round_trip": bool(diff / rt >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(diff_mde[DECISION_VALIDATION] <= diff),
    }
    keys = (
        "net_t_ge_2",
        "same_sign_2_of_3",
        "gross_ge_3x_round_trip",
        "validation_mde_le_dev_mean",
    )
    rl_prem["all_pass"] = all(rl_prem[k] for k in keys)
    rl_prem["failing"] = [k for k in keys if not rl_prem[k]]
    return premium, rl_prem


def screen_thr1(es: pd.DataFrame, zf: pd.DataFrame, rt: float, log: Trials) -> dict[str, Any]:
    """THR-1: H1, S1, path, rules; logs every number."""
    led = thr1_ledger(es, zf)
    h1 = trade_stats(led["h1_gross_bp"].to_numpy(), list(led["session_date"]),
                     list(led["exit_date"]), rt, lag=1)  # fmt: skip
    s1 = trade_stats(led["s1_gross_bp"].to_numpy(), list(led["session_date"]),
                     list(led["session_date"]), rt, lag=1)  # fmt: skip
    rl = rules(h1)
    daily = step_returns(marks(zf, 15))
    path = impulse_path(daily, list(led["session_date"]), list(led["side"]), DURATION["ZF"])
    counts = {
        "events": len(led),
        "events_equity_up": int((led["s1_side"] > 0).sum()),
        "events_equity_down": int((led["s1_side"] < 0).sum()),
        "h1_roll_skips": int(led["h1_roll_skip"].sum()),
        "s1_missing_14h": int(led["s1_gross_bp"].isna().sum()),
        "events_with_es_roll_in_chain": int((led["es_skips"] > 0).sum()),
        "events_with_zf_roll_in_chain": int((led["zf_skips"] > 0).sum()),
        "mean_abs_drift_pp": float(led["drift_pp"].abs().mean()),
    }
    log.add_stats("THR-1/H1", h1)
    log.add_rules("THR-1/H1", rl, h1["n"])
    log.add_path("THR-1/H1", path)
    log.add_stats("THR-1/S1", s1, "diagnostic: breach known only at 15:00, not a tradeable rule")
    for k, v in counts.items():
        log.add("THR-1/H1", f"count_{k}", v, "pp" if k.endswith("_pp") else "count", len(led))
    return {"H1": h1, "S1": s1, "rules_H1": rl, "impulse_path_H1": path, "counts": counts,
            "verdict": "passes to L1" if rl["all_pass"] else "stops at L0"}  # fmt: skip


def screen_wkd1(zn: pd.DataFrame, rt: float, log: Trials) -> dict[str, Any]:
    """WKD-1: H1 (trade and premium readings), S1, path, rules; logs every number."""
    led = wkd1_ledger(zn)
    ev = led.loc[led["kind"] == "event"]
    od = led.loc[led["kind"] == "ordinary"]
    h1 = trade_stats(ev["h1_gross_bp"].to_numpy(), list(ev["session_date"]),
                     list(ev["exit_date"]), rt, lag=1)  # fmt: skip
    bench = trade_stats(od["h1_gross_bp"].to_numpy(), list(od["session_date"]),
                        list(od["exit_date"]), rt, lag=1)  # fmt: skip
    rl_trade = rules(h1)
    # Premium reading: difference of means, event minus ordinary nights, in time order.
    both = led.loc[led["kind"].isin(["event", "ordinary"]) & led["h1_gross_bp"].notna()]
    premium, rl_prem = premium_stats(both, h1, bench, rt)
    diff, diff_t = premium["diff_gross_bp"], premium["diff_nw_t"]
    diff_sub, diff_mde = premium["subperiods"], premium["validation_mde_bp"]
    # S1: short ZN 12:00 -> 15:00 on event sessions; same window on ordinary sessions beside it.
    s1 = trade_stats(ev["s1_gross_bp"].to_numpy(), list(ev["session_date"]),
                     list(ev["session_date"]), rt, lag=1)  # fmt: skip
    s1_ok = both.loc[both["s1_gross_bp"].notna()]
    s1_diff, s1_diff_t = hac_dummy_t(
        s1_ok["s1_gross_bp"].to_numpy(), (s1_ok["kind"] == "event").to_numpy(), lag=1
    )
    s1_bench_mean = float(od["s1_gross_bp"].mean())
    daily = step_returns(marks(zn, 15))
    path = impulse_path(daily, list(ev["session_date"]), [1.0] * len(ev), DURATION["ZN"])
    counts = {
        "nights": len(led),
        "events": len(ev),
        "events_friday": int((ev["weekday"] == 4).sum()),
        "events_other_weekday": int((ev["weekday"] != 4).sum()),
        "events_gap_ge_4_days": int((ev["gap_days"] >= 4).sum()),
        "ordinary_nights": len(od),
        "other_nights_excluded": int((led["kind"] == "other").sum()),
        "h1_roll_skips_event": int(ev["h1_roll_skip"].sum()),
        "h1_roll_skips_ordinary": int(od["h1_roll_skip"].sum()),
        "s1_missing_12h_event": int(ev["s1_gross_bp"].isna().sum()),
    }
    log.add_stats("WKD-1/H1", h1, "trade reading: long ZN over closed-market holds")
    log.add_rules("WKD-1/H1", rl_trade, h1["n"])
    log.add_stats("WKD-1/H1", bench, "benchmark: same hold on ordinary Mon-Thu nights")
    nb = len(both)
    note_p = "premium reading: event minus ordinary nights, gross (equal costs cancel)"
    log.add("WKD-1/H1", "diff_gross_bp", diff, "bp", nb, note=note_p)
    log.add("WKD-1/H1", "diff_nw_t", diff_t, "t", nb, note=note_p)
    log.add("WKD-1/H1", "diff_over_round_trip", diff / rt, "ratio", nb, note=note_p)
    for name, v in diff_sub.items():
        n_ev = v["n_event"]
        log.add(
            "WKD-1/H1", f"diff_sub_{name}_gross_bp", v["diff_gross_bp"], "bp", n_ev, note=note_p
        )
        log.add("WKD-1/H1", f"diff_sub_{name}_nw_t", v["nw_t"], "t", v["n_event"], note=note_p)
    for k, v in diff_mde.items():
        log.add("WKD-1/H1", f"diff_val_{k}_mde_bp", v, "bp", nb, note=note_p)
    for key in ("net_t_ge_2", "same_sign_2_of_3", "gross_ge_3x_round_trip",
                "validation_mde_le_dev_mean", "all_pass"):  # fmt: skip
        log.add("WKD-1/H1", f"rule_premium_{key}", float(rl_prem[key]), "pass", nb, note=note_p)
    log.add_path("WKD-1/H1", path)
    log.add_stats("WKD-1/S1", s1, "short ZN 12:00-15:00 on event sessions")
    log.add(
        "WKD-1/S1",
        "ordinary_mean_gross_bp",
        s1_bench_mean,
        "bp",
        int(od["s1_gross_bp"].notna().sum()),
    )
    log.add("WKD-1/S1", "diff_gross_bp", s1_diff, "bp", len(s1_ok))
    log.add("WKD-1/S1", "diff_nw_t", s1_diff_t, "t", len(s1_ok))
    for k, v in counts.items():
        log.add("WKD-1/H1", f"count_{k}", v, "count", len(led))
    passes = rl_trade["all_pass"] and rl_prem["all_pass"]
    return {"H1_trade": h1, "rules_H1_trade": rl_trade, "H1_benchmark_ordinary_nights": bench,
            "H1_premium": premium, "rules_H1_premium": rl_prem,
            "S1": s1 | {"ordinary_mean_gross_bp": s1_bench_mean, "diff_gross_bp": s1_diff,
                        "diff_nw_t": s1_diff_t},
            "impulse_path_H1": path, "counts": counts,
            "verdict": "passes to L1" if passes else "stops at L0"}  # fmt: skip


def main() -> int:
    """Read the extract, screen THR-1 and WKD-1, write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    log = Trials(code)
    es, zf, zn = _read("ES"), _read("ZF"), _read("ZN")
    thr = screen_thr1(es, zf, cost["ZF"].round_trip_bp(DECISION_K), log)
    wkd = screen_wkd1(zn, cost["ZN"].round_trip_bp(DECISION_K), log)
    results = {
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K,
        "code_sha256": code,
        "decision_validation_window": DECISION_VALIDATION,
        "units": "yield bp per trade at USD 3k DV01 per order; USD = 3,000 x bp",
        "THR-1": thr,
        "WKD-1": wkd,
    }
    (OUT / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as f:
        for row in log.rows:
            row_c = _clean(row)
            f.write(json.dumps(row_c) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
