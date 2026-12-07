"""Tests of the OPS-1 buyback holdout code (``holdout_ops1.py``); no holdout data is read.

Run: ``uv run --locked python -m pytest research/signals/OPS-1/test_holdout_ops1.py -q``.

Known answers on synthetic buyback rows and synthetic markets (bucket parsing, coverage, the exit
bar, the R1 filter, the decision rule, the run guards), the real bucket strings of the buyback
table (strings only), and two tests on the pre-2023 round-2 extract ``data/studies/ops1``: the
shared pair code reproduces the round-2 validation numbers in ``claude_r2/results.json``, and the
whole holdout pipeline runs end to end on synthetic buyback rows dated 2021-2022 (validation).
Both skip cleanly when the extract or its desk table is absent.
"""

import datetime as dt
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost

NY = ZoneInfo("America/New_York")
HERE = Path(__file__).resolve().parent
OPS1_EXTRACT = DATA_DIR / "studies" / "ops1"
BUYBACK_TABLE = DATA_DIR / "ops" / "tsy_buybacks.csv"
R2_RESULTS = HERE / "claude_r2" / "results.json"


def _load() -> ModuleType:
    path = HERE / "holdout_ops1.py"
    spec = importlib.util.spec_from_file_location("ops1_holdout_under_test", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load()
B, R = H.B, H.R

MON, TUE, WED = dt.date(2025, 6, 9), dt.date(2025, 6, 10), dt.date(2025, 6, 11)
DELIVERY = dt.date(2025, 9, 1)  # every root's front on these days: the September 2025 contract


def _row(day: dt.date, bucket: str, **kw: str) -> dict[str, str]:
    """One buyback row as the extract stores it (strings)."""
    return {
        "operation_date": str(day),
        "operation_close_time_est": kw.get("close", "02:00 PM"),
        "operation_type": kw.get("op_type", "Liquidity Support"),
        "security_type": kw.get("security_type", "Nominal Coupons"),
        "maturity_bucket": bucket,
        "total_par_amt_accepted": kw.get("par", "1500000000.00"),
    }


def _frame(*rows: dict[str, str]) -> pd.DataFrame:
    return pd.DataFrame(list(rows))


def _bars(points: list[tuple[dt.date, str, float]]) -> Any:
    """Round-1 ``Bars`` from (session, HH:MM New York, close) points."""
    pts = sorted(points, key=lambda p: pd.Timestamp(f"{p[0]} {p[1]}", tz=NY))
    stamps = [pd.Timestamp(f"{d} {hm}", tz=NY) for d, hm, _ in pts]
    ts = np.array([s.tz_convert("UTC").value for s in stamps], dtype=np.int64)
    close = np.array([c for _, _, c in pts], dtype=float)
    session = np.array([np.datetime64(d, "D") for d, _, _ in pts])
    mark_ok = np.array(
        [s.hour == 14 and s.date() == d for s, (d, _, _) in zip(stamps, pts, strict=True)]
    )
    return B.make_bars(ts, close, session, mark_ok)


def _market(bars: dict[str, Any] | None = None) -> Any:
    """Six roots, each front = its September 2025 contract on MON, TUE and WED."""
    contracts = {
        f"{r}U5": B.Contract(
            key=f"{r}U5", root=r, symbol=f"{r}U5", delivery_first_day=DELIVERY, tick=1 / 64
        )
        for r in B.ROOTS
    }
    front = {(r, d): f"{r}U5" for r in B.ROOTS for d in (MON, TUE, WED)}
    return B.Market(
        bars=bars or {}, contracts=contracts, front=front, sessions=frozenset({MON, TUE, WED})
    )


# --------------------------------------------------------------------------------------------
# Bucket parsing
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("bucket", "months"),
    [
        ("7.5Y to 30Y", (90, 360)),
        ("20Y to 30Y", (240, 360)),
        ("6Mo to 2Y", (6, 24)),
        ("1Mo to 2Y", (1, 24)),
        ("1Y to 7.5Y", (12, 90)),
        ("10Y to 20Y", (120, 240)),
    ],
)
def test_parse_bucket_known_answers(bucket: str, months: tuple[int, int]) -> None:
    """Months from the operation date; years are 12 months, 7.5Y is 90."""
    assert H.parse_bucket(bucket) == months


