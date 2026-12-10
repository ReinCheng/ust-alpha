"""Minimal failing-path tests for two calendar findings of the red-team review (synthetic data).

Run: uv run --locked pytest research/signals/CLOCKWF-1/review_redteam -q
Both tests PASS when the frozen machine behaves as the review says (i.e. they document the flaw).
"""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path

FROZEN = Path(__file__).resolve().parents[2] / "L0" / "claude" / "b42_recon" / "clockwf1_frozen.py"
spec = importlib.util.spec_from_file_location("clockwf1_frozen_rt_test", FROZEN)
F = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = F
spec.loader.exec_module(F)


def _weekdays(start: date, end: date, skip: frozenset[date] = frozenset()) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5 and d not in skip:
            out.append(d)
        d += timedelta(days=1)
    return out


def test_last_loaded_session_is_always_a_month_end() -> None:
    """Data ending on Wed 2026-11-25 makes 11-25 a month-end although Nov 26-30 are still ahead."""
    cal = F.make_calendar(_weekdays(date(2026, 9, 1), date(2026, 11, 25)))
    me = [cal.days[i] for i in F.month_end_sessions(cal)]
    assert me[-1] == date(2026, 11, 25)  # flagged; the true November month-end is Mon 11-30


def test_vendor_hole_moves_month_end_and_session_counted_windows() -> None:
    """Two missing sessions (no 15:00 mark) move February's month-end to the 26th and shift W1."""
    hole = frozenset({date(2020, 2, 27), date(2020, 2, 28)})
    cal = F.make_calendar(_weekdays(date(2020, 1, 2), date(2020, 3, 31), hole))
    me = [cal.days[i] for i in F.month_end_sessions(cal)]
    assert date(2020, 2, 26) in me
    assert date(2020, 2, 28) not in me
    clock = F.Clock(name="month_end", d=F.month_end_sessions(cal), slot=F.np.full(3, -1))
    sp = F.spans(clock, "W1", cal.n, F.Slots(()))
    feb = list(me).index(date(2020, 2, 26))
    # W1 = mark 2020-02-21 -> mark 2020-02-25, instead of 02-25 -> 02-27 on the real calendar
    assert (cal.days[sp.a[feb]], cal.days[sp.b[feb]]) == (date(2020, 2, 21), date(2020, 2, 25))
