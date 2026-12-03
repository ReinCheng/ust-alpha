# XA-1 and SEAS-2 peer-review recomputations

Both rejection verdicts stand. Correcting the contract joins leaves SEAS-2 H2 negative in validation.
Under a common minute-open execution rule, all four XA-1 picks lose after desk costs in validation.
Development covers 2010-06-07 through 2018-12-31 and validation covers 2019-01-01 through 2022-12-31.
Both holdouts remain unused.

P&L is yield bp per scored session, with daily Newey–West t in parentheses. Desk net uses two orders
at USD 3k DV01 per round trip. Stress uses a replacement round-trip charge of one outright tick plus
USD 2.50 per contract. The JSON also gives yield bp per trade. [Results](results.json)

## A. SEAS-2 same-contract H2, sample counts, and reopen fills

Eligible sessions pass the original ZN coverage screen. Scored sessions enter the daily mean,
including flats. Traded sessions have at least one priced round trip. The gross and desk rows of
Paper Table 1's unconditional 18:00 long use the same sample. [SEAS-2 registration](../../signals/SEAS-2/README.md)

| Paper row or recomputation | Window | Eligible | Scored | Traded | Trades | Gross | Desk net | Stress net |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 · H1 hour book | Dev | 1,926 | 1,606 | 1,606 | 8,030 | +0.2599 (+5.00) | −0.0118 (−0.23) | −0.8734 (−16.79) |
| 1 · H1 hour book | Val | 991 | 991 | 991 | 4,955 | +0.0447 (+0.65) | −0.2270 (−3.30) | −1.0761 (−15.21) |
| 1 · H2 published | Dev | 1,926 | 1,870 | 1,822 | 1,822 | +0.0730 (+0.80) | +0.0200 (+0.22) | −0.1489 (−1.64) |
| 1 · H2 published | Val | 991 | 983 | 958 | 958 | −0.1246 (−0.93) | −0.1775 (−1.33) | −0.3431 (−2.57) |
| 1 · Unconditional reopen long, gross and desk rows | Dev | 1,926 | 1,606 | 1,606 | 1,606 | +0.0451 (+2.36) | −0.0092 (−0.48) | −0.1815 (−9.48) |
| 1 · Unconditional reopen long, gross and desk rows | Val | 991 | 991 | 991 | 991 | +0.0936 (+3.24) | +0.0393 (+1.36) | −0.1306 (−4.50) |
| **H2 same contract and outage break** | **Dev** | **1,926** | **1,839** | **1,791** | **1,791** | **+0.0688 (+0.74)** | **+0.0159 (+0.17)** | **−0.1530 (−1.65)** |
| **H2 same contract and outage break** | **Val** | **991** | **969** | **944** | **944** | **−0.1287 (−0.95)** | **−0.1816 (−1.35)** | **−0.3471 (−2.58)** |
| 2 · Claude pick | Dev | 1,926 | 1,786 | 747 | 747 | +0.0384 (+3.42) | +0.0157 (+1.41) | −0.0564 (−5.01) |
| 2 · Claude pick | Val | 991 | 991 | 474 | 474 | +0.1040 (+5.03) | +0.0780 (+3.82) | −0.0030 (−0.15) |
| 2 · Antigravity pick | Dev | 1,926 | 1,926 | 773 | 773 | +0.0367 (+3.44) | +0.0149 (+1.41) | −0.0543 (−5.08) |
| 2 · Antigravity pick | Val | 991 | 991 | 477 | 477 | +0.1033 (+4.98) | +0.0771 (+3.76) | −0.0044 (−0.22) |
| 2 · Codex pick | Dev | 1,926 | 1,926 | 741 | 741 | +0.0368 | +0.0159 (+1.50) | −0.0505 (−4.73) |
| 2 · Codex pick | Val | 991 | 991 | 466 | 466 | +0.1035 | +0.0780 (+3.80) | −0.0017 (−0.09) |
| Claude pick, first prints | Dev | 1,926 | 1,926 | 887 | 887 | +0.0413 (+3.66) | +0.0163 (+1.45) | −0.0636 (−5.65) |
| Claude pick, first prints | Val | 991 | 991 | 474 | 474 | +0.1040 (+5.01) | +0.0780 (+3.81) | −0.0030 (−0.15) |
| First prints, full-schedule proxy | Dev | 1,596 | 1,596 | 742 | 742 | +0.0444 (+3.59) | +0.0191 (+1.55) | −0.0611 (−4.94) |
| First prints, full-schedule proxy | Val | 991 | 991 | 474 | 474 | +0.1040 (+5.01) | +0.0780 (+3.81) | −0.0030 (−0.15) |

