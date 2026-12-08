"""L0 batch 25 screen, card K1 DAILYML-1: many weak public predictors in one walk-forward forecast.

Binding: ``research/signals/L0/batch_2026-12-08_b25_new.md`` (card K1) with the sleeve gates and
book admission of ``research/signals/L0/batch_2026-12-07_b16_sleeves.md``. Run from the worktree
root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b25k1/screen_b25k1.py

Three candidates: ``DAILYML-1/H1/ridge`` (decides), ``DAILYML-1/S1/gbm`` and ``DAILYML-1/S2/avg``.
Each sample (development, validation, recent) is a separate run that reads data only up to its own
end (2018-12-31, 2022-12-31, 2024-12-31) and recomputes the walk-forward from 2010; nothing dated
2025 or later is read. Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to
this file: no price level, no trade ledger, no desk-cost parameter, no null value.

The rulings (``RULINGS``) were written before any return of this card was computed.
"""

import json
import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time, timedelta
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from sklearn.ensemble import GradientBoostingRegressor

from ustalpha.book import ledger
from ustalpha.book.mtm_sources import DURATION as FIXED_DURATION
from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data.basis import CONTRACT_FACE_USD
from ustalpha.data.events import load_events
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.positioning import tff
from ustalpha.screen import marks as mk
from ustalpha.screen.card import signal_code_paths
from ustalpha.screen.engine import Simulation, simulate, treasury
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import (
    L0Verdict,
    admission_rows,
    code_hash,
    l0_verdict,
    sleeve_admission,
    trial_rows,
)
from ustalpha.screen.windows import check_day, window

LOG = logging.getLogger(__name__)
type FloatArray = npt.NDArray[np.float64]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
NY: Final = "America/New_York"
SAMPLES: Final = ("development", "validation", "recent")
CUTOFF_TIME: Final = time(14, 30)  # R1: decision clock, New York
FIT_START: Final = date(2010, 6, 7)
FIRST_FORECAST: Final = date(2013, 1, 1)
CARD_DEV_START: Final = date(2013, 1, 1)  # R11: the card's development is 2013-2018
REFIT_EVERY: Final = 21
HORIZON: Final = 5
MEDIAN_WINDOW: Final = 252
MEDIAN_MIN: Final = 21
TRANCHES: Final = 5
COVERAGE_MIN: Final = 0.90
RIDGE_ALPHAS: Final = tuple(float(a) for a in np.logspace(0.0, 5.0, 11))
CV_FOLDS: Final = 5
PURGE: Final = 5
GBM_PARAMS: Final[dict[str, Any]] = {
    "loss": "squared_error",
    "max_depth": 3,
    "n_estimators": 200,
    "learning_rate": 0.05,
    "subsample": 0.8,
    "random_state": 20261208,
}
TSY_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
CHANGE_SESSIONS: Final = (1, 5, 20, 60)
DV01_LAG_SESSIONS: Final = 11
XASSET: Final = ("ES", "NQ", "CL", "GC", "HG", "6E", "6J")
TFF_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TFF_TRADERS: Final = ("lev_money", "asset_mgr")
STIR_POINTS: Final = {"3m": 1, "12m": 4}
TOL_DAILY: Final = pd.Timedelta(days=10)
TOL_WEEKLY: Final = pd.Timedelta(days=90)
TOL_GSW: Final = pd.Timedelta(days=31)
SKEW_MIN_DAYS: Final = 14.0
CANDIDATES: Final = {
    "ridge": "DAILYML-1/H1/ridge",
    "gbm": "DAILYML-1/S1/gbm",
    "avg": "DAILYML-1/S2/avg",
}
MODELS: Final = ("ridge", "gbm")
SUPERSEDED: Final = ("rule_", "info_", "sub_2010", "validation_mde")  # dev rows recomputed (R11)

