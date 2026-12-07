"""Tests for the EVCRV-1 Amendment 1 independent second screen."""

import hashlib
import importlib.util
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.decisions import CANDIDATE, COST_IDS, SAMPLES
from ustalpha.eval.desk_cost import DeskCost

SCREEN_PATH = Path(__file__).resolve().parent / "screen.py"
OUT_DIR = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")


def _load_screen() -> Any:
    """Load ``screen.py`` by file path so pytest works from any working directory."""
    name = "evcrv1_agy_screen"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCREEN_PATH)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


screen = _load_screen()


def _make_bars_df(
    rows: list[tuple[date, int, int, float, int]],
) -> pd.DataFrame:
    """Build a minimal on-day bar DataFrame from ``(session_date, hour, minute, close, iid)``."""
    recs = []
    for d, hh, mm, close, iid in rows:
        ts_ny = datetime(d.year, d.month, d.day, hh, mm, tzinfo=NY)
        ts_utc = pd.Timestamp(ts_ny).tz_convert("UTC")
        recs.append(
            {
                "ts": ts_utc,
                "session_date": d,
                "instrument_id": iid,
                "symbol": "TEST",
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "volume": 100,
                "ny_tod": hh * 60 + mm,
                "on_day": True,
            }
        )
    return pd.DataFrame(recs)


def _dummy_desk() -> dict[str, DeskCost]:
    """Return synthetic DeskCost models for unit testing (not real desk parameters)."""
    return {
        r: DeskCost(name=r, c1_bp=0.02, c2_bp_per_k=0.0, dv01_min_k=3.0, dv01_max_k=3.0, root=r)
        for r in ("ZT", "ZF", "ZN", "ZB")
    }


def test_yield_change_and_curve_sign_known_answer() -> None:
    """Verify steepening c5 > 0 enters flattener (+1) and profits on subsequent flattening."""
    d = date(2015, 3, 6)
    # ZN drops 0.63% (yield +10 bp); ZT drops 0.095% (yield +5 bp) => c5 = +5 bp (steepened).
    # Entry 08:36 at 100; exit 10:00: ZN +0.315% (yield -5 bp), ZT -0.038% (yield +2 bp).
    # Flattener P&L = -(-5) + (+2) = +7.0 bp gross.
    zt_df = _make_bars_df(
        [
            (d, 8, 29, 100.0, 1),
            (d, 8, 35, 100.0 * (1.0 - 0.00095), 1),
            (d, 8, 36, 100.0, 1),
            (d, 10, 0, 100.0 * (1.0 - 0.00038), 1),
        ]
    )
    zn_df = _make_bars_df(
        [
            (d, 8, 29, 100.0, 2),
            (d, 8, 35, 100.0 * (1.0 - 0.0063), 2),
            (d, 8, 36, 100.0, 2),
            (d, 10, 0, 100.0 * (1.0 + 0.00315), 2),
        ]
    )
    events = [screen.CalendarEvent(release_date=d, events=("empsit",))]
    spec = screen.VariantSpec(
        key="test",
        candidate_id="EVCRV-1/Sca/test",
        label="test",
        short_root="ZT",
        long_root="ZN",
        use_size_filter=False,
    )
    run = screen.run_variant(events, {"ZT": zt_df, "ZN": zn_df}, _dummy_desk(), spec)
    assert len(run.trades) == 1
    tr = run.trades[0]
    assert tr.side == 1
    assert tr.c5_bp == pytest.approx(5.0, abs=1e-9)
    assert tr.gross_bp == pytest.approx(7.0, abs=1e-9)
    # Two legs x 2 orders x 0.02 bp = 0.08 bp synthetic desk round trip.
    assert tr.net_bp == pytest.approx(7.0 - 0.08, abs=1e-9)


