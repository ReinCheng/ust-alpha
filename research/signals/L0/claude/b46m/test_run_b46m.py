"""Tests of the batch 46 screen M runner (synthetic data; two tests also read the written output).

Run from the repository root::

    uv run --locked pytest research/signals/L0/claude/b46m/test_run_b46m.py
"""

import importlib.util
import json
import math
import re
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


R = _load(HERE / "run_b46m.py", "run_b46m_test")


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ statistics


def test_floored_t_uses_the_largest_standard_error() -> None:
    """Floored t is never above the iid t and equals it for white noise at most."""
    rng = np.random.default_rng(1)
    x = rng.normal(0.1, 1.0, 2000)
    iid_t = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert R.floored_t(x) <= iid_t + 1e-12
    ar = np.cumsum(rng.normal(0, 1, 2000)) * 0.01 + 0.05  # strongly autocorrelated
    assert R.floored_t(ar) < ar.mean() / (ar.std(ddof=1) / math.sqrt(len(ar)))


def test_holm_adjusts_in_order() -> None:
    """Holm: smallest p times m, monotone; NaN stays NaN."""
    out = R.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": math.nan})
    assert out["a"] == pytest.approx(0.03)
    assert out["c"] == pytest.approx(0.06)
    assert out["b"] == pytest.approx(0.06)
    assert math.isnan(out["d"])


# ------------------------------------------------------------------ SPTONE-1 lexicon and novelty


def test_lexicon_is_frozen() -> None:
    """The lexicon hash equals the frozen constant written into REPORT.md."""
    assert R.lexicon_hash() == R.LEXICON_SHA256
    assert R.LEXICON_SHA256 in (HERE / "REPORT.md").read_text()


def test_tone_scoring_examples() -> None:
    """Phrases, noun-modifier pairs, the anchor filter and longest match."""
    sc = R.make_scorer()
    t, h, d, n = R.tone(["Inflation has been rising faster than expected."], sc)
    assert (h, d, n) == (1, 0, 1)
    assert t > 0
    _, h, d, _ = R.tone(["The unemployment rate remains high, so policy stays put."], sc)
    assert (h, d) == (0, 1)
    _, h, d, _ = R.tone(["A less accommodative policy is appropriate."], sc)
    assert (h, d) == (1, 0)  # not also counted as 'accommodative'
    _, h, d, n = R.tone(["Banks must hold more capital. Growth is strong."], sc)
    assert (h, d, n) == (0, 0, 0)  # no anchor word: not counted
    t0, *_ = R.tone([], sc)
    assert t0 == 0.0


def _items(tones: list[float], speakers: list[str]) -> pd.DataFrame:
    ts = pd.date_range("2012-01-02 15:00", periods=len(tones), freq="D", tz="UTC")
    return pd.DataFrame(
        {
            "ts": ts,
            "url": [f"u{i}" for i in range(len(tones))],
            "T": tones,
            "speaker_key": speakers,
        }
    )


def test_novelty_uses_only_strictly_earlier_items() -> None:
    """Changing a later item never changes an earlier z; under 20 history items there is no z."""
    rng = np.random.default_rng(3)
    tones = list(rng.normal(0, 0.3, 80))
    spk = ["A" if i % 3 else "B" for i in range(80)]
    z1 = R.novelty(_items(tones, spk))
    tones2 = tones.copy()
    tones2[60] = 5.0
    z2 = R.novelty(_items(tones2, spk))
    assert np.allclose(z1.iloc[:60], z2.iloc[:60], equal_nan=True)
    assert z1.iloc[:20].isna().all()
    assert z1.iloc[20:].notna().all()


def test_novelty_ignores_items_released_at_the_same_time() -> None:
    """Two items at the same clock are not each other's history."""
    it = _items([0.0] * 30 + [1.0, 1.0], ["A"] * 32)
    it.loc[31, "ts"] = it.loc[30, "ts"]
    it.loc[:29, "T"] = np.linspace(-0.5, 0.5, 30)
    z = R.novelty(it)
    assert z.iloc[30] == pytest.approx(z.iloc[31])


