"""Known-answer tests of the CLOCKMIN-1 screen S (``run_b47s.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b47s -q``. Synthetic data only, except the
last test, which reads the written ``results.json`` and ``trials.jsonl``. The tests fix: window
prices use only bars that closed by the entry (and exit) minute; prices after the release never
reach back before it; the walk-forward selection uses only earlier years; the ledger's cost and
netting; and the seal (nothing dated 2025-01-01 or later is read).
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b47s.py"
    spec = importlib.util.spec_from_file_location("run_b47s_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F
T = 510  # 08:30 New York
NY = "America/New_York"


def _bars(day: date, start_min: int, end_min: int, close: object = None) -> pd.DataFrame:
    """One bar per minute (bar start) on ``day``; close = minute of day unless given."""
    mins = np.arange(start_min, end_min)
    local = pd.Timestamp(day).tz_localize(NY) + pd.to_timedelta(mins, unit="min")
    return pd.DataFrame(
        {
            "session_date": [day] * len(mins),
            "instrument_id": np.full(len(mins), 7, dtype=np.uint32),
            "ts": local.tz_convert("UTC"),
            "close": mins.astype(float) if close is None else close,
        }
    )


def _write(root: Path, frames: dict[int, pd.DataFrame]) -> Path:
    for year, df in frames.items():
        part = root / f"year={year}"
        part.mkdir(parents=True, exist_ok=True)
        df.to_parquet(part / "part-0.parquet", index=False)
    return root


def _points(df: pd.DataFrame) -> dict[str, float]:
    sub = df.loc[df["slot"].eq(T)]
    return dict(zip(sub["pid"], sub["px"], strict=True))


def test_window_minutes_and_spans() -> None:
    """M1/M2 end at T-1, M3-M5 start after the release; M5 is cut at 15:00 or undefined."""
    assert R.window_minutes("M1", T) == (T - 60, T - 1)
    assert R.window_minutes("M2", T) == (T - 15, T - 1)
    assert R.window_minutes("M3", T) == (T + 1, T + 15)
    assert R.window_minutes("M4", T) == (T + 15, T + 60)
    assert R.window_minutes("M5", T) == (T + 60, T + 180)
    assert R.window_minutes("M5", 780) == (840, 900)  # 13:00 auction: cut at the 15:00 mark
    assert R.window_minutes("M5", 840) is None  # 14:00: T+60 is the mark itself
    slots = F.Slots((T, 840))
    d = np.array([3, 8, 13], dtype=np.int64)
    clock = F.Clock(name="x", d=d, slot=np.array([0, 1, 0], dtype=np.int64))
    event_t = d * F.DAY + slots.array[clock.slot]
    for w in R.WINDOWS:
        sp = R.min_spans(clock, w, 20, slots)
        assert (sp.a == d).all()
        assert (sp.b == d).all()
        assert (sp.entry_t[sp.ok] < sp.exit_t[sp.ok]).all()
        if w in {"M1", "M2"}:
            assert (sp.exit_t == event_t - 1).all()
        else:
            assert (sp.entry_t[sp.ok] > event_t[sp.ok]).all()
    m5 = R.min_spans(clock, "M5", 20, slots)
    assert m5.ok.tolist() == [True, False, True]


def test_prices_use_only_bars_closed_by_the_price_minute(tmp_path: Path) -> None:
    """Each price is the close of a bar that ended by its minute; later bars never change it."""
    day = date(2024, 3, 8)
    base = _bars(day, 420, 960)
    root = _write(tmp_path / "a" / "root=ZN", {2024: base})
    px = _points(R.point_prices(root, "ts", [T], date(2024, 12, 31)))
    # bar starting m closes at m + 1: the price at tau is the bar starting tau - 1
    assert px == {
        "m60": T - 61,
        "m15": T - 16,
        "m1": T - 2,
        "p1": T,
        "p15": T + 14,
        "p60": T + 59,
        "end": T + 179,
    }
    for pid, (lo, hi, fwd) in {p[0]: p[1:] for p in R.price_points(T)}.items():
        assert hi <= {"m60": T - 61, "m15": T - 16, "m1": T - 2}.get(pid, hi)
        if pid != "p1":
            assert not fwd
        if pid in {"p1", "p15", "p60", "end"}:
            assert lo >= T  # after the release: never a pre-release bar
    # for each price minute tau, poison every bar that closes after tau: the price is unchanged
    taus = {"m60": T - 60, "m15": T - 15, "m1": T - 1, "p1": T + 1, "p15": T + 15}
    taus |= {"p60": T + 60, "end": T + 180}
    m = np.arange(420, 960)
    for k, (pid, tau) in enumerate(taus.items()):
        poisoned = base.assign(close=np.where(m >= tau, -1e6, base["close"].to_numpy()))
        root2 = _write(tmp_path / f"b{k}" / "root=ZN", {2024: poisoned})
        px2 = _points(R.point_prices(root2, "ts", [T], date(2024, 12, 31)))
        assert px2[pid] == px[pid]
    F.LOADED.pop("minute:root=ZN")


def test_post_release_prices_never_reach_before_the_release(tmp_path: Path) -> None:
    """Without bars in T..T+14 the M3 prices are missing (no pre-release fallback)."""
    day = date(2024, 3, 8)
    bars = _bars(day, 420, 960)
    m = np.arange(420, 960)
    root = _write(tmp_path / "root=ZN", {2024: bars.loc[(m < T) | (m >= T + 15)]})
    px = _points(R.point_prices(root, "ts", [T], date(2024, 12, 31)))
    assert "p1" not in px
    assert "p15" not in px
    assert px["m1"] == T - 2
    assert px["p60"] == T + 59


def test_seal_nothing_after_2024_is_read(tmp_path: Path) -> None:
    """2025 partitions and sessions are never returned; later ends and test years are refused."""
    early = _bars(date(2024, 12, 31), 420, 960)
    late = _bars(date(2025, 1, 2), 420, 960, close=-5.0)
    # a 2025 session inside the 2024 partition is cut by the session_date filter as well
    stray = _bars(date(2025, 1, 3), 420, 960, close=-7.0)
    root = _write(tmp_path / "root=ZN", {2024: pd.concat([early, stray]), 2025: late})
    out = R.point_prices(root, "ts", [T], date(2024, 12, 31))
    assert out["session_date"].max() == date(2024, 12, 31)
    assert (out["px"] > 0).all()
    assert F.LOADED.pop("minute:root=ZN") == "2024-12-31"
    with pytest.raises(F.SealError):
        R.point_prices(root, "ts", [T], date(2025, 1, 2))
    with pytest.raises(F.SealError):
        F.guard("x", [date(2025, 1, 2)], date(2024, 12, 31))
    with pytest.raises(ValueError, match="sealed"):
        R.make_config((2024, 2025))
    with pytest.raises(F.SealError):
        R.load_min_inputs(F.make_config(None, post_pass=True))
    assert R.make_config().data_end == date(2024, 12, 31)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _synthetic(poison_from: int | None) -> tuple[object, dict[str, object], dict[str, object]]:
    cal = F.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))
    rng = np.random.default_rng(3)
    bases = {}
    for b in F.BASES:
        ret = {
            w: 0.3 * rng.standard_normal((1, cal.n)) + (1.0 if b == "ZN" and w == "M3" else 0.0)
            for w in R.WINDOWS
        }
        if poison_from is not None:
            late = cal.year >= poison_from
            for mat in ret.values():
                mat[:, late] = -50.0
        bases[b] = R.MinBase(
            name=b,
            has_mark=np.ones(cal.n, dtype=bool),
            side=np.full(cal.n, 0.01),
            into=np.zeros((cal.n, 4 if b == "PACK" else 1), dtype=np.int64),
            ret=ret,
        )
    d = np.arange(5, cal.n - 3, 4, dtype=np.int64)
    clocks = {c: F.Clock(name=c, d=d, slot=np.zeros(len(d), dtype=np.int64)) for c in R.TIMED}
    return cal, bases, clocks


def test_walk_forward_uses_only_earlier_years() -> None:
    """Poisoning the test year and later changes no selection for that year."""
    year = 2013
    cal, clean, clocks = _synthetic(None)
    _, poisoned, _ = _synthetic(year)
    slots = F.Slots((T,))
    sel = {}
    for name, bases in (("clean", clean), ("poisoned", poisoned)):
        cells = R.build_min_cells(clocks, bases, cal.n, slots)
        held = F.select_year(cells, cal, year, F.PRIMARY_LAG)
        sel[name] = [(h.cell.key, h.sign, round(h.t, 9), h.n_train, h.weight) for h in held]
    assert sel["clean"] == sel["poisoned"]
    assert sel["clean"]
    assert all(k.split("/")[1] == "M3" and s == 1 for k, s, *_ in sel["clean"])


def test_ledger_cost_and_netting() -> None:
    """One event costs entry + exit; opposite positions at the same minute net to nothing."""
    cal, bases, clocks = _synthetic(None)
    slots = F.Slots((T,))
    cells = R.build_min_cells(clocks, bases, cal.n, slots)
    cell = next(c for c in cells if c.key == "nfp/M3/ZN")
    test = np.zeros(len(cell.valid), dtype=bool)
    test[10] = True
    common = {"cell": cell, "year": 2013, "t": 3.0, "n_train": 40, "sd": 1.0, "conc": 1}
    one = F.Held(**common, sign=1, weight=0.5, test=test)
    base_list = [bases[b] for b in F.BASES]
    gross, cost = R.min_ledger(base_list, [one], cal.n)
    d = int(cell.sp.d[10])
    assert gross[d] == pytest.approx(0.5 * bases["ZN"].ret["M3"][0, d])
    assert cost[d] == pytest.approx(2 * 0.5 * 0.01)
    assert cost.sum() == pytest.approx(cost[d])
    two = F.Held(**common, sign=-1, weight=0.5, test=test)
    gross2, cost2 = R.min_ledger(base_list, [one, two], cal.n)
    assert np.allclose(gross2, 0.0)
    assert np.allclose(cost2, 0.0)


def test_frozen_machine_is_unchanged() -> None:
    """The imported CLOCKWF-1 machine is the frozen file."""
    assert F.code_hash() == R.FROZEN_SHA
    assert len(R.TIMED) == 18


def test_written_outputs_stay_inside_the_seal() -> None:
    """results.json loaded nothing after 2024-12-31; trials rows are finite and labelled."""
    res_path, tr_path = HERE / "results.json", HERE / "trials.jsonl"
    if not res_path.exists() or not tr_path.exists():
        pytest.skip("outputs not written yet")
    res = json.loads(res_path.read_text())
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    assert res["config"]["test_years"] == list(range(2013, 2025))
    rows = [json.loads(x) for x in tr_path.read_text().splitlines()]
    assert rows
    assert {r["candidate_id"] for r in rows} == {"CLOCKMIN-1/H1/b47s"}
    assert {r["run_id"] for r in rows} == {"claude-r1-20261210"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert all(r["status"] == "ok" and math.isfinite(r["value"]) for r in rows)