def test_amendment1_median_skips_missing_and_zero_c5() -> None:
    """Amendment 1 uses the 40 prior defined non-zero c5 events without voiding on gaps."""
    start = date(2012, 1, 2)
    events = []
    zt_rows: list[tuple[date, int, int, float, int]] = []
    zn_rows: list[tuple[date, int, int, float, int]] = []

    # 45 total dates: 2 missing ZT 08:35 bars, 2 zero_c5 dates, 40 warmup non-zero dates
    # with |c5| = 1..40 (median = 20.5), then 1 test date with |c5| = 20.5 (should pass >=).
    nonzero_k = 0
    for idx in range(45):
        d = start + timedelta(days=idx)
        events.append(screen.CalendarEvent(release_date=d, events=("cpi",)))
        if idx in (5, 15):
            # Missing ZT 08:35 bar.
            zt_rows.append((d, 8, 29, 100.0, 1))
            zn_rows.extend([(d, 8, 29, 100.0, 2), (d, 8, 35, 100.0, 2)])
            continue
        if idx in (10, 20):
            # Exact zero c5.
            zt_rows.extend([(d, 8, 29, 100.0, 1), (d, 8, 35, 100.0, 1)])
            zn_rows.extend([(d, 8, 29, 100.0, 2), (d, 8, 35, 100.0, 2)])
            continue
        nonzero_k += 1
        target_c5 = 20.5 if nonzero_k == 41 else float(nonzero_k)
        # Keep ZT flat; move ZN so dy_ZN = target_c5 => price_35 = 100 * (1 - target_c5*6.3/1e4).
        p35_zn = 100.0 * (1.0 - target_c5 * 6.3 / 1e4)
        zt_rows.extend(
            [(d, 8, 29, 100.0, 1), (d, 8, 35, 100.0, 1), (d, 8, 36, 100.0, 1), (d, 10, 0, 100.0, 1)]
        )
        zn_rows.extend(
            [
                (d, 8, 29, 100.0, 2),
                (d, 8, 35, p35_zn, 2),
                (d, 8, 36, 100.0, 2),
                (d, 10, 0, 100.0 * (1.0 + 6.3 / 1e4), 2),
            ]
        )

    bars = {"ZT": _make_bars_df(zt_rows), "ZN": _make_bars_df(zn_rows)}
    run = screen.run_variant(events, bars, _dummy_desk(), screen.PRIMARY_SPEC)
    assert run.skips["missing_signal_bar"] == 2
    assert run.skips["zero_c5"] == 2
    assert run.skips["warmup_lt_40"] == 40
    assert len(run.trades) == 1
    assert run.trades[0].threshold_bp == pytest.approx(20.5, abs=1e-9)
    assert run.trades[0].side == 1
    assert run.trades[0].gross_bp == pytest.approx(1.0, abs=1e-9)


def test_historical_tick_and_stress_cost_known_answer() -> None:
    """ZT tick is 1/128 throughout 2010-2018 and halves to 1/256 on 2019-01-14."""
    assert screen.contract_tick("ZT", date(2018, 12, 31)) == pytest.approx(1.0 / 128.0)
    assert screen.contract_tick("ZT", date(2019, 1, 14)) == pytest.approx(1.0 / 256.0)
    assert screen.contract_tick("ZF", date(2015, 6, 1)) == pytest.approx(1.0 / 128.0)
    assert screen.contract_tick("ZN", date(2015, 6, 1)) == pytest.approx(1.0 / 64.0)
    assert screen.contract_tick("ZB", date(2015, 6, 1)) == pytest.approx(1.0 / 32.0)

    zt_cost = screen.stress_leg_cost_bp("ZT", 108.0, date(2015, 6, 1))
    expected_zt = 1e4 * (1.0 / 128.0 + 2.50 / 2000.0) / (108.0 * 1.9)
    assert zt_cost == pytest.approx(expected_zt, abs=1e-12)


def test_holm_bonferroni_known_answer() -> None:
    """Verify Holm step-down monotonicity and ordering."""
    adj = screen.holm_adjust([0.01, 0.04, 0.03, 0.20])
    assert adj == pytest.approx([0.04, 0.09, 0.09, 0.20], abs=1e-12)


def test_contract_mismatch_skips_trade() -> None:
    """A contract change between entry and exit must never be traded."""
    d = date(2015, 6, 5)
    zt_df = _make_bars_df(
        [(d, 8, 29, 100.0, 1), (d, 8, 35, 100.0, 1), (d, 8, 36, 100.0, 1), (d, 10, 0, 100.0, 99)]
    )
    zn_df = _make_bars_df(
        [(d, 8, 29, 100.0, 2), (d, 8, 35, 99.5, 2), (d, 8, 36, 99.5, 2), (d, 10, 0, 100.0, 2)]
    )
    events = [screen.CalendarEvent(release_date=d, events=("empsit",))]
    spec = screen.VariantSpec(
        key="mismatch",
        candidate_id="EVCRV-1/Sca/mismatch",
        label="mismatch",
        short_root="ZT",
        long_root="ZN",
        use_size_filter=False,
    )
    run = screen.run_variant(events, {"ZT": zt_df, "ZN": zn_df}, _dummy_desk(), spec)
    assert len(run.trades) == 0
    assert run.skips["contract_mismatch"] == 1


