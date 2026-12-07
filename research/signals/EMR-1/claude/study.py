"""EMR-1 round 1 (Claude): code identity check of the equity month-end reversal in ZF.

Implements definitions 1-10 of `research/signals/EMR-1/README.md` on the study extract read through
`ustalpha.studies.emr1` (sessions 2010-06-07..2023-03-17; holdout rows absent). This round is a
code identity check, not a study of the effect: it reproduces Fable's replica R0, reports H1 as
registered with S1-S3, the descriptions, a causality self-check and the exclusion table, and
exposes the pure trade function `emr1_trades` that the one holdout run will call.

Run: `USTALPHA_DATA_DIR=<extract> uv run --locked python research/signals/EMR-1/claude/study.py`.
Writes results.json, trades.csv and trials.jsonl next to this file.

Units: gross, cost and net are yield bp per trade (price return / fixed duration, ZF 4.1, ZN 6.3);
USD = 3,000 x net bp at USD 3k DV01 per order. x is the ES month return in percent. Times: bars are
stamped at their UTC start and converted to America/New_York; ZF `session_date` is the CME session,
ES `session_date` is the New York date. Every position uses data up to its entry mark only.
"""

import hashlib
import json
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261206"
DURATION: Final[dict[str, float]] = {"ZF": 4.1, "ZN": 6.3}  # registration definition 8
CLOCK_MOVE: Final = pd.Period("2021-01", freq="M")  # first month at the 16:00 index clock (def 1)
CLOCKS: Final = ("registered", "15:00")
ES_MARKS: Final = ("clock-5", "14:55")
MIN_1500: Final = 15 * 60
MIN_1600: Final = 16 * 60
MIN_1000: Final = 10 * 60
ES_1454: Final = 14 * 60 + 54  # bar starting 14:54, its close is the 14:55 price
STRESS_FEE_USD: Final = 2.50  # tick-v1: USD 2.50 per contract per round trip
POINT_USD: Final = 1000.0  # ZF and ZN: USD per price point per contract (face USD 100k)
DECISION_K: Final = 3.0  # USD k DV01 per order, the only size reported
CORR_SESSIONS: Final = 63  # stock-bond correlation look-back (README section 3)

RATE_COLS: Final = ("ts", "session_date", "instrument_id", "symbol", "open", "is_front")
ES_COLS: Final = ("ts", "session_date", "instrument_id", "symbol", "open", "close")

REASON_NO_E: Final = "no session in the month with a ZF front mark and an ES mark"
REASON_NO_PREV: Final = "no previous month end (ES start mark) in the data"
REASON_NO_E1: Final = "no later session with a ZF front mark (no E+1)"
REASON_X0: Final = "x = 0"
REASON_NO_ENTRY: Final = "no entry mark on E in the exit session's front"
REASON_OUTSIDE: Final = "E outside [start, end]"


# ---------------------------------------------------------------------------------------------
# Clocks (definitions 1 and 3)
# ---------------------------------------------------------------------------------------------


def index_clock(month: pd.Period, clock: str) -> int:
    """Index clock of month ``month`` in minutes after New York midnight (definition 1).

    Args:
        month: calendar month of the entry session E.
        clock: ``"registered"`` (15:00 to 2020-12, 16:00 from 2021-01) or ``"15:00"`` throughout.

    Returns:
        900 for 15:00 or 960 for 16:00.
    """
    match clock:
        case "15:00":
            return MIN_1500
        case "registered":
            return MIN_1500 if month < CLOCK_MOVE else MIN_1600
        case _:
            msg = f"clock must be one of {CLOCKS}, got {clock!r}"
            raise ValueError(msg)


def es_mark_minute(clock_min: int, es_mark: str) -> int:
    """Start minute of the ES bar whose close is the ES mark (definition 3).

    Args:
        clock_min: index clock in minutes after New York midnight.
        es_mark: ``"clock-5"`` (bar starting six minutes before the clock: 14:54 or 15:54) or
            ``"14:55"`` (Fable's sketch: the 14:54 bar at every clock).

    Returns:
        Minutes after New York midnight of the bar start.
    """
    match es_mark:
        case "clock-5":
            return clock_min - 6
        case "14:55":
            return ES_1454
        case _:
            msg = f"es_mark must be one of {ES_MARKS}, got {es_mark!r}"
            raise ValueError(msg)


def _hm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


# ---------------------------------------------------------------------------------------------
# Mark tables (definitions 2-4) built once from the bars passed in
# ---------------------------------------------------------------------------------------------


def _check(frame: pd.DataFrame, cols: Sequence[str], name: str) -> None:
    missing = [c for c in cols if c not in frame.columns]
    if missing:
        msg = f"{name} lacks columns {missing}"
        raise KeyError(msg)
    if frame.empty:
        msg = f"{name} is empty"
        raise ValueError(msg)
    if getattr(frame["ts"].dt, "tz", None) is None:
        msg = f"{name}['ts'] must be tz-aware UTC"
        raise ValueError(msg)


def _ny_minute(ts: pd.Series) -> pd.Series:
    local = ts.dt.tz_convert(NY)
    return local.dt.hour * 60 + local.dt.minute


def _as_date(values: pd.Series) -> pd.Series:
    return pd.to_datetime(values).dt.date


@dataclass(frozen=True, slots=True, kw_only=True)
class Marks:
    """Mark tables of one rates root and ES, derived from the bars passed in (no I/O).

    Attributes:
        sessions: sorted CME session dates present in the rates bars.
        front: front contract (instrument id) per session.
        symbol: symbol per (session, instrument id).
        zf_open: open price per (session, instrument id, NY minute) for the minutes used.
        zf_ts: bar start (UTC) per (session, instrument id, NY minute).
        es_close: ES close per (NY date, NY minute) for the minutes used.
        es_day: per NY date: ES contract key, the day's first open and last close.
    """

    sessions: tuple[date, ...]
    front: dict[date, int]
    symbol: dict[tuple[date, int], str]
    zf_open: dict[tuple[date, int, int], float]
    zf_ts: dict[tuple[date, int, int], pd.Timestamp]
    es_close: dict[tuple[date, int], float]
    es_day: pd.DataFrame


