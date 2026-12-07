import json
import tomllib
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal
from scripts.study_extract_emr1 import build

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import _extract, emr1

WIN = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["emr1"]
FULL_DESK = (
    '[instruments.fives]\nroot = "ZF"\ncost1 = -0.03\ncost2 = -0.001\n'
    "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    '[instruments.tens]\nroot = "ZN"\ncost1 = -0.04\ncost2 = 0.002\n'
    "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
    '[instruments.ultra]\nroot = "UB"\ncost1 = -0.05\ncost2 = 0.001\n'
    "dv01_min_k = 1.0\ndv01_max_k = 50.0\n"
)


def _bars(rows: list[tuple[str, int, str, date, float]]) -> pd.DataFrame:
    """Norm-style 1-minute rows: (UTC start, instrument id, symbol, session date, close)."""
    return pd.DataFrame(
        {
            "ts_event": pd.to_datetime([r[0] for r in rows], utc=True),
            "instrument_id": pd.array([r[1] for r in rows], dtype="uint32"),
            "open": [r[4] for r in rows],
            "high": [r[4] for r in rows],
            "low": [r[4] for r in rows],
            "close": [r[4] for r in rows],
            "volume": pd.array([1] * len(rows), dtype="uint64"),
            "symbol": [r[2] for r in rows],
            "session_date": [r[3] for r in rows],
        }
    )


def _reb1_bars(norm: pd.DataFrame, front: int) -> pd.DataFrame:
    """The REB-1 extract's shape of the same rows (07:00-16:00 New York only)."""
    return (
        norm.rename(columns={"ts_event": "ts"})[
            [
                "ts",
                "session_date",
                "instrument_id",
                "symbol",
                "open",
                "high",
                "low",
                "close",
                "volume",
            ]
        ]
        .assign(is_front=lambda d: d["instrument_id"] == front)
        .reset_index(drop=True)
    )


def _sources(tmp_path: Path) -> tuple[Path, Path, pd.DataFrame]:
    """A synthetic frozen REB-1 extract and norm store around the 2023-03-20 cut (EDT, UTC-4)."""
    friday, monday = date(2023, 3, 17), date(2023, 3, 20)
    zf = _bars(
        [
            ("2023-03-17 19:59", 11, "ZFM3", friday, 109.0),  # 15:59 New York, front
            ("2023-03-17 19:59", 12, "ZFU3", friday, 108.5),  # second contract
            ("2023-03-17 19:59", 13, "ZFZ3", friday, 108.0),  # neither: dropped
            ("2023-03-17 20:00", 11, "ZFM3", friday, 109.1),  # 16:00 New York: the new hour, kept
            ("2023-03-17 21:00", 11, "ZFM3", friday, 109.2),  # 17:00 New York: dropped
            ("2023-03-20 19:59", 11, "ZFM3", monday, 110.0),  # holdout session: dropped
        ]
    )
    zn = _bars([("2023-03-17 19:59", 21, "ZNM3", friday, 114.0)])
    norm = tmp_path / "norm"
    for root, frame in (("ZF", zf), ("ZN", zn)):
        part = norm / "ohlcv-1m" / f"root={root}" / "year=2023" / "part.parquet"
        part.parent.mkdir(parents=True)
        frame.to_parquet(part, index=False)
    reb1 = tmp_path / "reb1"
    for root, frame, front in (("ZF", zf.iloc[:2], 11), ("ZN", zn, 21)):
        d = reb1 / "bars_1m" / f"root={root}"
        d.mkdir(parents=True)
        _reb1_bars(frame, front).to_parquet(d / "part.parquet", index=False)
    es = pd.DataFrame(
        {
            "ts": pd.to_datetime(["2023-03-17 19:54"], utc=True),
            "session_date": [friday],
            "symbol": ["ESM3"],
            "close": [3950.0],
        }
    )
    (reb1 / "xbars_1m" / "root=ES").mkdir(parents=True)
    es.to_parquet(reb1 / "xbars_1m" / "root=ES" / "part.parquet", index=False)
    pd.DataFrame(
        {
            "root": ["ZF", "ZN", "ZT"],
            "session_date": pd.to_datetime([friday] * 3),
            "front_id": [11.0, 21.0, 31.0],
            "second_id": [12.0, 22.0, 32.0],
        }
    ).to_parquet(reb1 / "rolls.parquet", index=False)
    pd.DataFrame({"session_date": [friday], "regular": [True]}).to_parquet(
        reb1 / "sessions.parquet", index=False
    )
    pd.DataFrame({"instrument_id": [11], "raw_symbol": ["ZFM3"]}).to_parquet(
        reb1 / "instruments.parquet", index=False
    )
    (reb1 / "quality.csv").write_text("root,action\nZF,flag\n")
    (reb1 / "desk_cost.toml").write_text(FULL_DESK)
    manifest = {"study": "REB-1", "span": ["2010-06-07", "2023-03-20"], "counts": {}}
    (reb1 / "MANIFEST.json").write_text(json.dumps(manifest))
    return reb1, norm, es


