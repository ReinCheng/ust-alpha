from math import exp, sqrt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.integrate import quad
from scripts.build_es_option_tail import build

from scripts import build_es_option_tail
from ustalpha.eval.lookahead import assert_causal
from ustalpha.factors.es_option_tail import (
    deamericanize_strikes,
    early_exercise_audit,
    expiry_panel,
    left_jump_variation,
    mark_strikes,
    monthly_panel,
    stale_settlements,
)
from ustalpha.factors.option_early_exercise import american_futures_early_exercise_premium
from ustalpha.factors.option_iv import black76_implied_volatility, black76_price


def test_black76_round_trip_with_variable_effr() -> None:
    strikes = [95.0, 100.0, 106.0]
    years = [8 / 365, 30 / 365, 45 / 365]
    vols = [0.2, 0.4, 0.21]
    sides = [True, False, True]
    rates = [-0.002, 0.01, 0.05]
    premium = black76_price(100.0, strikes, years, vols, sides, rate=rates)
    recovered = black76_implied_volatility(premium, 100.0, strikes, years, sides, rate=rates)
    np.testing.assert_allclose(recovered, vols, atol=1e-10, rtol=0)


def test_early_exercise_premium_matches_baw_table_iii() -> None:
    future, strike, years, vol, rate = [100.0, 110.0], 100.0, 0.5, 0.2, 0.08
    european = black76_price(future, strike, years, vol, False, rate=rate)
    premium = american_futures_early_exercise_premium(future, strike, years, vol, False, rate=rate)
    # Barone-Adesi and Whaley (1987), Table III, quadratic approximation rounded to cents.
    np.testing.assert_allclose(european + premium, [5.48, 2.15], atol=0.005, rtol=0)
    assert (premium > 0).all()
    assert (
        american_futures_early_exercise_premium(future, strike, years, vol, False, rate=0) == 0
    ).all()


def test_ljv_recovers_known_exponential_jump_integral() -> None:
    future, years, atm, rate = 100.0, 30 / 365, 0.2, 0.05
    alpha, phi = 5.0, 2.0
    k = np.array([-0.04, -0.18, -0.22, -0.25, -0.32, -0.40])
    prices = (
        exp(-rate * years) * years * future * phi * np.exp((1 + alpha) * k) / (alpha * (1 + alpha))
    )
    prices[0] *= 10  # Inside the three-sigma cutoff. This mark cannot affect the fit.
    result = left_jump_variation(
        future * np.exp(k),
        prices,
        future_px=future,
        time_years=years,
        atm_iv_ann=atm,
        rate_ann=rate,
    )
    integrated, _ = quad(lambda x: x**2 * phi * exp(alpha * x), -np.inf, -3 * atm * sqrt(years))
    assert result.ljv == pytest.approx(years * integrated, rel=1e-10)
    assert result.strikes == 5
    assert result.used_positions == (1, 2, 3, 4, 5)
    too_few = left_jump_variation(
        future * np.exp(k[:-1]),
        prices[:-1],
        future_px=future,
        time_years=years,
        atm_iv_ann=atm,
        rate_ann=rate,
    )
    assert np.isnan(too_few.ljv)
    assert too_few.strikes == 4


def _quality_fixture() -> pd.DataFrame:
    index = pd.bdate_range("2022-11-15 20:00", periods=12, tz="UTC")
    return pd.DataFrame(
        {
            "session_number": np.arange(len(index)),
            "trade_date": index.tz_localize(None).normalize(),
            "expiry_at": pd.Timestamp("2022-12-16 21:00", tz="UTC"),
            "underlying": "ESZ2",
            "underlying_id": "1",
            "option_root": "EW3",
            "series": "EW3Z2",
            "instrument_id": "5",
            "raw_symbol": "EW3Z2 P90",
            "strike_px": 90.0,
            "side": "P",
            "time_years": 30 / 365,
            "rate_ann": 0.0,
            "settle_px": 1.0,
            "future_settle_px": [100.0] * 4 + [101.0] * 8,
            "available_at": index + pd.Timedelta(hours=2),
            "settle_at": index,
            "future_settle_at": index,
            "settle_flags": 3,
        },
        index=index,
    )


