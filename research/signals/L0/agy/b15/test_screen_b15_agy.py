"""Known-answer and causality tests for the L0 batch 15 screen (SOMA-1 and OSKEW-1)."""

import importlib.util
import json
import math
import re
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial
from ustalpha.eval.lookahead import assert_causal

HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / "screen_b15_agy.py"


def _load_screen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("screen_b15_agy", MODULE_PATH)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["screen_b15_agy"] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load_screen()


def _utc_ns(iso: str) -> int:
    return int(pd.Timestamp(iso).tz_convert("UTC").as_unit("ns").value)


def test_execution_clock_strictly_after_available_at() -> None:
    """Entry must be the first 15:00 NY mark strictly after ``available_at``."""
    marks = np.array(
        [
            _utc_ns("2016-01-28T15:00:00-05:00"),
            _utc_ns("2016-01-29T15:00:00-05:00"),
            _utc_ns("2016-02-01T15:00:00-05:00"),
        ],
        dtype=np.int64,
    )
    # Normal SOMA release at 12:20 NY on Jan 28 -> enters same day 15:00 NY (index 0)
    assert S.first_entry_session_after(_utc_ns("2016-01-28T12:20:00-05:00"), marks) == 0
    # Exact boundary equality at 15:00:00 NY -> NOT strictly after, pushes to next session (index 1)
    assert S.first_entry_session_after(_utc_ns("2016-01-28T15:00:00-05:00"), marks) == 1
    # Late SOMA posting at 19:52 NY on Jan 29 -> enters next session Feb 1 (index 2)
    assert S.first_entry_session_after(_utc_ns("2016-01-29T19:52:00-05:00"), marks) == 2
    # Thursday option settlement available Friday 12:00 NY -> enters Friday 15:00 NY (index 1)
    assert S.first_entry_session_after(_utc_ns("2016-01-29T12:00:00-05:00"), marks) == 1
    # Release after last development mark -> None (no entry)
    assert S.first_entry_session_after(_utc_ns("2016-02-01T15:00:01-05:00"), marks) is None


def test_soma_bucket_mapping_and_cme_rules() -> None:
    """Verify ZF, ZN (CME 2010-2018 6.5-10y, no aged bonds), ZB cap, and non-deliverables."""
    d_pre_cap = date(2010, 10, 15)
    d_2018 = date(2018, 6, 15)

    # ZF: original 5-year note with 4y2m..5y3m remaining
    assert S.assign_soma_bucket("note", "5-Year", 4.5, d_2018) == "ZF"
    assert S.assign_soma_bucket("note", "5-Year", 4.0, d_2018) is None  # < 4y2m
    assert S.assign_soma_bucket("note", "7-Year", 4.5, d_2018) is None  # not original 5-year

    # ZN: nominal note (<=10y orig) with 6.5..10y in 2010-2018 (SER-9102 was Sep 2023, not 2018)
    assert S.assign_soma_bucket("note", "10-Year", 7.0, d_2018) == "ZN"
    assert S.assign_soma_bucket("note", "10-Year", 9.5, d_2018) == "ZN"
    assert S.assign_soma_bucket("note", "7-Year", 6.8, d_2018) == "ZN"
    # Diagnostic narrow 6.5-8y sensitivity excludes 9.5y
    assert S.assign_soma_bucket("note", "10-Year", 9.5, d_2018, zn_upper_years=8.0) is None
    # Aged 30-year bond with 7.0y left is NOT deliverable into ZN
    assert S.assign_soma_bucket("bond", "30-Year", 7.0, d_2018) is None

    # ZB: >= 15y before 2010-12-01 (March 2011 roll), 15..25y from 2010-12-01 onward
    assert S.assign_soma_bucket("bond", "30-Year", 27.0, d_pre_cap) == "ZB"
    assert S.assign_soma_bucket("bond", "30-Year", 27.0, d_2018) is None
    assert S.assign_soma_bucket("bond", "30-Year", 20.0, d_2018) == "ZB"

    # TIPS, FRNs, bills, and Agencies (None) never enter any bucket
    assert S.assign_soma_bucket("tips", "10-Year", 7.0, d_2018) is None
    assert S.assign_soma_bucket("frn", "2-Year", 4.5, d_2018) is None
    assert S.assign_soma_bucket("bill", "52-Week", 0.5, d_2018) is None
    assert S.assign_soma_bucket(None, None, 7.0, d_2018) is None


