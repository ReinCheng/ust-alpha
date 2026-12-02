#!/usr/bin/env python3
"""Build a quantitative research report in LaTeX.

Library functions and a command line for the same operations:

  table      CSV or JSON rows to a booktabs table
  stats      t statistic, two-sided p-value, confidence interval, Sharpe ratio
  assemble   a manifest to one main.tex report
  check      balanced environments, math, labels, citations, booktabs style
  build      tectonic or latexmk when one is on PATH, else BUILD.md

Numbers in tables are escaped and formatted here. Section prose is LaTeX the
author wrote. The checker is structural: it is not a TeX run.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as sps

# First matching cut wins. Keep the cuts in increasing order.
STAR_CUTS: tuple[tuple[float, str], ...] = (
    (0.01, "***"),
    (0.05, "**"),
    (0.10, "*"),
)

_LABEL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9:._-]*$")
_BEGIN_ENV = re.compile(r"\\begin\s*\{([^{}]+)\}")
_ENV_TOKEN = re.compile(r"\\(begin|end)\s*\{([^{}]+)\}")
_LABEL_CMD = re.compile(r"\\label\s*\{([^{}]+)\}")
_REF_CMD = re.compile(r"\\(?:eq|page|auto|name|[vVcC])?ref\s*\{([^{}]+)\}")
_CITE_COMMANDS = (
    "citeauthor",
    "citeyear",
    "citealp",
    "citealt",
    "parencite",
    "textcite",
    "autocite",
    "footcite",
    "smartcite",
    "supercite",
    "fullcite",
    "nocite",
    "citet",
    "citep",
    "cite",
)
_CITE_CMD = re.compile(
    r"\\(?:" + "|".join(_CITE_COMMANDS) + r")\*?(?:\s*\[[^\[\]]*\])*\s*\{([^{}]+)\}"
)
_BIB_ENTRY = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)")
_LEGACY_RULE = re.compile(r"\\(?:hline|cline)(?![A-Za-z])")
_DOUBLE_RULE = re.compile(
    r"\\(?:toprule|midrule|bottomrule|hline)(?![A-Za-z])"
    r"\s*\\(?:toprule|midrule|bottomrule|hline)(?![A-Za-z])"
)
_INCLUDE = re.compile(r"\\includegraphics(?:\s*\[[^\]]*\])?\s*\{([^{}]+)\}")
_BIBLATEX = re.compile(
    r"\\(?:usepackage(?:\s*\[[^\]]*\])?\s*\{biblatex\}|addbibresource|printbibliography)"
)
_VERBATIM = frozenset({"verbatim", "verbatim*", "lstlisting", "minted", "Verbatim", "Verbatim*"})
_FLOATS = frozenset({"table", "table*", "figure", "figure*"})
_REQUIRED = (
    "title",
    "abstract",
    "executive_summary",
    "data",
    "method",
    "results",
    "robustness",
    "limitations",
    "reproducibility",
)
_LAYOUTS = frozenset({"estimate", "estimate_se"})
_SKIP_BIB = frozenset({"string", "preamble", "comment"})

Runner = Callable[[Sequence[str], Path], subprocess.CompletedProcess[str]]
Which = Callable[[str], str | None]


@dataclass(frozen=True)
class Column:
    """One displayed column."""

    key: str
    header: str
    kind: str
    digits: int = 2
    header_tex: str | None = None
    p_value: str | None = None
    se_key: str | None = None
    raw_header: bool = False


@dataclass(frozen=True)
class HeaderGroup:
    """A spanning header from one column key through another, inclusive."""

    title: str
    start: str
    end: str
    raw: bool = False


@dataclass
class _MathScan:
    """Mutable cursor for the math-delimiter scan."""

    line: int = 1
    inline: bool = False
    display: bool = False
    inline_line: int = 1
    display_line: int = 1
    delimiters: list[tuple[str, int]] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)


@dataclass
class Issue:
    """One structural finding in a LaTeX source."""

    code: str
    severity: str
    message: str
    line: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready mapping."""
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "line": self.line,
        }


def escape_latex(text: str) -> str:
    """Escape characters that are special in LaTeX text.

    Args:
        text: Plain text. A percent sign becomes a literal percent, not a comment.

    Returns:
        Text safe to place in a caption, header, or table cell.
    """
    replacements = (
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    )
    escaped = text
    for old, new in replacements:
        escaped = escaped.replace(old, new)
    return escaped


def format_fixed(value: float, digits: int) -> str:
    """Format a number with a fixed number of digits and a leading zero.

    Half-even rounding is the Python format rule. A negative value that rounds
    to zero is printed without a minus sign. Fear's fourth guideline asks for
    ``0.1``, not ``.1``.

    Args:
        value: A finite number.
        digits: Decimal places, zero or more.

    Returns:
        The printed number, with no thousands separator.

    Raises:
        ValueError: If ``digits`` is negative or ``value`` is not finite.
    """
    if digits < 0:
        raise ValueError("digits must be >= 0")
    if not math.isfinite(value):
        raise ValueError("value must be finite")
    text = f"{value:.{digits}f}"
    if text.startswith("-") and float(text) == 0.0:
        return text[1:]
    return text


def significance_stars(p_value: float) -> str:
    """Map a two-sided p-value to the star cuts in ``STAR_CUTS``.

    A p-value equal to a cut does not receive that cut's stars. ``0.01`` is
    ``**``, not ``***``.

    Args:
        p_value: A probability in the closed unit interval.

    Returns:
        ``***``, ``**``, ``*``, or the empty string.

    Raises:
        ValueError: If ``p_value`` is outside ``[0, 1]``.
    """
    if not math.isfinite(p_value) or p_value < 0 or p_value > 1:
        raise ValueError("p_value must be in the closed unit interval [0, 1]")
    for cut, mark in sorted(STAR_CUTS):
        if p_value < cut:
            return mark
    return ""


def star_legend() -> str:
    """Return the table note that prints ``STAR_CUTS``."""
    bits = [f"{mark} $p<{cut:.2f}$" for cut, mark in reversed(STAR_CUTS)]
    return "Significance: " + ", ".join(bits) + "."


def t_statistic(estimate: float, standard_error: float) -> float:
    """Return ``estimate / standard_error``.

    Args:
        estimate: A coefficient or a mean, in the same units as the standard error.
        standard_error: A positive standard error.

    Returns:
        The t statistic.

    Raises:
        ValueError: If either input is not finite or the standard error is not positive.
    """
    _require_estimate(estimate, standard_error)
    return estimate / standard_error


def two_sided_p_value(statistic: float, df: float | None = None) -> float:
    """Return a two-sided p-value from a normal or Student-t tail.

    Args:
        statistic: A finite test statistic.
        df: Degrees of freedom. ``None`` selects the standard normal.

    Returns:
        The two-sided tail probability.

    Raises:
        ValueError: If ``statistic`` is not finite or ``df`` is not positive.
    """
    if not math.isfinite(statistic):
        raise ValueError("statistic must be finite")
    if df is None:
        return float(2 * sps.norm.sf(abs(statistic)))
    if not math.isfinite(df) or df <= 0:
        raise ValueError("df must be positive")
    return float(2 * sps.t.sf(abs(statistic), df))


