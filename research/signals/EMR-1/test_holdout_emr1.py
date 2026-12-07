"""Tests of the EMR-1 holdout code (``holdout_emr1.py``); no holdout data is read.

Run: ``uv run --locked python -m pytest research/signals/EMR-1/test_holdout_emr1.py -q``.

Known answers on synthetic trades (the gates, including fewer than five long trades, the window
filter, the five-best removal, Holm, the cost scrub), the run guards (flag, existing results,
uncommitted files, exclusive create, the holdout window refused outside ``main``), and a
reconciliation on the round-1 extract ``data/studies/emr1``: the same call reproduces round 1
(development 102 trades, net +1.699 bp, NW t 4.31; validation 50, +1.625, t 1.64) and every
aggregate of ``codex/results.json`` except the cost fields. The reconciliation skips cleanly when
the extract or its desk table is absent.
"""

import datetime as dt
import importlib.util
import json
import math
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR

HERE = Path(__file__).resolve().parent
EMR1_EXTRACT = DATA_DIR / "studies" / "emr1"
CODEX_RESULTS = HERE / "codex" / "results.json"
DEV = (dt.date(2010, 7, 1), dt.date(2018, 12, 31))
VAL = (dt.date(2019, 1, 1), dt.date(2023, 2, 28))


def _load() -> ModuleType:
    path = HERE / "holdout_emr1.py"
    spec = importlib.util.spec_from_file_location("emr1_holdout_under_test", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load()


def _trades(net: list[float], side: list[int]) -> pd.DataFrame:
    n = len(net)
    months = pd.period_range("2023-03", periods=n, freq="M").astype(str)
    return pd.DataFrame(
        {
            "month": months,
            "net_bp": np.asarray(net, dtype=float),
            "gross_bp": np.asarray(net, dtype=float) + 0.1,
            "side": pd.array(side, dtype="Int8"),
        }
    )


# --------------------------------------------------------------------------------------------
# Gates (README section 7, holdout 1-3)
# --------------------------------------------------------------------------------------------


def test_gates_watch_when_all_pass() -> None:
    """Positive mean, t >= 1, long trades positive -> watch, forward watch."""
    net = [2.0, 1.0, 3.0, 0.5] * 10
    side = [1, -1, -1, -1] * 10
    d = H.gates(_trades(net, side))
    assert d["verdict"] == "watch"
    assert d["use"] == "forward watch"
    assert d["failed_gates"] == []
    assert d["gate_1_mean_net_bp"] == pytest.approx(1.625)
    assert d["gate_2_nw_t"] > 1.0
    assert (d["gate_3_long_trades"], d["gate_3"]) == (10, "pass")
    assert d["gate_3_long_mean_net_bp"] == pytest.approx(2.0)


def test_gate_1_mean_not_positive_rejects() -> None:
    """Mean net <= 0 rejects, whatever the rest."""
    d = H.gates(_trades([1.0, -1.0] * 10, [1, -1] * 10))
    assert d["verdict"] == "rejected"
    assert d["use"] == "none"
    assert any(g.startswith("1:") for g in d["failed_gates"])


def test_gate_2_low_t_rejects() -> None:
    """Positive mean with NW t < 1.0 rejects."""
    net = [5.0, -4.8] * 10
    d = H.gates(_trades(net, [-1] * 20))
    assert d["gate_1_mean_net_bp"] == pytest.approx(0.1)
    assert d["gate_2_nw_t"] < 1.0
    assert [g[:2] for g in d["failed_gates"]] == ["2:"]
    assert d["verdict"] == "rejected"


def test_gate_3_losing_long_leg_rejects() -> None:
    """Five or more long trades with mean net <= 0 reject even with a strong overall mean."""
    net = [2.0] * 30 + [-0.5] * 6
    side = [-1] * 30 + [1] * 6
    d = H.gates(_trades(net, side))
    assert d["gate_2_nw_t"] >= 1.0
    assert d["gate_1_mean_net_bp"] > 0
    assert (d["gate_3_long_trades"], d["gate_3"]) == (6, "fail")
    assert [g[:2] for g in d["failed_gates"]] == ["3:"]
    assert d["verdict"] == "rejected"


@pytest.mark.parametrize("n_long", [0, 1, 4])
def test_gate_3_not_applied_with_fewer_than_five_long_trades(n_long: int) -> None:
    """Fewer than five long trades: gate 3 is not applied, the note says so, verdict watch."""
    net = [2.0, 1.5] * 15 + [-3.0] * n_long
    side = [-1] * 30 + [1] * n_long
    d = H.gates(_trades(net, side))
    assert d["gate_3"] == "not applied"
    assert d["gate_3_long_trades"] == n_long
    assert "could not be checked" in d["gate_3_note"]
    assert d["verdict"] == "watch"


def test_gate_3_applied_at_exactly_five_long_trades() -> None:
    """Five long trades is enough to apply gate 3."""
    net = [2.0, 1.5] * 15 + [-3.0] * 5
    d = H.gates(_trades(net, [-1] * 30 + [1] * 5))
    assert d["gate_3"] == "fail"
    assert d["verdict"] == "rejected"


def test_gates_on_no_trades_reject() -> None:
    """No trade: mean and t undefined, rejected."""
    d = H.gates(_trades([], []))
    assert d["verdict"] == "rejected"
    assert d["gate_1_mean_net_bp"] is None
    assert d["gate_2_nw_t"] is None


# --------------------------------------------------------------------------------------------
# Window filter
# --------------------------------------------------------------------------------------------


def _ledger(first: str, last: str) -> pd.DataFrame:
    months = pd.period_range(first, last, freq="M")
    return pd.DataFrame(
        {
            "month": months.astype(str),
            "e": [m.end_time.date() - dt.timedelta(days=1) for m in months],
            "exclusion_reason": None,
        }
    )


def test_window_filter_keeps_the_44_holdout_months() -> None:
    """E in 2023-03..2026-10: 44 months, the February 2023 and November 2026 rows dropped."""
    out = H.in_window(_ledger("2023-01", "2026-12"), H.WINDOW, "holdout")
    assert len(out) == 44
    assert (out["month"].iloc[0], out["month"].iloc[-1]) == ("2023-03", "2026-10")
    assert set(out["window"]) == {"holdout"}
    assert out.index.tolist() == list(range(44))


def test_window_filter_keeps_an_excluded_month_by_its_label() -> None:
    """A month with no E stays listed (with its exclusion), so every month appears once."""
    ledger = _ledger("2023-02", "2026-11")
    ledger.loc[ledger["month"].eq("2024-07"), ["e", "exclusion_reason"]] = [
        None,
        "no_joint_month_end_mark",
    ]
    out = H.in_window(ledger, H.WINDOW, "holdout")
    assert len(out) == 44
    row = out.loc[out["month"].eq("2024-07")].iloc[0]
    assert row["e"] is None
    assert row["exclusion_reason"] == "no_joint_month_end_mark"


def test_window_filter_refuses_a_missing_month() -> None:
    """A calendar month absent from the ledger is an error, never a silent gap."""
    ledger = _ledger("2023-02", "2026-11")
    with pytest.raises(ValueError, match="months differ"):
        H.in_window(ledger.loc[ledger["month"].ne("2025-01")], H.WINDOW, "holdout")


def test_window_filter_refuses_e_outside_its_month() -> None:
    """E dated in another month than its label is an error."""
    ledger = _ledger("2023-02", "2026-11")
    ledger.loc[ledger["month"].eq("2024-05"), "e"] = dt.date(2024, 6, 3)
    with pytest.raises(ValueError, match="outside its own month"):
        H.in_window(ledger, H.WINDOW, "holdout")


def test_window_is_hold_out_md() -> None:
    """The decision window is the month ends of 2023-03..2026-10."""
    assert (dt.date(2023, 3, 1), dt.date(2026, 10, 31)) == H.WINDOW
    assert H.SPAN == ("2023-02-15", "2026-11-20")


# --------------------------------------------------------------------------------------------
# Reported items
# --------------------------------------------------------------------------------------------


def test_without_best_five_known_answer() -> None:
    """The five largest trades go; the rest keep date order."""
    net = [10.0, 1.0, 9.0, 2.0, 8.0, 3.0, 7.0, 6.0, -1.0]
    out = H.without_best(_trades(net, [1] * 9), "net_bp")
    assert out["n"] == 4
    assert out["mean_bp"] == pytest.approx((1.0 + 2.0 + 3.0 - 1.0) / 4)
    assert out["removed_months"] == ["2023-03", "2023-05", "2023-07", "2023-09", "2023-10"]


def test_holm_known_answer() -> None:
    """Holm: 0.01*3, max(0.03*2, .), max(., 0.04*1); undefined p counts as 1."""
    adj = H.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})
    adj = H.holm({"a": 0.01, "b": None, "c": 0.2})
    assert adj == pytest.approx({"a": 0.03, "c": 0.4, "b": 1.0})


