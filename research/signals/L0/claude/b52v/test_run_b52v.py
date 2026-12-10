"""Tests of build V of L0 batch 52 (``run_b52v.py``: RXWF-1 and JSRX-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b52v -q``. Synthetic data, except two
``localdata`` tests: one reruns the frozen CLOCKWF-1 machine on the sealed inputs and checks its
published 2019-2024 Sharpe 1.0405; one checks the written outputs. The tests fix: the frozen machine
is imported only at its hash; s5 and e5 use only bars that close by T+5 (``assert_causal`` and a
bar-by-bar perturbation); the ES front is chosen from the previous session's volume; the placebo
permutes inside clock-years only; the S2 filter uses earlier events only; the added eligibility rule
refuses a conditional cell that does not beat its unconditional cell; selection uses only events
that exited before the test year; event legs carry d x s5 x weight.
"""

import importlib.util
import itertools
import json
import math
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial
from ustalpha.eval.lookahead import LookaheadError, assert_causal

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("run_b52v_test", HERE / "run_b52v.py")
    if spec is None or spec.loader is None:
        msg = "cannot load run_b52v.py"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F
T_MIN = 510  # 08:30 New York
SESSIONS = (date(2020, 3, 4), date(2020, 3, 5), date(2020, 3, 6))  # EST: New York = UTC - 5
END = date(2024, 12, 31)


# ------------------------------------------------------------------ frozen machine and seal


def test_frozen_machine_loaded_only_at_its_hash(tmp_path: Path) -> None:
    """A changed copy of the frozen file is refused."""
    copy = tmp_path / "clockwf1_frozen.py"
    copy.write_bytes(R.FROZEN_PATH.read_bytes() + b"\n# edited\n")
    with pytest.raises(ValueError, match="not the frozen"):
        R.load_frozen(copy)


def test_years_after_2024_refused() -> None:
    """The run config ends at 2024-12-31 and refuses any later test year."""
    assert R.make_config().data_end == END
    with pytest.raises(ValueError, match="sealed"):
        R.make_config([2024, 2025])


# ------------------------------------------------------------------ s5 / e5 causality


def _bars(close: np.ndarray | None = None, seed: int = 3) -> pd.DataFrame:
    """One-minute bars 07:20-08:59 New York on three sessions, indexed by bar CLOSE time (UTC)."""
    starts = [
        datetime(d.year, d.month, d.day, 12, 20, tzinfo=UTC) + timedelta(minutes=k)
        for d in SESSIONS
        for k in range(100)
    ]
    n = len(starts)
    px = (
        close
        if close is not None
        else 120 + np.cumsum(np.random.default_rng(seed).normal(0, 0.02, n))
    )
    idx = pd.DatetimeIndex(starts) + pd.Timedelta(minutes=1)
    return pd.DataFrame({"close": px}, index=idx)


def _write(data: pd.DataFrame, root: Path, symbols: tuple[str, ...] = ("ZNH0",)) -> Path:
    """Write bars (stamped at their start) as a hive-partitioned parquet tree; return the root."""
    start = data.index - pd.Timedelta(minutes=1)
    frames = [
        pd.DataFrame(
            {
                "ts": start,
                "session_date": start.tz_convert("America/New_York").date,
                "instrument_id": np.full(len(data), j + 1, dtype=np.uint32),
                "symbol": sym,
                "close": data["close"].to_numpy(dtype=float) + j,
                "volume": np.full(len(data), 10 * (j + 1)),
            }
        )
        for j, sym in enumerate(symbols)
    ]
    part = root / "year=2020"
    part.mkdir(parents=True, exist_ok=True)
    pd.concat(frames, ignore_index=True).to_parquet(part / "p.parquet", index=False)
    return root


def _s5_frame(rx: pd.DataFrame) -> dict[date, float]:
    m = rx.loc[rx["slot"].eq(T_MIN)]
    return dict(zip(m["session_date"], np.sign(m["p5_px"] - m["pre_px"]), strict=True))