def test_stale_zero_floor_and_parity_flags() -> None:
    data = _quality_fixture()
    quotes = pd.concat(
        [
            data,
            data.assign(raw_symbol="EW3Z2 P80", instrument_id="6", strike_px=80.0, settle_px=0.0),
            data.assign(raw_symbol="EW3Z2 P70", instrument_id="7", strike_px=70.0, settle_px=0.05),
            data.assign(raw_symbol="EW3Z2 C90", instrument_id="8", side="C", settle_px=12.0),
        ],
        ignore_index=True,
    )
    marked = mark_strikes(quotes)
    base = marked.loc[marked["instrument_id"].eq("5")]
    assert not base["stale"].iloc[:4].any()
    assert base["stale"].iloc[4]
    assert not base["stale"].iloc[8:].any()  # F is static over this five-session window.
    assert marked.loc[marked["instrument_id"].eq("6"), "zero_settlement"].all()
    assert marked.loc[marked["instrument_id"].eq("7"), "minimum_tick"].all()
    assert marked["parity_checked"].sum() == 24
    assert marked["parity_break"].sum() == 8
    gap = data.drop(data.index[3])
    assert not stale_settlements(gap).any()
    assert_causal(stale_settlements, data)


def _calendar(dates: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": dates.tz_localize(None),
            "is_month_end": True,
            "valuation_at": dates + pd.Timedelta(hours=20),
            "available_at": dates + pd.Timedelta(hours=22),
        }
    )


def _interpolation_fixture(dates: pd.DatetimeIndex, ljv_scale: np.ndarray) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "trade_date": dates.tz_localize(None).repeat(2),
            "available_at": (dates + pd.Timedelta(hours=22)).repeat(2),
            "option_root": "EW",
            "series": "EWQ2",
            "underlying": "ESU2",
            "underlying_id": 1,
            "time_to_expiry_days": np.tile([20, 40], len(dates)),
            "atm_iv_ann": np.tile([0.2, 0.3], len(dates)),
            "put25_iv_ann": np.tile([0.25, 0.35], len(dates)),
            "ljv": np.tile([0.001, 0.003], len(dates)) * ljv_scale.repeat(2),
            "atm_strikes_used": 2,
            "put25_strikes_used": 2,
            "ljv_strikes_used": 6,
            "missing_future": False,
            "missing_rate": False,
            "too_few_tail_strikes": False,
            "invalid_ljv_fit": False,
            "deamericanized": False,
            "stale_marks": 0,
            "parity_pairs": 10,
            "parity_breaks": 0,
            "marked_tail_puts": 10,
            "zero_tail_settlements": 0,
            "floor_tail_settlements": 0,
        }
    )


def test_month_end_bracket_interpolates_variation_and_never_fills_gaps() -> None:
    dates = pd.date_range("2022-01-31", periods=3, freq="BME", tz="UTC")
    expiries = _interpolation_fixture(dates[[0, 2]], np.ones(2))
    # The third month has an exact 30-day mark. The second has no listed options.
    expiries.loc[2, "time_to_expiry_days"] = 30
    table = monthly_panel(_calendar(dates), expiries)
    near_atm = sqrt((20 * 0.2**2 + 40 * 0.3**2) / 60)
    near_put25 = sqrt((20 * 0.25**2 + 40 * 0.35**2) / 60)
    assert table.loc[0, "atm_iv_30d_ann"] == pytest.approx(near_atm)
    assert table.loc[0, "put25_skew_30d_iv_ann"] == pytest.approx(near_put25 - near_atm)
    assert table.loc[0, "ljv_30d"] == pytest.approx(0.002)
    assert table.loc[0, "left_tail_vol_30d_ann"] == pytest.approx(sqrt(0.002 * 365 / 30))
    assert table["ljv_expiries_used"].tolist() == [2, 0, 1]
    assert table["ljv_strikes_used"].tolist() == [12, 0, 6]
    assert not table["ljv_extrapolated"].any()
    for measure in ("atm", "ljv", "put25"):
        low, high = f"{measure}_tenor_low_days", f"{measure}_tenor_high_days"
        assert table.loc[0, [low, high]].tolist() == [20, 40]
        assert table.loc[1, [low, high]].isna().all()
        assert table.loc[2, [low, high]].tolist() == [30, 30]
    assert table.loc[1, "no_ljv_bracket"]
    assert np.isnan(table.loc[1, "ljv_30d"])
    assert table.loc[2, "ljv_30d"] == pytest.approx(0.001)
    # A revised snapshot on the same trade date is still too late for this observation.
    late = expiries.assign(available_at=lambda d: d["available_at"] + pd.Timedelta(seconds=1))
    assert monthly_panel(_calendar(dates), late)["no_ljv_bracket"].all()


