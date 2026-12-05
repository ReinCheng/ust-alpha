"""Settlement-mark implied volatilities for dated ZN futures options."""

from collections.abc import Mapping, Sequence
from datetime import date
from math import isfinite, sqrt
from typing import TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray
from scipy.special import ndtr

ACT_DAYS_PER_YEAR = 365.0
TRADING_DAYS_PER_YEAR = 252.0
ZN_DURATION_YEARS = 6.3  # Project convention, research/signals/CRV-1/README.md.
FLAT_DISCOUNT_RATE = 0.03  # Continuously compounded research assumption, 2026-12-03.
ACTUAL_FLAG_START = date(2015, 11, 20)
CHICAGO = ZoneInfo("America/Chicago")

# Family prefixes describe the advertised expiry day, including holiday-shifted series.
WEEKLY_FAMILIES = {
    "VY": "monday",
    "GY": "tuesday",
    "WY": "wednesday",
    "HY": "thursday",
    "ZN": "friday",
}
OPTION_ROOTS = ("OZN", *(f"{prefix}{i}" for prefix in WEEKLY_FAMILIES for i in range(1, 6)))
ZN_CONTRACT_PATTERN = r"ZN[HMUZ][0-9]{1,2}"
SERIES_PATTERN = r"(OZN|(?:VY|GY|WY|HY|ZN)[1-5])([FGHJKMNQUVXZ])[0-9]{1,2}"
OPTION_SYMBOL_PATTERN = SERIES_PATTERN + r"\s+[CP][0-9]+"
INSTRUMENT_KEY = ["option_root", "instrument_id", "raw_symbol"]
CHAIN_KEY = ["trade_date", "option_root", "series", "expiry_at", "underlying", "underlying_id"]


def series_pattern(standard_root: str, weekly_families: Mapping[str, str]) -> str:
    """Regex of a series code: the standard root or a weekly prefix with week 1-5, month, year."""
    return f"({standard_root}|(?:{'|'.join(weekly_families)})[1-5])([FGHJKMNQUVXZ])[0-9]{{1,2}}"


def map_option_definitions(
    definitions: pd.DataFrame,
    *,
    standard_root: str = "OZN",
    weekly_families: Mapping[str, str] = WEEKLY_FAMILIES,
    underlying_pattern: str = ZN_CONTRACT_PATTERN,
) -> pd.DataFrame:
    """Map outright definition versions to the stated futures contract and expiration.

    Args:
        definitions: C/P observations with root, id, raw symbol, strike in points,
            underlying symbol and id, expiration, activation, `definition_at`
            (UTC receipt) and `security_update_action`. Consecutive identical
            versions may be collapsed to their first receipt.
        standard_root: Root of the quarterly and serial monthly options (OZN for ZN).
        weekly_families: Two-letter weekly prefixes mapped to their expiry weekday.
        underlying_pattern: Regex of the dated futures contracts the options deliver.

    Returns:
        A frame of active versions with UTC `listed_from`, exclusive
        `definition_until` (next version or null), and Chicago `expiry_date`.
        Weeklies use the exchange's underlying fields, independent of the
        week number, expiry weekday or continuous futures roll.

    Raises:
        ValueError: If the series, outright option terms or version keys are invalid.
    """
    if definitions.empty:
        raise ValueError(f"no outright {standard_root} option definitions")
    out = definitions.rename(
        columns={
            "root": "option_root",
            "instrument_class": "side",
            "strike_price": "strike_px",
            "expiration": "expiry_at",
        }
    ).assign(
        **{
            name: pd.to_datetime(definitions[name], utc=True)
            for name in ("definition_at", "activation")
        }
    )
    out["expiry_at"] = pd.to_datetime(out["expiry_at"], utc=True)
    keys = [*INSTRUMENT_KEY, "definition_at"]
    if out[keys].isna().any().any() or out.duplicated(keys).any():
        raise ValueError("option definitions need unique, timestamped instrument versions")
    out = out.sort_values(keys, ignore_index=True)
    out["definition_until"] = out.groupby(INSTRUMENT_KEY, sort=False)["definition_at"].shift(-1)
    out = out.loc[out["security_update_action"].ne("D")].copy()
    series = out["raw_symbol"].str.split().str[0]
    terms = series.str.extract(f"^{series_pattern(standard_root, weekly_families)}$")
    valid = (
        terms[0].eq(out["option_root"])
        & out["side"].isin(("C", "P"))
        & out["underlying"].str.fullmatch(underlying_pattern, na=False)
        & out["underlying_id"].gt(0)
        & np.isfinite(out["strike_px"])
        & out["strike_px"].gt(0)
        & out["expiry_at"].notna()
        & out["activation"].notna()
    )
    if not valid.fillna(False).all():
        examples = out.loc[~valid.fillna(False), "raw_symbol"].head().tolist()
        raise ValueError(f"invalid {standard_root} option terms for {examples}")
    weekly = out["option_root"].str[:2].map(weekly_families)
    standard = np.where(terms[1].isin(tuple("HMUZ")), "quarterly", "serial_monthly")
    return out.assign(
        series=series,
        family=weekly.where(out["option_root"].ne(standard_root), standard),
        expiry_date=out["expiry_at"].dt.tz_convert(CHICAGO).dt.date,
        listed_from=out["definition_at"].where(
            out["definition_at"].ge(out["activation"]), out["activation"]
        ),
    ).drop(columns="security_update_action")


