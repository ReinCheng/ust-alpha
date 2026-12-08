from datetime import date

import pandas as pd
import pytest

from ustalpha.screen.windows import (
    HoldoutSealedError,
    check_read,
    index_dates,
    resolve_range,
    window,
)


def test_windows():
    assert window("development").start == date(2010, 6, 7)
    assert window("development").end == date(2018, 12, 31)
    assert window("validation").start == date(2019, 1, 1)
    assert window("validation").end == date(2022, 12, 31)
    with pytest.raises(ValueError, match="sealed"):
        window("holdout")


def test_holdout_and_validation_guards():
    with pytest.raises(HoldoutSealedError):
        check_read(date(2025, 1, 1), "recent")
    with pytest.raises(ValueError, match="validation reads end"):
        check_read(date(2023, 1, 1), "validation")  # the recent sample is its own window
    with pytest.raises(ValueError, match="development reads end"):
        check_read(date(2019, 1, 2), "development")
    assert check_read(date(2018, 12, 31), "development").sample == "development"
    assert resolve_range(None, None, "validation") == (date(2010, 1, 1), date(2022, 12, 31))
    assert check_read(date(2024, 12, 31), "recent").sample == "recent"  # opened 2026-12-08


def test_clip_uses_new_york_dates():
    idx = pd.DatetimeIndex(["2018-12-31 20:00", "2019-01-01 04:00"], tz="UTC")
    frame = pd.DataFrame({"x": [1, 2]}, index=idx)
    # 2019-01-01 04:00 UTC is 2018-12-31 23:00 New York
    assert len(window("development").clip(frame)) == 2
    assert list(index_dates(idx)) == [date(2018, 12, 31)] * 2