def test_one_sided_p() -> None:
    """Upper tail for a positive alternative, lower tail for a negative slope."""
    assert H.p_one_sided(1.6448536269514722, positive=True) == pytest.approx(0.05)
    assert H.p_one_sided(-1.6448536269514722, positive=False) == pytest.approx(0.05)
    assert H.p_one_sided(None, positive=True) is None


def test_scrub_drops_every_cost_field() -> None:
    """Cost per trade, its USD value and annual cost are never written."""
    obj = {
        "gross": {"mean_bp": 1.0},
        "mean_desk_round_trip_cost_bp": 0.1,
        "mean_desk_round_trip_cost_usd": 300.0,
        "by_year": {"2024": {"annualized_tick_round_trip_cost_usd_at_12_trades": 1.0, "x": [1]}},
        "list": [{"Cost_ratio": 2.0, "keep": 1}],
    }
    assert H.scrub(obj) == {
        "gross": {"mean_bp": 1.0},
        "by_year": {"2024": {"x": [1]}},
        "list": [{"keep": 1}],
    }


def test_clean_json_types() -> None:
    """Dates to ISO, numpy to Python, NaN and NA to None; unknown types raise."""
    out = H.clean(
        {
            "d": dt.date(2024, 1, 31),
            "i": np.int64(3),
            "f": np.float64(math.nan),
            "b": np.bool_(True),
            "na": pd.NA,
            "nat": pd.NaT,
        }
    )
    assert out == {"d": "2024-01-31", "i": 3, "f": None, "b": True, "na": None, "nat": None}
    with pytest.raises(TypeError):
        H.clean({"x": object()})


