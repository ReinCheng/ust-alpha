from datetime import date

import pytest

from ustalpha.data import databento_local as dbl

pytestmark = pytest.mark.localdata


@pytest.fixture(autouse=True)
def _need_data() -> None:
    if not dbl.available():
        pytest.skip("local Databento panel not present")


def test_load_one_day_zn() -> None:
    df = dbl.load_panel_1m(
        ["ZN"], date(2026, 9, 15), date(2026, 9, 15), columns=["mid_px", "spread"]
    )
    assert set(df["symbol"]) == {"ZN"}
    assert str(df["bar_end_utc"].dt.tz) == "UTC"
    assert df["bar_end_utc"].is_monotonic_increasing
    assert len(df) == 600  # 07:00-16:59 ET, 1-minute bars


def test_unknown_symbol_raises() -> None:
    with pytest.raises(ValueError, match="unknown symbols"):
        dbl.load_panel_1m(["CL"])


def test_window_share_month_end_split() -> None:
    from ustalpha.data.audit import window_volume_share

    df = window_volume_share({"all_day": (420, 1019)})
    assert set(df["day_type"]) == {"month_end", "other"}
    assert df["all_day"].between(99.0, 100.01).all()  # whole session = 100% of volume
