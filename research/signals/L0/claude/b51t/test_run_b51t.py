"""Known-answer tests of L0 batch-51 screen T (``run_b51t.py``: OPXCLK-1, CASHDAY-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b51t -q``. Synthetic calendars except the
``localdata`` tests of the written ``results.json`` and ``trials.jsonl``. Covered: the expiry date
(CME-published expiries rebuilt from a weekday calendar with exchange holidays removed, Good
Friday, a month ending on a Monday, the shifted-Friday placebo), the month-end drop of OPX windows,
the clock-list extension, the HAC difference t, split months, the CLOCKWF-1 reproduction and the
seal.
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


def _load() -> ModuleType:
    path = HERE / "run_b51t.py"
    spec = importlib.util.spec_from_file_location("l0b51t_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F
SLOTS = F.Slots((510, 600))

HOLIDAYS_2024 = {
    date(2024, 1, 1),
    date(2024, 1, 15),
    date(2024, 2, 19),
    date(2024, 3, 29),  # Good Friday
    date(2024, 5, 27),
    date(2024, 6, 19),
    date(2024, 7, 4),
    date(2024, 9, 2),
    date(2024, 11, 28),
    date(2024, 12, 25),
}


def _sessions(start: date, end: date, holidays: set[date]) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5 and d not in holidays:
            out.append(d)
        d += timedelta(days=1)
    return out


S2024 = _sessions(date(2024, 1, 2), date(2024, 12, 31), HOLIDAYS_2024)


@pytest.mark.parametrize(
    ("month", "expected"),
    [
        (2, date(2024, 2, 23)),  # LBD Thu 29th: four sessions after Fri 23rd
        (3, date(2024, 3, 22)),  # Good Friday 29th is not a session, LBD Thu 28th
        (5, date(2024, 5, 24)),  # Memorial Day 27th: four sessions after
        (8, date(2024, 8, 23)),  # month ends on a Friday: that Friday has none after
        (9, date(2024, 9, 20)),  # month ends on Monday 30th: Fri 27th has only one after
        (11, date(2024, 11, 22)),  # Thanksgiving 28th
        (12, date(2024, 12, 27)),  # exactly two after (30th, 31st)
    ],
)
def test_expiry_friday_known_answers(month: int, expected: date) -> None:
    """The rule rebuilds CME Treasury option expiries of 2024 from the business-day calendar."""
    assert R.expiry_friday(2024, month, S2024) == expected


def test_expiry_on_a_holiday_friday_moves_to_the_session_before() -> None:
    """Good Friday 2016-03-25 qualifies by rule but is not a session: expiry Thursday 24th."""
    s = _sessions(date(2016, 3, 1), date(2016, 4, 29), {date(2016, 3, 25)})
    assert R.expiry_friday(2016, 3, s) == date(2016, 3, 25)
    assert R.opx_dates(s) == [date(2016, 3, 24), date(2016, 4, 22)]
    s21 = _sessions(date(2021, 12, 1), date(2021, 12, 31), {date(2021, 12, 24)})
    assert R.opx_dates(s21) == [date(2021, 12, 23)]


def test_shifted_friday_placebo_dates() -> None:
    """Same rule one and two weeks earlier, session before when the day is not a session."""
    assert R.opx_dates(S2024, shift_days=0)[-2:] == [date(2024, 11, 22), date(2024, 12, 27)]
    assert R.opx_dates(S2024, shift_days=7)[-2:] == [date(2024, 11, 15), date(2024, 12, 20)]
    assert R.opx_dates(S2024, shift_days=14)[-2:] == [date(2024, 11, 8), date(2024, 12, 13)]
    # 2024-03-22 minus 7 days is 03-15 (a session); one month with a holiday Friday shifted:
    s = _sessions(date(2016, 3, 1), date(2016, 4, 29), {date(2016, 3, 18)})
    assert R.opx_dates(s, shift_days=7)[0] == date(2016, 3, 17)
    assert len(R.opx_dates(S2024)) == 12


def test_month_end_drop_of_opx_windows() -> None:
    """W2 is dropped when D = ME-2 (it ends after ME-3); W1 (ends D-1 = ME-3) is kept."""
    cal = F.make_calendar(S2024)
    days = R.opx_dates(S2024)
    clock = R.clock_of(R.OPX, cal, days)
    me_idx = R.month_end_index(cal)
    pos = me_idx[clock.d] - clock.d
    w1 = R.opx_valid(F.spans(clock, "W1", cal.n, SLOTS), me_idx)
    w2 = R.opx_valid(F.spans(clock, "W2", cal.n, SLOTS), me_idx)
    assert (w2 == (pos >= R.ME_GAP)).all()
    assert w1.all()
    dec = days.index(date(2024, 12, 27))
    assert pos[dec] == 2
    assert not w2[dec]
    assert w1[dec]
    nov = days.index(date(2024, 11, 22))
    assert w2[nov]  # 25, 26, 27, 29 Nov: four sessions before month-end


def test_clock_list_extension_is_temporary() -> None:
    """The 22-clock list is set only inside the context and restored afterwards."""
    before = F.CLOCKS
    assert len(before) == 21
    with R.clock_list(R.CLOCKS22):
        assert F.CLOCKS[-1] == R.OPX
        assert len(F.CLOCKS) == 22
    assert before == F.CLOCKS


def test_selection_holds_an_opx_cell_only_under_the_extended_list() -> None:
    """The frozen select_year drops a clock missing from CLOCKS; the extension makes it eligible."""
    days = _sessions(date(2010, 1, 4), date(2014, 12, 31), set())
    cal = F.make_calendar(days)
    d = np.arange(10, cal.n - 5, 20, dtype=np.int64)
    sp = F.spans(F.Clock(name=R.OPX, d=d, slot=np.full(len(d), -1)), "W1", cal.n, SLOTS)
    gross = 3.0 + 0.5 * np.random.default_rng(0).standard_normal(len(d))
    cell = F.Cell(
        clock=R.OPX,
        window="W1",
        instrument="ZN",
        sp=sp,
        gross=gross,
        cost=np.full(len(d), 0.1),
        valid=sp.ok.copy(),
    )
    assert F.select_year([cell], cal, 2014, "auto") == []
    with R.clock_list(R.CLOCKS22):
        held = F.select_year([cell], cal, 2014, "auto")
    assert [h.cell.clock for h in held] == [R.OPX]


def test_hac_difference_matches_hc0_at_lag_zero() -> None:
    """With lag 0 the NW t of the dummy equals the HC0 closed form."""
    rng = np.random.default_rng(3)
    y = rng.standard_normal(60) + 0.4
    split = np.zeros(60, dtype=bool)
    split[::3] = True
    res = R.hac_diff(y, split, lag=0)
    a, b = y[split], y[~split]
    diff = a.mean() - b.mean()
    var = ((a - a.mean()) ** 2).sum() / len(a) ** 2 + ((b - b.mean()) ** 2).sum() / len(b) ** 2
    assert res["diff"] == pytest.approx(diff)
    assert res["nw_t"] == pytest.approx(diff / math.sqrt(var))
    assert res["n_split"] == 20
    assert math.isnan(R.hac_diff(y, np.zeros(60, dtype=bool))["nw_t"])


def test_split_months() -> None:
    """A month whose last calendar day is not a session is a split month."""
    cal = F.make_calendar(S2024)
    idx = np.array([cal.pos[date(2024, 7, 31)], cal.pos[date(2024, 8, 30)]], dtype=np.int64)
    assert R.split_month_flags(cal, idx).tolist() == [False, True]  # Aug 31 is a Saturday


def test_refuses_years_after_2024_before_reading() -> None:
    """Years after 2024 are refused before any input is read; the frozen guard raises."""
    with pytest.raises(ValueError, match="sealed"):
        R.check_years((2024, 2025))
    with pytest.raises(ValueError, match="sealed"):
        R.main(["--test-years", "2025", "--placebo", "0"])
    assert not F.LOADED
    with pytest.raises(ValueError, match="start in 2013"):
        R.check_years((2012,))
    with pytest.raises(F.SealError):
        F.guard("x", [date(2024, 12, 31), date(2025, 1, 2)], date(2024, 12, 31))
    with pytest.raises(ValueError, match="seal breached"):
        R.assert_sealed({"x": "2025-01-02"})
    assert hashlib_prefix() == R.FROZEN_SHA_PREFIX


def hashlib_prefix() -> str:
    """First 8 hex digits of the frozen machine's sha256."""
    return F.code_hash()[:8]


