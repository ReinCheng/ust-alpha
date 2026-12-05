# OPS-1 Codex round 1

**H1 clears the registered L1 screens and qualifies for blind L2 replication.** At USD 3,000
DV01 per leg, desk net was **+0.185 yield bp per pair** in development and **+0.115 bp** in
validation. Development beat the matched non-operation benchmark by **+0.207 bp per pair**.
Both windows lost money under the one-tick stress. The Treasury buyback holdout remains sealed.

## H1 results

| Window | Eligible days | Days traded | Pairs | Gross bp/pair | Desk net bp/pair | Desk net bp/day | NW t | Stress net bp/pair | Desk Sharpe/year |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development, 2010-08–2018 | 764 | 515 | 532 | +0.268 | **+0.185** | +0.129 | **3.65** | −0.104 | 1.16 |
| Validation, 2019–2022 | 405 | 368 | 452 | +0.199 | **+0.115** | +0.129 | **1.67** | −0.150 | 0.82 |

Desk net averaged USD 554 per pair and USD 386 per eligible day in development, and USD 346
and USD 387 in validation. Pair hit rates were 59.0% and 52.9%, and eligible-day hit rates were
39.9% and 48.1%. The 95% HAC intervals on mean daily net were [0.060, 0.198] and
[−0.022, 0.280] bp. The design estimate for reaching t = 1.5 was about 0.12 bp per day. In the
realized development sample it was 0.053 bp per eligible day at the observed HAC standard error.

| Year | Eligible days | Pairs | Desk net bp/pair | Daily NW t |
|---|---:|---:|---:|---:|
| 2010 | 48 | 38 | +0.756 | 2.17 |
| 2011 | 159 | 105 | +0.228 | 1.83 |
| 2012 | 211 | 141 | +0.116 | 1.24 |
| 2013 | 200 | 144 | +0.129 | 1.74 |
| 2014 | 138 | 98 | +0.107 | 1.44 |
| 2015 | 0 | 0 | — | — |
| 2016 | 4 | 3 | −0.067 | −0.45 |
| 2017 | 4 | 3 | +0.161 | 0.79 |
| 2018 | 0 | 0 | — | — |
| 2019 | 37 | 26 | −0.329 | −1.39 |
| 2020 | 171 | 214 | +0.075 | 0.71 |
| 2021 | 176 | 189 | +0.237 | 2.45 |
| 2022 | 21 | 23 | −0.005 | −0.02 |

UB accounted for 278 development and 129 validation pairs and contributed 72% and 67% of
desk net P&L. ZF earned +0.217 and +0.393 bp per pair across the two windows. ZN and ZB
turned negative in validation. Development purchases averaged +0.200 bp and 15 sale pairs
(2.8% of pairs) averaged −0.336 bp. Validation traded purchases only.

The exact 09:00 split was available for 519 development and 449 validation pairs. Overnight gross
averaged +0.146 and +0.118 bp per pair, and intraday gross averaged +0.131 and +0.082 bp.
The split uses the same entry price denominator in both parts. The two parts add to gross P&L on
the complete subset.

## Matched days and concentration

| Window | H1 pairs matched | Matched operation days | Control pairs | H1 net bp/pair on matched subset | Control net bp/pair | H1 minus control bp/pair | Daily NW t of difference |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 370 of 532 | 357 | 598 | +0.220 | +0.012 | **+0.207** | 2.34 |
| Validation | 299 of 452 | 264 | 542 | +0.050 | −0.075 | **+0.126** | 1.20 |

Controls use the same roots, signs and exit clocks, each on its own session's front contracts.
I checked the four registered offsets in the same sample and averaged the available controls
within each pair. In both samples every candidate offset fell within its window. Eligibility for a
control excludes any nominal coupon operation, including rows below the USD 100 million cutoff.
The paired contrast uses only matched pairs and dates. The same control date can recur and the
comparison retains differences in policy regime and market conditions.

| Daily net series | Best day, bp | Mean without best, bp/day | Worst day, bp | Mean without worst, bp/day | Leave-one-year-out t |
|---|---|---:|---|---:|---:|
| Development H1 | 2010-09-01, +6.307 | +0.121 | 2010-11-04, −8.739 | +0.140 | 3.07 to 3.66 |
| Validation H1 | 2020-04-08, +9.525 | +0.106 | 2020-03-02, −6.614 | +0.146 | 0.30 to 2.00 |
| Development H1 minus control | 2011-08-22, +11.182 | +0.184 | 2011-09-19, −7.968 | +0.238 | 1.71 to 2.43 |
| Validation H1 minus control | 2021-10-29, +4.543 | +0.126 | 2020-03-02, −22.056 | +0.227 | −0.47 to 2.25 |
| Validation H1 excluding early pandemic period | 2021-03-12, +5.745 | +0.071 | 2020-03-02, −6.614 | +0.104 | −0.68 to 1.70 |