def _black_inputs(
    future_px: ArrayLike,
    strike_px: ArrayLike,
    time_years: ArrayLike,
    is_call: ArrayLike,
    rate: ArrayLike,
) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    future, strike, years, calls, rates = np.broadcast_arrays(
        np.asarray(future_px, dtype=np.float64),
        np.asarray(strike_px, dtype=np.float64),
        np.asarray(time_years, dtype=np.float64),
        np.asarray(is_call),
        np.asarray(rate, dtype=np.float64),
    )
    if (
        not np.isfinite(rates).all()
        or not (np.isfinite(future) & (future > 0) & np.isfinite(strike) & (strike > 0)).all()
        or not (np.isfinite(years) & (years >= 0)).all()
        or calls.dtype != np.dtype(bool)
    ):
        raise ValueError(
            "Black-76 requires positive F/K, nonnegative T, finite r and boolean sides"
        )
    discount = np.exp(-rates * years)
    if not (np.isfinite(discount) & (discount > 0)).all():
        raise ValueError("Black-76 discount factor must be finite and positive")
    intrinsic = discount * np.maximum(np.where(calls, future - strike, strike - future), 0.0)
    return np.minimum(future, strike), np.maximum(future, strike), discount, intrinsic


def _otm_premium(
    small: NDArray[np.float64],
    big: NDArray[np.float64],
    log_moneyness: NDArray[np.float64],
    total_vol: NDArray[np.float64],
) -> NDArray[np.float64]:
    log_moneyness, total_vol = np.broadcast_arrays(log_moneyness, total_vol)
    ratio = np.divide(log_moneyness, total_vol, out=np.zeros_like(total_vol), where=total_vol > 0)
    half_vol = 0.5 * total_vol
    premium = small * ndtr(ratio + half_vol) - big * ndtr(ratio - half_vol)
    return np.where(total_vol > 0, np.maximum(premium, 0.0), 0.0)


def black76_price(
    future_px: ArrayLike,
    strike_px: ArrayLike,
    time_years: ArrayLike,
    vol_ann: ArrayLike,
    is_call: ArrayLike,
    *,
    rate: ArrayLike = FLAT_DISCOUNT_RATE,
) -> NDArray[np.float64]:
    """Price European futures options at the valuation time in native price points.

    Inputs broadcast, including scalar inputs. F and K are in price points, T
    in years, volatility in decimal per square-root year, and rate is a
    continuously compounded annual decimal. Zero T or volatility gives the
    discounted intrinsic value.
    """
    small, big, discount, lower = _black_inputs(future_px, strike_px, time_years, is_call, rate)
    vol = np.asarray(vol_ann, dtype=np.float64)
    if not (np.isfinite(vol) & (vol >= 0)).all():
        raise ValueError("price volatility must be finite and nonnegative")
    total_vol = vol * np.sqrt(np.asarray(time_years, dtype=np.float64))
    return np.asarray(
        lower + discount * _otm_premium(small, big, np.log(small) - np.log(big), total_vol)
    )


