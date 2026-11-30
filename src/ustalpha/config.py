"""Typed access to ``configs/*.toml``.

Paths in config files may use ``~``; they are expanded here so library code never
hard-codes a user directory.
"""

from __future__ import annotations

import os
import tomllib
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "configs"
# Local data tree (docs/DATA_LAYOUT.md). USTALPHA_DATA_DIR points a worker's isolated workspace at a
# study extract (holdout removed) instead of the full tree.
DATA_DIR = Path(os.environ.get("USTALPHA_DATA_DIR") or REPO_ROOT / "data")


class DatabentoLocal(BaseModel):
    """Read-only Databento data produced by the earlier Signal_research project."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    root: Path
    bars: str
    bbo: str
    statistics: str
    panel_1m: str
    panel_1m_micro: str
    symbols: tuple[str, ...]
    start: date
    end: date
    consumed_holdout: tuple[date, date]

    def path(self, key: str) -> Path:
        """Absolute path of a configured dataset (e.g. ``"panel_1m"``)."""
        rel = getattr(self, key)
        if not isinstance(rel, str):
            msg = f"{key!r} is not a dataset path"
            raise KeyError(msg)
        return self.root.expanduser() / rel


class DataSources(BaseModel):
    """All configured data sources."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    databento_signal_research: DatabentoLocal


def load_data_sources(path: Path | None = None) -> DataSources:
    """Load ``configs/data_sources.toml`` (or ``path``) into typed models."""
    cfg_path = path or CONFIG_DIR / "data_sources.toml"
    with cfg_path.open("rb") as fh:
        raw = tomllib.load(fh)
    return DataSources.model_validate(raw)
