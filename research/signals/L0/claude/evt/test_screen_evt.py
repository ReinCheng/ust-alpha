"""Synthetic known-answer and causality tests of the L0 batch-9 screen (AUC-3, REL-1).

Run: `uv run --locked pytest research/signals/L0/claude/evt/test_screen_evt.py`.

Synthetic bars are stamped at their New York start minute (converted to UTC) so every close,
reaction and fill is known by hand.
"""

import importlib.util
import math
import sys
from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_evt.py")
    spec = importlib.util.spec_from_file_location("l0b9_claude_screen_evt", path)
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
    """Prepared front bars from {session: {"HH:MM" bar start: close}}."""
    rows = []
    for d, by_time in prices.items():
        for t, px in by_time.items():
            rows.append({"ts": pd.Timestamp(f"{d.isoformat()} {t}", tz=NY).tz_convert("UTC"),
                         "session_date": d, "instrument_id": np.uint32((inst or {}).get(d, 1)),
                         "close": px, "is_front": True})  # fmt: skip
    out: pd.DataFrame = S.prepare(pd.DataFrame(rows))
    return out


def _with_noise_after(bars: pd.DataFrame, after: str, d: date) -> pd.DataFrame:
    """Append wild bars starting after ``after`` on session ``d`` (must change nothing)."""
    extra = _bars({d: {f"{h:02d}:{m:02d}": 999.0 + m for h in range(9, 17) for m in (0, 17, 56)
                       if S.hm(f"{h:02d}:{m:02d}") > S.hm(after)}})  # fmt: skip
    out: pd.DataFrame = pd.concat([bars, extra], ignore_index=True)
    return out.sort_values("ts", kind="stable").reset_index(drop=True)


# ---------------------------------------------------------------------------------------------
# Clock: fills at the stated close, nothing after the exit
# ---------------------------------------------------------------------------------------------


def test_fill_at_the_stated_close_and_fallback_never_before_the_signal() -> None:
    """The 13:05 close is the bar starting 13:05; a gap falls back only to 13:03-13:04."""
    d1, d2, d3 = date(2015, 3, 2), date(2015, 3, 3), date(2015, 3, 4)
    bars = _bars({d1: {"13:04": 1.0, "13:05": 2.0, "13:06": 3.0},
                  d2: {"13:03": 4.0, "13:06": 5.0},
                  d3: {"13:02": 6.0, "13:06": 7.0}})  # fmt: skip
    c = S.close_at(bars, S.AUC_ENTRY)
    assert c.loc[d1, "price"] == 2.0
    assert c.loc[d2, "price"] == 4.0
    assert d3 not in c.index  # 13:02 is before the release is known: no fill
    rel = S.close_at(_bars({d1: {"08:34": 1.0, "08:36": 2.0}}), S.REL_ENTRY)
    assert rel.empty  # 08:35 entry has no fallback into the reaction window


def test_new_york_clock_follows_daylight_saving() -> None:
    """13:05 New York is 18:05 UTC in winter and 17:05 UTC in summer."""
    bars = _bars({date(2015, 1, 6): {"13:05": 1.0}, date(2015, 7, 7): {"13:05": 2.0}})
    assert set(bars["minute"]) == {S.hm("13:05")}
    assert sorted(bars["ts"].dt.hour) == [17, 18]


def test_leg_return_known_answer_and_contract_change() -> None:
    """13:05-to-14:55 return; NaN across a contract change."""
    d1, d2 = date(2015, 3, 2), date(2015, 3, 3)
    bars = _bars({d1: {"13:05": 100.0, "14:55": 101.0}, d2: {"13:05": 100.0}})
    other = _bars({d2: {"14:55": 101.0}}, inst={d2: 2})
    both = pd.concat([bars, other], ignore_index=True).sort_values("ts").reset_index(drop=True)
    r = S.leg_return(both, S.AUC_ENTRY, S.AUC_EXIT, [d1, d2])
    assert r[d1] == pytest.approx(0.01)
    assert math.isnan(r[d2])


