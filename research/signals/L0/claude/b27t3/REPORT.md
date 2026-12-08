# L0 batch 27, card T3 FRNDM-1: do Treasury FRN discount margins revert? (Claude agent)

- **Run:** `claude-r0-20261208`.
- **Window:** cash-lane development only, 2018-01-02 to 2020-12-31.
- **Cost:** `desk-v1`, 2-year bucket.
- **Code:** sha256 `ef42bbea…60a11`.
- **Files:** `run_b27t3.py`, `results.json`, `trials.jsonl` (104 rows), `fig1_cumulative_net.png`, `fig2_dm_series.png`.
- **Not read:** validation and recent.

**Verdict.**
- **H1 (`FRNDM-1/H1/level`)** fails L0 on t (1.11). It is underpowered, with only 10 trades. Read literally, it meets the book-track flag: it fails only t, t ≥ 1.0, every other gate passes, and its correlation with EOM-1 is 0.02. So it goes to Claude's review. I recommend no validation read (see Doubts).
- **S1 (`FRNDM-1/S1/rv`)** is rejected. It fails t, regime, gross ≥ 3× round trip, and cost stress.

## Last date read, per dataset
- FedInvest prices, auctions, MSPD and the EOM-1 proxy: 2020-12-31.
- SOFR/EFFR: 2020-12-30.

## FRN rules, checked against the records
Sources:
- TreasuryDirect FRN page: https://www.treasurydirect.gov/marketable-securities/floating-rate-notes/
- TreasuryDirect pricing page: https://www.treasurydirect.gov/marketable-securities/understanding-pricing/

The pricing page sends readers to 31 CFR 356 Appendix B for the formulas. eCFR blocked automated reading, so I did not read it.

What TreasuryDirect states:
- The index is tied to the high discount rate of the latest 13-week bill auction.
- It resets weekly.
- Interest is applied to par every day and paid every three months.
- The spread is set at the first auction and stays the same for the FRN's life.

What the records show (85 FRN auctions, 2014-2020):
- **Index:** in all 85, the index determination rate equals that 13-week auction's high discount rate.
- **Spread:** all 28 CUSIPs keep one spread across reopenings.
- **Payments:** all 85 are quarterly.
- **Index as a money-market yield:** I checked this with a known-answer test. My price formula reproduces the high price of all 57 reopening auctions (2014-2020) to within 1.5e-6 per 100. That uses the auction's index rate, converted to a money-market yield (actual/360), and its high discount margin.
  - A separate scratch check, outside the run script, used other forms of the index: the investment rate is off by up to 5.6e-5 and the discount rate by up to 2.4e-5.
  - So the index is the money-market yield.
- **When a new index starts:** 90% of the FRN rate changes printed by FedInvest fall on the first session after a 13-week auction. That matches "applies from the day after the auction".
- **FedInvest's printed rate:** it tracks the bill's investment rate plus the spread (median gap 0.2 bp), not the money-market yield (median gap 2.7 bp). I used Treasury's money-market-yield rule, not the printed rate.
- **Two-business-day lockout:** this comes from the rule as I know it; the records cannot check it. Changing the lockout reading moves DM by less than 1e-11 bp, because the clean price hardly depends on accrued interest.

## Rulings (fixed in the script before any return)
1. **Reads.**
   - Prices come from the cash-lane reader, which refuses later dates.
   - Bill auction times come from `cash.auctions()`.
   - That reader has no 13-week high rate and no FRN spread. So I read both from the same Fiscal Data raw snapshot, read-only, with auction dates up to 2020-12-31 (asserted).
2. **FRN rules.**
   - Index: the money-market yield of the latest 13-week auction, applied from the next calendar day.
   - Coupon: max(index + spread, 0) a day, on actual/360.
   - Payments: quarterly, at month-end.
   - Lockout: from the second business day before payment, the index of the day before applies.