@pytest.mark.parametrize("bad", ["null", "", "2Y to 1Y", "0.3Y to 2Y", "1.5Mo to 2Y", "2Y-3Y"])
def test_parse_bucket_refuses_bad_strings(bad: str) -> None:
    """Unparseable, reversed or fractional-month buckets are errors, never skipped."""
    with pytest.raises(ValueError, match=r"maturity_bucket|months"):
        H.parse_bucket(bad)


def test_real_bucket_strings_all_parse() -> None:
    """Every distinct bucket string in the buyback table parses (strings only are read)."""
    if not BUYBACK_TABLE.is_file():
        pytest.skip("buyback table absent")
    col = pd.read_csv(
        BUYBACK_TABLE, comment="#", dtype=str, keep_default_na=False, usecols=["maturity_bucket"]
    )["maturity_bucket"]
    strings = sorted(set(col) - {"null"})
    assert {"7.5Y to 30Y", "20Y to 30Y", "1Mo to 2Y"} <= set(strings)
    for s in strings:
        lo, hi = H.parse_bucket(s)
        assert 0 < lo < hi <= 360


def test_bucket_range_calendar_months() -> None:
    """Ranges are calendar months from the operation date, month ends clamped."""
    assert H.bucket_range(TUE, "7.5Y to 30Y") == (dt.date(2032, 12, 10), dt.date(2055, 6, 10))
    assert H.bucket_range(dt.date(2024, 5, 31), "1Mo to 2Y") == (
        dt.date(2024, 6, 30),
        dt.date(2026, 5, 31),
    )
    assert H.add_calendar_months(dt.date(2023, 8, 31), 6) == dt.date(2024, 2, 29)


# --------------------------------------------------------------------------------------------
# Adapter: filter, coverage, combination of a day's buybacks
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "kw",
    [
        {"security_type": "TIPS"},
        {"op_type": "Small Value"},
        {"par": "0.00"},
        {"par": "null"},
    ],
)
def test_filter_violations_are_errors(kw: dict[str, str]) -> None:
    """A row failing the HOLDOUT.md filter stops the run."""
    with pytest.raises(ValueError, match="filter"):
        H.buyback_ops(_frame(_row(TUE, "20Y to 30Y", **kw)), (MON, WED))


def test_filter_window() -> None:
    """A row outside the window is an error."""
    with pytest.raises(ValueError, match="filter"):
        H.buyback_ops(_frame(_row(TUE, "20Y to 30Y")), (WED, WED))


def test_ops_fields() -> None:
    """Buyback -> Op: range from the date, exit clock, direction +1, type and bucket kept."""
    by_day, meta = H.buyback_ops(
        _frame(_row(TUE, "20Y to 30Y"), _row(WED, "1Mo to 2Y", op_type="Cash Management")),
        (MON, WED),
    )
    (o,) = by_day[TUE]
    assert (o.start, o.end) == (dt.date(2045, 6, 10), dt.date(2055, 6, 10))
    assert (o.direction, o.close) == (1, dt.time(14, 0))
    assert meta[o.op_id] == H.Meta(op_type="Liquidity Support", bucket="20Y to 30Y")
    assert meta[by_day[WED][0].op_id].op_type == "Cash Management"


