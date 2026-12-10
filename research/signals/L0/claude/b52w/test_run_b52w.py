"""Known-answer tests of the SLOTWF-1 build W (``run_b52w.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b52w -q``. Synthetic data, except the two
``localdata`` tests: one reloads the sealed inputs and checks that the machine with the slot cells
removed reproduces the frozen CLOCKWF-1 book exactly (Sharpe 0.58 on 2013-2018, 1.04 on
2019-2024); the other reads the written ``results.json`` and ``trials.jsonl``. The tests fix: a
slot price uses only bars that start before its boundary; the London clock; slot times; slot
returns (including the roll and early-close rules); the slot legs of the ledger (booking day,
cost, netting at the mark); and the shift placebo dates.
"""

import importlib.util
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = HERE / "run_b52w.py"
    spec = importlib.util.spec_from_file_location("run_b52w_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ boundary prices


def _write_bars(root: Path, day: date, minutes: list[int], iid: int = 7) -> None:
    ts = [
        pd.Timestamp(datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=NY)).tz_convert(
            "UTC"
        )
        for m in minutes
    ]
    df = pd.DataFrame(
        {
            "ts": pd.DatetimeIndex(ts),
            "session_date": [day] * len(minutes),
            "instrument_id": np.full(len(minutes), iid, dtype=np.uint32),
            "close": np.array(minutes, dtype=float),  # close encodes the bar's start minute
        }
    )
    part = root / f"year={day.year}"
    part.mkdir(parents=True, exist_ok=True)
    df.to_parquet(part / f"{day.isoformat()}.parquet", index=False)


def test_boundary_price_uses_only_bars_before_the_boundary(tmp_path: Path) -> None:
    """Price at B = close of the last bar starting in [B - 60, B - 1]; never a bar at or after B."""
    day = date(2020, 3, 31)
    minutes = list(range(6 * 60, 17 * 60))
    missing = {R.B_0820 - 1, R.B_0820 - 2, 659 - 1, R.B_1615 - 1}  # thin minutes before bounds
    _write_bars(tmp_path, day, [m for m in minutes if m not in missing])
    out = R.boundary_prices(tmp_path, "ts", date(2020, 12, 31))
    assert set(out["bound"]) == set(R.BOUNDS)
    assert (out["bar_m"] < out["bound"]).all()
    assert (out["bar_m"] >= out["bound"] - R.LOOKBACK).all()
    assert (out["px"] == out["bar_m"]).all()  # the close of the bar that was used
    got = dict(zip(out["bound"], out["px"], strict=True))
    assert got[R.B_0820] == R.B_0820 - 3
    assert got[659] == 659 - 2
    assert got[661] == 660
    assert got[R.B_1429] == R.B_1429 - 1
    assert got[R.B_1430] == R.B_1430 - 1
    assert got[R.B_1615] == R.B_1615 - 2
    # with nothing in the lookback the price is unknown (no row)
    empty = tmp_path / "empty"
    _write_bars(empty, day, [R.B_1615, R.B_1615 + 1])
    out2 = R.boundary_prices(empty, "ts", date(2020, 12, 31))
    assert R.B_1615 not in set(out2["bound"])


def test_london_fix_in_new_york_time() -> None:
    """16:00 London is 11:00 New York, 12:00 in the DST-mismatch weeks."""
    days = [date(2024, 3, 28), date(2024, 6, 28), date(2024, 10, 31), date(2024, 1, 31)]
    assert R.london_fix_et(days).tolist() == [720, 660, 720, 660]