# --------------------------------------------------------------------------------------------
# Guards
# --------------------------------------------------------------------------------------------


def test_guard_needs_the_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Without --run-holdout-once nothing runs and nothing is written."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", lambda *a: pytest.fail("git reached"))
    monkeypatch.setattr(H, "run", lambda *a, **k: pytest.fail("run reached"))
    assert H.main([]) == 2
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize("existing", ["results.json", "REPORT.md"])
def test_guard_refuses_a_second_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, existing: str
) -> None:
    """An existing result stops the run before any data or git is touched."""
    (tmp_path / existing).write_text("{}")
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", lambda *a: pytest.fail("git reached"))
    monkeypatch.setattr(H, "run", lambda *a, **k: pytest.fail("run reached"))
    assert H.main(["--run-holdout-once"]) == 2
    assert (tmp_path / existing).read_text() == "{}"
    assert H.refusal(["--run-holdout-once"], tmp_path) is not None
    assert H.refusal(["--run-holdout-once"], tmp_path / "absent") is None


def _fake_git(status: str, tracked: tuple[str, ...]) -> Any:
    def git(*args: str) -> str:
        match args[0]:
            case "status":
                return status
            case "ls-files":
                return "\n".join(tracked)
            case "rev-parse":
                return "0" * 40
        pytest.fail(f"unexpected git {args}")

    return git