@pytest.mark.parametrize(
    ("buckets", "pairs"),
    [
        (["20Y to 30Y"], {("UB", "ZB")}),
        (["10Y to 20Y"], {("ZB", "TN")}),
        (["1Mo to 2Y"], {("ZT", "ZF")}),
        (["7Y to 10Y"], {("TN", "ZN")}),
        (["5Y to 7Y"], {("ZN", "ZF")}),
        (["3Y to 5Y"], {("ZF", "ZN")}),
        (["7.5Y to 30Y"], {("TN", "ZN"), ("ZB", "ZN"), ("UB", "ZN")}),
        (["10Y to 20Y", "20Y to 30Y"], {("ZB", "TN"), ("UB", "TN")}),
    ],
)
def test_coverage_and_hedge(buckets: list[str], pairs: set[tuple[str, str]]) -> None:
    """Sector map S_F (Sept-2025 fronts + minimum term) against the bucket ranges of TUE.

    S_ZT 2027-06-01, S_ZF 2029-11-01, S_ZN 2032-03-01, S_TN 2035-02-01, S_ZB 2040-09-01,
    S_UB 2050-09-01. Buybacks of one day are combined; the hedge is the nearest uncovered future.
    """
    by_day, _ = H.buyback_ops(_frame(*(_row(TUE, b) for b in buckets)), (MON, WED))
    specs, skipped, _ = B.day_pairs(TUE, by_day[TUE], _market())
    assert {(s.f, s.g) for s in specs} == pairs
    assert not skipped
    assert all(s.direction == 1 for s in specs)


def test_two_to_three_year_bucket_covers_nothing() -> None:
    """2Y to 3Y on TUE (2027-06-10..2028-06-10) holds no future's sector: no pair."""
    by_day, _ = H.buyback_ops(_frame(_row(TUE, "2Y to 3Y")), (MON, WED))
    specs, _, cover = B.day_pairs(TUE, by_day[TUE], _market())
    assert specs == []
    assert next(iter(cover.values())) == []


def test_exit_clock_is_the_latest_close_of_the_covering_buybacks() -> None:
    """Two buybacks covering UB on one day: the exit is the later close time."""
    rows = _frame(_row(TUE, "20Y to 30Y"), _row(TUE, "10Y to 30Y", close="02:05 PM"))
    by_day, _ = H.buyback_ops(rows, (MON, WED))
    specs, _, _ = B.day_pairs(TUE, by_day[TUE], _market())
    ub = next(s for s in specs if s.f == "UB")
    assert ub.exit_clock == dt.time(14, 5)
    assert len(ub.op_ids) == 2


# --------------------------------------------------------------------------------------------
# Exit-time mapping
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "clock"),
    [("02:00 PM", dt.time(14, 0)), ("11:00 AM", dt.time(11, 0)), ("02:05 PM", dt.time(14, 5))],
)
def test_parse_close_time(text: str, clock: dt.time) -> None:
    """Close times are New York clock times."""
    assert H.parse_close_time(text) == clock


@pytest.mark.parametrize("day", [dt.date(2025, 1, 14), dt.date(2025, 7, 15)])
def test_exit_bar_is_the_one_starting_a_minute_before_the_close(day: dt.date) -> None:
    """Close 14:00 New York (winter and summer): the 13:59 bar; 14:05 with no 14:04 bar: the
    last bar starting in the 15 minutes before it; 11:00: the 10:59 bar.
    """  # noqa: D205
    pts = [(day, hm, px) for hm, px in (("10:59", 1.0), ("13:58", 2.0), ("13:59", 3.0))]
    pts += [(day, "14:00", 4.0), (day, "14:01", 5.0)]
    bars = _bars(pts)
    assert B.bar_close_before(bars, day, H.parse_close_time("02:00 PM")) == 3.0
    assert B.bar_close_before(bars, day, H.parse_close_time("02:05 PM")) == 5.0
    assert B.bar_close_before(bars, day, H.parse_close_time("11:00 AM")) == 1.0
    assert math.isnan(B.bar_close_before(bars, day, dt.time(16, 0)))  # nothing in 15:45-15:59


# --------------------------------------------------------------------------------------------
# The two rules on a synthetic market
# --------------------------------------------------------------------------------------------


def _session(day: dt.date, base: float, *, exit_px: float) -> list[tuple[dt.date, str, float]]:
    return [(day, "08:59", base), (day, "13:59", exit_px), (day, "14:59", base + 0.5)]