Removing 2020-03-12 through 2020-04-30 removes 34 eligible days and 55 pairs. Validation desk net
falls to **+0.080 bp per pair**, or +0.086 bp per day (NW t 1.17). Omitting 2021 gives the lowest
leave-one-year-out t for all three validation series shown above. The SUP-1 monthly correlation is
unavailable because the extract lacks both the monthly supply inputs and the held positions.
The day-level H1 exposures in [results.json](results.json) support that join when the inputs are available.

## Gate verdicts

1. **Development passed.** Pair mean is positive and the NW t of 3.65 exceeds 1.5.
2. **Validation passed.** The registered screen is a positive pair mean. Sampling uncertainty
   remains material at +0.115 bp per pair and daily t of 1.67.
3. **Benchmark passed.** Development H1 exceeds matched days by +0.207 bp per pair.
4. **Eligible for blind replication.** The two L1 screens support commissioning the independent L2
   replications. Buyback holdout evaluation follows the owner’s one-run L2 procedure.

## Six development tests

| Test | Pairs or outright trades | Desk net bp/pair | Daily NW t | One-sided Holm p | Daily mean without best / worst day, bp | Leave-one-year-out t |
|---|---:|---:|---:|---:|---:|---:|
| S1 Outright | 532 | +0.715 | 4.78 | 0.0000045 | +0.476 / +0.516 | 3.30 to 4.83 |
| S2 Enter at 08:45 | 521 | +0.066 | 2.12 | 0.0509 | +0.039 / +0.049 | 1.40 to 2.30 |
| S3 Reverse after close | 531 | +0.067 | 2.06 | 0.0509 | +0.040 / +0.049 | 0.98 to 2.46 |
| S4 Accepted-size diagnostic | 237 | +0.238 | 6.16 | 0.0000000022 | +0.071 / +0.075 | 4.56 to 6.47 |
| S5 Agency MBS | 998 | −0.031 | −1.14 | 0.8726 | −0.034 / −0.028 | −1.57 to −0.62 |
| S6 Purchases only | 517 | +0.200 | 4.12 | 0.000076 | +0.140 / +0.161 | 3.54 to 4.15 |

S1 carries outright duration exposure during QE. S4 weights returns by accepted par on the
subset with sufficient trailing coverage. The current day's accepted par becomes public after the
operation. Its t of 6.16 describes that subset of 237 pairs. The other 295 H1 pairs lacked the
trailing same-root history. A tradable sizing rule would use information available at entry.
S5 averages −0.031 bp per pair across 998 trades from 2014 through 2018.
Across H1 and the six secondaries, the development H1 deflated Sharpe probability was 0.580.
Validation H1 was 0.253 at the frozen development reference. The Sharpe deflation is descriptive
given dependence across days and across these variants.

## Replay conventions and data limits

