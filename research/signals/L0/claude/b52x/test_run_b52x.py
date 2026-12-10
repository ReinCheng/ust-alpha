"""Tests of the SLOTWF-1 build X runner (synthetic data; two tests read the written results).

Run from the repository root::

    uv run --locked pytest research/signals/L0/claude/b52x/test_run_b52x.py
"""

import importlib.util
import itertools
import json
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


R = _load(HERE / "run_b52x.py", "run_b52x_test")
F = R.F
SLOTS = F.Slots((510, 600, 780, 840))


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _write_bars(root: Path, rows: list[tuple[date, int, float]]) -> Path:
    """Hive-partitioned 1-minute bars: (session, New York bar-start minute, close)."""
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
    assert max(F.KIND_MM, F.KIND_PRE, F.KIND_POST) < R.KIND_SLOT0


def test_points_use_only_bars_before_each_boundary() -> None:
    """Every slot price at boundary b comes from bars starting in [b - 60, b - 1]."""
    for name, (lo, hi) in R.POINTS.items():
        b = R.BOUNDARY[name]
        assert hi == b - 1  # that bar closes at b: known at the boundary
        assert lo == b - R.STALE
    # S2 exits at L-1: never the bar that starts at L-1 (it closes at L, the fix minute)
    assert R.POINTS["pLm_660"][1] == R.L_USUAL - 2
    assert R.POINTS["pLm_720"][1] == R.L_LATE - 2
    # S3 enters at L+1: the last admissible bar is the one starting at L (it closes at L+1)
    assert R.POINTS["pLp_660"][1] == R.L_USUAL
    # S3 exits at 14:29 and S4 enters at 14:30: bars up to 14:28 and 14:29
    assert R.POINTS["p1429"][1] == 14 * 60 + 28
    assert R.POINTS["p1430"][1] == 14 * 60 + 29


def test_point_query_on_synthetic_bars(tmp_path: Path) -> None:
    """Known answers: last bar before each boundary; boundary, stale and sealed bars skipped."""
    d = date(2024, 6, 28)  # London 16:00 = 11:00 New York
    rows = [
        (d, 7 * 60 + 10, 1.0),  # 07:10: older than 60 minutes before 08:20 -> not used
        (d, 8 * 60 + 5, 2.0),  # last bar before 08:20 that exists
        (d, 8 * 60 + 20, 999.0),  # starts at the boundary: closes after 08:20
        (d, 10 * 60 + 57, 3.0),  # L-1 = 10:59: last admissible start is 10:58 -> 10:57 wins
        (d, 10 * 60 + 59, 998.0),  # starts at L-1: closes at the fix minute, not before L-1
        (d, 11 * 60, 4.0),  # starts at L: closes at L+1 -> the S3 entry
        (d, 11 * 60 + 1, 997.0),  # starts at L+1: after the boundary
        (d, 14 * 60 + 28, 5.0),  # 14:29 point
        (d, 14 * 60 + 29, 6.0),  # 14:30 point (not the 14:29 point)
        (d, 14 * 60 + 30, 996.0),
        (d, 16 * 60 + 14, 7.0),  # 16:15 point
        (d, 16 * 60 + 15, 995.0),
        (date(2025, 1, 2), 8 * 60 + 5, 555.0),  # sealed: never returned
    ]
    root = _write_bars(tmp_path / "root=ZZ", rows)
    px = R.point_prices(root, "ts", date(2024, 12, 31))
    assert len(px) == 1
    r = px.iloc[0]
    assert r["p0820"] == 2.0
    assert r["pLm_660"] == 3.0
    assert r["pLp_660"] == 4.0
    assert r["p1429"] == 5.0
    assert r["p1430"] == 6.0
    assert r["p1615"] == 7.0
    # the 12:00-fix points (unused on this 11:00 day) see later bars, by design
    assert r["pLm_720"] == 997.0


def test_london_minutes() -> None:
    """11:00 New York normally; 12:00 when the US is on summer time and the UK is not."""
    days = [date(2019, 1, 31), date(2019, 3, 29), date(2019, 4, 30), date(2019, 10, 31)]
    assert R.london_minutes(days).tolist() == [660, 720, 660, 720]


def test_slot_times_tile_the_month_end_day() -> None:
    """S1 starts at mark D-1; each slot ends no later than the next starts; S5 starts at mark D."""
    d = np.array([10, 20], dtype=np.int64)
    lmin = np.full(30, R.L_USUAL, dtype=np.int64)
    spans = [R.slot_times(k, d, lmin) for k in range(5)]
    assert (spans[0][1] == (d - 1) * R.DAY + R.MARK).all()
    assert (spans[0][0] == d - 1).all()
    for (_, _, exit_a), (_, entry_b, _) in itertools.pairwise(spans):
        assert (exit_a <= entry_b).all()
    assert (spans[3][2] == d * R.DAY + R.MARK).all()
    assert (spans[4][1] == d * R.DAY + R.MARK).all()
    assert (spans[4][2] == d * R.DAY + R.M1615).all()