RULINGS: Final = (
    "R1 Clock. The decision for session t is taken at 14:30 New York on t (the cutoff). Every "
    "input enters as of its available_at <= cutoff. The 15:00 Treasury mark of t closes after "
    "the cutoff, so Treasury features use marks through t-1, settlements are normally those of "
    "trade date t-1, the STIR strip and option IV those of t-1 (public about noon on t). The "
    "target row is stamped at the cutoff and the harness executes it at the first mark strictly "
    "after it, the 15:00 mark of t, so the model's target (ZN from the 15:00 mark of t to the "
    "15:00 mark of t+5) is exactly the traded return. Checked: every ZN mark closes after 14:30.",
    "R2 Target. y_t = sum of the harness's ZN long_ret_bp over the five marked sessions after t "
    "(GSW CTD DV01 at entry; positive = long pays; a roll gap counts 0 as in the harness). The "
    "label is known at the available_at of the mark of t+5; a training row enters a refit only "
    "if its label was known before that refit's cutoff (this purges the five overlapping rows).",
    "R3 Walk-forward. Refit sessions are every 21st ZN marked session from the first session of "
    "2013 (2013-01-02); a fit is used for its 21 sessions. Expanding window from 2010-06-07. "
    "Features are standardised with the training rows' mean and sd (ddof 0) only.",
    "R4 Ridge penalty (the card is silent). At each refit, alpha is chosen from 10^0..10^5 (11 "
    "log-spaced values) by 5-fold contiguous blocked cross-validation inside the training rows, "
    "five rows purged on each side of each test fold, minimum mean squared error. Intercept "
    "not penalised.",
    "R5 Tree model. No LightGBM or XGBoost in the locked environment: scikit-learn "
    "GradientBoostingRegressor, squared error, max_depth 3, 200 trees, learning rate 0.05, "
    "subsample 0.8, random_state 20261208, other settings default; same standardised inputs.",
    "R6 S2 is the mean of the ridge and tree forecasts (both in bp of the target).",
    "R7 Threshold. |forecast| is compared with the median |forecast| of the latest 252 "
    "forecasts including the current one; at least 21 forecasts (one refit block) are required, "
    "so each variant is flat for the first 20 sessions of 2013. Trade only when |f| > median "
    "(strict).",
    "R8 Tranches. Each session t adds a tranche of sign(f_t)/5 units of ZN (0 when below the "
    "threshold), held for five sessions: the position after the mark of t is the sum of the "
    "tranches of t-4..t (range -1..+1). One unit = USD 3k DV01; desk-v1 per order through the "
    "harness; each window is simulated flat to flat (harness).",
    "R9 Features (49). Treasury: ZT/ZF/ZN/ZB futures yield change over 1, 5, 20, 60 marked "
    "sessions (bp, + = yields up), per session -price change x 100 / DV01 with the harness's "
    "GSW CTD DV01 taken 11 sessions earlier so the curve behind it is public (GSW lag ten "
    "weekdays); a roll is measured inside one contract; a roll gap counts 0. Slopes: 2s10s level "
    "= GSW par 10y - 2y (bp) at the latest GSW date public by the cutoff plus the futures "
    "(ZN - ZT) yield-change difference since that date; 5s30s = GSW par 30y - 5y plus (ZB - ZF); "
    "their 20-session changes from futures. Cross-asset ES, NQ, CL, GC, HG, 6E, 6J: the latest "
    "same-contract settlement log return public by the cutoff and the sum of the latest 20 "
    "(settlement available_at as a running maximum per root). VIX: FRED close of date d, public "
    "24:00 New York of d; level and 5-observation change. ZN options: 30-day constant-maturity "
    "ATM IV; 25-delta risk reversal of the standard OZN series with the shortest expiry of at "
    "least 14 days. STIR: same-contract rate change of the quarterly contract at forward "
    "position 1 ('3m') and 4 ('12m'), GE to 2022-06-06 and SR3 after (harness pack reader), "
    "1-session and 20-session sums. CFTC TFF futures-only: leveraged funds and asset managers, "
    "net contracts x fixed DV01 per contract (face x fixed duration proxy; ZT 38, ZF 41, ZN 63, "
    "TN 84, ZB 135, UB 185 USD) summed over ZT, ZF, ZN, TN, ZB, UB (a root not yet listed counts "
    "0), z-score against the trailing 156 reports including the current one, entered at the "
    "release time. Calendar: sessions to month-end (0 = last marked session); flags for a "
    "scheduled event after the 15:00 mark of t up to the 15:00 mark of t+5: scheduled FOMC "
    "statement, payrolls or CPI release, standard ZN option (OZN) expiry, 10-year nominal note "
    "auction (new or reopening, 13:00).",
    "R10 Missing values. As-of joins carry the last value published by the cutoff, up to 10 "
    "calendar days for daily inputs, 90 for CFTC (shutdown backlogs) and 31 for the GSW anchor; "
    "older is missing. A feature enters a refit only if it is present on >= 90% of that refit's "
    "training rows (else it is dropped for that refit and counted); training rows with a "
    "missing used feature are dropped; at forecast time a missing used feature is set to its "
    "training mean (0 standardised) and counted. Nothing is filled from later data.",
    "R11 Windows. The card's development is the out-of-sample 2013-01-02..2018-12-31: the L0 "
    "gates are the harness's (NW t >= 2, sign right in 2 of 3 sub-periods, positive 2016-18, "
    "gross >= 3x round trip, per-trade validation MDE <= development mean per trade) with the "
    "sub-period 2010-12 empty (so 2013-15 and 2016-18 must both be positive) and the per-trade "
    "MDE using the slice's 6.0 years. The harness view over 2010-06-07..2018-12-31 (flat before "
    "2013) is reported beside it. Validation 2019-2022 and recent 2023-2024 are continuation "
    "out-of-sample, each read once, only for book admission.",
    "R12 Book admission: the batch 16 rule on development 2013-2018 and validation (harness "
    "sleeve_admission). For recent, the same per-window checks are reported (mean > 0, mean "
    "without the best five days > 0, no year above 60% of net, EOM-1 correlation < 0.3) with "
    "the NW t; they inform the book and decide nothing alone.",
    "R13 Scheduled calendars (sessions, FOMC, BLS, auctions, option expiries) are public in "
    "advance; each run reads them only up to its sample's end, so flags in the last week of a "
    "window can miss an event just after it.",
    "R14 Multiple testing: Holm over {H1, S1, S2} on the two-sided normal p of the development "
    "daily-net NW t (lag 10). H1 alone decides; S1 and S2 are never admitted on their own.",
)

FEATURES: Final[tuple[str, ...]] = (
    *(f"tsy_{r}_dy{k}_bp" for r in TSY_ROOTS for k in CHANGE_SESSIONS),
    "slope_2s10s_bp",
    "slope_5s30s_bp",
    "slope_2s10s_chg20_bp",
    "slope_5s30s_chg20_bp",
    *(f"xa_{r}_{h}" for r in XASSET for h in ("r1", "r20")),
    "vix_level",
    "vix_chg5",
    "zn_iv30",
    "zn_rr25",
    *(f"stir_{p}_chg{k}_bp" for p in STIR_POINTS for k in (1, 20)),
    *(f"tff_{t}_z156" for t in TFF_TRADERS),
    "cal_to_month_end",
    "cal_fomc_in5",
    "cal_data_in5",
    "cal_opex_in5",
    "cal_auction10_in5",
)


# ------------------------------------------------------------------------------------ sources


@dataclass(frozen=True, slots=True, kw_only=True)
class Sources:
    """Every input of the card, each row with its UTC ``available_at`` (calendars: event times)."""

    calendar: pd.DataFrame  # session_date, mark_at (ZN mark close, UTC), long_ret_bp (ZN)
    treasury: pd.DataFrame  # session_date, root, available_at, mark_px, prev_px, dv01_bp
    settlements: pd.DataFrame  # trade_date, root, available_at, log_ret
    vix: pd.DataFrame  # date, vix, available_at
    iv: pd.DataFrame  # trade_date, available_at, atm_iv
    skew: pd.DataFrame  # trade_date, available_at, rr25
    stir: pd.DataFrame  # trade_date, point, available_at, change_bp
    tff: pd.DataFrame  # report_date, contract, available_at, <trader>_long/short_contracts
    gsw: pd.DataFrame  # date, available_at, s2s10s_bp, s5s30s_bp
    events: pd.DataFrame  # kind (fomc, data, opex, auction10), time_utc


def ny_at(days: Sequence[date], at: time) -> pd.DatetimeIndex:
    """New York wall time ``at`` on each date, as UTC timestamps (ns)."""
    local = pd.DatetimeIndex(pd.to_datetime(list(days))) + pd.Timedelta(
        hours=at.hour, minutes=at.minute
    )
    return local.tz_localize(NY).tz_convert("UTC").as_unit("ns")


def _utc_ns(values: pd.Series) -> pd.Series:
    return pd.to_datetime(values, utc=True).dt.as_unit("ns")


def _to_date(values: pd.Series) -> pd.Series:
    return pd.Series([pd.Timestamp(v).date() for v in values], index=values.index, dtype=object)


