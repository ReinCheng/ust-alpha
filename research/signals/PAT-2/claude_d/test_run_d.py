# ruff: noqa: D103, PT018
"""Known-answer tests of PAT-2 screener D (``run_d.py`` and the ``pat2d_*`` modules).

Run from the worktree root: ``uv run --locked pytest research/signals/PAT-2/claude_d -q``.
Synthetic data only (no vendor file is read), except the results-file seal checks.
"""

import json
import math
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pat2d_data as pdata
import pat2d_detect as pdet
import pat2d_sim as psim
import pytest

HERE = Path(__file__).resolve().parent
NY = "America/New_York"


# ---- synthetic minutes ---------------------------------------------------------------------


def _sessions(n: int, start: date = date(2014, 3, 3)) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def synth_minutes(
    n_sess: int = 40, seed: int = 1, inst_switch: int | None = None, step: int = 5
) -> pdata.Minutes:
    """Random-walk minutes every ``step`` minutes of each 18:00-17:00 session (ZN tick grid)."""
    rng = np.random.default_rng(seed)
    days = _sessions(n_sess)
    starts = pdata._session_start_ns(days)
    offs = np.arange(0, pdata.SESSION_MINUTES, step)
    ts, sess, off = [], [], []
    for i, s0 in enumerate(starts):
        ts.append(s0 + offs * 60_000_000_000)
        sess.append(np.full(len(offs), i))
        off.append(offs)
    ts_a = np.concatenate(ts)
    n = len(ts_a)
    px = 120 + np.cumsum(rng.normal(0, 0.02, n))
    px = np.round(px * 64) / 64
    hi = px + np.round(rng.uniform(0, 0.03, n) * 64) / 64
    lo = px - np.round(rng.uniform(0, 0.03, n) * 64) / 64
    inst = np.full(n_sess, 1, dtype=np.int64)
    if inst_switch is not None:
        inst[inst_switch:] = 2
    return pdata.Minutes(
        root="ZN",
        ts_ns=ts_a.astype(np.int64),
        open=px.copy(),
        high=hi,
        low=lo,
        close=px.copy(),
        volume=rng.integers(1, 100, n).astype(float),
        sess=np.concatenate(sess).astype(np.int64),
        offset=np.concatenate(off).astype(np.int64),
        sessions=tuple(days),
        sess_inst=inst,
        sess_start_ns=starts,
    )


def _truncate(m: pdata.Minutes, n_sess: int) -> pdata.Minutes:
    k = m.sess < n_sess
    return pdata.Minutes(
        root=m.root,
        ts_ns=m.ts_ns[k],
        open=m.open[k],
        high=m.high[k],
        low=m.low[k],
        close=m.close[k],
        volume=m.volume[k],
        sess=m.sess[k],
        offset=m.offset[k],
        sessions=m.sessions[:n_sess],
        sess_inst=m.sess_inst[:n_sess],
        sess_start_ns=m.sess_start_ns[:n_sess],
    )


# ---- seals and ticks -------------------------------------------------------------------------


def test_seal_refuses_2025() -> None:
    pdata.check_seal(date(2024, 12, 31))
    with pytest.raises(pdata.SealError):
        pdata.check_seal(date(2025, 1, 1))
    with pytest.raises(pdata.SealError):
        pdata.load_minutes("ZN", date(2024, 12, 1), date(2025, 1, 2))


def test_zt_tick_change() -> None:
    assert pdata.tick_size("ZT", date(2019, 1, 11)) == 1 / 128
    assert pdata.tick_size("ZT", date(2019, 1, 14)) == 1 / 256
    assert pdata.tick_size("ZN", date(2012, 1, 3)) == 1 / 64
    assert pdata.tick_size("UB", date(2020, 1, 3)) == 1 / 32


def test_results_respect_windows() -> None:
    p = HERE / "results.json"
    if not p.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(p.read_text())
    if "stage1" in res:
        assert res["stage1"]["window"][1] <= "2018-12-31"
    if "stage2" in res and "window" in res["stage2"]:
        assert res["stage2"]["window"][1] < "2025-01-01"
        assert set(res["stage2"]["results"]) <= set(res["stage1"]["selection"]["stage2_settings"])


