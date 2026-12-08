"""Known-answer tests of the L0 batch-20 screen, cards E7 SECLEND-1 and E8 HUMP20-1 (agent Q).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b20q``. Synthetic data only.
"""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b20q.py")
    spec = importlib.util.spec_from_file_location("l0b20q_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _sessions(n: int) -> list[date]:
    days = pd.bdate_range("2018-01-02", periods=n)
    return list(days.date)


def _ny(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    local = pd.Timestamp(day) + pd.Timedelta(hours=hour, minutes=minute)
    return local.tz_localize("America/New_York").tz_convert("UTC")


def _details(days: list[date], par: list[float], *, cusip: str = "A") -> pd.DataFrame:
    return pd.DataFrame(
        {
            "operation_date": pd.DatetimeIndex(days).tz_localize("UTC"),
            "operation_type": "Securities Lending",
            "cusip": cusip,
            "par_accepted_usd": par,
            "available_at": [_ny(d, 12, 20) for d in days],
        }
    )


def _outstanding(days: list[date], cusips: tuple[str, ...] = ("A",)) -> pd.DataFrame:
    return pd.DataFrame([(d, c) for d in days for c in cusips], columns=["date", "cusip"])


# ------------------------------------------------------------------ E7 lending demand


def test_demand_ignores_rows_published_after_1300_and_extensions() -> None:
    """A late posting or an extension never counts as day-t demand."""
    days = _sessions(3)
    frame = _details(days, [1e9, 2e9, 3e9])
    frame.loc[1, "available_at"] = _ny(days[1], 13, 51)
    extra = _details([days[2]], [5e9]).assign(operation_type="Extensions")
    demand = M.lending_demand(pd.concat([frame, extra]), days, _outstanding(days))
    assert demand.loc[days[0], "A"] == 1e9
    assert np.isnan(demand.loc[days[1], "A"])  # the only operation that day was late
    assert demand.loc[days[2], "A"] == 3e9


def test_demand_is_zero_when_not_lent_and_undefined_when_not_outstanding() -> None:
    """Zero for an existing CUSIP absent from a published operation; NaN before it exists."""
    days = _sessions(2)
    demand = M.lending_demand(
        _details(days, [1e9, 1e9]),
        days,
        pd.concat([_outstanding(days), _outstanding(days[1:], ("B",))]),
    )
    assert np.isnan(demand.loc[days[0], "B"])
    assert demand.loc[days[1], "B"] == 0.0


def test_demand_sums_same_day_operations() -> None:
    """Par from two operations on the same day adds."""
    days = _sessions(1)
    frame = pd.concat([_details(days, [1e9]), _details(days, [0.5e9])])
    demand = M.lending_demand(frame, days, _outstanding(days))
    assert demand.loc[days[0], "A"] == pytest.approx(1.5e9)


def test_surge_percentile_uses_only_the_previous_60_sessions() -> None:
    """Known answer: past 60 values 0..59 (x 1e8) give p90 = 53.1e8; day t is excluded."""
    days = _sessions(61)
    values = [float(i) * 1e8 for i in range(60)] + [54e8]
    demand = pd.DataFrame({"A": values}, index=pd.Index(days, name="date"))
    flags = M.surge_signal(demand)
    assert np.quantile(np.arange(60) * 1e8, 0.9) == pytest.approx(53.1e8)
    assert bool(flags.loc[days[60], "A"])
    lower = demand.copy()
    lower.loc[days[60], "A"] = 53e8
    assert not bool(M.surge_signal(lower).loc[days[60], "A"])


def test_surge_needs_one_billion_and_40_defined_days() -> None:
    """Below USD 1bn never fires; fewer than 40 defined past values never fires."""
    days = _sessions(61)
    small = pd.DataFrame({"A": [0.0] * 60 + [0.9e9]}, index=pd.Index(days))
    assert not M.surge_signal(small).iloc[-1, 0]
    sparse = pd.DataFrame({"A": [np.nan] * 25 + [0.0] * 35 + [5e9]}, index=pd.Index(days))
    assert not M.surge_signal(sparse).iloc[-1, 0]
    enough = pd.DataFrame({"A": [np.nan] * 20 + [0.0] * 40 + [5e9]}, index=pd.Index(days))
    assert M.surge_signal(enough).iloc[-1, 0]


def test_surge_is_causal_to_future_and_same_day_perturbation() -> None:
    """Changing days after t leaves t's flag unchanged; t's own value does not move its bar."""
    rng = np.random.default_rng(1)
    days = _sessions(120)
    demand = pd.DataFrame({"A": rng.uniform(0, 3e9, 120)}, index=pd.Index(days))
    base = M.surge_signal(demand)
    bumped = demand.copy()
    bumped.iloc[80:, 0] = 9e12
    assert base.iloc[:80].equals(M.surge_signal(bumped).iloc[:80])
    history = demand.shift(1).rolling(60, min_periods=40).quantile(0.9)
    own = demand.copy()
    own.iloc[79, 0] = 7e12
    again = own.shift(1).rolling(60, min_periods=40).quantile(0.9)
    assert history.iloc[79, 0] == again.iloc[79, 0]


# ------------------------------------------------------------------ E8 sector and z


def _panel(
    days: list[date], residuals: dict[str, list[float]], years: dict[str, float]
) -> pd.DataFrame:
    rows = [
        {"date": d, "cusip": c, "residual_bp": r[i], "maturity_years": years[c]}
        for c, r in residuals.items()
        for i, d in enumerate(days)
    ]
    return pd.DataFrame(rows)


def test_sector_residual_is_the_mean_of_17_to_22_year_bonds() -> None:
    """Only bonds with 17 <= years <= 22 enter; fewer than three gives NaN."""
    days = _sessions(2)
    years = {"A": 17.0, "B": 20.0, "C": 22.0, "D": 16.9, "E": 22.1}
    residuals = {
        "A": [1.0, 1.0],
        "B": [2.0, 2.0],
        "C": [3.0, np.nan],
        "D": [50.0] * 2,
        "E": [50.0] * 2,
    }
    sector = M.sector_residual(_panel(days, residuals, years), days)
    assert sector.iloc[0] == pytest.approx(2.0)
    assert np.isnan(sector.iloc[1])  # only two finite bonds


def test_rolling_z_known_answer_and_causality() -> None:
    """Z uses the previous 120 values only, needs 80, and ignores later changes."""
    days = _sessions(200)
    rng = np.random.default_rng(7)
    x = pd.Series(rng.normal(size=200), index=pd.Index(days))
    z = M.rolling_z(x)
    assert z.iloc[:80].isna().all()
    assert np.isfinite(z.iloc[80])
    window = x.iloc[30:150]
    expected = (x.iloc[150] - window.mean()) / window.std(ddof=1)
    assert z.iloc[150] == pytest.approx(expected)
    later = x.copy()
    later.iloc[151:] = 1e6
    assert z.iloc[:151].equals(M.rolling_z(later).iloc[:151])


def test_sector_residual_on_t_ignores_other_days() -> None:
    """Perturbing residuals dated after t leaves the sector value and z on t unchanged."""
    days = _sessions(150)
    rng = np.random.default_rng(3)
    years = {c: 18.0 + i for i, c in enumerate("ABCD")}
    residuals = {c: list(rng.normal(size=150)) for c in "ABCD"}
    panel = _panel(days, residuals, years)
    base = M.rolling_z(M.sector_residual(panel, days))
    moved = panel.assign(residual_bp=panel["residual_bp"].where(panel["date"].le(days[120]), 99.0))
    other = M.rolling_z(M.sector_residual(moved, days))
    assert base.iloc[:121].equals(other.iloc[:121])


# ------------------------------------------------------------------ hedges


def test_hedge_shares_match_dv01_and_duration() -> None:
    """Shares sum to one and the DV01-weighted duration equals the basket's."""
    legs = M.hedge_shares(14.0, {"UB": 20.0, "TN": 8.0})
    assert legs is not None
    names = [leg.name for leg in legs]
    shares = {leg.name: leg.share for leg in legs}
    assert names == ["TN", "UB"]
    assert sum(shares.values()) == pytest.approx(1.0)
    assert shares["TN"] * 8.0 + shares["UB"] * 20.0 == pytest.approx(14.0)
    assert shares["TN"] == pytest.approx(0.5)
    assert M.hedge_shares(21.0, {"TN": 8.0, "UB": 20.0}) is None


def test_futures_dv01_conversion_uses_contract_face() -> None:
    """USD 80 per 100k ZN contract = 8 price bp per 100; USD 40 per 200k ZT = 2."""
    assert M.futures_dv01_bp(80.0, "ZN") == pytest.approx(8.0)
    assert M.futures_dv01_bp(40.0, "ZT") == pytest.approx(2.0)
    assert M.futures_dv01_bp(320.0, "UB") == pytest.approx(32.0)


def test_held_ctd_dv01_follows_the_contract_held_and_falls_back() -> None:
    """Roll sessions take the next contract; EOD, then survey, then carried same contract."""
    d = _sessions(4)
    frame = pd.DataFrame(
        {
            "symbol": ["ZNH8", "ZNH8", "ZNH8", "ZNM8"],
            "roll_out": [False, False, True, False],
            "next_symbol": [None, None, "ZNM8", None],
        },
        index=pd.Index(d),
    )
    table = pd.DataFrame(
        [
            ("ZN", d[0], "ZNH8", "eod", 80.0),
            ("ZN", d[1], "ZNH8", "survey", 81.0),
            ("ZN", d[2], "ZNH8", "eod", 82.0),
            ("ZN", d[2], "ZNM8", "eod", 90.0),
        ],
        columns=["root", "session_date", "symbol", "snapshot", "futures_dv01_usd"],
    )
    dv01, counts = M.held_ctd_dv01(frame, table, "ZN")
    assert dv01.tolist() == pytest.approx([8.0, 8.1, 9.0, 9.0])
    assert counts == {"eod": 2, "survey_fallback": 1, "carried": 1, "missing": 0}


def test_future_duration_uses_next_price_on_roll_sessions() -> None:
    """Quote-relative duration = 100 x DV01 / price of the contract held into the next session."""
    mark = pd.Series({"mark_px": 125.0, "next_px": 100.0, "roll_out": True, "dv01_bp": 8.0})
    assert M.future_duration(mark) == pytest.approx(8.0)
    mark["roll_out"] = False
    assert M.future_duration(mark) == pytest.approx(6.4)


# ------------------------------------------------------------------ gates


def _book(net: list[float], gross: list[float], days: list[date]) -> object:
    daily = pd.DataFrame(
        {"net_bp": net, "gross_bp": gross, "cost_bp": np.subtract(gross, net)},
        index=pd.Index(days),
    )
    trades = pd.DataFrame(
        {"gross_bp": [sum(gross)], "cost_bp": [sum(gross) - sum(net)], "net_bp": [sum(net)]}
    )
    return M.Book(daily=daily, trades=trades, session_one_bp=np.asarray([gross[1]]))


def test_session_one_share_and_regime_gate() -> None:
    """Session-one share above 50% fails gate 4; regime needs two positive years."""
    days = [date(2018, 6, 1), date(2018, 6, 4), date(2019, 6, 3), date(2020, 6, 1)]
    book = _book([0.0, 1.0, 0.5, -0.1], [0.0, 1.2, 0.6, 0.0], days)
    metrics, gates = M.score(book, 1.0, pd.Series([1.0] * 4), hold=5)
    assert metrics["session_1_gross_share"] == pytest.approx(1.2 / 1.8)
    assert not gates["g4_delay_and_session_one"]
    assert gates["g2_regime"]
    assert gates["g3_gross_3x_cost"]


def test_book_track_flag_needs_only_t_failing() -> None:
    """A card failing only t with 1 <= t < 2 and |corr| < 0.3 is flagged."""
    gates = {
        "g1_net_and_t": False,
        "g2_regime": True,
        "g3_gross_3x_cost": True,
        "g4_delay_and_session_one": True,
        "g5_cost_stress": True,
    }
    metrics = {"trades": 150, "net_daily_t": 1.4, "net_daily_bp": 0.1}
    assert M.verdict(metrics, gates, 0.1)["book_track_flag"]
    assert not M.verdict(metrics, gates, 0.35)["book_track_flag"]
    assert not M.verdict(metrics | {"net_daily_t": 0.9}, gates, 0.1)["book_track_flag"]
    assert not M.verdict(metrics, gates | {"g5_cost_stress": False}, 0.1)["book_track_flag"]
    assert M.verdict(metrics | {"trades": 20}, gates, 0.1)["underpowered"]


def test_window_end_is_development() -> None:
    """The screen never asks for data beyond 2020-12-31."""
    assert date(2020, 12, 31) == M.DEV_END
    assert M.DEV_END + timedelta(days=1) == date(2021, 1, 1)
