# L0 batch 20, cards E7 SECLEND-1 and E8 HUMP20-1 (Claude agent Q, run claude-r0-20261208)

Cash-lane development window 2018-01-02..2020-12-31 only. Cost is desk-v1 at USD 3k DV01. Pre-registration: `batch_2026-12-08_b20_flows.md`, with the 18b rules it references.

## Last date read per dataset
- FedInvest prices: 2020-12-31.
- Auction state: last auction date 2020-12-29.
- Futures marks (11:30 and 15:00-15:30): 2020-12-31.
- Basis v1: 2020-12-31.
- SOFR/EFFR: 2020-12-30.
- SOMA lending: 2020-12-31.
- EOM-1 ledger: 2020-12-31.

Nothing dated 2021 or later was read. No pre-2018 warm-up was used.

## Rulings (frozen in the script and saved to results.json before any return was computed)
1. **R1 Data.** Only development-window data, read through the cashrv readers and the basis/SOMA partitions for 2018-2020. Every lookback starts inside the window.
2. **R2 E7 universe.** The 18b 13:00 eligibility, including the stale filter, with the on-the-run, first off-the-run and when-issued exclusions removed.
3. **R3 Lending demand.**
   - Demand is the sum of par accepted in that day's "Securities Lending" operations published by 13:00 New York. Extensions are not counted. Rows posted after 13:00 never enter.
   - A day with no operation published by 13:00 has undefined demand for every CUSIP.
   - A CUSIP that exists that day (FedInvest row) but was not lent has demand 0.
4. **R4 Surge.** The 90th percentile uses linear interpolation over the previous 60 sessions, with today excluded and at least 40 defined values. Signal when demand is strictly above it and at least USD 1bn.
5. **R5 E7 orders.**
   - All signals are entered, with no daily cap. A CUSIP already held, including on its exit day, is skipped.
   - Hold 5 sessions. No entries on early closes. A trade whose exit falls after 2020-12-31 is not entered.
   - Accounting follows 18b.
6. **R6 Hedge DV01.**
   - Futures DV01 is the basis-table CTD DV01 of the contract held into the next session (on a roll day, the next contract). Source order: the EOD snapshot, then the 11:30 snapshot, then a carry-forward from the same contract. Conversion: USD DV01 / face x 10,000.
   - The 11:30 stale-filter marks keep the library DV01.
   - The 18b bracket code is used unchanged. It still picks the neighbouring future from the library's CTD-maturity map.
7. **R7 Costs.**
   - Every order is costed at desk-v1 with its own size and bucket, and each interior futures roll counts as 2 orders.
   - Each E8 basket bond carries 3k/N DV01. Each of its orders is charged the larger of the 3k-order rate and the rate at its own size (when that size is inside the fitted range). Nothing is extrapolated.
8. **R8 Cost stress.** All costs doubled on every date, and long cash funded at SOFR + 10 bp.
9. **R9 Gates.** As registered.
   - The SE is the floored max(iid, NW10, NW21), with flat days included.
   - Regime gate: net positive in 2 of the 3 years, and positive without March-April 2020.
   - Delay gate: the same legs shifted one session. A shifted trade that cannot fill counts as 0. The session-one share fails when full-hold gross is 0 or below.
   - A card with fewer than 100 trades is underpowered.
10. **R10 Book track.** Flag when the card fails only on t, has t >= 1, and |correlation with the EOM-1 ledger| < 0.3. EOM-1 counts as 0 on survey days where it has no row.
11. **R11 E8 sector residual.** The 18b NSS fit (OTR, first off-the-run, when-issued and stale bonds out). Sector residual = mean residual of bonds with 17-22 years left. It is undefined with fewer than 3 bonds.
12. **R12 E8 z-score.** z over the previous 120 sessions, needing at least 80 values, with today excluded.
13. **R13 E8 entry.** Buy an equal-DV01 basket of USD 3k DV01 in total. A bond that fails the entry spike check is dropped and the rest are reweighted. Fewer than 3 bonds left: no trade.
14. **R14 E8 exit.**
    - Exit at the first later session with z <= 0.25, or at 20 sessions, whichever comes first.
    - The 18b joint exit-mark rule applies across all legs.
    - One trade at a time, and no re-entry on the exit day.
15. **R15 E8 hedge.** TN and UB shares that match the basket's total DV01 and its DV01-weighted duration, fixed at entry. If that is not possible, no trade.
16. **R16 Mirror short (diagnostic only).** Short at general collateral, which is an upper bound. Also reported with the SOMA fee above 5 bp charged.
17. **R17 Units.** bp of yield per USD 3k DV01. USD per day = bp per day x 3,000.