def test_nothing_after_the_exit_is_read() -> None:
    """Bars after 14:55 (AUC-3) and 09:55 (REL-1) change no return."""
    d = date(2015, 3, 2)
    auc = _bars({d: {"12:59": 100.0, "13:02": 100.5, "13:05": 100.25, "14:55": 99.0}})
    days = [d]
    r0 = S.leg_return(auc, S.AUC_ENTRY, S.AUC_EXIT, days)
    r1 = S.leg_return(_with_noise_after(auc, "14:55", d), S.AUC_ENTRY, S.AUC_EXIT, days)
    pd.testing.assert_series_equal(r0, r1)
    rel = {root: _bars({d: {"08:29": 100.0, "08:34": 100.5, "08:35": 100.5, "09:55": 101.0}})
           for root in S.REL_ROOTS}  # fmt: skip
    t0 = S.release_table(days, rel)
    noisy = {k: _with_noise_after(v, "09:55", d) for k, v in rel.items()}
    t1 = S.release_table(days, noisy)
    pd.testing.assert_frame_equal(t0, t1)
    assert t0.loc[d, "trade_ZN"] == pytest.approx(101.0 / 100.5 - 1.0)


# ---------------------------------------------------------------------------------------------
# AUC-3: dealer share surprise
# ---------------------------------------------------------------------------------------------


def _auctions(term_d: list[tuple[str, str, float]], **extra: str) -> pd.DataFrame:
    """Calendar rows (date, original term, dealer share) with SOMA 10 of 110 accepted."""
    rows = []
    for d, term, share in term_d:
        row = {"auction_date": d, "original_security_term": term,
               "inflation_index_security": "No", "floating_rate": "No",
               "closing_time_comp": "01:00 PM", "total_accepted": 110.0,
               "soma_accepted": 10.0, "primary_dealer_accepted": 100.0 * share}  # fmt: skip
        rows.append(row | extra)
    return pd.DataFrame(rows)


def test_dealer_share_and_surprise_known_answer() -> None:
    """D excludes SOMA; S is D minus the mean of the previous six of the same term."""
    shares = [0.40, 0.50, 0.30, 0.60, 0.20, 0.40, 0.55]
    cal = _auctions([(f"2015-0{i + 1}-10", "10-Year", s) for i, s in enumerate(shares)])
    tab = S.auction_table(cal)
    assert tab["d_share"].to_numpy() == pytest.approx(shares)
    assert tab["surprise"].iloc[:6].isna().all()  # fewer than six earlier auctions
    assert tab["surprise"].iloc[6] == pytest.approx(0.55 - np.mean(shares[:6]))
    assert tab["root"].iloc[0] == "ZN"


def test_surprise_uses_only_earlier_auctions_of_the_same_term() -> None:
    """Changing a later auction or another term's auction leaves an earlier S unchanged."""
    base = [(f"2015-{m:02d}-10", "5-Year", 0.3 + 0.01 * m) for m in range(1, 10)]
    tab0 = S.auction_table(_auctions(base))
    later = [*base[:8], (base[8][0], "5-Year", 0.99)]
    tab1 = S.auction_table(_auctions(later))
    assert tab1["surprise"].iloc[7] == pytest.approx(tab0["surprise"].iloc[7])
    assert tab1["surprise"].iloc[8] != pytest.approx(tab0["surprise"].iloc[8])
    mixed = S.auction_table(_auctions([*base, ("2015-08-11", "2-Year", 0.9)]))
    five = mixed.loc[mixed["term"] == "5-Year"].reset_index(drop=True)
    assert five["surprise"].to_numpy() == pytest.approx(tab0["surprise"].to_numpy(), nan_ok=True)


def test_auction_filter_drops_tips_frn_and_non_1pm_rows() -> None:
    """Only nominal, fixed-rate, 1 PM rows enter the table (and its history)."""
    good = _auctions([("2015-01-10", "10-Year", 0.4)])
    tips = _auctions([("2015-01-11", "10-Year", 0.9)], inflation_index_security="Yes")
    frn = _auctions([("2015-01-12", "2-Year", 0.9)], floating_rate="Yes")
    early = _auctions([("2015-01-13", "3-Year", 0.9)], closing_time_comp="11:30 AM")
    tab = S.auction_table(pd.concat([good, tips, frn, early], ignore_index=True))
    assert tab["auction_date"].tolist() == [date(2015, 1, 10)]