def _results() -> dict:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results not written yet")
    return json.loads(path.read_text())


@pytest.mark.localdata
def test_written_results_reproduce_clockwf1_and_stay_sealed() -> None:
    """CLOCKWF-1 reproduced to 4 decimals; every input cut at 2024-12-31; no local path written."""
    res = _results()
    full = res["clockwf1_reproduction"]["books"]["full"]
    for p, v in R.REPRO.items():
        assert full[p]["sharpe"] == pytest.approx(v, abs=5e-5)
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["frozen_machine_sha256"].startswith(R.FROZEN_SHA_PREFIX)
    assert res["opxclk1"]["cells_defined"] == 972 + 24
    home = chr(47) + "Us" + "ers"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b51t.py"):
        assert home not in (HERE / name).read_text()


@pytest.mark.localdata
def test_trials_rows() -> None:
    """Trial ids, run id, samples, status and finite values."""
    path = HERE / "trials.jsonl"
    if not path.exists():
        pytest.skip("trials not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert {r["candidate_id"] for r in rows} == {R.CANDIDATE_OPX, R.CANDIDATE_CASH}
    assert {r["run_id"] for r in rows} == {"claude-r1-20261210"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert all(r["status"] == "ok" and math.isfinite(r["value"]) for r in rows)
