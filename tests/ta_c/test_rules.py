"""End-to-end known answers: scripted sessions through a rule and the order engine.

Scripted minutes (``tests.ta_b._bars.scripted``): the close steps to each keyed price at the keyed
New York time; a minute's open is the previous close, its high and low span open and close. ZN tick
1/64, so a stop at L that a minute opening below L reaches fills at L + 1/64.
"""

import math

import numpy as np
import pytest

from tests.ta_c._mk import CAL, TICK, gross, ns, run, scripted_market, seg_of, weekdays
from ustalpha.ta import engine as eng
from ustalpha.ta.families_c import ranges, raschke
from ustalpha.ta.orders import Fill

T = TICK


def _one(res):
    assert len(res.trades) == 1, res.trades
    return res.trades.iloc[0]


def test_w18_oops_stop_fill_with_slippage_and_quiet_exit():
    d1, d2 = weekdays("2015-03-02", 2)
    days = {
        d1: [("e18:00", 125.0), ("09:00", 125.25), ("10:00", 124.75), ("12:00", 125.0)],
        d2: [("e18:00", 125.0), ("08:00", 124.5), ("09:00", 125.0)],
    }
    om = scripted_market(days)
    _, res = run("W18", om)
    tr = _one(res)
    assert tr["side"] == 1
    assert tr["entry_ns"] == ns(d2, "09:01")  # the 09:00 minute reaches 124.75
    assert tr["exit_ns"] == ns(d2, "14:55")
    assert tr["gross_bp"] == pytest.approx(gross(1, 124.75 + T, 125.0))
    _, rq = run("W18", om, eng.Variant.QUIET)
    tq = _one(rq)
    assert tq["exit_ns"] == ns(d2, "09:30")  # forced out at the 09:30 quiet window


def _stretch_days(jump: str) -> dict:
    days = {
        d: [("e18:00", 125.0), ("09:00", 125.25), ("10:00", 124.875), ("11:00", 125.0)]
        for d in weekdays("2015-03-02", 10)
    }
    last = weekdays("2015-03-02", 11)[-1]
    days[last] = [("e18:00", 125.0), (jump, 125.25)]
    return days


def test_w01_stretch_breakout():
    # Stretch = mean of min(H - O, O - L) = min(0.25, 0.125) = 0.125 over ten sessions
    om = scripted_market(_stretch_days("09:10"))
    last = weekdays("2015-03-02", 11)[-1]
    ia, res = run("W01", om)
    assert len(ia) == 1
    tr = _one(res)
    assert tr["entry_ns"] == ns(last, "09:11")
    assert tr["gross_bp"] == pytest.approx(gross(1, 125.125 + T, 125.25))
    assert ia.entry_level[0] == pytest.approx(125.125)


def test_quiet_variant_drops_a_blocked_stop_entry_instead_of_deferring_it():
    om = scripted_market(_stretch_days("08:40"))  # the stop fills at 08:40, inside 08:00-09:00
    _, res_all = run("W01", om)
    _, res_q = run("W01", om, eng.Variant.QUIET)
    assert len(res_all.trades) == 1
    assert len(res_q.trades) == 0


def test_w45_enters_at_1440_and_exits_at_1455():
    d = weekdays("2015-03-02", 1)[0]
    om = scripted_market({d: [("e18:00", 125.0), ("08:30", 125.1), ("14:45", 125.2)]})
    _, res = run("W45", om)
    tr = _one(res)
    assert tr["side"] == 1
    assert tr["entry_ns"] == ns(d, "14:41")
    assert tr["exit_ns"] == ns(d, "14:55")
    assert tr["gross_bp"] == pytest.approx(gross(1, 125.1, 125.2))


def test_w15_momentum_pinball_two_entries():
    ds = weekdays("2015-03-02", 6)
    days = {d: [("e18:00", p)] for d, p in zip(ds[:5], [125.0, 124.9, 124.7, 124.4, 124.0],
                                                strict=True)}  # fmt: skip
    days[ds[5]] = [("e18:00", 124.0), ("08:40", 124.1), ("09:00", 123.95), ("10:00", 124.2),
                   ("11:00", 123.9), ("12:00", 124.3)]  # fmt: skip
    om = scripted_market(days)
    _, res = run("W15", om)
    tr = res.trades
    assert len(tr) == 2
    entry = 124.1 + T + T  # one tick above the first-hour high, plus one tick of slippage
    assert tr["gross_bp"].iloc[0] == pytest.approx(gross(1, entry, 123.95 - T))
    assert tr["gross_bp"].iloc[1] == pytest.approx(gross(1, entry, 124.3))
    assert tr["entry_ns"].tolist() == [ns(ds[5], "10:01"), ns(ds[5], "12:01")]


def test_w12_turtle_soup_trigger():
    ds = weekdays("2015-03-02", 21)
    days = {d: [("e18:00", 125.0)] for d in ds[:20]}
    days[ds[2]] = [("e18:00", 124.0)]  # the 20-session low, 18 sessions old
    days[ds[20]] = [("e18:00", 125.0), ("09:00", 123.9), ("09:30", 124.5)]
    om = scripted_market(days)
    ia, res = run("W12", om)
    tr = _one(res)
    assert tr["side"] == 1
    assert ia.entry_level[0] == pytest.approx(124.0 + 5 * T)
    assert ia.exit_i[0] == -1  # the stop one tick under 123.9 is never hit
    assert tr["gross_bp"] == pytest.approx(gross(1, 124.0 + 5 * T + T, 124.5))
    assert tr["entry_ns"] == ns(ds[20], "09:31")


