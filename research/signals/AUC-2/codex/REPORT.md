# AUC-2 · Codex round one

**H1 passes all five registered round-one gates.** The spread earned **+1.040704 yield bp per
eligible event** in development (96 auctions, Newey–West t = 2.037) and **+0.005927 bp** in
validation (75 auctions, t = 0.009). Validation cleared the sign gate by USD 17.78 per event at
the registered size. Its mean falls to −0.358 bp without its best auction and −0.247 bp under the
tick stress. The round-one pass merits independent review. The 2023 onward evaluation remains
sealed for this study.

## Rule and implementation

H1 shorts USD 3,000 DV01 of UB for 30-year auctions or ZB for 20-year auctions and buys USD 3,000
DV01 of ZN. It enters five marked ZN sessions before the auction at 15:00 New York and exits at
the auction-day mark. A C1 mark uses the close of the bar starting at 14:59, with the most recent
bar starting at or after 14:00 as the fallback. The same dated contract supplies both marks for
each leg. I converted each price return to yield bp with −10,000 divided by the registered
duration (UB 18.5, ZB 13.5, ZN 6.3, ZF 4.1). I charged `desk-v1` for all four orders. The
`tick-v1` stress replaces the desk charge with one outright tick as of entry plus USD 2.50 per
contract per round trip on each leg. I matched tick definitions on root, instrument ID, symbol
and the active date. These are mark-to-mark estimates at the registered DV01 and assume both
legs can fill at the marks. [AUC-2 pre-registration](../README.md),
[Shared conventions and costs](../../PROCESS.md)

Development and validation are evaluated separately by auction date. I used Bartlett
Newey–West standard errors on the ordered observations with the registered lag
`max(floor(4 * (n / 100) ** (2 / 9)), 2)`. The intervals use the normal approximation. Annualized
Sharpe scales the per-event Sharpe by the square root of eligible events per elapsed calendar
year. It summarizes the event series without a daily portfolio overlap adjustment.

I applied the registered trade and gate rules as written. For the validation carry average I
weighted the two mappings by their H1 event shares. The matched comparison is an equally
weighted mean of the within-event differences. I reported the five path steps using both the
initial mark denominator, which reconciles to H1, and the prior step mark denominator. The
post-auction rule uses the universal offering, close-time and grid checks, then applies the
FOMC, month-end and quality filters to the post-auction return sessions. It still needs both
endpoint marks. One-sided secondary p-values use the normal tail of the event Newey–West t.

## H1 results and gates

All cost and net figures use USD 3,000 DV01 per order. Stress net uses `tick-v1`. Each return
in the table is a mean per eligible event except where the column states otherwise.

| Sample | Auctions | Gross bp | Desk cost bp | Desk net bp | Desk net USD | Net NW t | Net annual Sharpe | Stress net bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 96 | +1.142584 | 0.101880 | **+1.040704** | +3,122.11 | 2.037 | 0.654 | +0.796295 |
| 2010–2014 | 48 | +1.965570 | 0.101880 | +1.863690 | +5,591.07 | 2.331 | 0.974 | +1.613186 |
| 2015–2018 | 48 | +0.319599 | 0.101880 | +0.217719 | +653.16 | 0.404 | 0.180 | −0.020596 |
| Validation | 75 | +0.100816 | 0.094889 | **+0.005927** | +17.78 | 0.009 | 0.005 | −0.247178 |

Development consisted of 96 thirty-year auctions with 32 new issues and 64 reopenings. Validation
had 46 thirty-year and 29 twenty-year auctions, with 27 new issues and 48 reopenings. Development
net median was +0.114 bp, sample SD 5.330 bp and hit rate 54.2%. Validation net median was
−0.614 bp, SD 5.597 bp and hit rate 45.3%. The net 95% HAC intervals were [+0.040, +2.042] bp and
[−1.354, +1.366] bp respectively.

| Gate | Registered test | Outcome |
|---|---|---|
| 1 | Development desk net > 0 and NW t ≥ 1.5 | **Pass**. +1.040704 bp, t = 2.037. |
| 2 | 2015–2018 development desk net > 0 | **Pass**. +0.217719 bp, t = 0.404. |
| 3 | Development matched H1 minus control > 0 | **Pass**. +1.467771 bp on 46 matched events, t = 1.614. |
| 4 | Validation desk net > 0 | **Pass**. +0.005927 bp, t = 0.009. |
| 5 | Development stress net > 0 given gates 1–4 pass | **Pass**. +0.796295 bp. |

### Concentration

Best and worst events and the means after removing each use desk net in yield bp. The range
omits one calendar year at a time and recomputes the registered t statistic.