@pytest.mark.parametrize(
    ("status", "tracked"),
    [
        (" M research/signals/EMR-1/HOLDOUT.md", H.COMMITTED),
        ("?? research/signals/EMR-1/holdout_emr1.py", H.COMMITTED[1:]),
        ("", H.COMMITTED[:-1]),
    ],
)
def test_guard_refuses_uncommitted_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, status: str, tracked: tuple[str, ...]
) -> None:
    """A modified, untracked or missing plan or code file stops the run before any data."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _fake_git(status, tracked))
    monkeypatch.setattr(H, "run", lambda *a, **k: pytest.fail("run reached"))
    assert H.main(["--run-holdout-once"]) == 3
    assert not any(tmp_path.iterdir())


def test_main_writes_once_and_records_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the guards passed: results.json and REPORT.md written once, with commit and hashes."""
    out, extract = tmp_path / "holdout", tmp_path / "extract"
    extract.mkdir()
    (extract / "MANIFEST.json").write_text("{}")
    calls: list[tuple[Path, bool]] = []

    def fake_run(directory: Path, *, holdout_confirmed: bool = False) -> dict[str, Any]:
        calls.append((directory, holdout_confirmed))
        return {
            "decision": {
                "trades": 44,
                "gate_1_mean_net_bp": 1.0,
                "gate_2_nw_t": 1.2,
                "gate_3_long_trades": 9,
                "verdict": "watch",
            }
        }

    monkeypatch.setattr(H, "OUT", out)
    monkeypatch.setattr(H, "EXTRACT", extract)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED))
    monkeypatch.setattr(H, "run", fake_run)
    monkeypatch.setattr(H, "report_md", lambda res: "report\n")
    assert H.main(["--run-holdout-once"]) == 0
    assert calls == [(extract, True)]
    res = json.loads((out / "results.json").read_text())
    assert res["git_head"] == "0" * 40
    assert set(res["sha256"]) == {
        "holdout_emr1.py",
        "codex/study.py",
        "scripts/study_extract_emr1_holdout.py",
        "HOLDOUT.md",
        "extract MANIFEST.json",
    }
    assert all(len(v) == 64 for v in res["sha256"].values())
    assert (out / "REPORT.md").read_text() == "report\n"
    monkeypatch.setattr(H, "run", lambda *a, **k: pytest.fail("run reached"))
    assert H.main(["--run-holdout-once"]) == 2


def test_run_refuses_the_holdout_outside_main(tmp_path: Path) -> None:
    """run() on the holdout window, or on the holdout extract, needs main's confirmation."""
    with pytest.raises(PermissionError):
        H.run(tmp_path / "nowhere")
    with pytest.raises(PermissionError):
        H.run(H.EXTRACT, VAL)


def test_committed_paths_exist() -> None:
    """The files the run requires to be committed are real paths."""
    root = HERE.parents[2]
    assert all((root / p).is_file() for p in H.COMMITTED)


def test_trade_table_has_no_price_cost_or_net() -> None:
    """Per trade: month, E, E+1, side and gross only."""
    ledger = pd.DataFrame(
        {
            "month": ["2023-03", "2023-04"],
            "e": [dt.date(2023, 3, 31), None],
            "e_plus_1": [dt.date(2023, 4, 3), None],
            "side": pd.array([-1, pd.NA], dtype="Int8"),
            "gross_bp": [1.25, np.nan],
            "net_bp": [1.2, np.nan],
            "exclusion_reason": [None, "no_joint_month_end_mark"],
        }
    )
    assert H.trade_table(ledger) == [
        {
            "month": "2023-03",
            "e": "2023-03-31",
            "e_plus_1": "2023-04-03",
            "side": -1,
            "gross_bp": 1.25,
        }
    ]


# --------------------------------------------------------------------------------------------
# Reconciliation on the round-1 extract (development and validation only)
# --------------------------------------------------------------------------------------------


def _need_extract() -> None:
    if not (EMR1_EXTRACT / "MANIFEST.json").is_file():
        pytest.skip("EMR-1 round-1 extract absent")
    if not (EMR1_EXTRACT / "desk_cost.toml").is_file():
        pytest.skip("desk cost table absent from the extract")


@pytest.fixture(scope="module")
def round1() -> dict[str, dict[str, Any]]:
    """The holdout pipeline on the round-1 extract, development and validation windows."""
    _need_extract()
    return {
        "development": H.run(EMR1_EXTRACT, DEV, label="development"),
        "validation": H.run(EMR1_EXTRACT, VAL, label="validation"),
    }


def _assert_close(got: Any, want: Any, path: str = "") -> None:
    """Every entry of ``want`` equals ``got`` (floats to 1e-9 relative)."""
    if isinstance(want, Mapping):
        assert isinstance(got, Mapping), path
        for k, v in want.items():
            assert k in got, f"{path}/{k} missing"
            _assert_close(got[k], v, f"{path}/{k}")
    elif isinstance(want, list):
        assert isinstance(got, list), path
        assert len(got) == len(want), path
        for i, (g, w) in enumerate(zip(got, want, strict=True)):
            _assert_close(g, w, f"{path}[{i}]")
    elif isinstance(want, float) and not isinstance(want, bool):
        assert got == pytest.approx(want, rel=1e-9, abs=1e-12), path
    else:
        assert got == want, path