def _synthetic() -> tuple[Any, dict[str, Any], dict[str, float]]:
    """Bars for all roots on MON, TUE, WED; UB rises into TUE's close, ZB into WED's."""
    exits = {"ZT": 100.0, "ZF": 100.0, "ZN": 100.0, "TN": 100.0, "ZB": 100.2, "UB": 100.4}
    bars = {
        f"{r}U5": _bars(
            _session(MON, 99.5, exit_px=100.0)  # MON 14:59 mark = 100.0
            + _session(TUE, 99.8, exit_px=exits[r] if r == "UB" else 100.1)
            + _session(WED, 99.8, exit_px=exits[r] if r == "ZB" else 100.05)
        )
        for r in B.ROOTS
    }
    cost = {
        r: desk_cost.DeskCost(
            name=r, c1_bp=0.05, c2_bp_per_k=0.0, dv01_min_k=1.0, dv01_max_k=10.0, root=r
        )
        for r in B.ROOTS
    }
    return _market(bars), cost, exits


def test_h1_and_r1_known_answers() -> None:
    """H1 holds both days' pairs; R1 only the UB pair; gross from the marks and exit bars."""
    mkt, cost, _ = _synthetic()
    rows = _frame(_row(TUE, "20Y to 30Y"), _row(WED, "10Y to 20Y"))
    by_day, _ = H.buyback_ops(rows, (MON, WED))
    ev = H.evaluate(by_day, mkt, cost, window="holdout", span=(MON, WED))
    h1, r1 = ev.frames["H1"], ev.frames["R1"]
    assert list(zip(h1["f"], h1["g"], strict=True)) == [("UB", "ZB"), ("ZB", "TN")]
    assert list(r1["f"]) == ["UB"]
    # TUE: entry MON 14:59 (100.0, both legs); exit TUE 13:59: UB 100.4, ZB 100.1.
    want_ub = 1e4 * 0.004 / 18.5 - 1e4 * 0.001 / 13.5
    assert r1["gross_bp"].iloc[0] == pytest.approx(want_ub)
    # WED: entry TUE 14:59 (100.3); exit WED 13:59: ZB 100.2, TN 100.05.
    want_zb = 1e4 * (100.2 - 100.3) / 100.3 / 13.5 - 1e4 * (100.05 - 100.3) / 100.3 / 8.4
    assert h1["gross_bp"].iloc[1] == pytest.approx(want_zb)
    assert r1["desk_cost_bp"].iloc[0] == pytest.approx(4 * 0.05)
    assert max(ev.rebuild_gap_bp.values()) <= 1e-9
    d = H.decision(r1, ev.days, 1.0)
    assert d["stats"]["pairs"] == 1
    assert d["stats"]["eligible_days"] == 2  # WED counts zero for R1
    assert d["mean_net_bp_per_pair_desk"] == pytest.approx(want_ub - 0.2)


def test_select_r1_keeps_only_ub_purchases() -> None:
    """R1 is H1 restricted to purchased future UB (any hedge)."""
    frame = pd.DataFrame({"f": ["UB", "ZB", "UB", "TN"], "g": ["ZB", "TN", "TN", "ZN"]})
    out = H.select_r1(frame)
    assert list(out["f"]) == ["UB", "UB"]
    assert list(out["g"]) == ["ZB", "TN"]
    assert len(H.select_r1(frame[frame["f"] != "UB"])) == 0


# --------------------------------------------------------------------------------------------
# Decision rule and guards
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mean", "t", "verdict"),
    [
        (-0.1, 3.0, "reject"),
        (0.0, 2.0, "reject"),
        (math.nan, 2.0, "reject"),
        (0.1, 1.0, "validated"),
        (0.1, 2.5, "validated"),
        (0.1, 0.99, "watch"),
        (0.1, -1.0, "watch"),
        (0.1, math.nan, "watch"),
    ],
)
def test_decision_rule(mean: float, t: float, verdict: str) -> None:
    """Section 7.4: mean <= 0 rejects; t >= 1.0 validates; otherwise watch."""
    assert H.decide(mean, t) == verdict


