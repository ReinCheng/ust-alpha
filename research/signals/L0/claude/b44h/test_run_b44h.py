"""Known-answer tests of the CLOCKWF-2 screen H (``run_b44h.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b44h -q``. Synthetic data and published
rules, except the tests marked ``localdata`` (calendar files and data on disk) and the last two,
which read the written ``results.json`` / ``trials.jsonl``. They fix: the added clocks' dates follow
rules or schedules fixed before any window opens (claims, blackout, FND, COT, first session; bill
auctions on their weekly cadence), the added windows end before the event (W0) or start after it
(W5), COT's W3 is undefined, the machine is the frozen one for CLOCKWF-1's lists, and any test year
after 2024 is refused.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load(HERE / "run_b44h.py", "run_b44h_test")
FROZEN = _load(HERE.parent / "b42_recon" / "clockwf1_frozen.py", "clockwf1_frozen_b44h_test")
SLOTS = H.Slots((510, 600, 780, 840, 930))


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> object:
    return H.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))


def test_claims_rule_thursday_or_wednesday_before_a_holiday() -> None:
    """Thursdays at 08:30; the Wednesday before when the Thursday is a federal holiday."""
    days = H.claims_dates(date(2019, 1, 1), date(2019, 12, 31))
    assert len(days) == 52
    assert {d.weekday() for d in days} <= {2, 3}
    assert date(2019, 7, 3) in days  # Independence Day on Thursday 2019-07-04
    assert date(2019, 7, 4) not in days
    assert date(2019, 11, 27) in days  # Thanksgiving
    assert date(2019, 11, 28) not in days
    assert date(2019, 3, 7) in days
    vet = H.claims_dates(date(2021, 11, 1), date(2021, 11, 30))
    assert date(2021, 11, 10) in vet  # Veterans Day
    assert date(2021, 11, 11) not in vet
    # a rule of the calendar alone: a later cut never changes earlier dates
    assert H.claims_dates(date(2019, 1, 1), date(2019, 6, 30)) == [
        d for d in days if d <= date(2019, 6, 30)
    ]


def test_blackout_rule_second_saturday_before_meeting() -> None:
    """Two-day meetings start the day before the statement; blackout = second Saturday before."""
    assert H.meeting_start(date(2024, 1, 31), "January 30-31") == date(2024, 1, 30)
    assert H.meeting_start(date(2017, 2, 1), "Jan/Feb 31-1 Meeting - 2017") == date(2017, 1, 31)
    assert H.meeting_start(date(2010, 3, 16), "March 16 Meeting - 2010") == date(2010, 3, 16)
    assert H.blackout_saturday(date(2024, 1, 30)) == date(2024, 1, 20)
    assert H.blackout_saturday(date(2018, 11, 7)) == date(2018, 10, 27)  # Wednesday start
    for start in (date(2024, 1, 30), date(2018, 11, 7), date(2010, 3, 16)):
        sat = H.blackout_saturday(start)
        assert sat.weekday() == 5
        assert 8 <= (start - sat).days <= 13
    # the untimed event is the first session after the Saturday (next Monday here)
    cal = _cal()
    raw = {c: ([], []) for c in (*H.CLOCKS_V1, *H.ADDED_CLOCKS) if c not in H.UNTIMED}
    untimed = {
        "fomc_blackout": ([date(2013, 1, 19)], True),
        "fnd": ([date(2013, 2, 28)], False),
    }
    clocks, _ = H.build_clocks(cal, raw, untimed, SLOTS)
    assert cal.days[int(clocks["fomc_blackout"].d[0])] == date(2013, 1, 21)
    assert cal.days[int(clocks["fnd"].d[0])] == date(2013, 2, 28)
    assert (clocks["fomc_blackout"].slot == -1).all()
    first = clocks["first_session"].d
    assert [cal.days[int(i)].day for i in first[:3]] == [4, 1, 1]


def test_fnd_and_cot_rules() -> None:
    """FND = last CBOT business day before the delivery month; COT moves after holiday weeks."""
    assert H.first_notice_day(2024, 3) == date(2024, 2, 29)
    assert H.first_notice_day(2021, 6) == date(2021, 5, 28)  # Memorial Day 2021-05-31
    for y in range(2011, 2025):
        for m in (3, 6, 9, 12):
            fnd = H.first_notice_day(y, m)
            assert fnd.month == m - 1
            assert fnd.weekday() < 5
    assert H.cot_release_date(date(2024, 3, 26)) == (date(2024, 3, 29), False)
    assert H.cot_release_date(date(2024, 11, 26)) == (date(2024, 12, 2), False)  # Thanksgiving


def test_added_windows_end_before_or_start_after_event_and_cot_w3() -> None:
    """W0 ends at mark D-3 (before the event), W5 starts at mark D+2; COT (15:30) has no W3."""
    cal = _cal()
    d = np.arange(10, cal.n - 6, 7, dtype=np.int64)
    for minute in (510, 840):
        clk = H.Clock(name="x", d=d, slot=np.full(len(d), SLOTS.index[minute], dtype=np.int64))
        event_t = d * H.DAY + minute
        w0 = H.spans(clk, "W0", cal.n, SLOTS)
        w5 = H.spans(clk, "W5", cal.n, SLOTS)
        assert (w0.entry_t == (d - 5) * H.DAY + H.MARK_MIN).all()
        assert (w0.exit_t == (d - 3) * H.DAY + H.MARK_MIN).all()
        assert (w0.exit_t < event_t).all()
        assert (w5.entry_t == (d + 2) * H.DAY + H.MARK_MIN).all()
        assert (w5.entry_t > event_t).all()
        assert (w5.exit_t == (d + 5) * H.DAY + H.MARK_MIN).all()
        for w in ("W0", "W1", "W2"):
            assert (H.spans(clk, w, cal.n, SLOTS).exit_t < event_t).all()
    cot = H.Clock(name="cot", d=d, slot=np.full(len(d), SLOTS.index[930], dtype=np.int64))
    assert H.spans(cot, "W3", cal.n, SLOTS) is None
    w2 = H.spans(cot, "W2", cal.n, SLOTS)
    assert (w2.exit_t == d * H.DAY + 929).all()
    untimed = H.Clock(name="u", d=d, slot=np.full(len(d), -1, dtype=np.int64))
    assert (H.spans(untimed, "W0", cal.n, SLOTS).exit_t < d * H.DAY).all()


def test_machine_is_frozen_for_clockwf1_lists() -> None:
    """CLOCKWF-1's lists are the frozen ones and its windows give identical spans."""
    assert H.LISTS_V1.clocks == FROZEN.CLOCKS
    assert H.LISTS_V1.windows == FROZEN.WINDOWS
    assert {k: H.INSTRUMENTS[k] for k in H.LISTS_V1.instruments} == FROZEN.INSTRUMENTS
    assert set(H.CLOCKS) == (set(FROZEN.CLOCKS) - H.REPLACED) | set(H.ADDED_CLOCKS)
    assert len(H.CLOCKS) == 33
    assert len(H.INSTRUMENTS) == 17
    cal = _cal()
    d = np.arange(10, cal.n - 6, 9, dtype=np.int64)
    for slot in (SLOTS.index[600], -1):
        mine = H.Clock(name="x", d=d, slot=np.full(len(d), slot, dtype=np.int64))
        theirs = FROZEN.Clock(name="x", d=d, slot=np.full(len(d), slot, dtype=np.int64))
        fslots = FROZEN.Slots(SLOTS.minutes)
        for w in FROZEN.WINDOWS:
            a, b = H.spans(mine, w, cal.n, SLOTS), FROZEN.spans(theirs, w, cal.n, fslots)
            assert (a is None) == (b is None)
            if a is not None:
                assert (a.entry_t == b.entry_t).all()
                assert (a.exit_t == b.exit_t).all()


