"""Known-answer tests of the batch 50 screen I (``run_b50i.py``, FEDALIGN-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b50i -q``. Synthetic data, except the
tests that read the written ``results.json``, ``trials.jsonl`` and ``REPORT.md`` (seal record, id
format, no local paths). They fix: the TF-IDF is fitted only on earlier years; the Chair reference
is strictly before t0; the 40-item medians use only strictly earlier items; the move window ends at
t0 + 30m, before the t0 + 31m entry; the direction rule; the one-contract rule; the seal; and the
refusal of the post-pass read without a recorded H1 pass.
"""

import importlib.util
import json
import math
import re
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b50i.py"
    spec = importlib.util.spec_from_file_location("run_b50i_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _ts(s: str) -> pd.Timestamp:
    return pd.Timestamp(s, tz="UTC")


def _frame(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    """Rows (ts_utc, role, text) -> a speech frame as ``attach_texts`` returns."""
    ts = [_ts(r[0]) for r in rows]
    return pd.DataFrame(
        {
            "ts": ts,
            "date": [t.tz_convert(R.NY).date() for t in ts],
            "role": [r[1] for r in rows],
            "text": [r[2] for r in rows],
        }
    )


# ------------------------------------------------------------------ TF-IDF and Chair reference


def test_corpus_mask_only_earlier_years() -> None:
    """Items of year Y use corpus rows dated before Y-01-01 with text only."""
    days = [date(2011, 3, 1), date(2011, 12, 31), date(2012, 1, 1), date(2012, 6, 1)]
    m = R.corpus_mask(days, [True, False, True, True], 2012)
    assert m.tolist() == [True, False, False, False]
    assert not R.corpus_mask(days, [True] * 4, 2011).any()


def test_vectorizer_fitted_on_earlier_years_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every text passed to the fit predates the item's year; current-year words are unknown."""
    seen: list[list[str]] = []
    real = R.fit_vectorizer

    def spy(texts: list[str]) -> object:
        seen.append(list(texts))
        return real(texts)

    monkeypatch.setattr(R, "fit_vectorizer", spy)
    df = _frame(
        [
            ("2011-02-01 15:00", "Chair", "inflation outlook policy rates labor market"),
            ("2011-05-01 15:00", "Governor", "inflation outlook banking supervision capital"),
            ("2012-03-01 15:00", "Chair", "zebraword inflation outlook policy rates"),
            ("2012-04-01 15:00", "Governor", "zebraword inflation outlook policy"),
        ]
    )
    items = np.array([False, True, False, True])
    a, ref = R.alignment_scores(df, items)
    assert math.isnan(a[1])  # 2011: no earlier year, no vectorizer
    assert ref[3] == 2
    assert len(seen) == 1
    assert all("zebraword" not in t for t in seen[0])  # 2012 texts never in the 2012 fit
    assert len(seen[0]) == 2
    vec = real(seen[0])
    assert "zebraword" not in vec.vocabulary_
    assert 0.0 < a[3] <= 1.0


def test_chair_reference_strictly_before() -> None:
    """A Chair item at the same time as the item is not its reference."""
    chair = [_ts("2015-01-05 15:00"), _ts("2015-02-05 15:00")]
    items = [_ts("2015-01-01 15:00"), _ts("2015-02-05 15:00"), _ts("2015-02-05 15:01")]
    assert R.chair_reference(items, chair).tolist() == [-1, 0, 1]


def test_alignment_uses_earlier_chair_text() -> None:
    """The same-minute Chair copy of the item text would give a = 1; the earlier one is used."""
    df = _frame(
        [
            ("2013-01-10 15:00", "Governor", "inflation outlook labor market policy rates"),
            ("2013-06-01 15:00", "Governor", "bank capital stress tests supervision"),
            ("2014-02-01 15:00", "Chair", "bank capital stress tests supervision"),
            ("2014-03-01 15:00", "Chair", "inflation outlook labor market policy rates"),
            ("2014-03-01 15:00", "Governor", "inflation outlook labor market policy rates"),
        ]
    )
    df = df.sort_values("ts", kind="stable").reset_index(drop=True)
    items = df["role"].eq("Governor").to_numpy() & np.array([d.year == 2014 for d in df["date"]])
    a, ref = R.alignment_scores(df, items)
    k = int(np.flatnonzero(items)[0])
    assert df["role"].iloc[ref[k]] == "Chair"
    assert df["ts"].iloc[ref[k]] < df["ts"].iloc[k]
    assert a[k] < 0.5


def test_prior_median_strictly_earlier_and_warmup() -> None:
    """Median of the last n strictly earlier finite values; equal times excluded; NaN in warm-up."""
    ts = [_ts("2015-01-01") + pd.Timedelta(minutes=i) for i in range(5)]
    ts[4] = ts[3]
    v = np.array([1.0, np.nan, 3.0, 5.0, 100.0])
    out = R.prior_median(ts, v, n=2)
    assert np.isnan(out[:3]).all()
    assert out[3] == pytest.approx(2.0)  # 1 and 3
    assert out[4] == pytest.approx(2.0)  # same time as row 3: 5 is not earlier


# ------------------------------------------------------------------ move, entry, direction


def _bars(day: date, legs: list[int], t0: int, jump_at: int) -> object:
    m = np.arange(t0 - 30, t0 + 40, dtype=np.int64)
    data = {}
    for i in legs:
        c = np.full(len(m), 99.0)
        c[m >= jump_at] = 98.0  # +100 bp rate from the bar starting at jump_at
        data[(day, i)] = (m, c)
    return R.Bars(data=data)


def test_move_window_ends_at_t0_plus_30_before_entry() -> None:
    """A jump in the bar starting t0 + 30m (the entry bar) is not in dR; one at t0 + 29m is."""
    day, t0, legs = date(2016, 3, 1), 10 * 60, [1, 2, 3, 4]
    late = _bars(day, legs, t0, jump_at=t0 + 30)
    d_r, latest = R.pack_move(late, day, t0, legs)
    assert d_r == 0.0
    assert latest == t0 + 29  # last bar read ends at t0 + 30m
    _, entry_start = R.price_at(late, day, 1, t0 + R.ENTRY_MIN)
    assert entry_start == t0 + 30  # the entry bar starts after the move window ends
    early = _bars(day, legs, t0, jump_at=t0 + 29)
    assert R.pack_move(early, day, t0, legs)[0] == pytest.approx(100.0)
    assert R.MOVE_POST < R.ENTRY_MIN


def test_pack_move_needs_four_legs_and_staleness() -> None:
    """A missing leg gives NaN; a bar older than 60 minutes is not a price."""
    day, t0 = date(2016, 3, 1), 10 * 60
    b = _bars(day, [1, 2, 3], t0, jump_at=t0 + 40)
    assert math.isnan(R.pack_move(b, day, t0, [1, 2, 3, 4])[0])
    old = R.Bars(data={(day, 1): (np.array([t0 - 90]), np.array([99.0]))})
    assert math.isnan(R.price_at(old, day, 1, t0)[0])


def test_direction_rule() -> None:
    """Aligned follows (dR > 0 -> flattener +1), not aligned fades; no size, no flag: no trade."""
    assert R.direction(0.5, 1.0, True) == 1
    assert R.direction(-0.5, 1.0, True) == -1
    assert R.direction(0.5, 0.0, True) == -1
    assert R.direction(-0.5, 0.0, True) == 1
    assert R.direction(0.5, 1.0, False) == 0
    assert R.direction(0.0, 1.0, True) == 0
    assert R.direction(0.5, math.nan, True) == 0


def _rm(root: str, n: int, inst: list[int], roll: list[bool]) -> object:
    return R.RootMarks(
        root=root,
        has=np.ones(n, dtype=bool),
        inst=np.array(inst, dtype=np.int64),
        mark=100.0 + np.arange(n, dtype=float),
        roll_out=np.array(roll, dtype=bool),
        dv01=np.full(n, 2.0),
        long_ret_bp=np.zeros(n),
    )


def test_flattener_legs_and_roll_rule() -> None:
    """+1 = short ZT, long ZN; a roll before the exit voids the trade."""
    cal = R.make_calendar([date(2016, 3, d) for d in range(1, 6)])
    tm = {
        "ZT": _rm("ZT", 5, [1] * 5, [False] * 5),
        "ZN": _rm("ZN", 5, [2] * 5, [False] * 5),
    }
    rts = {"ZT": 0.1, "ZN": 0.1}
    tr = R.build_trade(
        idx=0,
        t0=600,
        side=1,
        aligned=True,
        a=0.1,
        hold=3,
        entries={"ZT": 100.0, "ZN": 100.0},
        tm=tm,
        rts=rts,
        cal=cal,
    )
    assert tr is not None
    zt, zn = tr.legs
    assert sum(zt.pieces.values()) == pytest.approx(-3.0 * 100 / 2.0)
    assert sum(zn.pieces.values()) == pytest.approx(3.0 * 100 / 2.0)
    assert zt.exit_idx == 3
    assert zt.first_mark == 0
    tm["ZN"] = _rm("ZN", 5, [2, 2, 3, 3, 3], [False, True, False, False, False])
    assert (
        R.build_trade(
            idx=0,
            t0=600,
            side=1,
            aligned=True,
            a=0.1,
            hold=3,
            entries={"ZT": 100.0, "ZN": 100.0},
            tm=tm,
            rts=rts,
            cal=cal,
        )
        is None
    )


def test_same_day_exit_needs_entry_before_mark() -> None:
    """S3 (hold 0) refuses t0 + 31m at or after 15:00; H1 then first marks the next session."""
    cal = R.make_calendar([date(2016, 3, d) for d in range(1, 6)])
    tm = {"ZT": _rm("ZT", 5, [1] * 5, [False] * 5), "ZN": _rm("ZN", 5, [2] * 5, [False] * 5)}
    kw = {"aligned": True, "a": 0.1, "entries": {"ZT": 100.0, "ZN": 100.0}, "tm": tm, "cal": cal}
    rts = {"ZT": 0.0, "ZN": 0.0}
    assert R.build_trade(idx=0, t0=14 * 60 + 29, side=1, hold=0, rts=rts, **kw) is None
    tr = R.build_trade(idx=0, t0=14 * 60 + 30, side=1, hold=3, rts=rts, **kw)
    assert tr is not None
    assert tr.legs[0].first_mark == 1


# ------------------------------------------------------------------ statistics


def test_holm_and_floored_t() -> None:
    """Holm step-down known answer; floored t uses the largest SE."""
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == {"a": 0.03, "c": 0.06, "b": 0.06}
    x = np.array([1.0, -1.0] * 50)
    assert R.floored_t(x + 0.1) <= 0.1 / (np.std(x, ddof=1) / math.sqrt(100)) + 1e-9


# ------------------------------------------------------------------ seal and post-pass


def test_guard_refuses_2025() -> None:
    """Any row dated 2025-01-01 or later fails the sealed run."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 1)], R.SEAL_END)


def test_speech_table_drops_later_rows_and_page_refused(tmp_path: Path) -> None:
    """Rows after the end never enter the frame; a later page is refused before it is read."""
    src = R.SPEECH_CSV.read_text(encoding="utf-8").splitlines()
    rows = [ln for ln in src[2:] if ln[ln.index(",") + 1 :].startswith(("2024-12", "2025-0"))]
    p = tmp_path / "s.csv"
    p.write_text("\n".join([src[0], src[1], *rows]) + "\n", encoding="utf-8")
    df = R.read_speech_table(R.SEAL_END, p)
    assert max(df["date"]) < date(2025, 1, 1)
    with pytest.raises(R.SealError):
        R.body_text(tmp_path / "missing.htm", date(2025, 1, 2), R.SEAL_END)


def test_post_pass_refused(tmp_path: Path) -> None:
    """Refused without results.json, and when results.json records no H1 pass."""
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(tmp_path / "results.json")
    p = tmp_path / "results.json"
    p.write_text(json.dumps({"post_pass_read": False, "card": {"arms": {"H1": {}}}}))
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(p)
    p.write_text(
        json.dumps({"post_pass_read": False, "card": {"arms": {"H1": {"all_gates_pass": False}}}})
    )
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(p)
    p.write_text(
        json.dumps({"post_pass_read": False, "card": {"arms": {"H1": {"all_gates_pass": True}}}})
    )
    R.check_post_pass_allowed(p)  # allowed only here
    assert R.make_config().end == date(2024, 12, 31)
    assert not R.make_config().post_pass


def test_main_refuses_post_pass_on_written_results() -> None:
    """The written results.json records no H1 pass, so the flag stops before any read."""
    res = HERE / "results.json"
    if not res.exists():
        pytest.skip("results.json not written yet")
    if json.loads(res.read_text())["card"]["arms"]["H1"]["all_gates_pass"]:
        pytest.skip("H1 passed: the read is allowed")
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])


# ------------------------------------------------------------------ written outputs


def test_results_sealed_and_finite_trials() -> None:
    """results.json loaded nothing after 2024; trials rows have the required form."""
    res, tri = HERE / "results.json", HERE / "trials.jsonl"
    if not (res.exists() and tri.exists()):
        pytest.skip("outputs not written yet")
    r = json.loads(res.read_text())
    assert r["loaded_max_date"] < "2025-01-01"
    assert all(v < "2025-01-01" for v in r["loaded"].values())
    assert r["post_pass_read"] is False
    rows = [json.loads(ln) for ln in tri.read_text().splitlines()]
    assert rows
    for row in rows:
        assert re.fullmatch(r"FEDALIGN-1/[A-Za-z0-9]+/b50i", row["candidate_id"])
        assert row["candidate_id"].split("/")[0].count("-") == 1
        assert row["run_id"] == "claude-r0-20261210"
        assert row["status"] == "ok"
        assert row["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(row["value"])
    assert {r_["candidate_id"].split("/")[1] for r_ in rows} == {"H1", "S1", "S2", "S3"}


def test_no_local_paths_in_outputs() -> None:
    """No absolute home path in any written file of this build."""
    bad = "/" + "Users"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b50i.py"):
        p = HERE / name
        if p.exists():
            assert bad not in p.read_text(encoding="utf-8"), name