- I used the inclusive dated maturity ranges, the six registered minimum terms (TN from launch),
  the latest qualifying close for each future and the nearest wholly uncovered hedge. Mixed buy
  and sell coverage would suppress the affected future. The amendment governs the price-return
  sign, so a rise in the price of a long leg adds to P&L. I used the frozen extract and its result
  rows, with the registered accepted-par cutoff. [New York Fed Markets Data API](https://markets.newyorkfed.org/static/docs/markets-api.html)
- Both legs use their operation-day dated contracts. Entry uses the last preceding session with a
  C1 mark in both, including the available deferred contract before its roll. Minute starts are UTC.
  Completed-bar lookup converts the operation clock using New York DST. An exit uses the last
  completed close within 15 minutes, and the 08:45 and 09:00 marks require exact bars. Desk costs
  apply to the registered number of fixed-size orders. Stress converts a dated tick plus USD 2.50
  per contract per round trip into yield bp using each leg's entry price and fixed duration.
- H1 keeps all eligible operation days in the daily denominator, including flats. I used Bartlett
  HAC with lags 6 and 5 in the primary windows and one-sided normal p-values for Holm. Sharpe
  annualisation uses the observed eligible-day rate over each full registered window, including
  idle years. Subgroup rates use that subgroup's eligible day count over the same calendar span.
- Where the registration leaves a convention open, S4 sums the day's accepted par across covering
  operations for the numerator. The denominator is the median of individual past accepted amounts
  for the same future over the preceding 60 eligible Treasury operation days, requiring 20 dates
  with coverage. It scales fixed-size unit P&L and costs together. S5 uses one ZN/ZF pair per
  qualified MBS date at the latest close. S6 retains H1's hedge choices and uses purchase-operation
  days. S3 requires a scheduled close strictly before 15:00.
- Of 1,592 Treasury rows, 935 map to scored pairs and 657 have a listed exclusion. That includes
  288 eligible operations whose ranges cover none of the six futures, 92 blocked by the absence of
  an uncovered hedge and one ZN mapping without an operation exit on 2020-02-28. The other 276
  were outside the date, operation-type or amount filters. The extract has eight eligible rows in
  2016–17, despite the coverage note in the registration. Six give priced pairs. The MBS study
  loses one eligible operation on 2014-10-03 because the session is absent from the extract.
- Eight pairs used an operation exit fallback. Twenty-six used C1 across an intervening unmarked
  session. No H1 pair required a 14:00–14:58 entry fallback on its chosen entry date. The extract's
  previous-session volume rule determines the operation-day front using information through the
  end of the preceding session. A traded leg switched on 9 development and 9 validation pairs,
  and some universe leg switched on 13 and 9. The required front convention can therefore depend
  on volume reported after the 15:00 entry decision. Even on unchanged days, the extract supplies
  no timestamped 15:00 front-selection snapshot. Trade marks also leave bid/ask execution and
  fill capacity unverified.
- Price replay applied a future-close corruption at every H1 pair's actual exit cutoff and
  preserved all 984 positions, marks and returns. Replacing all 1,592 Treasury accepted amounts
  while preserving their side of the eligibility cutoff kept H1 identical. These are invariance
  checks conditional on the frozen schedule and roll metadata. Synthetic checks cover an exact
  deadline, the late bar, the C1 session skip, DST, mixed directions and a same-contract roll entry.
  The results-time file lacks timestamped schedule vintages for a full availability audit.

## Relation to prior evidence

D'Amico and King estimate that the 2009 programme lowered yields by about 3.5 bp in purchased
sectors on operation days, except at very long maturities. The positive H1 gross means are
directionally consistent with local richening. H1 measures a later set of programmes, a specified
overnight-to-operation horizon, and a futures spread built from a delivery maturity proxy. Those
choices give a much smaller and economically different exposure. [D'Amico and King, Federal Reserve abstract](https://www.federalreserve.gov/pubs/feds/2010/201052/201052abs.html)

New York Fed Staff Report 1183 finds that 2020–22 purchases primarily smoothed security-level
relative-price deviations within sectors, with stronger effects during the market-functioning
phase and large effects in the 2–7 year sector. ZF gained in both windows, while UB contributed
most of the total net P&L. Removing the early pandemic window weakens validation. A nearest-neighbour futures hedge
has limited resolution for within-sector price changes or identifying which CUSIPs drove them.
[D'Amico, Gillet, Schulhofer-Wohl and Seida, NY Fed Staff Report 1183](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1183.pdf)

## Round 2

I would replicate the frozen H1 first, then reconcile the 15:00 information set using archived
schedule vintages and a front-contract choice frozen at entry. A single predeclared comparison
using the same cases and actual deliverable maturity would help distinguish the sector mechanism
from exposure to UB. A paired quote replay at the existing decision size would address the
gap between desk net and tick stress. The protected buyback window is separate from that work.

## Plain language

The futures linked to the Fed's buying tended to gain against nearby futures while the operation
was pending. The gain covered the desk's assumed costs in both periods and beat comparable days
without Fed coupon operations. It was small enough that charging a tick plus fees on each leg
turned it into a loss. Much of the money came from the ultra-long contract, and the later sample
relied heavily on 2021. That is enough to justify independent replication and makes entry timing
and actual fills central to the next check.

From the repository root, point `USTALPHA_DATA_DIR` at the frozen OPS-1 extract and run
`uv run --locked python research/signals/OPS-1/codex/study.py`. It writes `results.json` and
`trials.jsonl` alongside the script. The ten trial rows use the mean desk net per pair or outright
trade, with the study SHA-256. The benchmark rows are logged as descriptive comparisons.
