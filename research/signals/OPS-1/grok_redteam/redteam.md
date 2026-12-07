# OPS-1 red team

The four studies trade the same 984 pairs and the same gross to rounding. Repricing those pairs from the extract matches their published gross to 1e-15 bp. The agreement is with the operation file and the rolls. It is not four independent measurements.

Written kills, on the published nets this run recomputed: development mean net **+0.185 bp** a pair, daily Newey-West t **3.65** (764 eligible days); validation mean net **+0.115 bp**, daily t **1.67** (405 days). Kill 2 is the validation mean, not the t. No holdout window was read.

Numbers below are from `checks.py` into `results.json`. "Not measurable" means this run did not recompute that t or that day's P&L.

## Findings

Ranked by how far each one can move a written kill.

### 1. Five development days carry the t gate, and validation is 2021

Checked `concentration()` in `checks.py` (the daily net is the sum of published pair nets on days with a pair, and zero on every other eligible operation day). Lag is the pre-registered Newey-West lag.

| deletion | development | validation |
|---|---|---|
| full sample | mean pair +0.185, daily t 3.65 | mean pair +0.115, daily t 1.67 |
| without the best day | daily t **3.45** (mean daily +0.121) | daily t **1.44** (mean daily +0.106). That day is 18.3% of validation net |
| without the best five days | daily t **1.08**, mean daily +0.094 | daily t **0.24**, mean daily +0.039. Those five days are **70.4%** of validation net |
| without the best 1% of pairs | mean pair **+0.129** (6 pairs dropped) | mean pair **+0.059** (5 pairs dropped) |
| without 2021 | no 2021 operations in development | mean pair **+0.028**, daily t **0.30**. 2021 is **85.8%** of validation net (+44.75 bp of +52.18) |
| leave one development year out | daily t stays **3.07 to 3.66** | leave-one-year t is 0.30 (drop 2021) to 2.00 (drop 2019) |

Development still has a positive mean after the five-day cut, and no single year removes the t. The t gate of 1.5 does not survive the five best days (3.65 to 1.08). Validation's written kill is the mean. That mean stays positive after dropping 2021 (+0.028) and after dropping the best 1% of pairs (+0.059). The confirmation is one year: 2019 is −8.55 bp in total, 2022 is −0.12, 2020 is +16.09, 2021 is +44.75.

This is the check that can change the verdict. On the registered sample both kills still pass. A reading that asks the development t to survive its best week, or the validation mean to be spread across years, does not pass.

### 2. The hedge is inside the purchase, and removing that overlap raises the mean

Checked `sector_and_hedge()` and `hedge_overlap_summary()`. A future is "covered" when one date, the first day of the delivery month plus the minimum remaining term, sits in the operation range (`README.md` definition 2). The hedge is the nearest future that point leaves out (definition 4). The overlap statistic is the share of that future's whole deliverable basket that sits inside the day's ranges.

The purchased basket is inside the range: median overlap **0.94** in both windows. The hedge is not clean.

| | development | validation |
|---|---|---|
| median hedge-basket overlap | 0.080 | **0.504** |
| share of pairs with hedge overlap ≥ 25% | 0.259 | **0.637** |
| share with hedge overlap ≥ 50% | 0.036 | **0.553** |
| UB vs ZB, median hedge overlap (n = 272 / 121) | 0.229 | **0.504** |
| mean net, hedge overlap ≥ 25% | +0.254 | +0.113 |
| mean net, hedge overlap < 25% | +0.161 | +0.120 |

On a 20–30 year purchase the 15-year point that defines ZB lies outside the range, so ZB is the hedge, while about half of the 15–25 year basket is inside the range. That is the validation UB/ZB overlap of 0.50. The pair the result depends on is short a future whose basket is half purchased.

`counterfactual()` replaces a hedge whose overlap is at least 25% with the nearest future whose overlap is under 10%, and reprices that leg from the same entry and exit rules. Thresholds are this review's. Pairs with no such future (10) stay at the published result. Entry session did not change on any replacement.

| | development | validation |
|---|---|---|
| pairs replaced | 138 of 532 | 278 of 452 |
| mean net, published | +0.185 | +0.115 |
| mean net, after the replacement | **+0.295** | **+0.252** |
| replaced pairs only, published net to new net | +0.254 to +0.681 | +0.096 to +0.318 |

The dirty hedge does not manufacture the edge. Taking it out raises the mean by **+0.111 bp** in development and **+0.136 bp** in validation. The daily t of the replaced book was not computed.

### 3. Fixed durations leave a small level residual, and the residual is larger than the raw mean

