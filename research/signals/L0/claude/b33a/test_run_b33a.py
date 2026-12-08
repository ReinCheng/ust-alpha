"""Known-answer tests of the L0 batch-33 screen A (``run_b33a.py``).

Run (worktree root, ``USTALPHA_DATA_DIR`` set to the data tree):
``uv run --locked pytest research/signals/L0/claude/b33a -q``.
Synthetic data, except the seal checks (``results.json`` and, when the local data exist, the SQZ-1
loaders). The tests fix the seals (SQZ-1 nothing from 2023-01-01: ROLL-2's holdout; FOMCSTIR-1
nothing from 2025-01-01), the z rule's causality and thresholds, the basket and CTD tie-break, the
daily series and the STIR leg path.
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


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b33a.py"
    spec = importlib.util.spec_from_file_location("l0b33a_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
RESULTS = Path(__file__).resolve().parent / "results.json"


# ---- seals ----------------------------------------------------------------------------------


def test_sqz_seal_refuses_2023() -> None:
    """Test: SQZ-1 refuses any row dated 2023-01-01 or later (ROLL-2 holdout footprint)."""
    R.note_loaded("SQZ-1", [date(2022, 12, 30)])
    with pytest.raises(R.SealError):
        R.note_loaded("SQZ-1", [date(2021, 1, 4), date(2023, 1, 2)])


def test_fomc_seal_refuses_2025() -> None:
    """Test: FOMCSTIR-1 may read 2024 but refuses 2025."""
    R.note_loaded("FOMCSTIR-1", [date(2024, 12, 31)])
    with pytest.raises(R.SealError):
        R.note_loaded("FOMCSTIR-1", [pd.Timestamp("2025-01-01")])


@pytest.mark.skipif(not RESULTS.is_file(), reason="results.json not written yet")
def test_results_record_seals() -> None:
    """Test: the run recorded loads strictly before each card's seal."""
    res = json.loads(RESULTS.read_text())
    top = res["max_date_loaded"]
    assert date.fromisoformat(top["SQZ-1"]) < date(2023, 1, 1)
    assert date.fromisoformat(top["FOMCSTIR-1"]) < date(2025, 1, 1)
    assert res["stats"]["SQZ-1/H1/b33"]["recent"]["events"] == 0


@pytest.mark.skipif(
    not (R.DATA_DIR / "funding" / "nyfed_seclending" / "details").is_dir(),
    reason="local data absent",
)
def test_sqz_loaders_stop_before_2023() -> None:
    """Test: the SQZ-1 loaders return nothing dated 2023 or later."""
    _, auc = R.sqz_securities()
    assert auc["auction_date"].max() < pd.Timestamp("2023-01-01")
    b = R.basis_ctds()
    assert b["session_date"].max() < pd.Timestamp("2023-01-01")
    s = R.seclending()
    assert max(s["op_day"]) < date(2023, 1, 1)


# ---- statistics ------------------------------------------------------------------------------


def test_floored_t_uses_largest_se() -> None:
    """Test: floored t never exceeds the iid t and equals it for alternating noise."""
    x = np.array([1.0, -1.0] * 50) + 0.1
    iid = R.iid_t(x)
    assert R.floored_t(x) <= iid + 1e-12
    trend = np.repeat([1.0, 0.0], 50) + 0.05
    assert R.floored_t(trend) < R.iid_t(trend)


def test_event_nw_lag_floor() -> None:
    """Test: the event NW t is finite and positive for a positive mean."""
    rng = np.random.default_rng(7)
    x = rng.normal(1.0, 1.0, 40)
    assert R.event_nw_t(x) > 0


# ---- SQZ-1 rule --------------------------------------------------------------------------------


def test_side_thresholds() -> None:
    """Test: long at z >= 0.5, short at z <= -0.5, flat between or undefined."""
    assert R.side_of(0.5) == 1
    assert R.side_of(-0.5) == -1
    assert R.side_of(0.49) == 0
    assert R.side_of(math.nan) == 0


