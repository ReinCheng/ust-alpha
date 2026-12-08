# L0 batch 20, cards E5 BILLSR3-1 and E6 CMB-1 (Claude agent P)

Run `claude-r0-20261208`, cash-lane development window 2018-01-02 to 2020-12-31. Code sha256 `f7dc98a6…37b58`. Cost IDs: `desk-v1+tick-v1` for E5, `desk-v1` for E6. Files: `screen_b20p.py`, `test_screen_b20p.py`, `results.json`, `trials.jsonl` (152 rows), `fig1_cumulative_net.png`, `fig2_paths.png`.

**Verdict.** Neither card passes L0.
- **E5 BILLSR3-1:** fails only on t (1.04). Read literally, it meets the book-track rule and is flagged for Claude's review. It is underpowered (17 trades) and heavily concentrated.
- **E6 CMB-1:** rejected. It fails t (0.66), the session-one share (53%) and cost stress.

## Last date read, per dataset
- FedInvest prices: 2020-12-31.
- Auction table: 2020-12-31 (filtered at read time).
- SR3 and SR1 strip: 2020-12-31 (only the 2018-2020 partitions are visible to the reader).
- SOFR and EFFR: 2020-12-30.
- EOM-1 ledger stream: 2020-12-31.
- ZN and ZT marks: the cash-lane reader, which refuses later dates.

## Rulings (written in the script before any return)
1. **R1 Reads.** Development window only; the run asserts the last date read per dataset.
2. **R2 Clock.** Decisions at 13:00 New York use:
   - that day's BUY price;
   - auction results published by 13:00;
   - the previous CME session's SR3/SR1 settlements, if public by 13:00;
   - SOFR fixings published by then.

   Bills execute at EOD (15:30). SR3 legs execute at that day's CME settlement (about 15:00), because the settlement is the only complete SR3 mark in 2018-2020.
3. **R3 Bill pricing.** Money-market yield = (100/P − 1) × 360/n. DV01 per 100 = P²n/36,000 × 1e-4.
4. **R4 Spike rule.** A bill mark is usable if its EOD and BUY yields differ by at most 10 bp.
   - An entry needs a usable price; a failed slot is not refilled.
   - The exit moves to the first usable of the next three sessions, else the third (forced).
   - No entries on early-close days.
   - Between entry and exit, the last usable mark is carried forward.
5. **R5 Financing.** T+1 on the bond calendar. Longs pay, and shorts earn, SOFR (EFFR before 2018-04-02), ACT/360.
6. **R6 Units.** USD 3k DV01 at entry. bp = USD / 3,000. Daily and trade P&L must agree to 1e-9 (asserted).
7. **R7 Costs.**
   - Cash orders: desk-v1, 2-year bucket, at each order's own size. Sizes below the fitted range pay the edge cost, never an extrapolation (30 exit orders were affected).
   - SR3: one full tick per order plus USD 1.25 per contract per order. This follows the file's "one tick per order"; the `screen.marks` half-tick convention is reported only as a sensitivity.
