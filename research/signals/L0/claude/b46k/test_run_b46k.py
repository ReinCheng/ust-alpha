"""Tests of the batch 46 screen K runner: no lookahead (publication lags included), seal, ids.

Run from the repository root::

    uv run --locked pytest research/signals/L0/claude/b46k/test_run_b46k.py
"""

import importlib.util
import json
import math
import re
import sys
from datetime import date, time, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load(HERE / "run_b46k.py", "run_b46k_test")


def _weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _futures(days: list[date], ret: dict[str, np.ndarray] | None = None) -> object:
    n = len(days)
    ret = ret or {}
    return R.Futures(
        days=tuple(days),
        mark_ns=np.array([R.to_ns(d, time(15, 0)) for d in days], dtype=np.int64),
        has_mark={r: np.ones(n, dtype=bool) for r in R.ROOTS},
        ret={r: ret.get(r, np.zeros(n)) for r in R.ROOTS},
        roll_out={r: np.zeros(n, dtype=bool) for r in R.ROOTS},
        stress={r: np.full(n, 0.5) for r in R.ROOTS},
        symbol={r: [f"{r}U0"] * n for r in R.ROOTS},
        cost=dict.fromkeys(R.ROOTS, 0.1),
    )


# ------------------------------------------------------------------ seal


def test_seal_raises_on_holdout_dates() -> None:
    """A row dated 2025-01-01 or later raises; earlier rows are recorded."""
    R.seal("unit_ok", [date(2024, 12, 31)])
    assert R.LOADED["unit_ok"] == "2024-12-31"
    with pytest.raises(RuntimeError, match="sealed"):
        R.seal("unit_bad", [date(2024, 1, 1), date(2025, 1, 1)])


def test_csv_reader_drops_rows_from_2025(tmp_path: Path) -> None:
    """The streaming reader never builds a 2025 row."""
    p = tmp_path / "x.csv"
    p.write_text("# source\ndate,v\n2024-12-31,1\n2025-01-02,2\n")
    f = R.read_csv_sealed(p, "date", "unit_csv")
    assert list(f["date"]) == [date(2024, 12, 31)]


def test_run_loaded_nothing_after_the_seal() -> None:
    """The latest date the full run loaded is before 2025-01-01 for every input."""
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not built")
    res = json.loads(path.read_text())
    loaded = res["loaded_max_date"]
    assert loaded, "no input recorded"
    for name, last in loaded.items():
        assert date.fromisoformat(last) < R.SEAL, name


# ------------------------------------------------------------------ OPCOVER-1


def test_op_entry_waits_sixty_minutes_and_exits_on_d_plus_2() -> None:
    """Close 14:00 -> same-day 15:00 mark; close 14:15 -> next session; exit at D+2 either way."""
    days = _weekdays(date(2012, 3, 5), 8)
    fx = _futures(days)
    ev = [
        R.OpEvent(day=days[1], close=time(14, 0), target="ZN", pair="ZF", c=0.0, n_ops=1),
        R.OpEvent(day=days[4], close=time(14, 15), target="ZB", pair="UB", c=0.0, n_ops=1),
    ]
    trades, _ = R.opcover_trades(
        ev, [1.0, 1.0], fx, pos_fn=lambda z: R.threshold_pos(z, 1.0), hold=2
    )
    assert [(t.entry, t.exit) for t in trades] == [(days[1], days[3]), (days[5], days[6])]
    assert all(t.side == -1 for t in trades)  # high cover: short the target


def test_no_stacking_per_root_pair() -> None:
    """A second event on the same unordered pair inside an open trade is skipped."""
    days = _weekdays(date(2012, 3, 5), 8)
    fx = _futures(days)
    ev = [
        R.OpEvent(day=days[1], close=time(11, 0), target="ZN", pair="ZF", c=0.0, n_ops=1),
        R.OpEvent(day=days[2], close=time(11, 0), target="ZF", pair="ZN", c=0.0, n_ops=1),
        R.OpEvent(day=days[2], close=time(11, 0), target="ZB", pair="UB", c=0.0, n_ops=1),
    ]
    trades, notes = R.opcover_trades(
        ev, [1.0] * 3, fx, pos_fn=lambda z: R.threshold_pos(z, 1.0), hold=2
    )
    assert len(trades) == 2
    assert notes["skipped_stacking"] == 1


def test_event_z_uses_only_earlier_events() -> None:
    """Changing a later event's cover leaves every earlier z unchanged; < 10 history -> NaN."""
    rng = np.random.default_rng(1)
    cs = rng.normal(1.2, 0.3, 40)

    def events(c: np.ndarray) -> list[object]:
        return [
            R.OpEvent(
                day=date(2011, 1, 3) + timedelta(days=k),
                close=time(11),
                target="ZN",
                pair="ZF",
                c=float(v),
                n_ops=1,
            )
            for k, v in enumerate(c)
        ]

    z0 = R.event_z(events(cs))
    bumped = cs.copy()
    bumped[30:] += 5.0
    z1 = R.event_z(events(bumped))
    assert all(math.isnan(v) for v in z0[:10])
    np.testing.assert_allclose(z0[10:30], z1[10:30])
    h = cs[5:25]
    assert z0[25] == pytest.approx((cs[25] - h.mean()) / h.std(ddof=1))