def black76_implied_volatility(
    settle_px: ArrayLike,
    future_px: ArrayLike,
    strike_px: ArrayLike,
    time_years: ArrayLike,
    is_call: ArrayLike,
    *,
    rate: ArrayLike = FLAT_DISCOUNT_RATE,
) -> NDArray[np.float64]:
    """Invert Black-76 in total volatility and return decimal annualized price IV.

    Inputs broadcast and use the units of `black76_price`. Missing settlements,
    violations of the European bounds, upper-bound marks and expired options
    produce NaN. The lower bound implies zero volatility. Bound comparisons
    allow floating-point roundoff only.
    """
    small, big, discount, lower = _black_inputs(future_px, strike_px, time_years, is_call, rate)
    price, small, big, discount, lower, years = np.broadcast_arrays(
        np.asarray(settle_px, dtype=np.float64),
        small,
        big,
        discount,
        lower,
        np.asarray(time_years, dtype=np.float64),
    )
    upper = lower + discount * small
    tol = 8.0 * np.finfo(np.float64).eps * upper
    result = np.full(price.shape, np.nan)
    result[(years > 0) & (np.abs(price - lower) <= tol) & (price < upper)] = 0.0
    valid = (years > 0) & (price > lower + tol) & (price < upper - tol)
    low = np.zeros(int(valid.sum()))
    small_valid, big_valid = small[valid], big[valid]
    log_moneyness = np.log(small_valid) - np.log(big_valid)
    high = 20.0 + np.sqrt(-2.0 * log_moneyness)
    target = (price[valid] - lower[valid]) / discount[valid]
    for _ in range(44):
        middle = 0.5 * (low + high)
        under = _otm_premium(small_valid, big_valid, log_moneyness, middle) < target
        low = np.where(under, middle, low)
        high = np.where(under, high, middle)
    result[valid] = 0.5 * (low + high) / np.sqrt(years[valid])
    return result


def yield_vol_bp_per_day(price_vol_ann: ArrayLike) -> NDArray[np.float64]:
    """Convert annual decimal ZN price volatility to yield bp per trading day.

    Uses the 6.3-year futures duration proxy and 252 trading days per year.
    """
    scale = 10_000.0 / (ZN_DURATION_YEARS * sqrt(TRADING_DAYS_PER_YEAR))
    return np.asarray(price_vol_ann, dtype=np.float64) * scale


def _fit_settlements(quotes: pd.DataFrame, rate: float) -> pd.DataFrame:
    futures = quotes["future_settle_px"].to_numpy(dtype=np.float64)
    strikes = quotes["strike_px"].to_numpy(dtype=np.float64)
    years = quotes["time_to_expiry_days"].to_numpy(dtype=np.float64) / ACT_DAYS_PER_YEAR
    prices = quotes["settle_px"].to_numpy(dtype=np.float64)
    calls = quotes["side"].eq("C").to_numpy(dtype=bool)
    present = np.isfinite(prices) & quotes["settle_at"].lt(quotes["available_at"]).to_numpy()
    actual = (quotes["settle_flags"].fillna(0).to_numpy(dtype=np.int64) & 2) != 0
    legacy = quotes["trade_date"].lt(ACTUAL_FLAG_START).to_numpy(dtype=bool)
    future_known = (
        np.isfinite(futures)
        & (futures > 0)
        & (quotes["future_settle_at"].lt(quotes["available_at"]).to_numpy())
    )
    eligible = present & (actual | legacy) & future_known
    small, _, discount, lower = _black_inputs(
        futures[eligible], strikes[eligible], years[eligible], calls[eligible], rate
    )
    upper = lower + discount * small
    tol = 8.0 * np.finfo(np.float64).eps * upper
    in_bounds = np.zeros(len(quotes), dtype=bool)
    in_bounds[eligible] = (prices[eligible] >= np.maximum(0.0, lower - tol)) & (
        prices[eligible] <= upper + tol
    )
    iv = np.full(len(quotes), np.nan)
    iv[in_bounds] = black76_implied_volatility(
        prices[in_bounds],
        futures[in_bounds],
        strikes[in_bounds],
        years[in_bounds],
        calls[in_bounds],
        rate=rate,
    )
    oi = quotes["open_interest"].where(quotes["open_interest_at"].lt(quotes["available_at"]))
    volume = quotes["cleared_volume"].where(quotes["cleared_volume_at"].lt(quotes["available_at"]))
    stale = (
        in_bounds
        & quotes["unchanged_from_prev"].to_numpy(dtype=bool)
        & (~volume.fillna(0).gt(0).to_numpy(dtype=bool))
    )
    status = np.select(
        [~present, ~(actual | legacy), ~future_known, ~in_bounds, ~(iv > 0)],
        ["missing", "theoretical", "no_future", "out_of_bounds", "boundary"],
        default="ok",
    )
    return quotes.assign(
        future_settle_px=np.where(future_known, futures, np.nan),
        settle_px=np.where(in_bounds, prices, np.nan),
        iv_ann=iv,
        stale=stale,
        open_interest=oi,
        cleared_volume=volume,
        zero_oi=oi.astype("Int64").eq(0),
        mark_status=status,
    )


