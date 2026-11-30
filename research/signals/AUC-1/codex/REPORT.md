# AUC-1 Treasury auction price pressure

## Round 2

- Applied the dated amendment excluding the USD 25 million 20-year contingency auction on
  2021-12-02. The development sample stayed at 386 and validation fell from 318 to 317.
- Used the rebuilt calendar to screen FRN dates as well as nominal and TIPS auction dates out
  of the placebo. Kept controls inside their own window and screened statements, early closes,
  degradation and quality exclusions. Retained one-sided matches and computed Newey–West
  statistics on one control mean per auction in auction order.
- Removed 64 duplicate pre-only entries. Applied Holm to 224 grid cells and four conditioners,
  using two-sided grid tests to report large losses as well as gains. Recomputed the deflated
  Sharpe from the variance of all 228 per-auction Sharpes.
- Used all earlier auctions with the same original tenor for conditioner histories, including
  the 2009 warm-up and TIPS where the tenor matches. Trailing windows skip missing observations.
  H-C1 uses a separate expanding median for each tenor.
- Verified that criterion 4 moves the post entry to +15m and keeps the exit at +185m, as in the
  Round 1 Codex implementation. Recomputed it on the amended sample.
- Repeated the headline summaries without FOMC-minutes dates and rematched the corresponding
  controls. Updated both figures, the causal and data audits, and the trial ledger.
- Added one AUC-1b proposal selected from 48 development variants, with its cost sensitivity,
  validation score and kill criteria. [Round 2 review](../review_r1.md) · [Amended pre-registration](../README.md)

### AUC-1b proposal

**Buy UB from 13:05 to 13:30 New York time on nominal 10-year reopenings that close at 13:00.**
Use the original term and reopening flag from the announced Treasury calendar. Exclude FOMC
statement days, scheduled or unscheduled, and FOMC-minutes dates. Apply the v1 early-close,
Databento degradation and global or root-specific quality screens. The early-close screen
requires a ZN minute trade after 14:00. The contingency auction is excluded under the amendment.
Use the dated front contract for the whole UB session. Reject inconsistent contract or session
identifiers, unordered or duplicate timestamps, invalid price data, missing or ambiguous ticks,
and active windows without a trade. Treat observed data-quality and fill screens as retrospective
eligibility checks.

Take one long DV01 unit per eligible auction, with exposures summed for any coincident events.
The simulated long opens at the first trade second at or after 13:05 and strictly before 13:30.
It closes at the last bar close whose second starts strictly before 13:30. The schedule gives
the direction and both clocks. There is no morning leg, and the rule reads no auction result
or estimated threshold. Compute gross as `10000 × (exit / entry − 1) / 18.5` yield-equivalent
bp. Charge one dated UB tick plus USD 2.50 for the round trip. In this extract the tick is
0.03125 price points, or USD 31.25 on USD 100,000 face. Convert total cost to price bps at the
entry and divide by 18.5. [Amended pre-registration](../README.md) · [Proposal specification and fill diagnostics](results.json)

The fixed search crossed four mappings (10y/TN, 10y/UB, 30y/UB, and both 10y and 30y on UB), two
event sets (all nominal issues or reopenings), and six clocks. The four short legs started at
−180m, −120m, −60m or −30m with a −1m exit. The two long legs began at +5m and exited at +15m or
+30m. Every trial excluded minutes days and paid for one round trip. I ranked the **48** variants
by development net Newey–West t, with ties in fixed search order, and scored only the winner in
validation. Round 1 had already examined this validation period, including 10y spillover on UB.
The validation result is descriptive. [All 48 development trials](results.json) · [Trial ledger](trials.csv)

| AUC-1b window, minutes days excluded | Auctions | Gross bp (t) | Cost bp | Net bp (t) | Net 95% HAC CI, bp |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development, Jun 2010–Dec 2018 | 51 | +0.456 (3.55) | 0.120 | +0.336 (2.66) | [+0.088, +0.584] |
| Previously seen validation, Jan 2019–Jul 2024 | 37 | +0.182 (1.14) | 0.110 | +0.072 (0.44) | [−0.249, +0.392] |

