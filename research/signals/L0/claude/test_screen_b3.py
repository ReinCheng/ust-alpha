"""Synthetic known-answer and causality tests of the L0 batch-3 screen (THR-2).

Run: `uv run --locked pytest research/signals/L0/claude/test_screen_b3.py`.

The synthetic market has bars starting at 14:59 New York (the 15:00 mark) and, where a test needs
them, later bars of the same session; prices are set so every answer is known by hand.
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
    path = Path(__file__).with_name("screen_b3.py")
    spec = importlib.util.spec_from_file_location("l0b3_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()
DUR = 6.3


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


MARCH = _days("2015-03-02", "2015-03-31")  # 22 sessions; the last three are Mar 27, 30, 31


def _run(
    es_px: Mapping[date, float],
    zn_px: Mapping[date, float],
    band: float,
    *,
    es_inst: Mapping[date, int] | None = None,
    zn_inst: Mapping[date, int] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    es = _bars({d: {"14:59": p} for d, p in es_px.items()}, es_inst)
    zn = _bars({d: {"14:59": p} for d, p in zn_px.items()}, zn_inst)
    es_mk, zn_mk = S.marks(es, 15), S.marks(zn, 15)
    cal = sorted(set(es_px) | set(zn_px))
    return S.simulate(es_mk, zn_mk, band), S.ledger(es_mk, zn_mk, cal, band)


def _flat(days: list[date], level: float = 100.0) -> dict[date, float]:
    return dict.fromkeys(days, level)


# ---------------------------------------------------------------------------------------------
# Simulated portfolio and crossing / reset rule
# ---------------------------------------------------------------------------------------------


def test_simulated_weight_path_crossing_and_reset_known_answer() -> None:
    """Weights drift by the 60/40 formula, cross strictly above 2 pp and reset to 0.6."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    es[MARCH[1]] = 104.0  # w = 0.624 / 1.024 = 0.609375
    es[MARCH[2]] = 108.0  # w = 0.648 / 1.048 = 0.618321
    for d in MARCH[3:5]:
        es[d] = 110.0  # MARCH[3]: w = 0.66 / 1.06 = 0.622642 > 0.62: crossing, reset
    for d in MARCH[5:]:
        es[d] = 99.0  # MARCH[5]: from the reset, w = 0.54 / 0.94 = 0.574468 < 0.58: crossing
    sim, _ = _run(es, zn, 0.02)
    w = dict(zip(sim["session_date"], sim["w_pre"], strict=True))
    assert w[MARCH[0]] == pytest.approx(0.6)
    assert w[MARCH[1]] == pytest.approx(0.624 / 1.024)
    assert w[MARCH[2]] == pytest.approx(0.648 / 1.048)
    assert w[MARCH[3]] == pytest.approx(0.66 / 1.06)
    assert w[MARCH[4]] == pytest.approx(0.6)  # reset at MARCH[3]; ES flat afterwards
    assert w[MARCH[5]] == pytest.approx(0.54 / 0.94)
    cross = sim.loc[sim["crossing"]]
    assert list(cross["session_date"]) == [MARCH[3], MARCH[5]]
    assert list(cross["side"]) == [1.0, -1.0]  # stock above: long ZN; below: short ZN


def test_band_is_strict_and_one_point_band_crosses_earlier() -> None:
    """A drift inside the band is not a crossing; the 1 pp band crosses where 2 pp does not."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    for d in MARCH[1:]:
        es[d] = 104.0  # 0.94 pp drift
    sim2, _ = _run(es, zn, 0.02)
    sim1, _ = _run(es, zn, 0.009)
    assert not sim2["crossing"].any()
    assert list(sim1.loc[sim1["crossing"], "session_date"]) == [MARCH[1]]


def test_bond_move_drives_the_weight() -> None:
    """A ZN rally lowers the stock weight: crossing below, short ZN (funds sell bonds)."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    for d in MARCH[2:]:
        zn[d] = 110.0  # w = 0.6 / (0.6 + 0.44) = 0.576923
    sim, _ = _run(es, zn, 0.02)
    row = sim.loc[sim["crossing"]].iloc[0]
    assert row["session_date"] == MARCH[2]
    assert row["w_pre"] == pytest.approx(0.6 / 1.04)
    assert row["side"] == -1.0


