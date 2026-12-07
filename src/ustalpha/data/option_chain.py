"""Preserve daily option settlements and attach Black-76 IV and futures delta.

Expiry-day option settlements are not an exit price. Out-of-the-money options that expire settled at
the 1/64 cabinet before 2021 and at zero afterwards, and nearly all expiry-day marks are preliminary
(Antigravity review F3). A study that holds an option to expiry settles it at `intrinsic_px`, the
intrinsic value on the underlying futures settlement of that day.
"""

import numpy as np
import pandas as pd
from scipy.special import ndtr

from ustalpha.data.reference import ACTUAL, FINAL
from ustalpha.factors.option_iv import (
    ACT_DAYS_PER_YEAR,
    ACTUAL_FLAG_START,
    FLAT_DISCOUNT_RATE,
    _fit_settlements,
)

ROUNDED = 4  # Databento statistic flag bit 2: a rounded (preliminary) settlement.
MAX_IV_DAYS = 120


def model_marks(quotes: pd.DataFrame) -> pd.DataFrame:
    """Add provenance and model fields to per-instrument daily publication snapshots.

    Args:
        quotes: Dated definitions and as-of marks in native futures points.
            The exchange publication timestamps precede UTC `available_at`.
            An `unchanged_from_prev` column, when present, marks a settlement
            equal to the same instrument's previous-session settlement.

    Returns:
        Raw input marks plus nullable final, theoretical and rounded flags, annual
        decimal Black-76 IV, signed undiscounted futures delta with its source,
        the intrinsic value on the futures settlement, and the IV status. IV uses a
        3% discount rate on rows with at least one calendar day and at most 120
        elapsed days to expiry. Rounded preliminaries without the actual bit
        (Fridays and pre-holiday days of 2015-11..2017-05) are fitted as actual
        marks; theoretical marks are not. A boundary mark (zero IV) takes the
        intrinsic-limit delta: 0 out of the money, +1 for an in-the-money call and
        -1 for an in-the-money put. Raw marks are retained at and outside the model
        bounds and on the terminal session.
    """
    flags = quotes["settle_flags"].astype("Int64")
    flag_known = flags.notna() & quotes["settle_at"].lt(quotes["available_at"])
    legacy = quotes["trade_date"].lt(ACTUAL_FLAG_START)
    bits = flags.to_numpy(dtype=np.int64, na_value=0)
    final = pd.Series((bits & FINAL) != 0, index=quotes.index, dtype="boolean")
    actual = pd.Series((bits & ACTUAL) != 0, index=quotes.index, dtype="boolean")
    rounded = pd.Series((bits & ROUNDED) != 0, index=quotes.index, dtype="boolean")
    rounded_only = rounded & ~actual & ~final
    fit_flags = flags.where(~(rounded_only & flag_known).fillna(False), flags | ACTUAL)
    stale = (
        quotes["unchanged_from_prev"].fillna(False).astype(bool)
        if "unchanged_from_prev" in quotes
        else pd.Series(False, index=quotes.index)
    )
    window = (
        quotes["calendar_dte"].ge(1)
        & quotes["time_to_expiry_days"].gt(0)
        & quotes["time_to_expiry_days"].le(MAX_IV_DAYS)
    )
    fitted = _fit_settlements(
        quotes.loc[window].assign(
            settle_flags=fit_flags[window], unchanged_from_prev=stale[window]
        ),
        FLAT_DISCOUNT_RATE,
    )
    iv = fitted["iv_ann"].reindex(quotes.index)
    valid = fitted.loc[fitted["iv_ann"].gt(0)]
    total_vol = valid["iv_ann"] * np.sqrt(valid["time_to_expiry_days"] / ACT_DAYS_PER_YEAR)
    d1 = np.log(valid["future_settle_px"] / valid["strike_px"]) / total_vol + 0.5 * total_vol
    sign = np.where(valid["side"].eq("C"), 1.0, -1.0)
    model = pd.Series(sign * ndtr(sign * d1.to_numpy()), index=valid.index)
    boundary = fitted.loc[fitted["mark_status"].eq("boundary")]
    is_call = boundary["side"].eq("C")
    in_money = np.where(
        is_call,
        boundary["future_settle_px"].gt(boundary["strike_px"]),
        boundary["future_settle_px"].lt(boundary["strike_px"]),
    )
    limit = pd.Series(np.where(in_money, np.where(is_call, 1.0, -1.0), 0.0), index=boundary.index)
    delta = pd.concat([model, limit]).reindex(quotes.index)
    source = pd.Series("none", index=quotes.index, dtype="string")
    source[model.index] = "model"
    source[limit.index] = "boundary_intrinsic"
    status = fitted["mark_status"].reindex(quotes.index, fill_value="outside_iv_window")
    future = quotes["future_settle_px"]
    call_value = (future - quotes["strike_px"]).clip(lower=0)
    put_value = (quotes["strike_px"] - future).clip(lower=0)
    return quotes.assign(
        settle_final=final.where(flag_known & (~legacy | final)),
        settle_theoretical=(~actual & ~rounded_only).where(flag_known & ~legacy),
        settle_rounded=rounded.where(flag_known & ~legacy),
        unchanged_from_prev=stale,
        iv_ann=iv,
        futures_delta=delta,
        delta_source=source,
        iv_status=status,
        intrinsic_px=call_value.where(quotes["side"].eq("C"), put_value),
    )
