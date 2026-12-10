# Batch 42 screen D (claude-r1-20261209): TIPSEOM-1 and EOMSEAS-1

Independent build of the two month-end cash cards of `batch_2026-12-09_b42_breadth.md` (cards in
`research/ideas/round42_2026-12-09/SCOUT_FLOWS.md`, cards 1-2). Code `run_b42d.py` (one run),
tests `test_run_b42d.py` (10 pass: entry before month-end, beta from pre-entry data only, seal,
CPI interpolation, cash P&L and financing, daily accounting, contract months, output ids).
Everything is in `results.json` (rulings R1-R7, T1-T2, E1-E3 written before any return was
computed; all statistics) and `trials.jsonl` (698 rows). Costs are desk-v1 at USD 3k DV01 per order;
the parameters are not printed. Nothing dated 2025-01-01 or later is read (asserted at load).

## Verdicts (H1, batch 31 rules)

| card | rule that fails | verdict |
|---|---|---|
| TIPSEOM-1 | recent 2023-2024 net -0.51 bp per event | **fail** |
| EOMSEAS-1 | none (all five pass) | **pass on the letter**, but see the level-beta caveat below |

## H1 by window (net and gross in bp of yield per event, per USD 3k DV01 unit; t = floored daily t)

| card | window | events | gross | net | t (net) | net at 3x cost | t at 3x | gross / round trip | corr with EOM-1 proxy |
|---|---|---|---|---|---|---|---|---|---|
| TIPSEOM-1 | development 2011-07..2020-12 | 114 | +0.99 | +0.93 | 2.28 | +0.81 | 1.98 | 15.8 | 0.02 |
| | of which 2011-2017 | 78 | +1.24 | +1.18 | 2.50 | +1.05 | 2.23 | 19.4 | 0.02 |
| | of which 2018-2020 | 36 | +0.46 | +0.40 | 0.50 | +0.28 | 0.35 | 7.5 | 0.02 |
| | validation 2021-2022 | 24 | +0.61 | +0.54 | 0.31 | +0.41 | 0.23 | 9.3 | 0.23 |
| | recent 2023-2024 | 17 | -0.45 | -0.51 | -0.55 | -0.64 | -0.69 | neg. | 0.09 |
| EOMSEAS-1 | development 2011-07..2020-12 | 114 | +0.29 | +0.22 | 4.00 | +0.10 | 1.72 | 4.5 | 0.35 |
| | of which 2011-2017 | 78 | +0.29 | +0.22 | 3.13 | +0.10 | 1.35 | 4.5 | 0.37 |
| | of which 2018-2020 | 36 | +0.29 | +0.23 | 2.61 | +0.10 | 1.13 | 4.5 | 0.29 |
| | validation 2021-2022 | 24 | +0.13 | +0.06 | 0.31 | -0.07 | -0.33 | 2.0 | 0.49 |
| | recent 2023-2024 | 18 | +0.24 | +0.17 | 1.06 | +0.04 | 0.27 | 3.7 | 0.62 |

EOMSEAS-1 numbers are per bucket pair (the event is the mean of the formed buckets; four in every
event). Recent has 24 month-ends; 6 are dropped because a Treasury buyback fell inside the hold
(batch rule, OPS-1 footprint from 2024-05), and TIPSEOM-1 loses one more for a missing ZN mark.

## TIPSEOM-1 details

- Hedge beta (real-yield change on ZN yield change, 250 sessions to E-4): mean 0.71, median 0.69,
  10-90% 0.62-0.81. Residual nominal beta of the hedged position on hold days: -0.02
  (development), +0.19 (validation), +0.04 (recent); the unhedged leg's beta is 0.66 / 0.92 / 0.75.
  The hedge removes the level: per-event gross on the ZN return has slope -0.01 (t -0.1) in
  development, and the unhedged leg correlates 0.78 with the EOM-1 proxy against 0.02 hedged.
- The development pass rests on 2011-2017 (t 2.50); 2018-2020 is +0.40 net with t 0.50, then
  validation t 0.31 and recent negative. Top five events carry 49% of development net.
- Secondaries (development net / validation / recent, bp per event): S1 5-year +1.96 (t 3.68) /
  +0.77 / +0.32; S1 30-year +0.21 / -0.03 / -1.42; S2 TIPS basket hedged with ZF+ZN +0.94 (t
  2.06) / -0.56 / -0.36; S3 new-issue months +1.84 (39 events, t 2.55) vs reopening months +0.46
  (75, t 0.92); S4 give-back E to E+3 +0.03 (no give-back on average; -0.51 in 2011-2017, +1.19
  in 2018-2020); S5 unhedged +2.99 (t 4.81, corr 0.78 with EOM-1); S6 hedged with the
  matched-maturity nominal cash CUSIP +0.62 (t 1.49) / +0.29 / -0.86.