def test_new_instruments_are_dv01_neutral_one_unit() -> None:
    """Flies 1:-2:1 and ZN/UB: signed DV01 sums to 0, absolute DV01 to one unit."""
    for inst in ("ZN/UB", "ZT/ZF/ZN", "ZF/ZN/ZB"):
        legs = H.INSTRUMENTS[inst]
        assert math.isclose(sum(f for _, f in legs), 0.0, abs_tol=1e-12)
        assert math.isclose(sum(abs(f) for _, f in legs), 1.0)
    assert [f for _, f in H.INSTRUMENTS["ZT/ZF/ZN"]] == [0.25, -0.5, 0.25]
    assert H.is_new_cell("month_end", "W1", "ZN/UB")
    assert H.is_new_cell("month_end", "W5", "ZN")
    assert H.is_new_cell("claims", "W1", "ZN")
    assert not H.is_new_cell("month_end", "W1", "ZN")
    assert H.is_new_cell("fomc_sep", "W2", "ZN")
    assert not H.is_new_strict("fomc_sep", "W2", "ZN")


def test_refuses_any_year_after_2024() -> None:
    """Test years after 2024 are refused; there is no post-pass flag; the seal is 2024-12-31."""
    with pytest.raises(ValueError, match="sealed"):
        H.make_config([2024, 2025])
    with pytest.raises(ValueError, match="sealed"):
        H.make_config([2026])
    with pytest.raises(SystemExit):
        H.main(["--post-pass-read"])
    cfg = H.make_config(None)
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == date(2024, 12, 31)
    with pytest.raises(H.SealError):
        H.guard("x", [date(2025, 1, 2)], cfg.data_end)


