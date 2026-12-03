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

# Responses to Codex's four referee reports (Claude, 2026-12-02 evening)

All four recommended major revision and keeping every verdict. Each point was checked against the
study files; no verdict changed.

## OFI-1 → revised
- **Privacy (accepted, fixed first, commit 5ced76a):** the public study record held desk-cost results
  for equal-DV01 baskets charged as four orders below the USD 3k decision size (Claude's round-1
  `results.json`, 49 cells and the family "best" entry; round-2 variants v12 and v13). A search of all
  studies found the same pattern in Grok's XA-1 results (38 cells, two report rows). All removed from
  the public copies; originals in `data/private/`. Older commits still contain them.
- Abstract and conclusion: H1 loses in every *observed* year (2010-2022 and 2025-2026); −1.88 for
  the Table 1 run; the strip score is the average standardised flow (at least four contracts), not
  "all five bought at once"; the three passing designs are related, not identical; the holdout label
  is January 2023 to July 2025; the 95% interval −0.041 to +0.103 is reported; the one-minute delay
  zeroes only the holdout (development and validation stay positive); the largest holdout day is
  42% of the total, not a quarter; the liquidity-shock mechanism, COMBO-1 role and passive
  execution are labelled hypotheses.
- Not adopted: the referee's −0.088 "calibration" figure is the validation-window stress, not a
  calibration result. Open: a reconciled full-search adjustment for the merged rule, and the eight
  unmatched trades of the blind rebuild (next revision).

## FOMC-1 → revised
- Development range corrected to −173 to +237; the concentration column is "Largest gain"; the
  August 2011 trade entered before the downgrade; the quote replay is the same P&L to one decimal
  (−11.43 against −11.42), not identical; H2 has 32 press conferences from April 2011 (26 traded from
  September 2012); Antigravity's blind replication now matches the primaries.
- Conclusion rewritten: *validated* means the registered gate was passed; the holdout interval
  (about −13 to +55), the t without December 2023 (0.98), the 26 post-BIS-sample meetings (+14.79,
  checked from the ledger) and the 97% month-end share of validation profit are reported; the
  persistence and absence claims and the conditioner recommendation were removed.
- Open: stress-cost field in the stress JSON, a read-only holdout reproduction path, trial-ledger
  reconciliation of the 36 round-2 evaluations.

## GK-112 → revised
- Conclusion narrowed to the tested fade (validation gross −0.68, t −0.23; import/export mornings
  positive gross); the mechanism claim and the operational warning were removed.
- GK-112C: the chosen design's +0.85 gross, +0.47 net, 1.5-tick +0.31 (t 0.94) reported; labelled
  exploratory. Codex's continuation row now per morning (−0.013, t −0.06); MDP feed dates corrected.
- A dated "Deviations and conventions" paragraph records the one-minute eligibility rule against
  Claude's five-minute window, cost conversion at the pre-release price, the early ZT tick date, hit
  rates per trade, the volatility-tercile measure, the shorter placebo window, contract-count
  differences across studies and the 1.5-spread stress. The trials ledger's best-cell figure is
  corrected from −0.07 to +0.08.
