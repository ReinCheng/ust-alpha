"""Synthetic known-answer and causality tests of the L0 screen functions (THR-1, WKD-1).

Run: `uv run --locked pytest research/signals/L0/claude/test_screen.py`.

The synthetic market has a few bars per session (New York starts 11:59, 13:59 and 14:59, so the
12:00, 14:00 and 15:00 marks are known); prices are set so every answer is known by hand.
"""

import importlib.util
import math
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen.py")
    spec = importlib.util.spec_from_file_location("l0b1_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()


def _bars(
    prices: Mapping[date, Mapping[str, float]], inst: Mapping[date, int] | None = None
) -> pd.DataFrame:
    """Bars from {session: {"HH:MM" bar start: close}}; instrument 1 unless ``inst`` says else."""
    rows = []
    for d, by_time in prices.items():
        for hm, px in by_time.items():
            ts = pd.Timestamp(f"{d.isoformat()} {hm}", tz=NY).tz_convert("UTC")
            iid = (inst or {}).get(d, 1)
            rows.append({"ts": ts, "session_date": d, "instrument_id": np.uint32(iid), "close": px})
    return pd.DataFrame(rows).sort_values("ts").reset_index(drop=True)


def _days(start: str, end: str) -> list[date]:
    return [t.date() for t in pd.bdate_range(start, end)]


# ---------------------------------------------------------------------------------------------
# Marks and statistics
# ---------------------------------------------------------------------------------------------


def test_mark_uses_last_bar_of_previous_hour_and_fallback() -> None:
    """Mark uses last bar of previous hour and fallback."""
    d1, d2 = date(2015, 3, 2), date(2015, 3, 3)
    bars = _bars({d1: {"14:30": 1.0, "14:59": 2.0, "15:00": 9.0}, d2: {"14:10": 3.0, "15:05": 9.0}})
    mk = S.marks(bars, 15)
    assert list(mk["price"]) == [2.0, 3.0]  # 14:59 close; fallback last bar 14:00-14:59


def test_step_returns_skip_contract_change() -> None:
    """Step returns skip contract change."""
    days = _days("2015-03-02", "2015-03-04")
    bars = _bars({d: {"14:59": p} for d, p in zip(days, [100.0, 101.0, 50.0], strict=True)},
                 inst={days[2]: 2})  # fmt: skip
    st = S.step_returns(S.marks(bars, 15))
    assert st["ret"].iloc[0] == pytest.approx(0.01)
    assert math.isnan(st["ret"].iloc[1])
    assert bool(st["roll_skip"].iloc[1])
    assert not bool(st["roll_skip"].iloc[2])  # last row: no next mark, not a roll


def test_nw_t_lag0_is_plain_t() -> None:
    """Nw t lag0 is plain t."""
    x = np.array([1.0, -0.5, 2.0, 0.3, 1.1, -0.2])
    sd_pop = x.std(ddof=0)
    assert S.nw_t(x, 0) == pytest.approx(x.mean() / (sd_pop / math.sqrt(len(x))))


def test_hac_dummy_slope_is_difference_of_means() -> None:
    """Hac dummy slope is difference of means."""
    rng = np.random.default_rng(1)
    y = rng.normal(size=200)
    d = np.arange(200) % 5 == 4
    b, t = S.hac_dummy_t(y, d, lag=1)
    assert b == pytest.approx(y[d].mean() - y[~d].mean())
    assert math.isfinite(t)


def test_n_eff_counts_overlap() -> None:
    """N eff counts overlap."""
    e = [date(2015, 1, 1), date(2015, 1, 2), date(2015, 1, 10)]
    x = [date(2015, 1, 3), date(2015, 1, 4), date(2015, 1, 11)]
    # trades 0 and 1 overlap (concurrency 2 each), trade 2 alone: 3 / (5/3) = 1.8
    assert S.n_eff(e, x) == pytest.approx(1.8)


def test_impulse_path_known_answer() -> None:
    """Impulse path known answer."""
    days = _days("2015-03-02", "2015-03-20")
    px = 100.0 * (1.0 + 0.001) ** np.arange(len(days))
    bars = _bars({d: {"14:59": p} for d, p in zip(days, px, strict=True)})
    daily = S.step_returns(S.marks(bars, 15))
    path = S.impulse_path(daily, [days[0]], [-1.0], 6.3)
    assert path[0]["mean_bp"] == 0.0
    assert path[3]["mean_bp"] == pytest.approx(-3 * 0.001 * 1e4 / 6.3)
    assert path[10]["n"] == 1


# ---------------------------------------------------------------------------------------------
# THR-1
# ---------------------------------------------------------------------------------------------


def _thr_market() -> tuple[pd.DataFrame, pd.DataFrame, list[date]]:
    jan = _days("2015-01-26", "2015-01-30")
    feb = _days("2015-02-02", "2015-02-27")
    mar = _days("2015-03-02", "2015-03-31")
    es: dict[date, dict[str, float]] = {}
    zf: dict[date, dict[str, float]] = {}
    for d in jan + feb + mar:
        es[d] = {"14:59": 100.0}
        zf[d] = {"13:59": 100.0, "14:59": 100.0}
    # February: ES -5% on Feb 2, -10% on Feb 3 (drift = 0.54 / 0.94 - 0.6 = -2.55 pp: breach)
    es[feb[0]]["14:59"] = 95.0
    for d in feb[1:]:
        es[d]["14:59"] = 90.0
    zf[feb[1]]["13:59"] = 99.5  # 14:00 mark on the breach session
    zf[feb[2]]["14:59"] = 101.0  # exit mark
    for d in feb[3:]:
        zf[d]["14:59"] = 101.0
    # March: anchor Feb 27 (ES 90, ZF 101); ES +15% only on the 3rd-last session: excluded
    for d in mar:
        es[d]["14:59"] = 90.0
        zf[d]["13:59"] = 101.0
        zf[d]["14:59"] = 101.0
    for d in mar[-3:]:
        es[d]["14:59"] = 103.5
    return _bars(es), _bars(zf), feb


def test_thr1_known_answer() -> None:
    """Thr1 known answer."""
    es, zf, feb = _thr_market()
    led = S.thr1_ledger(es, zf)
    assert len(led) == 1  # Feb breach; January has no anchor; March breach is in the last three
    row = led.iloc[0]
    assert row["session_date"] == feb[1]
    assert row["exit_date"] == feb[2]
    assert row["drift_pp"] == pytest.approx(100 * (0.54 / 0.94 - 0.6))
    assert row["side"] == 1.0  # equity down: funds sold bonds; giveback is long ZF
    assert row["h1_gross_bp"] == pytest.approx(1e4 * 0.01 / 4.1)
    assert row["s1_side"] == -1.0
    assert row["s1_gross_bp"] == pytest.approx(-1e4 * (100.0 / 99.5 - 1.0) / 4.1)


def test_thr1_equity_up_is_short_and_roll_exit_is_skipped() -> None:
    """Thr1 equity up is short and roll exit is skipped."""
    jan = _days("2015-01-26", "2015-01-30")
    feb = _days("2015-02-02", "2015-02-27")
    es = {d: {"14:59": 100.0} for d in jan + feb}
    zf = {d: {"13:59": 100.0, "14:59": 100.0} for d in jan + feb}
    for d in feb[4:]:
        es[d]["14:59"] = 112.0  # 0.672 / 1.072 - 0.6 = +2.69 pp on feb[4]
    inst = dict.fromkeys(feb[5:], 2)  # ZF contract changes on the exit session
    led = S.thr1_ledger(_bars(es), _bars(zf, inst))
    assert len(led) == 1
    assert led["side"].iloc[0] == -1.0
    assert math.isnan(led["h1_gross_bp"].iloc[0])
    assert bool(led["h1_roll_skip"].iloc[0])


def _random_market(seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    days = _days("2015-01-01", "2016-06-30")
    es_px = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.03, len(days))))
    zf_px = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.003, len(days))))
    es = {d: {"13:59": p * 0.999, "14:59": p, "15:30": p} for d, p in zip(days, es_px, strict=True)}
    zf = {d: {"11:59": p * 1.001, "13:59": p * 0.999, "14:59": p, "15:30": p}
          for d, p in zip(days, zf_px, strict=True)}  # fmt: skip
    return _bars(es), _bars(zf)


