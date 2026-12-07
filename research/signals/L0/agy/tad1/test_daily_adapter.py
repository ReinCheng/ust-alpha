"""Known-answer synthetic and causality tests for ``daily_adapter.py`` (TAD-1 Phase 1).

Run: ``uv run --locked pytest research/signals/L0/agy/tad1/test_daily_adapter.py``.

Covers:
1. Per-contract daily bar OHLCV aggregation (overnight open, strictly <= 15:00 NY high/low/volume,
   14:59 NY mark close, 15:00 NY fill bar, exclusion of post-15:00 bars).
2. Rolls at 15:00 on the session before the front contract switches (causal ratio-chained continuous
   series, exact same-contract returns, 0/1/2 roll order accounting, strict roll failure).
3. Missing 15:00 fill bar (causal forward-fill from 15:00 mark without peeking at 15:05) and
   missing 14:59 mark bar (C1 fallback to last 14:00-14:59 bar).
4. Holiday early-close and phantom Sunday sessions (skipped cleanly; single same-contract return
   spans the holiday; weekly bar closes on Thursday when Friday is a holiday).
5. TN rows prior to ``2016-01-11`` dropped.
6. ``cap_hold``, weekly target expansion, ``desk_cost.toml`` 3k loader, and end-to-end execution
   of ``ustalpha.ta`` rules (``families_a``, ``families_b.candles``, ``families_b.patterns``).
7. Strict causality tests (``assert_causal`` on bar building and rules, post-15:00 corruption,
   weekly bar truncation, and simulator target causality).
"""

import importlib.util
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta import engine as eng
from ustalpha.ta import families_a
from ustalpha.ta.families_b import candles, patterns

NY = ZoneInfo("America/New_York")


def _load_adapter() -> ModuleType:
    """Import sibling ``daily_adapter.py`` without mutating ``sys.path``."""
    path = Path(__file__).with_name("daily_adapter.py")
    spec = importlib.util.spec_from_file_location("tad1_daily_adapter", path)
    if spec is None or spec.loader is None:
        msg = f"could not load {path}"
        raise RuntimeError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


DA = _load_adapter()


def _ny_bar(
    session_date: date,
    wall_date: date,
    hhmm: str,
    inst: int,
    *,
    open_: float,
    high: float,
    low: float,
    close: float,
    volume: float = 100.0,
) -> dict[str, object]:
    """Create one synthetic 1-minute bar stamped at its UTC start time."""
    t = time.fromisoformat(hhmm)
    ts = pd.Timestamp(datetime.combine(wall_date, t), tz=NY).tz_convert("UTC")
    return {
        "ts": ts,
        "session_date": session_date,
        "instrument_id": inst,
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    }


def _session_bars(
    d: date,
    inst: int,
    *,
    o: float,
    h: float,
    lo: float,
    c_1459: float,
    c_1500: float | None = None,
    post_1500_spike: float | None = None,
    include_1459: bool = True,
    fallback_hhmm: str | None = None,
    fallback_close: float | None = None,
    vol: float = 100.0,
) -> list[dict[str, object]]:
    """Build synthetic 1-minute bars of one session (overnight open, RTH extremes, mark, fill)."""
    rows: list[dict[str, object]] = [
        _ny_bar(
            d,
            d - timedelta(days=1),
            "18:00",
            inst,
            open_=o,
            high=o + 0.1,
            low=o - 0.1,
            close=o,
            volume=vol,
        ),
        _ny_bar(d, d, "09:30", inst, open_=o, high=h, low=lo, close=(h + lo) / 2.0, volume=vol),
    ]
    if fallback_hhmm is not None and fallback_close is not None:
        rows.append(
            _ny_bar(
                d,
                d,
                fallback_hhmm,
                inst,
                open_=fallback_close,
                high=fallback_close,
                low=fallback_close,
                close=fallback_close,
                volume=vol,
            )
        )
    if include_1459:
        rows.append(
            _ny_bar(
                d,
                d,
                "14:59",
                inst,
                open_=c_1459,
                high=c_1459,
                low=c_1459,
                close=c_1459,
                volume=vol,
            )
        )
    if c_1500 is not None:
        rows.append(
            _ny_bar(
                d,
                d,
                "15:00",
                inst,
                open_=c_1500,
                high=c_1500,
                low=c_1500,
                close=c_1500,
                volume=vol,
            )
        )
    if post_1500_spike is not None:
        rows.append(
            _ny_bar(
                d,
                d,
                "15:30",
                inst,
                open_=post_1500_spike,
                high=post_1500_spike + 5.0,
                low=post_1500_spike - 5.0,
                close=post_1500_spike,
                volume=9999.0,
            )
        )
    return rows


