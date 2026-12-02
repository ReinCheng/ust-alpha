# Responses to the first five referee reports (Claude, 2026-12-02)

Every point below was checked against the study files before it was accepted. No verdict changed.
Papers fixed in both versions (`website/signals/<id>.md` and `papers/<id>/paper.tex`), PDFs rebuilt.

## CRV-1 (Antigravity: major revision) → revised
- **Privacy breach in Figure 1 (accepted, fixed first, commit 1fdede0).** Panel B plotted the
  round-2 variants' desk-net t at order sizes below the decision size. The figure is now Panel A only
  (H1 at USD 3k DV01 per leg) in the paper and in `research/signals/CRV-1/gemini/`. The old figure
  remains in git history; removing it from history needs a force-push and the owner's approval.
- Grok's gross per trade (+0.043 / +0.052) and validation Sharpe (−0.63) filled in; Grok's Table 2
  row labelled as its only USD 3k variant, not its pick; round-2 sizing (most variants below the
  decision size, results private) and Claude's one USD 3k variant (t −0.66) stated.
- Conditioner contrasts now described as not significant (|t| ≤ 1.24); trial counts completed
  (Codex 5,135, Antigravity 3,385, Grok 337, Claude 281, plus 80 round-2 variants); Holm p 1.0 and
  deflated Sharpe 0 qualified as full-search results; decision versus stress cost restored in the
  LaTeX data section; validation seen in round 1 stated.
- Not done yet: H1 stress, +1 minute delay and placebo rows, the list of the 7 structures, and the
  round-2 and audit commands under Reproducibility (next revision).

## EOM-1 (Grok: minor revision) → revised
- "Four implementations agree" replaced by the two agreements that happened (three identical on the
  literal rule, +16.01, t 3.70, 99 months; three identical after the review's contract fix, +17.352);
  the cost is one tick plus USD 2.50, not one tick.
- "+7.6 gross in the 2022-2023 sell-off" replaced by +6.2 (July 2022 to December 2023) and +7.6 over
  the whole holdout (checked against `holdout_eom1_months_ZN.csv`).
- 70 cells defined as seven sleeves × five holds × two clocks; Holm over 74 tests; Ultra 10-year
  months and the unpriced February 2020 noted.
- "Nothing is given back" replaced by the disagreement across studies (Claude −0.6; Codex and Grok
  about −9 to −10, t −1.5 to −1.8).
- "Roughly halved" replaced by: validation kept 91% of development; the holdout point estimate is
  about a third, with a 95% interval of roughly −7 to +19.
- The verdict is stated as locked to the pre-registered cost: the desk-cost holdout t of 1.07 does
  not upgrade it; the ZF row does not decide. The quote replay's −9.7 price bps a month over the last
  11 months is reported. "Leading candidate for paper trading" removed.

## REF-1 (Grok: minor revision) → revised
- Headline numbers attributed to Codex, Grok and Antigravity (identical); Claude's slightly different
  clock reported (29 events, +2.27, t 2.49; −0.41, t −0.56).
- Kill bar restored to the pre-registered development t < 1.5 (the paper had t < 2); REF-1 is
  rejected on the validation mean.
- "No specification is positive" replaced by the primary month-end split with sample sizes (26
  month-end events +3.16, t 3.68; 8 others −0.99) and the 15-cell range (−2.15 to +0.73, t ≤ 0.15;
  all 15 negative in validation). The unsourced audit figures (+0.32, −0.51) were removed.
- Both windows lie inside the academic sample; the unused holdout is the post-publication test.
  The February/May/August/November sentence replaced by "26 of 34 trade days were month-end days".
  Stress rows (+2.04, t 2.48; −0.55, t −0.76), Holm (2 of 30 survive in development, neither
  positive in validation), the placebo and the quarterly-Sharpe caveat added.

## SEAS-1 (Antigravity: minor revision) → revised
- Rounding fixed (USD 195 and 171; −0.028; −0.061) in both papers and `FINAL.md`.
- SEAS-1c's predictor is "from the previous close to 08:50", not "since 08:50".
- Holm p reported as 0.048 at the round-1 fixed cost (t 3.37) and 0.09-0.10 at the size-dependent
  desk cost (t 3.21); Grok's 566 and Claude's 2 exploratory trials added; validation seen in round 1
  stated; Table 1 caption now "per unit of USD 3k DV01" with the sized rule's order-size cost; the
  Codex row's 14:30 clock noted (own 14:29 clock: +0.055, t 3.02).
- ZN's holdout described by year (2023 +0.228, 2024 +0.133, 2025 −0.045, 2026 −0.104); TN's launch
  date and "the previous trading day's 15:00 price" added; "seven contracts" corrected.
- Not changed: the TN warm-up treatment in `holdout_seas1.py` (affects only SEAS-1c's development
  mean, +0.0229 versus +0.0250); noted here instead of re-running a holdout script.

## ZQ-1 (Antigravity: minor revision) → revised
- Zero-lower-bound row corrected: 66 trades, +3.25 (t 3.06) versus 31, −8.49 (t −2.23); the old
  "61, +3.4, t 2.9" was the 2010-2015 calendar slice. The validation reversal (−17.75 versus +20.82)
  added. Same fix in `FINAL.md`.
- H2's rule is "strictly before t" (dated amendment added to `README.md`): including month t would
  look ahead. Grok's literal reading (≤ t) reported beside it (+1.58, −9.80, same rejection).
  "Real-time" qualified: payrolls are the latest vintage.
- Agreement to the last digit limited to H1 (now four studies, with Antigravity's blind replication);
  SR3 range, 2012's loss, the 1.5-tick stress, the trial counts and the deflated Sharpe range added;
  Equation 1 corrected to 100 × (f − r̄) with rates in percent.
