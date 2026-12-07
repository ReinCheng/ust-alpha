"""Synthetic tests of the INTRA-2 round-1 pipeline (``intra2.py``); no vendor data is read.

Run: ``uv run --locked pytest research/signals/INTRA-2/claude/test_intra2.py``.
"""

import dataclasses
from datetime import date, timedelta

import intra2 as m
import numpy as np
import pandas as pd
import pytest

ROOTS = (*m.YIELD_ROOTS, *m.XA_ROOTS)


def make_panel(root: str, days: list[date], seed: int, lo: int = 0, hi: int = 16 * 60) -> m.Panel:
    """Random-walk minute bars starting lo..hi-1 (New York minutes) on each day, session = day."""
    rng = np.random.default_rng(seed)
    close_ns, sess = [], []
    for d in days:
        for minute in range(lo, hi):
            close_ns.append(m.ny_ns(d, minute) + m.MIN_NS)
            sess.append(d.toordinal())
    n = len(close_ns)
    px = 100.0 * np.exp(np.cumsum(rng.normal(0.0, 2e-4, n)))
    return m.Panel(
        root=root,
        close_ns=np.asarray(close_ns, dtype=np.int64),
        sess=np.asarray(sess, dtype=np.int64),
        close=px,
        high=px * 1.0001,
        low=px * 0.9999,
        volume=rng.integers(1, 500, n).astype(np.float64),
    )


def weekdays(start: date, n: int) -> list[date]:
    """The first n weekdays from start."""
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def events_frame(rows: list[tuple[date, int, str]]) -> pd.DataFrame:
    """Kept-event frame in the ``apply_drops`` layout."""
    ev = pd.DataFrame(rows, columns=["date", "minute", "type"])
    ev = ev.assign(
        kind=[
            "empsit" if t == "bls" else ("10y" if t == "auction" else "fomc") for t in ev["type"]
        ],
        auc_tenor_y=[10.0 if t == "auction" else 0.0 for t in ev["type"]],
        auc_reopen=0.0,
        fomc_sep=[1.0 if t == "fomc" else 0.0 for t in ev["type"]],
        fomc_pc=0.0,
        n_prior_events=0.0,
        sess=[d.toordinal() for d in ev["date"]],
    )
    return ev.reset_index(drop=True)


# ---------------------------------------------------------------------------------------------


def test_event_clock_hand_made() -> None:
    """Event clock hand made."""
    d = date(2016, 3, 4)  # EST: New York = UTC - 5
    c = m.Clock.of(d, 8 * 60 + 30)
    utc = pd.Timestamp("2016-03-04 13:30", tz="UTC").value
    assert c.e_ns == utc  # close of the 08:29 bar = 08:30
    assert c.decision_ns == utc + 2 * m.MIN_NS  # close of the 08:31 bar = 08:32
    assert c.fill_ns == utc + 3 * m.MIN_NS  # close of the 08:32 bar = 08:33
    assert c.exit_ns[15] == utc + 18 * m.MIN_NS  # close of the 08:47 bar = 08:48
    assert c.exit_ns[30] == utc + 33 * m.MIN_NS  # close of the 09:02 bar = 09:03
    starts = [pd.Timestamp(s, tz="UTC").tz_convert(m.NY).strftime("%H:%M") for s in c.bars_needed]
    assert starts == ["08:29", "08:31", "08:32", "08:47", "09:02"]


def test_targets_and_reaction_on_hand_made_bars() -> None:
    """Targets and reaction on hand made bars."""
    d = date(2016, 3, 4)
    zn = make_panel("ZN", [d], seed=1, lo=8 * 60, hi=10 * 60)
    ev = events_frame([(d, 8 * 60 + 30, "bls")])
    y = m.build_targets(ev, zn, m.DURATION["ZN"])

    def close_of_bar_starting(minute: int) -> float:
        i = int(np.flatnonzero(zn.close_ns == m.ny_ns(d, minute) + m.MIN_NS)[0])
        return float(zn.close[i])

    p_fill, p_exit = close_of_bar_starting(8 * 60 + 32), close_of_bar_starting(9 * 60 + 2)
    want = -(p_exit / p_fill - 1.0) * 1e4 / 6.3
    assert y["y_30"].iloc[0] == pytest.approx(want)
    # a long ZN position earns minus the yield change: price up -> yield down
    assert float(m.yield_bp(np.array([100.0]), np.array([100.1]), 6.3)[0]) < 0


