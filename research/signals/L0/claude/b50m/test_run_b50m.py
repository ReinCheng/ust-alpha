"""Known-answer tests of the batch 50 screen M (``run_b50m.py``, card SR3CVX-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b50m -q``. Synthetic data, except the
tests that read the written ``results.json`` and ``trials.jsonl`` (seal record, finite values, id
format, post-pass refusal). They fix: the convexity term, the duration conversion of the vol, the
Svensson curve and window forwards, the GSW row strictly before the session, the z over the
previous 252 values, the trade direction, exits and P&L sign, the sealed GSW reader, the seal and
the refusal of the post-pass read.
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

from ustalpha.data.gsw import load_gsw_curve, zero_yield

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b50m.py"
    spec = importlib.util.spec_from_file_location("run_b50m_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


# ------------------------------------------------------------------ convexity and vol


def test_convexity_known_answer() -> None:
    """Check: convexity known answer."""
    # sigma 1% a year, mean T1T2 16 (back) and 2 (front): 0.5 * 1e-4 * 14 = 7 bp
    c = R.convexity_bp(np.array([0.01]), np.array([16.0]), np.array([2.0]))
    assert c[0] == pytest.approx(7.0)
    # C = 0 with zero vol, and it scales with sigma squared
    assert R.convexity_bp(np.array([0.0]), np.array([16.0]), np.array([2.0]))[0] == 0.0
    c2 = R.convexity_bp(np.array([0.02]), np.array([16.0]), np.array([2.0]))
    assert c2[0] == pytest.approx(28.0)


def test_t1t2_from_reference_dates() -> None:
    """Check: t1t2 from reference dates."""
    d = date(2020, 1, 1)
    n = len(R.FRONT) + len(R.BACK)
    starts = [d + timedelta(days=int(365.25 * k / 4)) for k in range(n)]
    ends = [s + timedelta(days=91) for s in starts]
    grid = R.Grid(
        keys=(tuple(f"K{i}" for i in range(n)),),
        rate_bp=np.zeros((1, n)),
        ref_start=np.array([starts], dtype="datetime64[D]"),
        ref_end=np.array([ends], dtype="datetime64[D]"),
    )
    back, front = R.t1t2_means(grid, [d])
    t1 = np.array([(s - d).days for s in starts]) / 365.25
    t2 = np.array([(e - d).days for e in ends]) / 365.25
    nf = len(R.FRONT)
    assert back[0] == pytest.approx(float((t1 * t2)[nf:].mean()))
    assert front[0] == pytest.approx(float((t1 * t2)[:nf].mean()))


def test_sigma_conversions() -> None:
    """Check: sigma conversions."""
    # zero yield: duration = 7 years
    assert R.sigma_normal(np.array([0.07]), np.array([0.0]))[0] == pytest.approx(0.01)
    y = 5.0
    d = (1 - (1 + 0.025) ** -14) / 0.05
    assert R.sigma_normal(np.array([0.06]), np.array([y]))[0] == pytest.approx(0.06 / d)
    assert R.sigma_literal(np.array([0.06]), np.array([y]))[0] == pytest.approx(0.003)


# ------------------------------------------------------------------ curve


def _params(n: int = 1) -> np.ndarray:
    return np.tile(np.array([4.0, -2.0, 1.5, -1.0, 1.8, 9.0]), (n, 1))


def test_svensson_matches_library() -> None:
    """Check: svensson matches library."""
    frame = pd.DataFrame([dict(zip(R.GSW_PARAMS, _params()[0], strict=True))])
    for m in (0.5, 1.0, 3.7, 10.0):
        mine = R.svensson_zero_pct(_params(), np.array([[m]]))[0, 0]
        assert mine == pytest.approx(float(zero_yield(frame, m).iloc[0]))


def test_window_forward() -> None:
    """Check: window forward."""
    flat = np.array([[3.0, 0.0, 0.0, 0.0, 1.0, 1.0]])
    fw = R.window_forward_bp(flat, np.array([[1.0]]), np.array([[1.25]]))
    assert fw[0, 0] == pytest.approx(300.0)
    # equals the numerical mean of the instantaneous forward d(m z)/dm over the window
    t1, t2 = 3.0, 3.25
    grid = np.linspace(t1, t2, 2001)
    z = R.svensson_zero_pct(_params(), grid[None, :])[0]
    inst = np.gradient(grid * z, grid)
    expect = 100.0 * float(np.trapezoid(inst, grid)) / (t2 - t1)
    got = R.window_forward_bp(_params(), np.array([[t1]]), np.array([[t2]]))[0, 0]
    assert got == pytest.approx(expect, abs=1e-6)


def test_gsw_row_strictly_before_session() -> None:
    """Check: gsw row strictly before session."""
    d = date(2020, 3, 4)
    dates = [d - timedelta(days=2), d - timedelta(days=1), d, d + timedelta(days=1)]
    rows = R.gsw_row_before(dates, [True, True, True, True], [d])
    assert rows[0] == 1  # the row dated d itself is never used
    rows = R.gsw_row_before(dates, [True, False, True, True], [d])
    assert rows[0] == 0  # a row without parameters is skipped
    rows = R.gsw_row_before(dates, [True] * 4, [dates[0]])
    assert rows[0] == -1  # nothing strictly before


def test_gsw_row_published() -> None:
    """Check: gsw row published."""
    av = pd.Series(pd.to_datetime(["2020-01-10", "2020-01-13", "2020-01-14"], utc=True))
    at = pd.Series(pd.to_datetime(["2020-01-13 20:00"], utc=True))
    assert R.gsw_row_published(av, [True, True, True], at)[0] == 1
    assert R.gsw_row_published(av, [True, False, True], at)[0] == 0


# ------------------------------------------------------------------ z


def test_z_uses_previous_252_values() -> None:
    """Check: z uses previous 252 values."""
    rng = np.random.default_rng(7)
    e = rng.normal(size=400)
    e[100] = np.nan
    z = R.rolling_z(e)
    finite = [i for i in range(400) if math.isfinite(e[i])]
    for pos, i in enumerate(finite):
        if pos < 252:
            assert math.isnan(z[i])
            continue
        w = e[finite[pos - 252 : pos]]
        assert z[i] == pytest.approx((e[i] - w.mean()) / w.std(ddof=1))
    assert math.isnan(z[100])
    # causal: a later change leaves earlier z unchanged
    e2 = e.copy()
    e2[350:] += 50.0
    z2 = R.rolling_z(e2)
    np.testing.assert_array_equal(z2[:350], z[:350])


# ------------------------------------------------------------------ trades


def _panel(n: int, back_change: dict[int, float]) -> object:
    keys = tuple(f"F{i}" for i in R.FRONT) + tuple(f"B{i}" for i in R.BACK)
    days = tuple(date(2015, 1, 1) + timedelta(days=i) for i in range(n))
    rates = pd.DataFrame(200.0, index=list(days), columns=list(keys))
    nf = len(R.FRONT)
    for j, dv in back_change.items():
        rates.iloc[j:, nf:] = rates.iloc[j:, nf:] + dv
    nan = np.full(n, np.nan)
    return R.Panel(
        days=days,
        root=("GE",) * n,
        keys=(keys,) * n,
        s_fut=nan,
        s_fwd=nan,
        s_fwd_lag=nan,
        c_normal=nan,
        c_literal=nan,
        sigma_n=nan,
        rates=rates,
        ticks=pd.DataFrame(0.5, index=list(days), columns=list(keys)),
        key_root=dict.fromkeys(keys, "GE"),
    )


def test_fade_direction_exit_and_pnl() -> None:
    """Check: fade direction exit and pnl."""
    p = _panel(30, {2: -1.0})  # deferred rates fall 1 bp into session 2
    z = np.zeros(30)
    z[0] = 2.0  # too steep
    z[1] = 0.1  # inside the exit band at session 1
    trades, _ = R.simulate(p, z, R.ARMS["H1"])
    t = trades[0]
    assert (t.signal_idx, t.entry_idx, t.exit_idx, t.side) == (0, 1, 2, 1)
    assert t.gross == pytest.approx(1.0)  # long deferred earns the fall in deferred rates
    assert t.cost > 0
    assert t.stress > t.cost
    mirror, _ = R.simulate(p, z, R.SENSITIVITIES["H1legslit"])
    assert mirror[0].gross == pytest.approx(-1.0)
    same, _ = R.simulate(p, z, R.SENSITIVITIES["H1samemark"])
    assert (same[0].entry_idx, same[0].exit_idx) == (0, 1)


def test_time_stop_and_seal_drop() -> None:
    """Check: time stop and seal drop."""
    p = _panel(30, {})
    z = np.full(30, -2.0)
    trades, counts = R.simulate(p, z, R.ARMS["H1"])
    assert trades[0].entry_idx == 1
    assert trades[0].exit_idx == 1 + R.MAX_HOLD
    assert trades[0].side == -1
    assert counts["dropped_seal"] == 1  # the next trade cannot exit inside the data


def test_booked_sums_to_net() -> None:
    """Check: booked sums to net."""
    p = _panel(30, {2: -1.0, 3: 0.5})
    z = np.zeros(30)
    z[0] = 2.0
    trades, _ = R.simulate(p, z, R.ARMS["H1"])
    daily = R.full_daily(trades, 30)
    assert daily.sum() == pytest.approx(sum(t.gross - t.cost for t in trades))


# ------------------------------------------------------------------ seal and post-pass


def _gsw_csv(path: Path, days: list[str]) -> None:
    cols = [
        "Date",
        *(f"SVENY{i:02d}" for i in range(1, 31)),
        *(f"SVENPY{i:02d}" for i in range(1, 31)),
        *R.GSW_PARAMS,
    ]
    lines = ['"Note: synthetic"', "", ",".join(cols)]
    lines += [",".join([d, *(["2.5"] * 60), "4", "-2", "1", "0", "1.5", "5"]) for d in days]
    path.write_text("\n".join(lines) + "\n")


def test_sealed_gsw_reader(tmp_path: Path) -> None:
    """Check: sealed gsw reader."""
    full = tmp_path / "full.csv"
    _gsw_csv(full, ["2024-12-30", "2024-12-31", "2025-01-02"])
    got = R.load_gsw_sealed(R.SEAL_END, full)
    assert max(got["date"]).date() == date(2024, 12, 31)
    cut = tmp_path / "cut.csv"
    _gsw_csv(cut, ["2024-12-30", "2024-12-31"])
    pd.testing.assert_frame_equal(got, load_gsw_curve(cut))


def test_guard_raises_after_seal() -> None:
    """Check: guard raises after seal."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 1)], R.SEAL_END)


