import pytest
from hypothesis import given
from hypothesis import strategies as st

from ustalpha.units import pbps_to_bp, spec, ticks_to_pbps


def test_tick_values_match_cme() -> None:
    assert spec("ZT").tick_usd == pytest.approx(7.8125)
    assert spec("ZF").tick_usd == pytest.approx(7.8125)
    assert spec("ZN").tick_usd == pytest.approx(15.625)
    assert spec("UB").tick_usd == pytest.approx(31.25)


def test_unknown_root_raises() -> None:
    with pytest.raises(KeyError, match="unknown"):
        spec("XYZ")


def test_price_up_means_yield_down() -> None:
    # ZN at 110, +1 bp of price = $11 on $100k face; DV01 $70 -> -0.157 bp of yield
    assert pbps_to_bp(1.0, 110.0, 70.0, 100_000.0) == pytest.approx(-11.0 / 70.0)


@given(st.floats(-50, 50), st.floats(90, 130), st.floats(10, 300))
def test_conversion_is_linear(r: float, price: float, dv01: float) -> None:
    a = pbps_to_bp(r, price, dv01, 100_000.0)
    b = pbps_to_bp(2 * r, price, dv01, 100_000.0)
    assert b == pytest.approx(2 * a, abs=1e-9)


def test_one_tick_zn_in_pbps() -> None:
    assert ticks_to_pbps(1, "ZN", 112.0) == pytest.approx((1 / 64) / 112 * 1e4)


def test_dv01_must_be_positive() -> None:
    with pytest.raises(ValueError, match="positive"):
        pbps_to_bp(1.0, 100.0, 0.0, 100_000.0)


def test_unverified_spec_needs_opt_in() -> None:
    with pytest.raises(ValueError, match="unverified"):
        spec("Z3N")
    assert spec("Z3N", allow_unverified=True).root == "Z3N"
