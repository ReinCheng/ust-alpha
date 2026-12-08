"""L0 verdict and book (sleeve) admission of a simulated target series.

L0 gate (PROCESS section 1; ``research/signals/L0/batch_2026-12-07_b15_slow.md``), development
only: pass iff

1. Newey-West t of the daily net >= 2.0 (lag 10, Bartlett; flat sessions count as zero);
2. the daily net mean is positive in at least 2 of the 3 sub-periods 2010-06-07..2012-12-31,
   2013-2015, 2016-2018 ("sign right": the rule is built to earn a positive net);
3. the daily net mean is positive in 2016-2018;
4. mean gross per trade >= 3 x the mean round trip of the trades' entry positions (two orders on
   every leg at the decision cost, ``rt_bp`` of the trade list);
5. validation MDE per trade <= the development mean net per trade, where MDE = 2.0 x sd(net per
   trade, development) / sqrt(N_eff), N_eff = development trades per year x 4: the expected
   number of independent validation events (PROCESS section 1: MDE = 2.0 x sd / sqrt(N_eff);
   coordinator decision 2026-12-07). Reported beside it, not deciding (``info_gates``): the daily
   MDE = (z_0.975 + z_0.80) x development daily sd / sqrt(development sessions per year x 4)
   (80% power, two-sided 5%) against the development mean daily net, and the same daily MDE with
   the Newey-West long-run sd.

Book admission (``research/BOOK_2026-12-07.md`` section 2 as tightened by ledger v1.1, section 7b),
on development AND validation daily net at the decision cost: mean > 0 in each window; development
NW t >= 1.0 (``ustalpha.book.ledger.nw_t``, the ledger's lag); mean without the five best days > 0
in each window; the share of net from one calendar year <= 40% (development) and <= 60%
(validation) (``ledger.year_share``); correlation of daily net with EOM-1 H1 < 0.3 on the pooled
development + validation sessions. The mechanism and pre-registration checks of the ledger are not
data checks and are left to the card.

EOM-1 H1 reference series. ``booked``: the book ledger's sleeve stream ``EOM-1`` (the
pre-registered ZN H1) from ``data/book/v1/daily_streams.parquet`` (built by
``scripts/build_book_ledger.py``), which books each trade's net on its exit session; it is compared
with this signal's trades booked the same way. ``mtm``: a daily mark-to-market proxy of EOM-1 H1
rebuilt with this engine (``examples.eom_last3``: long ZN over the last three sessions of each
month), compared with this signal's daily net. The admission check uses the larger of the two.
"""

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import pandas as pd

from ustalpha.book import ledger
from ustalpha.config import DATA_DIR
from ustalpha.screen.windows import HOLDOUT_START, WINDOWS, HoldoutSealedError, check_day, window

NW_LAG: Final = 10
DAYS_PER_YEAR: Final = 252
USD_PER_BP_UNIT: Final = 3000.0  # USD per bp of P&L on one USD 3k DV01 unit
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MDE_Z: Final = NormalDist().inv_cdf(0.975) + NormalDist().inv_cdf(0.80)  # daily MDE (info)
MDE_TRADE_Z: Final = 2.0  # deciding per-trade MDE (PROCESS section 1)
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
ADMIT_DEV_T: Final = 1.0
ADMIT_DEV_YEAR_SHARE: Final = 0.40
ADMIT_VAL_YEAR_SHARE: Final = 0.60
ADMIT_MAX_CORR: Final = 0.30
EOM1_SLEEVE: Final = "EOM-1"
BOOK_STREAMS: Final = DATA_DIR / "book" / "v1" / "daily_streams.parquet"


