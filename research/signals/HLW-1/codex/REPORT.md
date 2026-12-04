# HLW-1 round 1 · Codex

**Reject the registered rule.** At USD 3,000 DV01 per leg, H1 earned −0.333 bp per month in
development (Newey-West t −0.22) and +2.442 bp in validation (t +1.59). The static flattener earned
+2.552 bp and +2.816 bp on the same months. The development failure and the negative paired means
leave the holdout ineligible.

## Registered results

Means are yield-equivalent bp per scored month. Dollar P&L uses USD 3,000 per bp. The daily rate
divides total P&L by the number of 15:00-to-15:00 intervals in the scored holds. Annual Sharpe uses
12 observations per year, and the hit rate uses all scored months, including flats. Newey-West
uses Bartlett weights and the registered `max(floor(4(T/100)^(2/9)), 2)` lag rule (three lags in
each H1 window).

| H1 window | Months | Flattener / steepener / flat | Flattener share | Reversals | Gross bp | Desk net bp | Tick stress net bp | Desk net t | Desk net Sharpe | Hit rate | Desk net USD/month | Desk net USD/day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 91 | 29 / 62 / 0 | 31.9% | 22 | −0.279 | −0.333 | −0.564 | −0.22 | −0.09 | 48.4% | −998 | −48 |
| Validation | 47 | 23 / 18 / 6 | 48.9% | 10 | +2.489 | +2.442 | +2.243 | +1.59 | +0.80 | 51.1% | +7,326 | +358 |

| Window | Static gross bp | Static desk net bp | Static net t | Static stress net bp | H1 minus static desk net bp | Paired t |
|---|---:|---:|---:|---:|---:|---:|
| Development | +2.584 | +2.552 | +1.80 | +2.414 | −2.884 | −1.13 |
| Validation | +2.845 | +2.816 | +1.56 | +2.688 | −0.373 | −0.14 |

| Gate | Verdict | Evidence |
|---|---|---|
| 1. Development net > 0 and NW t ≥ 1.5 | Reject | Both conditions fail. Gross P&L is also negative. |
| 2. Validation net > 0 | Pass | +2.442 bp per month under the registered cost. |
| 3. Holdout positivity and NW t ≥ 1.0 for `validated` | Ineligible | Gate 1 failed. |
| Beat the static flattener | Fail | The paired desk-net mean is negative in both windows. |

The registered power calculation assumed about 8 bp of monthly volatility. Development desk net
had a 13.24 bp monthly standard deviation. Holding the realised HAC standard error fixed, an
effect near 2.26 bp per month would have been needed to reach t = 1.5. The results reject the
registered strategy under its gate and leave substantial uncertainty about smaller effects.

### Concentration at the desk cost

Extremes are labelled by the opening decision. The figures in parentheses give the mean after
removing that observation. Leave-one-year-out t statistics use the retained series in order.

| Window and series | Best date and bp (mean without) | Worst date and bp (mean without) | Leave-one-year-out t range |
|---|---|---|---|
| Development H1 | 2013-06-14, +33.29 (−0.71) | 2011-07-14, −48.79 (+0.21) | −1.21 to +0.40 |
| Validation H1 | 2021-02-12, +39.04 (+1.65) | 2019-07-12, −23.40 (+3.00) | +0.58 to +2.63 |
| Development static | 2011-07-14, +48.79 (+2.04) | 2013-06-14, −33.29 (+2.95) | +1.10 to +2.61 |
| Validation static | 2020-03-13, +30.16 (+2.22) | 2021-02-12, −39.31 (+3.73) | +0.69 to +2.78 |
| Development paired | 2013-06-14, +66.58 (−3.66) | 2011-07-14, −97.58 (−1.83) | −2.25 to −0.40 |
| Validation paired | 2021-02-12, +78.34 (−2.08) | 2019-07-12, −46.80 (+0.64) | −0.79 to +0.46 |

