# ruff: noqa: PLR0915
"""L0 batch 33 screen A (Claude): SQZ-1 (delivery scarcity and the roll) and FOMCSTIR-1 (STIR).

Binding cards: ``research/signals/L0/batch_2026-12-08_b33_twins.md``, the sections Rank 1, Rank 3
and 2 of ``research/ideas/gap_scan_2026-12-08/CARDS_round2.md`` and the common rules of
``research/signals/L0/batch_2026-12-08_b31_clocks.md``. Numbered rulings are in ``REPORT.md``
(written before any return was computed). Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b33a/run_b33a.py

SQZ-1 reads only rows dated before 2023-01-01 (ROLL-2's 2023-2026 holdout footprint stays
unread); FOMCSTIR-1 reads only rows dated before 2025-01-01. Writes ``results.json`` and
``trials.jsonl`` next to this file: aggregates only, no price level, no trade ledger, no
desk-cost parameter.
"""

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.dataset as ds

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.screen.marks import treasury_marks
from ustalpha.screen.reference import eom1_mtm
from ustalpha.studies import roll2 as r2

type FloatArray = npt.NDArray[np.float64]
type Row = dict[str, Any]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SQZ_SEAL: Final = date(2023, 1, 1)  # ROLL-2 holdout footprint starts here (batch 33)
SEAL: Final = date(2025, 1, 1)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SQZ_WINDOWS: Final = ("development", "validation")
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DEV_YEARS: Final = 8.57
VAL_YEARS: Final = 4.0
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
# SQZ-1
SQZ_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
FACE_USD: Final[dict[str, float]] = {r: (200_000.0 if r == "ZT" else 100_000.0) for r in SQZ_ROOTS}
Z_LOOKBACK: Final = 12
Z_MIN: Final = 6
Z_CUT: Final = 0.5
TN_FIRST_FND: Final = date(2016, 2, 29)
BASIS_FROM: Final = date(2018, 1, 1)
SOMA_DAYS: Final = 14
FEE_SESSIONS: Final = 5
SIGNAL_OFFSET: Final = -11
SHORT_TERMS: Final = frozenset({"2-Year", "3-Year", "4-Year", "5-Year", "5-Year 2-Month"})
# FOMCSTIR-1
PACK: Final = (5, 8)
STIR_FEE_BP: Final[dict[str, float]] = {"GE": 2.5 / 25.0, "SR3": 2.5 / 25.0, "ZQ": 2.5 / 41.67}
ZT_TREND_N: Final = 20
LOADED: dict[str, list[date]] = {"SQZ-1": [], "FOMCSTIR-1": []}  # latest date loaded per card


class SealError(ValueError):
    """A row dated on or after a card's seal was about to be used."""


def note_loaded(card: str, days: Iterable[Any]) -> None:
    """Record the latest date loaded for ``card`` and refuse anything at or past its seal."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    top = max(vals)
    limit = SQZ_SEAL if card == "SQZ-1" else SEAL
    if top >= limit:
        msg = f"{card}: loaded a row dated {top} (seal {limit})"
        raise SealError(msg)
    LOADED[card].append(top)


# ---------------------------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------------------------


def business_days(a: date, b: date) -> list[date]:
    """CBOT business days a..b inclusive (ROLL-2 definition 1)."""
    return [
        d for d in (a + timedelta(days=i) for i in range((b - a).days + 1)) if r2.is_business_day(d)
    ]


def window_of(day: date) -> str | None:
    """Window name of a date, or None."""
    for name, (a, b) in WINDOWS.items():
        if a <= day <= b:
            return name
    return None


def ny_ts(day: date, clock: time = time(15, 0)) -> pd.Timestamp:
    """A New York wall-clock time on ``day`` as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, clock, tzinfo=NY)).tz_convert("UTC")


def fomc_scheduled() -> list[date]:
    """Scheduled FOMC statement days (ruling 19)."""
    f = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")
    f = f.loc[f["scheduled"] == 1]
    return sorted(pd.Timestamp(d).date() for d in f["date"])


def month_end_days(days: Sequence[date]) -> set[date]:
    """The last three business days of every month spanned by ``days`` (EOM-1 earned days)."""
    out: set[date] = set()
    months = {(d.year, d.month) for d in days}
    for y, m in months:
        last = r2.last_business_day(y, m)
        out |= {last, r2.add_business_days(last, -1), r2.add_business_days(last, -2)}
    return out


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling 4)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """Mean / (sd / sqrt(n))."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def event_nw_t(x: FloatArray) -> float:
    """Event Newey-West t with lag max(floor(4 (n/100)^(2/9)), 2) (ruling 3)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    lag = max(int(4 * (len(v) / 100) ** (2 / 9)), 2)
    se = nw_se(v, lag)
    return float(v.mean() / se) if se > 0 else math.nan