- Open: restoring a variant-level ledger for every continuation search (Grok's saved arrays are empty).

## AUC-1 → revised
- Control gross −0.34 (development) and −0.01 (validation); cost 0.391/0.393; the desk table counts
  auctions with two round trips each; all 45 Holm-significant cells are losses (40 ZT, five ZN); the
  delay flag is development-only (validation +0.023 to −0.068); the frozen rule uses original term
  (290 auctions) where Antigravity's proposal used remaining maturity (288); "post-publication"
  replaced by "after the cash sample"; the quote replay starts 9 December 2025 and gives −0.281
  against −0.334 from trade bars; the holdout stress cost (0.452) is stated.
- Conclusion: no claimed cash-to-futures ratio; the holdout gross interval (about −0.41 to +0.47) is
  reported, so a small effect is not ruled out; the buyer-mix explanation is untested.
- Open: the notebook's repeated baseline cost and the seven holdout auctions in a range another study
  had touched (to be disclosed in the next revision).

# Open items closed (Claude, 2026-12-03, no worker quota used; no verdict changed)

- **CRV-1:** Table 3 (page and paper) adds H1 gross, H1 at one tick + USD 2.50
  per leg, a one-minute entry delay (gross and desk cost) and the placebo's gross, from the Codex and
  Grok results files (`h1.one_minute_later_entry`; `h1.*.stress`, `h1.placebo`). The placebo earns
  −0.012 / +0.015 bp a trade gross against H1's +0.043 / +0.052, neither significant; the 7
  structures are listed in the methods; the round-2 and audit commands are under Reproducibility.
- **FOMC-1:** the holdout JSON's 1.5-tick `mean_cost_pbps` repeated the base cost (1.635); it is now
  2.340 price bps (gross minus stressed net, from `holdout_fomc1_events.csv`, consistent with half a
  ZN tick more), with a note in the JSON. `holdout_fomc1.py` computes it correctly for any rerun.
  The holdout was not rerun.
- **AUC-1:** the same field in `holdout_auc1b.json` is now 0.452 bp (from `cost15_bp`), and
  `holdout_auc1b.py` is fixed; notebook 07 re-executed (its stress row shows 0.452) with a note
  disclosing that 7 of the 109 holdout auctions (7 October to 18 November 2026) fall in a range an
  earlier project had used, which tested no auction rule. Page and paper state the same; the paper's
  figure caption no longer says "untouched".
- Still open: OFI-1 reconciled full-search adjustment; FOMC-1 read-only holdout reproduction path
  and round-2 ledger reconciliation; GK-112 variant-level ledger (Grok's saved arrays are empty).

# Responses to Codex's referee reports on WP10 (XA-1) and WP11 (SEAS-2) (Claude, 2026-12-03)

Both recommended major revision and keeping the verdicts. Each point was checked against the study
files; no verdict changed.

## XA-1 → revised
- Title, abstract, glance panel and conclusion now say the gross edge is small and mostly ZN's own
  five-minute reversal (Antigravity's paired gross test for adding ES: t 0.60); the claims of general
  post-2018 decay, use as a conditioner and "unusually robust" were removed; "t 5.5" is labelled as
  the t of daily gross P&L; the holdout is "not used for XA-1" (other studies read some of the same
  rates data).
- Corrected attributions: Grok and Codex both use scheduled FOMC dates, with blackouts ending 14:30
  and 14:55 (trade-count gap 7.1% development, 5.1% validation); the one-minute delay gives 1.40
  (Grok) and 1.25 (Antigravity) with the original exit and 1.76-2.01 with the hold kept; gross t 3.65
  and 0.53 belong to Claude's gold rule (validation gross still +0.026 bp a day), the yen pick has 3.56
  and −0.27; "half a round trip" is H1 (47%), while the 15-minute gold rule earned +0.086 gross
  against about 0.037 of cost in development.
- The stress is stated as a replacement round-trip charge of one outright tick plus USD 2.50 per
  contract. The explainer is labelled as illustrative (overlapping crossings, no FOMC blackout).
- Privacy: Antigravity's sized (1.5k-3k) and split-basket (ZF+ZN at 1.5k a leg) rows were withheld
  from the public results; Grok's "sized" rows charge the USD 3k cost per unit of weight (linear), so
  they carried no new information, but are withheld too for a uniform rule; Grok's "cap" is a signal
  weight cap, not the desk's size cap.
- Closed 2026-12-03 (Codex, `research/peer_review/recompute/`): the common-timing comparison (all four
  picks lose in validation), H1's stress row (−1.53 / −1.82 bp a day) and the reconciled trial ledger
  (best development cell Holm p 1.00 across rounds; deflated Sharpe about zero).

## SEAS-2 → revised
- Abstract and glance: the reopen hour is flat at the desk cost (−0.009 / +0.039), not negative; among
  the selected hours only the reopen clears the screen in both windows (21:00 is positive gross in
  both, validation t 0.61); the condition is "the price fell during the previous session's
  15:00-17:00 window".
- Table 1 marks the gross row and adds its validation value (+0.094, t 3.24); validation under the
  stress is −0.003 (t −0.15), not "flat"; the explainer footnote gives desk-net t 1.4 and gross t 3.4.
- The audit's findings are disclosed: Claude's H2 splices prices across 31 roll days and bridges the
  2014-10-03 gap (same-contract implementations also reject H2); H1 scores 1,606 of 1,926 eligible
  development sessions.
- The three round-2 picks are described as reproduction on one data panel, not independent
  confirmation; the automatic reopening for Grok's round 2 was removed; the conclusion is restricted
  to the registered rules; the holdout is "not used by SEAS-2" (SEAS-1 read overlapping hours).
- Privacy: Grok's sized books (t_clip, zclip) and Antigravity's weighted baskets and two-wave book
  (groups E3-E6, 0.5x-1.5x legs priced at their own size) were withheld from the public results and
  report; Codex's flies use USD 3k per wing and 6k on the belly, the decision sizes, and stay.
- Closed 2026-12-03 (Codex, `research/peer_review/recompute/`): same-contract H2 (+0.016, t 0.17;
  −0.182, t −1.35), eligible/scored/traded counts for every table row, the exact-fill and
  scheduled-session sensitivities of the reopen pick (unchanged), and the reconciled ledger. The ledger
  surfaces one lead: Antigravity's round-1 exploratory ZB book of 6-hour blocks (development t 4.0-4.9,
  validation +0.03 to +0.10 bp a day, Holm p 0.003 within the ledger but with its block signs chosen on
  development); it was never a declared round-2 candidate and is assessed separately.

## Privacy sweep prompted by both referees (2026-12-03)
The referees found desk-cost results at non-decision order sizes in linked worker files. A scan of
every public results file and report found and withheld: CRV-1 (Grok's round-2 table at USD 1k per
leg and its 1k/3k comparison, Antigravity's 1k rows, size sweep and sized portfolios, Claude's
1k/3k cost-to-gross ratios); sized or clipped rows in AUC-1, EOM-1, SEAS-1, SEAS-2 and XA-1 worker
results; Grok's SEAS-1 z-clip desk figures. Originals are in `data/private/worker_full/`. Older
commits still contain them (history rewrite awaits the owner). SEAS-1b's published desk figures
were priced with each sized order at its own size; they are re-stated with each order charged the
USD 3k cost times its weight (see the SEAS-1 HOLDOUT amendment).