8. **R8 Gates.** As in the file and batch 18b.
   - Stress: desk-v1 × 2, SR3 at 1.5 ticks, and SOFR + 10 bp on longs only (the house engine's convention). Shorts at SOFR − 10 is a diagnostic.
   - Book track uses the "EOM-1" ledger stream.
9. **R9 Window end.** No entry whose latest possible exit falls after 2020-12-31.
10. **E5 rulings.**
    - Universe: all bills, CMBs included, with 90-185 days left.
    - Exclusion: CUSIPs first issued as 52-week bills, within 28 days either side of their 26-week reopening.
    - Forward curve:
      - The stub uses SR1 by calendar month. The month in accrual is backed out with realized SOFR.
      - After the stub, each SR3 contract's rate is spread as a flat compounded daily rate.
      - The rates are compounded over [t, maturity).
    - z is computed over the bill's own last 60 spread observations, today included.
    - Net issuance: settled bill supply minus maturities over the last 28 days, from results known by 13:00.
    - Entries are ranked by z, at most 3 a day.
    - Hedge: short SR3 contracts in proportion to overlap days (exactly 3k DV01 to a parallel shift), held fixed.
11. **E6 rulings.**
    - Event: every bill auction with an irregular term, or flagged as a CMB.
    - Entry on the tranche's issue date. Reopened and new CUSIPs are both included and reported apart.
    - At most one open trade per CUSIP.
    - Exit at min(+10 sessions, two sessions before maturity).
    - Hedge: the regular bill with the nearest maturity, shorted at general collateral.

**Amendment R3a (written after the first run).** The first run read bill EOD prices as T+0 settlement, as the data report says. Trade-level checks showed that in 2018-2020 the EOD bill price is for T+1 (next business day) settlement:
- a bill maturing in two days has an EOD price that fits one day of accrual;
- the EOD price is exactly 100 the day before maturity.

Against the BUY yields, the EOD yield gap is +0.5 to +1.5 bp at every maturity and weekday under T+1. Under T+0 it is −17 bp for 3-10 day bills and −13 bp on Fridays. The decision run therefore converts EOD with T+1 days; BUY stays T+0, and every rule is unchanged. The first run is kept in `results.json` (block `superseded_first_run`) and in `trials.jsonl` with a note. Both runs lead to the same verdicts.

## Round trips (stated before returns; mean per trade, bp of the 3k entry DV01)
- **Nominal cash round trip** (two desk-v1 orders at 3k, 2-year bucket): 0.034 bp.
- **E5:** cash leg 0.030 + SR3 leg 0.954 = 0.984 bp. The accruing front SR3 contract carries little DV01, so the strip needs about 200 contracts, which drives the SR3 cost.
- **E6:** CMB leg 0.029 + hedge bill leg 0.029 = 0.058 bp.

## E5 BILLSR3-1 (H1 `BILLSR3-1/H1/z175`)

| item | value |
|---|---|
| trades | 17 (underpowered, under 100); first entry 2019-08-13; none in 2018 |
| gross / net per trade | 5.27 / 4.29 bp; hit rate 71%; mean hold 11.8 sessions |
| daily mean net | 0.097 bp, about USD 292/day at 3k DV01 |
| floored SE | 0.094 bp (the iid SE binds) |
| **gate 1: t ≥ 2** | **t = 1.04: FAIL** |
| gate 2: regime | 2018 0, 2019 +12.0, 2020 +60.9 bp; ex Mar-Apr 2020 +20.6 bp: pass |
| gate 3: gross ≥ 3× round trip | 5.36×: pass |
| gate 4: delay | 14 delayed trades, gross +4.60 bp; session-one share −0.33 (session 1 loses on average): pass |
| gate 5: cost stress | +0.052 bp/day: pass |
| book track | fails only t, t ≥ 1.0, other gates pass, correlation with EOM-1 −0.01: **flagged** |

- **By entry year:** 2019 has 6 trades at 2.01 bp net each. 2020 has 11 trades at 5.53 bp net each.
- **Exits:** 10 by z (net 1.75 bp), 7 at 20 sessions (net 7.92 bp).
- **Diagnostics:**
  - Concentration: the best day is 50% of total net; the best trade is 23%.
  - Without the best 1% of trades, net is 3.49 bp per trade.
  - Leaving 2020 out cuts the daily mean from 0.097 to 0.024 bp.
  - Legs: cash +8.98 bp, SR3 hedge −3.71 bp per trade. The daily correlation of the two legs is only −0.39 (a weak hedge).
  - Level exposure: 0.35 bp per bp of ZN and 0.47 bp per bp of ZT. Net t after removing it: 1.19 (ZN), 1.23 (ZT).
  - With the half-tick SR3 cost, net t is 1.13.
- **Impulse:** the spread rises about 10 bp in the 10 sessions before entry and falls back 7-10 bp within about 6 sessions. Gross dips −1.7 bp in session 1, peaks at +7.2 bp around session 7, then gives some back.
- **Funnel:**
  - 10,640 eligible bill-days have a spread, but only 2,613 have the 60-observation z.
  - Most 26-week bills are new CUSIPs, so they reach 60 observations only after they leave the 90-185 day window.
  - 34 signal bill-days lead to 17 trades.

## E6 CMB-1 (H1 `CMB-1/H1/issue10`)

| item | value |
|---|---|
| events / trades | 182 events; 170 trades (11 lost to early closes, 1 to the spike rule) |
| gross / net per trade | 0.38 / 0.32 bp; hit rate 56%; mean hold 9.8 sessions |
| daily mean net | 0.073 bp, about USD 218/day at 3k DV01 |
| floored SE | 0.110 bp (the iid SE binds) |
| **gate 1: t ≥ 2** | **t = 0.66: FAIL** |
| gate 2: regime | 2018 +5.6, 2019 +10.2, 2020 +38.8 bp; ex Mar-Apr 2020 +59.0 bp: pass |
| gate 3: gross ≥ 3× round trip | 6.5×: pass |
| **gate 4: delay** | delayed gross +0.06 bp, but session-one share 0.53 > 0.50: **FAIL** |
| **gate 5: cost stress** | **−0.39 bp/day: FAIL** (funding at SOFR + 10 bp costs about 2 bp per trade, because short bills carry little DV01 per dollar) |
| book track | not flagged (more than t fails); correlation with EOM-1 −0.06 |

- **By entry year:** 2018 has 2 trades, 2019 has 6, 2020 has 162 (net 0.24 bp each).
- **New vs reopened CUSIPs:** 51 new at 0.30 bp net; 119 reopened at 0.33 bp net.
- **Legs:** CMB +1.74 bp, hedge −1.36 bp per trade; daily leg correlation −0.71. Level beta is about 0.
- **Mean cumulative gross path:** never above 0.35 bp.
- **Stress variants:** desk-only stress is +0.06 bp/day; symmetric funding stress is −0.87 bp/day.

## Doubts
1. **E5 power and concentration.** E5 has 17 trades, 65% of them in 2020, and half its net comes from one day (2020-03-18). t = 1.04 is barely above the 1.0 book-track bar. Its level beta is non-trivial and the hedge is weak. I would not treat the flag as evidence of a sleeve.
2. **E5 per-bill z.** Reading the z as the bill's own 60-session history excludes most new 26-week bills. The rule was fixed before returns; a pooled or constant-maturity z would be a new card.
3. **Clock mismatch.** SR3 legs are marked at the about-15:00 settlement while bills are at 15:30. This adds noise to the hedge.
4. **R3a came after the first run.** It is a data-convention fix, not a rule change, and both verdicts are the same under either convention. The data report's "bills are T+0" should be corrected for EOD prices.
5. **CMB-1 daily marks near maturity.** With 0-3 days left the yield test fails, so marks are carried forward and accrual lands on the exit day. Trade totals are unaffected, but daily variance rises (the best day is 88% of net), which biases t down.
6. **Bill sizing and costs.** 3k DV01 on a two-week CMB is about USD 0.8 bn notional. The desk-v1 2-year bucket for bills is the file's ruling, not a measured bill cost.
7. **Hedge sizing.** The SR3 hedge uses fractional contracts and is never rebalanced, so its DV01 drifts as the accruing contract decays.