| Decision year | Months | Flattener / steepener / flat | H1 gross bp | H1 desk net bp | H1 stress net bp | Static desk net bp |
|---|---:|---:|---:|---:|---:|---:|
| 2010 | 1 | 0 / 1 / 0 | −9.17 | −9.22 | −9.42 | +9.13 |
| 2011 | 11 | 2 / 9 / 0 | −6.79 | −6.85 | −7.14 | +10.37 |
| 2012 | 11 | 3 / 8 / 0 | −2.09 | −2.16 | −2.43 | +3.29 |
| 2013 | 12 | 4 / 8 / 0 | +8.88 | +8.80 | +8.49 | −4.20 |
| 2014 | 12 | 0 / 12 / 0 | −5.94 | −5.97 | −6.09 | +5.91 |
| 2015 | 12 | 1 / 11 / 0 | +2.71 | +2.66 | +2.47 | −1.10 |
| 2016 | 11 | 3 / 8 / 0 | −5.90 | −5.95 | −6.20 | −1.47 |
| 2017 | 10 | 6 / 4 / 0 | +4.45 | +4.40 | +4.16 | +4.54 |
| 2018 | 11 | 10 / 1 / 0 | +3.09 | +3.05 | +2.87 | +3.30 |
| 2019 | 12 | 1 / 11 / 0 | −2.67 | −2.71 | −2.87 | +3.07 |
| 2020 | 11 | 2 / 3 / 6 | +2.91 | +2.88 | +2.74 | +1.87 |
| 2021 | 12 | 8 / 4 / 0 | +3.04 | +2.96 | +2.61 | −0.44 |
| 2022 | 12 | 12 / 0 / 0 | +6.72 | +6.68 | +6.53 | +6.68 |

H1 matched the static flattener in every 2022 hold, including desk costs. The improvement in 2021
and 2020 fell short of the paired loss in 2019. The validation difference changes sign when the
single worst paired month is removed.

## Diagnostics and secondary family

| Diagnostic | Development | Validation |
|---|---:|---:|
| Omit FOMC statement-session returns from the signal, net bp per month (NW t) | −0.041 (−0.03) | +2.273 (+1.51) |
| Correlation of H1 desk net with the ZN-implied yield change | +0.346 | +0.157 |
| Correlation of H1 desk net with static flattener desk net | −0.439 | −0.170 |
| Next full month's gross flattener return on past 126-session ZT yield change, slope in bp per bp (NW t) | −0.0215 (−0.36) | +0.0304 (+1.51) |
| Full, signal-valid observations in the projection | 91 | 40 |

The FOMC check zeroes available returns ending on the supplied regular or unscheduled statement
dates inside each 126-session window. It retains missing values and leaves the return targets
untouched. The supplied dates matched 103 mark-grid sessions. The diagnostic resembles a deletion
of statement-session returns, which also carry other news within the day. The projection uses an
intercept, gross curve P&L and signed changes. It omits six undefined validation signals and the
one-day terminal hold. The correlations use all scored months.

| Development variant | Obs. | Desk net bp | Stress net bp | NW t | One-sided p | Holm p | Deflated Sharpe probability |
|---|---:|---:|---:|---:|---:|---:|---:|
| S1 · 21 sessions | 91 | +0.048 | −0.289 | +0.03 | 0.486 | 1.000 | 0.077 |
| S2 · 63 sessions | 91 | +0.789 | +0.529 | +0.57 | 0.283 | 1.000 | 0.191 |
| S3 · 252 sessions | 91 | −1.163 | −1.318 | −0.86 | 0.805 | 1.000 | 0.009 |
| S4 · ZF long leg | 91 | +0.162 | −0.068 | +0.13 | 0.446 | 1.000 | 0.095 |
| S5 · Scaled | 91 | −0.377 | −0.525 | −0.36 | 0.642 | 1.000 | 0.029 |
| S6 · Exploratory impulse, **bp per trade** | 55 | +1.391 | +0.884 | +1.08 | 0.139 | 0.976 | 0.281 |
| S7 · GSW 1-year | 91 | −0.240 | −0.423 | −0.15 | 0.561 | 1.000 | 0.051 |

All other rows are in bp per month. The smallest Holm p is 0.976. The impulse held 31 flatteners
and 24 steepeners. Its best trade was +26.05 bp on the 2014-12-03 impulse, with a +0.93 bp mean
after removal. Its worst was −33.78 bp on the 2013-05-28 impulse, with a +2.04 bp mean after
removal. Leaving one year out gave t from +0.32 to +1.72. Each monthly variant and both FOMC
diagnostic windows have their own extremes, means after removal, and yearly results in
[results.json](results.json).

