from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
from scripts.build_swap_curve import Build, build

from ustalpha.data import swaps

_DAY = pd.Timestamp("2025-06-18", tz="UTC")
_MARK = pd.Timestamp("2025-06-18 19:00", tz="UTC")


def _strip(day=_DAY, root="SR3", mark="15:00", *, quarters=40, zero_rate=0.04):
    imms = pd.date_range(day, periods=3 * quarters + 1, freq="WOM-3WED")[::3]
    fractions = np.diff(imms.to_numpy(dtype="datetime64[D]")).astype(float) / 360
    # Back out futures prices from an independent continuously compounded curve.
    prices = 100 * (1 - np.expm1(zero_rate * fractions) / fractions)
    return pd.DataFrame(
        {
            "date": day,
            "root": root,
            "mark": mark,
            "imm_start": imms[:-1],
            "symbol": [f"{root}{i}" for i in range(quarters)],
            "price_px": prices,
            "open_interest": swaps.MIN_OPEN_INTEREST,
            "available_at": _MARK,
        }
    )


def test_strip_discounts_and_annual_par_rate():
    curve = swaps.strip_par_rates(_strip())
    assert swaps.imm_date(2025, 6) == date(2025, 6, 18)
    assert curve["tenor_years"].tolist() == list(swaps.TENORS)
    ten_year = curve.iloc[-1]
    payments = np.array(
        [(date(year, 6, 18) - _DAY.date()).days / 360 for year in range(2026, 2036)]
    )
    expected_discounts = np.exp(-0.04 * payments)
    expected_annuity = float(expected_discounts @ np.diff(np.r_[0, payments]))
    assert ten_year.discount_factor == pytest.approx(expected_discounts[-1])
    assert ten_year.rate_bp == pytest.approx(
        10_000 * (1 - expected_discounts[-1]) / expected_annuity
    )
    assert 12 < ten_year.convexity_bias_bp < 18
    assert ten_year.primary_benchmark


def test_liquidity_gap_cuts_off_tail_and_deferred_updates_respect_tenor():
    quotes = _strip(mark="settlement")
    late = _MARK + pd.Timedelta(hours=2)
    quotes.loc[10, "available_at"] = late
    quotes.loc[13, "open_interest"] = swaps.MIN_OPEN_INTEREST - 1
    curve = swaps.strip_par_rates(quotes)
    assert curve["tenor_years"].tolist() == [2, 3]
    assert curve["available_at"].tolist() == [_MARK, late]

    changed = quotes.copy()
    changed.loc[10:, "price_px"] += 0.5
    assert swaps.strip_par_rates(changed).iloc[0].rate_bp == curve.iloc[0].rate_bp
    assert swaps.strip_par_rates(quotes.drop(index=0)).empty


def test_libor_convention_and_switch():
    before = pd.Timestamp("2023-03-15", tz="UTC")
    libor_quotes = _strip(before, "GE", quarters=12)
    sofr_quotes = _strip(before, "SR3", quarters=12)
    both = swaps.strip_par_rates(pd.concat([libor_quotes, sofr_quotes]))
    assert both.loc[both["primary_benchmark"], "benchmark"].unique().tolist() == ["libor"]
    two = both.loc[both["tenor_years"] == 2].set_index("benchmark")
    assert two.loc["libor", "rate_bp"] > two.loc["sofr", "rate_bp"]

    switch = pd.Timestamp(swaps.SOFR_SWITCH, tz="UTC")
    june = pd.Timestamp("2023-06-21", tz="UTC")
    after = swaps.strip_par_rates(
        pd.concat([_strip(june, root, quarters=10).assign(date=switch) for root in ("GE", "SR3")])
    )
    assert after["benchmark"].unique().tolist() == ["sofr"]
    assert after["conversion_session"].all()


def test_spread_readers_use_later_leg_and_exclusive_end(tmp_path):
    curve = swaps.strip_par_rates(_strip(quarters=9))
    gsw_at = _MARK + pd.Timedelta(days=14)
    gsw = pd.DataFrame(
        {
            "date": [_DAY],
            "available_at": [gsw_at],
            **{f"SVENPY{n:02d}": [3.0] for n in swaps.TENORS},
        }
    )
    cme = pd.DataFrame(
        {
            "date": [_DAY],
            "mark": ["15:00"],
            "tenor_years": [2],
            "treasury_source": ["cme_yield_future"],
            "treasury_yield_bp": [315.0],
            "treasury_available_at": [_MARK],
        }
    )
    spreads = swaps.spread_panel(curve, gsw, cme)
    for name, frame in (("par_swap", curve), ("swap_spread", spreads)):
        frame.assign(year=2025).to_parquet(tmp_path / name, index=False, partition_cols=["year"])
    start, end = _DAY.date(), _DAY.date() + timedelta(days=1)
    assert swaps.par_swap([2], start, end, path=tmp_path, asof=_MARK).shape[0] == 1
    assert swaps.par_swap([2], start - timedelta(days=1), start, path=tmp_path).empty
    assert swaps.swap_spread([2], start, end, path=tmp_path, asof=_MARK).empty
    assert swaps.swap_spread([2], start, end, path=tmp_path, asof=gsw_at).iloc[0].spread_bp == (
        pytest.approx(curve.iloc[0].rate_bp - 300)
    )
    assert (
        swaps.swap_spread([2], start, end, path=tmp_path, treasury=None, asof=_MARK)
        .iloc[0]
        .treasury_source
        == "cme_yield_future"
    )


