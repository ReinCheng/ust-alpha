"""Known-answer tests of the L0 batch-33 screen B (``run_b33b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b33b -q``. Synthetic data except the two
seal tests at the end, which read the data tree when it exists (and skip otherwise). They fix the
seals (SQZ-1 never loads 2023-01-01 or later: ROLL-2's protected holdout; FOMCSTIR-1 never loads
2025), the causal z, the CTD proxy, the spread marks and P&L, the STIR pack P&L and costs, the
month-end flag and the ledger statistics.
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

from ustalpha.config import DATA_DIR
from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b33b.py"
    spec = importlib.util.spec_from_file_location("l0b33b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
HAS_DATA = (DATA_DIR / "studies" / "roll2" / "MANIFEST.json").is_file()


def test_guard_refuses_sealed_rows() -> None:
    """The 2025 seal and SQZ-1's 2023 seal both raise; earlier rows are recorded."""
    R.guard([date(2024, 12, 31)], "probe")
    assert R.LOADED["probe"] == date(2024, 12, 31)
    with pytest.raises(ValueError, match="sealed"):
        R.guard([date(2025, 1, 1)], "probe")
    R.guard([date(2022, 12, 30)], "probe_sqz", R.SQZ_SEAL)
    with pytest.raises(ValueError, match="sealed"):
        R.guard([date(2023, 1, 3)], "probe_sqz", R.SQZ_SEAL)
    with pytest.raises(ValueError, match="sealed"):
        R.guard([pd.Timestamp("2023-01-01 06:00", tz="UTC")], "probe_sqz", R.SQZ_SEAL)


def test_strip_and_bar_readers_refuse_the_seal() -> None:
    """Readers refuse an end past 2025-01-01 before touching any file."""
    with pytest.raises(ValueError, match="seal"):
        R.read_strip("SR3", date(2024, 1, 1), date(2025, 1, 2))
    with pytest.raises(ValueError, match="seal"):
        R.read_bars_1m("SR3", [(1, date(2025, 1, 2))])


def test_zscores_are_causal_and_need_six() -> None:
    """Z uses only earlier defined values (12 at most, 6 at least); None is skipped."""
    vals: list[float | None] = [1.0, 2.0, None, 3.0, 4.0, 5.0, 6.0, 10.0]
    z = R.zscores(vals)
    assert all(math.isnan(v) for v in z[:7])
    prev = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    assert z[7] == pytest.approx((10.0 - np.mean(prev)) / np.std(prev, ddof=1))
    rng = np.random.default_rng(3)
    x = pd.DataFrame(
        {"r": rng.normal(size=40)}, index=pd.date_range("2012-01-01", periods=40, freq="QS")
    )

    def f(s: pd.DataFrame) -> pd.Series:
        return pd.Series(R.zscores(list(s["r"].to_numpy(dtype=float))), index=s.index)

    assert_causal(f, x)


def test_side_rule() -> None:
    """+-0.5 thresholds inclusive; NaN is flat."""
    assert R.side_of(0.5) == 1
    assert R.side_of(-0.5) == -1
    assert R.side_of(0.49) == 0
    assert R.side_of(math.nan) == 0


def test_add_months_clips() -> None:
    """Month arithmetic clips the day of month."""
    assert R.add_months(date(2016, 3, 1), 21) == date(2017, 12, 1)
    assert R.add_months(date(2015, 1, 31), 1) == date(2015, 2, 28)
    assert R.add_months(date(2015, 12, 1), 300) == date(2040, 12, 1)


def _ref() -> object:
    sec = pd.DataFrame(
        {
            "cusip": ["A", "B", "C", "D"],
            "security_type": ["note", "note", "note", "bond"],
            "term_years": [2.0, 5.0, 2.0, 30.0],
            "maturity_d": [
                date(2016, 1, 31),
                date(2015, 12, 31),
                date(2016, 3, 31),
                date(2040, 2, 15),
            ],
            "first_auction_d": [
                date(2014, 1, 28),
                date(2010, 12, 28),
                date(2014, 3, 25),
                date(2010, 2, 10),
            ],
        }
    )
    auc = pd.DataFrame(
        {
            "cusip": ["A", "B", "B", "C"],
            "auction_d": [
                date(2014, 1, 28),
                date(2010, 12, 28),
                date(2014, 2, 1),
                date(2014, 3, 25),
            ],
            "total_accepted_usd": [30e9, 35e9, 5e9, 32e9],
        }
    )
    return R.CashRef(securities=sec, auctions=auc, basis=pd.DataFrame(), soma=pd.DataFrame())


