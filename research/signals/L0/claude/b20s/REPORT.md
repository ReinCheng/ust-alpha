# L0 batch 20, cards E1-E4: development screen (Claude, run claude-r0-20261208)

Window: cash-lane development, 2018-01-02 to 2020-12-31. Cost: desk-v1 at USD 3k DV01 per cash position. P&L is in yield bp per unit of the main bond's DV01; USD = bp x 3,000.

## Last date read per dataset
- FedInvest prices: 2020-12-31.
- Futures 15:30 marks: 2020-12-31.
- Basis table (CTD DV01): 2020-12-31.
- Funding rates: effective date 2020-12-30.
- Auction records: auction date up to 2020-12-31. Some December 2020 auctions list issue dates in January 2021; no entry uses them.
- SR3 strip: 2020-12-31.
- The security master was not read.
- The survey calendar matches weekdays minus bond holidays exactly.

## Rulings (frozen in the script before any return; R8b added after the costs-only run, before any return)
1. **Data bounds.** Readers stop at 2020-12-31. Auctions are read only up to that date. The security master is not read because it lists later issues.
2. **Calendar.** Sessions are the FedInvest survey dates. ME is the last session of a calendar month. ME±k and all holds count sessions.
3. **"Has a price on day d"** means a positive buy price released by 13:00 New York on d. Entry also needs the 18b spike-checked 15:30 price, or there is no trade.
4. **New issues** are first issues only: note or bond, not a cash-management bill, tenor 2/3/5/7/10/20/30. The four 2019 auctions that reopened 7-year notes as 2-year or 5-year are not new issues; this is the library's on-the-run convention.
5. **E1.** Issue date in month m and a price on ME-5. H1 holds ME-5 to ME; S1 holds to ME+3. Bracket hedge.
6. **E2.**
   - A note leaves in the calendar month of (maturity - 1 year + 1 day), the first month it has under a year left.
   - Universe: non-callable fixed-coupon FedInvest notes and bonds.
   - H1 holds ME to ME+5, hedged with ZT alone at the CTD-DV01 ratio.
   - S1 is a short from ME-5 to ME at general collateral, ZT-hedged, diagnostic only and an upper bound.
7. **E3.** Reopenings of original 10-, 20- and 30-year notes and bonds. H1 enters on the issue date and holds 10 sessions. S1 enters on the auction date and holds 5.
8. **E4.** Entry on the first priced session. Exit at the earlier of 20 sessions (S1: 10) and the next same-tenor new issue's auction date.
   - 8b. Events count only if they fall inside the window. An E4 issue must be issued on or after 2018-01-02 and priced within five sessions.
9. **Entries and exits.**
   - Entries only on full sessions; early closes are skipped.
   - An exit due on an early close moves to the next full session.
   - No trade whose exit would fall after 2020-12-31.
   - Trades of one card may overlap, each at 3k DV01.
10. **Futures DV01.**
    - It is the basis-table CTD DV01 of the contract held after the mark (the next contract on roll days).
    - Source order: the same day's 11:30 snapshot if released by 13:00, else the previous session's 15:30 snapshot, else the synthetic CTD.
    - Use was 96-99% same-day, 1-26 sessions per root from the previous snapshot, and 6 sessions per root synthetic.
11. **Costs.** Desk-v1 per order at its own size and bucket; rolls inside a hold cost two orders. The SR3 diagnostic uses 0.5 bp per order.
12. **Cost stress.** Every order at twice desk-v1, and long cash funded at +10 bp on every night, including EFFR nights. The 18b half-spread stress is reported as a diagnostic.
13. **Gates.**
    - Net daily mean above zero with t >= 2, where the SE is the largest of iid, NW lag 10 and NW lag 21, over all sessions.
    - Net sum positive in at least 2 of the 3 years, and positive without March-April 2020.
    - Gross per trade at least 3x the round trip.
    - The one-session-delayed trade list keeps a positive mean gross, and session 1 carries at most 50% of the mean gross.
    - Stressed net above zero.
    - Fewer than 100 trades is "underpowered".
