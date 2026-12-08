"""Known-answer tests of the L0 batch-31 MMF397-1 screen (agent D).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b31d``. Synthetic data, except the seal
test, which reads the run's own ``results.json``.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows
from ustalpha.screen.windows import HoldoutSealedError


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b31d.py")
    spec = importlib.util.spec_from_file_location("l0b31d_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _weekdays(start: date, n: int) -> tuple[date, ...]:
    out: list[date] = []
    day = start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return tuple(out)


def _quotes(rows: list[tuple[str, date, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": [r[0] for r in rows],
            "maturity": [r[1] for r in rows],
            "issue_date": pd.to_datetime([r[2] for r in rows]),
        }
    )


def _marks(days: tuple[date, ...], maturity: date, dirty: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "kind": "note",
            "maturity": maturity,
            "coupon_pct": 0.0,
            "yield_pct": [2.0 - (d - 100) for d in dirty],
            "dirty_px": dirty,
            "dv01": 0.01,
            "has_eod": True,
            "usable": True,
        },
        index=pd.Index(list(days)),
    )


def _window(
    days: tuple[date, ...], marks: dict[str, pd.DataFrame], notes: pd.DataFrame, rate: float = 0.0
) -> object:
    settle = {d: d + timedelta(days=1) for d in days}
    span = pd.date_range(pd.Timestamp(days[0]), pd.Timestamp(days[-1]) + pd.Timedelta(days=10))
    cum = pd.Series(np.arange(len(span), dtype=float) * rate / 100 / 360, index=pd.Index(span.date))
    return M.WindowData(
        sample="development",
        sessions=days,
        settle=settle,
        marks=marks,
        notes=dict.fromkeys(days, notes),
        bills={},
        cum_financing=cum,
        early=frozenset(),
        last_price_date=days[-1],
        last_rate_date=days[-1],
    )


def test_crossing_date_is_397_days_before_maturity() -> None:
    """X = maturity - 397 calendar days."""
    assert M.crossing_date(date(2019, 2, 15)) == date(2018, 1, 14)


def test_first_session_on_or_after_and_next_weekday() -> None:
    """A weekend X maps to Monday; past the end gives None."""
    days = _weekdays(date(2018, 1, 1), 10)
    assert days[M.first_session_on_or_after(days, date(2018, 1, 6))] == date(2018, 1, 8)
    assert M.first_session_on_or_after(days, date(2019, 1, 1)) is None
    assert M.next_weekday(date(2018, 1, 5)) == date(2018, 1, 8)


def test_crossings_filter_type_coupon_call_and_window() -> None:
    """Only non-callable fixed-coupon notes and bonds whose X lies in the window count."""
    master = pd.DataFrame(
        {
            "cusip": ["N1", "B1", "BILL", "TIPS", "CALL", "LATE"],
            "security_type": ["note", "bond", "bill", "tips", "bond", "note"],
            "coupon_pct": [2.0, 3.0, 0.0, 0.5, 4.0, 2.0],
            "call_date": pd.to_datetime([None, None, None, None, "2019-01-01", None]),
            "maturity": pd.to_datetime(
                ["2019-02-15", "2019-02-15", "2019-02-15", "2019-02-15", "2019-02-15", "2022-02-15"]
            ),
        }
    )
    out = M.crossings_in(master, date(2018, 1, 2), date(2020, 12, 31))
    assert [c.cusip for c in out] == ["B1", "N1"]
    assert {c.crossing for c in out} == {date(2018, 1, 14)}


def test_note_hedge_latest_maturity_25_day_gap_and_issue_tiebreak() -> None:
    """The hedge is the latest maturity at least 25 days earlier; ties to the latest issue."""
    mat = date(2019, 2, 28)
    quotes = _quotes(
        [
            ("C", mat, "2017-02-28"),
            ("TOO_CLOSE", date(2019, 2, 15), "2016-02-15"),
            ("OLD", date(2019, 1, 31), "2012-01-31"),
            ("NEW", date(2019, 1, 31), "2017-01-31"),
            ("EARLIER", date(2018, 12, 31), "2016-12-31"),
        ]
    )
    assert M.note_hedge(quotes, "C", mat) == "NEW"
    assert M.note_hedge(quotes.iloc[[0, 1]], "C", mat) is None
    assert M.note_hedge(None, "C", mat) is None


def test_bill_hedge_nearest_target_after_exit() -> None:
    """The bill nearest X + 365 days that matures after the exit settlement."""
    x = date(2019, 6, 17)
    quotes = _quotes(
        [
            ("SHORT", date(2019, 7, 1), "2019-01-01"),
            ("LONGEST", date(2020, 5, 21), "2019-05-23"),
            ("MID", date(2020, 4, 23), "2019-04-25"),
        ]
    )
    assert M.bill_hedge(quotes, x, date(2019, 7, 10)) == "LONGEST"
    assert M.bill_hedge(quotes.iloc[[0]], x, date(2019, 7, 10)) is None


def test_cumulative_financing_switches_effr_to_sofr_and_fills_weekends() -> None:
    """EFFR before 2018-04-02, SOFR after; weekend nights carry Friday's rate."""
    rates = pd.DataFrame(
        {
            "date": pd.to_datetime(
                ["2018-03-29", "2018-03-29", "2018-04-02", "2018-04-02"], utc=True
            ),
            "rate_type": ["EFFR", "SOFR", "EFFR", "SOFR"],
            "rate_pct": [1.0, 9.0, 9.0, 2.0],
        }
    )
    cum = M.cumulative_financing(rates, date(2018, 3, 29), date(2018, 4, 3))
    nights_effr = cum[date(2018, 4, 2)] - cum[date(2018, 3, 29)]
    assert nights_effr == pytest.approx(4 * 1.0 / 100 / 360)
    assert cum[date(2018, 4, 3)] - cum[date(2018, 4, 2)] == pytest.approx(2.0 / 100 / 360)