def _make_weekdays(start: date, count: int) -> list[date]:
    """Return ``count`` consecutive Mon-Fri dates starting from ``start``."""
    out: list[date] = []
    cur = start
    while len(out) < count:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def test_daily_ohlcv_excludes_post_1500_bars() -> None:
    """Daily OHLCV uses only bars closing <= 15:00 NY; fill uses the 15:00 NY bar close."""
    d1 = date(2016, 3, 1)
    raw = pd.DataFrame(
        _session_bars(
            d1,
            10,
            o=125.0,
            h=126.5,
            lo=124.25,
            c_1459=125.75,
            c_1500=125.80,
            post_1500_spike=140.0,
            vol=200.0,
        )
    )
    daily = DA.build_contract_daily_bars(raw)
    assert len(daily) == 1
    row = daily.iloc[0]
    assert row["session_date"] == d1
    assert row["instrument_id"] == 10
    assert row["open"] == pytest.approx(125.0)
    assert row["high"] == pytest.approx(126.5)  # 15:30 spike of 145.0 excluded!
    assert row["low"] == pytest.approx(124.25)
    assert row["close"] == pytest.approx(125.75)
    assert row["volume"] == pytest.approx(600.0)  # 3 bars <= 15:00 NY; 15:00 and 15:30 excluded
    assert row["n_minutes"] == 3
    assert not bool(row["mark_is_fallback"])
    assert row["fill_price"] == pytest.approx(125.80)
    assert not bool(row["fill_is_fallback"])
    assert row["close_time"] == pd.Timestamp("2016-03-01 15:00:00", tz=NY).tz_convert("UTC")
    assert row["fill_time"] == pd.Timestamp("2016-03-01 15:01:00", tz=NY).tz_convert("UTC")