14. **EOM-1 reference** for the book-track check: long ZN or ZF front, ME-3 to ME at the 15:30 marks. |corr| is the largest of the full-sample and joint-active-day correlations. On this replica EOM-1 makes about USD 516 (ZN) and 543 (ZF) a day.
15. **E1 size diagnostic.** Issue size over the outstanding nominal par with at least a year left at ME. This is a proxy; Fed holdings are not removed.

## Round trips (stated before returns; mean per trade)

| Card | Trades | Round trip (bp) |
|---|---:|---:|
| IDXIN-1 H1 | 86 | 0.082 |
| IDXIN-1 S1 | 86 | 0.086 |
| IDXOUT-1 H1 | 131 | 0.070 |
| IDXOUT-1 S1 | 148 | 0.082 |
| REOPEN-1 H1 | 51 | 0.076 |
| REOPEN-1 S1 | 54 | 0.075 |
| NEWISS-1 H1 | 155 | 0.080 |
| NEWISS-1 S1 | 156 | 0.076 |

By cash bucket the round trip runs 0.07 (2-5 year) to 0.13 (30-year) bp.

Hedge fallbacks to a single future:
- **E1:** 22 of 86 (11 at the curve end, 8 with duration outside the bracket, 3 with a hedge order below the fitted size).
- **E3:** 32 of 51.
- **E4:** 33 of 155.

## H1 results

| Card | Trades | Gross / net bp per trade | Daily net bp | USD/day | Floored t | Failed gates | Verdict |
|---|---:|---|---:|---:|---:|---|---|
| E1 IDXIN-1 | 86 | 0.47 / 0.39 | 0.045 | 134 | 0.73 | t | reject, underpowered |
| E2 IDXOUT-1 | 131 | 4.07 / 4.00 | 0.699 | 2,097 | 2.37 | none | passes as written; mechanism doubtful |
| E3 REOPEN-1 | 51 | 0.13 / 0.055 | 0.004 | 11 | 0.16 | t, regime, gross 3x, stress | reject, underpowered |
| E4 NEWISS-1 | 155 | 0.33 / 0.25 | 0.051 | 153 | 0.15 | t, stress | reject |

### E1 IDXIN-1 (H1 `me5`)
- **Gates:**
  - Regime passes: net sums -1.9 / +9.7 / +25.6 bp in 2018 / 2019 / 2020, and +9.3 without March-April 2020.
  - Gross is 5.7x the round trip.
  - Delay passes: delayed gross is 0.61 bp; session-one share is 30%.
  - Stress passes: +0.029 bp a day.
- **By year (net per trade):** -0.10, +0.25, +1.01.
- **By tenor (net per trade):** 3y +0.59 (33 trades), 7y +0.54, 5y +0.48, 30y +0.23, 10y +0.13, 2y +0.02.
- **Issue-size terciles (net per trade):** small +0.22, middle +0.49, large +0.46. Correlation of size with net is 0.05.
- **EOM-1:** max |corr| 0.15.
- **Book track:** no, because t is under 1.0.
- **S1 (`me3post`):** net 0.52 bp per trade, USD 180 a day, t 0.95. It fails on t only.

### E2 IDXOUT-1 (H1 `post5`)
- **Gates:**
  - SE: the floor is set by NW lag 10.
  - Regime: net sums +42.6 / +208.4 / +273.4 bp by year, and +330.4 without March-April 2020.
  - Gross is 58x the round trip.
  - Delay: delayed gross is 2.47 bp; session-one share is 39%.
  - Stress: +0.65 bp a day. The 18b half-spread stress is +0.027.