def test_results_respect_seal() -> None:
    """Check: results respect seal."""
    res = json.loads((HERE / "results.json").read_text())
    assert res["loaded_max_date"] < "2025-01-01"
    assert all(v < "2025-01-01" for v in res["loaded"].values())
    assert res["post_pass_read"] is False
    assert res["run_id"] == "claude-r0-20261210"


def test_post_pass_refused(tmp_path: Path) -> None:
    """Check: post pass refused."""
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"], out_dir=tmp_path)  # no results file
    fail = {"cards": {"SR3CVX-1": {"H1": {"all_gates_pass": False}}}}
    (tmp_path / "results.json").write_text(json.dumps(fail))
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"], out_dir=tmp_path)
    ok = {"cards": {"SR3CVX-1": {"H1": {"all_gates_pass": True}}}}
    (tmp_path / "ok.json").write_text(json.dumps(ok))
    assert R.post_pass_allowed(tmp_path / "ok.json")
    # the real sealed run decides: the read is allowed only if it recorded an H1 pass
    res = json.loads((HERE / "results.json").read_text())
    passed = res["cards"]["SR3CVX-1"]["H1"]["all_gates_pass"] is True
    assert R.post_pass_allowed(HERE / "results.json") is passed


def test_trials_format() -> None:
    """Check: trials format."""
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    pat = re.compile(r"^SR3CVX-1/[A-Za-z0-9]+/b50m$")
    for r in rows:
        assert pat.match(r["candidate_id"])
        assert r["run_id"] == "claude-r0-20261210"
        assert r["status"] == "ok"
        assert r["sample"] in {"development", "validation", "recent"}
        assert r["cost_id"] == "tick-v1"
        assert math.isfinite(r["value"])
    ids = {r["candidate_id"] for r in rows}
    assert {"SR3CVX-1/H1/b50m", "SR3CVX-1/S1/b50m", "SR3CVX-1/S2/b50m"} <= ids


def test_no_local_paths_in_outputs() -> None:
    """Check: no local paths in outputs."""
    needle = "/" + "Users"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b50m.py"):
        assert needle not in (HERE / name).read_text()
