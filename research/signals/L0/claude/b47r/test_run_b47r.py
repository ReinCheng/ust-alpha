"""Tests of the CLOCKMIN-1 screen R runner (synthetic data; the seal tests also read the output).

Run from the repository root::

    uv run --locked pytest research/signals/L0/claude/b47r/test_run_b47r.py
"""

import importlib.util
import json
import math
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load(HERE / "run_b47r.py", "run_b47r_test")
F = R.FROZEN
MINUTES = (510, 600, 780, 840)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> Any:
    return F.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))


def _write_bars(root: Path, rows: list[tuple[date, int, float]]) -> Path:
    """Hive-partitioned one-minute bars: (session, New York bar-start minute, close)."""
    by_year: dict[int, list[dict[str, Any]]] = {}
    for d, m, px in rows:
        ts = datetime(d.year, d.month, d.day, m // 60, m % 60, tzinfo=NY).astimezone(UTC)
        by_year.setdefault(d.year, []).append(
            {"ts": pd.Timestamp(ts), "session_date": d, "instrument_id": 7, "close": px}
        )
    for y, recs in by_year.items():
        part = root / f"year={y}"
        part.mkdir(parents=True)
        df = pd.DataFrame(recs).assign(instrument_id=lambda f: f["instrument_id"].astype("uint32"))
        df.to_parquet(part / "bars.parquet")
    return root


def test_frozen_machine_is_unchanged() -> None:
    """The runner imports the frozen machine only at its registered hash."""
    assert R.FROZEN_SHA256.startswith("8a0b623d")
    assert len(R.TIMED) == 18
    assert not set(R.TIMED) & R.UNTIMED


def test_price_points_use_only_bars_known_at_the_point() -> None:
    """Every price at minute tau comes from bars starting <= tau - 1; post-release never pre-T."""
    for w, (a, b) in R.WINDOW_POINTS.items():
        lo_w, hi_w = R.WINDOWS[w]
        for point, tau in ((a, lo_w), (b, hi_w)):
            if point == R.END_POINT:
                continue
            lo, hi, which = R.POINTS[point]
            if which == "last":
                assert hi <= tau - 1  # bar closes at or before tau
                assert lo >= tau - 1 - R.STALE_MIN
            else:  # the M3 entry: first bar at or after the release minute, before the exit
                assert lo >= 0
                assert hi < hi_w - 1
            if tau > 0:
                assert lo >= 0  # a post-release price never uses a pre-release bar
    # the price one minute before the event never uses the bar that starts at T-1
    assert R.POINTS["m1"][1] == -2


def test_minute_query_on_synthetic_bars(tmp_path: Path) -> None:
    """Known answers: each point picks the right bar; stale, missing and sealed rows drop out."""
    d = date(2024, 6, 7)
    t = 510  # 08:30
    rows = [
        (d, t - 70, 100.0),  # T-60 point (bars T-75..T-61): last is T-70
        (d, t - 61, 101.0),  # ... and T-61 wins
        (d, t - 60, 999.0),  # starts at T-60: closes at T-59, not known at T-60
        (d, t - 20, 102.0),  # T-15 point: last of T-30..T-16 -> T-20 then T-16
        (d, t - 16, 103.0),  # also the T-1 point's earliest admissible bar
        (d, t - 1, 999.0),  # starts at T-1: never used (may hold release trades)
        (d, t, 104.0),  # release minute bar: the M3 entry (closes at T+1)
        (d, t + 14, 105.0),  # T+15 point
        (d, t + 15, 999.0),  # starts at T+15: not known at T+15
        (d, t + 50, 106.0),  # T+60 point
        (d, t + 179, 107.0),  # T+180 point (510 + 180 = 690 < 900)
        (d, t + 180, 999.0),
        (date(2025, 1, 2), t, 555.0),  # sealed: never returned
    ]
    root = _write_bars(tmp_path / "root=ZZ", rows)
    px = R.minute_prices(root, "ts", (t,), date(2024, 12, 31))
    assert len(px) == 1
    r = px.iloc[0]
    assert r["session_date"] == d
    assert r["px_m60"] == 101.0
    assert r["px_m15"] == 103.0
    assert r["px_m1"] == 103.0
    assert r["px_p1"] == 104.0
    assert r["px_p15"] == 105.0
    assert r["px_p60"] == 106.0
    assert r["px_end"] == 107.0
    assert max(px["session_date"]) <= date(2024, 12, 31)


def test_m5_is_cut_at_the_mark_and_missing_minutes_drop(tmp_path: Path) -> None:
    """M5 exit is the price at 15:00 for a 13:00 release; undefined for 14:00; stale -> no price."""
    d, d2 = date(2024, 6, 7), date(2024, 6, 10)
    rows = [
        (d, 780 + 50, 100.0),  # 13:00 release: T+60 point
        (d, 885, 101.0),  # 14:45: inside the 15:00 point's window
        (d, 899, 102.0),  # 14:59: closes at 15:00, the last admissible bar
        (d, 900, 999.0),  # 15:00 bar: after the cut
        (d2, 840 - 40, 50.0),  # 14:00 release: only a bar 40 minutes before -> T-1 point stale
    ]
    root = _write_bars(tmp_path / "root=ZZ", rows)
    px = R.minute_prices(root, "ts", (780, 840), date(2024, 12, 31))
    px = px.set_index(["session_date", "slot"])
    assert px.loc[(d, 780), "px_end"] == 102.0
    assert px.loc[(d, 780), "px_p60"] == 100.0
    assert pd.isna(px.loc[(d, 840), "px_end"])  # T+60 is 15:00: M5 undefined
    assert pd.isna(px.loc[(d2, 840), "px_m1"])  # nothing within 15 minutes of T-1
    assert px.loc[(d2, 840)].filter(like="px_").isna().all()
    clock = F.Clock(name="x", d=np.array([5]), slot=np.array([MINUTES.index(840)]))
    sp = R.min_spans(clock, "M5", 100, MINUTES)
    assert not sp.ok.any()
    clock = F.Clock(name="x", d=np.array([5]), slot=np.array([MINUTES.index(780)]))
    sp = R.min_spans(clock, "M5", 100, MINUTES)
    assert sp.ok.all()
    assert int(sp.exit_t[0]) == 5 * F.DAY + 900


def test_windows_sit_inside_the_session_at_the_card_minutes() -> None:
    """Entry and exit time codes of M1-M4 relative to T, all on the event session."""
    d = np.array([10, 20, 30], dtype=np.int64)
    clock = F.Clock(name="x", d=d, slot=np.zeros(3, dtype=np.int64))  # 08:30
    t = d * F.DAY + 510
    for w, (lo, hi) in R.WINDOWS.items():
        sp = R.min_spans(clock, w, 100, MINUTES)
        assert (sp.entry_t == t + lo).all()
        assert (sp.exit_t == t + hi).all()
        assert (sp.a == d).all()
        assert (sp.b == d).all()
    assert (R.min_spans(clock, "M2", 100, MINUTES).exit_t < t).all()
    assert (R.min_spans(clock, "M3", 100, MINUTES).entry_t > t).all()


def _min_base(n: int, ret: np.ndarray, side: float = 0.1) -> Any:
    return R.MinBase(
        name="ZN",
        ret=ret,
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        into=np.zeros((n, 1), dtype=np.int64),
    )


def test_walk_forward_trains_on_earlier_years_only() -> None:
    """Training for year Y uses only sessions before Y; poisoned later events never leak."""
    cal = _cal()
    n = cal.n
    d = np.arange(5, n - 3, 4, dtype=np.int64)
    rng = np.random.default_rng(0)
    ret = np.full((len(R.WINDOWS), len(MINUTES), n), np.nan)
    good = 2.0 + 0.5 * rng.standard_normal(n)
    good[cal.year >= 2013] = -50.0  # poison: would flip the sign if it leaked into training
    ret[R.WINDOW_INDEX["M3"], 0, :] = good
    bases = {b: _min_base(n, ret) for b in F.BASES}
    clocks = {c: F.Clock(name=c, d=d, slot=np.zeros(len(d), dtype=np.int64)) for c in F.CLOCKS}
    cells = [
        c
        for c in R.build_cells(clocks, bases, n, MINUTES)
        if c.clock == "nfp" and c.window == "M3" and c.instrument == "ZN"
    ]
    held = F.select_year(cells, cal, 2013, "auto")
    assert len(held) == 1
    h = held[0]
    assert h.sign == 1
    assert h.n_train == int((cal.year[d] < 2013).sum())
    assert (h.test == (cal.year[d] == 2013)).all()


def test_ledger_books_window_pnl_and_nets_same_minute_orders() -> None:
    """Daily gross = weight x window return on the event day; T+15 exit/entry orders net."""
    n = 50
    ret = np.full((len(R.WINDOWS), len(MINUTES), n), np.nan)
    ret[R.WINDOW_INDEX["M3"], 0, :] = 1.0
    ret[R.WINDOW_INDEX["M4"], 0, :] = 2.0
    bases = {b: _min_base(n, ret, side=0.1) for b in F.BASES}
    d = np.array([10, 20], dtype=np.int64)
    clocks = {c: F.Clock(name=c, d=d, slot=np.zeros(2, dtype=np.int64)) for c in F.CLOCKS}
    cells = {c.key: c for c in R.build_cells(clocks, bases, n, MINUTES)}
    base = {"year": 2013, "t": 3.0, "n_train": 40, "sd": 1.0, "conc": 1}
    m3 = F.Held(cell=cells["nfp/M3/ZN"], sign=1, weight=1.0, test=np.ones(2, bool), **base)
    m4 = F.Held(cell=cells["cpi/M4/ZN"], sign=1, weight=1.0, test=np.ones(2, bool), **base)
    gross, cost = R.ledger(bases, [m3, m4], n)
    assert gross[10] == pytest.approx(3.0)
    assert gross[20] == pytest.approx(3.0)
    # orders: entry T+1 (1), T+15 exit -1 and entry +1 net to 0, exit T+60 (1): 2 orders a day
    assert cost[10] == pytest.approx(0.2)
    alone, cost_alone = R.ledger(bases, [m3], n)
    assert alone[10] == pytest.approx(1.0)
    assert cost_alone[10] == pytest.approx(0.2)
    assert m3.cell.cost[0] == pytest.approx(0.2)  # training cost: two unnetted orders


def test_years_after_2024_are_refused_and_guard_seals() -> None:
    """Test year 2025 is refused before any read; a 2025 row raises the seal error."""
    with pytest.raises(ValueError, match="sealed"):
        R.run(0, test_years=(2024, 2025))
    with pytest.raises(F.SealError):
        F.guard("synthetic", [date(2025, 1, 2)], R.SEAL_END)
    assert date(2024, 12, 31) == R.SEAL_END


def test_written_results_stay_inside_the_seal() -> None:
    """The written run read nothing after 2024-12-31 and has finite trial rows."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    latest = max(res["seal"]["latest_date_loaded"].values())
    assert latest <= "2024-12-31"
    assert res["config"]["test_years"] == list(range(2013, 2025))
    assert res["data"]["cells_defined"] == 18 * 5 * 12
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert all(r["candidate_id"] == "CLOCKMIN-1/H1/b47r" for r in rows)
    assert all(r["run_id"] == "claude-r0-20261210" for r in rows)
    assert all(r["status"] == "ok" and math.isfinite(r["value"]) for r in rows)
