#!/usr/bin/env python3
"""Pre-commit hook: refuse to commit text that looks like an API key, token or password.

Usage: python3 scripts/scan_secrets.py FILE...   (exit 1 and name the file and line on a hit)
The value itself is never printed. Add `# secret-scan: ignore` at the end of a line that is a
known false positive (for example a pattern inside this file).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PATTERNS = [
    re.compile(r"DATABENTO_API_KEY\s*=\s*['\"]?[A-Za-z0-9-]{8,}"),  # secret-scan: ignore
    re.compile(r"\bdb-[A-Za-z0-9]{24,}\b"),  # Databento key format  # secret-scan: ignore
    re.compile(
        r"\b(?:sk|xai|AIza)[-_A-Za-z0-9]{24,}\b"
    ),  # OpenAI / xAI / Google  # secret-scan: ignore
    re.compile(  # secret-scan: ignore
        r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"][A-Za-z0-9_\-/+=]{16,}['\"]"
    ),
]
SKIP_SUFFIXES = {".ipynb"}  # notebook outputs are large; their code cells go through ruff instead


def scan(path: Path) -> list[int]:
    if path.suffix in SKIP_SUFFIXES or not path.is_file():
        return []
    try:
        text = path.read_text(errors="strict")
    except (UnicodeDecodeError, OSError):
        return []  # binary file: the large-file and private-key hooks cover these
    return [
        n
        for n, line in enumerate(text.splitlines(), 1)
        if "secret-scan: ignore" not in line and any(p.search(line) for p in PATTERNS)
    ]


def main(argv: list[str]) -> int:
    bad = [(f, n) for f in argv for n in scan(Path(f))]
    for f, n in bad:
        print(f"possible secret: {f}:{n} (value not shown)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
