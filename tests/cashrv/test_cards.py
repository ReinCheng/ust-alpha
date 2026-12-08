from datetime import date

import numpy as np
import pandas as pd

from ustalpha.cashrv import cards
from ustalpha.cashrv.curve import NSS, SurveyFits
from ustalpha.cashrv.pnl import Market, OrderCosts, settle_days
from ustalpha.cashrv.windows import ny_clock
from ustalpha.eval.lookahead import assert_causal


def test_residual_pick_lock_and_one_session_delay():
    sessions = tuple(pd.bdate_range("2019-01-02", periods=25).date)
    market = Market(
        sample="development",
        sessions=sessions,
        cash_marks={},
        futures_marks={},
        funding=pd.Series(0.0, index=pd.Index(sessions)),
        costs=OrderCosts(cash_bp={}, futures_bp={}),
    )
    panel = pd.DataFrame(
        {
            "date": [sessions[i] for i in (0, 0, 3, 3, 10, 11, 15)],
            "cusip": ["Z", "A", "A", "B", "A", "A", "X"],
            "root": "ZF",
            "s": [2.25, 2.25, 3.0, 2.75, 2.5, 2.25, 2.5],
        }
    )
    variant = cards.C1[0]
    picks = cards.residual_picks(panel, variant)
    normal = cards.plan_variant(picks, market, variant)
    delayed = cards.plan_variant(picks, market, variant, delay=1)
    assert [(o.cusip, o.entry, o.exit) for o in normal.orders] == [
        ("A", sessions[0], sessions[10]),
        ("A", sessions[11], sessions[21]),
    ]
    assert [(o.cusip, o.entry, o.exit) for o in delayed.orders] == [
        ("A", sessions[1], sessions[11]),
        ("A", sessions[12], sessions[22]),
    ]
    assert normal.locked == delayed.locked == 2
    assert normal.outside == delayed.outside == 1


def test_expected_carry_uses_month_start_and_is_causal():
    days = tuple(pd.bdate_range("2019-01-02", periods=90).date)
    rate_stream = pd.DataFrame({"rate_pct": 1.5}, index=ny_clock(days, 13))
    fit = NSS(tau1=2.0, tau2=8.0, beta_pct=np.array([3.0, 0.0, 0.0, 0.0]))

    def expected_carry(stream):
        sessions = tuple(stream.index.tz_convert("America/New_York").date)
        panel = pd.DataFrame(
            {
                "date": sessions,
                "cusip": "TEST",
                "decision_at": stream.index,
                "buy_px": 100.0,
                "yield_pct": 3.0,
                "coupon_pct": 4.0,
                "maturity": pd.Timestamp("2024-01-31"),
                "maturity_years": 5.0,
                "settle": pd.DatetimeIndex(settle_days(sessions)).date,
                "root": "ZF",
                "residual_bp": 0.0,
            }
        )
        rates = stream.assign(rate_type="SOFR", available_at=stream.index)
        fit_by_day = SurveyFits(panel=panel, fits=dict.fromkeys(sessions, fit))
        return cards.carry_scores(fit_by_day, rates, sessions).set_index("decision_at")["carry_bp"]

    assert_causal(expected_carry, rate_stream)
    result = expected_carry(rate_stream)
    assert result.index[0] == ny_clock([date(2019, 1, 2)], 13)[0]
    assert len(result) == 5
    assert result.gt(0).all()


def test_holm_counts_registered_family_and_skips_undefined_rows():
    variants = cards.C1[:3]
    verdicts = [
        cards.Verdict(variant=rule, metrics=(), gates={}, years={}, p_value=p)
        for rule, p in zip(variants, (0.01, 0.02, np.nan), strict=True)
    ]
    assert cards.holm(verdicts) == {
        variants[0].candidate_id: 0.03,
        variants[1].candidate_id: 0.04,
    }
    assert (
        cards.trial_rows(
            variants[0].candidate_id,
            [cards.Metric(name="undefined", value=np.nan, unit="bp", n_obs=0)],
            code="test",
        )
        == []
    )