| Series | Best date and bp | Mean without best | Worst date and bp | Mean without worst | Leave-one-year-out t |
|---|---|---:|---|---:|---:|
| H1 development | 2010-11-10, +17.186 | +0.871 | 2010-12-09, −9.998 | +1.157 | [1.347, 2.519] |
| H1 2010–2014 | 2010-11-10, +17.186 | +1.538 | 2010-12-09, −9.998 | +2.116 | [1.429, 3.037] |
| H1 2015–2018 | 2015-05-14, +12.650 | −0.047 | 2016-07-13, −7.389 | +0.380 | [−0.835, 1.150] |
| H1 validation | 2022-11-10, +26.911 | −0.358 | 2021-10-13, −9.376 | +0.133 | [−0.242, 0.187] |
| H1 minus matched control, development | 2011-03-10, +30.049 | +0.833 | 2018-11-07, −9.279 | +1.707 | [1.033, 2.193] |
| H1 minus matched control, validation | 2020-10-08, +5.318 | −0.229 | 2022-06-09, −8.381 | +0.627 | [−0.714, 1.002] |
| S6 development | 2010-11-10, +13.159 | +0.927 | 2011-02-10, −9.294 | +1.163 | [1.747, 2.712] |
| S6 validation | 2022-04-13, +16.979 | −0.047 | 2020-03-12, −14.226 | +0.375 | [−0.037, 0.810] |

Omitting 2011 brings the development t below 1.5. The 2015–2018 gate is sensitive to 2015-05-14
and the later half turns negative under stress. On 2022-11-10 the fixed-duration yield changes
were −9.057 bp on UB and −36.070 bp on ZN. The 27.013 bp gross spread gain came from the much
larger rally in ZN. Each leg used one dated contract at both endpoints. That event alone added
more than the total validation desk net.

| Year | H1 events | Gross bp | Desk net bp | Net NW t |
|---|---:|---:|---:|---:|
| 2010 | 5 | +4.201 | +4.099 | 1.677 |
| 2011 | 10 | +4.221 | +4.119 | 3.149 |
| 2012 | 9 | −0.891 | −0.993 | −1.105 |
| 2013 | 12 | +1.983 | +1.881 | 1.084 |
| 2014 | 12 | +1.279 | +1.178 | 1.015 |
| 2015 | 12 | +2.268 | +2.166 | 2.124 |
| 2016 | 12 | −0.279 | −0.381 | −0.341 |
| 2017 | 12 | +0.307 | +0.205 | 0.327 |
| 2018 | 12 | −1.017 | −1.118 | −1.130 |
| 2019 | 11 | −0.635 | −0.737 | −0.651 |
| 2020 | 18 | +0.244 | +0.149 | 0.131 |
| 2021 | 23 | +0.603 | +0.510 | 0.512 |
| 2022 | 23 | −0.162 | −0.255 | −0.149 |

| Tenor and sample | Events | Gross bp | Desk net bp | Net NW t | Stress net bp |
|---|---:|---:|---:|---:|---:|
| 30-year development | 96 | +1.143 | +1.041 | 2.037 | +0.796 |
| 30-year validation | 46 | +0.472 | +0.370 | 0.381 | +0.147 |
| 20-year validation | 29 | −0.487 | −0.571 | −0.790 | −0.873 |

## Benchmarks and diagnostics

| Benchmark | Development | Validation |
|---|---|---|
| (a) Zero | H1 desk net +1.041 bp | H1 desk net +0.006 bp |
| (b) Matched non-auction weeks | 46 matched. Control gross −0.735 bp, net −0.837 bp. Matched H1 net +0.631 bp. Paired gain +1.468 bp, t = 1.614. | 17 matched. Control gross −0.623 bp, net −0.725 bp. Matched H1 net −0.628 bp. Paired gain +0.097 bp, t = 0.107. |
| (c) Static carry | 1,217 UB–ZN windows. Gross +0.026 bp, net −0.076 bp. H1 minus carry +1.117 bp. | 563 windows per mapping. Tenor-weighted gross −0.507 bp, net −0.602 bp. H1 minus carry +0.607 bp. |
| (d) Short ZF, long ZN on H1 dates | 96 events. Gross +0.292 bp, net +0.198 bp, t = 0.710. | 75 events. Gross +0.433 bp, net +0.339 bp, t = 0.935. |

For (b), I screened each shifted window against the return sessions of every in-scope auction,
including excluded auctions, and applied its own calendar, quality and mark requirements. The
counts with zero, one and two valid controls were 50, 28 and 18 in development and 58, 11 and 6
in validation. The development paired 95% HAC interval was [−0.315, +3.250] bp. Individual
control windows could be reused up to twice, so the registered event-order t has limited ability
to capture dependence from shared dates. The ledger in `results.json` gives each accepted
control and the reason for each rejection.

