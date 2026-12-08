"""Known-answer tests of the L0 batch-20 screen, cards E5 BILLSR3-1 and E6 CMB-1 (Claude agent P).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b20p``. Synthetic data only.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b20p.py")
    spec = importlib.util.spec_from_file_location("l0b20p_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


# ---------------------------------------------------------------- bill arithmetic


def test_money_market_yield_from_price_known_answer() -> None:
    """P = 99.5 with 91 days: MMY = (100 / 99.5 - 1) x 360 / 91 = 1.98796...%."""
    expected = (100 / 99.5 - 1) * 360 / 91 * 100
    assert M.mmy_pct(99.5, 91) == pytest.approx(expected, abs=1e-12)
    assert expected == pytest.approx(1.987962, abs=1e-6)
    # Round trip: the price that MMY implies.
    y = float(M.mmy_pct(98.765, 182))
    assert 100 / (1 + y / 100 * 182 / 360) == pytest.approx(98.765, abs=1e-10)


def test_money_market_yield_rejects_matured_or_missing() -> None:
    """Zero days or a missing price give NaN, never a number."""
    out = M.mmy_pct(np.array([100.0, np.nan]), np.array([0, 30]))
    assert np.isnan(out).all()


def test_bill_dv01_matches_a_numerical_bump() -> None:
    """DV01 per 100 equals the price change for one bp of MMY (central difference)."""
    price, days = 99.2, 120
    y = float(M.mmy_pct(price, days)) / 100

    def px(rate: float) -> float:
        return 100 / (1 + rate * days / 360)

    bump = (px(y - 0.5e-4) - px(y + 0.5e-4)) / 1.0
    assert M.bill_dv01_per100(price, days) == pytest.approx(bump, rel=1e-6)


# ---------------------------------------------------------------- SOFR forward


def test_term_rate_to_flat_daily_rate() -> None:
    """(1 + f / 360)^D = 1 + R D / 360."""
    f = M.term_daily_rate_pct(2.4, 91)
    assert (1 + f / 36_000) ** 91 == pytest.approx(1 + 2.4 / 36_000 * 91, rel=1e-14)
    assert f < 2.4


def test_remaining_average_of_an_accruing_month() -> None:
    """30-day month averaging 2.00% with 10 realized days at 1.70%: rest = (60 - 17) / 20."""
    assert M.remaining_average_pct(2.0, 30, [1.7] * 10) == pytest.approx(2.15, abs=1e-12)
    with pytest.raises(ValueError, match="no unfixed"):
        M.remaining_average_pct(2.0, 3, [1.0, 1.0, 1.0])


def _strip() -> tuple[pd.DataFrame, pd.DataFrame]:
    sr3 = pd.DataFrame(
        {
            # accruing at the session: never used for the forward
            "reference_start": [date(2018, 12, 19), date(2019, 3, 20), date(2019, 6, 19)],
            "reference_end": [date(2019, 3, 20), date(2019, 6, 19), date(2019, 9, 18)],
            "rate_pct": [9.99, 2.60, 2.70],
        }
    )
    sr1 = pd.DataFrame(
        {
            "reference_start": [date(2019, 1, 1), date(2019, 2, 1), date(2019, 3, 1)],
            "reference_end": [date(2019, 2, 1), date(2019, 3, 1), date(2019, 4, 1)],
            "rate_pct": [2.40, 2.45, 2.50],
        }
    )
    return sr3, sr1


def test_compounded_sofr_forward_from_a_hand_built_strip() -> None:
    """Start 2019-01-02, session 2018-12-31, 100 days: SR1 Jan/Feb/Mar stub, then SR3 Jun-19."""
    sr3, sr1 = _strip()
    start, session = date(2019, 1, 2), date(2018, 12, 31)
    rates = M.daily_forward_rates(
        start=start, n_days=120, session=session, sr3=sr3, sr1=sr1, realized=pd.Series(dtype=float)
    )
    # Jan 2..31 = 30 days at 2.40, Feb 28 days at 2.45, Mar 1..19 = 19 days at 2.50
    assert np.allclose(rates[:30], 2.40)
    assert np.allclose(rates[30:58], 2.45)
    assert np.allclose(rates[58:77], 2.50)
    f_sr3 = M.term_daily_rate_pct(2.60, 91)
    assert np.allclose(rates[77:120], f_sr3)
    # Hand compounding over 100 days.
    growth = (
        (1 + 2.40 / 36_000) ** 30
        * (1 + 2.45 / 36_000) ** 28
        * (1 + 2.50 / 36_000) ** 19
        * (1 + f_sr3 / 36_000) ** 23
    )
    expected = (growth - 1) * 36_000 / 100
    got = M.compounded_forward_pct(rates, np.array([100]))[0]
    assert got == pytest.approx(expected, abs=1e-10)


def test_accruing_sr1_month_uses_realized_fixings_before_the_session() -> None:
    """Session 2019-01-11: Jan 1..10 realized at 2.38; the rest of January is backed out."""
    sr3, sr1 = _strip()
    session, start = date(2019, 1, 11), date(2019, 1, 14)
    realized = pd.Series({date(2019, 1, 1) + timedelta(days=i): 2.38 for i in range(10)})
    rates = M.daily_forward_rates(
        start=start, n_days=40, session=session, sr3=sr3, sr1=sr1, realized=realized
    )
    rest = (2.40 * 31 - 2.38 * 10) / 21
    assert np.allclose(rates[:18], rest)  # Jan 14..31
    assert np.allclose(rates[18:40], 2.45)


def test_uncovered_days_make_the_forward_undefined() -> None:
    """Missing realized fixings or a strip gap give NaN, so no spread is computed."""
    sr3, sr1 = _strip()
    rates = M.daily_forward_rates(
        start=date(2019, 1, 14),
        n_days=40,
        session=date(2019, 1, 11),
        sr3=sr3,
        sr1=sr1,
        realized=pd.Series(dtype=float),
    )
    assert np.isnan(rates[:18]).all()
    out = M.compounded_forward_pct(rates, np.array([10, 30]))
    assert np.isnan(out).all()


def test_sr3_hedge_matches_dv01_to_a_parallel_shift() -> None:
    """Bill 2019-02-01..2019-05-01 (89 days) against the accruing Mar-19 and the Jun-19 contract."""
    sr3, _ = _strip()
    contracts = sr3.assign(contract_key=["SR3|2019-03", "SR3|2019-06", "SR3|2019-09"])
    start, mat = date(2019, 2, 1), date(2019, 5, 1)
    legs = M.sr3_hedge_contracts(start=start, maturity=mat, contracts=contracts, dv01_usd=3000)
    assert set(legs) == {"SR3|2019-03", "SR3|2019-06"}
    n = 89
    # Mar-19: 47 unfixed days of 91, all inside the bill; Jun-19: 42 of its 91 days.
    assert legs["SR3|2019-03"] == pytest.approx(3000 * (47 / n) / (25 * 47 / 91))
    assert legs["SR3|2019-06"] == pytest.approx(3000 * (42 / n) / 25)
    dv01 = legs["SR3|2019-03"] * 25 * 47 / 91 + legs["SR3|2019-06"] * 25
    assert dv01 == pytest.approx(3000)
    with pytest.raises(ValueError, match="cover"):
        M.sr3_hedge_contracts(start=start, maturity=date(2020, 1, 1), contracts=contracts)


# ---------------------------------------------------------------- CMB identification


def _auctions() -> pd.DataFrame:
    rows = [
        # cusip, auction, issue, maturity, term, original, reopening, cmb, amount
        ("A", "2019-01-03", "2019-01-08", "2019-07-09", "26-Week", "26-Week", False, False, 30e9),
        ("A", "2019-03-28", "2019-04-02", "2019-07-09", "14-Week", "26-Week", True, True, 20e9),
        ("B", "2020-04-02", "2020-04-07", "2020-07-21", "105-Day", "105-Day", False, False, 40e9),
        ("C", "2020-04-02", "2020-04-03", "2020-05-01", "4-Week", "4-Week", False, True, 10e9),
        ("D", "2018-01-04", "2018-01-09", "2019-01-08", "52-Week", "52-Week", False, False, 26e9),
        ("D", "2018-07-05", "2018-07-10", "2019-01-08", "26-Week", "52-Week", True, False, 30e9),
        ("E", "2020-03-31", "2020-04-01", "2020-06-30", "13-Week", "13-Week", False, False, 50e9),
    ]
    cols = [
        "cusip",
        "auction_date",
        "issue_date",
        "maturity",
        "security_term",
        "original_security_term",
        "reopening",
        "cash_management_bill",
        "total_accepted_usd",
    ]
    frame = pd.DataFrame(rows, columns=cols)
    for c in ("auction_date", "issue_date", "maturity"):
        frame[c] = pd.to_datetime(frame[c])
    return frame.assign(
        security_type="bill",
        results_at_utc=(frame["auction_date"] + pd.Timedelta(hours=16)).dt.tz_localize("UTC"),
    )


def test_cmb_identification() -> None:
    """Flagged or irregular-term auctions are CMBs; new_cusip marks first-ever auctions."""
    ev = M.cmb_events(_auctions()).set_index(["cusip", "security_term"])
    assert set(ev.index) == {("A", "14-Week"), ("B", "105-Day"), ("C", "4-Week")}
    assert not ev.loc[("A", "14-Week"), "new_cusip"]  # reopens a regular 26-week bill
    assert ev.loc[("B", "105-Day"), "new_cusip"]  # irregular term, not flagged
    assert ev.loc[("C", "4-Week"), "new_cusip"]  # regular-looking term, flagged
    assert M.is_regular_term("17-Week")
    assert not M.is_regular_term("6-Week")
    assert not M.is_regular_term("42-Day")


def test_regular_hedge_universe_and_reopening_exclusion() -> None:
    """Hedges come from bills whose first auction was regular; 52/26 reopenings are dated."""
    assert M.regular_cusips(_auctions()) == frozenset({"A", "D", "E"})
    assert M.reopening_exclusions(_auctions()) == {"D": [date(2018, 7, 10)]}


def test_net_issuance_counts_only_known_results() -> None:
    """Issued in (t - 28 d, t] with results by 13:00 t, minus bills maturing in the window."""
    auctions = _auctions()
    day = date(2020, 4, 7)
    got = M.net_issuance_usd(auctions, [day]).iloc[0]
    # Issued: B 40e9 (Apr 7), C 10e9 (Apr 3), E 50e9 (Apr 1); nothing matures in the window.
    assert got == pytest.approx(100e9)
    # B's results are moved after 13:00 on the decision day: it no longer counts.
    late = auctions.copy()
    late.loc[late["cusip"].eq("B"), "results_at_utc"] = pd.Timestamp("2020-04-07 18:00", tz="UTC")
    assert M.net_issuance_usd(late, [day]).iloc[0] == pytest.approx(60e9)
    # D matures 2019-01-08 with 56e9 outstanding.
    assert M.net_issuance_usd(auctions, [date(2019, 1, 10)]).iloc[0] == pytest.approx(30e9 - 56e9)


# ---------------------------------------------------------------- decision-time causality


def test_strip_session_is_public_by_1300_new_york() -> None:
    """The previous session is used only if its snapshot is out by 13:00 on the decision day."""
    avail = pd.Series(
        [
            pd.Timestamp("2019-08-07 17:00", tz="UTC"),  # 13:00 EDT on Aug 7: public
            pd.Timestamp("2019-08-08 17:00", tz="UTC"),  # 13:00 EDT on Aug 8: exactly public
            pd.Timestamp("2019-08-09 17:00", tz="UTC"),  # same-day session: never used
        ],
        index=[date(2019, 8, 6), date(2019, 8, 7), date(2019, 8, 8)],
    )
    assert M.strip_session_for(date(2019, 8, 8), avail) == date(2019, 8, 7)
    late = avail.copy()
    late.iloc[1] = pd.Timestamp("2019-08-08 17:01", tz="UTC")
    assert M.strip_session_for(date(2019, 8, 8), late) == date(2019, 8, 6)


def test_forward_ignores_fixings_on_or_after_the_session() -> None:
    """Perturbing SOFR fixings dated on or after the strip session changes nothing."""
    sr3, sr1 = _strip()
    session, start = date(2019, 1, 11), date(2019, 1, 14)
    realized = pd.Series({date(2019, 1, 1) + timedelta(days=i): 2.38 for i in range(31)})
    base = M.daily_forward_rates(
        start=start, n_days=60, session=session, sr3=sr3, sr1=sr1, realized=realized
    )
    shocked = realized.copy()
    shocked.loc[[d for d in shocked.index if d >= session]] = 9.0
    again = M.daily_forward_rates(
        start=start, n_days=60, session=session, sr3=sr3, sr1=sr1, realized=shocked
    )
    assert np.array_equal(base, again, equal_nan=True)


def test_rolling_z_at_t_uses_no_later_spread() -> None:
    """Z and mean on day t are unchanged when every later spread is perturbed."""
    rng = np.random.default_rng(20261208)
    idx = pd.Index([date(2019, 1, 1) + timedelta(days=i) for i in range(120)])
    spread = pd.DataFrame({"X": rng.normal(size=120)}, index=idx)
    z, mean = M.rolling_z(spread)
    t = 80
    shocked = spread.copy()
    shocked.iloc[t + 1 :] = 1e6
    z2, mean2 = M.rolling_z(shocked)
    assert np.array_equal(z.iloc[: t + 1].to_numpy(), z2.iloc[: t + 1].to_numpy(), equal_nan=True)
    assert mean.iloc[t, 0] == pytest.approx(mean2.iloc[t, 0])
    assert np.isnan(z.iloc[58, 0])  # fewer than 60 observations
    window = spread.iloc[t - 59 : t + 1, 0]
    assert z.iloc[t, 0] == pytest.approx((spread.iloc[t, 0] - window.mean()) / window.std(ddof=1))


def test_exit_resolution_follows_the_spike_rule() -> None:
    """Scheduled if usable; else first usable of the next three; else the third (forced)."""
    usable = np.array([True] * 10)
    early = np.zeros(10, dtype=bool)
    assert M.resolve_exit(3, usable, early, 9) == 3
    usable[3:5] = False
    assert M.resolve_exit(3, usable, early, 9) == 5
    usable[3:8] = False
    assert M.resolve_exit(3, usable, early, 9) == 6
    early[3] = True  # early close moves the exit first, then three spike steps
    assert M.resolve_exit(3, usable, early, 9) == 7
    assert M.resolve_exit(3, usable, early, 5) == 5  # never past the limit


def test_book_track_rule() -> None:
    """Fails only on t, t >= 1.0, other gates passed and |corr| < 0.3."""
    gates = {"t_ge_2": False, "regime": True, "gross_ge_3x_cost": True}
    assert M.book_track(gates, 1.2, 0.1)
    assert not M.book_track(gates, 0.9, 0.1)
    assert not M.book_track(gates, 1.2, -0.35)
    assert not M.book_track({**gates, "regime": False}, 1.2, 0.1)
    assert math.isfinite(M.DV01_USD)
