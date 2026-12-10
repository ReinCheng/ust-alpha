"""Known-answer tests of the CLOCKWF-1R repairs in ``clockwf1r_b.py`` (L0 batch 55, card A, B).

Run: ``uv run --locked pytest research/signals/L0/claude/b55b -q``. Synthetic data, plus the
committed calendar files under ``configs/`` (no prices). The last test reads the written
``results.json`` (skipped when absent). The tests fix: the tenor rule and the USD 1bn floor, the
verified-only release fixes (dates only), hole days as sessions without marks (spanning windows
valid, windows ending on a hole invalid, never re-dated), the event diff, and step 0.
"""

import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import REPO_ROOT


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "clockwf1r_b.py"
    spec = importlib.util.spec_from_file_location("clockwf1r_b", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
SLOTS = M.Slots((600, 780))
END = date(2024, 12, 31)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _dates(raw: dict[str, tuple[list[date], list[int]]], clock: str) -> set[date]:
    return set(raw[clock][0])


def test_auction_term_rule() -> None:
    """A reopening with an n-Year term is filed under it; other rows keep the original term."""
    auc = pd.DataFrame(
        {
            "reopening": ["Yes", "Yes", "No", "Yes"],
            "security_term": ["2-Year", "9-Year 10-Month", "5-Year", "29-Year 11-Month"],
            "original_security_term": ["7-Year", "10-Year", "5-Year", "30-Year"],
        }
    )
    on = M.auction_clock_term(auc, tenor_rule=True).tolist()
    off = M.auction_clock_term(auc, tenor_rule=False).tolist()
    assert on == ["2-Year", "10-Year", "5-Year", "30-Year"]
    assert off == ["7-Year", "10-Year", "5-Year", "30-Year"]


def test_tenor_arm_on_the_committed_auction_file() -> None:
    """2019-03-26 moves from the 7-year to the 2-year clock; USD 25m test auctions drop."""
    frozen = M.raw_calendars(REPO_ROOT, END, M.Repairs())
    tenor = M.raw_calendars(REPO_ROOT, END, M.Repairs(tenor=True))
    d = date(2019, 3, 26)
    assert d in _dates(frozen, "auc_7y")
    assert d not in _dates(tenor, "auc_7y")
    assert d in _dates(tenor, "auc_2y")
    test_auctions = {date(2019, 6, 21): "auc_10y", date(2021, 12, 2): "auc_20y"}
    for day, clock in test_auctions.items():
        assert day in _dates(frozen, clock)
        assert day not in _dates(tenor, clock)
    assert date(2020, 7, 10) in _dates(frozen, "auc_tips")
    assert date(2020, 7, 10) not in _dates(tenor, "auc_tips")
    # the releases switch does not touch auctions, the tenor switch does not touch releases
    for clock in ("cb_conf", "ism_mfg", "ism_svc", "nfp"):
        assert frozen[clock] == tenor[clock]


def test_release_arm_moves_dates_only() -> None:
    """Verified fixes replace the file date; the release minute stays the file's 10:00."""
    frozen = M.raw_calendars(REPO_ROOT, END, M.Repairs())
    rel = M.raw_calendars(REPO_ROOT, END, M.Repairs(releases=True))
    assert date(2020, 12, 29) in _dates(frozen, "cb_conf")
    assert date(2020, 12, 22) in _dates(rel, "cb_conf")
    assert date(2020, 12, 29) not in _dates(rel, "cb_conf")
    assert date(2024, 12, 23) in _dates(rel, "cb_conf")
    assert date(2022, 1, 4) in _dates(rel, "ism_mfg")
    assert date(2022, 1, 3) not in _dates(rel, "ism_mfg")
    days, minutes = rel["ism_mfg"]
    assert minutes[days.index(date(2015, 8, 3))] == 600
    assert len(rel["cb_conf"][0]) == len(frozen["cb_conf"][0])
    for clock in ("auc_2y", "auc_7y", "nfp", "fomc_statement"):
        assert frozen[clock] == rel[clock]


def test_only_verified_fix_rows_are_used(tmp_path: Path) -> None:
    """An unverified row keeps the file date."""
    f = tmp_path / M.FIXES_FILE
    f.parent.mkdir(parents=True)
    f.write_text(
        "event,file_date,actual_date,time_et,status,source_url\n"
        "cb_conf,2020-12-29,2020-12-22,10:00,verified,https://example.org/a\n"
        "cb_conf,2021-12-28,2021-12-22,10:00,unverified,https://example.org/b\n"
        "nfp,2021-01-08,2021-01-07,08:30,verified,https://example.org/c\n"
    )
    fixes = M.release_fixes(tmp_path)
    assert fixes == {("cb_conf", date(2020, 12, 29)): date(2020, 12, 22)}


def test_hole_days_become_sessions_only_inside_the_data() -> None:
    """The four hole days are added when the switch is on and the data covers them."""
    zn = [d for d in _weekdays(date(2020, 1, 1), date(2020, 12, 31)) if d not in M.HOLE_DAYS]
    assert M.session_days(zn, holes=False) == tuple(zn)
    with_h = M.session_days(zn, holes=True)
    assert set(with_h) - set(zn) == {date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30)}
    cal = M.make_calendar(with_h)
    assert [cal.days[i] for i in M.hole_index(cal)] == sorted(set(with_h) - set(zn))
    assert len(M.hole_index(M.make_calendar(zn))) == 0


