import json
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from runpy import run_path
from types import ModuleType

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal
from scripts.study_extract_auc2 import build as build_auc2
from scripts.study_extract_eqs1 import Sources as Eqs1Sources
from scripts.study_extract_eqs1 import build as build_eqs1
from scripts.study_extract_liq1 import build as build_liq1
from scripts.study_extract_mmom1 import build as build_mmom1
from scripts.study_extract_pfd1 import build as build_pfd1
from scripts.study_extract_roll2 import Sources as Roll2Sources
from scripts.study_extract_roll2 import build as build_roll2
from scripts.study_extract_seas3 import build as build_seas3
from scripts.study_extract_sep1 import build as build_sep1
from scripts.study_extract_tail1 import build as build_tail1

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.studies import (
    _extract,
    ann1,
    att1,
    auc1,
    auc2,
    carry1,
    coi1,
    cycle1,
    eqs1,
    fly1,
    fomc1,
    gk112,
    hlw1,
    intl1,
    inv1,
    liq1,
    mmom1,
    oni1,
    ops1,
    opx1,
    pfd1,
    pol1,
    pre1,
    reb1,
    roll2,
    seas3,
    sep1,
    spk1,
    stir1,
    sup1,
    tail1,
    tsm1,
    vol1,
    vvr1,
    xmom1,
    zq1,
)


def test_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        auc1.bars_1s(
            "ES", pd.Timestamp("2020-01-02", tz="UTC"), pd.Timestamp("2020-01-03", tz="UTC")
        )


def test_naive_bounds_are_refused() -> None:
    with pytest.raises(ValueError, match="tz-aware"):
        auc1.bars_1s("ZN", "2020-01-02", "2020-01-03")


def test_naive_windows_are_refused() -> None:
    w = pd.DataFrame(
        {"key": [1], "start": [pd.Timestamp("2020-01-02")], "end": [pd.Timestamp("2020-01-03")]}
    )
    with pytest.raises(ValueError, match="tz-aware"):
        auc1.bars_1s_windows("ZN", w)


def test_fomc1_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        fomc1.bars_1m("SR3")


def test_zq1_unknown_root_and_series_are_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        zq1.settle("ZN")
    with pytest.raises(ValueError, match="unknown series"):
        zq1.macro("cpi")


def test_vol1_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        vol1.bars_1m("ZB")


def test_carry1_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        carry1.bars_1m("UB")


def test_att1_unknown_root_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        att1.bars_1m("ES")


def test_reb1_cross_root_is_es_only() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        reb1.xbars_1m("NQ")


def test_xmom1_reads_the_reb1_extract() -> None:
    assert xmom1.EXTRACT == "reb1"
    assert xmom1.study_dir() == reb1.study_dir()
    assert xmom1.ROOTS == reb1.ROOTS
    with pytest.raises(ValueError, match="unknown root"):
        xmom1.xbars_1m("NQ")


def test_ann1_reads_the_att1_extract() -> None:
    assert ann1.EXTRACT == "att1"
    assert ann1.study_dir() == att1.study_dir()
    assert ann1.ROOTS == att1.ROOTS


def test_cycle1_has_its_own_extract() -> None:
    assert cycle1.NAME == "cycle1"
    assert cycle1.ROOTS == carry1.ROOTS
    assert cycle1.NAME != carry1.NAME


@pytest.mark.parametrize("worker_layout", [False, True], ids=["local", "worker"])
def test_sup1_reads_supply_and_carry_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, worker_layout: bool
) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    directory = tmp_path if worker_layout else tmp_path / "studies" / "sup1"
    (directory / "supply").mkdir(parents=True)
    (directory / "MANIFEST.json").write_text('{"study": "SUP-1"}\n')
    expected = pd.DataFrame(
        {
            "e": pd.to_datetime(["2022-11-30"], utc=True),
            "mspd_published": pd.to_datetime(["2022-12-06 21:00"], utc=True),
            "tye_private": [123e9],
        }
    )
    expected.to_parquet(directory / "supply" / "monthly.parquet", index=False)
    part = directory / "bars_1m" / "root=ZN" / "part.parquet"
    part.parent.mkdir(parents=True)
    bars = pd.DataFrame({"ts": pd.to_datetime(["2022-12-30 19:59"], utc=True), "is_front": [True]})
    bars.to_parquet(part, index=False)

    assert sup1.ROOTS == carry1.ROOTS
    assert sup1.study_dir() == directory
    assert sup1.manifest() == {"study": "SUP-1"}
    assert_frame_equal(sup1.supply(), expected)
    assert_frame_equal(sup1.bars_1m("ZN"), bars)


def test_sup1_extract_cuts_on_publication_and_preserves_frozen_copy(tmp_path: Path) -> None:
    build_extract = run_path(str(REPO_ROOT / "scripts" / "study_extract_sup1.py"))["build_extract"]
    start, cutoff = "2010-06-07", "2023-01-01"
    source = tmp_path / "carry1"
    source.mkdir()
    carry_manifest = {
        "study": "CARRY-1",
        "windows": {"holdout": [cutoff, "2026-11-20"]},
        "span": [start, cutoff],
        "roots": ["ZT", "ZF", "ZN", "ZB"],
        "counts": {"curves/gsw": 1},
    }
    (source / "MANIFEST.json").write_text(json.dumps(carry_manifest))
    (source / "quality.csv").write_text("session_date\n2022-12-30\n")
    (source / "desk_cost.toml").touch()
    expected = pd.DataFrame(
        {
            "e": pd.date_range("2022-09-30", periods=4, freq="ME", tz="UTC"),
            "mspd_published": pd.to_datetime(
                ["2022-11-04 20:00", "2022-12-31 23:59", "2023-01-01 00:00", "2023-01-06 21:00"],
                utc=True,
            ),
        }
    )
    monthly = tmp_path / "monthly.parquet"
    expected.to_parquet(monthly, index=False)
    output = tmp_path / "sup1"
    assert build_extract(source, monthly, output) == 2
    actual = pd.read_parquet(output / "supply" / "monthly.parquet")
    assert_frame_equal(actual, expected.iloc[:2])
    manifest = json.loads((output / "MANIFEST.json").read_text())
    assert manifest["study"] == "SUP-1"
    assert manifest["windows"]["development"] == [start, "2018-12-31"]
    assert manifest["windows"]["holdout"] == [cutoff, "2026-11-20"]
    assert manifest["sources"]["carry1"] == "studies/carry1"
    assert manifest["counts"] == {"curves/gsw": 1, "supply/monthly": 2}
    assert manifest["spans"]["supply/monthly"]["e"] == ["2022-09-30", "2022-10-31"]
    assert (output / "quality.csv").read_bytes() == (source / "quality.csv").read_bytes()
    assert (output / "desk_cost.toml").exists()
    assert json.loads((source / "MANIFEST.json").read_text()) == carry_manifest

    with pytest.raises(FileExistsError, match="extract already exists"):
        build_extract(source, monthly, output)
    carry_manifest["span"][1] = "2026-11-21"
    (source / "MANIFEST.json").write_text(json.dumps(carry_manifest))
    with pytest.raises(ValueError, match="same exclusive cutoff"):
        build_extract(source, monthly, tmp_path / "mismatched")


def test_oni1_refuses_roots_without_flow() -> None:
    assert oni1.NAME == "oni1"
    assert oni1.ROOTS == carry1.ROOTS
    with pytest.raises(ValueError, match="unknown root"):
        oni1.tickflow_1m("TN")


def test_pre1_refuses_roots_without_seconds() -> None:
    assert pre1.NAME == "pre1"
    assert pre1.ROOTS == carry1.ROOTS
    with pytest.raises(ValueError, match="unknown root"):
        pre1.bars_1s("ZB")


def test_ops1_reads_operations_and_six_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    directory = ops1.study_dir()
    (directory / "ops").mkdir(parents=True)
    tsy = pd.DataFrame({"operationId": ["OR 090110 1"], "operationDate": ["2010-09-01"]})
    tsy.to_csv(directory / "ops" / "fed_tsy_ops.csv", index=False)
    tsy.to_csv(directory / "ops" / "fed_ambs_ops.csv", index=False)
    part = directory / "bars_1m" / "root=UB" / "part.parquet"
    part.parent.mkdir(parents=True)
    bars = pd.DataFrame({"ts": pd.to_datetime(["2010-09-01 15:00"], utc=True), "is_front": [True]})
    bars.to_parquet(part, index=False)

    assert ops1.NAME != carry1.NAME
    assert set(carry1.ROOTS) < set(ops1.ROOTS)
    assert_frame_equal(ops1.fed_tsy_ops(), tsy)
    assert_frame_equal(ops1.fed_ambs_ops(), tsy)
    assert_frame_equal(ops1.bars_1m("UB"), bars)
    with pytest.raises(ValueError, match="unknown root"):
        ops1.bars_1m("ES")


