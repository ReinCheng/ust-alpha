"""Known-answer tests of the batch 41 screen A1: rules, event clocks, the engine and the seal."""

import importlib.util
import math
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

_PATH = __import__("pathlib").Path(__file__).resolve().parent / "run_b41a1.py"
_SPEC = importlib.util.spec_from_file_location("run_b41a1", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
rb = importlib.util.module_from_spec(_SPEC)
sys.modules["run_b41a1"] = rb
_SPEC.loader.exec_module(rb)

MIN = rb.MIN_NS


def _market(
    marks: list[float], after: list[float] | None = None, front: list[int] | None = None
) -> object:
    n = len(marks)
    days = tuple(date(2015, 1, 1) + timedelta(days=i) for i in range(n))
    fr = np.asarray(front or [1] * n, dtype=np.int64)
    aft = after or marks
    mark = {(i, c): float(marks[i]) for i in range(n) for c in (1, 2)}
    return rb.DailyMarket(
        days=days,
        front=fr,
        dy_bp=np.zeros(n),
        dv01=np.full(n, 100.0),  # 1 point = 1 bp of yield per unit
        mark=mark,
        after={(i, c): float(aft[i]) for i in range(n) for c in (1, 2)},
        cost_bp=0.1,
        tick_pts=0.5,
    )


# ------------------------------------------------------------------ MBS-1 signal


def test_mbs_trigger_known_answer() -> None:
    """A 9 bp up-move breaking a rising 20-session range fires +1; a 7 bp move does not."""
    dy = np.r_[np.full(21, 0.5), 9.0, 0.0, 7.0]
    trig = rb.mbs_triggers(dy)
    assert trig[21] == 1
    assert trig[23] == 0
    down = rb.mbs_triggers(-dy)
    assert down[21] == -1


def test_mbs_trigger_needs_break_and_trend() -> None:
    """No fire without the trailing trend or without a new 20-session extreme."""
    flat_then_drop = np.r_[np.full(21, -0.5), 9.0]  # trend down, up-move: no trend agreement
    assert rb.mbs_triggers(flat_then_drop)[-1] == 0
    # big earlier rise leaves the 20-session high above today's level
    no_break = np.r_[np.zeros(5), 30.0, np.full(15, 0.1), -25.0, 9.0]
    assert rb.mbs_triggers(no_break)[-1] == 0


def test_mbs_trigger_is_causal() -> None:
    """Changing dy after t never changes the trigger at t."""
    rng = np.random.default_rng(7)
    dy = rng.normal(0, 5, 400)
    base = rb.mbs_triggers(dy)
    for t in (50, 150, 300):
        bumped = dy.copy()
        bumped[t + 1 :] = rng.normal(0, 20, len(dy) - t - 1)
        assert np.array_equal(rb.mbs_triggers(bumped)[: t + 1], base[: t + 1])


# ------------------------------------------------------------------ MBS-1 engine


def test_run_mbs_entry_after_signal_and_costs() -> None:
    """Short entered at P(15:01) of t, exit at next mark; gross, cost and stress reconcile."""
    mk = _market([100, 100, 101, 103, 103, 103], after=[100, 100, 101.5, 103, 103, 103])
    side = np.array([0, 0, -1, 0, 0, 0], dtype=np.int64)
    led = rb.run_mbs(mk, side, 1, (0, 5), root="ZN")
    assert len(led.trades) == 1
    tr = led.trades[0]
    assert (tr.entry, tr.exit, tr.sign) == (2, 3, -1)
    assert tr.gross == pytest.approx(-(103 - 101.5))  # from P(15:01), not the signal mark
    assert tr.cost == pytest.approx(0.2)
    assert tr.stress == pytest.approx(1.0)
    assert led.net.sum() == pytest.approx(tr.net)
    assert led.cost[2] == pytest.approx(0.1)
    assert led.cost[3] == pytest.approx(0.1)


def test_run_mbs_extends_and_flips() -> None:
    """Same-sign trigger extends without orders; opposite trigger flips at P(15:01)."""
    marks = [100.0 + i for i in range(10)]
    after = [m + 0.25 for m in marks]
    mk = _market(marks, after=after)
    side = np.array([1, 1, -1, 0, 0, 0, 0, 0, 0, 0], dtype=np.int64)
    led = rb.run_mbs(mk, side, 3, (0, 9), root="ZN")
    assert [(t.entry, t.exit, t.sign, t.triggers) for t in led.trades] == [
        (0, 2, 1, 2),
        (2, 5, -1, 1),
    ]
    assert led.trades[0].gross == pytest.approx(after[2] - after[0])
    assert led.trades[1].gross == pytest.approx(-(marks[5] - after[2]))
    # a position due to exit at the mark exits there; the reversal enters at P(15:01)
    led2 = rb.run_mbs(
        mk, np.array([1, 0, -1, 0, 0, 0, 0, 0, 0, 0], dtype=np.int64), 2, (0, 9), root="ZN"
    )
    assert led2.trades[0].gross == pytest.approx(marks[2] - after[0])
    assert sum(t.net for t in led.trades) == pytest.approx(led.net.sum())


def test_run_mbs_never_crosses_roll_and_closes_at_window_end() -> None:
    """Exit truncated at the held contract's last front session and at the window's end."""
    mk = _market([100.0] * 8, front=[1, 1, 1, 2, 2, 2, 2, 2])
    led = rb.run_mbs(mk, np.array([0, 1, 0, 0, 0, 1, 0, 0], dtype=np.int64), 3, (0, 6), root="ZN")
    assert [(t.entry, t.exit, t.contract) for t in led.trades] == [(1, 2, 1), (5, 6, 2)]


def test_run_mbs_roll_day_entry_uses_next_front() -> None:
    """A trigger on the last front session trades the next session's front."""
    mk = _market([100.0] * 6, front=[1, 1, 2, 2, 2, 2])
    led = rb.run_mbs(mk, np.array([0, -1, 0, 0, 0, 0], dtype=np.int64), 1, (0, 5), root="ZN")
    assert led.trades[0].contract == 2


# ------------------------------------------------------------------ SPK-2 event clock


def _bars(start_ns: int, n: int, price: float = 100.0) -> tuple[np.ndarray, np.ndarray]:
    ts = start_ns + MIN * np.arange(n, dtype=np.int64)
    close = price + 0.01 * np.arange(n, dtype=float)
    return ts, close


def test_price_at_uses_bars_strictly_before() -> None:
    """P(t) is the close of the bar starting before t, within 5 minutes."""
    ts, close = _bars(0, 10)
    assert rb.price_at(ts, close, 3 * MIN) == pytest.approx(close[2])
    assert rb.price_at(ts, close, 3 * MIN + 1) == pytest.approx(close[3])
    assert rb.price_at(ts, close, 0) is None
    assert rb.price_at(ts, close, 20 * MIN) is None  # last bar 11 minutes back


def test_spk_event_no_lookahead() -> None:
    """The sign reads bars before S+15; entry is the S+15 bar's close; exit P(S+120)."""
    s = 10 * MIN
    ts, close = _bars(0, 200)
    sign, p16, p120 = rb.spk_event(ts, close, s)  # type: ignore[misc]
    assert sign == 1
    assert p16 == pytest.approx(close[10 + 15])
    assert p120 == pytest.approx(close[10 + 119])
    shocked = close.copy()
    shocked[10 + 15 :] -= 50.0  # anything from the S+15 bar on cannot change the sign
    sign2, _, _ = rb.spk_event(ts, shocked, s)  # type: ignore[misc]
    assert sign2 == 1


def test_spk_event_reasons() -> None:
    """Flat signal window and missing bars are counted, not traded."""
    ts = MIN * np.arange(200, dtype=np.int64)
    assert rb.spk_event(ts, np.full(200, 100.0), 10 * MIN) == "m_zero"
    assert rb.spk_event(ts[:100], np.full(100, 100.0), 10 * MIN) == "missing_price"


def test_release_window_bounds() -> None:
    """A release in [S-5m, S+16m] hits; one at S-6m or S+17m does not."""
    s = 1_000 * MIN
    for off, hit in ((-5, True), (16, True), (0, True), (-6, False), (17, False)):
        rel = np.array([s + off * MIN], dtype=np.int64)
        assert rb.release_hit(rel, s) is hit


# ------------------------------------------------------------------ statistics


def test_floored_t_and_holm() -> None:
    """Floored t is the smallest of the three t values; Holm is monotone."""
    rng = np.random.default_rng(3)
    x = rng.normal(0.1, 1.0, 500)
    f = rb.floored_t(x)
    assert f["t_floored"] == pytest.approx(min(f["t_iid"], f["t_nw10"], f["t_nw21"]))
    adj = rb.holm({"a": 0.01, "b": 0.04})
    assert adj == {"a": pytest.approx(0.02), "b": pytest.approx(0.04)}


def test_l0_underpowered_cannot_pass() -> None:
    """Fewer than 100 development trades fails L0 whatever the t."""
    days = [date(2010, 6, 7) + timedelta(days=i) for i in range(3000)]
    led = rb.empty_ledger(days)
    led.gross[:] = 1.0 + 0.1 * np.sin(np.arange(3000))
    led.trades = [
        rb.Trade(root="ZN", sign=1, entry=i, exit=i, gross=5.0, cost=0.1) for i in range(50)
    ]
    st = rb.ledger_stats(led, None)
    assert not rb.l0_gates(st, led)["passes_l0"]


# ------------------------------------------------------------------ seal


def test_note_loaded_refuses_sealed_rows() -> None:
    """The seal guard refuses a row dated 2025-01-01."""
    with pytest.raises(ValueError, match="sealed"):
        rb.note_loaded([date(2024, 12, 31), date(2025, 1, 1)], "x")


@pytest.mark.skipif(
    not (rb.DATA_DIR / "panels" / "rates_1m").is_dir()
    or not (rb.DATA_DIR / "private" / "execution_cost_desk.toml").is_file(),
    reason="no local data",
)
def test_seal_on_real_readers() -> None:
    """Every real reader returns nothing dated 2025-01-01 or later."""
    rb.SEALED_MAX.clear()
    mk = rb.mbs_market()
    assert max(mk.days) <= date(2024, 12, 31)
    items, _ = rb.spk_items(frozenset(rb.zn_marks()["session_date"]))
    bars = rb.front_bars("ZN", tuple(sorted(set(items["day"])))[-20:])
    assert bars["ts"].max() < pd.Timestamp("2025-01-01", tz="UTC")
    rb.releases()
    rb.gsw_curve()
    assert rb.SEALED_MAX
    assert max(rb.SEALED_MAX) < date(2025, 1, 1)
    assert not math.isnan(mk.dv01[-1])