def _corrupt(bars: pd.DataFrame, after: pd.Timestamp, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    late = bars["ts"] > after
    noise = rng.uniform(0.5, 1.5, int(late.sum()))
    close = bars["close"].to_numpy().copy()
    close[late.to_numpy()] *= noise
    return bars.assign(close=close)


def test_thr1_causality_positions_unchanged_after_corruption() -> None:
    """Thr1 causality positions unchanged after corruption."""
    es, zf = _random_market(7)
    base = S.thr1_ledger(es, zf)
    assert len(base) >= 5
    for i, d in enumerate(base["session_date"]):
        entry_ts = pd.Timestamp(f"{d.isoformat()} 14:59", tz=NY).tz_convert("UTC")
        led = S.thr1_ledger(_corrupt(es, entry_ts, i), _corrupt(zf, entry_ts, 100 + i))
        a = base.loc[base["session_date"] <= d, ["session_date", "side", "drift_pp", "s1_gross_bp"]]
        b = led.loc[led["session_date"] <= d, ["session_date", "side", "drift_pp", "s1_gross_bp"]]
        pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True))


# ---------------------------------------------------------------------------------------------
# WKD-1
# ---------------------------------------------------------------------------------------------


def _wkd_market() -> tuple[pd.DataFrame, dict[date, float]]:
    days = [d for d in _days("2015-03-02", "2015-03-20") if d != date(2015, 3, 11)]
    px = {d: 100.0 + 0.1 * i for i, d in enumerate(days)}
    prices = {d: {"11:59": p + 0.05, "14:59": p} for d, p in px.items()}
    prices[date(2015, 3, 17)] = {"11:59": 101.0}  # a session without a 15:00 mark
    return _bars(prices), px


