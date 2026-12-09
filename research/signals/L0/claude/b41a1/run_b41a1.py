"""L0 batch 41 screen A1 (Claude): closure screens of MBS-1 (Rank 8) and SPK-2 (Rank 9).

Binding: ``research/signals/L0/batch_2026-12-09_b41_closure.md``, the common rules of batch 31
(``batch_2026-12-08_b31_clocks.md``), the cards' "Exact L0 rule" in
``research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`` and the numbered rulings in ``REPORT.md`` next
to this file (written before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b41a1/run_b41a1.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level,
no desk-cost parameter. Nothing dated 2025-01-01 or later is read (every reader filters on its
partition year and row date; ``SEALED_MAX`` records the latest date each reader returned).
"""

import hashlib
import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen import marks as screen_marks
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import long_run_sd

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Row = dict[str, Any]

NY: Final = "America/New_York"
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 41 screen A1 (Claude); rulings in L0/claude/b41a1/REPORT.md"
SEAL: Final = date(2025, 1, 1)
LAST_YEAR: Final = 2024
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final = (
    (date(2010, 6, 7), date(2012, 12, 31)),
    (date(2013, 1, 1), date(2015, 12, 31)),
    (date(2016, 1, 1), date(2018, 12, 31)),
)
TICK_PTS: Final = {"ZN": 1 / 64, "ZF": 1 / 128}  # instruments.parquet, constant 2010-2024
MIN_NS: Final = 60_000_000_000
# MBS-1
MBS_THRESHOLD_BP: Final = 8.0
MBS_LOOKBACK: Final = 20
AFTER_FIRST_MIN: Final = 14 * 60 + 56  # P(15:01): last bar starting 14:56..15:00
AFTER_LAST_MIN: Final = 15 * 60
# SPK-2
SPK_ROLES: Final = ("Vice Chair", "Vice Chair for Supervision", "Governor")
SPK_FIRST_MIN: Final = 8 * 60
SPK_LAST_MIN: Final = 14 * 60 + 45
SIGNAL_MIN: Final = 15
ENTRY_MIN: Final = 16
EXIT_MIN: Final = 120
PRE_MIN: Final = 5
SEARCH_MIN: Final = 5
OVERLAP_MIN: Final = 120
# Gates
MIN_TRADES: Final = 100
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
ADMIT_T: Final = 1.0
ADMIT_CORR: Final = 0.30
SHARE_DEV: Final = 0.40
SHARE_VAL: Final = 0.60
SEALED_MAX: list[date] = []


# ---------------------------------------------------------------------------------------------
# Seal
# ---------------------------------------------------------------------------------------------


def note_loaded(days: Iterable[Any], what: str) -> None:
    """Record the latest date a reader returned; refuse any row in the sealed holdout."""
    latest = max((pd.Timestamp(d).date() for d in days if not pd.isna(d)), default=None)
    if latest is None:
        return
    if latest >= SEAL:
        msg = f"{what} loaded a row dated {latest} (sealed from {SEAL})"
        raise ValueError(msg)
    SEALED_MAX.append(latest)


def before_seal(frame: pd.DataFrame, column: str, what: str) -> pd.DataFrame:
    """Rows of a calendar-like file dated before the seal (filtered before any use)."""
    days = pd.to_datetime(frame[column]).dt.date
    out = frame.loc[days < SEAL].copy()
    note_loaded(pd.to_datetime(out[column]).dt.date, what)
    return out


# ---------------------------------------------------------------------------------------------
# Ledger and statistics (rulings 4, 5, 13-16)
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Trade:
    """One trade: a same-sign position in one contract (P&L in yield bp per USD 3k DV01)."""

    root: str
    sign: int
    entry: int  # session index (market calendar)
    exit: int
    contract: int = -1
    gross: float = 0.0
    cost: float = 0.0
    stress: float = 0.0  # extra one tick per order side
    triggers: int = 1

    @property
    def net(self) -> float:
        """Gross minus the desk-v1 orders of the trade."""
        return self.gross - self.cost


@dataclass(slots=True, kw_only=True)
class Ledger:
    """Daily ledger of one arm in one window (zero on flat sessions)."""

    days: tuple[date, ...]
    gross: FloatArray
    cost: FloatArray
    stress: FloatArray
    trades: list[Trade] = field(default_factory=list)
    triggers: int = 0
    skipped: Counter[str] = field(default_factory=Counter)

    @property
    def net(self) -> FloatArray:
        """Daily net at desk-v1."""
        return self.gross - self.cost


def empty_ledger(days: Sequence[date]) -> Ledger:
    """A flat ledger on ``days``."""
    n = len(days)
    return Ledger(days=tuple(days), gross=np.zeros(n), cost=np.zeros(n), stress=np.zeros(n))


