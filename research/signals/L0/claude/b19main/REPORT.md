# L0 batch 19, main screen (Claude): C0 fails on item 3, so no card was read

Run id `claude-r0-20261208`. Development window 2018-01-02..2020-12-31 only. Cost `desk-v1` (parameters never printed or written). Script sha256 `29acb41466199e4cd0174ac6cd50d1aaaf16b7dba31241eaa9c233943fde2aa4`.

## Result in one paragraph

- **C0.1 (implied repo vs realized carry):** passes.
- **C0.2 (accounting identity):** passes.
- **C0.3 (residual duration):** fails.
  - In C0.3, the daily P&L of a long-basis trade hedged at the conversion-factor ratio correlates with the futures' own yield change above 0.3 in three roots: ZB 0.354, UB 0.314 and TN 0.309.
  - ZT, ZF and ZN are at 0.22.
  - The failure is entirely a 2020 effect. In 2018 and 2019 the correlation is below 0.1 in every root; in 2020 it is 0.33 to 0.46.
- The batch file says no card is read when a C0 item fails, so no B1 or B2 return was computed.
- Round trips and order slates (costs and counts only) are stated below.

## Last date read, per dataset

| dataset | last date |
|---|---|
| Basis table (2018-2020 partitions) | 2020-12-31 |
| FedInvest | 2020-12-31 |
| Futures marks: basis-table marks, cashrv marks, 15:00 bars | 2020-12-31 |
| SOFR/EFFR | 2020-12-30 (the 2020-12-31 fixing is published in 2021, so it is excluded) |

BGCR, CFTC TFF, EOM-1 daily and the CRES-1 re-run were not read, because the run stopped first.

## Rulings (written before any return)

1. **Reads.** Basis partitions 2018-2020 only. FedInvest, rates and holidays come through the cashrv readers. Futures 15:30 marks come from the basis library reader (panel v2), the same marks the table was built on.
2. **Sessions.** Sessions are FedInvest survey dates. A hold of N sessions is due at position + N. A due date on an early close moves to the next full session. No entries on early-close days.
3. **First notice day (FND).** FND is the last non-holiday weekday before the delivery month. FND-k is the k-th session before FND. The latest exit is the 15:30 mark of FND-2. An entry is allowed only if its scheduled exit is on or before FND-2.
4. **B1 decision row.** It is the 11:30 survey CTD row of the volume front, with `available_at` at or before 13:00 New York (asserted). With no such row there is no trade; B1 names no fallback.
5. **Fills.** Fills are at 15:30. Cash uses `eod_px` with the batch 18b spike rule (cashrv `checked`). Futures use the same dated contract's 15:30 mark. A failed entry means no trade.
6. **Exit.** The exit follows the 18b rule (first sound session, else the first of the next three, else forced), with a hard cap at FND-2.
7. **B1 P&L.**
   - The cash leg uses the cashrv `_cash_path`: dirty-price change, coupons at settlement, SOFR financing (EFFR before 2018-04-02), T+1.
   - The futures leg is -CF x the change in the dated contract's 15:30 mark.
   - The sum is divided by the CTD's DV01 per 100 at entry.
   - The book is the daily sum over open trades, each USD 3k DV01. The daily mean is over all sessions.
8. **Costs.** One cash order at the CTD's bucket plus one futures order at the root, at entry and again at exit: four orders, each 3k DV01. Z3N uses the dearer of ZT and ZF.
9. **Cost stress.** Every desk-v1 order is doubled, and 10 bp is added to financing on every night.
10. **Gates (as in the batch file).**
    - Floored daily net t >= 2.
    - Regime: 2018-19, 2020, and the window without March-April 2020 all positive.
    - Gross >= 3x the round trip.
    - One-session delay keeps gross positive (exit truncated at FND-2).
    - Cost stress net positive.
11. **S1.** The decision row's IRR - SOFR must be at least the median of the previous 60 sessions (at least 40 values).
12. **C0.1.** "Realized carry" means the annualized cash-and-carry return to the last delivery day at invoice F x CF + accrued.
    - It is recomputed with this script's own accrual and coupon code and compared with the table's `ctd_irr_bp`.
    - It is checked at two dates per contract expiry: the first front session and FND-2.
    - Pass: at least 90% within 2 bp at each date.
13. **C0.2.** One control trade per root and contract with SOFR, held from the first front session to FND-2.
    - Its P&L is compared with the change in net basis (ΔNB).
    - The net basis re-prices the remaining carry at each day's fixing, while the trade pays realized nightly rates. That term, D = (r0 H0 - r1 H1)/1e4 - realized financing, is removed.
    - Pass: at least 95% of trades within 0.02 points. The raw share (without removing D) is also reported.
14. **C0.3.** On the C0.2 control trades, per root, pooled over trade-days (entry day excluded): |corr(daily gross, futures yield change)| <= 0.3 in every root.
15. **B2 cheapness.** Cheapness = 32 x (NB_front/CF_front - NB_next/CF_next), which equals fair roll minus market roll.
    - Survey rows are used, else the previous session's eod rows (flagged).
    - Rows need SOFR, so the March 2018 roll has no signal.