def test_contract_change_is_a_zero_step() -> None:
    """A price gap at a contract change is not a return: no crossing; raw chaining would cross."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    for d in MARCH[3:]:
        es[d] = 110.0
    inst = dict.fromkeys(MARCH[3:], 2)
    sim, _ = _run(es, zn, 0.02, es_inst=inst)
    assert not sim["crossing"].any()
    assert bool(sim["skip_es"].iloc[3])
    es_mk = S.marks(_bars({d: {"14:59": p} for d, p in es.items()}, inst), 15)
    zn_mk = S.marks(_bars({d: {"14:59": p} for d, p in zn.items()}), 15)
    raw = S.simulate(es_mk, zn_mk, 0.02, chain_rolls=True)
    assert list(raw.loc[raw["crossing"], "session_date"]) == [MARCH[3]]


def test_session_without_both_marks_carries_the_weight() -> None:
    """A session with no ES 15:00 mark is skipped; the next step spans it."""
    es_px = _flat(MARCH)
    zn_px = _flat(MARCH)
    for d in MARCH[3:]:
        es_px[d] = 110.0
    es_bars = {d: {"14:59": p} for d, p in es_px.items()}
    es_bars[MARCH[3]] = {"15:30": 110.0}  # no 15:00 mark on MARCH[3]
    es_mk = S.marks(_bars(es_bars), 15)
    zn_mk = S.marks(_bars({d: {"14:59": p} for d, p in zn_px.items()}), 15)
    sim = S.simulate(es_mk, zn_mk, 0.02)
    assert MARCH[3] not in set(sim["session_date"])
    cross = sim.loc[sim["crossing"]]
    assert list(cross["session_date"]) == [MARCH[4]]
    assert cross["w_pre"].iloc[0] == pytest.approx(0.66 / 1.06)


# ---------------------------------------------------------------------------------------------
# Month-end exclusion
# ---------------------------------------------------------------------------------------------


def test_month_end_sessions_are_the_last_three_of_each_month() -> None:
    """The last three sessions of each calendar month, from the exchange calendar."""
    feb = _days("2015-02-23", "2015-02-27")
    got = S.month_end_sessions(feb + MARCH)
    assert got == {date(2015, 2, 25), date(2015, 2, 26), date(2015, 2, 27),
                   date(2015, 3, 27), date(2015, 3, 30), date(2015, 3, 31)}  # fmt: skip


def test_month_end_crossing_is_skipped_but_still_resets() -> None:
    """A crossing on the month's third-last session is flagged and resets the portfolio."""
    april = _days("2015-04-01", "2015-04-30")  # full month: Apr 2 is not month end
    days = MARCH + april
    es = _flat(days)
    zn = _flat(days)
    for d in days[MARCH.index(date(2015, 3, 27)) :]:
        es[d] = 110.0  # crossing on Mar 27 (month end), then flat
    es[april[1]] = 99.0  # from the reset: w = 0.54 / 0.94 on Apr 2 (crossing, not month end)
    for d in april[2:]:
        es[d] = 99.0
    sim, led = _run(es, zn, 0.02)
    assert list(led["session_date"]) == [date(2015, 3, 27), april[1]]
    assert list(led["month_end"]) == [True, False]
    w = dict(zip(sim["session_date"], sim["w_pre"], strict=True))
    assert w[april[0]] == pytest.approx(0.6)  # the excluded crossing still reset the weight
    assert w[april[1]] == pytest.approx(0.54 / 0.94)
    counts = S.counts(led, 25)
    assert counts["crossings_before_exclusion"] == 2
    assert counts["crossings_month_end_excluded"] == 1
    assert counts["crossings_after_exclusion"] == 1
    assert counts["after_exclusion_stock_below"] == 1


# ---------------------------------------------------------------------------------------------
# Trades and signs
# ---------------------------------------------------------------------------------------------


def test_trade_signs_and_one_and_three_session_returns() -> None:
    """Long ZN above the band earns the ZN rise; short below earns the fall; 3-session hold."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    for d in MARCH[3:]:
        es[d] = 110.0  # crossing above on MARCH[3] (long ZN)
    zn_path = [100.0, 100.0, 100.0, 100.0, 101.0, 101.0, 102.0]
    for d, p in zip(MARCH[:7], zn_path, strict=True):
        zn[d] = p
    for d in MARCH[7:]:
        zn[d] = 102.0
    _, led = _run(es, zn, 0.02)
    row = led.iloc[0]
    assert row["session_date"] == MARCH[3]
    assert row["side"] == 1.0
    assert row["exit1"] == MARCH[4]
    assert row["gross1_bp"] == pytest.approx(1e4 * 0.01 / DUR)
    assert row["exit3"] == MARCH[6]
    assert row["gross3_bp"] == pytest.approx(1e4 * 0.02 / DUR)
    # Mirror: ES falls instead (stock below: short ZN), same ZN path -> negative gross.
    es_dn = {d: (90.0 if d >= MARCH[3] else 100.0) for d in MARCH}
    _, led_dn = _run(es_dn, zn, 0.02)
    first = led_dn.iloc[0]
    assert first["side"] == -1.0
    assert first["gross1_bp"] == pytest.approx(-1e4 * 0.01 / DUR)


def test_exit_across_a_contract_change_is_skipped() -> None:
    """A hold whose exit mark is another ZN contract has no return and is counted."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    for d in MARCH[3:]:
        es[d] = 110.0
    _, led = _run(es, zn, 0.02, zn_inst=dict.fromkeys(MARCH[5:], 2))
    row = led.iloc[0]
    assert row["gross1_bp"] == pytest.approx(0.0)  # MARCH[3] -> MARCH[4]: same contract
    assert not row["roll1"]
    assert math.isnan(row["gross3_bp"])  # MARCH[3] -> MARCH[6] crosses the change
    assert row["roll3"]