def confidence_interval(
    estimate: float,
    standard_error: float,
    *,
    level: float = 0.95,
    df: float | None = None,
) -> tuple[float, float]:
    """Return an equal-tailed interval ``estimate ± critical * standard_error``.

    Args:
        estimate: The center of the interval.
        standard_error: A positive standard error.
        level: Coverage in ``(0, 1)``. The default is 0.95.
        df: Degrees of freedom. ``None`` uses the normal critical value.

    Returns:
        The lower and upper bounds.

    Raises:
        ValueError: If an input is out of range.
    """
    _require_estimate(estimate, standard_error)
    half = _critical_value(level, df) * standard_error
    return estimate - half, estimate + half


def summarize_estimate(
    estimate: float,
    standard_error: float,
    *,
    level: float = 0.95,
    df: float | None = None,
) -> dict[str, Any]:
    """Pack the t statistic, p-value, interval, and stars for one estimate.

    Args:
        estimate: The reported number.
        standard_error: Its positive standard error.
        level: Interval coverage.
        df: Degrees of freedom, or ``None`` for a normal reference.

    Returns:
        A JSON-ready mapping. ``distribution`` is ``normal`` or ``student``.
    """
    statistic = t_statistic(estimate, standard_error)
    p_value = two_sided_p_value(statistic, df)
    low, high = confidence_interval(estimate, standard_error, level=level, df=df)
    return {
        "estimate": estimate,
        "standard_error": standard_error,
        "t": statistic,
        "df": df,
        "p_value": p_value,
        "level": level,
        "ci_low": low,
        "ci_high": high,
        "stars": significance_stars(p_value),
        "distribution": "normal" if df is None else "student",
    }


def sharpe_ratio(
    returns: Sequence[float] | np.ndarray,
    *,
    periods_per_year: float = 1.0,
    ddof: int = 1,
) -> float:
    """Return the sample Sharpe ratio, annualized by ``sqrt(periods_per_year)``.

    The per-period ratio is the sample mean divided by the sample standard
    deviation. Multiplying by the square root of the number of periods is the
    iid conversion. Lo (2002) shows that this conversion fails when returns are
    serially correlated. This function does not apply that correction.

    Args:
        returns: A series of simple returns. Non-finite values are dropped.
        periods_per_year: Positive scale. Use 1 to keep the per-period ratio.
        ddof: Delta degrees of freedom for the standard deviation. The default is 1.

    Returns:
        The scaled Sharpe ratio.

    Raises:
        ValueError: If fewer than two finite returns remain, the scale is invalid,
            or the standard deviation is not positive.
    """
    mean, std, _n = _mean_std(returns, ddof)
    return (mean / std) * _period_scale(periods_per_year)


def sharpe_se_iid(sharpe_per_period: float, n_obs: int) -> float:
    """Return Lo's iid standard error for a per-period Sharpe ratio.

    The formula is ``sqrt((1 + 0.5 * SR^2) / T)``. ``SR`` is the per-period
    ratio, not the annualized one. Lo (2002), Table 1, gives 0.188 when
    ``SR`` is 1.50 and ``T`` is 60.

    Args:
        sharpe_per_period: The Sharpe ratio at the frequency of the sample.
        n_obs: The sample size ``T`` in that formula. Must be at least 2.

    Returns:
        The asymptotic standard error of the per-period ratio.

    Raises:
        ValueError: If the ratio is not finite or ``n_obs`` is below 2.
    """
    if not math.isfinite(sharpe_per_period):
        raise ValueError("sharpe_per_period must be finite")
    if n_obs < 2:
        raise ValueError("n_obs must be at least 2")
    return math.sqrt((1.0 + 0.5 * sharpe_per_period**2) / n_obs)


def summarize_returns(
    returns: Sequence[float] | np.ndarray,
    *,
    periods_per_year: float = 1.0,
    level: float = 0.95,
    ddof: int = 1,
) -> dict[str, Any]:
    """Summarize a return series with the iid Sharpe ratio and its interval.

    The interval uses a normal critical value around the per-period ratio.
    ``sharpe_annualized_se_iid`` scales that standard error by
    ``sqrt(periods_per_year)``, which is valid in the same iid case only.

    Args:
        returns: Simple returns.
        periods_per_year: Annualization factor under iid returns.
        level: Interval coverage for the per-period ratio.
        ddof: Delta degrees of freedom for the standard deviation.

    Returns:
        A JSON-ready mapping. The standard error is labeled ``assumption: iid``.
    """
    mean, std, n_obs = _mean_std(returns, ddof)
    per_period = mean / std
    scale = _period_scale(periods_per_year)
    standard_error = sharpe_se_iid(per_period, n_obs)
    low, high = confidence_interval(per_period, standard_error, level=level, df=None)
    return {
        "n": n_obs,
        "mean": mean,
        "std": std,
        "ddof": ddof,
        "sharpe_per_period": per_period,
        "sharpe_se_iid": standard_error,
        "ci_low": low,
        "ci_high": high,
        "level": level,
        "periods_per_year": periods_per_year,
        "sharpe_annualized_iid": per_period * scale,
        "sharpe_annualized_se_iid": standard_error * scale,
        "distribution": "normal",
        "assumption": "iid",
    }


def infer_columns(frame: pd.DataFrame, digits: int = 2) -> list[Column]:
    """Treat numeric columns as numbers and every other column as text.

    Args:
        frame: The result rows.
        digits: Decimal places for inferred numeric columns.

    Returns:
        One column per frame column, in the same order.
    """
    columns: list[Column] = []
    for name in frame.columns:
        key = str(name)
        kind = "number" if _series_is_numeric(frame[name]) else "text"
        columns.append(Column(key=key, header=key, kind=kind, digits=digits))
    return columns


def render_table(
    frame: pd.DataFrame,
    columns: Sequence[Column],
    *,
    caption: str,
    label: str,
    notes: Sequence[str] = (),
    caption_tex: str | None = None,
    row_layout: str = "estimate",
    groups: Sequence[HeaderGroup] = (),
) -> str:
    """Render a booktabs table.

    Text cells and plain captions are escaped. ``caption_tex`` and
    ``header_tex`` are inserted as LaTeX. The estimate layout uses an ``S``
    column. The estimate-over-standard-error layout uses right-aligned math so
    the parentheses are literal.

    Args:
        frame: One row per result. Extra columns may supply p-values.
        columns: Displayed columns, left to right.
        caption: Plain-text caption, escaped.
        label: A LaTeX label such as ``tab:main``. Placed after the caption.
        notes: Plain-text notes, escaped.
        caption_tex: Raw caption. Overrides ``caption`` when set.
        row_layout: ``estimate`` or ``estimate_se``.
        groups: Optional spanning headers.

    Returns:
        A ``table`` float using ``booktabs`` and, when there are notes,
        ``threeparttable``.

    Raises:
        ValueError: If the layout, label, or columns are inconsistent.
    """
    if row_layout not in _LAYOUTS:
        raise ValueError(f"row_layout must be one of {sorted(_LAYOUTS)}")
    _require_label(label)
    _require_columns(frame, columns)
    records = frame.to_dict(orient="records")
    used_stars = False
    body: list[str] = []
    for record in records:
        top, stars_here = _result_row(record, columns, row_layout)
        used_stars = used_stars or stars_here
        body.append(top)
        if row_layout == "estimate_se":
            body.append(_error_row(record, columns))
    spec = _spec_line(frame, columns, row_layout)
    header = _header_lines(columns, groups, row_layout)
    tabular = _tabular(spec, header, body)
    caption_text = caption if caption_tex is None else caption_tex
    if caption_tex is None:
        caption_text = escape_latex(caption)
    return _wrap_table(tabular, caption_text, label, _note_block(notes, used_stars))