def _has_cost_key(obj: Any) -> bool:
    if isinstance(obj, Mapping):
        return any("cost" in str(k).lower() or _has_cost_key(v) for k, v in obj.items())
    if isinstance(obj, list):
        return any(_has_cost_key(v) for v in obj)
    return False


@pytest.mark.localdata
@pytest.mark.parametrize(
    ("window", "n", "mean", "t"),
    [("development", 102, 1.699, 4.31), ("validation", 50, 1.625, 1.64)],
)
def test_reproduces_round1_headline(
    round1: dict[str, dict[str, Any]], window: str, n: int, mean: float, t: float
) -> None:
    """H1 desk-v1 net: development 102, +1.699, t 4.31; validation 50, +1.625, t 1.64."""
    d = round1[window]["decision"]
    assert d["trades"] == n
    assert round(d["gate_1_mean_net_bp"], 3) == mean
    assert round(d["gate_2_nw_t"], 2) == t
    net = round1[window]["h1"]["desk_v1_net"]
    assert (net["n"], net["mean_bp"], net["nw_t"]) == (
        n,
        d["gate_1_mean_net_bp"],
        d["gate_2_nw_t"],
    )
    assert len(round1[window]["trades"]) == n


@pytest.mark.localdata
@pytest.mark.parametrize("window", ["development", "validation"])
def test_reproduces_every_round1_aggregate(round1: dict[str, dict[str, Any]], window: str) -> None:
    """H1, benchmark (b), S1, S2, S3 and the descriptions equal codex/results.json (costs out)."""
    codex = H.scrub(json.loads(CODEX_RESULTS.read_text()))
    got = round1[window]
    _assert_close(got["h1"], codex["b_h1_seen_not_evidence"][window], f"{window}/h1")
    sec = codex["c_secondaries_and_descriptions_seen_not_evidence"][window]
    for key in ("s1_clock_15h", "s2_zn", "s3_slope"):
        _assert_close(got["secondaries"][key], sec[key], f"{window}/{key}")
    _assert_close(got["descriptions"], sec["descriptions"], f"{window}/descriptions")
    if window == "validation":  # every 16:00 month is a validation month
        _assert_close(
            got["descriptions"]["es_mark_sign_disagreements_14h55_vs_15h55"],
            codex["b_h1_seen_not_evidence"]["es_mark_sign_disagreements"],
        )


@pytest.mark.localdata
def test_round1_trades_equal_codex_ledger(round1: dict[str, dict[str, Any]]) -> None:
    """Per-trade E, E+1, side and gross equal codex/trades.csv (152 months)."""
    ledger = pd.read_csv(HERE / "codex" / "trades.csv", dtype={"month": str})
    ledger = ledger.loc[ledger["exclusion_reason"].isna()]
    got = round1["development"]["trades"] + round1["validation"]["trades"]
    assert [t["month"] for t in got] == ledger["month"].tolist()
    assert [t["e"] for t in got] == ledger["e"].tolist()
    assert [t["e_plus_1"] for t in got] == ledger["e_plus_1"].tolist()
    assert [t["side"] for t in got] == ledger["side"].astype(int).tolist()
    assert [t["gross_bp"] for t in got] == pytest.approx(ledger["gross_bp"].tolist(), rel=1e-9)


@pytest.mark.localdata
def test_round1_output_is_private_and_reportable(round1: dict[str, dict[str, Any]]) -> None:
    """No cost field anywhere; strict JSON; the report renders with every section."""
    res = round1["validation"]
    assert not _has_cost_key(res)
    assert {k for t in res["trades"] for k in t} == {"month", "e", "e_plus_1", "side", "gross_bp"}
    assert json.loads(H.to_json(res)) == res
    assert set(res["secondaries"]["holm_one_sided"]) == {"s1_clock_15h", "s2_zn", "s3_slope"}
    assert res["h1"]["without_best_five"]["desk_v1_net"]["n"] == 45
    assert res["decision"]["verdict"] in {"watch", "rejected"}
    md = H.report_md(res | {"run_at_utc": "test", "git_head": "test"})
    for heading in ("**Verdict:", "## H1", "## Secondaries", "## Descriptions", "## Every trade"):
        assert heading in md
    assert "cost_bp" not in md