Checked `attach_duration()`, `level_report()` and `ols()`. Modified duration is the closed form for a semi-annual par bond (`mod_duration()`, known answer 13.837782 years at 6% and 30 years, and a 1 bp price bump within 1e-4 years). The maturity is the short end of the basket when the GSW par yield there is below 6%, and the long end otherwise. That is the low-yield CTD approximation in `.claude/skills/portfolio-hedging/references/futures-ctd-and-roll.md`. The curve row is the last GSW date strictly before the entry session. Conversion factors are not in the extract, so this is not a futures DV01.

Zero legs had a par yield at or above 6%, so every leg used the short end. No curve row was missing. Mean ratio of that duration to the fixed table (ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5):

| root | development | validation |
|---|---|---|
| ZT | 1.048 | 1.048 |
| ZF | 0.952 | 0.961 |
| ZN | 0.970 | 1.001 |
| TN | 1.020 | 1.063 |
| ZB | 0.898 | 0.993 |
| UB | 0.922 | 1.092 |

The regression the brief asks for is published pair net on the same-window change in the 10-year yield, measured as ZN's own yield-bp move over the same entry and exit (`price_pairs()`, field `dy10_bp`).

| | development | validation |
|---|---|---|
| beta | **0.068** | **0.067** |
| R² | 0.055 | 0.043 |
| mean 10y change, bp | −0.368 | −0.263 |
| beta times that mean | −0.025 | −0.018 |
| mean net left after removing beta × change | **+0.210** | **+0.133** |
| daily t of that residual, zeros on days with no pair | **4.12** | **1.92** |

Removing the level exposure raises the mean (development +0.185 to +0.210, validation +0.115 to +0.133) and raises the daily t (3.65 to 4.12, 1.67 to 1.92). A parallel-shift story does not account for the P&L.

UB against ZB, the pair that dominates the t: beta 0.051 in development and −0.056 in validation; mean left +0.242 and +0.278 against raw means +0.233 and +0.288. The duration gap (UB ratio minus ZB ratio) is +0.024 and +0.094. The level P&L implied by that gap times the 10-year move averages +0.008 bp and +0.029 bp.

Signed residual DV01, `direction × 3000 × duration gap`, averages **+$21** in development and **+$126** in validation. Mean absolute residual is $97 and $201, against $3,000 a leg.

The purchased leg, in the trade's direction, averages +0.761 bp (development) and +0.546 bp (validation). The hedge leg contributes −0.492 and −0.346. Both futures rallied; the purchased one rallied more. The regression says almost none of the difference is the 10-year move.

The duration-gap regression drops 24 development pairs and 18 validation pairs whose par duration is not finite (OLS n is 508 and 434). The beta on the 10-year change uses all 984. Slope (a second curve factor) was not estimated.

### 4. More than half the gross is overnight, and the intraday slice does not pay the whole cost in validation

Checked `_timing_summary()` on the published gross, net, overnight and intraday fields. The whole pair cost is then charged to the intraday piece, which is the harder reading of a hold whose overnight half the registration thought might be empty (`README.md` section 6).

| | development | validation |
|---|---|---|
| overnight gross | +0.141 (52% of mean gross) | +0.118 (59%) |
| intraday gross | +0.128 | +0.081 |
| intraday after the full pair cost | **+0.044** | **−0.003** |

The registered H1 mean does not move: the overnight is after the 14:59 entry, and every entry in the reprice is the 14:59 bar (`entry_mark_not_1459` is 0). A rule that kept only the window up to the operation close would show about zero validation net after cost. The daily t of that slice was not computed.

### 5. The validation exit minute is wide, and a five-minute mark removes little

Checked `minute_report()` and the exit alternatives in `boundary_report()`. Range and volume are the traded minute divided by that root's median at the same New York clock, front contract, 08:00–15:00, full extract. The desk cost table was not opened.

| | development | validation |
|---|---|---|
| exit range ratio, median (p90) | 1.0 (3.0) | **2.0 (4.0)** |
| share of exits with range ratio > 2 | 0.12 | **0.27** |
| exit volume ratio, median | 1.61 | **4.32** |
| share of exits with volume ratio < 0.5 | 0.11 | 0.08 |
| entry volume ratio, median | 0.65 | 1.63 |
| share of entries with volume ratio < 0.5 | **0.39** | 0.06 |

Development exits are mostly 11:00 (513 of 532), with a normal range and 1.6 times typical volume. Validation exits are mostly 10:30 (302 of 452), twice as wide as that clock's median and about four times as active. The minute is busy, so the width is a mark question. Replacing the exit close with the mean of the five earlier one-minute closes changes gross from +0.268 to **+0.253** in development and from +0.199 to **+0.176** in validation. One minute earlier is +0.274 and +0.190. Cost is unchanged, so the net means move by the same amounts, to about +0.170 and +0.091. Both stay positive. The t of the smoothed exit was not computed.

