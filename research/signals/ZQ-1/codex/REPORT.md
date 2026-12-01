# ZQ-1 · The Fed funds futures risk premium

**Reject H1 and H2.** Buying six-month Fed funds futures earned **−0.50 bp per trade** in development and **+1.54 bp** in validation after costs. The development mean for contracts settling in 2016–2018 was **−7.14 bp**. The expanding forecast earned **+1.79 bp** in development and **−15.29 bp** in validation. Both rules failed prerequisite gates, so the holdout remained sealed. [Pre-registration](../README.md) · [Results and trial registry](results.json)

## Primary results

Development covers December 2010 through December 2018. Validation covers January 2019 through December 2022. Dates refer to the month whose rate settled the contract. Returns are bp of rate per executed trade, equivalent to USD 41.67 per bp for one ZQ contract. Annualized means multiply the trade mean by two. All four primary estimates use five Newey–West lags.

| Rule | Window | Trades | Gross bp | Cost bp | Net bp | Annualized net bp | NW t | 95% NW interval, net bp | Hit rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 long | Development | 97 | −0.19 | 0.31 | **−0.50** | −1.00 | −0.25 | [−4.42, 3.42] | 59.8% |
| H1 long | Validation | 48 | +1.85 | 0.31 | **+1.54** | +3.07 | +0.09 | [−32.92, 35.99] | 43.8% |
| H2 forecast sign | Development | 55 | +2.10 | 0.31 | **+1.79** | +3.59 | +0.57 | [−4.42, 8.01] | 65.5% |
| H2 forecast sign | Validation | 48 | −14.98 | 0.31 | **−15.29** | −30.57 | −1.11 | [−42.16, 11.59] | 27.1% |

| Rule | Window | Median net bp | 5% winsorized mean bp | Largest absolute net trade | Mean without it, bp | Largest gain | Mean without it, bp | Leave-one-out NW t range |
|---|---|---:|---:|---|---:|---|---:|---:|
| H1 | Development | +1.36 | −0.51 | Apr 2017, −27.41 bp | −0.22 | Jun 2016, +19.92 bp | −0.71 | [−0.36, −0.12] |
| H1 | Validation | −0.57 | +2.80 | Jun 2020, +143.92 bp | −1.49 | Jun 2020, +143.92 bp | −1.49 | [−0.09, +0.27] |
| H2 | Development | +1.87 | +1.91 | Apr 2017, −27.41 bp | +2.33 | Jun 2016, +19.92 bp | +1.46 | [+0.46, +0.82] |
| H2 | Validation | −4.43 | −16.21 | Jun 2020, +143.92 bp | −18.67 | Jun 2020, +143.92 bp | −18.67 | [−1.51, −0.86] |

The forecast took 36 long and 19 short positions in development, and 32 long and 16 short in validation. It traded all 48 H1 contract months in validation. It was short all 12 contracts settling in 2019, when the long rule gained +14.71 bp per trade, and long all 12 in 2022, when the long rule lost −64.73 bp per trade. The validation mean for H1 turns negative when its June 2020 gain is removed.

### Preregistered gates

| Gate | Outcome | Evidence |
|---|---|---|
| H1.1 development | **Reject** | The mean was −0.50 bp and NW t was −0.25. Both miss the thresholds of a positive mean and t ≥ 1. |
| H1.2 validation | Pass | The mean was +1.54 bp. This gate checks the sign of the sample mean. |
| H1.3 2016–2018 | **Reject** | The 36 contract months averaged −7.14 bp, t −1.90. |
| H1.4 holdout | Not run | H1.1 and H1.3 failed. |
| H2.1 development | Pass | The mean was +1.79 bp over 55 trades. |
| H2.2 validation | **Reject** | The mean was −15.29 bp. |
| H2.3 holdout | Not run | H2.2 failed. |

## Construction and timing