H2 retains Claude's previous eligible session, 08:20 entry, and 15:00 exit conventions. The
previous 15:00 mark, completed close through 08:19, and today's fills must belong to the held ZN
contract. The original used 31 cross-roll trades in development and 14 in validation. It also
reported 1,870 and 983 as trades because it counted flat sessions. The 2014-10-03 vendor outage
now breaks the predecessor link explicitly. The original four-day limit already excluded the
2014-10-02 to 2014-10-07 eligible-session pair, so the gap guard removes zero additional
scores on this extract. [Original implementation](../../signals/SEAS-2/claude/study.py)
· [Audit](../../signals/SEAS-2/audit_gemini/AUDIT.md)
· [Data quality flag](../../../configs/data_quality.csv)

The conditional reopen replay keeps Claude's previous-eligible-session 15:00–17:00 down rule.
The entry takes the first trade-bar open at or after 18:00 and before 19:00. The exit takes the
first trade-bar open at or after 19:00 within that session. The bars identify the first trade's
price at minute resolution. The rule enters after 18:00 on 140 development dates and exits after
19:00 on 165 development and 42 validation dates. The schedule sensitivity starts with the 18:00
reopen era on 2011-10-03 and uses observed coverage through at least 16:50 to screen for early
closes. The extracts lack an independent historical holiday and early-close schedule, so that
screen is an observed proxy. [Reopen rule](../../signals/SEAS-2/claude/round2.py)
· [Coverage audit](../../signals/SEAS-2/gemini/REPORT.md)

## B. XA-1 under a common clock

At clock (k), the signal uses closes through the bar ending at (k). It fits beta on the
non-overlapping clocks of the previous 20 sessions and scales gaps using their previous
20-session history. The scheduled-FOMC blackout covers 13:59–14:30 ET inclusive in the fit clocks,
decisions, and new entries. The common replay enters at (k+1)'s open and exits (h) minutes
after entry. Existing positions can exit at their scheduled clock during the blackout. The last
possible exit is the 15:00 open. One position can be open per rule. Every row uses 2,142 development
or 1,001 validation sessions. [XA-1 registration](../../signals/XA-1/README.md)
· [FOMC calendar](../../../configs/calendars/fomc_events.csv)

| Rule | Window | Trades | Gross | Desk net | Stress net |
|---|---|---:|---:|---:|---:|
| H1 · ES→ZN, L5, h5, cut 2 | Dev | 17,118 | +0.0646 (+1.80) | −0.3697 (−9.59) | −1.7538 (−28.55) |
| H1 · ES→ZN, L5, h5, cut 2 | Val | 8,736 | −0.0163 (−0.29) | −0.4906 (−8.19) | −1.9685 (−19.57) |
| Claude V07 · GC→ZF, L15, h15, cut 3 | Dev | 2,031 | +0.0944 (+4.10) | +0.0568 (+2.47) | −0.1050 (−4.37) |
| Claude V07 · GC→ZF, L15, h15, cut 3 | Val | 1,113 | −0.0192 (−0.41) | −0.0633 (−1.31) | −0.2530 (−4.52) |
| Antigravity R2-03 · 6J→ZF, L15, h15, cut 4 | Dev | 1,257 | +0.0524 (+3.11) | +0.0291 (+1.74) | −0.0706 (−3.69) |
| Antigravity R2-03 · 6J→ZF, L15, h15, cut 4 | Val | 419 | −0.0248 (−0.77) | −0.0414 (−1.26) | −0.1136 (−3.19) |
| Codex · GC→ZF, L15, h15, cut 4 | Dev | 789 | +0.0508 (+3.02) | +0.0362 (+2.17) | −0.0265 (−1.59) |
| Codex · GC→ZF, L15, h15, cut 4 | Val | 421 | −0.0354 (−1.12) | −0.0521 (−1.61) | −0.1239 (−3.48) |
| Grok R17 · GC→ZF, L15, h15, cut 4 | Dev | 789 | +0.0508 (+3.02) | +0.0362 (+2.17) | −0.0265 (−1.59) |
| Grok R17 · GC→ZF, L15, h15, cut 4 | Val | 421 | −0.0354 (−1.12) | −0.0521 (−1.61) | −0.1239 (−3.48) |
| Claude's published H1 clock and trades | Dev | 16,252 | +0.1947 (+5.50) | −0.2176 (−5.87) | **−1.5321 (−26.30)** |
| Claude's published H1 clock and trades | Val | 8,535 | +0.0904 (+1.42) | −0.3729 (−5.63) | **−1.8160 (−17.64)** |

