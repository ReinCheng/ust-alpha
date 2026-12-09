"""Known-answer and causality tests for PAT-2 part L, screener F (synthetic data only)."""

import math
from datetime import date

import data_f
import l3_f
import l12_f
import numpy as np
import pandas as pd
import pytest
import run_f

NS = 60_000_000_000


def make_minutes(
    days: list[tuple[date, int, list[tuple[int, int, int, int, int]]]],
) -> data_f.Minutes:
    """Minutes from (session date, contract, [(off, o, h, l, c), ...]) in time order."""
    rows = []
    for s, (d, _, mins) in enumerate(days):
        anchor = pd.Timestamp(d, tz=data_f.NY) - pd.Timedelta(hours=6)  # 18:00 the day before
        for off, o, h, lo, c in mins:
            ts = (anchor + pd.Timedelta(minutes=off)).tz_convert("UTC").value
            rows.append((ts, o, h, lo, c, s, off))
    a = np.array(rows, dtype=np.int64)
    sess = a[:, 5]
    first = np.flatnonzero(np.r_[True, sess[1:] != sess[:-1]])
    stop = np.r_[first[1:], len(a)]
    contract = np.array([c for _, c, _ in days], dtype=np.int64)
    seg = np.cumsum(np.r_[True, contract[1:] != contract[:-1]]).astype(np.int64) - 1
    return data_f.Minutes(
        root="ZN",
        ts_ns=a[:, 0],
        o=a[:, 1],
        h=a[:, 2],
        lo=a[:, 3],
        c=a[:, 4],
        sess=sess,
        off=a[:, 6],
        key=sess * 4096 + a[:, 6],
        dates=tuple(d for d, _, _ in days),
        contract=contract,
        seg=seg,
        bounds=np.stack([first, stop], axis=1),
    )


def flat_day(price: int, offs: range) -> list[tuple[int, int, int, int, int]]:
    """Constant-price minutes at the given offsets."""
    return [(o, price, price, price, price) for o in offs]


def test_session_table_prior_levels_not_across_roll() -> None:
    """Session table prior levels not across roll."""
    d1 = [(o, 100, 105, 95, 100) for o in range(800, 1300)]
    days = [(date(2015, 3, 2), 1, d1), (date(2015, 3, 3), 1, d1), (date(2015, 3, 4), 2, d1)]
    t = data_f.session_table(make_minutes(days))
    assert math.isnan(t.loc[0, "PRTH_H"])
    assert t.loc[1, "PRTH_H"] == 105
    assert math.isnan(t.loc[2, "PRTH_H"])  # new contract: no level across the roll
    assert t.loc[1, "ON_H"] == 105  # minutes 800-859 are overnight
    assert bool(t.loc[0, "roll_skip"])
    assert bool(t.loc[2, "roll_skip"])


def test_touch_bounce_and_refractory() -> None:
    """Touch bounce and refractory."""
    # price above level 100, dips to 101 (within one tick) at 08:30, then rises: support bounce.
    mins = [(o, 110, 110, 110, 110) for o in range(850, 1400 - 20)]
    mins = [
        (o, *((110, 110, 101, 110) if o in {870, 880} else (110, 110, 110, 110))) for o, *_ in mins
    ]
    m = make_minutes([(date(2015, 3, 3), 1, mins)])
    d = l12_f._day(m, 0, [])
    assert d is not None
    _, rows, out = l12_f._touch_rows(d, np.array([100], dtype=np.int64))
    assert len(rows) == 1  # the 08:40 touch is inside the 30-minute refractory period
    assert d.t[rows[0]] == 870
    assert out[0].tolist() == [1.0, 1.0]
    _, rows, out = l12_f._touch_rows(d, np.array([99], dtype=np.int64))
    assert len(rows) == 0  # low 101 is two ticks away