def load_frame(path: str | Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load rows from CSV or JSON.

    A JSON list is the rows. A JSON object uses its ``rows`` array and keeps
    every other field as table metadata.

    Args:
        path: A ``.csv`` or ``.json`` file.

    Returns:
        The frame and a metadata mapping (empty for CSV and for a JSON list).

    Raises:
        ValueError: If the JSON shape is not a table.
    """
    file = Path(path)
    if file.suffix == ".json":
        payload = json.loads(file.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            return pd.DataFrame(payload), {}
        if isinstance(payload, dict) and "rows" in payload:
            meta = {key: value for key, value in payload.items() if key != "rows"}
            return pd.DataFrame(payload["rows"]), meta
        raise ValueError("JSON table must be a list of rows or an object with rows")
    return pd.read_csv(file), {}


def table_from_spec(
    frame: pd.DataFrame,
    spec: Mapping[str, Any],
    *,
    digits: int = 2,
) -> str:
    """Render a table described by a metadata mapping.

    Args:
        frame: Result rows.
        spec: Caption, label, columns, notes, groups, and layout.
        digits: Default decimal places when a column omits them.

    Returns:
        The LaTeX table.
    """
    columns = _columns_from_spec(spec, frame, digits)
    groups = _groups_from_spec(spec)
    notes = spec.get("notes", [])
    if isinstance(notes, str):
        notes = [notes]
    if not isinstance(notes, list):
        raise ValueError("notes must be a string or a list of strings")
    caption_tex = spec.get("caption_tex")
    return render_table(
        frame,
        columns,
        caption=str(spec.get("caption", "Results")),
        label=str(spec.get("label", "tab:results")),
        notes=[str(note) for note in notes],
        caption_tex=None if caption_tex is None else str(caption_tex),
        row_layout=str(spec.get("row_layout", "estimate")),
        groups=groups,
    )


def bib_keys(bib_text: str) -> set[str]:
    """Return citation keys declared by BibTeX entries.

    ``@string``, ``@preamble``, and ``@comment`` are not keys.

    Args:
        bib_text: The contents of a ``.bib`` file.

    Returns:
        The set of entry keys.
    """
    keys: set[str] = set()
    for match in _BIB_ENTRY.finditer(bib_text):
        if match.group(1).lower() in _SKIP_BIB:
            continue
        keys.add(match.group(2))
    return keys


def check_source(tex: str, bib_keys_found: set[str] | None = None) -> list[Issue]:
    """Check structure that does not require a TeX engine.

    Comments are blanked, and so is the interior of verbatim-like environments,
    before the scan. ``%`` inside a verbatim environment stays literal. The
    checker does not expand macros.

    Args:
        tex: LaTeX source.
        bib_keys_found: Keys from a ``.bib`` file. ``None`` skips citation checks.

    Returns:
        Errors and warnings. An empty list means nothing structural was found.
    """
    cleaned = _prepare(tex)
    issues: list[Issue] = []
    issues.extend(_environment_issues(cleaned))
    issues.extend(_math_issues(cleaned))
    issues.extend(_reference_issues(cleaned))
    issues.extend(_caption_issues(cleaned))
    issues.extend(_citation_issues(cleaned, bib_keys_found))
    issues.extend(_table_style_issues(cleaned))
    issues.extend(_graphics_issues(cleaned))
    return issues


def assemble_report(manifest: Mapping[str, Any], out_dir: str | Path) -> Path:
    """Write ``main.tex`` for a manifest.

    Args:
        manifest: The report fields documented in the skill.
        out_dir: Directory to create. The TeX file is ``main.tex`` inside it.

    Returns:
        The path of ``main.tex``.

    Raises:
        ValueError: If a required section is missing or a path is not relative.
    """
    tex = render_report(manifest)
    destination = Path(out_dir)
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "main.tex"
    path.write_text(tex, encoding="utf-8")
    return path


def render_report(manifest: Mapping[str, Any]) -> str:
    """Render a report to a LaTeX string.

    Title, author, and date are plain text. Section bodies, summary items, and
    equation bodies are LaTeX. The date command is empty when the manifest has
    no date, so the engine does not insert today's date.

    Args:
        manifest: Required sections listed in ``_REQUIRED``.

    Returns:
        A complete document, from the document class through the end of the document.
    """
    missing = [key for key in _REQUIRED if key not in manifest]
    if missing:
        raise ValueError("manifest missing: " + ", ".join(missing))
    title = manifest["title"]
    if not isinstance(title, str) or not title.strip():
        raise ValueError("title must be a non-empty string")
    bib_name = _bibliography_name(manifest)
    parts = [
        _preamble(bib_name),
        r"\begin{document}",
        f"\\title{{{escape_latex(title.strip())}}}",
        f"\\author{{{escape_latex(_plain(manifest.get('author', ''), 'author'))}}}",
        f"\\date{{{escape_latex(_plain(manifest.get('date', ''), 'date'))}}}",
        r"\maketitle",
        "\\begin{abstract}",
        _prose(manifest["abstract"], "abstract"),
        "\\end{abstract}",
        _summary(manifest["executive_summary"]),
        _simple_section("Data", manifest["data"]),
        _method_section(manifest["method"]),
        _results_section(manifest["results"]),
        _simple_section("Robustness", manifest["robustness"]),
        _simple_section("Limitations", manifest["limitations"]),
        r"\appendix",
        _reproducibility(manifest["reproducibility"]),
    ]
    if bib_name is not None:
        parts.append(r"\printbibliography")
    parts.append(r"\end{document}")
    parts.append("")
    return "\n\n".join(parts)


def uses_biblatex(tex: str) -> bool:
    """Return whether the source loads or prints a biblatex bibliography.

    Args:
        tex: LaTeX source.

    Returns:
        True when a biblatex package, resource, or print command appears.
    """
    return _BIBLATEX.search(tex) is not None


def build_document(
    tex_path: str | Path,
    *,
    engine: str = "auto",
    which_fn: Which | None = None,
    runner: Runner | None = None,
) -> dict[str, Any]:
    """Compile a document, or write ``BUILD.md`` when no engine is usable.

    For a biblatex source, ``latexmk`` is preferred because it runs biber.
    Otherwise ``tectonic -X compile`` is preferred. ``pdflatex`` is used only
    for a source that does not need a bibliography program.

    Args:
        tex_path: The ``.tex`` file.
        engine: ``auto``, ``tectonic``, ``latexmk``, or ``pdflatex``.
        which_fn: Replacement for ``shutil.which``, used by tests.
        runner: Replacement for ``subprocess.run``, used by tests.

    Returns:
        A mapping with ``built``, ``status``, and either the engine or the
        instructions path.
    """
    path = Path(tex_path)
    tex = path.read_text(encoding="utf-8")
    finder = shutil.which if which_fn is None else which_fn
    selected = _select_engine(tex, engine, finder, path.name)
    if selected is None:
        instructions = _write_instructions(path, _instruction_reason(tex, engine, finder))
        return {
            "built": False,
            "status": "instructions",
            "engine": None,
            "instructions": str(instructions),
        }
    name, argv = selected
    run = _default_runner if runner is None else runner
    try:
        completed = run(argv, path.parent)
    except subprocess.TimeoutExpired:
        return {
            "built": False,
            "status": "timeout",
            "engine": name,
            "returncode": None,
        }
    pdf = path.with_suffix(".pdf")
    return {
        "built": completed.returncode == 0 and pdf.exists(),
        "status": "compiled" if completed.returncode == 0 else "engine_failed",
        "engine": name,
        "returncode": completed.returncode,
        "pdf": str(pdf),
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Args:
        argv: Arguments, excluding the program name. ``None`` reads ``sys.argv``.

    Returns:
        Zero on success, 1 when a check or an engine fails, 2 on a bad input.
    """
    parser = _parser()
    args = parser.parse_args(None if argv is None else list(argv))
    try:
        return int(args.func(args))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _require_estimate(estimate: float, standard_error: float) -> None:
    if not math.isfinite(estimate) or not math.isfinite(standard_error):
        raise ValueError("estimate and standard_error must be finite")
    if standard_error <= 0:
        raise ValueError("standard_error must be positive")


def _critical_value(level: float, df: float | None) -> float:
    if not math.isfinite(level) or not 0 < level < 1:
        raise ValueError("level must be between 0 and 1")
    tail = 1 - (1 - level) / 2
    if df is None:
        return float(sps.norm.ppf(tail))
    if not math.isfinite(df) or df <= 0:
        raise ValueError("df must be positive")
    return float(sps.t.ppf(tail, df))


def _period_scale(periods_per_year: float) -> float:
    if not math.isfinite(periods_per_year) or periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive")
    return math.sqrt(periods_per_year)


def _mean_std(returns: Sequence[float] | np.ndarray, ddof: int) -> tuple[float, float, int]:
    if ddof < 0:
        raise ValueError("ddof must be >= 0")
    array = np.asarray(list(returns), dtype=float)
    finite = array[np.isfinite(array)]
    n_obs = int(finite.size)
    if n_obs < 2:
        raise ValueError("need at least two finite returns")
    if ddof >= n_obs:
        raise ValueError("ddof must be smaller than the number of finite returns")
    mean = float(np.mean(finite))
    std = float(np.std(finite, ddof=ddof))
    if std <= 0:
        raise ValueError("standard deviation must be positive")
    return mean, std, n_obs


def _series_is_numeric(series: pd.Series) -> bool:
    if pd.api.types.is_numeric_dtype(series):
        return True
    converted = pd.to_numeric(series, errors="coerce")
    present = series.notna()
    if not bool(present.any()):
        return False
    return bool(converted[present].notna().all())


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and not math.isfinite(value):
        return True
    if isinstance(value, (str, bytes, list, dict)):
        return False
    return bool(pd.isna(value))


def _require_label(label: str) -> None:
    if _LABEL_RE.fullmatch(label) is None:
        raise ValueError(f"label is not a safe LaTeX label: {label}")


def _require_columns(frame: pd.DataFrame, columns: Sequence[Column]) -> None:
    if not columns:
        raise ValueError("a table needs at least one column")
    needed: list[str] = []
    for column in columns:
        if column.kind not in {"text", "number"}:
            raise ValueError(f"unknown column kind: {column.kind}")
        if column.digits < 0:
            raise ValueError("digits must be >= 0")
        needed.append(column.key)
        if column.p_value is not None:
            needed.append(column.p_value)
        if column.se_key is not None:
            needed.append(column.se_key)
    missing = [key for key in needed if key not in frame.columns]
    if missing:
        raise ValueError("columns not in the table: " + ", ".join(missing))


def _result_row(
    record: Mapping[str, Any],
    columns: Sequence[Column],
    row_layout: str,
) -> tuple[str, bool]:
    cells: list[str] = []
    used_stars = False
    for column in columns:
        cell, starred = _value_cell(record, column, row_layout)
        used_stars = used_stars or starred
        cells.append(cell)
    return " & ".join(cells) + r" \\", used_stars


def _value_cell(
    record: Mapping[str, Any],
    column: Column,
    row_layout: str,
) -> tuple[str, bool]:
    value = record.get(column.key)
    if column.kind == "text":
        if _is_missing(value):
            return "", False
        return escape_latex(str(value)), False
    star = _star_for(record, column)
    if row_layout == "estimate_se":
        if _is_missing(value):
            return "", bool(star)
        number = format_fixed(float(value), column.digits)
        if star:
            return f"${number}\\sym{{{star}}}$", True
        return f"${number}$", False
    return _siunitx_cell(value, column.digits, star), bool(star)


def _star_for(record: Mapping[str, Any], column: Column) -> str:
    if column.p_value is None:
        return ""
    p_value = record.get(column.p_value)
    if _is_missing(p_value):
        return ""
    return significance_stars(float(p_value))


def _siunitx_cell(value: object, digits: int, star: str) -> str:
    if _is_missing(value):
        return "{--}"
    number = format_fixed(float(value), digits)
    if star:
        return f"{number}\\sym{{{star}}}"
    return number


def _error_row(record: Mapping[str, Any], columns: Sequence[Column]) -> str:
    cells: list[str] = []
    for column in columns:
        if column.kind != "number" or column.se_key is None:
            cells.append("")
            continue
        standard_error = record.get(column.se_key)
        if _is_missing(standard_error):
            cells.append("")
            continue
        number = format_fixed(float(standard_error), column.digits)
        cells.append(f"$({number})$")
    return " & ".join(cells) + r" \\"


def _spec_line(frame: pd.DataFrame, columns: Sequence[Column], row_layout: str) -> str:
    specs: list[str] = []
    for column in columns:
        if column.kind == "text" or row_layout == "estimate_se":
            specs.append("l" if column.kind == "text" else "r")
            continue
        values = [_finite(value) for value in frame[column.key].tolist()]
        values = [value for value in values if value is not None]
        starred = column.p_value is not None
        specs.append(_s_column(values, column.digits, starred))
    return "".join(specs)


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str, np.integer, np.floating)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    try:
        number = float(value)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number