def newey_west_t(values: Sequence[float] | np.ndarray | pd.Series, lag: int = NW_LAG) -> float:
    """Newey-West (Bartlett) t of the mean with a fixed lag; NaN under 10 observations."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def long_run_sd(values: np.ndarray, lag: int = NW_LAG) -> float:
    """Newey-West long-run standard deviation (sqrt of the Bartlett long-run variance)."""
    v = values[np.isfinite(values)]
    n = len(v)
    if n < 2:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s) if s > 0 else math.nan


def _mean(x: pd.Series) -> float:
    return float(x.mean()) if len(x) else math.nan


@dataclass(frozen=True, slots=True, kw_only=True)
class Period:
    """Statistics of one sub-period or year (daily net in yield bp per USD 3k DV01 unit)."""

    name: str
    start: date
    end: date
    sessions: int
    active: int
    trades: int
    gross_bp: float
    net_bp: float
    mean_daily_net_bp: float
    net_per_trade_bp: float
    nw_t: float
    positive: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Side:
    """Trades of one direction (+1 long the first leg, -1 short)."""

    trades: int
    gross_per_trade_bp: float
    net_per_trade_bp: float
    net_sum_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class L0Verdict:
    """Statistics and gates of one sample (gates decide only on development)."""

    card_id: str
    sample: str
    cost_id: str
    first_session: date
    last_session: date
    sessions: int
    active_sessions: int
    trades: int
    gross_per_trade_bp: float
    net_per_trade_bp: float
    cost_per_trade_bp: float
    round_trip_bp: float
    gross_per_day_bp: float
    net_per_day_bp: float
    sd_daily_net_bp: float
    nw_t_net: float
    nw_t_gross: float
    sharpe_annual: float
    sharpe_annual_gross: float
    usd_per_day: float
    gross_over_round_trip: float
    mde_bp: float
    mde_nw_bp: float
    mde_per_trade_bp: float
    n_val_trades_expected: float
    n_val_sessions_expected: float
    top5_trade_share: float
    best_day_share: float
    turnover_units_per_day: float
    turnover_units_per_year: float
    roll_units_per_year: float
    long: Side
    short: Side
    subperiods: tuple[Period, ...]
    by_year: tuple[Period, ...]
    corr_eom1_booked: float
    corr_eom1_mtm: float
    gates: dict[str, bool] = field(default_factory=dict)
    info_gates: dict[str, bool] = field(default_factory=dict)
    passed: bool | None = None

    def to_json(self) -> dict[str, Any]:
        """JSON-ready dict (dates as ISO strings, NaN as None)."""
        out: dict[str, Any] = _jsonable(asdict(self))
        return out


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else float(obj)
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    return obj


def _period(name: str, start: date, end: date, daily: pd.DataFrame, trades: pd.DataFrame) -> Period:
    days = pd.Index(daily.index)
    d = daily.loc[(days >= start) & (days <= end)]
    t = trades.loc[(trades["entry"] >= start) & (trades["entry"] <= end)] if len(trades) else trades
    mean = _mean(d["net_bp"])
    return Period(
        name=name,
        start=start,
        end=end,
        sessions=len(d),
        active=int(d["active"].sum()),
        trades=len(t),
        gross_bp=float(d["gross_bp"].sum()),
        net_bp=float(d["net_bp"].sum()),
        mean_daily_net_bp=mean,
        net_per_trade_bp=_mean(t["net_bp"]) if len(t) else math.nan,
        nw_t=newey_west_t(d["net_bp"]),
        positive=bool(mean > 0),
    )


def _side(trades: pd.DataFrame, direction: int) -> Side:
    t = trades.loc[trades["direction"] == direction] if len(trades) else trades
    return Side(
        trades=len(t),
        gross_per_trade_bp=_mean(t["gross_bp"]) if len(t) else math.nan,
        net_per_trade_bp=_mean(t["net_bp"]) if len(t) else math.nan,
        net_sum_bp=float(t["net_bp"].sum()) if len(t) else 0.0,
    )


def _check_frames(daily: pd.DataFrame, trades: pd.DataFrame, sample: str) -> None:
    w = window(sample)
    if daily.empty:
        msg = "daily P&L is empty"
        raise ValueError(msg)
    days = pd.Index(daily.index)
    check_day(max(days), "daily row")
    if len(trades):
        check_day(max(trades["exit"]), "trade exit")
    if min(days) < w.start or max(days) > w.end:
        msg = f"daily rows {min(days)}..{max(days)} fall outside the {sample} window"
        raise ValueError(msg)


def booked_on_exit(trades: pd.DataFrame, calendar: pd.Index) -> pd.Series:
    """Each trade's net booked on its exit session (the ledger's convention), zero elsewhere."""
    if not len(trades):
        return pd.Series(0.0, index=calendar)
    return trades.groupby("exit")["net_bp"].sum().reindex(calendar, fill_value=0.0)


@cache
def _eom1_booked_all() -> pd.Series:
    if not BOOK_STREAMS.is_file():
        return pd.Series(dtype=float)
    s = pd.read_parquet(BOOK_STREAMS, filters=[("sleeve", "=", EOM1_SLEEVE)])
    s = s.loc[s["session_date"] < HOLDOUT_START]
    return pd.Series(
        s["net_bp"].to_numpy(dtype=float), index=pd.Index(s["session_date"], name="session_date")
    ).sort_index()


def eom1_booked(sample: str) -> pd.Series:
    """EOM-1 H1's exit-booked daily net from the book ledger, inside the sample's window.

    Empty when ``data/book/v1/daily_streams.parquet`` is absent.
    """
    w = window(sample)
    s = _eom1_booked_all()
    if s.empty:
        return s
    days = pd.Index(s.index)
    out: pd.Series = s.loc[(days >= w.start) & (days <= w.end)]
    return out


def _corr(a: pd.Series, b: pd.Series, min_obs: int = 250) -> float:
    joined = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(joined) < min_obs or joined["a"].std() == 0 or joined["b"].std() == 0:
        return math.nan
    return float(joined["a"].corr(joined["b"]))


def l0_verdict(
    daily: pd.DataFrame,
    trades: pd.DataFrame,
    card_id: str,
    cost_id: str,
    *,
    sample: str = "development",
    eom1_mtm: pd.Series | None = None,
    eom1_book: pd.Series | None = None,
) -> L0Verdict:
    """L0 statistics and gates of one simulated sample (module docstring for the rules).

    Args:
        daily: ``Simulation.daily`` (``gross_bp``, ``net_bp``, ``cost_bp``, ``active``,
            ``turnover_units``, ``roll_units``; index session dates).
        trades: ``Simulation.trades``.
        card_id: three-segment candidate id.
        cost_id: the decision cost id (``Simulation.cost_id``).
        sample: ``"development"`` (gates apply) or ``"validation"`` (statistics only, ``passed``
            None; sub-periods are the validation years).
        eom1_mtm: EOM-1 H1 daily MTM proxy for the correlation (default: none, NaN).
        eom1_book: EOM-1 H1 exit-booked stream (default: the book ledger's, ``eom1_booked``).

    Returns:
        ``L0Verdict``; P&L in yield bp per USD 3k DV01 unit (rate bp for STIR legs).
    """
    _check_frames(daily, trades, sample)
    net = daily["net_bp"].astype(float)
    gross = daily["gross_bp"].astype(float)
    n = len(net)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    sd_g = float(gross.std(ddof=1)) if n > 1 else math.nan
    n_tr = len(trades)
    w = window(sample)
    dev = WINDOWS["development"]
    years = w.years
    g_tr = _mean(trades["gross_bp"]) if n_tr else math.nan
    rt = _mean(trades["rt_bp"]) if n_tr else math.nan
    n_val = n * WINDOWS["validation"].years / dev.years
    mean = float(net.mean())
    mde = MDE_Z * sd / math.sqrt(n_val) if n_val > 0 else math.nan
    mde_nw = MDE_Z * long_run_sd(net.to_numpy(dtype=float)) / math.sqrt(n_val)
    trade_sd = float(trades["net_bp"].std(ddof=1)) if n_tr > 1 else math.nan
    n_val_trades = n_tr / dev.years * WINDOWS["validation"].years  # trades per year x 4
    mde_trade = MDE_TRADE_Z * trade_sd / math.sqrt(n_val_trades) if n_val_trades > 0 else math.nan
    net_tr = _mean(trades["net_bp"]) if n_tr else math.nan
    total = float(net.sum())
    top5 = float(trades["net_bp"].nlargest(5).sum()) / total if n_tr and total > 0 else math.nan
    best_day = float(net.max()) / total if total > 0 else math.nan
    if sample == "development":
        periods = tuple(_period(k, a, b, daily, trades) for k, (a, b) in SUBPERIODS.items())
    else:
        periods = tuple(
            _period(str(y), date(y, 1, 1), date(y, 12, 31), daily, trades)
            for y in range(w.start.year, w.end.year + 1)
        )
    years_present = sorted({d.year for d in daily.index})
    by_year = tuple(
        _period(str(y), max(date(y, 1, 1), w.start), min(date(y, 12, 31), w.end), daily, trades)
        for y in years_present
    )
    book = eom1_booked(sample) if eom1_book is None else eom1_book
    calendar = pd.Index(daily.index)
    corr_booked = _corr(booked_on_exit(trades, calendar), book) if len(book) else math.nan
    corr_mtm = _corr(net, eom1_mtm) if eom1_mtm is not None else math.nan
    verdict_gates: dict[str, bool] = {}
    info: dict[str, bool] = {}
    passed: bool | None = None
    nw_net = newey_west_t(net)
    ratio = g_tr / rt if n_tr and rt > 0 else math.nan
    if sample == "development":
        verdict_gates = {
            "net_t_ge_2": bool(nw_net >= T_GATE),
            "sign_right_2_of_3": sum(p.positive for p in periods) >= 2,
            "positive_2016_18": periods[-1].positive,
            "gross_ge_3x_round_trip": bool(ratio >= GROSS_MULTIPLE),
            "mde_per_trade_le_dev_mean_per_trade": bool(mde_trade <= net_tr),
        }
        passed = all(verdict_gates.values())
        info = {"mde_daily_le_dev_mean_daily": bool(mde <= mean)}
    return L0Verdict(
        card_id=card_id,
        sample=sample,
        cost_id=cost_id,
        first_session=min(calendar),
        last_session=max(calendar),
        sessions=n,
        active_sessions=int(daily["active"].sum()),
        trades=n_tr,
        gross_per_trade_bp=g_tr,
        net_per_trade_bp=_mean(trades["net_bp"]) if n_tr else math.nan,
        cost_per_trade_bp=_mean(trades["cost_bp"]) if n_tr else math.nan,
        round_trip_bp=rt,
        gross_per_day_bp=float(gross.mean()),
        net_per_day_bp=mean,
        sd_daily_net_bp=sd,
        nw_t_net=nw_net,
        nw_t_gross=newey_west_t(gross),
        sharpe_annual=mean / sd * math.sqrt(DAYS_PER_YEAR) if sd > 0 else math.nan,
        sharpe_annual_gross=(
            float(gross.mean()) / sd_g * math.sqrt(DAYS_PER_YEAR) if sd_g > 0 else math.nan
        ),
        usd_per_day=mean * USD_PER_BP_UNIT,
        gross_over_round_trip=ratio,
        mde_bp=mde,
        mde_nw_bp=mde_nw,
        mde_per_trade_bp=mde_trade,
        n_val_trades_expected=n_val_trades,
        n_val_sessions_expected=n_val,
        top5_trade_share=top5,
        best_day_share=best_day,
        turnover_units_per_day=float(daily["turnover_units"].mean()),
        turnover_units_per_year=float(daily["turnover_units"].sum()) / years,
        roll_units_per_year=float(daily["roll_units"].sum()) / years,
        long=_side(trades, 1),
        short=_side(trades, -1),
        subperiods=periods,
        by_year=by_year,
        corr_eom1_booked=corr_booked,
        corr_eom1_mtm=corr_mtm,
        gates=verdict_gates,
        info_gates=info,
        passed=passed,
    )


# ------------------------------------------------------------------ book admission


@dataclass(frozen=True, slots=True, kw_only=True)
class Check:
    """One admission check: its value, threshold and result."""

    name: str
    value: float
    threshold: float
    passed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Admission:
    """Book admission (sleeve track) on development and validation."""

    card_id: str
    checks: tuple[Check, ...]
    book_candidate: bool
    note: str = (
        "data checks only; mechanism and pre-registration are judged on the card "
        "(BOOK_2026-12-07.md sections 2 and 7b)"
    )

    def to_json(self) -> dict[str, Any]:
        """JSON-ready dict."""
        out: dict[str, Any] = _jsonable(asdict(self))
        return out


def _ex_best5(net: pd.Series) -> float:
    v = np.sort(net.dropna().to_numpy(dtype=float))[:-5]
    return float(v.mean()) if len(v) else math.nan


def sleeve_admission(
    dev_daily: pd.DataFrame,
    dev_trades: pd.DataFrame,
    val_daily: pd.DataFrame,
    val_trades: pd.DataFrame,
    *,
    card_id: str,
    eom1_mtm: pd.Series | None = None,
    eom1_book: pd.Series | None = None,
) -> Admission:
    """Book admission rule (BOOK section 2 + 7b; module docstring) on both windows.

    Args:
        dev_daily: development ``Simulation.daily``.
        dev_trades: development trades.
        val_daily: validation ``Simulation.daily``.
        val_trades: validation trades.
        card_id: candidate id.
        eom1_mtm: EOM-1 H1 MTM proxy over both windows (``examples.eom1_mtm``); None skips it.
        eom1_book: EOM-1 H1 exit-booked stream over both windows (default: the book ledger's).

    Returns:
        ``Admission`` with every check's value and ``book_candidate`` (all checks pass; a NaN
        correlation, i.e. fewer than 250 shared sessions, counts as a failure).
    """
    _check_frames(dev_daily, dev_trades, "development")
    _check_frames(val_daily, val_trades, "validation")
    dn, vn = dev_daily["net_bp"].astype(float), val_daily["net_bp"].astype(float)
    dev_share, _ = ledger.year_share(dn)
    val_share, _ = ledger.year_share(vn)
    pooled = pd.concat([dn, vn])
    booked = pd.concat(
        [
            booked_on_exit(dev_trades, pd.Index(dev_daily.index)),
            booked_on_exit(val_trades, pd.Index(val_daily.index)),
        ]
    )
    book = (
        pd.concat([eom1_booked("development"), eom1_booked("validation")])
        if eom1_book is None
        else eom1_book
    )
    corr_booked = _corr(booked, book) if len(book) else math.nan
    corr_mtm = _corr(pooled, eom1_mtm) if eom1_mtm is not None else math.nan
    finite = [c for c in (corr_booked, corr_mtm) if math.isfinite(c)]
    corr = max(finite) if finite else math.nan
    dev_t = ledger.nw_t(dn.to_numpy(dtype=float))
    values = [
        ("dev_mean_net_gt_0", float(dn.mean()), 0.0, float(dn.mean()) > 0),
        ("val_mean_net_gt_0", float(vn.mean()), 0.0, float(vn.mean()) > 0),
        ("dev_nw_t_ge_1", dev_t, ADMIT_DEV_T, dev_t >= ADMIT_DEV_T),
        ("dev_mean_ex_best5_gt_0", _ex_best5(dn), 0.0, _ex_best5(dn) > 0),
        ("val_mean_ex_best5_gt_0", _ex_best5(vn), 0.0, _ex_best5(vn) > 0),
        ("dev_year_share_le_40pct", dev_share, ADMIT_DEV_YEAR_SHARE, dev_share <= 0.40),
        ("val_year_share_le_60pct", val_share, ADMIT_VAL_YEAR_SHARE, val_share <= 0.60),
        ("corr_eom1_lt_0.3", corr, ADMIT_MAX_CORR, corr < ADMIT_MAX_CORR),
        ("corr_eom1_booked", corr_booked, ADMIT_MAX_CORR, corr_booked < ADMIT_MAX_CORR),
        ("corr_eom1_mtm", corr_mtm, ADMIT_MAX_CORR, corr_mtm < ADMIT_MAX_CORR),
    ]
    checks = tuple(
        Check(name=k, value=float(v), threshold=th, passed=bool(ok)) for k, v, th, ok in values
    )
    deciding = {c.name: c for c in checks if c.name not in {"corr_eom1_booked", "corr_eom1_mtm"}}
    return Admission(
        card_id=card_id, checks=checks, book_candidate=all(c.passed for c in deciding.values())
    )


# ------------------------------------------------------------------ trial rows


def check_candidate_id(card_id: str) -> None:
    """Three non-empty segments ``CARD-1/H1/variant`` with no dash in the middle segment."""
    parts = card_id.split("/")
    if len(parts) != 3 or not all(parts) or "-" in parts[1]:
        msg = f"candidate id must be 'CARD-1/H1/variant' (no '-' in the middle): {card_id!r}"
        raise ValueError(msg)


def code_hash(paths: Sequence[Path]) -> str:
    """sha256 over the bytes of ``paths`` in the given order."""
    h = hashlib.sha256()
    for p in paths:
        h.update(p.read_bytes())
    return h.hexdigest()


type RowSpec = tuple[str, float | bool, str, int]  # metric, value, unit, n_obs


def _row(
    v: L0Verdict | Admission,
    sample: str,
    spec: RowSpec,
    *,
    run_id: str,
    cost_id: str,
    code: str,
    note: str,
) -> dict[str, Any]:
    metric, value, unit, n_obs = spec
    x = float(value)
    return {
        "candidate_id": v.card_id,
        "run_id": run_id,
        "sample": sample,
        "metric": metric,
        "value": x if math.isfinite(x) else None,
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": cost_id,
        "code": code,
        "status": "ok",
        "note": note,
    }


def _defined(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop rows with an undefined metric (NaN): the trial ledger accepts finite values only."""
    return [r for r in rows if r["value"] is not None]


def trial_rows(
    verdict: L0Verdict, *, run_id: str, code: str, note: str = ""
) -> list[dict[str, Any]]:
    """Rows in the format of ``research/signals/L0/trials.jsonl`` for one sample's verdict."""
    check_candidate_id(verdict.card_id)
    s, n, t = verdict.sample, verdict.sessions, verdict.trades
    kw: dict[str, Any] = {"run_id": run_id, "cost_id": verdict.cost_id, "code": code, "note": note}
    spec: list[RowSpec] = [
        ("trades", t, "count", t),
        ("gross_bp_per_trade", verdict.gross_per_trade_bp, "bp", t),
        ("net_bp_per_trade", verdict.net_per_trade_bp, "bp", t),
        ("gross_over_round_trip", verdict.gross_over_round_trip, "ratio", t),
        ("gross_mean_daily", verdict.gross_per_day_bp, "bp", n),
        ("mean_daily_net", verdict.net_per_day_bp, "bp", n),
        ("daily_net_nw_t", verdict.nw_t_net, "t", n),
        ("gross_daily_nw_t", verdict.nw_t_gross, "t", n),
        ("sharpe_annual", verdict.sharpe_annual, "ratio", n),
        ("usd_per_day", verdict.usd_per_day, "USD", n),
        ("validation_mde_bp_per_trade", verdict.mde_per_trade_bp, "bp", t),
        ("validation_mde_daily_bp", verdict.mde_bp, "bp", n),
        ("validation_mde_nw_bp", verdict.mde_nw_bp, "bp", n),
        ("top5_trade_share", verdict.top5_trade_share, "share", t),
        ("turnover", verdict.turnover_units_per_day, "units/day", n),
        ("long_net_bp_per_trade", verdict.long.net_per_trade_bp, "bp", verdict.long.trades),
        ("short_net_bp_per_trade", verdict.short.net_per_trade_bp, "bp", verdict.short.trades),
        ("corr_eom1_booked", verdict.corr_eom1_booked, "corr", n),
        ("corr_eom1_mtm", verdict.corr_eom1_mtm, "corr", n),
    ]
    for p in verdict.subperiods:
        prefix = f"sub_{p.name}" if s == "development" else f"year_{p.name}"
        spec += [
            (f"{prefix}_mean_net_bp", p.mean_daily_net_bp, "bp", p.sessions),
            (f"{prefix}_net_bp_per_trade", p.net_per_trade_bp, "bp", p.trades),
            (f"{prefix}_n", p.trades, "count", p.trades),
        ]
    spec += [(f"rule_{k}", ok, "pass", n) for k, ok in verdict.gates.items()]
    spec += [(f"info_{k}", ok, "pass", n) for k, ok in verdict.info_gates.items()]
    if verdict.passed is not None:
        spec.append(("rule_all_pass", verdict.passed, "pass", n))
    return _defined([_row(verdict, s, row, **kw) for row in spec])


def admission_rows(
    adm: Admission, *, run_id: str, cost_id: str, code: str, dev_n: int, val_n: int
) -> list[dict[str, Any]]:
    """Trial rows of the admission checks (sample of each check's window; the flag: validation)."""
    rows = []
    kw: dict[str, Any] = {"run_id": run_id, "cost_id": cost_id, "code": code, "note": adm.note}
    for c in adm.checks:
        sample = "development" if c.name.startswith("dev_") else "validation"
        n = dev_n if sample == "development" else val_n
        if c.name.startswith("corr"):
            n = dev_n + val_n
        unit = (
            "corr" if c.name.startswith("corr") else "t" if "nw_t" in c.name
            else "share" if "share" in c.name else "bp"
        )  # fmt: skip
        rows.append(_row(adm, sample, (f"adm_{c.name}", c.value, unit, n), **kw))
        rows.append(_row(adm, sample, (f"adm_{c.name}_pass", c.passed, "pass", n), **kw))
    flag: RowSpec = ("book_candidate", adm.book_candidate, "pass", dev_n + val_n)
    rows.append(_row(adm, "validation", flag, **kw))
    return _defined(rows)


def dumps_rows(rows: Sequence[Mapping[str, Any]]) -> str:
    """JSON lines (one row per line, trailing newline), ready to append to ``trials.jsonl``."""
    return "".join(json.dumps(r) + "\n" for r in rows)


__all__ = [
    "Admission",
    "Check",
    "HoldoutSealedError",
    "L0Verdict",
    "admission_rows",
    "booked_on_exit",
    "check_candidate_id",
    "code_hash",
    "dumps_rows",
    "eom1_booked",
    "l0_verdict",
    "newey_west_t",
    "sleeve_admission",
    "trial_rows",
]