def test_eris_published_example_and_treasury_price_units():
    # The displayed inputs imply -49.326 bp under Eris's formula. The page's -46.7
    # bp headline does not reconcile to those inputs.
    listed_eris_px = 0.06 + 113.296875 - 113.3125 + 103.17
    rate = swaps.eris_par_rate_bp(
        listed_eris_px,
        coupon_bp=375,
        past_payments_px=0,
        alignment_interest_px=-0.016833399,
        unpaid_accrual_px=0,
        pv01_usd=84.31,
    )
    assert float(rate) - 386.4 == pytest.approx(-49.326, abs=0.001)

    prices = [
        100,
        sum(3 / (1 + 0.04 / 2) ** n for n in range(1, 5)) + 100 / (1 + 0.04 / 2) ** 4,
    ]
    np.testing.assert_allclose(swaps.treasury_delivery_proxy_bp(prices, 24), [600, 400], atol=1e-7)


def _write(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def _input_snapshot(path, day, mark_hour):
    definition_time = day - pd.Timedelta(days=7)
    settle_at = day + pd.Timedelta(hours=23)
    prev_date = day.date() - timedelta(days=1)
    mark = day + pd.Timedelta(hours=mark_hour)
    imms = pd.date_range(day, periods=28, freq="WOM-3WED")
    imms = imms[imms.month.isin([3, 6, 9, 12])][:9]
    defs = pd.DataFrame(
        {
            "instrument_id": range(9),
            "raw_symbol": [f"SR3TEST{n}" for n in range(9)],
            "instrument_class": "F",
            "first_seen": definition_time.tz_localize(None),
            "last_seen": day.tz_localize(None),
            "expiration": (imms + pd.DateOffset(months=3)).tz_localize(None),
            "maturity_year": imms.year,
            "maturity_month": imms.month,
            "ts_recv": definition_time,
        }
    )
    _write(defs.assign(root="SR3"), path / "ref/v1/instruments.parquet")
    _write(
        defs.assign(
            leg_count=0,
            leg_index=0,
            leg_instrument_id=0,
            leg_raw_symbol="",
            leg_side="",
        ),
        path / "norm/v1/definition/root=SR3/part.parquet",
    )
    # That session's final included an update that arrived after the 15:00 cutoff.
    previous = defs[["instrument_id"]].assign(
        symbol=defs["raw_symbol"],
        trade_date=prev_date,
        settle_px=99.0,
        settle_at=day - pd.Timedelta(hours=1),
        settle_final=True,
        settle_flags=3,
        open_interest=250,
        open_interest_at=mark - pd.Timedelta(minutes=1),
        oi_date_inferred=False,
        cleared_volume=250,
        cleared_volume_at=mark - pd.Timedelta(minutes=1),
    )
    current = previous.assign(
        trade_date=day.date(),
        settle_px=99.5,
        settle_at=settle_at,
        open_interest=0,
        open_interest_at=mark + pd.Timedelta(minutes=1),
    )
    _write(pd.concat([previous, current]), path / "ref/v1/daily_stats/root=SR3/part.parquet")
    _write(
        pd.DataFrame(
            {
                "root": pd.Series(dtype=str),
                "session_date": pd.Series(dtype="datetime64[us]"),
                "front_id": pd.Series(dtype=int),
                "front_symbol": pd.Series(dtype=str),
            }
        ),
        path / "ref/v1/rolls_volume.parquet",
    )
    bars = previous[["instrument_id", "symbol"]].assign(session_date=day.date(), volume=10)
    minutes = pd.concat(
        [
            bars.assign(ts_event=mark - pd.Timedelta(minutes=1), close=100.0),
            bars.assign(ts_event=mark, close=98.0),
        ],
        ignore_index=True,
    )
    _write(minutes, path / "norm/v1/ohlcv-1m/root=SR3/part.parquet")
    cols = [
        "BETA0",
        "BETA1",
        "BETA2",
        "BETA3",
        "TAU1",
        "TAU2",
        *[f"SVEN{family}{n:02d}" for family in ("Y", "PY") for n in range(1, 31)],
    ]
    gsw = path / "curves/feds200628.csv"
    gsw.parent.mkdir()
    gsw.write_text(
        "DATE," + ",".join(cols) + "\n" + day.date().isoformat() + ",3.0" * len(cols) + "\n",
        encoding="utf-8",
    )


@pytest.mark.parametrize(("session", "mark_hour"), [("2025-06-18", 19), ("2025-03-05", 20)])
def test_build_uses_last_completed_minute_and_delays_cash(tmp_path, session, mark_hour):
    day = pd.Timestamp(session, tz="UTC")
    data, output = tmp_path / "data", tmp_path / "v1"
    _input_snapshot(data, day, mark_hour)
    start, end = day.date(), day.date() + timedelta(days=1)
    request = Build(start=start, end=end, data=data, output=output)
    build(request)
    curve = swaps.par_swap([2], start, end, path=output).set_index("mark")
    assert curve.loc["15:00", "rate_bp"] == 0
    assert curve.loc["15:00", "available_at"] == day + pd.Timedelta(hours=mark_hour)
    assert curve.loc["settlement", "rate_bp"] > 50
    assert curve.loc["settlement", "available_at"] == day + pd.Timedelta(hours=23)
    assert swaps.swap_spread([2], start, end, asof=day + pd.Timedelta(days=1), path=output).empty
    inventory = pd.read_parquet(output / "inventory_daily")
    assert inventory["bars_1m"].tolist() == [2] * 9
    assert inventory["open_interest"].tolist() == [0] * 9
    with pytest.raises(FileExistsError, match="already exists"):
        build(request)


def test_build_recovers_only_unambiguous_daily_bar_ids(tmp_path):
    data, output = tmp_path / "data", tmp_path / "v1"
    _input_snapshot(data, _DAY, 19)
    instruments_path = data / "ref/v1/instruments.parquet"
    defs = pd.read_parquet(instruments_path)
    duplicate_id = defs.iloc[[1]].assign(root="XYZ", raw_symbol="XYZM5")
    _write(pd.concat([defs, duplicate_id]), instruments_path)

    daily = (
        defs.iloc[:3]
        .loc[:, ["instrument_id", "raw_symbol"]]
        .rename(columns={"raw_symbol": "symbol"})
    )
    daily = daily.assign(ts_event=_DAY, volume=600)
    daily_path = data / "norm/v1/ohlcv-1d"
    _write(
        daily.assign(symbol=pd.Series(pd.NA, index=daily.index, dtype=str)),
        daily_path / "root=_unknown/part.parquet",
    )
    _write(daily.iloc[[2]], daily_path / "root=SR3/part.parquet")

    build(Build(start=_DAY.date(), end=_DAY.date() + timedelta(days=1), data=data, output=output))
    inventory = pd.read_parquet(output / "inventory_daily").set_index("instrument_id")
    assert inventory.loc[[0, 1, 2], "bars_1d"].tolist() == [1, 0, 1]
    assert inventory.loc[[0, 1, 2], "bars_1d_remapped"].tolist() == [1, 0, 0]
    assert inventory.loc[0, "bars_1d_available_at"] == _DAY + pd.Timedelta(days=1)


def test_yield_future_settlement_needs_trade_in_the_quoted_contract(tmp_path):
    data, output = tmp_path / "data", tmp_path / "v1"
    _input_snapshot(data, _DAY, 19)
    instruments_path = data / "ref/v1/instruments.parquet"
    defs = pd.read_parquet(instruments_path)
    yield_defs = defs.iloc[:2].assign(
        root="2YY",
        instrument_id=[10, 11],
        raw_symbol=["2YYM5", "2YYN5"],
        expiration=[pd.Timestamp("2025-06-30"), pd.Timestamp("2025-07-31")],
    )
    _write(pd.concat([defs, yield_defs]), instruments_path)
    stats = pd.read_parquet(data / "ref/v1/daily_stats/root=SR3/part.parquet").iloc[9:11]
    _write(
        stats.assign(instrument_id=[10, 11], symbol=["2YYM5", "2YYN5"], settle_px=[9.0, 3.1]),
        data / "ref/v1/daily_stats/root=2YY/part.parquet",
    )
    trades = pd.DataFrame(
        {
            "instrument_id": [11],
            "symbol": ["2YYN5"],
            "close": [3.0],
            "ts_event": [_MARK - pd.Timedelta(minutes=1)],
            "session_date": [_DAY.date()],
            "volume": [1],
        }
    )
    _write(trades, data / "norm/v1/ohlcv-1m/root=2YY/part.parquet")

    start, end = _DAY.date(), _DAY.date() + timedelta(days=1)
    build(Build(start=start, end=end, data=data, output=output))
    spreads = swaps.swap_spread([2], start, end, treasury="cme_yield_future", path=output)
    assert spreads["treasury_symbol"].tolist() == ["2YYN5", "2YYN5"]
    assert spreads["treasury_yield_bp"].tolist() == [300, 310]


def test_listed_quote_reprices_exact_legs_from_previous_settlements(tmp_path):
    data, output = tmp_path / "data", tmp_path / "v1"
    _input_snapshot(data, _DAY, 19)
    instruments_path = data / "ref/v1/instruments.parquet"
    instruments = pd.read_parquet(instruments_path)
    base = instruments.iloc[[0]].copy()
    contracts = [
        ("YIT", "YITZ25", 10, "F", 100.20, 100.10),
        ("ZT", "ZTH6", 11, "F", 104.05, 104.00),
        ("ETU", "ETU 02-01 Z25-H6", 12, "S", 0.055, 0.0),
    ]
    extra = [
        base.assign(root=root, raw_symbol=symbol, instrument_id=i, instrument_class=kind)
        for root, symbol, i, kind, _, _ in contracts
    ]
    _write(pd.concat([instruments, *extra]), instruments_path)
    stats_template = pd.read_parquet(data / "ref/v1/daily_stats/root=SR3/part.parquet")
    for root, symbol, i, _, price, prior in contracts:
        quote = pd.DataFrame(
            {
                "instrument_id": [i],
                "symbol": [symbol],
                "close": [price],
                "ts_event": [_MARK - pd.Timedelta(minutes=2 if root == "YIT" else 1)],
                "session_date": [_DAY.date()],
                "volume": [10],
            }
        )
        _write(quote, data / f"norm/v1/ohlcv-1m/root={root}/part.parquet")
        stats = stats_template.loc[stats_template["instrument_id"].eq(0)].assign(
            instrument_id=i,
            symbol=symbol,
            # The current ZT settlement was not needed to identify the prior session.
            settle_px=[prior, np.nan if root == "ZT" else price],
        )
        _write(stats, data / f"ref/v1/daily_stats/root={root}/part.parquet")

    eris = (
        extra[0]
        .assign(
            maturity_year=2025,
            maturity_month=12,
            leg_count=0,
            leg_index=0,
            leg_instrument_id=0,
            leg_raw_symbol="",
            leg_side="",
        )
        .drop(columns="root")
    )
    spread = pd.concat(
        [
            extra[2].assign(
                leg_index=leg,
                leg_count=2,
                leg_instrument_id=i,
                leg_raw_symbol=symbol,
                leg_side=side,
            )
            for leg, (_, symbol, i, _, _, _), side in zip(
                (0, 1), contracts[:2], ("B", "A"), strict=True
            )
        ]
    ).drop(columns="root")
    _write(eris, data / "norm/v1/definition/root=YIT/part.parquet")
    _write(spread, data / "norm/v1/definition/root=ETU/part.parquet")

    analytics_at = _MARK + pd.Timedelta(minutes=1)
    analytics = tmp_path / "analytics.parquet"
    pd.DataFrame(
        {
            "date": [_DAY],
            "symbol": ["YITZ25"],
            "coupon_bp": [400.0],
            "past_payments_px": [0.0],
            "alignment_interest_px": [0.0],
            "unpaid_accrual_px": [0.0],
            "pv01_usd": [20.0],
            "available_at": [analytics_at],
        }
    ).to_parquet(analytics, index=False)
    build(
        Build(
            start=_DAY.date(),
            end=_DAY.date() + timedelta(days=1),
            data=data,
            output=output,
            eris_analytics=analytics,
        )
    )
    rows = pd.read_parquet(output / "eris_comparison")
    listed = rows.loc[rows["kind"].eq("listed")].iloc[0]
    assert listed.treasury_symbol == "ZTH6"
    assert listed.prev_treasury_px == 104.0
    assert listed.prev_matched_delivery_yield_bp > listed.matched_delivery_yield_bp
    assert listed.leg_mark_skew_minutes == 1
    assert listed.listed_eris_px == pytest.approx(100.205)
    assert listed.listed_minus_outright_px == pytest.approx(0.005)
    assert listed.listed_eris_rate_bp == pytest.approx(389.75)
    assert listed.analytics_at == analytics_at
    assert listed.available_at >= analytics_at
