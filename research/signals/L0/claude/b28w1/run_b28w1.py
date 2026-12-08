# ruff: noqa: E501
"""L0 batch 28 W1 NOISE-1: the noise budget of the FedInvest survey (development 2018-2020 only).

Binding card: ``research/signals/L0/batch_2026-12-08_b28_noise.md`` (W1, items 1-4). Diagnostic,
no L0 verdict. Run id ``claude-r0-20261208``, cost ``desk-v1``.

Rulings, written 2026-12-08 12:20 New York before any number below was computed
-------------------------------------------------------------------------------
1. Window and readers. Development 2018-01-02..2020-12-31 only, through ``ustalpha.cashrv``
   readers (each guards its dates). No 2021+ row is read. Nothing is written outside this folder.
2. Universe. The batch 18b survey universe (``curve.survey_universe``): nominal fixed-coupon
   non-callable notes and bonds, 1.5-30 years, the on-the-run, when-issued and first off-the-run
   issues excluded, hedge sectors ZT, ZF, ZN, TN, ZB, UB by remaining maturity. "With stale filter"
   drops the 18b stale flags (buy_px unchanged while the sector future moved 2 bp or more between
   11:30 marks); "without" keeps them. Every item is reported both ways; item 3 and 4 use the
   filtered universe (as 18b did) as primary.
3. Item 1 (two prices, one bond, one day). Cash move = EOD yield minus BUY yield of the same CUSIP
   and day, both at the same settlement date (``audit.execution_quotes``), in bp. Futures move =
   same-contract 15:30 close minus 11:30 close (``cashrv.marks.read_futures_marks``, the screen
   harness held-contract marks), converted to yield bp with the basis-table front-contract
   ``futures_dv01_usd`` (CTD DV01 / conversion factor) of the 11:30 snapshot. A root-day is dropped
   if the two marks are not the same instrument or the basis DV01 is missing. Matching duration =
   linear interpolation of the futures yield moves in CTD remaining maturity (basis-table CTD on
   that day), flat outside the end CTDs. Three disagreement measures per bond-day:
   A (card): cash move minus the interpolated move of ZT, ZF, ZN, UB;
   B: the same with all six roots (ZT, ZF, ZN, TN, ZB, UB);
   C: A minus the same-day mean of A in the bond's sector, scaled by sqrt(n/(n-1)), n >= 3 bonds
   (removes common curve and cash-futures basis moves that the curve fit would absorb anyway).
   Early-close days are excluded (the cash close is before 15:30). If the two snapshot errors are
   independent with equal variance s^2, Var(disagreement) = 2 s^2 + Var(true idiosyncratic
   11:30-15:30 move), so s <= sd / sqrt(2): an upper bound per snapshot. Reported: sd, robust sd
   (1.4826 x MAD), the two bounds, p95 of |x|, by sector x year, sector, year and all, plus
   March-April 2020 and 2020 without it.
4. Item 2 (bounce-back). Residual r = 18b NSS dirty-price fit residual in yield bp
   (``curve.fit_surveys`` on the 11:30 buy_px; positive = cheap). Daily change dr_t = r_t - r_(t-1)
   on adjacent survey sessions with the bond eligible on both. Pooled first-order autocorrelation
   rho1 of (dr_t, dr_(t-1)) by sector x year, sector, year, all; pairs assigned to the sector and
   year of t. If r = m + e with m a random walk and e white noise of variance s^2, rho1 = -s^2 /
   Var(dr), so the noise share of Var(dr) = -2 rho1 (clipped to [0, 1]) and s^2 = -Cov1. If m mean-
   reverts, part of the negative rho1 is mispricing, so -2 rho1 is an upper bound on the noise share.
   Variants: without tau-pair changes at t or t-1; pairs with |dr| <= 10 bp only. Cross-check: a
   pooled AR(1)-plus-white-noise model on within-CUSIP demeaned residual levels (gamma_k pooled
   autocovariances; phi = gamma2/gamma1, sigma_m^2 = gamma1^2/gamma2, s^2 = gamma0 - sigma_m^2),
   by sector; the in-sample CUSIP mean makes this a descriptive check only.
5. Item 3 (split of the CRES-1 reversion). Selection S = the CRES-1 signal without the holding rule:
   each survey day that is not an early close, in each hedge sector, the eligible bond with the
   largest s >= 2.0 (ties by CUSIP). Path r_b(h), h = 0..20, buy residual of the same CUSIP h survey
   sessions later (observed means and counts, as 18b). d0 = r_b(0) minus the bond's mean residual
   over the prior 60 sessions (40 minimum), the excess the selection picked. Noise part of the
   decay, two estimates: (a) model: lambda x d0 with lambda = s^2_bounce / Var(d) per sector (all
   years, filtered universe), Var(d) the pooled variance of the same 60-session deviation over all
   bond-days; white noise is gone at h = 1, so this part is constant for h >= 1; (b) direct: the
   intraday move of the selected bond against its sector, -mean C on day 0 (an upper bound if part
   of the intraday move is true reversion; a lower bound if the EOD price inherits the 11:30 error).
   The EOD residual r_e(h) = r_b(h) + C(h). The reversion a 15:30 EOD-entry book captures over H
   sessions is AE(H) = mean[r_e(0) - r_e(H)] on paired observations; mispricing part over the
   10-session hold = D10 - noise part, D10 = paired mean r_b(0) - r_b(10). All in bp.
6. Item 4 (what would be needed). Arithmetic, not a backtest. Per trade 3k DV01 per bond, hold
   H = 10. Round trip from ``ustalpha.eval.desk_cost`` through ``pnl.OrderCosts`` (no parameter is
   printed): futures hedge = cash order + bucket-future order, twice; cash hedge = cash order + two
   half-size cash orders of the same bucket, twice (single full-size cash leg if a half order is
   outside the fitted range). Daily risk per open position (true, noise removed): futures hedge =
   Var(daily EOD cash yield change minus daily 15:30 bucket-future yield change) - 2 s^2_bounce;
   curve hedge (the fitted curve as the hedge) = Var(dr) - 2 s^2_bounce; S-mix weighted. Book: N new
   trades a day (N = 5, 20, 50), N x H open positions, independent: daily mean = N (M - RT), daily
   sd = sqrt(N H) sigma_d, annual Sharpe = mean/sd x sqrt(252), t = mean/sd x sqrt(sessions in
   development), USD/day = 3,000 x daily mean bp. Edge M, three cases: (i) AE(10), the EOD-entry
   capture with today's data; (ii) the mispricing part D10 - noise(model), what a clean price at the
   11:30 signal time would capture; (iii) (ii) / sqrt(1 - lambda_S), the larger mispricing a
   noise-free signal would select at the same trade count (Gaussian selection, lambda_S = noise
   part / mean d0). Also the edge M needed for annual Sharpe 2. Other holds (1, 2, 5, 20) are
   reported as post-hoc information only.
7. Aggregates only; no raw prices or per-CUSIP levels; no cost parameters. At most two figures.
"""

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.cashrv import audit, curve, dated, marks, pnl, windows
from ustalpha.data import basis
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
CARD: Final = "NOISE-1/W1"
CARD_ROOTS: Final = ("ZT", "ZF", "ZN", "UB")
ALL_ROOTS: Final = curve.HEDGE_ROOTS
SPRING: Final = (date(2020, 3, 1), date(2020, 4, 30))
HORIZONS: Final = tuple(range(21))
HOLDS: Final = (1, 2, 5, 10, 20)
BOOK_N: Final = (5, 20, 50)
HOLD: Final = 10
USD_PER_BP: Final = 1000 * desk_cost.DECISION_K
COLORS: Final = ("#257de0", "#f47230", "#00b894")
INK: Final = "#191919"
INK2: Final = "#666666"