def floored_t(x: FloatArray) -> dict[str, float]:
    """Floored t: the daily mean over the largest of the iid, NW10 and NW21 standard errors."""
    n = len(x)
    if n < 30 or not np.std(x) > 0:
        return {"mean": float(np.mean(x)) if n else math.nan}
    mean = float(np.mean(x))
    s_iid = float(np.std(x, ddof=1)) / math.sqrt(n)
    s10 = long_run_sd(x, lag=10) / math.sqrt(n)
    s21 = long_run_sd(x, lag=21) / math.sqrt(n)
    se = max(s_iid, s10, s21)
    return {
        "mean": mean,
        "t_iid": mean / s_iid,
        "t_nw10": mean / s10,
        "t_nw21": mean / s21,
        "t_floored": mean / se,
    }


def p_two(t: float) -> float:
    """Two-sided normal p-value (1 when t is undefined)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    order = sorted(ps, key=lambda k: ps[k])
    m = len(order)
    out: dict[str, float] = {}
    run = 0.0
    for r, k in enumerate(order):
        run = max(run, min(1.0, (m - r) * ps[k]))
        out[k] = run
    return out


def ledger_stats(led: Ledger, eom: pd.Series | None) -> dict[str, Any]:
    """Every reported statistic of one arm in one window."""
    net = led.net
    trades = led.trades
    out: dict[str, Any] = {
        "triggers": led.triggers,
        "trades": len(trades),
        "sessions": len(net),
        "skipped": dict(led.skipped),
        "daily": floored_t(net),
        "daily_gross": floored_t(led.gross),
        "daily_net_sum_bp": float(net.sum()),
        "daily_stress_net_sum_bp": float((net - led.stress).sum()),
        "daily_stress": floored_t(net - led.stress),
    }
    srt = np.sort(net)
    out["daily_mean_ex_best5"] = float(np.mean(srt[:-5])) if len(srt) > 5 else math.nan
    years = np.array([d.year for d in led.days])
    total = float(net.sum())
    by_year: dict[str, Any] = {}
    for y in sorted(set(years.tolist())):
        ys = float(net[years == y].sum())
        ty = [t for t in trades if led.days[t.entry].year == y]
        by_year[str(y)] = {
            "net_sum_bp": ys,
            "share_of_net": ys / total if total > 0 else math.nan,
            "trades": len(ty),
            "net_bp_per_trade": float(np.mean([t.net for t in ty])) if ty else math.nan,
        }
    out["by_year"] = by_year
    shares = [v["share_of_net"] for v in by_year.values() if math.isfinite(v["share_of_net"])]
    out["max_year_share"] = max(shares) if shares else math.nan
    if eom is not None:
        e = eom.reindex(pd.Index(led.days)).fillna(0.0).to_numpy(dtype=float)
        if np.std(net) > 0 and np.std(e) > 0:
            out["corr_eom1"] = float(np.corrcoef(net, e)[0, 1])
    if trades:
        g = np.array([t.gross for t in trades])
        c = np.array([t.cost for t in trades])
        s = np.array([t.stress for t in trades])
        nn = g - c
        sd = float(np.std(nn, ddof=1)) if len(nn) > 1 else math.nan
        top = np.sort(nn)[::-1][:5]
        tot = float(nn.sum())
        longs = [t.net for t in trades if t.sign > 0]
        shorts = [t.net for t in trades if t.sign < 0]
        out["trade"] = {
            "gross_bp": float(g.mean()),
            "net_bp": float(nn.mean()),
            "round_trip_bp": float(c.mean()),
            "gross_over_rt": float(g.mean() / c.mean()) if c.mean() > 0 else math.nan,
            "stress_net_bp": float((nn - s).mean()),
            "sd_net_bp": sd,
            "t": float(nn.mean() / (sd / math.sqrt(len(nn)))) if sd > 0 else math.nan,
            "hit_rate": float((nn > 0).mean()),
            "top5_share": float(top.sum() / tot) if tot > 0 else math.nan,
            "long_trades": len(longs),
            "short_trades": len(shorts),
            "long_net_bp": float(np.mean(longs)) if longs else math.nan,
            "short_net_bp": float(np.mean(shorts)) if shorts else math.nan,
            "mean_sessions": float(np.mean([t.exit - t.entry for t in trades])),
            "extended_trades": int(sum(t.triggers > 1 for t in trades)),
        }
    return out


def subperiod_signs(led: Ledger, periods: Sequence[tuple[date, date]]) -> list[bool]:
    """Daily-net mean positive in each period."""
    days = np.array(led.days)
    out = []
    for lo, hi in periods:
        sel = (days >= lo) & (days <= hi)
        out.append(bool(sel.any() and led.net[sel].mean() > 0))
    return out


def window_years(name: str) -> float:
    """Length of a window in years."""
    lo, hi = WINDOWS[name]
    return ((hi - lo).days + 1) / 365.25


def l0_gates(dev: Mapping[str, Any], dev_led: Ledger) -> dict[str, Any]:
    """Ruling 15: PROCESS section 1 L0 gates on development."""
    signs = subperiod_signs(dev_led, SUBPERIODS)
    tr = dev.get("trade", {})
    t = dev["daily"].get("t_floored", math.nan)
    n = dev["trades"]
    out: dict[str, Any] = {"subperiod_positive": signs}
    out["t_ge_2"] = bool(math.isfinite(t) and t >= T_GATE)
    out["subperiods_2_of_3"] = sum(signs) >= 2
    ratio = tr.get("gross_over_rt", math.nan)
    out["gross_ge_3x_rt"] = bool(math.isfinite(ratio) and ratio >= GROSS_MULTIPLE)
    if tr and n > 1:
        exp_n = n * window_years("validation") / window_years("development")
        mde = 2.0 * tr["sd_net_bp"] / math.sqrt(exp_n)
        out["validation_mde_bp"] = mde
        out["expected_validation_trades"] = exp_n
        out["mde_le_dev_mean"] = bool(mde <= tr["net_bp"])
    else:
        out["mde_le_dev_mean"] = False
    out["underpowered"] = n < MIN_TRADES
    core = out["t_ge_2"] and out["subperiods_2_of_3"] and out["gross_ge_3x_rt"]
    out["passes_l0"] = bool(core and out["mde_le_dev_mean"] and not out["underpowered"])
    return out


def admission(st: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Ruling 16: batch 16 book admission on development and validation, plus recent net > 0."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def corr_ok(s: Mapping[str, Any]) -> bool:
        c = s.get("corr_eom1", math.nan)
        return bool(math.isfinite(c) and abs(c) < ADMIT_CORR)

    chk = {
        "dev_net_positive": dev["daily_net_sum_bp"] > 0,
        "val_net_positive": val["daily_net_sum_bp"] > 0,
        "dev_t_ge_1": bool(dev["daily"].get("t_floored", -math.inf) >= ADMIT_T),
        "dev_ex_best5_positive": bool(dev["daily_mean_ex_best5"] > 0),
        "val_ex_best5_positive": bool(val["daily_mean_ex_best5"] > 0),
        "dev_year_share_le_40pct": bool(dev["max_year_share"] <= SHARE_DEV),
        "val_year_share_le_60pct": bool(val["max_year_share"] <= SHARE_VAL),
        "eom1_corr_lt_0_3": corr_ok(dev) and corr_ok(val),
        "recent_net_positive": rec["daily_net_sum_bp"] > 0,
    }
    return {"checks": chk, "book_candidate": all(chk.values())}


# ---------------------------------------------------------------------------------------------
# Shared readers
# ---------------------------------------------------------------------------------------------


@cache
def order_cost_bp(root: str) -> float:
    """desk-v1 cost of one order of one USD 3k DV01 unit (never printed or written)."""
    return desk_cost.load()[root].order_cost_bp(desk_cost.DECISION_K)


@cache
def gsw_curve() -> pd.DataFrame:
    """The GSW curve, rows dated before the seal only."""
    c = load_gsw_curve()
    c = c.loc[c["date"] < pd.Timestamp(SEAL, tz="UTC")]
    note_loaded(c["date"], "gsw")
    return c


@cache
def exclusion_days() -> frozenset[date]:
    """Ruling 3: sessions with an ``exclude`` row in ``configs/data_quality.csv``."""
    q = pd.read_csv(CONFIG_DIR / "data_quality.csv", dtype=str)
    q = q.loc[q["action"] == "exclude"]
    out: set[date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        out |= {d.date() for d in pd.date_range(a, b) if d.date() < SEAL}
    return frozenset(out)


@cache
def zn_marks() -> pd.DataFrame:
    """ZN 15:00 marks of the shared harness (``ustalpha.screen.marks``) through 2024-12-31."""
    m = screen_marks.treasury_marks(["ZN"], sample="recent")
    m = m.loc[~m["session_date"].isin(exclusion_days())].reset_index(drop=True)
    note_loaded(m["session_date"], "treasury_marks ZN")
    return m


def eom_proxy(name: str) -> pd.Series:
    """Ruling 16: daily net of the harness's EOM-1 H1 proxy (long ZN, last 3 sessions)."""
    s = eom1_mtm(name)
    note_loaded(s.index, "eom1 proxy")
    return s


