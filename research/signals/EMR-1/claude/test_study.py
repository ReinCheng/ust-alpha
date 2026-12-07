"""Synthetic tests of the EMR-1 trade function (`study.emr1_trades`) with known answers.

Run: `uv run --locked pytest research/signals/EMR-1/claude/test_study.py`.

The synthetic market has a handful of bars per day: ZF front and second contract at 10:00, 14:59,
15:00 and 16:00 New York; ES at 07:00, 14:54, 15:54 and 15:59. Prices are set so that every
answer (x, side, gross, exclusions, roll handling, the 16:00 clock from 2021-01) is known.
"""

import importlib.util
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("study.py")
    spec = importlib.util.spec_from_file_location("emr1_claude_study", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()


def _ts(d: date, hm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{d.isoformat()} {hm}", tz=NY).tz_convert("UTC")


def _bdays(a: str, b: str) -> list[date]:
    return [d.date() for d in pd.bdate_range(a, b)]


def _rates(days: list[date], front: dict[date, str], price: dict[tuple[date, str], float],
           skip: set[tuple[date, str]] = frozenset()) -> pd.DataFrame:  # fmt: skip
    """ZF bars: for each day the front and one other contract, at 10:00, 14:59, 15:00, 16:00."""
    ids = {"ZFH1": 1, "ZFM1": 2, "ZFU1": 3}
    rows = []
    for d in days:
        for sym in {front[d], "ZFM1" if front[d] == "ZFH1" else "ZFU1"}:
            for hm in ("10:00", "14:59", "15:00", "16:00"):
                if (d, hm) in skip:
                    continue
                p = price.get((d, sym), 100.0)
                o = p + (0.5 if hm in {"10:00", "14:59"} else 0.0) + (1.0 if hm == "16:00" else 0)
                rows.append(
                    {"ts": _ts(d, hm), "session_date": d, "instrument_id": ids[sym], "symbol": sym,
                     "open": o, "high": o + 0.1, "low": o - 0.1, "close": o + 0.05,
                     "volume": 10, "is_front": sym == front[d]}
                )  # fmt: skip
    return pd.DataFrame(rows).sort_values("ts", ignore_index=True)


def _es(days: list[date], level: dict[date, float], contract: dict[date, str],
        mark1600: dict[date, float] | None = None) -> pd.DataFrame:  # fmt: skip
    """ES bars: 07:00 open = 14:54 close = level (15:54 close = mark1600 or level), 15:59."""
    ids = {"ESH1": 11, "ESM1": 12}
    rows = []
    for d in days:
        lv = level[d]
        m16 = (mark1600 or {}).get(d, lv)
        for hm, o, c in (("07:00", lv, lv), ("14:54", lv, lv), ("15:54", m16, m16),
                         ("15:59", m16, m16 + 1.0)):  # fmt: skip
            rows.append(
                {"ts": _ts(d, hm), "session_date": d, "instrument_id": ids[contract[d]],
                 "symbol": contract[d], "open": o, "high": max(o, c), "low": min(o, c),
                 "close": c, "volume": 100}
            )  # fmt: skip
    return pd.DataFrame(rows).sort_values("ts", ignore_index=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Inputs of the synthetic market."""

    days: list[date]
    front: dict[date, str]
    contract: dict[date, str]
    level: dict[date, float]
    price: dict[tuple[date, str], float]


@pytest.fixture
def market() -> Market:
    """Dec 2020 .. Apr 2021 (crosses the 16:00 clock change)."""
    days = _bdays("2020-12-01", "2021-04-30")
    front = {d: ("ZFH1" if d < date(2021, 3, 1) else "ZFM1") for d in days}
    contract = {d: ("ESH1" if d < date(2021, 3, 15) else "ESM1") for d in days}
    level = dict.fromkeys(days, 3000.0)
    for d in days:
        if d >= date(2021, 1, 1):
            level[d] = 3100.0  # January up 3.33% at 14:55 marks
        if d >= date(2021, 2, 1):
            level[d] = 3000.0  # February down
        if d >= date(2021, 3, 15):
            level[d] = 3500.0  # new ES contract trades higher: the gap must be dropped
    price: dict[tuple[date, str], float] = {}
    for d in days:
        price[d, "ZFH1"] = 100.0
        price[d, "ZFM1"] = 99.0
    price[date(2021, 2, 1), "ZFH1"] = 99.0  # ZF falls 1% from Jan 29 to Feb 1
    return Market(days=days, front=front, contract=contract, level=level, price=price)


def _run(
    m: Market,
    *,
    clock: str = "registered",
    es_mark: str = "clock-5",
    rates: pd.DataFrame | None = None,
    es: pd.DataFrame | None = None,
) -> pd.DataFrame:
    r = rates if rates is not None else _rates(m.days, m.front, m.price)
    e = es if es is not None else _es(m.days, m.level, m.contract)
    return S.emr1_trades(
        r, e, root="ZF", clock=clock, es_mark=es_mark, start=date(2021, 1, 1),
        end=date(2021, 3, 31),
    ).set_index("month")  # fmt: skip


def test_short_after_es_gain_and_gross(market: Market) -> None:
    """An ES gain gives a short; 16:00 clock and 15:54 ES bar from 2021-01; known gross."""
    t = _run(market)
    jan = t.loc["2021-01"]
    assert jan["clock"] == "16:00"
    assert jan["es_bar"] == "15:54"
    assert jan["e"] == date(2021, 1, 29)
    assert jan["e_prev"] == date(2020, 12, 31)
    assert jan["e1"] == date(2021, 2, 1)
    # ES 15:54 close: 3000 on Dec 31, 3100 on Jan 29 -> +3.333%
    assert jan["x_pct"] == pytest.approx(100 * (3100 / 3000 - 1))
    assert jan["side"] == -1
    # 16:00 open: Jan 29 = 101, Feb 1 = 100 (base 99 + 1): short earns
    assert jan["gross_bp"] == pytest.approx(-1e4 * (100 / 101 - 1) / 4.1)
    assert jan["reason"] is None


def test_long_after_es_loss_and_15h_clock(market: Market) -> None:
    """An ES loss gives a long; the 15:00 clock uses 15:00 opens and 14:54 ES closes."""
    t = _run(market, clock="15:00", es_mark="14:55")
    feb = t.loc["2021-02"]
    assert feb["clock"] == "15:00"
    assert feb["x_pct"] == pytest.approx(100 * (3000 / 3100 - 1))
    assert feb["side"] == 1
    jan = t.loc["2021-01"]
    assert jan["gross_bp"] == pytest.approx(-1e4 * (99 / 100 - 1) / 4.1)


def test_roll_uses_exit_sessions_front(market: Market) -> None:
    """When the front switches on E+1 the trade is in the new front from E."""
    t = _run(market)
    feb = t.loc["2021-02"]  # front switches on Mar 1 = E+1: trade the new front from E
    assert feb["contract"] == "ZFM1"
    assert feb["front_on_e"] == 1
    assert feb["instrument_id"] == 2
    assert feb["gross_bp"] == pytest.approx(0.0)  # ZFM1 flat; the 1-point roll gap is not P&L


def test_es_contract_change_gap_dropped(market: Market) -> None:
    """The ES contract-change gap is dropped from x."""
    t = _run(market)
    mar = t.loc["2021-03"]
    # old contract 3000 from the Feb 26 mark to its Mar 12 last close (3000 + 1 at 15:59),
    # then the new contract from its Mar 15 first open (3500) to the Mar 31 mark (3500).
    assert mar["x_pct"] == pytest.approx(100 * (3001 / 3000 - 1))


def test_missing_marks_skip_and_exclude(market: Market) -> None:
    """A session without a ZF mark is skipped for E (no fallback)."""
    m = market
    skip = {(date(2021, 1, 29), "16:00")}
    t = _run(m, rates=_rates(m.days, m.front, m.price, skip))
    jan = t.loc["2021-01"]
    assert jan["e"] == date(2021, 1, 28)  # Jan 29 has no ZF mark: skipped, no fallback
    assert not jan["e_is_last_session"]
    feb = t.loc["2021-02"]
    assert feb["e_prev"] == date(2021, 1, 28)


def test_x_zero_listed(market: Market) -> None:
    """A zero ES month return (x = 0) is listed with its reason and has no P&L."""
    m = market
    lv = {
        d: (3000.0 if date(2021, 1, 1) <= d < date(2021, 2, 1) else v) for d, v in m.level.items()
    }
    t = _run(m, es=_es(m.days, lv, m.contract))
    assert t.loc["2021-01", "reason"] == S.REASON_X0
    assert np.isnan(t.loc["2021-01", "gross_bp"])


def test_pure_and_causal(market: Market) -> None:
    """Inputs unchanged; prices after entry/exit do not move positions/P&L."""
    m = market
    r = _rates(m.days, m.front, m.price)
    e = _es(m.days, m.level, m.contract)
    r0, e0 = r.copy(), e.copy()
    base = _run(m, rates=r, es=e)
    pd.testing.assert_frame_equal(r, r0)
    pd.testing.assert_frame_equal(e, e0)
    jan = base.loc["2021-01"]
    bad_r = S.corrupt_after(r, jan["entry_time"], keep_open=True, seed=1)
    bad_e = S.corrupt_after(e, jan["entry_time"] - pd.Timedelta(minutes=6), keep_open=False, seed=2)
    got = _run(m, rates=bad_r, es=bad_e).loc["2021-01"]
    for c in ("e", "e1", "contract", "side", "x_pct", "entry_time"):
        assert got[c] == jan[c]
    bad_r = S.corrupt_after(r, jan["exit_time"], keep_open=True, seed=3)
    bad_e = S.corrupt_after(e, jan["exit_time"], keep_open=False, seed=4)
    got = _run(m, rates=bad_r, es=bad_e).loc["2021-01"]
    assert got["gross_bp"] == pytest.approx(jan["gross_bp"], abs=1e-12)


def test_rejects_bad_arguments(market: Market) -> None:
    """Unknown clocks and ES marks raise."""
    with pytest.raises(ValueError, match="clock"):
        _run(market, clock="16:00")
    with pytest.raises(ValueError, match="clock"):
        _run(market, es_mark="15:55")


def test_nw_lag_floor() -> None:
    """NW lag is max(floor(4 (T/100)^(2/9)), 2)."""
    assert S.nw_lag(10) == 2
    assert S.nw_lag(102) == 4
    assert S.nw_lag(50) == 3
