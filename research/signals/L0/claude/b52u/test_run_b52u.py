"""Known-answer tests of build U (RXWF-1 + JSRX-1, ``run_b52u.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b52u -q``. Synthetic data, except the
tests that read the written ``results.json`` / ``trials.jsonl``. They fix: s5 and e5 use only bars
that start at or before T+4 (known at T+5:00), the R3 entry is the close of the T+5 bar and its
time code lies after the decision, the placebo permutation keeps each clock-year's signs, the S2
filter looks back only, the added eligibility rule, and the reproduction of CLOCKWF-1's 2019-2024
Sharpe 1.04 by the frozen code.
"""

import hashlib
import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import duckdb
import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b52u.py"
    spec = importlib.util.spec_from_file_location("run_b52u_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
F = M.F
T = 510  # 08:30 New York
DAY0 = date(2015, 3, 6)


def _bars(close_by_minute: dict[int, float]) -> pd.DataFrame:
    """One session of 1-minute bars of instrument 7 (bar start minute -> close)."""
    ny = [
        pd.Timestamp(DAY0.isoformat(), tz="America/New_York") + pd.Timedelta(minutes=m)
        for m in close_by_minute
    ]
    return pd.DataFrame(
        {
            "session_date": [DAY0] * len(ny),
            "instrument_id": np.full(len(ny), 7, dtype=np.int64),
            "ts": [t.tz_convert("UTC") for t in ny],
            "close": list(close_by_minute.values()),
        }
    )


def _query(tmp: Path, bars: pd.DataFrame, slots: object) -> pd.DataFrame:
    part = tmp / "root=ZN" / "year=2015"
    part.mkdir(parents=True, exist_ok=True)
    with duckdb.connect() as con:
        con.register("bars", bars)
        con.execute(f"COPY bars TO '{part / 'p.parquet'}' (FORMAT parquet)")
    return F.slot_prices(tmp / "root=ZN", "ts", slots, date(2015, 12, 31))


def _prices(df: pd.DataFrame, slot: int, col: str) -> float:
    return float(df.loc[df["slot"].eq(slot), col].iloc[0])


def _minute_bars() -> dict[int, float]:
    # distinct close per bar start minute from T-70 to T+40
    return {m: 100.0 + 0.01 * (m - T) for m in range(T - 70, T + 41)}


def test_s5_known_by_t5_and_r3_entry_after(tmp_path: Path) -> None:
    """P_pre = close of bar T-2, P5 = close of bar T+4, R3 entry = close of bar T+5."""
    slots0 = F.Slots((T,))
    union = M.union_slots(slots0, (0, M.R3_OFFSET, M.P5_OFFSET))
    assert union.minutes == (T, T + 5, T + 6)
    base = _minute_bars()
    df = _query(tmp_path / "a", _bars(base), union)
    p_pre = _prices(df, T, "pre_px")
    p5 = _prices(df, T + M.P5_OFFSET, "pre_px")
    entry = _prices(df, T + M.R3_OFFSET, "post_px")
    assert p_pre == pytest.approx(base[T - 2])
    assert p5 == pytest.approx(base[T + 4])
    assert entry == pytest.approx(base[T + 5])

    # every bar starting at T+5 or later changes: P_pre and P5 (hence s5 / e5) do not
    later = {m: (v + 7.0 if m >= T + 5 else v) for m, v in base.items()}
    df2 = _query(tmp_path / "b", _bars(later), union)
    assert _prices(df2, T, "pre_px") == pytest.approx(p_pre)
    assert _prices(df2, T + M.P5_OFFSET, "pre_px") == pytest.approx(p5)
    assert _prices(df2, T + M.R3_OFFSET, "post_px") == pytest.approx(entry + 7.0)

    # the T+4 bar does move P5
    t4 = {m: (v - 1.0 if m == T + 4 else v) for m, v in base.items()}
    df3 = _query(tmp_path / "c", _bars(t4), union)
    assert _prices(df3, T + M.P5_OFFSET, "pre_px") == pytest.approx(base[T + 4] - 1.0)

    s = M.reaction_sign(np.array([p_pre, p_pre, np.nan]), np.array([p5, p_pre, p5]))
    assert s.tolist() == [1, 0, 0]


def test_r3_entry_time_after_decision_and_r4_at_mark() -> None:
    """R3 enters at time code T+6 (close of the T+5 bar), after s5 is known at T+5."""
    days = [date(2015, 1, 5) + timedelta(days=i) for i in range(60)]
    cal = F.make_calendar([d for d in days if d.weekday() < 5])
    slots0 = F.Slots((510, 600, 780, 840))
    slots5 = M.shift_slots(slots0, M.R3_OFFSET)
    d = np.arange(3, cal.n - 3, 5, dtype=np.int64)
    slot = np.arange(len(d), dtype=np.int64) % 4
    clock = F.Clock(name="x", d=d, slot=slot)
    minute = slots0.array[slot]
    known = M.decision_time(d, minute)
    r3 = M.r_spans(clock, "R3", cal.n, slots0, slots5)
    r4 = M.r_spans(clock, "R4", cal.n, slots0, slots5)
    assert (known == d * F.DAY + minute + 5).all()
    assert (r3.entry_t == known + 1).all()
    assert (r3.entry_t > known).all()
    assert (r3.exit_t == d * F.DAY + F.MARK_MIN).all()
    assert r3.kind == F.KIND_POST
    assert (r4.entry_t == d * F.DAY + F.MARK_MIN).all()
    assert (r4.entry_t > known).all()
    assert (r4.exit_t == (d + 2) * F.DAY + F.MARK_MIN).all()


def test_permutation_keeps_clock_year_signs() -> None:
    """The placebo permutes signs only within a clock-year (and only eligible positions)."""
    rng = np.random.default_rng(0)
    vals = rng.choice([-1, 0, 1], size=60).astype(np.int64)
    years = np.repeat([2011, 2012, 2013], 20)
    out = M.permute_within(vals, years, np.random.default_rng(1))
    for y in (2011, 2012, 2013):
        m = years == y
        assert sorted(out[m]) == sorted(vals[m])
    assert not (out == vals).all()
    elig = vals != 0
    out2 = M.permute_within(vals, years, np.random.default_rng(2), elig)
    assert (out2[~elig] == vals[~elig]).all()


def test_s2_filter_looks_back_only() -> None:
    """S2 keep flag of event i uses only earlier events; fewer than 24 known: not traded."""
    rng = np.random.default_rng(3)
    move = rng.normal(size=80)
    move[10] = np.nan
    keep = M.prior_median_keep(move)
    known = np.flatnonzero(np.isfinite(move))
    assert not keep[known[:24]].any()
    i = known[40]
    assert keep[i] == (abs(move[i]) >= np.median(np.abs(move[known[16:40]])))
    future = move.copy()
    future[i + 1 :] = 1e6
    assert (M.prior_median_keep(future)[: i + 1] == keep[: i + 1]).all()


def _cell(gross: np.ndarray, years: np.ndarray, key: str = "x") -> object:
    n = len(gross)
    d = np.arange(n, dtype=np.int64)
    sp = F.Spans(
        kind=F.KIND_MM,
        a=d,
        b=d + 1,
        d=d,
        slot=np.zeros(n, dtype=np.int64),
        ok=np.ones(n, dtype=bool),
        entry_t=d * F.DAY + F.MARK_MIN,
        exit_t=(d + 1) * F.DAY + F.MARK_MIN,
    )
    return M.RCell(
        clock="nfp",
        window="R4",
        instrument=key,
        sp=sp,
        gross=gross,
        cost=np.full(n, 0.01),
        valid=np.ones(n, dtype=bool),
        exit_year=years,
        entry_year=years,
        ops=np.zeros(n, dtype=bool),
    )


def test_conditional_t_must_beat_unconditional() -> None:
    """A signed cell whose t does not exceed the unconditional cell's t is not held."""
    rng = np.random.default_rng(4)
    n = 120
    years = np.repeat(np.arange(2010, 2014), n // 4).astype(np.int64)
    s5 = np.ones(n, dtype=np.int64)  # always +1: the conditional cell equals the drift
    gross = 1.0 + 0.5 * rng.normal(size=n)
    cell = _cell(gross, years)
    spec = M.Spec(cell=cell, label=cell.key, pos=s5)
    uncond = M.t_table(M.unconditional_specs([cell]), [2013])
    held, table = M.select([spec], [2013], [uncond])
    assert table[cell.key, 2013] == pytest.approx(uncond[cell.key, 2013])
    assert held[2013] == []
    held2, _ = M.select([spec], [2013], [])
    assert len(held2[2013]) == 1  # eligible without the added rule
    # a reaction-signed cell (gross follows s5, mean drift 0) beats the unconditional cell
    s = rng.choice([-1, 1], size=n).astype(np.int64)
    cell2 = _cell(s * (1.0 + 0.5 * rng.normal(size=n)), years, "y")
    u2 = M.t_table(M.unconditional_specs([cell2]), [2013])
    held3, _ = M.select([M.Spec(cell=cell2, label=cell2.key, pos=s)], [2013], [u2])
    assert len(held3[2013]) == 1
    assert held3[2013][0].held.sign == 1
    assert math.isfinite(held3[2013][0].held.weight)


def test_clockwf1_reproduced_by_frozen_code() -> None:
    """results.json records CLOCKWF-1's 2019-2024 Sharpe 1.04 from the unchanged frozen file."""
    res = json.loads((HERE / "results.json").read_text())
    frozen = json.loads(M.FROZEN_RESULTS.read_text())
    want = frozen["primary_lag_auto"]["periods"]["full"]["2019-2024"]["sharpe"]
    got = res["clockwf1_reproduced"]["sharpe_2019_2024"]
    assert round(got, 2) == 1.04
    assert got == pytest.approx(want, abs=1e-4)
    assert hashlib.sha256(M.FROZEN_PATH.read_bytes()).hexdigest() == M.FROZEN_SHA
    assert res["frozen_machine_sha256"] == M.FROZEN_SHA
    assert res["seal"]["latest_date_loaded"] <= "2024-12-31"


def test_trials_valid() -> None:
    """Every trials.jsonl row passes validate_trial and names a declared candidate."""
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines() if x]
    assert rows
    ids = {r["candidate_id"] for r in rows}
    assert ids == {"RXWF-1/H1/b52u", "RXWF-1/S1/b52u", "RXWF-1/S2/b52u", "JSRX-1/H1/b52u"}
    for r in rows:
        assert validate_trial(r) == []
        assert r["run_id"] == "claude-r0-20261210"
        assert r["cost_id"] == "desk-v1+tick-v1"
        assert r["sample"] in {"development", "validation", "recent"}
