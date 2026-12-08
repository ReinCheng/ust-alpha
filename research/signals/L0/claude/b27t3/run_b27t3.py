"""L0 batch 27, card T3 FRNDM-1: Treasury FRN discount margins revert (Claude agent, b27t3).

Card: ``research/signals/L0/batch_2026-12-08_b27_turns.md`` section T3 (binding). Cash-lane
conventions of batch 20 (``batch_2026-12-08_b20_flows.md``), short financing of batch 18c.
Development 2018-01-02..2020-12-31 only; validation and recent are not read here.

Rulings (fixed before any return was computed; numbered, conservative):

- R1 Reads. FedInvest prices through ``cashrv.windows.read_cash_prices(sample="development")``
  (it refuses later dates). Auction dates and result times through ``cash.auctions()`` filtered
  to auction dates <= 2020-12-31. The reader carries no bill high rate and no FRN spread, so
  the 13-week high price / high discount rate and each FRN's spread and auction discount margin
  are read from the same Fiscal Data snapshot the reader was built from
  (``raw/fedinvest/securities/<snapshot>/fiscaldata_auctions_*.json.gz``), read-only and filtered
  to auction dates <= 2020-12-31 (asserted). SOFR/EFFR via ``cashrv.financing.read_rates``; SOMA
  lending via ``cashrv.financing.read_seclending``; MSPD bills from ``supply/mspd_market.csv``
  (record dates <= 2020-12-31). EOM-1 via ``ustalpha.screen.reference.eom1_mtm``.
- R2 FRN rules (TreasuryDirect FRN page; 31 CFR 356 App. B, verified against the records in
  ``verify_rules``). Index = high discount rate of the most recent 13-week bill auction,
  converted to a simple-interest money-market yield on actual/360: i = (100 - P_high) / P_high
  * 360 / days. A new index applies from the calendar day after the auction. Interest accrues
  daily at max(i + spread, 0) / 360 on par and is paid quarterly on the last day of the month
  every three months back from maturity (nominal dates for accrual). Lockout: for accrual days
  on or after the second business day before the (business-day adjusted) payment date, the
  index in effect on the calendar day before that lockout day applies. The alternative reading
  (index in effect on the lockout day itself) and no lockout are reported as DM sensitivities.
- R3 Price and DM. Treasury's FRN price for a constant index i and margin m: the current
  period's cash flow is accrued interest (actual daily rates) plus 100 * max(i+s,0) * r1 / 360,
  discounted by 1 + (i+m) r1/360 (r1 = days from settlement to the next payment date); each
  later period k by a further 1 + (i+m) d_k / 360; par at maturity. Clean = dirty - accrued.
  This reproduces every 2014-2020 reopening auction's high price from its index determination
  rate and high discount margin (known-answer test, asserted to 1e-5 per 100). DM is solved
  (Newton, bisection fallback) from the 11:30 survey ``buy_px`` (signal) and the 15:30
  ``eod_px`` (marks), settlement T+1 on the bond calendar (FedInvest coupon-security
  convention), with i = the latest 13-week auction whose results were public by 13:00 New York
  on the trade date (the card's rule; on Monday auction days the 11:30 survey precedes the
  11:32 result by minutes). Spread DV01 per 100 = P(m - 0.5 bp) - P(m + 0.5 bp).
- R4 Universe and signal. FRNs with a finite ``buy_px`` and at least three calendar months to
  maturity (maturity >= trade date + 3 months). ``dm_mean`` = their equal-weighted mean DM.
  ``dm_z`` = (dm_mean - mean of the previous 60 sessions) / sd (ddof 1) of the previous 60
  sessions; undefined until 60 prior values exist. ``res`` = each FRN's residual from that
  day's OLS of DM on remaining years (at least three FRNs); ``res_z`` = 60-session z of each
  FRN's own previous 60 residuals.
- R5 Spike rule (batch 20 R4 adapted to DM). A mark is usable if |DM(eod) - DM(buy)| <= 10 bp
  on that day. An entry needs a usable mark (a failed slot is not refilled). An exit moves to
  the first usable of the next three sessions, else the third (forced). No entries on early
  close days; an exit due on one moves to the next session. Between entry and exit the last
  usable clean price is carried forward (accrual still accrues).
- R6 H1. At most one open trade. On a session with dm_z >= 2 while flat (and not the session
  of a previous exit), buy at that day's 15:30 eod the FRN with the most remaining maturity
  among universe FRNs with at least one year left; exit at 15:30 on the first later session
  with dm_z <= 0.5 (13:00 decision) or after 10 sessions, whichever is first. No entry whose
  10-session exit would fall after 2020-12-31.
- R7 S1. Each session, the universe FRN with the largest res_z >= 2 not already held long
  (one new trade a day, one open trade per long CUSIP) is bought and the other universe FRN
  nearest in remaining maturity (usable that day) is sold at equal spread DV01, both at 15:30,
  held 10 sessions.
- R8 Units and P&L. Size USD 3k of spread DV01 at entry; bp = USD / 3,000. Long P&L per day
  per 100 = change in clean price + interest accrued between settlement dates (coupon cash
  included) - entry dirty * SOFR (EFFR before 2018-04-02) ACT/360 over the financed nights.
  The short earns GC minus the SOMA lending fee above 5 bp on nights the CUSIP was lent
  (18c). Daily and trade P&L conserve to 1e-9 (asserted).
- R9 Costs. desk-v1, 2-year cash bucket (batch 20 ruling for coupons under 1.5 years), each
  order at its own spread-DV01 size (entry 3k; exit at the exit spread DV01), sizes clamped
  into the fitted range (never extrapolated; count reported). Parameters never printed.
- R10 Gates (development, H1 decides): batch 18b items 1, 3, 4, 5 with batch 20's regime item;
  under 100 trades marks the card underpowered; book track as batch 20. Cost stress: desk-v1
  doubled and SOFR + 10 bp on long legs.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from runpy import run_path
from typing import Final

import numpy as np
import pandas as pd

from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.financing import (
    financing_fractions,
    read_rates,
    read_seclending,
    soma_charges,
)
from ustalpha.cashrv.windows import (
    EARLY_CLOSES,
    development_holidays,
    ny_clock,
    read_cash_prices,
    settle_days,
)
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import cash
from ustalpha.eval import desk_cost
from ustalpha.screen.reference import eom1_mtm

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SAMPLE: Final = "development"
DEV_START: Final = date(2018, 1, 2)
DEV_END: Final = date(2020, 12, 31)
SPRING: Final = (date(2020, 3, 1), date(2020, 4, 30))
COST_ID: Final = "desk-v1"
COST_BUCKET: Final = "UST2YR"
DECISION_HOUR: Final = 13
Z_WIN: Final = 60
Z_ENTRY: Final = 2.0
Z_EXIT: Final = 0.5
HOLD: Final = 10
SPIKE_BP: Final = 10.0
SPIKE_STEPS: Final = 3
STRESS_DESK: Final = 2.0
STRESS_FUND_BP: Final = 10.0
BP_NIGHT: Final = 1 / 3_600_000
H1: Final = "FRNDM-1/H1/level"
S1: Final = "FRNDM-1/S1/rv"
SNAPSHOT: Final = DATA_DIR / "raw" / "fedinvest" / "securities" / "20261207T020146Z"
MSPD: Final = DATA_DIR / "supply" / "mspd_market.csv"
ACCRUAL_START: Final = pd.Timestamp("2013-10-01")


# ------------------------------------------------------------------ inputs


def read_raw_auctions() -> pd.DataFrame:
    """Fiscal Data auction records (read-only), auction dates <= DEV_END."""
    recs: list[dict[str, str]] = []
    for name in ("fiscaldata_auctions_001.json.gz", "fiscaldata_auctions_002.json.gz"):
        with gzip.open(SNAPSHOT / name, "rt") as fh:
            recs += json.load(fh)["data"]
    raw = pd.DataFrame(recs)
    raw = raw.loc[raw["auction_date"] <= DEV_END.isoformat()].copy()
    assert raw["auction_date"].max() <= DEV_END.isoformat()
    return raw


def bill13(raw: pd.DataFrame, reader: pd.DataFrame) -> pd.DataFrame:
    """13-week auctions: date, result time (reader), high price, discount rate, MMY index."""
    b = raw.loc[raw["security_type"].eq("Bill") & raw["security_term"].eq("13-Week")].copy()
    b["auction_date"] = pd.to_datetime(b["auction_date"])
    b["days"] = (pd.to_datetime(b["maturity_date"]) - pd.to_datetime(b["issue_date"])).dt.days
    b["high_px"] = b["high_price"].astype(float)
    b["high_rate"] = b["high_discnt_rate"].astype(float)
    b["mmy"] = (100 - b["high_px"]) / b["high_px"] * 360 / b["days"]
    r = reader.loc[reader["security_type"].eq("bill"), ["cusip", "auction_date", "results_at_utc"]]
    b = b.merge(r, on=["cusip", "auction_date"], how="left", validate="one_to_one")
    b = b.sort_values("auction_date").drop_duplicates("auction_date", keep="last")
    recent = b["auction_date"] >= pd.Timestamp("2017-01-01")
    assert b.loc[recent, "results_at_utc"].notna().all(), "13-week auction without a result time"
    # pre-2017 auctions only feed the accrual index (effective the next day), never a decision
    b["results_at_utc"] = b["results_at_utc"].fillna(
        pd.Series(ny_clock(b["auction_date"].dt.date, 13), index=b.index)
    )
    return b.reset_index(drop=True)[
        [
            "auction_date",
            "results_at_utc",
            "high_px",
            "high_rate",
            "days",
            "mmy",
            "high_investment_rate",
        ]
    ]


def frn_terms(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per FRN CUSIP: spread (decimal), maturity, dated date; all auctions kept."""
    f = raw.loc[raw["floating_rate"].eq("Yes")].copy()
    f["spread"] = f["spread"].astype(float) / 100
    return f


