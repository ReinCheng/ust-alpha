"""Parse Python source and surface syntactic review leads."""

from __future__ import annotations

import ast
import os
import tokenize
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

RULES = {
    "QCR101": "Centred rolling window. Prove feature values survive a future-data perturbation.",
    "QCR102": "Negative or negated periods. Trace where forward values reach the decision path.",
    "QCR103": "Backward fill. Check whether earlier decisions receive later observations.",
    "QCR104": "Unwindowed statistic or fit. Check the time span, axis and fit cutoff.",
    "QCR105": "As-of join can select a future row. Compare right availability to decision time.",
    "QCR106": "Inclusive time boundary. Check whether a bar at the cutoff has completed.",
    "QCR201": "Whole-column drop. Check whether future missingness selects the asset universe.",
    "QCR202": "Current-universe filter. Check historical membership and terminal returns.",
    "QCR301": "Exact comparison with a float literal. Check tolerance and units.",
    "QCR302": "Equality with a missing sentinel. Check missingness with isna or isnan.",
    "QCR303": "Division with a potentially invalid denominator. Test zero and non-finite values.",
    "QCR304": "Missing-value replacement. Check whether missing observations become real zeros.",
    "QCR305": "Numeric cast. Test fractional values, overflow and missing values.",
    "QCR306": "Chained subscript assignment. Verify the intended pandas object changes.",
    "QCR307": "Time zone may be absent or stripped. Verify input zone, DST and UTC conversion.",
    "QCR401": "Addition or subtraction of different named units. Reconcile units before summing.",
    "QCR402": "Change of a continuous series. Verify dated-contract prices and roll P&L.",
    "QCR501": "Implicit or global RNG state. Check seed ownership and reproducibility.",
    "QCR601": "Row-wise pandas operation. Profile runtime, memory and dtype preservation.",
    "QCR602": "Concatenation in a loop. Profile scaling and consider concatenating once.",
}

_REDUCTIONS = {
    "mean",
    "std",
    "var",
    "median",
    "min",
    "max",
    "quantile",
    "percentile",
    "rank",
    "nanmean",
    "nanstd",
    "nanvar",
    "nanmedian",
    "nanmin",
    "nanmax",
    "nanquantile",
    "zscore",
    "fit_transform",
}
_WINDOWS = {"rolling", "expanding", "ewm", "resample"}
_BACKFILL = {"bfill", "backfill"}
_BAR_KEYS = {"bar_start", "bar_start_at", "bar_start_time", "bar_start_ts", "ts_event"}
_CUTOFF_KEYS = {"deadline", "cutoff", "cutoff_at", "exit_at", "exit_time", "exit_ts", "label_end"}
_MISSING = {"numpy.nan", "math.nan", "pandas.NA", "pandas.NaT"}
_CASTS = {
    "int",
    "int8",
    "int16",
    "int32",
    "int64",
    "uint8",
    "uint16",
    "uint32",
    "uint64",
    "float16",
    "float32",
}
_UNITS = {
    "bp": "bp",
    "bps": "bp",
    "pbps": "pbps",
    "pct": "pct",
    "percent": "pct",
    "decimal": "decimal",
    "points": "points",
    "ticks": "ticks",
    "usd": "usd",
    "price": "price",
    "yield": "yield",
}
_RNG_CONSTRUCTORS = {
    "numpy.random.default_rng": "seed",
    "numpy.random.RandomState": "seed",
    "random.Random": "x",
}
_GLOBAL_RNG = {
    "numpy.random.choice",
    "numpy.random.normal",
    "numpy.random.rand",
    "numpy.random.randint",
    "numpy.random.randn",
    "numpy.random.random",
    "numpy.random.permutation",
    "numpy.random.shuffle",
    "numpy.random.uniform",
    "random.choice",
    "random.random",
    "random.shuffle",
    "random.uniform",
}
_SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache"}


@dataclass(frozen=True, order=True)
class Finding:
    """One syntactic lead at a one-based Python source line."""

    path: str
    line: int
    code: str
    message: str


