"""Tests of the INTRA-2 holdout A code (``holdout_intra2.py``); no holdout data is read.

Run: ``uv run --locked python -m pytest research/signals/INTRA-2/test_holdout_intra2.py -q``.

Known answers on synthetic inputs (the half-day list with Good Friday and Thanksgiving, the weekend
filter, the five gates, Holm's thresholds and order, the outcome rules, the sleeve correlation, the
cost scrub), the run guards (flag, existing results, uncommitted or changed files, missing inputs,
exclusive create, the holdout refused outside ``main``), and a reconciliation on the development
extract ``data/studies/intra1`` (2016-2018 only):

- with both hygiene items switched off, the wrapper reproduces the round-1 engine's
  ``claude/results.json`` exactly (IC, t, M0, matrix hashes, money);
- with them on (the holdout configuration) the tuning ICs are 0.0718 at h = 30, c = 0.01 (round 1
  0.0717) and 0.1208 at h = 15, c = 0.001 (round 1 0.1184). The weekend filter alone moves them in
  the fourth decimal (0.07162, 0.11852: the phantom Sunday 2018-08-05 in ``rv60_rel``); the fixed
  half-day list removes one development event the observed-bar rule kept, the 2014-07-03 NFP release
  (3 July, a full session in the data), a training event of every tuning fit, which moves the
  15-minute IC by +0.0023 and both M0 ICs. Tolerances: 0.001 at h = 30 and 0.005 at h = 15 around
  round 1, and 1e-9 around the measured values;
- the Codex build, wired through the wrapper's ``codex_check``, gives the same event list and
  forecasts (to 1e-9 bp) and the same IC.

The reconciliation skips cleanly when the development extract or its desk cost is absent.
"""

import datetime as dt
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

from ustalpha.config import DATA_DIR

HERE = Path(__file__).resolve().parent
DEV = DATA_DIR / "studies" / "intra1"
ROUND1 = HERE / "claude" / "results.json"


def _load() -> ModuleType:
    path = HERE / "holdout_intra2.py"
    spec = importlib.util.spec_from_file_location("intra2_holdout_under_test", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load()


# --------------------------------------------------------------------------------------------
# Hygiene 2: the fixed half-day list
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "easter"),
    [(2000, "2000-04-23"), (2008, "2008-03-23"), (2011, "2011-04-24"), (2038, "2038-04-25")],
)
def test_easter_known_dates(year: int, easter: str) -> None:
    """Easter Sunday on published dates."""
    assert H.easter(year) == dt.date.fromisoformat(easter)


@pytest.mark.parametrize(
    "day",
    [
        "2010-04-02",
        "2012-04-06",
        "2015-04-03",
        "2017-04-14",
        "2019-04-19",
        "2020-04-10",
        "2021-04-02",
        "2022-04-15",
    ],
)
def test_good_friday_known_dates(day: str) -> None:
    """Good Friday on the dates CME and SIFMA list (all Fridays)."""
    d = dt.date.fromisoformat(day)
    assert H.good_friday(d.year) == d
    assert d.weekday() == 4


@pytest.mark.parametrize(
    ("year", "day"),
    [(2010, 25), (2014, 27), (2019, 28), (2020, 26), (2021, 25), (2022, 24)],
)
def test_thanksgiving_fourth_thursday(year: int, day: int) -> None:
    """Thanksgiving is the fourth Thursday of November."""
    assert H.thanksgiving(year) == dt.date(year, 11, day)


def test_half_day_list_2019_2022_exact() -> None:
    """Every date of the list in the holdout years, with its rule (3 July only on weekdays)."""
    got = H.fixed_half_days(dt.date(2019, 1, 1), dt.date(2022, 12, 31))
    want = {
        "2019-04-19": "good_friday",
        "2019-07-03": "jul_3_weekday",
        "2019-11-29": "day_after_thanksgiving",
        "2019-12-24": "dec_24",
        "2019-12-31": "dec_31",
        "2020-04-10": "good_friday",
        "2020-07-03": "jul_3_weekday",
        "2020-11-27": "day_after_thanksgiving",
        "2020-12-24": "dec_24",
        "2020-12-31": "dec_31",
        "2021-04-02": "good_friday",
        "2021-11-26": "day_after_thanksgiving",
        "2021-12-24": "dec_24",
        "2021-12-31": "dec_31",
        "2022-04-15": "good_friday",
        "2022-11-25": "day_after_thanksgiving",
        "2022-12-24": "dec_24",
        "2022-12-31": "dec_31",
    }
    assert {d.isoformat(): r for d, r in got.items()} == want
    assert list(got) == sorted(got)


