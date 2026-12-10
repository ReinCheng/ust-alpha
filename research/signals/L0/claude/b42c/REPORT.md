# L0 batch 42, screen C (Claude): TIPSEOM-1 and EOMSEAS-1

Pre-registration: `research/signals/L0/batch_2026-12-09_b42_breadth.md`. Card texts:
`research/ideas/round42_2026-12-09/SCOUT_FLOWS.md`, cards 1 and 2. Code: `run_b42c.py`; its
docstring holds the rulings C1-C7, T1-T6 and E1-E5, written before any return was computed. Tests:
`test_run_b42c.py`. Numbers: `results.json` and `trials.jsonl` (run `claude-r0-20261209`, cost
`desk-v1` at USD 3k DV01 per leg).

Windows:
- **Development**: 2011-07..2020-12, which is the pre-sample 2011-07..2017-12 plus the cash
  development 2018-2020. The two halves are also reported apart.
- **Validation**: 2021-2022.
- **Recent**: 2023-2024.

Nothing dated 2025-01-01 or later was read. Every input asserts this, and `results.json`
`data.last_read` records the latest date per input. The CPI held runs to 2024-11, released
2024-12-11.

Units: bp of yield per USD 3k DV01 unit. For EOMSEAS-1, one unit is one bucket pair, and a month is
the equal-weight average of its traded pairs.

## Verdicts (H1 decides; batch rules)

| gate | TIPSEOM-1 | EOMSEAS-1 |
|---|---|---|
| development floored daily t >= 2 | 2.70 yes | 3.68 yes |
| development gross >= 3x round trip | 16.7x yes | 4.4x yes |
| net > 0 in validation | +0.080 yes | -0.054 **no** |
| net > 0 in recent | +0.096 yes | +0.134 yes |
| development net > 0 at 3x cost | +0.92 yes | +0.09 yes |
| \|daily corr with EOM-1 proxy\| < 0.3 (development) | 0.05 yes | 0.39 (reported only) |
| **L0** | **passes the letter** | **fails** (validation) |

TIPSEOM-1 passes only on the letter. Its validation and recent nets are smaller than the
index-ratio accrual those events earn:

| window | net per event | index-ratio accrual per event | net without the accrual |
|---|---|---|---|
| development | 1.06 bp | 0.20 bp | about +0.86 bp |
| validation | 0.08 bp | 0.89 bp | about -0.81 bp |
| recent | 0.10 bp | 0.42 bp | about -0.32 bp |

The accrual is known at entry from CPI already published; 2021-2024 was a high-inflation period. So
the out-of-sample "pass" is inflation carry, not month-end flow. Within development, the edge comes
from 2011-2017 (t 2.34); 2018-2020 has t 1.38. Validation is one bad tail away from negative: the
mean without its best five events is -3.16 bp.

My recommendation is not to promote TIPSEOM-1 on this screen. At most it is a watch item, and only
if the second build (b42d) agrees. A carry-adjusted re-run would need its own pre-registration.

## TIPSEOM-1 (10-year on-the-run TIPS, long at E-3, short beta x ZN at 15:30, exit at E)

| window | events | gross | round trip | net | net at 3x cost | floored daily t | t at 3x | EOM-1 corr |
|---|---|---|---|---|---|---|---|---|
| development 2011-07..2020-12 | 101 | 1.13 | 0.07 | 1.06 | 0.92 | 2.70 | 2.36 | 0.05 |
| 2011-07..2017-12 | 67 | 1.17 | 0.07 | 1.10 | 0.96 | 2.34 | 2.06 | 0.03 |
| 2018-2020 | 34 | 1.04 | 0.07 | 0.98 | 0.84 | 1.38 | 1.19 | 0.11 |
| validation 2021-2022 | 23 | 0.16 | 0.08 | 0.08 | -0.07 | 0.04 | -0.04 | 0.29 |
| recent 2023-2024 | 24 | 0.17 | 0.08 | 0.10 | -0.06 | 0.13 | -0.08 | 0.09 |

Hedge (T4, T6):