def test_wkd1_known_answer() -> None:
    """Wkd1 known answer."""
    bars, px = _wkd_market()
    led = S.wkd1_ledger(bars).set_index("session_date")
    fri = date(2015, 3, 6)
    assert led.loc[fri, "kind"] == "event"
    assert led.loc[fri, "gap_days"] == 3
    mon = date(2015, 3, 9)
    exp = 1e4 * (px[mon] / px[fri] - 1.0) / 6.3
    assert led.loc[fri, "h1_gross_bp"] == pytest.approx(exp)
    assert led.loc[fri, "s1_gross_bp"] == pytest.approx(
        -1e4 * (px[fri] / (px[fri] + 0.05) - 1) / 6.3
    )
    assert led.loc[date(2015, 3, 2), "kind"] == "ordinary"
    assert led.loc[date(2015, 3, 10), "kind"] == "other"  # one-day mid-week closure
    assert led.loc[date(2015, 3, 16), "kind"] == "other"  # next session has no 15:00 mark
    assert led.loc[date(2015, 3, 16), "exit_date"] == date(2015, 3, 18)  # C1: span the gap
    assert date(2015, 3, 17) not in led.index


def test_wkd1_causality_kinds_and_entries_unchanged_after_corruption() -> None:
    """Wkd1 causality kinds and entries unchanged after corruption."""
    bars, _ = _wkd_market()
    base = S.wkd1_ledger(bars)
    for i, d in enumerate(base.loc[base["kind"] == "event", "session_date"]):
        entry_ts = pd.Timestamp(f"{d.isoformat()} 14:59", tz=NY).tz_convert("UTC")
        led = S.wkd1_ledger(_corrupt(bars, entry_ts, i))
        cols = ["session_date", "kind", "s1_gross_bp"]
        a = base.loc[base["session_date"] <= d, cols].reset_index(drop=True)
        b = led.loc[led["session_date"] <= d, cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)


def test_rules_reading() -> None:
    """Rules reading."""
    st = {
        "nw_t_net": 2.5,
        "mean_net_bp": 0.5,
        "gross_over_round_trip": 4.0,
        "subperiods": {
            k: {"n": 10, "mean_net_bp": v} for k, v in zip(S.SUBPERIODS, [1, -1, 1], strict=True)
        },
        "validation_mde_bp": dict.fromkeys(S.VALIDATION_YEARS, 0.6),
    }
    rl = S.rules(st)
    assert rl["failing"] == ["validation_mde_le_dev_mean"]
    assert not rl["all_pass"]