def test_soma_par_weighted_specialness_known_answer() -> None:
    """Verify par-weighted excess fee max(fee - 5, 0) and zero fill for empty buckets."""
    op_day = date(2016, 6, 1)
    avail = pd.Timestamp("2016-06-01T12:20:00-04:00").tz_convert("UTC")
    df = pd.DataFrame(
        [
            # ZN note 1: par 100, fee 25 bp -> excess 20 bp
            {
                "operation_id": "SL 060116 1",
                "operation_date": op_day,
                "available_at": avail,
                "cusip": "912828AA1",
                "par_accepted_usd": 100.0,
                "wavg_fee_bp": 25.0,
                "security_type": "note",
                "original_security_term": "10-Year",
                "maturity": date(2024, 6, 1),  # 8.0y
            },
            # ZN note 2: par 300, fee 5 bp -> excess 0 bp
            {
                "operation_id": "SL 060116 1",
                "operation_date": op_day,
                "available_at": avail,
                "cusip": "912828BB2",
                "par_accepted_usd": 300.0,
                "wavg_fee_bp": 5.0,
                "security_type": "note",
                "original_security_term": "10-Year",
                "maturity": date(2025, 6, 1),  # 9.0y
            },
            # Aged 30y bond with 7y left: must be excluded from ZN despite 200 bp fee!
            {
                "operation_id": "SL 060116 1",
                "operation_date": op_day,
                "available_at": avail,
                "cusip": "912810CC3",
                "par_accepted_usd": 500.0,
                "wavg_fee_bp": 205.0,
                "security_type": "bond",
                "original_security_term": "30-Year",
                "maturity": date(2023, 6, 1),  # 7.0y
            },
            # ZF note: par 200, fee 3 bp (below floor -> clipped to 0)
            {
                "operation_id": "SL 060116 1",
                "operation_date": op_day,
                "available_at": avail,
                "cusip": "912828DD4",
                "par_accepted_usd": 200.0,
                "wavg_fee_bp": 3.0,
                "security_type": "note",
                "original_security_term": "5-Year",
                "maturity": date(2021, 1, 1),  # ~4.59y
            },
        ]
    )
    out = S.compute_soma_daily_specialness(df)
    assert len(out) == 1
    # ZN par-weighted excess = (100 * 20 + 300 * 0) / 400 = 5.0 bp
    assert out["s_zn_bp"].iloc[0] == pytest.approx(5.0)
    assert out["s_zf_bp"].iloc[0] == pytest.approx(0.0)
    # ZB had no lent bonds -> 0.0 bp
    assert out["s_zb_bp"].iloc[0] == pytest.approx(0.0)


def test_delta_interpolation_known_answer() -> None:
    """Verify linear delta interpolation, exact hits, duplicates, and no extrapolation."""
    # Exact bracketing for 25d call: (0.20, 0.060) and (0.30, 0.080) -> midpoint 0.070
    assert S.interpolate_25d_iv([0.10, 0.20, 0.30, 0.50], [0.055, 0.060, 0.080, 0.090], 0.25) == (
        pytest.approx(0.070)
    )
    # Asymmetric bracketing for 25d put: (-0.35, 0.120) and (-0.15, 0.080) -> 0.100
    assert S.interpolate_25d_iv([-0.50, -0.35, -0.15], [0.140, 0.120, 0.080], -0.25) == (
        pytest.approx(0.100)
    )
    # Exact hit at 0.25 with duplicate deltas averaged
    assert S.interpolate_25d_iv([0.20, 0.25, 0.25, 0.30], [0.05, 0.07, 0.09, 0.10], 0.25) == (
        pytest.approx(0.08)
    )
    # No extrapolation when target is outside observed delta range
    assert math.isnan(S.interpolate_25d_iv([0.30, 0.40, 0.50], [0.08, 0.09, 0.10], 0.25))
    assert math.isnan(S.interpolate_25d_iv([-0.20, -0.10], [0.08, 0.07], -0.25))
    # Invalid / non-positive IVs dropped before bracketing
    assert math.isnan(S.interpolate_25d_iv([0.20, 0.30], [0.0, 0.08], 0.25))


