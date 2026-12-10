"""Known-answer tests of the ETFWF-1 build A (``run_b54a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b54a -q``. Synthetic data, except the
``localdata`` tests that read the written ``results.json`` and ``trials.jsonl``. They fix: the flow
at t uses only shares and NAV dated <= t; the event day is the session after t; the trailing sd ends
at t-1; no input or return is dated on or after 2025-01-01; CLOCKWF-1's 1.0405 is reproduced.
"""

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b54a.py"
    spec = importlib.util.spec_from_file_location("run_b54a_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
F = M.F


def _days(*ds: str) -> np.ndarray:
    return np.array(ds, dtype="datetime64[D]")


def _etf_frame(n: int, ticker: str, seed: int, start: str = "2008-01-02") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start, periods=n).to_numpy(dtype="datetime64[D]")
    shares = 1e6 + np.cumsum(rng.normal(0, 1e4, n))
    nav = 100 + np.cumsum(rng.normal(0, 0.1, n))
    return pd.DataFrame({"date": dates, "ticker": ticker, "shares": shares, "nav": nav})


# ------------------------------------------------------------------ flow


def test_fund_flow_known_answer() -> None:
    """flow[k] = (S_k - S_k-1) x NAV_k-1 x D x 1e-4; a null previous NAV gives 0; join at 250."""
    shares = np.array([100.0, 110.0, 105.0, 105.0])
    nav = np.array([50.0, np.nan, 60.0, 61.0])
    flow, joined = M.fund_flow(shares, nav, 17.0, join_obs=2)
    np.testing.assert_allclose(flow, [0.0, 10 * 50 * 17e-4, 0.0, 0.0])
    np.testing.assert_array_equal(joined, [False, False, True, True])
    tbt, _ = M.fund_flow(np.array([1.0, 3.0]), np.array([10.0, 10.0]), -34.0)
    assert tbt[1] == pytest.approx(2 * 10 * -34e-4)  # creations of the -2x fund sell duration


def test_flow_at_t_uses_only_data_dated_up_to_t() -> None:
    """Changing shares or NAV after date t leaves F and z at every date <= t unchanged."""
    etf = pd.concat([_etf_frame(1100, "TLT", 1), _etf_frame(1000, "TLH", 2, "2008-03-03")])
    etf = etf.sort_values(["ticker", "date"]).reset_index(drop=True)
    base = M.segment_series(etf, "LONG", list(M.FUNDS))
    cut = base.dates[600]
    later = etf["date"].to_numpy(dtype="datetime64[D]") > cut
    bumped = etf.assign(
        shares=np.where(later, etf["shares"] * 3.0, etf["shares"]),
        nav=np.where(later, etf["nav"] * 0.5, etf["nav"]),
    )
    alt = M.segment_series(bumped, "LONG", list(M.FUNDS))
    k = int(np.searchsorted(alt.dates, cut, side="right"))
    np.testing.assert_array_equal(alt.dates[:k], base.dates[:k])
    np.testing.assert_allclose(alt.flow[:k], base.flow[:k])
    np.testing.assert_allclose(alt.z[:k], base.z[:k], equal_nan=True)
    assert not np.allclose(alt.flow[k:], base.flow[k:])


def test_missing_date_gives_zero_and_the_next_difference_spans_the_gap() -> None:
    """A fund absent on a grid date contributes 0; its next flow is the two-day difference."""
    d = _days("2010-01-04", "2010-01-05", "2010-01-06")
    a = pd.DataFrame({"date": d, "ticker": "TLT", "shares": [10.0, 12.0, 15.0], "nav": 1.0})
    b = pd.DataFrame(
        {"date": d[[0, 2]], "ticker": "TLH", "shares": [20.0, 26.0], "nav": [2.0, 2.0]}
    )
    etf = pd.concat([a, b], ignore_index=True)
    flows: dict[str, np.ndarray] = {}
    for f, rows in etf.groupby("ticker"):
        flows[str(f)], _ = M.fund_flow(
            rows["shares"].to_numpy(), rows["nav"].to_numpy(), M.FUNDS[str(f)][1], join_obs=0
        )
    np.testing.assert_allclose(flows["TLT"], [0, 2 * 17e-4, 3 * 17e-4])
    np.testing.assert_allclose(flows["TLH"], [0, 6 * 2 * 11.5e-4])