@dataclass(frozen=True)
class ScanError:
    """One path or parse error that leaves the scan incomplete."""

    path: str
    line: int | None
    message: str


@dataclass(frozen=True)
class ScanResult:
    """Files parsed, deduplicated leads and gaps in coverage."""

    files: tuple[str, ...]
    findings: tuple[Finding, ...]
    errors: tuple[ScanError, ...]


def _imports(tree: ast.AST) -> dict[str, str]:
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                head = alias.name.partition(".")[0]
                aliases[alias.asname or head] = alias.name if alias.asname else head
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            aliases.update(
                (alias.asname or alias.name, f"{node.module}.{alias.name}")
                for alias in node.names
                if alias.name != "*"
            )
    return aliases


def _qualified(node: ast.AST | None, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute) and (prefix := _qualified(node.value, aliases)):
        return f"{prefix}.{node.attr}"
    return ""


def _identifier(node: ast.AST | None) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return node.slice.value if isinstance(node.slice.value, str) else ""
    return ""


def _argument(call: ast.Call, name: str, position: int | None = None) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return call.args[position] if position is not None and position < len(call.args) else None


def _literal(node: ast.AST | None) -> object:
    return node.value if isinstance(node, ast.Constant) else None


def _missing_or_none(node: ast.AST | None) -> bool:
    return node is None or (isinstance(node, ast.Constant) and node.value is None)


def _number(node: ast.AST | None) -> int | float | None:
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        value = _number(node.operand)
        return -value if value is not None and isinstance(node.op, ast.USub) else value
    literal = _literal(node)
    if isinstance(literal, (int, float)) and not isinstance(literal, bool):
        return literal
    return None


def _negated(node: ast.AST | None) -> bool:
    if isinstance(node, (ast.List, ast.Tuple)):
        return any(_negated(period) for period in node.elts)
    value = _number(node)
    if value is not None:
        return value < 0
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub)


def _explicit_window(receiver: ast.expr | None) -> bool:
    if isinstance(receiver, ast.Subscript):
        receiver = receiver.value
    return isinstance(receiver, ast.Call) and _identifier(receiver.func) in _WINDOWS


def _timing_rules(
    call: ast.Call, method: str, name: str, receiver: ast.expr | None
) -> Iterator[str]:
    if method == "rolling" and _literal(_argument(call, "center", 2)) is True:
        yield "QCR101"
    if method in {"shift", "diff", "pct_change"} and _negated(_argument(call, "periods", 0)):
        yield "QCR102"
    if method in _BACKFILL or (
        method in {"fillna", "reindex", "reindex_like", "asfreq"}
        and isinstance(fill_method := _literal(_argument(call, "method")), str)
        and fill_method in _BACKFILL
    ):
        yield "QCR103"
    stats_call = method in _REDUCTIONS and name not in {"min", "max"}
    named_stat = _literal(_argument(call, "func", 0))
    stats_aggregate = (
        method in {"agg", "aggregate", "transform"}
        and isinstance(named_stat, str)
        and named_stat in _REDUCTIONS
    )
    if (stats_call or stats_aggregate) and not _explicit_window(receiver):
        yield "QCR104"
    if method == "merge_asof" and _literal(_argument(call, "direction", 13)) in (
        "forward",
        "nearest",
    ):
        yield "QCR105"
    if method == "searchsorted":
        numpy_form = name == "numpy.searchsorted"
        time_arg = _argument(call, "v", 1) if numpy_form else _argument(call, "value", 0)
        side = _literal(_argument(call, "side", 2 if numpy_form else 1))
        if _identifier(time_arg) in _CUTOFF_KEYS and side == "right":
            yield "QCR106"


def _universe_rules(call: ast.Call, method: str) -> Iterator[str]:
    if method == "dropna" and _literal(_argument(call, "axis", 0)) in (1, "columns"):
        yield "QCR201"
    if method == "isin":
        members = _identifier(_argument(call, "values", 0)).lower()
        if members.startswith(("current_", "latest_", "today_", "surviving_")):
            yield "QCR202"