# ---------------------------------------------------------------------------------------------
# MBS-1 (rulings 6-9)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class DailyMarket:
    """15:00 marks, P(15:01) per contract and conversions on the ZN session calendar."""

    days: tuple[date, ...]
    front: IntArray  # rolls_volume front instrument id per session
    dy_bp: FloatArray  # 15:00-to-15:00 yield change of the front (NaN after a roll gap)
    dv01: FloatArray  # price bp per yield bp (RISK-1), per session
    mark: Mapping[tuple[int, int], float]  # (session index, instrument id) -> 15:00 mark
    after: Mapping[tuple[int, int], float]  # (session index, instrument id) -> P(15:01)
    cost_bp: float
    tick_pts: float

    def bp(self, i: int) -> float:
        """Yield bp per price point at session ``i``'s conversion."""
        return 100.0 / float(self.dv01[i])

    def tick_bp(self, i: int) -> float:
        """One tick in yield bp per unit at session ``i``."""
        return self.tick_pts * self.bp(i)


def mbs_triggers(
    dy: FloatArray, threshold: float = MBS_THRESHOLD_BP, lookback: int = MBS_LOOKBACK
) -> IntArray:
    """Ruling 6: yield-break direction per session (+1 up, -1 down, 0 none); causal.

    With Y the running sum of the 15:00-to-15:00 yield changes, session t fires +1 when
    dy(t) > threshold, Y(t) > max(Y(t-lookback..t-1)) and Y(t-1) - Y(t-lookback-1) > 0 (the
    mirror for -1). Uses only dy(0..t).
    """
    n = len(dy)
    y = np.cumsum(np.nan_to_num(dy, nan=0.0))
    out = np.zeros(n, dtype=np.int64)
    for t in range(lookback + 1, n):
        d = dy[t]
        if not np.isfinite(d) or abs(d) <= threshold:
            continue
        past = y[t - lookback : t]
        trend = y[t - 1] - y[t - lookback - 1]
        if d > 0 and y[t] > past.max() and trend > 0:
            out[t] = 1
        elif d < 0 and y[t] < past.min() and trend < 0:
            out[t] = -1
    return out