@pytest.mark.localdata
def test_added_calendars_cut_and_known_in_advance() -> None:
    """Added calendars are cut at the seal and their dates are fixed in advance.

    Dates of an earlier cut are a prefix of the later cut, and bill auctions keep their weekly
    cadence (dates known from the published schedule).
    """
    path = H.DATA_DIR / "cash" / "securities" / "auctions.parquet"
    if not path.exists():
        pytest.skip("auctions.parquet not available")
    full = H.raw_calendars(H.REPO_ROOT, date(2024, 12, 31))
    early = H.raw_calendars(H.REPO_ROOT, date(2018, 12, 31))
    for name in (*H.ADDED_CLOCKS,):
        if name in H.UNTIMED:
            continue
        a = [d for d in full[name][0] if d <= date(2018, 12, 31)]
        assert early[name][0] == a, name
        assert max(full[name][0]) <= date(2024, 12, 31)
    b1326 = full["bill_13_26"][0]
    first_of_week = [
        d
        for d in b1326
        if d.weekday() == 0 or (d.weekday() == 1 and d - timedelta(days=1) not in b1326)
    ]
    assert len(first_of_week) / len(b1326) > 0.99
    unt = H.raw_untimed(H.REPO_ROOT, date(2024, 12, 31))
    assert max(unt["fnd"][0]) <= date(2024, 12, 31)


def _results() -> dict[str, object]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    return json.loads(path.read_text())


def test_results_stay_inside_seal_and_reproduce_clockwf1() -> None:
    """The written run read nothing after 2024 and reproduces CLOCKWF-1's frozen book exactly."""
    res = _results()
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["config"]["test_years"][-1] <= 2024
    frozen = json.loads((HERE.parent / "b42_recon" / "clockwf1_frozen_results.json").read_text())
    mine = res["clockwf1_reproduction"]["primary_lag_auto"]
    assert mine["periods"] == frozen["primary_lag_auto"]["periods"]
    assert mine["years"] == frozen["primary_lag_auto"]["years"]


def test_trials_rows_are_finite_and_named() -> None:
    """trials.jsonl: the two candidate ids, both samples, status ok, finite values only."""
    path = HERE / "trials.jsonl"
    if not path.exists():
        pytest.skip("trials.jsonl not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    assert {r["candidate_id"] for r in rows} == {"CLOCKWF-2/H1/b44h", "CLOCKWF-2/NEW/b44h"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert all(r["run_id"] == "claude-r1-20261209" for r in rows)
    assert all(r["status"] == "ok" and math.isfinite(r["value"]) for r in rows)
