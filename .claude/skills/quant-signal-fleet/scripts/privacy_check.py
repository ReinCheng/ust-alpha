"""Screen public artifacts against one rule's approved sizing convention."""

import argparse
import csv
import io
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from _inputs import below, identifier, parse_json

_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?[km]?"
_UNITS = r"(?:USD\s+)?DV01|contracts?|shares?|lots?|units?|USD"
_AMOUNT = rf"(?:\$\s*|USD\s+)?{_NUMBER}(?:\s+(?:{_UNITS}))?"
_PARSE_AMOUNT = re.compile(
    rf"(?P<currency>\$\s*|USD\s+)?(?P<number>{_NUMBER})(?:\s+(?P<unit>{_UNITS}))?",
    re.IGNORECASE,
)
_LEG = r"wing|belly|leg[-_ ][a-z0-9]+|[a-z0-9]+[-_ ]leg"
_SIZE_CONTEXT = re.compile(
    rf"\b(?:order\s+(?:size|quantity)|decision\s+size|size)\s*(?:[:=]|\bis\b|\bof\b)?\s*"
    rf"(?P<size>{_AMOUNT})(?![.\w])|"
    rf"\b(?P<leg>{_LEG})\s+(?:size|quantity)\s*[:=]\s*(?P<leg_size>{_AMOUNT})(?![.\w])",
    re.IGNORECASE,
)
_SIZE_PAIR = re.compile(
    rf"(?:\bat\s+|^\s*\|?\s*)(?P<size>(?:\$\s*|USD\s+)?{_NUMBER})\s*(?=[:=|])",
    re.IGNORECASE,
)
_CURRENCY_SIZE = re.compile(
    rf"\bat\s+(?P<size>(?:\$\s*|USD\s+){_NUMBER.removesuffix('[km]?')}[km])\b",
    re.IGNORECASE,
)
_LEG_MENTION = re.compile(
    rf"(?<![\w.])(?P<size>{_AMOUNT})\s*(?:/\s*|\s+per\s+)(?P<leg>{_LEG}|side|orders?)s?\b",
    re.IGNORECASE,
)
_DV01_MENTION = re.compile(
    rf"(?<![\w.])(?P<size>(?:\$\s*|USD\s+)?{_NUMBER}\s+(?:USD\s+)?DV01)\b",
    re.IGNORECASE,
)
_COST_DETAIL = re.compile(
    rf"\b(?:max(?:imum)?(?:\s+P[&/]?L)?|optimal|best|P(?:N|[&/])?L[- ]maximi[sz]ing)"
    rf"\s+(?:order\s+)?size"
    rf"\s*(?:[:=]|is\b|of\b)?\s*{_AMOUNT}\b|"
    rf"\b(?:capped\s+at|(?:size|capacity)\s+cap|order\s+limit)"
    rf"\s*(?:[:=]|is\b|of\b)?\s*{_AMOUNT}\b",
    re.IGNORECASE,
)
_PRIVATE_KEY = re.compile(
    r"(?:^|_)(?:by_(?:order_)?size|desk_view|size_grid|size_cap|capacity_cap|"
    r"max_(?:order_size|pnl_size)|optimal_size|best_size|"
    r"cost_(?:curve|cap|parameters?|coefficients?|intercept|slope)|private)(?:_|$)"
)
_PRIVATE_PATH = re.compile(r"(?:^|[_.-])private(?:$|[_.-])", re.IGNORECASE)
_ASSIGNMENT_KEY = re.compile(r"""^\s*["']?([a-zA-Z][\w.-]*)["']?\s*[:=]""")
_SIZE_KEY = re.compile(
    r"(?:(?P<leg>wing|belly|leg_[a-z0-9]+|[a-z0-9]+_leg)_)?"
    r"(?:(?:decision|order|base)_)?(?:size|dv01|(?:order_)?qty|order_quantity)"
    r"(?:_(?P<unit>usd_dv01|dv01|usd|shares?|contracts?|lots?|units?))?(?P<thousands>_k)?"
)
_SIZE_BUCKET = re.compile(r"\d[\d,.]*[km]", re.IGNORECASE)
_SEPARATOR = re.compile(r":?-+:?")
_TEXT = {".md", ".txt", ".py", ".toml", ".yaml", ".yml", ".html"}
_STRUCTURED = {".json", ".jsonl", ".ipynb", ".csv", ".tsv"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Size:
    quantity: Decimal
    unit: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Policy:
    sizes: dict[str, Size]
    rule: str | None
    public_cost: bool


def field_name(key: str) -> str:
    spaced = re.sub(r"([a-z])([A-Z])", r"\1_\2", key.strip())
    return re.sub(r"[^a-z0-9]+", "_", spaced.lower()).strip("_")


def unit_name(value: str) -> str:
    unit = field_name(value)
    return unit[:-1] if unit in {"contracts", "shares", "lots", "units"} else unit


def amount(value: object, *, unit: str = "", thousands: bool = False) -> Size:
    if type(value) in (int, float):
        value = str(value)
    if not isinstance(value, str):
        raise ValueError("unsupported size")
    match = _PARSE_AMOUNT.fullmatch(value.strip().strip("`"))
    if match is None:
        raise ValueError("unsupported size")
    digits = match["number"].lower().replace(",", "")
    tail = digits[-1]
    scale = {"k": 1000, "m": 1000000}.get(tail, 1000 if thousands else 1)
    quantity = Decimal(digits[:-1] if tail in {"k", "m"} else digits) * scale
    if quantity <= 0:
        raise ValueError("size must be positive")
    given_unit = unit_name(match["unit"] or "")
    if given_unit == "dv01" and match["currency"]:
        given_unit = "usd_dv01"
    if given_unit and unit and given_unit != unit:
        raise ValueError("size unit conflicts with declared heading")
    return Size(quantity=quantity, unit=given_unit or unit or ("usd" if match["currency"] else ""))


def find_size(
    policy: Policy,
    value: object,
    leg: str = "",
    *,
    unit: str = "",
    thousands: bool = False,
) -> str | None:
    try:
        observed = amount(value, unit=unit, thousands=thousands)
    except (ArithmeticError, ValueError) as _exc:
        return "unverifiable size field"
    approved = policy.sizes.get(field_name(leg))
    if approved is None or observed.quantity != approved.quantity:
        return "alternate or unapproved order size"
    if observed.unit and observed.unit != approved.unit:
        return "unapproved size unit"
    return None


def field_issue(key: str, value: object, policy: Policy, leg: str = "") -> str | None:
    name = field_name(key)
    if policy.public_cost:
        return None
    if name == "rule_id" and value != policy.rule:
        return "unapproved rule scope"
    if _PRIVATE_KEY.search(name) or _SIZE_BUCKET.fullmatch(key.strip()):
        return "private sizing or cost metadata"
    match = _SIZE_KEY.fullmatch(name)
    if match:
        label = match["leg"] or leg
        if match["leg"] and leg and field_name(leg) != label:
            return "ambiguous structural leg"
        return find_size(
            policy,
            value,
            label,
            unit=unit_name(match["unit"] or ""),
            thousands=bool(match["thousands"]),
        )
    return None


def text_issues(line: str, policy: Policy, leg: str = "") -> set[str]:
    if policy.public_cost:
        return set()
    issues = {"optimal size or size limit"} if _COST_DETAIL.search(line) else set()
    assignment = _ASSIGNMENT_KEY.match(line)
    if assignment and _PRIVATE_KEY.search(field_name(assignment[1])):
        issues.add("private sizing or cost metadata")
    recognized = []
    for match in _LEG_MENTION.finditer(line):
        label = field_name(match["leg"])
        recognized.append(match.span())
        issue = find_size(
            policy, match["size"], "" if label in {"order", "orders", "side"} else label
        )
        if issue:
            issues.add(issue)
    for pattern in (_SIZE_CONTEXT, _DV01_MENTION, _SIZE_PAIR, _CURRENCY_SIZE):
        for match in pattern.finditer(line):
            if any(start < match.end() and match.start() < end for start, end in recognized):
                continue
            label = match.groupdict().get("leg") or leg
            token = match["size"] or match["leg_size"]
            if pattern is _SIZE_PAIR and token[-1].lower() not in {"k", "m"} and "$" not in token:
                continue
            recognized.append(match.span())
            issue = find_size(policy, token, label)
            if issue:
                issues.add(issue)
    return issues


def record_issues(record: dict[str, object], policy: Policy) -> Iterator[str]:
    normalized = {field_name(key): value for key, value in record.items()}
    if len(normalized) != len(record):
        yield "ambiguous normalized fields"
        return
    leg_value = normalized.get("leg") or normalized.get("leg_id") or ""
    if not isinstance(leg_value, str):
        yield "unverifiable structural leg"
        return
    for key, value in record.items():
        issue = field_issue(key, value, policy, leg_value)
        if issue:
            yield issue
        if isinstance(value, str):
            if "\n" in value:
                yield from (issue for _, issue in markdown_issues(value, policy))
            else:
                yield from text_issues(value, policy, leg_value)


def json_issues(data: object, policy: Policy) -> Iterator[str]:
    if isinstance(data, dict):
        yield from record_issues(data, policy)
        yield from (
            issue
            for value in data.values()
            if not isinstance(value, str)
            for issue in json_issues(value, policy)
        )
    elif isinstance(data, list):
        if data and all(isinstance(value, str) for value in data):
            # Notebook source and stream outputs split a Markdown table across list items.
            yield from (
                issue
                for _, issue in markdown_issues(
                    "\n".join(value.rstrip("\n") for value in data),
                    policy,
                )
            )
        else:
            yield from (issue for value in data for issue in json_issues(value, policy))
    elif isinstance(data, str):
        yield from (issue for _, issue in markdown_issues(data, policy))


def pipe_cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def markdown_issues(raw: str, policy: Policy) -> Iterator[tuple[int, str]]:
    lines = raw.splitlines()
    headings: list[str] = []
    for number, line in enumerate(lines, start=1):
        if "|" not in line:
            headings = []
        else:
            cells = pipe_cells(line)
            if all(_SEPARATOR.fullmatch(cell) for cell in cells):
                continue
            if number < len(lines) and all(
                _SEPARATOR.fullmatch(cell) for cell in pipe_cells(lines[number])
            ):
                headings = cells
                if not policy.public_cost and any(
                    _PRIVATE_KEY.search(field_name(key)) for key in cells
                ):
                    yield number, "private sizing or cost metadata"
                continue
            if headings:
                if len(headings) != len(cells):
                    yield number, "unverifiable Markdown table"
                else:
                    yield from (
                        (number, issue)
                        for issue in record_issues(dict(zip(headings, cells, strict=True)), policy)
                    )
                if not policy.public_cost and _SIZE_BUCKET.fullmatch(cells[0]):
                    yield number, "bare size bucket in table"
                continue
        yield from ((number, issue) for issue in text_issues(line, policy))


def table_issues(raw: str, policy: Policy, delimiter: str) -> Iterator[tuple[int, str]]:
    table = csv.reader(io.StringIO(raw, newline=""), delimiter=delimiter, strict=True)
    fields = next(table, [])
    normalized = [field_name(field) for field in fields]
    if not fields or "" in normalized or len(set(normalized)) != len(fields):
        raise ValueError("invalid table header")
    if not policy.public_cost and any(
        _PRIVATE_KEY.search(name) or _SIZE_BUCKET.fullmatch(field.strip())
        for name, field in zip(normalized, fields, strict=True)
    ):
        yield table.line_num, "private sizing or cost metadata"
    for row in table:
        if len(row) != len(fields):
            raise ValueError("ragged tabular export")
        yield from (
            (table.line_num, issue)
            for issue in record_issues(dict(zip(fields, row, strict=True)), policy)
        )


def scan(root: Path, relative: Path, policy: Policy) -> set[tuple[int, str]]:
    path = below(root, relative)
    if any(_PRIVATE_PATH.search(part) for part in relative.parts):
        return {(0, "private path in public staging")}
    suffix = path.suffix.lower()
    if suffix not in _TEXT | _STRUCTURED or not path.is_file():
        raise ValueError("expected a supported regular artifact")
    raw = path.read_text(encoding="utf-8-sig")
    match suffix:
        case ".json" | ".ipynb":
            return {(0, issue) for issue in json_issues(parse_json(raw), policy)}
        case ".jsonl":
            return {
                (index, issue)
                for index, line in enumerate(raw.splitlines(), start=1)
                if line.strip()
                for issue in json_issues(parse_json(line), policy)
            }
        case ".csv" | ".tsv":
            return set(table_issues(raw, policy, "," if suffix == ".csv" else "\t"))
    return set(markdown_issues(raw, policy))


def approval(args: argparse.Namespace) -> Policy:
    if args.rule is not None:
        identifier(args.rule, "rule scope")
    sizes = {}
    for token in args.decision_size:
        label, separator, value = token.partition("=")
        key = field_name(label) if separator else ""
        if key in sizes or (separator and not key):
            raise ValueError("each approved structural leg needs a unique label")
        sizes[key] = amount(value if separator else token)
    if len(sizes) > 1 and ("" in sizes or args.rule is None):
        raise ValueError("use explicit leg labels and one rule scope for a multi-leg convention")
    return Policy(sizes=sizes, rule=args.rule, public_cost=args.no_private_cost)


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--decision-size", action="append", default=[], metavar="[LEG=]AMOUNT")
    mode.add_argument("--no-private-cost", action="store_true")
    cli.add_argument("--rule", help="one approved rule scope")
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="public staging root")
    cli.add_argument("files", nargs="+", type=Path)
    args = cli.parse_args()
    try:
        policy = approval(args)
        root = args.root.resolve(strict=True)
    except (OSError, ArithmeticError, ValueError) as _exc:
        cli.error("use a readable staging root and one approved sizing convention")
    status = 0
    for index, path in enumerate(args.files, start=1):
        try:
            issues = scan(root, path, policy)
        except (OSError, ValueError, RecursionError, csv.Error) as _exc:
            print(f"artifact {index}: could not scan artifact", file=sys.stderr)
            status = 2
            continue
        for number, issue in sorted(issues):
            location = f"artifact {index} line {number}" if number else f"artifact {index}"
            print(f"{location}: {issue}", file=sys.stderr)
            status = max(status, 1)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
