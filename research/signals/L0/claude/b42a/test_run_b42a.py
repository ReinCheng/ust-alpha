"""Known-answer tests of batch 42 screen A (CLOCKWF-1): timing, walk-forward, placebo, seal."""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_PATH = Path(__file__).resolve().parent / "run_b42a.py"
_SPEC = importlib.util.spec_from_file_location("run_b42a", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
rb = importlib.util.module_from_spec(_SPEC)
sys.modules["run_b42a"] = rb
_SPEC.loader.exec_module(rb)


def _sessions(n: int, start: date = date(2010, 6, 7)) -> tuple[date, ...]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return tuple(out)


def _leg(n: int, ret: np.ndarray | None = None, cost: float = 0.0) -> object:
    r = np.ones(n) if ret is None else ret
    return rb.Leg(
        ret=r,
        roll_f=np.zeros(n),
        c_mark=np.full(n, cost),
        c_intra=np.full(n, cost),
        before={510: np.full(n, 0.25)},
        after={510: np.full(n, 0.5)},
    )


def _market(n: int = 40, cost: float = 0.0) -> object:
    legs = {leg: _leg(n, cost=cost) for leg in rb.LEGS}
    return rb.Market(sessions=_sessions(n), legs=legs, buyback=np.zeros(n, dtype=bool))


def test_hhmm() -> None:
    """Clock strings parse to New York minutes of day."""
    assert rb.hhmm("08:30") == 510
    assert rb.hhmm("01:00 PM") == 780
    assert rb.hhmm("11:30 AM") == 690
    assert rb.hhmm("12:30 PM") == 750


def test_pre_event_windows_end_before_the_event() -> None:
    """W1 closes at mark D-1, W2 at the event minute; W3 starts after the release minute."""
    m = _market()
    ev = rb.Events(k=np.array([10, 20]), minute=np.array([510, 510]))
    w1 = rb.window_data(m, ev, "W1")
    w2 = rb.window_data(m, ev, "W2")
    w3 = rb.window_data(m, ev, "W3")
    w4 = rb.window_data(m, ev, "W4")
    event_key = ev.k * 1440 + ev.minute
    assert ((w1.k_end * 1440 + w1.m_end) < event_key).all()
    assert ((w2.k_end * 1440 + w2.m_end) <= event_key).all()
    assert ((w3.k_start * 1440 + w3.m_start) > event_key).all()
    assert (w4.k_start == ev.k).all()
    assert w1.gross["ZN"] == pytest.approx([2.0, 2.0])  # two sessions of +1
    assert w2.gross["ZN"] == pytest.approx([0.25, 0.25])
    assert w3.gross["ZN"] == pytest.approx([0.5, 0.5])
    assert w4.gross["ZN"] == pytest.approx([2.0, 2.0])


def test_untimed_clock_has_no_w3_and_w2_is_mark_to_mark() -> None:
    """Untimed clocks: W2 = mark D-1 to mark D, W3 undefined (NaN)."""
    m = _market()
    ev = rb.Events(k=np.array([10]), minute=np.array([-1]))
    assert rb.window_data(m, ev, "W2").gross["ZN"] == pytest.approx([1.0])
    assert np.isnan(rb.window_data(m, ev, "W3").gross["ZN"]).all()


def test_price_before_uses_only_bars_before_the_event_minute() -> None:
    """The pre-event price ignores the release-minute bar; the post-event price includes it."""
    wide = pd.DataFrame({505: [1.0], 509: [2.0], 510: [99.0]})
    assert rb.price_before(wide, 510).iloc[0] == 2.0
    assert rb.price_after(wide, 510).iloc[0] == 99.0
    assert np.isnan(rb.price_before(pd.DataFrame({510: [5.0]}), 510).iloc[0])


def _cell(gross: np.ndarray, years: np.ndarray, end_days: list[date]) -> object:
    n = len(gross)
    return rb.Cell(
        clock="cpi",
        window="W1",
        instrument="ZN",
        gross=gross.astype(float),
        cost=np.zeros(n),
        valid=np.ones(n, dtype=bool),
        event_year=years.astype(np.int64),
        end_day=np.array(end_days, dtype="datetime64[D]"),
    )


def test_walk_forward_uses_only_past_years() -> None:
    """Training stats for year Y ignore events whose window closes on or after 1 January Y."""
    rng = np.random.default_rng(1)
    days = [date(2010, 7, 1) + timedelta(days=7 * i) for i in range(300)]
    g = rng.normal(1.0, 1.0, len(days))
    years = np.array([d.year for d in days])
    base = rb.train_stats(_cell(g, years, days), 2013)
    assert base is not None
    later = g.copy()
    later[np.array([d >= date(2013, 1, 1) for d in days])] = -50.0
    again = rb.train_stats(_cell(later, years, days), 2013)
    assert again is not None
    assert again.t == pytest.approx(base.t)
    assert base.n == sum(d < date(2013, 1, 1) for d in days)


def test_window_closing_in_test_year_is_not_training() -> None:
    """An event dated in December whose window closes in January is not in that year's training."""
    days = [date(2011, 1, 3) + timedelta(days=7 * i) for i in range(100)]
    years = np.array([d.year for d in days])
    ends = [*days[:-1], date(2013, 1, 2)]
    p = rb.train_stats(_cell(np.ones(100) + 0.01 * np.arange(100), years, ends), 2013)
    assert p is not None
    assert p.n == sum(e < date(2013, 1, 1) for e in ends)


def test_eligibility_needs_both_halves() -> None:
    """A cell whose net is negative in one training half is not eligible."""
    days = [date(2010, 7, 1) + timedelta(days=7 * i) for i in range(100)]
    years = np.array([d.year for d in days])
    g = np.r_[np.full(50, -0.1), np.full(50, 3.0)] + np.tile([0.01, -0.01], 50)
    assert rb.train_stats(_cell(g, years, days), 2013) is None


def test_placebo_dates_avoid_real_clock_dates() -> None:
    """Fake calendars draw only non-clock sessions and keep counts and minutes."""
    sessions = _sessions(600)
    rng = np.random.default_rng(0)
    clocks = {
        c: rb.Events(
            k=np.sort(rng.choice(600, 20, replace=False)).astype(np.int64),
            minute=np.full(20, 510, dtype=np.int64),
        )
        for c in rb.CLOCKS
    }
    real = set(np.concatenate([e.k for e in clocks.values()]).tolist())
    pool = rb.nonclock_pool(sessions, clocks)
    fake, _ = rb.fake_clocks(sessions, clocks, pool, np.random.default_rng(5))
    for c in rb.CLOCKS:
        assert len(fake[c].k) == len(clocks[c].k)
        assert not set(fake[c].k.tolist()) & real
        assert len(set(fake[c].k.tolist())) == len(fake[c].k)
        assert (fake[c].minute == 510).all()


def test_units_cap_one_dv01_unit_per_clock() -> None:
    """Equal risk scales, the tightest cell at exactly one unit of summed absolute DV01."""

    def pick(clock: str, inst: str, sd: float) -> object:
        cell = rb.Cell(
            clock=clock,
            window="W1",
            instrument=inst,
            gross=np.zeros(1),
            cost=np.zeros(1),
            valid=np.ones(1, dtype=bool),
            event_year=np.array([2012]),
            end_day=np.array(["2012-01-01"], dtype="datetime64[D]"),
        )
        return rb.Pick(cell=cell, sign=-1.0, n=40, t=3.0, mean_net=1.0, sd_net=sd, mean_gross=1.0)

    picks = [pick("cpi", "ZN", 4.0), pick("nfp", "ZN/ZB", 2.0)]
    u = rb.units(picks)
    assert u["nfp|W1|ZN/ZB"] == pytest.approx(-0.5)  # 2 legs x 0.5 = 1 unit
    assert u["cpi|W1|ZN"] == pytest.approx(-0.25)  # equal risk: 0.25 x 4 = 0.5 x 2


def test_ledger_nets_same_leg_same_minute() -> None:
    """Opposite orders of two cells on one leg at one minute net to zero cost."""
    m = _market(cost=0.1)
    led = rb.Ledger(n=len(m.sessions))
    k = 10 * 1440 + rb.MARK_MIN
    led.keys["ZN"] = [np.array([k, k + 1440]), np.array([k + 1440, k + 2880])]
    led.deltas["ZN"] = [np.array([1.0, -1.0]), np.array([1.0, -1.0])]
    cost = rb.ledger_cost(led, m)
    assert cost.sum() == pytest.approx(0.2)  # entry at 10 and exit at 12; the hand-over nets


def test_note_loaded_refuses_sealed_rows() -> None:
    """The seal guard refuses a row dated 2025-01-01."""
    with pytest.raises(ValueError, match="sealed"):
        rb.note_loaded([date(2025, 1, 1)], "probe")


@pytest.mark.skipif(not (rb.DATA_DIR / "panels" / "rates_1m").is_dir(), reason="no data")
def test_seal_on_real_readers() -> None:
    """The calendar and the clock files loaded end before 2025."""
    cal = rb.calendar()
    assert cal[-1] <= date(2024, 12, 31)
    assert max(rb.LOADED_MAX) < date(2025, 1, 1)
    clocks, _ = rb.clock_events(rb.clock_dates(cal), cal)
    assert all(cal[int(e.k.max())] < date(2025, 1, 1) for e in clocks.values())
