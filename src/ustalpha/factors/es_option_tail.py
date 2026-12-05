"""Settlement-implied tail measures for E-mini S&P 500 futures options."""

from dataclasses import dataclass
from math import isfinite, sqrt

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

from ustalpha.data.reference import ACTUAL, FINAL
from ustalpha.factors.option_early_exercise import american_futures_early_exercise_premium
from ustalpha.factors.option_iv import (
    ACT_DAYS_PER_YEAR,
    ACTUAL_FLAG_START,
    black76_implied_volatility,
    constant_maturity_iv,
)

# CME ES option listings and Rulebook ch. 358A, checked 2026-12-04.
OPTION_PATTERN = r"ES[FGHJKMNQUVXZ][0-9]{1,2}\s+[CP][0-9]+(?:\.[0-9]+)?"
FUTURE_PATTERN = r"ES[HMUZ][0-9]{1,2}"
# TAIL-1 pre-registration, Amendment 1 (2026-12-04).
MIN_DAYS, MAX_DAYS, TARGET_DAYS = 8, 100, 30
TAIL_SIGMAS = 3.0
MIN_TAIL_STRIKES = 5
STALE_SESSIONS = 5
STALE_FUTURE_RANGE = 0.0025
MIN_PREMIUM_PX = 0.05
PARITY_TOLERANCE_PX = 0.50

CHAIN_KEY = ["trade_date", "option_root", "series", "expiry_at", "underlying", "underlying_id"]
STRIKE_KEY = [*CHAIN_KEY, "strike_px"]
INSTRUMENT_KEY = ["instrument_id", "raw_symbol", *CHAIN_KEY[1:]]
_TENOR = "time_to_expiry_days"
_TENOR_BOUNDS = ("tenor_low_days", "tenor_high_days")
_MONTHLY_MEASURES = ("atm", "ljv", "put25")


@dataclass(frozen=True, slots=True, kw_only=True)
class LeftJumpFit:
    """Expiry-horizon squared log-return variation and number of distinct fit strikes."""

    ljv: float = np.nan
    strikes: int = 0
    used_positions: tuple[int, ...] = ()


def left_jump_variation(
    strike_px: ArrayLike,
    put_px: ArrayLike,
    *,
    future_px: float,
    time_years: float,
    atm_iv_ann: float,
    rate_ann: float,
) -> LeftJumpFit:
    """Estimate expected squared negative log-jumps over one option horizon.

    Args:
        strike_px: Distinct strikes in index points on one expiry and dated future.
        put_px: Quality-screened, discounted put settlements in index points.
        future_px: The matching futures settlement in index points.
        time_years: ACT/365 calendar tenor from the settlement date.
        atm_iv_ann: Decimal Black-76 ATM IV per square-root year.
        rate_ann: Continuously compounded annual decimal discount rate.

    Returns:
        Integrated LJV, the number of tail strikes left after enforcing strictly
        decreasing premiums outward, and the input positions used in a valid fit.
        Missing anchors and invalid fits yield NaN. Uses only the supplied
        settlement snapshot (BTX 3.2-3.4, RR 2-4).
    """
    if not (
        isfinite(future_px)
        and future_px > 0
        and isfinite(time_years)
        and time_years > 0
        and isfinite(atm_iv_ann)
        and atm_iv_ann > 0
        and isfinite(rate_ann)
    ):
        return LeftJumpFit()
    strikes = np.asarray(strike_px, dtype=np.float64)
    prices = np.asarray(put_px, dtype=np.float64)
    if strikes.ndim != 1 or strikes.shape != prices.shape:
        raise ValueError("LJV needs one put price per strike in a single expiry")
    depth = TAIL_SIGMAS * atm_iv_ann * sqrt(time_years)
    eligible = (
        (strikes > 0) & (strikes < future_px * np.exp(-depth)) & np.isfinite(prices) & (prices > 0)
    )
    positions = np.flatnonzero(eligible)
    strikes, prices = strikes[positions], prices[positions]
    if len(np.unique(strikes)) != len(strikes):
        raise ValueError("LJV strikes must be distinct")
    if not len(strikes):
        return LeftJumpFit()
    order = np.argsort(-strikes)
    strikes, prices = strikes[order], prices[order]
    monotone = prices < np.r_[np.inf, np.minimum.accumulate(prices)[:-1]]
    count = int(monotone.sum())
    if count < MIN_TAIL_STRIKES:
        return LeftJumpFit(strikes=count)

    k = np.log(strikes[monotone] / future_px)
    log_put = np.log(prices[monotone])
    alpha = float(np.median(np.diff(log_put) / np.diff(k)) - 1.0)
    if not isfinite(alpha) or alpha <= 0:
        return LeftJumpFit(strikes=count)
    # Median is the minimizer of the paper's absolute-deviation objectives.
    log_phi = (
        float(
            np.median(
                log_put + rate_ann * time_years - np.log(time_years * future_px) - (1.0 + alpha) * k
            )
        )
        + np.log(alpha)
        + np.log1p(alpha)
    )
    x = alpha * depth
    with np.errstate(over="ignore", invalid="ignore"):
        ljv = float(
            np.exp(np.log(time_years) + log_phi - x - 3.0 * np.log(alpha)) * (x * (x + 2.0) + 2.0)
        )
    if not isfinite(ljv) or ljv <= 0:
        return LeftJumpFit(strikes=count)
    used = tuple(map(int, positions[order][monotone]))
    return LeftJumpFit(ljv=ljv, strikes=count, used_positions=used)