def _s_column(values: Sequence[float], digits: int, stars: bool) -> str:
    fmt = _table_format(values, digits)
    if stars:
        return f"S[table-format={fmt},table-align-text-post=false]"
    return f"S[table-format={fmt}]"


def _table_format(values: Sequence[float], digits: int) -> str:
    if not values:
        return f"1.{digits}"
    width = 1
    negative = False
    for value in values:
        if value < 0:
            negative = True
        width = max(width, len(str(abs(math.trunc(value)))))
    sign = "-" if negative else ""
    return f"{sign}{width}.{digits}"


def _header_lines(
    columns: Sequence[Column],
    groups: Sequence[HeaderGroup],
    row_layout: str,
) -> list[str]:
    lines = _group_lines(columns, groups)
    cells = []
    for column in columns:
        numeric = column.kind == "number" and row_layout == "estimate"
        cells.append(_header_cell(column, brace=numeric or column.kind == "number"))
    lines.append(" & ".join(cells) + r" \\")
    return lines


def _header_cell(column: Column, *, brace: bool) -> str:
    if column.header_tex is not None:
        text = column.header_tex
    elif column.raw_header:
        text = column.header
    else:
        text = escape_latex(column.header)
    if brace:
        return "{" + text + "}"
    return text


def _group_lines(columns: Sequence[Column], groups: Sequence[HeaderGroup]) -> list[str]:
    if not groups:
        return []
    index = {column.key: position for position, column in enumerate(columns)}
    spans: list[tuple[int, int, str]] = []
    covered: set[int] = set()
    for group in groups:
        if group.start not in index or group.end not in index:
            raise ValueError(f"header group is not in the columns: {group.start}..{group.end}")
        start = index[group.start]
        end = index[group.end]
        if end < start:
            raise ValueError("a header group must run left to right")
        for position in range(start, end + 1):
            if position in covered:
                raise ValueError("header groups overlap")
            covered.add(position)
        title = group.title if group.raw else escape_latex(group.title)
        spans.append((start, end, title))
    cells: list[str] = []
    position = 0
    span_at = {start: (end, title) for start, end, title in spans}
    while position < len(columns):
        if position in span_at:
            end, title = span_at[position]
            width = end - position + 1
            cells.append(f"\\multicolumn{{{width}}}{{c}}{{{title}}}")
            position = end + 1
        else:
            cells.append("")
            position += 1
    rules = " ".join(f"\\cmidrule(lr){{{start + 1}-{end + 1}}}" for start, end, _title in spans)
    return [" & ".join(cells) + r" \\", rules]


