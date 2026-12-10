"""Known-answer tests of screen S of L0 batch 51 (``run_b51s.py``: OPXCLK-1 and CASHDAY-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b51s -q``. Synthetic data only, except the
last two tests, which read the written ``results.json`` and ``trials.jsonl``. The tests fix: the
frozen machine is imported only at its frozen hash; any test year after 2024 is refused and the
guard raises on a 2025 row; the expiry date by the card's rule on known months (CME expiries of
2023-2024 and two non-session Fridays); the OPX windows and the month-end-minus-3 drop; the shifted
Friday; the 22-clock machine equals the frozen one when the OPX clock is empty and can hold an OPX
cell; the clock list is restored; the split-month definition and the difference t; the written
reproduction and seal.
"""

import importlib.util
import inspect
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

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


S = _load(HERE / "run_b51s.py", "run_b51s_test")
F = S.F
SLOTS = F.Slots((510, 600, 780, 840))

# Exchange holidays used by the synthetic calendars (no 15:00 mark on these days).
HOLIDAYS = {
    date(2016, 3, 25),  # Good Friday
    date(2023, 11, 23),  # Thanksgiving
    date(2024, 1, 1),
    date(2024, 1, 15),
    date(2024, 2, 19),
    date(2024, 3, 29),  # Good Friday
    date(2024, 5, 27),  # Memorial Day
    date(2024, 6, 19),
    date(2024, 7, 4),
    date(2024, 9, 2),
    date(2024, 11, 28),  # Thanksgiving
    date(2024, 12, 25),
}


def _weekdays(start: date, end: date, skip: set[date] = frozenset()) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5 and d not in skip:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal(start: date = date(2010, 1, 4), end: date = date(2014, 12, 31)) -> Any:
    return F.make_calendar(_weekdays(start, end, HOLIDAYS))


def _bases(n: int, seed: int = 7, bump: dict[int, float] | None = None) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    out: dict[str, Any] = {}
    for i, b in enumerate(F.BASES):
        r = rng.normal(0.0, 1.0 + 0.2 * i, n)
        if bump and b == "ZN":
            for j, v in bump.items():
                r[j] += v
        out[b] = F.make_base(
            b,
            r=r,
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.05),
            roll_unit=np.zeros(n),
            into=np.zeros((n, 1), dtype=np.int64),
            after=np.zeros((n, 1), dtype=np.int64),
            pre=rng.normal(0.0, 0.5, (len(SLOTS.minutes), n)),
            post=rng.normal(0.0, 0.5, (len(SLOTS.minutes), n)),
        )
    return out


def _clocks21(cal: Any) -> dict[str, Any]:
    empty = np.zeros(0, dtype=np.int64)
    out = {c: F.Clock(name=c, d=empty, slot=empty) for c in F.CLOCKS}
    d1 = F.month_end_sessions(cal)
    d2 = np.arange(12, cal.n - 5, 7, dtype=np.int64)
    out["month_end"] = F.Clock(name="month_end", d=d1, slot=np.full(len(d1), -1, dtype=np.int64))
    out["nfp"] = F.Clock(name="nfp", d=d2, slot=np.full(len(d2), SLOTS.index[510], dtype=np.int64))
    return out


# ------------------------------------------------------------------ frozen machine and seal


def test_frozen_machine_loaded_only_at_its_hash(tmp_path: Path) -> None:
    """The frozen file is checked against the batch's hash; a changed copy is refused."""
    assert S.FROZEN_SHA256.startswith("8a0b623d")
    copy = tmp_path / "clockwf1_frozen.py"
    copy.write_bytes(S.FROZEN_PATH.read_bytes() + b"\n# edited\n")
    with pytest.raises(ValueError, match="not the frozen"):
        S.load_frozen(copy)


def test_years_after_2024_refused_and_no_post_pass_flag() -> None:
    """Default 2013-2024 read through 2024-12-31; 2025 or later refused before any read."""
    cfg = S.make_config()
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == date(2024, 12, 31)
    assert not cfg.post_pass
    for years in ([2025], [2024, 2025], [2026]):
        with pytest.raises(ValueError, match="sealed"):
            S.make_config(years)
    assert "post_pass" not in inspect.signature(S.make_config).parameters
    with pytest.raises(SystemExit):
        S.main(["--post-pass-read"])