def test_crossing_signed_move() -> None:
    """Crossing signed move."""
    mins = []
    for o in range(850, 1380):
        p = 100 if o < 900 else 102 + (o - 900) // 10
        mins.append((o, p, p, p, p))
    m = make_minutes([(date(2015, 3, 3), 1, mins)])
    d = l12_f._day(m, 0, [])
    assert d is not None
    _, rows, bp, tk, _ = l12_f._cross_rows(d, np.array([101], dtype=np.int64), 6.3)
    assert len(rows) == 1
    assert tk[0, 0] == pytest.approx((102 + 15 // 10) - 102)  # 15 minutes later
    assert bp[0, 0] > 0


def test_random_levels_deterministic() -> None:
    """Random levels deterministic."""
    a = l12_f.random_levels("ZN", date(2016, 5, 4), 1000.0, 1040.0)
    b = l12_f.random_levels("ZN", date(2016, 5, 4), 1000.0, 1040.0)
    assert np.array_equal(a, b)
    assert a.min() >= 980
    assert a.max() <= 1060


def _bars(h: list[int], lo: list[int], c: list[int]) -> l3_f.Bars:
    n = len(c)
    return l3_f.Bars(
        size="5m",
        o=np.array(c, np.int64),
        h=np.array(h, np.int64),
        lo=np.array(lo, np.int64),
        c=np.array(c, np.int64),
        sess=np.zeros(n, np.int64),
        close_off=np.arange(n, dtype=np.int64) + 900,
        close_ns=np.arange(n, dtype=np.int64) * NS,
        seg=np.zeros(n, np.int64),
        atr_prev=np.full(n, 2.0),
        sunday=np.zeros(n, bool),
    )


def test_zigzag_confirmation_and_causality() -> None:
    """Zigzag confirmation and causality."""
    c = [10, 12, 14, 16, 15, 13, 11, 12, 14, 16, 18, 17, 14, 12]
    b = _bars([x + 1 for x in c], [x - 1 for x in c], c)
    pv = l3_f.zigzag(b)
    assert (pv.known > pv.idx).all()
    assert not pv.high[0]
    assert pv.idx[0] == 0
    assert pv.known[0] == 1  # start: low 9, high 13 >= 9 + 4
    assert pv.high[1]
    assert pv.idx[1] == 3
    assert pv.price[1] == 17
    assert pv.known[1] == 5
    assert not pv.high[2]
    assert pv.idx[2] == 6
    assert pv.price[2] == 10
    # truncating the future never changes a pivot already known
    for cut in range(5, len(c)):
        bc = _bars([x + 1 for x in c[:cut]], [x - 1 for x in c[:cut]], c[:cut])
        pc = l3_f.zigzag(bc)
        k = pv.known < cut
        assert np.array_equal(pc.idx, pv.idx[k])
        assert np.array_equal(pc.known, pv.known[k])


def test_cp21_first_close_beyond_consumes_level() -> None:
    """Cp21 first close beyond consumes level."""
    t = pd.DataFrame({t_: [np.nan] for t_ in (*data_f.PRIOR_TYPES, *data_f.ON_TYPES)})
    t["on_last"] = np.nan
    t["PRTH_H"] = 20.0
    c = [10, 12, 20, 21, 19, 22, 23]
    b = _bars([x + 1 for x in c], [x - 1 for x in c], c)
    sigs, cnt = l3_f.cp21(b, t, 1000)
    assert [s.bar for s in sigs] == [3]  # close 20 is at, not beyond; 22 later is not fresh
    s = sigs[0]
    assert s.side == 1
    assert s.stop == pytest.approx(18.0)
    assert s.target == pytest.approx(21 + 2 * 3)
    assert cnt.detected == 1


def test_simulate_stop_fill_worse_of_stop_and_open() -> None:
    """Simulate stop fill worse of stop and open."""
    day = date(2015, 3, 3)
    mins = flat_day(100, range(850, 1000))
    mins = [(o, *((95, 96, 94, 95) if o == 960 else (100, 100, 100, 100))) for o, *_ in mins]
    m = make_minutes([(day, 1, mins)])
    t = data_f.session_table(m).assign(full=True, roll_skip=False)
    b = l3_f.Bars(
        size="5m",
        o=np.array([100]),
        h=np.array([100]),
        lo=np.array([100]),
        c=np.array([100]),
        sess=np.array([0]),
        close_off=np.array([950]),
        close_ns=np.array([0]),
        seg=np.array([0]),
        atr_prev=np.array([2.0]),
        sunday=np.array([False]),
    )
    env = l3_f.Env(m=m, table=t, fomc={}, auctions=frozenset(), quiet=False)
    sig = l3_f.Signal(bar=0, side=1, level=99, stop=98.0, target=110.0, kind="PRTH_H")
    tr = l3_f.simulate(b, sig, env, fade=False)
    assert tr is not None
    assert tr.reason == "stop"
    assert tr.exit == 94.0  # min(98, 95) - 1
    tr2 = l3_f.simulate(b, sig, env, fade=True)  # short, stop at 110 (never), target at 98
    assert tr2 is not None
    assert tr2.reason == "target"
    assert tr2.exit == 98.0
    assert tr2.side == -1
    assert tr2.gross_bp > 0


def test_target_needs_trade_through() -> None:
    """Target needs trade through."""
    day = date(2015, 3, 3)
    mins = [
        (o, *((100, 105, 100, 104) if o == 960 else (100, 100, 100, 100))) for o in range(850, 1000)
    ]
    m = make_minutes([(day, 1, mins)])
    t = data_f.session_table(m).assign(full=True, roll_skip=False)
    b = l3_f.Bars(
        size="5m",
        o=np.array([100]),
        h=np.array([100]),
        lo=np.array([100]),
        c=np.array([100]),
        sess=np.array([0]),
        close_off=np.array([950]),
        close_ns=np.array([0]),
        seg=np.array([0]),
        atr_prev=np.array([2.0]),
        sunday=np.array([False]),
    )
    env = l3_f.Env(m=m, table=t, fomc={}, auctions=frozenset(), quiet=False)
    at = l3_f.Signal(bar=0, side=1, level=99, stop=90.0, target=105.0, kind="R")
    assert l3_f.simulate(b, at, env, fade=False).reason != "target"  # high = target only
    below = l3_f.Signal(bar=0, side=1, level=99, stop=90.0, target=104.0, kind="R")
    assert l3_f.simulate(b, below, env, fade=False).exit == 104.0


def test_holm_and_floored_t() -> None:
    """Holm and floored t."""
    assert run_f.holm([0.02, 0.04, 0.03]) == pytest.approx([0.06, 0.06, 0.06])
    x = np.r_[np.ones(50), -np.ones(50)] * 0.0 + 1.0
    assert math.isnan(run_f.floored_t(x)) or run_f.floored_t(x) > 0
    rng = np.random.default_rng(0)
    y = rng.normal(0.1, 1.0, 500)
    assert run_f.floored_t(y) <= y.mean() / (y.std(ddof=1) / math.sqrt(len(y))) + 1e-12


def test_blocked_offsets() -> None:
    """Blocked offsets."""
    w = data_f.blocked_offs(date(2015, 3, 18), {date(2015, 3, 18): 13 * 60 + 30}, frozenset())
    assert (data_f.tod_to_off(8 * 60), data_f.tod_to_off(9 * 60)) in w
    assert (data_f.tod_to_off(13 * 60 + 30), data_f.tod_to_off(24 * 60)) in w
    assert data_f.off_to_tod(860) == 8 * 60 + 20


def test_cp22_confirm_and_void() -> None:
    """Cp22 confirm and void."""
    c = [15, 17, 20, 19, 16]
    h = [16, 18, 22, 21, 17]
    b = _bars(h, [x - 1 for x in c], c)
    st = l3_f._Setup(level=20, side=-1, poke=2, end=5, kind="PRTH_H")
    assert l3_f._resolve(b, st) == (3, 22)  # close 19 <= 20 - 1, excursion 2 <= 1.0 x ATR 2
    b2 = _bars([16, 18, 23, 21, 17], [x - 1 for x in c], c)
    assert l3_f._resolve(b2, st) is None  # excursion 3 > 2: void
    b3 = _bars(h, [x - 1 for x in c], [15, 17, 21, 21, 21])
    assert l3_f._resolve(b3, l3_f._Setup(level=20, side=-1, poke=2, end=5, kind="X")) is None
