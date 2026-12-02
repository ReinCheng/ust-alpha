"""Known-answer tests for the LaTeX research-report toolkit. No TeX engine."""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1]
ASSETS = HERE / "assets"


def _load() -> ModuleType:
    """Import scripts/lrr.py by path."""
    path = HERE / "scripts" / "lrr.py"
    spec = importlib.util.spec_from_file_location("lrr", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load lrr.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["lrr"] = module
    spec.loader.exec_module(module)
    return module


lrr = _load()

LO_SR = 1.5
LO_T = 60
LO_SE = 0.188
LO_SR_SMALL = 0.5
LO_T_SMALL = 12
LO_SE_SMALL = 0.306
P_THREE = 0.009
P_TWO_BOUNDARY = 0.01
P_ONE_BOUNDARY = 0.05
P_NONE = 0.10
DIGITS = 2


def test_escape_specials() -> None:
    """Ampersand, percent, and underscore become LaTeX commands."""
    assert lrr.escape_latex(r"A & B 10% cost_1") == r"A \& B 10\% cost\_1"


def test_format_half_even_and_leading_zero() -> None:
    """Fixed format uses half-even rounding and a digit before the decimal."""
    assert lrr.format_fixed(0.125, DIGITS) == "0.12"
    assert lrr.format_fixed(0.135, DIGITS) == "0.14"
    assert lrr.format_fixed(0.1, 1) == "0.1"
    assert lrr.format_fixed(-0.001, DIGITS) == "0.00"


def test_star_cuts_are_strict() -> None:
    """A p-value equal to a cut does not take that cut's stars."""
    assert lrr.significance_stars(P_THREE) == "***"
    assert lrr.significance_stars(P_TWO_BOUNDARY) == "**"
    assert lrr.significance_stars(P_ONE_BOUNDARY) == "*"
    assert lrr.significance_stars(P_NONE) == ""
    with pytest.raises(ValueError, match="unit interval"):
        lrr.significance_stars(1.2)


def test_t_and_interval() -> None:
    """The t statistic is the estimate over the standard error, and a zero SE is rejected."""
    summary = lrr.summarize_estimate(0.4, 0.2)
    assert summary["t"] == pytest.approx(2.0)
    assert summary["stars"] == "**"
    assert summary["distribution"] == "normal"
    critical = float(lrr.sps.norm.ppf(0.975))
    assert summary["ci_low"] == pytest.approx(0.4 - critical * 0.2)
    assert summary["ci_high"] == pytest.approx(0.4 + critical * 0.2)
    with pytest.raises(ValueError, match="positive"):
        lrr.t_statistic(0.4, 0.0)


def test_student_p_at_zero_is_one() -> None:
    """A zero statistic has a two-sided p-value of one."""
    assert lrr.two_sided_p_value(0.0, df=5) == pytest.approx(1.0)


def test_lo_table_standard_errors() -> None:
    """Lo (2002) Table 1: SR 1.50 at T 60 is 0.188, and SR 0.50 at T 12 is 0.306."""
    assert lrr.sharpe_se_iid(LO_SR, LO_T) == pytest.approx(LO_SE, abs=5e-4)
    assert lrr.sharpe_se_iid(LO_SR_SMALL, LO_T_SMALL) == pytest.approx(LO_SE_SMALL, abs=5e-4)


def test_standardized_sharpe_is_one_half() -> None:
    """A series with mean 0.01 and sample sd 0.02 has per-period Sharpe 0.5."""
    draw = np.random.default_rng(0).standard_normal(LO_T)
    centered = draw - draw.mean()
    scaled = centered / centered.std(ddof=1)
    returns = 0.01 + 0.02 * scaled
    summary = lrr.summarize_returns(returns, periods_per_year=1)
    assert summary["sharpe_per_period"] == pytest.approx(LO_SR_SMALL)
    assert summary["sharpe_se_iid"] == pytest.approx(math.sqrt(1.125 / LO_T))
    assert summary["sharpe_annualized_iid"] == pytest.approx(LO_SR_SMALL)
    annual = lrr.summarize_returns(returns, periods_per_year=LO_T_SMALL)
    assert annual["sharpe_annualized_iid"] == pytest.approx(LO_SR_SMALL * math.sqrt(LO_T_SMALL))
    assert annual["sharpe_se_iid"] == pytest.approx(summary["sharpe_se_iid"])


def test_booktabs_table_has_no_vertical_rules() -> None:
    """Generated tables use booktabs rules and escape text cells."""
    frame = pd.DataFrame(
        [
            {"window": "dev & val", "mean": 0.126, "p": P_THREE},
            {"window": "dev & val", "mean": -0.024, "p": 0.64},
        ]
    )
    columns = [
        lrr.Column("window", "Window", "text"),
        lrr.Column("mean", "Mean", "number", digits=DIGITS, p_value="p"),
    ]
    tex = lrr.render_table(frame, columns, caption="A & B", label="tab:main")
    assert r"\toprule" in tex
    assert r"\midrule" in tex
    assert r"\bottomrule" in tex
    assert r"\hline" not in tex
    assert "|" not in tex.split(r"\begin{tabular}")[1].split("}")[0]
    assert r"dev \& val" in tex
    assert "0.13" in tex
    assert r"0.13\sym{***}" in tex
    assert "-0.02" in tex
    assert r"\caption{A \& B}" in tex
    assert tex.index(r"\caption") < tex.index(r"\label{tab:main}")
    assert r"{Mean}" in tex
    assert "Significance:" in tex
    assert tex.count("dev \\& val") == 2


def test_validation_row_has_no_stars() -> None:
    """The second row of the booktabs fixture is not starred."""
    frame = pd.DataFrame([{"window": "validation", "mean": -0.024, "p": 0.64}])
    columns = [lrr.Column("mean", "Mean", "number", digits=DIGITS, p_value="p")]
    tex = lrr.render_table(frame, columns, caption="One", label="tab:one")
    assert "-0.02" in tex
    assert r"\sym" not in tex


def test_estimate_over_se_uses_parentheses() -> None:
    """Standard errors sit on the next row in math parentheses."""
    frame = pd.DataFrame([{"name": "alpha", "estimate": 0.126, "se": 0.041}])
    columns = [
        lrr.Column("name", "Name", "text"),
        lrr.Column("estimate", "Estimate", "number", digits=DIGITS, se_key="se"),
    ]
    tex = lrr.render_table(
        frame,
        columns,
        caption="Estimates",
        label="tab:se",
        row_layout="estimate_se",
    )
    assert "$0.13$" in tex
    assert "$(0.04)$" in tex
    assert "S[" not in tex


def test_header_group_emits_cmidrule() -> None:
    """A spanning header uses multicolumn and a trimmed cmidrule."""
    frame = pd.DataFrame([{"a": "x", "b": 1.0, "c": 2.0}])
    columns = [
        lrr.Column("a", "A", "text"),
        lrr.Column("b", "B", "number", digits=1),
        lrr.Column("c", "C", "number", digits=1),
    ]
    tex = lrr.render_table(
        frame,
        columns,
        caption="Groups",
        label="tab:groups",
        groups=[lrr.HeaderGroup("Left & right", "b", "c")],
    )
    assert r"\multicolumn{2}{c}{Left \& right}" in tex
    assert r"\cmidrule(lr){2-3}" in tex


def test_overlapping_groups_raise() -> None:
    """Two headers may not cover the same column."""
    frame = pd.DataFrame([{"b": 1.0, "c": 2.0}])
    columns = [
        lrr.Column("b", "B", "number", digits=0),
        lrr.Column("c", "C", "number", digits=0),
    ]
    with pytest.raises(ValueError, match="overlap"):
        lrr.render_table(
            frame,
            columns,
            caption="Bad",
            label="tab:bad",
            groups=[
                lrr.HeaderGroup("One", "b", "c"),
                lrr.HeaderGroup("Two", "c", "c"),
            ],
        )


def test_clean_source_has_no_issues() -> None:
    """A balanced document with a defined reference is silent."""
    tex = "\n".join(
        (
            r"\documentclass{article}",
            r"\begin{document}",
            r"See Table~\ref{tab:ok}.",
            r"\begin{table}",
            r"\caption{Ok}",
            r"\label{tab:ok}",
            r"\begin{tabular}{lc}",
            r"\toprule",
            r"A & 1 \\",
            r"\bottomrule",
            r"\end{tabular}",
            r"\end{table}",
            r"\end{document}",
        )
    )
    assert lrr.check_source(tex) == []


def test_unclosed_tabular_and_undefined_reference() -> None:
    """Ending a table while tabular is open is an unclosed environment."""
    tex = "\n".join(
        (
            r"\begin{document}",
            r"\begin{table}",
            r"\caption{Broken}",
            r"\label{tab:broken}",
            r"\begin{tabular}{|l|c|}",
            r"\hline",
            r"A & B \\",
            r"\end{table}",
            r"See Table~\ref{tab:missing}.",
            r"\end{document}",
        )
    )
    issues = lrr.check_source(tex)
    codes = {issue.code for issue in issues}
    assert "unclosed_environment" in codes
    assert "undefined_reference" in codes
    assert "vertical_rule" in codes
    assert "legacy_rule" in codes
    messages = " ".join(issue.message for issue in issues)
    assert "tabular" in messages
    assert "tab:missing" in messages


def test_comment_and_verbatim_do_not_confuse_the_scanner() -> None:
    """A commented begin is ignored, and a percent inside verbatim is literal."""
    commented = "\n".join(
        (
            r"\begin{document}",
            r"% \begin{table}",
            r"\end{document}",
        )
    )
    assert lrr.check_source(commented) == []
    verbatim = "\n".join(
        (
            r"\begin{document}",
            r"\begin{verbatim}",
            "100%",
            r"\end{verbatim}",
            r"Price is \$5.",
            r"\end{document}",
        )
    )
    assert lrr.check_source(verbatim) == []


def test_unclosed_dollar_and_label_order() -> None:
    """An open inline math delimiter is an error, and a label must follow the caption."""
    assert any(issue.code == "unclosed_math" for issue in lrr.check_source(r"\begin{document} $x"))
    early = "\n".join(
        (
            r"\begin{table}",
            r"\label{tab:early}",
            r"\caption{Late}",
            r"\end{table}",
        )
    )
    codes = {issue.code for issue in lrr.check_source(early)}
    assert "label_before_caption" in codes


def test_undefined_citation() -> None:
    """A cite key absent from the bib file is an error."""
    tex = r"\begin{document} \textcite{missing} \end{document}"
    issues = lrr.check_source(tex, {"fear2020booktabs"})
    assert any(issue.code == "undefined_citation" for issue in issues)
    assert lrr.check_source(tex.replace("missing", "fear2020booktabs"), {"fear2020booktabs"}) == []


def test_example_manifest_checks_clean() -> None:
    """The shipped example assembles and the checker accepts it."""
    manifest = json.loads((ASSETS / "manifest.example.json").read_text(encoding="utf-8"))
    tex = lrr.render_report(manifest)
    assert r"\section{Method}" in tex
    assert r"\section{Reproducibility}" in tex
    assert r"\section*{Executive summary}" in tex
    assert r"\printbibliography" in tex
    assert r"\date{}" in tex
    assert "$0.13$" in tex
    assert "$(0.04)$" in tex
    assert r"\label{eq:tstat}" in tex
    keys = lrr.bib_keys((ASSETS / "references.bib").read_text(encoding="utf-8"))
    assert "fear2020booktabs" in keys
    errors = [issue for issue in lrr.check_source(tex, keys) if issue.severity == "error"]
    assert errors == []


def test_assemble_rejects_an_absolute_figure(tmp_path: Path) -> None:
    """A figure path must stay relative to the report directory."""
    manifest = json.loads((ASSETS / "manifest.example.json").read_text(encoding="utf-8"))
    manifest["results"]["figures"][0]["path"] = "/tmp/path.pdf"
    with pytest.raises(ValueError, match="relative"):
        lrr.assemble_report(manifest, tmp_path)


def test_missing_engine_writes_instructions(tmp_path: Path) -> None:
    """With no engine on PATH the source stays and BUILD.md explains the commands."""
    tex = tmp_path / "main.tex"
    tex.write_text(
        "\\documentclass{article}\n\\begin{document}\nHi\n\\end{document}\n",
        encoding="utf-8",
    )
    result = lrr.build_document(tex, which_fn=lambda _name: None)
    assert result["built"] is False
    assert result["status"] == "instructions"
    instructions = (tmp_path / "BUILD.md").read_text(encoding="utf-8")
    assert "tectonic -X compile main.tex" in instructions
    assert "latexmk -pdf" in instructions


def test_biblatex_prefers_latexmk(tmp_path: Path) -> None:
    """A bibliography is handed to latexmk when both engines exist."""
    tex = tmp_path / "main.tex"
    tex.write_text(
        "\n".join(
            (
                r"\usepackage[backend=biber,style=authoryear]{biblatex}",
                r"\addbibresource{references.bib}",
                r"\begin{document}",
                r"\printbibliography",
                r"\end{document}",
            )
        ),
        encoding="utf-8",
    )
    seen: list[list[str]] = []

    def _which(name: str) -> str | None:
        if name in {"tectonic", "latexmk"}:
            return f"/usr/bin/{name}"
        return None

    def _run(argv: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        seen.append(list(argv))
        assert cwd == tmp_path
        return subprocess.CompletedProcess(argv, 0, "", "")

    result = lrr.build_document(tex, which_fn=_which, runner=_run)
    assert result["engine"] == "latexmk"
    assert seen[0][0] == "latexmk"
    assert "-interaction=nonstopmode" in seen[0]


def test_plain_source_prefers_tectonic(tmp_path: Path) -> None:
    """Without a bibliography, tectonic -X compile is the first choice."""
    tex = tmp_path / "note.tex"
    tex.write_text(
        "\\documentclass{article}\n\\begin{document}x\\end{document}\n",
        encoding="utf-8",
    )
    seen: list[list[str]] = []

    def _run(argv: list[str], _cwd: Path) -> subprocess.CompletedProcess[str]:
        seen.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "", "")

    result = lrr.build_document(
        tex,
        which_fn=lambda name: "/bin/" + name if name in {"tectonic", "latexmk"} else None,
        runner=_run,
    )
    assert result["engine"] == "tectonic"
    assert seen[0][:3] == ["tectonic", "-X", "compile"]


def test_cli_stats_and_help(capsys: pytest.CaptureFixture[str]) -> None:
    """The stats command prints the t statistic, and --help exits cleanly."""
    assert lrr.main(["stats", "--estimate", "0.4", "--se", "0.2"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["t"] == pytest.approx(2.0)
    with pytest.raises(SystemExit) as caught:
        lrr.main(["--help"])
    assert caught.value.code == 0


def test_cli_check_exit_code(tmp_path: Path) -> None:
    """The check command returns 1 when the source has a structural error."""
    tex = tmp_path / "bad.tex"
    tex.write_text(r"\begin{document} \ref{missing} \end{document}", encoding="utf-8")
    assert lrr.main(["check", str(tex)]) == 1