def test_proxy_ctd_and_outstanding() -> None:
    """ZT basket: 21-24 months left from the delivery month; shortest maturity wins."""
    ref = _ref()
    # March 2014 delivery: 21 months -> 2015-12-01, 24 months -> 2016-03-01.
    assert R.proxy_ctd(ref, "ZT", date(2014, 3, 1), date(2014, 2, 13)) == "B"
    # June 2014 delivery: A and B have fewer than 21 months left; C (auctioned 2014-03-25) fits.
    assert R.proxy_ctd(ref, "ZT", date(2014, 6, 1), date(2014, 5, 14)) == "C"
    assert R.outstanding(ref, "B", date(2014, 1, 31)) == 35e9
    assert R.outstanding(ref, "B", date(2014, 2, 1)) == 40e9
    assert R.proxy_ctd(ref, "UB", date(2014, 3, 1), date(2014, 2, 13)) == "D"


def _tape() -> object:
    c1 = {(9, date(2014, 2, 13)): 0.50, (9, date(2014, 2, 20)): 0.40, (1, date(2014, 2, 13)): 125.0}
    settle = {
        (1, date(2014, 2, 14)): 125.0,
        (2, date(2014, 2, 14)): 124.45,
        (1, date(2014, 2, 18)): 125.0,
        (2, date(2014, 2, 18)): 124.6,
    }
    return R.RootTape(
        c1=c1,
        settle=settle,
        oi=pd.DataFrame(columns=["instrument_id", "open_interest", "open_interest_at"]),
    )


def test_spread_mark_and_roll_outcome() -> None:
    """C1 spread mark first, settlement spread second; entry moved back; path sums to the trade."""
    tape = _tape()
    fnd = date(2014, 2, 28)
    assert R.roll2.add_business_days(fnd, -10) == date(2014, 2, 13)
    roll = {
        "root": "ZN",
        "fnd": fnd,
        "prev_fnd": date(2013, 11, 29),
        "front_id": 1,
        "next_id": 2,
        "spread_id": 9,
        "spread_tick": 1 / 128,
        "front_tick": 1 / 64,
        "next_tick": 1 / 64,
    }
    assert R.spread_mark(tape, roll, date(2014, 2, 14)) == (pytest.approx(0.55), "settle")
    desk = {"ZN": R.desk_cost.DeskCost("ZN", 0.1, 0.0, 1.0, 10.0, "ZN")}
    # exit FND-2 = 2014-02-26 has no mark: moved back to 2014-02-20 (C1 mark 0.40)
    o = R.roll_outcome(tape, roll, desk, frozenset())
    assert o.entry == date(2014, 2, 13)
    assert o.exit == date(2014, 2, 20)
    scale = 1e4 / (125.0 * 6.3)
    assert o.long_gross == pytest.approx((0.40 - 0.50) * scale)
    assert sum(o.long_path.values()) == pytest.approx(o.long_gross)
    assert set(o.long_path) == {date(2014, 2, 14), date(2014, 2, 18), date(2014, 2, 20)}
    tr = R.to_trade(o, -1, "H1")
    assert tr.gross == pytest.approx(-o.long_gross)
    assert sum(tr.daily.values()) == pytest.approx(tr.net)
    assert o.cost == pytest.approx(1e4 * (1 / 128 + 5 / 1000) / (125.0 * 6.3))


def _meeting() -> object:
    return R.Meeting(
        t=date(2014, 6, 18),
        sample="development",
        t_m2=date(2014, 6, 16),
        t_m1=date(2014, 6, 17),
        t_p1=date(2014, 6, 19),
        month_end_overlap=False,
    )