def test_roll_same_contract_returns_and_order_accounting() -> None:
    """Roll at 15:00 on the session before front switches; zero cross-contract return."""
    d1, d2, d3, d4 = date(2016, 3, 7), date(2016, 3, 8), date(2016, 3, 9), date(2016, 3, 10)
    # Contract 10 is front on d1, d2 (~100); contract 20 is front on d3, d4 (~110, 10pt basis!).
    rows = [
        *_session_bars(d1, 10, o=100.0, h=100.5, lo=99.5, c_1459=100.0, c_1500=100.0),
        *_session_bars(d2, 10, o=100.0, h=101.2, lo=99.8, c_1459=101.0, c_1500=101.0),
        *_session_bars(d2, 20, o=110.0, h=110.5, lo=109.5, c_1459=110.0, c_1500=110.0),
        *_session_bars(d3, 20, o=110.2, h=112.0, lo=110.0, c_1459=111.1, c_1500=111.1),
        *_session_bars(d4, 20, o=111.1, h=111.5, lo=110.0, c_1459=110.55, c_1500=110.55),
    ]
    raw = pd.DataFrame(rows)
    front = {d1: 10, d2: 10, d3: 20, d4: 20}
    order_cost = 0.02
    mkt = DA.build_daily_market("ZN", raw, front, order_cost)
    bars = mkt.daily_bars

    # Check causal ratio-chaining: cont_close[d3]/cont_close[d2] == 111.1 / 110.0 exactly.
    assert bars["close"].iloc[0] == pytest.approx(100.0)
    assert bars["close"].iloc[1] == pytest.approx(101.0)
    expected_scale = 101.0 / 110.0
    assert bars["scale_factor"].iloc[2] == pytest.approx(expected_scale)
    assert bars["close"].iloc[2] / bars["close"].iloc[1] == pytest.approx(111.1 / 110.0)
    assert bars["close"].iloc[3] / bars["close"].iloc[2] == pytest.approx(110.55 / 111.1)
    assert bars["raw_close"].iloc[2] == pytest.approx(111.1)
    assert bars["rolled_from_prev"].tolist() == [False, False, True, False]

    # Case 1: Hold long through the roll (enter d1, hold d2/d3, force-closed d4).
    res = DA.simulate_daily(mkt, [1.0, 1.0, 1.0, 1.0])
    dur = DA.DURATION["ZN"]
    r_d2 = (101.0 / 100.0 - 1.0) * 1e4 / dur
    r_d3 = (111.1 / 110.0 - 1.0) * 1e4 / dur  # strictly contract 20!
    r_d4 = (110.55 / 111.1 - 1.0) * 1e4 / dur
    assert res.daily_gross_bp.tolist() == pytest.approx([0.0, r_d2, r_d3, r_d4])
    assert res.daily_orders.tolist() == [1, 2, 0, 1]  # open d1, roll d2 (2 orders), close d4
    assert len(res.trades) == 1
    tr = res.trades.iloc[0]
    assert (tr["entry_session"], tr["exit_session"], tr["hold_sessions"]) == (d1, d4, 3)
    assert (tr["n_rolls"], tr["orders"]) == (1, 4)
    assert tr["gross_bp"] == pytest.approx(r_d2 + r_d3 + r_d4)
    assert tr["net_bp"] == pytest.approx(r_d2 + r_d3 + r_d4 - 4.0 * order_cost)
    assert res.trades["net_bp"].sum() == pytest.approx(res.daily_net_bp.sum())
    assert res.trades["stress_net_bp"].sum() == pytest.approx(res.daily_stress_net_bp.sum())

    # Case 2: Enter fresh on roll day d2 -> 1 order (opens directly in contract 20).
    res_enter = DA.simulate_daily(mkt, [0.0, 1.0, 0.0, 0.0])
    assert res_enter.daily_orders.tolist() == [0, 1, 1, 0]
    assert res_enter.trades["gross_bp"].iloc[0] == pytest.approx(r_d3)
    assert res_enter.trades["net_bp"].iloc[0] == pytest.approx(r_d3 - 2.0 * order_cost)
    assert res_enter.trades["n_rolls"].iloc[0] == 0

    # Case 3: Exit on roll day d2 -> 1 order (closes contract 10 only).
    res_exit = DA.simulate_daily(mkt, [1.0, 0.0, 0.0, 0.0])
    assert res_exit.daily_orders.tolist() == [1, 1, 0, 0]
    assert res_exit.trades["gross_bp"].iloc[0] == pytest.approx(r_d2)
    assert res_exit.trades["net_bp"].iloc[0] == pytest.approx(r_d2 - 2.0 * order_cost)

    # Case 4: Flip on roll day d2 -> 2 orders (closes 10, opens short 20).
    res_flip = DA.simulate_daily(mkt, [1.0, -1.0, 0.0, 0.0])
    assert res_flip.daily_orders.tolist() == [1, 2, 1, 0]
    assert len(res_flip.trades) == 2
    assert res_flip.trades["gross_bp"].tolist() == pytest.approx([r_d2, -r_d3])
    assert res_flip.trades["net_bp"].sum() == pytest.approx(res_flip.daily_net_bp.sum())

    # Case 5: Missing new-contract mark on roll session fails closed when strict_rolls=True.
    raw_missing = raw.loc[~((raw["session_date"] == d2) & (raw["instrument_id"] == 20))]
    with pytest.raises(ValueError, match="has no 15:00 mark on roll session"):
        DA.build_daily_market("ZN", raw_missing, front, order_cost, strict_rolls=True)