def test_missing_exit_bar_gives_nan_target() -> None:
    """Missing exit bar gives nan target."""
    d = date(2016, 3, 4)
    zn = make_panel("ZN", [d], seed=2, lo=8 * 60, hi=10 * 60)
    gone = zn.close_ns != m.ny_ns(d, 9 * 60 + 2) + m.MIN_NS
    zn2 = dataclasses.replace(
        zn,
        close_ns=zn.close_ns[gone],
        sess=zn.sess[gone],
        close=zn.close[gone],
        high=zn.high[gone],
        low=zn.low[gone],
        volume=zn.volume[gone],
    )
    y = m.build_targets(events_frame([(d, 8 * 60 + 30, "bls")]), zn2, 6.3)
    assert np.isnan(y["y_30"].iloc[0])
    assert np.isfinite(y["y_15"].iloc[0])


def test_overlap_rule() -> None:
    """Overlap rule."""
    mn = m.MIN_NS
    fills = [0, 30 * mn, 29 * mn, 70 * mn, 75 * mn]
    exits = [f + 30 * mn for f in fills]
    alive = [True, True, True, False, True]
    # event 1 fills exactly at event 0's exit (touching: kept); event 2 fills before event 1's
    # exit (skipped); event 3 is dropped for another reason and blocks nothing; event 4 is kept.
    got = m.overlap_skips(fills, exits, alive).tolist()
    assert got == [False, False, True, False, False]


def test_drop_rules_on_synthetic_days() -> None:
    """Drop rules on synthetic days."""
    days = weekdays(date(2017, 3, 6), 4)
    zn = make_panel("ZN", days, seed=3, lo=0, hi=16 * 60)
    # day 2 is a half day: remove bars starting 13:00 or later
    cut = ~((zn.sess == days[2].toordinal()) & (zn.close_ns > m.ny_ns(days[2], 13 * 60)))
    zn = dataclasses.replace(
        zn,
        close_ns=zn.close_ns[cut],
        sess=zn.sess[cut],
        close=zn.close[cut],
        high=zn.high[cut],
        low=zn.low[cut],
        volume=zn.volume[cut],
    )
    half, _ = m.zn_day_flags(zn)
    assert half == {days[2].toordinal()}
    rows = [
        (days[0], 14 * 60 + 27, "fomc"),  # exit bar starts 14:59: kept
        (days[1], 14 * 60 + 28, "fomc"),  # exit bar starts 15:00: dropped
        (days[2], 8 * 60 + 30, "bls"),  # half day
        (days[3], 8 * 60 + 30, "bls"),  # roll day
        (days[3] + timedelta(days=3), 8 * 60 + 30, "bls"),  # no session
    ]
    ev = events_frame(rows).assign(
        event_id=[f"e{k}" for k in range(len(rows))],
    )
    out = m.apply_drops(ev, zn, rolls={days[3].toordinal()}, half=half)
    assert out["drop_reason"].tolist() == [
        "",
        "exit_after_1459",
        "half_day",
        "zn_roll_day",
        "no_zn_session",
    ]
    assert out["kept"].tolist() == [True, False, False, False, False]