def test_compute_daily_rr25_filters_theoretical_and_picks_nearest_expiry() -> None:
    """Daily RR25 selects nearest 15-45 DTE monthly expiry and excludes theoretical marks."""
    td = date(2016, 4, 7)
    avail = pd.Timestamp("2016-04-08T17:00:00Z")
    rows = [
        # Near expiry (20 DTE): 25d call = 0.080, 25d put = 0.100 -> RR25 = -0.020
        {
            "trade_date": td,
            "expiry_date": date(2016, 4, 27),
            "calendar_dte": 20,
            "available_at": avail,
            "side": "C",
            "strike_px": 120.0,
            "iv_ann": 0.070,
            "futures_delta": 0.20,
            "delta_source": "model",
            "settle_theoretical": False,
        },
        {
            "trade_date": td,
            "expiry_date": date(2016, 4, 27),
            "calendar_dte": 20,
            "available_at": avail,
            "side": "C",
            "strike_px": 119.5,
            "iv_ann": 0.090,
            "futures_delta": 0.30,
            "delta_source": "model",
            "settle_theoretical": False,
        },
        # Theoretical call right at 0.25 with wild IV must be ignored
        {
            "trade_date": td,
            "expiry_date": date(2016, 4, 27),
            "calendar_dte": 20,
            "available_at": avail,
            "side": "C",
            "strike_px": 119.75,
            "iv_ann": 0.990,
            "futures_delta": 0.25,
            "delta_source": "model",
            "settle_theoretical": True,
        },
        {
            "trade_date": td,
            "expiry_date": date(2016, 4, 27),
            "calendar_dte": 20,
            "available_at": avail,
            "side": "P",
            "strike_px": 118.0,
            "iv_ann": 0.100,
            "futures_delta": -0.25,
            "delta_source": "model",
            "settle_theoretical": False,
        },
        # Far expiry (45 DTE): different IVs, should NOT be chosen when 20 DTE exists
        {
            "trade_date": td,
            "expiry_date": date(2016, 5, 22),
            "calendar_dte": 45,
            "available_at": avail,
            "side": "C",
            "strike_px": 120.0,
            "iv_ann": 0.500,
            "futures_delta": 0.25,
            "delta_source": "model",
            "settle_theoretical": False,
        },
        {
            "trade_date": td,
            "expiry_date": date(2016, 5, 22),
            "calendar_dte": 45,
            "available_at": avail,
            "side": "P",
            "strike_px": 118.0,
            "iv_ann": 0.050,
            "futures_delta": -0.25,
            "delta_source": "model",
            "settle_theoretical": False,
        },
    ]
    rr, stats = S.compute_daily_rr25(pd.DataFrame(rows))
    assert stats["multi_expiry_days"] == 1
    assert rr["calendar_dte"].iloc[0] == 20
    assert rr["iv_25c"].iloc[0] == pytest.approx(0.080)
    assert rr["iv_25p"].iloc[0] == pytest.approx(0.100)
    assert rr["rr25"].iloc[0] == pytest.approx(-0.020)


