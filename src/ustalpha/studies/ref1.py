"""Read the REF-1 study data: the SEAS-2 all-hours extract (``scripts/study_extract_seas2.py``).

REF-1 tests pre-refunding gains in Treasury futures (``research/signals/REF-1/README.md``): the
trading day before each Treasury Refunding Announcement (the Monday borrowing-estimates release,
``configs/calendars/treasury_refunding.csv``). It needs all-hours 1-minute bars of ZT ZF ZN TN ZB
UB, 2010-06-07..2022-12-31 (nothing from 2023-01-01 on), so it reads the SEAS-2 extract.
"""

from __future__ import annotations

from ustalpha.studies.seas2 import ROOTS, bars_1m, manifest, sessions, study_dir

__all__ = ["ROOTS", "bars_1m", "manifest", "sessions", "study_dir"]
