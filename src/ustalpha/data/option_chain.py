"""Preserve daily option settlements and attach Black-76 IV and futures delta."""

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


def model_marks(quotes: pd.DataFrame) -> pd.DataFrame:
    """Add provenance and model fields to per-instrument daily publication snapshots.

    Args:
        quotes: Dated definitions and as-of marks in native futures points.
            The exchange publication timestamps precede UTC `available_at`.

    Returns:
        Raw input marks plus nullable final and theoretical flags, annual decimal
        Black-76 IV, and signed undiscounted futures delta. IV follows the IV
        panel's 1-120 elapsed calendar day window and 3% discount rate. Delta
        requires positive IV. Raw marks are also retained at and outside the
        model bounds and on the terminal session.
    """
    flags = quotes["settle_flags"].astype("Int64")
    flag_known = flags.notna() & quotes["settle_at"].lt(quotes["available_at"])
    legacy = quotes["trade_date"].lt(ACTUAL_FLAG_START)
    bits = flags.to_numpy(dtype=np.int64, na_value=0)
    final = pd.Series((bits & FINAL) != 0, index=quotes.index, dtype="boolean")
    actual = pd.Series((bits & ACTUAL) != 0, index=quotes.index, dtype="boolean")
    window = quotes["time_to_expiry_days"].between(1, 120)
    fitted = _fit_settlements(
        quotes.loc[window].assign(unchanged_from_prev=False), FLAT_DISCOUNT_RATE
    )
    iv = fitted["iv_ann"].reindex(quotes.index)
    valid = fitted.loc[fitted["iv_ann"].gt(0)]
    total_vol = valid["iv_ann"] * np.sqrt(valid["time_to_expiry_days"] / ACT_DAYS_PER_YEAR)
    d1 = np.log(valid["future_settle_px"] / valid["strike_px"]) / total_vol + 0.5 * total_vol
    sign = np.where(valid["side"].eq("C"), 1.0, -1.0)
    delta = pd.Series(sign * ndtr(sign * d1.to_numpy()), index=valid.index)
    status = fitted["mark_status"].reindex(quotes.index, fill_value="outside_iv_window")
    return quotes.assign(
        settle_final=final.where(flag_known & (~legacy | final)),
        settle_theoretical=(~actual).where(flag_known & ~legacy),
        iv_ann=iv,
        futures_delta=delta.reindex(quotes.index),
        iv_status=status,
    )
