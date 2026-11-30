# AUC-1 · Treasury auction price pressure: pre-registration

Written by Claude on 2026-11-30, before any auction-day return on the data below was computed (only
event counts were looked at). Changes after this point go under "Amendments" with a date and a
reason; the original text stays.

```
name / family / version: AUC-1 / event_supply.auction_pressure / v1
lineage:        ideas GM-132 (concession and reversal), CX-300 (rebound by new issue vs reopening),
                CL-022 (dealer share), CX-440 (dealer takedown); evidence: Fleming, Liu and Nguyen,
                "Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions", FRBNY Staff
                Report 1188 (March 2026, revised October 2026), doi:10.59576/sr.1188.
mechanism:      Auctions add a large, fully anticipated supply of duration. Dealers with limited
                risk-bearing capacity sell (or hedge) in the hours before the competitive close and
                buy back after the results, so yields rise into the auction and fall after it
                (inverted V). SR 1188, on-the-run cash 1991-2024: yield pressure 0.68-1.19 bp over
                the six hours, 0.33-0.91 bp in 2015-2024; absent on matched control days; net order
                flow negative before and positive after.
question:       Does the pressure show up in Treasury futures (not only the cash on-the-run), and is
                it large enough to pay for trading it?
target:         front-contract futures mapped to the auctioned tenor (section 1); P&L in price bps
                of the future, pooled across tenors in yield-equivalent bp (price bps / duration).
inputs+latency: ohlcv-1s of the front contract; the auction calendar (closing time, tenor, new issue
                or reopening: known days before); auction results and allotments (known at results,
                used only after close + 5 min); FOMC calendar (known in advance).
universe/time:  nominal fixed-coupon note and bond auctions, 2010-06-07 .. 2026-11-20.
landing shape:  book B (intraday, hours); if it fails as a trade but exists, a supply-timing
                conditioner for other books.
kill criteria:  section 6, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.auc1`).

1. **Auction set.** `configs/calendars/treasury_auctions_notes_bonds.csv` (Treasury FiscalData),
   nominal fixed-coupon only (no TIPS, no FRN). Tenor = original term (reopenings carry the
   original 10-, 20- or 30-year term). \(T_c\) = competitive closing time from `closing_time_comp`.
2. **Tenor to future** (fixed): 2y→ZT, 3y→ZT, 5y→ZF, 7y→ZN, 10y→ZN, 20y→ZB, 30y→UB. Secondary
   maps: 10y→TN (from 2016-01-12, when TN is the current contract), 30y→ZB.
3. **Primary set P.** Tenors 5, 7, 10, 20 and 30 years (the 20-year has no auctions before
   2020-05). 2y and 3y are secondary only: their round-trip cost in yield terms (about 0.8 bp for
   both legs on ZT) exceeds the largest effect in SR 1188, so they cannot pass as a trade.
4. **Exclusions (all sets).** Closing time not 13:00 (these are early-close days, FOMC days or a
   second auction on the same day); FOMC statement days, scheduled or unscheduled
   (`configs/calendars/fomc_dates.csv`; the statement falls inside the windows); early-close
   sessions (no front-contract ZN trade after 14:00 in the 1-minute panel); Databento `degraded`
   days; rows of `configs/data_quality.csv` with action `exclude`; events with no trade in any of
   the four price windows below. FOMC minutes days stay in (robustness drops them).