def test_auc2_extract_cuts_the_holdout_and_keeps_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["auc2"]
    carry = tmp_path / "carry1"
    (carry / "bars_1m" / "root=ZN").mkdir(parents=True)
    manifest = {
        "study": "CARRY-1",
        "span": ["2010-06-07", "2023-01-01"],
        "counts": {"bars_1m/ZN": 1},
    }
    (carry / "MANIFEST.json").write_text(json.dumps(manifest))
    zn = pd.DataFrame({"ts": pd.to_datetime(["2022-12-30 19:59"], utc=True), "is_front": [True]})
    zn.to_parquet(carry / "bars_1m" / "root=ZN" / "part.parquet", index=False)
    pd.DataFrame({"root": ["ZN"]}).to_parquet(carry / "rolls.parquet", index=False)
    full = (
        '[instruments.ultra]\nroot = "UB"\ncost1 = -0.04\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.tens]\nroot = "ZN"\ncost1 = -0.03\ncost2 = 0.002\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    (carry / "desk_cost.toml").write_text(full)
    rolls = tmp_path / "rolls_volume.parquet"
    pd.DataFrame(
        {
            "root": ["UB", "UB", "ES"],
            "session_date": pd.to_datetime(["2022-12-30", "2023-01-03", "2022-12-30"]),
            "front_id": [11.0, 11.0, 99.0],
            "second_id": [12.0, 12.0, 98.0],
        }
    ).to_parquet(rolls, index=False)
    part = tmp_path / "norm" / "ohlcv-1m" / "root=UB" / "year=2022" / "part.parquet"
    part.parent.mkdir(parents=True)
    ub = pd.DataFrame(
        {
            "ts_event": pd.to_datetime(
                ["2022-12-30 19:59", "2022-12-30 19:59", "2022-12-30 19:59", "2023-01-03 19:59"],
                utc=True,
            ),
            "instrument_id": pd.array([11, 12, 13, 11], dtype="uint32"),
            "open": [1.0] * 4,
            "high": [1.0] * 4,
            "low": [1.0] * 4,
            "close": [1.0] * 4,
            "volume": pd.array([1] * 4, dtype="uint64"),
            "symbol": ["UBH3", "UBM3", "UBU3", "UBH3"],
            "session_date": [date(2022, 12, 30)] * 3 + [date(2023, 1, 3)],
        }
    )
    ub.to_parquet(part, index=False)
    calendars = tmp_path / "calendars"
    calendars.mkdir()
    pd.DataFrame(
        {"auction_date": ["2022-12-12", "2023-01-12"], "offering_amt": ["18000000000", ""]}
    ).to_csv(calendars / "treasury_auctions_notes_bonds.csv", index=False)
    pd.DataFrame({"date": ["2022-12-14", "2023-02-01"], "kind": ["statement"] * 2}).to_csv(
        calendars / "fomc_dates.csv", index=False
    )
    output = tmp_path / "studies" / "auc2"

    counts = build_auc2(carry, tmp_path / "norm", rolls, calendars, output, win=win)
    assert counts["bars_1m/UB"] == 2
    assert counts["rolls"] == 1
    assert counts["calendars/treasury_auctions_notes_bonds"] == 1
    assert counts["bars_1m/ZN"] == 1
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert auc2.study_dir() == output
    assert set(carry1.ROOTS) < set(auc2.ROOTS)
    bars = auc2.bars_1m("UB")
    assert bars["instrument_id"].tolist() == [11, 12]
    assert bars["is_front"].tolist() == [True, False]
    assert_frame_equal(auc2.bars_1m("ZN"), zn)
    assert auc2.rolls()["root"].tolist() == ["UB"]
    assert auc2.auctions().to_dict("list") == {
        "auction_date": ["2022-12-12"],
        "offering_amt": ["18000000000"],
    }
    assert auc2.fomc_dates()["date"].tolist() == ["2022-12-14"]
    assert auc2.manifest()["windows"]["holdout"][0] == "2023-01-01"
    cut = desk_cost.load(output / "desk_cost.toml")
    for root, model in desk_cost.parse(full).items():
        assert cut[model.root or root].order_cost_bp(3.0) == pytest.approx(model.order_cost_bp(3.0))
    assert cut["UB"].dv01_max_k == 3.0
    assert "-0.001" not in (output / "desk_cost.toml").read_text()
    with pytest.raises(ValueError, match="fitted range"):
        cut["UB"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        auc2.bars_1m("TN")
    with pytest.raises(FileExistsError, match="frozen"):
        build_auc2(carry, tmp_path / "norm", rolls, calendars, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_auc2(
            carry,
            tmp_path / "norm",
            rolls,
            calendars,
            tmp_path / "x",
            win=win | {"holdout": ["2022-12-01", "2026-11-20"]},
        )


def test_seas3_extract_cuts_the_holdout_and_keeps_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["seas3"]
    carry = tmp_path / "carry1"
    (carry / "bars_1m" / "root=ZN").mkdir(parents=True)
    (carry / "curves").mkdir()
    (carry / "macro").mkdir()
    manifest = {"study": "CARRY-1", "span": ["2010-06-07", "2023-01-01"], "counts": {}}
    (carry / "MANIFEST.json").write_text(json.dumps(manifest))
    days = [date(2022, 12, 29), date(2022, 12, 30), date(2023, 1, 3), date(2026, 12, 1)]
    zn = pd.DataFrame(
        {
            "ts": pd.to_datetime(
                ["2022-12-29 19:59", "2022-12-30 19:59", "2023-01-03 19:59", "2026-12-01 19:59"],
                utc=True,
            ),
            "session_date": days,
            "close": [1.0, 2.0, 3.0, 4.0],
            "is_front": [True] * 4,
        }
    )
    zn.to_parquet(carry / "bars_1m" / "root=ZN" / "part.parquet", index=False)
    pd.DataFrame({"root": ["ZN"] * 4, "session_date": days}).to_parquet(
        carry / "rolls.parquet", index=False
    )
    pd.DataFrame({"session_date": days, "n_bars": [1] * 4}).to_parquet(
        carry / "sessions.parquet", index=False
    )
    pd.DataFrame(
        {
            "date": pd.to_datetime(["2022-12-01", "2022-12-20"], utc=True),
            "available_at": pd.to_datetime(["2022-12-15", "2023-01-01"], utc=True),
        }
    ).to_parquet(carry / "curves" / "gsw.parquet", index=False)
    pd.DataFrame({"date": ["2022-12-30", "2023-01-03"], "effr": [4.33, 4.33]}).to_csv(
        carry / "macro" / "effr.csv", index=False
    )
    full = (
        '[instruments.tens]\nroot = "ZN"\ncost1 = -0.03\ncost2 = 0.002\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.ultra]\nroot = "UB"\ncost1 = -0.04\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    (carry / "desk_cost.toml").write_text(full)
    output = tmp_path / "studies" / "seas3"

    counts = build_seas3(carry, output, win=win)
    assert counts == {
        "bars_1m/ZN": 2,
        "rolls": 2,
        "sessions": 2,
        "curves/gsw": 1,
        "macro/effr": 1,
    }
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert seas3.study_dir() == output
    assert seas3.ROOTS == carry1.ROOTS
    bars = seas3.bars_1m("ZN")
    assert bars["session_date"].max() == date(2022, 12, 30)
    assert bars["close"].tolist() == [1.0, 2.0]
    assert len(seas3.rolls()) == 2
    assert len(seas3.sessions()) == 2
    assert seas3.gsw()["available_at"].max() < pd.Timestamp("2023-01-01", tz="UTC")
    assert seas3.effr()["date"].dt.year.tolist() == [2022]
    assert seas3.manifest()["windows"]["holdout"][0] == "2026-12-01"
    assert seas3.manifest()["span"] == ["2010-06-07", "2023-01-01"]
    assert seas3.manifest()["desk_cost_roots"] == ["ZN"]
    cut = desk_cost.load(output / "desk_cost.toml")
    assert set(cut) == {"ZN"}
    assert cut["ZN"].order_cost_bp(3.0) == pytest.approx(
        desk_cost.parse(full)["ZN"].order_cost_bp(3.0)
    )
    assert "0.002" not in (output / "desk_cost.toml").read_text()
    with pytest.raises(ValueError, match="fitted range"):
        cut["ZN"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        seas3.bars_1m("UB")
    with pytest.raises(FileExistsError, match="frozen"):
        build_seas3(carry, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_seas3(carry, tmp_path / "x", win=win | {"holdout": ["2022-12-01", "2028-11-30"]})
    assert (carry / "bars_1m" / "root=ZN" / "part.parquet").is_file()
    assert len(pd.read_parquet(carry / "bars_1m" / "root=ZN" / "part.parquet")) == 4


@dataclass(frozen=True, slots=True, kw_only=True)
class _Mmom1Sources:
    carry: Path
    rolls: Path
    calendars: Path
    zb: pd.DataFrame
    gsw: pd.DataFrame
    full: str


def _mmom1_sources(tmp_path: Path) -> _Mmom1Sources:
    """Synthetic CARRY-1 extract, roll table, UB bars and FOMC calendar straddling the cut."""
    carry = tmp_path / "carry1"
    (carry / "bars_1m" / "root=ZB").mkdir(parents=True)
    manifest = {
        "study": "CARRY-1",
        "span": ["2010-06-07", "2023-01-01"],
        "counts": {"bars_1m/ZB": 1},
    }
    (carry / "MANIFEST.json").write_text(json.dumps(manifest))
    zb = pd.DataFrame({"ts": pd.to_datetime(["2022-12-30 19:59"], utc=True), "is_front": [True]})
    zb.to_parquet(carry / "bars_1m" / "root=ZB" / "part.parquet", index=False)
    pd.DataFrame({"root": ["ZB"]}).to_parquet(carry / "rolls.parquet", index=False)
    (carry / "curves").mkdir()
    gsw = pd.DataFrame({"available_at": pd.to_datetime(["2022-12-20"], utc=True)})
    gsw.to_parquet(carry / "curves" / "gsw.parquet", index=False)
    full = (
        '[instruments.ultra]\nroot = "UB"\ncost1 = -0.04\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.twos]\nroot = "ZT"\ncost1 = -0.02\ncost2 = 0.003\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    (carry / "desk_cost.toml").write_text(full)
    rolls = tmp_path / "rolls_volume.parquet"
    pd.DataFrame(
        {
            "root": ["UB", "UB", "ZT", "ES"],
            "session_date": pd.to_datetime(
                ["2022-12-30", "2023-01-03", "2022-12-30", "2022-12-30"]
            ),
            "front_id": [11.0, 11.0, 21.0, 99.0],
            "second_id": [12.0, 12.0, 22.0, 98.0],
        }
    ).to_parquet(rolls, index=False)
    part = tmp_path / "norm" / "ohlcv-1m" / "root=UB" / "year=2022" / "part.parquet"
    part.parent.mkdir(parents=True)
    ub = pd.DataFrame(
        {
            "ts_event": pd.to_datetime(
                ["2022-12-30 19:59", "2022-12-30 19:59", "2022-12-30 19:59", "2023-01-03 19:59"],
                utc=True,
            ),
            "instrument_id": pd.array([11, 12, 13, 11], dtype="uint32"),
            "open": [1.0] * 4,
            "high": [1.0] * 4,
            "low": [1.0] * 4,
            "close": [1.0] * 4,
            "volume": pd.array([1] * 4, dtype="uint64"),
            "symbol": ["UBH3", "UBM3", "UBU3", "UBH3"],
            "session_date": [date(2022, 12, 30)] * 3 + [date(2023, 1, 3)],
        }
    )
    ub.to_parquet(part, index=False)
    calendars = tmp_path / "calendars"
    calendars.mkdir()
    pd.DataFrame({"date": ["2022-12-14", "2023-02-01"], "kind": ["statement"] * 2}).to_csv(
        calendars / "fomc_dates.csv", index=False
    )
    return _Mmom1Sources(carry=carry, rolls=rolls, calendars=calendars, zb=zb, gsw=gsw, full=full)


def test_mmom1_extract_cuts_the_holdout_and_keeps_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["mmom1"]
    src = _mmom1_sources(tmp_path)
    carry, rolls, calendars = src.carry, src.rolls, src.calendars
    zb, gsw, full = src.zb, src.gsw, src.full
    output = tmp_path / "studies" / "mmom1"

    counts = build_mmom1(carry, tmp_path / "norm", rolls, calendars, output, win=win)
    assert counts["bars_1m/UB"] == 2
    assert counts["rolls"] == 2
    assert counts["calendars/fomc_dates"] == 1
    assert counts["bars_1m/ZB"] == 1
    assert not (output / "calendars" / "treasury_auctions_notes_bonds.csv").exists()
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert mmom1.study_dir() == output
    assert set(carry1.ROOTS) < set(mmom1.ROOTS)
    bars = mmom1.bars_1m("UB")
    assert bars["instrument_id"].tolist() == [11, 12]
    assert bars["is_front"].tolist() == [True, False]
    assert_frame_equal(mmom1.bars_1m("ZB"), zb)
    assert sorted(mmom1.rolls()["root"].tolist()) == ["UB", "ZT"]
    assert mmom1.rolls()["session_date"].max() < pd.Timestamp("2023-01-01")
    assert mmom1.fomc_dates()["date"].tolist() == ["2022-12-14"]
    assert_frame_equal(mmom1.gsw(), gsw)
    assert mmom1.manifest()["study"] == "MMOM-1"
    assert mmom1.manifest()["windows"]["holdout"][0] == "2023-01-01"
    assert mmom1.manifest()["desk_cost_roots"] == ["ZT", "UB"]
    cut = desk_cost.load(output / "desk_cost.toml")
    for root, model in desk_cost.parse(full).items():
        assert cut[model.root or root].order_cost_bp(3.0) == pytest.approx(model.order_cost_bp(3.0))
    assert cut["ZT"].dv01_max_k == 3.0
    text = (output / "desk_cost.toml").read_text()
    assert "-0.001" not in text
    assert "0.003" not in text
    with pytest.raises(ValueError, match="fitted range"):
        cut["UB"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        mmom1.bars_1m("TN")
    with pytest.raises(FileExistsError, match="frozen"):
        build_mmom1(carry, tmp_path / "norm", rolls, calendars, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_mmom1(
            carry,
            tmp_path / "norm",
            rolls,
            calendars,
            tmp_path / "x",
            win=win | {"holdout": ["2022-12-01", "2026-11-20"]},
        )
    (carry / "MANIFEST.json").write_text(
        json.dumps({"study": "CARRY-1", "span": ["2010-06-07", "2023-03-18"], "counts": {}})
    )
    with pytest.raises(ValueError, match="CARRY-1"):
        build_mmom1(carry, tmp_path / "norm", rolls, calendars, tmp_path / "y", win=win)


def test_pfd1_extract_copies_carry1_cuts_the_calendars_and_keeps_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["pfd1"]
    carry = tmp_path / "carry1"
    (carry / "bars_1m" / "root=ZT").mkdir(parents=True)
    manifest = {
        "study": "CARRY-1",
        "span": ["2010-06-07", "2023-01-01"],
        "counts": {"bars_1m/ZT": 1},
    }
    (carry / "MANIFEST.json").write_text(json.dumps(manifest))
    zt = pd.DataFrame({"ts": pd.to_datetime(["2022-12-30 19:59"], utc=True), "is_front": [True]})
    zt.to_parquet(carry / "bars_1m" / "root=ZT" / "part.parquet", index=False)
    pd.DataFrame({"root": ["ZT", "ZN"]}).to_parquet(carry / "rolls.parquet", index=False)
    full = (
        '[instruments.twos]\nroot = "ZT"\ncost1 = -0.02\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.tens]\nroot = "ZN"\ncost1 = -0.03\ncost2 = 0.002\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    (carry / "desk_cost.toml").write_text(full)
    calendars = tmp_path / "calendars"
    calendars.mkdir()
    pd.DataFrame(
        {
            "date": ["2022-12-14", "2022-12-21", "2023-02-01"],
            "kind": ["statement", "minutes", "statement"],
        }
    ).to_csv(calendars / "fomc_dates.csv", index=False)
    pd.DataFrame(
        {
            "date": ["2022-12-14", "2023-02-01"],
            "statement_et": ["14:00", "14:00"],
            "scheduled": ["1", "1"],
            "sep": ["1", "0"],
            "press_conference_et": ["14:30", "14:30"],
        }
    ).to_csv(calendars / "fomc_events.csv", index=False)
    output = tmp_path / "studies" / "pfd1"

    counts = build_pfd1(carry, calendars, output, win=win)
    assert counts["bars_1m/ZT"] == 1
    assert counts["calendars/fomc_dates"] == 2
    assert counts["calendars/fomc_events"] == 1
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert pfd1.study_dir() == output
    assert pfd1.ROOTS == carry1.ROOTS
    assert pfd1.NAME != carry1.NAME
    assert_frame_equal(pfd1.bars_1m("ZT"), zt)
    assert pfd1.rolls()["root"].tolist() == ["ZT", "ZN"]
    assert pfd1.fomc_dates()["date"].tolist() == ["2022-12-14", "2022-12-21"]
    assert pfd1.fomc_events().to_dict("list") == {
        "date": ["2022-12-14"],
        "statement_et": ["14:00"],
        "scheduled": ["1"],
        "sep": ["1"],
        "press_conference_et": ["14:30"],
    }
    assert pfd1.manifest()["windows"]["holdout"][0] == "2023-01-01"
    assert pfd1.manifest()["desk_cost_roots"] == ["ZT", "ZN"]
    cut = desk_cost.load(output / "desk_cost.toml")
    for root, model in desk_cost.parse(full).items():
        assert cut[model.root or root].order_cost_bp(3.0) == pytest.approx(model.order_cost_bp(3.0))
    assert cut["ZN"].dv01_max_k == 3.0
    assert "-0.001" not in (output / "desk_cost.toml").read_text()
    with pytest.raises(ValueError, match="fitted range"):
        cut["ZT"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        pfd1.bars_1m("UB")
    with pytest.raises(FileExistsError, match="frozen"):
        build_pfd1(carry, calendars, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_pfd1(
            carry, calendars, tmp_path / "x", win=win | {"holdout": ["2022-12-01", "2026-09-30"]}
        )
    full_span = manifest | {"span": ["2010-06-07", "2026-11-21"]}
    (carry / "MANIFEST.json").write_text(json.dumps(full_span))
    with pytest.raises(ValueError, match="CARRY-1"):
        build_pfd1(carry, calendars, tmp_path / "y", win=win)


def _eqs1_sources(tmp_path: Path) -> Eqs1Sources:
    """Synthetic raw inputs for the EQS-1 extract: kept rows sit on 2022-12-30 at 14:59 New York."""
    norm, ref, macro = tmp_path / "norm", tmp_path / "ref", tmp_path / "macro"
    kept, late = (
        pd.Timestamp("2022-12-30 19:59", tz="UTC"),
        pd.Timestamp("2022-12-30 21:00", tz="UTC"),
    )
    after = pd.Timestamp("2023-01-03 19:59", tz="UTC")
    bars = {
        "ES": [(kept, 11, "ESH3"), (kept, 12, "ESM3"), (kept, 13, "ESU3"), (after, 11, "ESH3")],
        "ZT": [(kept, 21, "ZTH3"), (late, 21, "ZTH3")],
        "GE": [
            (kept, 31, "GEZ3"),
            (kept, 32, "GEZ3-GEH4"),
            (kept, 33, "GEF3"),
            (after, 31, "GEZ3"),
        ],
        "SR3": [(kept, 41, "SR3U3"), (kept, 42, "SR3M3")],
        "ZQ": [(kept, 51, "ZQV3"), (late, 51, "ZQV3")],
    }
    for root, rows in bars.items():
        part = norm / "ohlcv-1m" / f"root={root}" / "year=2022" / "part.parquet"
        part.parent.mkdir(parents=True)
        ts = [t for t, _, _ in rows]
        pd.DataFrame(
            {
                "ts_event": pd.DatetimeIndex(ts),
                "instrument_id": pd.array([i for _, i, _ in rows], dtype="uint32"),
                "open": [99.0] * len(rows),
                "high": [99.0] * len(rows),
                "low": [99.0] * len(rows),
                "close": [99.0] * len(rows),
                "volume": pd.array([1] * len(rows), dtype="uint64"),
                "symbol": [s for _, _, s in rows],
                "session_date": [t.tz_convert("America/New_York").date() for t in ts],
            }
        ).to_parquet(part, index=False)
    ref.mkdir()
    pd.DataFrame(
        {
            "root": ["ES", "ZT", "ES", "UB"],
            "session_date": pd.to_datetime(
                ["2022-12-30", "2022-12-30", "2023-01-03", "2022-12-30"]
            ),
            "front_id": [11.0, 21.0, 11.0, 61.0],
            "second_id": [12.0, 22.0, 12.0, 62.0],
        }
    ).to_parquet(ref / "rolls_volume.parquet", index=False)
    for root, sym in (("GE", "GEZ3"), ("SR3", "SR3U3"), ("ZQ", "ZQV3")):
        part = ref / "daily_stats" / f"root={root}" / "part.parquet"
        part.parent.mkdir(parents=True)
        pd.DataFrame(
            {
                "instrument_id": pd.array([7, 7, 8], dtype="uint32"),
                "symbol": [sym, sym, f"{sym}-{sym}"],
                "trade_date": [date(2022, 12, 30), date(2023, 1, 3), date(2022, 12, 30)],
                "settle_px": [97.0, 97.5, 0.1],
                "settle_final": [True] * 3,
                "settle_at": pd.to_datetime(["2022-12-30 21:30"] * 3, utc=True),
            }
        ).to_parquet(part, index=False)
    pd.DataFrame(
        {
            "instrument_id": pd.array([11, 31, 32, 51, 71], dtype="uint32"),
            "raw_symbol": ["ESH3", "GEZ3", "GEZ3-GEH4", "ZQV3", "ZNH3"],
            "root": ["ES", "GE", "GE", "ZQ", "ZN"],
            "expiration": pd.to_datetime(
                ["2023-03-17", "2023-12-18", "2023-12-18", "2023-10-31", "2023-03-21"]
            ),
        }
    ).to_parquet(ref / "instruments.parquet", index=False)
    macro.mkdir()
    (macro / "effr.csv").write_text(
        "# source: FRED EFFR\ndate,effr\n2022-12-29,4.33\n2022-12-30,4.33\n2023-01-03,4.33\n"
    )
    (macro / "core_cpi.csv").write_text(
        "# source: FRED CPILFESL\ndate,core_cpi\n2022-11-01,300.0\n2022-12-01,301.0\n"
    )
    calendars = tmp_path / "calendars"
    calendars.mkdir()
    pd.DataFrame({"date": ["2022-12-14", "2023-02-01"], "kind": ["statement"] * 2}).to_csv(
        calendars / "fomc_dates.csv", index=False
    )
    pd.DataFrame(
        {
            "date": ["2022-12-14", "2023-02-01"],
            "statement_et": ["14:00"] * 2,
            "scheduled": ["1"] * 2,
        }
    ).to_csv(calendars / "fomc_events.csv", index=False)
    quality = tmp_path / "data_quality.csv"
    pd.DataFrame(
        {"date_from": ["2014-10-03", "2025-11-28"], "root": ["*", "*"], "action": ["exclude"] * 2}
    ).to_csv(quality, index=False)
    desk = tmp_path / "desk_cost.toml"
    desk.write_text(
        '[instruments.twos]\nroot = "ZT"\ncost1 = -0.02\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.tens]\nroot = "ZN"\ncost1 = -0.03\ncost2 = 0.002\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    return Eqs1Sources(
        norm=norm, ref=ref, macro=macro, calendars=calendars, quality=quality, desk=desk
    )


def _check_eqs1_readers() -> None:
    """The readers return only the kept rows of the synthetic EQS-1 extract."""
    es = eqs1.bars_1m("ES")
    assert es["instrument_id"].tolist() == [11, 12]
    assert es["is_front"].tolist() == [True, False]
    assert "is_front" not in eqs1.bars_1m("GE").columns
    assert eqs1.bars_1m("GE")["symbol"].tolist() == ["GEZ3"]
    assert eqs1.settlements("ZQ")["trade_date"].tolist() == [date(2022, 12, 30)]
    assert eqs1.rolls()["root"].tolist() == ["ES", "ZT"]
    assert eqs1.instruments()["raw_symbol"].tolist() == ["ESH3", "GEZ3", "ZQV3"]
    assert eqs1.effr()["date"].max() == pd.Timestamp("2022-12-29")
    assert eqs1.core_cpi()["date"].max() == pd.Timestamp("2022-11-01")
    assert eqs1.fomc_events()["date"].tolist() == ["2022-12-14"]
    assert eqs1.fomc_dates()["date"].tolist() == ["2022-12-14"]
    tr = eqs1.target_range()
    assert tr["effective_date"].max() == pd.Timestamp("2022-12-15")
    assert tr.loc[tr["effective_date"] == "2015-12-17", "lower_pct"].item() == 0.25


def test_eqs1_extract_keeps_marks_before_2023_and_only_the_zt_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["eqs1"]
    src = _eqs1_sources(tmp_path)
    output = tmp_path / "studies" / "eqs1"

    counts = build_eqs1(src, output, win=win)
    assert counts["bars_1m/ES"] == 2  # front and second; third contract and 2023 dropped
    assert counts["bars_1m/ZT"] == 1  # 16:00 bar dropped
    assert counts["bars_1m/GE"] == 1  # spread, serial month and 2023 dropped
    assert counts["bars_1m/SR3"] == 2
    assert counts["bars_1m/ZQ"] == 1
    assert counts["rolls"] == 2
    assert counts["settlements/GE"] == counts["settlements/ZQ"] == 1
    assert counts["instruments"] == 3  # no spread, no ZN
    assert counts["macro/effr"] == 1  # the 2022-12-30 value is published in 2023
    assert counts["macro/core_cpi"] == 1
    assert counts["calendars/fomc_events"] == 1
    assert counts["quality"] == 1
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert eqs1.study_dir() == output
    _check_eqs1_readers()
    man = eqs1.manifest()
    assert man["windows"]["holdout"][0] == "2023-01-01"
    assert man["desk_cost_roots"] == ["ZT"]
    cut = desk_cost.load(output / "desk_cost.toml")
    full = desk_cost.parse(src.desk.read_text())
    assert cut["ZT"].order_cost_bp(3.0) == pytest.approx(full["twos"].order_cost_bp(3.0))
    assert "ZN" not in (output / "desk_cost.toml").read_text()
    with pytest.raises(ValueError, match="fitted range"):
        cut["ZT"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        eqs1.bars_1m("ZN")
    with pytest.raises(ValueError, match="unknown root"):
        eqs1.settlements("ES")
    with pytest.raises(FileExistsError, match="frozen"):
        build_eqs1(src, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_eqs1(src, tmp_path / "x", win=win | {"holdout": ["2022-12-01", "2026-08-31"]})
    with pytest.raises(ValueError, match="three-month exits"):
        build_eqs1(src, tmp_path / "y", win=win | {"validation": ["2019-01-01", "2022-12-31"]})


def test_eqs1_contract_map() -> None:
    four = [eqs1.named_month(2019, m, eqs1.FOUR_QUARTERS) for m in range(1, 13)]
    assert four[:4] == [(2019, 12), (2019, 12), (2019, 12), (2020, 3)]
    assert all(m in eqs1.IMM_MONTHS for _, m in four)
    assert eqs1.named_month(2012, 8, eqs1.EIGHT_QUARTERS) == (2014, 6)
    assert eqs1.expiry_month("SR3", (2018, 6)) == (2018, 9)  # SR3M8 expired 2018-09-18
    assert eqs1.expiry_month("SR3", (2022, 12)) == (2023, 3)
    assert eqs1.expiry_month("GE", (2010, 6)) == (2010, 6)  # GEM0 expired 2010-06-14
    assert eqs1.stir_root(date(2022, 3, 31)) == "GE"
    assert eqs1.stir_root(date(2022, 4, 29)) == "SR3"
    with pytest.raises(ValueError, match="exactly one"):
        eqs1.named_month(2019, 3, (9, 10, 11, 12))  # December and March
    with pytest.raises(ValueError, match="exactly one"):
        eqs1.named_month(2019, 1, (1,))  # February only
    with pytest.raises(ValueError, match="1-12"):
        eqs1.named_month(2019, 13, eqs1.FOUR_QUARTERS)
    with pytest.raises(ValueError, match="unknown root"):
        eqs1.expiry_month("ES", (2019, 3))


def test_pol1_has_its_own_extract() -> None:
    assert pol1.NAME == "pol1"
    assert pol1.ROOTS == carry1.ROOTS
    assert pol1.NAME != carry1.NAME


def test_coi1_reads_its_own_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert coi1.ROOTS == carry1.ROOTS
    assert coi1.study_dir() != carry1.study_dir()
    for table, read in (
        ("cot/monthly_oi", coi1.monthly_oi),
        ("cme/daily_oi", coi1.daily_oi),
        ("cme/month_end_marks", coi1.month_end_marks),
    ):
        path = coi1.study_dir() / f"{table}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        frame = pd.DataFrame({"root": ["CL"], "ts": [pd.Timestamp("2022-12-30T20:00:00Z")]})
        frame.to_parquet(path, index=False)
        assert_frame_equal(read(), frame)


def test_vvr1_reads_its_own_equity_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert vvr1.ROOTS == carry1.ROOTS
    assert vvr1.study_dir() != carry1.study_dir()
    path = vvr1.study_dir() / "equity" / "daily.parquet"
    path.parent.mkdir(parents=True)
    frame = pd.DataFrame({"root": ["RTY", "ES"], "session_date": [date(2022, 12, 30)] * 2})
    frame.to_parquet(path, index=False)
    assert_frame_equal(vvr1.equity_daily("RTY"), frame.iloc[:1])
    with pytest.raises(ValueError, match="has no sessions"):
        vvr1.equity_daily("MES")
    with pytest.raises(ValueError, match="unknown root"):
        vvr1.equity_daily("ZN")


def test_tail1_extract_filters_dates_and_availability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "carry1"
    source.mkdir()
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["carry1"]
    (source / "MANIFEST.json").write_text(
        json.dumps(
            {
                "study": "CARRY-1",
                "windows": win,
                "span": ["2010-06-07", "2023-01-01"],
                "roots": list(carry1.ROOTS),
                "counts": {"sessions": 1},
            }
        )
    )
    (source / "desk_cost.toml").touch()
    sessions = pd.DataFrame({"session_date": [date(2022, 12, 30)]})
    sessions.to_parquet(source / "sessions.parquet", index=False)
    monthly = tmp_path / "monthly.parquet"
    raw = pd.DataFrame(
        {
            "trade_date": pd.to_datetime(["2023-01-31", "2022-12-30", "2023-01-01", "2022-11-30"]),
            "available_at": pd.to_datetime(
                [
                    "2023-01-31 23:00",
                    "2022-12-30 23:00",
                    "2023-01-01 23:00",
                    "2023-01-01 00:00",
                ],
                utc=True,
            ),
            "ljv_30d": [0.001, 0.002, 0.003, 0.004],
        }
    )
    raw.to_parquet(monthly, index=False)
    destination = tmp_path / "studies" / "tail1"
    build_tail1(source, monthly, destination)
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)

    assert tail1.study_dir() == destination
    assert_frame_equal(tail1.es_tail(), raw.iloc[[1]].reset_index(drop=True))
    assert_frame_equal(tail1.sessions(), sessions)
    assert tail1.manifest()["counts"]["es_tail/monthly"] == 1
    assert (destination / "desk_cost.toml").resolve() == source / "desk_cost.toml"


def test_intl1_refuses_unknown_series() -> None:
    assert intl1.NAME == "intl1"
    with pytest.raises(ValueError, match="unknown series"):
        intl1.foreign_yield("oat10")


def test_fly1_reads_the_carry1_extract() -> None:
    assert fly1.EXTRACT == "carry1"
    assert fly1.study_dir() == carry1.study_dir()
    assert fly1.ROOTS == carry1.ROOTS


def test_hlw1_reads_the_carry1_extract() -> None:
    assert hlw1.EXTRACT == "carry1"
    assert hlw1.study_dir() == carry1.study_dir()
    assert hlw1.ROOTS == carry1.ROOTS


def test_inv1_reads_the_carry1_extract() -> None:
    assert inv1.EXTRACT == "carry1"
    assert inv1.study_dir() == carry1.study_dir()
    assert inv1.ROOTS == carry1.ROOTS


def test_tsm1_reads_the_carry1_extract() -> None:
    assert tsm1.EXTRACT == "carry1"
    assert tsm1.study_dir() == carry1.study_dir()
    assert tsm1.ROOTS == carry1.ROOTS


def test_stir1_unknown_root_and_series_are_refused() -> None:
    with pytest.raises(ValueError, match="unknown root"):
        stir1.settle("SR3")
    with pytest.raises(ValueError, match="unknown series"):
        stir1.macro("payems")


@pytest.mark.parametrize("reader", [auc1, gk112], ids=["auc1", "gk112"])
@pytest.mark.parametrize("worker_layout", [False, True], ids=["local", "worker"])
def test_second_bars_use_utc_and_exclude_window_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reader: ModuleType, worker_layout: bool
) -> None:
    base = tmp_path / "worker's data"
    directory = base if worker_layout else base / "studies" / reader.NAME
    part = directory / "bars_1s" / "root=ZN" / "year=2020" / "part.parquet"
    part.parent.mkdir(parents=True)
    (directory / "MANIFEST.json").write_text('{"counts": {"bars": 4}}\n')
    monkeypatch.setattr(_extract, "DATA_DIR", base)

    start = pd.Timestamp("2020-01-02 08:30", tz="America/New_York")
    t0 = start.tz_convert("UTC")
    second = pd.Timedelta(seconds=1)
    session = date(2020, 1, 2)
    pd.DataFrame(
        {
            "ts": [t0 + 2 * second, t0 - second, t0 + second, t0],
            "session_date": session,
            "close": [3, 0, 2, 1],
        }
    ).to_parquet(part, index=False)

    assert reader.study_dir() == directory
    assert reader.manifest() == {"counts": {"bars": 4}}
    bars = reader.bars_1s("ZN", start, start + 2 * second)
    assert list(bars.columns) == ["ts", "session_date", "close", "root"]
    assert str(bars["ts"].dt.tz) == "UTC"
    assert bars["ts"].tolist() == [t0, t0 + second]
    assert bars["session_date"].tolist() == [session, session]
    assert bars["close"].tolist() == [1, 2]

    windows = pd.DataFrame(
        {
            "key": [2, 1],
            "start": [start + second, start],
            "end": [start + 3 * second, start + 2 * second],
        }
    )
    selected = reader.bars_1s_windows("ZN", windows)
    assert list(selected[["key", "close"]].itertuples(index=False, name=None)) == [
        (1, 1),
        (1, 2),
        (2, 2),
        (2, 3),
    ]


def test_gk112_minute_reader_uses_the_requested_root_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    path = gk112.study_dir() / "bars_1m" / "root=EXTRA" / "part.parquet"
    path.parent.mkdir(parents=True)
    expected = pd.DataFrame({"close": [115.0]})
    expected.to_parquet(path, index=False)

    assert_frame_equal(gk112.bars_1m("EXTRA"), expected)


def test_study_sessions_read_the_extract_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    directory = fomc1.study_dir()
    directory.mkdir(parents=True)
    expected = pd.DataFrame({"session_date": [date(2020, 1, 2)], "regular": [True]})
    expected.to_parquet(directory / "sessions.parquet", index=False)

    assert_frame_equal(fomc1.sessions(), expected)


def _opx1_oi_row(trade: str, expiry: str, series: str, strike: float, settle: float | None) -> dict:
    return {
        "trade_date": date.fromisoformat(trade),
        "family": "ZN",
        "option_root": series[:3],
        "series": series,
        "weekday_label": "friday",
        "expiry_at": pd.Timestamp(f"{expiry} 22:00", tz="UTC"),
        "expiry_date": date.fromisoformat(expiry),
        "underlying": "ZNH3",
        "underlying_id": 7,
        "strike_px": strike,
        "side": "C",
        "open_interest": 100,
        "ts_recv": pd.Timestamp(f"{trade} 02:00", tz="UTC"),
        "available_at": pd.Timestamp(f"{trade} 02:00", tz="UTC"),
        "open_interest_last": 100,
        "last_changed_at": pd.Timestamp(f"{trade} 02:00", tz="UTC"),
        "oi_revised": False,
        "ref_date_inferred": False,
        "definition_at": pd.Timestamp("2022-11-01", tz="UTC"),
        "settle_px": 0.5,
        "future_settle_px": settle,
        "future_settle_at": pd.Timestamp(f"{trade} 21:00", tz="UTC"),
        "futures_session": True,
    }


def test_opx1_extract_keeps_expiring_series_before_the_holdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    carry = tmp_path / "carry1"
    carry.mkdir()
    (carry / "MANIFEST.json").write_text(
        json.dumps(
            {
                "study": "CARRY-1",
                "span": ["2010-06-07", "2023-01-01"],
                "roots": list(carry1.ROOTS),
                "counts": {"bars_1m/ZN": 1},
            }
        )
    )
    (carry / "desk_cost.toml").touch()
    sessions = pd.DataFrame({"session_date": [date(2022, 12, 16)]})
    sessions.to_parquet(carry / "sessions.parquet", index=False)

    panel = tmp_path / "panel"
    (panel / "oi" / "year=2022").mkdir(parents=True)
    rows = [
        _opx1_oi_row("2022-12-15", "2022-12-16", "ZN3Z2", 112.0, 112.4),  # kept
        _opx1_oi_row("2022-12-15", "2022-12-16", "ZN3Z2", 114.0, 112.4),  # beyond 1.5 points
        _opx1_oi_row("2022-12-16", "2022-12-16", "ZN3Z2", 112.0, 112.4),  # the expiry date itself
        _opx1_oi_row("2022-11-25", "2022-12-16", "ZN3Z2", 112.0, 112.4),  # more than 14 days before
        _opx1_oi_row("2022-12-09", "2022-12-16", "ZN3Z2", 118.0, None),  # no settlement: kept
        _opx1_oi_row("2022-12-30", "2023-01-06", "ZN1F3", 112.0, 112.4),  # holdout expiry
    ]
    pd.DataFrame(rows).to_parquet(panel / "oi" / "year=2022" / "part.parquet", index=False)
    expiries = pd.DataFrame(
        {
            "family": ["ZN", "ZN"],
            "series": ["ZN3Z2", "ZN1F3"],
            "expiry_date": [date(2022, 12, 16), date(2023, 1, 6)],
            "underlying": ["ZNH3", "ZNH3"],
            "underlying_id": pd.array([7, 7], dtype="uint32"),
        }
    )
    expiries.to_parquet(panel / "expiries.parquet", index=False)

    norm = tmp_path / "norm"
    (norm / "root=ZN" / "year=2022").mkdir(parents=True)
    ts = pd.to_datetime(
        ["2022-12-16 20:00", "2022-12-16 21:30", "2022-12-16 20:00", "2022-12-28 15:00"], utc=True
    )
    bars = pd.DataFrame(
        {
            "ts_event": ts,
            "instrument_id": pd.array([7, 7, 8, 7], dtype="uint32"),
            "open": 112.0,
            "high": 112.1,
            "low": 111.9,
            "close": 112.0,
            "volume": pd.array([5, 5, 5, 5], dtype="uint64"),
            "symbol": ["ZNH3", "ZNH3", "ZNZ2", "ZNH3"],
            "session_date": [date(2022, 12, 16)] * 3 + [date(2022, 12, 28)],
        }
    )
    bars.to_parquet(norm / "root=ZN" / "year=2022" / "part.parquet", index=False)

    build = run_path(str(REPO_ROOT / "scripts" / "study_extract_opx1.py"))["build"]
    output = tmp_path / "studies" / "opx1"
    counts = build(carry, panel, norm, output)
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)

    assert opx1.study_dir() == output
    oi = opx1.option_oi("ZN")
    assert sorted(zip(oi["trade_date"].astype(str), oi["strike_px"], strict=True)) == [
        ("2022-12-09", 118.0),
        ("2022-12-15", 112.0),
    ]
    assert "settle_px" not in oi.columns
    assert opx1.option_oi("ZF").empty
    assert list(opx1.expiries()["series"]) == ["ZN3Z2"]
    under = opx1.underlying_1m("ZN")
    assert list(under["ts"]) == [ts[0], ts[3]]  # 15:00 ET bars of the underlying only
    assert set(under["underlying"]) == {"ZNH3"}
    assert opx1.fomc_events()["date"].max() < pd.Timestamp("2023-01-01")
    assert opx1.bls_0830()["date"].max() < pd.Timestamp("2023-01-01")
    assert opx1.auctions()["auction_date"].max() < pd.Timestamp("2023-01-01")
    assert_frame_equal(opx1.sessions(), sessions)
    manifest = opx1.manifest()
    assert manifest["study"] == "OPX-1"
    assert manifest["windows"]["holdout"][0] == "2023-01-01"
    assert counts["option_oi/ZN"] == 2
    assert manifest["counts"]["bars_1m/ZN"] == 1
    assert (output / "desk_cost.toml").resolve() == (carry / "desk_cost.toml").resolve()
    with pytest.raises(ValueError, match="unknown option family"):
        opx1.option_oi("ZT")
    with pytest.raises(ValueError, match="unknown root"):
        opx1.bars_1m("UB")
    with pytest.raises(FileExistsError, match="already exists"):
        build(carry, panel, norm, output)


def _spk1_speech_rows() -> pd.DataFrame:
    base = {
        "kind": "speech",
        "time_feed_et": "12:00",
        "time_pdf": "12:00",
        "tz_pdf": "EST",
        "time_pdf_et": "12:00",
        "time_et": "12:00",
        "time_source": "pdf",
        "time_flag": "agree",
        "role": "Chair",
        "speaker": "Chair A",
        "title": "Outlook",
        "venue": "At a club",
        "url": "/newsevents/speech/a.htm",
        "time_usable": "True",
        "prerecorded": "False",
        "listed_in_year_page": "True",
        "in_blackout": "False",
        "fomc_statement_day": "False",
        "fomc_minutes_day": "False",
        "blackout_meeting": "",
        "note": "",
    }
    rows = [
        {**base, "date": "2018-11-28", "ts_utc": "2018-11-28T17:00:00+00:00"},
        {
            **base,
            "date": "2022-12-30",
            "time_et": "",
            "ts_utc": "",
            "time_usable": "False",
            "in_blackout": "True",
            "blackout_meeting": "December 13-14",
        },
        {**base, "date": "2023-01-04", "ts_utc": "2023-01-04T17:00:00+00:00"},
    ]
    return pd.DataFrame(rows)


def test_spk1_extract_cuts_speeches_at_the_holdout(tmp_path: Path) -> None:
    build_extract = run_path(str(REPO_ROOT / "scripts" / "study_extract_spk1.py"))["build_extract"]
    cut = "2023-01-01"
    source = tmp_path / "carry1"
    source.mkdir()
    carry_manifest = {
        "study": "CARRY-1",
        "windows": {"holdout": [cut, "2026-11-20"]},
        "span": ["2010-06-07", cut],
        "roots": ["ZT", "ZF", "ZN", "ZB"],
        "counts": {"bars_1m/ZN": 1},
    }
    (source / "MANIFEST.json").write_text(json.dumps(carry_manifest))
    (source / "desk_cost.toml").touch()
    speeches = tmp_path / "fed_board_speeches.csv"
    speeches.write_text("# source: synthetic\n" + _spk1_speech_rows().to_csv(index=False))
    calendar = tmp_path / "board_calendar.csv"
    pd.DataFrame(
        {
            "date": ["2022-12-01", "2023-01-05"],
            "time": ["10:00 a.m.", "1:00 p.m."],
            "type": ["Speeches", "Testimony"],
            "title": ["Speech - Chair A", "Testimony - Chair A"],
            "description": ["", ""],
            "location": ["", ""],
        }
    ).to_csv(calendar, index=False)
    output = tmp_path / "spk1"

    assert build_extract(source, speeches, calendar, output) == 2
    table = pd.read_parquet(output / "speeches" / "fed_board.parquet")
    assert table["date"].tolist() == ["2018-11-28", "2022-12-30"]
    assert table["ts_utc"].iloc[0] == pd.Timestamp("2018-11-28T17:00:00Z")
    assert pd.isna(table["ts_utc"].iloc[1])
    assert table["time_usable"].tolist() == [True, False]
    assert table["in_blackout"].tolist() == [False, True]
    assert pd.read_parquet(output / "speeches" / "board_calendar.parquet")["date"].tolist() == [
        "2022-12-01"
    ]
    manifest = json.loads((output / "MANIFEST.json").read_text())
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["spk1"]
    assert manifest["study"] == "SPK-1"
    assert manifest["windows"] == windows
    assert windows["holdout"][0] == cut
    assert manifest["counts"] == {
        "bars_1m/ZN": 1,
        "speeches/fed_board": 2,
        "speeches/board_calendar": 1,
    }
    assert (output / "desk_cost.toml").exists()
    assert json.loads((source / "MANIFEST.json").read_text()) == carry_manifest

    with pytest.raises(FileExistsError, match="extract already exists"):
        build_extract(source, speeches, calendar, output)
    bad = _spk1_speech_rows().assign(time_usable="True", ts_utc="")
    speeches.write_text(bad.to_csv(index=False))
    with pytest.raises(ValueError, match="time_usable"):
        build_extract(source, speeches, calendar, tmp_path / "bad")
    carry_manifest["span"][1] = "2026-11-21"
    (source / "MANIFEST.json").write_text(json.dumps(carry_manifest))
    with pytest.raises(ValueError, match="same exclusive cutoff"):
        build_extract(source, speeches, calendar, tmp_path / "mismatched")


def test_spk1_reads_its_speech_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert spk1.ROOTS == carry1.ROOTS
    assert spk1.study_dir() != carry1.study_dir()
    folder = spk1.study_dir() / "speeches"
    folder.mkdir(parents=True)
    table = pd.DataFrame({"date": ["2018-11-28"], "ts_utc": [pd.Timestamp("2018-11-28T17:00:00Z")]})
    table.to_parquet(folder / "fed_board.parquet", index=False)
    cal = pd.DataFrame({"date": ["2018-11-28"], "time": ["12:00 p.m."]})
    cal.to_parquet(folder / "board_calendar.parquet", index=False)
    assert_frame_equal(spk1.speeches(), table)
    assert_frame_equal(spk1.board_calendar(), cal)
    with pytest.raises(ValueError, match="unknown root"):
        spk1.bars_1m("UB")


def _liq1_sources(tmp_path: Path) -> tuple[Path, Path, Path, Path, str]:
    """Synthetic ONI-1 and OFI-1 extracts, VIX and calendars; kept rows sit on 2022-12-30."""
    oni, ofi = tmp_path / "oni1", tmp_path / "ofi1"
    (oni / "bars_1m" / "root=ZN").mkdir(parents=True)
    oni_manifest = {
        "study": "ONI-1",
        "span": ["2010-06-07", "2023-01-01"],
        "roots": ["ZN"],
        "counts": {"bars_1m/ZN": 1},
    }
    (oni / "MANIFEST.json").write_text(json.dumps(oni_manifest))
    zn = pd.DataFrame({"ts": pd.to_datetime(["2022-12-30 23:30"], utc=True), "is_front": [True]})
    zn.to_parquet(oni / "bars_1m" / "root=ZN" / "part.parquet", index=False)
    full = (
        '[instruments.fives]\nroot = "ZF"\ncost1 = -0.04\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.tens]\nroot = "ZN"\ncost1 = -0.03\ncost2 = 0.002\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    (oni / "desk_cost.toml").write_text(full)
    windows = {
        "development": ["2010-06-07", "2018-12-31"],
        "validation": ["2019-01-01", "2022-12-31"],
        "calibration": ["2025-12-01", "2026-11-27"],
    }
    ofi_manifest = {"study": "OFI-1", "windows": windows}
    ofi.mkdir()
    (ofi / "MANIFEST.json").write_text(json.dumps(ofi_manifest))
    days = pd.to_datetime(["2022-12-30", "2025-12-01"])
    for table in ("bars_1m", "tickflow_1m", "flow_1m"):
        for root in liq1.OFI_ROOTS:
            part = ofi / table / f"root={root}"
            part.mkdir(parents=True)
            pd.DataFrame({"session_date": days.date, "x": [1.0, 2.0]}).to_parquet(
                part / "part.parquet", index=False
            )
    for name in ("sessions.parquet", "rolls.parquet"):
        pd.DataFrame({"session_date": days, "y": [1, 2]}).to_parquet(ofi / name, index=False)
    pd.DataFrame({"raw_symbol": ["ZFH3"]}).to_parquet(ofi / "instruments.parquet", index=False)
    pd.DataFrame({"z": [1]}).to_parquet(ofi / "dataset_condition.parquet", index=False)
    (ofi / "quality.csv").write_text("start,action\n2014-10-03,exclude\n")
    vix = tmp_path / "vix.csv"
    vix.write_text(
        "# source: FRED VIXCLS\ndate,vix\n2022-12-29,21.4\n2022-12-30,21.7\n2023-01-03,22.9\n"
    )
    calendars = tmp_path / "calendars"
    calendars.mkdir()
    for name in ("fomc_events.csv", "fomc_dates.csv"):
        pd.DataFrame({"date": ["2022-12-14", "2023-02-01"], "kind": ["statement"] * 2}).to_csv(
            calendars / name, index=False
        )
    return oni, ofi, vix, calendars, full


def test_liq1_extract_cuts_the_holdout_and_keeps_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["liq1"]
    oni, ofi, vix, calendars, full = _liq1_sources(tmp_path)
    output = tmp_path / "studies" / "liq1"

    counts = build_liq1(oni, ofi, vix, calendars, output, win=win)
    assert counts["bars_1m/ZN"] == 1
    assert counts["macro/vix"] == 2
    assert counts["calendars/fomc_events"] == counts["calendars/fomc_dates"] == 1
    assert counts["ofi1/bars_1m/ZF"] == counts["ofi1/tickflow_1m/UB"] == 1
    assert counts["ofi1/sessions"] == counts["ofi1/rolls"] == 1
    assert not (output / "ofi1" / "flow_1m").exists()
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert liq1.study_dir() == output
    assert_frame_equal(liq1.bars_1m("ZN"), pd.read_parquet(oni / "bars_1m" / "root=ZN"))
    assert liq1.vix()["date"].max() == pd.Timestamp("2022-12-30")
    assert liq1.vix()["vix"].tolist() == [21.4, 21.7]
    assert liq1.fomc_events()["date"].tolist() == ["2022-12-14"]
    assert liq1.ofi1_bars_1m("ZF")["session_date"].tolist() == [date(2022, 12, 30)]
    assert liq1.ofi1_sessions()["session_date"].max() < pd.Timestamp("2023-01-01")
    assert liq1.manifest()["windows"]["holdout"][0] == "2023-01-01"
    assert liq1.manifest()["vix_span"] == ["2022-12-29", "2022-12-30"]
    sub = json.loads((liq1.ofi1_dir() / "MANIFEST.json").read_text())
    assert sub["study"] == "OFI-1"
    assert "calibration" not in sub["windows"]
    for desk in (output / "desk_cost.toml", liq1.ofi1_dir() / "desk_cost.toml"):
        cut = desk_cost.load(desk)
        for root, model in desk_cost.parse(full).items():
            assert cut[model.root or root].order_cost_bp(3.0) == pytest.approx(
                model.order_cost_bp(3.0)
            )
        assert "-0.001" not in desk.read_text()
        with pytest.raises(ValueError, match="fitted range"):
            cut["ZN"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        liq1.bars_1m("UB")
    with pytest.raises(ValueError, match="unknown root"):
        liq1.ofi1_tickflow_1m("TN")
    with pytest.raises(FileExistsError, match="frozen"):
        build_liq1(oni, ofi, vix, calendars, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_liq1(
            oni,
            ofi,
            vix,
            calendars,
            tmp_path / "x",
            win=win | {"holdout": ["2022-12-01", "2026-11-20"]},
        )
    wrong = {"study": "CARRY-1", "span": ["2010-06-07", "2023-01-01"], "counts": {}}
    (oni / "MANIFEST.json").write_text(json.dumps(wrong))
    with pytest.raises(ValueError, match="ONI-1"):
        build_liq1(oni, ofi, vix, calendars, tmp_path / "y", win=win)


_SEP_NOTE = "# SEP medians (synthetic)\n# second note line\n"
_SEP_HEADER = "release_date,year0,median_y0_pct,median_y1_pct,median_y2_pct,n_y1,source\n"


def test_sep1_extract_drops_es_keeps_sep_rows_before_2023_and_only_the_zt_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = _eqs1_sources(tmp_path)
    eqs1_dir = tmp_path / "studies" / "eqs1"
    build_eqs1(src, eqs1_dir, win=tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["eqs1"])
    sep_table = tmp_path / "sep_medians.csv"
    sep_table.write_text(
        _SEP_NOTE
        + _SEP_HEADER
        + "2022-09-21,2022,4.375,4.625,3.875,19,u\n"
        + "2022-12-14,2022,4.375,5.125,4.125,19,u\n"
        + "2023-03-22,2023,5.125,4.25,3.125,18,u\n"
    )
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["sep1"]
    output = tmp_path / "studies" / "sep1"

    counts = build_sep1(eqs1_dir, sep_table, output, win=win)
    assert counts["calendars/sep_medians"] == 2  # the 2023 release is holdout
    assert counts["rolls"] == 1  # ZT only
    assert counts["instruments"] == 2  # no ES
    assert "bars_1m/ES" not in counts
    assert "macro/core_cpi" not in counts
    assert not (output / "bars_1m" / "root=ES").exists()
    assert not (output / "macro" / "core_cpi.csv").exists()
    assert (output / "calendars" / "sep_medians.csv").read_text().startswith(_SEP_NOTE)
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert sep1.study_dir() == output
    assert sep1.sep_medians()["release_date"].tolist() == [date(2022, 9, 21), date(2022, 12, 14)]
    assert sep1.rolls()["root"].tolist() == ["ZT"]
    assert sep1.instruments()["raw_symbol"].tolist() == ["GEZ3", "ZQV3"]
    assert sep1.bars_1m("GE")["symbol"].tolist() == ["GEZ3"]
    assert sep1.bars_1m("ZT")["is_front"].tolist() == [True]
    assert sep1.settlements("SR3")["trade_date"].tolist() == [date(2022, 12, 30)]
    assert sep1.effr()["date"].max() == pd.Timestamp("2022-12-29")
    assert sep1.fomc_events()["date"].tolist() == ["2022-12-14"]
    assert sep1.target_range()["effective_date"].max() == pd.Timestamp("2022-12-15")
    man = sep1.manifest()
    assert man["study"] == "SEP-1"
    assert man["windows"]["holdout"][0] == "2023-01-01"
    assert man["desk_cost_roots"] == ["ZT"]
    cut = desk_cost.load(output / "desk_cost.toml")
    full = desk_cost.parse(src.desk.read_text())
    assert cut["ZT"].order_cost_bp(3.0) == pytest.approx(full["twos"].order_cost_bp(3.0))
    with pytest.raises(ValueError, match="fitted range"):
        cut["ZT"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        sep1.bars_1m("ES")
    with pytest.raises(FileExistsError, match="frozen"):
        build_sep1(eqs1_dir, sep_table, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_sep1(
            eqs1_dir, sep_table, tmp_path / "x", win=win | {"holdout": ["2022-12-01", "2026-06-30"]}
        )
    with pytest.raises(ValueError, match="2022-09-30"):
        build_sep1(
            eqs1_dir,
            sep_table,
            tmp_path / "y",
            win=win | {"validation": ["2019-01-01", "2022-12-31"]},
        )
    with pytest.raises(ValueError, match="EQS-1"):
        build_sep1(output, sep_table, tmp_path / "z", win=win)


def test_sep1_dots_contracts_and_weights(tmp_path: Path) -> None:
    table = tmp_path / "sep.csv"
    table.write_text(
        _SEP_NOTE
        + _SEP_HEADER
        + "2014-12-17,2014,0.125,1.125,2.5,17,u\n"
        + "2015-03-18,2015,0.625,1.875,3.125,17,u\n"
        + "2015-06-17,2015,0.625,1.625,,17,u\n"
    )
    med = sep1.read_sep_medians(table)
    assert sep1.dot_pct(med, date(2015, 3, 18), 2016) == 1.875
    assert sep1.dot_pct(med, date(2015, 6, 17), 2017) is None  # blank cell
    assert sep1.dot_pct(med, date(2015, 3, 18), 2018) is None  # beyond the last year
    assert sep1.stale_dot_pct(med, date(2015, 3, 18), 2016) == 2.5  # December's year after next
    assert sep1.stale_dot_pct(med, date(2015, 6, 17), 2016) == 1.875
    assert sep1.stale_dot_pct(med, date(2014, 12, 17), 2015) is None
    with pytest.raises(ValueError, match="no single SEP release"):
        sep1.dot_pct(med, date(2015, 4, 1), 2016)
    assert sep1.target_contract(date(2015, 3, 19), 2016) == ("GE", (2016, 12), (2016, 12))
    assert sep1.target_contract(date(2022, 6, 16), 2023) == ("SR3", (2023, 12), (2024, 3))
    assert sep1.basis_named_month(date(2015, 3, 19)) == (2015, 6)
    assert sep1.basis_named_month(date(2015, 12, 31)) == (2016, 3)
    assert sep1.basis_zq_months((2015, 12)) == ((2016, 1), (2016, 2))
    assert sep1.basis_zq_months((2016, 6)) == ((2016, 7), (2016, 8))
    tr = pd.DataFrame(
        {
            "effective_date": pd.to_datetime(["2008-12-16", "2015-12-17"]),
            "lower_pct": [0.0, 0.25],
            "upper_pct": [0.25, 0.5],
        }
    )
    assert sep1.target_midpoint_pct(tr, date(2015, 12, 16)) == 0.125
    assert sep1.target_midpoint_pct(tr, date(2015, 12, 17)) == 0.375
    with pytest.raises(ValueError, match="no target range"):
        sep1.target_midpoint_pct(tr, date(2008, 1, 2))
    assert sep1.gap_weight(50.0) == 1.0
    assert sep1.gap_weight(-12.5) == -0.5
    assert sep1.gap_weight(-80.0) == -1.0


def test_sep1_event_sessions() -> None:
    grid = [d.date() for d in pd.bdate_range("2015-01-02", "2015-12-31")]
    rel = [date(2015, 3, 18), date(2015, 6, 17), date(2015, 7, 4), date(2015, 9, 17)]
    with pytest.raises(ValueError, match="no holding session"):
        sep1.sep_events(grid, [date(2015, 3, 18), date(2015, 3, 19)])
    ev = sep1.sep_events(grid, rel)
    first = ev[0]
    assert (first.pre, first.statement, first.entry) == (
        date(2015, 3, 17),
        date(2015, 3, 18),
        date(2015, 3, 19),
    )
    assert first.exit == date(2015, 6, 16)
    assert first.dot_decision == grid[grid.index(date(2015, 3, 18)) + sep1.DOT_LAG_SESSIONS]
    assert ev[1].dot_decision is None  # the next release is too close
    assert ev[2].statement == date(2015, 7, 6)  # a Saturday release maps to the next session
    assert ev[-1].exit is None
    assert ev[-1].dot_decision is None
    with pytest.raises(ValueError, match="sorted"):
        sep1.sep_events(grid[::-1], rel)
    with pytest.raises(ValueError, match="no pre-release"):
        sep1.sep_events(grid, [date(2015, 1, 2)])


def test_sep1_config_table_matches_the_published_medians_and_window_counts() -> None:
    med = sep1.read_sep_medians(CONFIG_DIR / "calendars" / "sep_medians.csv")
    assert len(med) == 59
    assert med["release_date"].min() == date(2012, 1, 25)
    for k in range(3):
        t1, mm = med[f"table1_y{k}_pct"], med[f"median_y{k}_pct"]
        on = t1.notna() & mm.notna()
        assert ((mm[on] + 1e-9).round(1) - t1[on]).abs().max() < 0.051
    assert sep1.dot_pct(med, date(2015, 12, 16), 2016) == 1.375
    assert sep1.dot_pct(med, date(2012, 12, 12), 2013) == 0.125
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["sep1"]
    events: dict[str, int] = {}
    for name in ("development", "validation", "holdout"):
        a, b = (date.fromisoformat(x) for x in win[name])
        events[name] = int(med["release_date"].between(a, b).sum())
    assert (events["development"], events["validation"], events["holdout"]) == (29, 14, 14)


def _roll2_definitions() -> pd.DataFrame:
    """Synthetic definitions of every ZN, ZB and UB roll pair 2010-2022 (symbols reused)."""
    rows: list[dict[str, object]] = []
    seen: set[tuple[str, date]] = set()
    iid = 1000
    for root in roll2.PRIMARY_ROOTS:
        sched = roll2.roll_schedule(root, date(2010, 6, 7), date(2023, 3, 31))
        for r in sched.itertuples():
            ny, nm0 = divmod(r.delivery.year * 12 + r.delivery.month - 1 + 3, 12)
            for sym, cls, deliv in (
                (r.front_symbol, "F", r.delivery),
                (r.next_symbol, "F", date(ny, nm0 + 1, 1)),
                (r.spread_symbol, "S", r.delivery),
            ):
                if (sym, deliv) in seen:
                    continue
                seen.add((sym, deliv))
                iid += 1
                rows.append(
                    {
                        "instrument_id": iid,
                        "raw_symbol": sym,
                        "root": root,
                        "instrument_class": cls,
                        "expiration": pd.Timestamp(deliv) + pd.Timedelta(days=20),
                        "min_price_increment": 0.0078125 if cls == "S" else 0.015625,
                        "first_seen": pd.Timestamp(deliv) - pd.Timedelta(days=280),
                        "last_seen": pd.Timestamp(deliv) + pd.Timedelta(days=23),
                    }
                )
    return pd.DataFrame(rows)


def _roll2_sources(tmp_path: Path) -> Roll2Sources:
    """Synthetic raw inputs for the ROLL-2 extract around the 2022-11-30 ZN roll (ZNZ2-ZNH3)."""
    norm, ref = tmp_path / "norm", tmp_path / "ref"
    ref.mkdir()
    defs = _roll2_definitions()
    defs.to_parquet(ref / "instruments.parquet", index=False)
    ident = {
        (s, e.year): int(i)
        for s, e, i in zip(
            defs["raw_symbol"], defs["expiration"], defs["instrument_id"], strict=True
        )
    }
    z2, h3, m3 = ident["ZNZ2", 2022], ident["ZNH3", 2023], ident["ZNM3", 2023]
    sp, u2 = ident["ZNZ2-ZNH3", 2022], ident["ZNU2", 2022]

    def ny(stamp: str) -> pd.Timestamp:
        return pd.Timestamp(stamp, tz="America/New_York").tz_convert("UTC")

    zn_rows = [  # (New York time, id, symbol)
        ("2022-11-15 14:59", z2, "ZNZ2"),  # kept: front
        ("2022-11-15 14:59", h3, "ZNH3"),  # kept: next
        ("2022-11-15 14:59", sp, "ZNZ2-ZNH3"),  # kept: spread
        ("2022-11-15 15:14", sp, "ZNZ2-ZNH3"),  # kept: last minute of the clock
        ("2022-11-15 15:15", sp, "ZNZ2-ZNH3"),  # dropped: after the clock
        ("2022-11-15 13:59", sp, "ZNZ2-ZNH3"),  # dropped: before the clock
        ("2022-11-15 14:59", m3, "ZNM3"),  # dropped: not in the pair
        ("2022-08-31 14:59", z2, "ZNZ2"),  # kept: the next leg of the 2022-08-31 roll
        ("2022-08-31 14:59", u2, "ZNU2"),  # kept: the front leg of the 2022-08-31 roll
        ("2022-12-05 14:59", h3, "ZNH3"),  # dropped: after FND+2 of the pair's roll
        ("2023-01-03 14:59", h3, "ZNH3"),  # dropped: holdout
        ("2012-11-15 14:59", z2, "ZNZ2"),  # dropped: same id and symbol, a decade earlier
    ]
    for root in roll2.ROOTS:
        rows = zn_rows if root == "ZN" else []
        part = norm / "ohlcv-1m" / f"root={root}" / "year=2022" / "part.parquet"
        part.parent.mkdir(parents=True)
        ts = [ny(t) for t, _, _ in rows]
        pd.DataFrame(
            {
                "ts_event": pd.DatetimeIndex(ts, dtype="datetime64[ns, UTC]"),
                "instrument_id": pd.array([i for _, i, _ in rows], dtype="uint32"),
                "open": [1.0] * len(rows),
                "high": [1.0] * len(rows),
                "low": [1.0] * len(rows),
                "close": [1.0] * len(rows),
                "volume": pd.array([1] * len(rows), dtype="uint64"),
                "symbol": pd.Series([s for _, _, s in rows], dtype=str),
                "session_date": pd.Series(
                    [pd.Timestamp(t[:10]).date() for t, _, _ in rows], dtype=object
                ),
            }
        ).to_parquet(part, index=False)
        stats = ref / "daily_stats" / f"root={root}" / "part.parquet"
        stats.parent.mkdir(parents=True)
        srows = [(sp, "ZNZ2-ZNH3", date(2022, 11, 15)), (h3, "ZNH3", date(2023, 1, 3))]
        srows = srows if root == "ZN" else []
        pd.DataFrame(
            {
                "instrument_id": pd.array([i for i, _, _ in srows], dtype="uint32"),
                "symbol": pd.Series([s for _, s, _ in srows], dtype=str),
                "trade_date": pd.Series([d for _, _, d in srows], dtype=object),
                "settle_px": [0.5] * len(srows),
                "settle_final": [True] * len(srows),
                "settle_at": pd.to_datetime(["2022-11-15 21:30"] * len(srows), utc=True),
                "open_interest": pd.array([10] * len(srows), dtype="int64"),
                "open_interest_at": pd.to_datetime(["2022-11-16 12:00"] * len(srows), utc=True),
            }
        ).to_parquet(stats, index=False)
    quality = tmp_path / "data_quality.csv"
    pd.DataFrame(
        {"date_from": ["2014-10-03", "2025-11-28"], "root": ["*", "*"], "action": ["exclude"] * 2}
    ).to_csv(quality, index=False)
    desk = tmp_path / "desk_cost.toml"
    desk.write_text(
        '[instruments.tens]\nroot = "ZN"\ncost1 = -0.03\ncost2 = 0.002\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
        '[instruments.ultra]\nroot = "UB"\ncost1 = -0.04\ncost2 = -0.001\n'
        "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    )
    return Roll2Sources(norm=norm, ref=ref, quality=quality, desk=desk)


def test_roll2_extract_keeps_roll_pairs_before_2023_and_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["roll2"]
    src = _roll2_sources(tmp_path)
    output = tmp_path / "studies" / "roll2"

    counts = build_roll2(src, output, win=win)
    assert counts["rolls"] == 3 * 50  # 34 development + 16 validation rolls of ZN, ZB, UB
    assert counts["bars_1m/ZN"] == 6
    assert counts["bars_1m/UB"] == 0
    assert counts["settlements/ZN"] == 1
    assert counts["quality"] == 1
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert roll2.study_dir() == output
    man = roll2.manifest()
    assert man["windows"]["holdout"] == ["2023-01-01", "2026-11-30"]
    assert man["desk_cost_roots"] == ["ZN", "UB"]
    assert "TN 2016-02-29" in man["rolls_without_definitions"]
    bars = roll2.bars_1m("ZN")
    nov = bars[bars["fnd"] == date(2022, 11, 30)]
    assert sorted(nov["leg"]) == ["front", "next", "spread", "spread"]
    aug = bars[bars["fnd"] == date(2022, 8, 31)].sort_values("leg")
    assert aug["symbol"].tolist() == ["ZNU2", "ZNZ2"]
    assert aug["leg"].tolist() == ["front", "next"]
    assert bars["session_date"].max() < date(2023, 1, 1)
    assert roll2.settlements("ZN")["leg"].tolist() == ["spread"]
    rolls = roll2.rolls()
    last = rolls[(rolls["root"] == "ZN")].iloc[-1]
    assert last["spread_symbol"] == "ZNZ2-ZNH3"
    assert last["fnd"] == date(2022, 11, 30)
    assert last["fnd_m10"] == date(2022, 11, 15)
    assert last["fnd_m2"] == date(2022, 11, 28)  # Thanksgiving 2022-11-24 is skipped
    assert last["start_session"] == date(2022, 9, 1)
    assert last["spread_tick"] == 0.0078125
    first = rolls.iloc[0]
    assert first["start_session"] == date(2010, 6, 7)
    assert set(roll2.instruments()["root"]) == {"ZN", "ZB", "UB"}
    cut = desk_cost.load(output / "desk_cost.toml")
    full = desk_cost.parse(src.desk.read_text())
    assert cut["ZN"].order_cost_bp(3.0) == pytest.approx(full["tens"].order_cost_bp(3.0))
    assert "0.002" not in (output / "desk_cost.toml").read_text()
    with pytest.raises(ValueError, match="unknown root"):
        roll2.bars_1m("ES")
    with pytest.raises(FileExistsError, match="frozen"):
        build_roll2(src, output, win=win)
    with pytest.raises(ValueError, match="holdout"):
        build_roll2(src, tmp_path / "x", win=win | {"holdout": ["2022-12-01", "2026-11-30"]})
    gap = _roll2_definitions()
    gap = gap[gap["raw_symbol"] != "UBH5-UBM5"]
    gap.to_parquet(src.ref / "instruments.parquet", index=False)
    with pytest.raises(ValueError, match="UBH5-UBM5"):
        build_roll2(src, tmp_path / "y", win=win)


def test_roll2_exchange_calendar_and_contracts() -> None:
    assert roll2.first_notice_day(2021, 6) == date(2021, 5, 28)  # Memorial Day 2021-05-31
    assert roll2.first_notice_day(2013, 12) == date(2013, 11, 29)  # day after Thanksgiving
    assert roll2.first_notice_day(2016, 3) == date(2016, 2, 29)
    assert roll2.add_business_days(date(2021, 11, 30), -2) == date(2021, 11, 26)
    assert roll2.add_business_days(date(2021, 11, 30), -3) == date(2021, 11, 24)
    assert roll2.add_business_days(date(2022, 2, 28), -10) == date(2022, 2, 11)  # Presidents' Day
    assert roll2.add_business_days(date(2022, 2, 28), 0) == date(2022, 2, 28)
    assert date(2022, 6, 20) in roll2.cbot_holidays(2022)  # Juneteenth observed
    assert date(2021, 6, 18) not in roll2.cbot_holidays(2021)
    assert date(2016, 3, 25) in roll2.cbot_holidays(2016)  # Good Friday
    assert date(2022, 11, 11) not in roll2.cbot_holidays(2022)  # Veterans Day trades
    assert roll2.contract_symbol("ZN", 2022, 12) == "ZNZ2"
    sched = roll2.roll_schedule("UB", date(2010, 6, 7), date(2026, 11, 30))
    assert len(sched) == 66
    assert sched["spread_symbol"].iloc[0] == "UBU0-UBZ0"
    assert (sched["fpd"] < sched["fnd"]).all()
    assert (sched["fnd_m2"] < sched["fpd"]).all()
    with pytest.raises(ValueError, match="business day"):
        roll2.add_business_days(date(2022, 11, 24), 1)
    with pytest.raises(ValueError, match="March, June"):
        roll2.first_notice_day(2022, 5)
    with pytest.raises(ValueError, match="unknown root"):
        roll2.contract_symbol("ES", 2022, 12)


def test_roll2_c1_marks_units_and_costs() -> None:
    ts = (
        pd.to_datetime(
            ["2022-11-15 14:40", "2022-11-15 14:59", "2022-11-16 14:10", "2022-11-16 15:00"]
        )
        .tz_localize("America/New_York")
        .tz_convert("UTC")
    )
    bars = pd.DataFrame(
        {
            "ts": ts,
            "session_date": [date(2022, 11, 15)] * 2 + [date(2022, 11, 16)] * 2,
            "instrument_id": [7] * 4,
            "symbol": ["ZNZ2-ZNH3"] * 4,
            "close": [0.50, 0.51, 0.49, 0.40],
        }
    )
    m = roll2.c1_marks(bars)
    assert m["mark"].tolist() == [0.51, 0.49]  # the 15:00 bar is never used
    assert m["fallback"].tolist() == [False, True]
    assert m["mark_minute"].tolist() == ["14:59", "14:10"]
    later = pd.concat([bars, bars.iloc[[3]].assign(close=9.0)], ignore_index=True)
    assert roll2.c1_marks(later)["mark"].tolist() == m["mark"].tolist()
    with pytest.raises(ValueError, match="tz-aware"):
        roll2.c1_marks(bars.assign(ts=bars["ts"].dt.tz_localize(None)))
    # one ZN spread tick at a 125 price: 10^4 * (1/128) / (125 * 6.3) bp
    tick_bp = 1e4 / 128 / (125 * 6.3)
    assert roll2.points_to_bp(1 / 128, 125.0, "ZN") == pytest.approx(tick_bp)
    assert roll2.spread_v1_bp(1 / 128, 125.0, "ZN") == pytest.approx(
        tick_bp + 1e4 * 0.005 / (125 * 6.3)
    )
    assert roll2.tick_v1_legs_bp(1 / 64, 1 / 64, 125.0, "ZN") == pytest.approx(
        1e4 * (2 / 64 + 0.005) / (125 * 6.3)
    )
    assert roll2.spread_v1_bp(1 / 128, 110.0, "ZT") < roll2.points_to_bp(
        1 / 128 + 0.005, 110.0, "ZT"
    )
