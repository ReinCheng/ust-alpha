import pandas as pd
import pytest

from ustalpha.data.yahoo import VendorLimitError, check_range, fetch_bars, tidy

NOW = pd.Timestamp("2026-11-27 18:00", tz="UTC")


def test_check_range_rejects_old_1m() -> None:
    with pytest.raises(VendorLimitError, match="30 days"):
        check_range("1m", NOW - pd.Timedelta(days=45), now=NOW)


def test_check_range_allows_daily_history() -> None:
    check_range("1d", pd.Timestamp("2000-01-01", tz="UTC"), now=NOW)


def test_unknown_interval() -> None:
    with pytest.raises(ValueError, match="unsupported"):
        check_range("2h", NOW, now=NOW)


def test_tidy_converts_to_utc_and_bar_end() -> None:
    idx = pd.date_range("2026-11-20 09:30", periods=3, freq="5min", tz="America/New_York")
    raw = pd.DataFrame(
        {"Open": 1.0, "High": 2.0, "Low": 0.5, "Close": 1.5, "Volume": 10}, index=idx
    )
    out = tidy(raw, "TLT", "5m")
    assert str(out["ts_utc"].dt.tz) == "UTC"
    assert (out["bar_end_utc"] - out["ts_utc"]).eq(pd.Timedelta(minutes=5)).all()
    assert out["ts_utc"].iloc[0] == pd.Timestamp("2026-11-20 14:30", tz="UTC")


@pytest.mark.network
def test_fetch_daily_tlt() -> None:
    df = fetch_bars(
        "TLT", "1d", pd.Timestamp("2026-11-01", tz="UTC"), pd.Timestamp("2026-11-10", tz="UTC")
    )
    assert len(df) >= 5


def test_naive_intraday_index_is_rejected() -> None:
    raw = pd.DataFrame(
        {"Open": [1.0], "High": [1.0], "Low": [1.0], "Close": [1.0], "Volume": [10]},
        index=pd.DatetimeIndex(["2026-11-02 09:30"]),
    )
    with pytest.raises(ValueError, match="naive intraday"):
        tidy(raw, "ES=F", "1m")
    daily = tidy(raw, "ES=F", "1d")  # daily dates are allowed
    assert str(daily["ts_utc"].iloc[0].tz) == "UTC"
