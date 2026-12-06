# STIR-1 · Grok

SOFR minus EFFR, priced as the SR1–ZQ settlement spread and held on the three rules in
`research/signals/STIR-1/README.md` (Amendments 1 to 3). Development and validation are scored
separately. The holdout is not in the extract and was not run. All three rules **reject**.

S(m) = 100 × (SR1 settle − ZQ settle) of the same contract month, in basis points of rate.
Long S is long one SR1 and short one ZQ. A 1 bp move in S is USD 41.67 on a one-by-one spread
and USD 3,000.24 at 72 contracts a leg (USD 3k DV01 per leg). Every number below is per trade.
`results.json` keeps ten decimal places. No settlement price is written out.

## (a) What was done

`study.py` rebuilds every final from the FRED fixings, builds H1–H3, scores the 17-cell
development family, and checks causality on the scored trades (135 entry dates and 167
information dates, passed). Corrupting every settlement and fixing after an entry leaves
that entry's contract, side and entry spread unchanged. Corrupting them after the trade's
information date leaves the gross return unchanged. For H2 and H3 that date is the exit
settlement. For H1 it is the last calendar day of the contract month. Business days are
SOFR publication dates. A non-business day in a month average takes the previous SOFR
date's rate, including a weekend after the last print (30 November 2024 takes 29 November).
A weekday after the last print is missing. The RRP gate uses the print of the previous
business day, strictly below USD 100 billion, and treats a print more than five calendar
days stale as missing. Every scored trade had a same-day previous print.

Costs follow section 1. Each leg pays one tick on the entry date plus USD 2.50. The fee is
the pre-registered 0.06 bp (USD 2.50 / USD 41.67 is 0.059995 bp). On every scored entry both
ticks were 0.25 bp, so the spread paid 0.62 bp, about USD 1,860 at 72 contracts a leg. The
stress uses 1.5 ticks per leg and the same fee (0.87 bp on these dates). H2 and H3 are closed
before settlement and are still charged that entry cost only, because the pre-registration
says the cost is the same whether the trade is held to settlement or closed.

Statistics are per trade. The Newey–West t uses Bartlett weights, the classical divisor T,
and lag max(floor(4 (T/100)^(2/9)), 1), capped at T−1. An iid t is stored beside it. The kill
rules use the Newey–West t. Strategy cells use a one-sided normal p for a positive mean.
Holm is applied to the 17 development cells. The deflated Sharpe uses Bailey and López de
Prado (2014) and the cross-sectional variance of those 17 per-trade Sharpes. The cells share
trades, so that variance is smaller than an independent-trial variance and the probability
overstates how extreme the best cell is. `ustalpha.eval.desk_cost` is not used: STIR has no
desk-cost model, and that helper also returns a missing t below ten observations.

`n_variants_evaluated` is 17. `n_exploratory_variants` is 0. Reported and not counted: the
stress, H1 without September 2019, H1 with the May 2018 placeholder, the 2018–2019 versus
2020–2022 split, and the quarter-end minus other contrast. By-year rows use the contract
month's calendar year. For H2 the contract is month m+1, so the December 2022 entry is in
the 2023 row.

Deviations from a literal first reading, and why:

1. Amendment 2. SR1 rows before 2018-05-07 are not tradable. Decision H1 starts at the
   June 2018 contract (54 development trades, 24 validation). The May 2018 row is reported
   beside the decision sample. The verdict does not depend on it.
2. Amendment 1. The rebuilt fixing is the study's final value. The exchange final is a check.
   No compared leg differs by more than 0.5 bp (maximum 0.048 bp), so the study did not stop.
3. Amendment 3, convention C1. A missing entry takes the latest common non-final settlement
   on the anchor or up to three business days earlier. A missing exit takes the earliest
   within the next three business days. One scored primary entry moved. See section (e).