def _unsafe_denominator(denominator: ast.expr | None) -> bool:
    if isinstance(_literal(denominator), str):
        return False  # Common path construction, e.g. root / "prices.csv".
    return _number(denominator) in (None, 0)


def _timezone_risk(call: ast.Call, name: str, method: str) -> bool:
    if name == "pandas.to_datetime":
        utc_arg = _argument(call, "utc", 4)
        return _missing_or_none(utc_arg) or _literal(utc_arg) is False
    if method in {"tz_localize", "tz_convert"}:
        zone = _argument(call, "tz", 0)
        return isinstance(zone, ast.Constant) and zone.value is None
    return name == "datetime.datetime.utcnow" or (
        name == "datetime.datetime.now" and _missing_or_none(_argument(call, "tz", 0))
    )


def _numerical_rules(
    call: ast.Call, method: str, name: str, aliases: dict[str, str]
) -> Iterator[str]:
    if (
        (method in {"div", "truediv"} and _unsafe_denominator(_argument(call, "other", 0)))
        or method in {"rdiv", "rtruediv"}
        or (
            name in {"numpy.divide", "numpy.true_divide"}
            and _unsafe_denominator(_argument(call, "x2", 1))
        )
    ):
        yield "QCR303"
    if name == "numpy.nan_to_num" or (
        method == "fillna" and _number(_argument(call, "value", 0)) == 0
    ):
        yield "QCR304"
    if method == "astype":
        dtype = _argument(call, "dtype", 0)
        spelling = _literal(dtype)
        cast = spelling if isinstance(spelling, str) else _qualified(dtype, aliases)
        if cast.rsplit(".", 1)[-1].lower() in _CASTS:
            yield "QCR305"
    if _timezone_risk(call, name, method):
        yield "QCR307"


def _compared_to_missing(node: ast.expr, aliases: dict[str, str]) -> bool:
    if _qualified(node, aliases) in _MISSING:
        return True
    return (
        isinstance(node, ast.Call)
        and _qualified(node.func, aliases) == "float"
        and isinstance(value := _literal(_argument(node, "x", 0)), str)
        and value.strip().lower().lstrip("+-") == "nan"
    )


def _comparison_rules(node: ast.Compare, aliases: dict[str, str]) -> Iterator[str]:
    operands = [node.left, *node.comparators]
    for left, operator, right in zip(operands[:-1], node.ops, node.comparators, strict=True):
        if isinstance(operator, (ast.Eq, ast.NotEq)):
            if any(_compared_to_missing(value, aliases) for value in (left, right)):
                yield "QCR302"
            if any(isinstance(_number(value), float) for value in (left, right)):
                yield "QCR301"
        if isinstance(operator, (ast.LtE, ast.GtE)):
            bar, cutoff = (left, right) if isinstance(operator, ast.LtE) else (right, left)
            if _identifier(bar) in _BAR_KEYS and _identifier(cutoff) in _CUTOFF_KEYS:
                yield "QCR106"


def _binary_rules(node: ast.BinOp) -> Iterator[str]:
    if isinstance(node.op, ast.Div) and _unsafe_denominator(node.right):
        yield "QCR303"
    if isinstance(node.op, (ast.Add, ast.Sub)):
        left = _UNITS.get(_identifier(node.left).lower().rsplit("_", 1)[-1])
        right = _UNITS.get(_identifier(node.right).lower().rsplit("_", 1)[-1])
        if left and right and left != right:
            yield "QCR401"


def _chained_store(node: ast.Subscript) -> bool:
    receiver = node.value
    if isinstance(receiver, ast.Attribute) and receiver.attr in {"loc", "iloc", "at", "iat"}:
        receiver = receiver.value
    return isinstance(node.ctx, ast.Store) and isinstance(receiver, ast.Subscript)


def _inside_loop(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    while (parent := parents.get(node)) is not None:
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return False
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.While)) and node in parent.body:
            return True
        node = parent
    return False