def _read_events(end: date) -> pd.DataFrame:
    """Scheduled FOMC statements, payrolls and CPI releases, 10-year auctions up to ``end``."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv", dtype=str)
    fomc = fomc.loc[fomc["scheduled"].eq("1")]
    fomc_t = pd.to_datetime(fomc["date"] + " " + fomc["statement_et"], format="%Y-%m-%d %H:%M")
    bls = load_events(["empsit", "cpi"])
    auc = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auc = auc.loc[
        auc["original_security_term"].eq("10-Year")
        & auc["security_type"].eq("Note")
        & auc["inflation_index_security"].eq("No")
        & auc["floating_rate"].eq("No")
    ]
    auc_t = pd.to_datetime(auc["auction_date"] + " 13:00", format="%Y-%m-%d %H:%M")
    parts = [
        pd.DataFrame({"kind": "fomc", "time_utc": fomc_t.dt.tz_localize(NY)}),
        pd.DataFrame({"kind": "data", "time_utc": bls["time_utc"]}),
        pd.DataFrame({"kind": "auction10", "time_utc": auc_t.dt.tz_localize(NY)}),
    ]
    out = pd.concat(parts, ignore_index=True)
    out = out.assign(time_utc=_utc_ns(out["time_utc"]))
    local_day = out["time_utc"].dt.tz_convert(NY).dt.date
    return out.loc[local_day <= end].reset_index(drop=True)


def _read_option_tables(end: date) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """30-day ATM IV, OZN 25-delta risk reversal and OZN expiry times, trade dates <= ``end``."""
    root = DATA_DIR / "features" / "v1" / "zn_option_iv"
    cm = pd.read_parquet(
        root / "constant_maturity",
        columns=["trade_date", "available_at", "target_days", "atm_iv_ann"],
    )
    cm = cm.assign(trade_date=_to_date(cm["trade_date"]))
    cm = cm.loc[(cm["trade_date"] <= end) & cm["target_days"].eq(30.0) & cm["atm_iv_ann"].notna()]
    iv = cm.rename(columns={"atm_iv_ann": "atm_iv"})[["trade_date", "available_at", "atm_iv"]]
    ex = pd.read_parquet(
        root / "expiries",
        columns=[
            "trade_date",
            "option_root",
            "expiry_at",
            "time_to_expiry_days",
            "available_at",
            "rr25_iv_ann",
        ],
    )
    ex = ex.assign(trade_date=_to_date(ex["trade_date"]))
    ex = ex.loc[(ex["trade_date"] <= end) & ex["option_root"].eq("OZN")]
    opex = pd.DataFrame({"kind": "opex", "time_utc": ex["expiry_at"].drop_duplicates()})
    sk = ex.loc[ex["time_to_expiry_days"].ge(SKEW_MIN_DAYS) & ex["rr25_iv_ann"].notna()]
    sk = sk.sort_values(["trade_date", "time_to_expiry_days"]).groupby("trade_date").head(1)
    skew = sk.rename(columns={"rr25_iv_ann": "rr25"})[["trade_date", "available_at", "rr25"]]
    return iv.reset_index(drop=True), skew.reset_index(drop=True), opex


@cache
def load_sources(sample: str) -> Sources:
    """Read every input up to the sample's end (harness readers enforce it; others filter)."""
    end = window(sample).end
    check_day(end, "K1 read end")
    tsy = mk.treasury_marks(TSY_ROOTS, sample=sample)
    zn = tsy.loc[tsy["root"].eq("ZN")]
    calendar = pd.DataFrame(
        {
            "session_date": zn["session_date"].to_numpy(),
            "mark_at": _utc_ns(zn["available_at"]).to_numpy(),
            "long_ret_bp": zn["long_ret_bp"].to_numpy(dtype=float),
        }
    )
    treasury_rows = tsy[
        ["session_date", "root", "available_at", "mark_px", "prev_px", "dv01_bp"]
    ].assign(available_at=lambda f: _utc_ns(f["available_at"]))
    st = mk.settlement_marks(XASSET, sample=sample)
    settlements = st[["trade_date", "root", "available_at", "log_ret"]].assign(
        available_at=lambda f: _utc_ns(f["available_at"])
    )
    vix = pd.read_csv(DATA_DIR / "macro" / "vix.csv", comment="#")
    vix = vix.assign(date=_to_date(vix["date"]), vix=pd.to_numeric(vix["vix"], errors="coerce"))
    vix = vix.loc[(vix["date"] <= end) & vix["vix"].notna()].reset_index(drop=True)
    vix = vix.assign(available_at=ny_at([d + timedelta(days=1) for d in vix["date"]], time(0, 0)))
    iv, skew, opex = _read_option_tables(end)
    stir = pd.concat(
        [
            mk.stir_pack_marks((pos, pos), sample=sample)[
                ["trade_date", "available_at", "change_bp"]
            ].assign(point=name)
            for name, pos in STIR_POINTS.items()
        ],
        ignore_index=True,
    )
    stir = stir.assign(available_at=_utc_ns(stir["available_at"]))
    fields = [f"{t}_{s}_contracts" for t in TFF_TRADERS for s in ("long", "short")]
    tf = tff("futures_only", end=end)
    tf = tf.loc[
        tf["contract"].isin(TFF_ROOTS), ["report_date", "contract", "available_at", *fields]
    ]
    gsw = load_gsw_curve()
    gsw = gsw.assign(date=gsw["date"].dt.date)
    gsw = gsw.loc[gsw["date"] <= end]
    gsw = pd.DataFrame(
        {
            "date": gsw["date"],
            "available_at": _utc_ns(gsw["available_at"]),
            "s2s10s_bp": 100.0 * (gsw["SVENPY10"] - gsw["SVENPY02"]),
            "s5s30s_bp": 100.0 * (gsw["SVENPY30"] - gsw["SVENPY05"]),
        }
    ).dropna()
    events = pd.concat([_read_events(end), opex.assign(time_utc=_utc_ns(opex["time_utc"]))])
    events = events.loc[events["time_utc"].dt.tz_convert(NY).dt.date <= end]
    return Sources(
        calendar=calendar,
        treasury=treasury_rows.reset_index(drop=True),
        settlements=settlements.reset_index(drop=True),
        vix=vix[["date", "vix", "available_at"]],
        iv=iv.assign(available_at=_utc_ns(iv["available_at"])),
        skew=skew.assign(available_at=_utc_ns(skew["available_at"])),
        stir=stir,
        tff=tf.assign(available_at=_utc_ns(tf["available_at"])).reset_index(drop=True),
        gsw=gsw.reset_index(drop=True),
        events=events.sort_values("time_utc", ignore_index=True),
    )


# ------------------------------------------------------------------------------------ features


def asof(
    cutoffs: pd.Series, source: pd.DataFrame, columns: Sequence[str], tolerance: pd.Timedelta
) -> pd.DataFrame:
    """Values of ``columns`` from the latest ``source`` row with ``available_at <= cutoff``.

    ``source`` rows sharing an ``available_at`` keep the last one (input order). Rows older than
    ``tolerance`` give NaN. Output aligned with ``cutoffs``' index.
    """
    right = source.loc[:, ["available_at", *columns]].copy()
    right["available_at"] = _utc_ns(right["available_at"])
    right = right.drop_duplicates("available_at", keep="last").sort_values("available_at")
    left = pd.DataFrame({"cutoff": _utc_ns(cutoffs).to_numpy(), "_row": np.arange(len(cutoffs))})
    merged = pd.merge_asof(
        left.sort_values("cutoff"),
        right,
        left_on="cutoff",
        right_on="available_at",
        direction="backward",
        tolerance=tolerance,
    ).sort_values("_row")
    return merged[list(columns)].set_axis(cutoffs.index)