class _Wing(TypedDict):
    iv_ann: float
    inner_strike_px: float
    outer_strike_px: float
    stale: bool
    zero_oi: bool


def _wing(quotes: pd.DataFrame, future_px: float, years: float, side: str) -> _Wing:
    """Find the first 25-delta crossing outward from the forward."""
    is_call = side == "C"
    sign = 1 if is_call else -1
    distance = sign * (quotes["strike_px"].to_numpy(dtype=np.float64) - future_px)
    wing = quotes.loc[
        (distance >= 0) & quotes["side"].eq(side) & quotes["iv_ann"].gt(0)
    ].sort_values("strike_px", ascending=is_call)
    strikes = wing["strike_px"].to_numpy(dtype=np.float64)
    vols = wing["iv_ann"].to_numpy(dtype=np.float64)
    total_vol = vols * sqrt(years)
    delta = ndtr(sign * (np.log(future_px / strikes) / total_vol + 0.5 * total_vol))
    exact = np.flatnonzero(delta == 0.25)
    across = np.flatnonzero((delta[:-1] > 0.25) & (delta[1:] < 0.25))
    # Prefer the crossing nearest the forward if a noisy smile crosses more than once.
    first = min(exact[0] if exact.size else len(wing), across[0] if across.size else len(wing))
    if first == len(wing):
        return {
            "iv_ann": np.nan,
            "inner_strike_px": np.nan,
            "outer_strike_px": np.nan,
            "stale": False,
            "zero_oi": False,
        }
    last = first if delta[first] == 0.25 else first + 1
    iv = float(vols[first])
    if last != first:
        weight = (delta[first] - 0.25) / (delta[first] - delta[last])
        iv += float(weight * (vols[last] - vols[first]))
    pair = wing.iloc[first : last + 1]
    return {
        "iv_ann": iv,
        "inner_strike_px": float(strikes[first]),
        "outer_strike_px": float(strikes[last]),
        "stale": bool(pair["stale"].any()),
        "zero_oi": bool(pair["zero_oi"].any()),
    }


_LEG_FIELDS = (
    "instrument_id",
    "settle_px",
    "settle_at",
    "settle_flags",
    "iv_ann",
    "mark_status",
    "stale",
    "zero_oi",
    "open_interest",
    "open_interest_at",
    "cleared_volume",
    "cleared_volume_at",
)
_EXPIRY_FIELDS = (
    *CHAIN_KEY,
    "family",
    "expiry_date",
    "time_to_expiry_days",
    "valuation_at",
    "available_at",
    "future_settle_px",
    "future_settle_at",
    "future_settle_flags",
)


def _quote_at(quotes: pd.DataFrame, mask: NDArray[np.bool_]) -> pd.Series | None:
    indices = np.flatnonzero(mask)
    return quotes.iloc[indices[0]] if indices.size else None