def bond_holidays() -> frozenset[date]:
    """Bond-market closures 2014-2021: the audit calendar plus the skill script before 2018."""
    script = REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py"
    fn = run_path(str(script))["bond_holidays"]
    early = {d for y in range(2014, 2018) for d in fn(y)}
    return frozenset(early | set(development_holidays()))


# ------------------------------------------------------------------ FRN arithmetic


@dataclass(slots=True)
class FRN:
    """Accrual state of one FRN on a calendar-day grid."""

    cusip: str
    spread: float
    maturity: pd.Timestamp
    pays: list[pd.Timestamp]  # nominal payment dates, ascending, last = maturity
    cum: pd.Series = field(default_factory=pd.Series)  # 100/360 * sum of daily rates before day


def nominal_pays(maturity: pd.Timestamp, start: pd.Timestamp) -> list[pd.Timestamp]:
    """Quarterly month-end payment dates back from maturity to before ``start``."""
    out = [maturity]
    while out[-1] > start:
        out.append(out[-1] - pd.offsets.MonthEnd(3))
    return sorted(out)


def business_adjust(day: pd.Timestamp, hol: frozenset[date]) -> pd.Timestamp:
    """Next business day on or after ``day``."""
    while day.weekday() >= 5 or day.date() in hol:
        day += pd.Timedelta(days=1)
    return day


def back_bdays(day: pd.Timestamp, n: int, hol: frozenset[date]) -> pd.Timestamp:
    """The n-th business day before ``day``."""
    x = day
    while n > 0:
        x -= pd.Timedelta(days=1)
        if x.weekday() < 5 and x.date() not in hol:
            n -= 1
    return x


def index_in_effect(b13: pd.DataFrame, grid: pd.DatetimeIndex) -> pd.Series:
    """Index (MMY, decimal) in effect on each calendar day: latest auction strictly before it."""
    eff = pd.Series(b13["mmy"].to_numpy(), index=b13["auction_date"] + pd.Timedelta(days=1))
    return eff.reindex(grid, method="ffill")


def accrual_rates(frn: FRN, idx: pd.Series, hol: frozenset[date], lockout: str) -> pd.Series:
    """Daily coupon rate (decimal) per calendar day under a lockout convention."""
    rate_idx = idx.copy()
    if lockout != "none":
        for p in frn.pays:
            lock = back_bdays(business_adjust(p, hol), 2, hol)
            ref = lock - pd.Timedelta(days=1) if lockout == "prior" else lock
            if ref not in idx.index:
                continue
            days = rate_idx.index[(rate_idx.index >= lock) & (rate_idx.index < p)]
            rate_idx.loc[days] = idx.loc[ref]
    return (rate_idx + frn.spread).clip(lower=0.0)


def cumulative(rates: pd.Series) -> pd.Series:
    """C(d) = 100/360 * sum of daily rates over calendar days strictly before d."""
    return 100 / 360 * rates.fillna(0.0).cumsum().shift(1, fill_value=0.0)


def accrued(frn: FRN, settle: pd.Timestamp) -> tuple[float, pd.Timestamp, pd.Timestamp]:
    """Accrued interest per 100 at ``settle`` and the current period bounds."""
    nxt = next(p for p in frn.pays if p > settle)
    prev = nxt - pd.offsets.MonthEnd(3)
    return float(frn.cum.loc[settle] - frn.cum.loc[prev]), prev, nxt


def clean_price(frn: FRN, settle: pd.Timestamp, ai: float, i: float, m: float) -> float:
    """Treasury FRN clean price per 100 for constant index i and discount margin m (decimals)."""
    rr = max(i + frn.spread, 0.0)
    disc, pv, last = 1.0, 0.0, settle
    future = [p for p in frn.pays if p > settle]
    for k, p in enumerate(future):
        d = (p - last).days
        disc *= 1 + (i + m) * d / 360
        pv += (100 * rr * d / 360 + (ai if k == 0 else 0.0)) / disc
        last = p
    return pv + 100 / disc - ai


def solve_dm(frn: FRN, settle: pd.Timestamp, ai: float, i: float, px: float) -> float:
    """Discount margin (decimal) that prices ``px``; NaN if not bracketed."""
    if not math.isfinite(px):
        return math.nan
    m = frn.spread
    for _ in range(30):
        f = clean_price(frn, settle, ai, i, m) - px
        h = 1e-6
        d = (clean_price(frn, settle, ai, i, m + h) - clean_price(frn, settle, ai, i, m - h)) / (
            2 * h
        )
        if d == 0:
            break
        step = f / d
        m -= step
        if abs(step) < 1e-11:
            return m
    return math.nan


def spread_dv01(frn: FRN, settle: pd.Timestamp, ai: float, i: float, m: float) -> float:
    """Price change per 100 for one bp of discount margin (positive)."""
    return clean_price(frn, settle, ai, i, m - 0.5e-4) - clean_price(frn, settle, ai, i, m + 0.5e-4)


# ------------------------------------------------------------------ rule verification


