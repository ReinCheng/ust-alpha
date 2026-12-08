"""Known-answer tests of the L0 batch 32 screen A (``run_b32a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b32a -q``. Synthetic data only. The tests
fix the seal, the clock (last trade before T, bars labelled by start, staleness, the settlement
proxy window), the OI timing (EXLIQ-1 OI published before 15:00; MARGIN-1 entry not before the OI
publication) and the trade directions.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b32a.py"
    spec = importlib.util.spec_from_file_location("l0b32a_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
DAY = date(2012, 3, 23)


def _bars(day: date, rows: list[tuple[int, int, int, float, int]]) -> pd.DataFrame:
    """Bars at New York (hh, mm, ss) starts with close and volume."""
    ts = [R.at_ny(day, h, m, s) for h, m, s, _, _ in rows]
    return pd.DataFrame(
        {
            "ts": pd.DatetimeIndex(ts),
            "open": [c for *_, c, _ in rows],
            "close": [c for *_, c, _ in rows],
            "volume": [v for *_, v in rows],
        }
    )


# --- seal ----------------------------------------------------------------------------------------


def test_seal_rejects_2025_and_accepts_2024() -> None:
    """Seal rejects 2025 and accepts 2024."""
    R.check_seal([date(2024, 12, 31)], "x")
    with pytest.raises(R.SealError):
        R.check_seal([date(2024, 12, 31), date(2025, 1, 1)], "x")


def test_year_dirs_drop_sealed_years(tmp_path: Path) -> None:
    """Year dirs drop sealed years."""
    for y in (2023, 2024, 2025, 2026):
        (tmp_path / f"year={y}").mkdir()
    assert [p.name for p in R.year_dirs(tmp_path)] == ["year=2023", "year=2024"]


def test_stats_scan_drops_sealed_publications(tmp_path: Path) -> None:
    """Stats scan drops sealed publications."""
    f = tmp_path / "s.parquet"
    pd.DataFrame(
        {
            "symbol": ["A", "A", "A"],
            "trade_date": [date(2024, 12, 30), date(2024, 12, 31), date(2025, 1, 2)],
            "open_interest": [1.0, 2.0, 3.0],
            "open_interest_at": pd.to_datetime(
                ["2024-12-31 14:00", "2025-01-02 14:00", "2025-01-03 14:00"], utc=True
            ),
        }
    ).to_parquet(f)
    cols = ["symbol", "trade_date", "open_interest", "open_interest_at"]
    out = R.read_stats_table(f, cols, date(2024, 1, 1), require_oi=True)
    assert list(out["open_interest"]) == [1.0]


# --- clock ---------------------------------------------------------------------------------------


def test_last_trade_uses_bars_starting_before_t() -> None:
    """Last trade uses bars starting before t."""
    b = _bars(DAY, [(15, 0, 58, 100.0, 5), (15, 0, 59, 101.0, 5), (15, 1, 0, 999.0, 5)])
    px, ts = R.last_trade(b, R.at_ny(DAY, 15, 1))
    assert px == 101.0
    assert ts == R.at_ny(DAY, 15, 0, 59)


def test_last_trade_skips_zero_volume_and_stale() -> None:
    """Last trade skips zero volume and stale."""
    b = _bars(DAY, [(15, 0, 10, 100.0, 3), (15, 0, 59, 101.0, 0)])
    assert R.last_trade(b, R.at_ny(DAY, 15, 1))[0] == 100.0
    stale = _bars(DAY, [(14, 50, 0, 100.0, 3)])
    assert R.last_trade(stale, R.at_ny(DAY, 15, 1)) is None


def test_settle_proxy_is_vwap_of_last_30_seconds() -> None:
    """Settle proxy is vwap of last 30 seconds."""
    b = _bars(
        DAY,
        [(14, 59, 29, 50.0, 100), (14, 59, 30, 100.0, 1), (14, 59, 59, 103.0, 2),
         (15, 0, 0, 500.0, 100)],
    )  # fmt: skip
    assert R.settle_proxy(b, DAY) == pytest.approx((100.0 + 2 * 103.0) / 3)


def test_ny_clock_handles_dst() -> None:
    """Ny clock handles dst."""
    assert R.at_ny(date(2012, 1, 6), 15).hour == 20
    assert R.at_ny(date(2012, 7, 6), 15).hour == 19


def test_sifma_rule_list() -> None:
    """Sifma rule list."""
    micro = R.run_path(
        str(R.REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py")
    )
    e = R.sifma_early([2012], micro["bond_holidays"], micro["good_friday"])
    for d in (date(2012, 4, 5), date(2012, 5, 25), date(2012, 7, 3), date(2012, 11, 23),
              date(2012, 12, 24), date(2012, 12, 31)):  # fmt: skip
        assert d in e


# --- OI timing -----------------------------------------------------------------------------------


def _opts() -> pd.DataFrame:
    """Two calls and two puts."""
    return pd.DataFrame(
        {
            "raw_symbol": ["C1", "C2", "P1", "P2"],
            "instrument_class": ["C", "C", "P", "P"],
            "strike_price": [125.0, 130.0, 130.0, 131.0],
        }
    )


def test_exliq_d_uses_only_oi_published_before_1500() -> None:
    """Exliq d uses only oi published before 1500."""
    oi = pd.DataFrame(
        {
            "symbol": ["C1", "C1", "C2", "P1", "P2"],
            "trade_date": [DAY - timedelta(days=1), DAY, DAY - timedelta(days=1),
                           DAY - timedelta(days=1), DAY - timedelta(days=1)],
            "open_interest": [10.0, 1000.0, 7.0, 5.0, 3.0],
            "open_interest_at": [R.at_ny(DAY, 9, 45), R.at_ny(DAY, 15, 0),
                                 R.at_ny(DAY, 9, 45), R.at_ny(DAY, 9, 45),
                                 R.at_ny(DAY, 9, 45)],
        }
    )  # fmt: skip
    # proxy 130.005: C2 (130) and P1 (130) are within one tick (1/64) and dropped.
    d, info = R.exliq_d(_opts(), oi, 130.005, 1 / 64, DAY)
    assert d == 10.0 - 3.0
    assert info["oi_max_published"] < R.at_ny(DAY, 15)


def test_margin_entry_not_before_publication() -> None:
    """Margin entry not before publication."""
    d1 = date(2012, 3, 21)
    t, _ = R.margin_entry_time(R.at_ny(d1, 9, 46, 18), d1)
    assert t == R.at_ny(d1, 10)
    late = R.at_ny(d1, 10, 12, 30)
    t2, _ = R.margin_entry_time(late, d1)
    assert t2 == late
    bars = _bars(d1, [(10, 12, 0, 1.0, 5), (10, 13, 0, 2.0, 5)])
    row = R.first_bar_at_or_after(bars, t2, R.at_ny(d1, 14, 59))
    assert row["ts"] >= late
    assert row["open"] == 2.0
    assert R.margin_entry_time(R.at_ny(d1 + timedelta(days=1), 9, 45), d1)[0] is None
    assert R.margin_entry_time(R.at_ny(d1, 15, 0), d1)[0] is None


# --- direction -----------------------------------------------------------------------------------


def test_yield_bp_sign_and_scale() -> None:
    """Yield bp sign and scale."""
    g = R.yield_bp("ZN", 1.0, 100.0, 100.063)
    assert g == pytest.approx(1e4 * 0.00063 / 6.3)
    assert R.yield_bp("ZN", -1.0, 100.0, 100.063) == pytest.approx(-g)


def test_exliq_side_against_exercised_deltas() -> None:
    """Exliq side against exercised deltas."""
    assert R.exliq_side(500.0) == -1.0  # net long calls exercised -> sell
    assert R.exliq_side(-500.0) == 1.0
    assert R.exliq_side(0.0) == 0.0


def test_margin_side() -> None:
    """Margin side."""
    # yields fell (price up) on d with OI falling -> fade: short
    assert R.margin_side(-5.0, -1000.0) == -1.0
    # yields rose with OI falling -> long
    assert R.margin_side(5.0, -1000.0) == 1.0
    # OI rising -> follow the price move
    assert R.margin_side(-5.0, 1000.0) == 1.0


# --- bills and statistics ------------------------------------------------------------------------


def test_bill_arithmetic() -> None:
    """Bill arithmetic."""
    p, n = 99.0, 90
    y = float(R.mmy_pct(p, n))
    assert y == pytest.approx(100 * (100 / 99 - 1) * 360 / 90)
    dv = float(R.bill_dv01(p, n))
    bumped = 100.0 / (1 + (y + 0.01) / 100 * n / 360)
    assert dv == pytest.approx(p - bumped, rel=1e-3)


def test_floored_t_not_above_iid() -> None:
    """Floored t not above iid."""
    x = np.random.default_rng(1).normal(0.1, 1.0, 500)
    assert R.floored_t(x) <= R.iid_t(x) + 1e-12
    assert math.isnan(R.iid_t(np.array([1.0, 2.0])))
