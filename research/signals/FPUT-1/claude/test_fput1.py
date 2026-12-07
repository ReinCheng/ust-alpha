"""Synthetic tests for ``fput1.py`` (no vendor data)."""

import math
from datetime import date

import fput1 as f
import numpy as np
import pandas as pd
import pytest

COST = 0.05  # synthetic cost per order (bp); unrelated to the desk table


def sessions(n: int, start: str = "2015-01-01") -> list[date]:
    """``n`` business days."""
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def marks(
    prices: np.ndarray, ids: np.ndarray | None = None, start: str = "2015-01-01"
) -> pd.DataFrame:
    """A marks frame as ``daily_marks`` returns it."""
    idx = sessions(len(prices), start)
    return pd.DataFrame(
        {
            "price": prices.astype(float),
            "instrument_id": np.ones(len(prices), dtype=np.int64) if ids is None else ids,
            "exact": True,
        },
        index=pd.Index(idx),
    )


def z_series(cal: list[date], hits: dict[int, float]) -> pd.Series:
    """A z series that is 0 except at the given positions."""
    z = pd.Series(0.0, index=pd.Index(cal))
    for k, v in hits.items():
        z.iloc[k] = v
    return z


def run(z: pd.Series, m: pd.DataFrame, **kw: object) -> f.SimResult:
    """Simulate with one window covering the whole synthetic calendar."""
    win = {"development": (m.index[0], m.index[-1])}
    return f.simulate(z, m, duration=1.9, cost_order_bp=COST, windows=win, fomc=set(), **kw)  # type: ignore[arg-type]


def test_trigger_z_is_causal_and_matches_formula() -> None:
    """Z at d uses marks up to d only and equals the registered formula."""
    rng = np.random.default_rng(7)
    p = 1000.0 * np.exp(np.cumsum(rng.normal(0, 0.01, 400)))
    es = marks(p)
    z = f.trigger_frame(es)["z"]
    k = 350
    p2 = p.copy()
    p2[k + 1 :] *= 0.5  # crash after d
    z2 = f.trigger_frame(marks(p2))["z"]
    pd.testing.assert_series_equal(z.iloc[: k + 1], z2.iloc[: k + 1])
    r = np.full(400, np.nan)
    r[1:] = np.log(p[1:] / p[:-1])
    r20 = np.array(
        [np.nansum(r[max(0, t - 19) : t + 1]) if t >= 18 else np.nan for t in range(400)]
    )
    past = r20[k - 252 : k]
    past = past[np.isfinite(past)]
    want = (r20[k] - past.mean()) / past.std(ddof=1)
    assert math.isclose(float(z.iloc[k]), want, rel_tol=1e-9)
    assert z.first_valid_index() == es.index[218]  # r20 from 19, 200 past values -> 219th mark


def test_trigger_drops_return_across_roll() -> None:
    """The return between two contracts is NaN and r20 needs 18 present returns."""
    p = np.linspace(100, 110, 30)
    ids = np.array([1] * 10 + [2] * 20, dtype=np.int64)
    tf = f.trigger_frame(marks(p, ids))
    assert np.isnan(tf["ret"].iloc[10])
    assert np.isfinite(tf["ret"].iloc[11])
    assert np.isfinite(tf["r20"].iloc[19])  # 19 returns available, one dropped -> 18 present
    assert np.isnan(tf["r20"].iloc[18])  # positions 1..18 minus the roll: 17 present


def test_one_position_at_a_time_and_sixty_session_exit() -> None:
    """Triggers while a position is open do nothing; exit is the 60th marked session."""
    m = marks(np.full(300, 100.0))
    z = z_series(list(m.index), {10: -2.0, 20: -3.0, 70: -1.6, 71: -1.8})
    res = run(z, m)
    assert [t.trigger for t in res.trades] == [m.index[10], m.index[71]]
    assert res.trades[0].exit == m.index[70]
    assert res.blocked == 2  # sessions 20 and 70 (70 is the exit session)


def test_trigger_on_exit_day_sensitivity() -> None:
    """With ``allow_exit_day`` the exit-session trigger opens the next trade."""
    m = marks(np.full(300, 100.0))
    z = z_series(list(m.index), {10: -2.0, 70: -1.6})
    res = run(z, m, allow_exit_day=True)
    assert [t.trigger for t in res.trades] == [m.index[10], m.index[70]]


