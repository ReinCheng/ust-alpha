# Quantitative code review

**Review status** Pending manual verification.

**Scope** Record revision, entry points, input versions, and review exclusions.

**Decision contract** Record the availability clock, decision and fill clocks, universe, units,
position sign and costs.

## Verified findings

List highest-impact findings first. For each, record severity, `file:line`, reachable code path,
observed and expected behavior, effect on results or positions, and a fix with a regression test.
Record unresolved risks with the evidence needed to decide them.

## Checklist

Use `PASS`, `FAIL`, `OPEN`, or `N/A` with evidence. Record the reason for each `N/A`.

| Check | Status | Evidence or test |
| --- | --- | --- |
| Feature, fit, join and bar timing respect availability, latency and boundaries | OPEN | |
| Universe uses historical membership and retains terminal outcomes | OPEN | |
| Numeric policies cover missingness, zero denominators, precision, dtypes and time zones | OPEN | |
| Position signs, units, tick values, multipliers, fees and rolls reconcile in a hand ledger | OPEN | |
| Run reproduces from pinned inputs, code, configuration, environment and seeds | OPEN | |
| Representative inputs meet runtime and memory targets with equivalent outputs | OPEN | |

## Scanner evidence

$scan_summary

### Parsed files

$files

### Review leads

$leads

### Coverage gaps

$errors
