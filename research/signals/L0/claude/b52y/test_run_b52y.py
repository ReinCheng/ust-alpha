"""Known-answer tests of CLOCKEXEC-1 build Y (``run_b52y.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b52y -q``. Synthetic data, except the
``localdata`` tests: one reruns the frozen machine and checks that the held lists equal the frozen
ones and that k = 1 reproduces the frozen 0.58 / 1.04; one reads the written outputs. The
synthetic tests fix: the k query is the frozen query at k = 1; fills at T+-5 use the close of the
bar starting T-6 and of the first bar starting at or after T+4; the expanded ledger equals the
frozen ledger at k = 1, moves orders to T-k / T+k, and falls back to the frozen fill when a quiet
price is missing; the release stress nets like the ledger; the P0 cost and quote freshness.
"""

import importlib.util
import json
import math
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b52y.py"
    spec = importlib.util.spec_from_file_location("run_b52y_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


# ------------------------------------------------------------------ fill bars


def test_slot_sql_k1_is_the_frozen_query() -> None:
    """The k query is the frozen query at k = 1 and moves both bar windows by k."""
    assert R.slot_sql(1) == F._SLOT_SQL
    s5 = R.slot_sql(5)
    assert "m BETWEEN slot - 60 AND slot - 6) AS pre_px" in s5
    assert "m BETWEEN slot + 4 AND slot + 29) AS post_px" in s5
    with pytest.raises(ValueError, match="k must be"):
        R.slot_sql(0)


def _bars(root: Path, day: date, release_min: int, skip: set[int]) -> None:
    """Minute bars T-60..T+29 of one contract; close = 1000 + minute offset from T."""
    rows = []
    for off in range(-60, 30):
        if off in skip:
            continue
        m = release_min + off
        ny = datetime(day.year, day.month, day.day, m // 60, m % 60, tzinfo=R.NY)
        rows.append(
            {
                "session_date": day,
                "instrument_id": 7,
                "ts": pd.Timestamp(ny.astimezone(UTC)),
                "close": 1000.0 + off,
            }
        )
    part = root / f"year={day.year}"
    part.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_parquet(part / "bars.parquet", index=False)


@pytest.mark.parametrize(
    ("k", "skip", "pre_off", "post_off"),
    [
        (1, set(), -2, 0),  # frozen: close of the bar starting T-2 (price at T-1) and at T
        (5, set(), -6, 4),  # price at T-5 = close of bar T-6; price at T+5 = close of bar T+4
        (5, {-6, 4}, -7, 5),  # missing bars: last earlier bar, first later bar
        (2, set(), -3, 1),
        (10, set(), -11, 9),
    ],
)
def test_fill_bars_at_offset(
    tmp_path: Path, k: int, skip: set[int], pre_off: int, post_off: int
) -> None:
    """Fills at T+-k read the right bars; the frozen query is restored after."""
    day = date(2020, 3, 10)
    _bars(tmp_path, day, 510, skip)
    with R.fills_at(k):
        out = F.slot_prices(tmp_path, "ts", F.Slots((510,)), date(2020, 12, 31))
    assert len(out) == 1
    assert out["pre_px"].iloc[0] == 1000.0 + pre_off
    assert out["post_px"].iloc[0] == 1000.0 + post_off
    assert R.slot_sql(1) == F._SLOT_SQL  # restored


# ------------------------------------------------------------------ execution ledger


def _base(name: str, n: int, s: int, rng: np.random.Generator) -> object:
    return F.make_base(
        name,
        r=rng.normal(size=n),
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, 0.1),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.zeros((n, 1), dtype=np.int64),
        pre=rng.normal(size=(s, n)),
        post=rng.normal(size=(s, n)),
    )


def _setup(k: int) -> tuple[dict[str, object], object, object, object]:
    rng = np.random.default_rng(7)
    n, slots = 12, F.Slots((510, 780))
    bases = {b: _base(b, n, 2, rng) for b in F.BASES}
    # ZN: a W2 event (entry mark d-1, exit T-k) on session 4 slot 0; a W3 event on session 6 slot 1
    zn = F.BASE_INDEX["ZN"]
    legs = F.LegEvents(
        base=np.array([zn, zn, zn], dtype=np.int64),
        kind=np.array([F.KIND_PRE, F.KIND_POST, F.KIND_MM], dtype=np.int64),
        a=np.array([3, 6, 1], dtype=np.int64),
        b=np.array([4, 6, 3], dtype=np.int64),
        d=np.array([4, 6, 2], dtype=np.int64),
        slot=np.array([0, 1, -1], dtype=np.int64),
        size=np.array([0.5, -0.3, 0.2]),
    )
    pre = {b: rng.normal(size=(2, n)) if k > 1 else bases[b].pre for b in F.BASES}
    post = {b: rng.normal(size=(2, n)) if k > 1 else bases[b].post for b in F.BASES}
    return bases, slots, legs, R.Fills(k=k, pre=pre, post=post)


def test_expanded_ledger_equals_frozen_at_k1() -> None:
    """At k = 1 the expanded ledger is the frozen ledger, value for value."""
    bases, slots, legs, fills = _setup(1)
    want = F.ledger([bases[b] for b in F.BASES], legs, 12, slots)
    bx, xs, s = R.expanded(bases, slots, fills)
    lx, counts = R.exec_legs(legs, fills, s)
    got = F.ledger([bx[b] for b in F.BASES], lx, 12, xs)
    np.testing.assert_array_equal(got[0], want[0])
    np.testing.assert_array_equal(got[1], want[1])
    assert counts == {"fallback_pre": 0, "fallback_post": 0, "legs_pre": 1, "legs_post": 1}


def test_expanded_ledger_uses_quiet_minute_prices_and_falls_back() -> None:
    """At k = 5 the T-5 / T+5 P&L and minutes are used; a missing quiet price keeps the frozen."""
    bases, slots, legs, fills = _setup(5)
    bx, xs, s = R.expanded(bases, slots, fills)
    lx, _ = R.exec_legs(legs, fills, s)
    gross, cost = F.ledger([bx[b] for b in F.BASES], lx, 12, xs)
    zn = bases["ZN"]
    assert gross[4] == pytest.approx(0.5 * fills.pre["ZN"][0, 4])
    assert gross[6] == pytest.approx(-0.3 * fills.post["ZN"][1, 6])
    frozen_cost = F.ledger([bases[b] for b in F.BASES], legs, 12, slots)[1]
    np.testing.assert_allclose(cost, frozen_cost)  # same orders, different minutes, no overlap
    # order minutes: exit at T-5 = 08:25, entry at T+5 = 13:05
    assert xs.array[lx.slot[0]] - 1 == 510 - 5
    assert xs.array[lx.slot[1]] + 1 == 780 + 5
    # a missing quiet-minute price falls back to the frozen T-1 fill and minute
    fills.pre["ZN"][0, 4] = np.nan
    bx, xs, s = R.expanded(bases, slots, fills)
    lx, counts = R.exec_legs(legs, fills, s)
    gross, _ = F.ledger([bx[b] for b in F.BASES], lx, 12, xs)
    assert gross[4] == pytest.approx(0.5 * zn.pre[0, 4])
    assert xs.array[lx.slot[0]] - 1 == 510 - 1
    assert counts["fallback_pre"] == 1


def test_release_stress_nets_and_skips_marks() -> None:
    """Orders netting to zero at one minute and mark orders carry no stress."""
    rng = np.random.default_rng(3)
    n, slots = 6, F.Slots((510,))
    bases = [_base(b, n, 1, rng) for b in F.BASES]
    zn, zt = F.BASE_INDEX["ZN"], F.BASE_INDEX["ZT"]
    # two ZN W2 exits that net to zero at the same minute; one ZT W3 entry; one ZN mark leg
    legs = F.LegEvents(
        base=np.array([zn, zn, zt, zn], dtype=np.int64),
        kind=np.array([F.KIND_PRE, F.KIND_PRE, F.KIND_POST, F.KIND_MM], dtype=np.int64),
        a=np.array([1, 1, 3, 0], dtype=np.int64),
        b=np.array([2, 2, 3, 2], dtype=np.int64),
        d=np.array([2, 2, 3, 1], dtype=np.int64),
        slot=np.array([0, 0, 0, -1], dtype=np.int64),
        size=np.array([0.4, -0.4, 0.25, 1.0]),
    )
    rate = {r: np.array([0.5]) for r in F.TREASURY}
    tick_bp = {r: np.full(n, 2.0) for r in F.TREASURY}
    out = R.release_stress(bases, legs, n, slots, rate=rate, tick_bp=tick_bp)
    np.testing.assert_allclose(out, [0, 0, 0, 0.25 * 0.5 * 2.0, 0, 0])


def test_stress_rows_order() -> None:
    """Rate rows follow the expanded slot table: T-k, T+k, T-1, T+1."""
    slots = F.Slots((510, 780))
    rates = {
        (r, off): {510: 10.0 * off + 1, 780: 10.0 * off + 2}
        for r in F.TREASURY
        for off in (-5, 5, -1, 1)
    }
    got = R.stress_rows(rates, 5, slots)["ZN"]
    np.testing.assert_array_equal(got, [-49, -48, 51, 52, -9, -8, 11, 12])


# ------------------------------------------------------------------ step 0


def _quotes(bid: float, ask: float, bq: int, aq: int, t: int = 0) -> object:
    return R.Quotes(
        np.array([t], dtype=np.int64),
        np.array([bid]),
        np.array([ask]),
        np.array([bq], dtype=np.int64),
        np.array([aq], dtype=np.int64),
        np.array([True]),
    )


def test_p0_ticks_inside_and_over_the_touch() -> None:
    """P0 pays half a tick inside the touch and one more tick for the rest."""
    tick = 1 / 64
    q = _quotes(110.0, 110.0 + tick, 10, 10)
    assert R.p0_ticks(1, 5, q, 0, tick) == pytest.approx(0.5)
    assert R.p0_ticks(-1, 20, q, 0, tick) == pytest.approx(1.0)  # 10 at 0.5, 10 at 1.5


def test_quotes_at_is_as_of_and_fresh() -> None:
    """A quote is used only at or after its time and for at most 30 s."""
    q = _quotes(110.0, 110.0 + 1 / 64, 10, 10, t=100 * R.NS)
    assert q.at(99 * R.NS) == -1  # nothing before
    assert q.at(100 * R.NS) == 0
    assert q.at(130 * R.NS) == 0
    assert q.at(131 * R.NS) == -1  # older than 30 s


def test_make_quotes_rejects_off_grid_and_crossed() -> None:
    """Off-grid and locked or crossed quotes are invalid."""
    qf = pd.DataFrame(
        {
            "ts_recv": pd.to_datetime([1, 2, 3], unit="s", utc=True),
            "bid_px_00": [110.0, 110.0 + 1 / 200, 110.0],
            "ask_px_00": [110.0 + 1 / 64, 110.0 + 1 / 64, 110.0],
            "bid_sz_00": [5, 5, 5],
            "ask_sz_00": [5, 5, 5],
        }
    )
    q = R.make_quotes(qf, 1 / 64)
    assert q.ok.tolist() == [True, False, False]


def test_ny_ns_is_new_york_time() -> None:
    """Decision instants are New York wall-clock minutes (EDT and EST)."""
    got = pd.Timestamp(R.ny_ns(date(2026, 3, 11), 510), tz="UTC")
    assert got == pd.Timestamp("2026-03-11 12:30", tz="UTC")  # EDT
    got = pd.Timestamp(R.ny_ns(date(2026, 1, 13), 510), tz="UTC")
    assert got == pd.Timestamp("2026-01-13 13:30", tz="UTC")  # EST


# ------------------------------------------------------------------ local data


def _have_data() -> bool:
    return (DATA_DIR / "panels" / "rates_1m").exists()


@pytest.mark.localdata
def test_held_identical_and_frozen_sharpe_reproduced_at_k1() -> None:
    """The frozen machine's held lists equal the frozen file; k = 1 gives 0.5792 / 1.0405."""
    if not _have_data():
        pytest.skip("local data absent")
    cfg = F.make_config(None, post_pass=False)
    inp = F.load_inputs(cfg)
    mach = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=cfg.test_years,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    frozen = json.loads(R.FROZEN_RESULTS.read_text())
    assert R.assert_held_identical(mach.held, frozen) > 0
    fills = R.Fills(
        k=1,
        pre={b: inp.bases[b].pre for b in F.BASES},
        post={b: inp.bases[b].post for b in F.BASES},
    )
    zero = {(r, o): {int(m): 0.0 for m in inp.slots.array} for r in F.TREASURY for o in (-1, 1)}
    tick_bp = {r: np.ones(inp.cal.n) for r in F.TREASURY}
    bk = R.exec_book(inp, mach.held, fills, fixed=zero, measured=zero, tick_bp=tick_bp)
    np.testing.assert_array_equal(bk.net, mach.net["full"])
    for p, want in R.FROZEN_SHARPE.items():
        got = F.sharpe(bk.net[np.isin(inp.cal.year, list(R.PERIODS[p]))])
        assert round(got, 4) == want


@pytest.mark.localdata
def test_written_outputs() -> None:
    """Seal, reproduction, trial rows and no local paths in the written files."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["held"]["identical_to_frozen"]
    assert res["k1_reproduces_frozen_max_abs_diff"] <= 1e-12
    k1 = res["variants"]["k1"]["net"]
    assert k1["2013-2018"]["sharpe"] == 0.5792
    assert k1["2019-2024"]["sharpe"] == 1.0405
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    for r in rows:
        assert validate_trial(r) == []
        assert r["run_id"] == "claude-r0-20261210"
        assert r["cost_id"] == "desk-v1+tick-v1"
        assert math.isfinite(r["value"])
    assert {"CLOCKEXEC-1/K5/b52y", "CLOCKEXEC-1/K5S/b52y"} <= {r["candidate_id"] for r in rows}
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b52y.py"):
        f = HERE / name
        if f.exists():
            text = f.read_text()
            assert "/" + "Users" not in text
            assert "/" + "tmp" not in text