def test_w31_naked_poc_reaction_to_vwap():
    d1, d2 = weekdays("2015-03-02", 2)
    days = {
        d1: [("e18:00", 125.0), ("10:00", 125.5)],
        d2: [("e18:00", 125.5), ("10:00", 125.0), ("10:02", 125.25), ("11:00", 125.6)],
    }
    vol = {d1: [("e18:00", 100.0), ("08:20", 1000.0), ("10:00", 10.0)]}
    om = scripted_market(days, volume=vol)
    _, res = run("W31", om)
    tr = _one(res)
    assert tr["side"] == 1
    assert tr["entry_ns"] == ns(d2, "10:06")
    assert tr["exit_ns"] == ns(d2, "11:02")
    assert tr["gross_bp"] == pytest.approx(gross(1, 125.25, 125.6))


def test_naked_poc_is_cleared_by_an_overnight_touch():
    d1, d2 = weekdays("2015-03-02", 2)
    days = {
        d1: [("e18:00", 125.0), ("10:00", 125.5)],
        d2: [("e18:00", 125.5), ("03:00", 125.0), ("04:00", 125.5)],
    }
    vol = {d1: [("e18:00", 100.0), ("08:20", 1000.0), ("10:00", 10.0)]}
    om = scripted_market(days, volume=vol)
    _, res = run("W31", om)
    assert len(res.trades) == 0


def test_w38_london_range_break_and_stop():
    d = "2015-03-10"  # London 08:00 = 04:00 New York this week
    days = {d: [("e18:00", 125.0), ("03:30", 125.5), ("03:40", 125.0), ("04:30", 125.25),
                ("04:40", 125.0), ("09:00", 125.4), ("10:00", 125.0)]}  # fmt: skip
    om = scripted_market(days)
    seg = seg_of(om)
    assert ranges.london_range(seg, seg.days[0]) == (125.25, 125.0)
    _, res = run("W38", om)
    tr = _one(res)
    assert tr["side"] == 1
    assert tr["entry_ns"] == ns(d, "09:06")
    assert tr["exit_ns"] == ns(d, "10:06")
    assert tr["gross_bp"] == pytest.approx(gross(1, 125.4, 125.0))


def test_holy_grail_entries_follow_the_rule_on_a_random_walk():
    from tests.ta_b._bars import synthetic_minutes  # noqa: PLC0415
    from tests.ta_c._mk import market  # noqa: PLC0415
    from ustalpha.ta import indicators as ind  # noqa: PLC0415

    om = market(synthetic_minutes(25, 3, vol_ticks=2.0))
    seg = seg_of(om)
    ia, _ = run("W14", om)
    assert len(ia) > 5
    adx, _, _ = ind.adx(seg.bh, seg.bl, seg.bc, raschke.GRAIL_ADX_N)
    ema = ind.ema(seg.bc, raschke.GRAIL_EMA)
    cross = np.flatnonzero((adx[:-1] <= 30) & (adx[1:] > 30)) + 1
    sess = om.ctxs[0][1].bars_by_size[5]["session_date"].to_numpy()
    firsts = 0
    for k in range(len(ia)):
        i, side, lvl = int(ia.entry_i[k]), int(ia.side[k]), float(ia.entry_level[k])
        assert (seg.mh[i] >= lvl) if side > 0 else (seg.ml[i] <= lvl)
        reentry = (
            k > 0
            and int(ia.side[k - 1]) == side
            and float(ia.entry_level[k - 1]) == lvl
            and int(ia.exit_kind[k - 1]) == Fill.STOP
        )
        if reentry:
            continue  # a re-entry at the original level after a stop-out
        v = int(np.searchsorted(seg.blast, i)) - 1  # the bar before the fill's bar
        assert lvl == pytest.approx(seg.bh[v] + T if side > 0 else seg.bl[v] - T)
        firsts += 1
        assert seg.bl[v] <= ema[v] <= seg.bh[v]  # the stop sits off a bar touching the EMA
        setups = [s for s in cross[cross <= v].tolist() if sess[s] == sess[v + 1]]
        assert any(side == (1 if seg.bc[s] > ema[s] else -1) for s in setups)
    assert firsts > 5


def test_every_rule_runs_on_a_random_walk_with_two_contracts():
    from tests.ta_c._mk import market  # noqa: PLC0415
    from tests.ta_c.test_causality import raw_two_contracts  # noqa: PLC0415
    from ustalpha.ta.families_c import RULES  # noqa: PLC0415

    om = market(raw_two_contracts(), CAL)
    assert len(om.ctxs) == 2
    traded = 0
    for rid in RULES:
        _, res = run(rid, om)
        traded += bool(len(res.trades))
        assert res.trades["hold_min"].ge(0).all()
        assert math.isfinite(float(res.daily_net_bp.sum()))
    assert traded >= 38