def build_marks(rates: pd.DataFrame, es: pd.DataFrame) -> Marks:
    """Index the bars by session, contract and New York minute (pure; inputs not modified).

    Args:
        rates: 1-minute bars of one root in the extract's format (``ts`` UTC bar start,
            ``session_date`` CME session, ``instrument_id``, ``symbol``, ``open``, ``is_front``).
        es: ES 1-minute bars in the extract's format (``session_date`` = New York date).

    Returns:
        The mark tables used by `emr1_trades`.
    """
    _check(rates, RATE_COLS, "rates")
    _check(es, ES_COLS, "es")
    r = rates.loc[:, list(RATE_COLS)].assign(
        session_date=_as_date(rates["session_date"]), minute=_ny_minute(rates["ts"])
    )
    fr = r.loc[r["is_front"]].drop_duplicates(["session_date", "instrument_id"])
    if fr["session_date"].duplicated().any():
        msg = "more than one front contract on a session"
        raise ValueError(msg)
    keep = r.loc[r["minute"].isin([MIN_1000, MIN_1500, MIN_1600])]
    if keep.duplicated(["session_date", "instrument_id", "minute"]).any():
        msg = "duplicate rates bars for one session, contract and minute"
        raise ValueError(msg)
    keys = list(
        zip(keep["session_date"], keep["instrument_id"].astype(int), keep["minute"], strict=True)
    )
    sym = r.drop_duplicates(["session_date", "instrument_id"])
    e = es.loc[:, list(ES_COLS)].assign(
        session_date=_as_date(es["session_date"]), minute=_ny_minute(es["ts"])
    )
    e = e.sort_values("ts", kind="stable")
    if e.groupby("session_date")["instrument_id"].nunique().max() > 1:
        msg = "more than one ES contract on a New York date"
        raise ValueError(msg)
    emk = e.loc[e["minute"].isin([ES_1454, MIN_1500 - 6, MIN_1600 - 6])]
    if emk.duplicated(["session_date", "minute"]).any():
        msg = "duplicate ES bars for one date and minute"
        raise ValueError(msg)
    g = e.groupby("session_date", sort=True)
    es_day = pd.DataFrame(
        {
            "contract": g["instrument_id"].first().astype(int).astype(str)
            + "|"
            + g["symbol"].first().astype(str),
            "first_open": g["open"].first(),
            "last_close": g["close"].last(),
        }
    )
    return Marks(
        sessions=tuple(sorted(r["session_date"].unique())),
        front=dict(zip(fr["session_date"], fr["instrument_id"].astype(int), strict=True)),
        symbol=dict(
            zip(
                zip(sym["session_date"], sym["instrument_id"].astype(int), strict=True),
                sym["symbol"].astype(str),
                strict=True,
            )
        ),
        zf_open=dict(zip(keys, keep["open"].astype(float), strict=True)),
        zf_ts=dict(zip(keys, keep["ts"], strict=True)),
        es_close=dict(
            zip(
                zip(emk["session_date"], emk["minute"], strict=True),
                emk["close"].astype(float),
                strict=True,
            )
        ),
        es_day=es_day,
    )


def _front_has_mark(m: Marks, s: date, clock_min: int) -> bool:
    k = m.front.get(s)
    return k is not None and (s, k, clock_min) in m.zf_open


def month_end(m: Marks, month: pd.Period, clock_min: int, es_min: int) -> date | None:
    """E_m(c): last session of ``month`` with a ZF front mark at c and an ES mark (definition 4)."""
    cands = [
        s
        for s in m.sessions
        if s.year == month.year
        and s.month == month.month
        and _front_has_mark(m, s, clock_min)
        and (s, es_min) in m.es_close
    ]
    return max(cands) if cands else None


def next_session(m: Marks, e: date, clock_min: int) -> date | None:
    """E+1: first session after ``e`` on which the ZF front has a mark at c (definition 4)."""
    return next((s for s in m.sessions if s > e and _front_has_mark(m, s, clock_min)), None)


def es_return_pct(m: Marks, a: date, b: date, es_min: int) -> float:
    """ES return in percent from the mark on ``a`` to the mark on ``b`` (definition 5).

    Chained across the days in between inside one ES contract. At a change of the day's ES
    contract the move from the old contract's last close of the earlier day to the new
    contract's first open of the later day is dropped. Uses ES data up to the mark on ``b``.
    """
    day = m.es_day
    if a not in day.index or b not in day.index:
        msg = f"ES has no bars on {a} or {b}"
        raise KeyError(msg)
    span = day.loc[(day.index > a) & (day.index <= b)]
    growth, start, contract, prev = 1.0, m.es_close[a, es_min], day.loc[a, "contract"], a
    for d, row in zip(span.index, span.itertuples(index=False), strict=True):
        if row.contract != contract:
            growth *= float(day.loc[prev, "last_close"]) / start
            start, contract = float(row.first_open), row.contract
        prev = d
    growth *= m.es_close[b, es_min] / start
    return 100.0 * (growth - 1.0)


# ---------------------------------------------------------------------------------------------
# The trade function (definitions 1-8)
# ---------------------------------------------------------------------------------------------


def _months(start: date, end: date) -> pd.PeriodIndex:
    return pd.period_range(pd.Period(start, freq="M"), pd.Period(end, freq="M"), freq="M")


def _locate(m: Marks, month: pd.Period, *, clock: str, es_mark: str) -> dict[str, Any]:
    """E, E+1, the previous month end, x and the contract of one month (definitions 1-7)."""
    c = index_clock(month, clock)
    e_min = es_mark_minute(c, es_mark)
    in_month = [s for s in m.sessions if s.year == month.year and s.month == month.month]
    row: dict[str, Any] = {
        "month": str(month),
        "clock": _hm(c),
        "es_bar": _hm(e_min),
        "clock_min": c,
        "last_session": max(in_month) if in_month else None,
        "e": month_end(m, month, c, e_min),
    }
    if row["e"] is None:
        return row | {"reason": REASON_NO_E}
    row["e_is_last_session"] = row["e"] == row["last_session"]
    row["e_prev"] = month_end(m, month - 1, c, e_min)
    if row["e_prev"] is None:
        return row | {"reason": REASON_NO_PREV}
    row["x_pct"] = es_return_pct(m, row["e_prev"], row["e"], e_min)
    row["e1"] = next_session(m, row["e"], c)
    if row["e1"] is None:
        return row | {"reason": REASON_NO_E1}
    k = m.front[row["e1"]]
    return row | {
        "instrument_id": k,
        "contract": m.symbol[row["e1"], k],
        "front_on_e": m.front.get(row["e"]),
        "reason": None,
    }


