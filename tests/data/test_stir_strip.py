from datetime import date

import pandas as pd
import pytest

from ustalpha.data.stir_strip import (
    daily_structure_changes,
    strip_structures,
    three_month_stir_changes,
)
from ustalpha.eval.lookahead import assert_causal


def _row(day, root, key, position, rate_bp, *, family="quarterly", forward_position="same"):
    fwd = position if (forward_position == "same" and family == "quarterly") else forward_position
    if fwd == "same":
        fwd = None
    return {
        "trade_date": day,
        "root": root,
        "available_at": pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=41),
        "contract_key": f"{root}|{key}",
        "position": position,
        "forward_position": fwd,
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


def test_rate_change_series_uses_root_source_and_carries_across_unmarked_session():
    days = [date(2023, 4, day) for day in (13, 14, 17, 18, 19)]
    ge = [_row(day, "GE", "2023-09", 1, 500 + i) for i, day in enumerate(days[:2])]
    sr3 = [
        _row(day, "SR3", "2023-12", 2, 400 + 2 * i, forward_position=1)
        for i, day in enumerate(days)
    ]
    frame = pd.DataFrame([*ge, *sr3])
    joined = three_month_stir_changes(frame, days[1])
    assert joined["source"].tolist() == ["GE", "GE", "SR3", "SR3", "SR3"]
    assert joined["available_at"].tolist() == [row["available_at"] for row in sr3]
    assert joined["change_bp"].isna().tolist() == [True, False, True, False, False]
    assert joined["change_bp"].dropna().tolist() == pytest.approx([1, 2, 2])

    # Unmarked session (holiday/gap) is skipped: previous carries forward so day 19 spans day 18.
    frame.loc[frame["trade_date"].eq(days[3]), ["position", "forward_position", "rate_pct"]] = (
        float("nan")
    )
    spanned = three_month_stir_changes(frame, days[1])
    assert pd.isna(spanned.loc[spanned["trade_date"].eq(days[3]), "change_bp"].iloc[0])
    assert spanned["change_bp"].dropna().tolist() == pytest.approx([1, 4])

    # Unmarked session right after the switch date still leaves the switch boundary blank.
    frame_sw = pd.DataFrame([*ge, *sr3])
    frame_sw.loc[
        frame_sw["trade_date"].eq(days[2]), ["position", "forward_position", "rate_pct"]
    ] = float("nan")
    sw = three_month_stir_changes(frame_sw, days[1])
    assert sw["change_bp"].isna().tolist() == [True, False, True, True, False]
    assert sw["change_bp"].dropna().tolist() == pytest.approx([1, 2])

    with pytest.raises(ValueError, match="one root"):
        daily_structure_changes(pd.DataFrame(ge[-1:]), pd.DataFrame(sr3[2:3]))


def test_sr3_structures_use_forward_position_and_align_with_ge_at_switch():
    day = date(2022, 8, 1)
    # SR3 position=1 is an accruing stub (rate 999 bp) with forward_position=None.
    # Forward positions 1..16 live at raw positions 2..17 and match GE positions 1..16.
    sr3 = pd.DataFrame(
        [
            _row(day, "SR3", "stub", 1, 999.0, forward_position=None),
            *(
                _row(day, "SR3", f"q{k}", k + 1, 300.0 + k, forward_position=k)
                for k in range(1, 17)
            ),
        ]
    )
    ge = pd.DataFrame(
        [_row(day, "GE", f"q{k}", k, 300.0 + k, forward_position=k) for k in range(1, 17)]
    )
    sr3_struct = strip_structures(sr3)
    ge_struct = strip_structures(ge)

    assert sr3_struct["outright_1"] == pytest.approx(301.0)
    assert sr3_struct["pack_whites"] == pytest.approx(302.5)
    assert sr3_struct["pack_reds"] == pytest.approx(306.5)
    assert sr3_struct["pack_greens"] == pytest.approx(310.5)
    assert sr3_struct["pack_blues"] == pytest.approx(314.5)
    assert sr3_struct["bundle_4"] == pytest.approx(302.5)
    assert sr3_struct["bundle_8"] == pytest.approx(304.5)
    assert sr3_struct["bundle_12"] == pytest.approx(306.5)
    assert sr3_struct["fly_1_2_3"] == pytest.approx(0.0)
    assert sr3_struct["pack_fly_whites_reds_greens"] == pytest.approx(0.0)
    pd.testing.assert_series_equal(sr3_struct, ge_struct)

    with pytest.raises(ValueError, match="forward_position"):
        strip_structures(sr3.drop(columns=["forward_position"]))