def r4(x: Any) -> float:
    """Round for JSON (NaN kept)."""
    v = float(x)
    return round(v, 4) if math.isfinite(v) else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One evaluated rule: its events and its daily net series per window."""

    name: str
    cost_id: str
    stress_id: str
    events: pd.DataFrame  # window, day (event date), year, side, gross, cost, stress[, stress2]
    daily: dict[str, pd.Series]  # window -> net bp per business day (zero when flat)
    daily_gross: dict[str, pd.Series]


def daily_series(
    events: pd.DataFrame, moves: Mapping[int, Mapping[date, float]], cal: Sequence[date]
) -> tuple[pd.Series, pd.Series]:
    """Net and gross daily series on ``cal`` (ruling 4): MTM moves x side, cost on the exit day."""
    gross = pd.Series(0.0, index=pd.Index(list(cal), dtype=object))
    cost = pd.Series(0.0, index=gross.index)
    for idx, ev in events.iterrows():
        for d, mv in moves[int(idx)].items():  # type: ignore[call-overload]
            if d in gross.index:
                gross.loc[d] += float(ev["side"]) * mv
        if ev["exit"] in cost.index:
            cost.loc[ev["exit"]] += float(ev["cost"])
    return gross - cost, gross


def window_stats(ev: pd.DataFrame, daily: pd.Series, daily_gross: pd.Series) -> Row:
    """Every per-window statistic of one arm (aggregates only)."""
    n = len(ev)
    out: Row = {"events": n, "sessions": len(daily)}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    net = (ev["gross"] - ev["cost"]).astype(float)
    d = daily.to_numpy(dtype=float)
    total = float(d.sum())
    ex5 = np.sort(d)[: max(len(d) - BEST_N, 0)]
    best_ev = np.sort(net.to_numpy())[::-1]
    by_year = net.groupby(ev["year"].to_numpy()).agg(["size", "mean", "sum"])
    dsum = pd.Series(d, index=[x.year for x in daily.index]).groupby(level=0).sum()
    out |= {
        "gross": r4(ev["gross"].mean()),
        "cost": r4(ev["cost"].mean()),
        "net": r4(net.mean()),
        "median_net": r4(net.median()),
        "sd_net": r4(net.std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4((net > 0).mean()),
        "t_event_iid": r4(iid_t(net.to_numpy())),
        "t_event_nw": r4(event_nw_t(net.to_numpy())),
        "t_gross_event_iid": r4(iid_t(ev["gross"].to_numpy(dtype=float))),
        "t_floored": r4(floored_t(d)),
        "t_floored_gross": r4(floored_t(daily_gross.to_numpy(dtype=float))),
        "net_stress": r4((ev["gross"] - ev["stress"]).mean()),
        "t_event_iid_stress": r4(iid_t((ev["gross"] - ev["stress"]).to_numpy(dtype=float))),
        "daily_mean": r4(d.mean()),
        "daily_mean_ex_best5": r4(ex5.mean()) if len(ex5) else math.nan,
        "net_sum": r4(net.sum()),
        "top5_share": r4(best_ev[:BEST_N].sum() / net.sum()) if net.sum() > 0 else math.nan,
        "max_year_share": r4(float((dsum / total).max())) if total > 0 else math.nan,
        "by_year": {
            str(y): {"n": int(row["size"]), "net": r4(row["mean"])} for y, row in by_year.iterrows()
        },
        "long": {
            "n": int((ev["side"] > 0).sum()),
            "net": r4(net[ev["side"] > 0].mean()) if (ev["side"] > 0).any() else math.nan,
        },
        "short": {
            "n": int((ev["side"] < 0).sum()),
            "net": r4(net[ev["side"] < 0].mean()) if (ev["side"] < 0).any() else math.nan,
        },
    }
    if "stress2" in ev.columns:
        out["net_stress2"] = r4((ev["gross"] - ev["stress2"]).mean())
    return out


def l0_gates(dev: Mapping[str, Any], ev_dev: pd.DataFrame) -> Row:
    """PROCESS section 1 gates on development (ruling 6)."""
    n = int(dev.get("events", 0))
    if n == 0:
        return {"pass": False, "underpowered": True, "verdict": "no events"}
    net = (ev_dev["gross"] - ev_dev["cost"]).astype(float)
    yrs = ev_dev["year"].to_numpy()
    sub = {
        k: r4(net[(yrs >= a) & (yrs <= b)].mean()) if ((yrs >= a) & (yrs <= b)).any() else math.nan
        for k, (a, b) in SUBPERIODS.items()
    }
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    n_val = n * VAL_YEARS / DEV_YEARS
    mde = 2.0 * sd / math.sqrt(n_val) if n_val > 0 else math.nan
    rt = float(ev_dev["cost"].mean())
    g = {
        "t_floored_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross"] >= GROSS_MULTIPLE * rt),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net"]),
    }
    under = n < UNDERPOWERED_N
    ok = all(g.values())
    verdict = ("pass, underpowered: review" if under else "pass") if ok else "fail"
    return {
        "gates": g,
        "subperiod_net": sub,
        "val_mde": r4(mde),
        "gross_over_rt": r4(dev["gross"] / rt) if rt > 0 else math.nan,
        "underpowered": under,
        "pass": ok and not under,
        "verdict": verdict,
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], eom_corr: float, *, recent: bool) -> Row:
    """Batch 16 admission plus recent net > 0 (ruling 7)."""
    dev, val = st["development"], st["validation"]

    def pos(x: Any) -> bool:
        return bool(math.isfinite(float(x)) and float(x) > 0)

    c: dict[str, bool] = {
        "dev_net_gt_0": pos(dev.get("net", math.nan)),
        "val_net_gt_0": pos(val.get("net", math.nan)),
        "dev_t_floored_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
        "recent_net_gt_0": pos(st["recent"].get("net", math.nan)) if recent else False,
    }
    return {
        "checks": c,
        "recent_read": recent,
        "candidate": all(c.values()),
        "eom_corr_devval": r4(eom_corr),
    }


def corr(a: pd.Series, b: pd.Series) -> float:
    """Pearson correlation on the union of dates, zeros where a series has no value."""
    idx = a.index.union(b.index)
    x = a.reindex(idx, fill_value=0.0).astype(float)
    y = b.reindex(idx, fill_value=0.0).astype(float)
    if x.std() == 0 or y.std() == 0:
        return math.nan
    return float(x.corr(y))


def eom_proxy(windows: Sequence[str]) -> pd.Series:
    """EOM-1 proxy daily MTM net over the given windows (ruling 8)."""
    parts = [eom1_mtm(w) for w in windows]
    s = pd.concat(parts).astype(float)
    return s[~s.index.duplicated()]


# ---------------------------------------------------------------------------------------------
# SQZ-1 inputs
# ---------------------------------------------------------------------------------------------


def read_dataset(path: Path, columns: Sequence[str], flt: Any) -> pd.DataFrame:
    """Read a hive-partitioned Parquet dataset with a filter applied before loading."""
    d = ds.dataset(path, format="parquet", partitioning="hive")
    return d.to_table(columns=list(columns), filter=flt).to_pandas()


def sqz_securities() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Notes and bonds of the master, and their auctions before 2023 (ruling 12-13)."""
    sec = pd.read_parquet(DATA_DIR / "cash" / "securities" / "securities.parquet")
    sec = sec.loc[sec["security_type"].isin(["note", "bond"])].copy()
    auc = pd.read_parquet(
        DATA_DIR / "cash" / "securities" / "auctions.parquet",
        columns=["cusip", "auction_date", "total_accepted_usd", "results_at_utc", "security_type"],
        filters=[("auction_date", "<", pd.Timestamp(SQZ_SEAL))],
    )
    note_loaded("SQZ-1", auc["auction_date"])
    auc = auc.loc[auc["security_type"].isin(["note", "bond"])].copy()
    first = auc.groupby("cusip")["auction_date"].min()
    sec = sec.loc[sec["cusip"].isin(first.index)]
    return sec.assign(first_auction=sec["cusip"].map(first)), auc