def test_s2_gate_uses_previous_24_eligible_auctions_only() -> None:
    """|S| must beat the median of the 24 strictly earlier eligible |S|; else no event."""
    n = 30
    dates = [date(2014, 1, 1) + timedelta(days=7 * i) for i in range(n)]
    s = np.r_[np.arange(1, 25) / 100.0, [0.125, 0.13, -0.5, 0.01, 0.2, 0.2]]
    elig = pd.DataFrame({"auction_date": dates, "surprise": s})
    gate = S.s2_gate(elig)
    assert not gate[:24].any()  # short history
    assert gate[24:27].tolist() == [False, True, True]  # 0.125 = median; 0.13 > 0.1275; |-0.5|
    assert S.s2_has_history(elig).tolist() == [False] * 24 + [True] * 6


def test_s2_gate_strictly_above_median() -> None:
    """Equal to the median is not above it; a same-date auction is not 'previous'."""
    dates = [date(2014, 1, 1) + timedelta(days=i) for i in range(24)]
    prior = np.arange(1, 25) / 100.0  # median 0.125
    elig = pd.DataFrame(
        {"auction_date": [*dates, date(2014, 3, 1), date(2014, 3, 1)],
         "surprise": [*prior, 0.125, 0.126]}
    )  # fmt: skip
    gate = S.s2_gate(elig)
    assert gate.tolist()[-2:] == [False, True]


def test_auction_arm_sides() -> None:
    """H1 shorts after a positive surprise; S1 follows the 12:59-13:02 reaction."""
    trades = pd.DataFrame(
        {"auction_date": [date(2015, 1, 5), date(2015, 1, 6), date(2015, 1, 7)],
         "root": ["ZN", "ZT", "ZN"], "surprise": [0.05, -0.02, 0.01],
         "trade_ret": [0.001, 0.001, np.nan], "react_ret": [0.002, 0.0, -0.001]}
    )  # fmt: skip
    ev, counts = S.auction_arm(trades, "H1")
    assert ev["side"].tolist() == [-1.0, 1.0]
    assert ev["gross_bp"].to_numpy() == pytest.approx([-10.0 / 6.3, 10.0 / 1.9])
    assert counts["dropped_missing_fill_close"] == 1
    ev1, c1 = S.auction_arm(trades, "S1")
    assert ev1["side"].tolist() == [1.0]
    assert c1["dropped_zero_reaction"] == 1


def test_auction_exclusions() -> None:
    """Early close, FOMC and roll days of the traded root are removed and counted."""
    shares = [0.4] * 6 + [0.5, 0.6, 0.3, 0.7]
    cal = _auctions([(f"2015-{m:02d}-10", "7-Year", s) for m, s in enumerate(shares, 1)])
    tab = S.auction_table(cal)
    excl = {"early_close": {date(2015, 7, 10)}, "fomc_statement": {date(2015, 8, 10)}}
    rolls = {r: set() for r in S.ROOTS} | {"ZN": {date(2015, 9, 10)}, "ZF": {date(2015, 10, 10)}}
    elig, counts = S.auction_eligible(tab, excl, rolls)
    assert elig["auction_date"].tolist() == [date(2015, 10, 10)]
    assert counts["excluded_early_close"] == 1
    assert counts["excluded_fomc_statement"] == 1
    assert counts["excluded_roll_day"] == 1
    assert counts["skipped_short_history"] == 6


def test_calendar_sets() -> None:
    """Early close from sessions.parquet; roll days by root; FOMC statement rows only."""
    last = pd.to_datetime(["2015-11-26 16:59", "2015-11-27 13:14"])
    sess = pd.DataFrame(
        {"session_date": [date(2015, 11, 26), date(2015, 11, 27)], "last_bar_ny": last}
    )
    assert S.early_close_sessions(sess) == {date(2015, 11, 27)}
    sd = pd.to_datetime(["2015-03-02"] * 2 + ["2015-03-03"])
    rolls = pd.DataFrame(
        {"root": ["ZN", "ZF", "ZT"], "rolled": [True, False, True], "session_date": sd}
    )
    assert S.roll_days(rolls, ("ZN", "ZF")) == {date(2015, 3, 2)}
    fomc = pd.DataFrame({"date": ["2015-03-18", "2015-04-08", "2015-05-01"],
                         "kind": ["statement", "minutes", "unscheduled_statement"]})  # fmt: skip
    assert S.fomc_statement_days(fomc) == {date(2015, 3, 18), date(2015, 5, 1)}


# ---------------------------------------------------------------------------------------------
# REL-1: agreement rule and arms
# ---------------------------------------------------------------------------------------------