A missing next-minute open cancels the entry. A missing h-minute exit open leaves inventory
occupied through the next open and the trip has no exact-timing P&L. For H1 this affected 10
development and 5 validation trips. All these inventory exits resolved by 15:00. Exact-fill
counts and misses for each rule are in the JSON. Codex and Grok coincide under the shared
conventions. Claude's original fills reproduce the paper's gross and desk rows and supply the
stress row for that same sample. [Round 2 specifications](../../signals/XA-1/FINAL.md)
· [Published H1 code](../../signals/XA-1/claude/study.py)

## C. Reconciled development search

The two ledgers use one row per worker rule and scored window. The rule ID is worker-qualified.
`n` is the saved observation count, generally scored sessions. It is blank when the source omits
the denominator. Development t is blank on validation rows, on no-score trials, and where the
source withholds or omits the statistic. Across workers, independently executed implementations
count as separate trials. Within a worker, repeated summaries of the same evaluation count once.
The Round 2 grids contain 78 scored declarations for XA-1 and 30 for SEAS-2, with further
diagnostic rows in both ledgers. [XA-1 ledger](trial_ledger_xa1.csv)
· [SEAS-2 ledger](trial_ledger_seas2.csv)

| Family | Dev trials R1 / R2 | With a dev p | Strategy trials / with Sharpe | Best saved strategy by development desk t | n | NW t | Raw p | Holm p | Deflated Sharpe probability |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| XA-1 | 16,298 / 88 | 5,494 | 16,314 / 5,422 | Antigravity R1, 6J→ZF lead fade, 08:35–15:00 | 2,142 | 3.2832 | 0.0005131 | 1.0000 | 9.18 × 10⁻²⁰⁸ |
| SEAS-2 | 7,376 / 36 | 6,313 | 7,210 / 6,112 | Antigravity R1, ZB 360-minute buckets, 30-minute offset | 1,926 | 4.9117 | 0.0000004514 | 0.00335 | 2.19 × 10⁻⁷⁴ |
| Pooled | 23,674 / 124 | 11,807 | 23,524 / 11,534 | Same SEAS-2 ZB rule | 1,926 | 4.9117 | 0.0000004514 | 0.01074 | 8.69 × 10⁻¹⁸¹ |

Holm uses one-sided daily-profit tests and two-sided contrasts and hour-direction screens.
Reported counts reserve 10,549 XA-1 slots without a recoverable rule-level score, including
8,940 preliminary probes and 36 entries absent from Grok's saved grid. A further 295 XA-1 and
67 SEAS-2 development entries have withheld scores. The unavailable p-values enter Holm as 1.
The winning cells are maxima among the visible searched strategies. Deflated Sharpe uses the
documented strategy count, the cross-trial dispersion of the available daily Sharpes, and the
winners' skewness and Pearson kurtosis from replayed daily P&L. Sharpe and t reconcile to the
published development summaries. The missing scores and dependence across variants limit
interpretation of the deflated probabilities. The ZB rule also picks bucket signs on the same
development sample, so its nominal development p omits the within-rule selection step.
[XA-1 exploratory accounting](../../signals/XA-1/gemini/REPORT.md)
· [SEAS-2 exploratory results](../../signals/SEAS-2/gemini/results.json)
· [Statistical implementation](../../../.claude/skills/quant-alpha-research/scripts/qar.py)

## Changes for the papers

- **WP11, SEAS-2.** Replace the H2 row and update its note to 31 development and 14 validation
  roll-crossing trades. Describe the vendor gap as an explicit break and record that the
  original four-day rule already excluded the boundary pair. Add the Table 1 and Table 2
  denominators and the reopen sensitivity. Under first-print fills, development desk t is 1.45
  against the 2.5 gate, and both stress means are negative. The separate ZB exploratory cell's
  validation desk net is +0.032 bp/session (t 0.60). Its nominal development Holm result and
  negligible deflated Sharpe belong with the exploratory search. Keep the rejection.
  [Working paper](../../../papers/seas-2/paper.tex)
- **WP10, XA-1.** Add the common-clock comparison and the stress row on the published H1 trades.
  Under the common clock, the three distinct Round 2 rules each have negative gross and desk-net
  validation P&L. The best saved development search cell has Holm p 1.00 and validation desk net
  of −0.181 bp/session (t −1.51). Keep the rejection.
  [Working paper](../../../papers/xa-1/paper.tex)

To regenerate the JSON and both CSVs, set `USTALPHA_DATA_DIR` to the local data root containing
`studies/seas2`, `studies/xa1`, and `review/desk1/desk_cost.toml` if it differs from the checkout's
`data/`. Run from the repository root.

```bash
uv run --locked python research/peer_review/recompute/ledger.py
```