def test_leg_path_financing_known_answer() -> None:
    """Constant price: the long leg loses exactly its financing in bp per unit DV01."""
    days = _weekdays(date(2019, 3, 4), 6)
    marks = {"A": _marks(days, date(2020, 4, 15), [100.0] * 6)}
    data = _window(days, marks, _quotes([]), rate=3.6)
    path = M.leg_path(data, "A", days)
    nights = (days[-1] - days[0]).days
    assert path.cum_bp[-1] == pytest.approx(-100 * 3.6 / 100 / 360 * nights / 0.01)
    assert path.yield_change_bp == pytest.approx(0.0)


def test_leg_path_carries_unusable_marks() -> None:
    """An unusable interior mark carries the previous value; the exit uses its eod."""
    days = _weekdays(date(2019, 3, 4), 4)
    frame = _marks(days, date(2020, 4, 15), [100.0, 100.05, 100.02, 100.01])
    frame.loc[days[1], "usable"] = False
    data = _window(days, {"A": frame}, _quotes([]))
    path = M.leg_path(data, "A", days)
    assert path.cum_bp == pytest.approx([0.0, 0.0, 2.0, 1.0])


def test_simulate_pair_gross_net_and_cost_booking() -> None:
    """Long c richens 1 bp against a flat hedge: gross +1, net = gross - 4 orders."""
    days = _weekdays(date(2019, 1, 7), 40)
    c_mat = days[20] + timedelta(days=397)
    n_mat = c_mat - timedelta(days=31)
    c_px = [100.0] * 40
    for k in range(25, 40):
        c_px[k] = 100.01
    marks = {"C": _marks(days, c_mat, c_px), "N": _marks(days, n_mat, [100.0] * 40)}
    data = _window(days, marks, _quotes([("C", c_mat, "2017-01-01"), ("N", n_mat, "2017-01-01")]))
    variant = M.VARIANTS[0]
    crossing = M.Crossing(cusip="C", maturity=c_mat, crossing=days[20])
    trade = M.simulate(data, variant, crossing, 0.25)
    assert isinstance(trade, M.Trade)
    assert trade.entry == days[10]
    assert trade.exit == days[25]
    assert trade.hedge == "N"
    assert trade.gross_bp == pytest.approx(1.0)
    assert trade.net_bp == pytest.approx(1.0 - 4 * 0.25)
    assert sum(trade.daily.values()) == pytest.approx(trade.net_bp)
    assert trade.yield_bp == pytest.approx(1.0)
    early = M.Crossing(cusip="C", maturity=c_mat, crossing=days[5])
    assert M.simulate(data, variant, early, 0.25) == "edge"


def test_pick_exit_moves_forward_then_forces() -> None:
    """Exit moves to the next usable session, else the first with an eod price."""
    days = _weekdays(date(2019, 1, 7), 10)
    a = _marks(days, date(2020, 4, 15), [100.0] * 10)
    a.loc[days[3], "usable"] = False
    data = _window(days, {"A": a, "B": _marks(days, date(2020, 3, 15), [100.0] * 10)}, _quotes([]))
    assert M.pick_exit(data, ("A", "B"), 3) == (4, False)
    a.loc[list(days[3:7]), "usable"] = False
    assert M.pick_exit(data, ("A", "B"), 3) == (3, True)


def test_statistics_known_answers() -> None:
    """CR1 with one observation per cluster equals the iid t; NW lag 0 equals the iid t."""
    x = np.asarray([1.0, 2.0, -0.5, 3.0, 0.5])
    t = float(x.mean() / (x.std(ddof=1) / math.sqrt(x.size)))
    assert M.t_stat(x) == pytest.approx(t)
    assert M.cluster_t(x, list(range(5))) == pytest.approx(t)
    biased = float(x.mean() / math.sqrt(x.var() / x.size))
    assert M.nw_t(x, 0) == pytest.approx(biased)


def test_seal_nothing_from_2025_loaded() -> None:
    """The run loaded nothing dated 2025-01-01 or later, and the holdout reader refuses."""
    results = json.loads(Path(__file__).with_name("results.json").read_text())
    for block in results["provenance"].values():
        assert date.fromisoformat(block["last_price_date"]) < date(2025, 1, 1)
        assert date.fromisoformat(block["last_rate_date"]) < date(2025, 1, 1)
    with pytest.raises(HoldoutSealedError):
        windows.window("holdout")