def test_zscore_causal_and_warmup() -> None:
    """Test: z needs 6 earlier values of the same root and ignores later ones."""
    fnd = [date(2011 + i // 4, 3 * (i % 4) + 2, 28) for i in range(10)]
    df = pd.DataFrame(
        {"root": "ZN", "fnd": fnd, "r": [1.0, 2.0, 1.5, 1.2, 1.8, 1.1, 3.0, 1.0, 1.0, 1.0]}
    )
    z = R.zscore_col(df, "r")
    assert z.iloc[:6].isna().all()
    prev = df["r"].iloc[:6]
    assert z.iloc[6] == pytest.approx((3.0 - prev.mean()) / prev.std(ddof=1))
    df2 = df.assign(r=[*df["r"].iloc[:7], 99.0, 99.0, 99.0])
    assert R.zscore_col(df2, "r").iloc[6] == pytest.approx(z.iloc[6])
    other = df.assign(root="ZB")
    both = pd.concat([df, other], ignore_index=True)
    assert R.zscore_col(both, "r").iloc[6] == pytest.approx(z.iloc[6])


def test_zt_basket_and_ctd_tie_break() -> None:
    """Test: ZT basket is 1y9m-2y from the delivery month; ties go to the higher coupon."""
    sec = pd.DataFrame(
        {
            "cusip": ["A", "B", "C", "D", "E"],
            "security_type": ["note", "note", "note", "note", "bond"],
            "original_security_term": ["2-Year", "5-Year", "10-Year", "2-Year", "30-Year"],
            "maturity": pd.to_datetime(
                ["2017-01-31", "2017-01-31", "2016-12-31", "2016-11-30", "2017-01-31"]
            ),
            "coupon_pct": [0.75, 1.5, 2.0, 0.5, 4.0],
            "first_auction": pd.to_datetime(["2015-01-28"] * 5),
        }
    )
    delivery = date(2015, 3, 1)
    elig = R.eligible("ZT", sec, delivery)
    assert set(elig["cusip"]) == {"A", "B"}  # C: 10-year original; D: under 1y9m; E: bond
    sig = pd.Timestamp("2015-02-13 20:00", tz="UTC")
    assert R.master_ctd("ZT", sec, delivery, sig) == "B"
    early = pd.Timestamp("2015-01-20 20:00", tz="UTC")
    assert R.master_ctd("ZT", sec, delivery, early) is None


def test_outstanding_counts_only_published_auctions() -> None:
    """Test: par sums auctions whose results were out before the signal."""
    auc = pd.DataFrame(
        {
            "cusip": ["A", "A", "A"],
            "auction_date": pd.to_datetime(["2014-01-10", "2014-02-10", "2014-03-10"]),
            "total_accepted_usd": [10.0, 5.0, 7.0],
            "results_at_utc": pd.to_datetime(
                ["2014-01-10 18:05", None, "2014-03-10 18:05"], utc=True
            ),
        }
    )
    sig = pd.Timestamp("2014-03-10 17:00", tz="UTC")
    assert R.outstanding(auc, "A", sig) == pytest.approx(15.0)


def test_daily_series_books_cost_at_exit() -> None:
    """Test: MTM moves are signed by the side and the cost lands on the exit day."""
    cal = [date(2015, 1, d) for d in (5, 6, 7, 8)]
    ev = pd.DataFrame({"side": [-1.0], "cost": [0.2], "exit": [cal[2]]}, index=[3])
    moves = {3: {cal[1]: 0.5, cal[2]: -1.0}}
    net, gross = R.daily_series(ev, moves, cal)
    assert gross.tolist() == pytest.approx([0.0, -0.5, 1.0, 0.0])
    assert net.tolist() == pytest.approx([0.0, -0.5, 0.8, 0.0])


# ---- FOMCSTIR-1 --------------------------------------------------------------------------------


def test_leg_path_carries_missing_marks() -> None:
    """Test: a session without a mark carries its move to the next marked session."""
    days = [date(2016, 3, 14), date(2016, 3, 15), date(2016, 3, 16), date(2016, 3, 17)]
    mk = R.StirMarks(
        c1={(1, days[0]): 98.50, (1, days[2]): 98.55},
        settle={(1, days[3]): 98.52},
    )
    path, levels = R.leg_path(mk, 1, days)
    assert path == pytest.approx([0.0, 5.0, -3.0])
    assert levels == ["a", "", "a", "b"]
    assert R.leg_path(mk, 2, days) is None


def test_fomc_root_by_window() -> None:
    """Test: GE in development, SR3 later."""
    assert R.fomc_root(date(2018, 12, 19)) == "GE"
    assert R.fomc_root(date(2019, 1, 30)) == "SR3"


def test_month_end_days() -> None:
    """Test: the last three business days of a month (EOM-1 earned days)."""
    got = R.month_end_days([date(2016, 3, 16)])
    assert got == {date(2016, 3, 29), date(2016, 3, 30), date(2016, 3, 31)}