def add_months(d: date, months: int) -> date:
    """``d`` plus a number of calendar months (day clipped to the month's length)."""
    y, m0 = divmod(d.year * 12 + d.month - 1 + months, 12)
    last = (date(y + (m0 + 1) // 12, (m0 + 1) % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m0 + 1, min(d.day, last))


def eligible(root: str, sec: pd.DataFrame, delivery: date) -> pd.DataFrame:
    """Issues in the card's basket table for ``root`` and the delivery month (ruling 12)."""
    mat = sec["maturity"].dt.date
    term = sec["original_security_term"].astype(str)
    lo_hi: dict[str, tuple[date, date | None]] = {
        "ZT": (add_months(delivery, 21), add_months(delivery, 24)),
        "ZF": (add_months(delivery, 50), None),
        "ZN": (add_months(delivery, 78), add_months(delivery, 120)),
        "TN": (add_months(delivery, 113), add_months(delivery, 120)),
        "ZB": (add_months(delivery, 180), add_months(delivery, 300)),
        "UB": (add_months(delivery, 300), None),
    }
    lo, hi = lo_hi[root]
    ok = mat >= lo
    if hi is not None:
        ok &= (mat < hi) if root == "ZB" else (mat <= hi)
    match root:
        case "ZT" | "ZF":
            ok &= (sec["security_type"] == "note") & term.isin(SHORT_TERMS)
        case "ZN":
            ok &= sec["security_type"] == "note"
        case "TN":
            ok &= (sec["security_type"] == "note") & (term == "10-Year")
        case _:
            ok &= sec["security_type"] == "bond"
    return sec.loc[ok]


def master_ctd(root: str, sec: pd.DataFrame, delivery: date, signal: pd.Timestamp) -> str | None:
    """Shortest-maturity eligible issue whose first auction was out before ``signal``."""
    e = eligible(root, sec, delivery)
    e = e.loc[e["first_auction"] < signal.tz_convert(None).normalize()]
    if e.empty:
        return None
    e = e.sort_values(["maturity", "coupon_pct", "cusip"], ascending=[True, False, True])
    return str(e["cusip"].iloc[0])


def outstanding(auc: pd.DataFrame, cusip: str, signal: pd.Timestamp) -> float:
    """Sum of accepted amounts of the CUSIP's auctions out before ``signal`` (ruling 13)."""
    a = auc.loc[auc["cusip"] == cusip]
    known = a["results_at_utc"].notna()
    out_ok = (known & (a["results_at_utc"] < signal)) | (
        ~known & (a["auction_date"] < signal.tz_convert(None).normalize())
    )
    v = float(a.loc[out_ok, "total_accepted_usd"].sum())
    return v if v > 0 else math.nan


def basis_ctds() -> pd.DataFrame:
    """``basis/v1`` survey CTD rows of the front contracts, 2018-2022 (ruling 12)."""
    path = DATA_DIR / "derived" / "basis" / "v1"
    flt = (
        (ds.field("year") <= SQZ_SEAL.year - 1)
        & (ds.field("snapshot") == "survey")
        & (ds.field("session_date") < pd.Timestamp(SQZ_SEAL))
    )
    b = read_dataset(
        path, ["root", "session_date", "contract_month", "ctd_cusip", "available_at"], flt
    )
    note_loaded("SQZ-1", b["session_date"])
    b = b.dropna(subset=["ctd_cusip"]).drop_duplicates(["root", "session_date", "contract_month"])
    return b.assign(contract_month=b["contract_month"].dt.date)


def basis_ctd(b: pd.DataFrame, root: str, delivery: date, signal: pd.Timestamp) -> str | None:
    """Latest survey CTD of the front contract published before ``signal``."""
    x = b.loc[
        (b["root"] == root) & (b["contract_month"] == delivery) & (b["available_at"] < signal)
    ]
    if x.empty:
        return None
    return str(x.sort_values("available_at")["ctd_cusip"].iloc[-1])


def seclending() -> pd.DataFrame:
    """SOMA lending detail rows 2010-2022: holdings and fees by CUSIP (rulings 16-17)."""
    path = DATA_DIR / "funding" / "nyfed_seclending" / "details"
    flt = (
        (ds.field("year") >= 2010)
        & (ds.field("year") <= SQZ_SEAL.year - 1)
        & (ds.field("operation_date") < pd.Timestamp(SQZ_SEAL, tz="UTC"))
    )
    s = read_dataset(
        path, ["operation_date", "cusip", "soma_holdings_usd", "wavg_fee_bp", "available_at"], flt
    )
    note_loaded("SQZ-1", s["operation_date"].dt.tz_convert(NY).dt.date)
    return s.assign(op_day=s["operation_date"].dt.tz_convert(NY).dt.date)


# ---------------------------------------------------------------------------------------------
# SQZ-1 marks and per-roll quantities (ROLL-2 definitions)
# ---------------------------------------------------------------------------------------------


def excluded_days(root: str) -> set[date]:
    """Days without a level-(a) mark: quality rows with action ``exclude`` (ruling 9)."""
    q = pd.read_csv(r2.study_dir() / "quality.csv")
    q = q.loc[
        (q["action"] == "exclude")
        & q["root"].isin(["*", root])
        & q["schema"].isin(["*", "ohlcv-1m"])
    ]
    out: set[date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        out |= {d.date() for d in pd.date_range(a, b, freq="D")}
    return out


def day_table(
    roll: pd.Series, marks: pd.DataFrame, settle: pd.DataFrame, excluded: set[date], sign: float
) -> pd.DataFrame:
    """One roll pair's business days: C1 marks, settlements, SS, OI and the mark M (ruling 9)."""
    days = business_days(roll["start_session"], roll["end_session"])
    tab = pd.DataFrame(index=pd.Index(days, dtype=object))
    ids = {"front": roll["front_id"], "next": roll["next_id"], "spread": roll["spread_id"]}
    for leg, iid in ids.items():
        m = marks.loc[marks["instrument_id"] == iid].set_index("session_date")
        c1 = m["mark"].reindex(days) if len(m) else pd.Series(np.nan, index=days)
        c1 = c1.where(~c1.index.isin(excluded))
        tab[f"{leg}_c1"] = c1.to_numpy(dtype=float)
        tab[f"{leg}_1459"] = (
            (m["mark_minute"].reindex(days) == "14:59").to_numpy(dtype=bool)
            if len(m)
            else np.zeros(len(days), dtype=bool)
        )
        s = settle.loc[settle["instrument_id"] == iid].set_index("trade_date")
        s = s[~s.index.duplicated(keep="last")]
        for src, dst in (
            ("settle_px", "settle"),
            ("open_interest", "oi"),
            ("open_interest_at", "oi_at"),
        ):
            tab[f"{dst}_{leg}"] = s[src].reindex(days).to_numpy()
    tab["spread_c1"] = sign * tab["spread_c1"]
    tab["ss"] = tab["settle_front"] - tab["settle_next"]
    has_a = tab["spread_c1"].notna()
    tab["mark"] = tab["spread_c1"].where(has_a, tab["ss"])
    tab["level"] = np.where(has_a, "a", np.where(tab["ss"].notna(), "b", ""))
    return tab


def latest(tab: pd.DataFrame, col: str, upto: date, after: date | None = None) -> date | None:
    """Latest business day d <= ``upto`` (and > ``after``) whose ``col`` is not missing."""
    ok = tab[col].notna().to_numpy() & np.array([d <= upto for d in tab.index])
    if after is not None:
        ok &= np.array([d > after for d in tab.index])
    hits = tab.index[ok]
    return hits[-1] if len(hits) else None


def convention_check(rolls: pd.DataFrame, data: Mapping[str, Any]) -> Row:
    """ROLL-2 definition 3 on development sessions with a 14:59 spread bar (ruling 9)."""
    diffs: list[float] = []
    ticks: list[float] = []
    for _, roll in rolls.iterrows():
        if window_of(roll["fnd"]) != "development":
            continue
        tab = data[roll["root"]](roll, 1.0)
        tab = tab.loc[[d <= roll["fnd"] for d in tab.index]]
        ok = tab["spread_1459"] & tab["spread_c1"].notna() & tab["ss"].notna()
        diffs.extend((tab.loc[ok, "spread_c1"] - tab.loc[ok, "ss"]).tolist())
        ticks.extend([float(roll["front_tick"])] * int(ok.sum()))
    med = float(np.median(diffs)) if diffs else math.nan
    tick = float(np.median(ticks)) if ticks else math.nan
    return {
        "n_sessions": len(diffs),
        "median_listed_minus_ss_front_ticks": r4(med / tick),
        "passes": bool(abs(med) <= tick + 1e-12),
    }


def bp(points: float, pf: float, root: str) -> float:
    """Points of the spread to bp of the front leg per unit (ROLL-2 definition 8)."""
    return float(r2.points_to_bp(points, pf, root))


def front_price(tab: pd.DataFrame, day: date) -> float:
    """P_f(day): the front's C1 mark, else its settlement."""
    v = tab.loc[day, "front_c1"]
    return float(v) if pd.notna(v) else float(tab.loc[day, "settle_front"])


def sqz_roll(
    roll: pd.Series,
    tab: pd.DataFrame,
    *,
    sec: pd.DataFrame,
    auc: pd.DataFrame,
    basis: pd.DataFrame,
    lend: pd.DataFrame,
    fomc: set[date],
) -> Row:
    """Signal inputs, trade and daily moves of one root-roll (rulings 9-17)."""
    root, fnd = str(roll["root"]), roll["fnd"]
    row: Row = {"root": root, "fnd": fnd, "window": window_of(fnd)}
    sig_day = r2.add_business_days(fnd, SIGNAL_OFFSET)
    sig_ts = ny_ts(sig_day)
    delivery = roll["delivery"]
    # open interest of the front published before the signal
    pub = tab["oi_front"].notna() & tab["oi_at_front"].notna()
    pub &= pd.Series(
        [t < sig_ts if pd.notna(t) else False for t in tab["oi_at_front"]], index=tab.index
    )
    oi = math.nan
    if pub.any():
        sub = tab.loc[pub]
        oi = float(sub.loc[sub["oi_at_front"].idxmax(), "oi_front"])
    # CTD
    src = "master"
    ctd: str | None = None
    if fnd >= BASIS_FROM:
        ctd = basis_ctd(basis, root, delivery, sig_ts)
        src = "basis" if ctd is not None else "master_fallback"
    if ctd is None:
        ctd = master_ctd(root, sec, delivery, sig_ts)
    par = outstanding(auc, ctd, sig_ts) if ctd is not None else math.nan
    r_val = math.log(oi * FACE_USD[root] / par) if oi > 0 and par > 0 else math.nan
    # SOMA holdings and fee
    soma = math.nan
    fee = math.nan
    if ctd is not None:
        lc = lend.loc[(lend["cusip"] == ctd) & (lend["available_at"] < sig_ts)]
        h = lc.loc[
            (lc["op_day"] >= sig_day - timedelta(days=SOMA_DAYS))
            & (lc["op_day"] <= sig_day)
            & lc["soma_holdings_usd"].notna()
        ]
        if len(h):
            soma = float(h.sort_values("available_at")["soma_holdings_usd"].iloc[-1])
        first_fee_day = r2.add_business_days(sig_day, -(FEE_SESSIONS - 1))
        f = lc.loc[(lc["op_day"] >= first_fee_day) & (lc["op_day"] <= sig_day), "wavg_fee_bp"]
        f = f.dropna()
        fee = float(f.mean()) if len(f) else math.nan
    flt = par - soma if math.isfinite(soma) else math.nan
    r_s1 = math.log(oi * FACE_USD[root] / flt) if oi > 0 and flt > 0 else math.nan
    row |= {
        "signal_day": sig_day,
        "oi": oi,
        "ctd_source": src,
        "ctd_found": ctd is not None,
        "r": r_val,
        "r_s1": r_s1,
        "soma_found": math.isfinite(soma),
        "fee": fee,
    }
    # trade (ROLL-2 definitions 5-8)
    e = latest(tab, "mark", roll["fnd_m10"], after=roll["prev_fnd"])
    x = latest(tab, "mark", roll["fnd_m2"], after=e) if e is not None else None
    if e is None or x is None:
        return row | {"traded": False}
    pf = front_price(tab, e)
    move = float(tab.loc[x, "mark"] - tab.loc[e, "mark"])
    held = [d for d in tab.index if e < d <= x]
    moves: dict[date, float] = {}
    last = float(tab.loc[e, "mark"])
    for d in held:
        v = tab.loc[d, "mark"]
        if pd.notna(v):
            moves[d] = bp(float(v) - last, pf, root)
            last = float(v)
    fx = front_price(tab, x)
    row |= {
        "traded": True,
        "entry": e,
        "exit": x,
        "entry_level": str(tab.loc[e, "level"]),
        "exit_level": str(tab.loc[x, "level"]),
        "long_bp": bp(move, pf, root),
        "cost": float(r2.spread_v1_bp(float(roll["spread_tick"]), pf, root)),
        "stress": float(
            r2.tick_v1_legs_bp(float(roll["front_tick"]), float(roll["next_tick"]), pf, root)
        ),
        "front_dy_bp": -bp(fx - pf, pf, root),
        "fomc_in_hold": any(d in fomc for d in held),
        "moves": moves,
    }
    return row


def zscore_col(df: pd.DataFrame, col: str) -> pd.Series:
    """Z of ``col`` against the same root's previous 12 defined values, at least 6 (ruling 14)."""
    out = pd.Series(np.nan, index=df.index)
    for _, g in df.sort_values("fnd").groupby("root", sort=False):
        hist: list[float] = []
        for i, v in zip(g.index, g[col], strict=True):
            prev = hist[-Z_LOOKBACK:]
            if len(prev) >= Z_MIN and math.isfinite(v):
                sd = float(np.std(prev, ddof=1))
                if sd > 0:
                    out.loc[i] = (v - float(np.mean(prev))) / sd
            if math.isfinite(v):
                hist.append(float(v))
    return out


def side_of(z: float) -> int:
    """+1 long spread if z >= 0.5, -1 if z <= -0.5, else 0."""
    if not math.isfinite(z):
        return 0
    if z >= Z_CUT:
        return 1
    if z <= -Z_CUT:
        return -1
    return 0


def sqz_arm(
    name: str, rolls: pd.DataFrame, zcol: str, *, exclude_fomc: bool, cal: Mapping[str, list[date]]
) -> Arm:
    """Events and daily series of one SQZ-1 rule."""
    sel = rolls.loc[rolls["traded"]].copy()
    sel["side"] = [side_of(z) for z in sel[zcol]]
    sel = sel.loc[sel["side"] != 0]
    if exclude_fomc:
        sel = sel.loc[~sel["fomc_in_hold"].astype(bool)]
    ev = pd.DataFrame(
        {
            "window": sel["window"],
            "day": sel["exit"],
            "exit": sel["exit"],
            "fnd": sel["fnd"],
            "root": sel["root"],
            "year": [d.year for d in sel["exit"]],
            "side": sel["side"].astype(float),
            "gross": sel["side"].astype(float) * sel["long_bp"].astype(float),
            "cost": sel["cost"].astype(float),
            "stress": sel["stress"].astype(float),
            "long_bp": sel["long_bp"].astype(float),
            "front_dy_bp": sel["front_dy_bp"].astype(float),
        }
    )
    moves = {int(i): sel.loc[i, "moves"] for i in sel.index}
    daily: dict[str, pd.Series] = {}
    daily_g: dict[str, pd.Series] = {}
    for w in SQZ_WINDOWS:
        e = ev.loc[ev["window"] == w]
        daily[w], daily_g[w] = daily_series(e, moves, cal[w])
    return Arm(
        name=name,
        cost_id="spread-v1",
        stress_id="tick-v1",
        events=ev,
        daily=daily,
        daily_gross=daily_g,
    )


def run_sqz(fomc: set[date]) -> tuple[dict[str, Arm], Row]:
    """Build every SQZ-1 root-roll and the H1, S1, S2 arms (and the FOMC sensitivity)."""
    sec, auc = sqz_securities()
    basis = basis_ctds()
    lend = seclending()
    rolls_all = r2.rolls()
    note_loaded("SQZ-1", rolls_all["end_session"])
    rolls_all = rolls_all.loc[rolls_all["fnd"] <= WINDOWS["validation"][1]]
    rolls_all = rolls_all.loc[(rolls_all["root"] != "TN") | (rolls_all["fnd"] >= TN_FIRST_FND)]
    tables: dict[str, Any] = {}
    for root in SQZ_ROOTS:
        bars = r2.bars_1m(root)
        note_loaded("SQZ-1", bars["session_date"])
        settle = r2.settlements(root)
        note_loaded("SQZ-1", settle["trade_date"])
        marks = r2.c1_marks(bars)
        ex = excluded_days(root)

        def make(
            roll: pd.Series,
            sign: float,
            *,
            m: pd.DataFrame = marks,
            s: pd.DataFrame = settle,
            x: set[date] = ex,
        ) -> pd.DataFrame:
            fnd = roll["fnd"]
            return day_table(
                roll,
                m.loc[m["session_date"] <= roll["end_session"]],
                s.loc[s["fnd"] == fnd],
                x,
                sign,
            )

        tables[root] = make
    conv = convention_check(rolls_all, tables)
    sign = 1.0 if conv["passes"] else -1.0
    rows = []
    for _, roll in rolls_all.sort_values(["root", "fnd"]).iterrows():
        tab = tables[roll["root"]](roll, sign)
        rows.append(sqz_roll(roll, tab, sec=sec, auc=auc, basis=basis, lend=lend, fomc=fomc))
    df = pd.DataFrame(rows)
    df["z"] = zscore_col(df, "r")
    df["z_s1"] = zscore_col(df, "r_s1")
    df["z_s2"] = zscore_col(df, "fee")
    cal = {w: business_days(*WINDOWS[w]) for w in SQZ_WINDOWS}
    arms = {
        "SQZ-1/H1/b33": sqz_arm("SQZ-1/H1/b33", df, "z", exclude_fomc=True, cal=cal),
        "SQZ-1/H1allfomc/b33": sqz_arm("SQZ-1/H1allfomc/b33", df, "z", exclude_fomc=False, cal=cal),
        "SQZ-1/S1/b33": sqz_arm("SQZ-1/S1/b33", df, "z_s1", exclude_fomc=True, cal=cal),
        "SQZ-1/S2/b33": sqz_arm("SQZ-1/S2/b33", df, "z_s2", exclude_fomc=True, cal=cal),
    }
    traded = df.loc[df["traded"]]
    info: Row = {
        "convention_check": conv,
        "root_rolls": {w: int((df["window"] == w).sum()) for w in SQZ_WINDOWS},
        "root_rolls_traded_marks": {w: int((traded["window"] == w).sum()) for w in SQZ_WINDOWS},
        "z_defined": {w: int(df.loc[df["window"] == w, "z"].notna().sum()) for w in SQZ_WINDOWS},
        "z_s1_defined": {
            w: int(df.loc[df["window"] == w, "z_s1"].notna().sum()) for w in SQZ_WINDOWS
        },
        "z_s2_defined": {
            w: int(df.loc[df["window"] == w, "z_s2"].notna().sum()) for w in SQZ_WINDOWS
        },
        "ctd_source": {
            w: df.loc[df["window"] == w, "ctd_source"].value_counts().to_dict() for w in SQZ_WINDOWS
        },
        "ctd_missing": int((~df["ctd_found"]).sum()),
        "soma_covered": {
            w: int(df.loc[df["window"] == w, "soma_found"].sum()) for w in SQZ_WINDOWS
        },
        "fee_covered": {
            w: int(df.loc[df["window"] == w, "fee"].notna().sum()) for w in SQZ_WINDOWS
        },
        "fomc_in_hold_rolls": int(traded["fomc_in_hold"].sum()),
        "mark_levels": {
            f"{w}_{k}": traded.loc[traded["window"] == w, f"{k}_level"].value_counts().to_dict()
            for w in SQZ_WINDOWS
            for k in ("entry", "exit")
        },
        "z_by_root_dev_share_long": {
            root: r4(
                (
                    df.loc[(df["root"] == root) & (df["window"] == "development"), "z"] >= Z_CUT
                ).mean()
            )
            for root in SQZ_ROOTS
        },
    }
    return arms, info


def sqz_extra(arm: Arm) -> Row:
    """Roll-date series, by root, and the level-exposure beta (rulings 3 and 18)."""
    out: Row = {}
    for w in SQZ_WINDOWS:
        ev = arm.events.loc[arm.events["window"] == w]
        if ev.empty:
            continue
        net = ev["gross"] - ev["cost"]
        rd = net.groupby(ev["fnd"].to_numpy()).mean()
        x = ev["front_dy_bp"].to_numpy(dtype=float)
        y = ev["long_bp"].to_numpy(dtype=float)
        beta = float(np.polyfit(x, y, 1)[0]) if len(ev) > 2 and np.std(x) > 0 else math.nan
        out[w] = {
            "roll_dates": len(rd),
            "roll_date_mean_net": r4(rd.mean()),
            "roll_date_nw_t": r4(event_nw_t(rd.to_numpy(dtype=float))),
            "by_root": {
                str(k): {"n": len(g), "net": r4((g["gross"] - g["cost"]).mean())}
                for k, g in ev.groupby("root")
            },
            "beta_long_spread_on_front_dy": r4(beta),
        }
    return out


# ---------------------------------------------------------------------------------------------
# FOMCSTIR-1
# ---------------------------------------------------------------------------------------------


def stir_strip(root: str, y0: int, y1: int) -> pd.DataFrame:
    """STIR strip rows of ``root`` for years y0..y1 dated before 2025 (filtered before loading)."""
    path = DATA_DIR / "features" / "v1" / "stir_strip" / f"root={root}"
    flt = (
        (ds.field("year") >= y0)
        & (ds.field("year") <= min(y1, SEAL.year - 1))
        & (ds.field("trade_date") < SEAL)
    )
    cols = [
        "trade_date", "contract_key", "instrument_id", "symbol", "family", "forward_position",
        "tick_px", "settle_px", "last_trade_date",
    ]  # fmt: skip
    s = read_dataset(path, cols, flt)
    note_loaded("FOMCSTIR-1", s["trade_date"])
    return s


def stir_c1(root: str, ids: set[int], days: set[date]) -> pd.DataFrame:
    """C1 marks (close of the last bar starting 14:00-14:59 New York) per instrument and session."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    years = sorted({d.year for d in days})
    flt = (
        ds.field("year").isin(years)
        & (ds.field("year") <= SEAL.year - 1)
        & ds.field("session_date").isin(sorted(days))
        & ds.field("instrument_id").isin(sorted(ids))
    )
    b = read_dataset(path, ["ts_event", "instrument_id", "close", "session_date"], flt)
    note_loaded("FOMCSTIR-1", b["session_date"])
    if b.empty:
        return pd.DataFrame(columns=["instrument_id", "session_date", "c1"])
    local = b["ts_event"].dt.tz_convert(NY)
    b = b.loc[(local.dt.hour == 14) & (local.dt.date == b["session_date"])]
    last = (
        b.sort_values("ts_event").groupby(["instrument_id", "session_date"], as_index=False).tail(1)
    )
    return last.rename(columns={"close": "c1"})[["instrument_id", "session_date", "c1"]]


@dataclass(frozen=True, slots=True, kw_only=True)
class StirMarks:
    """Marks (C1 else settlement) of STIR instruments by (instrument id, session)."""

    c1: dict[tuple[int, date], float]
    settle: dict[tuple[int, date], float]

    def mark(self, iid: int, day: date) -> tuple[float, str]:
        """Mark and its level (``a`` C1, ``b`` settlement, ``""`` none) (ruling 21)."""
        v = self.c1.get((iid, day))
        if v is not None and math.isfinite(v):
            return v, "a"
        s = self.settle.get((iid, day))
        if s is not None and math.isfinite(s):
            return s, "b"
        return math.nan, ""


def stir_marks(root: str, strip: pd.DataFrame, ids: set[int], days: set[date]) -> StirMarks:
    """C1 and settlement marks of the given instruments on the given sessions."""
    c1 = stir_c1(root, ids, days)
    st = strip.loc[strip["instrument_id"].isin(ids) & strip["trade_date"].isin(days)]
    return StirMarks(
        c1={
            (int(i), d): float(v)
            for i, d, v in zip(c1["instrument_id"], c1["session_date"], c1["c1"], strict=True)
        },
        settle={
            (int(i), d): float(v)
            for i, d, v in zip(st["instrument_id"], st["trade_date"], st["settle_px"], strict=True)
            if pd.notna(v)
        },
    )


def pack_at(strip: pd.DataFrame, day: date) -> pd.DataFrame:
    """Quarterly legs with forward_position 5-8 on ``day`` or the latest earlier strip date."""
    q = strip.loc[(strip["family"] == "quarterly") & (strip["trade_date"] <= day)]
    if q.empty:
        return q
    q = q.loc[q["trade_date"] == q["trade_date"].max()]
    q = q.loc[q["forward_position"].between(*PACK)].sort_values("forward_position")
    return q if len(q) == PACK[1] - PACK[0] + 1 else q.iloc[0:0]


def fomc_root(t: date) -> str:
    """GE in development, SR3 afterwards (ruling 20)."""
    return "GE" if window_of(t) == "development" else "SR3"


def leg_path(mk: StirMarks, iid: int, days: Sequence[date]) -> tuple[list[float], list[str]] | None:
    """Rate-bp long P&L path of one leg over ``days`` (entry first); None without entry or exit."""
    vals = [mk.mark(iid, d) for d in days]
    if not math.isfinite(vals[0][0]) or not math.isfinite(vals[-1][0]):
        return None
    out: list[float] = []
    last = vals[0][0]
    for v, _ in vals[1:]:
        if math.isfinite(v):
            out.append(100.0 * (v - last))
            last = v
        else:
            out.append(0.0)
    return out, [lv for _, lv in vals]


def run_fomc(events: Sequence[date]) -> tuple[dict[str, Arm], Row, pd.DataFrame]:
    """FOMCSTIR-1 H1, S1 (ZQ) and S2 (ZT trend filter), with the proxy streams (rulings 19-27)."""
    evs = [t for t in events if window_of(t) is not None]
    strips = {
        "GE": stir_strip("GE", 2010, 2019),
        "SR3": stir_strip("SR3", 2018, 2024),
        "ZQ": stir_strip("ZQ", 2010, 2024),
    }
    plan: list[Row] = []
    need: dict[str, tuple[set[int], set[date]]] = {k: (set(), set()) for k in strips}
    for t in evs:
        days = [r2.add_business_days(t, k) for k in (-2, -1, 0, 1)]
        root = fomc_root(t)
        legs = pack_at(strips[root], days[0])
        y, m0 = divmod(t.year * 12 + t.month, 12)
        zq_key = f"ZQ|{y}-{m0 + 1:02d}"
        zq = (
            strips["ZQ"]
            .loc[(strips["ZQ"]["contract_key"] == zq_key) & (strips["ZQ"]["trade_date"] <= days[0])]
            .sort_values("trade_date")
        )
        plan.append({"t": t, "days": days, "root": root, "legs": legs, "zq": zq.tail(1)})
        need[root][0].update(int(i) for i in legs["instrument_id"])
        need[root][1].update(days)
        if len(zq):
            need["ZQ"][0].add(int(zq["instrument_id"].iloc[-1]))
            need["ZQ"][1].update(days)
    mks = {k: stir_marks(k, strips[k], *need[k]) for k in strips if need[k][0]}
    # Treasury proxies (ZT decides the family correlation; ZN information)
    tm = treasury_marks(["ZT", "ZN"], sample="recent")
    note_loaded("FOMCSTIR-1", tm["session_date"])
    ret = {
        root: tm.loc[tm["root"] == root]
        .set_index("session_date")["long_ret_bp_fixed"]
        .astype(float)
        for root in ("ZT", "ZN")
    }
    eom_days = month_end_days([d for p in plan for d in p["days"]])
    rows: list[Row] = []
    for p in plan:
        t, days = p["t"], p["days"]
        row: Row = {"t": t, "window": window_of(t), "root": p["root"], "exit": days[-1]}
        row["month_end"] = any(d in eom_days for d in days[1:])
        for root in ("ZT", "ZN"):
            seg = ret[root].reindex(days[1:])
            row[f"{root.lower()}_proxy"] = float(seg.fillna(0.0).sum())
            row[f"{root.lower()}_moves"] = dict(
                zip(days[1:], seg.fillna(0.0).tolist(), strict=True)
            )
        hist = ret["ZT"].loc[[d <= days[0] for d in ret["ZT"].index]].tail(ZT_TREND_N)
        row["zt_trend"] = float(hist.dropna().sum())
        legs = p["legs"]
        paths = []
        levels: list[str] = []
        ticks = []
        if len(legs) and p["root"] in mks:
            for iid, tick in zip(legs["instrument_id"], legs["tick_px"], strict=True):
                lp = leg_path(mks[p["root"]], int(iid), days)
                if lp is None:
                    paths = []
                    break
                paths.append(lp[0])
                levels.extend([lp[1][0], lp[1][-1]])
                ticks.append(100.0 * float(tick))
        if paths:
            mv = np.mean(np.asarray(paths, dtype=float), axis=0)
            tick_bp = float(np.mean(ticks))
            fee = STIR_FEE_BP[p["root"]]
            row |= {
                "h1_ok": True,
                "gross": float(mv.sum()),
                "cost": tick_bp + fee,
                "stress": 1.5 * tick_bp + fee,
                "stress2": 2.0 * tick_bp + fee,
                "moves": dict(zip(days[1:], mv.tolist(), strict=True)),
                "step": mv.tolist(),
                "levels": levels,
            }
        else:
            row["h1_ok"] = False
        zq = p["zq"]
        if len(zq) and "ZQ" in mks:
            lp = leg_path(mks["ZQ"], int(zq["instrument_id"].iloc[0]), days)
            if lp is not None:
                tick_bp = 100.0 * float(zq["tick_px"].iloc[0])
                fee = STIR_FEE_BP["ZQ"]
                row |= {
                    "s1_ok": True,
                    "s1_gross": float(np.sum(lp[0])),
                    "s1_cost": tick_bp + fee,
                    "s1_stress": 1.5 * tick_bp + fee,
                    "s1_stress2": 2.0 * tick_bp + fee,
                    "s1_moves": dict(zip(days[1:], lp[0], strict=True)),
                }
        rows.append(row)
    df = pd.DataFrame(rows)
    cal = {w: business_days(*WINDOWS[w]) for w in WINDOWS}

    def arm(name: str, sel: pd.DataFrame, pre: str, cost_id: str, stress_id: str) -> Arm:
        ev = pd.DataFrame(
            {
                "window": sel["window"],
                "day": sel["t"],
                "exit": sel["exit"],
                "year": [d.year for d in sel["t"]],
                "side": 1.0,
                "gross": sel[f"{pre}gross"].astype(float),
                "cost": sel[f"{pre}cost"].astype(float),
                "stress": sel[f"{pre}stress"].astype(float),
                "stress2": sel[f"{pre}stress2"].astype(float),
                "month_end": sel["month_end"].astype(bool),
                "zt_proxy": sel["zt_proxy"].astype(float),
            }
        )
        moves = {int(i): sel.loc[i, f"{pre}moves"] for i in sel.index}
        daily: dict[str, pd.Series] = {}
        daily_g: dict[str, pd.Series] = {}
        for w in WINDOWS:
            daily[w], daily_g[w] = daily_series(ev.loc[ev["window"] == w], moves, cal[w])
        return Arm(
            name=name, cost_id=cost_id, stress_id=stress_id, events=ev, daily=daily,
            daily_gross=daily_g,
        )  # fmt: skip

    h1 = df.loc[df["h1_ok"]]
    s1 = df.loc[df.get("s1_ok", pd.Series(False, index=df.index)).fillna(False).astype(bool)]
    arms = {
        "FOMCSTIR-1/H1/b33": arm("FOMCSTIR-1/H1/b33", h1, "", "tick-v1", "tick-1.5"),
        "FOMCSTIR-1/S1/b33": arm("FOMCSTIR-1/S1/b33", s1, "s1_", "tick-v1", "tick-1.5"),
        "FOMCSTIR-1/S2/b33": arm(
            "FOMCSTIR-1/S2/b33", h1.loc[h1["zt_trend"] > 0], "", "tick-v1", "tick-1.5"
        ),
    }
    lv = pd.Series([x for ls in h1["levels"] for x in ls])
    info: Row = {
        "meetings": {w: int((df["window"] == w).sum()) for w in WINDOWS},
        "h1_events": {w: int((h1["window"] == w).sum()) for w in WINDOWS},
        "h1_dropped": [str(t) for t in df.loc[~df["h1_ok"], "t"]],
        "s1_events": {w: int((s1["window"] == w).sum()) for w in WINDOWS},
        "mark_levels_h1": lv.value_counts().to_dict(),
        "mark_levels_h1_by_window": {
            w: pd.Series([x for ls in h1.loc[h1["window"] == w, "levels"] for x in ls])
            .value_counts()
            .to_dict()
            for w in WINDOWS
        },
    }
    return arms, info, df


def fomc_family(df: pd.DataFrame, arm: Arm) -> Row:
    """Correlations of FOMCSTIR-1 H1 with the FOMC-1 H1 proxy, regression, month-end split."""
    out: Row = {}
    h1 = df.loc[df["h1_ok"]]
    cal_all = {w: business_days(*WINDOWS[w]) for w in WINDOWS}
    for root in ("zt", "zn"):
        for w in WINDOWS:
            sel = df.loc[df["window"] == w]
            px = pd.Series(0.0, index=pd.Index(cal_all[w], dtype=object))
            for mv in sel[f"{root}_moves"]:
                for d, v in mv.items():
                    if d in px.index:
                        px.loc[d] += v
            out[f"daily_corr_{root}_{w}"] = r4(corr(arm.daily_gross[w], px))
            out.setdefault(f"_px_{root}", {})[w] = px
    for root in ("zt", "zn"):
        pooled_px = pd.concat([out[f"_px_{root}"][w] for w in ("development", "validation")])
        pooled = pd.concat([arm.daily_gross[w] for w in ("development", "validation")])
        out[f"daily_corr_{root}_devval"] = r4(corr(pooled, pooled_px))
    for root in ("zt", "zn"):
        del out[f"_px_{root}"]
    for w in WINDOWS:
        e = h1.loc[h1["window"] == w]
        if len(e) < 5:
            continue
        y = (e["gross"] - e["cost"]).to_numpy(dtype=float)
        x = e["zt_proxy"].to_numpy(dtype=float)
        xm = np.column_stack([np.ones(len(x)), x])
        coef, *_ = np.linalg.lstsq(xm, y, rcond=None)
        res = y - xm @ coef
        s2 = float(res @ res) / (len(y) - 2)
        cov = s2 * np.linalg.inv(xm.T @ xm)
        out[f"per_meeting_{w}"] = {
            "corr_with_zt_proxy": r4(np.corrcoef(x, y)[0, 1]),
            "corr_with_zn_proxy": r4(np.corrcoef(e["zn_proxy"].to_numpy(dtype=float), y)[0, 1]),
            "slope_on_zt_proxy": r4(coef[1]),
            "slope_t": r4(coef[1] / math.sqrt(cov[1, 1])),
            "intercept": r4(coef[0]),
            "intercept_t": r4(coef[0] / math.sqrt(cov[0, 0])),
            "zt_proxy_gross_mean": r4(x.mean()),
            "zt_proxy_gross_t": r4(iid_t(x)),
            "month_end_n": int(e["month_end"].sum()),
            "month_end_net": r4(
                (e.loc[e["month_end"], "gross"] - e.loc[e["month_end"], "cost"]).mean()
            )
            if e["month_end"].any()
            else math.nan,
            "other_n": int((~e["month_end"]).sum()),
            "other_net": r4(
                (e.loc[~e["month_end"], "gross"] - e.loc[~e["month_end"], "cost"]).mean()
            ),
            "step_gross_t_minus_1_t_t_plus_1": [
                r4(v) for v in np.mean(np.asarray(e["step"].tolist(), dtype=float), axis=0)
            ],
        }
    return out


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def evaluate(arm: Arm, windows: Sequence[str]) -> dict[str, Row]:
    """Per-window statistics of one arm."""
    return {
        w: window_stats(arm.events.loc[arm.events["window"] == w], arm.daily[w], arm.daily_gross[w])
        for w in windows
    }


def main() -> None:
    """Run both cards and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    fomc = fomc_scheduled()
    fomc_set = set(fomc)
    stats: dict[str, dict[str, Row]] = {}
    gates: dict[str, Row] = {}
    book: dict[str, Row] = {}
    cost_ids: dict[str, tuple[str, str]] = {}
    # SQZ-1 (development and validation only)
    sqz_arms, sqz_info = run_sqz(fomc_set)
    eom_sqz = eom_proxy(SQZ_WINDOWS)
    sqz_more: Row = {}
    for name, a in sqz_arms.items():
        st = evaluate(a, SQZ_WINDOWS)
        st["recent"] = {"events": 0, "note": "not read: ROLL-2 holdout footprint (batch 33)"}
        stats[name] = st
        gates[name] = l0_gates(st["development"], a.events.loc[a.events["window"] == "development"])
        pooled = pd.concat([a.daily[w] for w in SQZ_WINDOWS])
        book[name] = book_checks(st, corr(pooled, eom_sqz), recent=False)
        cost_ids[name] = (a.cost_id, a.stress_id)
        sqz_more[name] = sqz_extra(a)
    # FOMCSTIR-1 (development, validation, recent)
    f_arms, f_info, f_df = run_fomc(fomc)
    eom_f = eom_proxy(("development", "validation"))
    for name, a in f_arms.items():
        st = evaluate(a, tuple(WINDOWS))
        stats[name] = st
        gates[name] = l0_gates(st["development"], a.events.loc[a.events["window"] == "development"])
        pooled = pd.concat([a.daily[w] for w in ("development", "validation")])
        book[name] = book_checks(st, corr(pooled, eom_f), recent=True)
        cost_ids[name] = (a.cost_id, a.stress_id)
    family = fomc_family(f_df, f_arms["FOMCSTIR-1/H1/b33"])
    holm_p = {
        "SQZ-1": holm(
            {
                k: p_two(stats[k]["development"]["t_floored"])
                for k in ("SQZ-1/H1/b33", "SQZ-1/S1/b33", "SQZ-1/S2/b33")
            }
        ),
        "FOMCSTIR-1": holm(
            {
                k: p_two(stats[k]["development"]["t_floored"])
                for k in ("FOMCSTIR-1/H1/b33", "FOMCSTIR-1/S1/b33", "FOMCSTIR-1/S2/b33")
            }
        ),
    }
    results = {
        "run_id": RUN_ID,
        "code_sha256": code,
        "max_date_loaded": {k: max(v).isoformat() for k, v in LOADED.items() if v},
        "seal": {"SQZ-1": SQZ_SEAL.isoformat(), "FOMCSTIR-1": SEAL.isoformat()},
        "cost_ids": {k: {"decision": v[0], "stress": v[1]} for k, v in cost_ids.items()},
        "sqz_info": sqz_info,
        "sqz_extra": sqz_more,
        "fomc_info": f_info,
        "fomc_family": family,
        "stats": stats,
        "l0": gates,
        "book": book,
        "holm_dev_floored_two_sided": holm_p,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1, default=str) + "\n")
    write_trials(stats, gates, book, cost_ids, code)


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python, dates to text."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, date):
        return x.isoformat()
    return x


def write_trials(
    stats: Mapping[str, Mapping[str, Mapping[str, Any]]],
    gates: Mapping[str, Mapping[str, Any]],
    book: Mapping[str, Mapping[str, Any]],
    cost_ids: Mapping[str, tuple[str, str]],
    code: str,
) -> None:
    """One row per evaluated variant x sample x metric (no nulls)."""
    rows: list[Row] = []
    metrics: Sequence[tuple[str, str, str, bool]] = (
        ("events", "count", "events traded", False),
        ("gross", "bp", "mean gross bp/event", False),
        ("net", "bp", "mean net bp/event", False),
        ("t_event_iid", "t", "event-level iid t of net", False),
        ("t_floored", "t", "daily net t, SE max(iid, NW10, NW21)", False),
        ("net_stress", "bp", "mean net bp/event under the stress cost", True),
    )

    def add(
        name: str, w: str, metric: str, value: float, unit: str, *, n: int, cid: str, note: str
    ) -> None:
        rows.append(
            {
                "candidate_id": name, "run_id": RUN_ID, "sample": w, "metric": metric,
                "value": round(float(value), 6), "unit": unit, "n_obs": n, "cost_id": cid,
                "code": code, "status": "ok", "note": f"L0 batch 33 screen A (Claude): {note}",
            }
        )  # fmt: skip

    for name, by_w in stats.items():
        dec, stress = cost_ids[name]
        for w, st in by_w.items():
            n = int(st.get("events", 0))
            if n == 0:
                continue
            for key, unit, note, is_stress in metrics:
                v = st.get(key, math.nan)
                if v is None or not math.isfinite(float(v)):
                    continue
                add(name, w, key, float(v), unit, n=n, cid=stress if is_stress else dec, note=note)
        dev_n = int(by_w["development"].get("events", 0))
        add(
            name, "development", "l0_pass", float(gates[name]["pass"]), "pass", n=dev_n, cid=dec,
            note=f"L0 verdict {gates[name]['verdict']}; rulings in L0/claude/b33a/REPORT.md",
        )  # fmt: skip
        add(
            name, "validation", "book_candidate", float(book[name]["candidate"]), "pass",
            n=int(by_w["validation"].get("events", 0)), cid=dec,
            note="book admission incl. recent net > 0 (SQZ-1: recent not read, cannot pass)",
        )  # fmt: skip
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