def stale_settlements(quotes: pd.DataFrame) -> pd.Series:
    """Flag five consecutive equal daily marks with a material ES settlement range.

    Args:
        quotes: Strike rows in session order with an integer `session_number` from the
            ES calendar. Option and matched futures prices use native index points.

    Returns:
        A bool per strike row. Requires five observations within the same dated
        instrument and underlying and uses only that row and the preceding four sessions.
    """
    grouped = quotes.groupby(INSTRUMENT_KEY, sort=False, dropna=False)
    lag = STALE_SESSIONS - 1
    consecutive = quotes["session_number"].sub(grouped["session_number"].shift(lag)).eq(lag)
    prices, futures = (
        np.column_stack(
            [
                quotes[col].to_numpy(dtype=np.float64),
                *(
                    grouped[col].shift(i).to_numpy(dtype=np.float64)
                    for i in range(1, STALE_SESSIONS)
                ),
            ]
        )
        for col in ("settle_px", "future_settle_px")
    )
    same = np.isfinite(prices).all(axis=1) & (prices == prices[:, :1]).all(axis=1)
    moved = np.ptp(futures, axis=1) >= STALE_FUTURE_RANGE * futures[:, -1]
    return pd.Series(consecutive.to_numpy(dtype=bool) & same & moved, index=quotes.index)


def mark_strikes(quotes: pd.DataFrame) -> pd.DataFrame:
    """Invert Black-76 and flag settlement quality before constructing the surface.

    Args:
        quotes: Unique expiry/strike/side rows with an as-of cutoff `available_at`
            in UTC, received option/futures marks and a known EFFR proxy. Missing
            legs and settlements can be kept as null. Prices are in index points.

    Returns:
        Strike rows ordered by session, with annual decimal `iv_ann`, stale, tick
        floor, put-call parity, theoretical and preliminary flags. Revised marks
        received at or after the cutoff are masked out.
    """
    if quotes.duplicated([*STRIKE_KEY, "side"]).any():
        raise ValueError("ES chains require unique strikes and sides")
    out = quotes.sort_values("session_number", kind="stable").assign(
        settle_px=lambda d: d["settle_px"].where(d["settle_at"].lt(d["available_at"])),
        future_settle_px=lambda d: d["future_settle_px"].where(
            d["future_settle_at"].lt(d["available_at"]) & d["future_settle_px"].gt(0)
        ),
    )
    present = np.isfinite(out["settle_px"].to_numpy(dtype=np.float64))
    priced = (
        present
        & np.isfinite(out["future_settle_px"].to_numpy(dtype=np.float64))
        & np.isfinite(out["rate_ann"].to_numpy(dtype=np.float64))
    )
    valid = out.loc[priced]
    iv = np.full(len(out), np.nan)
    iv[priced] = black76_implied_volatility(
        valid["settle_px"].to_numpy(dtype=np.float64),
        valid["future_settle_px"].to_numpy(dtype=np.float64),
        valid["strike_px"].to_numpy(dtype=np.float64),
        valid["time_years"].to_numpy(dtype=np.float64),
        valid["side"].eq("C").to_numpy(dtype=bool),
        rate=valid["rate_ann"].to_numpy(dtype=np.float64),
    )
    flags = out["settle_flags"].fillna(0).to_numpy(dtype=np.int64)
    modern = pd.to_datetime(out["trade_date"]).ge(pd.Timestamp(ACTUAL_FLAG_START))
    pairs = out.pivot_table(
        index=STRIKE_KEY,
        columns="side",
        values="settle_px",
        aggfunc="first",
    ).reindex(columns=["C", "P"])
    parity = (pairs["C"] - pairs["P"]).rename("call_minus_put_px")
    out = out.join(parity, on=STRIKE_KEY, validate="many_to_one")
    discounted_intrinsic = np.exp(-out["rate_ann"] * out["time_years"]) * (
        out["future_settle_px"] - out["strike_px"]
    )
    parity_error = out.pop("call_minus_put_px") - discounted_intrinsic
    return out.assign(
        iv_ann=iv,
        european_equivalent_px=out["settle_px"],
        deamericanized=False,
        missing_settlement=~present,
        invalid_iv=priced & ~(iv > 0),
        stale=stale_settlements(out),
        zero_settlement=out["settle_px"].eq(0),
        minimum_tick=out["settle_px"].gt(0) & out["settle_px"].le(MIN_PREMIUM_PX),
        parity_checked=np.isfinite(parity_error),
        parity_break=parity_error.abs().gt(PARITY_TOLERANCE_PX),
        theoretical=present & modern.to_numpy(dtype=bool) & ((flags & ACTUAL) == 0),
        preliminary=present & ((flags & FINAL) == 0),
    )