def _synthetic(n: int, rng: np.random.Generator) -> tuple[list[Any], list[Any]]:
    bases, sbases = [], []
    for bi, name in enumerate(F.BASES):
        width = 4 if name == "PACK" else 1
        contract = (np.arange(n) // 60 + 100 * bi).astype(np.int64)
        into = np.repeat(contract[:, None], width, axis=1)
        after = np.repeat(((np.arange(n) + 1) // 60 + 100 * bi)[:, None], width, axis=1)
        fb = F.make_base(
            name,
            r=rng.normal(size=n),
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.1 + 0.01 * bi),
            roll_unit=np.where(into[:, 0] != after[:, 0], 0.2, 0.0),
            into=into,
            after=after.astype(np.int64),
            pre=rng.normal(size=(len(SLOTS.minutes), n)),
            post=rng.normal(size=(len(SLOTS.minutes), n)),
        )
        bases.append(fb)
        sbases.append(
            R.SlotBase(
                name=name,
                ret=rng.normal(size=(5, n)),
                extra={},
                side=fb.side,
                has_mark=fb.has_mark,
                into=fb.into,
                after=fb.after,
            )
        )
    return bases, sbases


def _held(cell: Any, sign: int, weight: float, year: int) -> Any:
    return F.Held(
        cell=cell,
        year=year,
        sign=sign,
        t=3.0,
        n_train=40,
        sd=1.0,
        conc=1,
        weight=weight,
        test=cell.valid.copy(),
    )


def test_ledger_without_slots_equals_frozen_ledger() -> None:
    """With no slot legs the copied ledger returns exactly the frozen ledger's gross and cost."""
    rng = np.random.default_rng(1)
    cal = F.make_calendar(_weekdays(date(2012, 1, 2), date(2013, 12, 31)))
    bases, sbases = _synthetic(cal.n, rng)
    d = np.arange(5, cal.n - 5, 9, dtype=np.int64)
    clock = F.Clock(name="cpi", d=d, slot=rng.integers(0, 4, len(d)).astype(np.int64))
    cells = F.build_cells({"cpi": clock}, dict(zip(F.BASES, bases, strict=True)), cal.n, SLOTS)
    held = [_held(c, 1 if i % 2 else -1, 0.3 + 0.01 * i, 2013) for i, c in enumerate(cells[::7])]
    legs = F.book_legs(held)
    g0, c0 = F.ledger(bases, legs, cal.n, SLOTS)
    g1, c1 = R.ledger(bases, sbases, legs, cal.n, SLOTS)
    assert np.array_equal(g0, g1)
    assert np.array_equal(c0, c1)


def test_slot_orders_net_with_daily_orders_at_the_mark() -> None:
    """An S4 exit at mark D nets with a W4 entry at mark D in the same contract (one order less)."""
    rng = np.random.default_rng(2)
    cal = F.make_calendar(_weekdays(date(2012, 1, 2), date(2012, 12, 31)))
    bases, sbases = _synthetic(cal.n, rng)
    sb_map = dict(zip(F.BASES, sbases, strict=True))
    d = np.array([21, 41], dtype=np.int64)
    me = F.Clock(name="month_end", d=d, slot=np.full(2, -1, dtype=np.int64))
    lmin = np.full(cal.n, R.L_USUAL, dtype=np.int64)
    close = np.full(cal.n, 17 * 60, dtype=np.int64)
    slot_cells = R.build_slot_cells(
        {"month_end": me, "quarter_end": me}, sb_map, cal.n, lmin, close
    )
    s4 = next(c for c in slot_cells if c.key == "month_end/S4/ZN")
    w4 = next(
        c
        for c in F.build_cells(
            {"month_end": me}, dict(zip(F.BASES, bases, strict=True)), cal.n, SLOTS
        )
        if c.key == "month_end/W4/ZN"
    )
    alone_s4 = R.ledger(bases, sbases, F.book_legs([_held(s4, 1, 1.0, 2012)]), cal.n, SLOTS)
    alone_w4 = R.ledger(bases, sbases, F.book_legs([_held(w4, 1, 1.0, 2012)]), cal.n, SLOTS)
    both = R.ledger(
        bases, sbases, F.book_legs([_held(s4, 1, 1.0, 2012), _held(w4, 1, 1.0, 2012)]), cal.n, SLOTS
    )
    side = bases[F.BASE_INDEX["ZN"]].side[0]
    assert np.allclose(both[0], alone_s4[0] + alone_w4[0])
    saved = alone_s4[1].sum() + alone_w4[1].sum() - both[1].sum()
    assert saved == pytest.approx(2 * 2 * side)  # two events, exit + entry netted away
    gross_s4 = alone_s4[0][d].sum()
    assert gross_s4 == pytest.approx(sbases[F.BASE_INDEX["ZN"]].ret[3, d].sum())


def test_pack_has_no_s1_cell_and_cell_count() -> None:
    """118 slot cells: S1 has 11 instruments (no red pack), S2-S5 have 12, for two clocks."""
    rng = np.random.default_rng(3)
    cal = F.make_calendar(_weekdays(date(2012, 1, 2), date(2012, 12, 31)))
    _, sbases = _synthetic(cal.n, rng)
    d = np.array([21, 41], dtype=np.int64)
    me = F.Clock(name="month_end", d=d, slot=np.full(2, -1, dtype=np.int64))
    cells = R.build_slot_cells(
        {"month_end": me, "quarter_end": me},
        dict(zip(F.BASES, sbases, strict=True)),
        cal.n,
        np.full(cal.n, 660, dtype=np.int64),
        np.full(cal.n, 1020, dtype=np.int64),
    )
    assert len(cells) == 118
    assert not [c for c in cells if c.window == "S1" and c.instrument == "PACK"]


def test_written_results_reproduce_frozen_and_respect_the_seal() -> None:
    """The run reproduced CLOCKWF-1 exactly with the slots removed and read nothing after 2024."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    rep = res["reproduction"]
    assert rep["no_slot_ledger_identical_to_frozen"] is True
    assert rep["no_slot_sharpe"] == {"2013-2018": 0.5792, "2019-2024": 1.0405}
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["cells_total"] == 1090
    text = path.read_text()
    for bad in ("/" + "Users", "/" + "tmp", "/" + "private"):
        assert bad not in text