def scheduled_exit(front: IntArray, i: int, hold: int, last: int, contract: int) -> int:
    """Ruling 8: last session <= min(i + hold, last) up to which ``contract`` stays the front."""
    e = i
    for k in range(i + 1, min(i + hold, last) + 1):
        if front[k] != contract:
            break
        e = k
    return e


def run_mbs(
    mk: DailyMarket, side: IntArray, hold: int, span: tuple[int, int], *, root: str
) -> Ledger:
    """Ruling 7-8: trade ``side`` (position sign per session's 15:00 decision) on ``span``.

    A decision known at the 15:00 mark of session i enters at P(15:01) of i in the front of
    session i+1 and exits at the 15:00 mark of the scheduled exit session (``hold`` sessions on,
    truncated at the held contract's last front session and at the window's last session). A
    same-sign decision while open extends the exit (no orders); an opposite one closes the
    position at P(15:01) and reverses, unless the position is due to exit at that mark.
    """
    i0, i1 = span
    led = empty_ledger(mk.days[i0 : i1 + 1])
    pos: Trade | None = None
    last_px, last_i = math.nan, -1

    def order(i: int, trade: Trade) -> None:
        trade.cost += mk.cost_bp
        trade.stress += mk.tick_bp(i)
        led.cost[i - i0] += mk.cost_bp
        led.stress[i - i0] += mk.tick_bp(i)

    def book(i: int, trade: Trade, px: float) -> None:
        nonlocal last_px, last_i
        g = trade.sign * (px - last_px) * mk.bp(last_i)
        trade.gross += g
        led.gross[i - i0] += g
        last_px, last_i = px, i

    for i in range(i0, i1 + 1):
        if pos is not None:
            book(i, pos, mk.mark[(i, pos.contract)])
        s = int(side[i]) if i < i1 else 0
        if s != 0:
            led.triggers += 1
        if pos is not None:
            if s == pos.sign:
                new_exit = scheduled_exit(mk.front, i, hold, i1, pos.contract)
                if new_exit > i:
                    pos.exit = max(pos.exit, new_exit)
                    pos.triggers += 1
                    s = 0
            flip = s == -pos.sign and pos.exit > i and i < i1
            if flip and (px := mk.after.get((i, pos.contract))) is not None:
                book(i, pos, px)
            if flip or pos.exit <= i or i == i1:
                order(i, pos)
                pos.exit = i
                led.trades.append(pos)
                pos = None
        if s != 0 and pos is None and i < i1:
            c = int(mk.front[i + 1])
            px = mk.after.get((i, c))
            if px is None:
                led.skipped["no_entry_price"] += 1
                continue
            exit_i = max(scheduled_exit(mk.front, i, hold, i1, c), i + 1)
            pos = Trade(root=root, sign=s, entry=i, exit=exit_i, contract=c)
            last_px, last_i = px, i
            order(i, pos)
    for t in led.trades:
        t.entry -= i0
        t.exit -= i0
    return led


_MBS_SQL: Final = """
WITH b AS (
    SELECT session_date, instrument_id, ts_event, close,
        hour(timezone('America/New_York', ts_event)) * 60
            + minute(timezone('America/New_York', ts_event)) AS ny_min,
        CAST(timezone('America/New_York', ts_event) AS DATE) AS ny_day
    FROM read_parquet($path, hive_partitioning = true)
    WHERE year BETWEEN 2010 AND $y1 AND session_date < $seal
)
SELECT session_date, instrument_id,
    arg_max(close, ts_event) FILTER (WHERE ny_min BETWEEN 840 AND 899) AS mark_px,
    arg_max(close, ts_event) FILTER (WHERE ny_min BETWEEN $a0 AND $a1) AS after_px
FROM b
WHERE ny_min BETWEEN 840 AND $a1 AND ny_day = session_date
GROUP BY session_date, instrument_id
"""