def test_missing_1500_fill_and_c1_fallback_mark() -> None:
    """Missing 15:00 bar forward-fills from 15:00 mark; missing 14:59 falls back to 14:00-14:58."""
    d1, d2 = date(2016, 4, 4), date(2016, 4, 5)
    rows = [
        # d1: 14:59 exists (120.0), 15:00 MISSING, 15:30 has huge spike (must NOT peek!)
        *_session_bars(
            d1,
            10,
            o=119.5,
            h=120.5,
            lo=119.0,
            c_1459=120.0,
            c_1500=None,
            post_1500_spike=135.0,
        ),
        # d2: 14:59 MISSING, fallback bar at 14:45 (121.0), 15:00 exists (121.2)
        *_session_bars(
            d2,
            10,
            o=120.0,
            h=121.5,
            lo=119.8,
            c_1459=121.0,
            c_1500=121.2,
            include_1459=False,
            fallback_hhmm="14:45",
            fallback_close=121.0,
        ),
    ]
    mkt = DA.build_daily_market("ZN", pd.DataFrame(rows), {d1: 10, d2: 10}, 0.01)
    bars = mkt.daily_bars
    assert len(bars) == 2

    # d1: exact mark, fallback fill (from 14:59 close 120.0, ignoring 15:30 spike)
    assert bars["close"].iloc[0] == pytest.approx(120.0)
    assert not bool(bars["mark_is_fallback"].iloc[0])
    assert bars["fill_price"].iloc[0] == pytest.approx(120.0)
    assert bool(bars["fill_is_fallback"].iloc[0])

    # d2: fallback mark (from 14:45 close 121.0), exact 15:00 fill (121.2)
    assert bars["close"].iloc[1] == pytest.approx(121.0)
    assert bool(bars["mark_is_fallback"].iloc[1])
    assert bars["fill_price"].iloc[1] == pytest.approx(121.2)
    assert not bool(bars["fill_is_fallback"].iloc[1])

    # Long from d1 -> d2 earns (121.2 / 120.0 - 1) * 1e4 / 6.3
    res = DA.simulate_daily(mkt, [1.0, 0.0])
    expected_g = (121.2 / 120.0 - 1.0) * 1e4 / DA.DURATION["ZN"]
    assert res.trades["gross_bp"].iloc[0] == pytest.approx(expected_g)


def test_holiday_session_and_weekly_thursday_close() -> None:
    """Holiday early-close and Sunday phantom sessions are skipped; weekly closes Thursday."""
    sun = date(2016, 3, 20)
    mon = date(2016, 3, 21)
    tue = date(2016, 3, 22)
    wed_hol = date(2016, 3, 23)  # synthetic mid-week early close (12:59 last bar)
    thu = date(2016, 3, 24)
    fri_hol = date(2016, 3, 25)  # Good Friday early close (11:14 last bar)
    next_mon = date(2016, 3, 28)

    rows = [
        _ny_bar(sun, sun, "17:59", 10, open_=125.0, high=125.0, low=125.0, close=125.0, volume=1.0),
        *_session_bars(mon, 10, o=125.0, h=126.0, lo=124.5, c_1459=125.5, c_1500=125.5),
        *_session_bars(tue, 10, o=125.5, h=126.2, lo=125.0, c_1459=126.0, c_1500=126.0),
        _ny_bar(
            wed_hol,
            wed_hol,
            "12:59",
            10,
            open_=126.0,
            high=127.0,
            low=125.5,
            close=126.5,
            volume=50.0,
        ),
        *_session_bars(thu, 10, o=126.1, h=127.5, lo=125.8, c_1459=127.0, c_1500=127.0),
        _ny_bar(
            fri_hol,
            fri_hol,
            "11:14",
            10,
            open_=127.0,
            high=127.2,
            low=126.8,
            close=127.1,
            volume=20.0,
        ),
        *_session_bars(next_mon, 10, o=127.0, h=128.0, lo=126.5, c_1459=127.5, c_1500=127.5),
    ]
    front = dict.fromkeys((sun, mon, tue, wed_hol, thu, fri_hol, next_mon), 10)
    mkt = DA.build_daily_market("ZN", pd.DataFrame(rows), front, 0.01)

    # Sunday, Wednesday holiday, and Friday holiday skipped.
    assert mkt.sessions == (mon, tue, thu, next_mon)

    # Return from Tuesday -> Thursday spans Wednesday holiday as ONE return within contract 10.
    res = DA.simulate_daily(mkt, [0.0, 1.0, 0.0, 0.0])
    expected_g = (127.0 / 126.0 - 1.0) * 1e4 / DA.DURATION["ZN"]
    assert res.daily_gross_bp.loc[thu] == pytest.approx(expected_g)
    assert res.trades["hold_sessions"].iloc[0] == 1

    # Weekly bar for ISO week of Mar 21-25 closes on Thursday's 15:00 mark!
    wk = mkt.weekly_bars
    assert len(wk) == 2
    assert wk["session_date"].tolist() == [thu, next_mon]
    assert wk["open"].iloc[0] == pytest.approx(125.0)  # Monday open
    assert wk["high"].iloc[0] == pytest.approx(127.5)  # Thursday high
    assert wk["low"].iloc[0] == pytest.approx(124.5)  # Monday low
    assert wk["close"].iloc[0] == pytest.approx(127.0)  # Thursday 15:00 mark
    assert wk["n_sessions"].iloc[0] == 3

    # Per-contract weekly bars match too.
    cd = DA.build_contract_daily_bars(pd.DataFrame(rows))
    cw = DA.build_contract_weekly_bars(cd)
    assert cw["session_date"].tolist() == [thu, next_mon]
    assert cw["close"].iloc[0] == pytest.approx(127.0)


