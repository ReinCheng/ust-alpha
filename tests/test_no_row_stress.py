"""Published study outputs carry no per-row tick-stress fields (they back out entry prices)."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_per_row_stress_fields() -> None:
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "scan_row_stress.py")],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert out.strip() == "", out
