"""Known-answer and causality tests of the OPS-1 round-2 code (``round2.py``).

Run: ``uv run --locked pytest research/signals/OPS-1/claude_r2/test_round2.py``.

Synthetic markets hold a few one-minute bars per session (08:59, 10:59, 14:59, 15:30 New York),
so every entry, exit, return and decision has a known answer. Causality tests change only
information that arrives after the decision (prices after the 15:00 mark of the session before,
roll rows of later sessions, returns after the entry) and require the decision to stay the same.
"""

import datetime as dt
import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("round2.py")
    spec = importlib.util.spec_from_file_location("ops1_claude_r2_round2", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
B = R.B

MON, TUE, WED = dt.date(2013, 6, 3), dt.date(2013, 6, 4), dt.date(2013, 6, 5)
FRI = dt.date(2013, 5, 31)


def _bars(points: list[tuple[dt.date, str, float]]) -> Any:
    """Round-1 ``Bars`` from (session, HH:MM New York, close) points."""
    pts = sorted(points, key=lambda p: pd.Timestamp(f"{p[0]} {p[1]}", tz=NY))
    stamps = [pd.Timestamp(f"{d} {hm}", tz=NY) for d, hm, _ in pts]
    ts = np.array([s.tz_convert("UTC").value for s in stamps], dtype=np.int64)
    close = np.array([c for _, _, c in pts], dtype=float)
    session = np.array([np.datetime64(d, "D") for d, _, _ in pts])
    mark_ok = np.array(
        [s.hour == 14 and s.date() == d for s, (d, _, _) in zip(stamps, pts, strict=True)]
    )
    return B.make_bars(ts, close, session, mark_ok)


def _day(d: dt.date, base: float, *, mark: bool = True) -> list[tuple[dt.date, str, float]]:
    """Bars of one session: 08:59, 10:59, (14:59 when ``mark``), 15:30, prices base + k/100."""
    out = [(d, "08:59", base + 0.01), (d, "10:59", base + 0.02), (d, "15:30", base + 0.04)]
    if mark:
        out.append((d, "14:59", base + 0.03))
    return out


def _contract(key: str, root: str, delivery: dt.date) -> object:
    return B.Contract(key=key, root=root, symbol=key, delivery_first_day=delivery, tick=1 / 32)


def _market(front: dict[tuple[str, dt.date], str], bars: dict[str, object]) -> object:
    deliveries = {
        "UBU3": ("UB", dt.date(2013, 9, 1)),
        "UBZ3": ("UB", dt.date(2013, 12, 1)),
        "ZBU3": ("ZB", dt.date(2013, 9, 1)),
        "ZBZ3": ("ZB", dt.date(2013, 12, 1)),
    }
    contracts = {k: _contract(k, *v) for k, v in deliveries.items()}
    sessions = frozenset({FRI, MON, TUE, WED})
    return B.Market(bars=bars, contracts=contracts, front=front, sessions=sessions)


def _op(day: dt.date, start: dt.date, end: dt.date) -> object:
    return B.Op(
        op_id=f"op{start}",
        date=day,
        close=dt.time(11, 0),
        start=start,
        end=end,
        direction=1,
        accepted=1e9,
        kind="Outright Coupon Purchase",
    )


# --------------------------------------------------------------------------------------------
# Known answers
# --------------------------------------------------------------------------------------------


def test_mod_duration_known_answer_and_bump() -> None:
    """Par duration: 13.837782 years at 6% and 30 years; a 1 bp bump agrees."""
    assert R.mod_duration(0.06, 30.0) == pytest.approx(13.837781833, abs=1e-8)

    def price(y: float) -> float:
        n = 60
        disc = (1 + y / 2) ** -np.arange(1, n + 1)
        return float(3.0 * disc.sum() + 100 * disc[-1])

    bump = 1e-4
    eff = (price(0.06 - bump) - price(0.06 + bump)) / (2 * bump) / 100
    assert eff == pytest.approx(R.mod_duration(0.06, 30.0), abs=1e-4)
    assert math.isnan(R.mod_duration(0.0, 10.0))


def test_par_yield_interpolation() -> None:
    """Par yields are linear between integer years and flat beyond 30."""
    row = {f"SVENPY{i:02d}": float(i) for i in range(1, 31)}
    assert R.par_yield_at(row, 25.5) == pytest.approx(0.255)
    assert R.par_yield_at(row, 40.0) == pytest.approx(0.30)
    assert R.par_yield_at(row, 7.0) == pytest.approx(0.07)


def test_basket_share() -> None:
    """Basket share of the union of ranges, inclusive days, overlaps counted once."""
    basket = (dt.date(2030, 1, 1), dt.date(2030, 1, 10))  # 10 inclusive days
    assert R.basket_share(basket, []) == 0.0
    assert R.basket_share(basket, [(dt.date(2029, 1, 1), dt.date(2031, 1, 1))]) == 1.0
    half = [(dt.date(2030, 1, 1), dt.date(2030, 1, 5))]
    assert R.basket_share(basket, half) == pytest.approx(0.5)
    # Overlapping ranges are counted once.
    two = [(dt.date(2030, 1, 1), dt.date(2030, 1, 5)), (dt.date(2030, 1, 3), dt.date(2030, 1, 6))]
    assert R.basket_share(basket, two) == pytest.approx(0.6)


def test_clean_hedge_rule() -> None:
    """R8 replaces a hedge at >= 25% with the nearest future under 10%."""
    shares = {"UB": 0.9, "ZB": 0.5, "TN": 0.05, "ZN": 0.0, "ZF": 0.0, "ZT": 0.0}
    assert R.clean_hedge("UB", "ZB", shares) == "TN"  # nearest clean by minimum term
    assert R.clean_hedge("UB", "ZB", shares | {"ZB": 0.24}) == "ZB"  # under 25%: kept
    assert R.clean_hedge("UB", "ZB", shares | {"TN": 0.10}) == "ZN"  # 10% is not clean
    dirty = dict.fromkeys(shares, 0.6)
    assert R.clean_hedge("UB", "ZB", dirty) == "ZB"  # no clean future: H1's hedge


def test_expanding_weights_known_answer_and_causal() -> None:
    """R4 sizes: expanding median, clip, unit fallback; later pairs change nothing."""
    d1, d2 = MON, TUE
    w = R.expanding_weights([d1, d1, d2], np.array([1.0, 3.0, 2.0]))
    np.testing.assert_allclose(w, [0.5, 1.5, 1.0])
    clipped = R.expanding_weights([d1, d1], np.array([1.0, 100.0]))
    np.testing.assert_allclose(clipped, [0.25, 100 / 50.5])
    assert R.expanding_weights([d1], np.array([math.nan]))[0] == 1.0
    # A later pair never changes an earlier weight.
    more = R.expanding_weights([d1, d1, d2, WED], np.array([1.0, 3.0, 2.0, 50.0]))
    np.testing.assert_allclose(more[:3], w)


def test_pair_vol_known_answer_and_causal() -> None:
    """Trailing pair volatility: known SD, returns after entry ignored, 40-return floor."""
    cal = [dt.date(2013, 1, 1) + dt.timedelta(days=i) for i in range(80)]
    rf = {d: (1.0 if i % 2 else -1.0) for i, d in enumerate(cal)}
    rg = dict.fromkeys(cal, 0.0)
    entry = cal[69]
    assert R.pair_vol(rf, rg, cal, entry) == pytest.approx(math.sqrt(60 / 59))
    later = {d: (v if d <= entry else 1e6) for d, v in rf.items()}
    assert R.pair_vol(later, rg, cal, entry) == R.pair_vol(rf, rg, cal, entry)
    gappy = {d: (v if i % 2 else math.nan) for i, (d, v) in enumerate(rf.items())}
    assert math.isnan(R.pair_vol(gappy, rg, cal, entry))  # 30 returns < 40


def test_score_pair_known_answer() -> None:
    """Gross, slices, costs, sign, weights and the give-back leg on known prices."""
    f = B.LegPx(
        key="F", entry=100.0, at_0844=0.0, at_0859=100.1, exit=100.2, mark_d=100.15, tick=0.01
    )
    g = B.LegPx(
        key="G", entry=100.0, at_0844=0.0, at_0859=100.0, exit=100.05, mark_d=100.05, tick=0.01
    )
    px = B.Priced(entry_session=MON, f=f, g=g)
    kw = {"f": "ZN", "g": "ZF", "dur_f": 10.0, "dur_g": 5.0, "cost4": 0.1}
    s = R.score_pair(px, direction=1, exit_clock=dt.time(11, 0), **kw)
    assert s["gross_bp"] == pytest.approx(2.0 - 1.0)
    assert s["overnight_bp"] == pytest.approx(1.0)
    assert s["intraday_bp"] == pytest.approx(0.0)
    assert s["desk_cost_bp"] == pytest.approx(0.1)
    tick = R.tick_leg_bp(100.0, 0.01, "ZN", 10.0) + R.tick_leg_bp(100.0, 0.01, "ZF", 5.0)
    assert s["tick_cost_bp"] == pytest.approx(tick)
    # Sales flip the sign; weights scale gross and costs together.
    s2 = R.score_pair(px, direction=-1, exit_clock=dt.time(11, 0), w=2.0, **kw)
    assert s2["gross_bp"] == pytest.approx(-2.0)
    assert s2["desk_cost_bp"] == pytest.approx(0.2)
    # The give-back: short the pair from the exit to 15:00 (F fell 0.05 after the close).
    s3 = R.score_pair(px, direction=1, exit_clock=dt.time(11, 0), reverse=True, **kw)
    rev = 1e4 * 0.05 / 100.2 / 10.0
    assert s3["reversed"]
    assert s3["gross_bp"] == pytest.approx(1.0 + rev)
    assert s3["intraday_bp"] == pytest.approx(rev)
    assert s3["desk_cost_bp"] == pytest.approx(0.2)
    # A window that closes at 15:00 has no reversal leg.
    s4 = R.score_pair(px, direction=1, exit_clock=dt.time(15, 0), reverse=True, **kw)
    assert not s4["reversed"]
    assert s4["gross_bp"] == pytest.approx(1.0)


def test_tick_leg_matches_round1_at_fixed_duration() -> None:
    """tick-v1 per leg equals round 1's at the fixed durations."""
    got = R.tick_leg_bp(112.5, 1 / 64, "ZN", R.DURATION["ZN"])
    assert got == pytest.approx(B.stress_leg_bp(112.5, 1 / 64, "ZN"))


# --------------------------------------------------------------------------------------------
# Calendar and the R7 entry convention
# --------------------------------------------------------------------------------------------


def test_calendar_skips_early_closes_and_keeps_vendor_gap() -> None:
    """R7 calendar: early closes skipped, weekends out, the vendor gap kept."""
    cal = R.exchange_calendar({FRI, MON, TUE, dt.date(2013, 6, 1)}, early={MON})
    assert cal[:2] == [FRI, TUE]  # Saturday and the early close are not sessions
    assert R.prev_session(cal, TUE) == FRI
    gap = R.exchange_calendar({dt.date(2014, 10, 2), dt.date(2014, 10, 6)})
    assert R.prev_session(gap, dt.date(2014, 10, 6)) == dt.date(2014, 10, 3)


def _roll_market(*, mon_mark: bool = True) -> object:
    """UB and ZB; the UB front switches from UBU3 (Mon) to UBZ3 (Tue); both trade on Tue."""
    bars = {
        "UBU3": _bars(_day(MON, 130.0, mark=mon_mark) + _day(TUE, 130.5)),
        "UBZ3": _bars(_day(MON, 129.0, mark=mon_mark) + _day(TUE, 129.5)),
        "ZBU3": _bars(_day(MON, 120.0, mark=mon_mark) + _day(TUE, 120.5)),
    }
    front = {
        ("UB", MON): "UBU3",
        ("UB", TUE): "UBZ3",
        ("ZB", MON): "ZBU3",
        ("ZB", TUE): "ZBU3",
    }
    return _market(front, bars)


def test_r7_contract_and_entry_are_those_of_the_session_before() -> None:
    """R7 trades the front known at the 15:00 mark of the session before."""
    mkt = _roll_market()
    cal = R.exchange_calendar(mkt.sessions)
    m7 = R.r7_market(mkt, cal, [TUE])
    assert m7.front[("UB", TUE)] == "UBU3"  # the front known at Monday's 15:00, not UBZ3
    px = R.price_r7(m7, cal, TUE, f="UB", g="ZB", clock=dt.time(11, 0))
    assert not isinstance(px, str)
    assert px.entry_session == MON
    assert px.f.entry == pytest.approx(130.03)  # Monday's 14:59 close
    assert px.f.exit == pytest.approx(130.52)  # Tuesday's 10:59 close, same contract
    # H1 (round 1) trades Tuesday's front instead.
    h1 = B.price_pair(mkt, TUE, "UB", "ZB", dt.time(11, 0))
    assert h1.f.key == "UBZ3"


def test_r7_entry_ignores_everything_after_the_mark() -> None:
    """Prices after Monday 15:00 and Tuesday's roll row leave R7's entry unchanged."""
    mkt = _roll_market()
    cal = R.exchange_calendar(mkt.sessions)
    base = R.price_r7(R.r7_market(mkt, cal, [TUE]), cal, TUE, f="UB", g="ZB", clock=dt.time(11, 0))
    # Change every price after Monday 15:00 and Tuesday's roll row.
    cut = pd.Timestamp(f"{MON} 15:00", tz=NY).tz_convert("UTC").value
    bars = {}
    for k, b in mkt.bars.items():
        close = np.where(b.ts >= cut, b.close * 1.37, b.close)
        ny = pd.DatetimeIndex(b.ts).tz_localize("UTC").tz_convert(NY)
        ny_day = ny.tz_localize(None).normalize().to_numpy().astype("datetime64[D]")
        mark_ok = np.asarray(ny.hour == 14) & (ny_day == b.session)
        bars[k] = B.make_bars(b.ts, close, b.session, mark_ok)
    front = dict(mkt.front) | {("UB", TUE): "UBU3", ("ZB", TUE): "ZBU3"}
    alt = R.price_r7(
        R.r7_market(
            B.Market(bars=bars, contracts=mkt.contracts, front=front, sessions=mkt.sessions),
            cal,
            [TUE],
        ),
        cal,
        TUE,
        f="UB",
        g="ZB",
        clock=dt.time(11, 0),
    )
    assert (alt.f.key, alt.g.key, alt.entry_session) == (base.f.key, base.g.key, base.entry_session)
    assert (alt.f.entry, alt.g.entry) == (base.f.entry, base.g.entry)
    assert alt.f.exit != base.f.exit  # the exit did read the changed prices


def test_r7_no_entry_across_a_vendor_gap() -> None:
    """No C1 mark on the session before: no R7 entry."""
    mkt = _roll_market(mon_mark=False)  # Monday is degraded: no 14:xx bar
    cal = R.exchange_calendar(mkt.sessions)
    px = R.price_r7(R.r7_market(mkt, cal, [TUE]), cal, TUE, f="UB", g="ZB", clock=dt.time(11, 0))
    assert isinstance(px, str)
    assert "no C1 mark" in px


# --------------------------------------------------------------------------------------------
# R8: the basket known at entry
# --------------------------------------------------------------------------------------------


def test_r8_overlap_uses_the_basket_known_at_entry() -> None:
    """R8 shares use the entry session's fronts; later roll rows change nothing."""
    mkt = _roll_market()
    # A 20-30 year purchase on Tuesday. ZB's basket (Sept 2013 delivery): 2028-09..2038-09.
    ops = [_op(TUE, dt.date(2033, 9, 1), dt.date(2043, 9, 1))]
    shares = R.day_shares(mkt, MON, ops)
    zb = (dt.date(2028, 9, 1), dt.date(2038, 9, 1))
    assert shares["ZB"] == pytest.approx(
        R.basket_share(zb, [(dt.date(2033, 9, 1), dt.date(2043, 9, 1))])
    )
    assert shares["UB"] == pytest.approx(1.0)  # UBU3 basket 2038-09..2043-09 fully inside
    # Tuesday's roll row (UBZ3, known only after Monday's close) does not move Monday's shares.
    later = B.Market(
        bars=mkt.bars,
        contracts=mkt.contracts,
        front={k: v for k, v in mkt.front.items() if k[1] < TUE},
        sessions=mkt.sessions,
    )
    assert R.day_shares(later, MON, ops) == shares


def test_root_daily_returns_never_cross_a_roll() -> None:
    """Daily 15:00 returns use one contract on both marks."""
    mkt = _roll_market()
    cal = R.exchange_calendar(mkt.sessions)
    rets = R.root_daily_returns(mkt, cal)
    # Tuesday's UB return uses UBZ3 on both Monday and Tuesday marks.
    want = R.leg_bp(129.03, 129.53, R.DURATION["UB"])
    assert rets["UB"][TUE] == pytest.approx(want)