def test_reaction_prices_known_answer(tmp_path: Path) -> None:
    """P_pre = close of the T-2 bar; P_5 = close of the T+4 bar; s5 = their sign."""
    data = _bars()
    rx = R.reaction_prices(_write(data, tmp_path / "root=ZN"), "ts", (T_MIN,), END)
    for d in SESSIONS:
        t_start = datetime(d.year, d.month, d.day, 13, 30, tzinfo=UTC)  # 08:30 New York
        bar = data["close"]
        pre = bar.loc[t_start - pd.Timedelta(minutes=1)]  # bar starting T-2 closes at T-1
        p5 = bar.loc[t_start + pd.Timedelta(minutes=5)]  # bar starting T+4 closes at T+5
        row = rx.loc[rx["session_date"].eq(d)].iloc[0]
        assert row["pre_px"] == pytest.approx(pre)
        assert row["p5_px"] == pytest.approx(p5)


def test_s5_unchanged_by_the_release_bar_and_later_bars(tmp_path: Path) -> None:
    """Changing the T-1 bar or any bar starting at T+5 or later leaves s5 unchanged."""
    data = _bars()
    base = _s5_frame(
        R.reaction_prices(_write(data, tmp_path / "a" / "root=ZN"), "ts", (T_MIN,), END)
    )
    ny = (data.index - pd.Timedelta(minutes=1)).tz_convert("America/New_York")
    m = ny.hour * 60 + ny.minute
    bumped = data.copy()
    hit = (m == T_MIN - 1) | (m >= T_MIN + 5)
    bumped.loc[hit, "close"] = bumped.loc[hit, "close"] * 3.0 + 50.0
    after = _s5_frame(
        R.reaction_prices(_write(bumped, tmp_path / "b" / "root=ZN"), "ts", (T_MIN,), END)
    )
    assert after == base
    # the T+4 bar does matter
    moved = data.copy()
    moved.loc[m == T_MIN + 4, "close"] = 0.0
    low = _s5_frame(
        R.reaction_prices(_write(moved, tmp_path / "c" / "root=ZN"), "ts", (T_MIN,), END)
    )
    assert all(v == -1.0 for v in low.values())


def test_s5_is_causal_by_assert_causal(tmp_path: Path) -> None:
    """s5 published at T+5:00 (NaN before) depends only on bars closed by then."""
    counter = itertools.count()

    def s5_series(data: pd.DataFrame) -> pd.Series:
        root = _write(data, tmp_path / f"run{next(counter)}" / "root=ZN")
        s5 = _s5_frame(R.reaction_prices(root, "ts", (T_MIN,), END))
        out = pd.Series(np.nan, index=data.index, name="s5")
        for d, v in s5.items():
            known = datetime(d.year, d.month, d.day, 13, 35, tzinfo=UTC)  # T+5:00 New York
            out.loc[(data.index >= known) & (data.index.date == d)] = v
        return out

    assert_causal(s5_series, _bars(), cut_points=8)

    def peeking(data: pd.DataFrame) -> pd.Series:  # uses the T+5 bar: must be caught
        out = s5_series(data)
        nxt = data["close"].shift(-1)
        return out.where(out.isna(), np.sign(nxt - data["close"]))

    with pytest.raises(LookaheadError):
        assert_causal(peeking, _bars(), cut_points=8)


def test_es_outrights_only_and_front_from_previous_session(tmp_path: Path) -> None:
    """Spreads are ignored; the front is the previous session's highest-volume outright."""
    data = _bars()
    root = _write(data, tmp_path / "root=ES", symbols=("ESH0", "ESM0", "ESH0-ESM0"))
    rx = R.reaction_prices(root, "ts", (T_MIN,), END, outrights_only=True)
    assert set(rx["symbol"]) == {"ESH0", "ESM0"}
    vol = pd.DataFrame(
        {
            "session_date": [SESSIONS[0]] * 2 + [SESSIONS[1]] * 2 + [SESSIONS[2]] * 2,
            "symbol": ["ESH0", "ESM0"] * 3,
            "volume": [10, 5, 1, 20, 7, 3],
        }
    )
    front = R.front_by_previous_volume(vol)
    assert front["session_date"].tolist() == [SESSIONS[1], SESSIONS[2]]
    assert front["symbol"].tolist() == ["ESH0", "ESM0"]  # day 2 uses day 1, day 3 uses day 2


