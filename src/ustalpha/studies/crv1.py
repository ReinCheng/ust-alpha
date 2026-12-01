"""Read the CRV-1 study data: the SEAS-1 extract (``scripts/study_extract_seas1.py``).

CRV-1 tests intraday curve and butterfly mean reversion (``research/signals/CRV-1/README.md``). It
needs the same 1-minute bars as SEAS-1 (front and second contract of ZT ZF ZN TN ZB UB, 07:00-16:00
New York, 2010-06-07..2022-12-31; nothing from 2023-01-01 on), so it reads that extract.

- ``bars_1m(root)``, ``sessions()``, ``manifest()``, ``study_dir()``; also in the extract:
  ``instruments.parquet``, ``rolls.parquet``, ``quality.csv``, ``dataset_condition.parquet``,
  ``desk_cost.toml`` (desk execution cost).
"""

from __future__ import annotations

from ustalpha.studies.seas1 import ROOTS, bars_1m, manifest, sessions, study_dir

__all__ = ["ROOTS", "bars_1m", "manifest", "sessions", "study_dir"]
