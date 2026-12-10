"""Known-answer tests of the CLOCKEXEC-1 build Z (``run_b52z.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b52z -q``. Synthetic data, except the
``localdata`` tests: one reruns the frozen selection on the local data and checks the held lists
against the frozen results file; one reads the written ``results.json`` and ``trials.jsonl``. The
tests fix: the T-k / T+k fill SQL (k = 1 is the frozen text) and the bars it picks; the k = 1
ledger equals the frozen ledger; release orders carry exactly their stress; the k = 1 fallback; the
P0 tick formula; the frozen 0.58 / 1.04 reproduced at k = 1; seal and privacy of the outputs.
"""

import importlib.util
import json
import math
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b52z.py"
    spec = importlib.util.spec_from_file_location("run_b52z_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


# ------------------------------------------------------------------ fill SQL and bars


def test_slot_sql_k1_is_frozen_and_k5_moves_both_bounds() -> None:
    """The k = 1 SQL is the frozen text; k = 5 moves both bounds; the swap is undone."""
    assert R.slot_sql(1) == F._SLOT_SQL
    s5 = R.slot_sql(5)
    assert "m BETWEEN slot - 60 AND slot - 6)" in s5
    assert "WHERE m BETWEEN slot + 4 AND slot + 29)" in s5
    assert "slot - 2)" not in s5
    with R.fills_at(5):
        assert s5 == F._SLOT_SQL
    assert R.slot_sql(1) == F._SLOT_SQL
    with pytest.raises(ValueError, match="k must be"):
        R.slot_sql(0)


def _bars(tmp_path: Path, day: date, drop: set[int]) -> Path:
    """Minute bars 08:00-11:59 New York; close = bar-start minute of day (as a price)."""
    ny = ZoneInfo("America/New_York")
    starts = [m for m in range(8 * 60, 12 * 60) if m not in drop]
    ts = [datetime.combine(day, datetime.min.time(), ny) + timedelta(minutes=m) for m in starts]
    df = pd.DataFrame(
        {
            "session_date": [day] * len(starts),
            "instrument_id": np.full(len(starts), 7, dtype=np.int64),
            "ts": pd.to_datetime([t.astimezone(UTC) for t in ts], utc=True),
            "close": np.array(starts, dtype=float),
        }
    )
    part = tmp_path / "root=ZN" / f"year={day.year}"
    part.mkdir(parents=True)
    df.to_parquet(part / "bars.parquet", index=False)
    return tmp_path / "root=ZN"


@pytest.mark.parametrize(
    ("k", "drop", "pre", "post"),
    [
        (1, set(), 598.0, 600.0),  # frozen: close of bar T-2 (price at T-1), bar T (price at T+1)
        (5, set(), 594.0, 604.0),  # close of bar T-6 (price at T-5), bar T+4 (price at T+5)
        (10, set(), 589.0, 609.0),
        (5, {594, 604}, 593.0, 605.0),  # missing bars: last known before, first bar after
    ],
)
def test_fill_prices_use_the_right_bars(
    tmp_path: Path, k: int, drop: set[int], pre: float, post: float
) -> None:
    """W2 exits at the last price known at T-k; W3 enters at the close of the bar starting T+k-1."""
    day = date(2020, 3, 4)
    path = _bars(tmp_path, day, drop)
    slots = F.Slots((600,))  # a 10:00 release
    with R.fills_at(k):
        out = F.slot_prices(path, "ts", slots, date(2020, 12, 31))
    assert len(out) == 1
    assert float(out["pre_px"].iloc[0]) == pre
    assert float(out["post_px"].iloc[0]) == post


# ------------------------------------------------------------------ ledger


def _synthetic(seed: int = 3) -> tuple[list[object], object, object, int]:
    rng = np.random.default_rng(seed)
    n = 12
    slots = F.Slots((510, 600))
    bases = []
    for name in ("ZN", "ZF"):
        into = np.full((n, 1), 1, dtype=np.int64)
        after = into.copy()
        after[6, 0] = 2  # roll at the mark of session 6
        into[7:, 0] = 2
        after[7:, 0] = 2
        bases.append(
            F.make_base(
                name,
                r=rng.normal(size=n),
                has_mark=np.ones(n, dtype=bool),
                side=np.full(n, 0.1),
                roll_unit=np.zeros(n),
                into=into,
                after=after,
                pre=rng.normal(size=(2, n)),
                post=rng.normal(size=(2, n)),
            )
        )
    legs = F.LegEvents(
        base=np.array([0, 0, 0, 1, 1, 0, 1], dtype=np.int64),
        kind=np.array(
            [F.KIND_MM, F.KIND_PRE, F.KIND_POST, F.KIND_PRE, F.KIND_MM, F.KIND_POST, F.KIND_POST],
            dtype=np.int64,
        ),
        a=np.array([2, 3, 4, 4, 5, 8, 8], dtype=np.int64),
        b=np.array([5, 4, 4, 5, 9, 8, 8], dtype=np.int64),
        d=np.array([4, 4, 4, 5, 7, 8, 8], dtype=np.int64),
        slot=np.array([0, 0, 1, 1, 0, 0, 1], dtype=np.int64),
        size=np.array([0.5, -0.3, 0.7, 0.2, -0.4, 0.6, -0.25]),
    )
    return bases, legs, slots, n


def test_k1_ledger_equals_frozen_ledger() -> None:
    """With k = 1 and no stress the ledger is bit-identical to the frozen ledger."""
    bases, legs, slots, n = _synthetic()
    g0, c0 = F.ledger(bases, legs, n, slots)
    g1, c1 = R.ledger_k(bases, legs, n, slots, 1)
    assert np.array_equal(g0, g1)
    assert np.array_equal(c0, c1)


def test_k_moves_only_the_order_minute() -> None:
    """Changing k changes the order time stamps, not the gross arithmetic."""
    bases, legs, slots, n = _synthetic()
    g1, c1 = R.ledger_k(bases, legs, n, slots, 1)
    g5, c5 = R.ledger_k(bases, legs, n, slots, 5)
    assert np.array_equal(g1, g5)  # gross comes from the base arrays, not the time stamp
    assert np.allclose(c1, c5)  # no release order nets with another here


def test_release_stress_hits_release_orders_only() -> None:
    """Additive and multiplicative stresses charge exactly the release orders."""
    bases, legs, slots, n = _synthetic()
    _, c0 = R.ledger_k(bases, legs, n, slots, 5)
    rel = {b.name: R.Release(pre_bp=np.full(n, 1.0), post_bp=np.full(n, 10.0)) for b in bases}
    _, cs = R.ledger_k(bases, legs, n, slots, 5, release=rel)
    pre = legs.kind == F.KIND_PRE
    post = legs.kind == F.KIND_POST
    want = np.zeros(n)
    np.add.at(want, legs.d[pre], np.abs(legs.size[pre]) * 1.0)
    np.add.at(want, legs.d[post], np.abs(legs.size[post]) * 10.0)
    assert np.allclose(cs - c0, want)
    mult = {
        b.name: R.Release(pre_bp=np.zeros(n), post_bp=np.zeros(n), pre_mult=2.0, post_mult=3.0)
        for b in bases
    }
    _, cm = R.ledger_k(bases, legs, n, slots, 5, release=mult)
    want_m = np.zeros(n)
    np.add.at(want_m, legs.d[pre], np.abs(legs.size[pre]) * 0.1 * 1.0)
    np.add.at(want_m, legs.d[post], np.abs(legs.size[post]) * 0.1 * 2.0)
    assert np.allclose(cm - c0, want_m)


def test_fallback_fills_only_missing_k_prices() -> None:
    """A missing k price falls back to the k = 1 price; other differences raise."""
    bases, _, _, _ = _synthetic()
    b1 = bases[0]
    pre_k = b1.pre + 1.0
    pre_k[0, 4] = np.nan
    bk = F.make_base(
        b1.name,
        r=b1.r,
        has_mark=b1.has_mark,
        side=b1.side,
        roll_unit=b1.roll_unit,
        into=b1.into,
        after=b1.after,
        pre=pre_k,
        post=b1.post,
    )
    out = R.with_fallback(b1, bk)
    assert out.pre[0, 4] == b1.pre[0, 4]
    assert out.pre[1, 4] == b1.pre[1, 4] + 1.0
    bad = F.make_base(
        b1.name,
        r=b1.r + 1.0,
        has_mark=b1.has_mark,
        side=b1.side,
        roll_unit=b1.roll_unit,
        into=b1.into,
        after=b1.after,
        pre=pre_k,
        post=b1.post,
    )
    with pytest.raises(ValueError, match="differs"):
        R.with_fallback(b1, bad)


# ------------------------------------------------------------------ step 0 helpers


def test_p0_ticks_known_answers() -> None:
    """P0 cost: half-spread plus one tick on the share beyond the touch, sides averaged."""
    assert R.p0_ticks(0.5, 100, 100, 50) == 0.5
    assert math.isclose(R.p0_ticks(0.5, 100, 100, 150), 0.5 + 0.5 * 100 / 150)
    assert math.isclose(R.p0_ticks(1.0, 10, 200, 20), 1.0 + 0.5 * 10 / 20)


def test_ny_instant_is_utc_ns() -> None:
    """A New York wall-clock minute maps to the right UTC instant (daylight time)."""
    t = R.ny_ns(date(2026, 3, 11), 8 * 60 + 29)  # EDT: 12:29 UTC
    assert pd.Timestamp(t, tz="UTC") == pd.Timestamp("2026-03-11 12:29", tz="UTC")


def test_top_book_freshness() -> None:
    """Snapshots use the last record at or before the instant, valid and fresh."""
    tb = R.TopBook(
        t=np.array([0, 10 * R.NS], dtype=np.int64),
        bid=np.array([1.0, 1.0]),
        ask=np.array([2.0, 2.0]),
        bq=np.array([1, 1], dtype=np.int64),
        aq=np.array([1, 1], dtype=np.int64),
        ok=np.array([True, False]),
    )
    assert tb.at(5 * R.NS, R.QUOTE_AGE_NS) == 0
    assert tb.at(12 * R.NS, R.QUOTE_AGE_NS) == -1  # last record invalid
    assert tb.at(-1, R.QUOTE_AGE_NS) == -1


# ------------------------------------------------------------------ local data


@pytest.mark.localdata
def test_held_lists_identical_to_frozen() -> None:
    """The frozen selection on the local data equals the frozen results file, field by field."""
    if not (DATA_DIR / "panels" / "rates_1m").exists():
        pytest.skip("local data absent")
    cfg = F.make_config(list(R.TEST_YEARS), post_pass=False)
    inp = F.load_inputs(cfg)
    mach = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=R.TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    assert R.assert_held_identical(mach.held) > 0
    legs = F.book_legs([h for hs in mach.held.values() for h in hs])
    g, c = R.ledger_k([inp.bases[b] for b in F.BASES], legs, inp.cal.n, inp.slots, 1)
    assert np.array_equal(g - c, mach.net["full"])
    sh = {p: F.period_stats(g - c, inp.cal, ys)["sharpe"] for p, ys in R.PERIODS.items()}
    assert sh == {"2013-2018": 0.5792, "2019-2024": 1.0405}


@pytest.mark.localdata
def test_written_results() -> None:
    """Frozen reproduced at k = 1, selection identical, seal kept, trials valid, no paths."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["frozen_machine_sha256"] == R.FROZEN_SHA
    assert res["selection"]["held_identical_to_frozen"] is True
    assert res["sharpe_table"]["k1_desk_v1"] == {"2013-2018": 0.5792, "2019-2024": 1.0405}
    assert max(res["seal"]["backtest_latest_date_loaded"].values()) <= "2024-12-31"
    assert res["seal"]["step0_window"] == ["2025-12-01", "2026-11-30"]
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    assert {"CLOCKEXEC-1/K5/b52z", "CLOCKEXEC-1/K5S/b52z"} <= {r["candidate_id"] for r in rows}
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
    assert "order_cost" not in text
    assert "side_bp" not in text
