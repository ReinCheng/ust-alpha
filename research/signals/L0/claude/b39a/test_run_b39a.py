"""Known-answer tests of the L0 batch-39 screen A (``run_b39a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b39a -q``. Synthetic data, except the seal
checks of the filing reader and of ``results.json``. The tests fix the seal (nothing dated on or
after 2025-01-01), the filing parse (``#`` inside company names), the causal shelf window
(D-91..D-1), the heavy rule (previous 250 days, D excluded), the clock (bars starting before T,
New York time) and the trade direction.
"""

import importlib.util
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b39a.py"
    spec = importlib.util.spec_from_file_location("l0b39a_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
NS = 1_000_000_000


def _ns(d: date, hhmm: str) -> int:
    t = datetime.fromisoformat(f"{d.isoformat()}T{hhmm}").replace(tzinfo=NY)
    return int(t.astimezone(UTC).timestamp()) * NS


# ---- filings --------------------------------------------------------------------------------


def _write_filings(tmp: Path, rows: list[str]) -> Path:
    p = tmp / "f.csv"
    p.write_text("# source: test\nform,company,cik,date_filed,file_name\n" + "\n".join(rows) + "\n")
    return p


def test_reader_drops_sealed_rows_and_keeps_hash_names(tmp_path: Path) -> None:
    """Test: rows on or after 2025-01-01 are dropped; a '#' in a company name is kept whole."""
    p = _write_filings(
        tmp_path,
        [
            "FWP,BANK #1 CORP,11,2024-12-31,edgar/data/11/a.txt",
            "FWP,LATE CORP,12,2025-01-01,edgar/data/12/b.txt",
            "424B2,X CORP,13,2026-03-02,edgar/data/13/c.txt",
        ],
    )
    f = R.read_filings(p)
    assert len(f) == 1
    assert f["day"].max() < pd.Timestamp(2025, 1, 1)
    assert int(f["cik"].iloc[0]) == 11


def test_reader_drops_duplicates_keeping_earliest(tmp_path: Path) -> None:
    """Test: an exact (form, file name) duplicate is dropped; the earliest date is kept."""
    p = _write_filings(
        tmp_path,
        [
            "FWP,A,11,2012-05-03,edgar/data/11/a.txt",
            "FWP,A,11,2012-05-02,edgar/data/11/a.txt",
            "424B2,A,11,2012-05-02,edgar/data/11/a.txt",
            "S-1,A,11,2012-05-02,edgar/data/11/z.txt",
        ],
    )
    f = R.read_filings(p)
    assert len(f) == 2  # FWP once, 424B2 once, S-1 not kept
    assert f.loc[f["form"] == "FWP", "day"].iloc[0] == pd.Timestamp(2012, 5, 2)


def test_real_filing_file_is_sealed() -> None:
    """Test: the real filing file, as read, holds nothing dated 2025-01-01 or later."""
    if not R.FILINGS.exists():
        pytest.skip("filing file not present")
    f = R.read_filings()
    assert f["day"].max() < pd.Timestamp(2025, 1, 1)


# ---- shelf exclusion and C ------------------------------------------------------------------


def _fil(rows: list[tuple[str, int, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "form": [r[0] for r in rows],
            "cik": np.array([r[1] for r in rows], dtype=np.int64),
            "day": pd.to_datetime([r[2] for r in rows]),
        }
    )


def test_shelf_window_is_previous_91_days_only() -> None:
    """Test: 51 filings dated D-91..D-1 exclude the CIK on D; filings on D itself do not count."""
    days = pd.date_range("2014-06-01", "2015-06-30")
    d = pd.Timestamp("2015-05-01")
    rows = [("424B2", 7, str((d - pd.Timedelta(days=91)).date()))] * 51
    rows += [("FWP", 7, str(d.date()))] * 60 + [("FWP", 8, str(d.date()))]
    fil = _fil(rows)
    counts = R.shelf_counts(fil, days)
    assert counts.loc[d, 7] == 51 + 0  # D's own 60 filings excluded
    assert counts.loc[d - pd.Timedelta(days=91), 7] == 0  # strictly before
    assert counts.loc[d + pd.Timedelta(days=1), 7] == 60  # D-91 rows left, D's rows entered
    c, _ = R.supply_count(fil, pd.DatetimeIndex([d]), counts)
    assert c.loc[d] == 1.0  # CIK 7 excluded (51 > 50), CIK 8 counted


def test_exactly_fifty_is_not_excluded() -> None:
    """Test: 'more than 50' means 51 or more."""
    days = pd.date_range("2015-01-01", "2015-06-30")
    d = pd.Timestamp("2015-05-01")
    rows = [("424B2", 7, "2015-04-01")] * 50 + [("FWP", 7, str(d.date()))] * 2
    fil = _fil(rows)
    c, _ = R.supply_count(fil, pd.DatetimeIndex([d]), R.shelf_counts(fil, days))
    assert c.loc[d] == 1.0  # one distinct CIK, not two rows


def test_c_needs_91_days_of_history() -> None:
    """Test: C is NaN until 91 calendar days of filings history exist."""
    days = pd.date_range("2009-01-01", "2009-06-30")
    fil = _fil([("424B2", 7, "2009-01-05")] * 60 + [("FWP", 9, "2009-04-01")])
    counts = R.shelf_counts(fil, days)
    c, _ = R.supply_count(fil, pd.DatetimeIndex(["2009-04-01", "2009-04-02"]), counts)
    assert math.isnan(c.iloc[0])
    assert c.iloc[1] == 0.0


# ---- heavy ----------------------------------------------------------------------------------


def test_heavy_uses_previous_250_only() -> None:
    """Test: heavy(D) compares C(D) with the 80th percentile of the previous 250 values."""
    idx = pd.date_range("2012-01-02", periods=260, freq="B")
    v = np.arange(260, dtype=float) % 10  # 0..9 repeating; q80 of 250 values = 7.2 ... 8
    c = pd.Series(v, index=idx)
    h = R.heavy_flags(c)
    assert h.iloc[:250].isna().all()
    for i in range(250, 260):
        q = np.quantile(v[i - 250 : i], 0.8)
        assert h.iloc[i] == (1.0 if v[i] >= q else 0.0)
    # changing a future value never changes a past flag
    c2 = c.copy()
    c2.iloc[-1] = 1e6
    assert R.heavy_flags(c2).iloc[:-1].equals(h.iloc[:-1])


def test_heavy_skips_missing_c() -> None:
    """Test: NaN C values are not part of the history and carry no flag."""
    idx = pd.date_range("2012-01-02", periods=262, freq="B")
    v = np.ones(262)
    v[5] = np.nan
    h = R.heavy_flags(pd.Series(v, index=idx))
    assert math.isnan(h.iloc[5])
    assert math.isnan(h.iloc[250])  # only 249 valid values before it
    assert h.iloc[251] == 1.0  # ties: C equal to the quantile is heavy


# ---- calendar -------------------------------------------------------------------------------


def test_proxy_business_days() -> None:
    """Test: the proxy drops holidays, Good Friday, Black Friday, Dec 24; keeps Columbus."""
    d = set(R.proxy_business_days(date(2009, 1, 1), date(2009, 12, 31)))
    assert date(2009, 1, 1) not in d
    assert date(2009, 4, 10) not in d  # Good Friday
    assert date(2009, 11, 27) not in d  # day after Thanksgiving
    assert date(2009, 12, 24) not in d
    assert date(2009, 10, 12) in d  # Columbus Day
    assert date(2009, 11, 11) in d  # Veterans Day
    assert date(2009, 1, 19) not in d  # MLK
    assert all(x.weekday() < 5 for x in d)


# ---- clock and direction --------------------------------------------------------------------


def _tape(d: date, bars: dict[str, float]) -> object:
    return R.Tape(
        ts=np.array([_ns(d, k) for k in bars], dtype=np.int64),
        cl=np.array(list(bars.values()), dtype=float),
        sess=np.full(len(bars), R.day_num(d), np.int64),
    )


def test_ny_clock_follows_daylight_saving() -> None:
    """Test: 10:30 New York is 15:30 UTC in winter and 14:30 UTC in summer."""
    w = R.ny_ts(np.array([R.day_num(date(2015, 1, 6))]), R.hms("10:30"))[0]
    s = R.ny_ts(np.array([R.day_num(date(2015, 7, 7))]), R.hms("10:30"))[0]
    assert datetime.fromtimestamp(w / NS, UTC).hour == 15
    assert datetime.fromtimestamp(s / NS, UTC).hour == 14


def test_px_before_uses_bars_starting_before_t() -> None:
    """Test: the bar labelled 10:30 is not 'before 10:30'."""
    d = date(2015, 7, 7)
    tape = _tape(d, {"10:28": 100.0, "10:29": 101.0, "10:30": 102.0})
    p, _ = R.px_before(tape, np.array([R.day_num(d)]), np.array([_ns(d, "10:30")]))
    assert p[0] == 101.0


def test_short_arm_earns_when_price_falls() -> None:
    """Test: H1 (short ZN 10:30-12:30) gains on a price fall; S1 (long) gains on a rise."""
    d = date(2015, 7, 7)
    days = np.array([R.day_num(d)])
    px = {k: np.array([np.nan]) for k in R.CLOCKS}
    tb = {k: np.array([-1], dtype=np.int64) for k in R.CLOCKS}
    for k, v in {"1030": 126.0, "1230": 125.5, "1400": 125.0, "1500": 125.25}.items():
        px[k] = np.array([v])
        tb[k] = np.array([_ns(d, f"{k[:2]}:{k[2:]}") - 60 * NS])
    ck = R.Clocks(days=days, px=px, tb=tb)
    h1 = R.arm_moves(ck, R.ARMS[0], [d])["gross"].iloc[0]
    s1 = R.arm_moves(ck, R.ARMS[1], [d])["gross"].iloc[0]
    assert h1 == pytest.approx(1e4 * 0.5 / 126.0 / 6.3)
    assert s1 == pytest.approx(1e4 * 0.25 / 125.0 / 6.3)


def test_no_bar_after_entry_gives_zero_gross() -> None:
    """Test: if the exit bar is the entry bar, gross is zero."""
    d = date(2015, 7, 7)
    t = np.array([_ns(d, "10:00")])
    px = {k: np.array([126.0]) for k in R.CLOCKS}
    tb = {k: t.copy() for k in R.CLOCKS}
    ck = R.Clocks(days=np.array([R.day_num(d)]), px=px, tb=tb)
    assert R.arm_moves(ck, R.ARMS[0], [d])["gross"].iloc[0] == 0.0


# ---- statistics -----------------------------------------------------------------------------


def test_floored_t_is_at_most_iid_t() -> None:
    """Test: the floored t never exceeds the iid t in absolute value."""
    rng = np.random.default_rng(3)
    x = rng.normal(0.1, 1.0, 500)
    assert abs(R.floored_t(x)) <= abs(R.iid_t(x)) + 1e-12


def test_holm_known_answer() -> None:
    """Test: Holm on (0.01, 0.02, 0.04, 0.5)."""
    h = R.holm({"a": 0.01, "b": 0.02, "c": 0.04, "d": 0.5})
    assert h == {"a": 0.04, "b": 0.06, "c": 0.08, "d": 0.5}


# ---- outputs --------------------------------------------------------------------------------


def test_results_sealed_and_trials_complete() -> None:
    """Test: results.json says the latest date loaded is before 2025; trials have no nulls."""
    res = R.OUT / "results.json"
    if not res.exists():
        pytest.skip("results.json not written yet")
    r = json.loads(res.read_text())
    assert date.fromisoformat(r["max_date_loaded"]) < date(2025, 1, 1)
    ids = {a.cid for a in R.ARMS}
    for line in (R.OUT / "trials.jsonl").read_text().splitlines():
        row = json.loads(line)
        assert None not in row.values()
        assert row["candidate_id"] in ids
        assert row["run_id"] == "claude-r0-20261209"
        assert row["cost_id"] == "desk-v1"
        assert row["status"] == "ok"
        assert row["sample"] in {"development", "validation", "recent"}
