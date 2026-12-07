"""Synthetic known-answer and causality tests of the L0 batch-6 screen (CSR-1).

Run: `uv run --locked pytest research/signals/L0/claude/test_screen_b6.py`.

Synthetic bars are stamped at their New York start minute (converted to UTC) so every mark, fill
and exit is known by hand.
"""

import importlib.util
import math
import sys
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b6.py")
    spec = importlib.util.spec_from_file_location("l0b6_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()
ZN = 6.3
FND = date(2011, 2, 28)


def _days(start: str, n: int) -> list[date]:
    return [t.date() for t in pd.bdate_range(start, periods=n)]


def _bars(rows: Sequence[tuple[date, str, str, float]], fnd: date = FND) -> pd.DataFrame:
    """Prepared bars from (session, leg, "HH:MM" bar start, close)."""
    out = pd.DataFrame(
        [
            {
                "ts": pd.Timestamp(f"{d.isoformat()} {t}", tz=NY).tz_convert("UTC"),
                "session_date": d,
                "close": px,
                "leg": leg,
                "fnd": fnd,
            }
            for d, leg, t, px in rows
        ]
    )
    prepared: pd.DataFrame = S.prepare(out)
    return prepared


def _rolls(
    fnd: date = FND, fnd_m2: date = date(2011, 2, 24), fpd: date = date(2011, 2, 25)
) -> pd.DataFrame:
    return pd.DataFrame(
        {"fnd": [fnd], "fnd_m2": [fnd_m2], "fpd": [fpd], "spread_tick": [1 / 128], "root": ["ZN"]}
    )


def _sig(days: Sequence[date], z: Sequence[float], marks: Sequence[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {"fnd": FND, "s_mark": list(marks), "z": list(z)}, index=pd.Index(days, name="session_date")
    )


def _panel(days: Sequence[date], minute: int = S.hm("14:59")) -> pd.DataFrame:
    return pd.DataFrame({"fnd": FND, "s_minute": minute}, index=pd.Index(days, name="session_date"))


# ---------------------------------------------------------------------------------------------
# Residual regression and z: past rows only
# ---------------------------------------------------------------------------------------------


def test_residual_known_answer_and_past_only() -> None:
    """A shock of 5 gives a residual of 5; later rows never change earlier residuals."""
    rng = np.random.default_rng(1)
    n = 40
    x = rng.normal(size=(n, 2))
    y = 1.0 + 2.0 * x[:, 0] - 3.0 * x[:, 1]
    y[30] += 5.0  # shock at row 30: residual exactly 5 (the fit uses rows 10..29 only)
    e = S.trailing_residuals(y, x)
    assert e[30] == pytest.approx(5.0)
    assert np.allclose(e[12:30], 0.0, atol=1e-9)
    # Changing row 30 and later never changes residuals before row 30.
    y2, x2 = y.copy(), x.copy()
    y2[30:] = rng.normal(size=n - 30) * 100
    x2[30:] = rng.normal(size=(n - 30, 2)) * 100
    e2 = S.trailing_residuals(y2, x2)
    assert np.array_equal(np.isnan(e[:30]), np.isnan(e2[:30]))
    assert np.allclose(e[:30], e2[:30], equal_nan=True)


def test_residual_window_and_min_points() -> None:
    """At least 12 usable points among the previous 20 rows; older rows are ignored."""
    rng = np.random.default_rng(2)
    n = 30
    x = rng.normal(size=(n, 2))
    y = 0.5 * x[:, 0] + rng.normal(size=n) * 0.01
    e = S.trailing_residuals(y, x)
    assert np.isnan(e[:12]).all()  # fewer than 12 earlier points
    assert np.isfinite(e[12])
    # Only 11 usable rows among the previous 20: NaN.
    y3 = y.copy()
    y3[5:14] = np.nan  # rows 5..13 unusable; window for row 25 = rows 5..24 -> 11 usable
    e3 = S.trailing_residuals(y3, x)
    assert math.isnan(e3[25])
    assert np.isfinite(e3[26])  # window rows 6..25 -> 12 usable
    # The fit uses the last 20 rows only: a far-past outlier does not move row 25's residual.
    y4 = y.copy()
    y4[2] += 1e6
    assert S.trailing_residuals(y4, x)[25] == pytest.approx(e[25])


def test_z_uses_past_residuals_only() -> None:
    """The z is e_t over the sd of the previous 60 finite residuals (at least 30)."""
    rng = np.random.default_rng(3)
    e = rng.normal(size=100)
    z = S.trailing_z(e)
    assert np.isnan(z[:30]).all()
    assert z[30] == pytest.approx(e[30] / np.std(e[:30], ddof=1))
    assert z[80] == pytest.approx(e[80] / np.std(e[20:80], ddof=1))
    e2 = e.copy()
    e2[80:] *= 1000.0
    z2 = S.trailing_z(e2)
    assert np.allclose(z[:80], z2[:80], equal_nan=True)
    # NaN residuals are skipped; 30 finite values are needed.
    e3 = e.copy()
    e3[:5] = np.nan
    assert math.isnan(S.trailing_z(e3)[34])
    assert np.isfinite(S.trailing_z(e3)[35])


# ---------------------------------------------------------------------------------------------
# Marks and changes
# ---------------------------------------------------------------------------------------------


def test_marks_and_c1_changes() -> None:
    """Marks use 14:00-14:59 bars only; changes skip unmarked sessions (C1)."""
    d = _days("2011-01-03", 4)
    nfnd = date(2011, 3, 31)
    rows = [
        (d[0], "front", "14:59", 120.0), (d[0], "spread", "14:30", 1.0),
        (d[1], "front", "14:59", 121.0), (d[1], "spread", "13:59", 9.0),  # unmarked
        (d[2], "front", "14:58", 119.0), (d[2], "spread", "14:10", 1.5),
        (d[2], "spread", "15:05", 99.0),  # after 14:59: never in the mark
        (d[3], "front", "14:59", 118.0), (d[3], "spread", "14:59", 1.25),
    ]  # fmt: skip
    bars = _bars(rows)
    nb = _bars([(x, "front", "14:59", 110.0 + i) for i, x in enumerate(d)], fnd=nfnd)
    panel = S.build_panel(bars, nb)
    assert panel["s_mark"].isna().tolist() == [False, True, False, False]
    assert panel.loc[d[2], "s_mark"] == 1.5
    ch = S.marked_changes(panel, ZN, 4.4)
    assert list(ch.index) == [d[0], d[2], d[3]]
    # d[2] change spans the unmarked d[1] (C1): spread +0.5 points, front -1 point.
    assert ch.loc[d[2], "y"] == pytest.approx(0.5 * 100 / ZN)
    assert ch.loc[d[2], "x1"] == pytest.approx(1.0 * 100 / ZN)
    assert ch.loc[d[2], "x2"] == pytest.approx(-2.0 * 100 / 4.4 - 100 / ZN)
    assert math.isnan(ch.loc[d[0], "y"])


def test_change_never_crosses_a_roll() -> None:
    """The first marked session of a new pair has no change."""
    d = _days("2011-02-25", 2)
    rows = [(d[0], "front", "14:59", 120.0), (d[0], "spread", "14:59", 1.0)]
    new = [(d[1], "front", "14:59", 121.0), (d[1], "spread", "14:59", 2.0)]
    bars = pd.concat([_bars(rows), _bars(new, fnd=date(2011, 5, 31))], ignore_index=True)
    nb = _bars([(x, "front", "14:59", 110.0) for x in d])
    ch = S.marked_changes(S.build_panel(S.prepare(bars), nb), ZN, 4.4)
    assert math.isnan(ch.loc[d[1], "y"])


# ---------------------------------------------------------------------------------------------
# Entry timing and exits
# ---------------------------------------------------------------------------------------------


def _run(
    days: Sequence[date],
    z: Sequence[float],
    marks: Sequence[float],
    spread_rows: Sequence[tuple[date, str, float]],
    *,
    rolls: pd.DataFrame | None = None,
    marked: Sequence[bool] | None = None,
) -> tuple[pd.DataFrame, Mapping[str, int]]:
    keep = [True] * len(days) if marked is None else list(marked)
    md = [x for x, k in zip(days, keep, strict=True) if k]
    sig = _sig(
        md,
        [v for v, k in zip(z, keep, strict=True) if k],
        [v for v, k in zip(marks, keep, strict=True) if k],
    )
    bars = _bars([(x, "spread", t, px) for x, t, px in spread_rows])
    tr, counts = S.simulate(sig, _panel(days), bars, _rolls() if rolls is None else rolls)
    return tr, counts


def test_entry_first_bar_from_1500_and_side() -> None:
    """Entry at the first spread bar 15:00-15:14 of t; short after a positive residual."""
    d = _days("2011-01-03", 5)
    spread = [(d[0], "14:59", 1.0), (d[0], "15:02", 1.1), (d[0], "15:07", 1.2)]
    tr, c = _run(d, [2.5, 1.0, 0.5, 0.2, 0.1], [1.0, 0.9, 0.8, 0.7, 0.6], spread)
    assert c["fill_1500"] == 1
    row = tr.iloc[0]
    assert row["entry_session"] == d[0]
    assert row["entry_minute"] == S.hm("15:02")
    assert row["entry_px"] == 1.1  # the first bar after 15:00, not the 14:59 mark
    assert row["side"] == -1.0  # positive residual: sell the spread
    assert row["reason"] == "third_mark"
    assert row["exit_session"] == d[3]
    assert row["exit_px"] == 0.7
    g = S.gross_bp(tr, ZN)[0]
    assert g == pytest.approx(-1.0 * (0.7 - 1.1) * 100 / ZN)


def test_entry_fallback_next_session_and_no_fill() -> None:
    """No bar by 15:14: the next session first 14:00-14:59 bar, else no trade."""
    d = _days("2011-01-03", 6)
    # No bar 15:00-15:14 on d[0] (15:15 is too late): fill at d[1]'s first 14:00-14:59 bar.
    spread = [(d[0], "15:15", 1.3), (d[1], "13:59", 9.0), (d[1], "14:03", 1.4),
              (d[1], "14:40", 1.45)]  # fmt: skip
    tr, c = _run(d, [-2.5, -1.0, -0.5, -0.4, -0.2, -0.1], [1.0] * 6, spread)
    assert c["fill_next_session"] == 1
    row = tr.iloc[0]
    assert (row["entry_session"], row["entry_minute"], row["entry_px"]) == (
        d[1],
        S.hm("14:03"),
        1.4,
    )
    assert row["side"] == 1.0  # negative residual: buy
    # Marked sessions counted after the entry session: d[2], d[3], d[4] -> third mark d[4].
    assert row["exit_session"] == d[4]
    # No bar on d[0] after 15:00 by 15:14 and none on d[1] 14:00-14:59: no trade.
    tr2, c2 = _run(d, [-2.5, -1.0, -0.5, -0.4, -0.2, -0.1], [1.0] * 6, [(d[1], "15:01", 1.0)])
    assert tr2.empty
    assert c2["no_fill"] == 1


def test_exit_on_z_zero_cross_and_skips_unmarked() -> None:
    """Exit at the first marked session where z crosses zero."""
    d = _days("2011-01-03", 5)
    spread = [(d[0], "15:00", 1.0)]
    # d[1] unmarked (skipped); d[2] z still positive; d[3] z crosses zero.
    tr, c = _run(d, [3.0, 9.0, 0.4, -0.1, 0.5], [1.0, 9.0, 0.9, 0.8, 0.7], spread,
                 marked=[True, False, True, True, True])  # fmt: skip
    row = tr.iloc[0]
    assert row["reason"] == "z_cross"
    assert row["exit_session"] == d[3]
    assert row["exit_px"] == 0.8
    assert c["exit_z_cross"] == 1
    # z exactly zero counts as a cross; a NaN z is not a cross.
    tr2, _ = _run(d, [3.0, math.nan, 0.0, 1.0, 1.0], [1.0] * 5, spread)
    assert tr2.iloc[0]["exit_session"] == d[2]
    assert tr2.iloc[0]["reason"] == "z_cross"


def test_fnd_forced_exit_and_no_entry_near_fnd() -> None:
    """FND-1 forces an exit; no entry within two sessions of FND."""
    d = _days("2011-02-22", 5)  # 22, 23, 24 (FND-2), 25 (FND-1), 28 (FND)
    spread = [(d[0], "15:00", 1.0), (d[2], "15:00", 1.0)]
    tr, _ = _run(d, [2.5, 1.0, 1.0, 1.0, 1.0], [1.0, 0.9, 0.8, 0.7, 0.6], spread)
    # Entry 02-22; marks 23, 24, 25: FND-1 (25) forces the exit (it is also the third mark).
    assert tr.iloc[0]["exit_session"] == d[3]
    assert tr.iloc[0]["reason"] == "fnd_forced"
    # Entry 02-23 (fallback impossible): signal on 23 -> marks 24, 25 -> forced at FND-1, k = 2.
    tr2, _ = _run(d, [1.0, 2.5, 1.0, 1.0, 1.0], [1.0] * 5, [(d[1], "15:00", 1.0)])
    assert tr2.iloc[0]["exit_session"] == d[3]
    assert tr2.iloc[0]["reason"] == "fnd_forced"
    # FND-1 unmarked: forced at the first marked session after it.
    tr3, _ = _run(d, [1.0, 2.5, 1.0, 1.0, 1.0], [1.0] * 5, [(d[1], "15:00", 1.0)],
                  marked=[True, True, True, False, True])  # fmt: skip
    assert tr3.iloc[0]["exit_session"] == d[4]
    assert tr3.iloc[0]["reason"] == "fnd_forced_after"
    # Signal on FND-2: no trade.
    tr4, c4 = _run(d, [1.0, 1.0, 2.5, 1.0, 1.0], [1.0] * 5, spread)
    assert tr4.empty
    assert c4["near_fnd"] == 1


def test_censored_at_data_end() -> None:
    """A trade without three later marks at the data end is censored."""
    d = _days("2011-01-03", 3)
    tr, c = _run(d, [2.5, 1.0, 1.0], [1.0] * 3, [(d[0], "15:00", 1.0)])
    assert tr.empty
    assert c["censored"] == 1


def test_overlapping_entries_are_counted() -> None:
    """An entry while an earlier trade is open is its own event, flagged."""
    d = _days("2011-01-03", 7)
    spread = [(d[0], "15:00", 1.0), (d[1], "15:00", 1.0)]
    _, c = _run(d, [2.5, 2.6, 1.0, 1.0, 1.0, 1.0, 1.0], [1.0] * 7, spread)
    assert c["traded"] == 2
    assert c["overlapping"] == 1


# ---------------------------------------------------------------------------------------------
# Cost and statistics
# ---------------------------------------------------------------------------------------------


def test_cost_per_spread_tick() -> None:
    """spread-v1 = one spread tick plus USD 5 a spread, in front-leg yield bp."""
    rt = float(S.spread_v1_bp(1 / 128, ZN))
    assert rt == pytest.approx((1 / 128 + 0.005) * 100 / ZN)
    assert float(S.spread_v1_bp(1 / 128, 15.0)) == pytest.approx((1 / 128 + 0.005) * 100 / 15.0)
    # Two ticks cost one tick more.
    assert float(S.spread_v1_bp(2 / 128, ZN)) - rt == pytest.approx(100 / 128 / ZN)


def test_arm_stats_and_rules() -> None:
    """Known-answer statistics and the four pass rules."""
    years = np.array([2011] * 10 + [2014] * 10 + [2017] * 10)
    g = np.full(30, 1.0) + np.tile([0.1, -0.1], 15)
    st = S.arm_stats(years, g, np.full(30, 0.2), 7.5)
    assert st["events_per_year"] == pytest.approx(4.0)
    assert st["mean_net_bp"] == pytest.approx(0.8)
    assert st["gross_over_round_trip"] == pytest.approx(5.0)
    assert st["validation_mde_bp"] == pytest.approx(2 * st["sd_net_bp"] / 4.0)
    rl = S.rules(st)
    assert rl["all_pass"]
    assert rl["subperiods_positive"] == 3


def test_legged_prices_use_bars_at_or_before_fill() -> None:
    """Legged prices use each leg bar at or before the fill minute."""
    d = _days("2011-01-03", 2)
    bars = _bars([
        (d[0], "front", "15:00", 120.0), (d[0], "next", "14:30", 119.0),
        (d[0], "next", "15:05", 50.0),  # after the fill minute: unused
        (d[1], "front", "14:59", 121.0), (d[1], "next", "14:59", 119.5),
    ])  # fmt: skip
    tr = pd.DataFrame({"side": [-1.0], "entry_session": [d[0]], "entry_minute": [S.hm("15:00")],
                       "exit_session": [d[1]], "exit_minute": [S.hm("14:59")]})  # fmt: skip
    g, stale = S.legged_gross_bp(tr, bars, ZN)
    assert g[0] == pytest.approx(-1.0 * ((121.0 - 119.5) - (120.0 - 119.0)) * 100 / ZN)
    assert stale[0] == 30.0
