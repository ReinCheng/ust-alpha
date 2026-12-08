# L0 batch 27, card T2 BILLTAX-1 (Claude agent)

Run `claude-r0-20261208`. Cash-lane development window 2018-01-02 to 2020-12-31. Cost ID `desk-v1`. Code sha256 `76733685…b5c1`.

Files are in `research/signals/L0/claude/b27t2/`: `run_b27t2.py`, `results.json`, `trials.jsonl` (371 rows), `fig1_event_net.png` (net per event, tax dates against placebo dates) and `fig2_spread_path.png` (mean spread against days to D).

**Verdict: rejected at L0.** H1 loses money on tax dates (t −3.49 across tax dates). The placebo dates lose about the same. Every batch 20 gate fails. Validation (2021-2022) and recent (2023-2024) were **not read**.

## Rulings (fixed in the script before any return)
1. **Windows.** Development runs first. Validation and recent are read once each, and only if development passes. 2025 and later are never read.
2. **Dates.** D is 15 April, 15 June, 15 September and 15 December. D is not moved when it falls on a weekend. Placebo dates are the 15th of the other eight months. An event counts only if its whole schedule lies inside the window, so the January 2018 placebo for H1 drops out.
   - **2a** (added after a crash in the round-trip step, before any return was seen): no exit on the window's last session, because its financing night lies outside the window.
3. **Clock.** Decisions are made at 13:00 New York.
   - They use that day's 11:30 survey `buy_px` and each bill's first issue date from the auction table.
   - Execution is at the same day's 15:30 `eod_px`.
   - A bill is selected only if it has a survey price that day. This is a calendar trade, so there is no signal look-ahead.
4. **Yields.** Money-market yield (ACT/360), the batch 20 convention. The card's "bond-equivalent" would scale every spread by 365/360 and change no sign.
   - `eod_px` uses T+1 day counts. The data check confirms this: the median EOD-minus-survey gap of 3-30 day bills is +0.50 bp under T+1 and −8.2 bp under T+0.
5. **Spike rule** (batch 20 R4, 10 bp).
   - Entry needs every leg usable and a full session. If not, it moves up to three sessions later; otherwise the event is skipped.
   - The exit moves up to three sessions if a leg fails the check, but never past the limit in ruling 7.
6. **H1 legs.** Selection happens at the first session on or after D−40 that falls after the pre bill's first issue date.
   - Pre bill: the latest maturity in [D−7, D−1].
   - Post bills: the two earliest maturities in [D+7, D+35].
   - Long the pre bill at USD 3k DV01. Short each post bill at USD 1.5k DV01. I read "sell the post bills" as equal DV01 shares, because the literal extrapolation weights would make one post bill a long.
   - Sizes are static (no rebalancing).
7. **H1 exit.** The last session on or before the pre bill's maturity minus 5 days. The limit is maturity minus 2 days.
8. **S1 legs.**
   - Long the nearest post bill from D+1. Short the bill maturing 28-42 days later, nearest to +35 days. Both legs are 3k DV01.
   - Exit at min(D+15, maturity minus 5 days). The nearest post bill always matures before D+15, so the card's D+1..D+15 hold cannot be kept as written.
   - S1b is an unregistered diagnostic: long the first bill maturing in D+20..D+35, held to D+15.
9. **Control.** The same construction on the placebo dates.
10. **Financing.**
    - Settlement is T+1. Longs pay and shorts earn general collateral (SOFR, EFFR before 2018-04-02), ACT/360.
    - Shorts also pay the SOMA lending fee above 5 bp when it is published by 13:00 (as in 18c).
11. **Costs.**
    - desk-v1, bucket UST2YR, one order per leg at entry and one at exit, each at its own size.
    - Orders below the fitted size range are charged the bp cost of the smallest fitted size. There were 314 such order evaluations, mostly exits of decayed bills.
12. **Units.** bp of the 3k entry DV01, marked to market daily. Daily and trade sums must agree to 1e-9; the script asserts this.
13. **L0 rule.** H1 passes only if all of these hold:
    - t across tax dates ≥ 2.0;
    - placebo mean net ≤ 50% of the tax mean net;
    - the batch 20 gates: regime, gross ≥ 3× round trip, delay with session-one share, and cost stress (desk ×2, longs at SOFR + 10 bp).
14. **Book track** as in batch 20. EOM-1 comes from `screen.reference.eom1_mtm`. Its futures development and validation streams are clipped to the 2018-2020 cash window.
15. **Bar for validation and recent:** t ≥ 1, both years positive, net without the best two events > 0, gross ≥ 3× round trip, cost stress positive. It was never needed.

Three diagnostics were added **after** the first results. None of them can change the verdict:
- **D1:** FedInvest has no survey price for bills with about 6 days or less to maturity. So the registered H1 exit was usually forced to maturity minus 2 days. D1 exits at the scheduled session's EOD without the spike check.
- **D2:** gross split into GC financing and the rest.
- **D3:** the exit spread is read at the last session where every leg has a survey price.

## Round trips (stated before returns; mean per trade, bp of 3k DV01)
| | orders | round trip | stressed (desk ×2) |
|---|---|---|---|
| one bill, 3k in and out | 2 | 0.034 | |
| H1 (tax) | 6 | 0.032 | 0.064 |
| H1 placebo | 6 | 0.032 | 0.064 |
| S1 (tax) | 4 | 0.048 | 0.097 |
| S1 placebo | 4 | 0.048 | 0.097 |

