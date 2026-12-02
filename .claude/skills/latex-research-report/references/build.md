# Check and build

## What the checker scans

`check` is not a TeX run. It does not expand macros and it does not require a `.tex`
installation. Comments are blanked first only outside verbatim-like environments
(`verbatim`, `verbatim*`, `lstlisting`, `minted`, `Verbatim`, `Verbatim*`). A `%` inside
those environments does not start a comment. A `%` is a comment when the number of
backslashes immediately before it is even, so `\%` is not a comment and `\\%` is.

| code | severity | meaning |
|---|---|---|
| `unclosed_environment` | error | `\begin` left open, including an inner one closed by an outer `\end` |
| `extra_end` | error | `\end` with nothing open |
| `mismatched_environment` | error | `\end` does not match the innermost `\begin` |
| `unclosed_math` | error | `$`, `$$`, `\(\)`, or `\[\]` left open or closed too early |
| `undefined_reference` | error | `\ref`, `\eqref`, `\pageref`, `\autoref`, `\nameref`, `\vref`, `\cref`, and the capital forms, whose key was never `\label`ed |
| `undefined_citation` | error | a citation key absent from the `.bib` passed to `--bib` |
| `duplicate_label` | warn | the same `\label` twice |
| `label_before_caption` | warn | in a `table` or `figure`, `\label` precedes `\caption` |
| `label_without_caption` | warn | a float has a `\label` and no `\caption` |
| `vertical_rule` | warn | a vertical bar in a tabular preamble |
| `legacy_rule` | warn | `\hline` or `\cline` |
| `double_rule` | warn | two rule commands in a row |
| `absolute_graphics` | warn | `\includegraphics` path is absolute or contains `..` |

The command prints JSON with `errors`, `warnings`, and `issues`. It exits 1 when `errors`
is not zero. A warning does not by itself fail the command. Fix errors before building.
Fix the booktabs warnings unless you are quoting someone else's source as an example of
what not to ship.

## Which engine

The choice is in `build_document`. For a source that contains biblatex, `\addbibresource`,
or `\printbibliography`, the order is latexmk, then tectonic. latexmk is first because
the CTAN page describes it as the tool that runs the sequence of commands a document
needs, including the bibliography program. The command is:

```text
latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error FILE
```

For any other source the order is tectonic, latexmk, then pdflatex. Tectonic's V2 page
documents:

```text
tectonic -X compile --keep-logs FILE
```

That page's example is `tectonic -X compile myfile.tex`. `--keep-logs` is a documented
flag. The V2 interface page says that a `tectonic-biber` binary on `PATH` is preferred
to `biber` when biblatex is used. This skill does not install that binary. `pdflatex` is
never selected for a biblatex source, including when `--engine pdflatex` is explicit. In
that case the command writes instructions instead of running pdflatex.

When nothing suitable is on `PATH`, or the requested engine is missing, `BUILD.md` is
written next to the `.tex` file. `built` is false and the process exits 0. A timeout or
an engine non-zero status does not delete the source. Only a non-zero engine status makes
`build` exit 1. The working directory of the engine is the directory that contains the
`.tex` file. The default timeout is 180 seconds.