def verify_rules(
    raw: pd.DataFrame, b13: pd.DataFrame, frns: dict[str, FRN], prices: pd.DataFrame
) -> dict[str, float]:
    """Checks of R2/R3 against the auction records and FedInvest's printed FRN rates."""
    f = frn_terms(raw)
    f = f.loc[f["auction_date"] >= "2014-01-01"]
    out: dict[str, float] = {}
    out["frn_auctions_2014_2020"] = float(len(f))
    out["frn_cusips_2014_2020"] = float(f["cusip"].nunique())
    out["frn_cusips_with_one_spread"] = float(
        f.groupby("cusip")["spread"].agg(lambda v: v.eq(v.iloc[0]).all()).sum()
    )
    out["frn_auctions_quarterly"] = float(f["int_payment_frequency"].eq("Quarterly").sum())
    bb = b13.set_index("auction_date")
    det = pd.to_datetime(f["frn_index_determination_date"])
    match = [
        d in bb.index and abs(bb.loc[d, "high_rate"] - float(r)) < 1e-9
        for d, r in zip(det, f["frn_index_determination_rate"], strict=True)
    ]
    out["index_rate_equals_13w_high_rate"] = float(sum(match))
    # known-answer: reopening high price from determination index and high discount margin
    diffs = []
    reo = f.loc[f["reopening"].eq("Yes")]
    for _, x in reo.iterrows():
        d = pd.Timestamp(x["frn_index_determination_date"])
        frn = frns.get(x["cusip"])
        if frn is None or d not in bb.index:
            continue
        settle = pd.Timestamp(x["issue_date"])
        ai, _, _ = accrued(frn, settle)
        p = clean_price(
            frn, settle, ai, float(bb.loc[d, "mmy"]), float(x["high_discnt_margin"]) / 100
        )
        diffs.append(p - float(x["high_price"]))
    out["kat_reopenings"] = float(len(diffs))
    out["kat_max_abs_price_diff_per100"] = float(np.max(np.abs(diffs)))
    assert out["kat_max_abs_price_diff_per100"] < 1e-5, "FRN price formula fails the auctions"
    # FedInvest printed rate: when does it change, and which rate does it carry?
    p = prices.loc[prices["security_type"].eq("frn"), ["date", "cusip", "coupon_pct"]]
    p = p.sort_values(["cusip", "date"])
    p["chg"] = p.groupby("cusip")["coupon_pct"].diff().abs() > 1e-9
    sessions = pd.DatetimeIndex(sorted(prices["date"].unique()))
    auct = b13.loc[
        b13["auction_date"].between(pd.Timestamp(DEV_START), pd.Timestamp(DEV_END)), "auction_date"
    ]
    first_after = {sessions[sessions > a][0] for a in auct if (sessions > a).any()}
    chg_days = pd.DatetimeIndex(p.loc[p["chg"], "date"].unique())
    out["printed_rate_change_days"] = float(len(chg_days))
    out["printed_change_on_first_session_after_13w_auction_share"] = float(
        np.mean([d in first_after for d in chg_days])
    )
    eff = pd.Series(
        b13["high_investment_rate"].astype(float).to_numpy(),
        index=b13["auction_date"] + pd.Timedelta(days=1),
    ).sort_index()
    mmy = pd.Series(100 * b13["mmy"].to_numpy(), index=eff.index)
    spreads = {c: 100 * v.spread for c, v in frns.items()}
    q = p.assign(spread=p["cusip"].map(spreads)).dropna(subset=["spread", "coupon_pct"])
    inv = eff.reindex(pd.DatetimeIndex(q["date"]), method="ffill").to_numpy()
    mm = mmy.reindex(pd.DatetimeIndex(q["date"]), method="ffill").to_numpy()
    base = q["coupon_pct"].to_numpy() - q["spread"].to_numpy()
    out["printed_minus_spread_vs_investment_rate_median_abs_bp"] = float(
        np.median(np.abs(base - inv)) * 100
    )
    out["printed_minus_spread_vs_mmy_median_abs_bp"] = float(np.median(np.abs(base - mm)) * 100)
    return out


# ------------------------------------------------------------------ panel


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """FRN marks on the FedInvest calendar."""

    sessions: tuple[date, ...]
    settles: pd.DatetimeIndex
    cusips: tuple[str, ...]
    buy: pd.DataFrame
    eod: pd.DataFrame
    dm_buy: pd.DataFrame  # bp
    dm_eod: pd.DataFrame  # bp
    sdv01: pd.DataFrame  # per 100, at eod
    ai_eod: pd.DataFrame
    cum: pd.DataFrame  # cumulative accrual at each settlement date
    years_left: pd.DataFrame
    universe: pd.DataFrame
    usable: pd.DataFrame
    gc: np.ndarray
    sofr_nights: np.ndarray
    fee5: pd.DataFrame  # SOMA fee fraction above 5 bp per session x cusip
    early: np.ndarray
    index_used: pd.Series
    lockout_dm_diff_bp: dict[str, float]


def build_panel(
    prices: pd.DataFrame,
    b13: pd.DataFrame,
    frns: dict[str, FRN],
    hol: frozenset[date],
    scratch: Path,
) -> Panel:
    """Solve DM per FRN-day (buy and eod) and assemble marks, accrual and financing."""
    sessions = tuple(sorted(pd.DatetimeIndex(prices["date"].unique()).date))
    idx = pd.Index(sessions)
    fr = prices.loc[prices["security_type"].eq("frn")].assign(
        date=lambda x: pd.DatetimeIndex(x["date"]).date
    )
    decision = ny_clock(fr["date"], DECISION_HOUR)
    assert (pd.DatetimeIndex(fr["buy_sell_available_at"]) <= decision).all()
    buy = fr.pivot_table(index="date", columns="cusip", values="buy_px").reindex(idx)
    eod = fr.pivot_table(index="date", columns="cusip", values="eod_px").reindex(idx)
    eod = eod.reindex(columns=buy.columns)
    cusips = tuple(buy.columns)
    settles = settle_days(sessions, development_holidays())
    # index known at 13:00 on each trade date
    cut = ny_clock(sessions, DECISION_HOUR)
    res = pd.DatetimeIndex(b13["results_at_utc"])
    pos = np.searchsorted(res.asi8, cut.asi8, side="right") - 1
    i_used = pd.Series(b13["mmy"].to_numpy()[pos], index=idx)
    shape = (len(sessions), len(cusips))
    arr = {k: np.full(shape, np.nan) for k in ("dmb", "dme", "sdv", "ai", "cum", "yl")}
    alt = {"same_day_lockout": [], "no_lockout": []}
    for j, c in enumerate(cusips):
        frn = frns[c]
        for t, (day, st) in enumerate(zip(sessions, settles, strict=True)):
            if st >= frn.maturity:
                continue
            ai, _, _ = accrued(frn, st)
            i = float(i_used.iloc[t])
            arr["ai"][t, j] = ai
            arr["cum"][t, j] = float(frn.cum.loc[st])
            arr["yl"][t, j] = (frn.maturity - pd.Timestamp(day)).days / 365.25
            mb = solve_dm(frn, st, ai, i, float(buy.iloc[t, j]))
            me = solve_dm(frn, st, ai, i, float(eod.iloc[t, j]))
            arr["dmb"][t, j], arr["dme"][t, j] = mb * 1e4, me * 1e4
            if math.isfinite(me):
                arr["sdv"][t, j] = spread_dv01(frn, st, ai, i, me)
            if math.isfinite(mb) and t % 5 == 0:
                for name, fr_alt in frn_alts(frn).items():
                    ai2 = float(fr_alt.cum.loc[st] - fr_alt.cum.loc[accrued(frn, st)[1]])
                    m2 = solve_dm(frn, st, ai2, i, float(buy.iloc[t, j]))
                    alt[name].append(abs(m2 - mb) * 1e4)
    frame = {k: pd.DataFrame(v, index=idx, columns=list(cusips)) for k, v in arr.items()}
    mat = pd.Series({c: frns[c].maturity for c in cusips})
    three_m = pd.DataFrame(
        {
            c: [mat[c] >= pd.Timestamp(d) + pd.DateOffset(months=3) for d in sessions]
            for c in cusips
        },
        index=idx,
    )
    universe = three_m & buy.notna() & frame["dmb"].notna()
    gap = (frame["dme"] - frame["dmb"]).abs()
    usable = (gap <= SPIKE_BP + 1e-9) & eod.notna() & frame["sdv"].gt(0)
    fin = financing_fractions(read_rates(sample=SAMPLE), list(sessions), list(settles.date))
    gc = fin.fractions["gc_fraction"].to_numpy(float).copy()
    nights = np.r_[1, np.diff(settles.to_numpy(dtype="datetime64[D]")).astype(int)]
    for t in np.flatnonzero(~np.isfinite(gc)):
        # R8a: nights past the last published rate in the window carry the previous night's rate
        gc[t] = gc[t - 1] / nights[t - 1] * nights[t]
    lending = read_seclending(sample=SAMPLE, scratch=scratch)
    fees = soma_charges(lending, fin.nights, cutoff_hour=DECISION_HOUR)[5]
    fee5 = fees.reindex(index=idx, columns=list(cusips)).fillna(0.0)
    return Panel(
        sessions=sessions,
        settles=settles,
        cusips=cusips,
        buy=buy,
        eod=eod,
        dm_buy=frame["dmb"],
        dm_eod=frame["dme"],
        sdv01=frame["sdv"],
        ai_eod=frame["ai"],
        cum=frame["cum"],
        years_left=frame["yl"],
        universe=universe,
        usable=usable,
        gc=gc,
        sofr_nights=fin.fractions["sofr_per_bp_fraction"].to_numpy(float) / BP_NIGHT,
        fee5=fee5,
        early=np.asarray([d in EARLY_CLOSES for d in sessions]),
        index_used=i_used,
        lockout_dm_diff_bp={k: float(np.max(v)) if v else math.nan for k, v in alt.items()},
    )