def test_half_day_list_respects_the_span() -> None:
    """Only dates inside the span; 3 July on a Saturday is not listed."""
    got = H.fixed_half_days(dt.date(2010, 6, 7), dt.date(2010, 12, 30))
    assert [d.isoformat() for d in got] == ["2010-11-26", "2010-12-24"]
    assert dt.date(2010, 4, 2) not in got  # Good Friday 2010 is before the span
    assert dt.date(2010, 7, 3) not in got  # a Saturday


# --------------------------------------------------------------------------------------------
# Hygiene 1: weekend rows of rolls
# --------------------------------------------------------------------------------------------


def test_weekend_rows_are_removed_and_counted() -> None:
    """Saturday and Sunday rows leave the rolls before any front map is built."""
    rolls = pd.DataFrame(
        {
            "root": ["ZN", "ZN", "ZN", "ES", "ES"],
            "session_date": pd.to_datetime(
                ["2018-08-03", "2018-08-05", "2018-08-06", "2018-08-04", "2018-08-06"]
            ),
            "front_id": [1.0, 1.0, 1.0, 2.0, 2.0],
        }
    )
    kept, removed = H.drop_weekends(rolls)
    assert removed == {"ES": 1, "ZN": 1}
    assert kept["session_date"].dt.day_of_week.lt(5).all()
    assert len(kept) == 3
    assert H.front_map(kept, "ZN") == {dt.date(2018, 8, 3): 1, dt.date(2018, 8, 6): 1}


# --------------------------------------------------------------------------------------------
# Gates, Holm, outcome
# --------------------------------------------------------------------------------------------


def _gi(**kw: Any) -> Any:
    base: dict[str, Any] = {
        "ic": 0.15,
        "ic_t": 2.5,
        "eventday_mean_rt": 0.4,
        "eventday_nw_t": 2.1,
        "net_per_trade_rt": 0.8,
        "ic_by_year": {"2019": 0.1, "2020": 0.2, "2021": 0.05, "2022": -0.1},
        "ic_m0": 0.02,
    }
    return H.GateInputs(**(base | kw))


def test_gates_all_pass() -> None:
    """Every gate passes on strong inputs; 3 of 4 positive years is enough."""
    g = H.gates(_gi())
    assert g["all_pass"]
    assert g["failed"] == []
    assert g["values"]["gate_4"]["years_ic_positive"] == 3


@pytest.mark.parametrize(
    ("kw", "failed"),
    [
        ({"ic": -0.01, "ic_t": 3.0, "ic_m0": -0.05}, ["1"]),
        ({"ic_t": 1.99}, ["1"]),
        ({"eventday_mean_rt": -0.1}, ["2"]),
        ({"eventday_nw_t": 1.64}, ["2"]),
        ({"net_per_trade_rt": 0.49}, ["3"]),
        ({"ic_by_year": {"2019": 0.1, "2020": 0.2, "2021": -0.05, "2022": math.nan}}, ["4"]),
        ({"ic_m0": 0.15}, ["5"]),
        ({"ic_t": math.nan, "eventday_nw_t": math.nan}, ["1", "2"]),
    ],
)
def test_each_gate_fails_alone(kw: dict[str, Any], failed: list[str]) -> None:
    """Each gate fails on its own input only."""
    g = H.gates(_gi(**kw))
    assert g["failed"] == failed
    assert not g["all_pass"]


def test_gate_boundaries_are_inclusive_where_written() -> None:
    """Gate 1 t >= 2.0, NW t >= 1.65 and net >= 0.5 RT pass at equality; gate 5 needs IC > M0."""
    g = H.gates(_gi(ic_t=2.0, eventday_nw_t=1.65, net_per_trade_rt=0.5))
    assert g["all_pass"]
    assert not H.gates(_gi(ic_m0=0.15))["pass"]["5"]


