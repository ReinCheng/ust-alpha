# EOM-1 · Round 1 review (Claude)

Four independent studies of the same pre-registration on the same extract (holdout absent):
`codex/`, `grok/`, `gemini/`, `claude/`. All four reach the same verdict: **kill criteria 1-3 do
not fire; EOM-1 is eligible for its one holdout run.** Three studies implemented the literal rule
and agree to the last digit; all four found the same gap in the pre-registration.

## 1. Headline agreement (ZN, last 3 trading days, 15:00 to 15:00, net price bps per month)

| study | rule | dev n | dev net (t) | val n | val net (t) | other-days placebo, dev |
|---|---|---|---|---|---|---|
| Codex | literal | 99 | +16.01 (3.70) | 27 | +17.14 (1.88) | -0.11 (t -0.04) |
| Grok | literal | 99 | +16.01 (3.70) | 27 | +17.14 (1.88) | -0.11 (t -0.04) |
| Gemini | literal | 99 | +16.01 (3.70) | 27 | +17.14 (1.88) | -0.11 (t -0.04) |
| Gemini | "no-FND" contract | 103 | +15.74 (3.81) | 40 | +14.96 (1.76) | |
| Grok | exit-front fill (exploratory) | 103 | +15.95 (3.86) | 40 | +14.96 (1.86) | |
| Claude | holiday + first-notice fixes | 103 | +17.35 (4.17) | 41 | +15.85 (1.90) | +0.97 gross (t 0.32) |

Development replicates Hartley and Schwarz's futures number (+17 price bps over the last three
days) in every implementation; validation, after the paper's sample, is the same size with more
noise. Costs (1.4 pbps) are under 9% of the gross. The same three-day hold on other days of the
month earns nothing, and the gain sits on E-2, E-1 and E.

**The gap (found by all four):** the literal rule holds the entry day's front contract to E; in
February, May, August and November E is that contract's first notice day, the roll has usually
completed, and the extract (front and second contract of each session) no longer has the old
contract on E. 19 months (4 development, 15 validation) cannot be priced. A desk would not hold a
long into first notice either. A second, smaller gap: the "regular session" rule (more than 300
1-minute bars) admits Globex half sessions on US holidays (Memorial Day 2021-05-31; Good Friday
2013-03-29 and 2018-03-30), which have no bond market and no settlement and so cannot be the month
end; that is why the three fixed versions differ slightly.

## 2. What each study did well and badly

**Codex**
- Well: paired month-end-minus-other-days intervals (+2.55 bp, 95% [0.77, 4.33]); clear about the
  coverage bias in validation (missing months concentrated in rolls); full HAC intervals.
- Fix: none beyond the shared conventions.

**Grok**
- Well: the most complete audit (every excluded month with its reason, leave-one-out influence of
  2011-06 at -168.5 pbps, MDP2 split, early-close drop, the exploratory exit-front fill counted as
  a variant); Holm across 74 tests; noted that 1 of 26 daily-profile looks above t = 2 outside the
  window is expected noise; clean run.
- Fix: H-E1 left 45 of 99 months unclassified (a too-strict known-at rule, see convention 5).

**Gemini**
- Well: diagnosed the extract limitation precisely and built a causal first-notice rule; 90.5
  million corrupted future bars in the causal check; window isolation for the E+1..E+3 diagnostics
  (no validation prices in development statistics); 2009 warm-up for H-E1.
- Fix: called the extract design a "defect": the extract was built as declared (front and second
  contract); the pre-registration's contract rule is what failed. Its run ended on its quota
  (Antigravity, resets in about 77 hours); the outputs are complete and Claude re-ran `study.py`:
  byte-identical `results.json`.

**Claude** (my own study)
- Fix: my first run had the same 99/27 literal numbers; I then changed the calendar and contract
  rules inside the study as "deviations" before the review: they should be amendments for all four.

## 3. Conventions fixed for round 2 (amendments 1-4 in `README.md`)

1. **Trading days.** A regular session (more than 300 one-minute bars) that trades to at least
   13:00 New York on its own date. Excludes Globex holiday half sessions (last bar 12:59) and Good
   Friday sessions (11:14); keeps real early closes (13:14). E = last such day of the month.
2. **Contract.** The entry session's front contract, unless that contract's first notice day (the
   last business day of the month before its expiry month) is on or before the exit day; then the
   entry session's second contract (the next quarterly). Known at entry; never spliced.
3. **Missing data.** A month whose entry or exit price does not exist in the chosen contract (for
   example 2020-02-28, a Databento degraded day without ZN trades before 15:00) is excluded and
   listed with its reason.
4. **Statistics.** 1.5-tick stress scales the tick only (fee fixed); Holm over 74 tests (70 cells
   plus 4 conditioners); deflated Sharpe with the cross-sectional variance of the 70 cells' Sharpes
   and N = 74; the placebo kill compares gross with gross (development decides, validation reported);
   diagnostics that look past E (E+1..E+3, next-month hold) never cross a window boundary.
5. **H-E1 known-at rule.** Treasury announces each note auction at least four business days before
   it, so the offering amounts of notes and bonds auctioned on or before E+1 are public at the entry
   on E-3; use the 2009 auctions as warm-up; nominal fixed-coupon only, offerings of at least
   USD 1 billion.

## 4. Round 2 task

A. Re-run the study with the conventions above (the primary is the pre-registered ZN trade under
   amendments 1-4); confirm or overturn the verdict; fix the items listed for you; `make check`.

B. Propose at most ONE implementation refinement a desk would trade (for example the hold length,
   the contract or a DV01 basket, the clock, volatility scaling), chosen on the development window
   only, searching at most 20 variants and counting each. Report development and validation
   (validation was seen in round 1). **The holdout decision is on the pre-registered primary**;
   Claude merges the refinements into one pre-declared secondary that is reported on the holdout
   beside it, never used to pass or fail EOM-1.
