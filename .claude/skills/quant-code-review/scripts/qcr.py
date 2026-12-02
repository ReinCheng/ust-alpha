#!/usr/bin/env python3
"""Scan quant Python code and generate a checklist for the review."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from string import Template

from qcr_scan import ScanResult, scan_paths

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "review-report.md"


def _location(path: str, line: int | None) -> str:
    label = path.replace("\r", "\\r").replace("\n", "\\n")
    return f"{label}:{line}" if line is not None else label


def _inline_code(text: str) -> str:
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    fence = "`" * (1 + max(map(len, re.findall(r"`+", text)), default=0))
    return f"{fence} {text} {fence}"


def _scan_summary(scan: ScanResult) -> str:
    return (
        f"Parsed {len(scan.files)} Python files. "
        f"Found {len(scan.findings)} review leads and {len(scan.errors)} scan errors."
    )


def render_scan(scan: ScanResult) -> str:
    """Render stable human-readable leads with one-based file and line locations."""
    lines = [_scan_summary(scan)]
    lines.extend(
        f"{_location(lead.path, lead.line)} {lead.code} {lead.message}" for lead in scan.findings
    )
    lines.extend(f"{_location(err.path, err.line)} SCAN ERROR {err.message}" for err in scan.errors)
    return "\n".join(lines) + "\n"


def render_report(scan: ScanResult | None = None) -> str:
    """Render a Markdown checklist with optional scanner evidence and open review statuses."""
    template = Template(TEMPLATE.read_text(encoding="utf-8"))
    if scan is None:
        summary = "Manual review template. Record source paths and any scan results here."
        files = leads = errors = "Pending."
    else:
        summary = _scan_summary(scan)
        files = "\n".join(f"- {_inline_code(path)}" for path in scan.files) or "None parsed."
        leads = (
            "\n".join(
                f"- {_inline_code(_location(lead.path, lead.line))} **{lead.code}** {lead.message}"
                for lead in scan.findings
            )
            or "Zero syntactic leads. Complete the checklist using the code and data evidence."
        )
        errors = (
            "\n".join(
                f"- {_inline_code(_location(err.path, err.line))} {_inline_code(err.message)}"
                for err in scan.errors
            )
            or "None reported."
        )
    return template.substitute(scan_summary=summary, files=files, leads=leads, errors=errors)


def main(argv: Sequence[str] | None = None) -> int:
    """Write scan output or a Markdown checklist to stdout, with exit 2 for scan errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    scan = commands.add_parser("scan", help="list syntactic leads and parse errors")
    scan.add_argument("paths", nargs="+", type=Path, help="Python source files or directories")
    scan.add_argument("--format", choices=("text", "json"), default="text", help="output format")
    report = commands.add_parser("report", help="render a Markdown review checklist")
    report.add_argument(
        "paths", nargs="*", type=Path, help="optionally scan these Python sources for the report"
    )
    args = parser.parse_args(argv)

    if args.command == "report" and not args.paths:
        sys.stdout.write(render_report())
        return 0
    result = scan_paths(args.paths)
    if args.command == "report":
        output = render_report(result)
    elif args.format == "json":
        output = json.dumps({"schema_version": 1, **asdict(result)}, indent=2) + "\n"
    else:
        output = render_scan(result)
    sys.stdout.write(output)
    return 2 if result.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