def test_target_and_pair() -> None:
    """A 4-6 year range in 2010 targets ZF; the pair is on the side away from the range."""
    bk = {
        "ZT": (date(2012, 6, 1), date(2012, 9, 1)),
        "ZF": (date(2014, 11, 1), date(2015, 12, 1)),
        "ZN": (date(2017, 3, 1), date(2020, 9, 1)),
    }
    assert R.choose_target(bk, date(2014, 8, 15), date(2016, 7, 31)) == "ZF"
    assert R.choose_pair(bk, "ZF", date(2014, 8, 15), date(2016, 7, 31)) == "ZT"
    assert R.choose_pair(bk, "ZF", date(2014, 1, 1), date(2015, 2, 1)) == "ZN"


def test_delivery_month_from_symbol() -> None:
    """ZNU0 traded in August 2010 delivers in September 2010; ZNH1 in December 2020 -> 2021."""
    assert R.delivery_first_day("ZNU0", date(2010, 8, 17)) == date(2010, 9, 1)
    assert R.delivery_first_day("ZNH1", date(2020, 12, 28)) == date(2021, 3, 1)


def test_futures_trade_books_only_returns_after_entry() -> None:
    """Entry-session return is not earned; entry, exit and roll orders are charged."""
    days = _weekdays(date(2015, 1, 5), 6)
    ret = np.array([100.0, 7.0, 1.0, 2.0, 3.0, 50.0])
    fx = _futures(days, {"ZN": ret})
    fx.roll_out["ZN"][2] = True
    t = R.fut_trade(fx, 1, 4, {"ZN": 1.0}, side=1)
    assert t is not None
    assert t.gross == pytest.approx(6.0)
    assert t.cost == pytest.approx(0.1 * 4)
    assert t.rt == pytest.approx(0.2)
    assert t.days == tuple(days[1:5])


# ------------------------------------------------------------------ RESDRAIN-1


def _tga_rrp() -> tuple[pd.Series, pd.Series]:
    days = _weekdays(date(2012, 1, 2), 900)
    rng = np.random.default_rng(3)
    tga = pd.Series(300 + np.cumsum(rng.normal(0, 5, len(days))), index=pd.Index(days))
    rrp = pd.Series(50.0, index=pd.Index([d for d in days if d >= date(2013, 9, 23)]))
    return tga, rrp


def test_drain_public_time_is_next_dts_day_16h() -> None:
    """Wednesday's value is public at 16:00 New York on the next DTS record date (Thursday)."""
    tga, rrp = _tga_rrp()
    sig = R.drain_signal(tga, rrp)
    row = sig[sig["wed"] == date(2014, 3, 5)].iloc[0]
    assert row["rec"] == date(2014, 3, 5)
    assert int(row["public_ns"]) == R.to_ns(date(2014, 3, 6), time(16, 0))
    assert row["x_bn"] == pytest.approx(float(tga.loc[date(2014, 3, 5)]) + 50.0)
    pre = sig[sig["wed"] == date(2013, 3, 6)].iloc[0]
    assert pre["x_bn"] == pytest.approx(float(tga.loc[date(2013, 3, 6)]))  # no ON RRP yet


def test_drain_z_is_causal() -> None:
    """Perturbing TGA after a week leaves that week's D and z unchanged."""
    tga, rrp = _tga_rrp()
    a = R.drain_signal(tga, rrp)
    cut = date(2014, 6, 4)
    tga2 = tga.copy()
    tga2.loc[tga2.index > cut] += 400.0
    b = R.drain_signal(tga2, rrp)
    keep = a["wed"] <= cut
    np.testing.assert_allclose(a.loc[keep, "z"].to_numpy(float), b.loc[keep, "z"].to_numpy(float))
    assert a.loc[keep, "z"].notna().sum() > 50


def test_resdrain_enters_after_public_time_on_m_plus_1() -> None:
    """A Thursday 16:00 signal trades Friday's settlement in next month's ZQ for 10 sessions."""
    days = _weekdays(date(2015, 3, 2), 30)
    key = R.zq_m1_key(date(2015, 3, 6))
    assert key == "ZQ|2015-04"
    rates = pd.DataFrame({key: np.linspace(20.0, 30.0, len(days))}, index=pd.Index(days))
    ticks = pd.DataFrame({key: np.full(len(days), 0.5)}, index=pd.Index(days))
    strip = R.Strip(
        root="ZQ", days=tuple(days), rate_bp=rates, tick_bp=ticks, month={}, front_fwd={}
    )
    sig = pd.DataFrame(
        {
            "wed": [date(2015, 3, 4)],
            "z": [1.5],
            "public_ns": [R.to_ns(date(2015, 3, 5), time(16, 0))],
        }
    )
    trades, _ = R.resdrain_trades(sig, strip, contract=R.zq_m1_key)
    assert len(trades) == 1
    t = trades[0]
    assert t.entry == date(2015, 3, 6)
    assert t.exit == days[days.index(date(2015, 3, 6)) + 10]
    step = 10.0 / (len(days) - 1)
    assert t.gross == pytest.approx(10 * step)  # short ZQ earns the rate rise
    assert t.side == -1