def test_first_minute_ride_flag() -> None:
    """Gates 1-4 pass and gate 5 fails is flagged; not when gate 1 fails."""
    assert H.gates(_gi(ic_m0=0.2))["gates_1_to_4_pass_5_fails"]
    assert not H.gates(_gi(ic_m0=0.2, ic_t=1.0))["gates_1_to_4_pass_5_fails"]


def test_holm_thresholds_are_half_level() -> None:
    """2.24 and 1.96 are the one-sided normal quantiles at half of 2.5% and 5%."""
    assert (H.T_IC, H.T_NW, H.T_IC_HOLM, H.T_NW_HOLM) == (2.0, 1.65, 2.24, 1.96)
    assert norm.ppf(1 - 0.025 / 2) == pytest.approx(H.T_IC_HOLM, abs=0.005)
    assert norm.ppf(1 - 0.05 / 2) == pytest.approx(H.T_NW_HOLM, abs=0.005)
    assert H.p_one_sided(1.96) == pytest.approx(0.025, abs=1e-4)
    assert H.p_one_sided(math.nan) == 1.0


def test_holm_smaller_p_first_at_strict_thresholds() -> None:
    """h15 has the larger t: tested at 2.24 / 1.96; t 2.1 fails, so h30 is not tested."""
    res = H.holm({30: _gi(ic_t=3.0), 15: _gi(ic_t=3.5)})
    assert res["order"] == [15, 30]
    assert res["first"]["thresholds"] == {"gate_1_ic_t": 2.24, "gate_2_nw_t": 1.96}
    assert res["second"]["thresholds"] == {"gate_1_ic_t": 2.0, "gate_2_nw_t": 1.65}
    assert res["pass"] == {"15": True, "30": True}
    strict = H.holm({30: _gi(ic_t=2.1), 15: _gi(ic_t=2.2)})
    assert strict["order"] == [15, 30]
    assert strict["pass"] == {"15": False, "30": False}
    assert not strict["second"]["tested"]
    assert strict["second"]["all_pass"]  # it would pass unadjusted, but Holm stops


def test_holm_nw_gate_at_strict_level() -> None:
    """Holm's first horizon needs NW t >= 1.96 at gate 2."""
    res = H.holm({30: _gi(ic_t=3.0, eventday_nw_t=1.9), 15: _gi(ic_t=2.5)})
    assert res["order"] == [30, 15]
    assert res["first"]["failed"] == ["2"]
    assert res["pass"] == {"30": False, "15": False}


def test_holm_tie_goes_to_the_primary_horizon() -> None:
    """Equal gate-1 p: h30 is tested first."""
    assert H.holm({15: _gi(ic_t=2.5), 30: _gi(ic_t=2.5)})["order"] == [30, 15]


def _decide(g30: Any, g15: Any) -> Any:
    return H.decide(H.gates(g30), H.holm({30: g30, 15: g15}))


def test_decide_watch_on_primary_pass() -> None:
    """An h30 pass gives watch and points to holdout B."""
    d = _decide(_gi(ic_t=2.1), _gi(ic_t=1.0))
    assert d["verdict"] == "watch"
    assert d["passed_horizons"] == [30]
    assert "holdout B" in d["next"]


def test_decide_watch_on_h15_only() -> None:
    """An h15 pass under Holm alone gives watch for h15."""
    d = _decide(_gi(ic_t=1.5), _gi(ic_t=2.5))
    assert (d["verdict"], d["passed_horizons"]) == ("watch", [15])


def test_decide_reject_gate_1_both() -> None:
    """Gate 1 failing on both horizons is the efficiency finding."""
    d = _decide(_gi(ic_t=1.2), _gi(ic=-0.05))
    assert d["verdict"] == "rejected"
    assert "efficiency finding" in d["reason"]


def test_decide_reject_first_minute_ride() -> None:
    """Gates 1-4 pass and gate 5 fails: rejected as the first-minute ride."""
    d = _decide(_gi(ic_m0=0.3), _gi(ic_t=1.0))
    assert d["verdict"] == "rejected"
    assert "first-minute ride" in d["reason"]