def _tabular(spec: str, header: Sequence[str], body: Sequence[str]) -> str:
    lines = [f"\\begin{{tabular}}{{{spec}}}", r"\toprule", *header, r"\midrule", *body]
    lines.extend((r"\bottomrule", r"\end{tabular}"))
    return "\n".join(lines)


def _note_block(notes: Sequence[str], used_stars: bool) -> str:
    items = [escape_latex(note) for note in notes if note.strip()]
    if used_stars:
        items.append(star_legend())
    if not items:
        return ""
    lines = [r"\begin{tablenotes}[flushleft]", r"\small"]
    lines.extend(f"\\item {item}" for item in items)
    lines.append(r"\end{tablenotes}")
    return "\n".join(lines)


def _wrap_table(tabular: str, caption: str, label: str, notes: str) -> str:
    lines = [r"\begin{table}[htbp]", r"\centering"]
    if notes:
        lines.append(r"\begin{threeparttable}")
    lines.extend((f"\\caption{{{caption}}}", f"\\label{{{label}}}", tabular))
    if notes:
        lines.extend((notes, r"\end{threeparttable}"))
    lines.append(r"\end{table}")
    return "\n".join(lines)


def _columns_from_spec(
    spec: Mapping[str, Any],
    frame: pd.DataFrame,
    digits: int,
) -> list[Column]:
    raw_columns = spec.get("columns")
    if raw_columns is None:
        return infer_columns(frame, digits)
    if not isinstance(raw_columns, list):
        raise ValueError("columns must be a list")
    return [_column_from_mapping(item, digits) for item in raw_columns]


def _column_from_mapping(raw: object, digits: int) -> Column:
    if not isinstance(raw, Mapping):
        raise ValueError("each column must be an object")
    if "key" not in raw:
        raise ValueError("a column needs a key")
    header_tex = raw.get("header_tex")
    if header_tex is not None and not isinstance(header_tex, str):
        raise ValueError("header_tex must be a string")
    return Column(
        key=str(raw["key"]),
        header=str(raw.get("header", raw["key"])),
        kind=str(raw.get("kind", "number")),
        digits=int(raw.get("digits", digits)),
        header_tex=header_tex,
        p_value=None if raw.get("p_value") is None else str(raw["p_value"]),
        se_key=None if raw.get("se_key") is None else str(raw["se_key"]),
        raw_header=bool(raw.get("raw_header", False)),
    )


def _groups_from_spec(spec: Mapping[str, Any]) -> list[HeaderGroup]:
    raw_groups = spec.get("groups", [])
    if not isinstance(raw_groups, list):
        raise ValueError("groups must be a list")
    groups: list[HeaderGroup] = []
    for raw in raw_groups:
        if not isinstance(raw, Mapping):
            raise ValueError("each header group must be an object")
        title_tex = raw.get("title_tex")
        if title_tex is None:
            groups.append(HeaderGroup(str(raw["title"]), str(raw["start"]), str(raw["end"])))
        else:
            groups.append(HeaderGroup(str(title_tex), str(raw["start"]), str(raw["end"]), raw=True))
    return groups


def _comment_percent(src: str, index: int) -> bool:
    count = 0
    cursor = index - 1
    while cursor >= 0 and src[cursor] == "\\":
        count += 1
        cursor -= 1
    return count % 2 == 0


def _prepare(src: str) -> str:
    """Blank comments and verbatim interiors without moving newlines."""
    out: list[str] = []
    index = 0
    length = len(src)
    end_pattern: re.Pattern[str] | None = None
    while index < length:
        if end_pattern is not None:
            closing = end_pattern.match(src, index)
            if closing is not None:
                out.append(closing.group(0))
                index = closing.end()
                end_pattern = None
                continue
            out.append("\n" if src[index] == "\n" else " ")
            index += 1
            continue
        if src[index] == "%" and _comment_percent(src, index):
            while index < length and src[index] != "\n":
                out.append(" ")
                index += 1
            continue
        opened = _BEGIN_ENV.match(src, index)
        if opened is not None and opened.group(1) in _VERBATIM:
            out.append(opened.group(0))
            index = opened.end()
            end_pattern = re.compile(r"\\end\s*\{" + re.escape(opened.group(1)) + r"\}")
            continue
        out.append(src[index])
        index += 1
    return "".join(out)


def _line_of(src: str, index: int) -> int:
    return src.count("\n", 0, index) + 1


