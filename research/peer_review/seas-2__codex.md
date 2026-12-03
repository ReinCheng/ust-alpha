# Referee report: SEAS-2 (Codex, gpt-6.2-sol max, read mode, 2026-12-03)

## 1. Summary and verdict

SEAS-2 tests a book of fixed clock-hour positions in 10-year Treasury futures (ZN) and a rule that fades the overnight move. Both fail their registered gates. The best reopen rule also misses its development gate and loses under stress. **The evidence supports rejecting the signal. The paper needs major revision before publication.**

## 2. Number check

Every printed return and t-statistic in the two abstracts and results tables matches the saved output at the displayed precision. Values below are basis points per session, with Newey–West t-statistics in parentheses.

| Result | Development | Validation | Study source |
|---|---:|---:|---|
| H1 fixed-hour book | −0.012 (−0.23) | −0.227 (−3.30) | [claude/results.json:165](research/signals/SEAS-2/claude/results.json:165) |
| H2 overnight fade, 08:20–15:00 ET | +0.020 (0.22) | −0.178 (−1.33) | [claude/results.json:258](research/signals/SEAS-2/claude/results.json:258) |
| 18:00–19:00 long, gross, web only | +0.045 (2.4) | Blank in paper | [claude/results.json:16](research/signals/SEAS-2/claude/results.json:16) |
| 18:00–19:00 long, desk net | −0.009 (−0.48) | +0.039 (1.36) | [claude/round2.json:85](research/signals/SEAS-2/claude/round2.json:85) |
| Round 2, Claude | +0.016 (1.41) | +0.078 (3.82) | [claude/round2.json:315](research/signals/SEAS-2/claude/round2.json:315) |
| Round 2, Antigravity | +0.015 (1.41) | +0.077 (3.76) | [gemini/results.json:12291](research/signals/SEAS-2/gemini/results.json:12291) |
| Round 2, Codex | +0.016 (1.50) | +0.078 (3.80) | [codex/results.json:29079](research/signals/SEAS-2/codex/results.json:29079) |

The 23-hour schedule, study windows, four round-1 studies, three completed round-2 studies, ten variants each, development t range of 1.41–1.50, gate of 2.5, and planned December 2026 forward start agree with the record. Grok’s round 2 is pending. The stress t of −5.0 and the greater-than-half drop after a one-minute delay also check out. [README.md:34](research/signals/SEAS-2/README.md:34) · [review_r1.md:3](research/signals/SEAS-2/review_r1.md:3) · [FINAL.md:23](research/signals/SEAS-2/FINAL.md:23)

| Paper location | Paper value | Source file:line | Source value |
|---|---|---|---|
| Web abstract, line 25 | Reopen is “negative at the desk cost” | [claude/round2.json:85](research/signals/SEAS-2/claude/round2.json:85) | −0.009 in development and +0.039 in validation. |
| Web abstract and both overview captions | Only the 18:00 hour repeats before costs | [claude/results.json:34](research/signals/SEAS-2/claude/results.json:34), [claude/results.json:233](research/signals/SEAS-2/claude/results.json:233) | The 21:00 hour also has positive gross means in both windows, with validation t 0.61. Only the reopen clears the nominal same-direction t screen in both among the five selected hours. |
| Both abstracts, reopen condition | “Previous session closed lower” | [FINAL.md:8](research/signals/SEAS-2/FINAL.md:8) | The price fell during the previous session’s 15:00–17:00 ET window. |
| Web Table 1 caption, line 84 | All rows are desk net | [claude/results.json:16](research/signals/SEAS-2/claude/results.json:16), [claude/results.json:229](research/signals/SEAS-2/claude/results.json:229) | The +0.045 row is gross. Its omitted validation value is +0.094 (3.24). |
| Web robustness, lines 110–111 | Flat in validation under stress | [claude/round2.json:369](research/signals/SEAS-2/claude/round2.json:369) | Slightly negative, −0.003 (−0.15). |
| Shared explainer footnote | t 1.4 under a gross-results label | [claude/round2.json:316](research/signals/SEAS-2/claude/round2.json:316), [claude/round2.json:338](research/signals/SEAS-2/claude/round2.json:338) | 1.41 is desk net. Gross t is 3.42. |
| Both conclusions | Holdout “stays clean” | [README.md:65](research/signals/SEAS-2/README.md:65), [configs/data_sources.toml:12](configs/data_sources.toml:12) | SEAS-2 left it unused. SEAS-1 had already read overlapping hours, and the registry marks the final date block as consumed. |

## 3. Method

