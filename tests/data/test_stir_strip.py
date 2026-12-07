from datetime import date

import pandas as pd
import pytest

from ustalpha.data.stir_strip import (
    daily_structure_changes,
    strip_structures,
    three_month_stir_changes,
)
from ustalpha.eval.lookahead import assert_causal


def _row(day, root, key, position, rate_bp, *, family="quarterly"):
    return {
        "trade_date": day,
        "root": root,
        "available_at": pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=41),
        "contract_key": f"{root}|{key}",
        "position": position,
        "family": family,
        "rate_pct": rate_bp / 100,
    }


def test_quarterly_structures_value_and_change_by_current_legs_after_roll():
    before, after = date(2026, 3, 17), date(2026, 3, 18)
    prior = pd.DataFrame(
        [
            *(_row(before, "SR3", i, i + 1, 100 + i**2) for i in range(17)),
            _row(before, "SR3", "serial", 1, 990, family="serial"),
        ]
    )
    current = pd.DataFrame(
        [
            *(_row(after, "SR3", i, i, 100 + 2 * i**2) for i in range(1, 17)),
            _row(after, "SR3", "serial", 1, 990, family="serial"),
            _row(after, "SR3", 17, None, float("nan")),
        ]
    )
    expected = {
        "outright_1": 1,
        "outright_16": 256,
        "calendar_1_2": -3,
        "calendar_1_5": -24,
        "pack_whites": 7.5,
        "pack_reds": 43.5,
        "pack_greens": 111.5,
        "pack_blues": 211.5,
        "bundle_4": 7.5,
        "bundle_8": 25.5,
        "bundle_12": 650 / 12,
        "fly_1_2_3": 2,
        "pack_fly_whites_reds_greens": 32,
    }
    changes, levels = daily_structure_changes(prior, current), strip_structures(current)
    for key, bp in expected.items():
        is_average = key.startswith(("outright", "pack_", "bundle")) and not key.startswith(
            "pack_fly"
        )
        assert changes[key] == pytest.approx(bp)
        assert levels[key] == pytest.approx(2 * bp + (100 if is_average else 0))

    prior.loc[prior["contract_key"].eq("SR3|13"), "rate_pct"] = float("nan")
    missing = daily_structure_changes(prior, current)
    assert pd.isna(missing["outright_13"])
    assert pd.isna(missing["pack_blues"])
    assert missing["bundle_12"] == pytest.approx(650 / 12)
    assert pd.isna(strip_structures(current.loc[current["position"].ne(2)])["calendar_1_2"])


def test_rate_change_series_uses_root_source_and_leaves_switch_and_missing_session_blank():
    days = [date(2023, 4, day) for day in (13, 14, 17, 18, 19)]
    ge = [_row(day, "GE", "2023-09", 1, 500 + i) for i, day in enumerate(days[:2])]
    sr3 = [_row(day, "SR3", "2023-12", 1, 400 + 2 * i) for i, day in enumerate(days)]
    frame = pd.DataFrame([*ge, *sr3])
    joined = three_month_stir_changes(frame, days[1])
    assert joined["source"].tolist() == ["GE", "GE", "SR3", "SR3", "SR3"]
    assert joined["available_at"].tolist() == [row["available_at"] for row in sr3]
    assert joined["change_bp"].isna().tolist() == [True, False, True, False, False]
    assert joined["change_bp"].dropna().tolist() == pytest.approx([1, 2, 2])

    # A known session with no ranking in the selected root does not carry a mark forward.
    frame.loc[frame["trade_date"].eq(days[3]), ["position", "rate_pct"]] = float("nan")
    assert three_month_stir_changes(frame, days[1])["change_bp"].dropna().tolist() == pytest.approx(
        [1]
    )
    with pytest.raises(ValueError, match="one root"):
        daily_structure_changes(pd.DataFrame(ge[-1:]), pd.DataFrame(sr3[2:3]))


def test_declared_source_series_is_causal():
    index = pd.date_range("2026-06-01", periods=15, freq="B", tz="UTC")
    series = pd.DataFrame({"GE": range(15), "SR3": range(15, 30)}, index=index)
    switch = index[7].date()

    def changes(frame):
        strip = pd.DataFrame(
            [
                _row(day.date(), root, "2026-09", 1, rate)
                for root in ("GE", "SR3")
                for day, rate in frame[root].items()
            ]
        )
        return three_month_stir_changes(strip, switch).set_index(frame.index)["change_bp"]

    assert_causal(changes, series)
