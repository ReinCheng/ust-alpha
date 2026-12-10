"""Known-answer tests of the frozen CLOCKWF-1 machine (``clockwf1_frozen.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b42_recon -q``. Synthetic data only, except
the last test, which reads the written ``clockwf1_frozen_results.json`` seal record. The tests fix:
windows end before the event (time codes and the 1-minute price query), the walk-forward split
(only events that ended in earlier years train a year), equal-risk sizing under the per-clock cap,
the training lag, and the refusal of any test year after 2024 without ``--post-pass-read``.
"""

import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import newey_west_t


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "clockwf1_frozen.py"
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_recon", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F = _load()
SLOTS = F.Slots((510, 600, 780, 840))


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> object:
    return F.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))


def test_windows_end_before_event_and_w3_starts_after() -> None:
    """W1/W2 end before the event; W3 starts after the release minute; W3 undefined if untimed."""
    cal = _cal()
    d = np.arange(10, cal.n - 5, 7, dtype=np.int64)
    timed = F.Clock(name="x", d=d, slot=np.full(len(d), SLOTS.index[510], dtype=np.int64))
    event_t = d * F.DAY + 510
    w1 = F.spans(timed, "W1", cal.n, SLOTS)
    w2 = F.spans(timed, "W2", cal.n, SLOTS)
    w3 = F.spans(timed, "W3", cal.n, SLOTS)
    w4 = F.spans(timed, "W4", cal.n, SLOTS)
    assert (w1.exit_t < event_t).all()
    assert (w1.entry_t == (d - 3) * F.DAY + F.MARK_MIN).all()
    assert (w2.exit_t == event_t - 1).all()  # the price one minute before the event
    assert (w2.entry_t == (d - 1) * F.DAY + F.MARK_MIN).all()
    assert (w3.entry_t == event_t + 1).all()  # after the release minute
    assert (w3.exit_t == d * F.DAY + F.MARK_MIN).all()
    assert (w4.entry_t == d * F.DAY + F.MARK_MIN).all()
    assert (w4.exit_t == (d + 2) * F.DAY + F.MARK_MIN).all()
    untimed = F.Clock(name="me", d=d, slot=np.full(len(d), -1, dtype=np.int64))
    assert F.spans(untimed, "W3", cal.n, SLOTS) is None
    u2 = F.spans(untimed, "W2", cal.n, SLOTS)
    assert (u2.exit_t == d * F.DAY + F.MARK_MIN).all()
    # the 1-minute query: W2 price = last bar starting T-60..T-2 (known at T-1); W3 = first bar
    # starting at or after T (known at T+1)
    sql = " ".join(F._SLOT_SQL.split())
    assert "arg_max(close, ts) FILTER (WHERE m BETWEEN slot - 60 AND slot - 2)" in sql
    assert "arg_min(close, ts) FILTER (WHERE m BETWEEN slot AND slot + 29)" in sql


def test_walk_forward_trains_on_earlier_years_only() -> None:
    """Training for year Y uses only events that exited before Y; test events enter in Y."""
    cal = _cal()
    d = np.arange(5, cal.n - 3, 5, dtype=np.int64)
    clock = F.Clock(name="month_end", d=d, slot=np.full(len(d), -1, dtype=np.int64))
    sp = F.spans(clock, "W4", cal.n, SLOTS)
    rng = np.random.default_rng(0)
    exit_year = cal.year[np.clip(sp.b, 0, cal.n - 1)]
    entry_year = cal.year[np.clip(sp.a, 0, cal.n - 1)]
    test_year = 2013
    gross = 2.0 + 0.5 * rng.standard_normal(len(d))
    gross[exit_year >= test_year] = -50.0  # poison: would flip the sign if it leaked into training
    cell = F.Cell(
        clock="month_end",
        window="W4",
        instrument="ZN",
        sp=sp,
        gross=gross,
        cost=np.full(len(d), 0.1),
        valid=sp.ok.copy(),
    )
    held = F.select_year([cell], cal, test_year, "auto")
    assert len(held) == 1
    h = held[0]
    assert h.sign == 1
    assert h.n_train == int((sp.ok & (exit_year < test_year)).sum())
    assert (h.test == (sp.ok & (entry_year == test_year))).all()
    # a cell with fewer than 30 training events is never held
    few = F.select_year([cell], cal, 2011, "auto")
    n_2011 = int((sp.ok & (exit_year < 2011)).sum())
    assert (n_2011 >= F.MIN_TRAIN) == bool(few)