def test_trailing_sd_ends_at_t_minus_1() -> None:
    """z_t = F_t / sd(F_t-250..F_t-1): a spike at t does not enter its own sd."""
    rng = np.random.default_rng(7)
    flow = rng.normal(0, 1, 400)
    flow[300] = 50.0
    z = M.trailing_z(flow, 250)
    assert np.isnan(z[:250]).all()
    assert z[300] == pytest.approx(50.0 / np.std(flow[50:300], ddof=1))
    assert z[301] == pytest.approx(flow[301] / np.std(flow[51:301], ddof=1))
    alt = flow.copy()
    alt[301:] = 0.0
    np.testing.assert_allclose(M.trailing_z(alt, 250)[:301], z[:301], equal_nan=True)


def test_split_adjusted_nav_basis(tmp_path: Path) -> None:
    """NAV is divided by the split factor so shares_out_split_adj x NAV is USD (ruling 2)."""
    df = pd.DataFrame(
        {
            "date": [date(2017, 10, 13), date(2017, 10, 16), date(2025, 1, 2)],
            "ticker": ["SPTL", "SPTL", "SPTL"],
            "nav": [70.0, 35.0, 30.0],
            "split_factor_to_current": [2.0, 1.0, 1.0],
            "shares_out_split_adj": [200.0, 200.0, 300.0],
        }
    )
    path = tmp_path / "etf.parquet"
    df.to_parquet(path)
    out = M.load_etf(path, date(2024, 12, 31))
    np.testing.assert_allclose(out["nav"], [35.0, 35.0])
    assert out["date"].max() < np.datetime64("2025-01-01")


# ------------------------------------------------------------------ events and placebo


def test_event_day_is_the_session_after_t() -> None:
    """D = first master session strictly after t (weekend and holiday dates roll forward)."""
    sessions = _days("2020-01-02", "2020-01-03", "2020-01-06", "2020-01-07", "2020-01-08")
    dates = _days("2020-01-02", "2020-01-03", "2020-01-04", "2020-01-05", "2020-01-08")
    fire = np.array([True, False, True, True, True])
    # 01-02 -> 01-03 (index 1); 01-04 and 01-05 (weekend) -> 01-06 once (index 2);
    # 01-08 -> beyond the data: dropped
    np.testing.assert_array_equal(M.event_days(dates, fire, sessions), [1, 2])
    only_session = M.event_days(dates[:1], np.array([True]), sessions)
    assert sessions[only_session[0]] > dates[0]


def test_clocks_from_thresholds() -> None:
    """IN fires at z >= threshold, OUT at z <= -threshold; NaN never fires."""
    sessions = np.arange(
        np.datetime64("2020-01-01"), np.datetime64("2020-01-11"), dtype="datetime64[D]"
    )
    seg = M.Segment(
        name="LONG",
        dates=sessions[:6],
        flow=np.zeros(6),
        z=np.array([np.nan, 1.5, 1.49, -1.5, -3.0, 0.0]),
    )
    segs = dict.fromkeys(M.SEGMENTS, seg)
    clocks = M.clocks_from(segs, sessions, 1.5, dict.fromkeys(M.SEGMENTS, seg.z))
    np.testing.assert_array_equal(clocks["IN_LONG"], [2])
    np.testing.assert_array_equal(clocks["OUT_LONG"], [4, 5])