4. A tax date moves to the next SOFR date only when that date is at most four calendar days
   later. 15 March 2018 is before the first SOFR print (2018-04-03) and is excluded as
   `tax_date_not_in_extract`. It is not treated as a holiday shift to 3 April.
5. k(2024-11) is stored as 1 because 1 December 2024 is a Sunday and December SOFR is absent.
   A holiday on Monday 2 December would only raise k. The exit cannot fall before 3 December,
   which is after validation, so the event is holdout either way and is not priced.
6. Holdout H2 months whose next month starts on a weekend are listed and not priced. The
   weekend fixes k at 1 or 2, and a holiday could only raise it. Nine such months run from
   November 2024 through October 2026, including October 2026 (1 November 2026 is a Sunday;
   the contract is November 2026 and the entry month is still inside the holdout). Three
   weekday month-starts are not given a k: 1 January 2025 (Wednesday), 1 September 2025
   (Monday) and 1 January 2026 (Thursday). If those dates are Federal Reserve holidays they
   are the rest of the pre-registration's 12 holdout events. Assigning that holiday would
   invent the event, so they are named here and omitted from the exclusion list.
7. The extract's SR1 definitions end at December 2025. January 2026 through October 2026
   are excluded as `contract_not_in_extract` at each H1 horizon. They are holdout months
   and are not priced.
8. Era annualised means use that slice's own calendar: May 2018 through December 2019, and
   January 2020 through November 2022. Headline annualised means use the full window. The
   decision numbers are the per-trade means, not the annualised ones.
9. The CME SR1–ZQ intercommodity-spread tick is not reported. The pre-registration allows
   that cost line only after the tick history is confirmed from CME notices. This run had
   no network and no notice file.

The book E gates in section 7 are the decision rules. The intraday IC gate in the Treasury
research skill is a different book.

## (b) Primary results and kill criteria

| Rule | Window | N | Mean net bp | Mean gross bp | Median | NW t (lag) | Hit | USD / trade |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| H1 long to settlement | Development | 54 | −0.366 | +0.254 | −0.657 | −1.65 (3) | 0.39 | −1,099 |
| H1 | Validation | 24 | −0.402 | +0.218 | −0.489 | −2.00 (2) | 0.38 | −1,208 |
| H2 short the carry-over | Development | 18 | −0.301 | +0.319 | −0.370 | −0.93 (2) | 0.33 | −902 |
| H2 | Validation | 7 | −0.941 | −0.321 | −0.620 | −7.41 (2) | 0.00 | −2,825 |
| H3 short the tax dates | Development | 22 | −0.200 | +0.420 | −0.870 | −0.31 (2) | 0.23 | −599 |
| H3 | Validation | 10 | −0.545 | +0.075 | −0.620 | −2.90 (2) | 0.30 | −1,635 |

Development gross means are small and positive. Each is below the 0.62 bp cost. Validation
gross is still below the cost for H1 and H3, and is negative for H2.

Concentration, development then validation:

- H1. Skew −0.78, sd 2.68 bp. Worst is September 2019, entry 2019-08-30, net −10.69 bp.
  Best is December 2019, entry 2019-11-29, net +6.33 bp. Mean without the worst is −0.172 bp
  (t −0.67). Mean without the best is −0.493 bp. Leave-one-out t stays negative, from −2.54
  to −0.67. Stress mean −0.616 bp, t −2.77. Validation sd is 0.93 bp. Worst is July 2024,
  entry 2024-06-28, net −2.25 bp. Best is January 2024, entry 2023-12-29, net +1.60 bp.
  Leave-one-out t runs from −2.57 to −1.73. Stress mean −0.652 bp.
