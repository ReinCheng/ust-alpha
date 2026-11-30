# AUC-1 · Round 1 review (Claude)

Four independent studies of the same pre-registration on the same extract (holdout absent):
`codex/`, `grok/`, `gemini/`, `claude/`. All four reach the same verdict: **the pre-registered
two-leg trade fails as a stand-alone book (kill criteria 1 and 2 fire); the auction effect itself
is real in futures (existence test passes, placebo does not fire), so the status is `watch`.**

## 1. Headline agreement (primary set P, yield-equivalent bp per auction)

| study | dev n | dev gross (t) | dev net (t) | val n | val gross (t) | val net (t) | dev control gross (t) |
|---|---|---|---|---|---|---|---|
| Codex | 386 | +0.441 (3.02) | +0.051 (0.35) | 318 | +0.308 (1.67) | -0.085 (-0.46) | -0.321 (-2.79) |
| Gemini | 386 | +0.441 (3.02) | +0.051 (0.35) | 318 | +0.308 (1.67) | -0.085 (-0.46) | -0.331 (-3.41) |
| Grok | 386 | +0.441 (3.02) | +0.051 (0.35) | 318 | +0.308 (1.67) | -0.085 (-0.46) | -0.301 (-2.53) |
| Claude | 386 | +0.441 (3.02) | +0.051 (0.35) | 318 | +0.308 (1.67) | -0.085 (-0.46) | -0.329 (-3.39) |

The four primary implementations agree to the third decimal, per tenor too. Differences are only in
the control-day construction (window boundaries, which days are screened out, how repeated control
days enter the t-statistic), the reading of kill criterion 4, and the deflated Sharpe arithmetic.

What everyone found:
- Pre-leg +0.17 bp (t 1.6) and post-leg +0.27 (t 2.7) in development; in validation the pre-leg
  holds (+0.28, t 1.8) and the **post-leg vanishes** (+0.03, t 0.2).
- By tenor (development gross): 5y ZF +0.59, 10y ZN +0.57, 30y UB +0.58 (10.8 price bps per
  auction), **7y ZN +0.02** (no effect in either window).
- The effect halves after 2014 (2010-2014 +0.66, 2015-2018 +0.22), as SR 1188 reports for cash.
- 2y/3y on ZT: gross positive, net -0.57 to -0.60 bp, as predicted; all 61 cells that pass Holm
  are these losses.
- 10-year auctions spill to the long end: on UB development net +0.65 (t 2.11), validation +0.38
  (t 1.00); outside the pre-registered family.
- Control days carry the mirror pattern in development (-0.30 to -0.33 bp): the auction-minus-control
  difference is +0.77 bp (t 4.8), but a trader earns the auction-day number, not the difference.

## 2. What each study did well and badly

**Codex** (best inference)
- Well: control placebo with complete pairs inside each window and t-statistics that sum repeated
  control dates before the HAC step; 95% HAC intervals throughout; 36.5 million corrupted bar inputs
  in the causal check; independent recomputation of all 704 net returns; fill-age diagnostics.
  **Found a data bug in Claude's calendar fetch** (FRN auctions missing because their results have
  no `high_yield`): fixed in `scripts/fetch_calendars.py`, the extract is rebuilt.
- Fix: the family has 224 distinct cells, not 288 (pre-only cells repeat across post starts); the
  deflated Sharpe should count distinct trials.

**Gemini** (best insight)
- Well: showed that the 22 development auctions on FOMC-minutes days (+2.30 bp gross; 14:00
  release inside the post-leg) carry the entire development net; that the validation rebound is
  over within about 15 minutes of the result; that the closer contract wins in both windows (TN over
  ZN for 10-year auctions, UB over ZB for 30-year: more gross and less cost per bp); found the
  2021-12-02 USD 25 million small-value test auction (confirmed: a 20-year reopening of
  USD 25,000,000; SR 1188 excludes the equivalent 2019 test). Data claims checked by Claude: both
  the test auction and the 2020-03-12 UB move (221.875 to 212.9375) are in the data.
- Fix: "directly in line with SR 1188 once CTD attenuation is accounted for" is not shown (no CTD
  durations were used); say "smaller than cash, consistent with attenuation". The ex-March-2020 cut
  is a post-hoc trim: report it, never use it as evidence.

**Grok** (most disciplined reading)
- Well: refused to read `watch` as more than it is (validation post-leg 0.03, net carried by
  minutes days, best cell fails deflation); MDP2-era split (gross positive after the 2015-11-20
  feed change too); day-clustered t; fill and contract-identity audit; screened control days for
  degraded and quality-excluded sessions; deleted its scratch files.
- Fix: the first run stopped on a command outside its allow-list (`.venv/bin/ruff`; now allowed).
  Same family count and deflated Sharpe issue as Codex.

**Claude** (my own study)
- Fix: kill criterion 4 must move only the post-leg entry to +15 min and keep the +185 exit (I moved
  both); H-C1 must use the 2009 auctions as warm-up (I lost 2010-11 to burn-in); my deflated Sharpe
  used the theoretical null variance instead of the cross-sectional variance of the trial Sharpes
  (0.14 versus about 1e-8 in the other three); my control days were not kept inside the window nor
  screened for degraded and quality-excluded sessions.

## 3. Conventions fixed for round 2 (everyone)

1. **Data.** The extract is rebuilt: `auctions()` now contains FRN auctions (155 since 2009), so
   control days are also free of FRN auction days. Exclude the 2021-12-02 small-value test auction
   (amendment 1 in `README.md`).
2. **Control days.** Same weekday 7 days before and after; move to the nearest earlier (later)
   trading day without any note or bond auction (any kind), FOMC statement, early close, degraded or
   quality-excluded session; keep inside the auction's own window. Placebo statistic: per-auction mean
   of its available controls, NW t over auctions in time order; the paired difference likewise.
3. **Family.** 224 distinct grid cells + 4 conditioners = 228 tests; Holm on 228.
4. **Deflated Sharpe.** Bailey and Lopez de Prado (2014) with the cross-sectional variance of the
   per-event Sharpes of the 228 distinct trials, N = 228, the selected cell's skew and Pearson
   kurtosis.
5. **Kill criterion 4.** Entry at close + 15 min, exit unchanged at close + 185 min.
6. **Conditioner histories.** Use every earlier same-tenor auction in `auctions()` (2009 warm-up);
   trailing windows skip missing values; H-C1 median within tenor.
7. **FOMC minutes days.** Every headline table also reports the result without them.

## 4. Round 2 task (same for everyone)

The v1 trade is rejected. Round 1 shows where the effect lives: the pre-leg (holds in both windows),
the long end and the closest contract (UB for 30-year, TN for 10-year, 10-year auctions on UB), the
first minutes after the result (fast rebound), reopenings, and, as a warning, FOMC-minutes days.

A. Re-run the pre-registered study with the conventions above; confirm or overturn the verdict; fix
   the items listed for you in section 2; `make check` must pass.

B. Propose ONE improved design (call it AUC-1b), fully specified (events, contract, legs and
   clocks, sizing, costs, exclusions), chosen on the **development window only**. Search at most 50
   variants and count every one. Report development and validation, but validation was seen by all
   four researchers in round 1, so it is not clean evidence. Give a falsifiable kill list. Write in
   your REPORT why your design should survive costs after 2024, not only why it fits 2010-2018.
   Claude merges the four proposals into one pre-registration. **It goes to the holdout
   (2024-08-01..2026-11-20, run once, by Claude) only if its development net NW t is at least 2.5
   and its validation net is positive**; otherwise AUC-1 stays `watch` and the holdout stays unused.
