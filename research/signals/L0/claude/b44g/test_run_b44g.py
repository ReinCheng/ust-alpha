"""Known-answer tests of the CLOCKWF-2 screen G (``run_b44g.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b44g -q``. Synthetic data only, except the
last test, which reads the written ``results.json`` seal record. The tests fix: the added clocks'
dates come from rules or schedule columns known before entry; every pre-event window ends before
the event (including the 15:30 COT release); any test year after 2024 is refused before anything is
read; the lists are the only change (the placebo and selection match the frozen machine).
"""

import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


G = _load(HERE / "run_b44g.py", "run_b44g_g")
FROZEN = _load(HERE.parent / "b42_recon" / "clockwf1_frozen.py", "clockwf1_frozen_for_b44g")
SLOTS = G.Slots((510, 690, 840, 930))


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> object:
    return G.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))


# ------------------------------------------------------------------ added clocks


def test_claims_dates_rule_and_prefix() -> None:
    """Thursdays, Wednesday before a Thursday federal holiday; built from dates alone."""
    days = G.claims_dates(date(2010, 1, 1), date(2024, 12, 31))
    assert all(d.weekday() in {2, 3} for d in days)
    wed = [d for d in days if d.weekday() == 2]
    assert date(2014, 11, 26) in wed  # Thanksgiving week
    assert date(2014, 12, 24) in wed  # Christmas on a Thursday
    assert date(2019, 7, 3) in wed  # Independence Day on a Thursday
    assert date(2021, 11, 10) in wed  # Veterans Day on a Thursday
    assert len(wed) < 3 * 15  # about two a year
    # no information from later dates: an earlier end gives a prefix of the same list
    short = G.claims_dates(date(2010, 1, 1), date(2016, 6, 30))
    assert short == [d for d in days if d <= date(2016, 6, 30)]


def test_blackout_starts_before_the_meeting() -> None:
    """Second Saturday before the first day; one- and two-day labels."""
    first = G.meeting_first_day(date(2024, 1, 31), "January 30-31 Meeting - 2024")
    assert first == date(2024, 1, 30)
    assert G.meeting_first_day(date(2010, 3, 16), "March 16 Meeting - 2010") == date(2010, 3, 16)
    assert G.meeting_first_day(date(2017, 11, 1), "Oct/Nov 31-1 Meeting - 2017") == date(
        2017, 10, 31
    )
    sat = G.blackout_saturday(first)
    assert sat == date(2024, 1, 20)
    assert sat.weekday() == 5
    for start in (date(2024, 1, 30), date(2024, 12, 17), date(2010, 3, 16)):
        s = G.blackout_saturday(start)
        assert s.weekday() == 5
        assert 8 <= (start - s).days <= 14
    # the event session (first session after the Saturday) precedes the meeting
    cal = _cal()
    clocks, _ = G.build_clocks(
        cal, {}, SLOTS, blackout=[date(2012, 1, 14)], names=("fomc_blackout",)
    )
    assert cal.days[int(clocks["fomc_blackout"].d[0])] == date(2012, 1, 16)


def test_fnd_and_cot_dates_by_rule() -> None:
    """FND = last business day before the delivery month; COT release follows its as-of date."""
    fnd = G.fnd_dates(2012, date(2014, 12, 31))
    assert all(d.month in {2, 5, 8, 11} for d in fnd)
    assert date(2013, 2, 28) in fnd
    assert fnd == [d for d in G.fnd_dates(2012, date(2020, 1, 1)) if d <= date(2014, 12, 31)]
    asof = [date(2019, 7, 2), date(2019, 11, 26), date(2014, 4, 15), date(2013, 10, 8)]
    rel, est = G.cot_releases(asof, date(2024, 12, 31))
    assert est == 1  # the 2013 shutdown backlog has no published per-report date: dropped
    assert date(2019, 7, 8) in rel  # holiday week: the next business day after the Friday
    assert date(2019, 12, 2) in rel  # Thanksgiving week
    assert date(2014, 4, 18) in rel  # an ordinary Friday
    for a in asof[:3]:
        assert min(r - a for r in rel if r >= a) >= timedelta(days=3)