All eligible AUC-1b auctions traded, so the per-trade and per-eligible-auction means are equal.
One of the 48 candidates cleared t ≥ 2.5 in development. Its one-sided Holm p was 0.189 across
the exploratory search. The +15m exit on the same 51 reopenings earned +0.044 bp net (t = 0.67).
The +30m exit on all 85 eligible 10-year auctions earned +0.159 bp (t = 1.63). The chosen rule
clears the two thresholds for Claude to consider it for the merged pre-registration. Its edge
is sensitive to the exit clock and reopening filter, and validation median net was −0.011 bp.

**Why the trade could clear costs after July 2024.** A reopening adds duration to a bond that
already trades. Dealers may hedge portfolio duration into the auction and unwind part of that
hedge after the result, including in long-end futures. Buying UB for 25 minutes targets that
repricing before later flows dominate the session. One UB round trip and the longer contract
duration keep the yield-equivalent cost low. At 1.5 ticks plus the fee, development net was
+0.281 bp (t = 2.23) and validation net was +0.021 bp (t = 0.13). The sample means broke even at
4.04 and 1.70 ticks plus the fee, respectively. The validation headroom is thin. The 95th
percentile age of the exit print was 41.5 seconds in development and 26 seconds in validation.
Changes in hedge choice, crowding or execution prices could erase the observed margin.

**Proposed kill list**

1. Before the holdout, reject advancement if development net NW t is below 2.5 or validation
   net is zero or negative. Both thresholds passed here.
2. In the owner's single 2024-08-01 through 2026-11-20 holdout, reject the frozen rule if net is
   zero or negative or has NW t below 2.0 at the baseline cost.
3. Reject if holdout mean net is zero or negative at 1.5 dated ticks plus USD 2.50.
4. Reject if same-root, same-clock holdout controls average at least half the matched auction
   gross with control NW t of at least 2. Use the Round 2 seven-day directional matching and
   exclude minutes dates from both sides.
5. Reject if the mean net of a one-contract executable replay is zero or negative after the
   USD 2.50 round-trip fee. Replay at 13:05:01 and 13:30:01 using the displayed ask for the buy
   and bid for the sell, with at least one contract on each required side. Missing quotes leave
   executable economics unverified.

## AUC-1 primary results

**Reject the v1 standalone trade. Keep `watch` for auction timing as a conditioner.**
The gross development effect survives the updated placebo and the minutes-day exclusion.
The two-leg rule lost money in validation, where the post-auction mean was close to zero.
Returns below are yield-equivalent bp per eligible auction. Both legs traded on each eligible
primary event, so the mean per traded auction is the same. Parentheses contain Newey–West
t-statistics. Intervals are two-sided 95% HAC intervals. [Amended pre-registration](../README.md)

| Window | Minutes dates | Auctions | Pre gross (t) | Post gross (t) | Gross (t) | Cost | Net (t) | Net 95% CI |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | Included | 386 | +0.170 (1.56) | +0.272 (2.71) | +0.441 (3.02) | 0.391 | +0.051 (0.35) | [−0.236, +0.337] |
| Development | Excluded | 364 | +0.125 (1.09) | +0.204 (2.01) | +0.329 (2.18) | 0.388 | −0.060 (−0.40) | [−0.355, +0.236] |
| Validation | Included | 317 | +0.276 (1.81) | +0.023 (0.17) | +0.299 (1.62) | 0.393 | −0.094 (−0.51) | [−0.456, +0.268] |
| Validation | Excluded | 294 | +0.266 (1.71) | +0.006 (0.04) | +0.271 (1.46) | 0.393 | −0.121 (−0.65) | [−0.487, +0.244] |

| Window | Minutes dates | Median net bp | Net hit rate | Annualized net Sharpe | Gross 95% CI, bp |
| --- | --- | ---: | ---: | ---: | ---: |
| Development | Included | −0.060 | 48.7% | +0.117 | [+0.154, +0.728] |
| Development | Excluded | −0.085 | 47.8% | −0.139 | [+0.033, +0.624] |
| Validation | Included | −0.251 | 46.1% | −0.232 | [−0.062, +0.661] |
| Validation | Excluded | −0.255 | 45.6% | −0.289 | [−0.093, +0.636] |

