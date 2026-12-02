#!/usr/bin/env python3
"""Compile the LaTeX working papers to PDF for the website.

Usage: uv run --locked python scripts/build_papers.py [ID ...]

Every ``papers/<id>/paper.tex`` (shared style ``papers/ualab.sty``) is compiled with tectonic and
copied to ``website/papers/<id>.pdf``. Missing tectonic is an error with install instructions.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PAPERS = REPO / "papers"
OUT = REPO / "website" / "papers"


def build(paper_dir: Path) -> Path:
    """Compile one paper; return the PDF copied into the website."""
    tex = paper_dir / "paper.tex"
    shutil.copy2(PAPERS / "ualab.sty", paper_dir / "ualab.sty")
    try:
        subprocess.run(
            ["tectonic", "-X", "compile", "--keep-logs", "paper.tex"],
            cwd=paper_dir, check=True, capture_output=True, text=True,
        )  # fmt: skip
    finally:
        (paper_dir / "ualab.sty").unlink(missing_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"{paper_dir.name}.pdf"
    shutil.copy2(tex.with_suffix(".pdf"), dest)
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ids", nargs="*", help="paper folder names (default: all)")
    a = ap.parse_args()
    if shutil.which("tectonic") is None:
        print("tectonic not found: brew install tectonic", file=sys.stderr)
        return 2
    dirs = (
        [PAPERS / i for i in a.ids]
        if a.ids
        else sorted(d for d in PAPERS.iterdir() if (d / "paper.tex").is_file())
    )
    failed = 0
    for d in dirs:
        try:
            pdf = build(d)
            print(f"built {pdf.relative_to(REPO)} ({pdf.stat().st_size // 1024} KB)")
        except subprocess.CalledProcessError as e:
            failed += 1
            print(f"FAILED {d.name}:\n{e.stderr[-2000:]}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
