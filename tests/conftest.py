import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def minute_frame() -> pd.DataFrame:
    """Three NY sessions of synthetic 1-minute bars, UTC index."""
    rng = np.random.default_rng(42)
    days = pd.bdate_range("2026-03-02", periods=3)
    idx = pd.DatetimeIndex(
        np.concatenate(
            [
                pd.date_range(f"{d.date()} 09:30", periods=390, freq="1min", tz="America/New_York")
                for d in days
            ]
        )
    ).tz_convert("UTC")
    ret = rng.normal(0, 1e-4, len(idx))
    return pd.DataFrame(
        {"close": 100 * np.exp(np.cumsum(ret)), "volume": rng.integers(1, 500, len(idx))}, index=idx
    )
