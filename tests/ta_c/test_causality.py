"""Causality of every wave-2 rule: decisions up to t do not change when later data changes.

ZN (and ES, unused by these rules but altered for completeness of the check) one-minute bars that
start at or after a cut time are replaced by a different path; the market, the RTH daily table,
every bar size and every derived view are rebuilt from the altered minutes. Every intent whose
entry is decided by the cut (the close of its entry minute <= cut) must be identical, and so must
its exit if that exit was decided by the cut; an exit decided after the cut must still be after it.
Two contracts (a roll) and 52 sessions, so 20-session lookbacks and roll handling are exercised.
"""

from datetime import date
from functools import cache

import numpy as np
import pandas as pd
import pytest

from tests.ta_b._bars import synthetic_minutes
from tests.ta_c._mk import market
from ustalpha.ta import engine as eng
from ustalpha.ta import orders
from ustalpha.ta.families_c import RULES

NY = "America/New_York"
N = 26
CUTS = (
    "2015-05-12 11:00",  # mid-RTH, last session
    "2015-05-11 14:42",  # after W45's 14:40 decision
    "2015-05-12 06:00",  # overnight, before the session's levels are complete
    "2015-05-12 08:50",  # inside the opening ranges / initial balance
    "2015-05-08 09:25",  # just after the initial balance
    "2015-04-07 10:00",  # first session of the second contract
)


def raw_two_contracts() -> pd.DataFrame:
    a = synthetic_minutes(N, 21, vol_ticks=1.5, instrument_id=1)
    b = synthetic_minutes(N, 22, start="2015-04-07", vol_ticks=1.5, instrument_id=2)
    return pd.concat([a, b], ignore_index=True)


def _calendars(raw: pd.DataFrame) -> eng.Calendars:
    days = sorted(set(raw["session_date"]))
    return eng.Calendars(fomc_block_from={days[9]: 13 * 60 + 30, days[40]: 13 * 60 + 30},
                         auction_days=frozenset(days[::7]),
                         bls_days=frozenset(days[::3]))  # fmt: skip


def _alter(m: pd.DataFrame, cut: pd.Timestamp, seed: int) -> pd.DataFrame:
    after = (m["ts"] >= cut).to_numpy()
    rng = np.random.default_rng(seed)
    close = m["close"].to_numpy().copy()
    k = int(after.sum())
    start = close[~after][-1]
    tick = 1 / 64
    close[after] = np.round(start * np.exp(np.cumsum(rng.normal(0.0, 4e-4, k))) / tick) * tick
    open_ = m["open"].to_numpy().copy()
    open_[after] = np.r_[start, close[after][:-1]]
    high = m["high"].to_numpy().copy()
    low = m["low"].to_numpy().copy()
    high[after] = np.maximum(open_[after], close[after]) + rng.integers(0, 3, k) * tick
    low[after] = np.minimum(open_[after], close[after]) - rng.integers(0, 3, k) * tick
    vol = m["volume"].to_numpy().copy()
    vol[after] = rng.integers(1, 5000, k)
    return m.assign(close=close, open=open_, high=high, low=low, volume=vol)


@cache
def _market(cut: str | None) -> orders.OrderMarket:
    raw = raw_two_contracts()
    cal = _calendars(raw)
    if cut is not None:
        raw = _alter(raw, pd.Timestamp(cut).tz_localize(NY).tz_convert("UTC"), 31)
    return market(raw, cal)


@cache
def _intents(rid: str, cut: str | None) -> orders.IntentArrays:
    return orders.rule_intents(RULES[rid], _market(cut))


def _decided(rid: str, cut: str | None, t: int) -> list[tuple[object, ...]]:
    om = _market(cut)
    ia = _intents(rid, cut)
    mt = om.m_close_ns
    out = []
    for k in range(len(ia)):
        e = int(ia.entry_i[k])
        if mt[e] > t:
            continue
        x = int(ia.exit_i[k])
        x_by_t = x >= 0 and mt[x] <= t
        lvl_in = float(ia.entry_level[k])
        lvl_x = float(ia.exit_level[k])
        r_in = None if np.isnan(lvl_in) else round(lvl_in, 9)
        r_x = None if np.isnan(lvl_x) else round(lvl_x, 9)
        exit_part = (int(mt[x]), int(ia.exit_kind[k]), r_x) if x_by_t else "later"
        out.append((int(mt[e]), int(ia.side[k]), int(ia.entry_kind[k]), r_in, exit_part))
    return out


@pytest.mark.parametrize("cut", CUTS)
@pytest.mark.parametrize("rid", sorted(RULES))
def test_decisions_unchanged_by_later_data(rid: str, cut: str):
    t = int(pd.Timestamp(cut).tz_localize(NY).tz_convert("UTC").value)
    assert _decided(rid, None, t) == _decided(rid, cut, t)


def test_the_alteration_changes_later_decisions():
    """The check has power: for most rules some decision after the cut differs."""
    changed = 0
    for rid in RULES:
        full_b = _decided(rid, None, 2**62)
        full_a = _decided(rid, CUTS[4], 2**62)
        changed += full_b != full_a
    assert changed >= 30


def test_rule_set_is_w01_to_w45():
    assert sorted(RULES) == [f"W{i:02d}" for i in range(1, 46)]
    assert {r for r, s in RULES.items() if s.adapted} == {"W02", "W12", "W21", "W22", "W25"}
    assert RULES["W45"].entry_until == 14 * 60 + 40
    assert all(s.entry_until == eng.OPEN_HI for r, s in RULES.items() if r != "W45")


def test_sessions_cover_two_contracts():
    om = _market(None)
    assert len(om.ctxs) == 2
    assert om.market.sessions[N] == date(2015, 4, 7)