# ---- bars ------------------------------------------------------------------------------------


def test_bar_anchor_and_daily_cut() -> None:
    m = synth_minutes(3)
    b2 = pdata.make_bars(m, "2h")
    tod = pd.DatetimeIndex(b2.close_ns, tz="UTC").tz_convert(NY)
    assert tod[0].hour == 20 and tod[0].minute == 0  # first 2h bar 18:00-20:00
    assert (b2.close_tod[b2.slot == 11] == 17 * 60).all()  # 16:00-17:00 stub
    b4 = pdata.make_bars(m, "4h")
    assert {int(x) for x in b4.close_tod} == {22 * 60, 2 * 60, 6 * 60, 10 * 60, 14 * 60, 17 * 60}
    bd = pdata.make_bars(m, "1d")
    assert len(bd) == 3 and (bd.close_tod == 15 * 60).all()
    keep = (m.sess == 0) & (m.offset < pdata.DAILY_CLOSE_OFFSET)
    assert bd.high[0] == m.high[keep].max()
    assert bd.close[0] == m.close[keep][-1]  # 14:55 minute, before 15:00


def test_bars_never_span_contracts() -> None:
    m = synth_minutes(10, inst_switch=6)
    b = pdata.make_bars(m, "2h")
    assert b.seg.max() == 1
    for s in np.unique(b.seg):
        assert len(set(m.sess_inst[b.sess[b.seg == s]].tolist())) == 1


def test_relative_volume_excludes_today() -> None:
    v = np.arange(1.0, 26.0)
    rv = pdata.relative_volume(v, np.arange(25), np.zeros(25, dtype=np.int64), n=20)
    assert np.isnan(rv[:20]).all()
    assert rv[20] == pytest.approx(21.0 / np.median(v[:20]))


def test_roll_block_and_contract_last() -> None:
    m = synth_minutes(10, inst_switch=6)
    info = pdata.session_info(m)
    assert info.roll_block.tolist() == [False] * 4 + [True, True, True] + [False] * 3
    assert info.contract_last[0] == 5 and info.contract_last[7] == 9


# ---- primitives ------------------------------------------------------------------------------


def test_atr_uses_previous_bar() -> None:
    h = np.array([2.0] * 16)
    lo = np.array([1.0] * 16)
    c = np.array([1.5] * 16)
    h[15] = 10.0
    a = pdet.wilder_atr_prev(h, lo, c, n=14)
    assert np.isnan(a[:14]).all()
    assert a[14] == pytest.approx(1.0)
    assert a[15] == pytest.approx(1.0)  # bar 15's huge range is not in A[15]


def test_zigzag_confirmation_times() -> None:
    h = np.array([10, 11, 12, 11, 9.5, 9, 10, 11.5, 11], dtype=float)
    lo = h - 0.5
    a = np.full(len(h), 1.0)
    zz = pdet.ZigZag(h, lo, a, k=2.0)
    got = [zz.update(t) for t in range(len(h))]
    piv = [p for p in got if p is not None]
    assert (piv[0].kind, piv[0].price, piv[0].t, piv[0].known) == (-1, 9.5, 0, 2)  # 12 >= 9.5 + 2
    assert (piv[1].kind, piv[1].price, piv[1].t, piv[1].known) == (1, 12.0, 2, 4)  # 9 <= 12 - 2
    assert (piv[2].kind, piv[2].price, piv[2].t, piv[2].known) == (-1, 8.5, 5, 7)  # 11.5 >= 10.5
    assert len(piv) == 3


def test_line_floor_and_cap() -> None:
    ln = pdet.Line(0, 10.0, -1.0, floor=7.0)
    assert ln.at(1) == 9.0 and ln.at(5) == 7.0
    assert pdet.Line(0, 10.0, 1.0, cap=11.0).at(3) == 11.0


def _seg(c: np.ndarray, a: float = 1.0) -> pdet.Seg:
    n = len(c)
    return pdet.Seg(
        root="ZN",
        daily=False,
        o=c,
        h=c + 0.1,
        lo=c - 0.1,
        c=c,
        rvol=np.ones(n),
        a=np.full(n, a),
        tick=np.full(n, 1 / 64),
        sess=np.zeros(n, dtype=np.int64),
        close_off=np.zeros(n, dtype=np.int64),
        info_open=np.zeros(1),
    )


