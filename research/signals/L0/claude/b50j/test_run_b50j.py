"""Known-answer tests of the L0 batch 50 screen J (``run_b50j.py``, FEDALIGN-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b50j -q``. Synthetic data, except the
``localdata`` tests, which read the written ``results.json``, ``trials.jsonl`` and ``REPORT.md``.
The tests fix: the TF-IDF fit uses only documents of earlier years; the Chair reference is strictly
before t0; the move window ends at t0 + 30 min, before the t0 + 31 min entry; rolling thresholds use
strictly earlier items; the release clock; the article-body extraction; the seal; the refusal of the
post-pass read; and the output format.
"""

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b50j.py"
    spec = importlib.util.spec_from_file_location("run_b50j_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
MIN = R.MIN_NS


# ------------------------------------------------------------------ TF-IDF


def _docs() -> tuple[np.ndarray, list[str]]:
    ts = np.array(
        [
            R.ny_ns(date(2011, 3, 1), 600),
            R.ny_ns(date(2011, 6, 1), 600),
            R.ny_ns(date(2011, 12, 31), 23 * 60 + 59),
            R.ny_ns(date(2012, 1, 1), 0),  # exactly at the year start: not in the 2012 fit
            R.ny_ns(date(2012, 5, 1), 600),
        ],
        dtype=np.int64,
    )
    texts = [
        "inflation outlook policy rates labor market",
        "bank capital supervision stress tests",
        "inflation expectations remain anchored policy",
        "zebraword appears only from the new year",
        "inflation policy zebraword labor market",
    ]
    return ts, texts


def test_corpus_only_earlier_years() -> None:
    """The 2012 fit uses the 2011 documents only (not one released at 2012-01-01 00:00 NY)."""
    ts, _ = _docs()
    usable = np.ones(len(ts), dtype=bool)
    assert R.corpus_for_year(ts, usable, 2012).tolist() == [0, 1, 2]
    assert R.corpus_for_year(ts, usable, 2011).tolist() == []
    usable[1] = False
    assert R.corpus_for_year(ts, usable, 2012).tolist() == [0, 2]


def test_alignment_ignores_current_and_later_documents() -> None:
    """Changing or adding same-year and later documents does not move a 2012 score."""
    ts, texts = _docs()
    usable = np.ones(len(ts), dtype=bool)
    pairs = [(4, 2, 2012), (1, 0, 2011)]
    a = R.alignment(ts, texts, usable, pairs)
    assert math.isnan(a[1])  # no earlier-year document for 2011
    assert 0.0 < a[0] < 1.0
    texts2 = list(texts)
    texts2[3] = "completely different words bank capital supervision"
    a2 = R.alignment(ts, texts2, usable, pairs)
    assert a2[0] == pytest.approx(a[0])
    # the year-only word is not in the 2012 vocabulary
    vec = R.make_vectorizer().fit([texts[int(i)] for i in R.corpus_for_year(ts, usable, 2012)])
    assert "zebraword" not in vec.vocabulary_
    assert "labor market" in vec.vocabulary_  # bigrams on
    assert "the" not in vec.vocabulary_  # English stop words removed


def test_alignment_is_cosine() -> None:
    """Identical texts score 1; disjoint vocabularies score 0."""
    ts, texts = _docs()
    texts = [*texts, texts[0], "bank capital supervision"]
    ts = np.concatenate([ts, [R.ny_ns(date(2012, 6, 1), 600), R.ny_ns(date(2012, 6, 2), 600)]])
    usable = np.zeros(len(ts), dtype=bool)
    usable[:3] = True
    a = R.alignment(ts, texts, usable, [(5, 0, 2012), (6, 0, 2012)])
    assert a[0] == pytest.approx(1.0)
    assert a[1] == pytest.approx(0.0)


# ------------------------------------------------------------------ Chair reference


def test_chair_reference_strictly_before() -> None:
    """A reference released at t0 itself is not used; the one before it is."""
    ts = np.array([100, 200, 300], dtype=np.int64)
    assert R.latest_before(ts, 300) == 1
    assert R.latest_before(ts, 301) == 2
    assert R.latest_before(ts, 100) == -1


def test_sitting_chair_terms() -> None:
    """Public terms; the gaps between terms have no Chair."""
    assert R.sitting_chair(date(2013, 6, 1)) == "Bernanke"
    assert R.sitting_chair(date(2014, 2, 1)) is None
    assert R.sitting_chair(date(2016, 6, 1)) == "Yellen"
    assert R.sitting_chair(date(2022, 3, 1)) == "Powell"
    assert R.chair_name("Chair Pro Tempore Jerome H. Powell") == "Powell"
    with pytest.raises(ValueError, match="cannot map"):
        R.chair_name("Governor Lael Brainard")


def test_reference_of_uses_sitting_chair_and_strict_time() -> None:
    """The reference is the sitting Chair's latest text strictly before t0."""
    t_item = R.ny_ns(date(2014, 3, 3), 600)
    ts = np.array(
        [
            R.ny_ns(date(2014, 1, 15), 600),  # Bernanke, earlier term
            R.ny_ns(date(2014, 2, 11), 600),  # Yellen's first
            t_item,  # Yellen at exactly t0: excluded
            t_item,  # the item itself
        ],
        dtype=np.int64,
    )
    docs = R.Docs(table=None, texts=["x", "y", "z", "w"], source=[], ts=ts)  # type: ignore[arg-type]
    refs = {
        "Bernanke": np.array([0], dtype=np.int64),
        "Yellen": np.array([1, 2], dtype=np.int64),
    }
    assert R.reference_of(docs, refs, 3) == 1
    t2 = np.array([*ts[:3], R.ny_ns(date(2014, 2, 5), 600)], dtype=np.int64)
    docs2 = R.Docs(table=None, texts=["x", "y", "z", "w"], source=[], ts=t2)  # type: ignore[arg-type]
    assert R.reference_of(docs2, refs, 3) == -1  # Yellen in office, no Yellen text yet


# ------------------------------------------------------------------ thresholds and the clock


def test_prior_median_strictly_earlier() -> None:
    """Thresholds use the previous n finite values, never the item's own or a tie's."""
    t0 = [1, 2, 3, 4, 4, 5]
    vals = np.array([1.0, 2.0, np.nan, 3.0, 100.0, 7.0])
    out = R.prior_median(t0, vals, n=2)
    assert math.isnan(out[0])
    assert math.isnan(out[1])
    assert out[2] == pytest.approx(1.5)
    assert out[3] == pytest.approx(1.5)  # NaN skipped; tie at t0 = 4 not seen
    assert out[4] == pytest.approx(1.5)
    assert out[5] == pytest.approx(51.5)


def test_release_clock() -> None:
    """08:30, 10:00 and 14:00 in [t0 - 10m, t0 + 35m] drop the item."""
    hm = lambda h, m: h * 60 + m  # noqa: E731
    assert R.release_clock_hit(hm(8, 40))
    assert not R.release_clock_hit(hm(8, 41))
    assert R.release_clock_hit(hm(9, 25))
    assert not R.release_clock_hit(hm(9, 24))
    assert R.release_clock_hit(hm(14, 10))
    assert not R.release_clock_hit(hm(14, 11))
    assert not R.release_clock_hit(hm(11, 0))


def test_statement_hit() -> None:
    """An FOMC statement inside [t0 - 10m, t0 + 35m] drops the item."""
    st = np.array([R.ny_ns(date(2012, 4, 25), 12 * 60 + 30)], dtype=np.int64)
    assert R.statement_hit(R.ny_ns(date(2012, 4, 25), 12 * 60), st)
    assert R.statement_hit(R.ny_ns(date(2012, 4, 25), 12 * 60 + 40), st)
    assert not R.statement_hit(R.ny_ns(date(2012, 4, 25), 12 * 60 + 41), st)
    assert not R.statement_hit(R.ny_ns(date(2012, 4, 25), 11 * 60 + 54), st)


# ------------------------------------------------------------------ move window and entry


def _tape(day: date, t0: int, iid: int, poison_from: int) -> dict:
    ts = np.arange(t0 - 20 * MIN, t0 + 40 * MIN, MIN, dtype=np.int64)
    px = np.full(len(ts), 99.0)
    px[ts >= t0 - 5 * MIN] = 98.9  # first bar inside the window starts at t0 - 5m (not used)
    px[ts >= t0 + 29 * MIN] = 98.8  # bar starting t0 + 29m: the last one used for p(t0 + 30m)
    px[ts >= poison_from] = 50.0
    return {(day, iid): (ts, px)}


def test_move_window_ends_before_t0_plus_30() -> None:
    """The move uses bars starting before t0 + 30m only: later bars cannot change it."""
    day = date(2015, 5, 5)
    t0 = R.ny_ns(day, 11 * 60)
    clean = {}
    poisoned = {}
    for iid in (1, 2, 3, 4):
        clean |= _tape(day, t0, iid, poison_from=t0 + 10_000 * MIN)
        poisoned |= _tape(day, t0, iid, poison_from=t0 + 30 * MIN)
    a = R.pack_move(clean, day, [1, 2, 3, 4], t0)
    b = R.pack_move(poisoned, day, [1, 2, 3, 4], t0)
    # p(t0 - 5m) = 99.0 (bar starting t0 - 6m), p(t0 + 30m) = 98.8: rate up 20 bp
    assert a == pytest.approx(20.0)
    assert b == pytest.approx(a)
    assert math.isnan(R.pack_move(clean, day, [1, 2, 3, 9], t0))  # a missing leg


def test_entry_after_move_window() -> None:
    """The entry at t0 + 31m reads the bar starting t0 + 30m at the latest."""
    assert R.ENTRY_MIN > R.MOVE_POST
    day = date(2015, 5, 5)
    t0 = R.ny_ns(day, 11 * 60)
    tape = _tape(day, t0, 7, poison_from=t0 + 30 * MIN)
    assert R.price_before(tape, day, 7, t0 + R.ENTRY_MIN * MIN) == 50.0
    assert R.price_before(tape, day, 7, t0 + R.MOVE_POST * MIN) == pytest.approx(98.8)


def test_price_before_stale() -> None:
    """No bar in the 15 minutes before T gives NaN."""
    day = date(2015, 5, 5)
    ts = np.array([R.ny_ns(day, 600)], dtype=np.int64)
    tape = {(day, 1): (ts, np.array([1.0]))}
    assert R.price_before(tape, day, 1, R.ny_ns(day, 615)) == 1.0
    assert math.isnan(R.price_before(tape, day, 1, R.ny_ns(day, 616)))
    assert math.isnan(R.price_before(tape, day, 1, R.ny_ns(day, 600)))


# ------------------------------------------------------------------ ledger


def test_leg_points_requires_exit_mark() -> None:
    """Points per mark from the entry price; None without the exit session's mark."""
    idx = np.array([10, 11, 13], dtype=np.int64)
    px = np.array([101.0, 102.0, 100.5])
    got = R.leg_points(100.0, idx, px, 10, 13)
    assert got is not None
    assert got[0].tolist() == [10, 11, 13]
    assert got[1].tolist() == pytest.approx([1.0, 1.0, -1.5])
    assert R.leg_points(100.0, idx, px, 10, 12) is None


# ------------------------------------------------------------------ text


def test_body_text_html() -> None:
    """Article column only; footnotes, markers and references dropped."""
    html = """<html><body><div id="article">
    <div class="heading col-xs-12 col-sm-8 col-md-8"><h3>Title words</h3></div>
    <div class="col-xs-12 col-sm-4 col-md-4"></div>
    <div class="col-xs-12 col-sm-8 col-md-8">
    <p>Inflation is high.<a href="#fn1"><sup>1</sup></a> Policy will respond.</p>
    <p>References</p><p>Smith (2010) cited work.</p>
    <p>1. A footnote. <a href="#f1">Return to text</a></p>
    </div></div></body></html>"""
    out = R.body_text_html(html)
    assert out == "Inflation is high. Policy will respond."
    assert R.body_text_html("<html><body><p>no article</p></body></html>") == ""


def test_speech_table_seal(tmp_path: Path) -> None:
    """Lines dated after the end are dropped before parsing; malformed lines raise."""
    head = "kind,date,ts_utc,url,role"
    rows = [
        "speech,2024-12-03,2024-12-03T17:35:00+00:00,/a/speech/x.htm,Governor",
        "testimony,2025-01-02,2025-01-02T15:00:00+00:00,/a/testimony/y.htm,Chair",
    ]
    p = tmp_path / "s.csv"
    p.write_text("\n".join(["# source: test", head, *rows]) + "\n")
    R.LOADED.clear()
    df = R.read_speech_table(p, date(2024, 12, 31))
    assert len(df) == 1
    assert R.LOADED["speeches"] == "2024-12-03"
    p.write_text("\n".join(["# source: test", head, "other,2024-01-01,x,y,z"]) + "\n")
    with pytest.raises(ValueError, match="unexpected line"):
        R.read_speech_table(p, date(2024, 12, 31))


def test_guard_raises_after_end() -> None:
    """The seal guard raises on a row after the end."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2025, 1, 1)], date(2024, 12, 31))


# ------------------------------------------------------------------ post-pass read


def test_post_pass_refused(tmp_path: Path) -> None:
    """Refused without results, without an H1 pass, or when a post-pass file exists."""
    res, post = tmp_path / "results.json", tmp_path / "results_postpass.json"
    with pytest.raises(R.PostPassRefusedError, match="missing"):
        R.check_post_pass(res, post)
    res.write_text(json.dumps({"h1_pass": False}))
    with pytest.raises(R.PostPassRefusedError, match="no H1 pass"):
        R.check_post_pass(res, post)
    res.write_text(json.dumps({"h1_pass": True}))
    R.check_post_pass(res, post)  # allowed
    post.write_text("{}")
    with pytest.raises(R.PostPassRefusedError, match="single"):
        R.check_post_pass(res, post)


def test_main_refuses_post_pass_without_pass() -> None:
    """The command line refuses the read unless results.json records an H1 pass."""
    res = HERE / "results.json"
    if res.exists() and json.loads(res.read_text()).get("h1_pass") is True:
        pytest.skip("H1 passed: the refusal path does not apply")
    assert R.main(["--post-pass-read"]) == 2


def test_default_config_sealed() -> None:
    """The default run ends 2024-12-31; the post-pass config is separate."""
    cfg = R.make_config()
    assert cfg.data_end == date(2024, 12, 31)
    assert not cfg.post_pass
    assert cfg.out_name == "results.json"
    assert R.make_config(post_pass=True).data_end == date(2026, 11, 30)


# ------------------------------------------------------------------ written outputs

SLASH_USERS = "/" + "Us" + "ers"


@pytest.mark.localdata
def test_outputs() -> None:
    """Seal record, trial format, no absolute local path in any output."""
    res_path, tri_path = HERE / "results.json", HERE / "trials.jsonl"
    if not res_path.exists() or not tri_path.exists():
        pytest.skip("run run_b50j.py first")
    res = json.loads(res_path.read_text())
    assert max(res["seal"]["latest_date_loaded"].values()) < "2025-01-01"
    assert res["config"]["data_end"] == "2024-12-31"
    assert res["clockwf1"]["latest_date_loaded"] < "2025-01-01"
    rows = [json.loads(x) for x in tri_path.read_text().splitlines() if x.strip()]
    assert rows
    for r in rows:
        assert validate_trial(r) == []
        assert r["run_id"] == "claude-r1-20261210"
        assert r["status"] == "ok"
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
        card, arm, build = r["candidate_id"].split("/")
        assert card == "FEDALIGN-1"
        assert arm.isalnum()
        assert build == "b50j"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b50j.py"):
        assert SLASH_USERS not in (HERE / name).read_text()