def test_tn_drops_rows_before_2016_01_11() -> None:
    """TN rows prior to 2016-01-11 are dropped automatically."""
    d_old = date(2016, 1, 8)
    d_start = date(2016, 1, 11)
    d_next = date(2016, 1, 12)
    rows = [
        *_session_bars(d_old, 99, o=100.0, h=101.0, lo=99.0, c_1459=100.5, c_1500=100.5),
        *_session_bars(d_start, 100, o=130.0, h=131.0, lo=129.0, c_1459=130.5, c_1500=130.5),
        *_session_bars(d_next, 100, o=130.5, h=131.5, lo=130.0, c_1459=131.0, c_1500=131.0),
    ]
    front = {d_old: 99, d_start: 100, d_next: 100}
    mkt = DA.build_daily_market("TN", pd.DataFrame(rows), front, 0.01)
    assert mkt.sessions == (d_start, d_next)
    assert mkt.daily_bars["front_instrument_id"].tolist() == [100, 100]

    rolls_df = pd.DataFrame(
        {
            "root": ["TN", "TN", "TN"],
            "session_date": pd.to_datetime([d_old, d_start, d_next]),
            "front_id": [99.0, 100.0, 100.0],
        }
    )
    assert DA.load_front_map(rolls_df, "TN") == {d_start: 100, d_next: 100}


def test_cap_hold_and_weekly_expansion() -> None:
    """``cap_hold`` caps contiguous non-zero runs without re-entry until signal changes."""
    assert DA.cap_hold([0, 1, 1, 1, 1, 0, 1, 1], 2).tolist() == [0, 1, 1, 0, 0, 0, 1, 1]
    assert DA.cap_hold([1, 1, 1, -1, -1, -1], 2).tolist() == [1, 1, 0, -1, -1, 0]
    assert DA.cap_hold([1, -1, 1, -1], 1).tolist() == [1, -1, 1, -1]

    # Weekly expansion: Mon-Thu before first Friday are 0; Mon-Thu after Friday hold Friday's side.
    days = _make_weekdays(date(2016, 4, 4), 10)  # 2 full weeks Mon..Fri
    rows = [
        bar
        for i, d in enumerate(days)
        for bar in _session_bars(
            d,
            10,
            o=125.0 + 0.1 * i,
            h=125.5 + 0.1 * i,
            lo=124.5 + 0.1 * i,
            c_1459=125.0 + 0.1 * i,
            c_1500=125.0 + 0.1 * i,
        )
    ]
    mkt = DA.build_daily_market("ZN", pd.DataFrame(rows), dict.fromkeys(days, 10), 0.01)
    wk_tgt = pd.Series([1.0, -1.0], index=mkt.weekly_bars.index)
    expanded = DA.expand_weekly_target(wk_tgt, mkt.daily_bars)
    # Days 0..3 (Mon-Thu wk1): 0.0; Day 4 (Fri wk1): +1.0; Days 5..8 (Mon-Thu wk2): +1.0; Day 9: -1
    assert expanded.tolist() == [0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 1.0, 1.0, -1.0]