- **By year (net per trade):** +0.99, +4.63, +6.36.
- **By tenor (net per trade):** 2y +4.71, 3y +3.38, 5y +3.46, 7y +4.41, 10y +5.08, 30y +2.38.
- **March-April 2020** is 37% of net.
- **EOM-1:** full-sample correlation -0.015; joint-day correlation -0.65 on 28 days. This does not matter for the verdict because the card passes L0.
- **Diagnostics (these decide my view):**
  - Leg split: the cash note gains +5.06 bp and the ZT hedge loses -0.99 bp.
  - **SR3-hedged (registered diagnostic, 118 trades from June 2018):** gross +0.40 bp and net -0.63 bp per trade, against +4.54 bp ZT-hedged on the same trades.
  - **Unregistered placebo** (notes with 1.25-2 years left, same ME to ME+5 windows, ZT hedge, 1,199 trades): gross +0.85 bp, net +0.79 bp, t 2.07. Its cash leg is only +0.26 bp.
  - **S1 short ME-5 to ME:** +2.5 bp net, EOM-1 |corr| 0.78. The cash leg is -2.8 and the long ZT leg +5.4, so this is the month-end futures bid.
- **Reading:** the 1-year note rallies against ZT on both sides of month end and in the cutting years. Against a hedge matched to its maturity there is nothing left. So H1 is mainly a 1y-vs-2y front-end steepener (bull steepening in 2019-2020) plus carry, not a forced-sale rebound.

### E3 REOPEN-1 (H1 `settle10`)
- **Gates:**
  - Regime fails: net sums -3.4 / +5.8 / +0.4 bp by year, but -1.7 without March-April 2020.
  - Gross is only 1.7x the round trip.
  - Delay passes: delayed gross 0.08 bp; session-one share 34%.
  - Stress fails: -0.004 bp a day.
- **By tenor (net per trade):** 10y -0.02, 20y -0.32, 30y +0.19.
- **S1 (`auction5`):** net 0.03 bp, t 0.04, session-one share 220%. It fails every gate.

### E4 NEWISS-1 (H1 `first20`)
- **Gates:**
  - SE: the iid SE sets the floor (0.347, against 0.114 for NW lag 10), because March 2020 has large swings.
  - Regime: net sums -17.7 / +36.0 / +20.0 bp by year, and +25.3 without March-April 2020.
  - Gross is 4.1x the round trip.
  - Delay: delayed gross 0.18 bp; session-one share 46%.
  - Stress fails: -0.0025 bp a day.
- **By tenor (net per trade):** 2y +0.46, 3y +0.35, 5y +0.20, 7y +0.24, 10y -0.38, 20y -1.10, 30y +0.50.
- **EOM-1:** max |corr| 0.14. No book flag.
- **S1 (`first10`):** net 0.52 bp per trade, USD 323 a day, t 0.94. It fails on t only, and t is under 1.0.

## Book-track flags
None. E1 and E4 fail t with t under 1.0, and E3 fails several gates.

## Doubts
1. **E2 passes on the letter of the gates, but the mechanism fails the card's own SR3 diagnostic.** The ZT hedge leaves a front-end curve position that paid in the 2019-2020 cuts. Under the batch file, a pass first needs an independent second screen. I would treat E2 as not established until it is re-screened with a hedge matched to its maturity (SR3, or 1-year bills).
2. **March 2020 matters.** It is 37% of E2's net, and it widens E4's daily variance.
3. **FedInvest end-of-day prices for notes under one year are untested.** A 1/128 price step is about 0.8 bp of yield on a 1-year note.
4. **The SR3 diagnostic is approximate.** SR3 settles at about 15:00 New York against 15:30 cash. The data starts May 2018. The front stub's share of the hedge is spread over the forward contracts.
5. **Smaller items:**
   - The 18b capped-book figure was not computed.
   - New on-the-run longs are financed at general collateral, not the special rate. That understates E4's return.
   - The four 2019 reopenings of 7-year notes as 2-year or 5-year are not treated as new issues.
   - The book-track correlation uses an EOM-1 replica at 15:30 marks, not the study's 15:00 clock.