def _price(m: Marks, row: dict[str, Any], *, root: str, start: date, end: date) -> dict[str, Any]:
    """Side and returns of a located month (definitions 6-8), or its exclusion reason."""
    e, e1, k, c = row["e"], row["e1"], row["instrument_id"], row["clock_min"]
    if row["x_pct"] == 0.0:
        return row | {"reason": REASON_X0}
    if (e, k, c) not in m.zf_open:
        return row | {"reason": REASON_NO_ENTRY}
    if m.symbol.get((e, k)) != row["contract"]:
        msg = f"contract {k} changes symbol between {e} and {e1}"
        raise ValueError(msg)
    side = -1 if row["x_pct"] > 0 else 1  # definition 6: short after an ES gain
    p_in, p_out = m.zf_open[e, k, c], m.zf_open[e1, k, c]
    dur = DURATION[root]
    p10 = m.zf_open.get((e1, k, MIN_1000))
    row |= {
        "side": side,
        "entry_time": m.zf_ts[e, k, c],
        "exit_time": m.zf_ts[e1, k, c],
        "entry_price": p_in,
        "exit_price": p_out,
        "long_bp": 1e4 * (p_out / p_in - 1.0) / dur,
        "gross_bp": side * 1e4 * (p_out / p_in - 1.0) / dur,
        "pre10_bp": np.nan if p10 is None else side * 1e4 * (p10 / p_in - 1.0) / dur,
        "post10_bp": np.nan if p10 is None else side * 1e4 * (p_out / p10 - 1.0) / dur,
    }
    return row | {"reason": None if start <= e <= end else REASON_OUTSIDE}


def _one_month(
    m: Marks, month: pd.Period, *, root: str, clock: str, es_mark: str, start: date, end: date
) -> dict[str, Any]:
    row = _locate(m, month, clock=clock, es_mark=es_mark)
    return row if row["reason"] is not None else _price(m, row, root=root, start=start, end=end)


TRADE_COLUMNS: Final = (
    "month",
    "e",
    "e1",
    "e_prev",
    "last_session",
    "e_is_last_session",
    "clock",
    "es_bar",
    "instrument_id",
    "contract",
    "front_on_e",
    "x_pct",
    "side",
    "entry_time",
    "exit_time",
    "entry_price",
    "exit_price",
    "long_bp",
    "gross_bp",
    "pre10_bp",
    "post10_bp",
    "reason",
)


def emr1_trades(
    rates: pd.DataFrame,
    es: pd.DataFrame,
    *,
    root: str,
    clock: str,
    es_mark: str,
    start: date,
    end: date,
) -> pd.DataFrame:
    """EMR-1 trades, one row per calendar month from ``start``'s month to ``end``'s month.

    Pure: no I/O, no global state, inputs are not modified. Implements definitions 1-8 of the
    pre-registration: the index clock c(m) of the entry month (``clock``), the ZF mark (open of
    the bar starting at c, no fallback), the ES mark (close of the bar starting at c - 6 min for
    ``es_mark="clock-5"``, the 14:54 bar for ``"14:55"``; no fallback), E as the last session of
    the month with both marks, E+1 as the next session with a front mark, x as the chained ES
    return from the previous month end at the same clock (contract-change gap dropped), the
    position -sign(x), the contract as E+1's front, and the gross in yield bp.

    Args:
        rates: 1-minute bars of ``root`` in the extract's format (front and second contract).
        es: ES 1-minute bars in the extract's format. Must also cover the previous month end.
        root: ``"ZF"`` (H1) or ``"ZN"`` (S2); sets the duration.
        clock: ``"registered"`` or ``"15:00"``.
        es_mark: ``"clock-5"`` or ``"14:55"``.
        start: first allowed date of E (inclusive).
        end: last allowed date of E (inclusive).

    Returns:
        One row per month: ``e``, ``e1`` (session dates), ``contract``, ``clock``, ``x_pct`` (ES
        month return, percent), ``side`` (+1 long, -1 short), ``entry_time``/``exit_time`` (UTC
        bar starts), ``gross_bp`` (yield bp), ``long_bp`` (the unsigned long return), the 10:00
        split ``pre10_bp``/``post10_bp``, ``entry_price`` (for the stress; not for publication)
        and ``reason`` (None for a trade, else why the month has no trade).
    """
    if root not in DURATION:
        msg = f"root must be one of {sorted(DURATION)}, got {root!r}"
        raise ValueError(msg)
    if clock not in CLOCKS or es_mark not in ES_MARKS:
        msg = f"clock in {CLOCKS} and es_mark in {ES_MARKS} required"
        raise ValueError(msg)
    if start > end:
        msg = "start must not be after end"
        raise ValueError(msg)
    m = build_marks(rates, es)
    rows = [
        _one_month(m, p, root=root, clock=clock, es_mark=es_mark, start=start, end=end)
        for p in _months(start, end)
    ]
    out = pd.DataFrame(rows).reindex(columns=list(TRADE_COLUMNS))
    traded = out["reason"].isna()
    if (out.loc[traded, "side"].abs() != 1).any():
        msg = "a traded month without a side"
        raise AssertionError(msg)
    return out


# ---------------------------------------------------------------------------------------------
# Descriptions: daily mark-to-mark returns for the stock-bond correlation
# ---------------------------------------------------------------------------------------------


def daily_mark_returns(m: Marks, clock_min: int, es_min: int) -> pd.DataFrame:
    """Daily ZF front and ES mark-to-mark returns at one clock (causal: return t ends at t).

    Sessions are those with a ZF front mark at ``clock_min`` and an ES mark at ``es_min``
    (definition 4's marked sessions). The ZF return from t-1 to t is in t's front contract (NaN if
    that contract has no mark on t-1: never across a roll); the ES return is chained as in
    definition 5.
    """
    marked = [
        s for s in m.sessions if _front_has_mark(m, s, clock_min) and (s, es_min) in m.es_close
    ]
    rows = []
    for a, b in pairwise(marked):
        k = m.front[b]
        pa = m.zf_open.get((a, k, clock_min))
        zf = np.nan if pa is None else m.zf_open[b, k, clock_min] / pa - 1.0
        rows.append({"session": b, "zf": zf, "es": es_return_pct(m, a, b, es_min) / 100.0})
    return pd.DataFrame(rows).set_index("session")