_ALT_CACHE: dict[str, dict[str, FRN]] = {}
_ALT_INPUTS: dict[str, object] = {}


def frn_alts(frn: FRN) -> dict[str, FRN]:
    """The same FRN accrued under the two other lockout readings (sensitivity only)."""
    if frn.cusip not in _ALT_CACHE:
        idx, hol = _ALT_INPUTS["idx"], _ALT_INPUTS["hol"]
        out = {}
        for name, mode in (("same_day_lockout", "same"), ("no_lockout", "none")):
            g = FRN(frn.cusip, frn.spread, frn.maturity, frn.pays)
            g.cum = cumulative(accrual_rates(g, idx, hol, mode))  # type: ignore[arg-type]
            out[name] = g
        _ALT_CACHE[frn.cusip] = out
    return _ALT_CACHE[frn.cusip]


# ------------------------------------------------------------------ signals


def rolling_prev_z(x: pd.Series, win: int = Z_WIN) -> pd.Series:
    """Z of x_t against the previous ``win`` observations (ddof 1), NaN until available."""
    prev = x.shift(1).rolling(win, min_periods=win)
    return (x - prev.mean()) / prev.std(ddof=1)


def signals(panel: Panel) -> dict[str, pd.DataFrame | pd.Series]:
    """dm_mean, dm_z, residuals and res_z (R4)."""
    dm = panel.dm_buy.where(panel.universe)
    dm_mean = dm.mean(axis=1)
    count = panel.universe.sum(axis=1)
    dm_mean = dm_mean.where(count > 0)
    dm_z = rolling_prev_z(dm_mean)
    resid = pd.DataFrame(np.nan, index=dm.index, columns=dm.columns)
    for t in range(len(dm)):
        row = dm.iloc[t]
        ok = row.notna()
        if ok.sum() < 3:
            continue
        y = row[ok].to_numpy()
        x = panel.years_left.iloc[t][ok].to_numpy()
        a = np.c_[np.ones_like(x), x]
        beta = np.linalg.lstsq(a, y, rcond=None)[0]
        resid.loc[dm.index[t], ok[ok].index] = y - a @ beta
    res_z = pd.DataFrame({c: _own_z(resid[c]) for c in resid.columns}, index=resid.index)
    return {"dm_mean": dm_mean, "dm_z": dm_z, "resid": resid, "res_z": res_z, "count": count}


def _own_z(s: pd.Series) -> pd.Series:
    """60-observation z of a CUSIP's own residual history (previous observations only)."""
    obs = s.dropna()
    z = rolling_prev_z(obs)
    return z.reindex(s.index)


# ------------------------------------------------------------------ trades


@dataclass(frozen=True, slots=True)
class Trade:
    """One trade: long CUSIP, optional short CUSIP, entry and exit session indices."""

    card: str
    long: str
    short: str | None
    entry: int
    exit: int
    reason: str


def resolve_exit(panel: Panel, cusips: Sequence[str], due: int) -> int:
    """R5: early closes move on, then the first usable of up to three sessions (else forced)."""
    last = len(panel.sessions) - 1
    i = min(due, last)
    while i < last and panel.early[i]:
        i += 1
    for k in range(i, min(i + SPIKE_STEPS, last) + 1):
        if all(bool(panel.usable[c].iloc[k]) for c in cusips):
            return k
    return min(i + SPIKE_STEPS, last)


def plan_h1(panel: Panel, sig: dict) -> list[Trade]:
    """R6."""
    z = sig["dm_z"].to_numpy(float)
    n = len(panel.sessions)
    trades: list[Trade] = []
    t = 0
    while t < n:
        if not (np.isfinite(z[t]) and z[t] >= Z_ENTRY) or panel.early[t] or t + HOLD > n - 1:
            t += 1
            continue
        u = panel.universe.iloc[t] & (panel.years_left.iloc[t] >= 1.0)
        if not u.any():
            t += 1
            continue
        c = panel.years_left.iloc[t][u].idxmax()
        if not bool(panel.usable[c].iloc[t]):
            t += 1
            continue
        due, reason = t + HOLD, "time"
        for k in range(t + 1, t + HOLD):
            if np.isfinite(z[k]) and z[k] <= Z_EXIT:
                due, reason = k, "z"
                break
        x = resolve_exit(panel, [c], due)
        trades.append(Trade(H1, c, None, t, x, reason))
        t = x + 1
    return trades


def plan_s1(panel: Panel, sig: dict) -> list[Trade]:
    """R7."""
    rz = sig["res_z"]
    n = len(panel.sessions)
    open_until: dict[str, int] = {}
    trades: list[Trade] = []
    for t in range(n):
        if panel.early[t] or t + HOLD > n - 1:
            continue
        row = rz.iloc[t].where(panel.universe.iloc[t])
        cands = row[row >= Z_ENTRY].sort_values(ascending=False)
        for c in cands.index:
            if open_until.get(c, -1) >= t:
                continue
            if not bool(panel.usable[c].iloc[t]):
                break  # the chosen bond fails the spike test: no trade, not refilled
            yl = panel.years_left.iloc[t]
            others = [
                o
                for o in panel.cusips
                if o != c and bool(panel.universe[o].iloc[t]) and bool(panel.usable[o].iloc[t])
            ]
            if not others:
                break
            h = min(others, key=lambda o: abs(yl[o] - yl[c]))
            x = resolve_exit(panel, [c, h], t + HOLD)
            trades.append(Trade(S1, c, h, t, x, "time"))
            open_until[c] = x
            break
    return trades


