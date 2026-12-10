"""Known-answer tests of screen U of STATEWF-1 (``run_b48u.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b48u -q``. Synthetic data only, except the
last test, which reads the written ``results.json`` and ``trials.jsonl``. The tests fix: states use
only data usable at 15:00 of D (as-of join, publication-lag rules, causal rolling states); terciles
come from the trailing 750 valid values only; walk-forward training uses only earlier years; sizing
is equal risk within one unit; the cost ledger equals explicit order netting; the seal (CSV reader,
guard, written seal record); the post-pass read is refused by default.
"""

import importlib.util
import json
import math
import sys
from datetime import date, time, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b48u.py"
    spec = importlib.util.spec_from_file_location("run_b48u_test", path)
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


def _market(n: int, seed: int = 0) -> object:
    rng = np.random.default_rng(seed)
    bases = {}
    for b in F.BASES:
        width = 4 if b == "PACK" else 1
        ids = np.repeat(np.arange(n // 60 + 1), 60)[:n].astype(np.int64)
        into = np.repeat(ids[:, None], width, axis=1)
        after = into.copy()
        rolled = np.r_[ids[1:] != ids[:-1], False]
        after[rolled] = into[rolled] + 1
        bases[b] = F.make_base(
            b,
            r=rng.normal(0.0, 5.0, n),
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.05),
            roll_unit=np.where(rolled, 0.1, 0.0),
            into=into,
            after=after,
            pre=np.zeros((1, n)),
            post=np.zeros((1, n)),
        )
    days = _weekdays(date(2012, 1, 2), date(2030, 1, 1))[:n]
    year = np.array([d.year for d in days], dtype=np.int64)
    return R.make_market(bases, year, [])


# ------------------------------------------------------------------ states known at D


def test_as_of_uses_only_observations_usable_by_the_cutoff() -> None:
    """The as-of join takes the latest-dated observation usable at or before each cutoff."""
    days = [date(2020, 1, d) for d in (2, 3, 6, 7)]
    usable = R.ny_instant([date(2020, 1, d) for d in (3, 6, 7, 8)], time(0))
    obs = R.Obs(obs_date=days, usable_ns=usable, value=np.array([1.0, 2.0, 3.0, 4.0]))
    cut = R.ny_instant([date(2020, 1, d) for d in (2, 3, 6, 7, 8)], R.MARK_TIME)
    got = R.as_of(obs, cut)
    np.testing.assert_array_equal(got[1:], [1.0, 2.0, 3.0, 4.0])
    assert math.isnan(got[0])
    later = R.Obs(obs_date=days, usable_ns=usable, value=np.array([1.0, 2.0, 99.0, 99.0]))
    np.testing.assert_array_equal(R.as_of(later, cut)[:3], got[:3])
    # a value published exactly at the cutoff is known; one published a nanosecond later is not
    at = R.Obs(obs_date=[days[0]], usable_ns=cut[2:3].copy(), value=np.array([5.0]))
    assert R.as_of(at, cut)[2] == 5.0
    late = R.Obs(obs_date=[days[0]], usable_ns=cut[2:3] + 1, value=np.array([5.0]))
    assert math.isnan(R.as_of(late, cut)[2])


def test_publication_lag_rules() -> None:
    """TGA: next federal business day (Columbus Day skipped); TFF: Monday after release."""
    assert R.next_fed_business_day([date(2021, 10, 8)]) == [date(2021, 10, 12)]
    assert R.next_fed_business_day([date(2024, 12, 31)]) == [date(2025, 1, 2)]
    assert R.next_monday([date(2024, 3, 1), date(2024, 3, 4)]) == [
        date(2024, 3, 4),
        date(2024, 3, 11),
    ]
    obs = R.obs_next_day([date(2020, 1, 6)], np.array([1.0]))
    cut = R.ny_instant([date(2020, 1, 6), date(2020, 1, 7)], R.MARK_TIME)
    got = R.as_of(obs, cut)
    assert math.isnan(got[0])
    assert got[1] == 1.0
    epu = R.obs_next_day([date(2020, 1, 6)], np.array([1.0]), extra_days=1)
    assert math.isnan(R.as_of(epu, cut)[1])


def test_market_states_use_returns_up_to_the_mark_only() -> None:
    """Changing returns after session i leaves every state at i unchanged."""
    rng = np.random.default_rng(1)
    r = [rng.normal(0, 5, 300) for _ in range(3)]
    base = R.master_states(*r)
    for i in (25, 150, 280):
        r2 = [x.copy() for x in r]
        for x in r2:
            x[i + 1 :] += 50.0
        new = R.master_states(*r2)
        for k, v in base.items():
            np.testing.assert_array_equal(new[k][: i + 1], v[: i + 1], err_msg=k)
    assert np.isclose(base["zn_ret20"][19], r[2][:20].sum())
    assert np.isclose(base["slope_2s10s_chg20"][40], (r[0] - r[2])[21:41].sum())


def test_diff_obs_never_crosses_a_group_and_waits_for_both_ends() -> None:
    """A change is NaN across a benchmark switch and usable when its later end is."""
    days = [date(2020, 1, 1) + timedelta(days=k) for k in range(6)]
    usable = np.array([10, 20, 30, 25, 50, 60], dtype=np.int64)
    obs = R.Obs(obs_date=days, usable_ns=usable, value=np.arange(6, dtype=float))
    d = R.diff_obs(obs, 2, ["a", "a", "a", "b", "b", "b"])
    assert np.isnan(d.value[:2]).all()
    assert d.value[2] == 2.0
    assert np.isnan(d.value[3])
    assert np.isnan(d.value[4])
    assert d.value[5] == 2.0
    assert d.usable_ns[3] == 25
    assert d.usable_ns[4] == 50


def test_same_contract_returns_never_span_two_contracts() -> None:
    """The return of t uses the previous session's front, priced on both sessions."""
    import pandas as pd  # noqa: PLC0415 (test-local)

    d = [date(2020, 1, k) for k in (6, 7, 8)]
    px = pd.DataFrame(
        {
            "session_date": [d[0], d[0], d[1], d[1], d[2]],
            "instrument_id": [1, 2, 1, 2, 2],
            "px": [100.0, 200.0, 101.0, 210.0, 220.0],
        }
    )
    front = pd.Series([1, 2, 2], index=d)
    ret = R.same_contract_returns(px, front)
    assert math.isnan(ret.iloc[0])
    assert np.isclose(ret.iloc[1], math.log(101 / 100))
    assert np.isclose(ret.iloc[2], math.log(220 / 210))


# ------------------------------------------------------------------ trailing terciles


def test_terciles_are_trailing_and_match_brute_force() -> None:
    """Labels at D come from the 750 valid values ending at D; none before 750 values exist."""
    rng = np.random.default_rng(2)
    x = rng.normal(size=1200)
    x[rng.choice(1200, 60, replace=False)] = np.nan
    lab, dfn = R.tercile_labels(x)
    pos = np.flatnonzero(np.isfinite(x))
    assert not dfn[: pos[748] + 1].any()
    assert dfn[pos[749]]
    for j in (749, 800, 1000, len(pos) - 1):
        w = x[pos[j - 749 : j + 1]]
        pr = ((w < x[pos[j]]).sum() + 0.5 * (w == x[pos[j]]).sum()) / 750
        want = 1 if pr > 2 / 3 else (-1 if pr < 1 / 3 else 0)
        assert lab[pos[j]] == want
    y = x.copy()
    y[1000:] = rng.normal(size=200) * 10
    lab2, _ = R.tercile_labels(y)
    np.testing.assert_array_equal(lab2[:1000], lab[:1000])
    assert not dfn[np.isnan(x)].any()


def test_ties_fall_in_the_middle_and_rotation_keeps_positions() -> None:
    """A flat stretch is neither top nor bottom; a rotation keeps the NaN pattern and values."""
    x = np.zeros(900)
    lab, dfn = R.tercile_labels(x)
    assert dfn[749:].all()
    assert (lab == 0).all()
    rng = np.random.default_rng(3)
    z = rng.normal(size=1000)
    z[[5, 500]] = np.nan
    rot = R.rotate_valid(z, 300)
    assert np.isnan(rot[[5, 500]]).all()
    assert sorted(rot[np.isfinite(rot)]) == sorted(z[np.isfinite(z)])


# ------------------------------------------------------------------ walk-forward machine


def _labels(n: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    lab = rng.choice(np.array([-1, 0, 1], dtype=np.int8), size=(n, len(R.STATE_NAMES)))
    dfn = np.ones_like(lab, dtype=bool)
    dfn[:100] = False
    lab[:100] = 0
    return lab, dfn


def test_cell_gross_and_cost_match_brute_force() -> None:
    """H5 gross = sum of returns over (D, D+5] per entry; cost = netted orders of the cell."""
    mkt = _market(400)
    lab, dfn = _labels(400, 4)
    cells = R.build_cells(lab, dfn, mkt)
    zn = R.INSTRUMENTS.index("ZN")
    c = (3 * 2 + 0) * 2 * len(R.INSTRUMENTS) + 1 * len(R.INSTRUMENTS) + zn  # state 3, top, H5
    assert R.col_key(c) == f"{R.STATE_NAMES[3]}/top/H5/ZN"
    r = mkt.r[:, R.BASES.index("ZN")]
    ent = np.flatnonzero(cells.entries[:, c])
    assert (lab[ent, 3] == 1).all()
    gross = np.zeros(400)
    units = np.zeros(400)
    for d in ent:
        gross[d + 1 : d + 6] += r[d + 1 : d + 6]
        units[d : d + 5] += 1
    np.testing.assert_allclose(cells.gross[:, c], gross)
    side = mkt.side[:, R.BASES.index("ZN")]
    roll = mkt.roll[:, R.BASES.index("ZN")]
    prev = np.r_[0.0, units[:-1]]
    want = side * np.abs(units - prev) + roll * np.minimum(units, prev)
    np.testing.assert_allclose(cells.cost[:, c], want)


def test_book_ledger_cost_equals_explicit_orders_at_a_roll() -> None:
    """At a roll mark the held units are sold in the old contract and bought in the new one."""
    mkt = _market(130)
    zn = R.BASES.index("ZN")
    t = int(np.flatnonzero(mkt.roll[:, zn] > 0)[0])
    q = np.zeros((130, len(R.BASES)))
    q[t - 1, zn] = 2.0  # held into the roll mark
    q[t, zn] = 3.0  # held after it
    _, cost = R.book_ledger(q, mkt)
    side = mkt.side[t, zn]
    assert np.isclose(cost[t], side * (2.0 + 3.0))  # sell 2 old, buy 3 new
    q2 = q.copy()
    q2[t, zn] = -1.0
    _, cost2 = R.book_ledger(q2, mkt)
    assert np.isclose(cost2[t], side * (2.0 + 1.0))
    assert np.isclose(cost[t - 1], side * 2.0)
    assert np.isclose(cost[t + 1], side * 3.0)


def test_nw_auto_matches_desk_cost() -> None:
    """The column-wise NW t equals desk_cost.nw_t on each column's own window."""
    rng = np.random.default_rng(5)
    x = rng.normal(0.1, 1.0, (700, 4))
    mask = np.ones_like(x, dtype=bool)
    mask[:200, 1] = False
    mask[:650, 3] = False
    t = R.nw_auto_t(np.where(mask, x, 0.0), mask)
    for j in range(4):
        assert np.isclose(t[j], desk_cost.nw_t(x[mask[:, j], j]))


def test_training_uses_only_earlier_years_and_sizes_equal_risk() -> None:
    """Training for year Y is unchanged when P&L of Y and later changes; held cells <= 1 unit."""
    n = 2000
    mkt = _market(n, seed=6)
    lab, dfn = _labels(n, 7)
    cells = R.build_cells(lab, dfn, mkt)
    y = int(mkt.year[1300])
    e = int(np.searchsorted(mkt.year, y))
    tr = R.train_year(cells, mkt.year, y)
    gross = cells.gross.copy()
    gross[e:] += 100.0
    cost = cells.cost.copy()
    cost[e:] *= 7.0
    ent = cells.entries.copy()
    ent[e:] = True
    moved = R.Cells(
        entries=ent, held_prev=cells.held_prev, gross=gross, cost=cost, start=cells.start
    )
    tr2 = R.train_year(moved, mkt.year, y)
    np.testing.assert_array_equal(tr.k, tr2.k)
    np.testing.assert_array_equal(tr.sign, tr2.sign)
    np.testing.assert_array_equal(tr.halves, tr2.halves)
    np.testing.assert_allclose(tr.t, tr2.t, equal_nan=True)
    # sizing on a forced selection: equal risk, at most one unit per cell
    elig = np.zeros(len(tr.t), dtype=bool)
    picks = [5, 48 + 17, 96 + 40]
    elig[picks] = True
    sd = np.full(len(tr.t), np.nan)
    sd[picks] = [1.0, 2.0, 4.0]
    forced = R.Train(
        sign=tr.sign, t=np.where(elig, 3.0, np.nan), k=tr.k, sd=sd, halves=tr.halves, eligible=elig
    )
    held = R.select_year(forced, y)
    assert len(held) == 3
    risk = {h.col: h.weight * h.sd for h in held}
    assert np.allclose(list(risk.values()), next(iter(risk.values())))
    q = R.book_positions(cells, mkt, held)
    assert np.abs(q).sum(1).max() <= len(held) + 1e-9
    for h in held:
        units = R.HORIZONS[R.col_info(h.col)[2]] * h.weight
        assert units <= 1.0 + 1e-12


def test_one_cell_per_state_and_test_entries_in_the_test_year_only() -> None:
    """Selection keeps the highest t per state; the book trades only that year's entries."""
    n = 1500
    mkt = _market(n, seed=8)
    lab, dfn = _labels(n, 9)
    cells = R.build_cells(lab, dfn, mkt)
    per = len(R.INSTRUMENTS) * 2 * len(R.HORIZONS)
    elig = np.zeros(len(R.STATE_NAMES) * per, dtype=bool)
    elig[[3, 7, per + 1]] = True
    t = np.full(len(elig), np.nan)
    t[[3, 7, per + 1]] = [2.6, 3.1, 2.9]
    sd = np.where(elig, 1.0, np.nan)
    ones = np.ones(len(elig), dtype=np.int64)
    tr = R.Train(sign=ones, t=t, k=0 * ones, sd=sd, halves=elig, eligible=elig)
    y = int(mkt.year[800])
    held = R.select_year(tr, y)
    assert sorted(h.col for h in held) == [7, per + 1]
    q = R.book_positions(cells, mkt, held)
    first = int(np.searchsorted(mkt.year, y))
    assert np.abs(q[:first]).sum() == 0
    last = int(np.searchsorted(mkt.year, y + 1))
    assert np.abs(q[last + 5 :]).sum() == 0


def test_footprint_overlap() -> None:
    """An operation on session i blocks H1 entries at i-1 and H5 entries at i-5..i-1."""
    i = 20
    fp = [((i - 1) * R.DAY + R.MARK_MIN, i * R.DAY + 11 * 60)]
    np.testing.assert_array_equal(np.flatnonzero(R.footprint_overlap(40, 1, fp)), [i - 1])
    np.testing.assert_array_equal(
        np.flatnonzero(R.footprint_overlap(40, 5, fp)), np.arange(i - 5, i)
    )


# ------------------------------------------------------------------ seal and post-pass refusal


def test_csv_reader_stops_before_the_seal(tmp_path: Path) -> None:
    """Rows after the last readable date are never parsed; out-of-order files are refused."""
    p = tmp_path / "x.csv"
    p.write_text("# source\ndate,v\n2024-12-30,1\n2024-12-31,2\n2025-01-02,3\n2025-01-03,oops\n")
    df = R.read_csv_sealed(p, date(2024, 12, 31), "date")
    assert list(df["v"]) == ["1", "2"]
    assert R.LOADED["csv:x.csv"] == "2024-12-31"
    bad = tmp_path / "y.csv"
    bad.write_text("date,v\n2024-01-02,1\n2023-01-01,2\n")
    with pytest.raises(ValueError, match="date order"):
        R.read_csv_sealed(bad, date(2024, 12, 31), "date")
    with pytest.raises(R.SealError):
        R.guard("z", [date(2025, 1, 1)], date(2024, 12, 31))


def test_years_after_2024_and_post_pass_refused_by_default(tmp_path: Path) -> None:
    """Sealed years need the flag; the flag is refused without its preconditions."""
    with pytest.raises(ValueError, match="sealed"):
        R.make_config((2024, 2025), post_pass=False)
    assert R.make_config(None, post_pass=False).data_end == date(2024, 12, 31)
    cfg = R.make_config(None, post_pass=True)
    assert cfg.test_years == (2025, 2026)
    assert cfg.data_end == date(2026, 11, 30)
    res, out = tmp_path / "results.json", tmp_path / "postpass.json"
    with pytest.raises(R.PostPassRefusedError, match="gate 3"):
        R.check_post_pass_allowed(res, out, builds_agree=False)
    with pytest.raises(R.PostPassRefusedError, match="no default-run"):
        R.check_post_pass_allowed(res, out, builds_agree=True)
    clean = {"max_latest": "2024-12-31"}
    res.write_text(
        json.dumps({"verdict": {"gate1_pass": True, "gate2_pass": False}, "seal": clean})
    )
    with pytest.raises(R.PostPassRefusedError, match="did not pass"):
        R.check_post_pass_allowed(res, out, builds_agree=True)
    res.write_text(json.dumps({"verdict": {"gate1_pass": True, "gate2_pass": True}, "seal": clean}))
    R.check_post_pass_allowed(res, out, builds_agree=True)
    out.write_text("{}")
    with pytest.raises(R.PostPassRefusedError, match="already used"):
        R.check_post_pass_allowed(res, out, builds_agree=True)
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])  # refused before anything is read


def test_written_results_stay_inside_the_seal() -> None:
    """results.json: every source's latest date < 2025-01-01; trials finite and ok."""
    path = HERE / R.OUT_RESULTS
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    loaded = res["seal"]["latest_date_loaded"]
    assert loaded
    assert max(loaded.values()) <= "2024-12-31"
    assert res["seal"]["max_latest"] < "2025-01-01"
    assert res["config"]["data_end"] == "2024-12-31"
    assert max(res["config"]["test_years"]) <= 2024
    assert res["config"]["post_pass_read"] is False
    assert not (HERE / R.OUT_POSTPASS).exists()
    rows = [json.loads(x) for x in (HERE / R.OUT_TRIALS).read_text().splitlines()]
    assert rows
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert r["candidate_id"] == "STATEWF-1/H1/b48u"
        assert r["run_id"] == "claude-r1-20261210"
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