3. **Price and DM.**
   - The current period's cash flow is accrued interest plus the projected coupon. The first period is discounted by 1 + (i+m)·r1/360 and each later one by a further 1 + (i+m)·d/360.
   - DM is solved from the 11:30 `buy_px` (signal) and the 15:30 `eod_px` (marks), with T+1 settlement.
   - i is the latest 13-week result public by 13:00 New York.
   - Spread DV01 is a one-bp bump of DM.
4. **Universe.**
   - FRNs with a survey price and at least 3 months to maturity.
   - `dm_mean` is their equal-weighted mean DM.
   - `dm_z` uses the previous 60 sessions only (today is excluded).
   - `res_z` is each FRN's 60-session z of its residual from a daily OLS of DM on remaining years.
5. **Spike rule** (batch 20, applied to DM).
   - An entry needs |eod DM − buy DM| ≤ 10 bp.
   - A failing exit moves to the first passing session within 3 sessions.
   - No entries on early-close days.
   - In practice the rule never failed.
6. **H1.**
   - At most one trade open at a time.
   - Enter when dm_z ≥ 2, buying the FRN with the most remaining maturity among those with at least one year left.
   - Exit at dm_z ≤ 0.5 or after 10 sessions.
   - No entry whose exit would fall after the window ends.
7. **S1.**
   - One new trade a day: the largest res_z ≥ 2 not already held.
   - Short the FRN nearest in maturity, at equal spread DV01.
   - Hold 10 sessions.
8. **P&L and units.**
   - Size: USD 3k of spread DV01; results are in bp of that.
   - Daily P&L = change in clean price + interest accrued between settlement dates − entry dirty price × SOFR (EFFR before 2018-04-02) on ACT/360.
   - Shorts earn general collateral minus the SOMA fee above 5 bp (as in 18c).
   - Daily and trade P&L conserve to 1e-9 (asserted).
9. **Costs.** desk-v1, 2-year bucket. Each order is costed at its own spread-DV01 size. No order fell outside the fitted range.
10. **Gates.**
    - Batch 18b items 1, 3, 4 and 5, plus batch 20's regime item.
    - Fewer than 100 trades means underpowered.
    - The book track is as in batch 20.
    - Stress: desk-v1 doubled, and SOFR + 10 bp on long legs.

**Amendments made after the first run errored (no returns had been computed at that point):**
- **R8a:** the last session (2020-12-31) has no published SOFR inside the window, so its nights carry the previous night's rate.
- **Delayed-list fills:** entries in the delayed list fill at their own eod price.

One diagnostic, the universe-change count, was added after the results were seen. It changes no rule.

## Round trips (stated before returns; mean per trade, bp of the 3k spread DV01)
| card | round trip |
|---|---|
| H1 (one FRN, two orders) | 0.033 bp |
| S1 (four orders) | 0.065 bp |
| one bond at 3k, entry and exit (nominal) | 0.034 bp |

## H1 `FRNDM-1/H1/level`
| item | value |
|---|---|
| trades | 10 (underpowered). By entry year: 2018 4, 2019 4, 2020 2. All bought the newest FRN |
| gross / net per trade | 1.84 / 1.81 bp. Hit rate 80%. Mean hold 8.7 sessions. 2 exits by z |
| daily mean net | 0.024 bp (about USD 72 a day). Floored SE 0.022 (NW21 binds) |
| **gate 1: t ≥ 2** | **t = 1.11: FAIL** |
| gate 2: regime | 2018 −4.6 bp, 2019 +5.6 bp, 2020 +17.1 bp. Without Mar-Apr 2020: +1.05 bp. Pass, but only just |
| gate 3: gross ≥ 3× round trip | 55×: pass |
| gate 4: delay | delayed gross +1.32 bp per trade; session-one share 0.36: pass |
| gate 5: cost stress | +0.021 bp a day: pass |
| book track | fails only t, t ≥ 1.0, EOM-1 correlation +0.016 (+0.14 on the 15 joint days): **flagged** |