One-sided p-values use the asymptotic normal tail of the HAC t. Sharpe deflation counts eight
distinct rules, including H1 and the seven secondaries. The dispersion of the null Sharpe is
`1/sqrt(T−1)` in the rule's observation units, given the mixed trade and month frequencies. That
deflation uses sample skew and kurtosis and provides a descriptive check alongside HAC inference.
H1's probabilities are 0.044 in development and 0.548 in validation. The benchmark and diagnostics
are outside the trial count. [Quant-alpha-research inference](../../../../.claude/skills/quant-alpha-research/scripts/qar.py)

## Comparison with Hanson, Lucca and Wright

Table 3 uses monthly changes in the 1-year zero yield, controls for the level, slope and change in
slope, and projects cumulative yield changes over 3–12 months. In the 2000–2019 sample a +100 bp
monthly short-rate move predicted 77 bp of slope flattening at three months and 123 bp at six
months. At six months the associated 10-year yield reversal was 36 bp (p = 0.07) and the
instantaneous 10-year forward reversal was 52 bp. Short yields kept rising, so the slope result
contains both long-end reversal and front-end momentum. Our comparable sign is positive for
flattener **P&L**. The local projection uses a six-month ZT proxy, one forward month, futures leg
returns and an intercept. Its weak, opposite-sign development slope and positive validation slope
have limited power to identify the paper's mechanism. [NY Fed Staff Report 810, Table 3](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr810.pdf)

Appendix Table A.9 goes closer to a trading rule. The paper's gross post-2000 1s10s cash-zero sign
rule had annual Sharpe 0.43, 0.53, 0.63 and 0.58 for 1-, 3-, 6- and 12-month signals. Our
development futures gross Sharpes in that order were +0.03, +0.22, −0.07 and −0.30. Using a lagged
GSW 1-year input in S7 yielded −0.05 gross Sharpe. The traded legs are still ZT and ZN, the rebalance
is mid-month, and publication lags and the 2019–2022 validation regime change the comparison. The
clipped scaling in S5 also differs from the appendix's linear position. The paper's multi-month
projection evidence gives no direct forecast for the two-session impulse in S6. Literature
figures come from the repository's reading notes. [NY Fed Staff Report 810, appendix Table A.9](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr810.pdf) · [Journal article](https://doi.org/10.1093/qje/qjab011)

## Implementation and data exceptions

- I used the 10th extract trading session, including shortened weekday sessions in that count.
  A single print at 17:59 New York on Sunday 2018-08-05 was outside the normal Sunday opening and
  was removed from the calendar. For signals and holding-period returns, the 15:00 mark grid
  treats the 93 extract sessions with a last bar before 14:00 as early closes. Around an early
  close, a return uses
  consecutive eligible 15:00-grid marks of one dated contract. The 14:59 bar is complete at
  15:00 and bars beginning at 15:00 are unavailable. For ZT on 2017-05-26 and 2018-11-30 the last
  same-contract bar in 14:00–14:59 supplies the mark, as specified by the inherited TSM-1 convention.
- Closing the old front and opening the new front use separate marks. At a normal roll, the
  incoming interval ends on the old contract and the next interval starts on the new contract.
  When the scheduled roll session closed early, I used the preceding 15:00-grid mark. This moved
  six ZT rolls, six ZF rolls and five ZN rolls, listed by date in the data audit. The extract's
  next-front label uses full prior-session volume. Treating that label as the registered roll
  schedule assumes knowledge of the switch when the preceding 15:00 order is due. The price
  corruption checks establish signal timing conditional on this schedule.
- The three roots lack front marks on 2010-06-07 and on 2020-02-27 and 2020-02-28. The 2010 date
  only affects warm-up. February 27 is the registered roll mark and February 28 is the front
  switch. With missing old and new marks, the February 2020 hold is unpriced for H1 and the
  benchmark. Later accounting resumes on the published front and assumes the model position can
  be transferred to that front during the unpriced interval. The missing return links remain in
  the 126-session window, making H1 flat from the March through August 2020 decisions. Those six
  months are included, along with any executable exit cost. This treatment leaves the COVID
  window especially sensitive to data coverage.
