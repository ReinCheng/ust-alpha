#!/usr/bin/env python3
"""Write the eval inputs. Deterministic. The files/ directories are not committed."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
N_OBS = 60
MEAN = 0.01
SCALE = 0.02
DIGITS = 2


def main() -> int:
    """Write one files/ directory for each eval case."""
    _results_table()
    _broken_source()
    _sharpe_series()
    print("eval files written")
    return 0


def _results_table() -> None:
    """Write the two-window CSV and the column spec."""
    folder = HERE / "results-to-table" / "files"
    folder.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(
        [
            {"window": "development", "mean": 0.126, "se": 0.041, "p": 0.009},
            {"window": "validation", "mean": -0.024, "se": 0.051, "p": 0.64},
        ]
    )
    frame.to_csv(folder / "windows.csv", index=False)
    spec = {
        "caption": "Window means",
        "label": "tab:windows",
        "columns": [
            {"key": "window", "header": "Window", "kind": "text"},
            {
                "key": "mean",
                "header": "Mean",
                "kind": "number",
                "digits": DIGITS,
                "p_value": "p",
            },
            {"key": "se", "header": "Standard error", "kind": "number", "digits": DIGITS},
        ],
    }
    (folder / "columns.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")


def _broken_source() -> None:
    """Write a table that is unclosed, barred, and points at a missing label."""
    folder = HERE / "broken-source-audit" / "files"
    folder.mkdir(parents=True, exist_ok=True)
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
            "",
        )
    )
    (folder / "broken.tex").write_text(tex, encoding="utf-8")


def _sharpe_series() -> None:
    """Write 60 returns with sample mean 0.01 and sample standard deviation 0.02."""
    folder = HERE / "sharpe-interval" / "files"
    folder.mkdir(parents=True, exist_ok=True)
    draw = np.random.default_rng(0).standard_normal(N_OBS)
    centered = draw - float(draw.mean())
    scaled = centered / float(centered.std(ddof=1))
    returns = MEAN + SCALE * scaled
    lines = ["r", *[f"{value:.17g}" for value in returns]]
    (folder / "returns.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