def corr_sign(daily: pd.DataFrame, e: date, n: int = CORR_SESSIONS) -> tuple[float, int]:
    """Correlation of daily ES and ZF returns over the ``n`` marked sessions ending at ``e``.

    Returns:
        (correlation, its sign as -1/0/+1); NaN and 0 when fewer than 20 pairs.
    """
    w = daily.loc[daily.index <= e].tail(n).dropna()
    if len(w) < 20:
        return math.nan, 0
    rho = float(np.corrcoef(w["zf"], w["es"])[0, 1])
    return rho, int(np.sign(rho))


# ---------------------------------------------------------------------------------------------
# Costs (definition 9)
# ---------------------------------------------------------------------------------------------


def tick_of(instruments: pd.DataFrame, instrument_id: int, symbol: str, day: date) -> float:
    """Tick (price points) of a contract matched on id, symbol and date together."""
    i = instruments
    hit = i.loc[
        (i["instrument_id"] == instrument_id)
        & (i["raw_symbol"] == symbol)
        & (i["first_seen"].dt.normalize() <= pd.Timestamp(day))
        & (i["last_seen"] >= pd.Timestamp(day))
    ]
    ticks = hit["min_price_increment"].dropna().unique()
    if len(ticks) != 1:
        msg = f"no unique tick for {instrument_id} {symbol} on {day}: {ticks}"
        raise LookupError(msg)
    return float(ticks[0])


def stress_bp(tick: float, entry_price: float, root: str) -> float:
    """`tick-v1` per trade in yield bp: one tick + USD 2.50 per contract, at the entry price."""
    pbps = 1e4 * tick / entry_price + 1e4 * STRESS_FEE_USD / (POINT_USD * entry_price)
    return pbps / DURATION[root]


def desk_trade_cost_bp(cost_file: Path, root: str) -> float:
    """Desk cost of one trade (two orders of USD 3k DV01), yield bp. Never printed or written."""
    from ustalpha.eval import desk_cost  # noqa: PLC0415  (the library reads the extract's copy)

    return 2.0 * desk_cost.load(cost_file)[root].order_cost_bp(DECISION_K)