def test_load_order_cost_bp_synthetic_toml(tmp_path: Path) -> None:
    """``load_order_cost_bp`` loads USD 3k DV01 per-order cost from ``desk_cost.toml``."""
    toml = (
        '[instruments.ZN]\nroot = "ZN"\ncost1 = -0.025\ncost2 = 0.0\n'
        "dv01_min_k = 3.0\ndv01_max_k = 3.0\n"
    )
    (tmp_path / "desk_cost.toml").write_text(toml)
    assert DA.load_order_cost_bp(tmp_path, "ZN") == pytest.approx(0.025)
    with pytest.raises(KeyError, match="missing"):
        DA.load_order_cost_bp(tmp_path, "UB")


def _synthetic_long_series(
    n_days: int = 220, seed: int = 42
) -> tuple[pd.DataFrame, dict[date, int]]:
    """Generate a multi-contract synthetic 1m series with rolls every 60 sessions."""
    rng = np.random.default_rng(seed)
    days = _make_weekdays(date(2015, 1, 5), n_days)
    # Create synthetic close path with realistic oscillation and occasional volume spikes.
    shocks = rng.normal(0.0, 0.35, n_days)
    base_c = 125.0 + np.cumsum(shocks)
    # Assign contracts: 10 for days 0..59, 20 for 60..119, 30 for 120..179, 40 for 180..
    inst_for = [10 * (i // 60 + 1) for i in range(n_days)]
    basis = {10: 0.0, 20: 1.75, 30: -2.25, 40: 0.90}
    front = {d: inst_for[i] for i, d in enumerate(days)}

    rows: list[dict[str, object]] = []
    for i, d in enumerate(days):
        inst = inst_for[i]
        c_raw = float(base_c[i] + basis[inst])
        o_raw = c_raw - float(rng.normal(0.0, 0.15))
        hi = max(o_raw, c_raw) + float(abs(rng.normal(0.15, 0.08)))
        lo = min(o_raw, c_raw) - float(abs(rng.normal(0.15, 0.08)))
        fill = c_raw + float(rng.normal(0.0, 0.01))
        vol = float(rng.integers(50, 500))
        rows.extend(
            _session_bars(d, inst, o=o_raw, h=hi, lo=lo, c_1459=c_raw, c_1500=fill, vol=vol)
        )
        # On the session before a roll, also emit the new contract's bars.
        if i + 1 < n_days and inst_for[i + 1] != inst:
            nxt = inst_for[i + 1]
            c_nxt = float(base_c[i] + basis[nxt])
            o_nxt = c_nxt - 0.05
            rows.extend(
                _session_bars(
                    d,
                    nxt,
                    o=o_nxt,
                    h=c_nxt + 0.2,
                    lo=c_nxt - 0.2,
                    c_1459=c_nxt,
                    c_1500=c_nxt + 0.01,
                    vol=vol,
                )
            )
    return pd.DataFrame(rows), front


def test_ustalpha_ta_rules_run_on_daily_and_weekly() -> None:
    """Existing ``ustalpha.ta`` rules (T, R, U, K, P) run unchanged through ``daily_adapter``."""
    raw, front = _synthetic_long_series(n_days=220, seed=7)
    mkt = DA.build_daily_market("ZN", raw, front, 0.02)

    specs = [
        families_a.RULES["T01"],
        families_a.RULES["T07"],
        families_a.RULES["R01"],
        families_a.RULES["U02"],
        eng.RuleSpec(id="K01", bar_sizes=(1440,), fn=candles.RULE_FNS["K01"]),
        eng.RuleSpec(id="P01", bar_sizes=(1440,), fn=patterns.RULE_FNS["P01"]),
    ]
    for sp in specs:
        for horizon in (DA.Horizon.DAILY, DA.Horizon.WEEKLY):
            res = DA.run_daily_rule(sp, mkt, horizon)
            assert len(res.daily_net_bp) == len(mkt.sessions)
            assert res.trades["gross_bp"].sum() == pytest.approx(res.daily_gross_bp.sum())
            assert res.trades["net_bp"].sum() == pytest.approx(res.daily_net_bp.sum())
            assert res.trades["stress_net_bp"].sum() == pytest.approx(res.daily_stress_net_bp.sum())
            assert int(res.trades["orders"].sum()) == int(res.daily_orders.sum())
            if not res.trades.empty and horizon is DA.Horizon.DAILY:
                assert int(res.trades["hold_sessions"].max()) <= DA.DAILY_MAX_HOLD


def test_causality_bars_rules_and_simulator() -> None:
    """Strict causality: bar building, rules, weekly expansion, and simulator never look ahead."""
    raw, front = _synthetic_long_series(n_days=140, seed=19)
    mkt = DA.build_daily_market("ZN", raw, front, 0.02)

    # 1. Corrupting post-15:00 bars (15:01..16:59 NY) never changes any daily bar or rule target.
    spikes = [
        _ny_bar(
            d,
            d,
            "15:15",
            front[d],
            open_=200.0,
            high=250.0,
            low=50.0,
            close=220.0,
            volume=50_000.0,
        )
        for d in mkt.sessions
    ]
    mkt_spiked = DA.build_daily_market(
        "ZN", pd.concat([raw, pd.DataFrame(spikes)], ignore_index=True), front, 0.02
    )
    pd.testing.assert_frame_equal(mkt.daily_bars, mkt_spiked.daily_bars)

    # 2. ``assert_causal`` on continuous daily bars -> rule targets (families A, K, P).
    daily_num = mkt.daily_bars[["open", "high", "low", "close", "volume"]].copy()

    def _run_rules_on_frame(frame: pd.DataFrame) -> pd.DataFrame:
        ta_df = frame.assign(
            session_date=mkt.daily_bars.loc[frame.index, "session_date"].to_numpy(dtype=object),
            instrument_id=np.zeros(len(frame), dtype=np.int64),
            n_minutes=np.full(len(frame), 3, dtype=np.int64),
            tod_ny=np.full(len(frame), DA.MARK_TOD_NY, dtype=np.int64),
            on_day=np.ones(len(frame), dtype=bool),
        )
        ctx = eng.Context(
            root="ZN",
            contract=0,
            bar_minutes=DA.DAILY_BAR_MINUTES,
            sessions=tuple(ta_df["session_date"].tolist()),
            bars_by_size={DA.DAILY_BAR_MINUTES: ta_df},
            calendars=mkt.calendars,
        )
        return pd.DataFrame(
            {
                "T01": DA.cap_hold(families_a.RULES["T01"].fn(ta_df, ctx), DA.DAILY_MAX_HOLD),
                "T07": DA.cap_hold(families_a.RULES["T07"].fn(ta_df, ctx), DA.DAILY_MAX_HOLD),
                "U02": DA.cap_hold(families_a.RULES["U02"].fn(ta_df, ctx), DA.DAILY_MAX_HOLD),
                "K01": DA.cap_hold(candles.RULE_FNS["K01"](ta_df, ctx), DA.DAILY_MAX_HOLD),
                "P01": DA.cap_hold(patterns.RULE_FNS["P01"](ta_df, ctx), DA.DAILY_MAX_HOLD),
            },
            index=frame.index,
        )

    assert_causal(_run_rules_on_frame, daily_num, cut_points=5, seed=3)

    # 3. Raw-to-continuous causality across rolls: truncating raw 1m bars at interior sessions
    #    must leave all continuous daily bars up to that session bit-for-bit identical.
    for cut_idx in (25, 59, 60, 85, 119, 120):
        cut_day = mkt.sessions[cut_idx]
        cut_ts = mkt.daily_bars["fill_time"].iloc[cut_idx]
        raw_trunc = raw.loc[raw["ts"] < cut_ts].copy()
        mkt_trunc = DA.build_daily_market("ZN", raw_trunc, front, 0.02)
        expected = mkt.daily_bars.iloc[: cut_idx + 1]
        assert mkt_trunc.sessions[-1] == cut_day
        pd.testing.assert_frame_equal(mkt_trunc.daily_bars, expected)

    # 4. Weekly bar & rule causality: truncating after any completed week-end leaves earlier
    #    weekly bars and weekly rule targets identical.
    wk_base = mkt.weekly_bars
    tgt_wk_base = DA.rule_targets(families_a.RULES["T01"], mkt, DA.Horizon.WEEKLY)
    for w_idx in (10, 18, 24):
        cut_ts = wk_base["fill_time"].iloc[w_idx]
        cut_day = wk_base["session_date"].iloc[w_idx]
        mkt_w = DA.build_daily_market("ZN", raw.loc[raw["ts"] < cut_ts].copy(), front, 0.02)
        pd.testing.assert_frame_equal(mkt_w.weekly_bars, wk_base.iloc[: w_idx + 1])
        tgt_w = DA.rule_targets(families_a.RULES["T01"], mkt_w, DA.Horizon.WEEKLY)
        d_pos = mkt.sessions.index(cut_day)
        np.testing.assert_array_equal(tgt_w, tgt_wk_base[: d_pos + 1])

    # 5. Simulator causality in targets (analogous to tests/ta/test_engine.py).
    rng = np.random.default_rng(11)
    n = len(mkt.sessions)
    base_t = rng.choice([-1.0, 0.0, 1.0], n)
    k = n // 2
    alt_t = base_t.copy()
    alt_t[k:] = rng.choice([-1.0, 0.0, 1.0], n - k)
    res_a = DA.simulate_daily(mkt, base_t)
    res_b = DA.simulate_daily(mkt, alt_t)
    # Positions decided at <= k-1 determine daily_gross through k and daily_net through k-1.
    np.testing.assert_allclose(
        res_a.daily_gross_bp.iloc[: k + 1].to_numpy(),
        res_b.daily_gross_bp.iloc[: k + 1].to_numpy(),
    )
    np.testing.assert_allclose(
        res_a.daily_net_bp.iloc[:k].to_numpy(),
        res_b.daily_net_bp.iloc[:k].to_numpy(),
    )
    cut_sess = mkt.sessions[k - 1]
    done_a = res_a.trades.loc[res_a.trades["exit_session"] <= cut_sess].reset_index(drop=True)
    done_b = res_b.trades.loc[res_b.trades["exit_session"] <= cut_sess].reset_index(drop=True)
    pd.testing.assert_frame_equal(done_a, done_b)


def test_settings_csv_schema_and_counts() -> None:
    """``settings.csv`` parses cleanly with required columns, unique IDs, and expected counts."""
    path = Path(__file__).with_name("settings.csv")
    df = pd.read_csv(path, dtype={"duplicates_trend1": str})
    assert list(df.columns) == [
        "setting_id",
        "family",
        "catalogue_id",
        "horizon",
        "rule_text",
        "parameters",
        "max_hold",
        "duplicates_trend1",
    ]
    assert df["setting_id"].is_unique
    assert not df.isna().any().any()
    assert set(df["horizon"]) == {"daily", "weekly"}
    assert set(df["duplicates_trend1"]) == {"true", "false"}
    assert (df.loc[df["horizon"] == "daily", "max_hold"] == DA.DAILY_MAX_HOLD).all()
    assert (df.loc[df["horizon"] == "weekly", "max_hold"] == DA.WEEKLY_MAX_HOLD).all()
    assert len(df) == 148
    assert int((df["horizon"] == "daily").sum()) == 78
    assert int((df["horizon"] == "weekly").sum()) == 70
    assert sorted(df.loc[df["duplicates_trend1"] == "true", "setting_id"].tolist()) == [
        "T03_daily",
        "T07_daily",
        "T08_daily",
    ]