- H2. Skew +0.26, sd 1.43 bp. Worst is the January 2020 contract, entered 2019-12-23, net
  −3.37 bp. Best is the January 2019 contract, entered 2018-12-21, net +3.13 bp. Mean
  without the worst is −0.12 bp. Leave-one-out t runs from −1.94 to −0.53. Stress mean
  −0.551 bp, t −1.71. Validation sd is 0.51 bp and every trade lost. The best validation
  trade is still negative: the April 2023 contract, entered 2023-03-24, gross +0.25 bp and
  net −0.37 bp. The worst is the July 2023 contract, entered 2023-06-23, net −1.62 bp.
  The t of −7.4 is that tight cluster, on seven trades. It is not a large edge on the other
  side, and the sign is not flipped. Leave-one-out t stays below −4.9. Stress mean −1.19 bp.
- H3. Skew +3.35, sd 3.59 bp. The best trade is September 2019, entered 2019-09-09 (the 15th
  was a Sunday, so the tax date is Monday 16 September), gross +15.0 bp and net +14.38 bp.
  The worst is June 2022, entered 2022-06-08, net −4.62 bp. Mean without the best is −0.894 bp.
  Mean without both extremes is −0.708 bp. Leave-one-out t runs from −2.50 to +0.018.
  Stress mean −0.450 bp, t −0.69. Validation worst is June 2023, entered 2023-06-08, net
  −1.37 bp. Best is March 2023, entered 2023-03-08, net +0.38 bp. Stress mean −0.795 bp.

The sample skew of H1 development is negative while the mean (−0.37 bp) sits above the
median (−0.66 bp). The cubed September 2019 loss dominates the third moment, and the
December 2019 gain is enough to hold the mean above the median. The finals match the
exchange within 0.05 bp, so this is the shape of the sample.

Kill criteria, each rule on its own. Holdout was not run. `validated` is unreachable here.

| Gate | H1 | H2 | H3 |
|---|---|---|---|
| Development mean > 0 and NW t ≥ 1 | Fail (−0.37 bp, t −1.65) | Fail (−0.30 bp, t −0.93) | Fail (−0.20 bp, t −0.31) |
| Validation mean > 0 | Fail (−0.40 bp) | Fail (−0.94 bp) | Fail (−0.55 bp) |
| Development stress mean > 0 | Fail (−0.62 bp) | Fail (−0.55 bp) | Fail (−0.45 bp) |
| H1 blocked by the pre-2020 or ex-2019-09 clause | No | — | — |
| Verdict | **reject** | **reject** | **reject** |

H1's extra clause does not bind. The development mean is negative in 2018–2019 and in
2020–2022, and it stays negative after September 2019 is removed. The rejection is the mean
itself. At about 12 trades a year, the development loss is about USD 13,000 a year at USD 3k
DV01 per leg. These are small samples. The sign after the published cost is the result the
gates can support. The t statistics are not precise premia.

`h1_net_by_contract_month.png` shows each H1 trade. September 2019 is the rust bar.
`cumulative_net_by_window.png` restarts each window at zero. Development ends at −19.8 bp
(H1), −5.4 bp (H2) and −4.4 bp (H3). Validation ends at −9.7, −6.6 and −5.5 bp.

## (c) September 2019, and 2018–2019 against 2020–2022

September 2019 is one H1 trade. Entry 2019-08-30, entry spread −5.0 bp, rebuilt final
−15.07 bp, gross −10.07 bp, cost 0.62 bp, net −10.69 bp. The previous day's RRP was
USD 0.102 billion. Both legs had open interest, and the entry did not need convention C1.
The long, which sells funding insurance, lost about 10 bp of surprise beyond a 5 bp spread
that was already priced. The pre-registration's cash-market citations (Anbil, Anderson and
Senyuz, FEDS 2021-028; Klingler and Syrstad, Journal of Financial Economics 2021; Copeland,
Duffie and Yang) are named there and were not re-checked in this run.

Without that month, development H1 is 53 trades, mean net −0.172 bp, mean gross +0.448 bp,
median −0.653 bp, NW t −0.67. The gross drift of the insurance seller still does not clear
0.62 bp, and the t is below 1.