def treasury_wide(treasury_rows: pd.DataFrame) -> pd.DataFrame:
    """Per-session futures yield changes (bp, + = up) of each root and their running sums.

    Returns one row per session: ``available_at`` (latest mark of the session), ``dy_<root>``,
    ``tsy_<root>_dy<k>_bp`` (sum over the last k sessions), slope 20-session changes and the
    cumulative slope sums ``cum_2s10s`` and ``cum_5s30s`` (used with the GSW anchor).
    """
    parts = {}
    for root, grp in treasury_rows.groupby("root", sort=True):
        g = grp.sort_values("session_date")
        dv = g["dv01_bp"].shift(DV01_LAG_SESSIONS)
        raw = -(g["mark_px"] - g["prev_px"]) * 100.0 / dv
        dy = raw.where(~(g["prev_px"].isna() & dv.notna()), 0.0)  # roll gap: 0
        parts[str(root)] = pd.Series(dy.to_numpy(dtype=float), index=g["session_date"])
    dy_wide = pd.DataFrame(parts).sort_index()
    avail = treasury_rows.groupby("session_date")["available_at"].max().reindex(dy_wide.index)
    out = pd.DataFrame(index=dy_wide.index)
    out["available_at"] = _utc_ns(avail).to_numpy()
    for r in TSY_ROOTS:
        for k in CHANGE_SESSIONS:
            out[f"tsy_{r}_dy{k}_bp"] = dy_wide[r].rolling(k, min_periods=k).sum()
    s2s10s = dy_wide["ZN"] - dy_wide["ZT"]
    s5s30s = dy_wide["ZB"] - dy_wide["ZF"]
    out["slope_2s10s_chg20_bp"] = s2s10s.rolling(20, min_periods=20).sum()
    out["slope_5s30s_chg20_bp"] = s5s30s.rolling(20, min_periods=20).sum()
    out["cum_2s10s"] = s2s10s.fillna(0.0).cumsum()
    out["cum_5s30s"] = s5s30s.fillna(0.0).cumsum()
    out.index.name = "session_date"
    return out


def settlement_features(settlements: pd.DataFrame, cutoffs: pd.Series) -> pd.DataFrame:
    """Latest public daily and 20-row same-contract log returns of each cross-asset root."""
    cols = {}
    for root in XASSET:
        g = settlements.loc[settlements["root"].eq(root)].sort_values("trade_date")
        g = g.assign(
            available_at=_utc_ns(g["available_at"]).cummax(),
            r1=g["log_ret"].astype(float),
            r20=g["log_ret"].astype(float).fillna(0.0).rolling(20, min_periods=20).sum(),
        )
        got = asof(cutoffs, g, ["r1", "r20"], TOL_DAILY)
        cols[f"xa_{root}_r1"] = got["r1"]
        cols[f"xa_{root}_r20"] = got["r20"]
    return pd.DataFrame(cols, index=cutoffs.index)


def tff_weekly(rows: pd.DataFrame) -> pd.DataFrame:
    """Weekly DV01-weighted net positions (USD per bp) and their 156-report z-scores."""
    weight = {r: CONTRACT_FACE_USD[r] * FIXED_DURATION[r] * 1e-4 for r in TFF_ROOTS}
    out = pd.DataFrame(index=pd.Index(sorted(rows["report_date"].unique()), name="report_date"))
    for trader in TFF_TRADERS:
        net = rows[f"{trader}_long_contracts"] - rows[f"{trader}_short_contracts"]
        usd = net * rows["contract"].map(weight)
        total = usd.groupby(rows["report_date"]).sum(min_count=1).reindex(out.index)
        trailing = total.rolling(156, min_periods=156)
        sd = trailing.std(ddof=1)
        out[f"tff_{trader}_z156"] = (total - trailing.mean()) / sd.where(sd > 0)
    out["available_at"] = rows.groupby("report_date")["available_at"].max().reindex(out.index)
    return out.sort_values(["available_at"], kind="stable")


