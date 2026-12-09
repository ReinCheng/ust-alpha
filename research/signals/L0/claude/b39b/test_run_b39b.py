"""Known-answer tests of the L0 batch-39 screen B (``run_b39b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b39b -q``. Synthetic data only. The tests
fix the seal, the EDGAR reader and de-duplication, the shelf look-back, C(D), the heavy rank, the
business-day calendar, the clock, P&L units and signs, exclusions and the statistics helpers.
"""

import importlib.util
import math
import sys
from datetime import date, time, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b39b.py"
    spec = importlib.util.spec_from_file_location("l0b39b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def test_guard_raises_at_seal() -> None:
    """The guard raises on a date on or after 2025-01-01."""
    R.guard([date(2024, 12, 31)], "t")
    with pytest.raises(R.SealError):
        R.guard([date(2024, 12, 31), date(2025, 1, 1)], "t")


def test_read_filings_seal_and_dedup(tmp_path: Path) -> None:
    """Sealed rows are dropped, exact (form, file_name) duplicates removed, quoted commas kept."""
    f = tmp_path / "e.csv"
    f.write_text(
        "# source: x\n"
        "form,company,cik,date_filed,file_name\n"
        'FWP,"BANK, INC",1,2024-12-31,a.txt\n'
        'FWP,"BANK, INC",1,2024-12-31,a.txt\n'
        "424B2,OTHER,2,2024-12-30,b.txt\n"
        "FWP,OTHER,2,2025-01-02,c.txt\n"
    )
    out = R.read_filings(f, chunk=2)
    assert out.counts["rows_read"] == 4
    assert out.counts["rows_sealed_dropped"] == 1
    assert out.counts["duplicate_form_file_rows_dropped"] == 1
    assert out.cik.tolist() == [1, 2]
    assert out.fwp.tolist() == [True, False]
    assert max(R.from_eday(int(k)) for k in out.day) < R.SEAL


def test_read_filings_rejects_bad_form(tmp_path: Path) -> None:
    """A form outside the kept four raises."""
    f = tmp_path / "e.csv"
    f.write_text("# x\nform,company,cik,date_filed,file_name\nS-1,A,1,2020-01-02,a.txt\n")
    with pytest.raises(ValueError, match="unexpected forms"):
        R.read_filings(f)


def test_shelf_counts_window() -> None:
    """Rows dated D-91..D-1 count; D itself and D-92 do not."""
    d = R.eday(date(2020, 6, 1))
    days = np.array([d, d - 1, d - 91, d - 92, d - 50], dtype=np.int64)
    cik = np.array([7, 7, 7, 7, 8], dtype=np.int64)
    got = R.shelf_counts(cik, days, np.array([7, 8, 9]), np.array([d, d, d]))
    assert got.tolist() == [2, 1, 0]


def _filings(rows: list[tuple[int, int, bool]]) -> object:
    cik, day, fwp = zip(*rows, strict=True)
    return R.Filings(
        cik=np.array(cik, dtype=np.int64),
        day=np.array(day, dtype=np.int64),
        fwp=np.array(fwp, dtype=bool),
        counts={},
    )


def test_supply_count_excludes_shelves_and_counts_distinct() -> None:
    """C counts distinct FWP CIKs; a CIK with 51 rows in the look-back is excluded, 50 is not."""
    d0 = R.eday(date(2015, 1, 2))
    d = d0 + 100
    rows: list[tuple[int, int, bool]] = [(99, d0, False)]  # anchors the first day
    rows += [(1, d - 10, False)] * 51  # shelf: 51 rows
    rows += [(2, d - 10, False)] * 50  # 50 rows: kept
    rows += [(1, d, True), (2, d, True), (2, d, True), (3, d, True), (4, d, False)]
    sup = R.supply_count(_filings(rows))
    assert sup.first_defined == d0 + 91
    assert sup.c[d] == 2  # CIK 2 and 3; CIK 1 excluded; CIK 4 not an FWP
    assert sup.excluded_filers[d] == 1
    assert sup.fwp_rows[d] == 4
    assert sup.fwp_rows_excluded[d] == 1


def test_rank_heavy_midrank_and_ties() -> None:
    """P uses the previous n values with ties counted half; heavy needs p >= 0.8 and C > 0."""
    hist = [float(x) for x in range(10)]  # 0..9
    p, heavy = R.rank_heavy([*hist, 8.0, 9.5, 7.0], n=10)
    assert math.isnan(p[9])
    assert p[10] == pytest.approx(8.5 / 10)  # below: 0..7 (8), equal: 8 (1)
    assert bool(heavy[10])
    assert p[11] == pytest.approx(1.0)  # previous 1..9 and 8 are all below
    assert not bool(heavy[12])
    _, h0 = R.rank_heavy([0.0] * 11, n=10)
    assert not h0.any()


def test_rank_requires_full_history() -> None:
    """A NaN in the look-back leaves the day unranked."""
    p, _ = R.rank_heavy([math.nan, *[1.0] * 10], n=10)
    assert math.isnan(p[10])


def test_business_days_pre_calendar() -> None:
    """Weekdays before the first session minus the listed closures, then the sessions."""
    sess = [date(2010, 6, 8), date(2010, 6, 9)]
    got = R.business_days(sess, date(2010, 3, 29))
    assert date(2010, 4, 2) not in got  # Good Friday
    assert date(2010, 4, 3) not in got  # Saturday
    assert date(2010, 6, 7) in got
    assert got[-2:] == sess


def test_build_days_next_and_undefined() -> None:
    """C is NaN before the first defined day; nxt is the next business day."""
    b = [date(2020, 1, 1) + timedelta(days=i) for i in range(5)]
    sup = R.Supply(
        c={R.eday(b[2]): 3},
        excluded_filers={},
        fwp_rows={},
        fwp_rows_excluded={},
        excluded_ciks={},
        any_filing_days=frozenset(),
        first_defined=R.eday(b[1]),
    )
    days = R.build_days(b, sup)
    assert math.isnan(days[0].c)
    assert days[1].c == 0.0
    assert days[2].c == 3.0
    assert days[0].nxt == b[1]
    assert days[4].nxt is None


def _bars(day: date, rows: list[tuple[time, float, int]], iid: int = 5) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ts": [R.ny_ns(day, t) for t, _, _ in rows],
            "iid": [iid] * len(rows),
            "close": [c for _, c, _ in rows],
            "volume": [v for _, _, v in rows],
            "session": [day] * len(rows),
        }
    )