def test_agreement_rule() -> None:
    """All four nonzero and one sign agree; an opposite sign with ZN nonzero disagrees."""
    r = pd.DataFrame(
        {"ZT": [1.0, -1.0, 0.0, 1.0, 0.0, np.nan, -1.0],
         "ZF": [1.0, -1.0, 1.0, -1.0, 1.0, 1.0, 1.0],
         "ZN": [1.0, -1.0, 1.0, 1.0, 0.0, 1.0, 1.0],
         "ZB": [1.0, -1.0, 1.0, 1.0, -1.0, 1.0, 1.0]}
    )  # fmt: skip
    assert S.classify(r).tolist() == ["agree", "agree", "neither", "disagree", "neither",
                                      "missing", "disagree"]  # fmt: skip


def test_release_arms_direction_and_instrument() -> None:
    """H1 follows ZN's reaction in ZN; S1 fades it on disagreement days; S2 trades ZF."""
    d1, d2 = date(2015, 2, 6), date(2015, 3, 6)
    tab = pd.DataFrame(
        {"ZT": [0.001, -0.001], "ZF": [0.001, 0.001], "ZN": [0.001, 0.001],
         "ZB": [0.001, 0.001], "cls": ["agree", "disagree"],
         "trade_ZN": [0.0063, 0.0063], "trade_ZF": [-0.0045, 0.0]},
        index=pd.Index([d1, d2], name="session_date"),
    )  # fmt: skip
    h1, _ = S.release_arm(tab, "H1")
    assert h1["gross_bp"].to_numpy() == pytest.approx([10.0])
    s1, _ = S.release_arm(tab, "S1")
    assert s1["session_date"].tolist() == [d2]
    assert s1["gross_bp"].to_numpy() == pytest.approx([-10.0])
    s2, _ = S.release_arm(tab, "S2")
    assert s2["gross_bp"].to_numpy() == pytest.approx([-10.0])
    assert s2["root"].tolist() == ["ZF"]


def test_release_days_are_unique_development_dates() -> None:
    """Two releases on one date count once; dates after 2018 are never used."""
    bls = pd.DataFrame({"date": ["2015-01-16", "2015-01-16", "2019-01-11", "2010-01-08"],
                        "time_et": ["08:30"] * 4})  # fmt: skip
    assert S.release_days(bls) == [date(2015, 1, 16)]


# ---------------------------------------------------------------------------------------------
# Statistics and rules
# ---------------------------------------------------------------------------------------------


def test_arm_stats_known_answer() -> None:
    """Net, sub-periods, best-five removal and the 80%-power MDE match hand values."""
    dates = [date(2011, 1, 3), date(2012, 1, 3), date(2014, 1, 3), date(2015, 1, 3),
             date(2017, 1, 3), date(2018, 1, 3), date(2018, 6, 1)]  # fmt: skip
    g = np.array([1.0, 2.0, -1.0, 3.0, 0.5, 4.0, 2.5])
    ev = pd.DataFrame({"session_date": dates, "gross_bp": g})
    rt = np.full(len(g), 0.5)
    st = S.arm_stats(ev, rt, 7.0)
    net = g - 0.5
    assert st["mean_net_bp"] == pytest.approx(net.mean())
    assert st["events_per_year"] == pytest.approx(1.0)
    assert st["subperiods"]["2010-12"]["n"] == 2
    assert st["subperiods"]["2013-15"]["mean_net_bp"] == pytest.approx(0.5)
    sd = net.std(ddof=1)
    assert st["mde_dev_bp"] == pytest.approx(2.8016 * sd / math.sqrt(7), rel=1e-4)
    assert st["mde_4y_bp"] == pytest.approx(2.8016 * sd / 2.0, rel=1e-4)
    assert st["best5_removed_mean_net_bp"] == pytest.approx(np.sort(net)[:2].mean())
    assert st["largest_event_share_net"] == pytest.approx(3.5 / net.sum())
    assert st["hit_rate_net"] == pytest.approx(5 / 7)
    rl = S.rules(st)
    assert rl["same_sign_2_of_3"]
    assert rl["gross_ge_3x_round_trip"]  # mean gross 1.71 >= 3 x 0.5


def test_nw_t_detects_a_positive_mean() -> None:
    """Sanity: the shared Newey-West helper is finite and has the sign of the mean."""
    x = np.random.default_rng(1).standard_normal(500) + 0.2
    assert S.nw_t(x, 5) > 2.0