def _call_rules(
    call: ast.Call, aliases: dict[str, str], parents: dict[ast.AST, ast.AST]
) -> Iterator[str]:
    name = _qualified(call.func, aliases)
    method = name.rsplit(".", 1)[-1] or _identifier(call.func)
    receiver = call.func.value if isinstance(call.func, ast.Attribute) else None
    yield from _timing_rules(call, method, name, receiver)
    yield from _universe_rules(call, method)
    yield from _numerical_rules(call, method, name, aliases)
    if method in {"diff", "pct_change"} and "continuous" in _identifier(receiver).lower():
        yield "QCR402"
    seed_arg = _RNG_CONSTRUCTORS.get(name)
    if name in _GLOBAL_RNG or (
        seed_arg is not None
        and not any(keyword.arg is None for keyword in call.keywords)
        and _missing_or_none(_argument(call, seed_arg, 0))
    ):
        yield "QCR501"
    if method == "iterrows" or (
        method == "apply" and _literal(_argument(call, "axis", 1)) in (1, "columns")
    ):
        yield "QCR601"
    if name == "pandas.concat" and _inside_loop(call, parents):
        yield "QCR602"


def scan_source(source: str, filename: str = "<source>") -> tuple[Finding, ...]:
    """Return sorted leads in source order, with one-based lines.

    Args:
        source: Decoded Python source text.
        filename: Label to include in findings and syntax errors.

    Raises:
        SyntaxError: The current interpreter cannot parse the source.
    """
    tree = ast.parse(source, filename=filename)
    aliases = _imports(tree)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found: set[Finding] = set()
    for node in ast.walk(tree):
        codes: Iterable[str]
        if isinstance(node, ast.Call):
            codes = _call_rules(node, aliases, parents)
        elif isinstance(node, ast.Compare):
            codes = _comparison_rules(node, aliases)
        elif isinstance(node, ast.BinOp):
            codes = _binary_rules(node)
        elif isinstance(node, ast.Subscript) and _chained_store(node):
            codes = ("QCR306",)
        else:
            continue
        found.update(Finding(filename, node.lineno, code, RULES[code]) for code in codes)
    return tuple(sorted(found))


def _files_under(root: Path, errors: list[ScanError]) -> Iterator[Path]:
    def on_error(error: OSError) -> None:
        path = os.path.relpath(error.filename or root)
        errors.append(ScanError(path, None, error.strerror or str(error)))

    for directory, dirs, names in os.walk(root, onerror=on_error):
        dirs[:] = [name for name in dirs if name not in _SKIP_DIRS]
        for name in names:
            path = Path(directory, name)
            if path.suffix == ".py" and not path.is_symlink():
                if path.is_file():
                    yield path
                else:
                    errors.append(
                        ScanError(os.path.relpath(path), None, "Expected a regular file.")
                    )


def scan_paths(paths: Sequence[Path]) -> ScanResult:
    """Parse explicit Python sources and search directories without following symlinks."""
    candidates: set[Path] = set()
    errors: list[ScanError] = []
    for path in sorted({Path(os.path.abspath(path)) for path in paths}):  # noqa: PTH100 - keep symlinks unresolved so they can be refused
        label = os.path.relpath(path)
        if path.is_symlink():
            errors.append(ScanError(label, None, "Symlink path. Supply the source path directly."))
        elif path.is_dir():
            matches = set(_files_under(path, errors))
            candidates.update(matches)
            if not matches:
                errors.append(ScanError(label, None, "No Python source files found."))
        elif path.is_file() and path.suffix == ".py":
            candidates.add(path)
        else:
            errors.append(ScanError(label, None, "Expected a Python source file or directory."))

    files: list[str] = []
    findings: list[Finding] = []
    for path in sorted(candidates):
        label = os.path.relpath(path)
        try:
            with tokenize.open(path) as source:
                findings.extend(scan_source(source.read(), label))
        except SyntaxError as error:
            errors.append(ScanError(label, error.lineno, error.msg))
        except (OSError, RecursionError, ValueError) as error:
            errors.append(ScanError(label, None, str(error)))
        else:
            files.append(label)

    return ScanResult(
        tuple(sorted(files)),
        tuple(sorted(findings)),
        tuple(sorted(set(errors), key=lambda item: (item.path, item.line or 0, item.message))),
    )
