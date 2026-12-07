"""Test helpers for the wave-2 (families C) rules: scripted sessions -> OrderMarket."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pandas as pd

from tests.ta_b._bars import scripted
from ustalpha.ta import engine as eng
from ustalpha.ta import orders
from ustalpha.ta.families_c import _base

NY = ZoneInfo("America/New_York")
TICK = 1 / 64
DUR = 6.3
CAL = eng.Calendars(fomc_block_from={}, auction_days=frozenset())


def market(raw: pd.DataFrame, cal: eng.Calendars = CAL, rt: float = 0.0) -> orders.OrderMarket:
    front = {d: int(i) for d, i in zip(raw["session_date"], raw["instrument_id"], strict=True)}
    mk = eng.build_market("ZN", raw, front, cal, rt, sizes=(5, 30))
    return orders.build_order_market(mk, TICK)


def scripted_market(days: dict, volume: dict | None = None, cal: eng.Calendars = CAL):
    return market(scripted(days, volume=volume), cal)


def seg_of(om: orders.OrderMarket, k: int = 0) -> _base.Seg:
    return _base.view(om.ctxs[k][1])


def ns(d: date | str, hhmm: str) -> int:
    dd = date.fromisoformat(d) if isinstance(d, str) else d
    t = time.fromisoformat(hhmm)
    return int(pd.Timestamp(datetime.combine(dd, t), tz=NY).tz_convert("UTC").value)


def gross(side: int, entry: float, exit_: float) -> float:
    return side * (exit_ / entry - 1.0) * 1e4 / DUR


def run(rid: str, om: orders.OrderMarket, variant: eng.Variant = eng.Variant.ALL):
    from ustalpha.ta.families_c import RULES  # noqa: PLC0415

    spec = RULES[rid]
    ia = orders.rule_intents(spec, om)
    return ia, orders.simulate_orders(om, ia, variant, entry_until=spec.entry_until)


def flat_day(p: float) -> list[tuple[str, float]]:
    return [("e18:00", p)]


def weekdays(start: str, n: int) -> list[str]:
    return [d.date().isoformat() for d in pd.bdate_range(start, periods=n)]
