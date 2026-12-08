"""Reference signals: the always-long ZN benchmark and the EOM-1 H1 proxy (long ZN, last 3 days).

Both are calendar rules known in advance. Targets use date labels: a label d trades at the next
session's 15:00 mark (``engine``), so "hold after the marks of E-3, E-2 and E-1" (E = the last
marked session of the month) is written on the labels E-4, E-3 and E-2, and the flat label E-1
closes the position at E's mark: the position earns the returns of the last three sessions.
"""

from functools import cache

import pandas as pd

from ustalpha.screen.engine import LegMarks, Simulation, simulate, treasury
from ustalpha.screen.marks import session_calendar
from ustalpha.screen.windows import Window, window


def always_long(w: Window, root: str = "ZN") -> pd.DataFrame:
    """+1 unit of ``root`` on every session of the window (benchmark, not a hypothesis)."""
    cal = session_calendar(w.sample, root=root)
    return pd.DataFrame({root: 1.0}, index=cal.index)


def eom_last3(w: Window, root: str = "ZN", days: int = 3) -> pd.DataFrame:
    """Long ``root`` over the last ``days`` marked sessions of each month (EOM-1 H1 proxy).

    Differs from the registered EOM-1 H1 in the contract (the rolls front, rolled at 15:00 the
    session before the switch, instead of the second contract when first notice falls in the
    hold) and the trading-day calendar (sessions with a 14:00-14:59 bar).
    """
    cal = session_calendar(w.sample, root=root)
    hold = cal["n_to_month_end"].between(2, days + 1)  # labels E-4..E-2 for days = 3
    return pd.DataFrame({root: hold.astype(float)}, index=cal.index)


@cache
def eom1_mtm(sample: str) -> pd.Series:
    """Daily net (MTM, this engine) of the EOM-1 H1 proxy in the sample's window."""
    w = window(sample)
    sim = simulate(eom_last3(w), {"ZN": treasury("ZN")}, sample=sample)
    return sim.daily["net_bp"].rename("eom1_mtm")


def eom1_on_marks(marks: LegMarks, *, sample: str) -> Simulation:
    """Run the ZN EOM-1 proxy from supplied 15:00 marks without opening any data readers."""
    w = window(sample)
    days = pd.DatetimeIndex(marks.between(w.start, w.end).session_date)
    ranks = days.to_series().groupby(days.to_period("M")).cumcount(ascending=False)
    # Calendar targets are available before even the earliest eligible 14:00 fallback.
    decisions = (days + pd.Timedelta(hours=13)).tz_localize("America/New_York")
    targets = pd.DataFrame({"ZN": ranks.between(1, 3).to_numpy(dtype=float)}, index=decisions)
    return simulate(targets, {"ZN": treasury("ZN")}, sample=sample, marks={"ZN": marks})