def _environment_issues(src: str) -> list[Issue]:
    issues: list[Issue] = []
    stack: list[tuple[str, int]] = []
    for match in _ENV_TOKEN.finditer(src):
        kind, name = match.group(1), match.group(2)
        line = _line_of(src, match.start())
        if kind == "begin":
            stack.append((name, line))
            continue
        issues.extend(_close_environment(stack, name, line))
    for name, line in stack:
        issues.append(
            Issue("unclosed_environment", "error", f"\\begin{{{name}}} is never closed", line)
        )
    return issues


def _close_environment(stack: list[tuple[str, int]], name: str, line: int) -> list[Issue]:
    if not stack:
        return [Issue("extra_end", "error", f"\\end{{{name}}} has no matching begin", line)]
    if stack[-1][0] == name:
        stack.pop()
        return []
    for depth in range(len(stack) - 2, -1, -1):
        if stack[depth][0] != name:
            continue
        issues: list[Issue] = []
        while len(stack) - 1 > depth:
            inner, inner_line = stack.pop()
            issues.append(
                Issue(
                    "unclosed_environment",
                    "error",
                    f"\\begin{{{inner}}} is never closed",
                    inner_line,
                )
            )
        stack.pop()
        return issues
    open_name, open_line = stack[-1]
    return [
        Issue(
            "mismatched_environment",
            "error",
            f"\\end{{{name}}} does not close \\begin{{{open_name}}} from line {open_line}",
            line,
        )
    ]


def _math_issues(src: str) -> list[Issue]:
    state = _MathScan()
    index = 0
    while index < len(src):
        index += _math_step(src, index, state)
    if state.inline:
        state.issues.append(
            Issue("unclosed_math", "error", "inline $ is never closed", state.inline_line)
        )
    if state.display:
        state.issues.append(
            Issue("unclosed_math", "error", "display $$ is never closed", state.display_line)
        )
    for kind, opened in state.delimiters:
        state.issues.append(Issue("unclosed_math", "error", f"\\{kind} is never closed", opened))
    return state.issues


def _math_step(src: str, index: int, state: _MathScan) -> int:
    char = src[index]
    if char == "\n":
        state.line += 1
        return 1
    if char == "\\":
        return _math_backslash(src, index, state)
    if char != "$":
        return 1
    if src.startswith("$$", index):
        state.display = not state.display
        if state.display:
            state.display_line = state.line
        return 2
    state.inline = not state.inline
    if state.inline:
        state.inline_line = state.line
    return 1


def _math_backslash(src: str, index: int, state: _MathScan) -> int:
    paired = (("\\(", "\\)", "("), ("\\[", "\\]", "["))
    for opening, closing, kind in paired:
        if src.startswith(opening, index):
            state.delimiters.append((kind, state.line))
            return len(opening)
        if src.startswith(closing, index):
            _pop_delimiter(state, kind)
            return len(closing)
    if index + 1 < len(src):
        return 2
    return 1


def _pop_delimiter(state: _MathScan, kind: str) -> None:
    if not state.delimiters or state.delimiters[-1][0] != kind:
        state.issues.append(
            Issue("unclosed_math", "error", f"\\{kind} closer has no opener", state.line)
        )
        return
    state.delimiters.pop()


def _reference_issues(src: str) -> list[Issue]:
    issues: list[Issue] = []
    labels: set[str] = set()
    for match in _LABEL_CMD.finditer(src):
        key = match.group(1).strip()
        line = _line_of(src, match.start())
        if key in labels:
            issues.append(Issue("duplicate_label", "warn", f"duplicate label {key}", line))
        labels.add(key)
    for match in _REF_CMD.finditer(src):
        line = _line_of(src, match.start())
        for key in _split_keys(match.group(1)):
            if key not in labels:
                issues.append(
                    Issue("undefined_reference", "error", f"undefined reference {key}", line)
                )
    return issues


def _caption_issues(src: str) -> list[Issue]:
    issues: list[Issue] = []
    stack: list[tuple[str, int, int]] = []
    for match in _ENV_TOKEN.finditer(src):
        kind, name = match.group(1), match.group(2)
        if kind == "begin":
            stack.append((name, _line_of(src, match.start()), match.end()))
            continue
        depth = _matching_depth(stack, name)
        if depth is None:
            continue
        while len(stack) - 1 > depth:
            stack.pop()
        open_name, open_line, body_start = stack.pop()
        if open_name in _FLOATS:
            issues.extend(_caption_order(src[body_start : match.start()], open_line))
    return issues


def _matching_depth(stack: Sequence[tuple[str, int, int]], name: str) -> int | None:
    for depth in range(len(stack) - 1, -1, -1):
        if stack[depth][0] == name:
            return depth
    return None


def _caption_order(body: str, line: int) -> list[Issue]:
    label = re.search(r"\\label\s*\{", body)
    caption = re.search(r"\\caption\s*\{", body)
    if label is None:
        return []
    if caption is None:
        return [
            Issue(
                "label_without_caption",
                "warn",
                "\\label appears in a float with no \\caption",
                line,
            )
        ]
    if label.start() < caption.start():
        return [
            Issue(
                "label_before_caption",
                "warn",
                "\\label must follow \\caption",
                line,
            )
        ]
    return []


def _citation_issues(src: str, keys: set[str] | None) -> list[Issue]:
    if keys is None:
        return []
    issues: list[Issue] = []
    for match in _CITE_CMD.finditer(src):
        line = _line_of(src, match.start())
        for key in _split_keys(match.group(1)):
            if key == "*":
                continue
            if key not in keys:
                issues.append(
                    Issue("undefined_citation", "error", f"undefined citation {key}", line)
                )
    return issues


def _split_keys(raw: str) -> list[str]:
    return [key.strip() for key in raw.split(",") if key.strip()]


def _table_style_issues(src: str) -> list[Issue]:
    issues = [
        Issue(
            "legacy_rule",
            "warn",
            "use booktabs rules, not hline or cline",
            _line_of(src, match.start()),
        )
        for match in _LEGACY_RULE.finditer(src)
    ]
    issues.extend(
        Issue("double_rule", "warn", "booktabs rejects a double rule", _line_of(src, m.start()))
        for m in _DOUBLE_RULE.finditer(src)
    )
    issues.extend(_vertical_issues(src))
    return issues


def _vertical_issues(src: str) -> list[Issue]:
    issues: list[Issue] = []
    for match in re.finditer(r"\\begin\s*\{(tabular\*?|tabularx|longtable)\}", src):
        name = match.group(1)
        spec = _column_preamble(src, match.end(), starred=name not in {"tabular", "longtable"})
        if spec is not None and "|" in spec[0]:
            issues.append(
                Issue(
                    "vertical_rule",
                    "warn",
                    "booktabs: never use a vertical rule",
                    _line_of(src, match.start()),
                )
            )
    return issues


