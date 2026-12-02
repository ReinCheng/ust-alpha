---
name: quant-code-review
description: >-
  Audit quantitative research, factor, backtest, and trading code for implementation bugs that
  change decisions, fills, positions, risk, or P&L. Use this skill whenever asked to review or
  debug such code, explain suspicious results, or check a quant PR. Run the Python AST scanner
  for file-and-line leads, trace each relevant call path, verify material findings with known-answer
  tests, and generate an evidence-backed checklist. Triggers include quant code review, look-ahead,
  future leakage, survivorship bias, as-of joins, off-by-one, NaN, float comparison, time zones,
  bps, DV01, multipliers, rolls, reproducibility, profiling, 量化代码审查, 回测审计, 前视偏差,
  未来函数, 数据泄漏, 幸存者偏差, 数值精度, 时区, 基点, 换月, 盈亏归因, 可复现性, 性能分析.
metadata:
  version: "1.0"
---

# Quantitative code review

Trace the code that actually runs from data ingestion through features, decisions, fills, positions
and P&L. A finding needs a reachable path and an example of the outcome it changes. Work within
the requested review or repair scope.

```bash
QCR=.claude/skills/quant-code-review/scripts/qcr.py  # set to this skill's script path
uv run --locked python "$QCR" --help
uv run --locked python "$QCR" scan src/strategy.py src/execution --format text
uv run --locked python "$QCR" report src/strategy.py src/execution > review.md
```

The CLI uses the Python 3.11+ standard library. Scan output is sorted by path and one-based line,
with paths relative to the working directory. `scan --format json` exposes the parsed files,
leads and errors. `report` scans the same paths and produces Markdown. Call `report` with no
paths for a blank checklist. Both commands emit output and return `2` on scan errors. A `0`
exit code indicates successful generation. Review the scope and checklist even when the scan
finds zero leads.

## Workflow

1. **Fix the scope and the contract.** Locate the changed code, normal entry point, loader, config
   and callers. Write down the decision and fill clocks, bar-label meaning, universe, price and
   risk units, sign conventions and position ownership. Record the data version and review gaps.
   Review notebook cell order and imported helpers when they affect the result.
2. **Scan, then trace.** Run `scan` on the affected Python sources and inspect parse errors.
   Trace each promising lead to the decision, fit, fill or ledger it can influence. For example,
   an offline forward label can be correct while the same shift in a feature leaks. Look at
   callers, actual config, consumed columns, sorting, group keys and segment boundaries.
3. **Prove timing and universe.** For each important stage compare its outputs up to the same
   decision cutoff with future data removed and changed. Include a release close to the cutoff,
   a revision, a tied timestamp, and a bar whose start equals the exit deadline when applicable.
   Check when training labels become available. Exercise an entrant and a delisting with their
   historical IDs and terminal outcomes. [Timing and universe](references/timing-and-universe.md)
4. **Reconcile numerics and money.** Use a small independent calculation for long, short and flat
   paths. Check price versus yield, decimal versus percent versus bp, tick and multiplier, fee
   direction, and which dated contract and position earned each price move. Include a zero
   denominator, a missing value, a precision boundary and a roll when applicable.
   [Numerics and trading](references/numerics-and-trading.md)
5. **Replay and profile.** Repeat material runs on pinned inputs with a fresh process and the
   same config and seeds. When performance is in scope, profile representative sizes and check
   keys, exposure, P&L and missingness before accepting an optimization.
   [Reproduction and performance](references/reproduction-and-performance.md)
6. **Deliver the review.** Start from the generated [report template](assets/review-report.md).
   Put verified findings first in order of impact, with `file:line`, the reachable path, what
   changes, and a smallest failing test or reconciliation. Treat evidence of future-dependent
   positions or material accounting errors as blocking. State unresolved assumptions and the
   artifact or test needed. Mark checklist rows using the evidence reviewed. When asked to fix,
   capture a regression that fails on the original path and re-run the caller and relevant suite.

## Scanner scope and related skills

- The scanner parses `.py` files and resolves visible import aliases syntactically. It skips
  symlinks during discovery, plus common VCS, environment and cache directories. Inspect wrappers,
  shadowed names, notebook cells, compiled code, data timestamps and trading specifications
  directly. Use the rule IDs to navigate the three references above.
- Reuse [quant-alpha-research](../../../.claude/skills/quant-alpha-research/SKILL.md) when available
  for causal feature tests, split design, and statistical validation. The review starts with the
  implementation and its data contracts. The references include portable checks for standalone use.
- Apply the repository invariants for local work. In the Treasury research repo, see
  [ust-alpha-research](../../../.claude/skills/ust-alpha-research/SKILL.md) and the
  [portfolio optimizer skill](../../../.claude/skills/ust-portfolio-optimizer/SKILL.md) for its
  timestamp, roll and DV01 conventions.

The tests and eval fixtures are synthetic. Run `uv run --locked pytest .claude/skills/quant-code-review/tests -q`
from the repository root. Generate eval input files with
`uv run --locked python .claude/skills/quant-code-review/evals/make_files.py`.