# ------------------------------------------------------------------ P&L


@dataclass(slots=True)
class Costs:
    """desk-v1 cash model (private parameters, never printed) and a count of clamped orders."""

    model: desk_cost.DeskCost
    clamped: int = 0

    def order_bp(self, size_k: float, mult: float = 1.0) -> float:
        """Cost of one order of ``size_k`` (USD k spread DV01) in bp of the 3k entry DV01."""
        lo, hi = self.model.dv01_min_k, self.model.dv01_max_k
        if not lo <= size_k <= hi:
            self.clamped += 1
        return (
            mult
            * self.model.order_cost_bp(min(max(size_k, lo), hi))
            * size_k
            / desk_cost.DECISION_K
        )


@dataclass(frozen=True, slots=True)
class Booked:
    """Daily arrays (bp of the 3k entry spread DV01) of one trade, entry to exit."""

    trade: Trade
    long_leg: np.ndarray
    short_leg: np.ndarray
    cost: np.ndarray
    stress_cost: np.ndarray
    stress_fund: np.ndarray

    @property
    def gross(self) -> np.ndarray:
        """Gross daily P&L."""
        return self.long_leg + self.short_leg

    @property
    def net(self) -> np.ndarray:
        """Net daily P&L."""
        return self.gross - self.cost


def leg(panel: Panel, c: str, a: int, b: int, side: int) -> tuple[np.ndarray, float, np.ndarray]:
    """Daily bp of one leg at 3k entry spread DV01; exit size (k); +10 bp funding drag (longs)."""
    eod = panel.eod[c].to_numpy(float)[a : b + 1]
    ok = panel.usable[c].to_numpy(bool)[a : b + 1].copy()
    ok[0] = ok[0] or np.isfinite(eod[0])  # entry fills at its eod (delayed list: no spike test)
    ok[-1] = ok[-1] or np.isfinite(eod[-1])
    px = pd.Series(np.where(ok, eod, np.nan)).ffill().to_numpy(float)
    cum = panel.cum[c].to_numpy(float)[a : b + 1]
    dv = float(panel.sdv01[c].iloc[a])
    dirty0 = px[0] + float(panel.ai_eod[c].iloc[a])
    gc = panel.gc[a : b + 1].copy()
    gc[0] = 0.0
    fee = panel.fee5[c].to_numpy(float)[a : b + 1].copy()
    fee[0] = 0.0
    nights = panel.sofr_nights[a : b + 1].copy()
    nights[0] = 0.0
    if not (np.isfinite(px).all() and np.isfinite(cum).all() and dv > 0):
        msg = f"unpriced leg {c} {panel.sessions[a]}..{panel.sessions[b]}"
        raise ValueError(msg)
    move = np.r_[0.0, np.diff(px)] + np.r_[0.0, np.diff(cum)]
    carry = dirty0 * (gc - (fee if side < 0 else 0.0))
    pnl = side * (move - carry) / dv
    exit_dv = float(panel.sdv01[c].iloc[b]) if np.isfinite(panel.sdv01[c].iloc[b]) else dv
    exit_k = exit_dv / dv * desk_cost.DECISION_K
    drag = dirty0 * nights * BP_NIGHT * STRESS_FUND_BP / dv if side > 0 else np.zeros_like(px)
    return pnl, exit_k, drag


def book(panel: Panel, costs: Costs, tr: Trade) -> Booked:
    """Cost every order, then the daily P&L of both legs (R8, R9)."""
    a, b = tr.entry, tr.exit
    n = b - a + 1
    cost, stress = np.zeros(n), np.zeros(n)
    lg, k_exit, drag = leg(panel, tr.long, a, b, +1)
    legs = [(k_exit,)]
    sh = np.zeros(n)
    if tr.short:
        sh, k2, _ = leg(panel, tr.short, a, b, -1)
        legs.append((k2,))
    for (kx,) in legs:
        cost[0] += costs.order_bp(desk_cost.DECISION_K)
        cost[-1] += costs.order_bp(kx)
        stress[0] += costs.order_bp(desk_cost.DECISION_K, STRESS_DESK)
        stress[-1] += costs.order_bp(kx, STRESS_DESK)
    return Booked(tr, lg, sh, cost, stress, drag)


def ledger(n: int, booked: Sequence[Booked], what: str) -> np.ndarray:
    """Daily sum over trades."""
    out = np.zeros(n)
    for x in booked:
        v = getattr(x, what)
        out[x.trade.entry : x.trade.exit + 1] += v
    return out


def delayed(panel: Panel, trades: Sequence[Trade]) -> list[Trade]:
    """The same list shifted one session later (gate 4)."""
    last = len(panel.sessions) - 1
    out = []
    for tr in trades:
        a, b = tr.entry + 1, min(tr.exit + 1, last)
        names = [tr.long] + ([tr.short] if tr.short else [])
        if a >= b or not all(
            np.isfinite(panel.eod[c].iloc[a]) and np.isfinite(panel.sdv01[c].iloc[a]) for c in names
        ):
            continue
        out.append(Trade(tr.card, tr.long, tr.short, a, b, "delayed"))
    return out


# ------------------------------------------------------------------ statistics


def eom_corr(sessions: Sequence[date], net: np.ndarray) -> dict[str, float]:
    """Correlation of daily net with the EOM-1 MTM proxy (ustalpha.screen.reference)."""
    eom = pd.concat([eom1_mtm("development"), eom1_mtm("validation")])
    eom = eom.loc[[DEV_START <= d <= DEV_END for d in eom.index]]
    mine = pd.Series(net, index=pd.Index(sessions))
    common = mine.index.intersection(eom.index)
    a, b = mine.reindex(common).to_numpy(float), eom.reindex(common).to_numpy(float)
    corr = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else math.nan
    both = (a != 0) & (b != 0)
    cj = float(np.corrcoef(a[both], b[both])[0, 1]) if both.sum() > 5 else math.nan
    return {
        "corr": corr,
        "corr_joint_days": cj,
        "common_sessions": float(len(common)),
        "joint_active_sessions": float(both.sum()),
    }


def two_year_yield_change(prices: pd.DataFrame, sessions: Sequence[date]) -> np.ndarray:
    """Daily eod yield change (bp) of the nominal note nearest 2 years left (same CUSIP)."""
    notes = prices.loc[prices["security_type"].eq("note") & prices["eod_px"].notna()].copy()
    notes = cash.add_yields(notes)
    notes["yl"] = (
        pd.to_datetime(notes["maturity"]) - pd.to_datetime(notes["date"])
    ).dt.days / 365.25
    y = notes.pivot_table(index="date", columns="cusip", values="eod_yield_pct")
    yl = notes.pivot_table(index="date", columns="cusip", values="yl")
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in sessions])
    y, yl = y.reindex(idx), yl.reindex(idx)
    out = np.zeros(len(idx))
    for t in range(1, len(idx)):
        row = (yl.iloc[t] - 2.0).abs().dropna()
        if row.empty:
            continue
        c = row.idxmin()
        out[t] = 100 * (y[c].iloc[t] - y[c].iloc[t - 1]) if np.isfinite(y[c].iloc[t - 1]) else 0.0
    return np.nan_to_num(out)