| Development slice | N | Mean net bp | Median | NW t | Hit |
|---|---:|---:|---:|---:|---:|
| 2018–2019 | 19 | −0.294 | +0.180 | −0.44 | 0.53 |
| 2020–2022 | 35 | −0.406 | −0.660 | −2.28 | 0.31 |
| All development, ex September 2019 | 53 | −0.172 | −0.653 | −0.67 | — |

The 2018–2019 mean is one month. Removing September 2019 from that slice leaves a mean of
+0.284 bp, and removing December 2019 as well leaves −0.072 bp. The scarce-reserve window
does not show a stable premium. The 2020–2022 slice is a steady loss: its leave-one-out t
stays between −2.81 and −1.51. Both flags
`positive_only_because_of_months_before_2020` and
`positive_only_after_removing_2019_09` are false.

The same September 2019 month is the H3 short that makes +14.38 bp net. The 2019 H3
development row is five trades with mean +2.23 bp. The other four average −0.81 bp
(March +0.88, April +1.63, June −2.62, December −3.12). That year row is not a cell in
the Holm family.

## (d) Secondary family and multiple testing

Seventeen development cells, declared in `SECONDARY` before scoring. Every Holm-adjusted
p is 1.00. No cell has a positive mean and a Newey–West t of 1 or more.

| Cell | N | Mean net bp | NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|
| H1 n=1, all months (the primary) | 54 | −0.366 | −1.65 | 0.95 | 1 |
| H1 n=1, quarter-end | 18 | +0.315 | +0.64 | 0.26 | 1 |
| H1 n=1, other months | 36 | −0.707 | −2.34 | 0.99 | 1 |
| H1 n=2, all | 53 | −0.012 | −0.03 | 0.51 | 1 |
| H1 n=2, quarter-end | 17 | +0.093 | +0.21 | 0.41 | 1 |
| H1 n=2, other | 36 | −0.061 | −0.13 | 0.55 | 1 |
| H1 n=3, all | 52 | +0.209 | +0.41 | 0.34 | 1 |
| H1 n=3, quarter-end | 17 | −0.289 | −0.42 | 0.66 | 1 |
| H1 n=3, other | 35 | +0.452 | +0.78 | 0.22 | 1 |
| H2 k≥1 (the primary) | 18 | −0.301 | −0.93 | 0.82 | 1 |
| H2 k≥1 and RRP gate | 13 | −0.293 | −0.66 | 0.75 | 1 |
| H2 k≥2 | 10 | −0.420 | −3.64 | 1.00 | 1 |
| H2 k≥2 and RRP gate | 7 | −0.477 | −3.19 | 1.00 | 1 |
| H3 exit +1 day (the primary) | 22 | −0.200 | −0.31 | 0.62 | 1 |
| H3 exit +1 day and RRP gate | 14 | +0.398 | +0.46 | 0.32 | 1 |
| H3 exit +3 days | 22 | −0.450 | −0.56 | 0.71 | 1 |
| H3 exit +3 days and RRP gate | 14 | +0.148 | +0.13 | 0.45 | 1 |

H1 at two months ahead starts in July 2018 (53 trades). June 2018 has no common entry: the
anchor is the April 2018 expiry, before SR1 traded. H1 at three months ahead starts in
August 2018 (52 trades); June and July are missing for the same reason.

The least-bad primary-style cell is H1 quarter-end at one month ahead: +0.32 bp, t 0.64,
and the best trade is still December 2019 while the worst is still September 2019. The
descriptive quarter-end minus other contrast, which is not in the 17, is +1.02 bp in
development (18 versus 36 trades, iid t 1.09, two-sided p 0.28) and −0.70 bp in validation
(8 versus 16, iid t −1.97, two-sided p 0.049). The sign reverses. That validation p is a
contrast on a small sample and was not a pre-registered test. It is not a finding.

