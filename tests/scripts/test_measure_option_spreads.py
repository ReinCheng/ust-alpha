"""Option spread estimators: the paired half-spread nets the futures move; the split is signed."""

import pandas as pd
from scripts.measure_option_spreads import TICK, paired, summarise_model


def _trades() -> pd.DataFrame:
    t0 = pd.Timestamp("2026-06-01 14:00", tz="UTC")
    return pd.DataFrame(
        {
            "instrument_id": [1, 1, 1, 2],
            "ts_recv": [t0, t0 + pd.Timedelta(seconds=10), t0 + pd.Timedelta(seconds=500), t0],
            "side": ["A", "B", "A", "B"],
            "buy": [False, True, False, True],
            "price": [0.25, 0.25 + 2 * TICK, 0.25, 0.5],
            "fut_mid": [110.0, 110.0 + TICK, 110.0, 110.0],
            "delta_prior": [0.5, 0.5, 0.5, 0.5],
            "delta_bucket": ["40-60 (ATM)"] * 4,
        }
    )


def test_paired_half_spread_removes_delta_times_futures_move() -> None:
    out = paired(_trades())
    # Only the 10-second opposite-side pair counts: (2 ticks - 0.5 x 1 tick) / 2 = 0.75 tick.
    assert out["half_ticks"].round(6).tolist() == [0.75]


def test_paired_respects_the_gap() -> None:
    assert paired(_trades(), max_gap_s=5).empty


def test_model_split_is_buyer_minus_seller_over_two() -> None:
    dev = pd.DataFrame(
        {
            "delta_bucket": ["a"] * 4,
            "buy": [True, True, False, False],
            "dev_prior": [1.0, 0.0, -1.0, 0.0],
            "dev_same": [0.5, 0.5, 0.0, 0.0],
        }
    )
    out = summarise_model(dev, ["delta_bucket"])
    assert out.loc["a", "prior_mean"] == 0.5
    assert out.loc["a", "same_mean"] == 0.25