def _expiry_row(quotes: pd.DataFrame) -> dict[str, object]:
    first = quotes.iloc[0]
    future_px = float(first["future_settle_px"])
    strikes = quotes["strike_px"].to_numpy(dtype=np.float64)
    lower = float(strikes[strikes <= future_px].max(initial=-np.inf))
    upper = float(strikes[strikes >= future_px].min(initial=np.inf))
    low_px = lower if isfinite(lower) else np.nan
    high_px = upper if isfinite(upper) else np.nan
    closest = low_px if future_px - lower <= upper - future_px else high_px
    calls = quotes["side"].eq("C").to_numpy(dtype=bool)
    legs = {
        f"{level}_{side}": _quote_at(quotes, (strikes == strike) & (calls == flag))
        for level, strike in (("lower", low_px), ("upper", high_px))
        for side, flag in (("call", True), ("put", False))
    }
    put, call = legs["lower_put"], legs["upper_call"]
    atm_iv, atm_straddle_px = np.nan, np.nan
    if put is not None and call is not None:
        put_iv, call_iv = float(put["iv_ann"]), float(call["iv_ann"])
        if put_iv > 0 and call_iv > 0:
            weight = 0.5 if lower == upper else (future_px - lower) / (upper - lower)
            atm_iv = (1.0 - weight) * put_iv + weight * call_iv
    nearest = "lower" if closest == low_px else "upper"
    at_strike = legs[f"{nearest}_call"], legs[f"{nearest}_put"]
    if at_strike[0] is not None and at_strike[1] is not None:
        atm_straddle_px = float(at_strike[0]["settle_px"] + at_strike[1]["settle_px"])

    years = float(first["time_to_expiry_days"]) / ACT_DAYS_PER_YEAR
    call25, put25 = (_wing(quotes, future_px, years, side) for side in ("C", "P"))
    c25, p25 = call25["iv_ann"], put25["iv_ann"]
    status = quotes["mark_status"]
    return {
        **{col: first[col] for col in _EXPIRY_FIELDS},
        "lower_strike_px": low_px,
        "upper_strike_px": high_px,
        "atm_strike_px": closest,
        "atm_iv_ann": atm_iv,
        "atm_straddle_px": atm_straddle_px,
        "atm_iv_stale": any(leg is not None and leg["stale"] for leg in (put, call)),
        "atm_iv_zero_oi": any(
            leg is not None and leg["zero_oi"] is not pd.NA and leg["zero_oi"]
            for leg in (put, call)
        ),
        "rr25_iv_ann": c25 - p25,
        "bf25_iv_ann": 0.5 * (c25 + p25) - atm_iv,
        **{
            f"{leg}_{field}": row[field] if row is not None else None
            for leg, row in legs.items()
            for field in _LEG_FIELDS
        },
        **{
            f"{side}25_{field}": value
            for side, wing in (("call", call25), ("put", put25))
            for field, value in wing.items()
        },
        "listed_options": len(quotes),
        "missing_marks": int(status.eq("missing").sum()),
        "theoretical_marks": int(status.eq("theoretical").sum()),
        "no_future_marks": int(status.eq("no_future").sum()),
        "bounds_violations": int(status.eq("out_of_bounds").sum()),
        "boundary_marks": int(status.eq("boundary").sum()),
        "stale_marks": int(quotes["stale"].sum()),
        "zero_oi_marks": int(quotes["zero_oi"].sum()),
        "missing_oi_marks": int(quotes["open_interest"].isna().sum()),
    }


def expiry_panel(quotes: pd.DataFrame, *, rate: float = FLAT_DISCOUNT_RATE) -> pd.DataFrame:
    """Summarize point-in-time chains of listed C/P options by day and series.

    Args:
        quotes: One row per listed strike and side with definition, same-date
            futures and option marks in points, and as-of OI and cleared volume.
            All mark timestamps must precede the row's UTC `available_at`.
            `unchanged_from_prev` compares to the immediately prior session.
        rate: Constant continuously compounded annual discount rate.

    Returns:
        One row per day, series, expiry and dated underlying. IVs use annual
        decimal price units and yield bp per trading day. Strike and straddle
        values use native price points. Unpriced listed expiries are retained.
    """
    key = [*CHAIN_KEY, "strike_px", "side"]
    if quotes.empty or quotes.duplicated(key).any():
        raise ValueError("expiry_panel requires unique listed strikes and sides")
    marked = _fit_settlements(quotes, rate)
    result = pd.DataFrame.from_records(
        [_expiry_row(chain) for _, chain in marked.groupby(CHAIN_KEY, sort=False)]
    )
    result["future_settle_flags"] = result["future_settle_flags"].astype("Int64")
    result["future_settle_at"] = pd.to_datetime(result["future_settle_at"], utc=True).astype(
        "datetime64[ns, UTC]"
    )
    for leg in ("lower_call", "lower_put", "upper_call", "upper_put"):
        for field in ("instrument_id", "settle_flags", "open_interest", "cleared_volume"):
            result[f"{leg}_{field}"] = result[f"{leg}_{field}"].astype("Int64")
        for field in ("stale", "zero_oi"):
            result[f"{leg}_{field}"] = result[f"{leg}_{field}"].astype("boolean")
        for field in ("settle_px", "iv_ann"):
            result[f"{leg}_{field}"] = result[f"{leg}_{field}"].astype(np.float64)
        for field in ("settle_at", "open_interest_at", "cleared_volume_at"):
            column = f"{leg}_{field}"
            result[column] = pd.to_datetime(result[column], utc=True).astype("datetime64[ns, UTC]")
        result[f"{leg}_mark_status"] = result[f"{leg}_mark_status"].astype("str")
    for column in tuple(result.columns):
        if column.endswith("_iv_ann"):
            result[column.removesuffix("_iv_ann") + "_iv_yield_bp_per_day"] = yield_vol_bp_per_day(
                result[column].to_numpy(dtype=np.float64)
            )
    return result