def test_decide_reject_other_gates() -> None:
    """Any other failure rejects and lists the failed gates."""
    d = _decide(_gi(net_per_trade_rt=0.1), _gi(ic_t=1.0))
    assert d["verdict"] == "rejected"
    assert "gates failed" in d["reason"]


# --------------------------------------------------------------------------------------------
# Sleeve correlation, output hygiene
# --------------------------------------------------------------------------------------------


def test_sleeve_correlation_known_answer() -> None:
    """A linear function of the sleeve's P&L correlates 1 on the shared days."""
    days = pd.bdate_range("2019-01-02", periods=40)
    active = np.zeros(40, dtype=bool)
    active[::4] = True
    net = np.where(active, np.arange(40, dtype=float) - 20.0, 0.0)
    streams = pd.DataFrame(
        {
            "session_date": days,
            "net_bp": net,
            "active": active,
            "sleeve": "S",
            "window": "validation",
        }
    )
    ev_days = [d.date() for d, a in zip(days, active, strict=True) if a]
    intra = pd.Series(2.0 * net[active] + 1.0, index=pd.Index(ev_days, name="date"))
    r = H.sleeve_correlation(intra, streams, "S", dt.date(2019, 1, 1), dt.date(2019, 12, 31))
    assert r["corr_sleeve_active_days"] == pytest.approx(1.0)
    assert r["corr_intra2_event_days"] == pytest.approx(1.0)
    assert r["sessions"] == 40
    assert r["intra2_event_days"] == 10
    assert r["intra2_event_days_not_in_stream"] == 0
    with pytest.raises(ValueError, match="no stream rows"):
        H.sleeve_correlation(intra, streams, "absent", dt.date(2019, 1, 1), dt.date(2019, 12, 31))


def test_clean_and_cost_scrub() -> None:
    """JSON cleaning and the cost-field scrub."""
    obj = {"a": np.float64(1.5), "b": [np.int64(2), math.nan], "d": dt.date(2020, 1, 2)}
    assert H.clean(obj) == {"a": 1.5, "b": [2, None], "d": "2020-01-02"}
    with pytest.raises(TypeError):
        H.clean({"x": object()})
    assert H.cost_leaks({"money": {"net_per_trade_rt": 1.0}, "cost_id": "desk-v1"}) == []
    assert H.cost_leaks({"m": {"round_trip_cost_bp": 0.1}, "x": [{"usd_per_trade": 3}]}) == [
        "/m/round_trip_cost_bp",
        "/x[0]/usd_per_trade",
    ]


# --------------------------------------------------------------------------------------------
# Guards
# --------------------------------------------------------------------------------------------


def _no(name: str) -> Any:
    def fail(*a: Any, **k: Any) -> Any:
        pytest.fail(f"{name} reached")

    return fail


def test_guard_needs_the_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Without --run-holdout-once nothing runs and nothing is written."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main([]) == 2
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize("existing", ["results.json", "REPORT.md"])
def test_guard_refuses_a_second_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, existing: str
) -> None:
    """An existing result stops the run before any data or git is touched."""
    (tmp_path / existing).write_text("{}")
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 2
    assert (tmp_path / existing).read_text() == "{}"
    assert H.refusal(["--run-holdout-once"], tmp_path / "absent") is None


def _fake_git(status: str, tracked: tuple[str, ...], changed: str = "") -> Any:
    def git(*args: str) -> str:
        match args[0]:
            case "status":
                return status
            case "ls-files":
                return "\n".join(tracked)
            case "diff":
                return changed if args[-1].endswith("claude/intra2.py") else ""
            case "rev-parse":
                return "0" * 40
        pytest.fail(f"unexpected git {args}")

    return git


