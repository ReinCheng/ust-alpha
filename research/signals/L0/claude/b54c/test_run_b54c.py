"""Known-answer tests of build C of L0 batch 54 (``run_b54c.py``: ECBCLK-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b54c -q``. Synthetic data except one
``localdata`` test (the frozen 21-clock reproduction on the extended slots, skipped without the
data) and the tests that read the written ``results.json`` and ``trials.jsonl``. The tests fix: the
frozen machine is imported only at its frozen hash; the ECB release minute in New York from tz
rules, including the US-EU DST-gap weeks; W2's price is strictly before the release minute and
W3's first price is after it (the frozen SQL on a synthetic minute-bar file); only W2/W3 cells are
added; the 22-clock machine equals the frozen one with an empty ECB clock and can hold an ECB
cell; the shifted-Thursday placebo; no input or return on or after 2025-01-01.
"""

import importlib.util
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial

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


S = _load(HERE / "run_b54c.py", "run_b54c_test")
F = S.F
SLOTS = F.Slots((465, 495, 510, 525, 555, 600, 780, 840))
SEAL = date(2024, 12, 31)
HOLIDAYS = {date(2013, 7, 4), date(2013, 11, 28), date(2013, 12, 25), date(2014, 1, 1)}


def _weekdays(start: date, end: date, skip: set[date] = frozenset()) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5 and d not in skip:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal(start: date = date(2010, 1, 4), end: date = date(2014, 12, 31)) -> Any:
    return F.make_calendar(_weekdays(start, end, HOLIDAYS))


def _bases(n: int, seed: int = 7, post_bump: dict[int, float] | None = None) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    out: dict[str, Any] = {}
    for i, b in enumerate(F.BASES):
        post = rng.normal(0.0, 0.5, (len(SLOTS.minutes), n))
        if post_bump and b in {"ZN", "ZB"}:
            for j, v in post_bump.items():
                post[SLOTS.index[465], j] += v
        out[b] = F.make_base(
            b,
            r=rng.normal(0.0, 1.0 + 0.2 * i, n),
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.05),
            roll_unit=np.zeros(n),
            into=np.zeros((n, 1), dtype=np.int64),
            after=np.zeros((n, 1), dtype=np.int64),
            pre=rng.normal(0.0, 0.5, (len(SLOTS.minutes), n)),
            post=post,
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


def _thursdays(cal: Any, every: int = 4) -> list[date]:
    return [d for d in cal.days if d.weekday() == 3][::every]


# ------------------------------------------------------------------ frozen machine and seal


def test_frozen_machine_loaded_only_at_its_hash(tmp_path: Path) -> None:
    """The frozen file is checked against its hash; a changed copy is refused."""
    assert S.FROZEN_SHA256.startswith("8a0b623d")
    copy = tmp_path / "clockwf1_frozen.py"
    copy.write_bytes(S.FROZEN_PATH.read_bytes() + b"\n# edited\n")
    with pytest.raises(ValueError, match="not the frozen"):
        S.load_frozen(copy)


def test_no_year_or_row_on_or_after_2025() -> None:
    """Default 2013-2024 read through 2024-12-31; 2025+ refused before any read; guard raises."""
    cfg = S.make_config()
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == SEAL
    assert not cfg.post_pass
    for years in ([2025], [2024, 2025], [2026]):
        with pytest.raises(ValueError, match="sealed"):
            S.make_config(years)
    with pytest.raises(SystemExit):
        S.main(["--post-pass-read"])
    F.guard("b54c_test_ok", [SEAL], SEAL)
    with pytest.raises(F.SealError):
        F.guard("b54c_test_late", [date(2024, 6, 3), date(2025, 1, 1)], SEAL)


def test_ecb_calendar_is_cut_at_the_seal() -> None:
    """The real ECB file read through the seal holds no 2025-2026 row (it has them on disk)."""
    ecb = S.ecb_calendar(F.REPO_ROOT, SEAL)
    assert max(ecb.days) <= SEAL
    assert max(ecb.all_dates) <= SEAL
    assert date(2024, 12, 12) in ecb.days
    assert date(2020, 3, 18) not in ecb.days  # unscheduled
    assert date(2020, 3, 18) in ecb.all_dates


# ------------------------------------------------------------------ release minute (tz rules)