| Registered criterion | Verdict | Evidence |
| --- | --- | --- |
| 1 · Development net | Triggered | Net +0.051 bp, t = 0.35, below the 2.0 minimum. Dropping minutes dates gives −0.060 bp, t = −0.40. |
| 2 · Validation net | Triggered | Net −0.094 bp. Dropping minutes dates gives −0.121 bp. |
| 3 · Placebo | Untriggered | Full control gross was −0.338 bp in development and −0.014 bp in validation, versus thresholds of +0.221 and +0.150 bp. The minutes-excluded control results also fall below the thresholds. |
| 4 · Execution decay | Flagged in validation | In development, delaying entry loses 53% of post gross with minutes dates and 71% without them. In validation the delayed post gross turns negative on both samples. See absolute effects below. |
| 5 · Holdout | Unrun | The primary trade triggered criteria 1 and 2. The extract ends on 2024-07-31. |

Criterion 4 holds the exit at +185m on the same auctions. The paired change in development
was −0.143 bp (t = −3.85), from +0.272 to +0.129 bp. Without minutes dates it was −0.144 bp
(t = −3.62), from +0.204 to +0.059 bp. Validation went from +0.023 to −0.068 bp (change −0.091,
t = −2.48), and from +0.006 to −0.090 bp without minutes dates (change −0.096, t = −2.37).
The percentage loss in validation, 388% including minutes dates and 1,686% excluding them, is
sensitive to dividing by a small positive baseline. The `watch` rule applies because criterion
1 fired, development gross had t ≥ 2, and criterion 3 stayed untriggered.

## Method and implementation choices

1. Match the FiscalData auction and FOMC calendars to New York sessions and use UTC timestamps
   for prices. Start with nominal fixed-coupon 5-, 7-, 10-, 20- and 30-year auctions. Map them
   to ZF, ZN, ZN, ZB and UB, respectively. Keep 13:00 closes. Screen the dates and fills under
   the amended pre-registration. The early-close and degradation screens are retrospective in
   this extract. [Treasury FiscalData](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/) · [Federal Reserve FOMC calendars](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm)
2. Short the dated front future from the first open at or after 10:00 to the close of the last
   trade second that starts strictly before 12:59. Go long from the first open at or after 13:05
   to the close of the last trade second that starts strictly before 16:05. Require a trade
   inside each half-open leg window. Divide the signed price change by the leg's own entry,
   scale it by 10,000 and divide by the root's fixed duration. Use one tick plus USD 2.50 per
   round trip, converted at the corresponding entry price.
3. Order eligible auctions by UTC competitive close and use the stable CUSIP order for any ties.
   Compute Bartlett Newey–West lag `floor(4 × (n/100)^(2/9))`, capped at `n − 1`. The full
   primary samples use lag five. Annualize the sample Sharpe with the square root of eligible
   auctions per elapsed calendar year. A hit requires strictly positive net P&L.
4. Match control dates one week before and after using the same root and clocks. Search outward
   on each side within the same study window until a full trading date passes the auction,
   statement, quality and fill screens. Average the available controls for each auction and
   apply HAC to that series and the paired difference in auction order. A control session may
   appear in multiple matches. For the minutes-excluded tables, remove minutes dates from both
   sides before matching again.
5. On development, grid pre entries start at `−L` with a `−1m` exit. Post entries are at +2m,
   +5m or +10m and the exit is `L` minutes after entry. The v1 grid retains the paired price
   coverage screen. Pre-only cells use a single +5m post coverage window and pay only for the
   pre round trip. Post-only cells pay only for the post round trip. None of the grid cells
   lost auctions at the price-coverage step. The +2m grid cells use only the auction clock.

The frozen primary direction, clocks, root map, tick model and kill thresholds follow the amended
pre-registration. Choices about the placebo weighting, single-leg grid coverage and conditioner
streams used for Sharpe deflation are documented here. The authorized local ledger holds the
Round 2 family, proposal search and registered diagnostics. [Amended pre-registration](../README.md) · [Trial ledger](trials.csv)

## Gross effect and matched controls