@pytest.mark.parametrize(
    ("status", "tracked", "changed"),
    [
        (" M research/signals/INTRA-2/HOLDOUT.md", H.COMMITTED, ""),
        (" M research/signals/INTRA-2/claude/intra2.py", H.COMMITTED, ""),
        ("?? research/signals/INTRA-2/holdout_intra2.py", H.COMMITTED[:2] + H.COMMITTED[3:], ""),
        ("", H.COMMITTED[:-1], ""),
        ("", H.COMMITTED, "research/signals/INTRA-2/claude/intra2.py"),
    ],
)
def test_guard_refuses_uncommitted_or_changed_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    status: str,
    tracked: tuple[str, ...],
    changed: str,
) -> None:
    """A modified, untracked, missing or changed-since-frozen file stops the run."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _fake_git(status, tracked, changed))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 3
    assert not any(tmp_path.iterdir())


def test_committed_list_covers_plan_engine_wrapper_and_extract_script() -> None:
    """The files that must equal HEAD include the four HOLDOUT.md names and exist."""
    need = {
        "research/signals/INTRA-2/HOLDOUT.md",
        "research/signals/INTRA-2/claude/intra2.py",
        "research/signals/INTRA-2/holdout_intra2.py",
        "scripts/study_extract_intra2_holdout.py",
    }
    assert need <= set(H.COMMITTED)
    root = HERE.parents[2]
    assert all((root / p).is_file() for p in H.COMMITTED)


def _inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    out, extract, streams = tmp_path / "holdout_a", tmp_path / "extract", tmp_path / "s.parquet"
    extract.mkdir()
    (extract / "MANIFEST.json").write_text("{}")
    (extract / "desk_cost.toml").write_text("")
    streams.write_bytes(b"x")
    return out, extract, streams


def test_guard_refuses_missing_inputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A missing sleeve stream (or extract file) stops the run before it starts."""
    out, extract, streams = _inputs(tmp_path)
    streams.unlink()
    monkeypatch.setattr(H, "OUT", out)
    monkeypatch.setattr(H, "EXTRACT", extract)
    monkeypatch.setattr(H, "BOOK_STREAMS", streams)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 4
    assert not out.exists()


def _fake_result() -> dict[str, Any]:
    return {"decision": {"verdict": "rejected", "reason": "test"}}


def test_main_writes_once_and_records_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the guards passed: written once, with the commit and the hashes."""
    out, extract, streams = _inputs(tmp_path)
    calls: list[tuple[Path, bool, Path | None]] = []

    def fake_run(
        directory: Path, *, holdout_confirmed: bool = False, streams: Path | None = None
    ) -> dict[str, Any]:
        calls.append((directory, holdout_confirmed, streams))
        return _fake_result()

    monkeypatch.setattr(H, "OUT", out)
    monkeypatch.setattr(H, "EXTRACT", extract)
    monkeypatch.setattr(H, "BOOK_STREAMS", streams)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED))
    monkeypatch.setattr(H, "run", fake_run)
    monkeypatch.setattr(H, "report_md", lambda res: "report\n")
    assert H.main(["--run-holdout-once"]) == 0
    assert calls == [(extract, True, streams)]
    res = json.loads((out / "results.json").read_text())
    assert res["git_head"] == "0" * 40
    assert res["frozen_commits"] == {"engine": "69b15f0", "codex": "75efd5d"}
    assert set(res["sha256"]) == {
        "holdout_intra2.py",
        "claude/intra2.py",
        "codex/intra2.py",
        "HOLDOUT.md",
        "scripts/study_extract_intra2_holdout.py",
        "extract MANIFEST.json",
        "book daily_streams.parquet",
    }
    assert all(len(v) == 64 for v in res["sha256"].values())
    assert (out / "REPORT.md").read_text() == "report\n"
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 2


def test_exclusive_create_never_overwrites(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """If REPORT.md appears between the guard and the write, the write fails (mode 'x')."""
    out, extract, streams = _inputs(tmp_path)
    out.mkdir()

    def racing_run(directory: Path, **k: Any) -> dict[str, Any]:
        (out / "REPORT.md").write_text("first")
        return _fake_result()

    monkeypatch.setattr(H, "OUT", out)
    monkeypatch.setattr(H, "EXTRACT", extract)
    monkeypatch.setattr(H, "BOOK_STREAMS", streams)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED))
    monkeypatch.setattr(H, "run", racing_run)
    monkeypatch.setattr(H, "report_md", lambda res: "second\n")
    with pytest.raises(FileExistsError):
        H.main(["--run-holdout-once"])
    assert (out / "REPORT.md").read_text() == "first"


def test_main_refuses_a_cost_field(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A numeric cost field in the result stops the write."""
    out, extract, streams = _inputs(tmp_path)
    monkeypatch.setattr(H, "OUT", out)
    monkeypatch.setattr(H, "EXTRACT", extract)
    monkeypatch.setattr(H, "BOOK_STREAMS", streams)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED))
    monkeypatch.setattr(H, "run", lambda *a, **k: _fake_result() | {"round_trip_cost_bp": 0.1})
    assert H.main(["--run-holdout-once"]) == 5
    assert not out.exists()


