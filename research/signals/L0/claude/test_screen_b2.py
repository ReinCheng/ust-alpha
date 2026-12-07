"""Synthetic known-answer and causality tests of the L0 batch-2 screen (PEX-1).

Run: `uv run --locked pytest research/signals/L0/claude/test_screen_b2.py`.

The synthetic market has one bar per session and contract starting at 14:59 New York (the 15:00
mark), unless a test says otherwise; prices are set so every answer is known by hand.
"""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b2.py")
    spec = importlib.util.spec_from_file_location("l0b2_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()


def _ts(d: date, hm: str = "14:59") -> pd.Timestamp:
    return pd.Timestamp(f"{d.isoformat()} {hm}", tz=NY).tz_convert("UTC")


def _days(start: str, end: str) -> list[date]:
    return [t.date() for t in pd.bdate_range(start, end)]


# Monthly ES returns: small positive drifts, one crash month and one boom month after 26 months.
CRASH = (2012, 9)  # bottom quintile -> long ZQ contract for 2013-01 (ZQF3)
BOOM = (2012, 10)  # top quintile -> short ZQ contract for 2013-02 (ZQG3)


def _month_ret(y: int, m: int) -> float:
    if (y, m) == CRASH:
        return -0.08
    if (y, m) == BOOM:
        return 0.15
    return 0.002 + 0.001 * ((y * 12 + m) % 7)


def _market(start: str = "2010-06-07", end: str = "2013-01-31") -> tuple[pd.DataFrame, ...]:
    """Synthetic ES and ZQ bars and the session index.

    ES: one instrument, price constant within a month, jump on the month's first session. ZQ:
    outright contracts for months m+1..m+6 each session, price 99 + 0.001 x session index.
    """
    days = _days(start, end)
    es_rows, zq_rows = [], []
    level = 1000.0
    for i, d in enumerate(days):
        if i > 0 and d.month != days[i - 1].month:
            level *= 1.0 + _month_ret(d.year, d.month)
        es_rows.append({"ts": _ts(d), "session_date": d, "instrument_id": np.uint32(1),
                        "close": level})  # fmt: skip
        for a in range(1, 7):
            y, m = S.month_ahead(d, a)
            zq_rows.append({"ts": _ts(d), "session_date": d,
                            "instrument_id": np.uint32(1000 + y * 12 + m),
                            "symbol": S.zq_symbol(y, m), "close": 99.0 + 0.001 * i})  # fmt: skip
    es = pd.DataFrame(es_rows)
    zq = pd.DataFrame(zq_rows)
    return es, zq, pd.Series(range(len(days)), index=days)


# ---------------------------------------------------------------------------------------------
# Marks, symbols, month-end returns
# ---------------------------------------------------------------------------------------------


def test_marks_use_last_bar_of_the_hour() -> None:
    """The 15:00 mark falls back to the last bar of 14:00-14:59, never a 15:00 bar."""
    d = date(2015, 3, 2)
    bars = pd.DataFrame(
        {
            "ts": [_ts(d, "13:59"), _ts(d, "14:30"), _ts(d, "15:00")],
            "session_date": [d] * 3,
            "instrument_id": np.array([7, 7, 7], dtype=np.uint32),
            "close": [1.0, 2.0, 3.0],
        }
    )
    mk = S.marks(bars, 15)
    assert mk["price"].tolist() == [2.0]  # 14:30 fallback, not the 15:00 bar


def test_contract_marks_ignore_spreads() -> None:
    """Only outright ZQ symbols are marked; spreads and butterflies are ignored."""
    d = date(2015, 3, 2)
    bars = pd.DataFrame(
        {
            "ts": [_ts(d)] * 2,
            "session_date": [d] * 2,
            "instrument_id": np.array([1, 2], dtype=np.uint32),
            "symbol": ["ZQH5", "ZQ:BF H5-J5-K5"],
            "close": [99.8, 0.01],
        }
    )
    cm = S.contract_marks(bars, 15)
    assert cm["symbol"].tolist() == ["ZQH5"]


@pytest.mark.parametrize(
    ("d", "ahead", "sym"),
    [(date(2010, 10, 29), 4, "ZQG1"), (date(2012, 8, 31), 4, "ZQZ2"), (date(2018, 9, 28), 4,
     "ZQF9")],
)  # fmt: skip
def test_month_ahead_symbol(d: date, ahead: int, sym: str) -> None:
    """Contract month m + 4 maps to the CME symbol with a one-digit year."""
    assert S.zq_symbol(*S.month_ahead(d, ahead)) == sym


def test_month_end_returns_zero_roll_step() -> None:
    """Month returns chain within one contract; a contract change is a zero step."""
    days = _days("2015-01-26", "2015-03-31")
    px, inst = [], []
    for d in days:
        if d < date(2015, 2, 15):
            px.append(100.0 if d.month == 1 else 110.0)  # +10% from Jan end to Feb 2
            inst.append(1)
        else:
            px.append(500.0 if d < date(2015, 3, 1) else 550.0)  # new contract: jump ignored
            inst.append(2)
    iid = np.array(inst, dtype=np.uint32)
    bars = pd.DataFrame({"ts": [_ts(d) for d in days], "session_date": days,
                         "instrument_id": iid, "close": px})  # fmt: skip
    me = S.month_end_returns(bars)
    assert math.isnan(me["ret"].iloc[0])
    assert me["ret"].iloc[1] == pytest.approx(0.10)  # roll step counted as zero
    assert me["roll_zero_steps"].iloc[1] == 1
    assert me["ret"].iloc[2] == pytest.approx(0.10)
    assert me["session_date"].tolist() == [date(2015, 1, 30), date(2015, 2, 27), date(2015, 3, 31)]


def test_quintile_flags() -> None:
    """Quintiles read only prior returns and need 24 of them."""
    r = np.r_[np.nan, np.arange(1.0, 25.0), 0.5, 99.0, 12.0]
    elig, lo, hi = S.quintile_flags(r)
    assert not elig[:25].any()  # index 24 has 23 prior finite returns: not yet eligible
    assert elig[25]
    assert lo[25]
    assert hi[26]
    assert not lo[27]
    assert not hi[27]


# ---------------------------------------------------------------------------------------------
# Ledger: known answers
# ---------------------------------------------------------------------------------------------


def test_ledger_known_answer() -> None:
    """Crash and boom months pick the m + 4 contract and the hand-computed hold."""
    es, zq, idx = _market()
    led = S.pex1_ledger(es, zq)
    crash = led.loc[led["session_date"] == date(2012, 9, 28)].iloc[0]
    assert bool(crash["bottom"])
    assert not bool(crash["top"])
    assert crash["es_ret"] == pytest.approx(-0.08)
    assert crash["symbol"] == "ZQF3"
    assert crash["exit_date"] == date(2012, 10, 31)
    di = idx[date(2012, 10, 31)] - idx[date(2012, 9, 28)]
    assert crash["long_bp"] == pytest.approx(100.0 * 0.001 * di)
    boom = led.loc[led["session_date"] == date(2012, 10, 31)].iloc[0]
    assert bool(boom["top"])
    assert boom["symbol"] == "ZQG3"
    assert led["bottom"].sum() >= 1
    # First eligible month needs 24 prior returns (first return: July 2010) -> July 2012.
    assert led["session_date"].min() == date(2012, 7, 31)
    # No exit inside the data for the last month-end: never a trade.
    assert led["session_date"].max() == date(2012, 12, 31)


def test_ledger_missing_marks() -> None:
    """A missing entry mark skips the month; a missing exit mark falls back (C1)."""
    es, zq, _ = _market()
    drop_entry = (zq["session_date"] == date(2012, 9, 28)) & (zq["symbol"] == "ZQF3")
    drop_exit = (zq["session_date"] == date(2012, 11, 30)) & (zq["symbol"] == "ZQG3")
    led = S.pex1_ledger(es, zq.loc[~(drop_entry | drop_exit)])
    crash = led.loc[led["session_date"] == date(2012, 9, 28)].iloc[0]
    assert crash["skip"] == "no entry mark"
    assert math.isnan(crash["long_bp"])
    boom = led.loc[led["session_date"] == date(2012, 10, 31)].iloc[0]
    assert bool(boom["exit_fallback"])
    assert math.isfinite(boom["long_bp"])


def test_ledger_causal() -> None:
    """Corrupt every price after each entry mark: that entry's signal and contract are unchanged."""
    es, zq, _ = _market()
    base = S.pex1_ledger(es, zq).set_index("session_date")
    rng = np.random.default_rng(7)
    keys = ["es_ret", "bottom", "top", "symbol", "instrument_id"]
    for d in base.index:
        cut = _ts(d, "15:00")
        es_c = es.assign(close=es["close"].where(es["ts"] < cut, rng.uniform(1, 9999, len(es))))
        zq_c = zq.assign(close=zq["close"].where(zq["ts"] < cut, rng.uniform(90, 99, len(zq))))
        new = S.pex1_ledger(es_c, zq_c).set_index("session_date")
        assert d in new.index
        for k in keys:
            assert new.loc[d, k] == base.loc[d, k], (d, k)


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def test_nw_t_lag0_matches_iid_t() -> None:
    """Newey-West at lag 0 is the plain t; under 3 values it is NaN."""
    x = np.array([1.0, 2.0, 4.0, 7.0])
    e = x - x.mean()
    expect = x.mean() / math.sqrt(float(e @ e) / 4 / 4)
    assert S.nw_t(x, 0) == pytest.approx(expect)
    assert math.isnan(S.nw_t(np.array([1.0, 2.0]), 1))


def test_trade_stats_and_rules() -> None:
    """Trade statistics, expected validation N, MDE and the rule count by hand."""
    dates = [date(2011, 1, 31), date(2014, 1, 31), date(2014, 2, 28), date(2017, 1, 31)]
    exits = [date(2011, 2, 28), date(2014, 2, 28), date(2014, 3, 31), date(2017, 2, 28)]
    st = S.trade_stats(np.array([2.0, 3.0, 4.0, 1.0]), dates, exits, 0.5, years_observed=2.0)
    assert st["n"] == 4
    assert st["n_eff"] == pytest.approx(4.0)  # back-to-back holds do not overlap
    assert st["mean_net_bp"] == pytest.approx(2.0)
    assert st["gross_over_round_trip"] == pytest.approx(5.0)
    assert st["validation_expected_n"]["2019-2022"] == pytest.approx(8.0)
    sd = float(np.std([1.5, 2.5, 3.5, 0.5], ddof=1))
    assert st["validation_mde_bp"]["2019-2022"] == pytest.approx(2.0 * sd / math.sqrt(8.0))
    rl = S.rules(st)
    assert rl["subperiods_positive"] == 3
    assert rl["gross_ge_3x_round_trip"]


def test_impulse_path_known() -> None:
    """The impulse path follows one contract in the trade direction."""
    days = _days("2015-01-01", "2015-01-31")
    cm = pd.DataFrame({"session_date": days, "instrument_id": [5] * len(days),
                       "symbol": ["ZQK5"] * len(days),
                       "price": [99.0 + 0.01 * i for i in range(len(days))]})  # fmt: skip
    path = S.impulse_path(cm, days, [days[2]], [5], [-1.0])
    assert path[0]["mean_bp"] == pytest.approx(0.0)
    assert path[3]["mean_bp"] == pytest.approx(-3.0)
    assert path[10]["n"] == 1


def test_zq_cost_default() -> None:
    """Without a ZQ entry the cost is one 0.25 bp tick per order."""
    text = '[instruments.ZN]\nroot = "ZN"\ncost1 = -0.02\ncost2 = 0.0\ndv01_min_k = 3.0\n'
    model, note = S.zq_cost(text + "dv01_max_k = 3.0\n")
    assert model.round_trip_bp(3.0) == pytest.approx(0.5)
    assert "no ZQ entry" in note