- **Concentration:**
  - March-April 2020 (2 trades) holds 94% of net.
  - The best day is 51% of net; the best trade is 50%.
  - Without the best trade, net is 1.00 bp per trade.
  - Leave-one-year-out t: without 2018, 1.50; without 2019, 0.78; without 2020, 0.13.
- **Exposure:** gross P&L has a beta of −0.15 bp per bp to the 2-year note yield. Net t after removing it is 0.57.
- **Impulse:**
  - Mean DM rises about 4 bp over the 20 sessions before entry.
  - It falls 0.8 bp on day 1, then drifts down to −1.2 bp by day +20.
  - A fixed 20-session hold earns +2.6 bp gross.

## S1 `FRNDM-1/S1/rv`
| item | value |
|---|---|
| trades | 70 (underpowered) |
| gross / net per trade | 0.090 / 0.025 bp (long leg +0.56, short leg −0.47) |
| t | 0.11: fail |
| regime | 2018 +4.4, 2019 −0.1, 2020 −2.6 bp: fail |
| gross / round trip | 1.4×: fail |
| delay | pass (session-one share 0.01) |
| cost stress | −0.063 bp a day: fail |
| EOM-1 correlation | 0.03 |

## Descriptives (development)
| year | mean DM (bp) | sd | min..max | newest FRN mean DM | FRNs listed / in universe / ≥1 year | sessions with dm_z ≥ 2 |
|---|---|---|---|---|---|---|
| 2018 | −2.5 | 1.5 | −4.9..4.6 | 3.0 | 7.9 / 7.0 / 4.0 | 25 |
| 2019 | 11.9 | 5.3 | 3.8..20.4 | 18.1 | 8 / 7.0 / 4.0 | 31 |
| 2020 | 5.5 | 3.7 | 2.0..18.5 | 9.3 | 8 / 7.0 / 4.0 | 2 |

- **Survey DM against auction DM:** on 25 reopening days, survey DM minus auction high DM averages −1.0 bp (sd 1.5, at most 4.2).
- **Bill supply (MSPD, unmatured bills, monthly, 34 months):**
  - correlation with dm_z monthly mean: −0.19;
  - with dm_z at month-end: −0.21;
  - with the month's DM change: −0.32;
  - with dm_z against the previous month's supply change: −0.23;
  - with the month's DM change, excluding March-June 2020: −0.02.

  The sign is the opposite of what the card's mechanism predicts (heavy bill supply should widen DM).

## Doubts
1. **DM mixes in rate expectations.** DM is solved with a flat index, so it soaks up the expected path of bill rates. Mean DM rose through 2019 as rate cuts were priced. dm_z ≥ 2 therefore partly signals cut expectations, not only money-fund selling.
2. **Composition jumps.** The cross-sectional mean jumps when a new FRN enters or an old one drops below 3 months (25 such sessions). 9 of the 58 dm_z ≥ 2 days, and 2 of the 10 entries, fall within 3 sessions of such a jump.
3. **One episode.** The only clear gain is March 2020, two trades during money-fund stress. That fits the card's story, but it is one event.
4. **Clock.** On Monday auction days the 11:30 survey comes minutes before the 11:32 result. I followed the card and used the index known at 13:00.
5. **Lockout and P&L.** The lockout reading does not change DM. It could shift accrual by about two days' rate difference on a trade that spans a payment date. I did not measure this trade by trade.
6. **Cost.** desk-v1's 2-year bucket for FRNs is a ruling, not a measured FRN cost. FRNs trade less than notes.
7. **Raw data.** The bill high rates and FRN spreads come from the raw Fiscal Data snapshot, not the project reader, which lacks them.

## Verdict
- **H1:** rejected at L0 on t (1.11). It is underpowered (10 trades). The book-track flag is met literally.
- **My recommendation for Claude's review:** do not read validation. The case against:
  - 10 trades;
  - 94% of net from March-April 2020;
  - 2018 negative;
  - t 0.13 without 2020 and 0.57 after removing the 2-year yield exposure;
  - the bill-supply correlation has the wrong sign;
  - DM mixes in expected bill-rate cuts.
- **S1:** rejected at L0.