## H1 `BILLTAX-1/H1/build`: gates (development)
| item | value | result |
|---|---|---|
| trades | 12 of 12 tax dates; mean hold 23.6 sessions | underpowered |
| gross / net per event | −3.44 / −3.47 bp; 1 of 12 events positive | |
| **t across tax dates** | **−3.49** | FAIL |
| placebo mean net | −3.86 bp (23 events, t −3.01); the tax mean is negative | FAIL |
| daily floored t | −0.53 (−USD 167 a day) | |
| regime | 2018 −19.5, 2019 −20.6, 2020 −1.6 bp; without Mar-Apr 2020 −40.3 bp | FAIL |
| gross ≥ 3× round trip | gross is negative | FAIL |
| delay | delayed gross −3.06 bp; session-one share not defined | FAIL |
| cost stress | −12.6 bp per trade (−0.20 bp a day) | FAIL |
| book track | t < 1 and other gates fail; EOM-1 correlation −0.008 | not flagged |

**By event year (net bp per event):** 2018 −4.86, 2019 −5.15, 2020 −0.41.

**Exposure:** gross beta is 0.10 bp per bp of ZT and 0.04 per bp of ZN. The level-residual t is −0.45.

**Concentration:** without the best two events, net is −4.27 bp per event. Leaving one year out gives −2.8 (without 2018), −2.6 (without 2019) and −5.0 (without 2020).

## H1 per tax date (aggregates; spread = pre bill minus interpolated post bills, 11:30 yields)
| D | spread at entry | spread at last survey before exit | net bp |
|---|---|---|---|
| 2018-04-15 | −1.0 | −3.5 | −0.34 |
| 2018-06-15 | −5.0 | −19.0 | −8.86 |
| 2018-09-15 | +6.0 | +4.0 | −1.93 |
| 2018-12-15 | −35.2 | −38.6 | −8.32 |
| 2019-04-15 | +1.0 | −22.6 | −2.22 |
| 2019-06-15 | −4.0 | −26.1 | −5.11 |
| 2019-09-15 | +6.0 | −61.1 | −6.35 |
| 2019-12-15 | 0.0 | −49.1 | −6.91 |
| 2020-04-15 | +2.5 | +4.9 | −1.38 |
| 2020-06-15 | +0.5 | −1.5 | +1.31 |
| 2020-09-15 | +9.5 | −7.0 | −0.54 |
| 2020-12-15 | −1.0 | +4.5 | −1.03 |

The last survey is usually 5 days before the exit; for 2020-04-15 it is 2 days.

## Placebo, mechanism and the financing split
- **The spread does build in yields.**
  - Tax dates: the mean spread change is −16.2 bp (t −2.55; 9 of 12 events negative; median −8.7). Without 2019-09 and 2019-12, both repo-stress months, it is −7.8 bp.
  - Placebo dates: −5.0 bp (t −1.80).
  - In Figure 2 the tax-date spread falls from about 0 at D−30 to about −20 bp at D−20..D−10. The placebo spread stays near −3 to −7 bp.
- **The build does not pay.** Tax gross minus placebo gross is only +0.4 bp per event.
  - The richening comes when the pre bill has one to three weeks left, so its DV01 is small.
  - Matching DV01 puts more notional in the shorter bill, so the book is net long bills financed at GC.
  - H1 GC financing is −37.9 bp per event; the rest is +34.4 bp. Placebo: −44.1 / +40.2.
  - In 2018-2019 bills yielded below SOFR, so this carry costs about 3-4 bp per event on tax and placebo dates alike.
  - The SOMA fee is 0.015 bp per event; 7 of 24 short legs were charged.
- **D1 (exit without the spike check):** −2.84 bp net (t −2.97), against −3.50 bp on the placebo dates. The conclusion is the same.

## S1 `BILLTAX-1/S1/fade` (reported)
- 12 trades, mean hold 4.25 sessions.
- Net −8.88 bp (t −2.69). Placebo −6.80 bp (t −3.80). All gates fail.
- Long a 7-10 day bill at 3k DV01 needs about USD 1 bn of notional, so GC carry dominates: financing −103.7 bp, rest +94.9 bp.
- 2019-09-15 (the SOFR spike) alone is −37 bp. ZT beta is 2.0.
- S1b diagnostic: −4.30 bp (t −2.37).

## Book checks
- Correlation with EOM-1: H1 −0.008, S1 +0.004, on 741 common sessions.
- No book-track flag.

## Doubts
1. **The verdict rests on the financing convention.** A DV01-matched bill pair financed at SOFR carries the bill-minus-SOFR basis on its net notional. A cash-rich treasurer, or a notional-matched book, faces different carry. That would be a new card, not a re-reading of this one.
2. **The yield effect is real-looking but thin.** The tax-date richening (about −16 vs −5 bp) uses an extrapolated interpolation on very short bills. It is concentrated in two 2019 repo-stress events. With 12 events it cannot be separated from funding stress.
3. **FedInvest has no survey prices under about 6 days to maturity.** So the registered exit (5 days before maturity) is rarely checkable. D1 covers this.
4. **The placebo is not clean.** Mid-January individual tax estimates, mid-March business tax dates and mid-month coupon dates (February, May, August, November) are among the placebo dates.
5. **Bill costs are not measured.** desk-v1's 2-year bucket is a ruling for bills. Decayed exit orders sit below the fitted range.
6. **My own rulings.** The equal 1.5k/1.5k post-bill split, the S1 adaptations, keeping D unadjusted for weekends, and the three post-result diagnostics are my calls.
7. **EOM-1 reference data.** It uses the futures validation stream (2019-2020) to cover the cash development window. It is not an input to the card.

## Verdict
BILLTAX-1 H1 is **rejected at L0**:
- t across tax dates is −3.49.
- The placebo loses as much as the tax dates.
- Every gate fails.

S1 is negative as well. Validation 2021-2022 and recent 2023-2024 stay unread for this card.
