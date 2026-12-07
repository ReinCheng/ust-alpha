# Gemini Deep Research #41: one-day to one-month rules on SOFR and Fed funds futures (2026-12-07)

Submitted 2026-12-07 about 16:20 (Neon High); plan read and confirmed before start (seven steps:
costs and liquidity, TSMOM, Bauer-Swanson, post-FOMC drift, equity-drawdown premia, failures,
benchmark against post-2022 costs). Report finished 16:22 the same session. Claude read it on screen;
numbers below are as the report states them, not yet source-checked. DR#40 (hedging flows) was still
showing "researching" after three hours and is left open.

## What the report says

1. **No peer-reviewed post-2018 net Sharpe exists for any rule on SR3, SR1 or ZQ alone.** SR3 launched
   2018-05-07 and became the benchmark only in 2022-23; every assessment is a proxy (Eurodollar,
   zero-coupon Treasuries, OIS).
2. **Trend survives on large-tick futures.** Kurth, Eisler, Rej and Bouchaud (arXiv 2607.01550, July
   2026), about 100 futures 1995-2025: fast trend collapsed after 2009 on small-tick contracts
   (equity indices, FX), but an equal-risk basket of large-tick contracts (rate futures, bond yields,
   most agriculturals) kept a pre-cost Sharpe of 1.0-1.2 in 2009-2025 (about 1.4 before); single
   contracts are not broken out. Winton (2013) on a 20-futures core: fast trend Sharpe fell from 1.85
   (1984-93) to 0.00 (2004-13), medium and slow decayed less.
3. **One-month momentum, asymmetric, strongest at the front.** Sihvonen (Review of Finance 2024; BoF
   DP 15/2021), monthly zero-coupon Treasuries 1971-2019, gross, in-sample: one-month lag slope
   t 3.01 (1-year) and 3.70 (2-year), 1.99 at 10 years; 3-12 month lags insignificant. Almost all of
   the bond premium arrives after a month of falling yields (about 8.5-9 rate bp a month on 1-3 year
   maturities; conditional Sharpe 0.82-0.83); after rising-yield months the return is about zero.
   Shorting after rising months lost before 2020 (secular rally) but two-sided trend won in 2022-23.
4. **Predictable FOMC surprises do not make a trade.** Bauer-Swanson in-sample R^2 about 16% on 322
   meetings 1988-2019; no paper turns the fitted surprise into a futures rule. With a plausible 4-8%
   out-of-sample R^2 the expected gross is 0.96-1.35 rate bp a meeting, a net Sharpe of 0.16-0.36
   after deferred-contract costs, and negative with two-tick FOMC-window slippage. Dropped.
5. **Post-FOMC drift reversed after the GFC.** Brooks-Katz-Lustig (1989-2008: +141 bp on the 1-year
   per 100 bp target shock by day 50) did not hold in 2010-2021 (BIS WP 1195: hike drift reverses);
   only dovish/easing drift has post-GFC support. No pre-FOMC drift and no even-week cycle in Fed
   funds or Eurodollar futures.
6. **Equity-drawdown premium needs a regime gate.** Schmeling-Schrimpf-Steffensen: -1.77 rate bp per
   1% S&P drop on 3-month Fed funds futures, positive equity months predict nothing; it failed in
   2022-23 (stock-bond correlation +0.66 to +0.67, Fed hiking into a falling market). Matches EQS-1.
7. **Costs.** SR3 tick 0.25 bp front, 0.5 bp deferred; one-tick round trip 0.37-0.62 rate bp for a
   non-member including fees; SR3 matches pro-rata (allocation A), so passive fills scale with queue
   share and a systematic trader should assume crossing; SR1:ZQ spread tick cut to 0.25 bp on
   2026-06-15, ICS volume rose sharply.
8. **Ranked rules (all post-2018 standalone Sharpes unverified):** (1) volatility-scaled two-sided
   TSMOM on SR3 white and red packs, 15-25 day hold, 5-9 bp gross a trade; (2) one-month price trend
   plus macro-surprise composite on SR3 Q3-Q6; (3) Sihvonen asymmetric one-month momentum on red and
   white packs with an inflation switch; (4) dovish-surprise post-FOMC drift on the red pack, 20 days;
   (5) equity-drawdown long ZQ M3-M4 / SR3 whites gated on negative stock-bond correlation, 21 days.

## Claude's reading

- Agrees with our own results: fast trend on single Treasury contracts is flat (TREND-1, TA scans);
  Bauer-Swanson is too small per meeting; EQS-1's mechanism is the same as rule 5.
- Rule 3's inflation switch (core PCE 2.5%) and rule 5's correlation gate are fitted to 2022 and
  must not be added after seeing data. The clean tests are the ungated ones: (a) two-sided
  volatility-scaled trend and (b) Sihvonen's asymmetric one-month rule, both on Eurodollar white and
  red packs in development 2010-2018 (GE is in the STIR strip), with SR3 for validation and holdout.
- Caveat for development: 2010-2015 is the zero lower bound; the front and white Eurodollar contracts
  barely moved, so the test leans on reds and greens and on 2016-2018. Power must be stated before
  any return is read.
- Costs on our side: our STIR cost rule applies, not the report's non-member schedule.
- Source check owed (Grok) before an L1: Kurth et al. 2026, Sihvonen tables, BIS WP 1195.

## Source check (Grok, 2026-12-07)

Grok opened the cited pages (`grok_check/dr41_check.md`, `grok_check/dr41_sources.md`):

- **Kurth, Eisler, Rej and Bouchaud (arXiv 2607.01550): PARTLY.**
  - The paper exists. Its post-2008 large-tick Sharpe of 1.0-1.2 is a mixed basket of bond
    futures and most commodities (equal-risk book).
  - It is not labelled pre-cost. A separate impact estimate puts the cost drag at roughly 0.1.
  - The 101-contract list has no Eurodollar, SOFR or Fed funds futures, and no rates-only or STIR
    Sharpe is printed.
  - Batch 13's "pre-cost Sharpe 1.0-1.2" wording overstates the paper's match to STIR. The
    motivation is weaker than stated; the screen stands as pre-registered.
- **Sihvonen (yield curve momentum): PARTLY.**
  - The t statistics 3.01, 3.70 and 1.99 and the 1971-2019 sample are in an author draft.
  - The data are monthly zero-coupon Treasuries, not futures packs. The journal PDF did not open.
- **BIS WP 1195 (post-FOMC drift reversed after the GFC): VERIFIED.**
- **Winton (December 2013): VERIFIED.** Eurodollar is one of twenty contracts, with no pack split.
- **Schmeling, Schrimpf and Steffensen: PARTLY.**
  - The equity-drawdown asymmetry is in the text ("up to 19 bp" after a 10% monthly stock drop).
  - The −1.77 slope was not found, and the sample ends September 2021.
- **Trend on Eurodollar or SOFR packs after 2009: NOT FOUND.** No paper reports it. Batch 13 is
  therefore a first test, not a replication.