def evaluate(panel: Panel, costs: Costs, trades: list[Trade], dy2: np.ndarray) -> dict:
    """Gates and supporting numbers for one card (R10)."""
    n = len(panel.sessions)
    booked = [book(panel, costs, tr) for tr in trades]
    late = [book(panel, costs, tr) for tr in delayed(panel, trades)]
    net, gross = ledger(n, booked, "net"), ledger(n, booked, "gross")
    stress = gross - ledger(n, booked, "stress_cost") - ledger(n, booked, "stress_fund")
    for what, daily in (("net", net), ("gross", gross)):
        tot = math.fsum(float(getattr(x, what).sum()) for x in booked)
        if not math.isclose(math.fsum(daily), tot, rel_tol=0, abs_tol=1e-9):
            msg = f"{what} does not conserve: {math.fsum(daily)} vs {tot}"
            raise AssertionError(msg)
    inf = se_floor(net)
    years = np.asarray([d.year for d in panel.sessions])
    by_year = {int(y): float(net[years == y].sum()) for y in (2018, 2019, 2020)}
    day = np.asarray(panel.sessions, dtype="datetime64[D]")
    spring = (day >= np.datetime64(SPRING[0])) & (day <= np.datetime64(SPRING[1]))
    m = len(booked)
    g = np.asarray([x.gross.sum() for x in booked])
    c = np.asarray([x.cost.sum() for x in booked])
    s1 = np.asarray([x.gross[1] if len(x.gross) > 1 else np.nan for x in booked])
    lg = np.asarray([x.gross.sum() for x in late])
    gmean = float(g.mean()) if m else math.nan
    share = float(np.nanmean(s1)) / gmean if m and gmean > 0 else math.nan
    gates = {
        "t_ge_2": bool(m and inf.mean_bp > 0 and inf.t >= 2.0),
        "regime": bool(sum(v > 0 for v in by_year.values()) >= 2 and net[~spring].sum() > 0),
        "gross_ge_3x_cost": bool(m and gmean >= 3 * float(c.mean())),
        "delay_and_session_one": bool(
            len(lg) and lg.mean() > 0 and math.isfinite(share) and share <= 0.5
        ),
        "cost_stress": bool(stress.mean() > 0),
    }
    nt = np.asarray([x.net.sum() for x in booked])
    metrics: dict[str, object] = {
        "trades": m,
        "underpowered": m < 100,
        "sessions": n,
        "open_sessions": len({i for x in booked for i in range(x.trade.entry, x.trade.exit + 1)}),
        "round_trip_bp_per_trade": float(c.mean()) if m else math.nan,
        "gross_bp_per_trade": gmean,
        "net_bp_per_trade": float(nt.mean()) if m else math.nan,
        "gross_over_round_trip": gmean / float(c.mean()) if m else math.nan,
        "hit_rate": float((nt > 0).mean()) if m else math.nan,
        "mean_hold_sessions": float(np.mean([x.trade.exit - x.trade.entry for x in booked]))
        if m
        else math.nan,
        "net_daily_bp": inf.mean_bp,
        "net_daily_usd": inf.mean_bp * 3000,
        "net_iid_se_bp": inf.iid_se_bp,
        "net_nw10_se_bp": inf.nw10_se_bp,
        "net_nw21_se_bp": inf.nw21_se_bp,
        "net_floor_se_bp": inf.se_bp,
        "net_daily_t": inf.t,
        "gross_daily_t": se_floor(gross).t,
        "net_by_year_bp": by_year,
        "net_ex_mar_apr_2020_bp": float(net[~spring].sum()),
        "net_total_bp": float(net.sum()),
        "delayed_trades": len(late),
        "delayed_gross_bp_per_trade": float(lg.mean()) if len(lg) else math.nan,
        "session1_gross_bp_per_trade": float(np.nanmean(s1)) if m else math.nan,
        "session1_share": share,
        "stress_net_daily_bp": float(stress.mean()),
        "long_leg_bp_per_trade": float(np.mean([x.long_leg.sum() for x in booked]))
        if m
        else math.nan,
        "short_leg_bp_per_trade": float(np.mean([x.short_leg.sum() for x in booked]))
        if m
        else math.nan,
        "exits_by_z": sum(x.trade.reason == "z" for x in booked),
        "trades_by_entry_year": {
            int(y): int(sum(panel.sessions[x.trade.entry].year == y for x in booked))
            for y in (2018, 2019, 2020)
        },
    }
    # concentration and exposure (diagnostics)
    tot = float(net.sum())
    diag: dict[str, object] = {}
    if m and tot != 0:
        diag["best_day_share"] = float(net.max() / tot)
        diag["best_trade_share"] = float(nt.max() / tot)
        k = max(1, round(0.01 * m))
        diag["net_bp_per_trade_ex_best_1pct"] = (
            float(np.sort(nt)[:-k].mean()) if m > k else math.nan
        )
        diag["leave_one_year_out_daily_t"] = {
            int(y): se_floor(net[years != y]).t for y in (2018, 2019, 2020)
        }
        active = gross != 0
        if active.sum() > 5 and dy2[active].std() > 0:
            beta = float(np.polyfit(dy2[active], gross[active], 1)[0])
            diag["gross_beta_bp_per_bp_2y_yield"] = beta
            diag["net_daily_t_2y_residual"] = se_floor(net - beta * dy2 * active).t
        diag["march_april_2020_share_of_net"] = float(net[spring].sum() / tot)
    eom = eom_corr(panel.sessions, net)
    others = all(v for k, v in gates.items() if k != "t_ge_2")
    flag = (
        (not gates["t_ge_2"])
        and math.isfinite(inf.t)
        and inf.t >= 1.0
        and others
        and abs(eom["corr"]) < 0.3
    )
    return {
        "gates": gates,
        "all_gates_pass": all(gates.values()),
        "book_track_flag": bool(flag),
        "eom1": eom,
        "metrics": metrics,
        "diagnostics": diag,
        "_daily_net": net,
        "_booked": booked,
    }


def round_trips(panel: Panel, costs: Costs, trades: list[Trade]) -> dict[str, float]:
    """Mean cost per trade from the trade list, before any return is looked at."""
    cs = []
    for tr in trades:
        names = [tr.long] + ([tr.short] if tr.short else [])
        tot = 0.0
        for c in names:
            dv = float(panel.sdv01[c].iloc[tr.entry])
            dx = (
                float(panel.sdv01[c].iloc[tr.exit])
                if np.isfinite(panel.sdv01[c].iloc[tr.exit])
                else dv
            )
            tot += costs.order_bp(desk_cost.DECISION_K) + costs.order_bp(
                dx / dv * desk_cost.DECISION_K
            )
        cs.append(tot)
    return {
        "trades": float(len(trades)),
        "mean_round_trip_bp": float(np.mean(cs)) if cs else math.nan,
        "nominal_single_bond_round_trip_at_3k_bp": 2 * costs.order_bp(desk_cost.DECISION_K),
    }


# ------------------------------------------------------------------ descriptive