def test_causality_corrupting_bars_after_decision_changes_no_input() -> None:
    """Causality corrupting bars after decision changes no input."""
    days = weekdays(date(2016, 1, 4), 30)
    panels = {r: make_panel(r, days, seed=10 + k) for k, r in enumerate(ROOTS)}
    rows: list[tuple[date, int, str]] = []
    for k, d in enumerate(days[22:]):
        rows.append((d, 8 * 60 + 30, "bls"))
        rows.append((d, 13 * 60, "auction"))
        if k % 3 == 0:
            rows.append((d, 14 * 60, "fomc"))
    # earlier events of each type so that vol_rx_rel has history
    rows = [(d, 8 * 60 + 30, "bls") for d in days[:22]] + rows
    rows += [(d, 13 * 60, "auction") for d in days[:22]]
    rows += [(d, 14 * 60, "fomc") for d in days[:22]]
    ev = events_frame(sorted(rows))
    zn_sessions = np.unique(panels["ZN"].sess)
    base = m.build_inputs(ev, panels, zn_sessions)
    assert base.loc[:, ["vol_rx_rel", "rv60_rel", "presett_ZN"]].iloc[-5:].notna().all().all()
    k = len(ev) - 4  # a late event with history
    dec = m.Clock.of(ev["date"].iloc[k], int(ev["minute"].iloc[k])).decision_ns
    rng = np.random.default_rng(99)
    bad: dict[str, m.Panel] = {}
    for r, p in panels.items():
        after = p.close_ns > dec
        noise = 50.0 + 100.0 * rng.random(len(p.close))
        bad[r] = dataclasses.replace(
            p,
            close=np.where(after, noise, p.close),
            high=np.where(after, noise + 1.0, p.high),
            low=np.where(after, noise - 1.0, p.low),
            volume=np.where(after, 1e6 * rng.random(len(p.close)), p.volume),
        )
    corrupt = m.build_inputs(ev, bad, zn_sessions)
    known = [
        i
        for i in range(len(ev))
        if m.Clock.of(ev["date"].iloc[i], int(ev["minute"].iloc[i])).decision_ns <= dec
    ]
    pd.testing.assert_frame_equal(base.iloc[known], corrupt.iloc[known])
    # the corruption did reach the future: the target of event k changes
    y0 = m.build_targets(ev.iloc[[k]], panels["ZN"], 6.3)
    y1 = m.build_targets(ev.iloc[[k]], bad["ZN"], 6.3)
    assert not np.allclose(y0.to_numpy(), y1.to_numpy())


def synthetic_design(seed: int = 5) -> pd.DataFrame:
    """Events 2012-2018 with random inputs and a target that loads on two of them."""
    rng = np.random.default_rng(seed)
    days = [d for d in weekdays(date(2012, 1, 2), 1800) if d.year <= 2018][::5]
    types = rng.choice(np.asarray(m.TYPES, dtype=object), size=len(days), p=[0.4, 0.5, 0.1])
    x = rng.normal(size=(len(days), len(m.INPUTS)))
    y = 0.5 * x[:, 0] - 0.3 * x[:, 3] + rng.normal(size=len(days))
    df = pd.DataFrame(x, columns=list(m.INPUTS))
    return df.assign(date=days, type=types, y_30=y)


def test_walk_forward_fits_only_on_events_before_the_predicted_year() -> None:
    """Walk forward fits only on events before the predicted year."""
    df = synthetic_design()
    pred, fits = m.walk_forward(df, m.INPUTS, "y_30", 0.01)
    for fr in fits:
        assert fr.train_last < date(fr.year, 1, 1)
        assert fr.n_train == sum(d.year < fr.year for d in df["date"])
    # scrambling the targets and inputs of 2016 and later leaves the 2016 forecasts unchanged
    later = np.asarray([d.year >= 2016 for d in df["date"]])
    rng = np.random.default_rng(7)
    df2 = df.copy()
    df2.loc[later, "y_30"] = rng.normal(size=int(later.sum())) * 100.0
    pred2, _ = m.walk_forward(df2, m.INPUTS, "y_30", 0.01, years=(2016,))
    p16 = pred.loc[pred["fit_year"] == 2016, "forecast_bp"]
    pd.testing.assert_series_equal(p16, pred2["forecast_bp"])
    # the forecast recovers the planted signal out of sample
    yy = df.loc[pred.index, "y_30"].to_numpy()
    assert m.spearman(pred["forecast_bp"].to_numpy(), yy) > 0.3


def test_standardiser_winsorises_and_fills_missing() -> None:
    """Standardiser winsorises and fills missing."""
    tr = np.column_stack([np.arange(100.0), np.zeros(100), np.r_[np.full(99, 1.0), np.nan]])
    st = m.Standardiser.fit(tr)
    z = st.transform(np.array([[1e6, 5.0, np.nan]]))
    assert z[0, 0] == pytest.approx((st.hi[0] - st.mean[0]) / st.sd[0])
    assert z[0, 1] == 0.0  # zero-variance input
    assert z[0, 2] == 0.0  # missing


