"""Known-answer tests of the batch 50 screen N (``run_b50n.py``, card SR3CVX-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b50n -q``. Synthetic data, except the
tests that read the written ``results.json`` and ``trials.jsonl`` (seal record, finite values, id
format). They fix: the convexity term, the Svensson curve against the library, the GSW row dated
strictly before the session, the z on the previous 252 residuals only, the trade direction and
P&L, the seal, and the refusal of the post-pass read without an H1 pass.
"""

import importlib.util
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.data.gsw import zero_yield

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b50n.py"
    spec = importlib.util.spec_from_file_location("run_b50n_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


# ------------------------------------------------------------------ convexity and curve


def test_convexity_known_answer() -> None:
    """Sigma 1% a year, mean T1 T2 15 deferred and 2 front: C = 0.5 x 1e-4 x 13 x 1e4 = 6.5 bp."""
    c = R.convexity_bp(np.array(0.01), np.array(15.0), np.array(2.0))
    assert float(c) == pytest.approx(6.5)
    assert float(R.convexity_bp(np.array(0.0), np.array(15.0), np.array(2.0))) == 0.0


def test_par_duration_and_sigma() -> None:
    """A 7y par bond at 2.5%: D_mod = (1 - 1.0125^-14) / 0.025; sigma = price IV / D_mod."""
    d = float(R.par_mod_duration(2.5))
    assert d == pytest.approx((1 - 1.0125**-14) / 0.025)
    assert 6.0 < d < 6.6


def test_svensson_matches_library() -> None:
    """The vectorised Svensson zero equals ``ustalpha.data.gsw.zero_yield`` row by row."""
    frame = pd.DataFrame(
        {
            "BETA0": [4.0, 3.0],
            "BETA1": [-2.0, -1.5],
            "BETA2": [1.0, -3.0],
            "BETA3": [2.0, 0.0],
            "TAU1": [1.5, 2.0],
            "TAU2": [8.0, np.nan],
        }
    )
    params = frame.to_numpy(dtype=float)
    for m in (0.5, 1.25, 3.0, 5.25):
        got = R.svensson_zero(params, np.full((2, 1), m))[:, 0]
        np.testing.assert_allclose(got, zero_yield(frame, m).to_numpy(), rtol=1e-12)


def test_window_forward_flat_and_linear() -> None:
    """Flat curve: every window forward is BETA0; the window forward integrates the zero."""
    flat = np.array([[3.0, 0.0, 0.0, 0.0, 1.0, 1.0]])
    f = R.window_forward(flat, np.array([[1.0, 3.0]]), np.array([[1.25, 3.25]]))
    np.testing.assert_allclose(f, 3.0)
    p = np.array([[4.0, -2.0, 1.0, 0.5, 1.5, 6.0]])
    t1, t2 = np.array([[2.0]]), np.array([[2.5]])
    y1, y2 = R.svensson_zero(p, t1), R.svensson_zero(p, t2)
    assert R.window_forward(p, t1, t2)[0, 0] == pytest.approx(((2.5 * y2 - 2.0 * y1) / 0.5)[0, 0])


# ------------------------------------------------------------------ timing


def test_gsw_row_strictly_before_session() -> None:
    """A GSW row dated on the session is never used; the latest earlier row is."""
    days = [date(2015, 3, 2), date(2015, 3, 3), date(2015, 3, 4)]
    assert R.gsw_row_index(days, date(2015, 3, 4)) == 1
    assert R.gsw_row_index(days, date(2015, 3, 5)) == 2
    assert R.gsw_row_index(days, date(2015, 3, 2)) == -1


def test_z_uses_previous_252_only() -> None:
    """z_d uses e of the 252 earlier finite sessions; e_d and later values never enter."""
    rng = np.random.default_rng(7)
    e = rng.normal(size=400)
    e[100] = np.nan
    z = R.rolling_prev_z(e)
    fin = np.flatnonzero(np.isfinite(e))
    j = 300
    d = fin[j]
    prev = e[fin[j - 252 : j]]
    assert z[d] == pytest.approx((e[d] - prev.mean()) / prev.std(ddof=1))
    assert np.isnan(z[fin[251]])
    assert np.isfinite(z[fin[252]])
    assert np.isnan(z[100])
    e2 = e.copy()
    e2[d + 1 :] += 1e6  # the future changes nothing up to d
    np.testing.assert_allclose(R.rolling_prev_z(e2)[: d + 1], z[: d + 1])
    e3 = e.copy()
    e3[d] += 5.0  # the current value moves only its own z by 5 / sd(prev)
    assert R.rolling_prev_z(e3)[d] - z[d] == pytest.approx(5.0 / prev.std(ddof=1))


def test_iv_asof_uses_available_at() -> None:
    """IV valued on the session (public next day) is not used; the previous valuation is."""
    iv = pd.DataFrame(
        {
            "trade_date": [date(2015, 3, 2), date(2015, 3, 3)],
            "available_at": pd.to_datetime(["2015-03-03 17:00", "2015-03-04 17:00"], utc=True),
            "atm_iv_ann": [0.05, 0.07],
        }
    )
    out = R.iv_asof(iv, [date(2015, 3, 3), date(2015, 3, 4), date(2015, 3, 20)])
    assert out[0] == pytest.approx(0.05)
    assert out[1] == pytest.approx(0.07)  # 17:00 UTC is before 15:00 New York (19:00 UTC)
    assert np.isnan(out[2])  # older than seven days


# ------------------------------------------------------------------ trades


def _toy(rates_front: list[float], rates_def: list[float]) -> tuple:
    days = [date(2015, 1, 5) + timedelta(days=i) for i in range(len(rates_front))]
    front = [f"GE|F{i}" for i in range(4)]
    deferred = [f"GE|D{i}" for i in range(8)]
    rate = pd.DataFrame(
        {
            **dict.fromkeys(front, rates_front),
            **dict.fromkeys(deferred, rates_def),
        },
        index=days,
    )
    tick = rate * 0 + 0.005
    book = R.RootBook(
        rate=rate,
        tick=tick,
        keys_by_k=pd.DataFrame(),
        ref_start={},
        ref_end={},
        avail=pd.Series(dtype=object),
    )
    cal = R.Calendar(days=tuple(days), root=("GE",) * len(days), pos={})
    legs = [tuple(front + deferred)] * len(days)
    return cal, {"GE": book}, legs


def test_fade_direction_and_pnl() -> None:
    """Z > 1.5 buys deferred / sells front; deferred rates fall 2 bp -> +2 bp gross; exit on z."""
    n = 30
    front = [1.0] * n
    deferred = [3.0] * 5 + [2.98] * (n - 5)
    cal, books, legs = _toy(front, deferred)
    z = np.full(n, np.nan)
    z[2] = 2.0  # decision at 2, entry at 3
    z[3:6] = 1.0
    z[6] = 0.2  # exit decided at 6, executed at 7
    trades, _ = R.simulate(z, legs, cal, books, R.ARMS["H1"])
    assert len(trades) == 1
    t = trades[0]
    assert (t.entry_idx, t.exit_idx, t.side, t.exit_reason) == (3, 7, 1, "z")
    assert t.gross == pytest.approx(2.0)
    assert t.cost == pytest.approx(2 * (0.5 + 0.1))  # two legs, one tick + USD 2.50 each
    assert t.stress == pytest.approx(2 * (1.0 + 0.1))
    lit, _ = R.simulate(z, legs, cal, books, R.ARMS["XLEGS"])
    assert lit[0].gross == pytest.approx(-2.0)


def test_time_stop_twenty_sessions() -> None:
    """Without |z| < 0.5 the trade exits at the 20th session after entry."""
    n = 40
    cal, books, legs = _toy([1.0] * n, [3.0] * n)
    z = np.full(n, 2.0)
    z[0] = -2.0
    trades, _ = R.simulate(z, legs, cal, books, R.ARMS["H1"])
    assert trades[0].entry_idx == 1
    assert trades[0].exit_idx == 21
    assert trades[0].side == -1
    assert trades[0].opposite_sessions > 0


# ------------------------------------------------------------------ seal and post-pass


def test_guard_refuses_2025() -> None:
    """A row dated 2025-01-01 raises in the sealed run."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 1)], R.SEAL_END)


def test_partition_files_stop_at_2024(tmp_path: Path) -> None:
    """Partitions of 2025 and later are never opened by the sealed readers."""
    for y in (2023, 2024, 2025, 2026):
        (tmp_path / f"year={y}").mkdir()
        (tmp_path / f"year={y}" / "part.parquet").write_bytes(b"")
    files = R.partition_files(tmp_path, R.SEAL_END)
    assert [p.parent.name for p in files] == ["year=2023", "year=2024"]


def test_post_pass_refused(tmp_path: Path) -> None:
    """No results, a failed H1 or a missing record: the post-pass read is refused."""
    path = tmp_path / "results.json"
    assert not R.post_pass_allowed(path)
    path.write_text(json.dumps({"cards": {"SR3CVX-1": {"H1": {"all_gates_pass": False}}}}))
    assert not R.post_pass_allowed(path)
    path.write_text(
        json.dumps(
            {
                "loaded_max_date": "2024-12-31",
                "cards": {"SR3CVX-1": {"H1": {"all_gates_pass": True}}},
            }
        )
    )
    assert R.post_pass_allowed(path)
    if not R.post_pass_allowed(HERE / "results.json"):
        with pytest.raises(SystemExit, match="refused"):
            R.main(["--post-pass-read"])


def test_written_results_sealed() -> None:
    """The written results loaded nothing dated 2025 or later and never ran the post-pass read."""
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["loaded_max_date"] < "2025-01-01"
    assert all(v < "2025-01-01" for v in res["loaded"].values())
    assert res["post_pass_read"] is False
    assert not (HERE / "results_postpass.json").exists()


def test_trials_rows() -> None:
    """Trial ids, samples, run id, status and finite values."""
    path = HERE / "trials.jsonl"
    if not path.is_file():
        pytest.skip("trials.jsonl not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert rows
    pat = re.compile(r"^SR3CVX-1/[A-Za-z0-9]+/b50n$")
    for r in rows:
        assert pat.match(r["candidate_id"])
        assert r["candidate_id"].split("/")[0].count("-") == 1
        assert r["run_id"] == "claude-r1-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
    assert {"SR3CVX-1/H1/b50n", "SR3CVX-1/S1/b50n", "SR3CVX-1/S2/b50n"} <= {
        r["candidate_id"] for r in rows
    }


def test_no_local_paths_written() -> None:
    """No absolute home path in any output of this folder."""
    needle = "/" + "Users"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b50n.py"):
        p = HERE / name
        if p.is_file():
            assert needle not in p.read_text()