The development entry is the thin minute: 39% of 14:59 bars print less than half that clock's median volume, at a normal range. Zero-volume exits: 0. One development exit is flat with volume at most 1.

The applied cost, published gross minus net, is **0.0834 bp** a pair in development and **0.0839** in validation. An additive cost per root fits every pair with maximum error 7e-16 bp (`root_costs()`). Those per-root numbers were not written. `README.md` section 4 says the desk cost is about 0.2 bp a pair. A flat 0.20 bp on the measured gross leaves development net **+0.068** and validation net **−0.001**. The kill uses `desk-v1`, which is the 0.083 bp above, so the written validation kill stays at +0.115. The power sentence and the cost that was charged differ by about 0.12 bp.

### 6. Rolls, holidays and half days do not produce the mean

Checked `boundary_report()` after `price_pairs()`.

Repriced gross minus published gross: maximum absolute error **3.6e-15 bp** in both windows. The sign used is the amended one (a long gains when the price rises). The minus sign in the original definition 7 would have flipped both means.

| | development | validation |
|---|---|---|
| entry more than one session before the operation | 10 pairs, mean net +0.337 | 16 pairs, mean net **−0.403** |
| mean net if those pairs are dropped | +0.182 (from +0.185) | **+0.134** (from +0.115) |
| front contract at the entry differs from the operation-day front | 11 pairs, mean net +1.078 | 12 pairs, mean net **−0.422** |
| mean net on the pairs that do not switch | +0.166 | +0.130 |
| of which the entry contract was the second contract | 11 | 12 |
| `rolled` flag on the operation day | 9 | 9 |
| exit used a fallback bar | 5 | 3 |
| entry on a session whose last bar is before 15:00, or with no 16:00 bar | 0 | 0 |

Holiday and roll holds add to development and subtract from validation. Dropping them does not take either mean through zero. The 18 `rolled` flags are the 9+9 above. The 23 second-contract entries are the 11+12. The five-pair gap between those counts is the switches that are not flagged `rolled` on the operation day (3 development and 5 validation have a session gap above 1 and a switch). The studies that report 18 and 23 are counting the same rows.

The one pair the rebuild has and the studies do not trade is 2020-02-28, long ZN short ZF, exit 11:00 (`compare_map()`). Claude, Codex, Grok and Antigravity each list that day as a missing exit on a degraded session. It is outside the 984. Its P&L was not computed.

### 7. Overlap with the live sleeves is a small correlation

Checked `overlap_report()` against `FOMC-1/claude/events_h1.csv`, `EOM-1/claude/events_zn.csv` and `EQS-1/claude/events.csv`, rows tagged development or validation only.

FOMC-1's hold is 15:00 on T−2 through 15:00 on T+1. An operation on T−1, T or T+1 overlaps it. EOM-1's hold is 15:00 on E−3 through 15:00 on the last session. EQS-1's open tranche (positive `q_units`) runs from the entry month-end to the exit month-end, and the correlation is of those group sums because EQS has no published daily book.

| sleeve | development corr (groups) | development t if those days are dropped | validation corr | validation t if dropped | share of OPS net on the overlap |
|---|---|---|---|---|---|
| FOMC-1 | −0.17 (27) | 3.94 (from 3.65) | −0.14 (17) | 1.54 (from 1.67) | −0.06 / +0.11 |
| EOM-1 | −0.12 (43) | 3.39 | +0.09 (24) | 1.57 | +0.12 / +0.09 |
| EQS-1 | +0.09 (19) | **0.86** | +0.09 (8) | 2.14 | +0.89 / +0.15 |

The EQS development t of 0.86 is what you get by deleting 353 of the operation days that have a pair. The correlation on the 19 groups is +0.09, so the P&L is not EQS's P&L. Validation gets stronger when EQS-overlap days are removed. FOMC overlap days lose money in development (mean pair-day net −0.153 on the overlap, +0.221 off it).

Same-day OPS pairs, on days with exactly two: correlation **+0.07** (17 development days) and **+0.69** (47 validation days). Validation's 452 pairs are a narrower book than the pair count. The decision t is already computed on the daily sum, which adds those pairs once.

### 8. The operation file and the bars do not show the errors that would fake a t

Checked `load_ops()`, `load_contracts()`, `_bar_quality()` and `_release_class()`.