def test_slot_times_tile_the_two_days() -> None:
    """S1-S4 run mark D-1 -> mark D in order (gaps only at L and 14:29); S5 starts at mark D."""
    n = 20
    lmin = np.full(n, 660, dtype=np.int64)
    lmin[7] = 720
    d = np.array([5, 7], dtype=np.int64)
    t = [R.slot_times(k, d, lmin) for k in range(5)]
    assert (t[0][0] == (d - 1) * F.DAY + F.MARK_MIN).all()
    assert (t[0][1] == d * F.DAY + R.B_0820).all()
    assert (t[1][0] == t[0][1]).all()
    assert t[1][1].tolist() == [5 * F.DAY + 659, 7 * F.DAY + 719]
    assert t[2][0].tolist() == [5 * F.DAY + 661, 7 * F.DAY + 721]
    assert (t[2][1] == d * F.DAY + R.B_1429).all()
    assert (t[3][0] == d * F.DAY + R.B_1430).all()
    assert (t[3][1] == d * F.DAY + F.MARK_MIN).all()
    assert (t[4][0] == t[3][1]).all()
    assert (t[4][1] == d * F.DAY + R.B_1615).all()
    for k in range(5):
        assert (t[k][0] < t[k][1]).all()


# ------------------------------------------------------------------ slot returns


def _calendar(n: int = 6) -> object:
    return F.make_calendar(_weekdays(date(2021, 3, 1), date(2021, 3, 31))[:n])


def test_treasury_slot_returns_known_answer() -> None:
    """S1-S5 from marks and boundary prices; S5 uses the next contract on a roll session."""
    cal = _calendar()
    days = list(cal.days)
    n = cal.n
    rows = pd.DataFrame(
        {
            "session_date": days,
            "root": "ZN",
            "instrument_id": [1, 1, 1, 1, 2, 2],
            "mark_px": [100.0, 101.0, 102.0, 103.0, 104.0, 105.0],
            "prev_px": [np.nan, 100.0, 101.0, 102.0, 103.5, 104.0],
            "roll_out": [False, False, False, True, False, False],
            "next_instrument_id": [np.nan, np.nan, np.nan, 2.0, np.nan, np.nan],
            "next_px": [np.nan, np.nan, np.nan, 103.5, np.nan, np.nan],
            "dv01_bp": [10.0] * n,
        }
    )
    bounds = []
    for i, day in enumerate(days):
        iid = 1 if i < 4 else 2
        bounds.extend(
            {"session_date": day, "instrument_id": iid, "bound": b, "px": 50.0 + i + b / 1000}
            for b in R.BOUNDS
        )
    front = pd.DataFrame(bounds)
    nxt = pd.DataFrame(
        [{"session_date": days[3], "instrument_id": 2, "bound": R.B_1615, "px": 103.75}]
    )
    lmin = np.full(n, 660, dtype=np.int64)
    lmin[2] = 720
    close_m = np.full(n, 1020, dtype=np.int64)
    close_m[5] = 16 * 60  # an early close at 16:00: S5 undefined that day
    g = R.treasury_slot_returns("ZN", rows, front, nxt, cal, lmin, close_m)
    unit = 100.0 / 10.0

    def p(i: int, b: int) -> float:
        return 50.0 + i + b / 1000

    i = 2
    assert g[0, i] == pytest.approx((p(i, R.B_0820) - 101.0) * unit)
    assert g[1, i] == pytest.approx((p(i, 719) - p(i, R.B_0820)) * unit)  # L = 12:00 that day
    assert g[2, i] == pytest.approx((p(i, R.B_1429) - p(i, 721)) * unit)
    assert g[3, i] == pytest.approx((102.0 - p(i, R.B_1430)) * unit)
    assert g[4, i] == pytest.approx((p(i, R.B_1615) - 102.0) * unit)
    assert g[1, 1] == pytest.approx((p(1, 659) - p(1, R.B_0820)) * unit)  # L = 11:00
    assert g[4, 3] == pytest.approx((103.75 - 103.5) * unit)  # roll: next contract, next_px
    assert np.isnan(g[0, 0])  # no previous mark
    assert np.isnan(g[4, 5])  # after the early close
    assert np.isfinite(g[:4, 5]).all()