def _column_preamble(src: str, index: int, *, starred: bool) -> tuple[str, int] | None:
    cursor = _skip_ws(src, index)
    if cursor < len(src) and src[cursor] == "[":
        cursor = _skip_brackets(src, cursor)
        cursor = _skip_ws(src, cursor)
    if starred:
        width = _read_braced(src, cursor)
        if width is None:
            return None
        _text, cursor = width
        cursor = _skip_ws(src, cursor)
    return _read_braced(src, cursor)


def _skip_ws(src: str, index: int) -> int:
    while index < len(src) and src[index].isspace():
        index += 1
    return index


def _skip_brackets(src: str, index: int) -> int:
    depth = 0
    while index < len(src):
        if src[index] == "[":
            depth += 1
        elif src[index] == "]":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return index


def _read_braced(src: str, index: int) -> tuple[str, int] | None:
    if index >= len(src) or src[index] != "{":
        return None
    depth = 0
    start = index
    while index < len(src):
        if src[index] == "\\":
            index += 2
            continue
        if src[index] == "{":
            depth += 1
        elif src[index] == "}":
            depth -= 1
            if depth == 0:
                return src[start + 1 : index], index + 1
        index += 1
    return None


def _graphics_issues(src: str) -> list[Issue]:
    issues: list[Issue] = []
    for match in _INCLUDE.finditer(src):
        path = match.group(1).strip()
        absolute = path.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", path) is not None
        if absolute or ".." in Path(path).parts:
            issues.append(
                Issue(
                    "absolute_graphics",
                    "warn",
                    f"figure path should be relative: {path}",
                    _line_of(src, match.start()),
                )
            )
    return issues


def _assets() -> Path:
    return Path(__file__).resolve().parents[1] / "assets"


def _preamble(bib_name: str | None) -> str:
    base = (_assets() / "preamble.tex").read_text(encoding="utf-8").rstrip()
    if bib_name is None:
        return base
    bib = "\n".join(
        [
            r"\usepackage{csquotes}",
            r"\usepackage[backend=biber,style=authoryear,maxcitenames=2,maxbibnames=99]{biblatex}",
            f"\\addbibresource{{{bib_name}}}",
        ]
    )
    return base + "\n" + bib


def _bibliography_name(manifest: Mapping[str, Any]) -> str | None:
    raw = manifest.get("bibliography")
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        raise ValueError("bibliography must be a file name")
    if Path(raw).name != raw or not raw.endswith(".bib") or ".." in Path(raw).parts:
        raise ValueError("bibliography must be a .bib file name in the report directory")
    return raw


def _plain(value: object, field: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    return value


def _prose(value: object, field: str) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping) and isinstance(value.get("body"), str):
        return str(value["body"]).strip()
    raise ValueError(f"{field} must be LaTeX text")


def _summary(section: object) -> str:
    items = _item_list(section, "executive_summary")
    return "\n\n".join((r"\section*{Executive summary}", _itemize(items)))


def _item_list(section: object, field: str) -> list[str]:
    if isinstance(section, str):
        return [section.strip()]
    if isinstance(section, list):
        return _strings(section, field)
    if isinstance(section, Mapping) and "items" in section:
        return _strings(section["items"], field)
    raise ValueError(f"{field} must be a string, a list, or an object with items")


def _strings(raw: object, field: str) -> list[str]:
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        raise ValueError(f"{field} items must be strings")
    return [item.strip() for item in raw]


def _itemize(items: Sequence[str]) -> str:
    if not items:
        return ""
    lines = [r"\begin{itemize}", *[f"\\item {item}" for item in items], r"\end{itemize}"]
    return "\n".join(lines)


def _simple_section(title: str, section: object) -> str:
    lines = [f"\\section{{{title}}}"]
    if isinstance(section, str):
        lines.append(section.strip())
    elif isinstance(section, Mapping):
        body = section.get("body", "")
        if not isinstance(body, str):
            raise ValueError(f"{title} body must be a string")
        if body.strip():
            lines.append(body.strip())
        if "items" in section:
            lines.append(_itemize(_strings(section["items"], title)))
    else:
        raise ValueError(f"{title} must be text or an object")
    return "\n\n".join(line for line in lines if line)


def _method_section(section: object) -> str:
    lines = [r"\section{Method}", _prose(section, "method")]
    equations = section.get("equations", []) if isinstance(section, Mapping) else []
    if not isinstance(equations, list):
        raise ValueError("equations must be a list")
    for equation in equations:
        lines.append(_equation(equation))
    return "\n\n".join(lines)


def _equation(raw: object) -> str:
    if not isinstance(raw, Mapping):
        raise ValueError("each equation must be an object")
    label = str(raw["label"])
    _require_label(label)
    body = raw.get("body")
    if not isinstance(body, str) or not body.strip():
        raise ValueError("each equation needs a LaTeX body")
    return "\n".join((r"\begin{equation}", body.strip(), f"\\label{{{label}}}", r"\end{equation}"))


def _results_section(section: object) -> str:
    if not isinstance(section, Mapping):
        raise ValueError("results must be an object")
    lines = [r"\section{Results}", _prose(section, "results")]
    tables = section.get("tables", [])
    figures = section.get("figures", [])
    if not isinstance(tables, list) or not isinstance(figures, list):
        raise ValueError("results tables and figures must be lists")
    lines.extend(_table_from_manifest(table) for table in tables)
    lines.extend(_figure(figure) for figure in figures)
    return "\n\n".join(lines)


def _table_from_manifest(raw: object) -> str:
    if not isinstance(raw, Mapping) or "rows" not in raw:
        raise ValueError("each results table needs rows")
    frame = pd.DataFrame(raw["rows"])
    return table_from_spec(frame, raw)


def _figure(raw: object) -> str:
    if not isinstance(raw, Mapping):
        raise ValueError("each figure must be an object")
    label = str(raw["label"])
    _require_label(label)
    path = _relative_figure(str(raw["path"]))
    caption = raw.get("caption_tex", raw.get("caption", ""))
    if not isinstance(caption, str) or not caption.strip():
        raise ValueError("each figure needs a caption")
    if "caption_tex" not in raw:
        caption = escape_latex(caption)
    width = _figure_width(raw.get("width"))
    return "\n".join(
        (
            r"\begin{figure}[htbp]",
            r"\centering",
            f"\\includegraphics[width={width}]{{{path}}}",
            f"\\caption{{{caption}}}",
            f"\\label{{{label}}}",
            r"\end{figure}",
        )
    )


def _relative_figure(path: str) -> str:
    if not path or path.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", path):
        raise ValueError(f"figure path must be relative: {path}")
    pure = Path(path)
    if pure.is_absolute() or ".." in pure.parts or any(char.isspace() for char in path):
        raise ValueError(f"figure path must be relative and have no spaces: {path}")
    return path


def _figure_width(raw: object) -> str:
    if raw is None:
        return r"0.85\textwidth"
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("figure width must be a string")
    if any(char in raw for char in "{}\n%"):
        raise ValueError("figure width has an unsupported character")
    return raw.strip()