def test_guard_needs_the_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Without --run-holdout-once nothing runs."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    assert H.main([]) == 2
    assert not any(tmp_path.iterdir())


def test_guard_refuses_a_second_run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An existing results.json stops the run before any data or git is touched."""
    (tmp_path / "results.json").write_text("{}")
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", lambda *a: pytest.fail("git reached"))
    monkeypatch.setattr(H, "run", lambda *a, **k: pytest.fail("run reached"))
    assert H.main(["--run-holdout-once"]) == 2
    assert (tmp_path / "results.json").read_text() == "{}"
    assert H.refusal(["--run-holdout-once"], tmp_path / "results.json") is not None
    assert H.refusal(["--run-holdout-once"], tmp_path / "absent.json") is None


def test_run_refuses_the_holdout_window_outside_main(tmp_path: Path) -> None:
    """run() on the holdout window needs main's confirmation (no data is opened)."""
    with pytest.raises(PermissionError):
        H.run(tmp_path / "nowhere")


def test_committed_paths_exist() -> None:
    """The files the run requires to be committed are real paths."""
    root = HERE.parents[2]
    assert all((root / p).is_file() for p in H.COMMITTED)


# --------------------------------------------------------------------------------------------
# Pre-2023 round-2 extract: reconciliation and an end-to-end run on synthetic buybacks
# --------------------------------------------------------------------------------------------


def _need_extract() -> None:
    if not (OPS1_EXTRACT / "MANIFEST.json").is_file():
        pytest.skip("OPS-1 round-2 extract absent")
    if not (OPS1_EXTRACT / "desk_cost.toml").is_file():
        pytest.skip("desk cost table absent from the extract")


@pytest.fixture(scope="module")
def ops1_market() -> Any:
    """The round-1 market of the pre-2023 extract, loaded through the holdout reader."""
    _need_extract()
    return H.load_market(OPS1_EXTRACT)


@pytest.mark.localdata
def test_shared_code_reproduces_round2_validation(ops1_market: Any) -> None:
    """Holdout pipeline (pricing loop, round-2 scoring, R1 filter, decision statistics) on the
    validation operations equals round 2's recorded validation numbers for H1 and R1.
    """  # noqa: D205
    win = {
        k: (dt.date.fromisoformat(v[0]), dt.date.fromisoformat(v[1]))
        for k, v in json.loads((OPS1_EXTRACT / "MANIFEST.json").read_text())["windows"].items()
        if k in {"development", "validation"}
    }
    cost = desk_cost.load(OPS1_EXTRACT / "desk_cost.toml")
    by_day, _ = B.eligible_ops(H.load_tsy_ops(OPS1_EXTRACT), win)
    val = {d: o for d, o in by_day.items() if B.window_of(d, win) == "validation"}
    ev = H.evaluate(val, ops1_market, cost, window="validation", span=win["validation"])
    recorded = json.loads(R2_RESULTS.read_text())["variants"]
    years = B.window_years(win, "validation")
    for rule in ("H1", "R1"):
        got = H.decision(ev.frames[rule], ev.days, years)
        want = recorded[rule]["validation"]
        for key, value in want.items():
            assert got["stats"][key] == pytest.approx(value, rel=1e-9, abs=1e-12), (rule, key)
        assert got["verdict"] == H.decide(want["net_bp_per_pair_desk"], want["nw_t_daily_desk"])
    assert max(ev.rebuild_gap_bp.values()) <= 1e-9