16. **B2 trade.** At most one trade per root and roll (the card's "at most 72").
    - Entry on the first qualifying session in FND-10..FND-4, with the DV01 tail from the CTDs.
    - Exit on the first session on or before FND-3 where side x cheapness <= 0, else at FND-2.
    - Costs are four root orders. The stress doubles them. The regime gate becomes "positive in at least 2 of 3 years".
17. **B2 S1.** Asset-manager futures-only net long (latest release by 13:00) above the median of its latest 104 releases.
18. **Units.** bp per USD 3k DV01. USD/day = bp x 3,000.
19. **Diagnostics definitions.** Carry = (IRR0 - SOFR0) x (H0 - H1); net-basis change = the rest. Correlations use daily net. BGCR replaces SOFR nightly.

## C0

| check | result | pass |
|---|---|---|
| 1. Own IRR vs table, first front session | 70 expiries (8 without a CTD or mark row): 100% within 2 bp, max 0.055 bp | yes |
| 1. Own IRR vs table, FND-2 | 72 expiries (6 with FND-2 after 2020): 100% within 2 bp, max 1e-12 bp | yes |
| 2. P&L vs ΔNB, after removing D | 66 control trades (58 sessions on average): 100% within 0.02 points, max 0.0003 points | yes |
| 2. P&L vs ΔNB, raw (no D removed) | 27% within 0.02 points, median 0.043, max 0.69 points | reported only |
| 3. Corr(hedged P&L, futures yield change) | see the table below | **no** |

C0.3 by root:

| root | trade-days | corr | slope | 2018 | 2019 | 2020 |
|---|---|---|---|---|---|---|
| ZT | 641 | 0.222 | 0.114 | 0.070 | 0.096 | 0.453 |
| ZF | 641 | 0.225 | 0.107 | -0.019 | 0.066 | 0.402 |
| ZN | 638 | 0.216 | 0.116 | 0.022 | 0.010 | 0.331 |
| TN | 638 | **0.309** | 0.158 | -0.022 | 0.087 | 0.431 |
| ZB | 638 | **0.354** | 0.224 | 0.003 | 0.052 | 0.459 |
| UB | 639 | **0.314** | 0.196 | -0.028 | -0.006 | 0.394 |

Pooled over all roots the correlation is 0.288.

The slope is the regression of the trade P&L on the futures yield change. It means the CF hedge leaves about 11-22% of DV01 unhedged over the full window.

This is not a cash-clock artifact. The correlation with the futures move from 15:00 to 15:30 is -0.03 to +0.11. The correlation sits in the move up to 15:00 (0.20 to 0.34).

## Round trips per trade, stated before returns (four desk-v1 orders at 3k)

| | ZT | ZF | ZN | TN | ZB | UB |
|---|---|---|---|---|---|---|
| B1 (cash + futures) | 0.070 | 0.068 | 0.084 | 0.068 | 0.076 | 0.084 |
| B2 (four futures orders) | 0.072 | 0.079 | 0.109 | 0.081 | 0.059 | 0.095 |

All values are bp per trade. So the 3x gate needs roughly 0.20-0.25 bp gross per trade on B1 and 0.18-0.33 bp on B2.

## Order slates (counts only, no returns)

**B1 H1** has 3,411 trades.
- By root: ZT 569, ZF 577, ZN 574, TN 554, ZB 569, UB 568.
- Skipped: 832 by the FND rule, 106 early closes, 33 failed fills, 54 with no in-window exit.
- S1 has 1,488 trades and S2 has 2,696.

**B2 H1** has 63 trades.
- By root: ZT 11, ZF 9, ZN 11, TN 11, ZB 10, UB 11.
- Sides: 54 buy the calendar, 9 sell it.
- 40 of 63 entries use the flagged previous-eod fallback. Survey marks for the next contract are thin.
- Skipped: 3 rolls with no signal, 2 with missing marks.

## B1 and B2 cards

Not computed: trades, gross/net per trade, daily mean, USD/day, gates, by root and year, the carry vs net-basis split, the long vs short split, and all diagnostics. C0 stopped the run.

## Doubts

- **What a C0.3 amendment would decide.** C0.3 fails only because of 2020 (the March 2020 basis blowout), and only by 0.01-0.05 in three long-end roots. Reading it pooled across roots (0.288), or on 2018-19 only, would pass. My ruling R14 (every root) was fixed before computing. An amendment is Claude's call; it would also fit the delivery-option duration the CF hedge ignores (slope 0.11-0.22).
- **C0.1 confirms arithmetic, not convergence.** The table has no rows after FND, so true convergence at delivery could not be checked. C0.1 shows the table's implied repo is reproducible from independent code, not that delivery-day convergence holds.
- **Raw C0.2 needs the removed term.** Raw C0.2 is only 27% within tolerance. The net basis re-prices remaining carry at each day's SOFR, and month-end and FOMC moves dominate long holds. After removing that term, the accounting matches to 0.0003 points.
- **The card code has never run on real data.** The B1/B2 return paths (run_b1, run_b2, the CRES-1 re-run, TFF, BGCR) are written and partly covered by tests, but expect debugging on the first real run.
- **B2 signals mostly use the fallback.** 40 of 63 B2 entries rely on the previous session's eod rows. 54 of 63 are one-sided (front cheap).