def test_guard_refuses_a_2025_row() -> None:
    """The frozen guard raises on any row dated 2025-01-01 or later."""
    end = date(2024, 12, 31)
    F.guard("b51s_test_ok", [date(2024, 12, 31)], end)
    with pytest.raises(F.SealError):
        F.guard("b51s_test_late", [date(2024, 6, 3), date(2025, 1, 1)], end)


# ------------------------------------------------------------------ the expiry rule


KNOWN_EXPIRY = {
    # CME Treasury options standard expiries (last Friday >= 2 business days before the last
    # business day of the month)
    (2023, 11): date(2023, 11, 24),  # Thanksgiving week; Nov 30 is a Thursday
    (2024, 2): date(2024, 2, 23),
    (2024, 3): date(2024, 3, 22),  # Good Friday Mar 29 is not a session
    (2024, 4): date(2024, 4, 26),  # month ends Tuesday: exactly two sessions after
    (2024, 5): date(2024, 5, 24),  # month ends Friday
    (2024, 8): date(2024, 8, 23),
    (2024, 9): date(2024, 9, 20),  # month ends Monday: Sep 27 has one session after it
    (2024, 11): date(2024, 11, 22),  # month ends Saturday; last session Fri Nov 29
    (2016, 3): date(2016, 3, 24),  # Friday Mar 25 (Good Friday) is no session: Thursday before
}


def test_expiry_known_answers() -> None:
    """The S3 rule gives the known expiry session for each month."""
    cal = F.make_calendar(
        _weekdays(date(2016, 1, 4), date(2016, 12, 30), HOLIDAYS)
        + _weekdays(date(2023, 1, 3), date(2024, 12, 31), HOLIDAYS)
    )
    got = {(cal.days[i].year, cal.days[i].month): cal.days[i] for i in S.opx_sessions(cal)}
    for ym, want in KNOWN_EXPIRY.items():
        assert got[ym] == want, ym
    assert len(got) == len({(d.year, d.month) for d in cal.days})  # one event a month


def test_expiry_moves_back_when_the_friday_has_no_mark() -> None:
    """A Friday without a 15:00 mark (early close) moves the event to the session before."""
    days = _weekdays(
        date(2023, 11, 1), date(2023, 11, 30), {date(2023, 11, 23), date(2023, 11, 24)}
    )
    cal = F.make_calendar(days)
    (i,) = S.opx_sessions(cal)
    assert cal.days[i] == date(2023, 11, 22)


def test_shifted_friday_is_one_and_two_weeks_earlier() -> None:
    """The shifted-Friday placebo moves the S3 Friday back by 7 and 14 calendar days."""
    cal = F.make_calendar(_weekdays(date(2024, 1, 2), date(2024, 12, 31), HOLIDAYS))
    by = {k: [cal.days[i] for i in S.opx_sessions(cal, k)] for k in (0, 7, 14)}
    feb = {k: next(d for d in v if d.month == 2) for k, v in by.items()}
    assert feb == {0: date(2024, 2, 23), 7: date(2024, 2, 16), 14: date(2024, 2, 9)}
    mar = {k: next(d for d in v if d.month == 3) for k, v in by.items()}
    assert mar[7] == date(2024, 3, 15)


# ------------------------------------------------------------------ OPX windows and the machine


def test_opx_windows_and_drop_after_month_end_minus_3() -> None:
    """Only W1/W2; W2 is dropped when D = ME - 2; W1 then ends at ME - 3 and stays."""
    cal = _cal()
    clock = S.opx_clock(cal)
    bases = _bases(cal.n)
    cells = S.build_cells22({"opx": clock}, bases, cal, SLOTS)
    assert {c.window for c in cells} == {"W1", "W2"}
    assert len(cells) == 2 * len(F.INSTRUMENTS)
    me_of = S.month_end_of(cal)
    gap = me_of[clock.d] - clock.d
    assert gap.min() >= 2
    for c in cells:
        assert (c.sp.b[c.valid] <= me_of[c.sp.d[c.valid]] - 3).all()
        if c.window == "W2":
            assert not c.valid[gap == 2].any()
            assert c.valid[gap > 2].all()
        else:
            assert c.valid.all()
    w1 = next(c for c in cells if c.window == "W1")
    assert (w1.sp.a == clock.d - 3).all()
    assert (w1.sp.b == clock.d - 1).all()