def test_exit_counts_marked_sessions_only() -> None:
    """A session without a mark is not counted in the 60-session hold."""
    m = marks(np.full(200, 100.0))
    m = m.drop(index=m.index[30])  # e.g. an early-close day with no 14:00-15:00 bar
    z = z_series(list(m.index), {5: -2.0})
    t = run(z, m).trades[0]
    assert t.exit == m.index[65]
    assert len(t.sessions) == 61


def test_roll_handling_and_costs() -> None:
    """A front change in the hold: one roll, cross-roll return unobserved, four orders."""
    p = np.full(200, 100.0)
    ids = np.ones(200, dtype=np.int64)
    p[11:] = 101.0  # +1 point on the old contract after entry
    p[40:] = 90.0  # new contract trades at a different level: must not count
    ids[40:] = 2
    p[50:] = 90.9  # +1% on the new contract
    m = marks(p, ids)
    z = z_series(list(m.index), {10: -2.0})
    t = run(z, m).trades[0]
    want = (0.01 + 0.01) * 1e4 / 1.9
    assert t.rolls == 1
    assert math.isclose(t.gross_bp, want, rel_tol=1e-9)
    assert math.isclose(t.net_bp, want - 4 * COST, rel_tol=1e-9)
    assert math.isclose(sum(t.daily_net_bp), t.net_bp, rel_tol=1e-12)


def test_long_earns_when_price_rises() -> None:
    """Long ZT: price up (yield down) is a positive P&L of return x 1e4 / 1.9."""
    p = np.full(100, 100.0)
    p[20:] = 100.5
    m = marks(p)
    t = run(z_series(list(m.index), {5: -2.0}), m).trades[0]
    assert math.isclose(t.gross_bp, 0.005 * 1e4 / 1.9, rel_tol=1e-9)


def test_validation_trigger_with_exit_after_data_end_is_dropped() -> None:
    """A trigger whose 60th session is beyond the extract is dropped and counted once."""
    m = marks(np.full(100, 100.0))
    z = z_series(list(m.index), {50: -2.0, 55: -2.0})
    res = run(z, m)
    assert res.trades == []
    assert res.dropped == [m.index[50]]
    assert res.dropped_sessions == 2


def test_daily_marks_fallback_and_clock() -> None:
    """Mark = 15:00 bar close; fallback last bar 14:00-15:00; later bars ignored."""
    ny = f.NY
    rows = []
    for day, minutes in ((date(2015, 3, 2), (14 * 60 + 30, 15 * 60, 15 * 60 + 5)),
                         (date(2015, 3, 3), (13 * 60 + 50, 14 * 60 + 40, 15 * 60 + 2)),
                         (date(2015, 3, 4), (13 * 60,))):  # fmt: skip
        for mnt in minutes:
            ts = pd.Timestamp(day.year, day.month, day.day, mnt // 60, mnt % 60, tz=ny)
            rows.append({"ts": ts.tz_convert("UTC"), "session": day, "instrument_id": 1,
                         "symbol": "X", "close": float(mnt)})  # fmt: skip
    m = f.daily_marks(pd.DataFrame(rows), f.TRADE_CLOCK)
    assert list(m.index) == [date(2015, 3, 2), date(2015, 3, 3)]
    assert m["price"].tolist() == [15 * 60, 14 * 60 + 40]
    assert m["exact"].tolist() == [True, False]


def test_fomc_window_sessions() -> None:
    """Returns ending T-1, T and T+1 (15:00 T-2 to 15:00 T+1)."""
    cal = sessions(10)
    got = f.fomc_sessions(cal, [cal[5]])
    assert got == {cal[4], cal[5], cal[6]}


def test_sr3_expiry() -> None:
    """SR3H9 references March-June 2019 and stops on the third Wednesday of June 2019."""
    assert f.sr3_expiry("SR3H9", date(2018, 5, 7)) == date(2019, 6, 19)
    assert f.sr3_expiry("SR3Z8", date(2018, 5, 7)) == date(2019, 3, 20)
    assert f.sr3_expiry("SR3H9-SR3M9", date(2018, 5, 7)) is None


@pytest.mark.parametrize("lag", [0, 20])
def test_nw_t_iid_close_to_simple(lag: int) -> None:
    """With lag 0 the NW t is the simple t up to the n vs n-1 variance divisor."""
    x = np.random.default_rng(1).normal(0.1, 1.0, 2000)
    if lag == 0:
        assert math.isclose(f.nw_t(x, 0), f.simple_t(x) * math.sqrt(2000 / 1999), rel_tol=1e-9)
    else:
        assert abs(f.nw_t(x, lag) - f.simple_t(x)) < 0.5
