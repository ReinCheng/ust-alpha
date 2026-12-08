"""Known-answer clocks, signs, and sample boundaries for the batch 16 sleeves."""

import io
from datetime import date, time

import numpy as np
import pandas as pd
import pytest
import screen_b16_codex as screen

from ustalpha.data.funding import ny_to_utc
from ustalpha.eval.lookahead import assert_causal
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen import HoldoutSealedError, marks, simulate, treasury
from ustalpha.screen.engine import LegMarks


def utc(value: str) -> pd.Timestamp:
    """Parse a synthetic UTC timestamp."""
    return pd.Timestamp(value, tz="UTC")


def fridays(tuesdays: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Synthetic ordinary CFTC release times from weekly observation labels."""
    return pd.DatetimeIndex(ny_to_utc(pd.Series(tuesdays + pd.Timedelta(days=3)), time(15, 30)))


def tff_rows(signal: pd.Series) -> pd.DataFrame:
    """Build a six-root CFTC basket with the same signed raw position in ZT in both categories."""
    release = pd.DatetimeIndex(signal.index)
    asof = release.tz_convert(marks.NY).tz_localize(None).normalize()
    asof = (asof - pd.Timedelta(days=3)).tz_localize("UTC")
    return pd.concat(
        [
            pd.DataFrame(
                {
                    "report_date": asof,
                    "available_at": release,
                    "contract": root,
                    "asset_mgr_long_contracts": signal.to_numpy() if root == "ZT" else 0.0,
                    "asset_mgr_short_contracts": 0.0,
                    "lev_money_long_contracts": signal.to_numpy() if root == "ZT" else 0.0,
                    "lev_money_short_contracts": 0.0,
                }
            )
            for root in screen.TFF_ROOTS
        ],
        ignore_index=True,
    )


def curve_rows() -> pd.DataFrame:
    """Flat synthetic par curves on either side of the risk helper's basket boundary."""
    return pd.DataFrame(
        {
            **{f"SVENPY{year:02d}": [2.0, 7.0] for year in range(1, 31)},
            "date": [utc("2015-01-01"), utc("2015-01-02")],
            "available_at": [utc("2015-01-15"), utc("2016-03-09")],
        }
    )


def test_tff_release_filter_and_four_calendar_weeks() -> None:
    """Use the Friday after the as-of date, dropping unconfirmed holiday or shutdown delays."""
    reports = pd.DataFrame(
        {
            "report_date": [
                utc("2018-03-06"),
                utc("2018-03-13"),
                utc("2018-11-20"),
                utc("2018-12-24"),
            ],
            "available_at": [
                utc("2018-03-09 20:30"),
                utc("2018-03-16 19:30"),
                utc("2018-11-26 20:30"),
                utc("2019-03-08 20:30"),
            ],
            "release_estimated": [False, False, False, True],
        }
    )
    assert screen.ordinary_cot(reports).index.to_list() == [0, 1]
    levels = pd.Series(
        [1.0, 2.0, 3.0, 5.0, 6.0],
        index=pd.to_datetime(
            ["2018-01-03", "2018-01-09", "2018-01-16", "2018-01-30", "2018-02-13"], utc=True
        ),
    )
    changes = screen.four_week_change(levels)
    assert changes.dropna().to_list() == [4.0, 3.0]
    assert changes.notna().to_list() == [False, False, False, True, True]


def test_tffam_full_basket_sign_warmup_and_causality() -> None:
    """The first complete 156-change window buys on AM flow and sells on the same LF flow."""
    days = pd.date_range("2016-03-08", periods=170, freq="W-TUE", tz="UTC")
    releases = fridays(days)
    signal = pd.Series(0.0, index=releases)
    signal.iloc[159] = 100.0
    signal.iloc[160] = -100.0
    rows = tff_rows(signal)
    curve = curve_rows()
    sides = screen.tffam_sides(rows, curve)
    assert sides.iloc[:159].isna().all().all()
    assert sides.iloc[159:161].to_numpy().tolist() == [[1.0, -1.0], [-1.0, 1.0]]
    assert sides.index.equals(releases)
    incomplete = rows.loc[~(rows["contract"].eq("TN") & rows["report_date"].eq(days[0]))]
    assert screen.tffam_sides(incomplete, curve).iloc[159].isna().all()

    def feature(frame: pd.DataFrame) -> pd.DataFrame:
        return screen.tffam_sides(tff_rows(frame["contracts"]), curve)

    assert_causal(feature, signal.to_frame("contracts"))


def test_tffam_dv01_waits_for_the_curve_publication() -> None:
    """A stale observation's late revision enters the proxy on its documented release day."""
    curve = curve_rows()
    days = pd.DatetimeIndex([utc("2016-03-08"), utc("2016-03-09")])
    weights = screen.contract_dv01_usd(days, curve)
    earlier = screen.contract_dv01_usd(days, curve.iloc[:1])
    pd.testing.assert_series_equal(weights.iloc[0], earlier.iloc[0])
    assert weights.iloc[1]["ZB"] != earlier.iloc[1]["ZB"]
    expected_zt = futures_dv01_bp_series("ZT", days[:1], curve=curve.iloc[:1]).iloc[0] * 20.0
    assert weights.iloc[0]["ZT"] == pytest.approx(expected_zt)


def test_tffstir_uses_open_interest_separate_roots_and_the_switch() -> None:
    """A GE top decile is short before the switch and an SR3 bottom decile is long after."""
    days = pd.date_range(end="2022-06-07", periods=157, freq="W-TUE", tz="UTC")
    releases = fridays(days)
    rows = pd.concat(
        [
            pd.DataFrame(
                {
                    "contract": root,
                    "report_date": days,
                    "available_at": releases,
                    "lev_money_long_contracts": 5.0,
                    "lev_money_short_contracts": 10.0,
                    "open_interest_contracts": [100.0] * 155 + oi,
                }
            )
            for root, oi in (("GE", [1000.0, 1000.0]), ("SR3", [10.0, 10.0]))
        ],
        ignore_index=True,
    )
    sides = screen.tffstir_sides(rows)
    assert sides.iloc[:155].isna().all().all()
    assert sides.iloc[155:].to_numpy().tolist() == [[-1.0, -1.0], [1.0, 1.0]]
    assert sides.index[-1] == utc("2022-06-10 19:30")
    assert screen.CARDS[1].primary.legs["reds"].pack == (5, 8)
    assert screen.CARDS[1].secondary.legs["whites"].pack == (1, 4)

    def feature(frame: pd.DataFrame) -> pd.Series:
        return screen.stir_side(frame["net_share"])

    assert_causal(feature, pd.DataFrame({"net_share": np.linspace(-1, 1, 170)}))


def dealer_rows(skew: pd.Series, era: str) -> pd.DataFrame:
    """Build coupon-bucket observations, with long-end bins published one day after the belly."""
    release = pd.DatetimeIndex(skew.index)
    asof = (release - pd.Timedelta(days=8)).normalize()
    belly, *long_end = screen.DEALER_KEYS[era]
    return pd.concat(
        [
            pd.DataFrame(
                {
                    "series_break": era,
                    "asof_date": asof,
                    "keyid": key,
                    "value_usd_mn": 0.0 if key == belly else skew.to_numpy() / len(long_end),
                    "available_at": release - pd.Timedelta(days=int(key == belly)),
                }
            )
            for key in (belly, *long_end)
        ],
        ignore_index=True,
    )


def test_frinv_reset_latest_bucket_and_literal_sign() -> None:
    """The 52nd complete release enables the flattener and each reporting break restarts warm-up."""
    clocks = [
        pd.date_range(start, periods=52, freq="W-THU", tz="UTC")
        for start in ("2013-04-11 20:15", "2021-12-30 20:15")
    ]
    runs = (
        dealer_rows(pd.Series([0.0] * 51 + [last], index=clock), era)
        for clock, era, last in zip(clocks, ("SBN2013", "SBN2022"), (100.0, -100.0), strict=True)
    )
    releases = screen.frinv_sides(pd.concat(runs, ignore_index=True))
    triggers = releases.sides.dropna()
    assert triggers.index.to_list() == [c[-1] for c in clocks]
    assert triggers["H1"].to_list() == [1.0, -1.0]
    assert releases.coverage["by_series_break"]["SBN2022"]["weeks_with_z_score"] == 1
    target = screen.hold_targets(
        triggers["H1"].iloc[:1],
        pd.date_range(clocks[0][-1] + pd.Timedelta(days=1), periods=6, freq="B"),
        5,
        {"ZB": 1, "ZF": -1},
    )
    assert target.iloc[:, :].to_numpy().tolist() == [[1.0, -1.0]] * 5 + [[0.0, 0.0]]

    def feature(frame: pd.DataFrame) -> pd.DataFrame:
        return screen.frinv_sides(dealer_rows(frame["skew"], "SBN2022")).sides

    assert_causal(
        feature,
        pd.DataFrame(
            {"skew": np.arange(65.0)},
            index=pd.date_range("2021-08-05 20:15", periods=65, freq="W-THU", tz="UTC"),
        ),
    )


def test_custody_release_holiday_and_known_signs() -> None:
    """Use Thursday at 16:30 New York, and move Thanksgiving to the next federal business day."""
    raw = pd.DataFrame(
        {
            "observation_date": ["2018-03-07", "2018-03-14", "2018-11-21"],
            "WMTSECL1": [100.0, 0.0, 200.0],
        }
    )
    released = screen.custody_levels(raw)
    assert released["available_at"].to_list() == [
        utc("2018-03-08 21:30"),
        utc("2018-03-15 20:30"),
        utc("2018-11-23 21:30"),
    ]
    assert pd.isna(released["level_usd_mn"].iloc[1])
    days = pd.date_range("2016-01-06", periods=170, freq="W-WED", tz="UTC")
    levels = screen.custody_levels(
        pd.DataFrame(
            {
                "observation_date": days,
                "WMTSECL1": [1000.0] * 159 + [1100.0, 900.0] + [1000.0] * 9,
            }
        )
    )
    sides = screen.custody_sides(levels)
    assert sides.iloc[:159].isna().all().all()
    assert sides.iloc[159:161].to_numpy().tolist() == [[1.0, 1.0], [-1.0, -1.0]]
    assert sides.index.equals(pd.DatetimeIndex(levels["available_at"]))

    def feature(frame: pd.DataFrame) -> pd.DataFrame:
        asof = levels.index[: len(frame)]
        selected = frame.assign(available_at=frame.index).set_axis(asof)
        return screen.custody_sides(selected)

    assert_causal(feature, levels.set_index("available_at"))


def test_execution_is_strict_and_holds_five_marked_returns() -> None:
    """A decision on a mark waits for the next mark, even through a missing calendar session."""
    clock = pd.date_range("2018-05-21 19:00", periods=11, freq="B", tz="UTC").delete(5)
    sides = pd.Series([1.0, 0.0], index=[clock[1], clock[3] + pd.Timedelta(minutes=30)])
    target = screen.hold_targets(sides, clock, 5, {"ZN": 1})
    unit_marks = LegMarks(
        session_date=tuple(clock.date),
        mark_ns=clock.as_unit("ns").asi8,
        long_ret_bp=np.ones(len(clock)),
        roll_fraction=np.zeros(len(clock)),
        order_cost_bp=np.zeros(len(clock)),
    )
    sim = simulate(target, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": unit_marks})
    assert sim.daily["units_ZN"].to_list() == [0.0, 0.0] + [1.0] * 5 + [0.0] * 3
    assert sim.trades["gross_bp"].to_list() == [5.0]


def test_latest_trigger_restarts_the_clock_and_same_mark_last_wins() -> None:
    """Overlapping windows use one unit and reverse at the newest eligible release."""
    clock = pd.date_range("2018-05-21 19:00", periods=18, freq="B", tz="UTC")
    released = clock[[0, 2, 3, 3]] + pd.to_timedelta([30, 30, 30, 45], unit="min")
    sides = pd.Series([1.0, 1.0, 1.0, -1.0], index=released)
    target = screen.hold_targets(sides, clock, 10, {"reds": 1})
    assert target["reds"].to_list() == [0.0] + [1.0] * 3 + [-1.0] * 10 + [0.0] * 4
    assert target.index[4] == released[-1]


def test_csv_cutoff_stops_before_sealed_values() -> None:
    """The CSV reader reads at most the date prefix of the first out-of-bound record."""
    data = io.StringIO("observation_date,WMTSECL1\n2022-12-28,22\n2023-01-04,SEALED\n")
    frame = screen.bounded_csv(data, date(2022, 12, 31), "observation_date")
    assert frame["WMTSECL1"].to_list() == [22]
    assert data.read(1) == ","
    with pytest.raises(HoldoutSealedError, match="CSV bound"):
        screen.bounded_csv(io.StringIO(""), date(2023, 1, 1), "observation_date")