def test_pnl_sign_and_roll_truncation() -> None:
    """Verify spread P&L signs, roll truncation, overlap skip, and MTM reconciliation."""
    # Long leg1 (ZN, dv01_bp=8.0) / short leg2 (ZF, dv01_bp=4.0):
    # ZN rises +0.08 pts (yield -1.0 bp -> +1.0 bp on long); ZF falls -0.04 pts (+1.0 bp on short)
    assert S.pair_yield_pnl_bp(
        1,
        px1_start=120.00,
        px1_end=120.08,
        dv01_1_bp=8.0,
        px2_start=115.00,
        px2_end=114.96,
        dv01_2_bp=4.0,
    ) == pytest.approx(2.0)
    # Mirror (-1 = short ZN / long ZF) earns -2.0 bp on the exact same price move
    assert S.pair_yield_pnl_bp(
        -1,
        px1_start=120.00,
        px1_end=120.08,
        dv01_1_bp=8.0,
        px2_start=115.00,
        px2_end=114.96,
        dv01_2_bp=4.0,
    ) == pytest.approx(-2.0)

    # Synthetic 8-session panel where ZF rolls at session 3 (iid 10 -> 11)
    days = tuple(date(2016, 5, 2 + i) for i in range(8))
    mark_ns = np.array(
        [_utc_ns(f"{d.isoformat()}T15:00:00-04:00") for d in days],
        dtype=np.int64,
    )
    panel = S.MarkPanel(
        dates=days,
        mark_utc_ns=mark_ns,
        close={
            "ZN": np.array([120.0, 120.08, 120.16, 120.24, 120.32, 120.40, 120.48, 120.56]),
            "ZF": np.array([115.0, 115.00, 115.00, 118.00, 118.00, 118.00, 118.00, 118.00]),
            "ZB": np.full(8, 150.0),
        },
        iid={
            "ZN": np.full(8, 100, dtype=np.int64),
            "ZF": np.array([10, 10, 10, 11, 11, 11, 11, 11], dtype=np.int64),
            "ZB": np.full(8, 200, dtype=np.int64),
        },
        dv01_bp={
            "ZN": np.full(8, 8.0),
            "ZF": np.full(8, 4.0),
            "ZB": np.full(8, 16.0),
        },
        audits=(),
    )
    # Signal 1 on day 0 (enters day 0 15:00, wants 5-session hold; must truncate before ZF roll)
    # Signal 2 on day 1 (overlaps open trade -> skipped!)
    decisions = [
        S.Decision(
            decision_date=days[0],
            available_at_ns=_utc_ns("2016-05-02T12:20:00-04:00"),
            side=1,
            signal_value=15.0,
        ),
        S.Decision(
            decision_date=days[1],
            available_at_ns=_utc_ns("2016-05-03T12:20:00-04:00"),
            side=1,
            signal_value=20.0,
        ),
    ]
    sim = S.simulate_pair_trades(
        decisions,
        panel,
        leg1="ZN",
        leg2="ZF",
        hold_sessions=5,
        pair_rt_bp=0.10,
        first_eligible_date=days[0],
    )
    assert sim.counts["trades_executed"] == 1
    assert sim.counts["roll_truncated"] == 1
    assert sim.counts["skipped_overlap"] == 1
    t0 = sim.trades.iloc[0]
    assert t0["entry_date"] == days[0]
    assert t0["exit_date"] == days[2]
    assert t0["hold_actual"] == 2
    # ZN moved +0.16 over 2 days with dv01=8 -> +2.0 bp; ZF stayed 115.0 -> 0.0 bp; net = 1.90 bp
    assert t0["gross_bp"] == pytest.approx(2.0)
    assert t0["net_bp"] == pytest.approx(1.90)
    assert float(sim.daily_gross_bp.sum()) == pytest.approx(2.0)
    assert float(sim.daily_net_bp.sum()) == pytest.approx(1.90)