@cache
def mbs_bars(root: str) -> pd.DataFrame:
    """Per (session, contract): 15:00 mark and P(15:01) from ``norm/v1/ohlcv-1m`` (ruling 7)."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    with connect_utc() as con:
        out = con.execute(
            _MBS_SQL,
            {
                "path": str(path),
                "y1": LAST_YEAR,
                "seal": SEAL,
                "a0": AFTER_FIRST_MIN,
                "a1": AFTER_LAST_MIN,
            },
        ).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    note_loaded(out["session_date"], f"ohlcv-1m {root}")
    return out


@cache
def mbs_market(root: str = "ZN") -> DailyMarket:
    """The ZN daily market of MBS-1 (harness marks + per-contract 15:00/15:01 prices)."""
    m = zn_marks()
    days = tuple(m["session_date"])
    idx = {d: i for i, d in enumerate(days)}
    bars = mbs_bars(root)
    bars = bars.loc[bars["session_date"].isin(idx)]
    keys = [
        (idx[d], int(k)) for d, k in zip(bars["session_date"], bars["instrument_id"], strict=True)
    ]
    mark = {k: float(v) for k, v in zip(keys, bars["mark_px"], strict=True) if math.isfinite(v)}
    after = {k: float(v) for k, v in zip(keys, bars["after_px"], strict=True) if math.isfinite(v)}
    return DailyMarket(
        days=days,
        front=m["instrument_id"].to_numpy(dtype=np.int64),
        dy_bp=m["dy_bp"].to_numpy(dtype=float),
        dv01=m["dv01_bp"].to_numpy(dtype=float),
        mark=mark,
        after=after,
        cost_bp=order_cost_bp(root),
        tick_pts=TICK_PTS[root],
    )


def window_index(days: Sequence[date], name: str) -> tuple[int, int]:
    """First and last index of ``days`` inside the window."""
    lo, hi = WINDOWS[name]
    arr = np.array(days)
    sel = np.flatnonzero((arr >= lo) & (arr <= hi))
    return int(sel[0]), int(sel[-1])


def mbs_arm(hold: int, *, delay: int = 0) -> dict[str, Ledger]:
    """MBS-1 ledgers per window: hold ``hold`` sessions in the break's direction (short on up)."""
    mk = mbs_market()
    side = -mbs_triggers(mk.dy_bp)
    if delay:
        side = np.r_[np.zeros(delay, dtype=np.int64), side[:-delay]]
    return {w: run_mbs(mk, side, hold, window_index(mk.days, w), root="ZN") for w in WINDOWS}


def mbs_diagnostics() -> dict[str, Any]:
    """Data checks of MBS-1: mark agreement and trigger counts (no returns)."""
    mk = mbs_market()
    m = zn_marks()
    agree = [
        abs(mk.mark.get((i, int(c)), math.nan) - float(px)) < 1e-9
        for i, (c, px) in enumerate(zip(m["instrument_id"], m["mark_px"], strict=True))
    ]
    trig = mbs_triggers(mk.dy_bp)
    out: dict[str, Any] = {
        "sessions": len(mk.days),
        "front_mark_equals_harness_share": float(np.mean(agree)),
        "roll_gap_sessions": int(np.isnan(mk.dy_bp[1:]).sum()),
        "missing_after_price_front": int(
            sum((i, int(c)) not in mk.after for i, c in enumerate(mk.front))
        ),
    }
    for w in WINDOWS:
        i0, i1 = window_index(mk.days, w)
        t = trig[i0 : i1 + 1]
        out[f"{w}_triggers_up"] = int((t > 0).sum())
        out[f"{w}_triggers_down"] = int((t < 0).sum())
        big = np.abs(np.nan_to_num(mk.dy_bp[i0 : i1 + 1])) > MBS_THRESHOLD_BP
        out[f"{w}_moves_over_8bp"] = int(big.sum())
    return out


# ---------------------------------------------------------------------------------------------
# SPK-2 (rulings 10-12)
# ---------------------------------------------------------------------------------------------


@cache
def speeches() -> pd.DataFrame:
    """Board speeches and testimony dated before 2025-01-01."""
    s = pd.read_csv(DATA_DIR / "speeches" / "fed_board_speeches.csv", comment="#", dtype=str)
    s = before_seal(s, "date", "speeches")
    s["ts"] = pd.to_datetime(s["ts_utc"], utc=True)
    for c in ("in_blackout", "prerecorded"):
        s[c] = s[c].str.lower().eq("true")
    return s.sort_values(["ts", "date"], kind="stable").reset_index(drop=True)


def ny_ns(day: str, clock: str) -> int:
    """UTC ns of a New York wall-clock time on an ISO date."""
    t = pd.Timestamp(f"{day} {clock}").tz_localize(NY).tz_convert("UTC")
    return int(t.as_unit("ns").value)


@cache
def releases() -> tuple[npt.NDArray[np.int64], tuple[str, ...]]:
    """Ruling 11: scheduled 08:30, 10:00, 13:00 and 14:00 release instants (UTC ns, sorted)."""
    items: list[tuple[int, str]] = []
    bls = before_seal(
        pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv", dtype=str), "date", "bls"
    )
    items += [
        (ny_ns(d, t), f"0830_{e}")
        for d, t, e in zip(bls["date"], bls["time_et"], bls["event"], strict=True)
    ]
    ten = before_seal(
        pd.read_csv(CONFIG_DIR / "events" / "us_1000_rule_releases.csv", dtype=str), "date", "r10"
    )
    items += [
        (ny_ns(d, t), f"1000_{e}")
        for d, t, e in zip(ten["date"], ten["time_et"], ten["event"], strict=True)
    ]
    auc = before_seal(
        pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str),
        "auction_date",
        "auctions",
    )
    auc = auc.loc[auc["closing_time_comp"].str.strip().eq("01:00 PM")]
    items += [(ny_ns(d, "13:00"), "1300_auction") for d in sorted(set(auc["auction_date"]))]
    fd = before_seal(
        pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv", dtype=str), "date", "fomc"
    )
    fd = fd.loc[fd["kind"].isin(["statement", "minutes"])]
    items += [
        (ny_ns(d, "14:00"), f"1400_fomc_{k}") for d, k in zip(fd["date"], fd["kind"], strict=True)
    ]
    items.sort()
    return np.array([a for a, _ in items], dtype=np.int64), tuple(b for _, b in items)