## Round trips (stated before returns)
- **E7 by hedge bucket, bp per trade:**

  | Bucket | Round trip (bp) |
  |---|---|
  | ZT | 0.076 |
  | ZF | 0.067 |
  | ZN | 0.082 |
  | TN | 0.070 |
  | ZB | 0.077 |
  | UB | 0.088 |
  | All | 0.079 (0.076 orders + 0.003 rolls) |

- **E8 basket:** 0.086 bp per trade.
- **E8 mirror:** 0.087 bp per trade.

## E7 SECLEND-1 H1 (surge5): rejected at L0
- **Trades:** 369 signals became 146 trades. 211 were skipped because the CUSIP was already held, 11 because of early closes, and 1 for the window end.
- **Per trade:** gross -0.0004 bp, net -0.079 bp.
- **Daily net:** -0.0154 bp, which is **-USD 46 per day** at 3k DV01.
- **Gates:**
  1. t = -0.11 (SE floor 0.146, iid binding). **Fail.**
  2. Net by year: 2018 -7.0 bp, 2019 +5.2 bp, 2020 -9.7 bp. Without March-April 2020: -10.3 bp. **Fail.**
  3. Gross / round trip = -0.005x. **Fail.**
  4. Delayed gross is +0.026 bp per trade, but the session-one share is undefined because full-hold gross is not positive. **Fail.**
  5. Stressed daily net is -0.035 bp. **Fail.**
- **Diagnostics:**
  - On-the-run group: 63 trades, gross +0.011 bp. Off-the-run: 83 trades, gross -0.009 bp.
  - In every bucket the cash leg and the hedge cancel. Gross ranges from -0.21 to +0.29 bp per trade.
  - Level beta 0.09, slope beta -0.13. Net after removing level and slope is +0.037 bp per day, t 0.19.
  - Correlation with the basis proxy is 0.23.
  - The impulse path is +0.32 bp at session 1 and about 0 by session 5, with bands that include 0.
  - Correlation with EOM-1 is -0.01.
  - 96 of 146 trades fell back to a single future: 49 at the curve end (UB bucket), 44 with duration outside the bracket, 3 with a hedge order outside the fitted range.
- **Book track:** no.

## E8 HUMP20-1 H1 (z175): rejected at L0, underpowered
- **Trades:** 7, with an average of 14 bonds per basket. The mean TN share of the hedge is 0.40.
- **Holding:** mean hold 11.4 sessions. 5 trades exited early on z.
- **Per trade:** gross +0.252 bp, net +0.166 bp.
- **Daily net:** +0.0015 bp, which is **USD 4.6 per day**.
- **Gates:**
  1. t = 0.33. **Fail.**
  2. Net by year: 2018 +0.26 bp, 2019 -0.95 bp, 2020 +1.85 bp. Without March-April 2020: +0.34 bp. **Pass.**
  3. Gross / round trip = 2.93x. **Fail** (just under 3x).
  4. Delayed gross +0.164 bp per trade (6 of 7 trades filled). Session-one share 0.40. **Pass.**
  5. Stressed daily net +0.0004 bp. **Pass.**
- **Diagnostics:**
  - The best day is 96% of net. March-April 2020 is 70% of net. Without 2020, the daily mean is negative.
  - Level and slope betas are about 0.
  - The 17-22 year sector residual jumps about 0.5 bp at entry and is mostly gone within 3 sessions.
  - The mirror short loses: 12 trades, net -0.71 bp per trade, t -1.05. The SOMA fee on those bonds is about 0.
  - Correlation with EOM-1 is 0.01.
- **Book track:** no. It fails on both t and the 3x-cost gate.

## Doubts
- **The E7 hedge is mostly a single future.** The 18b bracket rule falls back on 66% of trades. Most signals are long bonds, which sit beyond the UB CTD or outside the duration bracket. The result is then a long-bond-versus-UB basis position. The verdict does not depend on this: gross is zero in every bucket.
- **E8 has only 7 trades.** Its numbers are descriptive.
- **FedInvest EOD is a survey valuation, not a fill.**
- **The CTD DV01 uses the same-session 15:30 cash price.** That price is published the next day, which matches the 18b sizing rule. Six sessions per root had no basis row and used a carried value.
- **E7 has no warm-up before 2018.** This costs early-2018 signals.