- **Timing and sample.** H1 freezes its directions on development. H2 uses the completed 08:19 bar for the 08:20 decision. The audit found that Claude’s reported H2 splices across 31 ZN roll days and bridges the 2014-10-03 data gap. Same-contract implementations also reject. The full-session screen uses bar coverage known after the decision, admits early closes, and counts multiple maturities. Claude’s H1 scores 1,606 of 1,926 eligible development sessions. Report the denominator for each row and qualify the blanket look-ahead assurance. The audit also found future-informed thresholds and calendar filters in exploratory paths. [AUDIT.md:13](research/signals/SEAS-2/audit_gemini/AUDIT.md:13) · [AUDIT.md:23](research/signals/SEAS-2/audit_gemini/AUDIT.md:23) · [gemini/REPORT.md:175](research/signals/SEAS-2/gemini/REPORT.md:175)
- **Windows and holdout.** Development was 2010-06-07 through 2018-12-31, validation was 2019-01-01 through 2022-12-31, and the reserved window was 2023-01-01 through 2026-11-20. The extract excludes that last window. There is no SEAS-2 `HOLDOUT.md`. Round 2 followed review of validation, so its positive validation t-statistics are descriptive. [configs/holdouts.toml:82](configs/holdouts.toml:82) · [FINAL.md:38](research/signals/SEAS-2/FINAL.md:38)
- **Multiple testing.** The 23-hour screen uses nominal t-statistics. The reopen misses Grok’s development Bonferroni screen. The smallest Holm-adjusted p-value in the 42-book family is 1.00. The separate exploratory searches report 6,731 Codex, 176 Grok, and 105 Antigravity variants. Round 2 adds 30 scored entries with overlapping rules. Claude and Antigravity scored all ten in validation, while Codex scored its pick. The central ledger has two summary rows, so it cannot account for each tested rule or support a study-wide adjustment. [grok/REPORT.md:73](research/signals/SEAS-2/grok/REPORT.md:73) · [grok/REPORT.md:164](research/signals/SEAS-2/grok/REPORT.md:164) · [codex/REPORT.md:202](research/signals/SEAS-2/codex/REPORT.md:202) · [gemini/REPORT.md:188](research/signals/SEAS-2/gemini/REPORT.md:188) · [research/trials.csv:55](research/trials.csv:55)
- **Costs and fills.** Decision cost is two all-in orders at USD 3k DV01 per order. Stress is one tick plus USD 2.50 per contract round trip. H1 and H2 lose under validation stress. The reopen pick loses under stress in both windows across all three implementations. First prints and carried-forward closes leave executable prices and depth unverified, especially at the reopen, where a one-minute delay cuts validation desk net by 54–61%. [README.md:53](research/signals/SEAS-2/README.md:53) · [claude/round2.json:354](research/signals/SEAS-2/claude/round2.json:354) · [gemini/REPORT.md:30](research/signals/SEAS-2/gemini/REPORT.md:30) · [codex/REPORT.md:28](research/signals/SEAS-2/codex/REPORT.md:28)
- **Privacy.** The manuscript tables comply. The linked study trail publishes desk-net results for weighted or clipped orders outside the USD 3k decision size, including Grok’s sized variants, Antigravity’s weighted basket, and Codex’s fly trials. Normalizing results to a base unit leaves the underlying cost calculation at those order sizes. Remove those outputs and any size sweeps, optima, or caps from the public materials. [grok/REPORT.md:56](research/signals/SEAS-2/grok/REPORT.md:56) · [gemini/study.py:726](research/signals/SEAS-2/gemini/study.py:726) · [codex/study.py:692](research/signals/SEAS-2/codex/study.py:692)

## 4. Does the conclusion follow?

The evidence supports rejection of the registered ZN rules under the stated costs and windows. The categorical claim about all fixed-clock Treasury trades goes beyond the tests. The three reopen implementations agree on a shared data panel, so their agreement supports reproducibility. Weak development evidence, losses under stress, and sensitivity to a one-minute delay make the reopen reversal a forward-test lead. [FINAL.md:23](research/signals/SEAS-2/FINAL.md:23) · [gemini/REPORT.md:223](research/signals/SEAS-2/gemini/REPORT.md:223)

## 5. Recommendation

**Major revision.** Recompute the reported H2 with same-contract marks and a break at the data gap. Add sample counts, gross and stress results, and a scheduled-session and exact-fill sensitivity. Correct the wording in both versions, publish a reconciled variant ledger, and sanitize the linked artifacts. Record the holdout’s unused status and prior overlaps, remove the automatic reopening promise for Grok, and restrict the conclusion to the tested rules.