@pytest.mark.parametrize(("tenors", "nearest"), [([20, 25], 1), ([48, 70], 0)])
def test_month_end_uses_nearest_valid_expiry_on_one_side(tenors: list[int], nearest: int) -> None:
    dates = pd.DatetimeIndex([pd.Timestamp("2022-01-31", tz="UTC")])
    expiries = _interpolation_fixture(dates, np.ones(1)).assign(
        time_to_expiry_days=tenors,
        put25_iv_ann=[0.25, 0.39],
        ljv_strikes_used=[5, 7],
    )
    invalid = expiries.iloc[[0]].assign(
        time_to_expiry_days=30, ljv=np.nan, atm_iv_ann=np.nan, put25_iv_ann=np.nan
    )
    candidates = pd.concat([expiries, invalid], ignore_index=True).astype(
        {"ljv": "Float64", "atm_iv_ann": "Float64", "put25_iv_ann": "Float64"}
    )
    selected = expiries.iloc[nearest]
    row = monthly_panel(_calendar(dates), candidates).iloc[0]
    assert row["ljv_30d"] == pytest.approx(selected["ljv"] * 30 / tenors[nearest])
    assert row["atm_iv_30d_ann"] == pytest.approx(selected["atm_iv_ann"])
    assert row["put25_skew_30d_iv_ann"] == pytest.approx(
        selected["put25_iv_ann"] - selected["atm_iv_ann"]
    )
    for measure in ("atm", "ljv", "put25"):
        assert row[f"{measure}_tenor_low_days"] == tenors[nearest]
        assert row[f"{measure}_tenor_high_days"] == tenors[nearest]
        assert row[f"{measure}_strikes_used"] == selected[f"{measure}_strikes_used"]
        assert row[f"{measure}_expiries_used"] == 1
        assert row[f"{measure}_extrapolated"]
        assert row[f"no_{measure}_bracket"]


def test_put_skew_uses_atm_from_its_own_selected_expiry() -> None:
    dates = pd.DatetimeIndex([pd.Timestamp("2022-01-31", tz="UTC")])
    expiries = _interpolation_fixture(dates, np.ones(1)).assign(put25_iv_ann=[np.nan, 0.35])
    row = monthly_panel(_calendar(dates), expiries).iloc[0]
    assert row["atm_expiries_used"] == 2
    assert row["atm_strikes_used"] == 4
    assert row["put25_extrapolated"]
    assert row["put25_tenor_low_days"] == row["put25_tenor_high_days"] == 40
    assert row["put25_atm_strikes_used"] == 2
    assert row["put25_skew_30d_iv_ann"] == pytest.approx(0.35 - 0.30)


def test_monthly_ljv_is_causal() -> None:
    dates = pd.date_range("2022-01-31", periods=12, freq="BME", tz="UTC")
    data = pd.DataFrame({"scale": np.arange(1, 13, dtype=float)}, index=dates)

    def measure(frame: pd.DataFrame) -> pd.DataFrame:
        stamps = pd.DatetimeIndex(frame.index)
        expiries = _interpolation_fixture(stamps, frame["scale"].to_numpy())
        return monthly_panel(_calendar(stamps), expiries).set_axis(stamps)

    assert_causal(measure, data)


def _put_curve(strikes: np.ndarray, future: float, years: float, rate: float) -> np.ndarray:
    alpha, phi = 8.0, 5.0
    return (
        exp(-rate * years)
        * years
        * future
        * phi
        * (strikes / future) ** (1 + alpha)
        / (alpha * (1 + alpha))
    )


