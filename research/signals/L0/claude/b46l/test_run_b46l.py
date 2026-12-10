"""Known-answer tests of L0 batch 46 screen L (``run_b46l.py``): timing, causality, seal.

Run: ``uv run --locked pytest research/signals/L0/claude/b46l -q``. Synthetic data only, except
the last test, which reads the written ``results.json`` seal record when it exists.
"""

import importlib.util
import json
import math
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b46l.py"
    spec = importlib.util.spec_from_file_location("run_b46l", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _weekdays(start: date, n: int) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _market(days: list[date], rets: dict[str, np.ndarray] | None = None) -> object:
    n = len(days)
    marks = pd.DatetimeIndex(
        [pd.Timestamp(datetime.combine(d, time(15, 0)), tz=R.NY) for d in days]
    )
    inst = {}
    for root in R.TREASURY:
        ret = (rets or {}).get(root, np.zeros(n))
        inst[root] = R.Instrument(
            ret=np.asarray(ret, dtype=float),
            marked=np.ones(n, dtype=bool),
            roll=np.zeros(n, dtype=bool),
            cost=np.full(n, 0.1),
            stress=np.full(n, 0.3),
        )
    return R.Market(
        days=tuple(days),
        mark_ns=np.asarray(marks.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64),
        inst=inst,
    )


# ------------------------------------------------------------------ OPCOVER-1


def test_target_and_pair_rules() -> None:
    """Target and pair rules."""
    no_tn = ("ZT", "ZF", "ZN", "ZB", "UB")
    # 6-8y: ZN overlaps most; both neighbours 0 -> side away from the range (range below ZN mid)
    assert R.target_and_pair((6.0, 8.0), no_tn) == ("ZN", "ZB")
    # 9-12y: ZN target, range above ZN's midpoint -> shorter neighbour
    assert R.target_and_pair((9.0, 12.0), no_tn) == ("ZN", "ZF")
    # 20-30y: ZB and UB tie at 5y -> narrower window (UB); its only neighbour is ZB
    assert R.target_and_pair((20.0, 30.0), no_tn) == ("UB", "ZB")
    # inside the TN window: TN ties ZN and is narrower; neighbours ZN (0.4) and ZB (0) -> ZB
    assert R.target_and_pair((9.5, 9.9), R.TREASURY) == ("TN", "ZB")
    # no overlap: nearest window (2.5-3.5y is 0.5 from ZT and 0.67 from ZF)
    assert R.target_and_pair((2.5, 3.5), no_tn)[0] == "ZT"
    # least-overlap neighbour wins regardless of side
    assert R.target_and_pair((4.0, 7.0), no_tn) == ("ZF", "ZT")


def test_delivery_month_from_symbol() -> None:
    """Delivery month from symbol."""
    assert R.delivery_month_start("ZNU0", date(2010, 8, 17)) == date(2010, 9, 1)
    assert R.delivery_month_start("ZNH0", date(2019, 12, 20)) == date(2020, 3, 1)
    assert R.delivery_month_start("ZBZ9", date(2019, 11, 1)) == date(2019, 12, 1)


def _events(cs: list[float], target: str = "ZN") -> list[object]:
    days = _weekdays(date(2011, 1, 3), len(cs))
    return [
        R.OpEvent(day=d, target=target, pair="ZF", c=c, close=time(11, 0), n_ops=1)
        for d, c in zip(days, cs, strict=True)
    ]


def test_op_zscores_use_only_earlier_events() -> None:
    """Op zscores use only earlier events."""
    rng = np.random.default_rng(1)
    cs = list(rng.normal(1.2, 0.3, 30))
    z = R.op_zscores(_events(cs))
    assert all(math.isnan(v) for v in z[:10])  # fewer than 10 earlier events
    hist = cs[:10]
    assert z[10] == pytest.approx((cs[10] - np.mean(hist)) / np.std(hist, ddof=1))
    hist = cs[5:25]  # previous 20
    assert z[25] == pytest.approx((cs[25] - np.mean(hist)) / np.std(hist, ddof=1))
    later = cs.copy()
    later[29] = 99.0
    z2 = R.op_zscores(_events(later))
    assert z2[:29] == pytest.approx(z[:29], nan_ok=True)


def test_op_entry_waits_sixty_minutes_and_exit_d_plus_2() -> None:
    """Op entry waits sixty minutes and exit d plus 2."""
    days = _weekdays(date(2012, 3, 5), 10)
    m = _market(days)
    early = R.OpEvent(day=days[2], target="ZN", pair="ZF", c=1.0, close=time(14, 0), n_ops=1)
    late = R.OpEvent(day=days[2], target="ZN", pair="ZF", c=1.0, close=time(14, 10), n_ops=1)
    assert R.op_entry(m, early) == 2
    assert R.op_entry(m, late) == 3
    trades, _ = R.opcover_trades(m, [early], [1.0])
    assert (trades[0].entry, trades[0].exit) == (2, 4)
    assert trades[0].legs == (("ZN", -1.0), ("ZF", 1.0))  # high overhang: short the target
    trades, _ = R.opcover_trades(m, [late], [-1.0])
    assert (trades[0].entry, trades[0].exit) == (3, 4)
    assert trades[0].legs == (("ZN", 1.0), ("ZF", -1.0))


def test_opcover_no_stacking_per_pair() -> None:
    """Opcover no stacking per pair."""
    days = _weekdays(date(2012, 3, 5), 10)
    m = _market(days)
    evs = [
        R.OpEvent(day=days[1], target="ZN", pair="ZF", c=1.0, close=time(11, 0), n_ops=1),
        R.OpEvent(day=days[2], target="ZF", pair="ZN", c=1.0, close=time(11, 0), n_ops=1),
        R.OpEvent(day=days[2], target="ZB", pair="UB", c=1.0, close=time(11, 0), n_ops=1),
        R.OpEvent(day=days[3], target="ZN", pair="ZF", c=1.0, close=time(11, 0), n_ops=1),
    ]
    trades, skipped = R.opcover_trades(m, evs, [1.0, 1.0, 1.0, 1.0])
    assert [t.label for t in trades] == [
        days[1].isoformat(),
        days[2].isoformat(),
        days[3].isoformat(),
    ]
    assert skipped["stacked"] == 1  # same unordered pair still open; the new entry at exit is ok


def test_sale_arm_reverses_sign() -> None:
    """Sale arm reverses sign."""
    days = _weekdays(date(2012, 3, 5), 10)
    m = _market(days)
    ev = R.OpEvent(day=days[1], target="ZN", pair="ZF", c=1.0, close=time(11, 0), n_ops=1)
    trades, _ = R.opcover_trades(m, [ev], [1.0], sign=-1)
    assert trades[0].legs == (("ZN", 1.0), ("ZF", -1.0))


# ------------------------------------------------------------------ engine and statistics


def test_book_pnl_costs_and_rolls() -> None:
    """Book pnl costs and rolls."""
    days = _weekdays(date(2014, 1, 6), 8)
    ret = np.array([5.0, 1.0, 2.0, -1.0, 4.0, 8.0, 0.0, 0.0])
    m = _market(days, {"ZN": ret})
    zn = m.inst["ZN"]
    m.inst["ZN"] = R.Instrument(
        ret=zn.ret,
        marked=zn.marked,
        roll=np.array([False, True, False, True, False, True, False, False]),
        cost=zn.cost,
        stress=zn.stress,
    )
    b = R.book(m, R.Trade(legs=(("ZN", -0.5),), entry=1, exit=5))
    assert b.gross == pytest.approx(-0.5 * (2.0 - 1.0 + 4.0 + 8.0))  # sessions 2..5 only
    # entry + exit orders, plus one roll inside the hold (session 3); rolls at entry/exit are free
    assert b.cost == pytest.approx(0.5 * 0.1 * (1 + 1 + 2))
    assert b.stress == pytest.approx(0.5 * 0.3 * 4)
    assert b.rt == pytest.approx(2 * 0.5 * 0.1)
    assert set(b.daily_gross) == {2, 3, 4, 5}


def test_first_after_is_strict_and_refuses_pre_calendar_decisions() -> None:
    """First after is strict and refuses pre calendar decisions."""
    days = _weekdays(date(2015, 6, 1), 5)
    m = _market(days)
    at_mark = pd.Timestamp(datetime.combine(days[1], time(15, 0)), tz=R.NY)
    assert m.first_after(at_mark) == 2
    assert m.first_after(at_mark - pd.Timedelta(minutes=1)) == 1
    assert m.first_after(pd.Timestamp("2015-05-01 12:00", tz=R.NY)) == m.n


def test_window_drops_trades_exiting_after_the_window() -> None:
    """Window drops trades exiting after the window."""
    days = _weekdays(date(2018, 12, 24), 10)
    m = _market(days, {"ZN": np.ones(10)})
    trades = [
        R.Trade(legs=(("ZN", 1.0),), entry=0, exit=2),
        R.Trade(legs=(("ZN", 1.0),), entry=4, exit=7),  # 2018-12-28 -> 2019-01-02
    ]
    w = R.Window(name="development", start=date(2010, 6, 7), end=date(2018, 12, 31))
    wr = R.window_result(m, [R.book(m, t) for t in trades], w)
    assert len(wr.booked) == 1
    assert wr.straddling == 1
    assert wr.gross.sum() == pytest.approx(2.0)


def test_floored_t_takes_the_largest_standard_error() -> None:
    """Floored t takes the largest standard error."""
    rng = np.random.default_rng(3)
    x = rng.normal(0.1, 1.0, 500)
    x = x + 0.5 * np.r_[0.0, x[:-1]]  # positive autocorrelation: NW SE above iid
    t = R.floored_t(x)
    finite = [abs(t[k]) for k in ("t_iid", "t_nw10", "t_nw21")]
    assert abs(t["t_floored"]) == pytest.approx(min(finite))


def test_holm_known_answer() -> None:
    """Holm known answer."""
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": math.nan})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["c"] == pytest.approx(0.06)
    assert adj["b"] == pytest.approx(0.06)
    assert math.isnan(adj["d"])


# ------------------------------------------------------------------ RESDRAIN-1


def test_drain_decision_is_next_business_day_1600() -> None:
    """Drain decision is next business day 1600."""
    hol = R.us_holidays()
    assert R.business_day_after(date(2015, 11, 25), hol) == date(2015, 11, 27)  # Thanksgiving
    assert R.business_day_after(date(2016, 3, 2), hol) == date(2016, 3, 3)
    days = pd.date_range("2011-01-03", "2016-12-30", freq="B").date
    tga = pd.Series(np.linspace(100.0, 300.0, len(days)), index=pd.Index(days))
    rrp = pd.Series(50.0, index=pd.Index(days))
    sig = R.drain_signal(tga, rrp, hol)
    row = sig.loc[sig["wed"].eq(date(2015, 11, 25))].iloc[0]
    assert row["decision"] == pd.Timestamp("2015-11-27 16:00", tz=R.NY)
    # D undefined before the RRP is regular (2013-09-23) and z needs 52 prior D
    first = sig.loc[sig["z"].notna(), "wed"].min()
    assert first >= date(2013, 9, 23) + timedelta(weeks=R.DRAIN_WEEKS + R.DRAIN_MIN)


def test_drain_z_is_causal() -> None:
    """Drain z is causal."""
    hol = R.us_holidays()
    days = pd.date_range("2012-01-02", "2017-12-29", freq="B").date
    rng = np.random.default_rng(5)
    tga = pd.Series(200 + rng.normal(0, 20, len(days)).cumsum(), index=pd.Index(days))
    rrp = pd.Series(100 + rng.normal(0, 5, len(days)).cumsum(), index=pd.Index(days))
    a = R.drain_signal(tga, rrp, hol)
    tga2 = tga.copy()
    tga2.loc[[d >= date(2016, 6, 2) for d in tga2.index]] += 500.0
    b = R.drain_signal(tga2, rrp, hol)
    before = a["wed"] < date(2016, 6, 1)
    assert np.allclose(a.loc[before, "z"], b.loc[before, "z"], equal_nan=True)
    assert not np.allclose(a.loc[~before, "z"], b.loc[~before, "z"], equal_nan=True)


def test_drain_entry_after_dts_and_contract_m_plus_1() -> None:
    """Drain entry after dts and contract m plus 1."""
    days = _weekdays(date(2015, 11, 2), 40)
    m = _market(days)
    key = "ZQ|2015-12"
    m.inst[key] = R.Instrument(
        ret=np.zeros(40),
        marked=np.ones(40, dtype=bool),
        roll=np.zeros(40, dtype=bool),
        cost=np.full(40, 0.1),
        stress=np.full(40, 0.2),
    )
    sig = pd.DataFrame(
        {
            "wed": [date(2015, 11, 25)],
            "d_bn": [10.0],
            "z": [1.5],
            "decision": [pd.Timestamp("2015-11-27 16:00", tz=R.NY)],
        }
    )
    trades, _ = R.drain_trades(m, sig, R.zq_key)
    t = trades[0]
    assert days[t.entry] == date(2015, 11, 30)  # first mark after Friday 16:00
    assert t.exit - t.entry == R.DRAIN_HOLD
    assert t.legs == (("ZQ|2015-12", -1.0),)  # z >= 1: short m+1
    assert R.zq_key(date(2015, 12, 4)) == "ZQ|2016-01"


def test_quarter_clock_weeks() -> None:
    """Quarter clock weeks."""
    assert R.quarter_clock_week(date(2016, 3, 16))  # holds 15 March
    assert R.quarter_clock_week(date(2016, 7, 6))  # holds 30 June
    assert not R.quarter_clock_week(date(2016, 7, 13))
    assert not R.quarter_clock_week(date(2016, 4, 20))


# ------------------------------------------------------------------ DLEV-1


def _dealer(levels: list[float], segs: list[str]) -> pd.DataFrame:
    weds = pd.date_range("2005-01-05", periods=len(levels), freq="W-WED").date
    av = [
        pd.Timestamp(datetime.combine(d + timedelta(days=8), time(16, 15)), tz=R.NY) for d in weds
    ]
    return pd.DataFrame(
        {"level": levels, "segment": segs, "available_at": av}, index=pd.Index(weds, name="asof")
    )


def test_growth_never_crosses_a_break() -> None:
    """Growth never crosses a break."""
    lv = _dealer([float(100 + i) for i in range(30)], ["A"] * 15 + ["B"] * 15)
    g = R.growth(lv)
    assert math.isnan(g.iloc[12])  # no 13-week history
    assert g.iloc[13] == pytest.approx(math.log(113 / 100))
    assert all(math.isnan(v) for v in g.iloc[15:28])  # t-13 is in segment A
    assert g.iloc[28] == pytest.approx(math.log(128 / 115))


def test_trailing_z_is_causal_and_needs_min_obs() -> None:
    """Trailing z is causal and needs min obs."""
    rng = np.random.default_rng(7)
    g = pd.Series(rng.normal(0, 1, 200))
    z = R.trailing_z(g, 104, 52)
    assert z.iloc[:52].isna().all()
    prev = g.iloc[0:60]
    assert z.iloc[60] == pytest.approx((g.iloc[60] - prev.mean()) / prev.std(ddof=1))
    g2 = g.copy()
    g2.iloc[150:] += 10
    assert np.allclose(R.trailing_z(g2, 104, 52).iloc[:150], z.iloc[:150], equal_nan=True)


def test_dlev_tranche_enters_after_publication() -> None:
    """Dlev tranche enters after publication."""
    days = _weekdays(date(2012, 1, 2), 60)
    m = _market(days)
    asof = date(2012, 1, 4)
    available = pd.Series({asof: pd.Timestamp("2012-01-12 16:15", tz=R.NY)})
    trades, _ = R.dlev_trades(m, pd.Series({asof: 2.0}), available, "ZN")
    t = trades[0]
    assert days[t.entry] == date(2012, 1, 13)  # Friday 15:00 after Thursday 16:15
    assert days[t.exit] == date(2012, 2, 10)  # first session >= entry + 28 days
    assert t.legs == (("ZN", -0.25),)  # -clip(z, -1, 1) / 4


# ------------------------------------------------------------------ seal


def test_csv_reader_drops_sealed_rows(tmp_path: Path) -> None:
    """Csv reader drops sealed rows."""
    f = tmp_path / "x.csv"
    f.write_text("# source\ndate,v\n2024-12-31,1\n2025-01-01,2\n2026-03-01,3\n")
    out = R.read_csv_sealed(f, "date", "synthetic")
    assert out["date"].tolist() == ["2024-12-31"]
    assert R.LOADED["synthetic"] == "2024-12-31"


def test_guard_refuses_sealed_dates() -> None:
    """Guard refuses sealed dates."""
    with pytest.raises(R.SealError):
        R.guard("synthetic_bad", [date(2024, 6, 1), date(2025, 1, 1)])


def test_written_results_respect_the_seal() -> None:
    """Written results respect the seal."""
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert max(latest.values()) < "2025-01-01"
    assert res["calendar"]["last"] <= "2024-12-31"
    for arm in res["arms"]:
        assert arm["candidate_id"].count("-") == 1
        assert arm["arm"].isalnum()
