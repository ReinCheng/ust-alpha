"""Synthetic scanner, checklist and financial known-answer tests."""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import numpy as np
import pandas as pd
import pytest

SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
from qcr import render_report  # noqa: E402
from qcr_scan import RULES, ScanResult, scan_paths, scan_source  # noqa: E402

IMPORTS = "import numpy as n\nimport pandas as p\nfrom pandas import merge_asof as join\n"


@pytest.mark.parametrize(
    ("snippet", "expected"),
    [
        ("close.rolling(3, None, True).mean()", "QCR101"),
        ("close.shift(periods=[1, -2])", "QCR102"),
        ("close.diff(-horizon)", "QCR102"),
        ("close.bfill()", "QCR103"),
        ("close.reindex(clock, method='backfill')", "QCR103"),
        ("close.fillna(method='bfill')", "QCR103"),
        ("close.mean()", "QCR104"),
        ("n.nanmedian(close)", "QCR104"),
        ("panel.groupby('asset_id')['close'].transform('mean')", "QCR104"),
        ("scaler.fit_transform(frame)", "QCR104"),
        ("join(left, right, direction='nearest')", "QCR105"),
        ("p.merge_asof(left, right, direction='forward')", "QCR105"),
        ("frame.loc[frame['bar_start'] <= deadline, 'close']", "QCR106"),
        ("0 < deadline >= frame['bar_start']", "QCR106"),
        ("n.searchsorted(starts, deadline, 'right')", "QCR106"),
        ("starts.searchsorted(cutoff, side='right')", "QCR106"),
        ("panel.dropna(axis='columns')", "QCR201"),
        ("frame['asset'].isin(current_members)", "QCR202"),
        ("spread != -0.01", "QCR301"),
        ("spread == n.nan", "QCR302"),
        ("spread != float('NaN')", "QCR302"),
        ("pnl / exposure", "QCR303"),
        ("n.divide(pnl, exposure)", "QCR303"),
        ("pnl.div(other=exposure)", "QCR303"),
        ("close.fillna(0.0)", "QCR304"),
        ("n.nan_to_num(close)", "QCR304"),
        ("series.astype(n.int32)", "QCR305"),
        ("frame['score'].iloc[0] = 0", "QCR306"),
        ("p.to_datetime(clock, utc=False)", "QCR307"),
        ("series.dt.tz_convert(None)", "QCR307"),
        ("frame['pnl_usd'] - fee_bps", "QCR401"),
        ("frame['continuous_price'].diff()", "QCR402"),
        ("n.random.default_rng(seed=None)", "QCR501"),
        ("n.random.normal(size=3)", "QCR501"),
        ("frame.iterrows()", "QCR601"),
        ("frame.apply(calc, 'columns')", "QCR601"),
    ],
)
def test_scanner_reports_risky_syntax_at_source_line(snippet: str, expected: str) -> None:
    """Surface the annotated rule once on the fourth line of the synthetic module."""
    findings = scan_source(IMPORTS + snippet, "strategy.py")
    assert [(lead.path, lead.line, lead.code) for lead in findings] == [
        ("strategy.py", 4, expected)
    ]


def test_scan_loop_and_reduction_positions() -> None:
    """Identify a repeated concat and deduplicate a rule that hits twice on one line."""
    source = IMPORTS + dedent("""\
        for frame in p.concat(chunks):
            combined = p.concat([combined, frame])
        full = series.mean() / series.std()
        """)
    assert [(lead.line, lead.code) for lead in scan_source(source)] == [
        (5, "QCR602"),
        (6, "QCR104"),
        (6, "QCR303"),
    ]


def test_benign_controls() -> None:
    """Leave direct trailing calls, known units and explicitly seeded generators alone."""
    source = IMPORTS + dedent("""\
        from datetime import UTC, datetime
        smoothed = bars.rolling(3)['close'].mean()
        window_max = close.rolling(3).agg('max')
        score = close.expanding().std()
        panel['prior'] = panel.groupby('contract_id')['close'].shift(1)
        panel['prior'].ffill()
        joined = join(decisions, observations, direction='backward')
        completed = bars.loc[bars['bar_end'] <= deadline, 'close']
        start_i = starts.searchsorted(cutoff, side='left')
        clock = p.to_datetime(data, utc=True)
        stamp = datetime.now(UTC)
        location = root / 'prices.csv'
        fees_decimal = fees_bps / 10_000
        net_usd = gross_usd - fee_usd
        flat = ticks == 0
        safe = max(0, qty)
        rng = n.random.default_rng(seed)
        sample = rng.normal(size=20)
        out = p.concat(chunks, ignore_index=True)
        """)
    assert scan_source(source) == ()