def constant_maturity_iv(
    target_days: float,
    near_days: ArrayLike,
    near_iv_ann: ArrayLike,
    far_days: ArrayLike,
    far_iv_ann: ArrayLike,
) -> NDArray[np.float64]:
    """Interpolate total variance at a calendar-day target within the bracket.

    Return decimal annual price IV. Inputs broadcast. An exact maturity can be
    supplied as both endpoints. Missing or invalid brackets yield NaN.
    """
    near, near_iv, far, far_iv = np.broadcast_arrays(
        *(
            np.asarray(arg, dtype=np.float64)
            for arg in (near_days, near_iv_ann, far_days, far_iv_ann)
        )
    )
    if not isfinite(target_days) or target_days <= 0:
        raise ValueError("constant maturity target must be positive and finite")
    valid = (near > 0) & (near <= target_days) & (target_days <= far) & np.isfinite(far)
    valid &= np.isfinite(near_iv) & (near_iv > 0) & np.isfinite(far_iv) & (far_iv > 0)
    weight = np.divide(target_days - near, far - near, out=np.zeros_like(near), where=far > near)
    variance_days = (1.0 - weight) * near * near_iv**2 + weight * far * far_iv**2
    return np.where(valid, np.sqrt(variance_days / target_days), np.nan)


_ENDPOINT_FIELDS = (
    "time_to_expiry_days",
    "atm_iv_ann",
    "expiry_at",
    "option_root",
    "series",
    "underlying",
    "underlying_id",
    "atm_iv_stale",
    "atm_iv_zero_oi",
)


def constant_maturity_panel(
    sessions: pd.DataFrame,
    expiries: pd.DataFrame,
    target_days: Sequence[float] = (7.0, 30.0),
) -> pd.DataFrame:
    """Return ATM IV and bracketing series for each daily publication snapshot.

    Args:
        sessions: One UTC valuation and availability timestamp per trade date.
        expiries: Output of `expiry_panel` with the same publication clock.
        target_days: Calendar-day tenor targets.

    Returns:
        One row per snapshot and target. Annualized price IV is decimal and
        daily yield IV is in bp per trading day. Missing wings stay null.
    """
    key = ["trade_date", "available_at"]
    time_column = "time_to_expiry_days"
    ranked = expiries.loc[
        expiries["atm_iv_ann"].gt(0) & np.isfinite(expiries["atm_iv_ann"])
    ].sort_values(
        [
            time_column,
            "atm_iv_stale",
            "atm_iv_zero_oi",
            "option_root",
            "series",
            "underlying",
            "underlying_id",
        ]
    )
    ranked = ranked.drop_duplicates([*key, time_column])
    targets = []
    for target in target_days:
        near = ranked.loc[ranked[time_column].le(target)].drop_duplicates(key, keep="last")
        far = ranked.loc[ranked[time_column].ge(target)].drop_duplicates(key)
        out = sessions.assign(target_days=target)
        for prefix, end in (("near", near), ("far", far)):
            out = out.merge(
                end[[*key, *_ENDPOINT_FIELDS]].rename(
                    columns={col: f"{prefix}_{col}" for col in _ENDPOINT_FIELDS}
                ),
                on=key,
                how="left",
                validate="one_to_one",
            )
            out[f"{prefix}_underlying_id"] = out[f"{prefix}_underlying_id"].astype("Int64")
        near_days, far_days = out[f"near_{time_column}"], out[f"far_{time_column}"]
        near_iv, far_iv = out["near_atm_iv_ann"], out["far_atm_iv_ann"]
        iv = constant_maturity_iv(target, near_days, near_iv, far_days, far_iv)
        targets.append(
            out.assign(
                atm_iv_ann=iv,
                atm_iv_yield_bp_per_day=yield_vol_bp_per_day(iv),
                cross_underlying=np.isfinite(iv)
                & out["near_underlying_id"].ne(out["far_underlying_id"]),
                total_variance_decreases=(near_days * near_iv**2).gt(far_days * far_iv**2),
            )
        )
    return pd.concat(targets, ignore_index=True).sort_values(
        ["trade_date", "target_days"], ignore_index=True
    )