- For each entry month, I used the last session with an ordinary ZQ settlement anywhere on the strip. The selected outright was the contract expiring six calendar months later. Every horizon required its exact monthly entry session. I keyed contracts by expiration because CME reuses symbols. For `f(1)`, I used the next calendar month's contract, consistent with the study's horizon definition. [Pre-registration](../README.md) · [CME ZQ specifications](https://www.cmegroup.com/markets/interest-rates/stirs/30-day-federal-fund.contractSpecs.html)
- Each calendar day took that day's official EFFR on business days or the preceding business day's rate on other days. I subtracted the monthly average EFFR in percent from 100 to obtain the final price. Gross return was 100 times final minus entry price. I charged one tick on the entry date plus USD 2.50 once. All 145 H1 entries carried a 0.25 bp tick, for a total modeled cost of 0.31 bp per entry. Hit rate counts strictly positive net returns. [New York Fed EFFR and publication policy](https://www.newyorkfed.org/markets/reference-rates/effr)
- H2 fit ordinary least squares on gross long returns using the entry futures rate and 12-month log payroll growth for reference month `t−1`, both in bp. A training return became eligible on publication of its final EFFR print, before that day's futures settlement. The pre-registration's month filter `m ≤ t` also requires that the return already be known. Applying the month filter alone would admit an unpublished label at 139 of the 145 H1 entry dates. For example, the December 2010 label was available January 3, 2011, after the December 31 decision. The first H2 position entered December 31, 2013 for June 2014. The preceding 42 contract months were warm-up. [New York Fed EFFR and publication policy](https://www.newyorkfed.org/markets/reference-rates/effr)
- I followed the December 2010 development boundary in the signal universe and Section 2. The configuration and extract manifest start in June 2010, the first available month of entries. H1 count is 97 using either boundary because six-month entries for June through November are unavailable. For shorter horizons I used the same December contract-month start as H1. I used strictly earlier settled trades for expanding conditioner medians. [Pre-registration](../README.md) · [Holdout configuration](../../../../configs/holdouts.toml)
- For the mid-month check I entered on the 15th or the preceding product session. I applied payroll lag `t−2` to H2 and the payroll conditioner. The September 2013 payroll release arrived October 22 during the shutdown. I excluded the October 15 observation from the H2 mid-month rule and its training history. Payroll levels are latest vintage throughout, as specified. Both payroll lags therefore retain revision information, including in the H2 headline, despite the as-of settlement and label checks. [BLS release of September 2013 payrolls](https://www.bls.gov/news.release/archives/empsit_10222013.htm)
- Newey–West uses Bartlett weights and lag `max(floor(4(T/100)^(2/9)), n−1)` in sampling periods, without a small-sample covariance correction. For contrasts I regressed net return on an intercept and a binary indicator. For cohorts and leave-one-out diagnostics the sandwich preserves calendar gaps. The displayed intervals and Holm input p-values use the asymptotic normal reference. Winsorization uses each headline window's 5th and 95th percentiles.

### H2 coefficient snapshots

The last deployed fit is the one used for the last contract in the window. The calendar-end fit uses labels available by the window's final trading date. The intercept is in bp and both slopes are bp of forecast per bp of predictor.

| Window and fit | As-of date | Training trades | Last training contract | Intercept bp | Futures slope | Payroll slope |
|---|---|---:|---|---:|---:|---:|
| Development, last deployed | 2018-06-29 | 90 | 2018-05 | +6.6005 | −0.1338 | −0.00879 |
| Development, calendar end | 2018-12-31 | 96 | 2018-11 | +6.0629 | −0.0931 | −0.01255 |
| Validation, last deployed | 2022-06-30 | 138 | 2022-05 | +0.4731 | +0.0815 | −0.00093 |
| Validation, calendar end | 2022-12-30 | 144 | 2022-11 | +1.1661 | +0.0262 | −0.01654 |

## Comparison with Piazzesi and Swanson

Piazzesi and Swanson reported gross excess returns from +2.9 bp at one month to +30.7 bp at six months in 1988–2005, with HAC t-statistics of 2.7–3.7 across horizons. At one month our development gross mean was +0.17 bp. At six months it was −0.19 bp in development and +1.85 bp in validation. The validation interval is wide enough to include a historical six-month effect of that magnitude. The development comparison and the negative 2016–2018 results weigh against a persistent premium in this sample. H2's forecast did not restore the effect in validation. [Piazzesi and Swanson, Federal Reserve Bank of San Francisco working paper](https://www.frbsf.org/research-and-insights/publications/working-papers/2006/09/futures-prices-as-risk-adjusted-forecasts-of-monetary-policy/)

The futures-minus-realized spread combines compensation for risk and policy-rate surprises. The largest moves in this sample coincide with the 2020 cuts and 2022 hikes. A survey measure of expected policy would allow those components to be studied separately, as in the work by Diercks and Carl. [Diercks and Carl, Federal Reserve FEDS Notes](https://www.federalreserve.gov/econres/notes/feds-notes/simple-macro-finance-measure-of-risk-premia-in-fed-funds-futures-20190108.htm)

## H1 performance by contract year and rate regime

| Contract year | Trades | Net bp per trade | NW t |
|---|---:|---:|---:|
| 2010 | 1 | +5.37 | — |
| 2011 | 12 | +7.34 | +6.20 |
| 2012 | 12 | −0.98 | −0.96 |
| 2013 | 12 | +2.43 | +1.55 |
| 2014 | 12 | +2.15 | +2.54 |
| 2015 | 12 | +6.01 | +2.26 |
| 2016 | 12 | +4.72 | +1.82 |
| 2017 | 12 | −13.81 | −2.98 |
| 2018 | 12 | −12.35 | −5.56 |
| 2019 | 12 | +14.71 | +2.03 |
| 2020 | 12 | +57.09 | +2.29 |
| 2021 | 12 | −0.92 | −1.51 |
| 2022 | 12 | −64.73 | −2.96 |

| Window | `f(1) < 25 bp` at entry | `f(1) ≥ 25 bp` at entry | Below minus at/above, bp |
|---|---:|---:|---:|
| Development | 66 trades, +3.25 bp | 31 trades, −8.49 bp | +11.74 |
| Validation | 24 trades, −17.75 bp | 24 trades, +20.82 bp | −38.58 |

The 2010–2015 contract-month trade mean was +3.42 bp across 61 trades. The 2016–2018 gate uses contract years as specified. The entry-rate split above shows the realized sign reversal in validation.

![Gross six-month excess returns by contract month](excess_returns.png)

The gross return series shows clusters of policy surprises, especially around the 2020 cuts and 2022 hikes.

![Cumulative net P&L by contract month, separately for development and validation](cumulative_net.png)

Each pane starts at zero and books trades by contract month. The curves show cumulative settled returns per contract, with overlapping positions and the H2 warm-up reflected in the available trades.

## Secondary tests and robustness

| ZQ horizon, months | Development trades | Net bp per trade | NW t | Holm p |
|---:|---:|---:|---:|---:|
| 1 | 97 | −0.14 | −0.82 | 1.000 |
| 2 | 97 | −0.12 | −0.28 | 1.000 |
| 3 | 97 | −0.13 | −0.19 | 1.000 |
| 4 | 97 | −0.36 | −0.36 | 1.000 |
| 5 | 97 | −0.50 | −0.34 | 1.000 |
| 6 | 97 | −0.50 | −0.25 | 1.000 |
| 7 | 96 | −0.55 | −0.21 | 1.000 |
| 8 | 95 | −0.40 | −0.12 | 1.000 |
| 9 | 94 | −0.29 | −0.07 | 1.000 |
| 10 | 93 | +0.12 | +0.02 | 1.000 |
| 11 | 92 | +0.53 | +0.08 | 1.000 |
| 12 | 91 | +1.13 | +0.15 | 1.000 |

| Conditioner | Flagged trades, mean net bp | Other trades, mean net bp | Flagged minus other, bp | NW t | Holm p |
|---|---:|---:|---:|---:|---:|
| H-Z1 payroll growth below expanding median | 18, −12.63 | 72, +1.92 | −14.55 | −6.44 | 2.07 × 10⁻⁹ |
| H-Z2 six-month rate above expanding median | 45, −4.09 | 45, +2.11 | −6.21 | −1.59 | 1.000 |
| H-Z3 curve prices hikes | 82, −0.76 | 15, +0.94 | −1.71 | −0.63 | 1.000 |
| H-Z4 front rate below its level six month ends earlier | 28, +3.35 | 63, −2.74 | +6.09 | +1.91 | 0.848 |
| H-Z5 front rate below 25 bp | 66, +3.25 | 31, −8.49 | +11.74 | +2.98 | 0.046 |

H-Z1 goes against the original weak-payroll prediction. All 18 flagged trades settled in 2016–2018, including all 12 months of 2018. The contrast largely separates policy periods in this extract, and its very small asymptotic p-value has limited cross-cycle meaning. H-Z5 clears the development Holm threshold at 5%, then changes sign in the validation split. H-Z2 also has the opposite direction to the historical higher-rate effect.

I evaluated 29 distinct cells, comprising 12 horizons, five conditioner contrasts, H2, seven robustness cells and four SR3 horizons. H1's six-month cell and the H-Z5 development split each count once. Holm covers the 17 development tests and uses one-sided p-values for the long strategies and two-sided p-values for contrasts. The best per-trade Sharpe was 0.044 at 12 months, with a deflated Sharpe probability of 0.393. I used the cross-sectional variance of the 12 tradable Sharpes (0.00160) and a 17-cell selection penalty. The standard deflated Sharpe calculation uses the number of trades and does not adjust for overlapping holdings. Zero exploratory cells were tested. [Bailey and López de Prado, *The Deflated Sharpe Ratio*](https://doi.org/10.3905/jpm.2014.40.5.094) · [Trial registry](results.json)

| Check | Development net bp, NW t | Validation net bp, NW t |
|---|---:|---:|
| H1 at 1.5 ticks | −0.62, −0.31 | +1.41, +0.08 |
| H1 mid-month entry | −0.42, −0.19 | +2.91, +0.15 |
| H2 at 1.5 ticks | +1.67, +0.53 | −15.41, −1.12 |
| H2 mid-month entry and training | +2.07, +0.61 | −15.68, −1.03 |
| H2 payroll reference month `t−2` | +1.73, +0.54 | −15.29, −1.11 |

For the remaining two checks, the 2016–2018 mean was 10.57 bp below 2010–2015 (contrast t −2.71) and H-Z1 with the two-month payroll lag gave a −12.85 bp difference (t −5.67). The two-month lag produced the same H2 validation positions as the primary specification. The cost and entry checks preserve both rejection decisions.

### SR3 validation

I used quarterly IMM expiries. At each IMM anchor I entered at the last SR3 session strictly before the third Wednesday, with expiration one to four quarters later. For the one-quarter contract this puts entry just before its reference period starts. I compounded each SOFR print with its calendar-day accrual weight, applied ACT/360 annualization and charged the entry tick plus USD 2.50 at USD 25 per bp. Newey–West lags are in quarters. SR3 was a validation-only comparison. [CME SR3 specifications](https://www.cmegroup.com/markets/interest-rates/stirs/three-month-sofr.contractSpecs.html) · [New York Fed SOFR](https://www.newyorkfed.org/markets/reference-rates/sofr)

| Quarters to expiry | Trades | Gross bp | Cost bp | Net bp | NW t | 95% NW interval, net bp |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 16 | +2.15 | 0.35 | +1.80 | +0.91 | [−2.08, 5.69] |
| 2 | 16 | +3.70 | 0.35 | +3.35 | +0.25 | [−23.16, 29.86] |
| 3 | 16 | +1.26 | 0.35 | +0.91 | +0.03 | [−55.95, 57.78] |
| 4 | 15 | +9.08 | 0.35 | +8.73 | +0.19 | [−79.40, 96.86] |

All four point estimates are positive, with wide intervals and 15–16 trades each. The March 2019 four-quarter cell lacks its March 2018 entry session. The first SR3 settlement date in the extract is April 27, 2018.

## Data audit and next test

- The extract has 68 ZQ exchange finals across 151 eligible expiry months, leaving 83 without an exchange final observation. Reconstructed rates matched available finals within 0.0484 bp, with the largest absolute difference in December 2012. The December 2022 label includes Saturday, December 31 at Friday's EFFR. The 16 SR3 finals, including three serial contracts used only for reconciliation, matched within 0.00489 bp. [Extract builder](../../../../scripts/study_extract_zq1.py)
- June 30, 2020 is the recorded date of the expiring June ZQ contract and has zero ZQ settlement rows in the extract. Under the registered session rule, the December 2020 contract therefore entered June 29. That date depends on the extract's coverage of the following session. There were 31 reused ZQ symbols across covered expirations and no missing target entry for H1. Horizons seven through twelve account for 21 missing cell observations because their earliest entry months precede the extract. The results record all 217 omissions by cell, contract month and reason, including H2 warm-up and unavailable conditioner history. [Results and exclusions](results.json)
- The causality replay perturbed every ZQ settlement dated after each of 145 entry dates, totaling 10,487,735 row perturbations across cuts. It also perturbed EFFR values not yet published by each cut and later payroll reference observations. Dated entries, H2 fits and positions, and the five conditioner flags were unchanged. Each current gross return changed under the shock, confirming the inputs were perturbed. The replay tests dated values against the extract's session calendar. Real-time payroll levels would require dated historical vintages. [Study](study.py) · [FRED payroll series](https://fred.stlouisfed.org/series/PAYEMS)

For a separate study, I would first assemble point-in-time payroll releases and a sample spanning more full easing and hiking cycles. I would fix the same specification before fitting it and add a survey-based decomposition of the futures-minus-realized spread. That would help distinguish a premium from unexpected policy moves and show whether the apparent payroll effect generalizes beyond 2016–2018. [ALFRED payroll vintages](https://alfred.stlouisfed.org/series?seid=PAYEMS) · [Diercks and Carl](https://www.federalreserve.gov/econres/notes/feds-notes/simple-macro-finance-measure-of-risk-premia-in-fed-funds-futures-20190108.htm)

## For the website

Buying six-month Fed funds futures makes money when the policy rate ends up lower than traders had priced. In our study the trade lost a little money in development. It gained a little in validation after the sharp 2020 cuts and the 2022 hikes largely offset each other. Removing the biggest gain erased the validation profit. A forecast using futures rates and jobs growth also lost money in validation. Both rules failed the desk's pre-set requirements, so the later holdout stayed sealed.