def test_pack_trade_sign_cost_and_fallback() -> None:
    """Price up is a gain (rates down); settlement fallback; equal weights; tick-v1 cost."""
    m = _meeting()
    c1 = {(1, m.t_m2): 99.00, (1, m.t_p1): 99.05, (2, m.t_m2): 98.50}
    settle = {(2, m.t_p1): 98.48, (1, m.t): 99.02}
    levels: dict[str, int] = {}
    tr = R.pack_trade([(1, 0.005), (2, 0.005)], "GE", m, c1, settle, levels, "x")
    assert tr.gross == pytest.approx((5.0 - 2.0) / 2)
    assert tr.cost == pytest.approx(0.5 + 0.1)
    assert sum(tr.daily.values()) == pytest.approx(tr.net)
    assert levels == {"c1": 3, "settle": 1}
    assert tr.stresses["tick_1_5"] == pytest.approx(0.75 + 0.1)
    out = R.pack_trade([(3, 0.005)], "GE", m, c1, settle, {}, "y")
    assert isinstance(out, str)


def test_meetings_month_end_flag() -> None:
    """A meeting whose held sessions touch E-2..E is flagged (2014-01-29: E = 01-31)."""
    ms = {m.t: m for m in R.meetings()}
    assert ms[date(2014, 1, 29)].month_end_overlap
    assert not ms[date(2014, 6, 18)].month_end_overlap
    assert ms[date(2014, 1, 29)].t_m2 == date(2014, 1, 27)
    assert sum(m.sample == "development" for m in ms.values()) == 69


def test_zt_trend_needs_twenty() -> None:
    """Sum of the last 20 returns up to the day; fewer -> NaN."""
    marks = pd.DataFrame(
        {"session_date": [date(2014, 1, d) for d in range(1, 26)], "long_ret_bp": [1.0] * 25}
    )
    assert R.zt_trend(marks, date(2014, 1, 25)) == pytest.approx(20.0)
    assert math.isnan(R.zt_trend(marks, date(2014, 1, 10)))


def test_ledger_statistics() -> None:
    """Daily ledger reconciles; Holm is monotone; top-5 share."""
    t = R.Trade(
        key="a",
        day=date(2014, 1, 2),
        side=1,
        gross=1.0,
        cost=0.2,
        stresses={},
        daily={date(2014, 1, 2): 0.8},
    )
    s = R.daily_ledger([t], [date(2014, 1, 2), date(2014, 1, 3)])
    assert s.sum() == pytest.approx(0.8)
    bad = R.Trade(
        key="b",
        day=date(2014, 1, 2),
        side=1,
        gross=1.0,
        cost=0.2,
        stresses={},
        daily={date(2014, 1, 2): 0.5},
    )
    with pytest.raises(ValueError, match="reconcile"):
        R.daily_ledger([bad], [date(2014, 1, 2)])
    h = R.holm({"S1": 0.01, "S2": 0.04})
    assert h == {"S1": pytest.approx(0.02), "S2": pytest.approx(0.04)}
    assert R.top5_share(np.array([3.0, 1, 1, 1, 1, 1, -5])) == pytest.approx(7 / 3)


@pytest.mark.skipif(not HAS_DATA, reason="data tree absent")
def test_sqz_inputs_never_reach_rolls_protected_holdout() -> None:
    """SQZ-1's readers return nothing dated 2023-01-01 or later (ROLL-2 holdout)."""
    rolls = R.sqz_rolls()
    assert max(rolls["fnd"]) < R.SQZ_SEAL
    assert max(rolls["end_session"]) < R.SQZ_SEAL
    ref = R.cash_ref()
    assert max(ref.auctions["auction_d"]) < R.SQZ_SEAL
    assert max(ref.basis["session_d"]) < R.SQZ_SEAL
    assert max(ref.soma["op_d"]) < R.SQZ_SEAL
    tape = R.root_tape("ZN")
    assert max(d for _, d in tape.c1) < R.SQZ_SEAL
    assert max(d for _, d in tape.settle) < R.SQZ_SEAL


def test_written_results_respect_both_seals() -> None:
    """results.json records SQZ-1 loads before 2023 and every load before 2025."""
    path = Path(__file__).resolve().parent / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert all(date.fromisoformat(v) < R.SQZ_SEAL for v in res["latest_date_loaded_sqz"].values())
    assert all(date.fromisoformat(v) < R.SEAL for v in res["latest_date_loaded"].values())
    assert "recent" not in res["SQZ-1"]["variants"]["H1"]["windows"]