def _base(n: int, hole: int) -> object:
    r = np.ones(n)
    r[hole] = 0.0  # no mark on the hole: the next session's return spans it
    r[hole + 1] = 2.0
    base = M.make_base(
        "ZN",
        r=r,
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, 0.1),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.zeros((n, 1), dtype=np.int64),
        pre=np.zeros((len(SLOTS.minutes), n)),
        post=np.zeros((len(SLOTS.minutes), n)),
    )
    return M.without_marks(base, np.array([hole], dtype=np.int64))


def test_windows_across_and_onto_a_hole() -> None:
    """A window spanning the hole is valid with the summed return; one ending on it is invalid."""
    n, hole = 30, 15
    base = _base(n, hole)
    assert not base.has_mark[hole]
    assert base.r[hole] == 0.0
    d = np.array([hole - 1, hole, hole + 1, hole + 2, 20], dtype=np.int64)
    clock = M.Clock(name="x", d=d, slot=np.full(len(d), -1, dtype=np.int64))
    w4 = M.spans(clock, "W4", n, SLOTS)  # mark D to mark D+2
    g, _, v = M.leg_stats(base, w4)
    # D = hole-1: D..D+2 spans the hole, valid, 0 + 2 = 2 bp; D = hole: entry on the hole, invalid
    assert v.tolist() == [True, False, True, True, True]
    assert g[0] == pytest.approx(2.0)
    w1 = M.spans(clock, "W1", n, SLOTS)  # mark D-3 to mark D-1
    _, _, v1 = M.leg_stats(base, w1)
    # D-1 = hole for D = hole+1 -> invalid; D-3 = hole for D = hole+3 (not in d)
    assert v1.tolist() == [True, True, False, True, True]
    ac = M.ArmClocks(
        cal=M.make_calendar(_weekdays(date(2020, 1, 1), date(2020, 3, 1))[:n]),
        slots=SLOTS,
        clocks={"x": clock},
        dropped={"x": 0},
        holes=np.array([hole], dtype=np.int64),
    )
    inv = M.hole_invalid(ac)["x"]
    assert inv["invalid_by_window"] == {"W1": 1, "W2": 2, "W4": 1}
    assert len(inv["events_on_hole_days"]) == 1


def test_event_diff_pairs_redated_events() -> None:
    """Re-dated events within a week are 'changed'; the rest are added or dropped."""
    days = _weekdays(date(2020, 1, 1), date(2020, 3, 31))
    cal = M.make_calendar(days)

    def ac(idx: list[int]) -> object:
        clocks = {
            c: M.Clock(name=c, d=np.array([], dtype=np.int64), slot=np.array([], dtype=np.int64))
            for c in M.CLOCKS
        }
        clocks["cb_conf"] = M.Clock(
            name="cb_conf",
            d=np.array(idx, dtype=np.int64),
            slot=np.zeros(len(idx), dtype=np.int64),
        )
        return M.ArmClocks(
            cal=cal, slots=SLOTS, clocks=clocks, dropped={}, holes=np.zeros(0, dtype=np.int64)
        )

    diff = M.event_diff(ac([5, 20, 40]), ac([3, 20, 60]))["cb_conf"]
    assert (diff["n_changed"], diff["n_added"], diff["n_dropped"]) == (1, 1, 1)
    assert diff["changed"] == [f"{days[5].isoformat()}->{days[3].isoformat()}"]


def test_step0_tolerance() -> None:
    """Step 0 passes only on the recorded Sharpes to four decimals."""
    ok = M.step0({"2013-2018": {"sharpe": 0.5792}, "2019-2024": {"sharpe": 1.0405}})
    bad = M.step0({"2013-2018": {"sharpe": 0.5792}, "2019-2024": {"sharpe": 1.04}})
    assert ok["match"]
    assert not bad["match"]


def test_arms_switch_one_repair_each() -> None:
    """Five arms: frozen all off, each single repair alone, full all on."""
    flags = {a: (r.holes, r.tenor, r.releases) for a, r in M.ARMS.items()}
    assert flags == {
        "frozen": (False, False, False),
        "holes": (True, False, False),
        "tenor": (False, True, False),
        "releases": (False, False, True),
        "full": (True, True, True),
    }


def test_written_results_reproduce_step0() -> None:
    """The written run reproduced the frozen machine and stayed inside its seals."""
    path = Path(__file__).resolve().parent / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["default"]["step0"]["match"]
    assert res["default"]["seal"]["last_readable"] == "2024-12-31"
    assert max(res["default"]["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    if "postpass" in res:
        assert res["step0_postpass"]["match"]
        assert max(res["postpass"]["seal"]["latest_date_loaded"].values()) <= "2026-11-30"