@pytest.mark.parametrize(
    ("utc", "minute"),
    [
        ("2013-01-10T12:45:00+00:00", 465),  # winter: CET / EST, 07:45
        ("2013-04-04T11:45:00+00:00", 465),  # summer: CEST / EDT, 07:45
        ("2010-11-04T12:45:00+00:00", 525),  # autumn gap week: CET / EDT, 08:45
        ("2020-03-12T12:45:00+00:00", 525),  # spring gap week: CET / EDT, 08:45
        ("2020-10-29T12:45:00+00:00", 525),  # autumn gap week
        ("2022-07-21T12:15:00+00:00", 495),  # 14:15 CEST from July 2022: 08:15 EDT
        ("2022-12-15T13:15:00+00:00", 495),  # 14:15 CET: 08:15 EST
        ("2023-03-16T13:15:00+00:00", 555),  # spring gap week after the change: 09:15 EDT
    ],
)
def test_ny_minute_known_answers(utc: str, minute: int) -> None:
    """UTC release times convert to the New York minute with the tz rules of each date."""
    assert S.ny_minute(utc) == minute


def test_berlin_wall_clock_and_gap_weeks() -> None:
    """13:45 / 14:15 Frankfurt equal the file's UTC; gap weeks are exactly the 08:45/09:15 ones."""
    assert S.berlin_to_utc(date(2020, 3, 12), "13:45") == datetime(
        2020, 3, 12, 12, 45, tzinfo=ZoneInfo("UTC")
    )
    assert S.berlin_to_utc(date(2020, 3, 26), "13:45").hour == 12  # still CET (EU change Mar 29)
    assert S.gap_week(date(2020, 3, 12))
    assert S.gap_week(date(2020, 10, 29))
    assert not S.gap_week(date(2020, 3, 5))
    assert not S.gap_week(date(2020, 4, 30))
    ecb = S.ecb_calendar(F.REPO_ROOT, SEAL)
    assert set(ecb.minutes) == {465, 495, 525, 555}
    for d, m in zip(ecb.days, ecb.minutes, strict=True):
        assert S.gap_week(d) == (m in {525, 555}), d
        assert m in ({495, 555} if d >= date(2022, 7, 21) else {465, 525}), d
    gaps = [d for d, m in zip(ecb.days, ecb.minutes, strict=True) if m in {525, 555}]
    assert gaps == [
        date(2010, 11, 4),
        date(2011, 11, 3),
        date(2020, 3, 12),
        date(2020, 10, 29),
        date(2023, 3, 16),
    ]


def test_ecb_calendar_refuses_a_wrong_utc_and_drops_unscheduled(tmp_path: Path) -> None:
    """A UTC time that disagrees with the Berlin wall clock stops the build."""
    path = tmp_path / S.ECB_CSV
    path.parent.mkdir(parents=True)
    head = "date,release_time_local,tz,release_time_utc,scheduled\n"
    good = "2020-03-12,13:45,Europe/Berlin,2020-03-12T12:45:00+00:00,1\n"
    unsched = "2020-03-18,,Europe/Berlin,,0\n"
    path.write_text("# comment\n" + head + good + unsched)
    ecb = S.ecb_calendar(tmp_path, SEAL)
    assert ecb.days == (date(2020, 3, 12),)
    assert ecb.minutes == (525,)
    assert ecb.all_dates == {date(2020, 3, 12), date(2020, 3, 18)}
    path.write_text(head + good.replace("12:45:00", "11:45:00"))
    with pytest.raises(ValueError, match="Europe/Berlin"):
        S.ecb_calendar(tmp_path, SEAL)


# ------------------------------------------------------------------ W2 / W3 prices


def _bars(tmp_path: Path, day: date, start_et: str, end_et: str) -> Path:
    """One instrument's minute bars on ``day`` (ts = bar start; close = minute of day)."""
    ny = ZoneInfo("America/New_York")
    t0 = datetime.fromisoformat(f"{day.isoformat()}T{start_et}").replace(tzinfo=ny)
    t1 = datetime.fromisoformat(f"{day.isoformat()}T{end_et}").replace(tzinfo=ny)
    ts = pd.date_range(t0, t1, freq="1min").tz_convert("UTC")
    local = ts.tz_convert(ny)
    df = pd.DataFrame(
        {
            "session_date": pd.to_datetime([day] * len(ts)),
            "instrument_id": np.full(len(ts), 7, dtype=np.int64),
            "ts": ts,
            "close": (local.hour * 60 + local.minute).to_numpy(dtype=float),
        }
    )
    root = tmp_path / "root=ZN"
    part = root / f"year={day.year}"
    part.mkdir(parents=True, exist_ok=True)
    df.to_parquet(part / f"{day.isoformat()}.parquet", index=False)
    return root