def test_emr1_extract_adds_the_16h_hour_cuts_the_holdout_and_keeps_only_the_3k_cost(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    reb1, norm, es = _sources(tmp_path)
    output = tmp_path / "studies" / "emr1"

    counts = build(reb1, norm, output, win=WIN)
    assert counts == {"xbars_1m/ES": 1, "rolls": 2, "bars_1m/ZF": 3, "bars_1m/ZN": 1}
    monkeypatch.setattr(_extract, "DATA_DIR", tmp_path)
    assert emr1.study_dir() == output
    zf = emr1.bars_1m("ZF")
    assert zf["instrument_id"].tolist() == [11, 12, 11]
    assert zf["is_front"].tolist() == [True, False, True]
    ny = zf["ts"].dt.tz_convert("America/New_York").dt.strftime("%H:%M").tolist()
    assert ny == ["15:59", "15:59", "16:00"]
    assert (pd.to_datetime(zf["session_date"]) < pd.Timestamp("2023-03-20")).all()
    assert_frame_equal(emr1.xbars_1m("ES"), es)
    assert sorted(emr1.rolls()["root"]) == ["ZF", "ZN"]
    assert emr1.instruments()["raw_symbol"].tolist() == ["ZFM3"]
    assert emr1.sessions()["regular"].tolist() == [True]
    man = emr1.manifest()
    assert man["study"] == "EMR-1"
    assert man["windows"]["holdout"][0] == "2023-03-20"
    assert man["desk_cost_roots"] == ["ZF", "ZN"]
    cut = desk_cost.load(output / "desk_cost.toml")
    full = desk_cost.parse(FULL_DESK)
    for root in ("ZF", "ZN"):
        assert cut[root].order_cost_bp(3.0) == pytest.approx(full[root].order_cost_bp(3.0))
        assert cut[root].dv01_max_k == 3.0
    assert "UB" not in cut
    assert "-0.001" not in (output / "desk_cost.toml").read_text()
    with pytest.raises(ValueError, match="fitted range"):
        cut["ZF"].order_cost_bp(5.0)
    with pytest.raises(ValueError, match="unknown root"):
        emr1.bars_1m("ZB")
    with pytest.raises(ValueError, match="unknown root"):
        emr1.xbars_1m("NQ")
    with pytest.raises(FileExistsError, match="frozen"):
        build(reb1, norm, output, win=WIN)


def test_emr1_extract_refuses_bad_windows_wrong_source_and_drifted_bars(tmp_path: Path) -> None:
    reb1, norm, _ = _sources(tmp_path)
    with pytest.raises(ValueError, match="holdout"):
        build(reb1, norm, tmp_path / "a", win=WIN | {"holdout": ["2023-03-01", "2026-11-20"]})
    with pytest.raises(ValueError, match="forward"):
        build(reb1, norm, tmp_path / "b", win=WIN | {"forward": ["2026-11-01", "2029-11-30"]})
    manifest = json.loads((reb1 / "MANIFEST.json").read_text())
    (reb1 / "MANIFEST.json").write_text(json.dumps(manifest | {"study": "SEAS-1"}))
    with pytest.raises(ValueError, match="REB-1"):
        build(reb1, norm, tmp_path / "c", win=WIN)
    (reb1 / "MANIFEST.json").write_text(json.dumps(manifest))
    part = reb1 / "bars_1m" / "root=ZF" / "part.parquet"
    pd.read_parquet(part).assign(close=99.0).to_parquet(part, index=False)
    with pytest.raises(ValueError, match="differ from the frozen REB-1"):
        build(reb1, norm, tmp_path / "d", win=WIN)
    assert not (tmp_path / "d").exists()
    assert not list(tmp_path.glob(".emr1-*"))