Static carry averages overlapping five-session windows. Validation gross carry is −0.447 bp for
UB–ZN and −0.601 bp for ZB–ZN. Some static windows already hold the next contract at entry under
the exit-front convention, 32 of 1,217 in development and one per mapping in validation.
They are useful for measuring contract-consistent drift and rely on retrospective roll knowledge.

| H1 gross contribution per eligible event | T−5 to T−4 | T−4 to T−3 | T−3 to T−2 | T−2 to T−1 | T−1 to T |
|---|---:|---:|---:|---:|---:|
| Development | +0.764 | +0.337 | −0.368 | +0.422 | −0.014 |
| Validation | −0.269 | +0.011 | +0.055 | +0.478 | −0.174 |

Based on the initial marks, the steps reconcile to the H1 gross return on every event. The step
into the auction was slightly negative in development and reduced S6's mean by 0.174 bp in
validation. The development concession started earlier in the window.

All 142 eligible 30-year windows across the two samples contained a 10-year auction. Five of 29
eligible 20-year windows did as well. Among the 20-year validation events, the 17 with a 30-year
auction strictly inside the window earned −0.741 bp desk net. The other 12 earned −0.330 bp. The
sample sizes limit inference about the effect of overlapping supply.

Equal stated DV01 left meaningful exposure to ZN yield changes. Regressing the H1 net return on
the same-window ZN yield change gives beta −0.264 in development (HAC t = −4.30, R² = 0.259) and
−0.165 in validation (t = −2.64, R² = 0.128). Intercepts are +0.957 bp (t = 1.91) and +0.413 bp
(t = 0.64). These are descriptive regressions against contemporaneous returns. They show why
strong curve performance can coexist with a material rates exposure.

## Secondary family

| Registered development test | Events | Gross bp | Desk net bp | Net NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| S1 Post-auction rebound | 76 | +0.964 | +0.862 | 1.764 | 0.0389 | 0.1554 |
| S2 Full inverted V | 70 | +2.447 | +2.243 | 2.509 | 0.0060 | 0.0363 |
| S3 ZF hedge | 96 | +0.851 | +0.764 | 1.188 | 0.1173 | 0.2347 |
| S4 Swapped mapping | 96 | +0.751 | +0.668 | 1.625 | 0.0521 | 0.1563 |
| S5 Outright short | 96 | +0.826 | +0.779 | 0.785 | 0.2163 | 0.2347 |
| S6 Exit one session before auction | 96 | +1.156 | +1.054 | 2.385 | 0.0085 | 0.0427 |

S1 has its own post-window eligibility. S2 intersects S1 with H1 and pays eight orders. Its best
event was 2010-11-10 at +39.510 bp, with mean +1.703 bp after removal. Its leave-one-year-out t
ranged from 2.040 to 2.735. S5 pays two orders. S6 keeps the H1 event set and four orders, and
earned +0.275 bp gross and +0.180 bp desk net on 75 validation events (t = 0.327). The Holm
family uses development only. S2 and S6 cleared its 5% threshold.

The run logged seven registered rules including H1, three numerical benchmarks, and 15
candidate-window evaluations. With ten distinct logged candidates and their observed
development dispersion of per-observation Sharpe, H1's deflated Sharpe probability is 0.399 in
development and 0.030 in validation. Using the seven strategy rules alone gives 0.860 and 0.219.
These are sensitivity measures because benchmark observations can overlap and the candidates
share events and legs. The registered gate outcomes use the unadjusted H1 t and means.

## Evidence from cash Treasuries