def test_directory_scan_keeps_successes_and_reports_gaps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read declared encodings, deduplicate paths and retain exact syntax error locations."""
    monkeypatch.chdir(tmp_path)
    directory = Path("research code")
    directory.mkdir()
    source = directory / "trade.py"
    source.write_bytes(b"# coding: latin-1\n# caf\xe9\nraise RuntimeError()\nx.shift(-1)\n")
    (directory / "bad.py").write_text("x = 1\ndef bad(:\n", encoding="utf-8")
    (directory / "linked.py").symlink_to(source.resolve())
    (directory / ".venv").mkdir()
    (directory / ".venv" / "ignored.py").write_text("x.bfill()\n", encoding="utf-8")
    result = scan_paths([source, directory, Path("missing.py")])
    assert result.files == ("research code/trade.py",)
    assert [(lead.line, lead.code) for lead in result.findings] == [(4, "QCR102")]
    assert [(error.path, error.line) for error in result.errors] == [
        ("missing.py", None),
        ("research code/bad.py", 2),
    ]
    assert result == scan_paths([Path("missing.py"), directory, source])


def test_cli_text_json_and_markdown(tmp_path: Path) -> None:
    """Check public entry points, byte-stable JSON and Markdown even on an incomplete scan."""
    (tmp_path / "trade.py").write_text("x.shift(-1)\n", encoding="utf-8")
    (tmp_path / "bad.py").write_text("if\n", encoding="utf-8")
    cmd = [sys.executable, str(SCRIPTS / "qcr.py")]
    cli = subprocess.run(
        [*cmd, "scan", "."], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert cli.returncode == 2
    assert "trade.py:1 QCR102" in cli.stdout
    assert "bad.py:1 SCAN ERROR" in cli.stdout

    cli = subprocess.run(
        [*cmd, "scan", ".", "--format", "json"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli.returncode == 2
    payload = json.loads(cli.stdout)
    assert payload["schema_version"] == 1
    assert payload["files"] == ["trade.py"]
    assert payload["findings"] == [
        {"path": "trade.py", "line": 1, "code": "QCR102", "message": RULES["QCR102"]}
    ]
    assert payload["errors"][0]["path"] == "bad.py"

    report = subprocess.run(
        [*cmd, "report", "."], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert report.returncode == 2
    assert "trade.py:1" in report.stdout
    assert "bad.py:1" in report.stdout
    assert report.stdout.count("| OPEN |") == 6


def test_report_template_has_open_review_status() -> None:
    """Keep manual and clean-scan reviews open for evidence even when there are no leads."""
    assert "Manual review template" in render_report()
    report = render_report(ScanResult(("clean.py",), (), ()))
    assert "Pending manual verification" in report
    assert "0 review leads" in report
    assert report.count("| OPEN |") == 6


@pytest.fixture(scope="module")
def eval_files(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate the cases twice, compare bytes and return one isolated fixture tree."""
    script = SKILL / "evals" / "make_files.py"
    first = tmp_path_factory.mktemp("evals-1")
    second = tmp_path_factory.mktemp("evals-2")
    for root in (first, second):
        subprocess.run([sys.executable, str(script), "--out", str(root)], check=True)
    labels = {path.relative_to(first) for path in first.glob("*/files/*")}
    assert {path.parts[0] for path in labels} == {
        "feature-clock",
        "universe-and-scale",
        "futures-ledger",
    }
    assert labels == {path.relative_to(second) for path in second.glob("*/files/*")}
    assert all((first / path).read_bytes() == (second / path).read_bytes() for path in labels)
    return first


