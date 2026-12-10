"""Known-answer tests of the CLOCKWF-1R repairs (``clockwf1r.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b55a -q``. Synthetic data and the committed
calendar files only (no prices), except the last test, which reads the written ``results.json``.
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
    path = Path(__file__).resolve().parent / "clockwf1r.py"
    spec = importlib.util.spec_from_file_location("clockwf1r_b55a", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
SLOTS = R.Slots((600, 780))
END = date(2024, 12, 31)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _auctions() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "auction_date": [date(2019, 3, 26), date(2019, 3, 28), date(2019, 6, 21)],
            "security_term": ["2-Year", "6-Year 11-Month", "9-Year 11-Month"],
            "original_security_term": ["7-Year", "7-Year", "10-Year"],
            "reopening": ["Yes", "Yes", "Yes"],
            "offering_amt": ["40000000000", "32000000000", "25000000"],
        }
    )


def test_tenor_rule_files_2019_03_26_as_two_year() -> None:
    """A reopening with a whole-year term is filed under that term; others keep the original."""
    auc = _auctions()
    fixed = R.auction_term(auc, tenor_fix=True).tolist()
    assert fixed == ["2-Year", "7-Year", "10-Year"]
    assert R.auction_term(auc, tenor_fix=False).tolist() == ["7-Year", "7-Year", "10-Year"]
    kept = R.drop_test_auctions(auc)["auction_date"].tolist()
    assert kept == [date(2019, 3, 26), date(2019, 3, 28)]


def test_tenor_rule_on_the_committed_auction_file() -> None:
    """On the real file, 2019-03-26 joins auc_2y and leaves auc_7y only when ``tenor`` is on."""
    on = R.raw_calendars(REPO_ROOT, END, R.Repairs(tenor=True))
    off = R.raw_calendars(REPO_ROOT, END, R.Repairs())
    d = date(2019, 3, 26)
    assert d in on["auc_2y"][0]
    assert d not in on["auc_7y"][0]
    assert d in off["auc_7y"][0]
    assert d not in off["auc_2y"][0]
    assert date(2019, 6, 21) in off["auc_10y"][0]
    assert date(2019, 6, 21) not in on["auc_10y"][0]
    assert date(2020, 7, 10) in off["auc_tips"][0]
    assert date(2020, 7, 10) not in on["auc_tips"][0]


def test_release_fix_moves_verified_rows_only() -> None:
    """File date -> actual date for verified rows; unverified rows keep the file date."""
    fixes = pd.DataFrame(
        {
            "event": ["cb_conf", "ism_mfg"],
            "file_date": ["2024-12-31", "2022-01-03"],
            "actual_date": ["2024-12-23", "2022-01-04"],
            "status": ["verified", "unverified"],
        }
    )
    fix = R.release_fix_map(fixes)
    ten = pd.DataFrame(
        {
            "event": ["cb_conf", "ism_mfg", "ism_svc"],
            "date": [date(2024, 12, 31), date(2022, 1, 3), date(2022, 1, 5)],
        }
    )
    out, log = R.apply_release_fixes(ten, fix)
    assert out["date"].tolist() == [date(2024, 12, 23), date(2022, 1, 3), date(2022, 1, 5)]
    assert log == [{"event": "cb_conf", "file_date": "2024-12-31", "actual_date": "2024-12-23"}]


def test_release_fix_on_the_committed_files() -> None:
    """Conference Board December 2024 is on 12-23 and ISM manufacturing January 2022 on 01-04."""
    on = R.raw_calendars(REPO_ROOT, END, R.Repairs(releases=True))
    off = R.raw_calendars(REPO_ROOT, END, R.Repairs())
    assert date(2024, 12, 23) in on["cb_conf"][0]
    assert date(2024, 12, 31) not in on["cb_conf"][0]
    assert date(2024, 12, 31) in off["cb_conf"][0]
    assert date(2022, 1, 4) in on["ism_mfg"][0]
    assert date(2022, 1, 3) not in on["ism_mfg"][0]
    assert len(on["cb_conf"][0]) == len(off["cb_conf"][0])


def test_hole_days_are_sessions_and_invalidate_windows() -> None:
    """A hole day counts in windows; events with an entry or exit mark on it are invalid."""
    zn = [d for d in _weekdays(date(2020, 1, 2), date(2020, 3, 31)) if d != date(2020, 2, 27)]
    zn = [d for d in zn if d != date(2020, 2, 28)]
    days = R.master_days(zn, holes=True)
    assert date(2020, 2, 27) in days
    assert date(2020, 2, 28) in days
    assert R.master_days(zn, holes=False) == sorted(zn)
    cal = R.make_calendar(days)
    n = cal.n
    hole = np.array([cal.pos[date(2020, 2, 27)], cal.pos[date(2020, 2, 28)]])
    has = np.ones(n, dtype=bool)
    has[hole] = False
    base = R.make_base(
        "ZN",
        r=np.ones(n),
        has_mark=has,
        side=np.zeros(n),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.zeros((n, 1), dtype=np.int64),
        pre=np.zeros((len(SLOTS.minutes), n)),
        post=np.zeros((len(SLOTS.minutes), n)),
    )
    me = R.month_end_sessions(cal)
    assert cal.days[me[1]] == date(2020, 2, 28)  # never re-dated to 02-26
    clock = R.Clock(name="month_end", d=me, slot=np.full(len(me), -1, dtype=np.int64))
    _, _, w4 = R.leg_stats(base, R.spans(clock, "W4", n, SLOTS))
    assert not w4[1]
    assert w4[0]
    d = np.array([cal.pos[date(2020, 3, 3)]], dtype=np.int64)
    c = R.Clock(name="x", d=d, slot=np.zeros(1, dtype=np.int64))
    sp = R.spans(c, "W1", n, SLOTS)
    assert cal.days[int(sp.a[0])] == date(2020, 2, 27)  # D-3 counts the hole days
    _, _, w1 = R.leg_stats(base, sp)
    assert not w1[0]
    b = R.blank_holes(base, np.array([0], dtype=np.int64))
    assert not b.has_mark[0]
    assert b.r[0] == 1.0


def test_held_changes_counts_slots() -> None:
    """Changed (year, clock) slots are listed; agreement share is over every slot."""
    a = {(2019, "nfp"): "nfp/W2/ZF", (2019, "cpi"): "cpi/W1/ZN"}
    b = {(2019, "nfp"): "nfp/W2/ZF", (2019, "cpi"): "cpi/W4/ZN", (2019, "ppi"): "ppi/W1/ZT"}
    out = R.held_changes(a, b, [2019])
    assert out["n_changed"] == 2
    assert out["slots"] == len(R.CLOCKS)
    assert {c["clock"] for c in out["changes"]} == {"cpi", "ppi"}


def test_results_record_step0_and_no_cost_parameter() -> None:
    """The written record reproduces the frozen figures and carries no cost parameter."""
    path = Path(__file__).resolve().parent / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    fz = res["arms"]["frozen"]
    assert fz["step0_reproduced"]
    assert fz["step0_reproduced_2025_2026"]
    for period, value in R.RECORDED.items():
        assert fz["periods"][period]["sharpe"] == value
    text = path.read_text()
    assert "order_cost" not in text
    assert "cost1" not in text
    assert res["seal"]["default_last_readable"] == "2024-12-31"
