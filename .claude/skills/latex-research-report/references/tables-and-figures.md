# Tables and figures

Fear, *Publication quality tables in LaTeX*, printed 14 January 2020, file version
1.61803398 (revised 2020/01/12). The PDF is listed in `sources.md`. Section 2 gives two
simple guidelines and three further guidelines. The generator and the checker follow them.

1. Never, ever use vertical rules.
2. Never use double rules.
3. Put the units in the column heading, not in the body of the table.
4. Always precede a decimal point by a digit: `0.1`, not `.1`.
5. Do not use ditto signs. Repeat the value. The generator repeats equal text cells.

A formal table uses `\toprule`, one header row, `\midrule`, the body, and `\bottomrule`.
A spanning header uses `\cmidrule(lr){a-b}`, which is Fear's trimmed `\cmidrule`. Do not
write `\hline` or `\cline`. The checker warns on a vertical bar in a `tabular`,
`tabular*`, `tabularx`, or `longtable` preamble, and on `\hline`, `\cline`, and a
doubled rule.

## Digits and missing cells

`format_fixed` uses Python's half-even format. At two decimal places, 0.125 prints
`0.12` and 0.135 prints `0.14`. A negative value that rounds to zero drops the minus, so
`-0.001` at two places is `0.00`. A non-finite or missing number in an `S` column is
`{--}`.

## Two layouts

`estimate` uses an siunitx `S` column. siunitx (Joseph Wright) is the package that aligns
numbers in tables. The column's `table-format` is the sign, the integer width, and the
decimal places of the values actually printed. `group-digits=false` is set in the
preamble. A non-numeric header is braced so `S` does not try to align it.

Stars are not a second definition. The cuts live in `STAR_CUTS` in `scripts/lrr.py`. A
p-value equal to a cut does not take that cut's mark. The mark is attached as
`\sym{...}`, and the preamble defines `\sym`. When any star is used, the `S` column sets
`table-align-text-post=false`, and the table note prints the cuts. `threeparttable` is
loaded only when the table has notes.

`estimate_se` does not use an `S` column. The estimate is right-aligned math, and the
next row is `$(0.04)$` at the column's digits. Use this layout when the standard error
must be visible as a number. Stars are optional through the same `p_value` column.

The caption is set before `\label`, inside the float. Notes, when present, sit in
`tablenotes` after the tabular and inside `threeparttable`.

## Figures

PDF or EPS is the preferred figure file. The assembler does not check that the file
exists and does not convert formats. It rejects an absolute path, a `..` part, and
whitespace in the path. The default width is `0.85\textwidth`. A width may not contain
`{`, `}`, a newline, or `%`.

The caption's first sentence states the takeaway. Units on the axes match the units in
the column headings of the table that the figure illustrates.