The highest per-trade Sharpe is H1 at three months ahead on non-quarter-end months:
+0.45 bp, t 0.78, Sharpe 0.18 on 35 trades. Its deflated Sharpe against the 17-cell
cross-section is 0.062 (hurdle Sharpe 0.44). The primary deflated Sharpes are 0.000006
(H1), 0.005 (H2) and 0.019 (H3). None approaches 0.95.

The two positive H3 cells are the RRP gate. It keeps 2019, when RRP was near zero, and
drops the abundant-reserve years. H3 exit-next-day with the gate has mean +0.40 bp, median
−0.75 bp, t 0.46. The best trade is the same September 2019 short at +14.38 bp, and the
mean without it is −0.68 bp. The three-day exit with the gate has mean +0.15 bp and t 0.13;
without its best trade (September 2019, net +17.13 bp) the mean is −1.16 bp. The ungated
three-day exit loses −0.45 bp and its worst trade is March 2020, entered 2020-03-09, net
−6.87 bp. These cells fail the development t gate on their own, before Holm.

Realised development standard deviations are 2.68 bp (H1), 1.43 bp (H2) and 3.59 bp (H3),
against the pre-registered guess of 1.5 bp. H3 is wider because of one trade. With 22
development events, only a much larger mean than Gemini's 0.5–2 bp sketch would have
cleared a t of 2 after a 0.62 bp cost. The background note
`research/lit/gemini_app/stir_basis_2026-12-02.md` is unverified and is not a result of
this study.

## (e) Data problems, with the evidence

Rebuilt finals against the exchange. The extract holds 33 SR1 finals and 81 ZQ finals.
Forty-eight ZQ finals sit outside May 2018–November 2024 and were not compared. All 66
in-window leg comparisons are within 0.048 bp. No spread differs by more than 0.5 bp.
`stopped_for_review` is false. Pre-2018 ZQ months cannot be rebuilt on a SOFR calendar;
they are counted as outside the window.

SR1 listing. Fourteen SR1 rows fall on 2018-04-27 and 2018-05-04. Open interest and volume
are missing. They are excluded. If the May 2018 contract is forced back in, the entry is
2018-04-27, the entry spread is +37.75 bp, the rebuilt final is −2.97 bp, gross is −40.72 bp
and net is −41.34 bp. Open interest is zero. Development would be 55 trades, mean net
−1.11 bp, t −1.49, and would still reject. Convention C1 moves that unscored entry from
2018-04-30, where ZQ is present and SR1 is absent, to 2018-04-27.

Convention C1 on scored trades. One primary entry moved, and no exit moved. H1 July 2020
is anchored on 2020-06-30, the June expiry. SR1 of the July 2020 contract is present that
day and ZQ is not. The study uses 2020-06-29. The same missing ZQ print moves the secondary
entries of the August 2020 contract (n=2) and the September 2020 contract (n=3). The extract
does not say why that ZQ settlement is absent. Zero scored entries had zero open interest.

Last trading day against the last SOFR date. No month from May 2018 through November 2024
has a futures expiry different from the last SOFR date of that month. H1's anchor is the
expiry.

RRP. From 2018 the longest gap between RRP prints is five calendar days, and two gaps
exceed four days. No scored trade needed a stale print.

ZQ 2013-02 has two instrument ids and no overlapping session. It is before the window and
is not a traded month.

Holiday moves off the 15th, each the next SOFR print within four calendar days: 2018-04-15
to the 16th (before the window), 2018-09-15 to the 17th, 2018-12-15 to the 17th, 2019-06-15
to the 17th, 2019-09-15 to the 16th, 2019-12-15 to the 16th, 2020-03-15 to the 16th,
2022-04-15 to the 18th, 2023-04-15 to the 17th, 2024-06-15 to the 17th, 2024-09-15 to the
16th. The study does not consult a holiday calendar. The move is the next SOFR date.