def test_slot_cells_skip_the_pack_in_s1_and_count_118() -> None:
    """Two clocks x (11 + 4 x 12) = 118 slot cells; no PACK cell in S1."""
    n = 40
    rng = np.random.default_rng(1)
    base = F.make_base(
        "X",
        r=rng.normal(size=n),
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, 0.1),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.zeros((n, 1), dtype=np.int64),
        pre=np.zeros((1, n)),
        post=np.zeros((1, n)),
    )
    inp = type("Inp", (), {})()
    inp.cal = F.make_calendar(_weekdays(date(2021, 1, 4), date(2021, 3, 31))[:n])
    inp.bases = dict.fromkeys(F.BASES, base)
    g = rng.normal(size=(5, n))
    w = R.World(
        inp=inp,
        gslot=dict.fromkeys(F.BASES, g),
        lmin=np.full(n, 660, dtype=np.int64),
        close_m=np.full(n, 1020, dtype=np.int64),
        gslot_11=dict.fromkeys(F.BASES, g),
    )
    d = np.array([10, 20, 30, 39], dtype=np.int64)
    clocks = {c: F.Clock(name=c, d=d, slot=np.full(4, -1, dtype=np.int64)) for c in R.SLOT_CLOCKS}
    cells = R.slot_cells(clocks, w)
    assert len(cells) == 118
    assert not any(c.window == "S1" and c.instrument == "PACK" for c in cells)
    zn = next(c for c in cells if c.key == "month_end/S3/ZN")
    assert zn.gross[:3].tolist() == pytest.approx(g[2, d[:3]].tolist())
    assert zn.cost[0] == pytest.approx(0.2)  # one entry + one exit order
    s5 = next(c for c in cells if c.key == "month_end/S5/ZN")
    assert s5.valid.tolist() == [True, True, True, False]  # S5 needs D + 1 in the data


# ------------------------------------------------------------------ ledger


def _base(n: int, side: float) -> object:
    return F.make_base(
        "ZN",
        r=np.zeros(n),
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.zeros((n, 1), dtype=np.int64),
        pre=np.zeros((1, n)),
        post=np.zeros((1, n)),
    )


def _legs(kind: list[int], a: list[int], b: list[int], d: list[int], size: list[float]) -> object:
    k = len(kind)
    return F.LegEvents(
        base=np.zeros(k, dtype=np.int64),
        kind=np.array(kind, dtype=np.int64),
        a=np.array(a, dtype=np.int64),
        b=np.array(b, dtype=np.int64),
        d=np.array(d, dtype=np.int64),
        slot=np.full(k, -1, dtype=np.int64),
        size=np.array(size, dtype=float),
    )


def test_ledger_books_slot_pnl_and_nets_at_the_mark() -> None:
    """S2 on D, S5 on D + 1; an S4 exit and a W4 entry at mark D net to no order."""
    n = 10
    side = 0.1
    base = _base(n, side)
    g = np.zeros((5, n))
    g[1, 3] = 2.0
    g[4, 3] = -1.0
    g[3, 6] = 0.5
    slots = F.Slots((510,))
    lmin = np.full(n, 660, dtype=np.int64)
    legs = _legs([R.KIND_SLOT0 + 1, R.KIND_SLOT0 + 4], [3, 3], [3, 3], [3, 3], [0.5, 0.5])
    gross, cost = R.ledger([base], [g], legs, n, slots, lmin)
    assert gross[3] == pytest.approx(1.0)
    assert gross[4] == pytest.approx(-0.5)
    assert cost[3] == pytest.approx(4 * 0.5 * side)  # four orders, all on session D
    # S4 (exit at mark 6) + W4 (enter at mark 6): the two mark orders cancel
    legs2 = _legs([R.KIND_SLOT0 + 3, F.KIND_MM], [6, 6], [6, 8], [6, 6], [0.5, 0.5])
    gross2, cost2 = R.ledger([base], [g], legs2, n, slots, lmin)
    assert gross2[6] == pytest.approx(0.25)
    assert cost2.sum() == pytest.approx(2 * 0.5 * side)  # S4 entry at 14:30 and W4 exit
    # without slot legs the ledger equals the frozen one
    legs3 = _legs([F.KIND_MM], [2], [5], [2], [0.7])
    base3 = F.make_base(
        "ZN",
        r=np.arange(n, dtype=float),
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.ones((n, 1), dtype=np.int64),
        pre=np.zeros((1, n)),
        post=np.zeros((1, n)),
    )
    mine = R.ledger([base3], [g], legs3, n, slots, lmin)
    frozen = F.ledger([base3], legs3, n, slots)
    assert np.array_equal(mine[0], frozen[0])
    assert np.array_equal(mine[1], frozen[1])


