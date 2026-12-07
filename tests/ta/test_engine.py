"""Engine tests on synthetic one-minute bars with hand-checked fills, windows and exits."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.ta import engine as eng

NY = ZoneInfo("America/New_York")
D1, D2, D3 = date(2016, 3, 1), date(2016, 3, 2), date(2016, 3, 3)


def ns(d: date, hhmm: str) -> int:
    t = time.fromisoformat(hhmm)
    return int(pd.Timestamp(datetime.combine(d, t), tz=NY).tz_convert("UTC").value)


def price(d: date, minute_start: int) -> float:
    """Close of the minute starting at New York minute ``minute_start`` on session ``d``."""
    return 100.0 + 0.5 * d.day + 0.001 * minute_start


def make_raw(days: dict[date, tuple[int, int]], drop: set[tuple[date, int]] | None = None,
             inst: dict[date, int] | None = None) -> pd.DataFrame:  # fmt: skip
    rows = []
    for d, (lo, hi) in days.items():
        for m in range(lo, hi):
            if drop and (d, m) in drop:
                continue
            ts = pd.Timestamp(datetime.combine(d, time(m // 60, m % 60)), tz=NY).tz_convert("UTC")
            p = price(d, m)
            rows.append({"ts": ts, "session_date": d, "instrument_id": (inst or {}).get(d, 7),
                         "open": p, "high": p, "low": p, "close": p, "volume": 1.0})  # fmt: skip
    return pd.DataFrame(rows)


CAL = eng.Calendars(fomc_block_from={}, auction_days=frozenset())
RT = 0.1


def market(
    raw: pd.DataFrame, cal: eng.Calendars = CAL, sizes: tuple[int, ...] = (5, 60)
) -> eng.Market:
    front = {d: int(i) for d, i in zip(raw["session_date"], raw["instrument_id"], strict=True)}
    return eng.build_market("ZN", raw, front, cal, RT, sizes=sizes)


def const_rule(v: float) -> eng.RuleSpec:
    return eng.RuleSpec(id="C", bar_sizes=(5, 60),
                        fn=lambda b, ctx: pd.Series(v, index=b.index))  # fmt: skip


def legs(res: eng.SettingResult) -> list[tuple[int, int, int]]:
    t = res.trades
    return list(zip(t["side"].tolist(), t["entry_ns"].tolist(), t["exit_ns"].tolist(), strict=True))


FULL = (7 * 60, 16 * 60)


def test_all_hours_one_trade_and_gross() -> None:
    m = market(make_raw({D1: FULL}))
    res = eng.run_rule(const_rule(1.0), m, 5)[eng.Variant.ALL]
    assert legs(res) == [(1, ns(D1, "08:21"), ns(D1, "14:55"))]
    entry, exit_ = price(D1, 8 * 60 + 20), price(D1, 14 * 60 + 54)
    g = (exit_ / entry - 1) * 1e4 / 6.3
    assert res.trades["gross_bp"].iloc[0] == pytest.approx(g)
    assert res.trades["net_bp"].iloc[0] == pytest.approx(g - RT)
    assert res.daily_net_bp.iloc[0] == pytest.approx(g - RT)
    assert res.trades["hold_min"].iloc[0] == pytest.approx(6 * 60 + 34)


def test_sixty_minute_bars_first_decision_at_nine() -> None:
    m = market(make_raw({D1: FULL}))
    res = eng.run_rule(const_rule(-1.0), m, 60)[eng.Variant.ALL]
    assert legs(res) == [(-1, ns(D1, "09:01"), ns(D1, "14:55"))]


def test_quiet_windows_auction_and_fomc() -> None:
    cal = eng.Calendars(fomc_block_from={D3: 13 * 60 + 30}, auction_days=frozenset({D2}))
    m = market(make_raw({D1: FULL, D2: FULL, D3: FULL}), cal)
    res = eng.run_rule(const_rule(1.0), m, 5)[eng.Variant.QUIET]
    assert legs(res) == [
        (1, ns(D1, "09:01"), ns(D1, "09:30")),
        (1, ns(D1, "10:31"), ns(D1, "14:55")),
        (1, ns(D2, "09:01"), ns(D2, "09:30")),
        (1, ns(D2, "10:31"), ns(D2, "12:30")),
        (1, ns(D2, "13:31"), ns(D2, "14:55")),
        (1, ns(D3, "09:01"), ns(D3, "09:30")),
        (1, ns(D3, "10:31"), ns(D3, "13:30")),
    ]
    # forced exits fill at their own minute: the close of the bar ending then
    first = res.trades.iloc[0]
    g = (price(D1, 9 * 60 + 29) / price(D1, 9 * 60) - 1) * 1e4 / 6.3
    assert first["gross_bp"] == pytest.approx(g)


def test_fomc_calendar_lead() -> None:
    ev = pd.DataFrame({"date": ["2012-01-25", "2013-03-20", "2014-01-29"],
                       "statement_et": ["12:30", "14:00", "14:15"]})  # fmt: skip
    cal = eng.calendars_from_frames(ev, pd.DataFrame({"auction_date": ["2014-01-28"]}))
    assert cal.fomc_block_from == {date(2012, 1, 25): 12 * 60, date(2013, 3, 20): 13 * 60 + 30,
                                   date(2014, 1, 29): 13 * 60 + 30}  # fmt: skip
    assert cal.auction_days == frozenset({date(2014, 1, 28)})


def test_hold_zone_closes_but_never_opens_or_reverses() -> None:
    m = market(make_raw({D1: FULL}))
    cut = ns(D1, "14:35")

    def flip_late(b: pd.DataFrame, ctx: eng.Context) -> pd.Series:
        t = b.index.as_unit("ns").asi8
        return pd.Series(np.where(t <= cut, 1.0, -1.0), index=b.index)

    def open_late(b: pd.DataFrame, ctx: eng.Context) -> pd.Series:
        t = b.index.as_unit("ns").asi8
        return pd.Series(np.where(t <= cut, 0.0, 1.0), index=b.index)

    r1 = eng.run_rule(eng.RuleSpec(id="F", bar_sizes=(5,), fn=flip_late), m, 5)[eng.Variant.ALL]
    assert legs(r1) == [(1, ns(D1, "08:21"), ns(D1, "14:41"))]
    r2 = eng.run_rule(eng.RuleSpec(id="O", bar_sizes=(5,), fn=open_late), m, 5)[eng.Variant.ALL]
    assert r2.trades.empty
    assert r2.daily_net_bp.tolist() == [0.0]


def test_flip_is_two_trades_at_one_fill() -> None:
    m = market(make_raw({D1: FULL}))
    cut = ns(D1, "10:00")

    def flip(b: pd.DataFrame, ctx: eng.Context) -> pd.Series:
        t = b.index.as_unit("ns").asi8
        return pd.Series(np.where(t <= cut, 1.0, -1.0), index=b.index)

    res = eng.run_rule(eng.RuleSpec(id="F", bar_sizes=(5,), fn=flip), m, 5)[eng.Variant.ALL]
    assert legs(res) == [(1, ns(D1, "08:21"), ns(D1, "10:06")),
                         (-1, ns(D1, "10:06"), ns(D1, "14:55"))]  # fmt: skip
    assert res.daily_net_bp.iloc[0] == pytest.approx(res.trades["gross_bp"].sum() - 2 * RT)


def test_early_close_and_missing_fill_minute() -> None:
    raw = make_raw({D1: (7 * 60, 13 * 60), D2: FULL}, drop={(D2, 8 * 60 + 20)})
    m = market(raw)
    res = eng.run_rule(const_rule(1.0), m, 5)[eng.Variant.ALL]
    assert legs(res) == [(1, ns(D1, "08:21"), ns(D1, "13:00")),
                         (1, ns(D2, "08:21"), ns(D2, "14:55"))]  # fmt: skip
    # the 08:20 minute is missing on D2: the fill uses the last close, the 08:19 bar's
    g = (price(D2, 14 * 60 + 54) / price(D2, 8 * 60 + 19) - 1) * 1e4 / 6.3
    assert res.trades["gross_bp"].iloc[1] == pytest.approx(g)


def test_ineligible_session_not_in_days() -> None:
    m = market(make_raw({D1: FULL, D2: (15 * 60, 16 * 60)}))
    res = eng.run_rule(const_rule(1.0), m, 5)[eng.Variant.ALL]
    assert list(res.daily_net_bp.index) == [D1]


def test_rule_called_per_contract_segment() -> None:
    raw = make_raw({D1: FULL, D2: FULL, D3: FULL}, inst={D3: 9})
    m = market(raw)
    seen: list[tuple[int, int, tuple[date, ...]]] = []

    def rec(b: pd.DataFrame, ctx: eng.Context) -> pd.Series:
        ids = b["instrument_id"].to_numpy()
        assert (ids == ids[0]).all()
        assert set(ctx.bars_by_size) == {1, 5, 60}
        seen.append((ctx.contract, len(b), ctx.sessions))
        return pd.Series(0.0, index=b.index)

    eng.run_rule(eng.RuleSpec(id="R", bar_sizes=(5,), fn=rec), m, 5)
    assert [(c, s) for c, _, s in seen] == [(7, (D1, D2)), (9, (D3,))]


def test_invalid_targets_raise() -> None:
    m = market(make_raw({D1: FULL}))
    nan = eng.RuleSpec(id="N", bar_sizes=(5,), fn=lambda b, c: pd.Series(np.nan, index=b.index))
    two = eng.RuleSpec(id="T", bar_sizes=(5,), fn=lambda b, c: pd.Series(2.0, index=b.index))
    short = eng.RuleSpec(id="S", bar_sizes=(5,), fn=lambda b, c: pd.Series(0.0, index=b.index[1:]))
    for spec in (nan, two, short):
        with pytest.raises(ValueError, match="target"):
            eng.run_rule(spec, m, 5)
    with pytest.raises(ValueError, match="does not run"):
        eng.run_rule(nan, m, 60)


def test_engine_causal_in_targets() -> None:
    m = market(make_raw({D1: FULL, D2: FULL}))
    n = len(m.bars[5])
    rng = np.random.default_rng(0)
    base = rng.choice([-1.0, 0.0, 1.0], n)
    k = n // 2
    alt = base.copy()
    alt[k:] = rng.choice([-1.0, 0.0, 1.0], n - k)
    cutoff = int(m.bars[5].index.as_unit("ns").asi8[k])  # fill of bar k is one minute later
    for v in eng.Variant:
        a = eng.simulate(m, 5, v, base).trades
        b = eng.simulate(m, 5, v, alt).trades
        done_a = a.loc[a["exit_ns"] <= cutoff]
        done_b = b.loc[b["exit_ns"] <= cutoff]
        pd.testing.assert_frame_equal(done_a.reset_index(drop=True), done_b.reset_index(drop=True))