def release_hit(rel_ns: npt.NDArray[np.int64], s_ns: int) -> bool:
    """A release instant in [S - 5m, S + 16m]."""
    lo = np.searchsorted(rel_ns, s_ns - PRE_MIN * MIN_NS, side="left")
    hi = np.searchsorted(rel_ns, s_ns + ENTRY_MIN * MIN_NS, side="right")
    return bool(hi > lo)


def spk_items(sessions: frozenset[date]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Ruling 10-11: the eligible SPK-2 items and the count dropped at each step."""
    s = speeches()
    s = s.loc[s["role"].isin(SPK_ROLES)].copy()
    counts: dict[str, int] = {"non_chair_board_items": len(s)}
    clock = s["ts"].dt.tz_convert(NY)
    s["ny_min"] = clock.dt.hour * 60 + clock.dt.minute
    s["day"] = clock.dt.date
    if not (clock.dt.strftime("%H:%M") == s["time_et"]).all():
        msg = "ts_utc disagrees with time_et"
        raise ValueError(msg)
    rel_ns, _ = releases()
    steps = (
        ("time_not_pdf", lambda f: f["time_source"].ne("pdf")),
        ("in_blackout", lambda f: f["in_blackout"]),
        ("outside_0800_1445", lambda f: ~f["ny_min"].between(SPK_FIRST_MIN, SPK_LAST_MIN)),
        ("not_a_session", lambda f: ~f["day"].isin(sessions) | f["day"].isin(exclusion_days())),
        (
            "release_in_window",
            lambda f: pd.Series(
                [release_hit(rel_ns, int(t.as_unit("ns").value)) for t in f["ts"]],
                index=f.index,
                dtype=bool,
            ),
        ),
    )
    for name, drop in steps:
        mask = drop(s)
        counts[name] = int(mask.sum())
        s = s.loc[~mask]
    keep: list[int] = []
    last_ns = -(10**30)
    for i, t in zip(s.index, s["ts"], strict=True):
        ns = int(t.as_unit("ns").value)
        if ns < last_ns + OVERLAP_MIN * MIN_NS:
            continue
        keep.append(i)
        last_ns = ns
    counts["overlap_120m"] = len(s) - len(keep)
    s = s.loc[keep]
    counts["eligible"] = len(s)
    return s.reset_index(drop=True), counts


def price_at(ts_ns: npt.NDArray[np.int64], close: FloatArray, t_ns: int) -> float | None:
    """Ruling 12: close of the last bar starting strictly before t, at most 5 minutes back."""
    j = int(np.searchsorted(ts_ns, t_ns, side="left")) - 1
    if j < 0 or ts_ns[j] < t_ns - SEARCH_MIN * MIN_NS:
        return None
    return float(close[j])


def spk_event(
    ts_ns: npt.NDArray[np.int64], close: FloatArray, s_ns: int
) -> tuple[int, float, float] | str:
    """Ruling 12: (sign, entry price, exit price) of one item, or the reason it is not traded."""
    p0 = price_at(ts_ns, close, s_ns)
    p15 = price_at(ts_ns, close, s_ns + SIGNAL_MIN * MIN_NS)
    p16 = price_at(ts_ns, close, s_ns + ENTRY_MIN * MIN_NS)
    p120 = price_at(ts_ns, close, s_ns + EXIT_MIN * MIN_NS)
    if p0 is None or p15 is None or p16 is None or p120 is None:
        return "missing_price"
    m = p15 - p0
    if m == 0:
        return "m_zero"
    return (1 if m > 0 else -1), p16, p120


_BARS_SQL: Final = """
SELECT ts, close, session_date, instrument_id
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND session_date < $seal AND session_date IN (
    SELECT UNNEST($days::DATE[]))
    AND hour(timezone('America/New_York', ts)) BETWEEN 7 AND 17
ORDER BY ts
"""


@cache
def front_bars(root: str, days: tuple[date, ...]) -> pd.DataFrame:
    """Front-contract 1-minute bars (``panels/rates_1m``) of ``root`` on ``days``, 07-17 NY."""
    version = store.latest_version("rates_1m", DATA_DIR)
    path = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}" / "**" / "*.parquet"
    with connect_utc() as con:
        out = con.execute(
            _BARS_SQL, {"path": str(path), "y1": LAST_YEAR, "seal": SEAL, "days": list(days)}
        ).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    out["ts"] = pd.to_datetime(out["ts"], utc=True)
    note_loaded(out["session_date"], f"rates_1m {root}")
    return out


@cache
def rolls_front(root: str) -> dict[date, int]:
    """Front instrument per session from ``ref/v1/rolls_volume.parquet`` (before the seal)."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet",
        filters=[("root", "=", root), ("session_date", "<", pd.Timestamp(SEAL))],
    )
    r = r.loc[r["front_id"].notna()]
    days = pd.to_datetime(r["session_date"]).dt.date
    note_loaded(days, f"rolls {root}")
    return dict(zip(days, r["front_id"].astype(np.int64), strict=True))


