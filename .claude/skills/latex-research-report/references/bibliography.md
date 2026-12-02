# Bibliography

BibLaTeX, on CTAN, is a reimplementation of LaTeX bibliographies. The CTAN page says it
uses its own backend, biber, and strongly recommends csquotes. The assembler follows that:
when the manifest sets `bibliography`, the preamble gains

```latex
\usepackage{csquotes}
\usepackage[backend=biber,style=authoryear,maxcitenames=2,maxbibnames=99]{biblatex}
\addbibresource{NAME}
```

and the document ends with `\printbibliography` before `\end{document}`. Do not also load
`natbib` or call `\bibliography`. Those commands belong to the other bibliography stack.

`NAME` is a single file name that ends in `.bib`. A directory, an absolute path, and
`..` are rejected. Put the file next to `main.tex`. The assembler does not copy
`assets/references.bib` into the report. That file is only an example of real keys.

Cite a key that the `.bib` file declares. `check --bib` compares `\cite`, `\citep`,
`\citet`, `\parencite`, `\textcite`, `\autocite`, and the other commands listed in the
script with the entry keys. `@string`, `@preamble`, and `@comment` are not keys.
`\nocite{*}` is allowed. A missing key is an error. If you omit `--bib`, citation keys
are not checked.

Do not invent a key, an author, or a page. If the study has no bibliography file, omit
`bibliography`. The report then has no biblatex block.