- I held the existing target when the 10th session had no mark. The January decisions in 2012,
  2017 and 2018 and their preceding December holds lack a 15:00 endpoint. Those six monthly
  results are excluded for both H1 and the benchmark. Development reconciles to 103 scheduled
  months = 29 flattener + 62 steepener + 0 flat + 12 exclusions, including six pre-December-2010
  warm-up decisions. Validation reconciles to 48 = 23 flattener + 18 steepener + 6 flat + 1
  exclusion. The final 2022-12-14 decision closes and pays exit cost at the next eligible mark,
  2022-12-15. Its one-session return counts in the December P&L.
- The ledger sets the new target at the decision mark and starts P&L with the following return.
  It charges decision costs to the new hold and rolls to the hold that places the order. A roll
  coinciding with a resize closes the prior dated position and opens the new target in the new
  contract. The outright stress adds half of one tick plus half of USD 2.50 per contract for
  each side, using that order's mark and the registered duration proxy to convert to yield bp.
  Position sizes are DV01 equivalents and execution is modelled at the mark. The desk test uses
  USD 3,000 DV01 per leg throughout, with the registered fractional turnover convention for S5.
  [CME Treasury futures specifications](https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html)
- Windows are labelled by decision date. December 2018 uses the January decision mark as its
  endpoint. The strategies carry across that split. The development-only monthlies end on the
  same mark without an added boundary exit. S6 takes the 90th percentile of the **absolute**
  prior 252 two-session moves and enters on the next 15:00-grid session. An impulse on an exit
  mark is eligible once the old trade closes. One development impulse opened in December 2018
  and exits on 2019-01-10, by the registered decision-date convention. Trade Sharpe is annualised
  with the observed trade count divided by the elapsed development years.
- S5's standard deviation is the sample standard deviation of earlier valid monthly readings.
  Two such readings are required, so the scaled rule starts flat. S7 uses a backward join at
  both endpoints on `available_at`, after screening for a fitted 1-year yield. The extract uses
  a ten-weekday availability approximation applied to a revised snapshot. It controls publication
  timing as represented in the extract and still carries vintage risk. [Federal Reserve GSW data and release notes](https://www.federalreserve.gov/data/nominal-yield-curve.htm)

### Verification

The replay corrupted all four price fields for every bar still unavailable at each of 2,194
cutoffs per futures root. These cutoffs cover all scheduled monthly decisions and each development
15:00-grid session for the impulse rule. Rebuilt past returns, signals, target weights and filled
impulse positions were identical. Each of the 151 monthly cutoffs also replayed the GSW signal
after corrupting every still-unavailable row. The repository's `assert_causal` check additionally
tested corruption and truncation on the futures features. Known-answer checks cover the 15:00
bar boundary, daylight saving, dated roll marks, missing marks, impulse entry and exit, reversal
and roll costs, GSW availability equality, and Holm ordering. A direct date-and-contract assertion
on every selected mark catches a missing-value conversion to an unrelated bar.

A separate calculation reconciled the H1 and static results for all 138 scored months, plus all
55 impulse trades. Repeated runs produced byte-identical JSON and JSONL. `make format` and
`make check` passed with 563 tests run and 5 network or external-data tests deselected.

Run `uv run --locked python research/signals/HLW-1/codex/study.py` with `USTALPHA_DATA_DIR` pointed
at the CARRY-1 study extract. The run reads the locally supplied files. [trials.jsonl](trials.jsonl)
records one object per candidate-window with the net mean as `metric` / `value` and its companion
`nw_t` in the same object. The SHA-256 identifies the exact study source used for both outputs.

## Round 2

Resolve the decision-calendar and early-close roll conventions across the independent replays
before scoring a changed rule. I would keep H1 frozen and report the contribution of the two legs
to its paired return, with particular attention to whether the development loss is driven by the
long-end response or by the short leg. Resolving the February 2020 mark gap would require a fresh,
versioned extract and an explicit roll policy. The seven secondary results offer little basis for
promoting a tuned variant. A closer literature replication would preregister publication vintages,
a 1-year cash short-rate proxy, slope controls and multi-month outcomes as a separate study.

## Plain language

The rule bets that the gap between short- and long-term Treasury yields will narrow after short
rates have risen, and widen after they have fallen. Switching directions lost money in the earlier
sample. It made money from 2019 to 2022. Holding the same flattening position throughout earned
more on the same scored months, including a year of identical positions in 2022.