def test_circular_shift_keeps_values_and_bounds() -> None:
    """The defined span is rotated by an offset in [250, span - 250]; the NaN head stays."""
    z = np.r_[np.full(10, np.nan), np.arange(1000.0)]
    for seed in range(20):
        out, k = M.circular_shift_z(z, np.random.default_rng(seed))
        assert 250 <= k <= 750
        assert np.isnan(out[:10]).all()
        np.testing.assert_array_equal(np.sort(out[10:]), np.arange(1000.0))
        np.testing.assert_array_equal(out[10:], np.roll(np.arange(1000.0), k))


def test_window_spans_and_averaged_path() -> None:
    """V3 runs mark D to mark D+5; overlapping events give one unit, not two."""
    sp = M.window_spans(np.array([2, 4], dtype=np.int64), 5, 12)
    np.testing.assert_array_equal(sp.a, [2, 4])
    np.testing.assert_array_equal(sp.b, [7, 9])
    held = F.Held(
        cell=F.Cell(
            clock="IN_LONG",
            window="V3",
            instrument="ZN",
            sp=sp,
            gross=np.zeros(2),
            cost=np.zeros(2),
            valid=np.ones(2, dtype=bool),
        ),
        year=2020,
        sign=1,
        t=3.0,
        n_train=30,
        sd=1.0,
        conc=1,
        weight=1.0,
        test=np.ones(2, dtype=bool),
    )
    np.testing.assert_array_equal(M.cell_path(held, 12), [0, 0, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0])


# ------------------------------------------------------------------ seal


def test_config_refuses_years_after_2024() -> None:
    """The frozen config used by the run reads through 2024-12-31 and refuses later test years."""
    cfg = F.make_config(M.TEST_YEARS, post_pass=False)
    assert cfg.data_end == date(2024, 12, 31)
    assert date(2024, 12, 31) == M.SEAL_END
    with pytest.raises(ValueError, match="sealed"):
        F.make_config((2024, 2025), post_pass=False)


def test_guard_raises_on_a_2025_row() -> None:
    """The frozen guard refuses any input row dated after the seal."""
    with pytest.raises(F.SealError):
        F.guard("synthetic", [date(2024, 12, 31), date(2025, 1, 2)], date(2024, 12, 31))


# ------------------------------------------------------------------ written outputs


def _results() -> dict:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    return json.loads(path.read_text())


@pytest.mark.localdata
def test_no_return_on_or_after_2025() -> None:
    """Every input of the written run is dated <= 2024-12-31; no test year after 2024."""
    res = _results()
    assert res["seal"]["latest_date_loaded"] <= "2024-12-31"
    assert max(res["seal"]["per_input"].values()) <= "2024-12-31"
    assert "etf_shares" in res["seal"]["per_input"]
    assert res["config"]["data_end"] == "2024-12-31"
    assert max(res["config"]["test_years"]) == 2024
    assert res["data"]["last_session"] < "2025-01-01"
    assert not res["config"]["post_pass_read"]


@pytest.mark.localdata
def test_clockwf1_reproduced() -> None:
    """The frozen CLOCKWF-1 book recomputed in this run gives 2019-2024 Sharpe 1.0405."""
    res = _results()
    assert res["periods"]["2019-2024"]["vs_clockwf1"]["clockwf1_sharpe"] == pytest.approx(1.0405)
    assert res["frozen_machine_sha256"] == M.FROZEN_SHA


@pytest.mark.localdata
def test_trials_valid_and_files_clean() -> None:
    """Trial rows validate; no local path, no tmp path in the written files."""
    res = _results()
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    for r in rows:
        assert validate_trial(r) == []
        assert r["run_id"] == "claude-r0-20261210"
        assert r["cost_id"] == "desk-v1+tick-v1"
        assert r["candidate_id"].startswith("ETFWF-1/")
        assert r["candidate_id"].endswith("/b54a")
        assert math.isfinite(r["value"])
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    assert res["data"]["cells_defined"] == 216
    for p in HERE.iterdir():
        if p.suffix in {".py", ".json", ".jsonl"}:
            text = p.read_text()
            assert "/" + "Users" not in text
            assert "/" + "tmp/" not in text
            assert "/" + "private/" not in text