def test_guard_refuses_a_2025_row() -> None:
    """The frozen guard raises on any row dated after 2024-12-31."""
    with pytest.raises(F.SealError):
        F.guard("b52v_test_late", [date(2024, 6, 3), date(2025, 1, 2)], END)


# ------------------------------------------------------------------ placebo and S2


def test_permutation_stays_inside_clock_years() -> None:
    """Each clock-year keeps its multiset of signs; undefined entries stay in place."""
    rng = np.random.default_rng(0)
    vals = np.array([1, -1, 1, np.nan, 0, 1, -1, -1, 1, np.nan], dtype=float)
    groups = np.array([1, 1, 1, 1, 1, 2, 2, 2, 2, 2], dtype=np.int64)
    for _ in range(20):
        out = R.permute_within(vals, groups, rng)
        assert np.array_equal(np.isnan(out), np.isnan(vals))
        for g in (1, 2):
            a, b = vals[groups == g], out[groups == g]
            assert sorted(a[np.isfinite(a)]) == sorted(b[np.isfinite(b)])


def test_s2_filter_uses_previous_24_events_only() -> None:
    """Known answer; changing a later move never changes an earlier decision."""
    move = np.r_[np.arange(1.0, 25.0), 12.0, 13.0, np.nan, 30.0, 1.0]
    keep = R.s2_filter(move)
    assert not keep[:24].any()  # fewer than 24 earlier moves
    assert not keep[24]  # 12 < median(1..24) = 12.5
    assert keep[25]  # 13 >= median(2..24, 12) = 12.5
    assert not keep[26]  # no move
    assert keep[27]
    assert not keep[28]
    later = move.copy()
    later[27:] = [-100.0, 100.0]
    assert np.array_equal(R.s2_filter(later)[:27], keep[:27])


# ------------------------------------------------------------------ machine


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> Any:
    return F.make_calendar(_weekdays(date(2010, 1, 4), date(2016, 12, 30)))


def _cell(cal: Any, gross: np.ndarray, name: str = "nfp", window: str = "R4") -> Any:
    d = np.arange(5, 5 + 5 * len(gross), 5, dtype=np.int64)
    clock = F.Clock(name=name, d=d, slot=np.zeros(len(d), dtype=np.int64))
    sp = F.spans(clock, "W4", cal.n, F.Slots((510,)))
    return F.Cell(
        clock=name,
        window=window,
        instrument="ZN",
        sp=sp,
        gross=gross.astype(float),
        cost=np.full(len(gross), 0.01),
        valid=sp.ok.copy(),
    )


def test_added_rule_refuses_a_relabelled_drift() -> None:
    """s5 almost always +1 on a drifting cell: conditional t does not beat the unconditional t."""
    cal = _cal()
    rng = np.random.default_rng(5)
    n = (cal.n - 20) // 5
    g = rng.normal(1.0, 2.0, n)
    s5 = np.where(rng.random(n) < 0.97, 1.0, -1.0)
    ucell = _cell(cal, g)
    cd = R.Cand(cell=R.signed(ucell, s5, "R4"), sig=s5, group="nfp", beat=("U:k",))
    ttab = {"U:k": R.train_t(ucell, cal, [2014], "auto")}
    assert R.select_year([cd], ttab, cal, 2014, "auto", footprints=()) == []
    free = R.Cand(cell=cd.cell, sig=s5, group="nfp", beat=())
    assert len(R.select_year([free], {}, cal, 2014, "auto", footprints=())) == 1