@pytest.mark.parametrize(
    ("day", "utc"),
    [
        (date(2019, 1, 24), "2019-01-24T12:45:00+00:00"),  # 07:45 ET
        (date(2020, 3, 12), "2020-03-12T12:45:00+00:00"),  # gap week: 08:45 ET
        (date(2023, 3, 16), "2023-03-16T13:15:00+00:00"),  # gap week: 09:15 ET
    ],
)
def test_w2_price_strictly_before_release_and_w3_after(tmp_path: Path, day: date, utc: str) -> None:
    """Frozen SQL: W2 exit = close of the bar starting T-2 (ends at T-1); W3 entry = bar at T."""
    t = S.ny_minute(utc)
    root = _bars(tmp_path, day, "05:00", "11:00")
    out = F.slot_prices(root, "ts", F.Slots((t,)), SEAL)
    (row,) = out.to_dict("records")
    assert row["slot"] == t
    assert row["pre_px"] == t - 2  # the bar [T-2, T-1): its close is known before T
    assert row["pre_px"] < t - 1  # never the bar [T-1, T) that closes at the release minute
    assert row["post_px"] == t  # the bar [T, T+1): first price after the release minute


def test_w2_w3_spans_and_only_24_new_cells() -> None:
    """The ECB clock gets W2 and W3 only; W2 exits at T-1 and W3 enters at T+1 (time codes)."""
    cal = _cal()
    days = _thursdays(cal)
    clock = S.ecb_clock(cal, days, [465] * len(days), SLOTS)
    assert clock.timed
    cells = S.build_cells22({S.ECB: clock}, _bases(cal.n), cal, SLOTS)
    assert {c.window for c in cells} == {"W2", "W3"}
    assert len(cells) == 24
    w2 = next(c for c in cells if c.window == "W2")
    w3 = next(c for c in cells if c.window == "W3")
    assert (w2.sp.a == clock.d - 1).all()
    assert (w2.sp.exit_t == clock.d * F.DAY + 465 - 1).all()
    assert (w3.sp.entry_t == clock.d * F.DAY + 465 + 1).all()
    assert (w3.sp.exit_t == clock.d * F.DAY + F.MARK_MIN).all()


# ------------------------------------------------------------------ the 22-clock machine


def test_22_clock_machine_equals_frozen_with_an_empty_ecb_clock() -> None:
    """With no ECB events the 22-clock run is the frozen 21-clock run to the last bit."""
    cal = _cal()
    bases = _bases(cal.n)
    for b in bases.values():
        b.r[F.month_end_sessions(cal)] += 3.0
        b.cum_r[:] = np.cumsum(np.nan_to_num(b.r))
    c21 = _clocks21(cal)
    empty = np.zeros(0, dtype=np.int64)
    c22 = {**c21, S.ECB: F.Clock(name=S.ECB, d=empty, slot=empty)}
    years = (2013, 2014)
    a = F.run_machine(c21, bases, cal, slots=SLOTS, years=years, lag="auto", footprints=())
    b = S.run22(c22, bases, cal, slots=SLOTS, years=years, footprints=())
    assert any(a.held[y] for y in years)
    for book in F.BOOKS:
        np.testing.assert_array_equal(a.net[book], b.net[book])
    assert not b.ecb_net.any()
    assert S.CLOCKS22[:-1] == F.CLOCKS  # the frozen list is restored
    with pytest.raises(ValueError, match="22-clock"):
        S.run22(c21, bases, cal, slots=SLOTS, years=years, footprints=())


def test_22_clock_machine_can_hold_an_ecb_cell() -> None:
    """A strong post-release drift makes the machine hold an ECB W3 cell; its sub-book earns."""
    cal = _cal()
    days = _thursdays(cal, every=3)
    clock = S.ecb_clock(cal, days, [465] * len(days), SLOTS)
    bases = _bases(cal.n, post_bump=dict.fromkeys(clock.d.tolist(), 3.0))
    run = S.run22(
        {**_clocks21(cal), S.ECB: clock}, bases, cal, slots=SLOTS, years=(2014,), footprints=()
    )
    held = [h for h in run.held[2014] if h.cell.clock == S.ECB]
    assert len(held) == 1
    assert held[0].cell.window == "W3"
    assert held[0].sign == 1
    assert S.period_sum(run.ecb_net, cal, [2014]) > 0
    tr = S.ecb_training(S.build_cells22({S.ECB: clock}, bases, cal, SLOTS), cal, (2014,))
    assert tr["2014"]["cells_eligible"] >= 1
    assert tr["2014"]["best"]["train_t"] >= F.T_MIN