The operation file has 1,592 rows. Duplicate operation ids, direction-versus-type disagreements, unparsed dates, unparsed maturities, ranges with the start after the end, accepted above submitted, non-positive accepted, weekend dates and closes outside 07:00–17:00 are all zero. Six in-sample coupon rows are under USD 100 million and stay out of the map. Seven coupon rows are accepted between USD 100 million and USD 250 million (2014: 1, 2016: 2, 2017: 4). Three ranges are shorter than 30 days. The P&L without those ten rows was not recomputed.

`releaseTime` is a clock with no date on all 1,592 rows. The claim that the schedule was known before the entry session cannot be checked from this field.

Contracts: 294 fronts and seconds, no missing instrument row, no tick conflict on the same id and symbol, no expiration month that disagrees with the symbol month code.

Bars, six roots, 2.0 to 4.5 million rows each: duplicate timestamps, high below low, close outside the high-low, non-positive volume, sessions without exactly one front, front id disagreeing with the rolls, bars with no tick, and daytime New York dates that are not the session date are all zero.

### 9. The papers quoted in the registration do not describe the sector that produces the t

The four studies share the sign, the 15:00-previous entry, the point-in-range sector, the fixed durations and the window cut. The rebuild matches their map, so those choices were applied to the file as written.

What the registration cites, from `research/signals/QUEUE_proposal_2026-12-05.md` (the same sentences the README compresses):

- D'Amico and King, *Journal of Financial Economics* 108(2), 2013, as quoted from the FEDS 2010-52 abstract (https://www.federalreserve.gov/pubs/feds/2010/201052/201052abs.html ; record https://econpapers.repec.org/RePEc:eee:jfinec:v:108:y:2013:i:2:p:425-448): purchase operations "caused an average decline in yields in the sector purchased of 3.5 basis points", "**except at very long maturities**". The queue note says the regression design, level or relative, was not read. The t in this library is the long end: UB against ZB is +0.233 bp net in development (272 pairs) and +0.288 in validation (121 pairs), from the same OLS block as finding 3.
- D'Amico, Gillet, Schulhofer-Wohl and Seida, NY Fed Staff Report 1183, February 2026 (https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1183.pdf), as quoted in the queue: flow effects "mostly affect relative price deviations within a sector" and are "quite large in the **2- to 7-year sector**". The relative sign is what H1 trades. The sector in that sentence is not UB/ZB.

The measured means do not move because of this. The common story the studies repeat is ahead of what those two sources, as quoted in the repo, support.

## What would change the verdict

On the registered sample, kill 1 and kill 2 still pass after the level residual, the clean-hedge replacement, the roll and holiday cuts, and the sleeve cuts that are actually identified. Two readings would not:

- Development daily t is 1.08 without its best five days, below 1.5. The mean stays positive.
- Validation's +0.115 is +0.028 without 2021. The written kill still passes. The out-of-sample confirmation does not spread past that year.

A flat 0.20 bp cost, the figure in the power paragraph, would put the validation mean at −0.001. The decision cost is the 0.083 bp `desk-v1` charge, and under that charge the mean stays +0.115.

## Checks