| window | mean beta | sd | range | residual beta per event | unhedged beta per event | residual beta daily |
|---|---|---|---|---|---|---|
| development | 0.67 | 0.10 | 0.42-0.89 | -0.01 (t -0.16) | -0.69 (t -12.6) | 0.00 |
| validation | 0.69 | 0.10 | 0.41-0.80 | 0.02 (t 0.13) | -0.64 | -0.27 |
| recent | 0.69 | 0.02 | 0.64-0.73 | -0.03 (t -0.28) | -0.73 | -0.04 |

The beta hedge removes the nominal level exposure per event, so the TIPSSEAS-1 lesson is handled.
The negative unhedged slope is the TIPS long losing when ZN yields rise. The residual beta per event
is near zero in every window.

Events: 162 month-ends; 148 priced for H1. Not built or not priced:
- 6 in 2011 with too little beta history (no pre-2011-07 price is read);
- 2 with the index ratio not yet public at entry (the October 2013 shutdown delay, and January 2015
  CPI released 2015-02-26, after the 2015-02-24 entry);
- 2 with a failed entry spike check;
- 4 with E-3 on an early close.

No exit was forced.

Secondaries (reported, never deciding). Net per event, floored daily t in brackets:

| variant | development | 2011-2017 | 2018-2020 | validation | recent |
|---|---|---|---|---|---|
| S1 5-year OTR | 1.90 (3.62) | 2.18 | 1.35 | 0.19 (0.07) | 1.03 (1.08) |
| S1 30-year OTR | 0.40 (0.98) | 0.39 | 0.42 | -0.20 | -0.64 |
| S2 MV basket, ZF+ZN beta hedge | 1.03 (2.72) | 1.03 | 1.04 | 0.22 (0.12) | -0.19 |
| S3 new-issue months | 1.42 (2.08), 37 events | 2.14 | 0.23 | 3.34, 10 events | -0.57 |
| S3 reopening months | 0.85 (1.76), 64 events | 0.55 | 1.50 | -2.43, 13 events | 0.49 |
| S4 give-back E to E+3 (long) | -0.45 (-1.03) | -0.47 | -0.40 | 0.24 | -1.71 |
| S5 unhedged TIPS long | 2.86 (4.41) | 2.73 | 3.15 | 1.68 (0.59) | 0.49 |
| S6 matched nominal cash hedge | 0.92 (1.90), 69 events | 1.09 | 0.48 | 0.10, 6 events | none |

Notes on the secondaries:
- S5's daily correlation with the EOM-1 proxy is 0.73 in development, 0.69 in validation and 0.86
  in recent. The unhedged TIPS long is mostly EOM-1; the hedge brings it down to 0.05.
- S4 gives back about 0.4 bp after E in development, consistent with a month-end price effect.
- S6 loses events because the matched nominal is often a recent issue with too short a beta
  history.
- S3: one month in recent has no TIPS settling on E. In 2011-07..2020-12, 114 of 114 month-ends have
  a TIPS settling on E (39 new issues, 75 reopenings), which confirms the scout's count.

## EOMSEAS-1 (MV basket of seasoned off-the-runs long, bucket OTR short, E-3 to E)

| window | events | gross | round trip | net | net at 3x cost | floored daily t | t at 3x | EOM-1 corr |
|---|---|---|---|---|---|---|---|---|
| development 2011-07..2020-12 | 110 | 0.28 | 0.06 | 0.22 | 0.09 | 3.68 | 1.53 | 0.39 |
| 2011-07..2017-12 | 75 | 0.30 | 0.06 | 0.23 | 0.11 | 3.04 | 1.38 | 0.43 |
| 2018-2020 | 35 | 0.25 | 0.06 | 0.19 | 0.06 | 2.12 | 0.66 | 0.25 |
| validation 2021-2022 | 23 | 0.01 | 0.06 | -0.05 | -0.18 | -0.27 | -0.90 | 0.52 |
| recent 2023-2024 | 24 | 0.20 | 0.06 | 0.13 | 0.01 | 0.95 | 0.04 | 0.66 |

Secondaries. Net per event, development floored t in brackets:

| variant | development | validation | recent |
|---|---|---|---|
| S1 2y bucket | 0.72 (3.52) | 0.65 (1.54) | 0.30 (0.88) |
| S1 5y bucket | 0.13 (2.06) | 0.02 | 0.28 (1.95) |
| S1 10y bucket | 0.05 (0.76) | -0.15 | -0.01 |
| S1 30y bucket | -0.03 (-0.63) | -0.70 (-2.18) | -0.03 |
| S2 quarter-end months | 0.21 (2.00), 38 events | 0.32 | -0.07 |
| S2 other months | 0.23 (3.10), 72 events | -0.25 | 0.23 |
| S3 give-back E to E+3 | -0.01 (-0.11) | -0.13 | 0.13 |
| S4 reopened in month | no members (never seasoned) | none | none |
| S5 bucket futures short | 0.26 (2.56) | 0.04 | 0.32 (1.17) |

The development result is nearly all the 2-year bucket. The pair carries month-end level exposure:
its correlation with EOM-1 rises from 0.39 in development to 0.52 in validation and 0.66 in recent.
With the futures hedge (S5) the correlation is about 0 in development. EOMSEAS-1 fails on
validation net and is closed at L0. The 2-year bucket alone is a possible re-card for a later batch,
not something this screen can admit.

## Data rulings

- **Futures 15:30 marks.** The library's `cashrv.marks.read_futures_marks` refuses 2011-2017 at the
  2014 Thanksgiving roll. This script builds the same 15:30 same-contract mark itself (C4). It uses
  the last front bar starting 12:00-15:29 New York and the roll carry of
  `screen.marks.held_contract_returns`.
  - On every common 2018-2024 session the marks match the library's. The only differences are CME
    holiday sessions (e.g. Martin Luther King Day) that this build marks and the library does not;
    daily sums telescope, so P&L is unchanged.
  - Each root has 98 sessions whose last bar is before 15:00 (early closes and holidays).
- **Basis survey for 2011-2017.** Rebuilt in memory with `basis.build_panel` for the CTD exclusion,
  as in batch 40. The stored v1 table starts in 2018.
- **Financing (C3a).** Three year-end intervals lacked the last overnight rate of a sample (it is
  published the next business day, outside the sample's reader). They are financed at the previous
  per-night rate. EFFR is used before 2018-04-02, SOFR after.
- **Index ratio.** It must use CPI released by the entry's 15:30 (T2). Two events failed this and
  were dropped.
- **Costs.** TIPS are costed in the bucket of their real duration. Hedge and basket orders are never
  charged less per bp than a USD 3k order. No cost parameter is written.
- **Early closes.** 5 month-end entries (E-3) fell on early closes and were not entered (C1). 21
  exits (E) fell on early closes and stayed on E.
- **S4 of EOMSEAS-1 is empty by construction.** No issue seasoned more than one year is reopened in
  2011-2024.

## Citations marked "confirm" by the scout (checked 2026-12-09)

- **Bloomberg US TIPS index month-end rebalance: confirmed.** The Projected universe becomes the
  Returns universe on the last business day. A new issue counts if it is issued by month-end.
  Bloomberg's methodology document, as hosted by an ETF issuer:
  https://www.betashares.com.au/wp-content/uploads/2023/09/UTIP-methodology.pdf
- **ICE: partly confirmed.** ICE's general index rules rebalance on the last calendar day of the
  month, using information up to three business days before. The G0QI-specific rules were not found:
  https://www.ice.com/publicdocs/data/Bond_Index_Methodologies.pdf
- **TIPS volume as a small fraction of nominal coupon volume: confirmed.** TRACE shows about USD 18bn
  a day against about USD 700bn for notes and bonds, 2023-2025:
  https://libertystreeteconomics.newyorkfed.org/2025/10/end-of-month-activity-across-the-treasury-market
- **"Passive and benchmarked holders own a larger share of TIPS float": not confirmed; dropped.**
- **EOMSEAS-1 Liberty Street figures: confirmed with a correction.** Month-end off-the-run
  interdealer volume in notes and bonds rises about 80%, not "about doubles", against about 44% for
  on-the-run. The authors link passive rebalancing to benchmark issues, and the TIPS month-end volume
  jump partly to issuance and maturity dates. Same URL as above.
- **FEDS Note on quarter-ends: confirmed.** Bostrom, Bowman, Rose and Xia (2025):
  https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html