def test_bill_events_use_schedule_columns_only() -> None:
    """Bills: auction date and close time only; 6-week = 42-day CMB; other CMBs left out."""
    a = pd.DataFrame(
        {
            "auction_date": [
                date(2021, 3, 2),
                date(2021, 3, 4),
                date(2021, 3, 4),
                date(2021, 3, 9),
                date(2023, 3, 7),
            ],
            "security_type": ["bill"] * 5,
            "security_term": ["42-Day", "4-Week", "8-Week", "17-Week", "10-Day"],
            "cash_management_bill": [True, False, False, False, True],
            "close_time_et": ["11:30", "11:30", None, "11:30", "11:30"],
        }
    )
    days, mins = G.bill_events(a, G.BILL_CLOCKS["bill_short"])
    assert days == [date(2021, 3, 2), date(2021, 3, 4), date(2021, 3, 4)]
    assert mins == [690, 690, 690]  # a missing close is 11:30
    noisy = a.assign(high_yield_pct=np.nan, offering_amt_usd=1e12)
    assert G.bill_events(noisy, G.BILL_CLOCKS["bill_short"]) == (days, mins)
    assert G.bill_events(a, G.BILL_CLOCKS["bill_52"]) == ([], [])


# ------------------------------------------------------------------ windows


def test_windows_end_before_events() -> None:
    """W0/W1 end before the event, W2 a minute before; W3 after; W4/W5 start at mark D or later."""
    cal = _cal()
    d = np.arange(10, cal.n - 8, 7, dtype=np.int64)
    for minute in (510, 690, 840):
        clock = G.Clock(name="x", d=d, slot=np.full(len(d), SLOTS.index[minute], dtype=np.int64))
        event_t = d * G.DAY + minute
        sp = {w: G.spans(clock, w, cal.n, SLOTS) for w in G.WINDOWS}
        assert (sp["W0"].exit_t < event_t).all()
        assert (sp["W0"].entry_t == (d - 5) * G.DAY + G.MARK_MIN).all()
        assert (sp["W0"].exit_t == (d - 3) * G.DAY + G.MARK_MIN).all()
        assert (sp["W1"].exit_t < event_t).all()
        assert (sp["W2"].exit_t == event_t - 1).all()
        assert (sp["W3"].entry_t == event_t + 1).all()
        assert (sp["W4"].entry_t == d * G.DAY + G.MARK_MIN).all()
        assert (sp["W5"].entry_t == (d + 2) * G.DAY + G.MARK_MIN).all()
        assert (sp["W5"].exit_t == (d + 5) * G.DAY + G.MARK_MIN).all()
    # COT: released 15:30, after the 15:00 mark: no W3, W2 ends 15:29 on D
    cot = G.Clock(name="cot", d=d, slot=np.full(len(d), SLOTS.index[930], dtype=np.int64))
    assert G.spans(cot, "W3", cal.n, SLOTS) is None
    w2 = G.spans(cot, "W2", cal.n, SLOTS)
    assert (w2.exit_t == d * G.DAY + 929).all()
    assert (G.spans(cot, "W1", cal.n, SLOTS).exit_t < d * G.DAY + 930).all()
    # untimed clocks: W2 ends at mark D, no W3
    untimed = G.Clock(name="fnd", d=d, slot=np.full(len(d), -1, dtype=np.int64))
    assert G.spans(untimed, "W3", cal.n, SLOTS) is None
    assert (G.spans(untimed, "W2", cal.n, SLOTS).exit_t == d * G.DAY + G.MARK_MIN).all()
    # windows near the data edge are flagged outside the data
    edge = G.Clock(name="e", d=np.array([2, cal.n - 2], dtype=np.int64), slot=np.array([-1, -1]))
    assert not G.spans(edge, "W0", cal.n, SLOTS).ok[0]
    assert not G.spans(edge, "W5", cal.n, SLOTS).ok[1]


# ------------------------------------------------------------------ seal


def test_refuses_years_after_2024() -> None:
    """Any test year after 2024 is refused before any read; no post-pass flag exists."""
    G.LOADED.clear()
    with pytest.raises(ValueError, match="sealed"):
        G.make_config((2024, 2025))
    with pytest.raises(ValueError, match="sealed"):
        G.main(["--test-years", "2025-2026", "--placebo", "0"])
    assert not G.LOADED  # refused before any input was read
    with pytest.raises(SystemExit):
        G.main(["--post-pass-read"])
    cfg = G.make_config(None)
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == date(2024, 12, 31)
    with pytest.raises(ValueError, match="three training years"):
        G.make_config((2012,))
    with pytest.raises(G.SealError):
        G.guard("x", [date(2024, 12, 31), date(2025, 1, 2)], date(2024, 12, 31))


# ------------------------------------------------------------------ only the lists change