def test_daily_structure_changes_weights_asof_t_minus_1_and_rate_bp_sign():
    before, after = date(2022, 9, 20), date(2022, 9, 21)
    # Each contract C_k moves by +k bp in rate (i.e. IMM price falls by k bp).
    # On `before`, forward positions 1..16 are C1..C16.
    # On `after` (roll day), C1 enters accrual (SR3: still marked with forward_position=None;
    # GE: expired/absent) and C2..C17 occupy forward positions 1..16.
    sr3_prior = pd.DataFrame(
        [
            _row(before, "SR3", "C0", 1, 300.0, forward_position=None),
            *(_row(before, "SR3", f"C{k}", k + 1, 400.0, forward_position=k) for k in range(1, 18)),
        ]
    )
    sr3_after = pd.DataFrame(
        [
            # C1 entered accrual on IMM Wednesday: position=1, forward_position=None, still marked
            _row(after, "SR3", "C1", 1, 401.0, forward_position=None),
            *(
                _row(after, "SR3", f"C{k}", k, 400.0 + k, forward_position=k - 1)
                for k in range(2, 18)
            ),
        ]
    )
    # Default weights_asof="t": red pack (fwd 5..8) uses C6..C9 -> mean(6,7,8,9) = +7.5 bp
    asof_t = daily_structure_changes(sr3_prior, sr3_after)
    assert asof_t["outright_1"] == pytest.approx(2.0)  # C2 rate rose 2 bp (IMM price fell 2 bp)
    assert asof_t["pack_whites"] == pytest.approx(3.5)  # mean(2,3,4,5)
    assert asof_t["pack_reds"] == pytest.approx(7.5)  # mean(6,7,8,9)

    # weights_asof="t-1": red pack uses prior's fwd 5..8 (C5..C8) -> mean(5,6,7,8) = +6.5 bp
    asof_prior = daily_structure_changes(sr3_prior, sr3_after, weights_asof="t-1")
    assert asof_prior["outright_1"] == pytest.approx(1.0)  # C1 still marked in accrual
    assert asof_prior["pack_whites"] == pytest.approx(2.5)  # mean(1,2,3,4)
    assert asof_prior["pack_reds"] == pytest.approx(6.5)  # mean(5,6,7,8)

    # For GE roll day, expired C1 is absent on `after`, so t-1 pack_whites is NaN while reds work
    ge_prior = pd.DataFrame(
        [_row(before, "GE", f"C{k}", k, 400.0, forward_position=k) for k in range(1, 18)]
    )
    ge_after = pd.DataFrame(
        [_row(after, "GE", f"C{k}", k - 1, 400.0 + k, forward_position=k - 1) for k in range(2, 18)]
    )
    ge_prior_chg = daily_structure_changes(ge_prior, ge_after, weights_asof="t-1")
    assert pd.isna(ge_prior_chg["pack_whites"])
    assert ge_prior_chg["pack_reds"] == pytest.approx(6.5)

    # three_month_stir_changes forwards weights_asof="t-1" identically
    stitched = three_month_stir_changes(
        pd.concat([sr3_prior, sr3_after], ignore_index=True),
        date(2022, 8, 1),
        structure="pack_reds",
        weights_asof="t-1",
    )
    assert stitched["change_bp"].dropna().tolist() == pytest.approx([6.5])

    with pytest.raises(ValueError, match="weights_asof"):
        daily_structure_changes(sr3_prior, sr3_after, weights_asof="t+1")  # type: ignore[arg-type]


def test_declared_source_series_is_causal():
    index = pd.date_range("2026-06-01", periods=15, freq="B", tz="UTC")
    series = pd.DataFrame({"GE": range(15), "SR3": range(15, 30)}, index=index)
    switch = index[7].date()
    holiday = index[10].date()

    def changes(frame):
        rows = []
        for root in ("GE", "SR3"):
            for day, rate in frame[root].items():
                is_hol = day.date() == holiday
                rows.append(
                    _row(
                        day.date(),
                        root,
                        "2026-09",
                        None if is_hol else (1 if root == "GE" else 2),
                        float("nan") if is_hol else rate,
                        forward_position=None if is_hol else 1,
                    )
                )
        strip = pd.DataFrame(rows)
        return three_month_stir_changes(strip, switch).set_index(frame.index)["change_bp"]

    assert_causal(changes, series)