5. **Prices** (front contract of the session, `rolls`, one contract for the whole day; 1-second
   trade bars; "first trade at or after t" = open of the first bar with `ts >= t`; "last trade before
   t" = close of the last bar with `ts < t`):
   - pre-leg entry \(A\) = first trade at or after \(T_c - 180\) min (10:00:00 for a 13:00 close);
   - pre-leg exit \(B\) = last trade before \(T_c - 1\) min (12:59:00);
   - post-leg entry \(C\) = first trade at or after \(T_c + 5\) min (13:05:00; results are public
     within a few minutes of the close since 2001, SR 1188 section 3.1);
   - post-leg exit \(D\) = last trade before \(T_c + 185\) min (16:05:00).
6. **Leg returns** (price bps): \(r_{pre} = 10^4 (B-A)/A\), \(r_{post} = 10^4 (D-C)/C\).
7. **Position.** Calendar rule, no estimated signal: short one DV01 unit over the pre-leg, long one
   DV01 unit over the post-leg.
8. **Gross P&L** in yield-equivalent bp: \(g = (-r_{pre} + r_{post}) / D_{root}\), with the
   approximate CTD modified durations already used in GK-112: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4,
   ZB 13.5, UB 18.5. Per-root results are also reported in price bps and USD per contract.
9. **Costs.** Each leg is one round trip: one tick (the contract's tick on that date,
   `instruments.min_price_increment`) plus USD 2.50 per contract, converted to price bps at the leg's
   entry price, then to yield bp with the same \(D_{root}\). Fixed at one tick, not measured:
   quote data before 2025-11-28 does not exist in the free plan and later quotes lie in the
   holdout. Stress: 1.5 ticks.
10. **Net P&L** \(n = g - c_{pre} - c_{post}\), per auction.

## 2. Windows (declared in `configs/holdouts.toml`, section `[auc1]`)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 to 2018-12-31 | all design work; secondary family; conditioners |
| validation | 2019-01-01 to 2024-07-31 | confirm sign and size, no re-tuning (ends with SR 1188's sample) |
| holdout | 2024-08-01 to 2026-11-20 | after the paper's sample; run once, by Claude, at the end |

Development and validation lie inside SR 1188's sample, so passing them shows the published cash
effect carries over to futures. Only the holdout tests whether it survived publication. The study
extract physically removes every row from 2024-08-01 on, and it keeps only 09:45-16:30 on weekdays,
so the 08:25-09:05 release windows of the GK-112 holdout (2024-01..2025-07) are not in it.

## 3. Statistics

- Headline: mean of \(n\) per auction over set P, Newey-West t with lag \(\lfloor 4(T/100)^{2/9}\rfloor\)
  (as in SR 1188), auctions ordered by time. Also: median, hit rate, mean of \(g\), per-leg means,
  annualised Sharpe (auctions per year from the data), and the same in price bps per root.
- Existence (replication): mean \(g\) and its t, and mean pre-leg \(-r_{pre}/D\) and post-leg
  \(r_{post}/D\) separately.
- Placebo (control days, as SR 1188 section 3.1): for each auction, the same weekday one week
  before and one week after; a control day is replaced by the nearest earlier (later) trading day
  without a note or bond auction (any type), FOMC statement or early close. Same clock times and
  roots. Report \(g\) and \(n\) on control days and the auction-minus-control difference.

## 4. Secondary family (development only; every variant counted; Holm across the family)

- leg: pre only, post only, both (3);
- tenor→root: 2y→ZT, 3y→ZT, 5y→ZF, 7y→ZN, 10y→ZN, 10y→TN, 30y→UB, 30y→ZB (8);
- window length: 30, 60, 120, 180 min for each leg (4);
- post-leg start: \(T_c\) + 2, 5, 10 min (3).
That is 288 cells (fewer where data is absent: TN starts 2016). Deflated Sharpe ratio of the best.

Pre-registered conditioners (one specification each, development only, counted in the family):
- **H-C1 (CL-022)**: the trailing mean primary-dealer share of the last 6 same-tenor auctions
  (known before the auction; share = primary dealer accepted / (total accepted − SOMA)) above its
  expanding median → larger \(g\).
- **H-C2 (CX-300)**: post-leg only, taken when the pre-leg concession \(-r_{pre}\) exceeds the
  median of the previous 12 same-tenor auctions; split new issue vs reopening.
- **H-C3 (CX-440)**: post-leg only, this auction's dealer share (known at results) above the
  median of the previous 6 same-tenor auctions → larger post-leg rebound.
- **H-C4**: offering size above the previous 6 same-tenor auctions' mean → larger \(g\).

Robustness (reported, not in the family): by tenor, by year, 2010-2014 vs 2015-2018, new issue
vs reopening, minutes days dropped, last business day of the month dropped, 1.5-tick costs,
cross-curve spillover (10y auctions on ZF, ZB, UB).

## 5. Expectations written down now

From SR 1188 table 2, 2015-2024: 0.33-0.91 bp of yield on cash on-the-runs. Futures track
cheapest-to-deliver issues, not the on-the-run, so we expect a smaller gross effect, perhaps
0.2-0.6 bp. Costs for both legs: ZF 0.42, ZN 0.45, ZB 0.34, UB 0.23 bp (one tick + fees at typical
prices). Our prior is therefore that the effect exists (gross > 0) but that the net is close to
zero, with the long end (30-year on UB) the most likely place for a positive net.

## 6. Kill criteria (fixed now)

1. **Development:** mean \(n\) over P ≤ 0, or NW t < 2.0 → reject as a stand-alone trade.
2. **Validation:** mean \(n\) over P ≤ 0 → reject.
3. **Placebo:** control-day mean \(g\) ≥ 50% of the auction-day mean \(g\) with control t ≥ 2 → reject
   (a time-of-day pattern, not an auction effect).
4. **Execution decay:** starting the post-leg at \(T_c\) + 15 min removes more than 75% of the
   post-leg gross → flag (not a kill): the trade needs fast execution after results.
5. **Holdout** (run once by Claude, only if 1-3 pass): mean \(n\) ≤ 0 → reject.

If 1 fails but the existence test passes (development mean \(g\) > 0 with t ≥ 2 and kill 3 not
triggered), the status is `watch` as a supply-timing conditioner, not `rejected`.

## Amendments

**2026-11-30, after round 1 (review `review_r1.md`).** None of these changes the primary result
by more than the rounding of the round-1 tables, and none was chosen to move it.

1. Exclude the 2021-12-02 20-year reopening of USD 25 million: a small-value contingency test, not
   a supply event (SR 1188 excludes the equivalent June 2019 test).
2. The auction calendar now includes FRN auctions (the round-1 fetch dropped them because their
   results carry no `high_yield`); control days exclude every note or bond auction day, FRNs
   included, and also degraded and quality-excluded sessions, and stay inside the auction's window.
3. The secondary family has 224 distinct cells (the 288 of section 4 counted each pre-only cell
   three times) plus 4 conditioners: Holm and the deflated Sharpe use N = 228; the deflated Sharpe
   uses the cross-sectional variance of the trial Sharpes.
4. Kill criterion 4 moves only the post-leg entry to close + 15 min; the exit stays at close + 185.
5. A follow-up design (AUC-1b), chosen on development only after this round, may use the holdout
   only if its development net NW t is at least 2.5 and its validation net is positive.
6. **2026-11-30, after round 2:** the follow-up design and its holdout kill list are fixed in
   `AUC-1b.md`, committed before the holdout is read. The auction calendar adds TreasuryDirect
   rows for auctions newer than FiscalData's last record (2026-10-08).