def test_candidate_events_merge_and_tenor() -> None:
    """Candidate events merge and tenor."""
    assert m.tenor_years("9-Year 10-Month") == pytest.approx(9 + 10 / 12)
    assert m.tenor_years("29-Year 11-Month") == pytest.approx(29 + 11 / 12)
    assert m.tenor_years("2-Year") == 2.0
    bls = pd.DataFrame(
        {
            "event": ["cpi", "empsit"],
            "date": ["2016-09-12", "2016-09-13"],
            "time_et": ["08:30", "08:30"],
        }
    )
    auc = pd.DataFrame(
        {
            "auction_date": ["2016-09-12", "2016-09-12", "2016-09-12", "2016-09-13"],
            "security_type": ["Note", "Note", "Note", "Note"],
            "security_term": ["3-Year", "9-Year 11-Month", "10-Year", "5-Year"],
            "closing_time_comp": ["01:00 PM", "01:00 PM", "01:00 PM", "11:30 AM"],
            "reopening": ["No", "Yes", "No", "No"],
            "inflation_index_security": ["No", "No", "Yes", "No"],
            "floating_rate": ["No", "No", "No", "No"],
        }
    )
    fomc = pd.DataFrame(
        {
            "date": ["2016-09-13", "2016-09-14"],
            "statement_et": ["14:00", "14:00"],
            "scheduled": ["1", "0"],
            "sep": ["1", "0"],
            "press_conference_et": ["14:30", None],
        }
    )
    ev = m.candidate_events(bls, auc, fomc, start=date(2016, 1, 1), end=date(2016, 12, 31))
    assert ev["event_id"].tolist() == [
        "20160912-0830-bls",
        "20160912-1300-auction",
        "20160913-0830-bls",
        "20160913-1400-fomc",
    ]
    a = ev.loc[ev["type"] == "auction"].iloc[0]
    assert a["kind"] == "3y+10y"
    assert a["auc_tenor_y"] == pytest.approx(9 + 11 / 12)
    assert a["auc_reopen"] == 1.0
    assert ev["n_prior_events"].tolist() == [0.0, 1.0, 0.0, 1.0]
    f = ev.loc[ev["type"] == "fomc"].iloc[0]
    assert (f["fomc_sep"], f["fomc_pc"]) == (1.0, 1.0)


def test_vol_rx_rel_uses_every_earlier_candidate_of_the_type() -> None:
    """A dropped candidate still enters the reaction-volume history; warm-up uses what exists."""
    days = weekdays(date(2016, 3, 7), 4)
    zn = make_panel("ZN", days, seed=4, lo=8 * 60, hi=10 * 60)
    hist = events_frame([(d, 8 * 60 + 30, "bls") for d in days])
    vol = m.reaction_volume(hist, zn)
    kept = hist.iloc[[0, 2, 3]]  # the second event was dropped (e.g. a roll day)
    rel = m.vol_rx_rel(kept, hist, zn)
    assert np.isnan(rel[0])  # no earlier event of the type
    assert rel[1] == pytest.approx(vol[2] / np.median(vol[:2]))
    assert rel[2] == pytest.approx(vol[3] / np.median(vol[:3]))


def test_trades_and_money_signs() -> None:
    """Trades and money signs."""
    pred = pd.DataFrame({"forecast_bp": [1.0, -1.0, 0.01], "threshold_bp": [0.5, 0.5, 0.5]})
    y = np.array([2.0, 1.0, 5.0])  # yield up 2 bp, up 1 bp, up 5 bp
    tf = m.trades_frame(pred, y, rt=0.1)
    # forecast up -> short ZN earns +2; forecast down -> long ZN loses 1; third below threshold
    assert tf["gross"].tolist() == [2.0, -1.0, 0.0]
    assert tf["net"].tolist() == pytest.approx([1.9, -1.1, 0.0])
    mo = m.money(tf, [date(2016, 1, 4), date(2016, 1, 4), date(2016, 1, 5)], 0.1, 1.0)
    assert mo["trades"] == 2
    assert mo["event_days"] == 2
    assert mo["eventday_net_mean_rt"] == pytest.approx((0.8 + 0.0) / 2 / 0.1)