Futures sessions that are not SOFR dates. Sixteen trade dates in the window have a
settlement and no SOFR print: 2018-10-08, 2018-11-12, 2018-12-05, 2019-10-14, 2019-11-11,
2020-10-12, 2020-11-11, 2021-04-02, 2021-10-11, 2021-11-11, 2022-10-10, 2022-11-11,
2023-04-07, 2023-10-09, 2024-10-14 and 2024-11-11. The October dates are Columbus Day, the
November dates are Veterans Day (12 November 2018 is the observed day), 2 April 2021 and
7 April 2023 are Good Friday, and 5 December 2018 is the federal day of mourning. The
pre-registration's business day is a SOFR date, so these sessions are not entry or exit
anchors. None of them is a scored entry, exit or anchor. Every SOFR date from 7 May 2018
through 29 November 2024 has at least one futures quote. The longest SOFR gap in the
extract is four calendar days.

Exclusions, 108 rows. H1 holdout with a definition in the extract is December 2024 through
December 2025 at n=1, 2 and 3 (13 months, 39 rows, `holdout_not_run`). H1 January 2026
through October 2026 is `contract_not_in_extract` at all three horizons (10 months, 30
rows). H1 May 2018 is `sr1_before_2018_05_07` at all three horizons. H1 June 2018 at n=2,
and June and July 2018 at n=3, are `no_common_entry_settlement`. H2 lists nine holdout
events whose k is fixed by a weekend: November 2024 (k=1, contract December 2024), January
2025 (k=2), February 2025 (k=2), May 2025 (k=1), October 2025 (k=2), January 2026 (k=1),
February 2026 (k=1), July 2026 (k=2) and October 2026 (k=1, contract November 2026). The
three weekday month-starts named in section (a) are not in this list. H3 March 2018 is
`tax_date_not_in_extract` at both exit lags. H3 April 2018 is `before_window` at both lags.
H3 holdout, both the one-day and the three-day exit, lists December 2024, March, April,
June, September and December 2025, and March, April, June and September 2026.

## (f) What I would change, and why

I would leave the three rules rejected and I would not send any of them to a holdout. A
later pre-registration that closes H2 or H3 should charge a tick on the exit as well as
the entry. This study's stress, 1.5 ticks, is 0.87 bp here. A round trip of one 0.25 bp
tick each way is 1.00 bp of tick plus the fee. The stress is not that round trip. The
generous cost already rejects both rules, so rescoring them inside this study would not
change the verdict. It was not declared as a variant.

I would not reverse H2. Validation is seven losses between −0.37 and −1.62 bp. That is a
description of this sample. A short-the-other-way rule needs its own pre-registration.

I would not condition H1 on quarter-end months. The development cell fails t ≥ 1, and the
validation contrast has the other sign. I would not promote the RRP-gated H3 cells. Their
positive means are the September 2019 short, their medians are negative, and their t
statistics are below 1.

The useful forward record is the three mechanical rules, unchanged, on each new month
from the holdout onward.

## (g) For the website

The SR1–ZQ spread prices the month's average fed-funds rate minus the month's average
SOFR. Selling funding insurance means owning that spread and holding it to the month's
fixing. From June 2018 through November 2024 that trade lost about 0.4 basis points a
month after a one-tick-per-leg cost, in the early sample and again in the later sample.
September 2019 was a loss of about 11 basis points on top of a spread that had already
priced in 5 basis points of funding stress. Two calendar shorts, one into the days a
month-end fixing spills into the next contract and one into the March, April, June,
September and December tax dates, also lost money after the same cost. In the later
sample every month-end spillover trade lost. One September 2019 tax-date short made
about 14 basis points, and the two positive averages in that family both disappear
once it is left out. None
of the three rules cleared a pre-registered hurdle of a positive development mean, a
Newey–West t of at least 1, a positive later sample, and a positive result when the
tick is marked up by half. The holdout months were not tested. This is a first published
answer on a slow book of about a dozen trades a year, not a strategy that earns the
desk's target.