def test_marks_strictly_before_and_stale() -> None:
    """The bar starting at T is not used; zero volume skipped; older than 300 s is missing."""
    d = date(2016, 3, 15)  # EDT
    f = _bars(
        d,
        [
            (time(10, 29, 58), 100.0, 1),
            (time(10, 29, 59), 101.0, 0),
            (time(10, 30, 0), 102.0, 3),
            (time(12, 20, 0), 103.0, 2),
        ],
    )
    m = R.marks_from_bars(f, {"1030": time(10, 30), "1230": time(12, 30)})
    assert R.mark(m, d, 5, "1030") == 100.0
    assert math.isnan(R.mark(m, d, 5, "1230"))
    assert math.isnan(R.mark(m, d, 9, "1030"))


def test_ny_clock_is_dst_aware() -> None:
    """10:30 New York is 15:30 UTC in winter and 14:30 UTC in summer."""
    w = pd.Timestamp(R.ny_ns(date(2016, 1, 5), time(10, 30)), tz="UTC")
    s = pd.Timestamp(R.ny_ns(date(2016, 7, 5), time(10, 30)), tz="UTC")
    assert (w.hour, s.hour) == (15, 14)


def _day(d: date, nxt: date, heavy: bool = True) -> object:
    return R.Day(d=d, c=10.0, p=0.9 if heavy else 0.1, heavy=heavy, nxt=nxt)


