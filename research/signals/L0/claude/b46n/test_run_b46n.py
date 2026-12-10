"""Known-answer tests of L0 batch 46 screen N (``run_b46n.py``): SPTONE-1 and FAILS-1.

Run: ``uv run --locked pytest research/signals/L0/claude/b46n -q``. Synthetic data, plus one
check of the written ``results.json`` (the seal). The tests fix the frozen lexicon, the tone
formula, the causality of the novelty z, the strict price clock, the FR 2004 publication lag,
the fails z window, the rebalance band and the seal guard.
"""

import importlib.util
import json
import math
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b46n.py"
    spec = importlib.util.spec_from_file_location("l0b46n_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
MIN = R.MIN_NS


# ------------------------------------------------------------------ lexicon and tone


def test_lexicon_is_frozen() -> None:
    """The lexicon hash equals the one written in REPORT.md before any return."""
    assert R.lexicon_sha256() == R.LEXICON_SHA256
    report = (HERE / "REPORT.md").read_text()
    assert R.LEXICON_SHA256 in report


def test_tone_known_answer() -> None:
    """Up x hawkish noun = H; high unemployment = D; dovish phrase = D; non-anchor ignored."""
    text = (
        "Inflation has been rising faster than expected. The weather is strong and rising. "
        "Unemployment remains high and policy will remain accommodative."
    )
    t, h, d, na = R.tone(text)
    assert (h, d, na) == (1, 2, 2)
    assert t == pytest.approx((1 - 2) / (1 + 2 + 1))


def test_tone_tie_and_window() -> None:
    """A tie of up and down at the same distance counts nothing; beyond 3 tokens nothing."""
    toks = R._tokens("policy: higher inflation lower")  # tie at distance 1
    assert R.score_sentence(toks) == (0, 0)
    far = R._tokens("rates rising a b c inflation")  # 'rising' 4 tokens before the noun
    assert R.score_sentence(far) == (0, 0)


def test_sentence_split_keeps_us() -> None:
    """'U.S.' does not end a sentence."""
    assert len(R.split_sentences("The U.S. economy is strong. Inflation is low.")) == 2


def test_html_body_drops_footnotes() -> None:
    """Footnote paragraphs and everything after 'References' are dropped."""
    html = (
        '<div id="article"><div class="heading col-xs-12 col-sm-8">Title</div>'
        '<div class="col-xs-12 col-sm-8 col-md-8"><p>Main text inflation.</p>'
        "<p>1. A note. Return to text</p><h4>References</h4><p>Ref inflation.</p></div></div>"
    )
    assert R.html_body(html) == "Main text inflation."


def test_speaker_key() -> None:
    """Last name, titles and suffix removed."""
    assert R.speaker_key("Chairman Ben S. Bernanke") == "bernanke"
    assert R.speaker_key("Vice Chair for Supervision Michael S. Barr") == "barr"


# ------------------------------------------------------------------ novelty z (no lookahead)


def test_novelty_z_uses_only_earlier_items() -> None:
    """Changing a later item's tone never changes an earlier z; values match the formula."""
    rng = np.random.default_rng(1)
    n = 40
    order = np.arange(n, dtype=np.int64) * 10
    spk = ["a" if i % 2 else "b" for i in range(n)]
    t = rng.normal(size=n)
    scored = np.ones(n, dtype=bool)
    z = R.novelty_z(order, spk, t, scored)
    assert np.isnan(z[: R.Z_ALL_MIN]).all()
    i = 30
    prior = list(range(i))
    sd = np.std(t[prior[-R.Z_ALL_N :]], ddof=1)
    own = [j for j in prior if spk[j] == spk[i]][-R.Z_SPEAKER_N :]
    assert z[i] == pytest.approx((t[i] - np.mean(t[own])) / sd)
    t2 = t.copy()
    t2[i + 1 :] += 100.0
    z2 = R.novelty_z(order, spk, t2, scored)
    np.testing.assert_allclose(z2[: i + 1], z[: i + 1])


def test_novelty_z_same_instant_not_in_history() -> None:
    """An item released at the same instant is not part of another's history."""
    order = np.array([*range(0, 250, 10), 300, 300], dtype=np.int64)
    n = len(order)
    t = np.linspace(-1, 1, n)
    spk = ["x"] * n
    z = R.novelty_z(order, spk, t, np.ones(n, dtype=bool))
    t2 = t.copy()
    t2[-1] = 50.0
    z2 = R.novelty_z(order, spk, t2, np.ones(n, dtype=bool))
    assert z2[-2] == pytest.approx(z[-2])


# ------------------------------------------------------------------ price clock


def _tape() -> object:
    ts = np.array([0, 1, 2, 10, 11], dtype=np.int64) * MIN
    df = pd.DataFrame(
        {
            "ts": ts,
            "iid": np.array([5, 5, 5, 5, 5]),
            "close": [1.0, 2.0, 3.0, 4.0, 5.0],
            "day": np.array([1, 1, 1, 2, 2]),
        }
    )
    return R.make_tape(df)


def test_price_before_is_strict_same_session_and_bounded() -> None:
    """P(t) uses bars starting strictly before t, same session, within the lookback."""
    tape = _tape()
    iid = np.full(5, 5)
    day = np.array([1, 1, 1, 2, 1])
    t = np.array([1, 2, 3, 10, 20], dtype=np.int64) * MIN
    got = tape.price_before(iid, day, t, 5)
    assert got[0] == 1.0  # the bar starting at t is not known at t
    assert got[1] == 2.0
    assert got[2] == 3.0
    assert np.isnan(got[3])  # session 2 has nothing before its first bar
    assert np.isnan(got[4])  # session 1's last bar is 18 minutes back: beyond 5
    assert np.isnan(tape.price_before(np.array([6]), np.array([1]), np.array([3 * MIN]), 5)[0])


def test_release_filter_bounds() -> None:
    """A release in [S-5m, S+16m] inclusive blocks the item."""
    rel = np.array([100 * MIN], dtype=np.int64)
    assert R.release_hit(rel, 105 * MIN)
    assert R.release_hit(rel, 84 * MIN)
    assert not R.release_hit(rel, 83 * MIN)
    assert not R.release_hit(rel, 106 * MIN)


# ------------------------------------------------------------------ FAILS-1 (publication lag)


def test_fails_z_excludes_current_week() -> None:
    """Z uses the previous 52 weeks only; the spliced flag marks the first 52 new weeks."""
    rng = np.random.default_rng(3)
    level = np.exp(rng.normal(size=120))
    new = np.arange(120) >= 60
    z, spl = R.fails_z(level, new)
    lg = np.log(level)
    w = lg[60:112]
    assert z[112] == pytest.approx((lg[112] - w.mean()) / w.std(ddof=1))
    assert np.isnan(z[:52]).all()
    assert spl[60:112].all()
    assert not spl[112:].any()
    assert not spl[:60].any()


def test_signal_respects_publication_time() -> None:
    """A week is used only once its available_at is before the decision cutoff."""
    av = pd.to_datetime(["2015-01-08 21:15", "2015-01-15 21:15", "2015-01-22 21:15"], utc=True)
    df = pd.DataFrame({"available_at": av})
    z = np.array([0.1, 0.2, 0.3])
    friday_1530 = pd.Timestamp(datetime(2015, 1, 16, 20, 30, tzinfo=UTC))
    assert R.signal_at(df, z, friday_1530) == (0.2, 1)
    thursday_1530 = pd.Timestamp(datetime(2015, 1, 22, 20, 30, tzinfo=UTC))
    assert R.signal_at(df, z, thursday_1530) == (0.2, 1)  # published 45 minutes later
    early = pd.Timestamp(datetime(2015, 1, 1, tzinfo=UTC))
    zz, k = R.signal_at(df, z, early)
    assert k == -1
    assert math.isnan(zz)


def test_real_fails_lag_at_least_eight_days() -> None:
    """On file every FR 2004 week is public 8 or more days after its as-of date."""
    if not R.PD_PATH.exists():
        pytest.skip("local FR 2004 table not available")
    df = R.load_fails("deliver")
    lag = (
        pd.DatetimeIndex(df["available_at"]).tz_convert(R.NY).tz_localize(None).normalize()
        - pd.DatetimeIndex(pd.to_datetime(df["asof"]))
    ).days
    assert lag.min() >= 8
    assert df["asof"].max() < R.SEAL
    assert pd.DatetimeIndex(df["available_at"]).is_monotonic_increasing


def test_decision_sessions_last_of_week() -> None:
    """The last master session of each ISO week."""
    days = [date(2015, 1, d) for d in (5, 6, 7, 8, 9, 12, 13, 14, 15)]  # Mon-Fri, Mon-Thu
    assert R.decision_sessions(days) == [4, 8]


def _panel(n: int) -> SimpleNamespace:
    """Two CUSIPs (OTR 0, OFF 1) with constant returns, priced every session."""
    r = np.zeros((2, n))
    r[0] = 1.0
    r[1] = 0.25
    return SimpleNamespace(
        r=r,
        has=np.ones((2, n), dtype=bool),
        fee=np.zeros((2, n)),
        side=np.full((2, n), 0.1),
        slot={"OTR10": np.zeros(n, dtype=np.int64), "OFF10": np.ones(n, dtype=np.int64)},
    )


def test_cash_book_band_cost_and_timing() -> None:
    """Rebalance only on |dw| >= 0.5; P&L starts the session after the trade; cost on change."""
    n = 80
    days = [date(2015, 1, 1) + pd.Timedelta(days=i) for i in range(n)]
    panel = _panel(n)
    spread = {10: np.where(np.arange(n) % 2 == 0, 1.0, -1.0)}
    targets = {70: -0.6, 72: -0.8, 74: 0.0}
    book = R.run_cash_book(panel, days, (10,), targets, start=days[0], spread_r=spread)
    assert book.rebalance_days == [70, 74]  # 72: |-0.8 - (-0.6)| < 0.5
    assert book.gross[70] == 0.0  # filled at the session's eod: no P&L that day
    assert book.gross[71] == pytest.approx(-0.6 * (1.0 - 0.25))
    assert book.cost[70] == pytest.approx(2 * 0.6 * 0.1)
    assert book.cost[74] == pytest.approx(2 * 0.6 * 0.1)
    assert book.gross[75] == 0.0


def test_cash_book_event_mode_holds_twenty() -> None:
    """S1: w = -1 for 20 sessions, no stacking."""
    n = 100
    days = [date(2015, 1, 1) + pd.Timedelta(days=i) for i in range(n)]
    panel = _panel(n)
    spread = {10: np.where(np.arange(n) % 2 == 0, 1.0, -1.0)}
    targets = {65: -1.0, 70: -1.0}
    book = R.run_cash_book(
        panel, days, (10,), targets, event_mode=True, start=days[0], spread_r=spread
    )
    assert book.rebalance_days == [65, 65 + R.EVENT_HOLD]
    assert book.held[66 : 66 + R.EVENT_HOLD].all()


# ------------------------------------------------------------------ statistics and seal


def test_floored_t_and_holm() -> None:
    """Floored SE is at least the iid SE; Holm is monotone and capped."""
    x = np.array([1.0, -0.5, 2.0, 0.0, 0.3, -0.1, 0.8])
    t, se = R.floored_t(x)
    assert se >= np.std(x, ddof=1) / math.sqrt(x.size)
    assert t == pytest.approx(x.mean() / se)
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["b"] == pytest.approx(0.08)
    assert adj["c"] == pytest.approx(0.5)


def test_guard_refuses_sealed_rows() -> None:
    """Guard raises on a row dated 2025-01-01 or later."""
    with pytest.raises(R.SealError):
        R.guard("test_input", [date(2024, 12, 31), date(2025, 1, 1)])
    with pytest.raises(R.SealError):
        R.read_1m("ZF", 2025)


def test_results_seal_and_candidate_ids() -> None:
    """The written run loaded nothing dated 2025-01-01 or later; ids and statuses are valid."""
    res_path = HERE / "results.json"
    if not res_path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(res_path.read_text())
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert max(latest.values()) < "2025-01-01"
    assert res["seal"]["max_latest"] < "2025-01-01"
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    for row in rows:
        card, arm, variant = row["candidate_id"].split("/")
        assert card.count("-") == 1
        assert arm.isalnum()
        assert variant == "b46n"
        assert row["run_id"] == "claude-r1-20261209"
        assert row["sample"] in {"development", "validation", "recent"}
        if row["status"] == "ok":
            assert row["value"] is not None
            assert math.isfinite(row["value"])