# ---------------------------------------------------------------------------------------------
# Statistics (README section 3)
# ---------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Newey-West lag max(floor(4 (T/100)^(2/9)), 2) (README section 3)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(values: Iterable[float]) -> float:
    """Newey-West t of the mean (Bartlett weights, lag `nw_lag`), series in date order."""
    v = np.asarray(list(values), dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    lag = min(nw_lag(n), n - 1)
    for k in range(1, lag + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def ols_nw(y: np.ndarray, x: np.ndarray) -> tuple[float, float, float]:
    """OLS of y on [1, x] with a Newey-West (Bartlett, `nw_lag`) t of the slope.

    Returns:
        (intercept, slope, NW t of the slope).
    """
    xm = np.column_stack([np.ones(len(x)), x])
    xtx_inv = np.linalg.inv(xm.T @ xm)
    beta = xtx_inv @ xm.T @ y
    g = xm * (y - xm @ beta)[:, None]
    s = g.T @ g
    lag = min(nw_lag(len(y)), len(y) - 1)
    for k in range(1, lag + 1):
        gk = g[k:].T @ g[:-k]
        s += (1.0 - k / (lag + 1)) * (gk + gk.T)
    v = xtx_inv @ s @ xtx_inv
    return float(beta[0]), float(beta[1]), float(beta[1] / math.sqrt(v[1, 1]))


def describe(values: Sequence[float]) -> dict[str, float | int]:
    """Per-trade statistics of README section 3 for one series in date order (bp)."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n == 0:
        return {"n": 0}
    sd = float(v.std(ddof=1)) if n > 1 else math.nan
    out: dict[str, float | int] = {
        "n": n,
        "mean": float(v.mean()),
        "median": float(np.median(v)),
        "sd": sd,
        "hit_rate": float((v > 0).mean()),
        "nw_t": nw_t(v),
        "sharpe_annual": float(v.mean()) / sd * math.sqrt(12) if sd > 0 else math.nan,
        "best": float(v.max()),
        "worst": float(v.min()),
    }
    if n > 1:
        out["mean_without_best"] = float(np.delete(v, int(v.argmax())).mean())
        out["mean_without_worst"] = float(np.delete(v, int(v.argmin())).mean())
    return out


def leave_one_year_out(values: Sequence[float], years: Sequence[int]) -> dict[str, float]:
    """Range of the NW t with each calendar year (of E) dropped in turn."""
    v, y = np.asarray(values, dtype=float), np.asarray(years)
    ts = [nw_t(v[y != yr]) for yr in np.unique(y)]
    return {"min_t": float(np.nanmin(ts)), "max_t": float(np.nanmax(ts))}


def window_report(t: pd.DataFrame) -> dict[str, Any]:
    """Statistics of one window's traded months (columns gross_bp, cost_bp, net_bp, stress...)."""
    years = [e.year for e in t["e"]]
    long_, short = t.loc[t["side"] == 1], t.loc[t["side"] == -1]
    bench_gross = -t["long_bp"]  # constant short over the same sessions and contracts
    bench_net = bench_gross - t["cost_bp"]
    diff = t["gross_bp"] - bench_gross
    by_year = {
        str(yr): {
            "n": len(g),
            "n_long": int((g["side"] == 1).sum()),
            "gross_mean": float(g["gross_bp"].mean()),
            "net_mean": float(g["net_bp"].mean()),
            "hit_rate_net": float((g["net_bp"] > 0).mean()),
        }
        for yr, g in t.groupby([e.year for e in t["e"]])
    }
    net_mean = float(t["net_bp"].mean())
    return {
        "trades": len(t),
        "long": len(long_),
        "short": len(short),
        "mean_cost_bp": float(t["cost_bp"].mean()),
        "gross": describe(t["gross_bp"].to_numpy()),
        "net": describe(t["net_bp"].to_numpy()),
        "usd_per_trade_net": net_mean * 1000 * DECISION_K,
        "usd_per_year_net": net_mean * 1000 * DECISION_K * 12,
        "stress_tick_v1": {
            "mean_cost_bp": float(t["stress_bp"].mean()),
            "net": describe(t["stress_net_bp"].to_numpy()),
        },
        "leave_one_year_out_net_t": leave_one_year_out(t["net_bp"].to_numpy(), years),
        "long_trades": {
            "gross": describe(long_["gross_bp"].to_numpy()),
            "net": describe(long_["net_bp"].to_numpy()),
        },
        "short_trades": {
            "gross": describe(short["gross_bp"].to_numpy()),
            "net": describe(short["net_bp"].to_numpy()),
        },
        "benchmark_const_short": {
            "gross": describe(bench_gross.to_numpy()),
            "net": describe(bench_net.to_numpy()),
            "h1_minus_b": {"mean": float(diff.mean()), "nw_t": nw_t(diff.to_numpy())},
        },
        "by_year": by_year,
    }


# ---------------------------------------------------------------------------------------------
# Windows and the run
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """A window of month ends E (by the date of E, README section 2)."""

    name: str
    start: date
    end: date


DEV: Final = Window(name="development", start=date(2010, 7, 1), end=date(2018, 12, 31))
VAL: Final = Window(name="validation", start=date(2019, 1, 1), end=date(2023, 2, 28))
WINDOWS: Final = (DEV, VAL)
R0_SPLIT: Final = date(2011, 6, 1)  # XMOM-1's 141 decision months start with E in 2011-06


@dataclass(frozen=True, slots=True, kw_only=True)
class Config:
    """One evaluated rule: candidate id, root, clock and ES mark."""

    candidate: str
    root: str
    clock: str
    es_mark: str


R0: Final = Config(candidate="EMR-1/R0/fable-15h", root="ZF", clock="15:00", es_mark="14:55")
H1: Final = Config(candidate="EMR-1/H1/base", root="ZF", clock="registered", es_mark="clock-5")
S1: Final = Config(candidate="EMR-1/S1/clock-15h", root="ZF", clock="15:00", es_mark="14:55")
S2: Final = Config(candidate="EMR-1/S2/zn", root="ZN", clock="registered", es_mark="clock-5")


def run_config(
    cfg: Config,
    rates: pd.DataFrame,
    es: pd.DataFrame,
    instruments: pd.DataFrame,
    cost_trade_bp: float,
) -> pd.DataFrame:
    """Trades of both windows for one configuration with window, cost, net and stress columns."""
    parts = []
    for w in WINDOWS:
        t = emr1_trades(
            rates, es, root=cfg.root, clock=cfg.clock, es_mark=cfg.es_mark, start=w.start, end=w.end
        )
        parts.append(t.assign(window=w.name))
    t = pd.concat(parts, ignore_index=True)
    traded = t["reason"].isna()
    ticks = [
        tick_of(instruments, int(k), str(s), e) if ok else math.nan
        for k, s, e, ok in zip(t["instrument_id"], t["contract"], t["e"], traded, strict=True)
    ]
    stress = [
        stress_bp(tk, float(p), cfg.root) if ok else math.nan
        for tk, p, ok in zip(ticks, t["entry_price"], traded, strict=True)
    ]
    return t.assign(
        cost_bp=np.where(traded, cost_trade_bp, np.nan),
        net_bp=t["gross_bp"] - np.where(traded, cost_trade_bp, np.nan),
        stress_bp=stress,
        stress_net_bp=t["gross_bp"] - np.asarray(stress, dtype=float),
        quarter_end=[int(p[-2:]) % 3 == 0 for p in t["month"]],
    )


def traded(t: pd.DataFrame, window: str) -> pd.DataFrame:
    """Traded months of one window in date order."""
    return t.loc[t["reason"].isna() & (t["window"] == window)].sort_values("e")


# ---------------------------------------------------------------------------------------------
# Causality self-check (README section 8, brief (d))
# ---------------------------------------------------------------------------------------------

PRICE_COLS: Final = ("open", "high", "low", "close")
POSITION_COLS: Final = ("month", "e", "e1", "contract", "side", "x_pct", "entry_time", "reason")
PNL_COLS: Final = ("gross_bp", "long_bp", "pre10_bp", "post10_bp")


def corrupt_after(
    frame: pd.DataFrame, after: pd.Timestamp, *, keep_open: bool, seed: int
) -> pd.DataFrame:
    """Copy of ``frame`` with every price after ``after`` scaled by a random factor.

    Bars starting after ``after`` lose all four prices; with ``keep_open`` the bar starting at
    ``after`` keeps its open (the mark) and loses high, low and close (traded after the mark).
    """
    rng = np.random.default_rng(seed)
    later = (frame["ts"] > after).to_numpy()
    at = (frame["ts"] == after).to_numpy() if keep_open else np.zeros(len(frame), dtype=bool)
    cols: dict[str, np.ndarray] = {}
    for c in PRICE_COLS:
        if c not in frame.columns:
            continue
        hit = later | (at & (c != "open"))
        f = 1.0 + rng.uniform(0.01, 0.2, len(frame)) * rng.choice([-1.0, 1.0], len(frame))
        cols[c] = np.where(hit, frame[c].to_numpy() * f, frame[c].to_numpy())
    return frame.assign(**cols)


def _same(a: pd.DataFrame, b: pd.DataFrame, cols: Sequence[str]) -> bool:
    a, b = (
        a.sort_values("month").reset_index(drop=True),
        b.sort_values("month").reset_index(drop=True),
    )
    if len(a) != len(b):
        return False
    for c in cols:
        x, y = a[c], b[c]
        if c in PNL_COLS or c == "x_pct":
            if not np.allclose(
                x.astype(float), y.astype(float), rtol=0, atol=1e-12, equal_nan=True
            ):
                return False
        elif not x.astype(str).equals(y.astype(str)):
            return False
    return True


def causality_check(
    cfg: Config, rates: pd.DataFrame, es: pd.DataFrame, base: pd.DataFrame
) -> dict[str, Any]:
    """Corrupt prices after each trade's entry (then exit) mark and re-run `emr1_trades`.

    For each traded month m_i: (1) every rates price after the entry mark (the rest of the entry
    bar and every later bar) and every ES price after the ES mark (bars starting after the ES
    mark bar) are scaled at random, and the positions (E, E+1, contract, x, side, entry time,
    reason) of every month up to m_i must not change; (2) every rates and ES price after the
    exit mark is scaled, and the positions and every P&L field (gross, long return, 10:00 split)
    of every month up to m_i must not change. Each run uses the full data.
    """
    tr = base.loc[base["reason"].isna()].sort_values("e")
    fails_entry: list[str] = []
    fails_exit: list[str] = []
    for i, row in enumerate(tr.itertuples(index=False)):
        upto = base.loc[base["month"] <= row.month]
        es_mark_start = row.entry_time - pd.Timedelta(
            minutes=(row.entry_time.tz_convert(NY).hour * 60 + row.entry_time.tz_convert(NY).minute)
            - es_mark_minute(index_clock(pd.Period(row.month, freq="M"), cfg.clock), cfg.es_mark)
        )
        r1 = corrupt_after(rates, row.entry_time, keep_open=True, seed=4 * i)
        e1 = corrupt_after(es, es_mark_start, keep_open=False, seed=4 * i + 1)
        got = emr1_trades(
            r1, e1, root=cfg.root, clock=cfg.clock, es_mark=cfg.es_mark, start=DEV.start, end=row.e
        )
        if not _same(upto, got, POSITION_COLS):
            fails_entry.append(row.month)
        r2 = corrupt_after(rates, row.exit_time, keep_open=True, seed=4 * i + 2)
        e2 = corrupt_after(es, row.exit_time, keep_open=False, seed=4 * i + 3)
        got = emr1_trades(
            r2, e2, root=cfg.root, clock=cfg.clock, es_mark=cfg.es_mark, start=DEV.start, end=row.e
        )
        if not _same(upto, got, (*POSITION_COLS, *PNL_COLS)):
            fails_exit.append(row.month)
    return {
        "trades_checked": len(tr),
        "positions_changed_by_post_entry_corruption": fails_entry,
        "pnl_changed_by_post_exit_corruption": fails_exit,
        "passed": not fails_entry and not fails_exit,
    }


# ---------------------------------------------------------------------------------------------
# Exclusions, data problems, descriptions
# ---------------------------------------------------------------------------------------------


def quality_rows(quality: pd.DataFrame, t: pd.DataFrame) -> list[dict[str, Any]]:
    """Rows of ``quality.csv`` (roots *, ZF, ZN, ES) touching E or E+1 (listed, never used)."""
    out = []
    for q in quality.loc[quality["root"].isin(["*", "ZF", "ZN", "ES"])].itertuples(index=False):
        a, b = date.fromisoformat(q.date_from), date.fromisoformat(q.date_to)
        months = [
            m
            for m, e, e1 in zip(t["month"], t["e"], t["e1"], strict=True)
            if any(isinstance(d, date) and a <= d <= b for d in (e, e1))
        ]
        if months:
            out.append(
                {
                    "date_from": q.date_from,
                    "date_to": q.date_to,
                    "root": q.root,
                    "action": q.action,
                    "reason": q.reason,
                    "months": months,
                }
            )
    return out


def descriptions(t: pd.DataFrame, daily: dict[int, pd.DataFrame]) -> dict[str, Any]:
    """README section 3 descriptions for one window's H1 trades (seen, not evidence)."""
    pre, post = t["pre10_bp"].dropna(), t["post10_bp"].dropna()
    rho = [
        corr_sign(daily[MIN_1500 if c == "15:00" else MIN_1600], e)
        for c, e in zip(t["clock"], t["e"], strict=True)
    ]
    t = t.assign(corr=[r for r, _ in rho], corr_sign=[s for _, s in rho])

    def part(g: pd.DataFrame) -> dict[str, Any]:
        return {
            "n": len(g),
            "gross_mean": float(g["gross_bp"].mean()) if len(g) else None,
            "net_mean": float(g["net_bp"].mean()) if len(g) else None,
            "gross_nw_t": nw_t(g["gross_bp"]) if len(g) > 2 else None,
        }

    return {
        "split_1000": {
            "n": len(pre),
            "missing_1000_bar": int(t["pre10_bp"].isna().sum()),
            "to_1000_gross_mean": float(pre.mean()),
            "to_1000_nw_t": nw_t(pre),
            "from_1000_gross_mean": float(post.mean()),
            "from_1000_nw_t": nw_t(post),
        },
        "stock_bond_corr_63": {
            "negative": part(t.loc[t["corr_sign"] < 0]),
            "positive": part(t.loc[t["corr_sign"] > 0]),
            "undefined": int((t["corr_sign"] == 0).sum()),
        },
        "quarter_end": {"yes": part(t.loc[t["quarter_end"]]), "no": part(t.loc[~t["quarter_end"]])},
    }


def slope_report(t: pd.DataFrame) -> dict[str, float | int]:
    """S3: OLS of the unsigned long ZF return (bp) on x (percent), slope per 10% ES move."""
    a, b, tb = ols_nw(t["long_bp"].to_numpy(float), t["x_pct"].to_numpy(float))
    return {"n": len(t), "intercept_bp": a, "slope_bp_per_10pct": 10.0 * b, "slope_nw_t": tb}


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def _clean(x: Any) -> Any:
    """JSON-safe copy (rounded floats, ISO dates, NaN -> None)."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    return _scalar(x)


def _scalar(x: Any) -> Any:
    if isinstance(x, bool | np.bool_):
        return bool(x)
    if isinstance(x, int | np.integer):
        return int(x)
    if isinstance(x, float | np.floating):
        return round(float(x), 4) if math.isfinite(float(x)) else None
    if isinstance(x, date):
        return x.isoformat()
    return x


def r0_identity(t: pd.DataFrame) -> dict[str, Any]:
    """R0 numbers in the layout of the registration's section 8 targets (gross, bp)."""
    dev, val = traded(t, DEV.name), traded(t, VAL.name)
    d91 = dev.loc[dev["e"] >= R0_SPLIT]
    pooled = pd.concat([d91, val])

    def line(g: pd.DataFrame) -> dict[str, Any]:
        v = g["gross_bp"]
        return {
            "n": len(v),
            "mean": float(v.mean()),
            "nw_t": nw_t(v),
            "sd": float(v.std(ddof=1)),
            "hit_rate": float((v > 0).mean()),
            "mean_without_best": float((v.sum() - v.max()) / (len(v) - 1)),
        }

    return {
        "development_2010-07_2018-12": line(dev),
        "validation_2019-01_2023-02": line(val),
        "development_2011-06_2018-12": line(d91),
        "pooled_2011-06_2023-02": line(pooled),
        "validation_2019-01_2020-12": line(val.loc[val["e"] < date(2021, 1, 1)]),
        "validation_2021-01_2023-02": line(val.loc[val["e"] >= date(2021, 1, 1)]),
        "development_2010-07_2011-05": line(dev.loc[dev["e"] < R0_SPLIT]),
    }


R0_TARGETS: Final = {
    "development_2010-07_2018-12": {"n": 102, "mean": 1.683, "nw_t": 4.26},
    "validation_2019-01_2023-02": {"n": 50, "mean": 1.268, "nw_t": 1.16, "sd": 8.53},
    "development_2011-06_2018-12": {"n": 91, "mean": 1.722, "nw_t": 4.09, "sd": 4.43},
    "pooled_2011-06_2023-02": {"n": 141, "mean": 1.561, "nw_t": 3.29, "sd": 6.18},
    "validation_2021-01_2023-02": {"n": 26, "mean": -0.08},
}


def identity_table(mine: dict[str, Any]) -> dict[str, Any]:
    """Mine against the registered targets: counts exact, means within 0.01 bp, t within 0.02."""
    out = {}
    for k, tgt in R0_TARGETS.items():
        got = mine[k]
        out[k] = {
            "target": tgt,
            "mine": {f: got[f] for f in tgt},
            "count_ok": got["n"] == tgt["n"],
            "mean_ok": abs(got["mean"] - tgt["mean"]) <= 0.01,
            "t_ok": None if "nw_t" not in tgt else abs(got["nw_t"] - tgt["nw_t"]) <= 0.02,
        }
    return out


def feb2020_diagnostic(rates: pd.DataFrame, es: pd.DataFrame) -> dict[str, Any]:
    """Diagnostic only (not a candidate): R0 validation with the 2020-02-28 session removed.

    2020-02-28 is a Databento 'degraded' day on which ZF has no bars 14:00-14:59 but has its
    15:00 bar, so definitions 2 and 4 make it E for February 2020. Removing it reproduces the
    best validation trade implied by Fable's 'without best' figure; it is reported to explain
    the identity gap, not as a reading of the registration.
    """
    skip = date(2020, 2, 28)
    t = emr1_trades(
        rates.loc[_as_date(rates["session_date"]) != skip],
        es.loc[_as_date(es["session_date"]) != skip],
        root="ZF",
        clock="15:00",
        es_mark="14:55",
        start=VAL.start,
        end=VAL.end,
    )
    v = t.loc[t["reason"].isna()]
    feb = v.loc[v["month"] == "2020-02"].iloc[0]
    g = v["gross_bp"]
    return {
        "note": "diagnostic of the identity gap only; not a rule, not in trials",
        "feb2020_e": feb["e"],
        "feb2020_e1": feb["e1"],
        "feb2020_gross_bp": float(feb["gross_bp"]),
        "validation": {
            "n": len(g),
            "mean": float(g.mean()),
            "nw_t": nw_t(g),
            "sd": float(g.std(ddof=1)),
            "mean_without_best": float((g.sum() - g.max()) / (len(g) - 1)),
        },
    }


def trial_rows(
    cand: str,
    window: str,
    stats: dict[str, Any],
    *,
    code: str,
    metrics: Sequence[tuple[str, str, str, str]],
) -> list[dict[str, Any]]:
    """trials.jsonl rows: (metric, path in stats, unit, cost_id) for one candidate and window."""
    rows = []
    for metric, path, unit, cost_id in metrics:
        v: Any = stats
        for p in path.split("."):
            v = v[p]
        rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": window,
                "metric": metric,
                "value": _clean(float(v)),
                "unit": unit,
                "n_obs": int(stats.get("trades", stats.get("n", 0))),
                "cost_id": cost_id,
                "code": code,
                "status": "ok",
                "note": "round 1 code identity check; development and validation were searched "
                "(README section 2a): seen, not evidence",
            }
        )
    return rows


