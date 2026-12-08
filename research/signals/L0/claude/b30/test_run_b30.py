"""Known-answer tests of the L0 batch-30 screen (``run_b30.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b30 -q``. Synthetic data only. The tests
fix the clock (fills at the named closes, no later bar read), the nowcast timing (strictly before
the release), the COT timing (only from its 15:30 release) and the trade direction (hot core =
short ZN).
"""

import importlib.util
import math
import sys
from datetime import date, datetime, time
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b30.py"
    spec = importlib.util.spec_from_file_location("l0b30_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
NY = ZoneInfo("America/New_York")


def _bars(day: date, prices: dict[str, float], iid: int = 7) -> pd.DataFrame:
    """One session of bars at New York start times ``HH:MM`` with the given closes."""
    ts = [
        datetime.combine(day, time.fromisoformat(hm), tzinfo=NY).astimezone(ZoneInfo("UTC"))
        for hm in prices
    ]
    return pd.DataFrame(
        {
            "ts": pd.DatetimeIndex(ts),
            "session_date": [day] * len(prices),
            "instrument_id": [iid] * len(prices),
            "close": list(prices.values()),
        }
    )


def _root(bars: pd.DataFrame, name: str = "ZN") -> object:
    rolls = pd.DataFrame(
        {"root": [name], "session_date": [pd.Timestamp("2000-01-03")], "rolled": [False]}
    )
    return R.build_root(name, bars, rolls)


@pytest.mark.parametrize("day", [date(2016, 1, 13), date(2016, 7, 14)])  # winter and summer
def test_clock_fills_at_named_closes_and_reads_no_later_bar(day: date) -> None:
    """08:44 close = bar 08:43; 15:00 close = bar 14:59; bars 08:44 and 15:00+ never read."""
    assert (R.BAR_0829, R.BAR_0844, R.BAR_1500) == (8 * 60 + 28, 8 * 60 + 43, 14 * 60 + 59)
    base = {
        "08:28": 100.0,
        "08:43": 101.0,
        "08:44": 150.0,
        "14:58": 90.0,
        "14:59": 102.0,
        "15:00": 50.0,
        "16:59": 60.0,
    }
    counts: dict[str, int] = {}
    tr = R.event_trade(
        _root(_bars(day, base)),
        window="development",
        side=1.0,
        entry=(day, R.BAR_0844),
        exit_=(day, R.BAR_1500),
        fomc=frozenset(),
        rt=0.0,
        counts=counts,
    )
    assert tr is not None
    assert tr.gross_bp == pytest.approx(1e4 * (102.0 / 101.0 - 1.0) / 6.3)
    later = base | {"08:44": 1.0, "15:00": 999.0, "16:59": 3.0}
    tr2 = R.event_trade(
        _root(_bars(day, later)),
        window="development",
        side=1.0,
        entry=(day, R.BAR_0844),
        exit_=(day, R.BAR_1500),
        fomc=frozenset(),
        rt=0.0,
        counts={},
    )
    assert tr2 is not None
    assert tr2.gross_bp == tr.gross_bp
    # the reaction is the 08:29 close (bar 08:28) to the 08:44 close (bar 08:43)
    assert R.reaction(_root(_bars(day, base)), day) == pytest.approx(101.0 / 100.0 - 1.0)


def test_missing_named_bar_drops_the_trade_without_fallback() -> None:
    """A missing 14:59 bar is not replaced by the 14:58 bar."""
    day = date(2016, 1, 13)
    bars = _bars(day, {"08:43": 101.0, "14:58": 90.0, "16:59": 60.0})
    counts: dict[str, int] = {}
    tr = R.event_trade(
        _root(bars),
        window="development",
        side=1.0,
        entry=(day, R.BAR_0844),
        exit_=(day, R.BAR_1500),
        fomc=frozenset(),
        rt=0.0,
        counts=counts,
    )
    assert tr is None
    assert counts == {"dropped_missing_bar": 1}


def test_early_close_and_fomc_days_are_excluded() -> None:
    """Last bar before 15:00 = early close; FOMC statement days are excluded first."""
    day = date(2016, 11, 25)
    root = _root(_bars(day, {"08:43": 101.0, "12:59": 100.0}))
    assert R.excluded(root, day, frozenset()) == "early_close"
    assert R.excluded(root, day, frozenset({day})) == "fomc_statement"


def test_nowcast_is_used_strictly_before_the_release() -> None:
    """A vintage dated on the release day is never used for N0-N2; N3 may use the entry day's."""
    vint = pd.DataFrame(
        {
            "target_month": ["2016-05"] * 3,
            "measure": ["core_cpi"] * 3,
            "vintage_date": [date(2016, 6, 15), date(2016, 6, 16), date(2016, 6, 17)],
            "nowcast_pct": [0.1, 0.2, 0.9],
        }
    )
    release = date(2016, 6, 17)
    assert R.nowcast_asof(vint, "2016-05", "core_cpi", release, inclusive=False) == 0.2
    assert R.nowcast_asof(vint, "2016-05", "core_cpi", date(2016, 6, 16), inclusive=True) == 0.2
    assert math.isnan(
        R.nowcast_asof(vint, "2016-05", "core_cpi", date(2016, 6, 15), inclusive=False)
    )


def test_cpi_events_refuse_a_nowcast_dated_on_the_release() -> None:
    """The releases file must hold the last vintage strictly before the release."""
    rel = pd.DataFrame(
        {
            "target_month": ["2016-05", "2016-05"],
            "measure": ["cpi", "core_cpi"],
            "release_date": ["2016-06-17", "2016-06-17"],
            "actual_pct": [0.2, 0.3],
            "nowcast_pct": [0.25, 0.9],  # core 0.9 is the release-day vintage
            "nowcast_date": ["2016-06-16", "2016-06-16"],
        }
    )
    vint = pd.DataFrame(
        {
            "target_month": ["2016-05"] * 4,
            "measure": ["cpi", "cpi", "core_cpi", "core_cpi"],
            "vintage_date": [date(2016, 6, 16), date(2016, 6, 17)] * 2,
            "nowcast_pct": [0.25, 0.5, 0.2, 0.9],
        }
    )
    with pytest.raises(ValueError, match="rebuilt nowcast"):
        R.cpi_events(rel, vint)
    good = R.cpi_events(rel.assign(nowcast_pct=[0.25, 0.2]), vint)
    assert good["s_core"].iloc[0] == pytest.approx(0.1)


def test_cot_is_used_only_from_its_release() -> None:
    """A Tuesday report is usable from Friday 15:30; a holiday-delayed one from Monday 15:30."""
    rows = []
    for k, asof in enumerate(pd.date_range("2016-01-05", periods=200, freq="7D")):
        rows.append(
            {
                "report_date": asof.date().isoformat(),
                "code": "043602",
                "open_interest": 1000.0,
                "noncomm_long": 100.0 + k,
                "noncomm_short": 100.0,
            }
        )
    cot = R.cot_table(pd.DataFrame(rows))
    tue = date(2016, 1, 12)
    i = list(cot.index).index(tue)

    def at(d: date, hh: int, mm: int) -> pd.Timestamp:
        return pd.Timestamp(datetime.combine(d, time(hh, mm), tzinfo=NY)).tz_convert("UTC")

    assert R.cot_asof(cot, at(date(2016, 1, 15), 15, 0)) == i - 1  # Friday before 15:30
    assert R.cot_asof(cot, at(date(2016, 1, 15), 15, 30)) == i  # Friday at the release
    assert R.cot_asof(cot, at(date(2016, 1, 18), 15, 0)) == i  # the Monday decision
    # Thanksgiving week 2016: as of Tue 2016-11-22, released Monday 2016-11-28 15:30
    j = list(cot.index).index(date(2016, 11, 22))
    assert R.cot_asof(cot, at(date(2016, 11, 28), 15, 0)) == j - 1
    assert R.cot_asof(cot, at(date(2016, 11, 28), 15, 30)) == j
    # the z-score uses the trailing 156 reports only (NaN before)
    assert math.isnan(float(cot["zc"].iloc[154]))
    assert math.isfinite(float(cot["zc"].iloc[155]))


def test_hot_core_is_short_zn() -> None:
    """s_core > 0 (hot) -> short ZN; cold -> long; under 0.05 -> no trade; short earns a fall."""
    assert R.surprise_side(0.06) == -1.0
    assert R.surprise_side(-0.05) == 1.0
    assert R.surprise_side(0.049) == 0.0
    row = pd.Series({"release": date(2016, 1, 13), "s_core": 0.12, "s_head": -0.3})
    got = R.n1_rule()(row)
    assert not isinstance(got, str)
    assert got[0] == -1.0
    assert R.yield_bp(-0.01, -1.0, "ZN") > 0
    assert R.gap_side(0.10, R.G_HEAD) == -1.0
    assert R.gap_side(-0.10, R.G_HEAD) == 1.0


def test_n2_classes_by_first_reaction() -> None:
    """Hot core with a ZN rally (price up) disagrees; with a sell-off it agrees."""
    day = date(2016, 1, 13)
    up = _root(_bars(day, {"08:28": 100.0, "08:43": 101.0, "14:59": 100.5, "16:59": 1.0}))
    row = pd.Series({"release": day, "s_core": 0.1})
    fade = R.n2_rule(up, disagree=True)(row)
    assert not isinstance(fade, str)
    assert fade[0] == -1.0
    assert R.n2_rule(up, disagree=False)(row) == "other_class"


def test_c1_side_and_hold() -> None:
    """Crowded long trend in high vol -> short 10 sessions; a restart overwrites the hold."""
    assert R.c1_side(3.0, 1.5, 0.02, 0.01) == -1.0
    assert R.c1_side(-3.0, -2.0, 0.02, 0.01) == 1.0
    assert R.c1_side(3.0, 2.0, 0.01, 0.01) == 0.0  # vol must exceed its median
    trig = pd.DataFrame({"k": [5, 10], "side": [-1.0, -1.0]})
    pos = R.c1_path(40, trig)
    assert pos[5] == 0.0
    assert (pos[6:21] == -1.0).all()
    assert pos[21] == 0.0
    assert np.count_nonzero(pos) == 15
