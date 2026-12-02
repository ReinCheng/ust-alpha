import math
from pathlib import Path

import pytest

from ustalpha.eval import desk_cost

# Synthetic parameters (not the desk's): cost 0.02 bp + 0.002 bp per USD 1k DV01, fitted to 20k.
TOML = """
[instruments.FAKE_FRONT]
root = "ZN"
cost1 = -0.02
cost2 = -0.002
total_dv01_k = 100.0
n_orders = 10
dv01_min_k = 0.1
dv01_max_k = 20.0

[instruments.FLAT]
cost1 = -0.01
cost2 = 0.001
total_dv01_k = 10.0
n_orders = 5
dv01_min_k = 0.0
dv01_max_k = 10.0
"""


def test_parse_flips_sign_and_indexes_by_root() -> None:
    m = desk_cost.parse(TOML)
    assert m["ZN"] is m["FAKE_FRONT"]
    assert m["ZN"].c1_bp == pytest.approx(0.02)
    assert m["ZN"].c2_bp_per_k == pytest.approx(0.002)


def test_order_and_round_trip_cost() -> None:
    m = desk_cost.parse(TOML)["ZN"]
    assert m.order_cost_bp(1.0) == pytest.approx(0.022)
    assert m.round_trip_bp(10.0) == pytest.approx(0.08)
    assert m.round_trip_pbps(1.0, 6.3) == pytest.approx(0.044 * 6.3)
    # USD 1k DV01 at 0.022 bp costs USD 22 per order
    assert 1000 * 1.0 * m.order_cost_bp(1.0) == pytest.approx(22.0)


def test_sizes_outside_the_fit_are_refused() -> None:
    m = desk_cost.parse(TOML)["ZN"]
    with pytest.raises(ValueError, match="fitted range"):
        m.order_cost_bp(25.0)
    assert m.order_cost_bp(25.0, extrapolate=True) == pytest.approx(0.07)
    with pytest.raises(ValueError, match="non-negative"):
        m.order_cost_bp(-1.0)


def test_max_pnl_size_interior_and_capped() -> None:
    m = desk_cost.parse(TOML)["ZN"]
    k, pnl = m.max_pnl_size(0.1)  # k* = (0.1 - 0.04) / 0.008 = 7.5
    assert k == pytest.approx(7.5)
    assert pnl == pytest.approx(1000 * 7.5 * (0.1 - 2 * (0.02 + 0.002 * 7.5)))
    k_big, _ = m.max_pnl_size(10.0)  # interior optimum beyond the fit: capped
    assert k_big == pytest.approx(20.0)
    assert m.max_pnl_size(0.03) == (0.0, 0.0)  # edge below the fixed cost
    flat = desk_cost.parse(TOML)["FLAT"]  # cost falls with size: largest fitted size
    assert flat.max_pnl_size(0.5)[0] == pytest.approx(10.0)


def test_sharpe_per_trade() -> None:
    assert desk_cost.sharpe_per_trade(1.0, 2.0, 0.2) == pytest.approx(0.4)
    assert math.isnan(desk_cost.sharpe_per_trade(1.0, 0.0, 0.2))


def test_load_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="private"):
        desk_cost.load(tmp_path / "none.toml")


def test_max_pnl_size_four_orders() -> None:
    m = desk_cost.parse(TOML)["ZN"]
    k, pnl = m.max_pnl_size(0.2, orders=4)  # k* = (0.2 - 0.08) / (2 * 4 * 0.002) = 7.5
    assert k == pytest.approx(7.5)
    assert pnl == pytest.approx(1000 * 7.5 * (0.2 - 4 * (0.02 + 0.002 * 7.5)))


def test_nw_t_and_trade_stats() -> None:
    assert math.isnan(desk_cost.nw_t([1.0, 2.0]))
    x = [1.0, -1.0] * 10 + [3.0]
    st = desk_cost.trade_stats(x, per_year=4)
    assert st["n"] == 21
    assert st["mean"] == pytest.approx(3 / 21)
    assert st["sharpe_annual"] == pytest.approx(st["sharpe_trade"] * 2)
    assert math.isfinite(st["nw_t"])


def test_decision_view_gross_net_and_usd() -> None:
    v = desk_cost.decision_view([0.1, 0.3, float("nan")], cost_bp=0.05, per_year=10.0)
    assert v["gross"]["n"] == 2
    assert v["gross"]["mean"] == pytest.approx(0.2)
    assert v["net"]["mean"] == pytest.approx(0.15)
    assert v["net"]["usd_per_trade"] == pytest.approx(0.15 * 3000)
    assert v["net"]["usd_per_year"] == pytest.approx(0.15 * 3000 * 10)