SR 1188 reports cash on-the-run Treasury swings of 0.68–1.19 bp across maturities in 1991–2024 and
0.33–0.91 bp in 2015–2024. In futures, mean gross on the primary set was +0.660 bp in 2010–2014
and +0.215 bp in 2015–2018. It was +0.299 bp in validation. The later pooled futures estimates
are smaller than the cited cash range, consistent with attenuation. Differences in deliverable
issues, fixed durations and the untraded interval from 12:59 to 13:05 prevent a direct adjustment
between the two studies. [Fleming, Liu and Nguyen, FRBNY Staff Report 1188](https://doi.org/10.59576/sr.1188)

| Window | Tenor and future | N | Pre / post bp | Gross bp (t) | Net bp (t) | Gross price bps | N ex minutes | Gross / net bp ex minutes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 5y / ZF | 90 | +0.286 / +0.299 | +0.585 (1.85) | +0.165 (0.52) | +2.400 | 84 | +0.438 / +0.017 |
| Development | 7y / ZN | 96 | −0.143 / +0.163 | +0.020 (0.12) | −0.436 (−2.68) | +0.126 | 96 | +0.020 / −0.436 |
| Development | 10y / ZN | 99 | +0.060 / +0.513 | +0.573 (1.67) | +0.117 (0.34) | +3.609 | 85 | +0.303 / −0.153 |
| Development | 20y / ZB | 0 | — | — | — | — | 0 | — |
| Development | 30y / UB | 101 | +0.470 / +0.113 | +0.584 (2.30) | +0.346 (1.36) | +10.796 | 99 | +0.558 / +0.320 |
| Validation | 5y / ZF | 63 | +1.138 / −0.297 | +0.840 (2.10) | +0.404 (1.02) | +3.446 | 60 | +0.841 / +0.406 |
| Validation | 7y / ZN | 69 | −0.136 / −0.021 | −0.157 (−0.49) | −0.626 (−1.92) | −0.989 | 69 | −0.157 / −0.626 |
| Validation | 10y / ZN | 68 | +0.149 / +0.147 | +0.295 (0.68) | −0.172 (−0.40) | +1.860 | 59 | +0.109 / −0.357 |
| Validation | 20y / ZB | 51 | −0.211 / +0.416 | +0.205 (0.77) | −0.151 (−0.55) | +2.774 | 42 | +0.209 / −0.152 |
| Validation | 30y / UB | 66 | +0.389 / −0.054 | +0.335 (0.51) | +0.111 (0.17) | +6.203 | 64 | +0.390 / +0.164 |

The 7y mapping lost money in both windows. The 5y validation gross came from the pre-leg,
while 20y gross came from the post-leg. No primary mapping had a net t ≥ 2. For 30y/UB, gross
and net were USD +171.72 and +104.22 per contract in development and USD +120.27 and +52.77 in
validation. The per-root and annual summaries include the minutes-excluded slices. [Results](results.json)

| Window | Minutes dates | Matched auctions | Slots (unique dates) | Control gross (t) | Control net (t) | Paired gross difference (t) | Paired net difference (t) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | Included | 386 | 768 (501) | −0.338 (−3.49) | −0.729 (−7.51) | +0.780 (4.83) | +0.779 (4.83) |
| Development | Excluded | 364 | 724 (468) | −0.373 (−3.17) | −0.761 (−6.47) | +0.701 (4.07) | +0.701 (4.07) |
| Validation | Included | 317 | 632 (431) | −0.014 (−0.08) | −0.407 (−2.49) | +0.313 (1.33) | +0.313 (1.33) |
| Validation | Excluded | 294 | 586 (401) | +0.028 (0.16) | −0.364 (−2.11) | +0.243 (1.01) | +0.243 (1.01) |

Four development and two validation auctions had a single valid control near the window
boundaries. Every eligible auction had at least one. Replacements moved 214 development and
291 validation slots outward from the one-week target, by at most five calendar days. The
full paired gross difference had a 95% interval of [+0.463, +1.096] bp in development and
[−0.147, +0.773] bp in validation. Negative control returns contributed to the development
contrast. The auction-order HAC uses the prescribed lag and may miss dependence from control
dates reused across distant observations. [Control dates and replacement audit](results.json)

![Average yield-equivalent futures changes on matched auction and control days](auction_yield_path.png)

The path sets each 10:00 opening print to zero and marks subsequent minutes with the last trade
strictly before each timestamp. It uses one price denominator per path. Implied yields rose into
auctions and fell soon after the result in both windows. The validation path subsequently
rebounded, leaving little gross through the registered 16:05 post-leg exit.

![Cumulative two-leg net P&L with and without minutes dates](cumulative_net_pnl.png)

The full cumulative sum ended at +19.50 bp in development and −29.77 bp in validation. Excluding
minutes dates moved those totals to −21.70 and −35.71 bp. The 22 development auctions on minutes
dates earned +1.873 bp net per auction. Four of six validation years were negative, with 2024
observed through July. [Year-level summaries](results.json)

## Robustness and multiple testing

The split at 2015 shows the decay before validation. Dropping minutes dates reduced development
gross from +0.660 to +0.536 bp in 2010–2014 and from +0.215 to +0.117 bp in 2015–2018. With
minutes dates excluded, 10y spillover on UB still had positive net in both windows, with wider
uncertainty than the full development estimate suggests. The last-day-of-month screen removed
no eligible primary auctions.

| Registered slice | Dev gross / net bp (net t) | Dev ex minutes | Val gross / net bp (net t) | Val ex minutes |
| --- | ---: | ---: | ---: | ---: |
| New issue | +0.303 / −0.110 (−0.61) | +0.243 / −0.169 (−0.98) | +0.351 / −0.069 (−0.34) | +0.351 / −0.072 (−0.34) |
| Reopening | +0.676 / +0.323 (1.42) | +0.488 / +0.144 (0.62) | +0.223 / −0.131 (−0.48) | +0.151 / −0.197 (−0.75) |
| Stress at 1.5 ticks | +0.441 / −0.115 (−0.78) | +0.329 / −0.224 (−1.49) | +0.299 / −0.262 (−1.42) | +0.271 / −0.289 (−1.55) |
| 10y auction on ZF | +0.843 / +0.421 (1.27) | +0.535 / +0.113 (0.35) | +0.357 / −0.078 (−0.18) | +0.135 / −0.299 (−0.74) |
| 10y auction on ZB | +0.628 / +0.280 (0.94) | +0.444 / +0.095 (0.31) | +0.609 / +0.263 (0.66) | +0.398 / +0.054 (0.13) |
| 10y auction on UB | +0.885 / +0.648 (2.11) | +0.773 / +0.535 (1.63) | +0.605 / +0.382 (1.00) | +0.463 / +0.241 (0.63) |

The conditioner histories contain 597 same-tenor calendar auctions through development,
including 77 before development and 113 TIPS records. No FRN matches the original tenor of a
primary auction. Calendar observations excluded from trading can contribute public award
or size history. H-C2 has 494 measurable pre-legs for history, including otherwise excluded
auctions with reliable prices in the full pre-window. There are no pre-development market
returns in the extract. Skipping missing values preserves the last six or 12 observed inputs
as applicable. Current results enter H-C3 at close +5m. H-C1 uses earlier results only, and
H-C4 uses offering size from the calendar. The TIPS history combines distinct securities with
different offering sizes, which matters for the H-C4 size contrast.

| Conditioner | Above / ready | Estimate bp (t) | Raw p | Holm p | Above / ready ex minutes | Estimate bp (t) ex minutes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| H-C1 · Prior dealer share, two-leg gross contrast | 59 / 386 | +0.228 (0.57) | 0.285 | 1.000 | 58 / 364 | +0.419 (1.05) |
| H-C2 · Prior concessions, gated post net with flats | 162 / 347 | +0.025 (0.39) | 0.350 | 1.000 | 148 / 327 | −0.017 (−0.29) |
| H-C3 · Current dealer share, post gross contrast | 195 / 386 | +0.349 (1.63) | 0.052 | 1.000 | 178 / 364 | +0.173 (0.85) |
| H-C4 · Offering size, two-leg gross contrast | 263 / 386 | +0.516 (1.86) | 0.031 | 1.000 | 243 / 364 | +0.403 (1.40) |

Dealer share is primary dealer awards divided by total accepted less SOMA. The tests use
strictly above-threshold values and one-sided HAC p-values from the specified contrasts or
gated mean. For H-C2, the 162 trades earned +0.059 bp per trade and +0.025 bp per eligible
auction, including warm-up flats. The eligible-auction mean was −0.052 bp at new issues and
+0.155 bp at reopenings. Dropping minutes dates reduced the overall per-trade mean to −0.043 bp.
The descriptive cuts leave the registered Holm family unchanged.

Of **228** testable hypotheses, 45 passed Holm at 5%, all losses. Forty were 2y/3y ZT cells,
and five were ZN cells (four 7y and one 10y). Gross on the registered 2y and 3y two-leg cells
was positive and net was approximately −0.57 to −0.60 bp. There were 75 positive grid means.
The highest annualized net Sharpe, **0.582**, was the 30y/UB short from −180m to −1m (101
auctions, +0.352 bp net, t = 1.55). Its deflated Sharpe probability was **1.35 × 10⁻⁸**.
The calculation uses the sample variance **0.06935** across all 228 per-auction net Sharpes,
an expected null maximum of 0.7395, the selected Sharpe of 0.1695, skew of −0.1603, and Pearson
kurtosis of 4.3185. For the three contrast conditioners the Sharpe comes from trading the
registered leg or legs on high readings and holding flat otherwise. The nominal trial count
includes correlated specifications and the Sharpe formula uses per-event moments without HAC.
[Bailey and López de Prado, The Deflated Sharpe Ratio](https://doi.org/10.3905/jpm.2014.40.5.094) · [Trial ledger](trials.csv)

## Data and execution audit

- The held-back extract has 1,482 calendar rows from 2009 through July 2024, including 129 FRNs
  from 2014-01-29 through 2024-07-24. In the analysis span there are 1,371 records. The primary
  set excludes 330 nominal 2y/3y auctions, 169 TIPS and 129 FRNs. Of the remaining records,
  40 were excluded for calendar or quality reasons, including the small-value test. All 703
  survivors had four prices. [Exclusions by auction](results.json)
- The extract has 1,440,033 ZN minute rows for 3,645 observed sessions. The script sorts by
  timestamp. The 2020-02-27 7y auction was excluded after degradation and a last ZN minute at
  13:19 ET. The quality-listed 2014-10-03 gap has zero ZN minute rows despite the dataset's
  available flag. The gap removes a control candidate and falls on no primary auction date.
- Of 9,103 in-scope instrument definitions, 2,769 reused a previously seen ID. Matching on
  root, ID, symbol and date gave a unique tick for all 20,697 front-contract sessions. The ZT
  tick changed from 0.0078125 on 2018-11-30 to 0.00390625 on 2018-12-03. TN is gated at its
  registered 2016-01-12 launch in the current form. [Contract and tick audit](results.json)
- Primary post exits used prints that were five seconds old at the median and 59 seconds old
  at the 95th percentile in development. These were one and 15 seconds in validation. Ages
  are measured from the end of the exit bar. The trade tape gives observed prints and time
  gaps, while spread, displayed size and execution at the scheduled deadline need quote data.
- Corrupting 11 result fields and the offering amount on all 1,482 records left the calendar
  and all 703 primary trades unchanged. Truncating at entry and corrupting later trade-bar
  inputs left clock, price and position unchanged across 16,547 v1 entry checks (37,319,625
  later bar inputs) and 1,339 proposal entry checks (1,079,490 later inputs). Counts include
  repeated uses of the same second for different legs. Synthetic fixtures check exclusive
  deadlines, no-fill cases, skip-missing history, dated tick economics and Holm. The four
  development tenor histories passed `assert_causal` at result-availability times.

With the corrected placebo, the v1 calendar signal is still a candidate input to a broader
forecast. A subsequent estimate of its incremental value would need timestamp-aligned cash
on-the-run, deliverable and futures quotes to measure transmission and achievable cost at
the same clocks. The separate AUC-1b proposal depends on post-close spillover after 10-year
reopenings and faces the quote-based kill criterion above.

## Website summary

We matched public Treasury auction times to second-by-second CME futures trades. The first rule
sold a future before the 1 p.m. auction and bought it after results, paying one tick and a fee
for each round trip. Auction days showed price pressure in development, but the two-leg rule
lost 0.094 basis points of yield-equivalent value per auction after costs in validation. A
follow-up buys ultra-long futures from 1:05 to 1:30 p.m. after 10-year reopenings. It cleared
the thresholds to be considered for an untouched test. The
already-examined validation window left a thin and uncertain margin after costs.

## Reproduction

Run `.venv/bin/python -B research/signals/AUC-1/codex/study.py` with `USTALPHA_DATA_DIR` pointing
to the supplied extract. Use `--self-check-only` to run the synthetic fixtures without the
extract. The study regenerates both PNGs, `results.json` and `trials.csv`. The only data used
after the development cutoff are the validation calendar and prices through 2024-07-31.

An independent calculation recomputed P&L for all 703 primary auctions and all 88 selected
AUC-1b auctions. It checked the selected date for each of 2,710 control slots across both
matching passes, and reproduced primary, proposal and placebo Newey–West estimates and both
Holm adjustments with `statsmodels`. It also reproduced the deflated Sharpe from the logged
trial statistics. A fresh run reproduced the JSON, CSV and both figures byte for byte.
`make format` and `make check` passed offline with 144 tests passed, one
network test and two synthetic `.env` tests deselected, and the three tests requiring the
separate Databento archive excluded from collection. The study also passed strict mypy.
