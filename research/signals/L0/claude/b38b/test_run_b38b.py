"""Known-answer tests of the L0 batch-38 screen B (``run_b38b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b38b -q``. Synthetic data only. The tests
fix the seal, the DTS splice, the publication lag, N/Y/G, the detrending, the rank and terciles,
the clock, the roll rule, P&L units and signs, and the statistics helpers.
"""

import importlib.util
import math
import sys
from datetime import date, time, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b38b.py"
    spec = importlib.util.spec_from_file_location("l0b38b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def weekdays(start: date, end: date) -> list[date]:
    """Monday-Friday dates from start to end inclusive."""
    days, d = [], start
    while d <= end:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def test_guard_and_sealed_csv(tmp_path: Path) -> None:
    """The guard raises at the seal; the reader drops sealed rows and keeps quoted commas."""
    with pytest.raises(R.SealError):
        R.guard([date(2024, 12, 31), date(2025, 1, 1)], "x")
    f = tmp_path / "t.csv"
    f.write_text(
        "# source: somewhere\n"
        "record_date,transaction_catg,transaction_today_amt\n"
        '2024-12-31,"Taxes, Not Withheld",5\n'
        "2024-12-31,Taxes - Withheld Individual/FICA,7\n"
        "2025-01-02,Taxes - Withheld Individual/FICA,9\n"
    )
    frame = R.read_sealed_csv(f, "record_date")
    assert len(frame) == 2
    assert max(frame["record_date"]) == date(2024, 12, 31)
    assert frame["transaction_catg"].iloc[0] == "Taxes, Not Withheld"


def test_splice_takes_each_table_on_its_side() -> None:
    """Table IV before 2023-02-14, table II deposits from it."""
    iv = pd.DataFrame(
        {
            "record_date": [date(2023, 2, 10), date(2023, 2, 13), date(2023, 2, 13)],
            "tax_deposit_type": [R.IV_LINE, R.IV_LINE, "Excise Taxes"],
            "tax_deposit_today_amt": ["10", "11", "99"],
        }
    )
    ii = pd.DataFrame(
        {
            "record_date": [date(2023, 2, 14), date(2023, 2, 14), date(2023, 2, 15)],
            "transaction_type": ["Deposits", "Withdrawals", "Deposits"],
            "transaction_catg": [R.II_LINE, R.II_LINE, R.II_LINE],
            "transaction_today_amt": ["12", "50", "13"],
        }
    )
    w = R.splice_series(iv, ii)
    assert list(w.to_numpy()) == [10.0, 11.0, 12.0, 13.0]


def test_growth_publication_lag_and_windows() -> None:
    """P-1, P-3 and G on a step series."""
    days = weekdays(date(2015, 1, 1), date(2017, 3, 31))
    w = np.array([2.0 if d >= date(2016, 6, 1) else 1.0 for d in days])
    p = date(2017, 3, 10)  # a Friday
    g, p1, p3, straddle = R.growth_at(days, w, p)
    assert p1 == date(2017, 3, 9)
    assert p3 == date(2017, 3, 7)
    assert not straddle
    # N all 2s; Y ends on the last weekday <= 2016-03-08: all 1s -> G = 1
    assert g == pytest.approx(1.0)
    # one more year back gives G = 0 (both windows before the step)
    g0, *_ = R.growth_at(days, w, date(2016, 3, 11))
    assert g0 == pytest.approx(0.0)


def test_growth_y_anchor_is_on_or_before() -> None:
    """Y ends on the last DTS day on or before P-3 minus 364 days."""
    days = weekdays(date(2015, 1, 1), date(2016, 12, 31))
    w = np.arange(len(days), dtype=float) + 1.0
    p = date(2016, 6, 10)
    _, _, p3, _ = R.growth_at(days, w, p)
    anchor = p3 - timedelta(days=364)
    j = max(i for i, d in enumerate(days) if d <= anchor)
    i3 = days.index(p3)
    expect = w[i3 - 19 : i3 + 1].sum() / w[j - 19 : j + 1].sum() - 1.0
    assert R.growth_at(days, w, p)[0] == pytest.approx(expect)


def test_splice_straddle_flag() -> None:
    """Only releases with N and Y days on both sides of the splice are flagged."""
    days = weekdays(date(2021, 1, 1), date(2024, 12, 31))
    w = np.ones(len(days))
    assert R.growth_at(days, w, date(2023, 6, 2))[3]
    assert not R.growth_at(days, w, date(2024, 6, 7))[3]
    assert not R.growth_at(days, w, date(2022, 6, 3))[3]


def test_detrend_uses_previous_twelve() -> None:
    """S subtracts the mean of the 12 previous G and needs all of them."""
    g = list(range(14))
    s = R.detrend(g)
    assert np.isnan(s[:12]).all()
    assert s[12] == pytest.approx(12 - np.mean(range(12)))
    assert s[13] == pytest.approx(13 - np.mean(range(1, 13)))
    g2 = [*g[:5], math.nan, *g[6:]]
    assert np.isnan(R.detrend(g2)[12])


def test_rank_strict_and_diag() -> None:
    """Strict rank needs 36 previous S; ties count half; diagnostic needs 12."""
    s = [float(i) for i in range(36)] + [40.0, -1.0, 17.5, 17.0]
    p = R.rank_p(s)
    assert np.isnan(p[:36]).all()
    assert p[36] == 1.0
    assert R.tercile_side(p[36]) == -1
    # prev window for i=37 is s[1..36]: all above -1
    assert p[37] == 0.0
    assert R.tercile_side(p[37]) == 1
    # i=39: prev = s[3..38]; ties counted half
    prev = np.array(s[3:39])
    assert p[39] == pytest.approx(((prev < 17).sum() + 0.5 * (prev == 17).sum()) / 36)
    diag = R.rank_p(s[:20], 36, 12)
    assert np.isnan(diag[:12]).all()
    assert diag[12] == 1.0


def test_tercile_and_sign_sides() -> None:
    """Tercile and sign rules map to short, long or flat."""
    assert R.tercile_side(2 / 3) == 0
    assert R.tercile_side(25 / 36) == -1
    assert R.tercile_side(11 / 36) == 1
    assert R.tercile_side(12 / 36) == 0
    assert R.tercile_side(math.nan) == 0
    assert R.sign_side(0.1) == -1
    assert R.sign_side(-0.1) == 1
    assert R.sign_side(0.0) == 0


def _bars(session: date, iid: int, specs: list[tuple[time, float, int]]) -> pd.DataFrame:
    """Synthetic 1-second bars of one session and instrument."""
    return pd.DataFrame(
        {
            "ts": [R.ny_ns(session, t) for t, _, _ in specs],
            "iid": iid,
            "close": [c for _, c, _ in specs],
            "volume": [v for _, _, v in specs],
            "session": session,
        }
    )


def test_tape_last_before_clock_and_staleness() -> None:
    """Bars starting at T are excluded; zero volume ignored; 300 s staleness."""
    d = date(2018, 3, 9)
    tape = R.make_tape(
        _bars(
            d,
            7,
            [
                (time(8, 29, 57), 100.0, 3),
                (time(8, 29, 58), 101.0, 0),  # no volume: ignored
                (time(8, 29, 59), 102.0, 5),  # starts at T: not before T
                (time(8, 34, 59), 103.0, 1),
                (time(14, 50, 0), 104.0, 1),
            ],
        )
    )
    assert tape.last_before(d, 7, time(8, 29, 59)) == 100.0
    assert tape.last_before(d, 7, time(8, 35, 0)) == 103.0
    assert math.isnan(tape.last_before(d, 7, time(15, 0, 0)))  # 600 s stale
    assert tape.last_before(d, 7, time(14, 55, 0)) == 104.0
    assert math.isnan(tape.last_before(d, 8, time(8, 35, 0)))


def test_units_and_tick_stress() -> None:
    """REL-1 units and the one-tick stress."""
    assert R.yield_bp(100.0, 100.63, 6.3) == pytest.approx(10.0)
    px = 125.0
    tick_bp = (1 / 64) / px * 1e4 / 6.3
    fee_bp = 1.25 / (px * 1000 * 6.3 * 1e-4)
    assert R.tick_stress_bp("ZN", px) == pytest.approx(2 * (tick_bp + fee_bp))


def _release(p: date, p1: date, *, side: int, s: float = 1.0) -> object:
    """A synthetic release with a fixed side."""
    return R.Release(
        p=p,
        p1=p1,
        p3=p1 - timedelta(days=2),
        g=0.0,
        s=s,
        side_tercile=side,
        side_diag=side,
        side_sign=R.sign_side(s),
        straddle=False,
    )


def test_arm_trades_sign_roll_and_flat() -> None:
    """Sign of P&L, roll exclusion, flat releases and the S1 exit."""
    p1, p = date(2018, 3, 8), date(2018, 3, 9)
    p1b, pb = date(2018, 6, 7), date(2018, 6, 8)
    bars = pd.concat(
        [
            _bars(p1, 1, [(time(14, 59, 59), 120.0, 1)]),
            _bars(p, 1, [(time(8, 34, 0), 119.0, 1), (time(14, 59, 0), 118.0, 1)]),
            _bars(p1b, 1, [(time(14, 59, 59), 120.0, 1)]),
            _bars(pb, 2, [(time(8, 34, 0), 119.0, 1)]),
        ]
    )
    tape = R.make_tape(bars)
    rolls = pd.DataFrame({"front": [1, 1, 1, 2]}, index=pd.Index([p1, p, p1b, pb]))
    arm = R.Arm(cid="x", root="ZN", exit_clock="post", rule="tercile")
    rels = [
        _release(p, p1, side=-1),
        _release(pb, p1b, side=1),
        _release(date(2018, 4, 6), date(2018, 4, 5), side=0),
    ]
    trades, skipped = R.arm_trades(arm, rels, tape, rolls)
    assert len(trades) == 1
    assert trades[0].gross == pytest.approx(-(119.0 / 120.0 - 1) * 1e4 / 6.3)
    assert trades[0].gross > 0  # short into a price fall earns
    assert sorted(why for _, why in skipped) == ["flat_or_undefined", "roll"]
    s1 = R.Arm(cid="y", root="ZN", exit_clock="close", rule="tercile")
    t1, _ = R.arm_trades(s1, rels[:1], tape, rolls)
    assert t1[0].gross == pytest.approx(-(118.0 / 120.0 - 1) * 1e4 / 6.3)


def test_info_move_sign() -> None:
    """A price fall at 08:30 is a positive yield move."""
    p = date(2018, 3, 9)
    tape = R.make_tape(_bars(p, 1, [(time(8, 29, 0), 120.0, 1), (time(8, 34, 0), 119.0, 1)]))
    rolls = pd.DataFrame({"front": [1]}, index=pd.Index([p]))
    moves = R.info_moves("ZN", [_release(p, date(2018, 3, 8), side=0)], tape, rolls)
    assert len(moves) == 1
    assert moves[0][1] > 0  # price down = yields up


def test_statistics_helpers() -> None:
    """Iid t, NW, floored t, HC1 slope and top-5 share."""
    x = np.array([1.0, 2.0, 3.0, 4.0])
    assert R.iid_t(x) == pytest.approx(x.mean() / (x.std(ddof=1) / 2))
    assert R.nw_se(x, 0) == pytest.approx(math.sqrt(((x - x.mean()) ** 2).mean() / 4))
    rng = np.random.default_rng(1)
    y = rng.normal(size=500)
    se_iid = y.std(ddof=1) / math.sqrt(500)
    assert abs(y.mean() / R.floored_t(y)) >= se_iid * 0.999
    xs = rng.normal(size=400)
    ys = 0.5 * xs + rng.normal(size=400) * 0.1
    slope, t = R.hc1_slope(ys, xs)
    assert slope == pytest.approx(0.5, abs=0.02)
    assert t > 50
    assert R.top_share(np.array([5.0, 1, 1, 1, 1, 1, -5])) == pytest.approx(9 / 5)
    assert math.isnan(R.top_share(np.array([-1.0, 0.5])))


def test_daily_ledger_books_on_exit() -> None:
    """Trade P&L is booked on the exit session."""
    sess = [date(2018, 3, 8), date(2018, 3, 9), date(2018, 3, 12)]
    tr = [R.Trade(p=date(2018, 3, 9), side=1, gross=2.0, stress_rt=0.5, straddle=False)]
    assert list(R.daily_ledger(tr, sess, "net", 0.5)) == [0.0, 1.5, 0.0]
    assert list(R.daily_ledger(tr, sess, "stress", 0.0)) == [0.0, 1.5, 0.0]


def test_pass_rule() -> None:
    """All three items are needed; HC1 t below 2 fails item 1."""
    info = {
        "development": {"corr": 0.3, "hc1_t": 2.1},
        "validation": {"corr": 0.1},
        "recent": {"corr": 0.05},
    }
    h1 = {
        "development": {"net_bp_per_event": 0.5, "gross_over_round_trip": 3.2},
        "validation": {"net_bp_per_event": 0.1},
        "recent": {"net_bp_per_event": 0.2},
    }
    assert R.pass_rule(info, h1)["moves_to_L1"]
    info["development"]["hc1_t"] = 1.9
    out = R.pass_rule(info, h1)
    assert not out["item1_info_test"]
    assert not out["moves_to_L1"]
