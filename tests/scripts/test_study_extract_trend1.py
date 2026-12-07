"""The TREND-1 extract stops at its declared holdout and L0 extracts keep their own cap."""

from pathlib import Path

import pytest

from scripts import l0_extract, study_extract_trend1


def test_holdout_start_reads_the_trend1_section(tmp_path: Path) -> None:
    toml = tmp_path / "holdouts.toml"
    toml.write_text('[trend1]\nholdout = ["2023-01-01", "2026-11-20"]\n')
    assert study_extract_trend1.holdout_start(toml) == "2023-01-01"


def test_declared_holdout_is_2023() -> None:
    assert study_extract_trend1.holdout_start() == "2023-01-01"


def test_build_refuses_an_end_past_its_cap(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="stops at 2019-01-01"):
        l0_extract.build("x", ["ZN"], "2020-01-01", tmp_path)
    with pytest.raises(ValueError, match="stops at 2023-01-01"):
        l0_extract.build("x", ["ZN"], "2024-01-01", tmp_path, cap="2023-01-01")