def test_shifted_clocks_move_five_sessions_and_avoid_clock_dates() -> None:
    """The shift placebo dates are five sessions earlier and never a real clock date."""
    cal = F.make_calendar(_weekdays(date(2021, 1, 4), date(2021, 12, 31)))
    me = F.month_end_sessions(cal)
    clocks = {
        "month_end": F.Clock(name="month_end", d=me, slot=np.full(len(me), -1)),
        "quarter_end": F.Clock(name="quarter_end", d=me[2::3], slot=np.full(len(me[2::3]), -1)),
        "nfp": F.Clock(name="nfp", d=me[:3] - 5, slot=np.zeros(3, dtype=np.int64)),
    }
    moved = R.shifted_clocks(clocks, cal)
    used = set(np.concatenate([c.d for c in clocks.values()]).tolist())
    assert set(moved["month_end"].d.tolist()) == set((me - 5).tolist()) - used
    assert not set(moved["quarter_end"].d.tolist()) & used
    assert len(moved["month_end"].d) == len(me) - 3


# ------------------------------------------------------------------ local data


def _need_data() -> None:
    if not (DATA_DIR / "panels" / "rates_1m").exists():
        pytest.skip("local data absent")


@pytest.mark.localdata
def test_slots_removed_reproduce_the_frozen_book() -> None:
    """With the slot cells removed the build gives the frozen CLOCKWF-1 book exactly."""
    _need_data()
    w = R.load_world()
    cal = w.inp.cal
    mine = R.run_machine(w.inp.clocks, w, with_slots=False)
    frozen = F.run_machine(
        w.inp.clocks,
        w.inp.bases,
        cal,
        slots=w.inp.slots,
        years=R.TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=w.inp.footprints,
        books={"full": frozenset()},
    )
    assert np.array_equal(mine.full, frozen.net["full"])
    assert len(mine.cells) == 972
    rec = json.loads(R.FROZEN_RESULTS.read_text())["primary_lag_auto"]["periods"]["full"]
    for p in R.PERIODS:
        st = F.period_stats(mine.full, cal, R.PERIODS[p])
        assert st["sharpe"] == rec[p]["sharpe"]
        assert st["nw_t_lag10"] == rec[p]["nw_t_lag10"]
    assert round(F.period_stats(mine.full, cal, R.PERIODS["2013-2018"])["sharpe"], 2) == 0.58
    assert round(F.period_stats(mine.full, cal, R.PERIODS["2019-2024"])["sharpe"], 2) == 1.04
    assert max(F.LOADED.values()) <= "2024-12-31"


@pytest.mark.localdata
def test_written_results_inside_seal() -> None:
    """The written results stay inside the seal; trial rows validate; no local paths."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["seal"]["latest_date_loaded"] <= "2024-12-31"
    assert max(res["seal"]["per_input"].values()) <= "2024-12-31"
    assert res["config"]["data_end"] == "2024-12-31"
    assert res["data"]["cells_total"] == 1090
    assert res["data"]["cells_added"] == 118
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    for r in rows:
        assert validate_trial(r) == []
        assert r["candidate_id"] == "SLOTWF-1/H1/b52w"
        assert r["cost_id"] == "desk-v1+tick-v1"
        assert math.isfinite(r["value"])
    text = path.read_text() + (HERE / "trials.jsonl").read_text()
    report = HERE / "REPORT.md"
    if report.exists():
        text += report.read_text()
    assert "/" + "Users" not in text
    assert "/" + "tmp" not in text