def test_double_top_geometry_and_risk_cap() -> None:
    c = np.full(80, 100.0)
    c[:20] = np.linspace(90, 100, 20)  # prior uptrend
    s = _seg(c)
    piv = [
        pdet.Pivot(1, 104.0, 20, 22),
        pdet.Pivot(-1, 100.0, 30, 32),
        pdet.Pivot(1, 104.2, 40, 42),
    ]
    cands = pdet.build_double(piv, 42, s, top=True)
    assert len(cands) == 1
    side = cands[0].sides[0]
    assert side.direction == -1 and side.line.at(50) == 100.0
    assert side.stop == pytest.approx(104.2 + 1 / 64)
    assert side.ht == pytest.approx(4.2)
    # the stop sits beyond the 3 ATR minimum depth, so the risk cap (3 ATR) vetoes it (ruling R38)
    assert side.stop - (100.0 - 1 / 64) > pdet.RISK_CAP_ATR * 1.0
    assert not pdet.build_double([*piv[:2], pdet.Pivot(1, 106.0, 40, 42)], 42, s, top=True)


def test_precedence_keeps_more_pivots() -> None:
    def sig(p: str) -> pdet.Signal:
        return pdet.Signal(p, "", 10, -1, 1.0, 1.0, 2.0, 0.0, 6, 1.0, True, 0, 1.0)

    keep, drop = pdet.apply_precedence([sig("CP03"), sig("CP01"), sig("CP23"), sig("CP21")])
    assert {g.pattern for g in keep} == {"CP01", "CP21"}
    assert {g.pattern for g in drop} == {"CP03", "CP23"}


# ---- causality -------------------------------------------------------------------------------


@pytest.mark.parametrize("size", ["2h", "4h", "1d"])
def test_detector_is_causal(size: str) -> None:
    """Signals up to a cut are identical whether or not later sessions exist."""
    m = synth_minutes(60, seed=7)
    full = pdet.detect(pdata.make_bars(m, size), pdata.session_info(m), m.sessions, m.sess_inst)
    for cut in (30, 45):
        mt = _truncate(m, cut)
        bt = pdata.make_bars(mt, size)
        part = pdet.detect(bt, pdata.session_info(mt), mt.sessions, mt.sess_inst)
        last = len(bt) - 1

        def key(g: pdet.Signal) -> tuple[object, ...]:
            return (g.pattern, g.t, g.direction, round(g.stop, 9), round(g.target, 9), g.hold)

        a = sorted(
            key(g) for g in full.signals if g.t <= last and g.pattern not in {"CP21", "CP22"}
        )
        b = sorted(key(g) for g in part.signals if g.pattern not in {"CP21", "CP22"})
        assert a == b


def test_session_levels_are_causal() -> None:
    """CP21 and CP22 use only completed sessions (the roll block and prior-week tables)."""
    m = synth_minutes(40, seed=3)
    full = pdet.detect(pdata.make_bars(m, "2h"), pdata.session_info(m), m.sessions, m.sess_inst)
    mt = _truncate(m, 25)
    bt = pdata.make_bars(mt, "2h")
    part = pdet.detect(bt, pdata.session_info(mt), mt.sessions, mt.sess_inst)
    last = len(bt) - 1
    a = sorted(
        (g.pattern, g.t, g.direction)
        for g in full.signals
        if g.t <= last and g.pattern in {"CP21", "CP22"}
    )
    b = sorted((g.pattern, g.t, g.direction) for g in part.signals if g.pattern in {"CP21", "CP22"})
    assert a == b


# ---- simulation ------------------------------------------------------------------------------


def _book_and_bars(m: pdata.Minutes) -> tuple[psim.Book, pdata.Bars]:
    info = pdata.session_info(m)
    bpp = np.full(len(m.sessions), 10.0)
    book = psim.make_book(m, info, bpp, m.sessions[0], m.sessions[-1])
    return book, pdata.make_bars(m, "2h")