def spk_arm(root: str) -> tuple[dict[str, Ledger], dict[str, Any]]:
    """SPK-2 ledgers per window for ``root`` and the item accounting."""
    m = zn_marks()
    sessions = frozenset(m["session_date"])
    items, counts = spk_items(sessions)
    days = tuple(sorted(set(items["day"])))
    bars = front_bars(root, days)
    fronts = rolls_front(root)
    by_day = dict(list(bars.groupby("session_date")))
    dv01 = futures_dv01_bp_series(root, list(days), curve=gsw_curve())
    dv01_by_day = dict(zip(days, dv01.to_numpy(dtype=float), strict=True))
    cost = order_cost_bp(root)
    reasons: Counter[str] = Counter()
    events: list[tuple[date, int, float, float]] = []  # day, sign, gross, stress
    front_mismatch = 0
    for day, t in zip(items["day"], items["ts"], strict=True):
        g = by_day.get(day)
        if g is None:
            reasons["missing_price"] += 1
            continue
        if int(g["instrument_id"].iloc[0]) != fronts.get(day, -1):
            front_mismatch += 1
        ts_ns = np.asarray(pd.DatetimeIndex(g["ts"]).as_unit("ns").asi8, dtype=np.int64)
        res = spk_event(ts_ns, g["close"].to_numpy(dtype=float), int(t.as_unit("ns").value))
        if isinstance(res, str):
            reasons[res] += 1
            continue
        sign, p16, p120 = res
        bp = 100.0 / dv01_by_day[day]
        events.append((day, sign, sign * (p120 - p16) * bp, 2 * TICK_PTS[root] * bp))
    ledgers: dict[str, Ledger] = {}
    for w, (lo, hi) in WINDOWS.items():
        cal = sorted({d for d in sessions if lo <= d <= hi} | {e[0] for e in events})
        cal = [d for d in cal if lo <= d <= hi]
        led = empty_ledger(cal)
        pos = {d: i for i, d in enumerate(cal)}
        for day, sign, gross, stress in events:
            if not lo <= day <= hi:
                continue
            i = pos[day]
            tr = Trade(root=root, sign=sign, entry=i, exit=i, gross=gross, cost=2 * cost)
            tr.stress = stress
            led.trades.append(tr)
            led.gross[i] += gross
            led.cost[i] += 2 * cost
            led.stress[i] += stress
            led.triggers += 1
        ledgers[w] = led
    info = {
        **counts,
        **{f"not_traded_{k}": v for k, v in reasons.items()},
        "panel_front_differs_from_rolls": front_mismatch,
        "eligible_by_window": {
            w: int(sum(lo <= d <= hi for d in items["day"])) for w, (lo, hi) in WINDOWS.items()
        },
        "eligible_by_role": {str(k): int(v) for k, v in items["role"].value_counts().items()},
    }
    return ledgers, info


# ---------------------------------------------------------------------------------------------
# Run and output
# ---------------------------------------------------------------------------------------------


def clean(obj: Any) -> Any:
    """JSON-ready copy without non-finite numbers (dropped) or numpy scalars."""
    if isinstance(obj, Mapping):
        out = {}
        for k, v in obj.items():
            c = clean(v)
            if c is not None:
                out[str(k)] = c
        return out
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj if clean(v) is not None]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        return round(float(obj), 6) if math.isfinite(float(obj)) else None
    return obj