def _fake_extract(
    tmp: Path, days: list[dt.date]
) -> tuple[tuple[dt.date, dt.date], tuple[str, str]]:
    """A holdout-shaped extract: links to pre-2023 data plus synthetic 2021-2022 buyback rows."""
    for name in ("bars_1m", "rolls.parquet", "instruments.parquet", "sessions.parquet"):
        (tmp / name).symlink_to(OPS1_EXTRACT / name)
    (tmp / "desk_cost.toml").symlink_to(OPS1_EXTRACT / "desk_cost.toml")
    buckets = ["20Y to 30Y", "10Y to 20Y", "1Mo to 2Y", "7Y to 10Y", "5Y to 7Y", "2Y to 3Y"]
    rows = [
        _row(
            d,
            buckets[i % len(buckets)],
            op_type="Cash Management" if i % 7 == 0 else "Liquidity Support",
            close="11:00 AM" if i == 3 else "02:00 PM",
        )
        for i, d in enumerate(days)
    ]
    (tmp / "ops").mkdir()
    pd.DataFrame(rows).to_csv(tmp / "ops" / "buybacks_events.csv", index=False)
    pd.DataFrame(rows).to_csv(tmp / "ops" / "buybacks_all_span.csv", index=False)
    (tmp / "calendars").mkdir()
    auc = pd.DataFrame(
        {
            "auction_date": [str(days[0]), str(days[1])],
            "security_type": ["Note", "Bond"],
            "inflation_index_security": ["No", "Yes"],
            "floating_rate": ["No", "No"],
        }
    )
    auc.to_csv(tmp / "calendars" / "coupon_auctions.csv", index=False)
    window = (dt.date(2021, 1, 1), dt.date(2022, 12, 31))
    span = ("2020-12-01", "2022-12-31")
    manifest = {
        "study": "OPS-1 holdout",
        "span": list(span),
        "windows": {"holdout": [str(window[0]), str(window[1])]},
        "counts": {},
    }
    (tmp / "MANIFEST.json").write_text(json.dumps(manifest))
    return window, span


@pytest.mark.localdata
def test_pipeline_end_to_end_on_synthetic_buybacks(tmp_path: Path) -> None:
    """run() and report_md() on a holdout-shaped extract of validation data (Wednesdays
    2021-02..2022-11).
    """  # noqa: D205
    _need_extract()
    days = [d.date() for d in pd.date_range("2021-02-03", "2022-11-23", freq="W-WED")]
    window, span = _fake_extract(tmp_path, days)
    res = H.run(tmp_path, window, span)
    assert res["events"]["eligible_days"] == len(days)
    assert set(res["decision"].values()) <= {"reject", "watch", "validated"}
    h1, r1 = res["rules"]["H1"], res["rules"]["R1"]
    assert h1["stats"]["eligible_days"] == r1["stats"]["eligible_days"] == len(days)
    assert set(r1["by_future"]) <= {"UB"}
    assert (
        0 < r1["stats"]["pairs"] <= res["events"]["covered_futures_by_bucket"]["20Y to 30Y"]["UB"]
    )
    assert set(h1["by_year"]) == {"2021", "2022"}
    assert set(h1["by_operation_type"]) == {"Cash Management", "Liquidity Support"}
    assert set(h1["by_bucket"]) == {
        "20Y to 30Y",
        "10Y to 20Y",
        "1Mo to 2Y",
        "7Y to 10Y",
        "5Y to 7Y",
        "2Y to 3Y",
    }
    assert h1["auction_days"]["coupon auction day"]["eligible_days"] == 1  # the TIPS day is not
    assert h1["by_bucket"]["2Y to 3Y"]["pairs"] == 0
    for k in ("without_best5_days", "leave_one_year_out", "slices"):
        assert k in h1["diagnostics"]
    assert h1["benchmark_b"]["pairs_with_match"] > 0
    assert 0 < h1["giveback"]["pairs"] <= h1["stats"]["pairs"]
    assert res["causality_check"]["pairs_changed"] == 0
    assert max(res["h1_round2_rebuild_max_abs_diff_bp"].values()) <= 1e-9
    assert res["exclusions"]["buybacks"]["operation_rows"] == len(days)
    assert len(res["pairs_table"]) == h1["stats"]["pairs"]
    assert not {"net_bp", "cost4_bp", "stress_net_bp"} & set(res["pairs_table"][0])
    assert json.loads(H.to_json(res))["decision"] == res["decision"]
    md = H.report_md(res | {"run_at_utc": "test", "git_head": "test", "window": list(window)})
    assert "| R1 |" in md
    assert "**" in md
