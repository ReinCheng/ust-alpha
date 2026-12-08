# L0 batch 25, card K2 FLYCASH-1 (Claude agent, run claude-r0-20261208)

**Verdict: rejected at L0.** The pooled H1 book `FLYCASH-1/H1/z2` fails two gates: floored t (0.36) and gross against round trip (2.5x, below 3x). It is also underpowered (42 trades, under 100). It is not flagged for the book track, because it fails more than t. Validation 2021-2022 and recent 2023-2024 were not read. Nothing from 2025 on was read.

## Rulings (written and saved before any return was computed)

1. **Windows.** Each window is computed alone, with no warm-up from an earlier window. Validation and recent open only after a full development pass; a book-track flag alone does not open them.
2. **Curve.** Each survey day's NSS fit is exactly batch 18b's, using the library code (`ustalpha.cashrv.curve`). Development settles T+1 on the library's development holiday calendar. Later windows would use the same rule, checked against weekdays with no FedInvest price.
3. **Par yields.** Taken from the fitted zero curve, using the GSW par definition: semiannual bond-equivalent yield, whole coupon periods. Tenors are 2, 5, 10 and 30 years.
4. **Flies.** 2s5s10s = 2 x y5 - y2 - y10, and 5s10s30s = 2 x y10 - y5 - y30, in bp. Both are known at 13:00.
5. **z-score.** Measured against the previous 60 survey sessions, today excluded (the house convention of 18b and batch 20). It needs at least 50 values.
6. **Direction.** z > +2 sells the fly yield: long the body future, short both wings. z < -2 does the reverse. "Long fly" in this report means long fly yield.
7. **Sizes.** One unit is USD 3k DV01 per wing; the body is one 6k order. Both sizes are inside desk-v1's fitted range.
   - Contract DV01 is the basis table's CTD futures DV01 for the contract held into the next session.
   - Only rows released by 15:30 that day are used, so in practice that day's 11:30 row. The same-day EOD row is released the next day and is never used.
   - Contract counts are fixed at entry. A roll carries the count to the next contract and costs two orders on that leg.
8. **Clock.** Decisions at 13:00, fills at the 15:30 futures marks. A "full session" is not an early close and has marks and DV01 for all three legs. Entries happen only on full sessions.
9. **Entry.** One open trade per fly. No re-entry on the session of the previous exit. An entry whose 10-session time exit falls outside the window is not taken (3 such cases).
10. **Exit.** Exit when |z| <= 0.5, or when z has changed sign since entry (the fly crossed its mean between two surveys; counted separately). Otherwise exit on the 10th survey session after entry. The fill is at the first full session on or after the due day.
11. **Costs.** desk-v1 per order at each leg's own size. The body counts twice per unit. Rolls cost two orders per leg. The stress doubles every cost on all dates; there is no funding leg because the trade is futures only.
12. **Units.** Results are in fly bp per unit; USD per day = daily bp x 3,000. Daily and trade P&L agree to 1e-9 (checked in the code). H1 is the sum of the two flies' daily P&L.
13. **Gates.** The batch 20 shared cash gates, applied to the pooled book; each fly alone is a diagnostic. The delay test moves entry and exit each to the next full session and re-takes sizes there.
14. **Book track and validation.** Book-track flag and the validation rules exactly as in batch 20.

Round trips, stated before returns: 0.196 bp per unit for 2s5s10s and 0.217 bp for 5s10s30s.

## Development results (2018-01-02 to 2020-12-31, 750 survey sessions)

| | 2s5s10s | 5s10s30s | **pooled H1** |
|---|---|---|---|
| trades | 20 | 22 | **42** |
| net bp per trade | -0.09 | +0.70 | **+0.32** |
| gross bp per trade | +0.10 | +0.94 | +0.54 |
| gross / round trip | 0.5x | 4.0x | **2.5x** |
| floored daily t | -0.12 | 0.45 | **0.36** |
| Sharpe (annual) | -0.07 | 0.26 | 0.21 |
| USD per day | -8 | +62 | **+54** |
| net by year 2018 / 2019 / 2020 (bp) | -8.3 / +6.3 / +0.1 | +14.9 / -2.7 / +3.3 | +6.6 / +3.6 / +3.4 |
| net without March-April 2020 (bp) | -1.2 | +5.3 | +4.1 |
| shifted one session, gross per trade | +0.59 | +1.39 | +1.01 |
| session-one share of gross | negative | 38% | 13% |
| stressed daily net (bp) | -0.008 | +0.014 | +0.006 |
| correlation with EOM-1 | 0.01 | 0.01 | 0.01 |

Gates for the pooled H1 book:

| gate | result |
|---|---|
| (1) net and floored t >= 2 | **fail** (t = 0.36) |
| (2) regime | pass (all three years positive; positive without March-April 2020) |
| (3) gross >= 3x round trip | **fail** (2.5x) |
| (4) delay and session one | pass |
| (5) cost stress | pass |
| power | underpowered (42 trades, under 100) |

- **Concentration.** The best single day is larger than the whole development net (110% of it). Without the best 5 days the pooled net is -23.7 bp. Without the best 1% of trades it is +0.7 bp.
- **Long vs short fly (pooled).** Long fly: 28 trades, +0.28 bp net per trade. Short fly: 14 trades, +0.42 bp. Neither side stands out.
- **Exits.** 2s5s10s: 9 time, 7 band, 4 crossed. 5s10s30s: 17 time, 5 band. Mean hold is 7.2 and 9.5 sessions.
- **Exposure.** Betas of pooled daily gross: level -0.01, slope +0.05, R² 0.007. The P&L is not a hidden level or slope bet.
- **Correlation between the two flies' daily net:** 0.05.

## The cash signal does not carry over to futures

- After entry, the cash fitted fly reverts in the trade's direction: about +4 bp by session 10 for 2s5s10s and about +0.5 bp for 5s10s30s.
- The futures fly moves only about +0.5 to +1 bp over the same sessions (figure 2).
- Daily changes of the cash fly and the futures fly correlate only 0.16 (2s5s10s) and 0.34 (5s10s30s).
- So the cash curve's fly reverts, but little of that reaches the futures fly at the 15:30 marks.

## Doubts

- **Fit noise.** Part of the cash fly's "reversion" is probably the fit's own day-to-day noise. In 2s5s10s it jumps about 9 bp on the entry day itself. A one-day blip pushes z past 2 and then goes away; no futures trade can earn that.
- **Tenor mismatch.** The futures CTDs (ZT about 1.75 years, ZF about 4.2, ZN about 6.5, UB 25 or more) do not match the 2, 5, 10 and 30 year cash tenors. The card chose ZN, not TN, for the 10-year leg. That weakens the link between signal and trade by design.
- **Clock mismatch.** The signal comes from 11:30 cash prices and the trade fills at 15:30 futures marks. That lowers the cash-futures correlation but is causal, as the card intends.
- **Rulings not fixed by the card.**
  - The z window excludes today.
  - The crossing exit is my addition: it fired 4 times, all on 2s5s10s.
  - The body is costed as one 6k order, which is conservative next to two 3k orders.
  - There is no same-day re-entry.

  None of these is likely to move t from 0.36 to 2.
- **Sample size.** 42 trades in three years is thin. Even a true effect of this size could not be confirmed on this sample.

## Files

`screen_b25k2.py`, `test_screen_b25k2.py`, `results.json`, `trials.jsonl`, `fig1_cumulative_net.png` (cumulative net, pooled and per fly), `fig2_event_paths_development.png` (cash fly against futures fly in trade direction, sessions -10 to +15).