def _write_es_archive(
    data: Path, series: str, trade_date: pd.Timestamp, expiry: pd.Timestamp
) -> None:
    root = series[:-2]
    exercise_code = "A" if root == "ES" else "E"
    listed = pd.Timestamp("2024-04-29 20:00", tz="UTC")
    tenor = (expiry - trade_date).days
    settle = trade_date + pd.Timedelta(hours=20, minutes=5)
    late = trade_date + pd.Timedelta(hours=22, minutes=1)
    future, years, rate = 1000.0, tenor / 365, 0.05
    near = np.array([1000.0, 975.0, 950.0])
    tail = np.array([825.0, 810.0, 795.0, 780.0, 765.0])
    instruments = pd.DataFrame(
        {
            "strike_price": np.r_[near, tail, 700.0, future],
            "root": root,
            "instrument_class": ["P"] * 9 + ["C"],
        }
    )
    instruments["instrument_id"] = instruments.index + 10
    instruments["raw_symbol"] = (
        series
        + " "
        + instruments["instrument_class"]
        + instruments["strike_price"].astype(int).astype(str)
    )
    definitions = instruments.assign(
        ts_event=listed,
        ts_recv=listed,
        activation=listed,
        expiration=expiry,
        underlying_id=1,
        underlying="ESM4",
        cfi=lambda d: "O" + d["instrument_class"] + exercise_code + "FPS",
        security_update_action="A",
        leg_index=0,
    )
    definitions = pd.concat(
        [
            definitions,
            definitions.iloc[[0]].assign(ts_event=late, ts_recv=late, underlying_id=2),
            definitions.iloc[[1]].assign(
                instrument_id=100, raw_symbol=f"{series} P975-{series} P950"
            ),
            definitions.iloc[[1]].assign(
                instrument_id=101, cfi="OPEFPS" if exercise_code == "A" else "OPAFPS"
            ),
        ],
        ignore_index=True,
    )
    premiums = np.r_[
        black76_price(future, near, years, 0.2, False, rate=rate),
        _put_curve(tail, future, years, rate),
        0.0,
        black76_price(future, future, years, 0.2, True, rate=rate),
    ]
    stats = (
        instruments[["root", "instrument_id", "raw_symbol"]]
        .rename(columns={"raw_symbol": "symbol"})
        .assign(
            ts_ref=trade_date,
            ts_recv=settle,
            stat_type=3,
            stat_flags=2,
            update_action=1,
            sequence=1,
            year=2024,
            price=premiums,
            quantity=np.nan,
        )
    )
    stats = pd.concat(
        [
            stats,
            stats.iloc[[0]].assign(ts_recv=late, price=40.0, stat_flags=3),
            stats.iloc[[0]].assign(stat_type=9, price=np.nan, quantity=12),
            stats.iloc[[0]].assign(root="ES", instrument_id=1, symbol="ESM4", price=future),
            stats.iloc[[0]].assign(root="ES", instrument_id=2, symbol="ESM4", price=future + 100),
        ],
        ignore_index=True,
    )
    sessions = pd.DataFrame(
        {
            "root": "ES",
            "session_date": [pd.Timestamp("2023-12-29").date(), trade_date.date()],
            "volume": 1,
        }
    )
    for rel, table in (
        ("norm/v1/definition", definitions),
        ("norm/v1/statistics", stats),
        ("ref/v1/session_volume", sessions),
    ):
        directory = data / rel
        directory.mkdir(parents=True)
        table.to_parquet(directory / "part.parquet", index=False)
    (data / "macro").mkdir()
    previous = (trade_date - pd.Timedelta(days=1)).date()
    (data / "macro" / "effr.csv").write_text(f"date,effr\n{previous},5\n{trade_date.date()},9\n")