@pytest.mark.parametrize(
    ("end", "years"),
    [
        (dt.date(2022, 12, 31), (2019, 2020, 2021, 2022)),
        (dt.date(2019, 1, 1), (2016, 2017, 2018)),
        (dt.date(2018, 12, 31), (2017, 2018, 2019)),
    ],
)
def test_run_refuses_the_holdout_outside_main(
    tmp_path: Path, end: dt.date, years: tuple[int, ...]
) -> None:
    """Holdout years or end need main's confirmation (refused before any data is read)."""
    with pytest.raises(PermissionError):
        H.run(tmp_path / "nowhere", end, years)


def test_run_refuses_the_holdout_extract_outside_main(tmp_path: Path) -> None:
    """The holdout extract is refused even for development years; so is the default call."""
    with pytest.raises(PermissionError):
        H.run(H.EXTRACT, H.DEV_END, H.TUNE_YEARS)
    with pytest.raises(PermissionError):
        H.run(tmp_path / "nowhere")


def test_frozen_choices() -> None:
    """The frozen c per horizon, years, start and sleeves of HOLDOUT.md."""
    assert H.C_BY_H == {30: 0.01, 15: 0.001}
    assert H.HOLDOUT_YEARS == (2019, 2020, 2021, 2022)
    assert dt.date(2010, 6, 7) == H.START
    assert H.SLEEVES == {"FOMC-1": "FOMC-1 H1", "AUC-1": "AUC-1"}


# --------------------------------------------------------------------------------------------
# Reconciliation on the development extract (2016-2018 only)
# --------------------------------------------------------------------------------------------

needs_dev = pytest.mark.skipif(
    not ((DEV / "MANIFEST.json").is_file() and (DEV / "desk_cost.toml").is_file()),
    reason="development extract data/studies/intra1 (with its desk cost) not present",
)


