"""Synthetic known-answer and causality tests of the L0 batch-4 screen (MOM-1, MOM-2).

Run: `uv run --locked pytest research/signals/L0/claude/test_screen_b4.py`.

Each synthetic session has one bar a minute from 07:00 to 15:30 New York (unless a test says
otherwise); prices move in ticks of 1/64 so every comparison is exact. The session normalisers are
injected (``attach_norms``) so each answer is known by hand, except in the ``rolling_norms`` test.
"""

import importlib.util
import math
import sys
from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")
TICK = 1.0 / 64.0
P0 = 100.0


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b4.py")
    spec = importlib.util.spec_from_file_location("l0b4_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()
D1, D2, D3 = date(2015, 3, 3), date(2015, 3, 4), date(2015, 3, 5)


def _hm(hm: str) -> int:
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def _minutes(start: str = "07:00", end: str = "15:30") -> list[int]:
    return list(range(_hm(start), _hm(end) + 1))


def _bars(
    paths: Mapping[date, Callable[[int], float]],
    *,
    inst: Mapping[date, int] | None = None,
    end: Mapping[date, str] | None = None,
    extra: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Bars from {session: price(minute of day)}; high = low = close."""
    rows = []
    for d, px in paths.items():
        for t in _minutes(end=(end or {}).get(d, "15:30")):
            ts = pd.Timestamp(f"{d.isoformat()} {t // 60:02d}:{t % 60:02d}", tz=NY)
            p = float(px(t))
            rows.append({"ts": ts.tz_convert("UTC"), "session_date": d,
                         "instrument_id": np.uint32((inst or {}).get(d, 1)),
                         "high": p, "low": p, "close": p})  # fmt: skip
    out = pd.DataFrame(rows)
    if extra is not None:
        out = pd.concat([out, extra], ignore_index=True)
    return out.sort_values("ts").reset_index(drop=True)


def _market(
    bars: pd.DataFrame,
    *,
    fomc: set[date] | None = None,
    auctions: set[date] | None = None,
    front: Mapping[date, int] | None = None,
    med: float = 1.0,
    sd: float = 1e-9,
) -> tuple[ModuleType, ModuleType]:
    days = sorted(set(bars["session_date"]))
    m = S.build_market(bars, front or dict.fromkeys(days, 1), fomc or set(), auctions or set())
    ns = len(m.sessions)
    q = S.attach_norms(m, np.full(ns, med), np.full(ns, sd))
    return m, q


def _ix(m: ModuleType, d: date, hm: str) -> int:
    hit = np.flatnonzero((np.asarray(m.sessions, dtype=object)[m.sid] == d) & (m.tod == _hm(hm)))
    assert len(hit) == 1
    return int(hit[0])


def _hm_of(m: ModuleType, i: int) -> str:
    t = int(m.tod[i])
    return f"{t // 60:02d}:{t % 60:02d}"


def _mom1(m: ModuleType, q: ModuleType, *, control: bool = False) -> pd.DataFrame:
    lo, sh = S.mom1_triggers(m, q, control=control)
    return S.simulate(m, lo, sh, exit_rule=S.mom1_exit, max_hold=S.MAX_HOLD, duration=6.3)


def _mom2(m: ModuleType, q: ModuleType, *, fixed: bool = False) -> pd.DataFrame:
    lo, sh = S.mom2_triggers(m, q)
    rule, hold = (S.no_exit, S.S2_HOLD) if fixed else (S.mom2_exit, S.MAX_HOLD)
    return S.simulate(m, lo, sh, exit_rule=rule, max_hold=hold, duration=6.3)


def _ramp(start: str, *, step: float = TICK) -> Callable[[int], float]:
    """Flat at P0, then up one tick a minute from ``start`` (first move at ``start``)."""
    t0 = _hm(start)
    return lambda t: P0 + step * max(0, t - t0 + 1)


def _walk(steps: np.ndarray) -> Callable[[int], float]:
    """Random walk in ticks from 07:00."""
    return lambda t: P0 + TICK * float(steps[: t - _hm("07:00") + 1].sum())


def _flat(_: int) -> float:
    return P0


# ---------------------------------------------------------------------------------------------
# Quiet filter
# ---------------------------------------------------------------------------------------------


def test_quiet_calendar_windows() -> None:
    """Release, auction and FOMC windows and the entry hours give the hand-made quiet map."""
    m, q = _market(_bars({D1: _flat, D2: _flat, D3: _flat}), auctions={D2}, fomc={D3})
    expect = {
        D1: {"08:19": False, "08:20": False, "08:59": False, "09:00": True, "09:29": True,
             "09:30": False, "10:29": False, "10:30": True, "12:30": True, "13:30": True,
             "14:30": True, "14:31": False},
        D2: {"12:29": True, "12:30": False, "13:29": False, "13:30": True, "14:30": True},
        D3: {"12:30": True, "13:29": True, "13:30": False, "14:30": False},
    }  # fmt: skip
    for d, by in expect.items():
        for hm, v in by.items():
            assert bool(q.quiet[_ix(m, d, hm)]) is v, (d, hm)
    flats = {d: sorted(_hm_of(m, i) for i in np.flatnonzero(m.flat_point)
                       if m.sessions[m.sid[i]] == d) for d in (D1, D2, D3)}  # fmt: skip
    assert flats[D1] == ["07:59", "09:29", "14:54", "15:30"]
    assert flats[D2] == ["07:59", "09:29", "12:29", "14:54", "15:30"]
    assert flats[D3] == ["07:59", "09:29", "13:29", "14:54", "15:30"]


def test_news_shock_blocks_thirty_minutes() -> None:
    """A jump above 4x the median blocks minutes t..t+29; one below it blocks nothing."""
    med = 1e-4
    jump = {
        D1: lambda t: P0 * (1.01 if t >= _hm("11:00") else 1.0),  # 100 x median
        D2: lambda t: P0 * (1.00039 if t >= _hm("11:00") else 1.0),
    }  # 3.9 x median
    m, q = _market(_bars(jump), med=med)
    for hm, v in {"10:59": True, "11:00": False, "11:29": False, "11:30": True}.items():
        assert bool(q.quiet[_ix(m, D1, hm)]) is v, hm
        assert bool(q.quiet[_ix(m, D2, hm)])
    assert not q.nonquiet[_ix(m, D1, "10:59")]
    assert q.nonquiet[_ix(m, D1, "11:15")]


def test_rolling_norms_match_brute_force_and_are_causal() -> None:
    """Median and sd pool the previous 20 sessions' base-quiet minutes only."""
    rng = np.random.default_rng(7)
    days = [t.date() for t in pd.bdate_range("2015-03-02", periods=23)]
    steps = {d: rng.integers(-3, 4, size=600) for d in days}
    paths = {d: _walk(steps[d]) for d in days}
    bars = _bars(paths)
    m, _ = _market(bars, auctions={days[3]})
    med, sd = S.rolling_norms(m)
    assert np.isnan(med[:20]).all()
    assert np.isnan(sd[:20]).all()
    # Brute force for session 20 from the bars themselves.
    b = bars.loc[bars["session_date"].isin(days[:20])].copy()
    ny = b["ts"].dt.tz_convert(NY)
    tod = ny.dt.hour * 60 + ny.dt.minute
    g = b.groupby("session_date")["close"]
    ar = g.pct_change().abs()
    c20 = g.pct_change(periods=20)
    auction = b["session_date"].eq(days[3]) & tod.between(750, 809)
    base = (tod.between(500, 870) & ~tod.between(480, 539) & ~tod.between(570, 629)
            & ~auction)  # fmt: skip
    assert med[20] == pytest.approx(float(ar[base].median()), rel=1e-12)
    assert sd[20] == pytest.approx(float(c20[base].std(ddof=1)), rel=1e-12)
    # Changing session 20 leaves its own normalisers unchanged and moves session 21's.
    bumped = bars.assign(close=np.where(bars["session_date"].eq(days[20]),
                                        bars["close"] * (1 + 0.01 * np.sin(np.arange(len(bars)))),
                                        bars["close"]))  # fmt: skip
    m2, _ = _market(bumped, auctions={days[3]})
    med2, sd2 = S.rolling_norms(m2)
    assert med2[20] == med[20]
    assert sd2[20] == sd[20]
    assert sd2[21] != sd[21]


def test_session_without_lookback_is_not_eligible() -> None:
    """A session without normalisers has no quiet minute and no trade."""
    m, _ = _market(_bars({D1: _ramp("11:00")}))
    q = S.attach_norms(m, np.array([math.nan]), np.array([1e-9]))
    assert not q.eligible[0]
    assert not q.quiet.any()
    assert _mom1(m, q).empty


# ---------------------------------------------------------------------------------------------
# MOM-1 entries and exits
# ---------------------------------------------------------------------------------------------


def test_mom1_entry_on_transition_with_one_minute_delay() -> None:
    """Entry at the trend's false-to-true minute, filled one minute later."""
    m, q = _market(_bars({D1: _ramp("11:00")}))
    tr = _mom1(m, q)
    t = tr.iloc[0]
    assert _hm_of(m, t["trigger"]) == "11:00"
    assert t["entry"] == t["trigger"] + 1
    assert t["side"] == 1
    up, _ = S.mom1_trend(m, q)
    assert up[t["trigger"]]
    assert not up[t["trigger"] - 1]


def test_mom1_short_mirror() -> None:
    """A falling ramp gives the mirror short entry."""
    m, q = _market(_bars({D1: _ramp("11:00", step=-TICK)}))
    t = _mom1(m, q).iloc[0]
    assert t["side"] == -1
    assert _hm_of(m, t["trigger"]) == "11:00"


def test_mom1_no_entry_when_trend_began_in_a_window() -> None:
    """A trend already on when quiet time starts is not entered; S2 enters it."""
    m, q = _market(_bars({D1: _ramp("09:40")}))
    assert _mom1(m, q).empty  # the trend is already on at 10:30
    s2 = _mom1(m, q, control=True)  # S2: entries only at non-quiet minutes
    assert len(s2) == 1
    t = s2.iloc[0]
    assert _hm_of(m, t["trigger"]) == "09:40"
    assert t["reason"] == "max_hold"
    assert t["hold_min"] == 60


def test_mom1_trend_gone_stop() -> None:
    """Close below EMA10 while not in profit exits one minute after the trigger."""

    def px(t: int) -> float:
        if t < _hm("11:00"):
            return P0
        return {_hm("11:00"): P0 + TICK, _hm("11:01"): P0 + 2 * TICK}.get(t, P0 - TICK)

    m, q = _market(_bars({D1: px}))
    t = _mom1(m, q).iloc[0]
    assert _hm_of(m, t["entry"]) == "11:01"
    assert _hm_of(m, t["exit"]) == "11:03"  # trigger 11:02, fill one minute later
    assert t["reason"] == "trend_gone"
    expect = -1e4 * ((P0 - TICK) / (P0 + 2 * TICK) - 1.0) / 6.3
    assert t["gross_bp"] == pytest.approx(-expect, rel=1e-12)


def test_mom1_reversal_take_profit() -> None:
    """EMA10 crossing EMA30 while in profit exits one minute after the cross."""
    peak = _hm("11:30")

    def px(t: int) -> float:
        if t < _hm("11:00"):
            return P0
        if t <= peak:
            return P0 + TICK * (t - _hm("11:00") + 1)
        return P0 + TICK * (peak - _hm("11:00") + 1) - TICK * (t - peak)

    m, q = _market(_bars({D1: px}))
    t = _mom1(m, q).iloc[0]
    f = int(t["entry"])
    c = pd.Series(m.close)
    e10 = c.ewm(span=10, adjust=False).mean().to_numpy()
    e30 = c.ewm(span=30, adjust=False).mean().to_numpy()
    j = next(k for k in range(f, len(c)) if e10[k] < e30[k])
    assert m.close[j] > m.close[f]  # still in profit when the EMAs cross
    assert not any((m.close[k] <= m.close[f]) and (m.close[k] < e10[k]) for k in range(f, j))
    assert t["reason"] == "reversal"
    assert t["exit"] == j + 1
    assert t["gross_bp"] > 0


def test_mom1_sixty_minute_cap() -> None:
    """A trade that never triggers an exit is closed 60 minutes after entry."""
    m, q = _market(_bars({D1: _ramp("11:00")}))
    t = _mom1(m, q).iloc[0]
    assert t["reason"] == "max_hold"
    assert _hm_of(m, t["exit"]) == "12:01"
    assert t["gross_bp"] == pytest.approx(1e4 * (60 * TICK) / (P0 + 2 * TICK) / 6.3, rel=1e-12)


def test_mom1_flat_at_1455() -> None:
    """An open trade is closed at the 14:55 close (the 14:54 bar)."""
    m, q = _market(_bars({D1: _ramp("14:20")}))
    t = _mom1(m, q).iloc[0]
    assert _hm_of(m, t["entry"]) == "14:21"
    assert _hm_of(m, t["exit"]) == "14:54"
    assert t["reason"] == "close_1455"


def test_mom1_flat_before_release_and_auction_windows() -> None:
    """An open trade is closed at the close before a release or auction window."""
    m, q = _market(_bars({D1: _ramp("09:05"), D2: _ramp("12:00")}), auctions={D2})
    tr = _mom1(m, q)
    a = tr.loc[tr["session_date"] == D1].iloc[0]
    b = tr.loc[tr["session_date"] == D2].iloc[0]
    assert (_hm_of(m, a["exit"]), a["reason"]) == ("09:29", "window")
    assert (_hm_of(m, b["exit"]), b["reason"]) == ("12:29", "window")


def test_no_zero_length_entry_before_a_window() -> None:
    """A trigger whose fill falls on the forced-flat minute is not taken."""
    m, q = _market(_bars({D1: _ramp("09:28")}))
    assert _mom1(m, q).empty  # fill would be 09:29, the forced-flat minute


def test_no_roll_crossing_and_early_close() -> None:
    """Other contracts are dropped; a trade ends at its own session's last bar."""
    other = _bars({D1: lambda _: 200.0}, inst={D1: 2})  # a non-front contract in D1
    bars = _bars({D1: _ramp("13:30"), D2: _flat}, inst={D2: 2}, end={D1: "13:59"}, extra=other)
    m, q = _market(bars, front={D1: 1, D2: 2})
    d1 = np.asarray(m.sessions, dtype=object)[m.sid] == D1
    assert m.close[d1].max() < 150.0
    t = _mom1(m, q).iloc[0]
    assert t["session_date"] == D1
    assert _hm_of(m, t["exit"]) == "13:59"
    assert t["reason"] == "session_end"
    assert m.sid[t["exit"]] == m.sid[t["entry"]]
    assert t["gross_bp"] == pytest.approx(1e4 * (28 * TICK) / (P0 + 2 * TICK) / 6.3, rel=1e-12)


# ---------------------------------------------------------------------------------------------
# MOM-2
# ---------------------------------------------------------------------------------------------


def _box(after: Mapping[str, float], *, osc_from: str = "10:30") -> Callable[[int], float]:
    """Flat at P0, +-2 ticks alternating from ``osc_from`` to 10:59, then ``after`` (ticks)."""
    pts = {_hm(k): v for k, v in after.items()}

    def px(t: int) -> float:
        if t < _hm(osc_from):
            return P0
        if t < _hm("11:00"):
            return P0 + TICK * (2 if t % 2 else -2)
        last = max((k for k in pts if k <= t), default=None)
        return P0 + TICK * (pts[last] if last is not None else 0)

    return px


def test_mom2_breakout_entry_needs_a_quiet_range() -> None:
    """A break needs a quiet previous 30 minutes; a break near a window is skipped."""
    m, q = _market(_bars({D1: _box({"11:00": 3, "11:01": 3, "11:02": 3}),
                          D2: lambda t: P0 + TICK * (5 if t >= _hm("10:50") else 0)}))  # fmt: skip
    tr = _mom2(m, q)
    t = tr.loc[tr["session_date"] == D1].iloc[0]
    assert _hm_of(m, t["trigger"]) == "11:00"
    assert t["entry"] == t["trigger"] + 1
    assert t["side"] == 1
    assert (tr["session_date"] == D2).sum() == 0  # the 10:50 break has window minutes in range


def test_mom2_range_back_stop() -> None:
    """Falling back to the range midpoint while not in profit exits."""
    m, q = _market(_bars({D1: _box({"11:00": 3, "11:02": 0})}))
    t = _mom2(m, q).iloc[0]
    assert t["reason"] == "range_back"
    assert _hm_of(m, t["exit"]) == "11:03"
    assert t["gross_bp"] == pytest.approx(1e4 * (-3 * TICK) / (P0 + 3 * TICK) / 6.3, rel=1e-12)


def test_mom2_trailing_stop() -> None:
    """Giving back half the best excursion exits one minute after the trigger."""
    m, q = _market(_bars({D1: _box({"11:00": 3, "11:02": 7, "11:03": 5})}))
    t = _mom2(m, q).iloc[0]
    assert t["reason"] == "trail"
    assert _hm_of(m, t["exit"]) == "11:04"  # trigger 11:03 (2 <= 0.5 x 4 ticks), fill 11:04
    assert t["gross_bp"] == pytest.approx(1e4 * (2 * TICK) / (P0 + 3 * TICK) / 6.3, rel=1e-12)


def test_mom2_s2_fixed_thirty_minutes() -> None:
    """S2 holds exactly 30 minutes with no stop."""
    m, q = _market(_bars({D1: _box({"11:00": 3, "11:02": 0})}))
    t = _mom2(m, q, fixed=True).iloc[0]
    assert t["reason"] == "max_hold"
    assert t["hold_min"] == 30
    assert _hm_of(m, t["exit"]) == "11:31"


# ---------------------------------------------------------------------------------------------
# Causality and statistics
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("which", ["mom1", "mom2"])
def test_changing_prices_after_exit_leaves_the_trade_unchanged(which: str) -> None:
    """Prices after a trade's exit change neither it nor any earlier trade."""
    rng = np.random.default_rng(11)
    steps = rng.integers(-2, 3, size=600)

    def px(t: int) -> float:
        return P0 + TICK * float(steps[: t - _hm("07:00") + 1].sum())

    bars = _bars({D1: px})
    m, q = _market(bars, sd=1e-4)
    run = _mom1 if which == "mom1" else _mom2
    tr = run(m, q)
    assert len(tr) >= 3
    for k in range(3):
        t = tr.iloc[k]
        cut = pd.Timestamp(bars["ts"].iloc[0]) + pd.Timedelta(minutes=int(t["exit"]))
        noise = rng.normal(0, 0.05, size=len(bars))
        late = bars["ts"] > cut
        changed = bars.assign(close=np.where(late, bars["close"] + noise, bars["close"]),
                              high=np.where(late, bars["high"] + 0.2, bars["high"]),
                              low=np.where(late, bars["low"] - 0.2, bars["low"]))  # fmt: skip
        m2, q2 = _market(changed, sd=1e-4)
        tr2 = run(m2, q2)
        pd.testing.assert_series_equal(tr2.iloc[k], t)
        pd.testing.assert_frame_equal(tr2.iloc[:k].reset_index(drop=True),
                                      tr.iloc[:k].reset_index(drop=True))  # fmt: skip


def test_stats_daily_series_and_rules() -> None:
    """Daily series fills sessions without trades with zero; sub-periods and rules."""
    days = [date(2011, 1, 3), date(2014, 1, 6), date(2017, 1, 9), date(2017, 1, 10)]
    tr = pd.DataFrame({"session_date": [days[0], days[0], days[2]], "side": [1, -1, 1],
                       "entry_tod": [600, 700, 800], "hold_min": [5, 10, 30],
                       "gross_bp": [1.0, -0.5, 2.0], "reason": ["max_hold"] * 3})  # fmt: skip
    st = S.stats(tr, days, 0.1)
    assert st["trades"] == 3
    assert st["trades_per_day"] == pytest.approx(0.75)
    assert st["daily_net_mean_bp"] == pytest.approx((0.9 - 0.6 + 1.9 + 0) / 4)
    assert st["subperiods"]["2013-15"]["daily_net_mean_bp"] == 0.0
    assert st["subperiods"]["2016-18"]["days"] == 2
    assert st["by_entry_hour"]["10"]["trades"] == 1
    assert st["largest_day_share"] == pytest.approx(1.9 / 2.2)
    assert st["hold_median_min"] == 10.0
    rl = S.rules(st)
    assert rl["subperiods_positive"] == 2
    assert rl["same_sign_2_of_3"]