def test_informative_sign_is_held_and_uses_only_earlier_years() -> None:
    """A reaction-signed cell with no drift is held; later events never change the choice."""
    cal = _cal()
    rng = np.random.default_rng(9)
    n = (cal.n - 20) // 5
    s5 = np.where(rng.random(n) < 0.5, 1.0, -1.0)
    g = s5 * np.abs(rng.normal(1.0, 1.0, n)) + rng.normal(0, 0.5, n)
    ucell = _cell(cal, g)
    cd = R.Cand(cell=R.signed(ucell, s5, "R4"), sig=s5, group="nfp", beat=("U:k",))
    ttab = {"U:k": R.train_t(ucell, cal, [2014], "auto")}
    held = R.select_year([cd], ttab, cal, 2014, "auto", footprints=())
    assert len(held) == 1
    assert held[0].sign == 1
    exit_year = cal.year[cd.cell.sp.b]
    late = exit_year >= 2014
    g2 = g.copy()
    g2[late] = -50.0 * s5[late]
    u2 = _cell(cal, g2)
    cd2 = R.Cand(cell=R.signed(u2, s5, "R4"), sig=s5, group="nfp", beat=("U:k",))
    held2 = R.select_year(
        [cd2], {"U:k": R.train_t(u2, cal, [2014], "auto")}, cal, 2014, "auto", footprints=()
    )
    assert held2[0].t == held[0].t
    assert held2[0].n_train == held[0].n_train


def test_legs_carry_direction_sign_and_weight() -> None:
    """Each traded event's leg size = d x s5 x weight x leg factor (pairs 0.5 / -0.5)."""
    cal = _cal()
    n = 40
    s5 = np.where(np.arange(n) % 3 == 0, -1.0, 1.0)
    cell = R.signed(_cell(cal, np.ones(n)), s5, "R4")
    pair = F.Cell(
        clock="nfp",
        window="R4",
        instrument="ZF/ZN",
        sp=cell.sp,
        gross=cell.gross,
        cost=cell.cost,
        valid=cell.valid,
    )
    test = np.zeros(n, dtype=bool)
    test[10:20] = True
    h = F.Held(
        cell=pair, year=2011, sign=-1, t=3.0, n_train=30, sd=1.0, conc=1, weight=0.4, test=test
    )
    legs = R.book_legs([h], {pair.key: s5})
    zf = legs.size[legs.base == F.BASE_INDEX["ZF"]]
    zn = legs.size[legs.base == F.BASE_INDEX["ZN"]]
    assert np.allclose(zf, -1 * 0.4 * 0.5 * s5[test])
    assert np.allclose(zn, -1 * 0.4 * -0.5 * s5[test])


# ------------------------------------------------------------------ local data


def _have_data() -> bool:
    return (R.DATA_DIR / "panels" / "rates_1m").exists()


@pytest.mark.localdata
def test_frozen_clockwf1_reproduces_published_sharpe() -> None:
    """The frozen machine on the sealed inputs gives CLOCKWF-1's 2019-2024 Sharpe 1.0405."""
    if not _have_data():
        pytest.skip("local data not available")
    cfg = R.make_config()
    inp = F.load_inputs(cfg)
    m = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=list(R.TEST_YEARS),
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    sh = R.period_sharpe(m.net["full"], inp.cal, R.PERIODS["2019-2024"])
    assert math.isclose(sh, 1.0405, abs_tol=5e-4)
    assert round(sh, 2) == 1.04
    assert max(F.LOADED.values()) <= "2024-12-31"


@pytest.mark.localdata
def test_written_outputs_inside_seal_and_valid() -> None:
    """Results stay inside the seal, no local path is written, every trial row validates."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["seal"]["latest_date_loaded"] <= "2024-12-31"
    assert max(res["seal"]["per_input"].values()) <= "2024-12-31"
    assert res["config"]["data_end"] == "2024-12-31"
    assert not res["config"]["post_pass_read"]
    assert res["clockwf1_check"]["sharpe_2019_2024"] == pytest.approx(1.0405, abs=5e-4)
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    ids = {r["candidate_id"] for r in rows}
    assert ids == {"RXWF-1/H1/b52v", "RXWF-1/S1/b52v", "RXWF-1/S2/b52v", "JSRX-1/H1/b52v"}
    for r in rows:
        assert validate_trial(r) == []
        assert r["run_id"] == "claude-r1-20261210"
        assert r["cost_id"] == "desk-v1+tick-v1"
    text = path.read_text() + (HERE / "trials.jsonl").read_text()
    report = HERE / "REPORT.md"
    if report.exists():
        text += report.read_text()
    assert "/" + "Users" not in text
    assert "/" + "tmp" not in text
    assert "/" + "private" not in text