def _reproducibility(section: object) -> str:
    lines = [r"\section{Reproducibility}"]
    if isinstance(section, str):
        lines.append(section.strip())
        return "\n\n".join(lines)
    if not isinstance(section, Mapping):
        raise ValueError("reproducibility must be text or an object")
    body = section.get("body", "")
    if isinstance(body, str) and body.strip():
        lines.append(body.strip())
    packages = section.get("packages", [])
    if packages:
        if not isinstance(packages, list):
            raise ValueError("packages must be a list")
        lines.append(_itemize([escape_latex(str(package)) for package in packages]))
    return "\n\n".join(lines)


def _select_engine(
    tex: str,
    choice: str,
    finder: Which,
    file_name: str,
) -> tuple[str, list[str]] | None:
    bibliographic = uses_biblatex(tex)
    names = ("tectonic", "latexmk", "pdflatex")
    available = {name: finder(name) is not None for name in names}
    if choice != "auto":
        return _forced_engine(choice, bibliographic, available, file_name)
    order = ("latexmk", "tectonic") if bibliographic else ("tectonic", "latexmk", "pdflatex")
    for name in order:
        if available[name]:
            return name, _engine_argv(name, file_name)
    return None


def _forced_engine(
    choice: str,
    bibliographic: bool,
    available: Mapping[str, bool],
    file_name: str,
) -> tuple[str, list[str]] | None:
    if choice not in available:
        raise ValueError("engine must be auto, tectonic, latexmk, or pdflatex")
    blocked = choice == "pdflatex" and bibliographic
    if not available[choice] or blocked:
        return None
    return choice, _engine_argv(choice, file_name)


def _engine_argv(engine: str, file_name: str) -> list[str]:
    if engine == "tectonic":
        return ["tectonic", "-X", "compile", "--keep-logs", file_name]
    if engine == "latexmk":
        return [
            "latexmk",
            "-pdf",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            file_name,
        ]
    return [
        "pdflatex",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        file_name,
    ]


def _instruction_reason(tex: str, choice: str, finder: Which) -> str:
    if choice != "auto" and finder(choice) is None:
        return f"{choice} was requested and is not on PATH."
    if uses_biblatex(tex) and finder("pdflatex") is not None:
        return "pdflatex is on PATH, and this source uses biblatex, which needs biber."
    return "Neither tectonic nor latexmk is on PATH."


def _write_instructions(tex_path: Path, reason: str) -> Path:
    name = tex_path.name
    text = "\n".join(
        (
            "# Build",
            "",
            reason,
            "",
            f"The source is ready at `{name}`.",
            "",
            "From this directory, after installing an engine:",
            "",
            "1. tectonic, for one existing file:",
            f"   tectonic -X compile {name}",
            "   A biblatex document also needs biber. The Tectonic book says a",
            "   `tectonic-biber` binary on PATH is preferred over `biber`.",
            "",
            "2. latexmk, which sequences LaTeX and biber:",
            f"   latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error {name}",
            "",
            "3. pdflatex, only when the source has no bibliography:",
            f"   pdflatex -interaction=nonstopmode -halt-on-error -file-line-error {name}",
            "",
        )
    )
    path = tex_path.parent / "BUILD.md"
    path.write_text(text, encoding="utf-8")
    return path


def _default_runner(argv: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(argv),
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lrr.py")
    sub = parser.add_subparsers(dest="cmd", required=True)
    table = sub.add_parser("table", help="render a booktabs table")
    table.add_argument("data")
    table.add_argument("--spec")
    table.add_argument("--digits", type=int, default=2)
    table.add_argument("--out")
    table.set_defaults(func=_cmd_table)
    stats = sub.add_parser("stats", help="t statistic or Sharpe ratio")
    stats.add_argument("--estimate", type=float)
    stats.add_argument("--se", type=float)
    stats.add_argument("--df", type=float)
    stats.add_argument("--level", type=float, default=0.95)
    stats.add_argument("--returns")
    stats.add_argument("--column", default="r")
    stats.add_argument("--periods-per-year", type=float, default=1.0)
    stats.add_argument("--out")
    stats.set_defaults(func=_cmd_stats)
    assemble = sub.add_parser("assemble", help="write main.tex from a manifest")
    assemble.add_argument("manifest")
    assemble.add_argument("--out", required=True)
    assemble.set_defaults(func=_cmd_assemble)
    check = sub.add_parser("check", help="scan a .tex file")
    check.add_argument("tex")
    check.add_argument("--bib")
    check.add_argument("--out")
    check.set_defaults(func=_cmd_check)
    build = sub.add_parser("build", help="compile, or write BUILD.md")
    build.add_argument("tex")
    build.add_argument("--engine", default="auto")
    build.set_defaults(func=_cmd_build)
    return parser


def _cmd_table(args: argparse.Namespace) -> int:
    frame, meta = load_frame(args.data)
    if args.spec:
        spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        if not isinstance(spec, dict):
            raise ValueError("--spec must be a JSON object")
        meta.update(spec)
    tex = table_from_spec(frame, meta, digits=args.digits)
    _emit_text(tex, args.out)
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    if args.returns:
        frame, _meta = load_frame(args.returns)
        if args.column not in frame.columns:
            raise ValueError(f"column {args.column!r} is not in {args.returns}")
        payload = summarize_returns(
            frame[args.column].tolist(),
            periods_per_year=args.periods_per_year,
            level=args.level,
        )
    else:
        if args.estimate is None or args.se is None:
            raise ValueError("stats needs --estimate and --se, or --returns")
        payload = summarize_estimate(args.estimate, args.se, level=args.level, df=args.df)
    _emit_text(_dumps(payload), args.out)
    return 0


def _cmd_assemble(args: argparse.Namespace) -> int:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a JSON object")
    path = assemble_report(manifest, args.out)
    print(path)
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    tex = Path(args.tex).read_text(encoding="utf-8")
    keys = None
    if args.bib:
        keys = bib_keys(Path(args.bib).read_text(encoding="utf-8"))
    issues = check_source(tex, keys)
    payload = {
        "errors": sum(issue.severity == "error" for issue in issues),
        "warnings": sum(issue.severity == "warn" for issue in issues),
        "issues": [issue.to_dict() for issue in issues],
    }
    _emit_text(_dumps(payload), args.out)
    return 1 if payload["errors"] else 0


def _cmd_build(args: argparse.Namespace) -> int:
    result = build_document(args.tex, engine=args.engine)
    printable = {key: value for key, value in result.items() if key not in {"stdout", "stderr"}}
    print(_dumps(printable))
    if result["status"] == "engine_failed":
        return 1
    return 0


def _dumps(payload: Any) -> str:
    return json.dumps(_ready(payload), indent=1) + "\n"


def _ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_ready(item) for item in value]
    if isinstance(value, (np.floating, float)):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("refusing to write a non-finite number")
        return number
    if isinstance(value, np.integer):
        return int(value)
    if value is None or isinstance(value, (str, int)):
        return value
    raise ValueError(f"cannot serialize {type(value).__name__}")


def _emit_text(text: str, out: str | None) -> None:
    if out is None:
        sys.stdout.write(text if text.endswith("\n") else text + "\n")
        return
    Path(out).write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
