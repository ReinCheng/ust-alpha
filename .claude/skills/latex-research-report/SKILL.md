---
name: latex-research-report
description: >-
  Write professional quantitative research reports in LaTeX: a template with
  title, abstract, executive summary, data, method and equations, booktabs
  results tables and figures, robustness, limitations, and a reproducibility
  appendix. Turn JSON or CSV into booktabs tables, format t statistics, Sharpe
  ratios, and confidence intervals, attach a biblatex bibliography, check
  balanced environments and undefined references, and compile with tectonic or
  latexmk when installed. Otherwise leave a ready .tex file and build
  instructions. Use it when someone wants a LaTeX paper, research note, results
  table, significance stars, bibliography, or study PDF, even without saying
  skill. Triggers: LaTeX, booktabs, siunitx, biblatex, t-stat, Sharpe,
  confidence interval, research report, 研究报告, 论文, 表格, 夏普, 置信区间, t值,
  参考文献.
license: Apache-2.0
compatibility: Python 3.11+ with numpy, pandas, and scipy. A TeX engine is optional.
metadata:
  version: "1.0"
---

# LaTeX research report

This skill typesets a quantitative study. It does not decide whether a result is real.
That judgment stays in `quant-alpha-research`. Put measured numbers in JSON or CSV, render
them with the script below, and keep every formula in one place: the functions in
`scripts/lrr.py`.

```bash
Q=<this skill's directory>/scripts
python $Q/lrr.py --help
python $Q/lrr.py table windows.csv --spec columns.json --digits 2 --out table.tex
python $Q/lrr.py stats --estimate 0.4 --se 0.2 --level 0.95
python $Q/lrr.py stats --returns returns.csv --column r --periods-per-year 1 --out sharpe.json
python $Q/lrr.py assemble manifest.json --out report/     # report/main.tex
python $Q/lrr.py check report/main.tex --bib references.bib
python $Q/lrr.py build report/main.tex                     # or BUILD.md
```

A filled example is `assets/manifest.example.json`. The example bibliography is
`assets/references.bib`. Copy the manifest and replace the prose. Do not invent citation
keys.

## Workflow

### 1. Frame the report before formatting numbers
The manifest needs `title`, `abstract`, `executive_summary`, `data`, `method`, `results`,
`robustness`, `limitations`, and `reproducibility`. Optional fields are `author`, `date`,
and `bibliography`. An empty date becomes `\date{}`, so the engine does not insert today.

Section order is fixed: title, abstract, an unnumbered executive summary, Data, Method,
Results, Robustness, Limitations, then an appendix whose first section is Reproducibility.
`\printbibliography` is added only when `bibliography` is set.

`executive_summary` is a string, a list of strings, or `{"items": [...]}`. `data`,
`robustness`, and `limitations` are a string or `{"body", "items"}`. `method` may add
`equations`, each `{"label", "body"}`. `results` is `{"body", "tables", "figures"}`.
`reproducibility` may add `packages`, a list of package names.

### 2. Keep prose and data on different sides of the escape
Title, author, date, table cells, plain captions, plain headers, notes, and package names
are escaped. Section bodies, summary items, equation bodies, `caption_tex`, and
`header_tex` are inserted as LaTeX. A raw `%` starts a comment. Write `\%` in prose you
type yourself. The table generator escapes `%` that arrives in a data cell.

### 3. Render tables from the rows
`table` reads CSV, a JSON list of rows, or a JSON object with `rows` plus metadata.
`--spec` overlays caption, label, columns, notes, groups, and `row_layout`.

Each column has `key`, `header`, and `kind` (`text` or `number`). Optional: `digits`,
`header_tex`, `p_value` (the name of the column that holds the p-value), and `se_key`.
`row_layout` is `estimate` (an `S` column) or `estimate_se` (the estimate, then a second
row `$(se)$`). A spanning header is `{"title", "start", "end"}` or `title_tex` for raw
LaTeX. Groups may not overlap.

Rules for rules, digits, notes, and figures: `references/tables-and-figures.md`.

### 4. Report t statistics, intervals, and Sharpe ratios from the script
Do not retype a standard error or a star by hand. `stats` prints JSON.

`stats --estimate --se` returns the t statistic `estimate / se`, a two-sided p-value, an
equal-tailed interval, and stars. `--df` selects a Student-t reference. The default is
normal. `se` must be positive.

`stats --returns` summarizes one column. The definitions, the iid Sharpe standard error,
and what this skill refuses to annualize: `references/notation.md`.

### 5. Place figures after the tables
Each figure is `{"label", "path", "caption"}`. `caption_tex` is raw. `width` defaults to
`0.85\textwidth`. The path is relative to the report directory: no absolute path, no
`..`, no spaces. The file does not have to exist when you assemble. The float is
`\includegraphics`, then `\caption`, then `\label`. The caption's first sentence is the
takeaway. Axis titles carry the same units as the matching column headers.

### 6. Attach a bibliography you already have
`bibliography` is a file name ending in `.bib` in the report directory, not a path.
The assembler then loads `csquotes` and biblatex with `backend=biber` and
`style=authoryear`, and prints the bibliography. Cite only keys that exist in that file.
Details: `references/bibliography.md`.

### 7. Check the source before you trust the PDF
`check` does not run TeX. It blanks comments and verbatim interiors, then reports
unbalanced environments, unclosed math, undefined references, citations missing from
`--bib`, vertical rules, `\hline` / `\cline`, double rules, a `\label` before its
`\caption`, and an absolute `\includegraphics` path. Exit status is 1 when any issue has
severity `error`. Warnings stay in the JSON. Codes: `references/build.md`.

### 8. Build, or leave instructions
`build` prefers `tectonic -X compile --keep-logs` for a source with no bibliography, and
`latexmk -pdf` when the source uses biblatex, because latexmk runs biber. `pdflatex` is
used only for a source that does not need a bibliography program, and only when the two
preferred engines are absent. `--engine` may be `auto`, `tectonic`, `latexmk`, or
`pdflatex`. If no suitable engine is on `PATH`, the command writes `BUILD.md` beside the
`.tex` file and exits 0. An engine that returns non-zero exits 1.

## What to hand a reader
The PDF or `main.tex`, the manifest, the results file, and the checker JSON. Say which
engine ran, or that `BUILD.md` was written because none was installed. A typeset table is
not evidence. If the study still needs a verdict, use `quant-alpha-research`.

## References (load when needed)
- `references/tables-and-figures.md`: booktabs, digits, stars, figures.
- `references/notation.md`: t, interval, Sharpe, what is not annualized.
- `references/bibliography.md`: biblatex and the `.bib` file name.
- `references/build.md`: the checker codes and the engine choice.
- `references/sources.md`: the pages this skill was written from.
