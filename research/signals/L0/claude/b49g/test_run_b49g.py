"""Known-answer tests of the batch 49b screen G (``run_b49g.py``, card REBALDR-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b49g -q``. Synthetic data, except the
tests that read the written ``results.json`` and ``trials.jsonl`` (seal record, finite values, id
format). They fix: the weight tracker (month-end reset only); the clipped and unclipped position
and the month-end flat days; that a position uses only data up to its 15:00 mark; the daily
mark-to-market, costs per unit of change and the roll; the seal; and the refusal of the post-pass
read by default.
"""

import hashlib
import importlib.util
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b49g.py"
    spec = importlib.util.spec_from_file_location("run_b49g_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


G = _load()


# ------------------------------------------------------------------ tracker and position


def test_tracker_known_answer_no_trigger_reset() -> None:
    """ES +10% then +5%, ZN flat: w drifts and is never reset before month end."""
    r_es = np.array([0.0, 0.10, 0.05, 0.0, 0.0])
    rank = np.array([10, 9, 8, 7, 6])
    w = G.drift_weight(r_es, np.zeros(5), rank)
    w1 = 0.66 / 1.06
    w2 = w1 * 1.05 / (w1 * 1.05 + (1 - w1))
    assert w[0] == pytest.approx(0.60)
    assert w[1] == pytest.approx(w1)
    assert w[2] == pytest.approx(w2)  # far beyond any REBALTH threshold, still no reset
    assert w[4] == pytest.approx(w2)


def test_tracker_resets_only_after_month_end() -> None:
    """The last session of a month keeps its drifted weight; the next session starts at 0.60."""
    r_es = np.array([0.0, 0.10, 0.0, 0.0])
    r_zn = np.array([0.0, 0.0, 0.0, 0.08])
    rank = np.array([1, 0, 5, 4])
    w = G.drift_weight(r_es, r_zn, rank)
    assert w[1] == pytest.approx(0.66 / 1.06)  # drifted at the month-end mark
    assert w[2] == pytest.approx(0.60)  # reset after it
    assert w[3] == pytest.approx(0.60 / (0.60 + 0.40 * 1.08))


def test_positions_clip_flat_days_and_s2() -> None:
    """Position = clip((w - 0.60) / 0.02, -1, 1); zero on ranks 0-2 and on the last session."""
    w = np.array([0.61, 0.65, 0.57, 0.59, 0.70, 0.70, 0.70, 0.62])
    rank = np.array([9, 8, 7, 6, 2, 1, 0, 5])
    x = G.positions(w, rank, clip=True)
    assert x.tolist() == pytest.approx([0.5, 1.0, -1.0, -0.5, 0.0, 0.0, 0.0, 0.0])
    x2 = G.positions(w, rank, clip=False)
    assert x2.tolist() == pytest.approx([0.5, 2.5, -1.5, -0.5, 0.0, 0.0, 0.0, 0.0])


def test_position_uses_only_data_up_to_its_mark() -> None:
    """Changing any return after session k leaves the positions of sessions <= k unchanged."""
    rng = np.random.default_rng(7)
    n = 60
    r_es = rng.normal(0, 0.01, n)
    r_zn = rng.normal(0, 0.004, n)
    rank = np.array([(20 - k % 21) for k in range(n)], dtype=np.int64)
    x = G.positions(G.drift_weight(r_es, r_zn, rank), rank, clip=False)
    for k in (5, 17, 33, 50):
        e2, z2 = r_es.copy(), r_zn.copy()
        e2[k + 1 :] = rng.normal(0, 0.05, n - k - 1)
        z2[k + 1 :] = rng.normal(0, 0.05, n - k - 1)
        x2 = G.positions(G.drift_weight(e2, z2, rank), rank, clip=False)
        assert np.array_equal(x[: k + 1], x2[: k + 1])


# ------------------------------------------------------------------ book arithmetic


def _marks(n: int, *, roll_at: int | None = None, missing: int | None = None) -> object:
    inst = np.full(n, 7, dtype=np.int64)
    roll = np.zeros(n, dtype=bool)
    nxt = np.full(n, -1, dtype=np.int64)
    nxt_px = np.full(n, np.nan)
    mark = 100.0 + np.arange(n, dtype=float)
    if roll_at is not None:
        roll[roll_at] = True
        inst[roll_at + 1 :] = 8
        nxt[roll_at] = 8
        nxt_px[roll_at] = 50.0
        mark[roll_at + 1 :] = 50.0 + 2.0 * np.arange(1, n - roll_at)
    has = np.ones(n, dtype=bool)
    if missing is not None:
        has[missing] = False
        inst[missing] = -1
        mark[missing] = np.nan
    return G.B.RootMarks(
        root="ZN",
        has=has,
        inst=inst,
        mark=mark,
        prev=np.r_[np.nan, mark[:-1]],
        roll_out=roll,
        next_inst=nxt,
        next_px=nxt_px,
        dv01=np.full(n, 8.0),
    )


DAYS = [date(2015, 3, 2) + timedelta(days=k) for k in range(10)]


def test_book_known_answer_and_costs() -> None:
    """Gross realized at the next mark; a change of u costs u one-way orders."""
    rm = _marks(6)
    target = np.array([0.5, 1.0, -0.5, -0.5, 0.0, 0.0])
    bk = G.run_book(rm, target, one_way=0.1, days=DAYS[:6])
    # marks rise by 1.0 point a session: 100 price bp / 8 = 12.5 yield bp per unit
    assert bk.gross.tolist() == pytest.approx([0.0, 6.25, 12.5, -6.25, -6.25, 0.0])
    assert bk.turnover.tolist() == pytest.approx([0.5, 0.5, 1.5, 0.0, 0.5, 0.0])
    assert bk.cost.tolist() == pytest.approx([0.05, 0.05, 0.15, 0.0, 0.05, 0.0])
    assert bk.x.tolist() == pytest.approx(target.tolist())
    one_side = G.B.stress_rt("ZN", DAYS[2], 8.0) / 2
    assert bk.stress[2] == pytest.approx(1.5 * one_side)
    assert bk.gaps == 0


def test_book_ignores_later_marks_for_earlier_pnl() -> None:
    """The gross booked at session j depends only on marks <= j."""
    rm = _marks(6)
    target = np.array([1.0, 1.0, 1.0, 1.0, 0.0, 0.0])
    a = G.run_book(rm, target, one_way=0.1, days=DAYS[:6])
    rm2 = _marks(6)
    rm2.mark[4:] += 30.0
    b = G.run_book(rm2, target, one_way=0.1, days=DAYS[:6])
    assert np.array_equal(a.gross[:4], b.gross[:4])
    assert b.gross[4] != a.gross[4]


def test_book_roll_closes_old_and_opens_new() -> None:
    """On a roll mark: |x_old| + |x_new| orders; the next holding starts at the new mark."""
    rm = _marks(6, roll_at=2)
    target = np.array([1.0, 1.0, 0.5, 0.5, 0.0, 0.0])
    bk = G.run_book(rm, target, one_way=0.1, days=DAYS[:6])
    assert bk.turnover[2] == pytest.approx(1.5)
    assert bk.roll_turnover[2] == pytest.approx(1.0)
    assert bk.gross[2] == pytest.approx(12.5)  # old contract to its roll mark
    assert bk.gross[3] == pytest.approx(0.5 * (52.0 - 50.0) * 100 / 8)  # new contract
    assert bk.gaps == 0


def test_book_carries_through_a_missing_mark() -> None:
    """No mark of the traded root: no trade, P&L spans to the next mark."""
    rm = _marks(6, missing=2)
    target = np.array([1.0, 1.0, -1.0, 1.0, 0.0, 0.0])
    bk = G.run_book(rm, target, one_way=0.1, days=DAYS[:6])
    assert bk.carried == 1
    assert bk.x[2] == 1.0
    assert bk.turnover[2] == 0.0
    assert bk.gross[3] == pytest.approx(2 * 12.5)


def test_window_stats_flat_boundary_and_ratios() -> None:
    """Per-turnover figures and the gross / cost ratio; a non-flat boundary raises."""
    rm = _marks(6)
    target = np.array([1.0, 1.0, 0.0, 0.0, 0.0, 0.0])
    bk = G.run_book(rm, target, one_way=0.1, days=DAYS[:6])
    st = G.window_stats(bk, DAYS[:6], DAYS[0], DAYS[5])
    assert st["turnover_units"] == pytest.approx(2.0)
    assert st["gross_per_turnover"] == pytest.approx(25.0 / 2.0)
    assert st["gross_per_round_trip"] == pytest.approx(25.0)
    assert st["gross_over_cost"] == pytest.approx(25.0 / 0.2)
    assert st["active_days"] == 2
    held = G.run_book(rm, np.array([1.0, 1.0, 1.0, 1.0, 0.0, 0.0]), one_way=0.1, days=DAYS[:6])
    with pytest.raises(AssertionError):
        G.window_stats(held, DAYS[:6], DAYS[0], DAYS[2])


# ------------------------------------------------------------------ seal and post-pass flag


def test_guard_refuses_dates_after_end() -> None:
    """Rows after the seal raise."""
    with pytest.raises(G.B.SealError):
        G.B.guard("x", [date(2024, 12, 31), date(2025, 1, 1)], G.SEAL_END)


def test_post_pass_read_refused_by_default() -> None:
    """The default config reads nothing after 2024; the flag is off unless given."""
    assert G.parse_args([]).post_pass_read is False
    cfg = G.make_config()
    assert cfg.end == date(2024, 12, 31)
    assert not cfg.post_pass
    assert max(hi for _, hi in cfg.windows.values()) <= date(2024, 12, 31)
    pp = G.make_config(post_pass=True)  # configuration only: nothing is read here
    assert pp.end == date(2026, 11, 30)
    assert min(lo for lo, _ in pp.windows.values()) >= date(2025, 1, 1)
    assert G.parse_args(["--post-pass-read"]).post_pass_read is True


def test_base_code_pinned() -> None:
    """Screen E's code is the hashed version."""
    assert hashlib.sha256(G.BASE_PATH.read_bytes()).hexdigest() == G.BASE_SHA


def _results() -> dict[str, object]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    out: dict[str, object] = json.loads(path.read_text())
    return out


def test_results_sealed() -> None:
    """The written run loaded nothing dated 2025 or later."""
    res = _results()
    assert res["post_pass_read"] is False
    assert str(res["loaded_max_date"]) < "2025-01-01"
    loaded = res["loaded"]
    assert isinstance(loaded, dict)
    assert loaded
    assert all(str(v) < "2025-01-01" for v in loaded.values())


def test_trials_rows() -> None:
    """Trial ids, status, run id, samples and finite values."""
    path = HERE / "trials.jsonl"
    if not path.exists():
        pytest.skip("trials.jsonl not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert rows
    pat = re.compile(r"^[A-Z0-9]+-[0-9]+/[A-Za-z0-9]+/b49g$")
    for r in rows:
        assert pat.match(r["candidate_id"]), r["candidate_id"]
        assert r["candidate_id"].split("/")[0].count("-") == 1
        assert r["status"] == "ok"
        assert r["run_id"] == "claude-r0-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
    assert {r["candidate_id"] for r in rows} == {
        "REBALDR-1/H1/b49g",
        "REBALDR-1/S1/b49g",
        "REBALDR-1/S2/b49g",
    }
