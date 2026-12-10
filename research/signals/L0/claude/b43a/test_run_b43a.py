"""Known-answer, no-lookahead and seal tests of the batch 43 screen A (XFLOW-1, EVBETA-1)."""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal

_PATH = Path(__file__).resolve().parent / "run_b43a.py"
_SPEC = importlib.util.spec_from_file_location("run_b43a", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
rb = importlib.util.module_from_spec(_SPEC)
sys.modules["run_b43a"] = rb
_SPEC.loader.exec_module(rb)

NS = rb.NS
G = len(rb.GRID)


def _tape(ts_s: list[int], cl: list[float], vol: list[float], sess: list[int]) -> object:
    return rb.Tape(
        ts=np.asarray(ts_s, dtype=np.int64) * NS,
        cl=np.asarray(cl, dtype=float),
        vol=np.asarray(vol, dtype=float),
        sess=np.asarray(sess, dtype=np.int64),
    )


# ------------------------------------------------------------------ seal


def test_check_seal_raises_on_2025() -> None:
    """Any session on or after 2025-01-01 fails the run."""
    with pytest.raises(AssertionError, match="sealed"):
        rb.check_seal([rb.day_num(date(2024, 12, 31)), rb.day_num(date(2025, 1, 1))])
    rb.check_seal([rb.day_num(date(2024, 12, 31))])


def test_read_tape_refuses_sealed_year() -> None:
    """A 2025 partition is never opened."""
    with pytest.raises(AssertionError, match="sealed"):
        rb.read_tape("ZN", 2025, pd.DataFrame({"front": [], "rolled": []}))


@pytest.mark.localdata
def test_latest_loaded_session_is_before_seal() -> None:
    """Reading the last open year loads nothing dated 2025-01-01 or later."""
    base = rb.DATA_DIR / "norm" / "v1" / "ohlcv-1s" / "root=ZT" / "year=2024"
    if not base.is_dir():
        pytest.skip("local 1-second data absent")
    tape = rb.read_tape("ZT", 2024, rb.front_table("ZT"))
    assert len(tape.sess) > 0
    assert rb.num_day(int(tape.sess.max())) < rb.SEAL
    assert max(rb.SEALED_MAX) < rb.SEAL


def test_results_record_the_seal() -> None:
    """The written run loaded no session after 2024-12-31."""
    p = _PATH.parent / "results.json"
    if not p.is_file():
        pytest.skip("not run yet")
    res = json.loads(p.read_text())
    assert date.fromisoformat(res["max_session_loaded"]) < rb.SEAL


def test_trials_schema() -> None:
    """Candidate ids have exactly three parts and the batch run id."""
    p = _PATH.parent / "trials.jsonl"
    if not p.is_file():
        pytest.skip("not run yet")
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    assert rows
    for r in rows:
        parts = r["candidate_id"].split("/")
        assert len(parts) == 3
        assert parts[0] in {"XFLOW-1", "EVBETA-1"}
        assert parts[2] == "b43a"
        assert r["run_id"] == "claude-r0-20261209"
        assert r["sample"] in {"development", "validation", "recent"}
        assert r["cost_id"] == "desk-v1"
        assert np.isfinite(r["value"])


# ------------------------------------------------------------------ tape helpers


def test_tick_signs_keep_last_sign_and_reset_per_session() -> None:
    """Zero changes keep the last sign; each session starts at 0."""
    cl = np.array([100.0, 100.5, 100.5, 100.0, 100.0, 101.0, 101.0])
    sess = np.array([1, 1, 1, 1, 1, 2, 2])
    assert rb.tick_signs(cl, sess).tolist() == [0.0, 1.0, 1.0, -1.0, -1.0, 0.0, 0.0]


def test_window_flow_counts_bars_in_half_open_window() -> None:
    """Flow over [T - 600 s, T) uses bars starting in that window only."""
    t = 50_000
    tape = _tape([t - 700, t - 600, t - 1, t], [100.0, 101.0, 100.0, 101.0], [5, 2, 3, 7], [1] * 4)
    f = rb.window_flow(tape, "ZN", np.array([t * NS]), 600)
    dv = rb.dv01_contract_usd(np.array([101.0, 100.0]), "ZN") / 1000.0
    assert f[0] == pytest.approx(2 * dv[0] - 3 * dv[1])


def test_fill_entry_never_uses_a_price_before_the_decision() -> None:
    """No trade between decision and entry: wait up to 60 s; else skip."""
    tape = _tape([100, 130, 200], [1.0, 2.0, 3.0], [1, 1, 1], [1, 1, 1])
    q = np.array([1, 1])
    px, te = rb.fill_entry(tape, q, np.array([110, 110]) * NS, np.array([120, 145]) * NS)
    assert px[0] == 2.0  # bar at 130 is the first at or after 120 (within 60 s)
    assert px[1] == 2.0  # bar at 130 is after the decision 110 and before 145
    px2, _ = rb.fill_entry(tape, np.array([1]), np.array([131]) * NS, np.array([135]) * NS)
    assert np.isnan(px2[0])  # last bar precedes the decision; next trade 65 s after E
    assert te[0] == 130 * NS


def test_fill_entry_skips_after_wait() -> None:
    """The first trade more than 60 s after E is not a fill."""
    tape = _tape([100, 300], [1.0, 2.0], [1, 1], [1, 1])
    px, _ = rb.fill_entry(tape, np.array([1]), np.array([150]) * NS, np.array([200]) * NS)
    assert np.isnan(px[0])


def test_dy_bp_sign() -> None:
    """A price rise is a yield fall."""
    assert rb.dy_bp(101.0, 100.0, "ZN") == pytest.approx(-1e4 * 0.01 / rb.DURATION["ZN"])


def test_infer_tick_on_grid() -> None:
    """Changes on the 1/64 grid with one 1/64 step give 1/64."""
    cl = 120 + np.array([0, 1, 3, 2, 6]) / 64
    assert rb.infer_tick(cl, np.ones(5, np.int64)) == 1 / 64


# ------------------------------------------------------------------ XFLOW-1


def _cal(**kw: object) -> object:
    base: dict[str, object] = {
        "bls": frozenset(),
        "rel1000": frozenset(),
        "rel1000_uncertain": 0,
        "fomc": frozenset(),
        "auctions": {},
        "buybacks_2024": frozenset(),
        "data_quality": frozenset(),
    }
    return rb.Calendars(**(base | kw))


def test_grid_masks_release_and_settlement() -> None:
    """BLS day: 08:40 and 08:50 out of history; 14:40 not tradable with a 10-minute hold."""
    d = date(2015, 3, 6)
    hist, trade = rb.grid_masks(np.array([rb.day_num(d)]), _cal(bls=frozenset({d})), frozenset())
    g = {t: i for i, t in enumerate(rb.GRID)}
    assert not hist[0, g[rb.hms("08:40")]]
    assert not hist[0, g[rb.hms("08:50")]]
    assert hist[0, g[rb.hms("09:00")]]
    assert hist[0, g[rb.hms("14:40")]]
    assert not trade["H1"][0, g[rb.hms("14:40")]]  # exit 14:51 meets 14:45-15:05
    assert trade["H1"][0, g[rb.hms("14:30")]]
    assert not trade["S1"][0, g[rb.hms("14:20")]]


def test_neighbours() -> None:
    """Maturity-order neighbours inside the session's root set."""
    full = rb.ROOTS
    no_tn = [r for r in rb.ROOTS if r != "TN"]
    assert rb.neighbours("ZT", full) == ["ZF"]
    assert rb.neighbours("ZN", full) == ["ZF", "TN"]
    assert rb.neighbours("ZN", no_tn) == ["ZF", "ZB"]
    assert rb.neighbours("UB", full) == ["ZB"]


def _xflow_data(n: int = 30, r: int = 3, seed: int = 1) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    flow = rng.normal(0, 1, (n, G, r))
    dy = rng.normal(0, 1, (n, G, r))
    return flow, dy


def test_xflow_fits_use_only_earlier_sessions() -> None:
    """Changing session i (or later) never changes session i's fitted sd(e)."""
    flow, dy = _xflow_data()
    hist = np.ones((30, G), dtype=bool)
    pres = np.ones((30, 3), dtype=bool)
    a = rb.xflow_signals(flow, dy, hist, pres)
    f2, d2 = flow.copy(), dy.copy()
    f2[25:] *= 5.0
    d2[25:] += 3.0
    b = rb.xflow_signals(f2, d2, hist, pres)
    np.testing.assert_allclose(a.sd_e[:26], b.sd_e[:26])
    np.testing.assert_allclose(a.z[:25], b.z[:25])
    np.testing.assert_allclose(a.e[:25], b.e[:25])
    assert np.isnan(a.z[:20]).all()  # no 20-session history yet
    assert np.isfinite(a.z[20:]).all()


def test_xflow_signals_assert_causal() -> None:
    """Row-level causality on a (session, grid) time index via ``assert_causal``."""
    n, r = 26, 3
    flow, dy = _xflow_data(n, r, seed=2)
    days = pd.date_range("2015-01-05", periods=n, freq="B", tz="UTC")
    idx = pd.DatetimeIndex([d + pd.Timedelta(seconds=s) for d in days for s in rb.GRID])
    cols = {f"f{k}": flow[:, :, k].ravel() for k in range(r)} | {
        f"y{k}": dy[:, :, k].ravel() for k in range(r)
    }
    frame = pd.DataFrame(cols, index=idx)

    def fn(df: pd.DataFrame) -> pd.DataFrame:
        day = df.index.normalize()
        ud = day.unique()
        m = len(ud)
        f = np.full((m, G, r), np.nan)
        y = np.full((m, G, r), np.nan)
        si = ud.get_indexer(day)
        gi = np.searchsorted(np.asarray(rb.GRID), (df.index - day).total_seconds().astype(int))
        for k in range(r):
            f[si, gi, k] = df[f"f{k}"].to_numpy()
            y[si, gi, k] = df[f"y{k}"].to_numpy()
        sig = rb.xflow_signals(f, y, np.ones((m, G), bool), np.ones((m, r), bool))
        out = {f"z{k}": sig.z[si, gi, k] for k in range(r)} | {
            f"e{k}": sig.e[si, gi, k] for k in range(r)
        }
        return pd.DataFrame(out, index=df.index).fillna(-999.0)

    assert_causal(fn, frame, cut_points=4)


def test_xflow_triggers_known_answer() -> None:
    """|z| >= 3 with e against the push and |e| >= sd(e) fires; same-sign e does not."""
    z = np.array([[[3.5, 3.5, -3.2, 2.9]]])
    e = np.array([[[-0.5, 0.5, 0.45, -0.9]]])
    sig = rb.XflowSignal(z=z, e=e, sd_e=np.array([[0.4, 0.4, 0.4, 0.4]]), root_set=np.ones((1, 4)))
    assert rb.xflow_triggers(sig)[0, 0].tolist() == [True, False, True, False]


def test_xflow_beta_and_residual_known_answer() -> None:
    """Root 0's flow equals S / 3 and dy is collinear: I = 0, e = 0, no trigger."""
    n = 22
    rng = np.random.default_rng(3)
    base = rng.normal(0, 1, (n, G))
    flow = np.stack([base, base, base], axis=2)
    common = rng.normal(0, 1, (n, G))
    dy = np.stack([common, 2 * common, 3 * common], axis=2)
    sig = rb.xflow_signals(flow, dy, np.ones((n, G), bool), np.ones((n, 3), bool))
    assert np.nanmax(np.abs(sig.e[21])) < 1e-9
    assert not rb.xflow_triggers(sig).any()


# ------------------------------------------------------------------ EVBETA-1


def test_evbeta_gaps_known_answer() -> None:
    """D15 = 2 m exactly gives b = 2 and u = dy5 - 2 m from the 41st event on."""
    rng = np.random.default_rng(4)
    m = rng.normal(0, 3, 50)
    dy5 = 1.5 * m + rng.normal(0, 0.2, 50)
    d15 = 2.0 * m
    u, sdu, b = rb.evbeta_gaps(m, dy5, d15)
    assert np.isnan(u[:40]).all()
    np.testing.assert_allclose(b[40:], 2.0)
    np.testing.assert_allclose(u[40:], dy5[40:] - 2.0 * m[40:])
    assert sdu[45] == pytest.approx(np.std(dy5[5:45] - 2.0 * m[5:45], ddof=1))


def test_evbeta_gaps_assert_causal() -> None:
    """The gap u and sd(u) of an event depend on earlier events only (its own D15 unused)."""
    rng = np.random.default_rng(5)
    n = 80
    frame = pd.DataFrame(
        {"m": rng.normal(0, 3, n), "dy5": rng.normal(0, 3, n), "d15": rng.normal(0, 3, n)},
        index=pd.date_range("2012-01-02", periods=n, freq="W", tz="UTC"),
    )

    def fn(df: pd.DataFrame) -> pd.DataFrame:
        u, sdu, b = rb.evbeta_gaps(df["m"].to_numpy(), df["dy5"].to_numpy(), df["d15"].to_numpy())
        return pd.DataFrame({"u": u, "sdu": sdu, "b": b}, index=df.index).fillna(-999.0)

    assert_causal(fn, frame)
    base = fn(frame)
    f2 = frame.copy()
    f2.iloc[60, f2.columns.get_loc("d15")] = 1e6  # event 60's own end-of-day move
    np.testing.assert_allclose(fn(f2).iloc[:61].to_numpy(), base.iloc[:61].to_numpy())


# ------------------------------------------------------------------ statistics


def test_floored_t_uses_largest_se() -> None:
    """Floored t is never above the iid t."""
    x = np.random.default_rng(6).normal(0.1, 1, 500)
    assert abs(rb.floored_t(x)) <= abs(rb.iid_t(x)) + 1e-12


def test_holm_known_answer() -> None:
    """Holm on (0.01, 0.04, 0.03): 0.03, 0.06, 0.06."""
    h = rb.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert h == {"a": 0.03, "c": 0.06, "b": 0.06}


def test_leg_change_zero_without_later_trade() -> None:
    """An exit bar not after the entry bar gives a zero change."""
    rd = rb.RootDays(
        root="ZN",
        days=np.array([1, 2]),
        px={},
        raw={900: np.array([101.0, 102.0])},
        tb={900: np.array([5, 50])},
        entry={100: np.array([100.0, 100.0])},
        tentry={100: np.array([10, 10])},
        flow=np.zeros((2, G)),
        front=np.array([1, 1]),
        ticks={},
        tick_day=np.array([1 / 64, 1 / 64]),
    )
    ch = rb.leg_change(rd, np.array([0, 1]), 100, 900)
    assert ch[0] == 0.0
    assert ch[1] == pytest.approx(rb.dy_bp(102.0, 100.0, "ZN"))
