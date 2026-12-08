from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.screen import marks as mk
from ustalpha.screen.windows import HoldoutSealedError

HAVE_DATA = (DATA_DIR / "panels" / "rates_1m").is_dir()
needs_data = pytest.mark.skipif(not HAVE_DATA, reason="local data tree absent")


def _front(days, ids, px):
    return pd.DataFrame(
        {
            "session_date": days,
            "instrument_id": ids,
            "symbol": [f"C{i}" for i in ids],
            "mark_px": px,
        }
    )


def test_roll_uses_the_new_contract_on_both_ends():
    days = [date(2015, 3, d) for d in (2, 3, 4, 5)]
    front = _front(days, [1, 1, 2, 2], [100.0, 101.0, 90.0, 91.0])
    # contract 2's own mark on the roll session (day 1) is 89.5
    other = pd.Series([89.5], index=pd.MultiIndex.from_tuples([(days[1], 2)]))
    out = mk.held_contract_returns(front, other)
    assert out["roll_out"].tolist() == [False, True, False, False]
    assert out["next_symbol"].iloc[1] == "C2"
    assert out["prev_px"].tolist()[1:] == [100.0, 89.5, 90.0]
    gain = out["mark_px"] - out["prev_px"]
    assert gain.tolist()[1:] == pytest.approx([1.0, 0.5, 1.0])  # never 90 - 101


def test_roll_without_next_contract_mark_is_a_gap():
    days = [date(2015, 3, d) for d in (2, 3, 4)]
    front = _front(days, [1, 1, 2], [100.0, 101.0, 90.0])
    out = mk.held_contract_returns(
        front, pd.Series(dtype=float, index=pd.MultiIndex.from_tuples([], names=[None, None]))
    )
    assert np.isnan(out["prev_px"].iloc[2])


def _quarterlies():
    rows = []
    days = [date(2015, 3, d) for d in (12, 13, 16, 17)]
    keys = [f"GE|{y}" for y in ("a", "b", "c", "d", "e", "f")]
    for i, d in enumerate(days):
        shift = 1 if d >= date(2015, 3, 16) else 0  # first contract leaves position 1..4 set
        for k, key in enumerate(keys):
            pos = k + 1 - shift
            rows.append(
                {
                    "root": "GE",
                    "trade_date": d,
                    "contract_key": key,
                    "forward_position": pos if pos >= 1 else None,
                    "rate_pct": 1.0 + 0.01 * k + 0.02 * i,
                    "tick_px": 0.005,
                    "available_at": pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=41),
                }
            )
    q = pd.DataFrame(rows)  # the contract that left position 1 still prices (unranked)
    return q.assign(forward_position=q["forward_position"].astype("Int64"))


def test_pack_change_holds_contracts_fixed_and_reforms_partially():
    out = mk.pack_series(_quarterlies(), 1, 4, switch=date(2030, 1, 1))
    # every contract's rate rises 2 bp a session; the pack change is +2 bp even across the shift
    assert out["change_bp"].tolist()[1:] == pytest.approx([2.0, 2.0, 2.0])
    assert out["reform_fraction"].tolist() == [0.0, 0.0, 0.25, 0.0]
    assert out["tick_bp"].tolist() == pytest.approx([0.5] * 4)
    assert (out["long_ret_bp"] == -out["change_bp"]).iloc[1:].all()


def test_pack_switches_root_with_full_reform():
    q = _quarterlies()
    sr3 = q.assign(root="SR3", contract_key=q["contract_key"].str.replace("GE", "SR3"))
    out = mk.pack_series(pd.concat([q, sr3]), 1, 4, switch=date(2015, 3, 13))
    assert out["root"].tolist() == ["GE", "SR3", "SR3", "SR3"]
    assert out["reform_fraction"].tolist()[1] == 1.0
    assert out["change_bp"].iloc[1] == pytest.approx(2.0)  # measured in GE into the switch


def test_pack_rolls_past_a_contract_in_its_last_session():
    q = _quarterlies()
    q = q.assign(
        last_trade_date=[
            date(2015, 3, 16) if k == "GE|a" else date(2016, 1, 1) for k in q["contract_key"]
        ]
    )
    out = mk.pack_series(q, 1, 4, switch=date(2030, 1, 1))
    # re-formed the session before a's last day
    assert out["legs"].tolist()[1] == "GE|b,GE|c,GE|d,GE|e"
    assert out["reform_fraction"].tolist() == [0.0, 0.25, 0.0, 0.0]
    assert out["change_bp"].tolist()[1:] == pytest.approx([2.0, 2.0, 2.0])


def test_stir_order_cost_is_half_tick_plus_fee():
    assert mk.stir_order_cost_bp(0.5) == pytest.approx(0.3)


def test_readers_guard_the_windows():
    with pytest.raises(HoldoutSealedError):
        mk.treasury_marks(["ZN"], end="2023-01-03", sample="validation")
    with pytest.raises(ValueError, match="development reads end"):
        mk.settlement_marks(["ES"], end="2019-01-02", sample="development")
    with pytest.raises(ValueError, match="sample"):
        mk.stir_pack_marks(sample="holdout")


@needs_data
def test_treasury_marks_never_span_two_contracts():
    m = mk.treasury_marks(["ZN", "ZB"], sample="development")
    assert m["session_date"].max() <= date(2018, 12, 31)
    for _, group in m.groupby("root"):
        g = group.reset_index(drop=True)
        held_prev = np.where(
            g["roll_out"].shift(1, fill_value=False),
            g["next_symbol"].shift(1),
            g["symbol"].shift(1),
        )
        assert (g["symbol"].iloc[1:].to_numpy() == held_prev[1:]).all()
        assert g["roll_out"].sum() >= 30
        assert g["long_ret_bp"].iloc[1:].notna().mean() > 0.99
    ny = pd.DatetimeIndex(m["available_at"]).tz_convert("America/New_York")
    assert ((ny.hour == 14) | ((ny.hour == 15) & (ny.minute == 0))).all()


@needs_data
def test_settlement_returns_stay_in_one_contract():
    s = mk.settlement_marks(["ES", "CL"], sample="development")
    assert s["trade_date"].max() <= date(2018, 12, 31)
    assert (s["prev_trade_date"] < s["trade_date"]).all()
    assert s["log_ret"].abs().max() < 0.35  # no roll jump (CL calendar spreads are small)
    assert (pd.DatetimeIndex(s["available_at"]).date >= s["trade_date"]).all()