def test_lists_and_instruments() -> None:
    """V2 = V1 lists + additions; flies are DV01 1:-2:1 with one unit of absolute DV01."""
    v1, v2 = G.LISTS_V1, G.LISTS_V2
    assert v1.clocks == FROZEN.CLOCKS
    assert v1.windows == FROZEN.WINDOWS
    assert v1.instruments == tuple(FROZEN.INSTRUMENTS)
    assert set(v1.clocks) - set(v2.clocks) == {"fomc_statement", "auc_tips"}
    assert len(v2.clocks) == 33
    assert set(v1.windows) < set(v2.windows)
    assert set(v1.instruments) < set(v2.instruments)
    assert len(v2.instruments) == 17
    for inst in v2.instruments:
        legs = G.INSTRUMENTS[inst]
        assert sum(abs(f) for _, f in legs) == pytest.approx(1.0)
        if inst in v1.instruments:
            assert legs == FROZEN.INSTRUMENTS[inst]
    assert [f for _, f in G.INSTRUMENTS["ZT/ZF/ZN"]] == [0.25, -0.5, 0.25]
    assert G.is_new_cell("claims", "W1", "ZN")
    assert G.is_new_cell("nfp", "W5", "ZN")
    assert G.is_new_cell("nfp", "W1", "ZN/UB")
    assert not G.is_new_cell("nfp", "W1", "ZN")


def test_placebo_and_selection_match_the_frozen_machine() -> None:
    """Default placebo draws and the walk-forward choice are the frozen ones."""
    cal = _cal()
    fcal = FROZEN.make_calendar(list(cal.days))
    d1 = np.arange(5, cal.n - 5, 9, dtype=np.int64)
    d2 = np.arange(7, cal.n - 5, 13, dtype=np.int64)
    real = {
        "a": G.Clock(name="a", d=d1, slot=np.zeros(len(d1), dtype=np.int64)),
        "b": G.Clock(name="b", d=d2, slot=np.full(len(d2), -1, dtype=np.int64)),
    }
    freal = {k: FROZEN.Clock(name=k, d=c.d, slot=c.slot) for k, c in real.items()}
    mine, sf = G.placebo_clocks(real, cal, np.random.default_rng(5))
    theirs, sf0 = FROZEN.placebo_clocks(freal, fcal, np.random.default_rng(5))
    assert sf == sf0
    for k in real:
        assert (mine[k].d == theirs[k].d).all()
        assert (mine[k].slot == theirs[k].slot).all()
    own, _ = G.placebo_clocks(real, cal, np.random.default_rng(5), own_only=True)
    assert not np.isin(own["a"].d, d1).any()  # sensitivity: avoids its own dates only
    # selection on one synthetic cell: same held cell, sign, t and weight
    sp = G.spans(real["b"], "W4", cal.n, SLOTS)
    fsp = FROZEN.spans(freal["b"], "W4", fcal.n, FROZEN.Slots((510,)))
    rng = np.random.default_rng(0)
    gross = 1.5 + rng.standard_normal(len(d2))
    cost = np.full(len(d2), 0.1)
    mine_h = G.select_year(
        [
            G.Cell(
                clock="b", window="W4", instrument="ZN", sp=sp, gross=gross, cost=cost, valid=sp.ok
            )
        ],
        cal,
        2014,
        "auto",
    )
    their_h = FROZEN.select_year(
        [
            FROZEN.Cell(
                clock="month_end",
                window="W4",
                instrument="ZN",
                sp=fsp,
                gross=gross,
                cost=cost,
                valid=fsp.ok,
            )
        ],
        fcal,
        2014,
        "auto",
    )
    assert len(mine_h) == len(their_h) == 1
    assert mine_h[0].sign == their_h[0].sign
    assert mine_h[0].t == pytest.approx(their_h[0].t)
    assert mine_h[0].weight == pytest.approx(their_h[0].weight)
    assert (mine_h[0].test == their_h[0].test).all()


def test_written_results_stay_before_the_seal() -> None:
    """The written results never loaded a row after 2024-12-31 and reproduce CLOCKWF-1."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results not written yet")
    res = json.loads(path.read_text())
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    assert max(res["config"]["test_years"]) <= 2024
    assert res["clockwf1_rerun"]["primary_lag_auto"]["cells_defined"] == 972
    assert res["clockwf2"]["primary_lag_auto"]["cells_defined"] == 3247
    v1 = res["clockwf1_rerun"]["primary_lag_auto"]["periods"]["full"]["2019-2024"]
    assert v1["sharpe"] == pytest.approx(1.0405, abs=1e-4)  # the frozen machine's number
