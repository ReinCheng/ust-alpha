# L0 batch 18b: cash residual reversion, repaired after the red-team review (pre-registration)

Written 2026-12-08 07:00 New York by Claude. Batch 18 (`batch_2026-12-08_b18_cash.md`, f34136a) was
screened by Codex and Antigravity at 06:10-06:38 while Antigravity's design review ran in parallel
(a sequencing mistake: the review should have come first). The review (`L0/agy/b18_review.md`) found
four fatal and ten material problems. **This file was written and pushed before Claude read any return
from either batch 18 screen.** Batch 18's results are still recorded as screened (they count as
trials) but they decide nothing; batch 18b is the decision run. Everything not changed here is as in
batch 18.

## What changes, item by item (review number in brackets)

### Data checks first: D0 (new; [1], [4], [5])
Before C0, on development only, report and gate:
1. `snapshot_time_profile` for 2018 and for off-the-run eligible bonds in each hedge bucket
   (2018-2020): the eod clock with the best fit must lie in 15:00-16:00 New York in every
   bucket-year with enough days, else stop.
2. Staleness: share of eligible bond-days whose `buy_px` did not change from the previous survey
   day while the bucket future moved 2 bp or more between the two 11:30 marks; by bucket and year.
3. Cross-source spikes: `yield_outliers` restricted to eligible bonds 2018-2020 for `buy_px` and
   `eod_px`; and the distribution of |eod yield - buy yield| on the same day.
D0 numbers are counts and distributions only (no P&L).

### Universe, causality and the OTR [1], [2], [9], [14]
- Day t eligibility uses only data available by 13:00 New York on day t: nominal NOTE or BOND,
  fixed coupon, not callable (`call_date` empty), remaining maturity 1.5-30 years, a `buy_px` on day
  t. It never conditions on `eod_px` of the entry or exit day.