def test_shifted_thursday_placebo() -> None:
    """+7 / +14 days, same weekday and minute; dropped off-session and in ECB weeks."""
    cal = _cal(date(2013, 1, 1), date(2013, 12, 31))
    ecb = S.EcbCalendar(
        days=(date(2013, 6, 27), date(2013, 11, 14), date(2013, 11, 21)),
        minutes=(465, 525, 465),
        all_dates=frozenset({date(2013, 6, 27), date(2013, 11, 14), date(2013, 11, 21)}),
    )
    d7, m7, drop7 = S.shifted_events(cal, ecb, 7)
    # Jun 27 + 7 = Jul 4 (holiday); Nov 14 + 7 = Nov 21 (an ECB week); Nov 21 + 7 = Thanksgiving
    assert (d7, m7, drop7) == ([], [], 3)
    d14, m14, drop14 = S.shifted_events(cal, ecb, 14)
    assert d14 == [date(2013, 7, 11), date(2013, 12, 5)]
    assert m14 == [465, 465]
    assert drop14 == 1  # Nov 14 + 14 = Nov 28 (Thanksgiving)
    assert all(d.weekday() == 3 for d in d14)


def test_placebo_p90_and_rank() -> None:
    """p90 of two values is linear; ranks count ties half."""
    assert S.p90([1.0, 3.0]) == pytest.approx(2.8)
    assert S.pct_rank([0.0, 0.0, 1.0, 2.0], 0.0) == 25.0
    assert S.pct_rank([0.0, 1.0], 5.0) == 100.0


# ------------------------------------------------------------------ reproduction on the real data


@pytest.mark.localdata
def test_frozen_clockwf1_reproduced_without_the_ecb_clock() -> None:
    """Frozen 21-clock run on the extended slots: 0.5792 / 1.0405 (NW t 1.5949 / 2.7499)."""
    if not (F.DATA_DIR / "panels" / "rates_1m").exists():
        pytest.skip("local data absent")
    inp = S.load_inputs22(S.make_config())
    assert set(inp.slots.minutes) - set(inp.frozen_minutes) == {465, 495, 525, 555}
    assert max(F.LOADED.values()) <= SEAL.isoformat()
    stats = S.reproduce_clockwf1(inp, tuple(range(2013, 2025)))
    assert stats["2013-2018"]["sharpe"] == 0.5792
    assert stats["2019-2024"]["sharpe"] == 1.0405
    assert stats["2013-2018"]["nw_t_lag10"] == 1.5949
    assert stats["2019-2024"]["nw_t_lag10"] == 2.7499
    assert set(inp.clocks) == set(F.CLOCKS)
    assert max(inp.cal.days) <= SEAL


# ------------------------------------------------------------------ written outputs


def _results() -> dict[str, Any]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    out: dict[str, Any] = json.loads(path.read_text())
    return out


def test_written_reproduction_and_book() -> None:
    """The run reproduced CLOCKWF-1 exactly before extending the clock list."""
    res = _results()
    base = res["baseline_clockwf1"]["periods"]
    assert base["2013-2018"]["sharpe"] == 0.5792
    assert base["2019-2024"]["sharpe"] == 1.0405
    assert res["data"]["cells_defined_21"] == 972
    assert res["data"]["cells_defined_22"] == 996
    assert res["code_sha256"] == S.code_hash()


def test_written_results_stay_before_the_seal() -> None:
    """results.json: inputs cut at 2024-12-31, test years <= 2024; trials rows valid."""
    res = _results()
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["config"]["post_pass_read"] is False
    assert max(res["config"]["test_years"]) <= 2024
    assert res["frozen_machine"]["sha256"] == S.FROZEN_SHA256
    for name in ("results.json", "trials.jsonl"):
        text = (HERE / name).read_text()
        for bad in (str(Path.home()), "/" + "Users" + "/", "/" + "tmp" + "/"):
            assert bad not in text
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    want_keys = {
        "candidate_id",
        "run_id",
        "sample",
        "metric",
        "value",
        "unit",
        "n_obs",
        "cost_id",
        "code",
        "status",
        "note",
    }
    assert {r["candidate_id"] for r in rows} == {"ECBCLK-1/H1/b54c"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert set(r) == want_keys
        assert r["run_id"] == "claude-r0-20261210"
        assert r["cost_id"] == "desk-v1+tick-v1"
        assert math.isfinite(r["value"])
        assert validate_trial(r) == []
