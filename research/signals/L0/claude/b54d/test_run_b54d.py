"""Known-answer tests of L0 batch-54 build D (``run_b54d.py``: ECBCLK-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b54d -q``. Covered: the ECB release
minute in New York time with tz rules (normal weeks, both US-EU DST-gap seasons, the 2022 move to
14:15), the consistency checks on the calendar file, the W2 price strictly before the release and
the W3 price after it (synthetic minute bars through the frozen reader), the shifted-Thursday
placebo dates, the clock-list extension, the seal (no return on or after 2025-01-01), and, on local
data, the frozen CLOCKWF-1 reproduction without the ECB clock and the written outputs.
"""

import importlib.util
import json
import math
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial  # type: ignore[import-untyped]

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b54d.py"
    spec = importlib.util.spec_from_file_location("l0b54d_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


@pytest.mark.parametrize(
    ("utc", "day", "minute"),
    [
        ("2012-11-08T12:45:00+00:00", date(2012, 11, 8), 7 * 60 + 45),  # CET / EST
        ("2013-04-04T11:45:00+00:00", date(2013, 4, 4), 7 * 60 + 45),  # CEST / EDT
        ("2010-11-04T12:45:00+00:00", date(2010, 11, 4), 8 * 60 + 45),  # autumn gap: CET / EDT
        ("2020-10-29T12:45:00+00:00", date(2020, 10, 29), 8 * 60 + 45),  # autumn gap
        ("2020-03-12T12:45:00+00:00", date(2020, 3, 12), 8 * 60 + 45),  # spring gap: CET / EDT
        ("2022-07-21T12:15:00+00:00", date(2022, 7, 21), 8 * 60 + 15),  # 14:15 CEST
        ("2023-03-16T13:15:00+00:00", date(2023, 3, 16), 9 * 60 + 15),  # 14:15 CET, spring gap
        ("2024-12-12T13:15:00+00:00", date(2024, 12, 12), 8 * 60 + 15),  # 14:15 CET / EST
    ],
)
def test_ny_minute_with_tz_rules(utc: str, day: date, minute: int) -> None:
    """ECB release instants converted to New York wall-clock minutes, DST-gap weeks included."""
    assert R.ny_minute(utc) == (day, minute)


def test_dst_gap_and_berlin_conversion() -> None:
    """The gap weeks are where the zones disagree; Berlin wall clock to UTC uses CET/CEST."""
    assert R.dst_gap(date(2023, 3, 16))
    assert R.dst_gap(date(2010, 11, 4))
    assert not R.dst_gap(date(2023, 3, 30))
    assert not R.dst_gap(date(2012, 11, 8))
    assert R.berlin_to_utc(date(2023, 3, 16), "14:15") == datetime(2023, 3, 16, 13, 15, tzinfo=UTC)
    assert R.berlin_to_utc(date(2023, 4, 13), "14:15") == datetime(2023, 4, 13, 12, 15, tzinfo=UTC)
    with pytest.raises(ValueError, match="tz-aware"):
        R.ny_minute("2020-03-12T12:45:00")


def _frame(rows: list[tuple[str, str, str, str]]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["date", "release_time_local", "release_time_utc", "scheduled"])
    return df.assign(
        date=pd.to_datetime(df["date"]).dt.date,
        release_time_local=df["release_time_local"].replace("", np.nan),
        release_time_utc=df["release_time_utc"].replace("", np.nan),
    )


def test_ecb_calendar_scheduled_only_and_checked() -> None:
    """Scheduled rows only, minutes by tz rules; a UTC time that disagrees with Berlin raises."""
    cal = R.ecb_calendar(
        _frame(
            [
                ("2020-03-12", "13:45", "2020-03-12T12:45:00+00:00", "1"),
                ("2020-03-18", "", "", "0"),
                ("2019-06-06", "13:45", "2019-06-06T11:45:00+00:00", "1"),
                ("2023-03-16", "14:15", "2023-03-16T13:15:00+00:00", "1"),
            ]
        )
    )
    assert cal.days == (date(2019, 6, 6), date(2020, 3, 12), date(2023, 3, 16))
    assert cal.minutes == (465, 525, 555)
    assert date(2020, 3, 18) in cal.all_days
    with pytest.raises(ValueError, match="Europe/Berlin"):
        R.ecb_calendar(_frame([("2019-06-06", "13:45", "2019-06-06T12:45:00+00:00", "1")]))


def test_real_calendar_minutes_and_seal() -> None:
    """File to 2024: gap weeks at 08:45/09:15 ET, others 07:45/08:15; nothing after 2024."""
    cal = R.read_ecb(R.SEAL_END)
    assert max(cal.all_days) <= R.SEAL_END
    assert len(cal.days) == len(set(cal.days))
    for d, m in zip(cal.days, cal.minutes, strict=True):
        base = 8 * 60 + 15 if d >= date(2022, 7, 21) else 7 * 60 + 45
        assert m == base + 60 * R.dst_gap(d), d
    gaps = [d for d in cal.days if R.dst_gap(d)]
    assert date(2023, 3, 16) in gaps
    assert date(2020, 3, 12) in gaps


def _bar_panel(root: Path, day: date, slot: int) -> None:
    """Minute bars T-3..T+1 on ``day`` (New York minutes), closes 1..5, one instrument."""
    ny = pd.Timestamp(day).tz_localize(R.NY)
    ts = [ny + pd.Timedelta(minutes=slot + k) for k in (-3, -2, -1, 0, 1)]
    df = pd.DataFrame(
        {
            "session_date": [day] * 5,
            "instrument_id": np.full(5, 7, dtype=np.int64),
            "ts": pd.DatetimeIndex(ts).tz_convert("UTC"),
            "close": [1.0, 2.0, 3.0, 4.0, 5.0],
        }
    )
    part = root / f"year={day.year}"
    part.mkdir(parents=True)
    df.to_parquet(part / "bars.parquet", index=False)


@pytest.mark.parametrize("slot", [465, 495, 525, 555])
def test_w2_price_strictly_before_release_w3_after(tmp_path: Path, slot: int) -> None:
    """W2 ends at the close of the bar starting T-2 (before T); W3 starts at the bar starting T."""
    day = date(2020, 3, 12)
    _bar_panel(tmp_path, day, slot)
    slots = F.Slots((slot,))
    px = F.slot_prices(tmp_path, "ts", slots, R.SEAL_END)
    assert len(px) == 1
    assert px["pre_px"].iloc[0] == 2.0  # bar T-2 (closes at T-1); bar T-1 (3.0) is not used
    assert px["post_px"].iloc[0] == 4.0  # first bar starting at the release minute
    cal = F.make_calendar([date(2020, 3, 11), day, date(2020, 3, 13)])
    clock = F.Clock(name=R.ECB, d=np.array([1]), slot=np.array([0]))
    w2 = F.spans(clock, "W2", cal.n, slots)
    w3 = F.spans(clock, "W3", cal.n, slots)
    release = 1 * F.DAY + slot
    assert w2.kind == F.KIND_PRE
    assert int(w2.exit_t[0]) == release - 1 < release
    assert int(w2.entry_t[0]) == 0 * F.DAY + F.MARK_MIN
    assert w3.kind == F.KIND_POST
    assert int(w3.entry_t[0]) == release + 1
    assert int(w3.exit_t[0]) == 1 * F.DAY + F.MARK_MIN


def test_shifted_thursday_dates() -> None:
    """Same weekday 7 and 14 days later, same minute; ECB weeks and non-sessions dropped."""
    ecb = R.EcbCalendar(
        days=(date(2020, 3, 12), date(2020, 4, 30), date(2024, 11, 14)),
        minutes=(525, 465, 495),
        all_days=(date(2020, 3, 12), date(2020, 3, 18), date(2020, 4, 30), date(2024, 11, 14)),
    )
    sessions = {
        date(2020, 3, 19): 0,
        date(2020, 3, 26): 1,
        date(2020, 5, 7): 2,
        date(2020, 5, 14): 3,
        date(2024, 11, 21): 4,
    }  # 2024-11-28 (Thanksgiving) is not a session
    d7, m7, drop7 = R.shifted_events(ecb, sessions, 7)
    assert d7 == [date(2020, 5, 7), date(2024, 11, 21)]  # 2020-03-19 is in the 03-18 ECB week
    assert m7 == [465, 495]
    assert drop7 == {"not_a_session": 0, "in_an_ecb_week": 1}
    d14, m14, drop14 = R.shifted_events(ecb, sessions, 14)
    assert d14 == [date(2020, 3, 26), date(2020, 5, 14)]
    assert m14 == [525, 465]
    assert drop14 == {"not_a_session": 1, "in_an_ecb_week": 0}
    assert all(d.weekday() == 3 for d in d7 + d14)


def test_clock_list_extension_is_temporary() -> None:
    """The frozen CLOCKS and raw_calendars are extended only inside the context."""
    before, raw_before = F.CLOCKS, F.raw_calendars
    ecb = R.EcbCalendar(days=(date(2020, 3, 12),), minutes=(525,), all_days=(date(2020, 3, 12),))
    with R.with_ecb_raw(ecb):
        assert F.CLOCKS == R.CLOCKS22
        assert F.CLOCKS[-1] == R.ECB
        assert len(F.CLOCKS) == 22
        assert F.raw_calendars is not raw_before
    assert before == F.CLOCKS
    assert F.raw_calendars is raw_before
    assert len(R.ECB_WINDOWS) * len(F.INSTRUMENTS) == 24


def test_refuses_years_after_2024_before_reading() -> None:
    """No return on or after 2025-01-01: later years refused, the frozen guard raises."""
    with pytest.raises(ValueError, match="sealed"):
        R.check_years((2024, 2025))
    with pytest.raises(ValueError, match="sealed"):
        R.main(["--test-years", "2025", "--placebo", "0"])
    with pytest.raises(ValueError, match="start in 2013"):
        R.check_years((2012,))
    with pytest.raises(ValueError, match="sealed"):
        F.make_config((2025,), post_pass=False)
    assert F.make_config(R.TEST_YEARS, post_pass=False).data_end == date(2024, 12, 31)
    with pytest.raises(F.SealError):
        F.guard("x", [date(2024, 12, 31), date(2025, 1, 2)], date(2024, 12, 31))
    with pytest.raises(ValueError, match="seal breached"):
        R.assert_sealed({"x": "2025-01-02"})
    assert F.code_hash().startswith(R.FROZEN_SHA_PREFIX)


HAS_DATA = (F.DATA_DIR / "panels" / "rates_1m").exists()


@pytest.mark.localdata
@pytest.mark.skipif(not HAS_DATA, reason="local minute panels absent")
def test_frozen_clockwf1_reproduced_without_the_ecb_clock() -> None:
    """Inputs loaded with the ECB minutes added; the 21-clock machine still gives 0.5792/1.0405."""
    cfg = F.make_config(R.TEST_YEARS, post_pass=False)
    ecb = R.read_ecb(cfg.data_end)
    with R.with_ecb_raw(ecb):
        inp = F.load_inputs(cfg)
    R.assert_sealed(F.LOADED)
    assert set(inp.clocks) == set(R.CLOCKS22)
    assert inp.cal.days[-1] <= R.SEAL_END
    clocks21 = {c: inp.clocks[c] for c in R.CLOCKS21}
    m = F.run_machine(
        clocks21,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=R.TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    for p, v in R.REPRO.items():
        ys = F.periods_for(R.TEST_YEARS)[p]
        assert F.sharpe(m.net["full"][np.isin(inp.cal.year, ys)]) == pytest.approx(v, abs=5e-5)
    assert not (np.array(inp.cal.days) >= date(2025, 1, 1)).any()


def _results() -> dict[str, Any]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results not written yet")
    out: dict[str, Any] = json.loads(path.read_text())
    return out


@pytest.mark.localdata
def test_written_results_reproduce_and_stay_sealed() -> None:
    """Reproduction to 4 decimals, every input cut at 2024-12-31, no local path written."""
    res = _results()
    full = res["clockwf1_reproduction"]["books"]["full"]
    for p, v in R.REPRO.items():
        assert full[p]["sharpe"] == pytest.approx(v, abs=5e-5)
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert max(res["config"]["test_years"]) <= 2024
    assert res["frozen_machine_sha256"].startswith(R.FROZEN_SHA_PREFIX)
    assert res["ecbclk1"]["cells_defined"] == 972 + 24
    home = chr(47) + "Us" + "ers"
    tmp = chr(47) + "tmp"
    for name in ("results.json", "trials.jsonl", "run_b54d.py", "test_run_b54d.py"):
        text = (HERE / name).read_text()
        assert home not in text
        assert tmp not in text


@pytest.mark.localdata
def test_trials_rows() -> None:
    """Every row passes validate_trial; ids, run id, cost id and samples as briefed."""
    path = HERE / "trials.jsonl"
    if not path.exists():
        pytest.skip("trials not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert rows
    assert all(validate_trial(r) == [] for r in rows)
    assert {r["candidate_id"] for r in rows} == {R.CANDIDATE}
    assert {r["run_id"] for r in rows} == {"claude-r1-20261210"}
    assert {r["cost_id"] for r in rows} == {"desk-v1+tick-v1"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert all(r["status"] == "ok" and math.isfinite(r["value"]) for r in rows)