def test_synthetic_causality_corrupt_after_0836_and_0835() -> None:
    """Corrupting bars after 08:36 (and after 08:35) leaves all decisions unchanged."""
    start = date(2014, 1, 2)
    rng = np.random.default_rng(42)
    events = []
    zt_rows: list[tuple[date, int, int, float, int]] = []
    zn_rows: list[tuple[date, int, int, float, int]] = []
    for idx in range(55):
        d = start + timedelta(days=idx)
        events.append(screen.CalendarEvent(release_date=d, events=("empsit",)))
        p_zt_35 = 108.0 + float(rng.normal(0.0, 0.05))
        p_zn_35 = 125.0 + float(rng.normal(0.0, 0.25))
        zt_rows.extend(
            [
                (d, 8, 29, 108.0, 1),
                (d, 8, 35, p_zt_35, 1),
                (d, 8, 36, p_zt_35, 1),
                (d, 10, 0, 108.0, 1),
            ]
        )
        zn_rows.extend(
            [
                (d, 8, 29, 125.0, 2),
                (d, 8, 35, p_zn_35, 2),
                (d, 8, 36, p_zn_35, 2),
                (d, 10, 0, 125.0, 2),
            ]
        )
    bars = {"ZT": _make_bars_df(zt_rows), "ZN": _make_bars_df(zn_rows)}
    checks = screen.verify_causality(events, bars, _dummy_desk(), [screen.PRIMARY_SPEC])
    assert checks["after_0836"]["all_unchanged"] is True
    assert checks["after_0835"]["all_unchanged"] is True


def test_extract_causality_and_output_artifacts() -> None:
    """Verify causality on the study extract and check artifact schemas and privacy."""
    if not (DATA_DIR / "bars_1m" / "root=ZN" / "part.parquet").is_file():
        pytest.skip("l0b11 study extract not present in DATA_DIR")

    events = screen.load_calendar(DATA_DIR)
    rolls = screen.load_rolls(DATA_DIR)
    rel_dates = frozenset(e.release_date for e in events)
    bars = {
        r: screen.load_bars_ny(DATA_DIR, r, rolls, release_dates=rel_dates)
        for r in ("ZT", "ZF", "ZN", "ZB")
    }
    desk_models = screen.desk_cost.load(DATA_DIR / "desk_cost.toml")
    checks = screen.verify_causality(events, bars, desk_models, screen.ALL_SPECS)
    assert checks["after_0836"]["all_unchanged"] is True
    assert checks["after_0835"]["all_unchanged"] is True

    results_path = OUT_DIR / "results.json"
    trials_path = OUT_DIR / "trials.jsonl"
    if results_path.is_file():
        raw_text = results_path.read_text()
        for forbidden in ("c1_bp", "c2_bp_per_k", "cost1", "cost2", "dv01_min_k", "dv01_max_k"):
            assert forbidden not in raw_text
        data = json.loads(raw_text)
        assert data["causality"]["after_0836"]["all_unchanged"] is True
        assert data["variants"]["Sca"]["n"] == 382

    if trials_path.is_file():
        expected_hash = hashlib.sha256(SCREEN_PATH.read_bytes()).hexdigest()
        lines = [ln for ln in trials_path.read_text().splitlines() if ln.strip()]
        assert len(lines) > 0
        for ln in lines:
            rec = json.loads(ln)
            assert CANDIDATE.match(rec["candidate_id"])
            assert rec["run_id"] == screen.RUN_ID
            assert rec["sample"] in SAMPLES
            assert rec["cost_id"] in COST_IDS
            assert rec["code"] == expected_hash
            if rec["status"] == "ok":
                assert math.isfinite(float(rec["value"]))
                assert isinstance(rec["n_obs"], int)
                assert rec["n_obs"] >= 0