def test_arm_trades_sign_units_and_exclusions() -> None:
    """Short H1 earns when price falls; FOMC and auction days are skipped; missing mark skipped."""
    d1, d2, d3, d4 = date(2016, 3, 14), date(2016, 3, 15), date(2016, 3, 16), date(2016, 3, 17)
    marks = pd.DataFrame(
        {"1030": [100.0, 100.0], "1230": [99.0, math.nan]},
        index=pd.MultiIndex.from_tuples([(d2, 5), (d4, 5)], names=["session", "iid"]),
    )
    front = pd.Series([5, 5, 5, 5], index=[d1, d2, d3, d4])
    days = [_day(d1, d2), _day(d2, d3), _day(d3, d4), _day(d4, d4, heavy=False)]
    arm = R.ARMS[0]
    trades, skipped = R.arm_trades(
        arm, days, marks, front, {"fomc": frozenset({d3}), "auction": frozenset()}
    )
    assert len(trades) == 1
    assert trades[0].day == d2
    assert trades[0].gross == pytest.approx(0.01 * 1e4 / 6.3)
    assert skipped[("development", "fomc")] == 1
    assert skipped[("development", "missing_mark")] == 1


def test_tick_stress_known_answer() -> None:
    """One ZN tick at par is 1/64 / 100 * 1e4 / 6.3 bp; fee adds USD 1.25 over USD 63 per bp."""
    got = R.tick_stress_bp("ZN", 100.0)
    assert got == pytest.approx(2 * ((1 / 64) / 100 * 1e4 / 6.3 + 1.25 / 63.0))


def test_floored_t_and_ledger() -> None:
    """The floored t never exceeds the iid t; the ledger books on the trade day."""
    rng = np.random.default_rng(3)
    x = rng.normal(0.1, 1.0, 500)
    iid = float(x.mean() / (x.std(ddof=1) / math.sqrt(x.size)))
    assert abs(R.floored_t(x)) <= abs(iid) + 1e-12
    s = [date(2020, 1, 2), date(2020, 1, 3)]
    t = [R.Trade(day=s[1], gross=1.0, stress_rt=0.0, side=-1)]
    assert R.ledger(t, s, np.array([0.5])).tolist() == [0.0, 0.5]
    with pytest.raises(ValueError, match="not in the ledger"):
        R.ledger([R.Trade(day=date(2020, 1, 6), gross=1.0, stress_rt=0.0, side=-1)], s, [1.0])


def test_holm_and_top_share() -> None:
    """Holm adjusts in order with the running max; top share undefined when total <= 0."""
    h = R.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.5})
    assert h["a"] == pytest.approx(0.04)
    assert h["c"] == pytest.approx(0.09)
    assert h["b"] == pytest.approx(0.09)
    assert h["d"] == pytest.approx(0.5)
    assert R.top_share(np.array([3.0, 1.0, -1.0]), k=1) == pytest.approx(1.0)
    assert math.isnan(R.top_share(np.array([-1.0, 0.5])))


def test_eom_proxy_books_last_three_sessions() -> None:
    """Only E-2, E-1 and E carry a return, on the day's front against its previous 15:00 mark."""
    s = [date(2016, 1, 25) + timedelta(days=i) for i in range(5)]  # 25..29 Jan, 29 = E
    s.append(date(2016, 2, 1))
    front = pd.Series([5] * 6, index=s)
    px = [100.0, 101.0, 102.0, 103.0, 104.0, 105.0]
    marks = pd.DataFrame(
        {"1500": px}, index=pd.MultiIndex.from_tuples([(d, 5) for d in s], names=["session", "iid"])
    )
    out = R.eom_proxy(s, front, marks)
    assert out[0] == 0.0
    assert out[1] == 0.0
    assert out[2] == pytest.approx(R.yield_bp(101.0, 102.0, 6.3))
    assert out[4] == pytest.approx(R.yield_bp(103.0, 104.0, 6.3))
    assert out[5] == pytest.approx(R.yield_bp(104.0, 105.0, 6.3))  # the only February session


def test_l0_gate_and_admission_fail_closed() -> None:
    """Missing statistics fail every rule rather than pass."""
    dev = {"events": 120, "net_bp_per_event": None, "net_sd_bp": None}
    subs = {k: {"net_bp_per_event": None} for k in R.SUBPERIODS}
    g = R.l0_gate(dev, subs)
    assert not g["pass"]
    assert g["rules"]["dev_events_ge_100"]
    a = R.admission({"development": {}, "validation": {}, "recent": {}}, math.nan)
    assert not a["book_candidate"]
