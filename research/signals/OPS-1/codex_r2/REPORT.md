# OPS-1 Round 2 · Codex

**Selection — R1, the long end.** R1 earned +0.093 bp per eligible development operation day and
+0.254 bp per pair after desk costs. Its daily Newey–West t of 6.39 led the two variants with positive
development `tick-v1` net. Validation was +0.271 bp per pair, clearing the veto. Of the 278
development pairs, 272 were UB/ZB. The tick-stress margin was +0.030 bp per pair with t = 0.77.
R1 and the R8 proxy had prior validation exposure. The buyback holdout stayed sealed.

## Results

P&L is in yield bp per pair or eligible operation day, per base USD 3k DV01 unit. All t statistics
use the chronological daily sum on 764 development and 405 validation operation days, including
flat days, with Amendment 2's lag rule. H1 reconciled with Codex Round 1 on the dated pair identities,
daily gross and headline metrics. [OPS-1 pre-registration and amendments](../README.md)

| Rule | Dev pairs | Dev gross/pair | Dev desk/pair | Dev desk/day | Dev desk t | Dev tick/pair | Val pairs | Val desk/pair | Val desk t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | 532 | +0.2682 | +0.1848 | +0.1287 | 3.65 | −0.1044 | 452 | +0.1155 | 1.67 |
| **R1** Long end | 278 | +0.3318 | +0.2543 | +0.0925 | **6.39** | **+0.0298** | 129 | +0.2715 | 2.96 |
| R2 Duration hedge | 278 | +0.3391 | +0.2616 | +0.0952 | 6.00 | +0.0070 | 129 | +0.2143 | 3.01 |
| R3 Long end with give-back | 277 | +0.4786 | +0.3235 | +0.1173 | 5.51 | −0.1253 | 129 | +0.3383 | 2.47 |
| R4 Risk-weighted H1 | 528 | +0.3720 | +0.2586 | +0.1787 | 4.91 | −0.1107 | 452 | +0.0821 | 1.53 |
| R5 Risk-weighted with give-back | 527 | +0.5562 | +0.3293 | +0.2271 | 4.59 | −0.4095 | 452 | +0.0047 | 0.08 |
| R6 Exclude ZT | 505 | +0.2815 | +0.1977 | +0.1307 | 3.99 | −0.0767 | 379 | +0.1125 | 1.47 |
| R7 Entry-session front | 514 | +0.2467 | +0.1633 | +0.1099 | 3.19 | −0.1247 | 429 | +0.1323 | 1.98 |
| R8 Clean-hedge proxy | 532 | +0.3831 | +0.2936 | +0.2044 | 4.70 | −0.0002 | 452 | +0.2519 | 3.33 |

Validation net was positive for all rules. The development ranking used desk t among tick-passers,
then applied the validation veto. Sharpe deflation included 15 distinct rules, counting H1 once,
using the six recorded Codex Round 1 secondary Sharpes. R1's deflated Sharpe probability was 0.9994
under the toolkit's moment-based approximation. The daily HAC t and tick stress govern selection.
[Registered variant list](../review_l2.md#round-2-under-amendment-3-what-to-declare)

## Development diagnostics

The deletions remove the specified dates and their pairs. Newey–West runs in date order after each
deletion. Gross slices follow the traded position through 15:00, with P&L flat after exit. R3 and R5
include the reversal in the intraday slice. The 08:59 bar close uses the Amendment 2 fallback.
All completed development pairs had split marks. R1 earned 68% of its gross overnight. Individual
year-deletion and purchased-future results are in [results.json](results.json).

| Rule | Desk bp/pair without best five days | Desk t without best five days | Leave-one-year-out desk t range | Overnight gross/pair | Intraday gross/pair |
|---|---:|---:|---:|---:|---:|
| H1 | +0.1364 | 2.72 | 3.07–3.66 | +0.1406 | +0.1277 |
| R1 | +0.2162 | 5.86 | 4.88–6.45 | +0.2257 | +0.1062 |
| R2 | +0.2229 | 5.48 | 4.63–6.06 | +0.2334 | +0.1057 |
| R3 | +0.2637 | 4.90 | 4.07–5.64 | +0.2273 | +0.2513 |
| R4 | +0.2150 | 4.20 | 4.04–4.92 | +0.2290 | +0.1430 |
| R5 | +0.2691 | 3.85 | 3.49–4.64 | +0.2299 | +0.3263 |
| R6 | +0.1530 | 3.44 | 3.44–4.00 | +0.1597 | +0.1218 |
| R7 | +0.1166 | 2.29 | 2.74–3.20 | +0.1274 | +0.1194 |
| R8 | +0.2326 | 3.95 | 4.01–4.71 | +0.2542 | +0.1289 |

## Implementation readings and limits

- **R2.** Both legs use semiannual par-bond modified duration from entry to the dated sector
  maturity. Interpolate the last usable GSW par yields with `available_at` at or before 15:00 New
  York. The extract models publication with a ten-weekday lag and uses the available historical
  vintage, which can contain revisions. [Federal Reserve nominal yield curve and release notes](https://www.federalreserve.gov/data/nominal-yield-curve.htm)
- **R3/R5.** The reversal is a second round trip sized at its operation-close entry mark. The
  combined cycle pays eight orders before risk scaling. One development operation closed at or after
  15:00, so its cycle had no reversal window.
- **R4/R5.** Use the preceding 60 exchange sessions, with same-contract returns and gaps omitted
  within that window. The inverse-volatility reference is the expanding median of strictly earlier
  marked entries. The first usable batch has unit weight. Scale gross and both costs by the clipped
  weight. Four H1 development pairs lacked a usable trailing estimate.
- **R7.** Rerun sector and hedge mapping on the prior exchange session's fronts and hold those dated
  contracts through the exit. The calendar combines CBOT business days and observed holiday
  sessions. Require both C1 marks on the immediate previous session and both old-contract exit marks.
- **R8.** The extract lacks dated CUSIP-level basket par, so the score uses the red-team fraction of
  eligible maturity dates in the union of purchase ranges. The proxy changed 136 development
  entries. It uses historical dated grades, a 30-year proxy endpoint for UB and the registered H1
  contract convention. The literal par-weighted gate and ranking remain unverified.
  [Red-team overlap method](../grok_redteam/redteam.md#2-the-hedge-is-inside-the-purchase-and-removing-that-overlap-raises-the-mean), [CME grade definitions](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html), [Historical ZN grade](https://www.cmegroup.com/notices/ser/2022/12/SER-9102.pdf)

Overbroad reads of the review and shared trial ledger showed Claude's published Round 2 summary
and some aggregate rows. The scorer uses the frozen extract and Codex's own Round 1 artifacts.
R1's reconciliation here therefore has prior exposure.