## EOMSEAS-1 details and the caveat

- Baskets: median 62 / 57 / 17 / 32 seasoned CUSIPs in the 2 / 5 / 10 / 30-year buckets.
- By bucket (development net, t; validation; recent): 2-year +0.71 (3.72; +0.86; +0.42), 5-year
  +0.16 (2.57; +0.11; +0.21), 10-year +0.06 (0.89; -0.11; +0.05), 30-year -0.03 (-0.61; -0.61;
  +0.02). The result is the 2-year bucket, with help from the 5-year.
- **Level beta.** The pair is DV01-matched but not curve-neutral: the 2-year basket averages 0.53
  years longer than the 2-year on-the-run. The H1 daily series correlates 0.35 / 0.49 / 0.62 with the
  EOM-1 proxy (no correlation gate applies to this card in the batch file, but it is not
  independent of EOM-1). A post-hoc regression of event gross on the same-span ZN return (a
  diagnostic, not a rule) gives an intercept of +0.22 bp (t 5.4) in development, **+0.01 bp (t
  0.03) in validation** and +0.17 bp (t 1.9) in recent: validation passes on level exposure, not on
  the seasoned-issue mechanism. S5 (hedge with the bucket's future) has no such beta problem in
  development (+0.24 net, t 2.64) but is -0.00 in validation and +0.08 in recent.
- Secondaries: S2 quarter-ends +0.23 (38 events) vs other months +0.22 in development, validation
  +0.46 vs -0.14; S3 give-back E to E+3 +0.06 net (t 1.07, no reversal); S4 reopened seasoned
  CUSIPs only 11 development events (+0.47 vs +0.82 for the rest of those buckets): too few to read.
- Short on-the-run specials proxy (its SOMA lending fee over the hold): 0.04-0.07 bp per event, not
  charged in H1.
- Cost at 3x: development net +0.10 (t 1.72), validation -0.07, recent +0.04. Gross 0.29 bp per pair
  is below the card's own 0.5 bp target.

## Data rulings (all in `results.json`)

- FedInvest history starts 2011-05-02, so the 250-session beta of the first 18 events (to about
  2012-05) uses every change since then (at least 40 pairs). FedInvest has no earlier coverage.
- CPI: the September 2013 CPI (released 2013-10-30, shutdown) and the January 2015 CPI (released
  2015-02-26) were not public at the October 2013 and February 2015 entries, so the claim "the ratio
  is fixed by CPI published before entry" fails for those two events; the ratio is accounting, not a
  signal input, so they are kept with the realized ratio and counted (amended at the first run,
  before any return was read).
- The cashrv futures reader fails on the 2014 Thanksgiving roll, so the ZN/ZF/ZT/ZB 15:30 marks are
  read directly from the one-minute bars (last outright bar starting 08:20-15:29 New York; 26 legs
  on early closes used an earlier bar, 4 events had no ZN mark), holding rolls_volume's front at
  entry to the exit.
- CTDs: basis/v1 starts 2018; the proxy (two shortest deliverables of the front and next contract
  of six roots) covers 77% of the basis/v1 CTDs on 2018-2024; from 2018 both are excluded.
- ZN hedge orders below the fitted desk-v1 size were costed at the smallest fitted size (5 orders).

## Citations marked "confirm" in card 1

- Bloomberg US Treasury Inflation-Linked index rebalances at month-end (Returns universe fixed for
  the month; the Projected universe becomes the next Returns universe on the last business day):
  **confirmed**, Bloomberg methodology (Series-L), copy at
  https://www.betashares.com.au/wp-content/uploads/2023/09/UTIP-methodology.pdf. Correction: entry
  depends on issuance by the rebalance date, not settlement.
- ICE inflation-linked Treasury index rebalances on the last calendar day of the month; new issues
  must settle by then: **confirmed** for the ICE bond-index family (no G0QI-specific page found),
  https://www.ice.com/publicdocs/data/Bond_Index_Methodologies.pdf.
- TIPS trade at a fraction of nominal volume: **confirmed in direction** (TIPS about 2% of TRACE
  Treasury volume, 2017-2018), https://www.federalreserve.gov/econres/notes/feds-notes/breaking-down-trace-volumes-further-20181129.htm.
- Passive and benchmarked holders own a larger share of TIPS float than of nominal float: **not
  confirmed**, dropped.