def test_soma_signal_is_causal() -> None:
    """SOMA-1 rolling quantile signal must pass ``assert_causal``."""
    rng = np.random.default_rng(42)
    idx = pd.date_range("2012-01-02", periods=140, freq="B", tz="UTC")
    frame = pd.DataFrame(
        {
            "operation_date": [ts.date() for ts in idx],
            "available_at": idx + pd.Timedelta(hours=17, minutes=20),
            "s_zn_bp": np.abs(rng.normal(5.0, 12.0, len(idx))),
            "s_zf_bp": np.abs(rng.normal(5.0, 12.0, len(idx))),
        },
        index=idx,
    )

    def _fn(df: pd.DataFrame) -> pd.DataFrame:
        out = S.soma_signal_frame(
            df, leg1_col="s_zn_bp", leg2_col="s_zf_bp", lookback=20, quantile=0.90
        )
        return out[["d_bp", "hi_thr_bp", "lo_thr_bp", "side"]]

    assert_causal(_fn, frame, cut_points=5, seed=7)


def test_oskew_signal_is_causal() -> None:
    """OSKEW-1 smoothed 52-week z-score signal must pass ``assert_causal``."""
    rng = np.random.default_rng(123)
    all_days = pd.date_range("2012-01-02", periods=400, freq="B", tz="UTC")
    panel_dates = [ts.date() for ts in all_days]
    mark_ns = np.array(
        [
            int(
                pd.Timestamp(f"{d.isoformat()}T15:00:00", tz=S.NY)
                .tz_convert("UTC")
                .as_unit("ns")
                .value
            )
            for d in panel_dates
        ],
        dtype=np.int64,
    )
    inputs = pd.DataFrame(
        {
            "rr1": rng.normal(0.0, 0.01, len(all_days)),
            "rr2": rng.normal(0.0, 0.01, len(all_days)),
        },
        index=all_days,
    )

    def _fn(df: pd.DataFrame) -> pd.DataFrame:
        td = [ts.date() for ts in df.index]
        avail = df.index + pd.Timedelta(hours=41)
        rr1 = pd.DataFrame({"trade_date": td, "available_at": avail, "rr25": df["rr1"].to_numpy()})
        rr2 = pd.DataFrame({"trade_date": td, "available_at": avail, "rr25": df["rr2"].to_numpy()})
        sub_dates = [d for d in panel_dates if d <= td[-1]]
        sub_marks = mark_ns[: len(sub_dates)]
        wk, _ = S.oskew_weekly_frame(
            sub_dates, sub_marks, rr1, rr2, smooth_days=5, z_weeks=12, z_thresh=1.0
        )
        mapped = pd.DataFrame({"z": np.nan, "side": 0.0}, index=df.index)
        if not wk.empty:
            wk_idx = pd.DatetimeIndex([pd.Timestamp(d, tz="UTC") for d in wk["friday_date"]])
            mapped.loc[wk_idx, "z"] = wk["z"].to_numpy()
            mapped.loc[wk_idx, "side"] = wk["side"].to_numpy(dtype=float)
        return mapped

    assert_causal(_fn, inputs, cut_points=4, seed=11)


def test_holm_adjust_known_answer() -> None:
    """Verify Holm-Bonferroni step-down adjusted p-values."""
    adj = S.holm_adjust([0.04, 0.01, 0.20, None])
    assert adj[1] == pytest.approx(0.03)
    assert adj[0] == pytest.approx(0.08)
    assert adj[2] == pytest.approx(0.20)
    assert adj[3] is None


def test_trials_jsonl_schema_if_present() -> None:
    """Validate every record in ``trials.jsonl`` against ``ustalpha.decisions.validate_trial``."""
    trials_path = HERE / "trials.jsonl"
    if not trials_path.is_file():
        pytest.skip("trials.jsonl not yet generated")
    run_re = re.compile(r"^gemini-r0-[0-9]{8}$")
    lines = [ln for ln in trials_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert lines
    for i, line in enumerate(lines, start=1):
        rec = json.loads(line)
        problems = validate_trial(rec)
        assert not problems, f"line {i}: {problems}"
        assert run_re.match(rec["run_id"]), f"line {i}: bad run_id {rec['run_id']}"
        assert rec["sample"] == "development"
        assert rec["cost_id"] == "desk-v1"