Lou, Yan and Zhang's 1980–2008 cash sample covers 2-, 5- and 10-year notes. The working-paper
figures recorded in candidate card 35 show five-day moves into and after the auction of
+2.53/−2.32 bp for the 2-year, +2.67/−2.73 bp for the 5-year and +1.57/−2.00 bp for the 10-year. That
pattern motivates both H1 and the S1 reversal. The AUC-2 estimates are for fixed-duration
long-end futures hedged with ZN, in a different sample and with a different exposure to the
auctioned security. [Lou, Yan and Zhang (2013)](https://doi.org/10.1093/rfs/hht034),
[Working paper](https://www.fmg.ac.uk/sites/default/files/publications/DP684.pdf)

Staff Report 1188's Table A2 reports +2.731 bp pre-auction and −1.066 bp post-auction in the
on-the-run 30-year over its June 1991–July 2024 sample. The total inverted-V pressure was
3.796 bp, with 6.314 bp in 2007–2014 and 1.609 bp in 2015–2024, the latter statistically
indistinguishable from zero. Table A3 reports +2.762 bp pre-auction for the first off-the-run
30-year bond. The development H1 gross pattern is weaker than those full-sample cash moves
and decays from +1.966 bp in 2010–2014 to +0.320 bp in 2015–2018. The comparison is directional.
The futures' deliverable baskets, the 10-year auction in the hedge window and the ending mark
two hours after the auction close all affect the measured spread. The validation 20-year
result adds evidence outside the paper's tenor set. The table values were taken from the
repository's locally documented reading of the appendix. [NY Fed Staff Report 1188, Tables A2–A3](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf),
[Candidate card 35](../../QUEUE_proposal_2026-12-05b.md)

AUC-1b's intraday holdout found +0.06 bp pre-auction gross and −0.281 bp total net. That weighs
against expecting an auction-day rebound in newer futures data. The AUC-2 pre-registration
records partial exposure to the AUC-1 footprint and requires both H1 and S6 to be positive in
the single owner-run holdout. The forward window supplies the fully clean confirmation.
[AUC-1 final report](../../AUC-1/FINAL.md), [AUC-2 prior exposure and gate](../README.md)

## Coverage, exclusions and causal checks

| Sample | In scope | Kept | Excluded | Offering | Close time | Auction day outside G | FOMC | Month-end | Quality | No mark |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 103 | 96 | 7 | 0 | 1 | 0 | 5 | 0 | 0 | 1 |
| Validation | 81 | 75 | 6 | 1 | 0 | 0 | 5 | 0 | 0 | 0 |

The 2010-06-10 auction had no T−5 session in the extract. The 2012-09-13 11:30 close fails before
the FOMC screen. The USD 25 million test on 2021-12-02 fails the offering-size screen. For
2022-06-22, the missing ZN mark on 2022-06-20 moves T−5 to 2022-06-14, bringing the June 15
statement inside the return window. These explain the differences from the provisional counts
of 97 and 76. All 184 in-scope rows and their first exclusions reconcile in `events.csv`.

The extract's 3,238 CME sessions yielded 3,141 grid sessions with a front ZN C1 mark. The
script verifies the minute, roll and calendar row counts against the manifest. It records the
97 missing-grid dates and the fallback counts. Seven kept H1 windows in each sample span a
session present in the CME table that the C1 grid skipped. All kept H1 endpoints had exact
14:59 bars for both legs, and all five steps were observed. Each kept H1 contract was already
front at entry and stayed front through exit. There were no unmatched active instrument
definitions among the extracted C1 rows used to build the marks.

For each of the 184 auction-date cutoffs, I perturbed every later OHLC field across all five
roots, covering 6,421,508,252 field-and-cutoff pairs. The entry and exit sessions, signed
positions, mark timestamps and exclusion decisions stayed identical. I rechecked 31,238 entry
leg values available by their replay cutoff and every completed trade's return. Perturbing all
auction columns outside the announced-field allowlist left H1 identical, and flipping reopening
flags left every decision identical. Synthetic checks covered the deadline, the C1 fallback,
daylight saving time, dated tick lookup, return sign and a hand-calculated HAC result.

The replay conditions on the registered, realized session grid and exclusion metadata. It
establishes price and auction-result independence conditional on that metadata. Unexpected
session gaps, unscheduled FOMC statements, and published-calendar revisions would require an
as-of schedule and a prospective handling rule to reproduce this eligibility in real time.

## Round two

I would keep H1 frozen and use S6 as the single candidate for a shorter hold. The development
case is its Holm result, its relatively stable leave-one-year-out t, and its exit before the
auction-day exposure. I would prioritize reconciling the two sign gates across implementations
and checking that the exit clock and exclusion schedule can be specified from information
available at entry. I would carry the observed validation concentration into review and keep
the fixed holdout gates. A mechanism test of the remaining level exposure would require a
predefined hedge fit and an additional prospective comparison.

## In plain language

Selling the long-end Treasury future and buying the ZN hedge five sessions before long-bond
auctions made money in the older sample. The later sample earned about USD 18 per auction at
the prescribed size, and one unusually profitable auction kept that average above zero.
Closing the trade the day before the auction looked better in development, with only weak
support in validation. The rule clears the round-one thresholds by a narrow margin and still
needs convincing evidence on new auctions.

## Reproduction

With `USTALPHA_DATA_DIR` pointing to the authorized frozen extract, run
`uv run --locked python research/signals/AUC-2/codex/study.py` from the worktree root. The
script writes `results.json`, `events.csv` and `trials.jsonl` beside itself. A second run produced
all three files byte for byte. Each trial row carries the study source hash.

An independent calculation using timestamp group maxima and an intercept-only HAC regression
reproduced the 184 eligibility decisions, 171 H1 trades, 63 matched pairs, the remaining
benchmarks and all secondary results and Holm p-values. `make format` and `make check` passed,
with 655 tests passing and six deselected. The offline test run excluded the network test,
four tests that access data outside the extract, and the fixture that writes a `.env` file.
The study script also passed strict mypy when checked directly.