def test_22_clock_machine_equals_frozen_with_an_empty_opx_clock() -> None:
    """With no OPX events, the 22-clock run is the frozen 21-clock run to the last bit."""
    cal = _cal()
    bases = _bases(cal.n, bump=dict.fromkeys(F.month_end_sessions(cal).tolist(), 3.0))
    c21 = _clocks21(cal)
    empty = np.zeros(0, dtype=np.int64)
    c22 = {**c21, "opx": F.Clock(name="opx", d=empty, slot=empty)}
    years = (2013, 2014)
    a = F.run_machine(c21, bases, cal, slots=SLOTS, years=years, lag="auto", footprints=())
    b = S.run22(c22, bases, cal, slots=SLOTS, years=years, footprints=())
    assert any(a.held[y] for y in years)
    for book in F.BOOKS:
        np.testing.assert_array_equal(a.net[book], b.net[book])
    assert not b.opx_net.any()
    assert S.CLOCKS22[:-1] == F.CLOCKS  # the frozen list is restored


def test_22_clock_machine_can_hold_an_opx_cell() -> None:
    """A strong expiry-day move makes the machine hold an OPX cell; its sub-book is that cell."""
    cal = _cal()
    opx = S.opx_clock(cal)
    bases = _bases(cal.n, bump=dict.fromkeys(opx.d.tolist(), 4.0))
    c22 = {**_clocks21(cal), "opx": opx}
    run = S.run22(c22, bases, cal, slots=SLOTS, years=(2014,), footprints=())
    held = [h for h in run.held[2014] if h.cell.clock == "opx"]
    assert len(held) == 1
    assert held[0].cell.window == "W2"
    assert "ZN" in held[0].cell.instrument
    assert S.period_sum(run.opx_net, cal, [2014]) > 0
    with pytest.raises(ValueError, match="22-clock"):
        S.run22(_clocks21(cal), bases, cal, slots=SLOTS, years=(2014,), footprints=())


def test_placebo_p90_and_rank() -> None:
    """p90 of two values is linear; ranks count ties half."""
    assert S.p90([1.0, 3.0]) == pytest.approx(2.8)
    assert S.pct_rank([0.0, 0.0, 1.0, 2.0], 0.0) == 25.0
    assert S.pct_rank([0.0, 1.0], 5.0) == 100.0


# ------------------------------------------------------------------ CASHDAY-1


def test_split_months() -> None:
    """A month is split when its last calendar day has no session."""
    cal = F.make_calendar(_weekdays(date(2024, 1, 2), date(2024, 12, 31), HOLIDAYS))
    split = {divmod(c, 12)[1] + 1 for c in S.split_months(cal)}
    # 2024 month ends: Mar 31 Sun, Jun 30 Sun, Aug 31 Sat, Nov 30 Sat; all others weekdays
    assert split == {3, 6, 8, 11}


def test_difference_t_known_answer() -> None:
    """The dummy regression gives the split - normal mean difference and a large t for a shift."""
    rng = np.random.default_rng(3)
    split = np.arange(120) % 3 == 0
    y = rng.normal(0.0, 1.0, 120) + 2.0 * split
    out = S.nw_diff(y, split)
    assert out["diff_bp"] == pytest.approx(y[split].mean() - y[~split].mean(), abs=1e-4)
    assert out["diff_nw_t"] > 5
    assert out["n_split"] == 40
    assert out["n_normal"] == 80


# ------------------------------------------------------------------ written outputs


def _results() -> dict[str, Any]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    out: dict[str, Any] = json.loads(path.read_text())
    return out


def test_written_reproduction_of_clockwf1() -> None:
    """The run reproduced CLOCKWF-1 exactly before extending the clock list."""
    res = _results()
    base = res["baseline_clockwf1"]["periods"]
    assert base["2013-2018"]["sharpe"] == 0.5792
    assert base["2019-2024"]["sharpe"] == 1.0405
    assert res["data"]["cells_defined_21"] == 972
    assert res["data"]["cells_defined_22"] == 996
    assert res["opxclk1"]["opx_windows_overlapping_month_end"] == 0


def test_written_results_stay_before_the_seal() -> None:
    """results.json: inputs cut at 2024-12-31, test years <= 2024; trials rows well formed."""
    res = _results()
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["config"]["post_pass_read"] is False
    assert max(res["config"]["test_years"]) <= 2024
    assert res["frozen_machine"]["sha256"] == S.FROZEN_SHA256
    home = str(Path.home())
    for name in ("results.json", "trials.jsonl", "REPORT.md"):
        assert home not in (HERE / name).read_text()
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["candidate_id"] for r in rows} == {"OPXCLK-1/H1/b51s", "CASHDAY-1/R1/b51s"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert r["run_id"] == "claude-r0-20261210"
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