def code_hash() -> str:
    """sha256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(
    cid: str, st: Mapping[str, Mapping[str, Any]], extra: Mapping[str, Any], code: str
) -> list[Row]:
    """Rows for ``trials.jsonl`` (finite values only; schema of ``claude/b37a``)."""
    rows: list[Row] = []

    def add(sample: str, metric: str, value: Any, unit: str, n: int) -> None:
        if value is None:
            return
        v = float(value)
        if not math.isfinite(v):
            return
        rows.append({
            "candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
            "value": round(v, 6), "unit": unit, "n_obs": int(n), "cost_id": COST_ID,
            "code": code, "status": "ok", "note": NOTE,
        })  # fmt: skip

    for sample, s in st.items():
        n = int(s["trades"])
        add(sample, "n", n, "count", n)
        add(sample, "triggers", s["triggers"], "count", n)
        tr = s.get("trade", {})
        for m, u in (
            ("gross_bp", "bp"), ("net_bp", "bp"), ("round_trip_bp", "bp"),
            ("stress_net_bp", "bp"), ("gross_over_rt", "ratio"), ("t", "t"),
            ("top5_share", "ratio"), ("hit_rate", "ratio"),
            ("long_net_bp", "bp"), ("short_net_bp", "bp"),
        ):  # fmt: skip
            add(sample, f"{m}_per_trade" if u == "bp" else f"trade_{m}", tr.get(m), u, n)
        dl = s["daily"]
        add(sample, "daily_net_mean_bp", dl.get("mean"), "bp", s["sessions"])
        add(sample, "daily_t_floored", dl.get("t_floored"), "t", s["sessions"])
        add(sample, "daily_t_nw21", dl.get("t_nw21"), "t", s["sessions"])
        add(sample, "gross_daily_t_floored", s["daily_gross"].get("t_floored"), "t", s["sessions"])
        add(sample, "stress_daily_t_floored", s["daily_stress"].get("t_floored"), "t", n)
        add(sample, "corr_eom1", s.get("corr_eom1"), "corr", s["sessions"])
        for y, v in s["by_year"].items():
            add(sample, f"net_bp_per_trade_{y}", v.get("net_bp_per_trade"), "bp", v["trades"])
    dev_n = int(st["development"]["trades"])
    add("development", "holm_p", extra["holm_p"], "p", dev_n)
    add("development", "l0_pass", float(extra["l0"]["passes_l0"]), "pass", dev_n)
    mde = extra["l0"].get("validation_mde_bp")
    add("development", "validation_mde_bp_per_trade", mde, "bp", dev_n)
    val_n = int(st["validation"]["trades"])
    add("validation", "book_candidate", float(extra["admission"]["book_candidate"]), "pass", val_n)
    return rows


def run() -> dict[str, Any]:
    """Screen every arm in every window, write ``results.json`` and ``trials.jsonl``."""
    code = code_hash()
    eoms = {w: eom_proxy(w) for w in WINDOWS}
    spk_zn, spk_info_zn = spk_arm("ZN")
    spk_zf, spk_info_zf = spk_arm("ZF")
    arms: dict[str, dict[str, tuple[str, dict[str, Ledger]]]] = {
        "MBS-1": {
            "MBS-1/H1/b41a1": ("H1: ZN, hold 1 session", mbs_arm(1)),
            "MBS-1/S1/b41a1": ("S1: ZN, hold 3 sessions", mbs_arm(3)),
        },
        "SPK-2": {
            "SPK-2/H1/b41a1": ("H1: ZN, S+16m to S+120m", spk_zn),
            "SPK-2/S1/b41a1": ("S1: ZF, S+16m to S+120m", spk_zf),
        },
    }
    results: dict[str, Any] = {"run_id": RUN_ID, "cost_id": COST_ID, "cards": {}}
    rows: list[Row] = []
    for card, card_arms in arms.items():
        res: dict[str, Any] = {"arms": {}}
        stats: dict[str, dict[str, Any]] = {}
        for cid, (label, leds) in card_arms.items():
            st = {w: ledger_stats(leds[w], eoms[w]) for w in WINDOWS}
            gates = l0_gates(st["development"], leds["development"])
            signs = {
                w: subperiod_signs(
                    leds[w], [(date(y, 1, 1), date(y, 12, 31)) for y in range(lo.year, hi.year + 1)]
                )
                for w, (lo, hi) in WINDOWS.items()
                if w != "development"
            }
            stats[cid] = {
                "label": label,
                "windows": st,
                "l0": gates,
                "year_signs": signs,
                "admission": admission(st),
            }
        ps = {
            cid: p_two(v["windows"]["development"]["daily"].get("t_floored", math.nan))
            for cid, v in stats.items()
        }
        adj = holm(ps)
        for cid, v in stats.items():
            v["holm_p"] = adj[cid]
            v["p_raw"] = ps[cid]
            rows += trial_rows(cid, v["windows"], v, code)
        res["arms"] = stats
        results["cards"][card] = res
    results["cards"]["MBS-1"]["diagnostics"] = {
        "data": mbs_diagnostics(),
        "delay_1_session_H1": {
            w: ledger_stats(led, eoms[w]) for w, led in mbs_arm(1, delay=1).items()
        },
        "S2": "not run: no FRED MORTGAGE30US series on disk",
    }
    results["cards"]["SPK-2"]["items"] = {"ZN": spk_info_zn, "ZF": spk_info_zf}
    results["sealed_max"] = max(SEALED_MAX).isoformat()
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1, sort_keys=True) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def summary(results: Mapping[str, Any]) -> str:
    """One line per arm and window: trades, net bp per trade, floored daily t (no levels)."""
    lines = []
    for card in results["cards"].values():
        for cid, a in card["arms"].items():
            parts = []
            for w in WINDOWS:
                s = a["windows"][w]
                net = s.get("trade", {}).get("net_bp", math.nan)
                t = s["daily"].get("t_floored", math.nan)
                parts.append(f"{w[:3]} n={s['trades']} net={net:.3f} t={t:.2f}")
            l0 = a["l0"]["passes_l0"]
            book = a["admission"]["book_candidate"]
            lines.append(f"{cid}: {'; '.join(parts)}; L0={l0} book={book} holm={a['holm_p']:.3f}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary(run()))
