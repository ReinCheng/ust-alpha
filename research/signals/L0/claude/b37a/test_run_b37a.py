"""Tests of the batch 37 screen A rules: seal, timing, direction and the P&L engine."""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pytest

_PATH = Path(__file__).resolve().parent / "run_b37a.py"
_SPEC = importlib.util.spec_from_file_location("run_b37a", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
rb = importlib.util.module_from_spec(_SPEC)
sys.modules["run_b37a"] = rb
_SPEC.loader.exec_module(rb)


def _market(prices: list[float], fnd3: int = 100, cost: float = 0.1) -> Any:
    n = len(prices)
    return rb.Market(
        root="ZN",
        settle={1: np.asarray(prices, dtype=float), 2: np.asarray(prices, dtype=float) + 1},
        dv01=np.full(n, 100.0),  # 1 point = 1 bp of yield per unit
        tick={1: 0.0, 2: 0.0},
        cost_bp=cost,
        contract=np.array([1 if i < fnd3 else 2 for i in range(n)], dtype=np.int64),
        fnd3={1: fnd3, 2: 10_000},
    )


def test_symbol_key_maps_one_digit_year() -> None:
    """Symbol key maps one digit year."""
    assert rb.key_ym(rb.symbol_key("ZNH5", date(2015, 1, 2))) == (2015, 3)
    assert rb.key_ym(rb.symbol_key("ZNH0", date(2019, 12, 2))) == (2020, 3)
    assert rb.key_ym(rb.symbol_key("ZNZ4", date(2024, 12, 20))) == (2024, 12)


def test_run_unit_hold_cost_and_reconciliation() -> None:
    """Run unit hold cost and reconciliation."""
    mk = _market([100, 101, 103, 102, 104, 104, 104])
    led = rb.run_unit(mk, {1: 1}, 2, 0, 6)
    assert len(led.events) == 1
    ev = led.events[0]
    assert (ev.entry, ev.exit) == (1, 3)
    assert ev.gross == pytest.approx(1.0)  # 101 -> 102
    assert ev.cost == pytest.approx(0.2)
    assert led.net.sum() == pytest.approx(ev.net)


def test_run_unit_extends_and_reverses() -> None:
    """Run unit extends and reverses."""
    mk = _market([100, 101, 102, 103, 104, 105, 106, 107])
    led = rb.run_unit(mk, {1: 1, 2: 1, 5: -1}, 2, 0, 7)
    assert [(e.entry, e.exit, e.sign) for e in led.events] == [(1, 4, 1), (5, 7, -1)]
    assert led.events[0].triggers == 2
    assert sum(e.net for e in led.events) == pytest.approx(led.net.sum())


def test_run_unit_exits_at_fnd3_and_reenters_next_contract() -> None:
    """Run unit exits at fnd3 and reenters next contract."""
    mk = _market([100, 101, 102, 103, 104, 105], fnd3=3)
    led = rb.run_unit(mk, {1: 1, 4: 1}, 10, 0, 5)
    assert [(e.key, e.entry, e.exit) for e in led.events] == [(1, 1, 3), (2, 4, 5)]


def test_run_unit_closes_at_window_end() -> None:
    """Run unit closes at window end."""
    mk = _market([100, 101, 102, 103])
    led = rb.run_unit(mk, {2: -1}, 10, 0, 3)
    assert led.events[0].exit == 3
    assert led.events[0].gross == pytest.approx(-1.0)


def test_tranches_net_the_book_cost() -> None:
    """Tranches net the book cost."""
    mk = _market([100.0] * 12)
    sig = dict.fromkeys(range(1, 8), 1)
    led = rb.run_tranches(mk, sig, 5, 0.2, i0=0, i1=11)
    assert len(led.events) == 7
    assert all(e.cost == pytest.approx(0.2) for e in led.events)  # own two orders per unit
    # netted book: builds to 1 unit and unwinds once (2 units traded), not 7 x 2 x 0.2 = 2.8
    assert led.cost.sum() == pytest.approx(0.1 * 2.0)


def test_xrun_trend_trigger_after_eight_above() -> None:
    """Xrun trend trigger after eight above."""
    s = np.r_[np.full(5, 100.0), np.arange(101.0, 111.0), [100.0]]
    trig = rb.xrun_triggers(s)
    assert trig == {15: 1}
    assert rb.xrun_triggers(-s) == {15: -1}


def test_xrun_needs_eight() -> None:
    """Xrun needs eight."""
    s = np.r_[np.full(5, 100.0), np.arange(101.0, 104.0), [90.0]]
    assert rb.xrun_triggers(s) == {}


def test_oiacc_side() -> None:
    """Oiacc side."""
    assert rb.oiacc_side([1, 2, 4], [0, 1, 3], [10, 11, 13]) == 1
    assert rb.oiacc_side([4, 2, -1], [3, 1, -2], [10, 11, 13]) == -1
    assert rb.oiacc_side([1, 2, 4], [0, 1, 3], [10, 12, 13]) == 0  # OI not accelerating
    assert rb.oiacc_side([1, 2, 3], [0, 1, 3], [10, 11, 13]) == 0  # H not accelerating
    assert rb.oiacc_side([1, 2, math.nan], [0, 1, 3], [10, 11, 13]) == 0


def test_quintile_side() -> None:
    """Quintile side."""
    h = list(range(12))
    assert rb.quintile_side(h, 20.0) == 1
    assert rb.quintile_side(h, -1.0) == -1
    assert rb.quintile_side(h, 5.0) == 0
    assert rb.quintile_side(h[:11], 20.0) == 0


def test_ma_cross_sign() -> None:
    """Ma cross sign."""
    assert rb.ma_cross_sign(list(range(20))) == 1
    assert rb.ma_cross_sign(list(range(20, 0, -1))) == -1
    assert rb.ma_cross_sign(list(range(19))) == 0


def test_oishock_side() -> None:
    """Oishock side."""
    vh = [100.0] * 20
    mh = list(np.tile([-1.0, 1.0], 30))
    assert rb.oishock_side(300.0, vh, 3.0, mh, 0.6) == 1
    assert rb.oishock_side(300.0, vh, -3.0, mh, 0.6) == -1
    assert rb.oishock_side(299.0, vh, 3.0, mh, 0.6) == 0
    assert rb.oishock_side(300.0, vh, 3.0, mh, 0.4) == 0
    assert rb.oishock_side(300.0, vh[:19], 3.0, mh, 0.6) == 0


def test_trading_day_numbers() -> None:
    """Trading day numbers."""
    days = [date(2020, 1, 30), date(2020, 1, 31), date(2020, 2, 3), date(2020, 2, 4)]
    assert rb.trading_day_numbers(days) == [1, 2, 1, 2]


def test_holm_and_floored_t() -> None:
    """Holm and floored t."""
    adj = rb.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["b"] == pytest.approx(0.08)
    assert adj["c"] == pytest.approx(0.5)
    x = np.random.default_rng(0).normal(0.1, 1.0, 500)
    st = rb.floored_t(x)
    assert st["t_floored"] <= min(st["t_iid"], st["t_nw10"], st["t_nw21"]) + 1e-12


def test_note_loaded_refuses_sealed_rows() -> None:
    """Note loaded refuses sealed rows."""
    with pytest.raises(ValueError, match="sealed"):
        rb.note_loaded([date(2025, 1, 1)], "probe")


@pytest.mark.skipif(not (rb.DATA_DIR / "ref" / "v1" / "daily_stats").is_dir(), reason="no data")
def test_seal_on_real_readers() -> None:
    """Seal on real readers."""
    days = rb.sessions()
    assert days[-1] < date(2025, 1, 1)
    rb.market("ZN")
    assert max(rb.SEALED_MAX) < date(2025, 1, 1)
    con = rb.traded_contract()
    for i in range(0, len(days), 50):
        assert rb.fnd3(int(con[i])) > i  # never trade into FND-3