def calendar_features(calendar: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Sessions to month-end and event flags in (15:00 of t, 15:00 of t+5] (scheduled clocks)."""
    days = list(calendar["session_date"])
    month = pd.Series([d.year * 12 + d.month for d in days])
    to_end = month.groupby(month).cumcount(ascending=False).to_numpy(dtype=float)
    mark15 = ny_at(days, time(15, 0)).asi8
    n = len(days)
    ahead = mark15[np.minimum(np.arange(n) + HORIZON, n - 1)]
    out = pd.DataFrame({"cal_to_month_end": to_end}, index=pd.Index(days, name="session_date"))
    for kind, name in (
        ("fomc", "cal_fomc_in5"),
        ("data", "cal_data_in5"),
        ("opex", "cal_opex_in5"),
        ("auction10", "cal_auction10_in5"),
    ):
        times = pd.DatetimeIndex(events.loc[events["kind"].eq(kind), "time_utc"])
        t_ns = np.sort(times.as_unit("ns").asi8)
        count = np.searchsorted(t_ns, ahead, side="right") - np.searchsorted(
            t_ns, mark15, side="right"
        )
        out[name] = (count > 0).astype(float)
    return out


def build_features(src: Sources) -> pd.DataFrame:
    """Feature matrix, one row per ZN marked session, every value public by its cutoff (R1, R9).

    Returns:
        Index ``session_date``; ``cutoff`` (UTC) and the ``FEATURES`` columns.
    """
    days = list(src.calendar["session_date"])
    cutoffs = pd.Series(ny_at(days, CUTOFF_TIME), index=pd.Index(days, name="session_date"))
    out = pd.DataFrame({"cutoff": cutoffs})
    wide = treasury_wide(src.treasury)
    tsy_cols = [c for c in FEATURES if c.startswith("tsy_")]
    slope_chg = ["slope_2s10s_chg20_bp", "slope_5s30s_chg20_bp"]
    got = asof(cutoffs, wide, [*tsy_cols, *slope_chg, "cum_2s10s", "cum_5s30s"], TOL_DAILY)
    out[tsy_cols + slope_chg] = got[tsy_cols + slope_chg]
    anchor = asof(cutoffs, src.gsw, ["date", "s2s10s_bp", "s5s30s_bp"], TOL_GSW)
    cum_at = wide[["cum_2s10s", "cum_5s30s"]].reset_index()
    have = anchor["date"].notna()
    left = pd.DataFrame(
        {"date": pd.to_datetime(anchor.loc[have, "date"].astype(str)), "_k": np.flatnonzero(have)}
    )
    right = cum_at.assign(date=pd.to_datetime(cum_at["session_date"].astype(str)))
    base = pd.merge_asof(left.sort_values("date"), right.drop(columns="session_date"), on="date")
    base = base.sort_values("_k")
    for name, cum in (("2s10s", "cum_2s10s"), ("5s30s", "cum_5s30s")):
        level = pd.Series(np.nan, index=cutoffs.index)
        level.iloc[base["_k"].to_numpy()] = (
            anchor.loc[have, f"s{name}_bp"].to_numpy(dtype=float)
            + got.loc[have, cum].to_numpy(dtype=float)
            - base[cum].to_numpy(dtype=float)
        )
        out[f"slope_{name}_bp"] = level
    out = out.join(settlement_features(src.settlements, cutoffs))
    vix = src.vix.sort_values("date")
    vix = vix.assign(vix_level=vix["vix"], vix_chg5=vix["vix"].diff(5))
    out[["vix_level", "vix_chg5"]] = asof(cutoffs, vix, ["vix_level", "vix_chg5"], TOL_DAILY)
    iv = src.iv.sort_values(["available_at", "trade_date"])
    out["zn_iv30"] = asof(cutoffs, iv, ["atm_iv"], TOL_DAILY)["atm_iv"]
    sk = src.skew.sort_values(["available_at", "trade_date"])
    out["zn_rr25"] = asof(cutoffs, sk, ["rr25"], TOL_DAILY)["rr25"]
    for point in STIR_POINTS:
        g = src.stir.loc[src.stir["point"].eq(point)].sort_values("trade_date")
        g = g.assign(
            available_at=_utc_ns(g["available_at"]).cummax(),
            c1=g["change_bp"],
            c20=g["change_bp"].fillna(0.0).rolling(20, min_periods=20).sum(),
        )
        got_s = asof(cutoffs, g, ["c1", "c20"], TOL_DAILY)
        out[f"stir_{point}_chg1_bp"] = got_s["c1"]
        out[f"stir_{point}_chg20_bp"] = got_s["c20"]
    weekly = tff_weekly(src.tff)
    zcols = [f"tff_{t}_z156" for t in TFF_TRADERS]
    out[zcols] = asof(cutoffs, weekly, zcols, TOL_WEEKLY)
    out = out.join(calendar_features(src.calendar, src.events))
    return out.loc[:, ["cutoff", *FEATURES]]


def labels(calendar: pd.DataFrame) -> pd.DataFrame:
    """Target y (bp, ZN long, mark of t to mark of t+5) and the time it becomes known (R2)."""
    r = calendar["long_ret_bp"].astype(float).fillna(0.0)
    y = r.rolling(HORIZON, min_periods=HORIZON).sum().shift(-HORIZON)
    known = _utc_ns(calendar["mark_at"]).shift(-HORIZON)
    return pd.DataFrame(
        {"y": y.to_numpy(), "known_at": known.to_numpy()},
        index=pd.Index(calendar["session_date"], name="session_date"),
    )


# ------------------------------------------------------------------------------------ models


def ridge_fit(x: FloatArray, y: FloatArray, alpha: float) -> tuple[FloatArray, float]:
    """Ridge coefficients on centred data and the intercept (unpenalised)."""
    mx = x.mean(axis=0)
    my = float(y.mean())
    xc = x - mx
    beta = np.linalg.solve(xc.T @ xc + alpha * np.eye(x.shape[1]), xc.T @ (y - my))
    return np.asarray(beta, dtype=np.float64), my - float(mx @ beta)


def ridge_cv_alpha(x: FloatArray, y: FloatArray) -> float:
    """R4: alpha by contiguous blocked K-fold with ``PURGE`` rows dropped beside each test fold."""
    n = len(y)
    folds = np.array_split(np.arange(n), CV_FOLDS)
    mse = np.zeros(len(RIDGE_ALPHAS))
    for test in folds:
        lo, hi = int(test[0]), int(test[-1])
        train = np.r_[np.arange(0, max(lo - PURGE, 0)), np.arange(min(hi + 1 + PURGE, n), n)]
        if len(train) < x.shape[1] + 10:
            continue
        for i, a in enumerate(RIDGE_ALPHAS):
            beta, c = ridge_fit(x[train], y[train], a)
            mse[i] += float(((y[test] - (x[test] @ beta + c)) ** 2).sum())
    return float(RIDGE_ALPHAS[int(np.argmin(mse))])


@dataclass(frozen=True, slots=True, kw_only=True)
class FitInfo:
    """One refit: its session, training size, features used and importances."""

    refit: date
    n_train: int
    used: tuple[str, ...]
    dropped: tuple[str, ...]
    alpha: float
    importance: dict[str, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class WalkForward:
    """Out-of-sample forecasts (bp) per session and the refit log of one model."""

    forecast: pd.Series
    fits: tuple[FitInfo, ...]
    filled: int


type Factory = Callable[[], GradientBoostingRegressor]


def gbm_factory() -> GradientBoostingRegressor:
    """The card's tree model (R5)."""
    return GradientBoostingRegressor(**GBM_PARAMS)


def walk_forward(
    features: pd.DataFrame,
    target: pd.DataFrame,
    model: str,
    *,
    first_forecast: date = FIRST_FORECAST,
    fit_start: date = FIT_START,
    refit_every: int = REFIT_EVERY,
    gbm: Factory = gbm_factory,
) -> WalkForward:
    """Expanding-window walk-forward forecasts (R2-R5, R10); pure.

    Args:
        features: ``build_features`` output (``cutoff`` and feature columns).
        target: ``labels`` output (``y``, ``known_at``), same index.
        model: ``"ridge"`` or ``"gbm"``.
        first_forecast: first session forecast.
        fit_start: first training session.
        refit_every: sessions per fit.
        gbm: tree model factory (tests pass a smaller one).

    Returns:
        ``WalkForward``; the forecast at t uses features public by t's cutoff and labels known
        before it.
    """
    cols = [c for c in features.columns if c != "cutoff"]
    days = list(features.index)
    sessions = [i for i, d in enumerate(days) if d >= first_forecast]
    x_all = features[cols].to_numpy(dtype=float)
    y_all = target["y"].to_numpy(dtype=float)
    known = _utc_ns(target["known_at"]).to_numpy()
    cut = _utc_ns(features["cutoff"]).to_numpy()
    start_ok = np.array([d >= fit_start for d in days])
    out = np.full(len(days), np.nan)
    fits: list[FitInfo] = []
    filled = 0
    for b in range(0, len(sessions), refit_every):
        block = sessions[b : b + refit_every]
        r = block[0]
        train = start_ok & np.isfinite(y_all) & ~pd.isna(known) & (known < cut[r])
        xt = x_all[train]
        cover = np.isfinite(xt).mean(axis=0) if len(xt) else np.zeros(len(cols))
        use = cover >= COVERAGE_MIN
        xt = xt[:, use]
        rows = np.isfinite(xt).all(axis=1)
        xt, yt = xt[rows], y_all[train][rows]
        mu, sd = xt.mean(axis=0), xt.std(axis=0)
        keep = sd > 0
        use_idx = np.flatnonzero(use)[keep]
        z = (xt[:, keep] - mu[keep]) / sd[keep]
        xf = x_all[block][:, use_idx]
        miss = ~np.isfinite(xf)
        filled += int(miss.sum())
        zf = np.where(miss, 0.0, (xf - mu[keep]) / sd[keep])
        names = [cols[i] for i in use_idx]
        if model == "ridge":
            alpha = ridge_cv_alpha(z, yt)
            beta, c = ridge_fit(z, yt, alpha)
            out[block] = zf @ beta + c
            imp = dict(zip(names, beta.tolist(), strict=True))
        elif model == "gbm":
            alpha = math.nan
            est = gbm()
            est.fit(z, yt)
            out[block] = est.predict(zf)
            imp = dict(zip(names, est.feature_importances_.tolist(), strict=True))
        else:
            msg = f"unknown model {model!r}"
            raise ValueError(msg)
        fits.append(
            FitInfo(
                refit=days[r],
                n_train=len(yt),
                used=tuple(names),
                dropped=tuple(c for c in cols if c not in names),
                alpha=alpha,
                importance=imp,
            )
        )
    series = pd.Series(out, index=features.index, name=model).iloc[sessions]
    return WalkForward(forecast=series, fits=tuple(fits), filled=filled)


# ------------------------------------------------------------------------------------ rule


def threshold_side(forecast: pd.Series) -> pd.Series:
    """R7: sign of the forecast when |f| > its trailing 252-forecast median (>= 21), else 0."""
    mag = forecast.abs()
    med = mag.rolling(MEDIAN_WINDOW, min_periods=MEDIAN_MIN).median()
    side = np.sign(forecast).where(mag > med, 0.0)
    return side.where(med.notna(), 0.0).fillna(0.0)


def tranche_position(side: pd.Series) -> pd.Series:
    """R8: units held after each session's mark: the sum of the last five tranches of side/5."""
    return (side / TRANCHES).rolling(TRANCHES, min_periods=1).sum()


@dataclass(frozen=True, slots=True, kw_only=True)
class Forecasts:
    """One run's forecasts of every model and the inputs needed to score them."""

    sample: str
    features: pd.DataFrame
    target: pd.DataFrame
    runs: dict[str, WalkForward]

    def forecast(self, variant: str) -> pd.Series:
        """Forecast series of ``ridge``, ``gbm`` or ``avg`` (R6)."""
        if variant == "avg":
            return ((self.runs["ridge"].forecast + self.runs["gbm"].forecast) / 2.0).rename("avg")
        return self.runs[variant].forecast


@cache
def forecasts(sample: str) -> Forecasts:
    """Build features and both walk-forwards from data up to the sample's end."""
    src = load_sources(sample)
    feats = build_features(src)
    late = _utc_ns(src.calendar["mark_at"]).to_numpy() <= _utc_ns(feats["cutoff"]).to_numpy()
    if late.any():
        msg = f"{int(late.sum())} ZN marks close at or before the 14:30 cutoff (R1)"
        raise ValueError(msg)
    target = labels(src.calendar)
    runs = {m: walk_forward(feats, target, m) for m in MODELS}
    return Forecasts(sample=sample, features=feats, target=target, runs=runs)


def target_frame(fc: Forecasts, variant: str) -> pd.DataFrame:
    """Harness target: ZN units stamped at each forecast session's cutoff (executes at its mark)."""
    f = fc.forecast(variant)
    pos = tranche_position(threshold_side(f))
    stamp = pd.DatetimeIndex(fc.features.loc[f.index, "cutoff"])
    return pd.DataFrame({"ZN": pos.to_numpy(dtype=float)}, index=stamp)


# ------------------------------------------------------------------------------------ scoring


def card_dev_gates(v: L0Verdict, daily: pd.DataFrame, trades: pd.DataFrame) -> dict[str, Any]:
    """R11: harness L0 gates on the card's development slice, sub-periods and MDE corrected."""
    start, end = CARD_DEV_START, window("development").end
    years = ((end - start).days + 1) / 365.25
    subs = {p.name: p for p in v.subperiods}
    n_tr = len(trades)
    trade_sd = float(trades["net_bp"].std(ddof=1)) if n_tr > 1 else math.nan
    n_val_trades = n_tr / years * window("validation").years
    mde = 2.0 * trade_sd / math.sqrt(n_val_trades) if n_val_trades > 0 else math.nan
    net_tr = float(trades["net_bp"].mean()) if n_tr else math.nan
    signs = [subs[k].positive for k in ("2010-12", "2013-15", "2016-18")]
    gates = {
        "net_t_ge_2": bool(v.nw_t_net >= 2.0),
        "sign_right_2_of_3": sum(signs) >= 2,
        "positive_2016_18": subs["2016-18"].positive,
        "gross_ge_3x_round_trip": bool(v.gross_over_round_trip >= 3.0),
        "mde_per_trade_le_dev_mean_per_trade": bool(mde <= net_tr),
    }
    return {
        "gates": gates,
        "passed": all(gates.values()),
        "mde_per_trade_bp": mde,
        "n_val_trades_expected": n_val_trades,
        "slice": [start.isoformat(), end.isoformat()],
        "sessions": len(daily),
    }


def _ex_best5(net: pd.Series) -> float:
    v = np.sort(net.dropna().to_numpy(dtype=float))[:-5]
    return float(v.mean()) if len(v) else math.nan


def recent_checks(v: L0Verdict, daily: pd.DataFrame) -> dict[str, Any]:
    """R12: the per-window admission checks on the recent window (information for the book)."""
    net = daily["net_bp"].astype(float)
    share, year = ledger.year_share(net)
    corr = max(c for c in (v.corr_eom1_mtm, v.corr_eom1_booked, -1.0) if math.isfinite(c))
    checks = {
        "mean_net_gt_0": float(net.mean()) > 0,
        "mean_ex_best5_gt_0": _ex_best5(net) > 0,
        "year_share_le_60pct": bool(share <= 0.60),
        "corr_eom1_lt_0.3": bool(corr < 0.30),
    }
    return {
        "checks": checks,
        "all_pass": all(checks.values()),
        "mean_net_bp": float(net.mean()),
        "mean_ex_best5_bp": _ex_best5(net),
        "year_share": share,
        "year_share_year": year,
        "corr_eom1_max": corr,
        "nw_t_ledger": ledger.nw_t(net.to_numpy(dtype=float)),
    }


def ic_table(fc: Forecasts, variant: str) -> dict[str, Any]:
    """Out-of-sample IC by year in the run's window: Pearson and Spearman with complete labels."""
    w = window(fc.sample)
    f = fc.forecast(variant)
    y = fc.target["y"].reindex(f.index)
    keep = y.notna() & f.notna() & np.array([w.start <= d <= w.end for d in f.index])
    if fc.sample == "development":
        keep &= np.array([d >= CARD_DEV_START for d in f.index])
    f, y = f[keep], y[keep]
    years = np.array([d.year for d in f.index])

    def one(a: pd.Series, b: pd.Series) -> dict[str, float]:
        n = len(a)
        p = float(a.corr(b))
        s = float(a.rank().corr(b.rank()))
        return {"n": n, "pearson": p, "spearman": s, "t_overlap_adj": s * math.sqrt(n / HORIZON)}

    by_year = {str(yr): one(f[years == yr], y[years == yr]) for yr in sorted(set(years))}
    return {"pooled": one(f, y), "by_year": by_year}


def importance_summary(fits: Sequence[FitInfo], top: int = 15) -> dict[str, Any]:
    """Mean importance per feature (ridge: standardised coefficient), mean |.|, sign share."""
    frame = pd.DataFrame([f.importance for f in fits])
    mean = frame.mean()
    absmean = frame.abs().mean()
    pos = (frame > 0).mean()
    order = absmean.sort_values(ascending=False).index[:top]
    return {
        str(k): {
            "mean": float(mean[k]),
            "mean_abs": float(absmean[k]),
            "share_positive": float(pos[k]),
        }
        for k in order
    }


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    running = 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def verdict_json(v: L0Verdict) -> dict[str, Any]:
    """Verdict summary without the harness's dev gates (they are recomputed for the card)."""
    out = v.to_json()
    for k in ("gates", "info_gates", "passed"):
        out.pop(k, None)
    return out


# ------------------------------------------------------------------------------------ output


def clean(obj: Any, path: str, dropped: list[str]) -> Any:
    """JSON-safe copy without non-finite numbers or None (their paths are recorded)."""
    out: Any = obj
    if isinstance(obj, Mapping):
        items = ((str(k), clean(v, f"{path}/{k}", dropped)) for k, v in obj.items())
        out = {k: v for k, v in items if v is not None}
    elif isinstance(obj, list | tuple):
        vals = (clean(v, f"{path}/{i}", dropped) for i, v in enumerate(obj))
        out = [v for v in vals if v is not None]
    elif isinstance(obj, bool | np.bool_):
        out = bool(obj)
    elif isinstance(obj, int | np.integer):
        out = int(obj)
    elif isinstance(obj, float | np.floating):
        out = round(float(obj), 6) if math.isfinite(float(obj)) else None
    elif isinstance(obj, date):
        out = obj.isoformat()
    if out is None:
        dropped.append(path)
    return out


@dataclass(slots=True, kw_only=True)
class Run:
    """Everything one variant produced in one sample."""

    sim: Simulation
    verdict: L0Verdict
    daily: pd.DataFrame
    trades: pd.DataFrame
    extra: dict[str, Any] = field(default_factory=dict)


def run_variant(variant: str, sample: str) -> Run:
    """Simulate one variant on one sample and score it (card slice for development)."""
    card_id = CANDIDATES[variant]
    sim = simulate(target_frame(forecasts(sample), variant), {"ZN": treasury("ZN")}, sample=sample)
    daily, trades = sim.daily, sim.trades
    extra: dict[str, Any] = {}
    if sample == "development":
        full = l0_verdict(
            daily, trades, card_id, sim.cost_id, sample=sample, eom1_mtm=eom1_mtm(sample)
        )
        extra["harness_full_window"] = {
            "passed": full.passed,
            "gates": full.gates,
            "nw_t_net": full.nw_t_net,
            "sharpe_annual": full.sharpe_annual,
            "usd_per_day": full.usd_per_day,
        }
        days = pd.Index(daily.index)
        daily = daily.loc[days >= CARD_DEV_START]
        trades = trades.loc[trades["entry"] >= CARD_DEV_START] if len(trades) else trades
    v = l0_verdict(daily, trades, card_id, sim.cost_id, sample=sample, eom1_mtm=eom1_mtm(sample))
    if sample == "development":
        extra["card_l0"] = card_dev_gates(v, daily, trades)
    if sample == "recent":
        extra["recent_checks"] = recent_checks(v, daily)
    extra["active_share"] = float(daily["active"].mean())
    extra["mean_abs_units"] = float(daily["units_ZN"].abs().mean())
    return Run(sim=sim, verdict=v, daily=daily, trades=trades, extra=extra)


def consistency(later: Forecasts, earlier: Forecasts) -> dict[str, float]:
    """Max |difference| of overlapping forecasts between two runs (data-bound reproducibility)."""
    out = {}
    for m in MODELS:
        a, b = later.runs[m].forecast, earlier.runs[m].forecast
        common = a.index.intersection(b.index)
        cut = window(earlier.sample).end - timedelta(days=14)
        early = [d for d in common if d <= cut]
        out[f"{m}_max_abs_diff_bp"] = float((a[early] - b[early]).abs().max())
        out[f"{m}_max_abs_diff_last_2w_bp"] = float((a[common] - b[common]).abs().max())
    return out


def coverage(fc: Forecasts) -> dict[str, Any]:
    """Per feature: first non-missing session and share present on forecast sessions."""
    f = fc.features
    fdays = fc.runs["ridge"].forecast.index
    out = {}
    for c in FEATURES:
        s = f[c]
        first = s.first_valid_index()
        out[c] = {
            "first_session": first.isoformat() if first is not None else "never",
            "present_share_forecast_sessions": float(s.reindex(fdays).notna().mean()),
        }
    return out


def figures(daily: Mapping[str, Mapping[str, pd.DataFrame]], ics: Mapping[str, Any]) -> None:
    """Figure 1: cumulative daily net by variant; figure 2: Spearman IC by year."""
    fig = Figure(figsize=(9, 4.2))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    for variant, by_sample in daily.items():
        s = pd.concat([by_sample[k]["net_bp"] for k in SAMPLES])
        ax.plot(pd.to_datetime([str(d) for d in s.index]), s.cumsum().to_numpy(), lw=1.1,
                label=CANDIDATES[variant])  # fmt: skip
    for edge in ("2019-01-01", "2023-01-01"):
        ax.axvline(pd.Timestamp(edge), color="grey", lw=0.6, ls="--")
    ax.axhline(0, color="grey", lw=0.6)
    ax.set(
        title="DAILYML-1: cumulative daily net at desk-v1 (dev 2013-18 | val 2019-22 | recent)",
        xlabel="Session",
        ylabel="Cumulative net, bp per USD 3k DV01 unit",
    )
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=150, bbox_inches="tight")
    fig = Figure(figsize=(9, 4))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    width = 0.27
    years = sorted({int(y) for v in ics.values() for s in v.values() for y in s["by_year"]})
    for j, variant in enumerate(CANDIDATES):
        vals = []
        for y in years:
            cell = next(
                (s["by_year"][str(y)] for s in ics[variant].values() if str(y) in s["by_year"]),
                None,
            )
            vals.append(cell["spearman"] if cell else np.nan)
        ax.bar(np.arange(len(years)) + (j - 1) * width, vals, width, label=CANDIDATES[variant])
    ax.axhline(0, color="grey", lw=0.6)
    ax.set_xticks(np.arange(len(years)), [str(y) for y in years])
    ax.set(
        title="Out-of-sample Spearman IC of the forecast with the 5-session ZN return, by year",
        xlabel="Year",
        ylabel="Spearman IC",
    )
    ax.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "fig2_ic_by_year.png", dpi=150, bbox_inches="tight")