def test_stop_and_target_fills() -> None:
    m = synth_minutes(8, seed=2)
    book, b = _book_and_bars(m)
    t = int(np.flatnonzero((b.sess == 2) & (b.close_tod == 12 * 60))[0])
    i0 = int(np.searchsorted(m.ts_ns, b.close_ns[t]))
    px = float(m.close[i0])
    tick = 1 / 64
    m.low[i0 + 3] = px - 1.0  # crash through a long stop on the third minute after the fill
    m.open[i0 + 3] = px - 0.5
    g = pdet.Signal("CP01", "", t, 1, px, 1.0, px - 0.25, px + 5.0, 20, 1.0, True, t - 10, px)
    tr = psim.simulate_trade(g, b, book, side=1, stop=px - 0.25, target=px + 5.0)
    assert tr is not None and tr.reason == "stop"
    assert tr.px_out == pytest.approx(px - 0.5 - tick)  # worse of stop and open, plus one tick
    assert tr.gross_bp == pytest.approx((px - 0.5 - tick - px) * 10.0)
    # H2 mirror: short with the H1 target as stop and the H1 stop as target -> target fill
    tr2 = psim.simulate_trade(g, b, book, side=-1, stop=px + 5.0, target=px - 0.25)
    assert tr2 is not None and tr2.reason == "target" and tr2.px_out == pytest.approx(px - 0.25)


def test_target_needs_trade_through() -> None:
    m = synth_minutes(8, seed=2)
    book, b = _book_and_bars(m)
    t = int(np.flatnonzero((b.sess == 2) & (b.close_tod == 12 * 60))[0])
    i0 = int(np.searchsorted(m.ts_ns, b.close_ns[t]))
    px = float(m.close[i0])
    span = slice(i0 + 1, i0 + 400)
    m.high[span] = np.minimum(m.high[span], px + 0.5)
    m.low[span] = np.maximum(m.low[span], px - 0.9)
    m.high[i0 + 5] = px + 0.5  # touches the target exactly: no fill
    g = pdet.Signal("CP01", "", t, 1, px, 1.0, px - 1.0, px + 0.5, 6, 1.0, True, t - 10, px)
    tr = psim.simulate_trade(g, b, book, side=1, stop=px - 1.0, target=px + 0.5)
    assert tr is not None and tr.reason in {"time", "force"}


def test_daily_series_books_gross_and_costs() -> None:
    m = synth_minutes(10, seed=4)
    book, b = _book_and_bars(m)
    t = int(np.flatnonzero((b.sess == 2) & (b.close_tod == 12 * 60))[0])
    g = pdet.Signal("CP01", "", t, 1, 0.0, 1.0, -1e9, 1e9, 30, 1.0, True, t - 10, 0.0)
    tr = psim.simulate_trade(g, b, book, side=1, stop=-1e9, target=1e9)
    assert tr is not None and tr.reason == "time" and tr.cal_out > tr.cal_in
    x = psim.daily_series([tr], len(book.cal_days), 0.1)
    assert x.sum() == pytest.approx(tr.gross_bp - 0.2)
    assert len(tr.pieces) == tr.cal_out - tr.cal_in + 1


def test_forced_exit_at_roll() -> None:
    m = synth_minutes(12, seed=5, inst_switch=8)
    book, b = _book_and_bars(m)
    t = int(np.flatnonzero((b.sess == 4) & (b.close_tod == 12 * 60))[0])
    g = pdet.Signal("CP01", "", t, 1, 0.0, 1.0, -1e9, 1e9, 78, 1.0, True, t - 10, 0.0)
    tr = psim.simulate_trade(g, b, book, side=1, stop=-1e9, target=1e9)
    assert tr is not None and tr.reason == "force"
    assert tr.i_out == book.info.mark_minute[7]  # 15:00 mark of the old front's last session


def test_floored_t() -> None:
    rng = np.random.default_rng(0)
    x = rng.normal(0.1, 1.0, 500)
    t, f = psim.t_stats(x)
    assert abs(f) <= abs(t) + 1e-12
    assert math.isnan(psim.t_stats(np.zeros(10))[0])