def test_price_before_is_strict_and_stale_limited() -> None:
    """P(t) = last bar starting strictly before t and no older than five minutes."""
    ns = 60 * 1_000_000_000
    bars = (np.array([0, ns, 2 * ns], dtype=np.int64), np.array([1.0, 2.0, 3.0]))
    assert R.price_before(bars, 2 * ns) == 2.0
    assert R.price_before(bars, 2 * ns + 1) == 3.0
    assert math.isnan(R.price_before(bars, 0))
    assert math.isnan(R.price_before(bars, 2 * ns + 6 * ns))


# ------------------------------------------------------------------ FAILS-1 signal and lag


def _fr2004(n_old: int = 70, n_new: int = 80, seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    old = pd.Timestamp("2013-03-27", tz="UTC") - pd.to_timedelta(7 * np.arange(n_old)[::-1], "D")
    new = pd.Timestamp("2013-04-03", tz="UTC") + pd.to_timedelta(7 * np.arange(n_new), "D")
    asof = pd.DatetimeIndex(old.append(new))
    return pd.DataFrame(
        {
            "asof_date": asof,
            "keyid": ["PDFASUFDA"] * n_old + ["PDFTD-USTET"] * n_new,
            "value_usd_mn": np.exp(rng.normal(10, 0.3, len(asof))),
            "available_at": asof + pd.Timedelta(days=8, hours=20, minutes=15),
        }
    )


def test_fails_z_is_causal_and_splices_52_weeks() -> None:
    """A later value never moves an earlier z; the first 52 new-series weeks are spliced."""
    raw = _fr2004()
    z1 = R.fails_z(raw, "deliver")
    raw2 = raw.copy()
    raw2.loc[120, "value_usd_mn"] *= 50
    z2 = R.fails_z(raw2, "deliver")
    assert np.allclose(z1["z"].iloc[:120], z2["z"].iloc[:120], equal_nan=True)
    assert z1["z"].iloc[120] != z2["z"].iloc[120]
    new = z1.loc[z1["series"].eq("new")]
    assert new["spliced"].iloc[:52].all()
    assert not new["spliced"].iloc[52:].any()


def test_known_week_respects_the_publication_lag() -> None:
    """A decision uses only weeks published strictly before 15:00 New York that day."""
    raw = _fr2004()
    z = R.fails_z(raw, "deliver")
    days = _weekdays(date(2012, 1, 2), date(2015, 6, 30))
    dec = R.decision_sessions(days)
    kw = R.known_week(z, days, dec)
    for s, r in zip(kw["session"], kw["row"], strict=True):
        if r < 0:
            continue
        cut = pd.Timestamp(days[s]).tz_localize(R.NY).replace(hour=15)
        assert z["available_at"].iloc[r] < cut.tz_convert("UTC")
        assert (days[s] - z["asof"].iloc[r]).days >= 8
        # no later as-of week was already available
        avail = z.loc[z["available_at"] < cut.tz_convert("UTC"), "asof"]
        assert z["asof"].iloc[r] == max(avail)


def test_decision_sessions_are_the_last_of_each_week() -> None:
    """Friday normally; Thursday when Friday is missing."""
    days = [d for d in _weekdays(date(2024, 3, 25), date(2024, 4, 5)) if d != date(2024, 3, 29)]
    dec = [days[i] for i in R.decision_sessions(days)]
    assert dec == [date(2024, 3, 28), date(2024, 4, 5)]


# ------------------------------------------------------------------ FAILS-1 simulation


def _market(n: int = 60) -> R.CashMarket:
    days = _weekdays(date(2016, 1, 4), date(2016, 6, 30))[:n]
    ones = np.ones(n, dtype=bool)
    ret = {"A": np.full(n, 0.10), "B": np.full(n, 0.04), "C": np.full(n, 0.02)}
    fee = {c: np.zeros(n) for c in ret}
    fee["A"] = np.full(n, 0.01)
    ids_otr: list[str | None] = ["A"] * 30 + ["C"] * (n - 30)
    ids_off: list[str | None] = ["B"] * 30 + ["A"] * (n - 30)
    return R.CashMarket(
        days=days,
        ret=ret,
        fee=fee,
        usable={c: ones.copy() for c in ret},
        bucket={c: np.full(n, 10, dtype=np.int64) for c in ret},
        otr={10: ids_otr},
        off={10: ids_off},
        side_cost=dict.fromkeys((2, 3, 5, 7, 10, 20, 30), 0.05),
        census={},
    )


def test_simulate_cash_books_band_costs_and_trades() -> None:
    """Band rule, P&L after the trade, switch orders, closing at the end, trades sum to daily."""
    mkt = _market()
    win = (mkt.days[0], mkt.days[-1])
    target = {4: 0.3, 9: -0.8, 14: -1.0, 19: 0.6}
    run = R.simulate_cash(mkt, target, (10,), win)
    d = run.daily
    assert d["held"].iloc[4] == 0.0  # |0.3 - 0| < 0.5: no trade
    assert d["held"].iloc[9] == -0.8
    assert d["held"].iloc[14] == -0.8  # |-1.0 - -0.8| < 0.5
    assert d["held"].iloc[19] == 0.6
    assert d["held"].iloc[-1] == 0.0
    # P&L into session 10 = -0.8 x (0.10 - 0.04); fee on the short OTR leg
    assert d["gross"].iloc[10] == pytest.approx(-0.8 * (0.10 - 0.04))
    assert d["fee"].iloc[10] == pytest.approx(0.8 * 0.01)
    assert d["gross"].iloc[9] == 0.0
    assert d["cost"].iloc[30] > 0  # identity switch at session 30
    tr = run.trades
    assert len(tr) == 2
    assert tr["net"].sum() == pytest.approx(d["net"].sum())
    assert tr["cost"].sum() == pytest.approx(d["cost"].sum())


def test_simulate_cash_defers_orders_on_unusable_marks() -> None:
    """An order waits for a session where every touched CUSIP has a usable mark."""
    mkt = _market()
    mkt.usable["A"][9] = False
    run = R.simulate_cash(mkt, {9: -1.0}, (10,), (mkt.days[0], mkt.days[-1]))
    assert run.daily["held"].iloc[9] == 0.0
    assert run.daily["held"].iloc[10] == -1.0
    assert run.extra["deferred_orders"] == 1


def test_event_arm_holds_twenty_sessions_without_stacking() -> None:
    """S1: -1 for 20 sessions from the trigger; a trigger while holding is ignored."""
    mkt = _market()
    run = R.simulate_cash(mkt, {5: 1.0, 10: 1.0}, (10,), (mkt.days[0], mkt.days[-1]), event_hold=20)
    h = run.daily["held"].to_numpy()
    assert (h[5:25] == -1.0).all()
    assert h[25] == 0.0
    assert len(run.trades) == 1


# ------------------------------------------------------------------ seal and outputs


def test_guard_refuses_the_holdout() -> None:
    """A row dated 2025-01-01 or later raises."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 1)])
    with pytest.raises(R.SealError):
        R.guard("y", pd.Series(pd.to_datetime(["2025-01-01 15:00"], utc=True)))
    R.guard("z", [date(2024, 12, 31)])
    assert R.LOADED["z"] == "2024-12-31"


def test_written_results_stay_inside_the_seal() -> None:
    """Every input of the full run was cut before 2025-01-01."""
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("run run_b46m.py first")
    res = json.loads(path.read_text())
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["lexicon_sha256"] == R.LEXICON_SHA256
    fails = res["FAILS-1"]["signal"]
    assert fails["known_week_lag_days_min"] >= 8


def test_trial_rows_format() -> None:
    """Candidate ids '<ID>/<arm>/b46m' with one hyphen; finite values; status ok."""
    path = HERE / "trials.jsonl"
    if not path.is_file():
        pytest.skip("run run_b46m.py first")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert rows
    pat = re.compile(r"^(SPTONE-1|FAILS-1)/[A-Za-z0-9]+/b46m$")
    for r in rows:
        assert pat.match(r["candidate_id"])
        assert r["candidate_id"].split("/")[0].count("-") == 1
        assert r["run_id"] == "claude-r0-20261209"
        assert r["sample"] in {"development", "validation", "recent"}
        assert r["status"] == "ok"
        assert isinstance(r["value"], float | int)
        assert math.isfinite(r["value"])