def test_quarter_clock_week() -> None:
    """Weeks with 15 March or 30 June are flagged; an ordinary week is not."""
    assert R.quarter_clock_week(date(2016, 3, 16))
    assert R.quarter_clock_week(date(2016, 7, 6))  # 30 June to 6 July
    assert R.quarter_clock_week(date(2016, 7, 13)) is False
    assert R.quarter_clock_week(date(2016, 3, 9)) is False
    assert R.quarter_clock_week(date(2016, 3, 22)) is False


# ------------------------------------------------------------------ DLEV-1


def _pd_frame() -> pd.DataFrame:
    days = [date(2010, 1, 6) + timedelta(days=7 * k) for k in range(200)]
    rng = np.random.default_rng(5)
    v = np.exp(np.cumsum(rng.normal(0, 0.02, len(days)))) * 1000
    brk = ["A" if d < date(2012, 1, 1) else "B" for d in days]
    avail = [pd.Timestamp(R.to_ns(d + timedelta(days=8), time(16, 15)), tz="UTC") for d in days]
    return pd.DataFrame({"brk": brk, "avail": avail, "v": v}, index=pd.Index(days))


def test_growth_dropped_across_a_break_and_z_causal() -> None:
    """Growth is NaN across a break; z ignores later rows."""
    s = _pd_frame()
    g = R.growth_z(s)
    first_b = s.index[[b == "B" for b in s["brk"]]][0]
    k = list(s.index).index(first_b)
    assert g["g"].iloc[k : k + 13].isna().all()
    assert np.isfinite(g["g"].iloc[k + 13])
    s2 = s.copy()
    s2.iloc[150:, s2.columns.get_loc("v")] *= 3.0
    g2 = R.growth_z(s2)
    np.testing.assert_allclose(
        g["z"].iloc[:150].to_numpy(float), g2["z"].iloc[:150].to_numpy(float)
    )


def test_dlev_tranche_enters_after_release_and_holds_28_days() -> None:
    """Released Thursday 16:15 -> enters Friday's 15:00 mark, exits on the first mark 28 days on."""
    days = _weekdays(date(2014, 1, 6), 60)
    fx = _futures(days)
    rel = pd.Timestamp(R.to_ns(date(2014, 1, 16), time(16, 15)), tz="UTC")
    s = pd.DataFrame({"z": [2.0], "avail": [rel]}, index=pd.Index([date(2014, 1, 8)]))
    trades, _ = R.dlev_trades(s, fx, "ZN")
    assert len(trades) == 1
    assert trades[0].entry == date(2014, 1, 17)
    assert trades[0].exit == date(2014, 2, 14)
    assert trades[0].rt == pytest.approx(2 * 0.1 * 0.25)  # -clip(z)/4 units
    stale = pd.DataFrame(
        {"z": [2.0], "avail": [rel - pd.Timedelta(days=30)]}, index=pd.Index([date(2013, 12, 9)])
    )
    assert R.dlev_trades(stale, fx, "ZN")[0] == []


def test_dlev_signal_cannot_trade_before_release() -> None:
    """A release one minute after a 15:00 mark trades the next session, never that mark."""
    days = _weekdays(date(2014, 1, 6), 40)
    fx = _futures(days)
    rel = pd.Timestamp(R.to_ns(date(2014, 1, 16), time(15, 1)), tz="UTC")
    s = pd.DataFrame({"z": [-1.0], "avail": [rel]}, index=pd.Index([date(2014, 1, 8)]))
    t = R.dlev_trades(s, fx, "ZN")[0][0]
    assert t.entry == date(2014, 1, 17)
    assert t.side == 1


# ------------------------------------------------------------------ statistics and outputs


def test_floored_t_and_holm() -> None:
    """Floored t never exceeds the iid t; Holm is monotone and capped at 1."""
    x = np.random.default_rng(7).normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert abs(R.floored_t(x)) <= abs(iid) + 1e-12
    h = R.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert h == pytest.approx({"a": 0.03, "b": 0.08, "c": 0.5})


def test_trials_rows_follow_the_contract() -> None:
    """Candidate ids <ID>/<arm>/b46k with one hyphen in the ID; finite values; status ok."""
    path = HERE / "trials.jsonl"
    if not path.is_file():
        pytest.skip("trials.jsonl not built")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line]
    assert rows
    pat = re.compile(r"^[A-Z0-9]+-[0-9]+/[A-Za-z0-9]+/b46k$")
    for r in rows:
        assert pat.match(r["candidate_id"]), r["candidate_id"]
        assert r["candidate_id"].split("/")[0].count("-") == 1
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
        assert r["sample"] in {"development", "validation", "recent"}
        assert r["run_id"] == "claude-r0-20261209"