def _no_weekend_filter(rolls: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    return rolls.reset_index(drop=True), {}


@pytest.fixture(scope="module")
def round1() -> dict[str, Any]:
    """The round-1 engine's results.json."""
    return dict(json.loads(ROUND1.read_text()))


@pytest.fixture(scope="module")
def dev_no_hygiene() -> dict[str, Any]:
    """The wrapper on 2016-2018 with both hygiene items switched off."""
    mp = pytest.MonkeyPatch()
    mp.setattr(H, "fixed_half_days", lambda first, last: {})
    mp.setattr(H, "drop_weekends", _no_weekend_filter)
    try:
        return dict(H.run(DEV, H.DEV_END, H.TUNE_YEARS, codex=False))
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def dev_hygiene() -> dict[str, Any]:
    """The wrapper on 2016-2018 as configured for the holdout, with the Codex check."""
    return dict(H.run(DEV, H.DEV_END, H.TUNE_YEARS, codex=True))


@needs_dev
@pytest.mark.localdata
@pytest.mark.parametrize(("h", "c"), [(30, 0.01), (15, 0.001)])
def test_reproduces_round1_exactly_without_hygiene(
    dev_no_hygiene: dict[str, Any], round1: dict[str, Any], h: int, c: float
) -> None:
    """Without hygiene the wrapper is the round-1 engine, number for number."""
    o = dev_no_hygiene["horizons"][f"h{h}"]
    full, m0 = round1["ic_grid"][f"full/h{h}/c{c:g}"], round1["ic_grid"][f"M0/h{h}/c{c:g}"]
    for key in ("ic", "se", "t", "n", "weeks"):
        assert o["ic"][key] == pytest.approx(full["pooled"][key], abs=1e-12)
        assert o["ic_M0"][key] == pytest.approx(m0["pooled"][key], abs=1e-12)
    for yr in ("2016", "2017", "2018"):
        assert o["ic_by_year"][yr]["ic"] == pytest.approx(full[yr]["ic"], abs=1e-12)
    chosen = round1["chosen"][f"h{h}"]["money_primary"]
    assert o["money_primary"] == pytest.approx(chosen, abs=1e-9)
    if h == 30:
        assert (
            o["matrix_hash_standardised_by_year"]
            == (round1["matrix_hash_standardised_by_year"]["full"])
        )
    assert dev_no_hygiene["events"]["event_totals"] == round1["event_totals"]


@needs_dev
@pytest.mark.localdata
def test_tuning_ic_with_hygiene(dev_hygiene: dict[str, Any]) -> None:
    """Round 1 chose c on 0.0717 (h30) and 0.1184 (h15); see the module docstring."""
    h30, h15 = dev_hygiene["horizons"]["h30"], dev_hygiene["horizons"]["h15"]
    assert h30["ic"]["ic"] == pytest.approx(0.0717, abs=0.001)
    assert h15["ic"]["ic"] == pytest.approx(0.1184, abs=0.005)
    assert h30["ic"]["ic"] == pytest.approx(0.0718346329, abs=1e-9)
    assert h15["ic"]["ic"] == pytest.approx(0.1207818289, abs=1e-9)
    assert h30["n_events"] == h15["n_events"] == 379


@needs_dev
@pytest.mark.localdata
def test_hygiene_counts_on_development(dev_hygiene: dict[str, Any]) -> None:
    """One weekend row per root; three half-day drops, one by the list only."""
    hy = dev_hygiene["hygiene"]
    assert hy["weekend_roll_rows_removed"] == dict.fromkeys(
        ("6E", "6J", "CL", "ES", "GC", "NQ", "ZB", "ZF", "ZN", "ZT"), 1
    )
    hd = hy["half_days"]["all_years"]
    assert hd["half_day_event_ids"] == [
        "20120406-0830-bls",
        "20140703-0830-bls",
        "20150403-0830-bls",
    ]
    assert (hd["fixed_list_only"], hd["observed_bars_only"], hd["both_rules"]) == (1, 0, 2)
    assert hd["by_fixed_rule"] == {"good_friday": 2, "jul_3_weekday": 1}
    assert dev_hygiene["events"]["event_totals"]["kept"] == 1094


@needs_dev
@pytest.mark.localdata
def test_codex_build_matches_on_development(dev_hygiene: dict[str, Any]) -> None:
    """Codex's build gives the same events, forecasts and IC."""
    cx = dev_hygiene["codex_check"]
    assert cx["events_kept"] == 1094
    for h in ("h30", "h15"):
        x = cx[h]
        assert (x["events_only_codex"], x["events_only_claude"]) == (0, 0)
        assert x["events_common_with_claude"] == 379
        assert x["forecast_max_abs_diff_bp_common"] < 1e-9
        assert x["ic"] == pytest.approx(dev_hygiene["horizons"][h]["ic"]["ic"], abs=1e-9)


@needs_dev
@pytest.mark.localdata
def test_development_output_is_private(dev_hygiene: dict[str, Any]) -> None:
    """No cost field, no price, no per-event or daily rows in what run() returns."""
    assert H.cost_leaks(dev_hygiene) == []
    text = json.dumps(dev_hygiene)
    for word in ("close", "price", "daily_net", "eventday_net_rt"):
        assert word not in text
    report = H.report_md(dev_hygiene)
    assert "Decision" in report


@needs_dev
@pytest.mark.localdata
def test_loader_refuses_sessions_after_end() -> None:
    """The panel loader fails when the extract holds sessions after the requested end."""
    with pytest.raises(ValueError, match="sessions after"):
        H.prepare(DEV, dt.date(2017, 12, 31), (2015, 2016, 2017))