@pytest.mark.parametrize(
    ("series", "trade_day", "expiry_day", "family"),
    [
        ("ESK4", "2024-04-30", "2024-05-17", "serial_monthly"),
        ("ESM4", "2024-05-31", "2024-06-21", "quarterly"),
    ],
)
def test_builder_joins_dated_es_and_excludes_late_settlements(
    tmp_path: Path, series: str, trade_day: str, expiry_day: str, family: str
) -> None:
    data = tmp_path / "archive"
    trade_date = pd.Timestamp(trade_day, tz="UTC")
    expiry = pd.Timestamp(expiry_day, tz="UTC") + pd.Timedelta(hours=20)
    tenor = (expiry - trade_date).days
    _write_es_archive(data, series, trade_date, expiry)
    panel = tmp_path / "panel"
    build(data, panel)
    strikes = pd.read_parquet(panel / "strikes")
    assert len(strikes) == 10
    assert strikes["exercise_style"].eq("american").all()
    assert strikes["family"].eq(family).all()
    assert strikes["zero_settlement"].sum() == 1
    assert strikes["future_settle_px"].eq(1000).all()
    assert strikes["rate_ann"].eq(0.05).all()
    assert strikes["settle_at"].eq(trade_date + pd.Timedelta(hours=20, minutes=5)).all()
    assert strikes["open_interest"].dropna().tolist() == [12]
    expiries = expiry_panel(strikes)
    assert expiries["exercise_style"].tolist() == ["american"]
    assert expiries["ljv_strikes_used"].tolist() == [5]
    assert expiries["atm_iv_ann"].item() == pytest.approx(0.2)
    audit = early_exercise_audit(strikes)
    assert len(audit) == 5
    assert audit["premium_fraction"].gt(0).all()
    assert audit["iv_change_vol_points"].gt(0).all()
    adjusted = deamericanize_strikes(strikes)
    assert adjusted["deamericanized"].sum() == 9
    assert (adjusted["iv_ann"] < strikes["iv_ann"]).any()
    assert adjusted["settle_px"].equals(strikes["settle_px"])
    monthly = pd.read_parquet(panel / "monthly.parquet")
    assert monthly["no_option_expiries"].tolist() == [True, False]
    assert monthly["ljv_30d"].iloc[-1] == pytest.approx(expiries["ljv"].item() * 30 / tenor)
    assert monthly["ljv_extrapolated"].tolist() == [False, True]
    assert monthly["atm_iv_30d_ann"].iloc[-1] == pytest.approx(0.2)
    assert monthly["put25_skew_30d_iv_ann"].iloc[-1] == pytest.approx(0.0, abs=1e-10)


def test_builder_calendar_days_window(tmp_path: Path) -> None:
    data = tmp_path / "archive"
    _write_es_archive(
        data,
        "ESM4",
        pd.Timestamp("2024-04-30", tz="UTC"),
        pd.Timestamp("2024-06-21 20:00", tz="UTC"),
    )
    for name, window, expected_tenors in (
        ("default", {}, [52]),
        ("inclusive", {"min_days": 52, "max_days": 52}, [52]),
        ("shorter", {"max_days": 51}, []),
        ("longer", {"min_days": 53}, []),
    ):
        panel = tmp_path / name
        build(data, panel, **window)
        expiries = pd.read_parquet(panel / "expiries")
        assert expiries["time_to_expiry_days"].tolist() == expected_tenors


def test_builder_excludes_european_expiries(tmp_path: Path) -> None:
    data = tmp_path / "archive"
    _write_es_archive(
        data,
        "E5DK4",
        pd.Timestamp("2024-04-30", tz="UTC"),
        pd.Timestamp("2024-05-30 20:00", tz="UTC"),
    )
    panel = tmp_path / "panel"
    build(data, panel)
    assert pd.read_parquet(panel / "instruments.parquet").empty
    assert pd.read_parquet(panel / "monthly.parquet")["no_option_expiries"].all()


def test_builder_keeps_black76_when_early_exercise_audit_exceeds_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "archive"
    _write_es_archive(
        data,
        "ESK4",
        pd.Timestamp("2024-04-30", tz="UTC"),
        pd.Timestamp("2024-05-17 20:00", tz="UTC"),
    )
    monkeypatch.setattr(build_es_option_tail, "IV_SHIFT_LIMIT_VOL_POINTS", 0.0)
    panel = tmp_path / "panel"
    build(data, panel)
    output = capsys.readouterr()
    assert len(output.out.splitlines()) == 1
    assert "Years with P95 IV reduction above 0 vol points: 1" in output.err
    expiries = pd.read_parquet(panel / "expiries")
    assert expiries["deamericanized"].tolist() == [False]
    assert expiries["ljv_strikes_used"].tolist() == [5]
    strikes = pd.read_parquet(panel / "strikes")
    assert strikes["european_equivalent_px"].equals(strikes["settle_px"])