| check | where | result | move in development net / t | move in validation net / t |
|---|---|---|---|---|
| Four pair lists are the same keys | `load_published()` | 984 = 984 = 984 = 984; no key unique to one study; Claude vs Gemini entry sessions differ by 0 | none | none |
| Gross, Grok vs Claude / Gemini | same | max abs 5.0e-5 / 5.0e-7 bp | rounding | rounding |
| Overnight gross, Grok vs Claude | same | max abs 5.0e-5 bp | rounding | rounding |
| Reprice published pairs | `price_pairs()` | max abs gross error 3.6e-15 bp | none | none |
| Map rebuilt from operations and rolls | `compare_map()` | 984 matched; 1 extra, 2020-02-28 ZN/ZF, the documented missing exit | none (not in the 984) | none |
| Operation-file hygiene | `load_ops()` | 1,592 rows; the failure counts in finding 8 are zero | none | none |
| Coupon rows under USD 100m | same | 6, excluded by the filter | not measurable | not measurable |
| Coupon rows accepted USD 100–250m | same | 7 (2014, 2016, 2017) | not measurable | not measurable |
| Ranges shorter than 30 days | same | 3 | not measurable | not measurable |
| `releaseTime` has a date | `_release_class()` | 0 of 1,592 | not measurable | not measurable |
| Contract tick and expiry month | `load_contracts()` | 294 contracts; 0 conflicts; 0 month mismatches | none | none |
| Bar quality, six roots | `_bar_quality()` | every failure count is 0 (finding 8) | none | none |
| Daytime clock date equals the session | `bar_caches()` | 0 mismatches | none | none |
| Half days in the calendar | `load_rolls_and_sessions()` | 93 sessions end before 15:00; 0 traded entries fall on one | none | none |
| Entry is the 14:59 bar | `boundary_report()` | 0 exceptions | none | none |
| Duration formula | `assert_duration_formula()` | 13.837782 years; 1 bp bump within 1e-4 | none | none |
| Yield at or above 6% | `attach_duration()` | 0 legs; short-end CTD throughout | see finding 3 | see finding 3 |
| Missing curve row | same | 0 | none | none |
| Beta of net on the 10y change | `level_report()` | 0.068 / 0.067 | mean +0.185 to +0.210; t 3.65 to 4.12 | mean +0.115 to +0.133; t 1.67 to 1.92 |
| Duration ratios vs the fixed table | same | 0.90 to 1.09 | inside finding 3 | inside finding 3 |
| Implied level from the duration gap | same | mean +0.005 / −0.002 bp; R² about 0 | gross left +0.273 / +0.210 on the finite subset | same |
| Residual DV01 | same | mean signed +$21 / +$126; mean abs $97 / $201 | not a P&L deletion | not a P&L deletion |
| UB/ZB level beta | `_subset_level()` | 0.051 / −0.056 | mean left +0.242 vs +0.233 | mean left +0.278 vs +0.288 |
| Hedge basket overlap | `hedge_overlap_summary()` | median 0.08 / 0.50 | finding 2 | finding 2 |
| Replace hedges with overlap ≥ 25% | `counterfactual()` | 138 / 278 pairs | mean +0.185 to +0.295; t not computed | mean +0.115 to +0.252; t not computed |
| Desk cost is additive across the two roots | `root_costs()` | max abs error 7e-16 bp; cost 0.0834 / 0.0839 bp | none under desk-v1 | none under desk-v1 |
| Flat 0.20 bp instead of the applied cost | arithmetic on the published gross | power sentence, not the decision cost | mean would be +0.068; t not computed | mean would be −0.001; t not computed |
| Session gap above 1 | `boundary_report()` | 10 / 16 pairs | mean +0.185 to +0.182 | mean +0.115 to +0.134 |
| Front switch vs the entry session | same | 11 / 12 pairs | pair mean on the rest +0.166; daily t not recomputed | pair mean on the rest +0.130; daily t not recomputed |
| Exit fallback, zero-volume exit | same | 5 and 3 fallbacks; 0 zero-volume | not measurable | not measurable |
| Exit replaced by the prior five-minute mean | same | gross +0.253 / +0.176 | about −0.015 on the net; t not computed | about −0.024 on the net; t not computed |
| Exit one minute earlier | same | gross +0.274 / +0.190 | about +0.006; t not computed | about −0.010; t not computed |
| Best day | `concentration()` | 6.4% / 18.3% of net | t 3.65 to 3.45 | t 1.67 to 1.44 |
| Best five days | same | 27.2% / 70.4% of net | t 3.65 to **1.08** | t 1.67 to 0.24; mean daily +0.039 |
| Best 1% of pairs | same | 6 / 5 pairs | mean +0.185 to +0.129 | mean +0.115 to +0.059 |
| Best year | same | 2010 is 29% of development net; 2021 is 86% of validation net | LOYO t 3.07 to 3.66 | without 2021, mean +0.028, t 0.30 |
| Leave each other validation year out | same | 2019, 2020, 2022 | — | t 1.70 to 2.00; means stay positive |
| FOMC-1 overlap | `overlap_report()` | corr −0.17 / −0.14 | t 3.65 to 3.94 | t 1.67 to 1.54 |
| EOM-1 overlap | same | corr −0.12 / +0.09 | t 3.65 to 3.39 | t 1.67 to 1.57 |
| EQS-1 overlap | same | corr +0.09 / +0.09; 353 development pair-days inside a tranche | t 3.65 to 0.86, sample deletion | t 1.67 to 2.14 |
| Two OPS pairs the same day | `_multi_pair()` | corr +0.07 / +0.69 | 17 days, 25% of net | 47 two-pair days, 28% of net on all multi-pair days |
| Exit and entry minute vs the clock median | `minute_report()` | finding 5 | see the five-minute mark | see the five-minute mark |
| Overnight vs intraday | `_timing_summary()` | overnight is 52% / 59% of gross | intraday after full cost +0.044; H1 unchanged | intraday after full cost −0.003; H1 unchanged |
| Holdout | `main()` notes | not read; sleeve files filtered to development and validation | — | — |
