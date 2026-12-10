# Round 55 scout: clocks of other markets that force Treasury flows

Claude (idea scout), 2026-12-10. Lens: dates set by other markets (MBS, equities, CME delivery, Japan, corporates, GSEs) that could force Treasury hedging or duration flows, computable from rules or data on disk. **No return or P&L computed; nothing downloaded.** Event dates counted with a throwaway script importing the frozen calendar functions (`raw_calendars`, `build_clocks`), cut at 2024-12-31 on the ZN sessions of `data/ref/v1/rolls_volume.parquet` (3,754 sessions, 2010-06-08..2024-12-31).

## Bottom line

**No card.** Every candidate fails at least one of: (a) no forced Treasury duration flow (the flow settles in MBS, equities or cash); (b) its events fall on days the machine already holds (month-end, the 15th, auctions, FOMC); (c) no clean 2010-24 calendar on disk, or too few events to reach the training gate (t >= 2.5 needs ~1.0-1.5 bp/event on a monthly clock, ~3 bp on a quarterly one). One-clock additions without a forced flow just failed (OPXCLK-1 best training t 2.36; ECBCLK-1 1.46-2.18).

**Record correction.** Round 52 said the SIFMA calendar needs a download. Partly wrong: `data/ops/fed_ambs_ops.csv` holds Fed TBA purchase settlement dates by SIFMA class A/B/C, every month 2014-2022 and 3-4 months a year in 2013 and 2023-24 (no class D, no 2010-13). Verdict unchanged.

## Candidates

"Same day" = share on any CLOCKWF-1 clock event day; "ME/15 zone" = share within D-3..D+2 of month-end or the 15th; "free" = on neither.

| candidate | rule | n 2010-24 (2013+) | same day | auction day | ME/15 zone | free | closest tested |
|---|---|---|---|---|---|---|---|
| SIFMA A TBA settlement (30y UMBS) | Fed ops class A | 118 (118), 2014-22 | 0.75 | 0.52 | 0.97 | 1 | MBS-1, CVX-1, CONVX-1 |
| SIFMA A 48-hour day | settlement - 2 sessions | 118 | 0.81 | 0.73 | 0.31 | 18 | same |
| SIFMA B settlement (15y) | class B | 109 | 0.39 | 0.15 | 0.93 | 5 | same |
| SIFMA C settlement (Ginnie 30y) | class C (median 21st) | 111 | 0.62 | 0.56 | 0.04 | 40 | same |
| SIFMA C 48-hour day | settlement - 2 sessions | 111 | 0.32 | 0.15 | 0.85 | 8 | same |
| Ginnie II P&I day | first session >= 20th | 175 (144) | 0.31 | 0.24 | 0.02 | 120 | untested |
| UMBS P&I day | first session >= 25th | 175 (144) | 0.63 | 0.62 | 0.42 | 42 | round 51 |
| Equity monthly options expiry | 3rd Friday | 175 (144) | 0.25 | 0.02 | 0.45 | 93 | OPX-1, OPXCLK-1, GAMMA-2 |
| Quad witching / S&P rebalance | 3rd Fri Mar/Jun/Sep/Dec | 59 (48) | 0.25 | 0.03 | 0.47 | 29 | round 52 (53/59 within 3 sessions of FOMC); REB-1 |
| ES roll day | quad witching - 8 days | 59 (48) | 0.68 | 0.68 | 0.53 | 19 | none |
| ZN/TN/ZB/UB last trading day | ~7th session before quarter-month end | 59 (48) | 0.47 | 0.27 | 0.19 | 25 | ROLL-2, ROLLFV-1, ROLLPRES-1, DLVSTAT-1 |
| First notice / first position day | last sessions Feb/May/Aug/Nov | 53 | = month-end | - | 1.00 | 0 | CLOCKWF-2 `fnd`; ROLL-2 |
| ZT/ZF last trading / last delivery | quarter-month end | = quarter-end | - | - | - | 0 | in CLOCKWF-1 |
| Japan FY/half-year end | Mar/Sep quarter-end; first session | = existing | - | - | - | 0 | `quarter_end`; CLOCKWF-2 `first_session`; QTRBILL-1 |
| US corporate tax date; Sep 15 pension | 15th Apr/Jun/Sep/Dec | 59 / 15 | = `coupon15` | - | 1.00 | 0 | TAXDAY-1 |
| Bond-index month-end / mid-month projections | month-end | - | = `month_end` | - | - | 0 | EOM-1, IDXDUR-1, IDXIN/OUT-1 |
| GSE/FHLB debt calendars | not on disk | - | - | - | - | - | CLOCKWF-2 bill clocks |
| Treasury buybacks | OPS-1 protected | - | - | - | - | - | not proposed |

## Notes

- **SIFMA settlement / 48-hour days.** Notification and payment flows settle in MBS calendar spreads and repo/GC cash, barely in Treasury DV01; sign unknown. Classes A/B sit 75-81% on existing clock days and 93-98% in the 15th zone; class C is the only free date (40 events), and the on-disk record starts 2014, giving ~4 test years. Prior ~2%, unchanged by a full download (overlap is structural).
- **Ginnie II P&I (20th).** 120 free events, but no forced Treasury flow (reinvested in MBS or bank cash; index duration moves only at month-end). Prior ~2%.
- **Equity options expiry.** 93 free events; flow is equity gamma; any Treasury effect goes through the stock-bond correlation, which flipped in 2022 (the split-half gate rejects exactly that). XA-1: cross-asset "leads" were ZN's own reversal. Prior ~3%.
- **Quad witching / ES roll.** Quarterly (48 events from 2013; gate needs ~3 bp/event); quad witching sits in FOMC W4; ES roll on an auction day 68%. Overlay managers' Treasury roll is at FND, already tested. Prior ~2%.
- **Treasury last trading day.** Front already rolled (ROLL-2 at FND-10..FND-2); residual is CTD delivery (cash/basis; DLVSTAT-1 null). 25 free quarterly events. Prior ~3%.
- **Japan, tax date, index month-end, delivery month-ends.** Already inside `quarter_end`, `month_end`, `coupon15` or first session, each with a rejected or covered card.

## Recommendation

No card: any of these re-runs a failed design, either a one-clock addition without a forced Treasury flow (OPXCLK-1, ECBCLK-1) or a menu widening (CLOCKWF-2 0.81-0.85 vs 1.04). The lens is exhausted at the date level: every strong forced Treasury flow from another market lands on a date CLOCKWF-1 already holds. What could change it: a size input (e.g. monthly MBS paydown scaling the month-end cell), but IDXDUR-1 showed such resizing lowered Sharpe (1.10 to 1.01), so not recommended without a new mechanism; or a forward-only class C clock with an owner-approved SIFMA download (prior ~2%, so not requested).

## Search record

Read: AGENTS.md; PROCESS.md; CLOCKWF-1/FINAL.md; clockwf1_frozen.py; trials.csv lens rows; round51 SCOUT_CLOCKS.md; round52 SCOUT_FOREIGN.md. Data inspected: `data/ops/fed_ambs_ops.csv` (2,882 ops; 2,755 TBA purchases, classes A-C, 2013-11..2026-12); `data/ref/v1/rolls_volume.parquet`; `configs/calendars`, `configs/events`; listings of `data/raw/index_rebal`, `data/macro`, `data/supply`, `data/intl`. Not on disk: full SIFMA calendar, FHLB/GSE calendars, Eurex/JGB calendars, MBA applications, IG issuance. Last-trading-day dates are approximate (exact CME rule not checked).