def test_size_is_equal_risk_within_the_per_clock_cap() -> None:
    """One scale per year: equal risk across cells and at most one unit per clock."""
    cal = _cal()
    d = np.arange(5, 40, 5, dtype=np.int64)
    sp = F.spans(F.Clock(name="x", d=d, slot=np.full(len(d), -1)), "W4", cal.n, SLOTS)
    cell = F.Cell(
        clock="x",
        window="W4",
        instrument="ZN",
        sp=sp,
        gross=np.zeros(len(d)),
        cost=np.zeros(len(d)),
        valid=sp.ok,
    )
    base = {"cell": cell, "year": 2013, "sign": 1, "t": 3.0, "n_train": 40, "weight": np.nan}
    held = [
        F.Held(**base, sd=4.0, conc=1, test=sp.ok),
        F.Held(**base, sd=0.5, conc=1, test=sp.ok),
        F.Held(**base, sd=2.0, conc=2, test=sp.ok),
    ]
    sized = F.size_year(held)
    risk = [h.weight * h.sd for h in sized]
    assert np.allclose(risk, risk[0])  # equal risk, no per-cell cap
    assert max(h.weight * h.conc for h in sized) == pytest.approx(1.0)  # one unit per clock
    assert all(h.weight * h.conc <= 1.0 + 1e-12 for h in sized)


def test_training_lag_auto_and_fixed() -> None:
    """Primary training lag is the automatic one; the variant is a fixed lag of 10."""
    x = np.random.default_rng(1).standard_normal(80) + 0.3
    assert F.nw_t(x, "auto") == pytest.approx(desk_cost.nw_t(x))
    assert F.nw_t(x, 10) == pytest.approx(newey_west_t(x, 10))
    assert F.PRIMARY_LAG == "auto"
    assert F.VARIANT_LAG == 10


def test_refuses_years_after_2024_without_the_flag() -> None:
    """Years after 2024 need --post-pass-read; refusal happens before any read."""
    with pytest.raises(ValueError, match="sealed"):
        F.make_config((2024, 2025), post_pass=False)
    with pytest.raises(ValueError, match="sealed"):
        F.main(["--test-years", "2025-2026", "--placebo", "0"])
    assert not F.LOADED  # refused before any input was read
    cfg = F.make_config(None, post_pass=False)
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == date(2024, 12, 31)
    assert cfg.out_name == "clockwf1_frozen_results.json"
    post = F.make_config(None, post_pass=True)
    assert post.test_years == (2025, 2026)
    assert post.data_end == date(2026, 11, 30)
    assert post.out_name == "clockwf1_postpass.json"
    with pytest.raises(ValueError, match="no data after"):
        F.make_config((2027,), post_pass=True)
    with pytest.raises(ValueError, match="three training years"):
        F.make_config((2012,), post_pass=False)
    assert F.parse_years("2013-2015,2019") == (2013, 2014, 2015, 2019)


def test_guard_rejects_rows_after_the_last_readable_date() -> None:
    """The guard raises on any row after the run's last readable date."""
    with pytest.raises(F.SealError):
        F.guard("x", [date(2024, 12, 31), date(2025, 1, 2)], date(2024, 12, 31))
    F.guard("y", [date(2024, 12, 31)], date(2024, 12, 31))
    assert F.LOADED.pop("y") == "2024-12-31"


def test_written_results_stay_before_the_seal() -> None:
    """The written default results never loaded a row after 2024-12-31."""
    path = Path(__file__).resolve().parent / "clockwf1_frozen_results.json"
    if not path.exists():
        pytest.skip("results not written yet")
    res = json.loads(path.read_text())
    assert not res["config"]["post_pass_read"]
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    assert res["data"]["cells_defined"] == 972


def test_only_the_post_pass_read_extends_loading(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default loading goes through the sealed public reader; post-pass ends on 2026-11-30."""
    import pandas as pd  # noqa: PLC0415

    gsw = pd.DataFrame({"date": pd.to_datetime(["2024-12-30", "2025-03-03"], utc=True)})
    monkeypatch.setattr(F, "load_gsw_curve", lambda: gsw)
    monkeypatch.setattr(F.marks, "_gsw", F.marks._gsw)  # restored after the test
    calls: list[tuple[str, object]] = []

    def public(roots: object, *, sample: str) -> pd.DataFrame:
        calls.append(("public", sample))
        return pd.DataFrame({"session_date": [date(2024, 12, 31)], "root": ["ZN"]})

    def private(root: str, end: date, version: str) -> pd.DataFrame:
        calls.append(("private", end))
        return pd.DataFrame({"session_date": [date(2026, 11, 30)], "root": [root]})

    monkeypatch.setattr(F.marks, "treasury_marks", public)
    monkeypatch.setattr(F.marks, "_treasury_root", private)
    monkeypatch.setattr(F.marks.store, "latest_version", lambda *_a: "vX")
    F.load_treasury_marks(F.make_config(None, post_pass=False))
    assert calls == [("public", "recent")]
    assert F.LOADED["gsw"] == "2024-12-30"  # the 2025 curve row was cut before use
    calls.clear()
    F.load_treasury_marks(F.make_config(None, post_pass=True))
    assert {c[0] for c in calls} == {"private"}
    assert {c[1] for c in calls} == {date(2026, 11, 30)}
    F.LOADED.clear()