def dm_by_year(panel: Panel, sig: dict) -> dict[str, dict[str, float]]:
    """Cross-sectional mean DM (bp) by year, and FRN counts per day."""
    s = sig["dm_mean"]
    yrs = pd.Series([d.year for d in panel.sessions], index=s.index)
    longest = []
    for t in range(len(panel.sessions)):
        u = panel.universe.iloc[t]
        longest.append(
            panel.dm_buy.iloc[t][u][panel.years_left.iloc[t][u].idxmax()] if u.any() else np.nan
        )
    lg = pd.Series(longest, index=s.index)
    listed = panel.buy.notna() | panel.eod.notna()
    out = {}
    for y in (2018, 2019, 2020):
        k = yrs == y
        out[str(y)] = {
            "mean_dm_bp": float(s[k].mean()),
            "sd_dm_bp": float(s[k].std()),
            "min_dm_bp": float(s[k].min()),
            "max_dm_bp": float(s[k].max()),
            "longest_frn_mean_dm_bp": float(lg[k].mean()),
            "mean_abs_daily_change_bp": float(s[k].diff().abs().mean()),
            "frns_listed_per_day": float(listed[k.to_numpy()].sum(axis=1).mean()),
            "frns_in_universe_per_day": float(sig["count"][k].mean()),
            "frns_1y_plus_per_day": float(
                (panel.universe & (panel.years_left >= 1))[k.to_numpy()].sum(axis=1).mean()
            ),
            "sessions_dm_z_ge_2": float((sig["dm_z"][k] >= 2).sum()),
        }
    return out


def mspd_corr(panel: Panel, sig: dict) -> dict[str, float]:
    """Correlation of dm_z with monthly bill supply changes (MSPD, unmatured bills)."""
    d = pd.read_csv(MSPD, comment="#")
    d = d.loc[d["security_class2_desc"].eq("Total Unmatured Treasury Bills")]
    d = d.assign(e=pd.to_datetime(d["record_date"]))
    d = d.loc[(d["e"] >= "2017-12-01") & (d["e"] <= pd.Timestamp(DEV_END))]
    bills = d.set_index("e")["outstanding_amt"].astype(float).sort_index()
    dbill = bills.diff().dropna() / 1e3  # USD bn
    dbill.index = dbill.index.to_period("M")
    z = sig["dm_z"].copy()
    z.index = pd.DatetimeIndex([pd.Timestamp(x) for x in z.index])
    dm = sig["dm_mean"].copy()
    dm.index = z.index
    zm = z.groupby(z.index.to_period("M")).mean()
    ze = z.groupby(z.index.to_period("M")).last()
    dme = dm.groupby(dm.index.to_period("M")).last().diff()
    frame = pd.DataFrame(
        {"dbill": dbill, "z_mean": zm, "z_end": ze, "d_dm": dme, "dbill_prev": dbill.shift(1)}
    ).dropna()
    ex = frame.loc[~frame.index.isin(pd.period_range("2020-03", "2020-06", freq="M"))]
    return {
        "months": float(len(frame)),
        "corr_dm_z_month_mean_vs_dbill": float(frame["z_mean"].corr(frame["dbill"])),
        "corr_dm_z_month_end_vs_dbill": float(frame["z_end"].corr(frame["dbill"])),
        "corr_dm_change_vs_dbill": float(frame["d_dm"].corr(frame["dbill"])),
        "corr_dm_z_month_mean_vs_prev_month_dbill": float(
            frame["z_mean"].corr(frame["dbill_prev"])
        ),
        "corr_dm_change_vs_dbill_ex_mar_jun_2020": float(ex["d_dm"].corr(ex["dbill"])),
        "months_ex_mar_jun_2020": float(len(ex)),
    }


def impulse(
    panel: Panel, sig: dict, trades: Sequence[Trade], costs: Costs
) -> dict[str, list[float]]:
    """Mean dm_mean path around H1 entries and mean cumulative gross of fixed 20-session holds."""
    dm = sig["dm_mean"].to_numpy(float)
    n = len(dm)
    rel = range(-20, 21)
    paths = []
    for tr in trades:
        a = tr.entry
        paths.append([dm[a + k] - dm[a] if 0 <= a + k < n else np.nan for k in rel])
    pnl = []
    for tr in trades:
        b = min(tr.entry + 20, n - 1)
        bk = book(panel, costs, Trade(tr.card, tr.long, tr.short, tr.entry, b, "fixed20"))
        cum = np.cumsum(bk.gross)
        pnl.append(np.r_[cum, np.full(21 - len(cum), np.nan)])
    return {
        "offsets": list(rel),
        "dm_mean_minus_entry_bp": list(np.nanmean(np.asarray(paths), axis=0)) if paths else [],
        "fixed20_cum_gross_bp": list(np.nanmean(np.asarray(pnl), axis=0)) if pnl else [],
    }


def composition(panel: Panel, sig: dict, trades: Sequence[Trade]) -> dict[str, float]:
    """How many dm_z >= 2 sessions and H1 entries follow a change of the FRN universe."""
    u = panel.universe.to_numpy(bool)
    change = np.r_[False, (u[1:] != u[:-1]).any(axis=1)]
    near = np.zeros(len(change), dtype=bool)
    for t in np.flatnonzero(change):
        near[t : t + 4] = True  # the change session and the next three
    z = sig["dm_z"].to_numpy(float) >= Z_ENTRY
    return {
        "universe_change_sessions": float(change.sum()),
        "dm_z_ge_2_sessions": float(z.sum()),
        "dm_z_ge_2_within_3_sessions_of_change": float((z & near).sum()),
        "h1_entries_within_3_sessions_of_change": float(sum(near[x.entry] for x in trades)),
        "h1_entries_into_newest_frn": float(
            sum(
                panel.years_left[x.long].iloc[x.entry]
                >= panel.years_left.where(panel.universe).iloc[x.entry].max() - 1e-9
                for x in trades
            )
        ),
    }


# ------------------------------------------------------------------ outputs


def _clean(obj: object) -> object:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, (bool, str)) or obj is None:
        return obj
    if isinstance(obj, (int, float, np.floating, np.integer)):
        v = float(obj)
        return v if math.isfinite(v) else None
    return str(obj)


def unit(name: str) -> str:  # noqa: PLR0911
    """Unit of a trials metric."""
    if name.startswith("gate_") or name in {"underpowered", "book_track_flag", "all_gates_pass"}:
        return "flag"
    if name.endswith("_t") or "_t_" in name:
        return "t"
    if "corr" in name:
        return "corr"
    if name.endswith("_usd"):
        return "usd"
    if "share" in name or "over" in name or "hit_rate" in name:
        return "ratio"
    if name in {
        "trades",
        "sessions",
        "open_sessions",
        "delayed_trades",
        "exits_by_z",
    } or name.startswith("trades_by"):
        return "count"
    if "sessions" in name:
        return "sessions"
    return "bp"


def trial_rows(card: str, res: dict, code: str) -> list[dict[str, object]]:
    """Finite scalar metrics as trials.jsonl rows (value never null)."""
    flat: dict[str, object] = {}

    def put(prefix: str, d: dict) -> None:
        for k, v in d.items():
            name = f"{prefix}{k}"
            if isinstance(v, dict):
                put(f"{name}_", v)
            else:
                flat[name] = v

    put("", res["metrics"])
    put("", res["diagnostics"])
    flat.update({f"gate_{k}": v for k, v in res["gates"].items()})
    flat["all_gates_pass"] = res["all_gates_pass"]
    flat["book_track_flag"] = res["book_track_flag"]
    flat["eom1_corr"] = res["eom1"]["corr"]
    flat["eom1_corr_joint_days"] = res["eom1"]["corr_joint_days"]
    n = int(res["metrics"]["trades"])
    rows = []
    for k, raw in flat.items():
        v = float(raw) if isinstance(raw, (bool, int, float, np.floating, np.integer)) else math.nan
        if not math.isfinite(v):
            continue
        rows.append(
            {
                "candidate_id": card,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "cost_id": COST_ID,
                "code": code,
                "note": "L0 batch 27 T3 screen, development only",
                "metric": k,
                "value": round(v, 6),
                "unit": unit(k),
                "n_obs": n,
                "status": "ok",
            }
        )
    return rows