def _reports(t: pd.DataFrame) -> dict[str, Any]:
    return {w.name: window_report(traded(t, w.name)) for w in WINDOWS}


def _trades_csv(h1: pd.DataFrame, r0: pd.DataFrame, x1455: pd.DataFrame) -> pd.DataFrame:
    """One row per calendar month of both windows; no prices."""
    r0g = r0.set_index("month")["gross_bp"]
    xs = x1455.set_index("month")["x_pct"]
    out = h1.assign(
        e_is_last_cme_session=h1["e_is_last_session"],
        x_pct_es_1455=h1["month"].map(xs),
        r0_gross_bp=h1["month"].map(r0g),
        side=h1["side"].map({1: "long", -1: "short"}),
    )
    cols = [
        "month", "window", "e", "e1", "e_is_last_cme_session", "clock", "es_bar", "contract",
        "side", "x_pct", "x_pct_es_1455", "gross_bp", "cost_bp", "net_bp", "stress_bp",
        "stress_net_bp", "pre10_bp", "post10_bp", "corr63", "quarter_end", "r0_gross_bp", "reason",
    ]  # fmt: skip
    return out.reindex(columns=cols).round(4)


def main() -> None:  # pragma: no cover - the study run
    """Run the round-1 identity check and write results.json, trades.csv and trials.jsonl."""
    from ustalpha.studies import emr1  # noqa: PLC0415

    code = hashlib.sha256((OUT / "study.py").read_bytes()).hexdigest()
    zf, zn, es = emr1.bars_1m("ZF"), emr1.bars_1m("ZN"), emr1.xbars_1m("ES")
    inst = emr1.instruments()
    inst = inst.loc[inst["root"].isin(["ZF", "ZN"])]
    cost_file = emr1.study_dir() / "desk_cost.toml"
    costs = {r: desk_trade_cost_bp(cost_file, r) for r in ("ZF", "ZN")}
    bars = {"ZF": zf, "ZN": zn}

    runs = {c.candidate: run_config(c, bars[c.root], es, inst, costs[c.root]) for c in (R0, H1, S2)}
    r0, h1, s2 = runs[R0.candidate], runs[H1.candidate], runs[S2.candidate]
    x1455 = pd.concat(
        emr1_trades(
            zf, es, root="ZF", clock="registered", es_mark="14:55", start=w.start, end=w.end
        )
        for w in WINDOWS
    )

    m = build_marks(zf, es)
    daily = {
        MIN_1500: daily_mark_returns(m, MIN_1500, MIN_1500 - 6),
        MIN_1600: daily_mark_returns(m, MIN_1600, MIN_1600 - 6),
    }
    h1 = h1.assign(
        corr63=[
            corr_sign(daily[MIN_1500 if c == "15:00" else MIN_1600], e)[0]
            if isinstance(e, date)
            else math.nan
            for c, e in zip(h1["clock"], h1["e"], strict=True)
        ]
    )

    # (a) identity
    mine = r0_identity(r0)
    identity = {
        "table": identity_table(mine),
        "all_lines": mine,
        "feb2020_diagnostic": feb2020_diagnostic(zf, es),
    }

    # (b) H1
    h1_rep = _reports(h1)
    val = traded(h1, VAL.name)
    v26 = val.loc[val["e"] >= date(2021, 1, 1)]
    v24 = val.loc[val["e"] < date(2021, 1, 1)]
    xs = x1455.set_index("month")["x_pct"]
    late = h1.loc[(h1["month"] >= "2021-01") & h1["x_pct"].notna()]
    differ = [
        mo for mo, x in zip(late["month"], late["x_pct"], strict=True)
        if np.sign(x) != np.sign(xs.get(mo, np.nan))
    ]  # fmt: skip
    h1_out = {
        "windows": h1_rep,
        "validation_2019-01_2020-12_at_1500": window_report(v24),
        "validation_2021-01_2023-02_at_1600_description": window_report(v26),
        "es_1455_vs_1555_sign_differs_from_2021_01": {"count": len(differ), "months": differ},
        "identical_to_r0_before_2021": bool(
            np.allclose(
                h1.loc[h1["month"] < "2021-01", "gross_bp"].to_numpy(float),
                r0.loc[r0["month"] < "2021-01", "gross_bp"].to_numpy(float),
                equal_nan=True,
            )
        ),
    }

    # (c) secondaries and descriptions
    sec = {
        "S1_clock_15h": _reports(r0),
        "S2_zn": _reports(s2),
        "S3_slope": {w.name: slope_report(traded(h1, w.name)) for w in WINDOWS},
    }
    desc = {w.name: descriptions(traded(h1, w.name), daily) for w in WINDOWS}

    # (d) checks
    quality = pd.read_csv(emr1.study_dir() / "quality.csv")
    excl = {
        name: t.loc[t["reason"].notna(), ["month", "window", "reason"]].to_dict("records")
        for name, t in (("H1", h1), ("R0_S1", r0), ("S2", s2))
    }
    not_last = {
        name: t.loc[t["e_is_last_session"].eq(False), ["month", "e", "last_session"]].to_dict(
            "records"
        )
        for name, t in (("H1", h1), ("R0_S1", r0), ("S2", s2))
    }
    rolls = {
        name: {
            "entry_and_exit_same_contract": True,
            "months_entered_in_exit_sessions_front_after_switch": t.loc[
                t["reason"].isna() & (t["front_on_e"] != t["instrument_id"]), "month"
            ].tolist(),
        }
        for name, t in (("H1", h1), ("R0_S1", r0), ("S2", s2))
    }
    causal = {
        name: causality_check(cfg, bars[cfg.root], es, t)
        for name, cfg, t in (("H1", H1, h1), ("R0_S1", R0, r0), ("S2", S2, s2))
    }
    checks = {
        "causality": causal,
        "exclusions": excl,
        "e_not_last_cme_session": not_last,
        "quality_rows_touching_e_or_e1": quality_rows(quality, h1),
        "rolls": rolls,
        "months_per_window": {w.name: int((h1["window"] == w.name).sum()) for w in WINDOWS},
    }

    results = {
        "study": "EMR-1",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "note": "code identity check; development and validation were searched (README 2a): "
        "seen, not evidence; no verdict. Returns in yield bp per trade; USD at USD 3k DV01.",
        "a_r0_identity": identity,
        "b_h1": h1_out,
        "c_secondaries": sec,
        "c_descriptions": desc,
        "d_checks": checks,
    }
    (OUT / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    _trades_csv(h1, r0, x1455).to_csv(OUT / "trades.csv", index=False)

    rows: list[dict[str, Any]] = []
    gross = ("gross_bp_per_trade", "gross.mean", "bp", "none")
    net = ("net_bp_per_trade", "net.mean", "bp", "desk-v1")
    t_net = ("nw_t", "net.nw_t", "t", "desk-v1")
    for w in WINDOWS:
        r0w = window_report(traded(r0, w.name))
        rows += trial_rows(
            R0.candidate,
            w.name,
            r0w,
            code=code,
            metrics=[gross, ("nw_t", "gross.nw_t", "t", "none")],
        )
        rows += trial_rows(
            H1.candidate, w.name, h1_rep[w.name], code=code, metrics=[gross, net, t_net]
        )
        rows += trial_rows(
            S1.candidate, w.name, sec["S1_clock_15h"][w.name], code=code, metrics=[net, t_net]
        )
        rows += trial_rows(
            S2.candidate, w.name, sec["S2_zn"][w.name], code=code, metrics=[net, t_net]
        )
        s3 = sec["S3_slope"][w.name]
        rows += trial_rows(
            "EMR-1/S3/slope", w.name, s3, code=code,
            metrics=[("slope_bp_per_10pct", "slope_bp_per_10pct", "bp", "none"),
                     ("nw_t", "slope_nw_t", "t", "none")],
        )  # fmt: skip
        b = h1_rep[w.name]["benchmark_const_short"] | {"trades": h1_rep[w.name]["trades"]}
        rows += trial_rows(
            "EMR-1/B/const-short", w.name, b, code=code,
            metrics=[("gross_bp_per_trade", "gross.mean", "bp", "none"), net, t_net],
        )  # fmt: skip
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