def test_net_and_stats_known_answer() -> None:
    """Net is gross minus the round trip; MDE uses the event rate times validation years."""
    es = _flat(MARCH)
    zn = _flat(MARCH)
    for d in MARCH[3:]:
        es[d] = 110.0
    zn[MARCH[4]] = 101.0
    for d in MARCH[5:]:
        zn[d] = 101.0
    _, led = _run(es, zn, 0.02)
    st = S._trade_stats(led.loc[~led["month_end"]], 1, rt=0.1)
    assert st["n"] == 1
    assert st["mean_net_bp"] == pytest.approx(1e4 * 0.01 / DUR - 0.1)
    assert st["validation_expected_n"]["2019-2022"] == pytest.approx(4.0 * st["trades_per_year"])


def test_trials_log_marks_non_finite_as_failed_with_note() -> None:
    """A NaN number is logged as failed with a note; a finite one as ok."""
    log = S.Trials("abc")
    log.add("THR-2/H1/l0b3", "x", 1.5, "bp", 3)
    log.add("THR-2/H1/l0b3", "y", math.nan, "t", 1)
    ok, bad = log.rows
    assert ok["status"] == "ok"
    assert ok["value"] == 1.5
    assert ok["run_id"] == "claude-r0-20261206"
    assert bad["status"] == "failed"
    assert bad["value"] is None
    assert bad["note"]


# ---------------------------------------------------------------------------------------------
# Causality
# ---------------------------------------------------------------------------------------------


def _random_market(seed: int) -> tuple[pd.DataFrame, pd.DataFrame, list[date]]:
    rng = np.random.default_rng(seed)
    days = _days("2015-01-01", "2016-06-30")
    es_px = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.015, len(days))))
    zn_px = 100.0 * np.exp(np.cumsum(rng.normal(0, 0.004, len(days))))
    inst = {d: 1 + i // 63 for i, d in enumerate(days)}  # a contract change every 63 sessions
    es = _bars({d: {"13:59": p * 0.999, "14:59": p, "15:30": p * 1.001}
                for d, p in zip(days, es_px, strict=True)}, inst)  # fmt: skip
    zn = _bars({d: {"13:59": p * 1.001, "14:59": p, "15:30": p * 0.999}
                for d, p in zip(days, zn_px, strict=True)}, inst)  # fmt: skip
    return es, zn, days


def _corrupt(bars: pd.DataFrame, after: pd.Timestamp, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    late = (bars["ts"] > after).to_numpy()
    close = bars["close"].to_numpy().copy()
    close[late] *= rng.uniform(0.5, 1.5, int(late.sum()))
    return bars.assign(close=close)


@pytest.mark.parametrize("band", [0.02, 0.01])
def test_causality_crossings_unchanged_after_later_prices_change(band: float) -> None:
    """Changing any price after a crossing's 15:00 mark leaves it and its direction unchanged."""
    es, zn, days = _random_market(11)

    def led_of(e: pd.DataFrame, z: pd.DataFrame) -> pd.DataFrame:
        return S.ledger(S.marks(e, 15), S.marks(z, 15), days, band)

    base = led_of(es, zn)
    assert len(base) >= 5
    cols = ["session_date", "side", "drift_pp", "month_end"]
    for i, d in enumerate(base["session_date"]):
        mark_bar = pd.Timestamp(f"{d.isoformat()} 14:59", tz=NY).tz_convert("UTC")
        led = led_of(_corrupt(es, mark_bar, i), _corrupt(zn, mark_bar, 1000 + i))
        a = base.loc[base["session_date"] <= d, cols].reset_index(drop=True)
        b = led.loc[led["session_date"] <= d, cols].reset_index(drop=True)
        pd.testing.assert_frame_equal(a, b)