def figures(panel: Panel, sig: dict, results: dict) -> None:
    """Two aggregate figures: cumulative net by card; mean DM and dm_z."""
    import matplotlib  # noqa: PLC0415 (plotting only)

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    x = pd.DatetimeIndex([pd.Timestamp(d) for d in panel.sessions])
    fig, ax = plt.subplots(figsize=(8, 3.6))
    for card, color in ((H1, "#1f5fa8"), (S1, "#c0532b")):
        ax.plot(x, np.cumsum(results[card]["_daily_net"]), color=color, lw=1.4, label=card)
    ax.axhline(0, color="#888", lw=0.6)
    ax.set_ylabel("cumulative net, bp of 3k spread DV01")
    ax.set_title("FRNDM-1 development 2018-2020, desk-v1")
    ax.legend(frameon=False, fontsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=130)
    plt.close(fig)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 4.8), sharex=True)
    a1.plot(x, sig["dm_mean"].to_numpy(float), color="#1f5fa8", lw=1.1)
    a1.set_ylabel("mean DM, bp")
    a2.plot(x, sig["dm_z"].to_numpy(float), color="#444", lw=0.9)
    a2.axhline(2, color="#c0532b", lw=0.7, ls="--")
    a2.axhline(0.5, color="#888", lw=0.7, ls=":")
    a2.set_ylabel("dm_z")
    for a in (a1, a2):
        for s in ("top", "right"):
            a.spines[s].set_visible(False)
    a1.set_title("Cross-sectional mean FRN discount margin (11:30 survey) and its 60-session z")
    fig.tight_layout()
    fig.savefig(HERE / "fig2_dm_series.png", dpi=130)
    plt.close(fig)


def main() -> None:  # noqa: PLR0915 (one linear pipeline)
    """Run the screen and write results.json, trials.jsonl and two figures."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    prices = read_cash_prices(sample=SAMPLE)
    last_price = pd.Timestamp(prices["date"].max()).date()
    assert last_price <= DEV_END
    reader = cash.auctions()
    reader = reader.loc[reader["auction_date"] <= pd.Timestamp(DEV_END)]
    raw = read_raw_auctions()
    b13 = bill13(raw, reader)
    hol = bond_holidays()
    grid = pd.date_range(ACCRUAL_START, "2023-01-31", freq="D")
    idx = index_in_effect(b13, grid)
    _ALT_INPUTS.update(idx=idx, hol=hol)
    terms = frn_terms(raw)
    first = terms.sort_values("auction_date").groupby("cusip").first()
    frns: dict[str, FRN] = {}
    for c, r in first.iterrows():
        mat = pd.Timestamp(r["maturity_date"])
        if mat < pd.Timestamp("2015-06-01"):
            continue
        frn = FRN(
            str(c),
            float(r["spread"]),
            mat,
            nominal_pays(mat, ACCRUAL_START + pd.Timedelta(days=100)),
        )
        frn.cum = cumulative(accrual_rates(frn, idx, hol, "prior"))
        frns[str(c)] = frn
    listed = set(prices.loc[prices["security_type"].eq("frn"), "cusip"])
    assert listed <= set(frns), "FedInvest FRN without auction terms"
    checks = verify_rules(raw, b13, frns, prices)
    scratch = HERE / ".scratch"
    scratch.mkdir(exist_ok=True)
    panel = build_panel(prices, b13, frns, hol, scratch)
    sig = signals(panel)
    costs = Costs(model=desk_cost.load()[COST_BUCKET])
    plans = {H1: plan_h1(panel, sig), S1: plan_s1(panel, sig)}
    rts = {k: round_trips(panel, costs, v) for k, v in plans.items()}  # stated before returns
    (HERE / "round_trips.json").write_text(json.dumps(_clean(rts), indent=1))
    dy2 = two_year_yield_change(prices, panel.sessions)
    results = {k: evaluate(panel, costs, v, dy2) for k, v in plans.items()}
    imp = impulse(panel, sig, plans[H1], costs)
    # auction-day sanity: survey DM on FRN reopening days against the auction high DM
    reo = terms.loc[
        terms["reopening"].eq("Yes")
        & terms["auction_date"].between(DEV_START.isoformat(), DEV_END.isoformat())
    ]
    gaps = []
    for _, r in reo.iterrows():
        d = date.fromisoformat(r["auction_date"])
        if d in panel.sessions and r["cusip"] in panel.cusips:
            v = panel.dm_buy[r["cusip"]].loc[d]
            if np.isfinite(v):
                gaps.append(v - 100 * float(r["high_discnt_margin"]))
    sanity = {
        "reopenings": float(len(gaps)),
        "mean_survey_dm_minus_auction_dm_bp": float(np.mean(gaps)),
        "sd_bp": float(np.std(gaps, ddof=1)),
        "max_abs_bp": float(np.max(np.abs(gaps))),
    }
    out = {
        "batch": "research/signals/L0/batch_2026-12-08_b27_turns.md",
        "card": "T3 FRNDM-1",
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "code_sha256": code,
        "cost_id": COST_ID,
        "cost_bucket": "2-year (desk-v1)",
        "last_date_read": {
            "fedinvest_prices": last_price.isoformat(),
            "auctions": str(raw["auction_date"].max()),
            "sofr_effr": str(pd.Timestamp(read_rates(sample=SAMPLE)["date"].max()).date()),
            "mspd": "2020-12-31",
            "eom1_proxy": "2020-12-31 (rows after dropped)",
        },
        "rule_checks": checks,
        "lockout_sensitivity_max_abs_dm_diff_bp": panel.lockout_dm_diff_bp,
        "survey_dm_vs_auction_dm": sanity,
        "round_trips_bp_per_trade": rts,
        "cost_orders_clamped_to_fitted_range": costs.clamped,
        "dm_by_year": dm_by_year(panel, sig),
        "mspd": mspd_corr(panel, sig),
        "spike_rule_unusable_share_universe": float(
            (~panel.usable & panel.universe).sum().sum() / panel.universe.sum().sum()
        ),
        "signal_sessions": {
            "dm_z_defined": float(sig["dm_z"].notna().sum()),
            "dm_z_ge_2": float((sig["dm_z"] >= 2).sum()),
            "res_z_ge_2_frn_days": float((sig["res_z"].where(panel.universe) >= 2).sum().sum()),
        },
        "impulse_h1": imp,
        "composition": composition(panel, sig, plans[H1]),
        "cards": dict(results.items()),
    }
    (HERE / "results.json").write_text(json.dumps(_clean(out), indent=1))
    rows = [r for k, v in results.items() for r in trial_rows(k, v, code)]
    with (HERE / "trials.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    figures(panel, sig, results)
    (HERE / "round_trips.json").unlink()
    for p in sorted(scratch.glob("**/*"), reverse=True):
        p.rmdir() if p.is_dir() else p.unlink()
    scratch.rmdir()
    print(
        json.dumps(
            _clean({k: {"gates": v["gates"], "metrics": v["metrics"]} for k, v in results.items()}),
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