class Recorder:
    """Collect results and non-null trial rows."""

    def __init__(self, code: str) -> None:
        self.code = code
        self.results: dict[str, Any] = {}
        self.trials: list[dict[str, Any]] = []

    def record(
        self, group: str, metric: str, value: float, *, n_obs: int, unit: str, note: str
    ) -> None:
        """Append one finite trial row."""
        if value is None or not math.isfinite(float(value)):
            return
        self.trials.append(
            {
                "candidate_id": f"{CARD}/{group}",
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "cost_id": COST_ID,
                "code": self.code,
                "note": note,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "status": "ok",
            }
        )

    def save(self) -> None:
        """Write results.json and trials.jsonl."""
        head = {"run_id": RUN_ID, "cost_id": COST_ID, "sample": SAMPLE, "code": self.code}
        (OUT / "results.json").write_text(
            json.dumps(_clean(head | self.results), indent=2, allow_nan=False) + "\n"
        )
        (OUT / "trials.jsonl").write_text(
            "".join(json.dumps(row, allow_nan=False) + "\n" for row in self.trials)
        )


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_clean(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, float | np.floating):
        return float(value) if math.isfinite(float(value)) else None
    return value


# ----------------------------------------------------------------------------- item 1


def intraday_futures(
    morning: dict[str, pd.DataFrame], afternoon: dict[str, pd.DataFrame], rows: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Same-contract 11:30 to 15:30 futures yield moves (bp) and CTD remaining years per root-day."""
    rows = rows.assign(session_date=pd.DatetimeIndex(rows["session_date"]).date)
    ctd = rows.loc[
        rows["cusip"].eq(rows["ctd_cusip"]),
        ["root", "session_date", "symbol", "maturity", "futures_dv01_usd"],
    ].drop_duplicates(["root", "session_date", "symbol"])
    frames, checks = [], {}
    for root in ALL_ROOTS:
        am = morning[root][["instrument_id", "symbol", "mark_px", "dv01_bp"]]
        pm = afternoon[root][["instrument_id", "mark_px"]]
        both = am.merge(pm, left_index=True, right_index=True, suffixes=("", "_pm"))
        same = both["instrument_id"].eq(both["instrument_id_pm"])
        both = both.loc[same].rename_axis("session_date").reset_index()
        both = both.merge(
            ctd.loc[ctd["root"].eq(root)].drop(columns="root"),
            on=["session_date", "symbol"],
            how="inner",
            validate="one_to_one",
        )
        price_bp = both["futures_dv01_usd"] / basis.CONTRACT_FACE_USD[root] * 1e4
        ratio = price_bp / both["dv01_bp"]
        checks[root] = {
            "days_both_marks": len(same),
            "days_same_contract": int(same.sum()),
            "days_with_basis_dv01": int(price_bp.notna().sum()),
            "dv01_ratio_basis_to_harness_p50": float(ratio.median()),
            "dv01_ratio_p05": float(ratio.quantile(0.05)),
            "dv01_ratio_p95": float(ratio.quantile(0.95)),
        }
        frames.append(
            pd.DataFrame(
                {
                    "date": both["session_date"],
                    "root": root,
                    "dy_bp": -100 * (both["mark_px_pm"] - both["mark_px"]) / price_bp,
                    "ctd_years": curve.remaining_years(both["maturity"], both["session_date"]),
                }
            ).dropna()
        )
    return pd.concat(frames, ignore_index=True), checks


def interpolate_moves(bonds: pd.DataFrame, fut: pd.DataFrame, roots: tuple[str, ...]) -> pd.Series:
    """Futures yield move at each bond's remaining maturity; NaN unless every root is marked."""
    out = pd.Series(np.nan, index=bonds.index)
    use = fut.loc[fut["root"].isin(roots)]
    by_day = {day: grp.sort_values("ctd_years") for day, grp in use.groupby("date")}
    for day, idx in bonds.groupby("date").groups.items():
        grp = by_day.get(day)
        if grp is None or len(grp) != len(roots):
            continue
        years = bonds.loc[idx, "maturity_years"].to_numpy(dtype=float)
        out.loc[idx] = np.interp(
            years, grp["ctd_years"].to_numpy(dtype=float), grp["dy_bp"].to_numpy(dtype=float)
        )
    return out


def disagreements(quotes: pd.DataFrame, fut: pd.DataFrame, *, filtered: bool) -> pd.DataFrame:
    """Measures A, B and C per eligible bond-day (bp)."""
    rows = quotes.loc[~quotes["stale"]] if filtered else quotes
    rows = rows.loc[~rows["date"].isin(windows.EARLY_CLOSES)]
    cash_move = 100 * (rows["eod_yield_pct"] - rows["buy_yield_pct"])
    out = rows[["date", "cusip", "root", "cash_bucket"]].assign(
        cash_bp=cash_move,
        a_bp=cash_move - interpolate_moves(rows, fut, CARD_ROOTS),
        b_bp=cash_move - interpolate_moves(rows, fut, ALL_ROOTS),
    )
    out = out.loc[out["a_bp"].notna()].copy()
    grp = out.groupby(["date", "root"])["a_bp"]
    n = grp.transform("count")
    scale = np.sqrt(n / (n - 1).where(n > 2))
    out["c_bp"] = (out["a_bp"] - grp.transform("mean")) * scale
    out["year"] = pd.DatetimeIndex(out["date"]).year
    return out


def spread_stats(values: pd.Series) -> dict[str, float]:
    """Sd, robust sd, per-snapshot noise bounds and tail of one disagreement sample."""
    x = values.dropna().to_numpy(dtype=float)
    if len(x) < 20:
        return {"n": len(x)}
    sd = float(x.std(ddof=1))
    rsd = float(1.4826 * np.median(np.abs(x - np.median(x))))
    return {
        "n": len(x),
        "mean": float(x.mean()),
        "sd": sd,
        "robust_sd": rsd,
        "noise_bound_sd": sd / math.sqrt(2),
        "noise_bound_robust": rsd / math.sqrt(2),
        "p95_abs": float(np.quantile(np.abs(x), 0.95)),
    }


def _periods(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    day = pd.DatetimeIndex(frame["date"])
    spring = (day >= pd.Timestamp(SPRING[0])) & (day <= pd.Timestamp(SPRING[1]))
    return {
        "2020_mar_apr": frame.loc[spring],
        "2020_ex_mar_apr": frame.loc[(day.year == 2020) & ~spring],
    }


def item1_tables(frame: pd.DataFrame) -> dict[str, Any]:
    """Noise bounds by sector x year, sector, year, all and spring 2020."""
    table: dict[str, Any] = {}
    for col in ("a_bp", "b_bp", "c_bp"):
        block: dict[str, Any] = {"all": spread_stats(frame[col])}
        block["by_sector_year"] = {
            f"{root} {year}": spread_stats(grp[col])
            for (root, year), grp in frame.groupby(["root", "year"])
        }
        block["by_sector"] = {root: spread_stats(grp[col]) for root, grp in frame.groupby("root")}
        block["by_year"] = {str(y): spread_stats(grp[col]) for y, grp in frame.groupby("year")}
        block["periods"] = {k: spread_stats(v[col]) for k, v in _periods(frame).items()}
        table[col.removesuffix("_bp")] = block
    return table


# ----------------------------------------------------------------------------- item 2


def wide_residuals(panel: pd.DataFrame, sessions: tuple[date, ...]) -> pd.DataFrame:
    """Survey residuals (bp) as sessions x CUSIP."""
    return panel.pivot_table(
        index="date", columns="cusip", values="residual_bp", aggfunc="first"
    ).reindex(pd.Index(sessions, name="date"))


def wide_roots(panel: pd.DataFrame, sessions: tuple[date, ...]) -> pd.DataFrame:
    """Hedge sector of each eligible bond-day as sessions x CUSIP."""
    return panel.pivot_table(index="date", columns="cusip", values="root", aggfunc="first").reindex(
        pd.Index(sessions, name="date")
    )


def to_long(**wides: pd.DataFrame) -> pd.DataFrame:
    """Same-shaped sessions x CUSIP tables as one long frame indexed by (date, cusip)."""
    first = next(iter(wides.values()))
    index = pd.MultiIndex.from_product([first.index, first.columns], names=["date", "cusip"])
    return pd.DataFrame(
        {
            name: wide.reindex(index=first.index, columns=first.columns).to_numpy().ravel()
            for name, wide in wides.items()
        },
        index=index,
    )


def change_pairs(wide: pd.DataFrame, roots: pd.DataFrame, tau_change: pd.Series) -> pd.DataFrame:
    """Adjacent pairs (dr_t, dr_(t-1)) with sector, year and tau-change flag."""
    dr = wide.diff()
    long = to_long(x=dr, y=dr.shift(1), root=roots).dropna()
    days = long.index.get_level_values("date")
    flag = tau_change.reindex(days).fillna(True).to_numpy(dtype=bool)
    prior = tau_change.shift(1).reindex(days).fillna(True).to_numpy(dtype=bool)
    return pd.DataFrame(
        {
            "x": long["x"].to_numpy(dtype=float),
            "y": long["y"].to_numpy(dtype=float),
            "root": long["root"].to_numpy(dtype=str),
            "year": pd.DatetimeIndex(days).year,
            "tau_change": flag | prior,
        }
    )


def bounce(pairs: pd.DataFrame) -> dict[str, float]:
    """Pooled rho1, Cov1, Var(dr), noise share and implied noise sd."""
    if len(pairs) < 50:
        return {"n": len(pairs)}
    x, y = pairs["x"].to_numpy(dtype=float), pairs["y"].to_numpy(dtype=float)
    cov1 = float(np.mean((x - x.mean()) * (y - y.mean())))
    var = float(np.var(np.concatenate([x, y]), ddof=1))
    rho = float(np.corrcoef(x, y)[0, 1])
    return {
        "n": len(pairs),
        "rho1": rho,
        "var_dr": var,
        "sd_dr": math.sqrt(var),
        "cov1": cov1,
        "noise_share": min(1.0, max(0.0, -2 * rho)),
        "noise_sd_bounce": math.sqrt(max(0.0, -cov1)),
        "true_daily_sd": math.sqrt(max(0.0, var + 2 * cov1)),
    }


def item2_tables(pairs: pd.DataFrame) -> dict[str, Any]:
    """Bounce-back by sector x year, sector, year, all, and the two variants."""
    variants = {
        "all_pairs": pairs,
        "no_tau_change": pairs.loc[~pairs["tau_change"]],
        "abs_dr_le_10": pairs.loc[pairs["x"].abs().le(10) & pairs["y"].abs().le(10)],
    }
    out: dict[str, Any] = {}
    for name, frame in variants.items():
        out[name] = {
            "all": bounce(frame),
            "by_sector_year": {
                f"{r} {y}": bounce(g) for (r, y), g in frame.groupby(["root", "year"])
            },
            "by_sector": {r: bounce(g) for r, g in frame.groupby("root")},
            "by_year": {str(y): bounce(g) for y, g in frame.groupby("year")},
        }
    return out


def level_ar(wide: pd.DataFrame, roots: pd.DataFrame) -> dict[str, Any]:
    """AR(1)-plus-white-noise fit to within-CUSIP demeaned residual levels, by sector."""
    x = wide - wide.mean()
    lag1, lag2 = x.shift(1), x.shift(2)
    long = to_long(x=x, l1=lag1, l2=lag2, root=roots).dropna(subset=["x", "root"])

    def fit(frame: pd.DataFrame) -> dict[str, float]:
        g0 = float(np.mean(frame["x"] ** 2))
        one = frame.dropna(subset=["l1"])
        two = frame.dropna(subset=["l2"])
        g1 = float(np.mean(one["x"] * one["l1"]))
        g2 = float(np.mean(two["x"] * two["l2"]))
        if not (g1 > 0 and g2 > 0):
            return {"n": len(frame), "gamma0": g0, "gamma1": g1, "gamma2": g2}
        phi = g2 / g1
        sm2 = g1 * g1 / g2
        return {
            "n": len(frame),
            "gamma0": g0,
            "phi": phi,
            "half_life_sessions": math.log(0.5) / math.log(phi) if 0 < phi < 1 else math.inf,
            "mispricing_sd": math.sqrt(sm2),
            "noise_sd_ar": math.sqrt(max(0.0, g0 - sm2)),
            "noise_share_of_level_var": max(0.0, g0 - sm2) / g0,
        }

    return {"all": fit(long), "by_sector": {r: fit(g) for r, g in long.groupby("root")}}


# ----------------------------------------------------------------------------- item 3


def deviations(wide: pd.DataFrame) -> pd.DataFrame:
    """Residual minus the bond's mean over the prior 60 sessions (40 minimum)."""
    return wide - wide.shift(1).rolling(60, min_periods=40).mean()


def select_entries(panel: pd.DataFrame) -> pd.DataFrame:
    """CRES-1 signal without the holding rule: top s >= 2 per sector-day, no early closes."""
    rows = panel.loc[panel["s"].ge(2.0) & ~panel["date"].isin(windows.EARLY_CLOSES)]
    rows = rows.sort_values(["date", "root", "s", "cusip"], ascending=[True, True, False, True])
    return rows.drop_duplicates(["date", "root"])[
        ["date", "cusip", "root", "cash_bucket", "s"]
    ].reset_index(drop=True)


def lookup(wide: pd.DataFrame, pos: np.ndarray, cusips: np.ndarray) -> np.ndarray:
    """Values of a sessions x CUSIP table at integer session positions (NaN out of range)."""
    out = np.full(len(pos), np.nan)
    cols = wide.columns.get_indexer(cusips)
    ok = (pos < len(wide)) & (cols >= 0)
    out[ok] = wide.to_numpy(dtype=float)[pos[ok], cols[ok]]
    return out


def paired_mean(a: np.ndarray, b: np.ndarray) -> tuple[float, float, int]:
    """Mean and standard error of a - b over rows where both are finite."""
    ok = np.isfinite(a) & np.isfinite(b)
    d = a[ok] - b[ok]
    if len(d) < 3:
        return math.nan, math.nan, len(d)
    return float(d.mean()), float(d.std(ddof=1) / math.sqrt(len(d))), len(d)


# ----------------------------------------------------------------------------- item 4


def round_trips(entries: pd.DataFrame, costs: pnl.OrderCosts) -> dict[str, float]:
    """Mean desk-v1 round trip per trade at 3k DV01: futures hedge and cash-pair hedge."""
    fut, cash_pair, fallback = [], [], 0
    for row in entries.itertuples(index=False):
        name = f"UST{row.cash_bucket}YR"
        main = costs.per_order_bp(name)
        fut.append(2 * (main + costs.per_order_bp(str(row.root))))
        try:
            half = costs.per_order_bp(name, 0.5)
            cash_pair.append(2 * (main + 2 * 0.5 * half))
        except pnl.SizeOutsideFitError:
            fallback += 1
            cash_pair.append(2 * (main + main))
    return {
        "futures_hedge_rt_bp": float(np.mean(fut)),
        "cash_hedge_rt_bp": float(np.mean(cash_pair)),
        "cash_hedge_single_leg_fallbacks": fallback,
        "trades": len(entries),
    }


def futures_hedged_daily(
    quotes: pd.DataFrame, afternoon: dict[str, pd.DataFrame], sessions: tuple[date, ...]
) -> pd.DataFrame:
    """Daily EOD cash yield change minus the bucket future's 15:30 yield change (bp)."""
    rows = quotes.loc[~quotes["stale"] & ~quotes["date"].isin(windows.EARLY_CLOSES)]
    cal = pd.Index(sessions, name="date")
    eod = rows.pivot_table(index="date", columns="cusip", values="eod_yield_pct").reindex(cal)
    root = rows.pivot_table(index="date", columns="cusip", values="root", aggfunc="first").reindex(
        cal
    )
    dcash = 100 * eod.diff()
    prev_cal = cal.to_series().shift(1)
    fut = {}
    for r, m in afternoon.items():
        adjacent = m.index.to_series().shift(1).reindex(cal).eq(prev_cal)
        dy = -100 * (m["mark_px"] - m["prev_px"]) / m["dv01_bp"].shift(1)
        fut[r] = dy.reindex(cal).where(adjacent)
    futs = pd.DataFrame(fut)
    long = to_long(dcash=dcash, root=root).dropna()
    days = long.index.get_level_values("date")
    dfut = futs.to_numpy(dtype=float)[
        cal.get_indexer(days), futs.columns.get_indexer(long["root"].to_numpy(dtype=str))
    ]
    out = pd.DataFrame(
        {
            "date": days,
            "root": long["root"].to_numpy(dtype=str),
            "hedged": long["dcash"].to_numpy() - dfut,
        }
    )
    return out.dropna()


def average_correlation(frame: pd.DataFrame, column: str) -> dict[str, float]:
    """Average pairwise same-day correlation from the variance of daily cross-sectional means.

    Post-hoc diagnostic (not in the rulings): Var(daily mean of K bonds) = sigma^2 (rho + (1 - rho)
    / K), so rho = (Var(mean) - sigma^2 E[1/K]) / (sigma^2 (1 - E[1/K])). Days with K < 20 dropped.
    """
    grp = frame.groupby("date")[column]
    k = grp.count()
    keep = k.index[k >= 20]
    sub = frame.loc[frame["date"].isin(keep)]
    x = sub[column].to_numpy(dtype=float)
    sigma2 = float(np.var(x, ddof=1))
    means = sub.groupby("date")[column].mean()
    inv_k = float((1 / k.loc[keep]).mean())
    rho = (float(means.var(ddof=1)) - sigma2 * inv_k) / (sigma2 * (1 - inv_k))
    return {"rho": rho, "sigma2": sigma2, "days": len(keep), "obs": len(sub)}


def book(
    m_bp: float,
    rt_bp: float,
    sigma_d: float,
    *,
    n: int,
    hold: int,
    days: int,
    rho: float = 0.0,
) -> dict[str, float]:
    """Book of N new trades a day, each held ``hold`` sessions; rho = average pair correlation."""
    k = n * hold
    mean = n * (m_bp - rt_bp)
    sd = sigma_d * math.sqrt(k + k * (k - 1) * max(rho, 0.0))
    sr_day = mean / sd
    return {
        "N": n,
        "hold": hold,
        "edge_bp": m_bp,
        "round_trip_bp": rt_bp,
        "net_bp_per_trade": m_bp - rt_bp,
        "daily_mean_bp": mean,
        "daily_sd_bp": sd,
        "daily_mean_usd": USD_PER_BP * mean,
        "daily_sd_usd": USD_PER_BP * sd,
        "annual_sharpe": sr_day * math.sqrt(252),
        "t_dev": sr_day * math.sqrt(days),
        "rho": rho,
        "edge_needed_for_sharpe2_bp": rt_bp + 2 / math.sqrt(252) * sd / n,
    }


# ----------------------------------------------------------------------------- figures


def figure_noise(item1: dict[str, Any], item2: dict[str, Any]) -> None:
    """Fig 1: per-snapshot noise bound (C, filtered) by sector and year, with bounce noise sd."""
    fig = Figure(figsize=(8.0, 4.2))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    roots = list(ALL_ROOTS)
    x = np.arange(len(roots))
    width = 0.24
    for k, year in enumerate((2018, 2019, 2020)):
        vals = [
            item1["c"]["by_sector_year"].get(f"{r} {year}", {}).get("noise_bound_robust", np.nan)
            for r in roots
        ]
        ax.bar(
            x + (k - 1) * width,
            vals,
            width * 0.92,
            color=COLORS[k],
            label=f"{year}: bound from 11:30 vs 15:30 (robust)",
        )
    bounce_sd = [
        item2["all_pairs"]["by_sector"].get(r, {}).get("noise_sd_bounce", np.nan) for r in roots
    ]
    ax.plot(
        x,
        bounce_sd,
        "o",
        color=INK,
        markersize=8,
        label="2018-20: residual noise sd from bounce-back (price + curve fit)",
    )
    ax.set_xticks(x, roots)
    ax.set_ylabel("noise sd per survey price, yield bp")
    ax.set_xlabel("hedge sector")
    ax.set_title(
        "Noise per survey price vs noise in the fitted residual (stale filter on)",
        color=INK,
        loc="left",
    )
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "fig1_noise_by_sector_year.png", dpi=150, bbox_inches="tight")


def figure_split(path: list[dict[str, float]], split: dict[str, float]) -> None:
    """Fig 2: CRES-1 selection residual path, EOD entry level and the noise-only level."""
    fig = Figure(figsize=(8.0, 4.2))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    h = np.array([p["h"] for p in path])
    mean = np.array([p["mean_r_bp"] for p in path])
    se = np.array([p["se_bp"] for p in path])
    ax.fill_between(h, mean - 1.96 * se, mean + 1.96 * se, color=COLORS[0], alpha=0.15, linewidth=0)
    ax.plot(h, mean, color=COLORS[0], linewidth=2, label="survey residual r_b(h), selected bonds")
    ax.plot(
        [0],
        [split["r_e0_mean_bp"]],
        "o",
        color=COLORS[1],
        markersize=8,
        label="same-day 15:30 EOD residual r_e(0)",
    )
    ax.axhline(
        split["noise_free_level_bp"],
        color=INK2,
        linestyle="--",
        linewidth=1.5,
        label="r_b(0) minus model noise part",
    )
    ax.axvline(HOLD, color="#bbbbbb", linestyle=":", linewidth=1)
    ax.set_xlabel("survey sessions after selection")
    ax.set_ylabel("residual, yield bp (positive = cheap)")
    ax.set_title("CRES-1 reversion: noise part and mispricing part", color=INK, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5")
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8)
    fig.savefig(OUT / "fig2_cres1_split.png", dpi=150, bbox_inches="tight")


# ----------------------------------------------------------------------------- main


def _record_spread(rec: Recorder, item1: dict[str, Any], label: str) -> None:
    for measure, block in item1.items():
        for scope, stats in [("all", block["all"]), *block["by_sector_year"].items()]:
            for metric in ("sd", "robust_sd", "noise_bound_robust"):
                if metric in stats:
                    rec.record(
                        "intraday_noise",
                        f"{measure}_{metric}",
                        stats[metric],
                        n_obs=stats["n"],
                        unit="bp",
                        note=f"{label}; {scope}",
                    )


def _record_bounce(rec: Recorder, item2: dict[str, Any], label: str) -> None:
    for variant, block in item2.items():
        for scope, stats in [("all", block["all"]), *block["by_sector_year"].items()]:
            for metric, unit in (
                ("rho1", "corr"),
                ("noise_share", "share"),
                ("noise_sd_bounce", "bp"),
            ):
                if metric in stats:
                    rec.record(
                        "bounce",
                        metric,
                        stats[metric],
                        n_obs=stats["n"],
                        unit=unit,
                        note=f"{label}; {variant}; {scope}",
                    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Development inputs shared by the four items."""

    sessions: tuple[date, ...]
    survey: pd.DataFrame
    quotes: pd.DataFrame
    afternoon: dict[str, pd.DataFrame]
    fut: pd.DataFrame


def load_inputs(rec: Recorder) -> Inputs:
    """Read every development input once."""
    prices = windows.read_cash_prices(sample=SAMPLE)
    auctions = windows.read_auction_state(sample=SAMPLE)
    holidays = windows.development_holidays()
    sessions = curve.survey_calendar(prices, sample=SAMPLE)
    morning = marks.read_futures_marks(sample=SAMPLE, morning=True)
    afternoon = marks.read_futures_marks(sample=SAMPLE)
    survey = curve.survey_universe(
        prices, auctions, marks.morning_moves(morning, sessions), holidays, sample=SAMPLE
    )
    fut, fut_checks = intraday_futures(morning, afternoon, dated.read_survey_basis(sample=SAMPLE))
    rec.results["checks"] = {
        "sessions": len(sessions),
        "eligible_bond_days": len(survey),
        "stale_bond_days": int(survey["stale"].sum()),
        "futures_intraday": fut_checks,
    }
    return Inputs(
        sessions=sessions,
        survey=survey,
        quotes=audit.execution_quotes(survey, prices),
        afternoon=afternoon,
        fut=fut,
    )


def run_item1(rec: Recorder, data: Inputs) -> tuple[dict[str, Any], dict[str, pd.DataFrame]]:
    """Item 1, with and without the stale filter."""
    item1, frames = {}, {}
    for label, filt in (("stale_filter_on", True), ("stale_filter_off", False)):
        frame = disagreements(data.quotes, data.fut, filtered=filt)
        frames[label] = frame
        item1[label] = item1_tables(frame)
        _record_spread(rec, item1[label], label)
    rec.results["item1_intraday_disagreement"] = item1
    return item1, frames


def run_item2(
    rec: Recorder, data: Inputs
) -> tuple[dict[str, Any], dict[str, tuple[curve.SurveyFits, pd.DataFrame, pd.DataFrame]]]:
    """Item 2, with and without the stale filter, and the level AR cross-check."""
    item2, ar, fits = {}, {}, {}
    cal = pd.Index(data.sessions, name="date")
    for label, frame in (
        ("stale_filter_on", data.survey),
        ("stale_filter_off", data.survey.assign(stale=False)),
    ):
        fit = curve.fit_surveys(frame, data.sessions, sample=SAMPLE)
        taus = pd.Series({d: (f.tau1, f.tau2) for d, f in fit.fits.items()}).reindex(cal)
        changed = (taus != taus.shift(1)).to_numpy(dtype=bool)
        tau_change = pd.Series(changed, index=cal).iloc[1:]
        wide = wide_residuals(fit.panel, data.sessions)
        roots = wide_roots(fit.panel, data.sessions)
        item2[label] = item2_tables(change_pairs(wide, roots, tau_change))
        ar[label] = level_ar(wide, roots)
        fits[label] = (fit, wide, roots)
        _record_bounce(rec, item2[label], label)
        for scope, stats in [("all", ar[label]["all"]), *ar[label]["by_sector"].items()]:
            for metric in ("phi", "noise_sd_ar", "mispricing_sd"):
                if metric in stats:
                    rec.record(
                        "level_ar",
                        metric,
                        stats[metric],
                        n_obs=stats["n"],
                        unit="bp" if "sd" in metric else "coef",
                        note=f"{label}; {scope}",
                    )
    rec.results["item2_bounce_back"] = item2
    rec.results["item2_level_ar_crosscheck"] = ar
    return item2, fits


@dataclass(frozen=True, slots=True, kw_only=True)
class Split:
    """Item 3 outputs used by item 4."""

    entries: pd.DataFrame
    path: list[dict[str, float]]
    split: dict[str, Any]
    s2_bounce: pd.Series
    s2_price: pd.Series
    wide: pd.DataFrame


def _lambdas(
    item1: dict[str, Any], item2: dict[str, Any], dev: pd.DataFrame, roots: pd.DataFrame
) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    bnc = item2["stale_filter_on"]["all_pairs"]["by_sector"]
    dev_long = to_long(d=dev, root=roots).dropna()
    var_d = dev_long.groupby("root")["d"].var()
    s2_bounce = pd.Series({r: bnc[r]["noise_sd_bounce"] ** 2 for r in bnc})
    c_sector = item1["stale_filter_on"]["c"]["by_sector"]
    s2_item1 = pd.Series({r: c_sector[r]["noise_bound_robust"] ** 2 for r in bnc})
    lam = (s2_bounce / var_d).clip(upper=1.0)
    lam1 = (s2_item1 / var_d).clip(upper=1.0)
    return lam, lam1, var_d, s2_bounce


def _lambda_no_tau(item2: dict[str, Any], var_d: pd.Series) -> pd.Series:
    """Noise share of the 60-session deviation using the bounce without tau-pair changes."""
    bnc = item2["stale_filter_on"]["no_tau_change"]["by_sector"]
    s2 = pd.Series({r: bnc[r]["noise_sd_bounce"] ** 2 for r in bnc})
    return (s2 / var_d).clip(upper=1.0)


def run_item3(
    rec: Recorder,
    data: Inputs,
    item1: dict[str, Any],
    item2: dict[str, Any],
    fitted: tuple[tuple[curve.SurveyFits, pd.DataFrame, pd.DataFrame], pd.DataFrame],
) -> Split:
    """Item 3 on the filtered universe (as 18b)."""
    (fit, wide, roots), filt = fitted
    entries = select_entries(fit.panel)
    cal = pd.Index(data.sessions, name="date")
    pos = cal.get_indexer(entries["date"])
    cus = entries["cusip"].to_numpy(dtype=str)
    dev = deviations(wide)
    d0 = lookup(dev, pos, cus)
    r_b = {h: lookup(wide, pos + h, cus) for h in HORIZONS}
    c_wide = filt.pivot_table(index="date", columns="cusip", values="c_bp").reindex(cal)
    a_wide = filt.pivot_table(index="date", columns="cusip", values="a_bp").reindex(cal)
    c_at = {h: lookup(c_wide, pos + h, cus) for h in (0, *HOLDS)}
    a0 = lookup(a_wide, pos, cus)
    lam, lam1, var_d, s2_bounce = _lambdas(item1, item2, dev, roots)
    lam_e = entries["root"].map(lam).to_numpy(dtype=float)
    lam1_e = entries["root"].map(lam1).to_numpy(dtype=float)
    lam_nt = _lambda_no_tau(item2, var_d)
    lam_nt_e = entries["root"].map(lam_nt).to_numpy(dtype=float)
    path = [
        {
            "h": h,
            "n": int(np.isfinite(r_b[h]).sum()),
            "mean_r_bp": float(np.nanmean(r_b[h])),
            "se_bp": float(np.nanstd(r_b[h], ddof=1) / math.sqrt(np.isfinite(r_b[h]).sum())),
        }
        for h in HORIZONS
    ]
    d10, d10_se, d10_n = paired_mean(r_b[0], r_b[HOLD])
    ok_d = np.isfinite(d0) & np.isfinite(r_b[0])
    noise_model = float(np.nanmean(np.where(ok_d, lam_e * d0, np.nan)))
    noise_no_tau = float(np.nanmean(np.where(ok_d, lam_nt_e * d0, np.nan)))
    fit_part = noise_model - noise_no_tau
    taus = pd.Series({d: (f.tau1, f.tau2) for d, f in fit.fits.items()}).reindex(cal)
    tau_changed = (taus != taus.shift(1)).to_numpy(dtype=bool)[1:]
    entry_change = np.r_[False, tau_changed][pos]
    mean_d0 = float(np.nanmean(np.where(ok_d, d0, np.nan)))
    intraday_c = -float(np.nanmean(c_at[0]))
    r_e = {h: r_b[h] + c_at[h] for h in (0, *HOLDS)}
    ae = {}
    for hh in HOLDS:
        m, se, n = paired_mean(r_e[0], r_e[hh])
        m2, se2, n2 = paired_mean(r_e[0], r_b[hh])
        ae[str(hh)] = {
            "eod_to_eod_bp": m,
            "se_bp": se,
            "n": n,
            "eod_to_survey_bp": m2,
            "se2_bp": se2,
            "n2": n2,
        }
    split = {
        "trades": len(entries),
        "mean_s": float(entries["s"].mean()),
        "r_b0_mean_bp": path[0]["mean_r_bp"],
        "mean_d0_bp": mean_d0,
        "D10_paired_bp": d10,
        "D10_se_bp": d10_se,
        "D10_n": d10_n,
        "D1_paired_bp": paired_mean(r_b[0], r_b[1])[0],
        "noise_part_model_bp": noise_model,
        "noise_part_item1_bound_bp": float(np.nanmean(np.where(ok_d, lam1_e * d0, np.nan))),
        "noise_part_intraday_C_bp": intraday_c,
        "noise_part_intraday_C_se_bp": float(
            np.nanstd(c_at[0], ddof=1) / math.sqrt(np.isfinite(c_at[0]).sum())
        ),
        "intraday_C_n": int(np.isfinite(c_at[0]).sum()),
        "intraday_A_bp": -float(np.nanmean(a0)),
        "lambda_S": noise_model / mean_d0,
        "lambda_by_sector": lam.to_dict(),
        "lambda_item1_by_sector": lam1.to_dict(),
        "var_dev60_by_sector": var_d.to_dict(),
        "mispricing_part_model_bp": d10 - noise_model,
        "mispricing_part_intraday_bp": d10 - intraday_c,
        "r_e0_mean_bp": float(np.nanmean(r_e[0])),
        "noise_free_level_bp": path[0]["mean_r_bp"] - noise_model,
        "eod_entry_capture": ae,
        "posthoc": {
            "noise_part_model_no_tau_bp": noise_no_tau,
            "fit_switch_part_bp": fit_part,
            "lambda_no_tau_by_sector": lam_nt.to_dict(),
            "mean_C_by_h_bp": {str(h): float(np.nanmean(c_at[h])) for h in (0, *HOLDS)},
            "tau_change_session_share": float(tau_changed.mean()),
            "entry_on_tau_change_share": float(entry_change.mean()),
            "D1_entry_tau_change_bp": paired_mean(r_b[0][entry_change], r_b[1][entry_change])[0],
            "D1_entry_no_tau_change_bp": paired_mean(r_b[0][~entry_change], r_b[1][~entry_change])[
                0
            ],
            "D10_entry_no_tau_change_bp": paired_mean(
                r_b[0][~entry_change], r_b[HOLD][~entry_change]
            )[0],
            "eod_capture_H10_minus_fit_part_bp": ae[str(HOLD)]["eod_to_eod_bp"] - fit_part,
            "price_noise_part_direct_bp": float(np.nanmean([np.nanmean(c_at[h]) for h in HOLDS]))
            - float(np.nanmean(c_at[0])),
            "bonds_per_day_s_ge_2": float(
                fit.panel.loc[fit.panel["s"].ge(2.0)]
                .groupby("date")
                .size()
                .reindex(cal)
                .fillna(0)
                .mean()
            ),
            "bonds_per_day_s_ge_1_5": float(
                fit.panel.loc[fit.panel["s"].ge(1.5)]
                .groupby("date")
                .size()
                .reindex(cal)
                .fillna(0)
                .mean()
            ),
        },
    }
    rec.results["item3_split"] = {"path": path, "split": split}
    for key in (
        "D10_paired_bp",
        "D1_paired_bp",
        "noise_part_model_bp",
        "noise_part_item1_bound_bp",
        "noise_part_intraday_C_bp",
        "mispricing_part_model_bp",
        "mispricing_part_intraday_bp",
        "mean_d0_bp",
        "lambda_S",
    ):
        rec.record(
            "split",
            key.removesuffix("_bp"),
            split[key],
            n_obs=len(entries),
            unit="share" if key == "lambda_S" else "bp",
            note="filtered universe; CRES-1 top s>=2 per sector-day",
        )
    for hh, v in ae.items():
        rec.record(
            "split",
            f"eod_capture_H{hh}",
            v["eod_to_eod_bp"],
            n_obs=v["n"],
            unit="bp",
            note="r_e(0) - r_e(H)",
        )
    c_sector = item1["stale_filter_on"]["c"]["by_sector"]
    s2_price = pd.Series({r: c_sector[r]["noise_bound_robust"] ** 2 for r in c_sector})
    for key, value in split["posthoc"].items():
        if isinstance(value, float):
            rec.record(
                "split_posthoc",
                key.removesuffix("_bp"),
                value,
                n_obs=len(entries),
                unit="share" if "share" in key else "bp",
                note="post-hoc diagnostic, not in the rulings",
            )
    return Split(
        entries=entries,
        path=path,
        split=split,
        s2_bounce=s2_bounce,
        s2_price=s2_price,
        wide=wide,
    )


def run_item4(rec: Recorder, data: Inputs, item2: dict[str, Any], res: Split) -> None:
    """Item 4 arithmetic."""
    entries, ae = res.entries, res.split["eod_entry_capture"]
    rts = round_trips(entries, pnl.OrderCosts(models=desk_cost.load()))
    hedged = futures_hedged_daily(data.quotes, data.afternoon, data.sessions)
    var_fut = hedged.groupby("root")["hedged"].var()
    bnc = item2["stale_filter_on"]["all_pairs"]["by_sector"]
    var_curve = pd.Series({r: bnc[r]["var_dr"] for r in bnc})
    true_fut = (var_fut - 2 * res.s2_price).clip(lower=0)
    true_curve = (var_curve - 2 * res.s2_bounce).clip(lower=0)
    sig_fut = math.sqrt(float(entries["root"].map(true_fut).mean()))
    sig_curve = math.sqrt(float(entries["root"].map(true_curve).mean()))
    mis = res.split["mispricing_part_model_bp"]
    dr_long = to_long(dr=res.wide.diff()).dropna().reset_index()
    rho = {
        "futures_hedge": average_correlation(hedged, "hedged"),
        "curve_hedge": average_correlation(dr_long, "dr"),
    }
    edges = {
        "eod_entry_today": ae[str(HOLD)]["eod_to_eod_bp"],
        "eod_entry_minus_fit_noise": res.split["posthoc"]["eod_capture_H10_minus_fit_part_bp"],
        "mispricing_at_signal": mis,
        "noise_free_selection": mis / math.sqrt(max(1e-9, 1 - res.split["lambda_S"])),
    }
    hedges = {
        "futures_hedge": (rts["futures_hedge_rt_bp"], sig_fut),
        "curve_hedge": (rts["cash_hedge_rt_bp"], sig_curve),
    }
    days = len(data.sessions)
    table = []
    for edge_name, m in edges.items():
        for hedge_name, (rt, sig) in hedges.items():
            for n in BOOK_N:
                for dep, r in (("independent", 0.0), ("correlated", rho[hedge_name]["rho"])):
                    row = {"edge": edge_name, "hedge": hedge_name, "dependence": dep} | book(
                        m, rt, sig, n=n, hold=HOLD, days=days, rho=r
                    )
                    table.append(row)
                    for metric, unit in (("annual_sharpe", "annual"), ("daily_mean_usd", "usd")):
                        rec.record(
                            "needed",
                            f"{metric}_{edge_name}_{hedge_name}_{dep}_N{n}",
                            row[metric],
                            n_obs=len(entries),
                            unit=unit,
                            note=f"arithmetic; {dep} positions (correlated is post-hoc); 3k DV01 per bond; H=10",
                        )
    posthoc = [
        {"edge": f"eod_entry_today_H{hh}", "hedge": hedge_name}
        | book(ae[str(hh)]["eod_to_eod_bp"], rt, sig, n=20, hold=hh, days=days)
        for hh in HOLDS
        for hedge_name, (rt, sig) in hedges.items()
    ]
    rec.results["item4_needed"] = {
        "round_trips": rts,
        "sigma_daily_true_bp": {
            "futures_hedge": sig_fut,
            "curve_hedge": sig_curve,
            "futures_hedge_observed": math.sqrt(float(entries["root"].map(var_fut).mean())),
            "curve_hedge_observed": math.sqrt(float(entries["root"].map(var_curve).mean())),
        },
        "sigma_by_sector_var": {
            "futures_hedge_observed": var_fut.to_dict(),
            "futures_hedge_true": true_fut.to_dict(),
            "curve_true": true_curve.to_dict(),
        },
        "futures_hedged_daily_obs": len(hedged),
        "average_pair_correlation_posthoc": rho,
        "edges_bp": edges,
        "table_H10": table,
        "posthoc_holds_N20": posthoc,
    }
    for key, value in rts.items():
        rec.record(
            "needed",
            key,
            value,
            n_obs=len(entries),
            unit="bp" if key.endswith("_bp") else "count",
            note="desk-v1 at 3k DV01, S mix",
        )
    for key, value in (
        ("sigma_daily_futures_hedge", sig_fut),
        ("sigma_daily_curve_hedge", sig_curve),
    ):
        rec.record("needed", key, value, n_obs=len(entries), unit="bp", note="noise removed")


def main() -> int:
    """Run W1 items 1-4 on development data."""
    rec = Recorder(hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    data = load_inputs(rec)
    item1, frames = run_item1(rec, data)
    item2, fits = run_item2(rec, data)
    res = run_item3(rec, data, item1, item2, (fits["stale_filter_on"], frames["stale_filter_on"]))
    run_item4(rec, data, item2, res)
    figure_noise(item1["stale_filter_on"], item2["stale_filter_on"])
    figure_split(res.path, res.split)
    rec.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