def _exercise_adjustment(
    quotes: pd.DataFrame,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    columns = ("future_settle_px", "strike_px", "time_years", "iv_ann", "rate_ann", "settle_px")
    future, strike, years, vol, rate, settle = (
        quotes[col].to_numpy(dtype=np.float64) for col in columns
    )
    calls = quotes["side"].eq("C").to_numpy(dtype=bool)
    premium = american_futures_early_exercise_premium(future, strike, years, vol, calls, rate=rate)
    corrected = settle - premium
    return (
        premium,
        corrected,
        black76_implied_volatility(corrected, future, strike, years, calls, rate=rate),
    )


def deamericanize_strikes(strikes: pd.DataFrame) -> pd.DataFrame:
    """Subtract the model premium at the raw IV and refit American settlement IVs.

    Uses the same-date futures mark and discount rate. Raw settlements and their
    quality screens are kept alongside European-equivalent prices in index points.
    Recompute from fresh Black-76 marks when applying the adjustment.
    """
    active = strikes["exercise_style"].eq("american") & strikes["iv_ann"].gt(0)
    adjusted = strikes.copy()
    if active.any():
        _, prices, vols = _exercise_adjustment(strikes.loc[active])
        adjusted.loc[active, "european_equivalent_px"] = prices
        adjusted.loc[active, "iv_ann"] = vols
        adjusted.loc[active, "invalid_iv"] = ~(vols > 0)
        adjusted.loc[active, "deamericanized"] = True
    return adjusted


def _atm_iv(chain: pd.DataFrame, future_px: float) -> tuple[float, int]:
    strike = chain["strike_px"]
    puts = chain.loc[chain["side"].eq("P") & strike.le(future_px)]
    calls = chain.loc[chain["side"].eq("C") & strike.ge(future_px)]
    if puts.empty or calls.empty:
        return np.nan, 0
    put = puts.iloc[puts["strike_px"].argmax()]
    call = calls.iloc[calls["strike_px"].argmin()]
    low, high = float(put["strike_px"]), float(call["strike_px"])
    p_iv, c_iv = float(put["iv_ann"]), float(call["iv_ann"])
    if low == high:
        return (p_iv + c_iv) / 2.0, 1
    return float(np.interp(future_px, [low, high], [p_iv, c_iv])), 2


def _put25_iv(chain: pd.DataFrame, future_px: float, years: float) -> tuple[float, int]:
    puts = chain.loc[chain["side"].eq("P") & chain["strike_px"].le(future_px)].sort_values(
        "strike_px", ascending=False
    )
    strike = puts["strike_px"].to_numpy(dtype=np.float64)
    iv = puts["iv_ann"].to_numpy(dtype=np.float64)
    total_vol = iv * sqrt(years)
    delta = ndtr(-np.log(future_px / strike) / total_vol - 0.5 * total_vol)
    exact = np.flatnonzero(delta == 0.25)
    cross = np.flatnonzero((delta[:-1] > 0.25) & (delta[1:] < 0.25))
    first = min(exact[0] if exact.size else len(delta), cross[0] if cross.size else len(delta))
    if first == len(delta):
        return np.nan, 0
    if delta[first] == 0.25:
        return float(iv[first]), 1
    indices = [first + 1, first]
    return float(np.interp(0.25, delta[indices], iv[indices])), 2


_COUNT_FLAGS = {
    "missing_settlements": "missing_settlement",
    "invalid_ivs": "invalid_iv",
    "stale_marks": "stale",
    "theoretical_marks": "theoretical",
    "preliminary_marks": "preliminary",
}
_DAILY_COUNTS = (
    "listed_options",
    *_COUNT_FLAGS,
    "parity_pairs",
    "parity_breaks",
    "tail_candidates",
    "marked_tail_puts",
    "zero_tail_settlements",
    "floor_tail_settlements",
    "tail_strikes",
    "ljv_strikes_used",
    "atm_strikes_used",
    "put25_strikes_used",
)
_EXPIRY_TERMS = [
    *CHAIN_KEY,
    "family",
    "exercise_style",
    "valuation_at",
    "available_at",
    "time_to_expiry_days",
    "time_years",
    "future_settle_px",
    "future_settle_at",
    "rate_ann",
]
_EXPIRY_IVS = ("atm_iv_ann", "put25_iv_ann", "ljv")
_EXPIRY_FLAGS = (
    "missing_future",
    "missing_rate",
    "too_few_tail_strikes",
    "invalid_ljv_fit",
    "deamericanized",
)


def _usable_strikes(chain: pd.DataFrame) -> pd.DataFrame:
    return chain.loc[
        chain["iv_ann"].gt(0)
        & chain["iv_ann"].lt(np.inf)
        & ~chain["zero_settlement"]
        & ~chain["minimum_tick"]
        & ~chain["stale"]
        & ~chain["parity_break"]
        & ~chain["theoretical"]
    ]


def _ljv_for_puts(
    puts: pd.DataFrame, future: float, years: float, atm: float, rate: float
) -> LeftJumpFit:
    return left_jump_variation(
        puts["strike_px"].to_numpy(dtype=np.float64),
        puts["european_equivalent_px"].to_numpy(dtype=np.float64),
        future_px=future,
        time_years=years,
        atm_iv_ann=atm,
        rate_ann=rate,
    )


def _expiry_row(chain: pd.DataFrame) -> dict[str, object]:
    first = chain.iloc[0]
    future, years, rate = (float(first[c]) for c in ("future_settle_px", "time_years", "rate_ann"))
    good = _usable_strikes(chain)
    atm, atm_n = _atm_iv(good, future)
    put25, put25_n = _put25_iv(good, future, years)
    cutoff = future * np.exp(-TAIL_SIGMAS * atm * sqrt(years))
    tail = chain["side"].eq("P") & chain["strike_px"].lt(cutoff)
    fit = _ljv_for_puts(good.loc[good["side"].eq("P")], future, years, atm, rate)
    return {
        **{c: first[c] for c in _EXPIRY_TERMS},
        "atm_iv_ann": atm,
        "put25_iv_ann": put25,
        "ljv": fit.ljv,
        "atm_strikes_used": atm_n,
        "put25_strikes_used": put25_n,
        "listed_options": len(chain),
        **{name: int(chain[flag].sum()) for name, flag in _COUNT_FLAGS.items()},
        "parity_pairs": int(chain["parity_checked"].sum()) // 2,
        "parity_breaks": int(chain["parity_break"].sum()) // 2,
        "tail_candidates": int(tail.sum()),
        "marked_tail_puts": int((tail & ~chain["missing_settlement"]).sum()),
        "zero_tail_settlements": int((tail & chain["zero_settlement"]).sum()),
        "floor_tail_settlements": int((tail & chain["minimum_tick"]).sum()),
        "tail_strikes": fit.strikes,
        "ljv_strikes_used": fit.strikes if isfinite(fit.ljv) else 0,
        "missing_future": not isfinite(future),
        "missing_rate": not isfinite(rate),
        "too_few_tail_strikes": fit.strikes < MIN_TAIL_STRIKES,
        "invalid_ljv_fit": fit.strikes >= MIN_TAIL_STRIKES and not isfinite(fit.ljv),
        "deamericanized": bool(chain["deamericanized"].any()),
    }


def expiry_panel(strikes: pd.DataFrame) -> pd.DataFrame:
    """Summarize marked strikes by session, option series and dated underlying.

    Includes expected horizon LJV in squared log points, annual decimal ATM and
    25-delta put IVs, exercise style, and counts/flags even for unusable snapshots.
    """
    rows = [_expiry_row(chain) for _, chain in strikes.groupby(CHAIN_KEY, sort=False, dropna=False)]
    columns = [*_EXPIRY_TERMS, *_EXPIRY_IVS, *_DAILY_COUNTS, *_EXPIRY_FLAGS]
    if rows:
        return pd.DataFrame.from_records(rows, columns=columns)
    return strikes.loc[:, _EXPIRY_TERMS].assign(
        **{
            c: pd.Series(dtype=dtype)
            for dtype, names in ((float, _EXPIRY_IVS), (int, _DAILY_COUNTS), (bool, _EXPIRY_FLAGS))
            for c in names
        }
    )


def _fit_puts_used(chain: pd.DataFrame) -> pd.DataFrame:
    first = chain.iloc[0]
    future, years, rate = (float(first[c]) for c in ("future_settle_px", "time_years", "rate_ann"))
    good = _usable_strikes(chain)
    atm, _ = _atm_iv(good, future)
    puts = good.loc[good["side"].eq("P")]
    fit = _ljv_for_puts(puts, future, years, atm, rate)
    return puts.iloc[list(fit.used_positions)]


def early_exercise_audit(month_end_strikes: pd.DataFrame) -> pd.DataFrame:
    """Measure early exercise for every American put in a valid month-end expiry fit.

    Pass quality-flagged strikes with raw Black-76 IVs from the valuation snapshot.
    Returns each model premium divided by its settlement and the IV reduction from
    subtracting the premium, in volatility points. The IV change is NaN if the
    European-equivalent mark cannot be inverted.
    """
    american = month_end_strikes.loc[month_end_strikes["exercise_style"].eq("american")]
    chains = american.groupby(CHAIN_KEY, sort=False, dropna=False)
    puts = (
        american.iloc[:0]
        if american.empty
        else pd.concat([_fit_puts_used(chain) for _, chain in chains], ignore_index=True)
    )
    premium, _, vol = _exercise_adjustment(puts)
    return puts[["trade_date"]].assign(
        premium_fraction=premium / puts["settle_px"],
        iv_change_vol_points=100.0 * (puts["iv_ann"] - vol),
    )


def _select_expiries(chain: pd.DataFrame, count: str, *values: str) -> pd.DataFrame:
    inputs = chain[list(values)].to_numpy(dtype=np.float64, na_value=np.nan)
    valid = (
        chain.loc[np.isfinite(inputs).all(axis=1)]
        .sort_values(
            [_TENOR, count, "option_root", "series", "underlying", "underlying_id"],
            ascending=[True, False, True, True, True, True],
        )
        .drop_duplicates(_TENOR)
    )
    tenors = valid[_TENOR].to_numpy(dtype=np.int64)
    right = int(tenors.searchsorted(TARGET_DAYS))
    if right < len(tenors) and tenors[right] == TARGET_DAYS:
        return valid.iloc[right : right + 1]
    return valid.iloc[max(0, right - 1) : right + 1]


def _at_target(expiries: pd.DataFrame, name: str) -> float:
    if expiries.empty:
        return np.nan
    values = expiries[name].to_numpy(dtype=np.float64)
    tenors = expiries[_TENOR].to_numpy(dtype=np.float64)
    if len(expiries) == 1:
        scale = TARGET_DAYS / tenors[0] if name == "ljv" else 1.0
        return float(values[0] * scale)
    if name == "ljv":
        return float(np.interp(TARGET_DAYS, tenors, values))
    return float(constant_maturity_iv(TARGET_DAYS, tenors[0], values[0], tenors[1], values[1]))


def _tenor_metadata(expiries: pd.DataFrame, measure: str) -> dict[str, object]:
    tenors = expiries[_TENOR]
    low = None if tenors.empty else int(tenors.iloc[0])
    high = None if tenors.empty else int(tenors.iloc[-1])
    extrapolated = len(tenors) == 1 and low != TARGET_DAYS
    return {
        f"{measure}_tenor_low_days": low,
        f"{measure}_tenor_high_days": high,
        f"{measure}_strikes_used": int(expiries[f"{measure}_strikes_used"].sum()),
        f"{measure}_expiries_used": len(tenors),
        f"{measure}_extrapolated": extrapolated,
        f"no_{measure}_bracket": tenors.empty or extrapolated,
    }


def _month_values(chain: pd.DataFrame) -> dict[str, object]:
    atm_expiries = _select_expiries(chain, "atm_strikes_used", "atm_iv_ann")
    ljv_expiries = _select_expiries(chain, "ljv_strikes_used", "ljv")
    skew_expiries = _select_expiries(chain, "put25_strikes_used", "put25_iv_ann", "atm_iv_ann")
    atm = _at_target(atm_expiries, "atm_iv_ann")
    ljv = _at_target(ljv_expiries, "ljv")
    put25 = _at_target(skew_expiries, "put25_iv_ann")
    skew_atm = _at_target(skew_expiries, "atm_iv_ann")
    return {
        "atm_iv_30d_ann": atm,
        "ljv_30d": ljv,
        "left_tail_vol_30d_ann": sqrt(ljv * ACT_DAYS_PER_YEAR / TARGET_DAYS),
        "put25_iv_30d_ann": put25,
        "put25_skew_30d_iv_ann": put25 - skew_atm,
        "put25_atm_strikes_used": int(skew_expiries["atm_strikes_used"].sum()),
        **_tenor_metadata(atm_expiries, "atm"),
        **_tenor_metadata(ljv_expiries, "ljv"),
        **_tenor_metadata(skew_expiries, "put25"),
        "expiries": len(chain),
        "no_option_expiries": chain.empty,
        **{f"expiries_{flag}": int(chain[flag].sum()) for flag in _EXPIRY_FLAGS},
        **{
            c: int(chain[c].sum())
            for c in (
                "stale_marks",
                "parity_pairs",
                "parity_breaks",
                "marked_tail_puts",
                "zero_tail_settlements",
                "floor_tail_settlements",
            )
        },
    }


def monthly_panel(sessions: pd.DataFrame, expiries: pd.DataFrame) -> pd.DataFrame:
    """Build one 30-day row for every flagged CME month-end settlement date.

    Args:
        sessions: Calendar with `trade_date`, `is_month_end`, and UTC `valuation_at`
            and `available_at`. Month ends come from ES sessions, independent of the
            availability of options on those dates.
        expiries: Same-date expiry summaries from `expiry_panel`.

    Returns:
        Integrated squared-log LJV, annual decimal tail volatility, ATM IV and
        put skew. Each measure uses a valid exact tenor or same-date bracket,
        then falls back to the nearest valid tenor. The fallback holds LJV per
        calendar day and both IVs constant. Skew uses matched ATM and put IVs.
        Reports the lowest and highest input tenors in calendar days, strike and
        expiry counts, and extrapolation and missing bracket flags per measure.
    """
    dates = sessions.loc[
        sessions["is_month_end"], ["trade_date", "valuation_at", "available_at"]
    ].assign(trade_date=lambda d: pd.to_datetime(d["trade_date"]).dt.date)
    if dates.empty:
        raise ValueError("the ES session calendar has no complete month end")
    snapshots = expiries.assign(trade_date=lambda d: pd.to_datetime(d["trade_date"]).dt.date)
    snapshots = snapshots.merge(
        dates[["trade_date", "available_at"]],
        on=["trade_date", "available_at"],
        validate="many_to_one",
    )
    chains = {str(day): chain for day, chain in snapshots.groupby("trade_date", sort=False)}
    empty = snapshots.iloc[:0]
    return pd.DataFrame.from_records(
        [
            {**day, **_month_values(chains.get(str(day["trade_date"]), empty))}
            for day in dates.to_dict(orient="records")
        ]
    ).astype(
        dict.fromkeys(
            (f"{measure}_{bound}" for measure in _MONTHLY_MEASURES for bound in _TENOR_BOUNDS),
            "Int64",
        )
    )