def card_summary(
    variant: str, runs: Mapping[str, Run], ics: Mapping[str, Any], code: str
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Book admission, the card's development gates, IC and recent checks of one variant."""
    card_id = CANDIDATES[variant]
    d, v = runs["development"], runs["validation"]
    adm = sleeve_admission(
        d.daily,
        d.trades,
        v.daily,
        v.trades,
        card_id=card_id,
        eom1_mtm=pd.concat([eom1_mtm("development"), eom1_mtm("validation")]),
    )
    rows = admission_rows(
        adm,
        run_id=RUN_ID,
        cost_id="desk-v1",
        code=code,
        dev_n=d.verdict.sessions,
        val_n=v.verdict.sessions,
    )
    gates = d.extra["card_l0"]
    block: dict[str, Any] = {
        "l0_card_development": gates,
        "admission": adm.to_json(),
        "book_candidate": adm.book_candidate,
        "samples": {s: {**verdict_json(runs[s].verdict), **runs[s].extra} for s in SAMPLES},
        "ic": dict(ics),
    }
    n_dev, n_tr = d.verdict.sessions, d.verdict.trades
    specs: list[tuple[str, str, float, str, int]] = [
        ("development", f"card_rule_{k}", float(ok), "pass", n_dev)
        for k, ok in gates["gates"].items()
    ]
    specs += [
        ("development", "card_rule_all_pass", float(gates["passed"]), "pass", n_dev),
        ("development", "card_mde_bp_per_trade", gates["mde_per_trade_bp"], "bp", n_tr),
    ]
    for s in SAMPLES:
        pooled = ics[s]["pooled"]
        specs += [
            (s, "ic_spearman_pooled", pooled["spearman"], "corr", pooled["n"]),
            (s, "ic_pearson_pooled", pooled["pearson"], "corr", pooled["n"]),
        ]
        specs += [
            (s, f"ic_spearman_{yr}", cell["spearman"], "corr", cell["n"])
            for yr, cell in ics[s]["by_year"].items()
        ]
    rc = runs["recent"].extra["recent_checks"]
    n_rec = runs["recent"].verdict.sessions
    specs += [("recent", f"recent_{k}", float(ok), "pass", n_rec) for k, ok in rc["checks"].items()]
    rows += [_row(card_id, spec, code) for spec in specs]
    return block, rows


def main() -> int:
    """Run the three candidates on the three samples, write results and trial rows."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    code = code_hash(signal_code_paths(main))
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "card": "K1 DAILYML-1",
        "cost_id": "desk-v1",
        "code_sha256": code,
        "rulings": list(RULINGS),
        "features": list(FEATURES),
        "candidates": dict(CANDIDATES),
    }
    rows: list[dict[str, Any]] = []
    runs: dict[str, dict[str, Run]] = {v: {} for v in CANDIDATES}
    ics: dict[str, dict[str, Any]] = {v: {} for v in CANDIDATES}
    for sample in SAMPLES:
        LOG.info("sample %s: features and walk-forward", sample)
        fc = forecasts(sample)
        results.setdefault("coverage", {})[sample] = coverage(fc)
        results.setdefault("fits", {})[sample] = {
            m: {
                "refits": len(fc.runs[m].fits),
                "forecast_values_filled": fc.runs[m].filled,
                "n_train_first_last": [fc.runs[m].fits[0].n_train, fc.runs[m].fits[-1].n_train],
                "features_dropped": sorted({c for f in fc.runs[m].fits for c in f.dropped}),
                "refits_with_drops": sum(bool(f.dropped) for f in fc.runs[m].fits),
            }
            for m in MODELS
        }
        alphas = [f.alpha for f in fc.runs["ridge"].fits]
        results["fits"][sample]["ridge"]["alpha_median"] = float(np.median(alphas))
        results["fits"][sample]["ridge"]["alpha_range"] = [min(alphas), max(alphas)]
        for variant in CANDIDATES:
            r = run_variant(variant, sample)
            runs[variant][sample] = r
            ics[variant][sample] = ic_table(fc, variant)
            rows += trial_rows(r.verdict, run_id=RUN_ID, code=code, note=f"K1 {sample}")
    for variant, card_id in CANDIDATES.items():
        block, card_rows = card_summary(variant, runs[variant], ics[variant], code)
        results[card_id] = block
        for r in rows:
            dev = r["candidate_id"] == card_id and r["sample"] == "development"
            if dev and r["metric"].startswith(SUPERSEDED):
                r["status"] = "superseded"
        rows += card_rows
    rows = [r for r in rows if r["status"] == "ok"]
    p = {
        v: 2 * (1 - NormalDist().cdf(abs(runs[v]["development"].verdict.nw_t_net)))
        for v in CANDIDATES
    }
    results["holm_development"] = {"p_two_sided": p, "holm": holm(p)}
    nets = {v: pd.concat([runs[v][s].daily["net_bp"] for s in SAMPLES]) for v in CANDIDATES}
    results["corr_between_variants_daily_net"] = {
        f"{a}|{b}": float(nets[a].corr(nets[b]))
        for i, a in enumerate(CANDIDATES)
        for b in list(CANDIDATES)[i + 1 :]
    }
    results["forecast_consistency"] = {
        "validation_vs_development": consistency(forecasts("validation"), forecasts("development")),
        "recent_vs_validation": consistency(forecasts("recent"), forecasts("validation")),
    }
    rec = forecasts("recent")
    results["importance"] = {
        m: {
            "development_refits": importance_summary(
                [f for f in rec.runs[m].fits if f.refit <= window("development").end]
            ),
            "all_refits_2013_2024": importance_summary(rec.runs[m].fits),
        }
        for m in MODELS
    }
    figures({v: {s: runs[v][s].daily for s in SAMPLES} for v in CANDIDATES}, ics)
    dropped: list[str] = []
    out = clean(results, "", dropped)
    out["non_finite_fields"] = dropped
    (OUT / "results.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    finite = [r for r in rows if r["value"] is not None and math.isfinite(float(r["value"]))]
    with (OUT / "trials.jsonl").open("w", encoding="utf-8") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in finite)
    LOG.info("wrote %d trial rows", len(finite))
    return 0


def _row(card_id: str, spec: tuple[str, str, float, str, int], code: str) -> dict[str, Any]:
    sample, metric, value, unit, n = spec
    x = float(value)
    return {
        "candidate_id": card_id,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": x if math.isfinite(x) else None,
        "unit": unit,
        "n_obs": int(n),
        "cost_id": "desk-v1",
        "code": code,
        "status": "ok",
        "note": f"K1 {sample}",
    }


if __name__ == "__main__":
    raise SystemExit(main())