def test_feature_clock_case_exposes_three_timing_bugs(eval_files: Path) -> None:
    """Disturb the next bar and verify the point-in-time release and completed exit price."""
    inputs = eval_files / "feature-clock" / "files"
    source = inputs / "signals.py"
    fn = runpy.run_path(str(source))
    bars = pd.read_csv(inputs / "bars.csv", parse_dates=["bar_start"])
    releases = pd.read_csv(inputs / "releases.csv", parse_dates=["available_at"])
    decision_at = bars.loc[3, "bar_start"]
    assert fn["build_features"](bars).loc[2, "signal"] == 102
    changed = bars.copy()
    changed.loc[3, "close"] = 1_603
    assert fn["build_features"](changed).loc[2, "signal"] == 602
    assert bars["close"].rolling(3).mean().iloc[2] == 101
    assert changed["close"].rolling(3).mean().iloc[2] == 101

    row = fn["decision_inputs"](bars, releases).set_index("decision_at").loc[decision_at]
    assert row["available_at"] > decision_at
    assert row["value"] == 9
    assert releases.loc[releases["available_at"] <= decision_at, "value"].iloc[-1] == 1

    deadline = bars.loc[4, "bar_start"]
    assert fn["choose_exit"](bars, deadline) == 400
    bar_end = bars["bar_start"] + pd.Timedelta(seconds=1)
    assert bars.loc[bar_end <= deadline, "close"].iloc[-1] == 103
    assert {lead.code for lead in scan_paths([source]).findings} == {
        "QCR101",
        "QCR102",
        "QCR105",
        "QCR106",
    }


def test_universe_and_scale_case_exposes_selection_and_numeric_bugs(eval_files: Path) -> None:
    """Reconcile the terminal return and preserve invalid target states in the oracle."""
    inputs = eval_files / "universe-and-scale" / "files"
    source = inputs / "portfolio.py"
    fn = runpy.run_path(str(source))
    outcomes = pd.read_csv(inputs / "outcomes.csv", parse_dates=["decision_at"])
    roster = pd.read_csv(inputs / "membership.csv", parse_dates=["known_at"])
    members = pd.read_csv(inputs / "current_members.csv")["asset_id"].tolist()
    first = outcomes["decision_at"].iloc[0]
    effective = pd.to_datetime(roster["effective_on"], utc=True)
    available = roster.loc[(effective <= first) & (roster["known_at"] <= first)]
    eligible = available.loc[available["is_member"], "asset_id"]
    observed = fn["research_sample"](outcomes, members)
    actual = observed.loc[observed["decision_at"] == first, "realized_return_decimal"]
    oracle = outcomes.loc[
        (outcomes["decision_at"] == first) & outcomes["asset_id"].isin(eligible),
        "realized_return_decimal",
    ]
    assert set(eligible) == {"A", "B"}
    assert actual.mean() == pytest.approx(0.10)
    assert oracle.mean() == pytest.approx(-0.20)

    scores = pd.read_csv(inputs / "scores.csv")
    wrong = fn["center"](scores["signal"])
    causal = scores["signal"] - scores["signal"].expanding().mean()
    assert wrong.iloc[0] == -1
    assert causal.iloc[0] == 0
    positions = fn["size"](wrong, scores["volatility"])
    assert np.isinf(positions.iloc[0])
    assert positions.iloc[1] == 0
    finite_positive = np.isfinite(scores["volatility"]) & scores["volatility"].gt(0)
    expected = causal.div(scores["volatility"].where(finite_positive))
    assert expected.isna().tolist() == [True, True, False]
    assert expected.iloc[2] == pytest.approx(0.5)
    assert {lead.code for lead in scan_paths([source]).findings} == {
        "QCR104",
        "QCR202",
        "QCR303",
        "QCR304",
    }


def test_futures_ledger_case_exposes_sign_scale_and_roll(eval_files: Path) -> None:
    """Reconcile signed DV01 and the old and new contract legs separately."""
    inputs = eval_files / "futures-ledger" / "files"
    source = inputs / "book.py"
    fn = runpy.run_path(str(source))
    move = pd.read_csv(inputs / "yield_move.csv").iloc[0]
    move_pct = move["end_yield_pct"] - move["start_yield_pct"]
    assert fn["projected_pnl"](2, 40, move_pct) == pytest.approx(0.8)
    assert -2 * 40 * 100 * move_pct == pytest.approx(-80.0)

    tape = pd.read_csv(inputs / "roll_tape.csv")
    legs = tape.groupby("contract_id", sort=False)
    market_usd = legs["position_after_contracts"].shift() * legs["price_points"].diff() * 1_000
    fees_usd = 2 * tape["traded_contracts"].abs()
    assert market_usd.dropna().tolist() == pytest.approx([500.0, 250.0])
    assert fees_usd.sum() == 8
    assert market_usd.sum() - fees_usd.sum() == 742.0
    assert fn["mapped_pnl"](pd.read_csv(inputs / "mapped_marks.csv")).sum() == 4_125.0
    assert {lead.code for lead in scan_paths([source]).findings} == {"QCR402", "QCR501", "QCR602"}