- Excluded: for each nominal tenor {2, 3, 5, 7, 10, 20 (from its 2020-05 return), 30}, the
  on-the-run issue by auction date, the new issue between its auction and issue dates, and the
  first off-the-run issue (GSW's rule). A bond's 60-day surprise baseline uses only days on which it
  was eligible.
- Stale-quote filter: a bond is not eligible on day t if its `buy_px` equals its previous survey
  day's while the bucket future moved 2 bp or more between the two 11:30 marks.
- Early-close days (cash market closes before 15:30): no entries; an exit due that day moves to the
  next full session.

### Curve fit [9]
NSS discount function fitted to dirty prices (GSW method): minimize the sum of squared price errors
weighted by 1/(modified duration)^2, with weights renormalized so each hedge bucket carries equal
total weight. tau grid as batch 18 but only pairs with tau2 >= 2 x tau1. Residual r = price error
divided by the bond's DV01 per 100 (yield bp; positive = cheap). Report how often an entry
coincides with a change of the chosen tau pair.

### Execution prices and P&L [1], [5], [6], [10], [14]
- Entry at day t `eod_px` unless |eod yield - buy yield| on day t exceeds 10 bp (then no entry).
  Exit at the scheduled day's `eod_px` unless the same check fails there; then the first of the next
  three sessions that passes; failing all, the third (forced). A missing entry `eod_px`: no trade; a
  missing exit `eod_px`: the next session that has one.
- Settlement: the next bond-market business day after the trade date (not `BDay(1)`), from the
  holiday calendar the FedInvest audit used. Coupons earned: `entry_settle < coupon_date <=
  exit_settle`. Financing: actual/360 over calendar nights between the two settlement dates, each
  night at the SOFR for that night (EFFR for nights before 2018-04-02).
- DV01 per 100 = dirty price x modified duration / 10,000 from the street-convention yield of the
  entry `eod_px` (numerical one-bp bump).
- P&L is true daily mark-to-market (cash at each session's `eod_px` with the same spike rule, hedge at
  15:30 marks), and the daily sum must equal the sum of trade P&L to 1e-9 (tested).
- Trades whose scheduled exit falls after the window end are not entered.

### Hedge [7]
- Primary: a two-future bracketing hedge. The bond's DV01 is split between the two adjacent hedge
  futures (by the section 3 map of batch 18, the bucket future and its neighbour on the side of the
  bond's maturity) with weights that match the bond's DV01 and its modified duration. Each hedge
  order is costed at its own size with desk-v1 (sizes stay inside the fitted range; the library
  refuses otherwise and the trade is then hedged with the single bucket future, logged).
- Futures marks: the last one-minute close in 15:00-15:30 New York; on roll sessions both contracts
  are marked so there is never a roll gap; never difference two contract symbols.
- Diagnostics: single-future hedge; level and slope (PCA1, PCA2 of the futures' daily yield
  changes, development only) betas of the hedged trade, and P&L after removing them.

### Statistics and gates [10], [11], [12], [13]
On development (2018-01-02 .. 2020-12-31), H1 alone decides:
1. net mean > 0 with t >= 2.0, where SE = max(iid SE, Newey-West lag 10, Newey-West lag 21) of the
   daily net P&L; also reported on a gross-DV01-capped book (at most 6 open trades per bucket, the
   oldest kept);
2. regime: net positive in 2018-2019 combined, net positive in 2020, and net positive in the
   development window with March-April 2020 removed;
3. gross per trade >= 3x the mean round trip (round trips stated per bucket before returns);
4. delay: the same trade list shifted one session later keeps a positive gross mean; and no more than
   50% of the mean 10-session gross arrives in session 1 (stale-quote guard);
5. costs: net stays positive under the cost stress (each cash order charged the larger of desk-v1
   and the survey half-spread `buy_px - sell_px` in yield bp; desk-v1 doubled in March-April 2020).
The batch-18 power gate (t >= 2.45) is dropped: it was a stricter t gate, not a power test. Instead,
before returns, report the 4-year holdout MDE from the C0 placebo book's daily volatility
(2.0 x sd / sqrt(4 x 252)) as information.
Validation (only after Claude's review of a development pass): net > 0 and net without the best 5
days > 0 (BOOK section 2); the 60% single-year cap is not applied to the two-year window.

## C0 ENG-1, strengthened (review "Is C0 sufficient?")
1. Per hedge bucket, the eligible bond nearest the future's CTD maturity, hedged: daily correlation of
   cash and hedge legs in yield bp >= 0.90 and regression slope in 0.85-1.15 (checks DV01 scale).
2. Known-answer tests: a constant-yield bond across a coupon date and a three-day holiday weekend
   shows no P&L jump and carry = accrual - actual/360 financing; daily and trade P&L conserve.
3. Causality test: perturbing every input dated after 13:00 on day t (including day t's `eod_px`)
   leaves day t's universe, curve, residuals, s and entries bit-for-bit unchanged.
4. Placebo (random bond per bucket per day, seed 20261208): daily gross NW |t| < 2.0, and mean(gross -
   net) equals mean order plus roll costs exactly.
5. EOM replica as in batch 18 (correlation >= 0.8), reported.
If any C0 item fails, no card is read.

## Cards
- **C1 CRES-1 H1 (`CRES-1/H1b/long10`):** as batch 18 H1 with all of the above: each survey day, in
  each of the six hedge buckets, the eligible bond with the largest s, if s >= 2.0, bought at day t's
  eod and bracket-hedged, held 10 sessions. If that bond is already held, the next-ranked bond with
  s >= 2.0 is taken. At most one new trade per bucket per day.
- **S2 (`CRES-1/S2b/long5`):** 5-session hold.
- **S3 (`CRES-1/S3b/no2020spring`):** H1 with entries in March-April 2020 removed (stability).
- **Diagnostics only (no family membership):** the short side (S1 of batch 18) at general collateral
  and again with the SOMA securities-lending fee above 5 bp deducted
  (`ustalpha.data.funding.seclending_details`, joined causally at its ~12:20 publication); funding
  stress at SOFR + 10 bp; s thresholds 1.5 and 2.5; buying the second-ranked bond; by bucket and year;
  residual decay path r(0..20) and the intraday decay r_eod(t) - r_buy(t).
- **C2 CCARRY-1 is withdrawn from this batch** ([7]: inside a bucket the top carry-plus-roll bond sits
  at the bucket's long edge, so C2 is a curve bet). It returns later with a duration-neutral design.
- Holm adjusts the secondaries' reported p-values only; H1's gate is as above.

## Who screens what
| work | who | output |
|---|---|---|
| revise `src/ustalpha/cashrv/` to this file; D0, C0, C1 | Codex | `research/signals/L0/codex/b18b/` |
| independent D0 items 1-2, C0 items 1 and 4, C1 H1 from its own code | Antigravity | `research/signals/L0/agy/b18b/` |

Run ids `codex-r1-20261208`, `gemini-r1-20261208`.

## Results

Screened 06:43-07:21 on 2026-12-08 by Codex (revised `src/ustalpha/cashrv/`) and Antigravity (own code,
blind). D0 passes in both (EOD clock 15:00-16:00 in every bucket-year; stale quotes under 0.4%); C0
passes in both (hedge slopes 0.88-1.10, causality and conservation tests, placebo daily gross t 1.08
and 1.26). The batch-18 engine is in git at 901b289 (`L0/codex/b18/run_b18.py` runs against it).

| card | screener | trades | net bp/trade | floored daily t | gates failed | verdict |
|---|---|---|---|---|---|---|
| CRES-1 H1b | Codex | 977 | +0.40 | 0.22 | t; session-one share 68%; cost stress (-1.41 bp/day) | rejected at L0 |
| CRES-1 H1b | Antigravity | 978 | +0.36 | 1.06 | t; cost stress (-1.13 bp/trade) | rejected at L0 |

The two screens differ in size (Codex used the single-future fallback on 286 trades and gets a much
larger floored SE) but agree on the verdict. With the bracket hedge the trade is still a cash-futures
basis position (basis correlation 0.86 in Antigravity's screen).
