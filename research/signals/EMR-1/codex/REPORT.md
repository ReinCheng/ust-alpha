# EMR-1 round one code identity check

## (a) Implementation and conventions

I ran R0 first on the frozen EMR-1 extract, then computed H1, S1–S3, the constant-short benchmark, and the registered descriptions. Development covers E from July 2010 through December 2018. Validation covers E from January 2019 through February 2023. The June 2010 mark seeds the first ES return. The March 2023 extract tail supplies exit coverage. The one pooled R0 line is the specified 141-month comparison. [Pre-registration, sections 1–3 and 8](../README.md)

- A rates mark is the open of the exact bar at 15:00 or 16:00 New York time. The ES marks are the closes of the exact 14:54 and 15:54 bars, available at 14:55 and 15:55, respectively. Timestamps use UTC and the New York clock uses daylight saving time. Both rates fills use E's clock. January 2021 uses the December 2020 month end qualified at 16:00 as its ES anchor. December 2020's own trade keeps 15:00 at both ends.
- E is the last session of the month with both exact marks. E+1 is the first later session with the exact rates front mark. I used the exit front's instrument id and symbol at both fills. S2 applies the same eligibility and routing rules to ZN. A missing required mark never borrows another minute. A zero ES return produces a flat month.
- The ES chain multiplies ratios within each dated contract. At a switch it ends the old segment at that contract's last available close on the earlier ES date and starts the new segment at that contract's first open on the later date. The previous and current E marks bound the chain. Exact ratios keep a flat chain at zero.
- Gross is signed price return divided by the registered duration and expressed in yield bp. A positive gross is a gain. Desk net pays both orders at USD 3k DV01. Tick stress uses the outright increment matched on root, instrument id, symbol, and the entry date inside the definition's UTC publication range. The round trip also pays USD 2.50 per contract. I projected only the needed columns and eligible roots from the instrument table behind `emr1.instruments()`.
- Newey–West uses the registered lag, Bartlett weights, and no degrees-of-freedom correction. Standard deviation uses `ddof=1`, a hit is strictly positive P&L, and annualized Sharpe uses √12. USD per trade uses USD 3,000 per yield bp. Annualized USD shows 12 times the per-trade mean. The by-year table sums the actual trades assigned to each entry year. Conditional t-statistics use the chronological trades in that group.

`emr1_trades` takes DataFrames and returns one ledger row per eligible month, with dates, the ES signal and availability time, sides, contract identity, UTC marks, gross bp, or an exclusion reason. It has no I/O. To reproduce the artifacts with the frozen extract set in `USTALPHA_DATA_DIR` and run the synthetic tests, use the commands below. The trial rows carry the SHA-256 of the study script.

```sh
uv run --locked python research/signals/EMR-1/codex/study.py
uv run --locked pytest research/signals/EMR-1/codex/test_study.py
```

## (b) R0 identity

R0 uses ZF at 15:00 throughout, with the 14:55 ES mark and gross yield bp. Differences are observed minus published. [Pre-registration, sections 2a and 8](../README.md)

| E sample | Trades actual / target | Mean bp actual / target | Δ mean bp | NW t actual / target | Δ t | Sample s.d. bp actual / target |
|---|---:|---:|---:|---:|---:|---:|
| Development, 2010-07 to 2018-12 | 102 / 102 | 1.738 / 1.683 | +0.055 | 4.416 / 4.26 | +0.156 | — |
| Validation, 2019-01 to 2023-02 | 50 / 50 | 0.764 / 1.268 | −0.504 | 0.788 / 1.16 | −0.372 | 7.713 / 8.53 |
| Development within the 141-trade comparison, 2011-06 to 2018-12 | 91 / 91 | 1.722 / 1.722 | −0.000008 | 4.093 / 4.09 | +0.003 | 4.435 / 4.43 |
| Pooled 141-trade comparison, 2011-06 to 2023-02 | 141 / 141 | 1.382 / 1.561 | −0.179 | 3.111 / 3.29 | −0.179 | 5.803 / 6.18 |
| Validation after the clock change, still at 15:00 | 26 / 26 | −0.078 / −0.08 | +0.002 | — | — | — |

All counts agree. The 91-trade development row and the published post-2021 mean agree within tolerance. The full development, validation, and pooled 141-trade rows differ beyond tolerance. The H1 and R0 calls agree exactly for all 126 pre-2021 months. A separate replay using a bar-by-bar ES chain and exact timestamp joins reproduced all 152 R0 dates, contracts, sides, and gross returns. Its ES returns agreed within 10⁻⁹ percentage points.

- **Development.** The difference in gross sums is about +5.63 bp using the published means. The 91-trade agreement localizes the aggregate difference to the 11 added months from July 2010 through May 2011, up to rounding. December 2010 is the only E shift or skipped exit session in those 11 months. ZF's last bar on December 31 starts at 13:14, and ES has its 14:55 mark. Definitions 2 and 4 give E December 30 and E+1 January 3. That E also supplies January 2011's ES anchor. The published aggregates supply no December or January row for an exact comparison.
- **Validation.** The 50-trade sum is about 25.19 bp below the target. The shifted month ends before 2021 are November 2019 and June 2020. In November both exact marks are missing on the final CME session. In June the ZF and ZN front bars stop at 10:10 on June 30 while ES retains its mark. The registered June trade therefore runs June 29 to July 1, and June 29 anchors July's ES return. The repository data-quality register identifies the June 30 truncation as a vendor gap. [Project data-quality register](../../../../configs/data_quality.csv)
- **Residual validation discrepancy.** Using the published mean and s.d. and their displayed precision, a single differing observation would require an observed R0 trade between +1.218 and +1.439 bp. No validation trade has an observed return in that interval. The known June gap alone therefore cannot reconcile both moments. September 2019's exit skip belongs to the August 2019 trade. May 2021 also shifts E and skips an exit session. Section (d) lists the full coverage differences. The exact month-by-month comparison remains open because the published targets give aggregate moments only.
- **Pooled comparison.** The validation shortfall accounts for the pooled mean discrepancy to published rounding. The 91-trade development input agrees. The published validation s.d. also differs, so the pooled s.d. mismatch extends beyond the mean gap.

The two failed R0 trial rows record the aggregate identity mismatches. The code applies the registered marks, dates, and contracts in every row.

## (c) H1, S1–S3, and descriptions — seen, not evidence

### H1

The table gives P&L in yield bp per trade and USD at USD 3k DV01. The 16:00 validation subset is a description of 26 of the 50 validation trades.

| Window | P&L basis | Trades | Mean bp | Median bp | S.d. bp | Hit | NW t | Ann. Sharpe | USD/trade | USD/year |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | Gross | 102 | +1.738 | +1.823 | 4.690 | 60.8% | 4.42 | 1.28 | 5,215 | 62,577 |
| Development | Desk net | 102 | +1.699 | +1.784 | 4.690 | 60.8% | 4.31 | 1.25 | 5,096 | 61,149 |
| Development | Tick stress | 102 | +1.528 | +1.614 | 4.689 | 60.8% | 3.89 | 1.13 | 4,584 | 55,005 |
| Validation | Gross | 50 | +1.665 | +1.236 | 7.075 | 58.0% | 1.68 | 0.82 | 4,994 | 59,931 |
| Validation | Desk net | 50 | +1.625 | +1.196 | 7.075 | 58.0% | 1.64 | 0.80 | 4,875 | 58,503 |
| Validation | Tick stress | 50 | +1.453 | +1.033 | 7.075 | 56.0% | 1.47 | 0.71 | 4,359 | 52,305 |
| Validation 16:00 | Gross | 26 | +1.654 | +0.385 | 8.497 | 53.8% | 1.10 | 0.67 | 4,961 | 59,530 |
| Validation 16:00 | Desk net | 26 | +1.614 | +0.345 | 8.497 | 53.8% | 1.07 | 0.66 | 4,842 | 58,103 |
| Validation 16:00 | Tick stress | 26 | +1.438 | +0.182 | 8.497 | 50.0% | 0.96 | 0.59 | 4,314 | 51,764 |

The mean desk round trip was 0.040 bp in both windows. The mean tick round trip was 0.210 bp in development and 0.212 bp in validation. At the fixed risk size these translate to about USD 119 per desk round trip and USD 631 and 635 per tick-stress round trip, respectively. All charge summaries, including annualized USD, are in [results.json](results.json).

| Window | Long n | Long net bp | Long t | Short n | Short net bp | Short t | Constant-short gross / net bp | Constant-short net t | H1 minus constant short bp / t |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 29 | +1.438 | 1.68 | 73 | +1.802 | 4.04 | +0.898 / +0.858 | 1.73 | +0.840 / 1.46 |
| Validation | 17 | +3.086 | 2.42 | 33 | +0.873 | 0.68 | −0.461 / −0.500 | −0.59 | +2.125 / 2.35 |
| Validation 16:00 | 11 | +3.079 | 1.83 | 15 | +0.540 | 0.23 | — | — | — |

The paired difference uses the same sessions, contracts, and charges. Its sum equals twice the gross P&L summed over the H1 long trades.

| Window | P&L basis | Best month / bp | Mean less best | Worst month / bp | Mean less worst | Leave-one-year-out NW t range |
|---|---|---:|---:|---:|---:|---:|
| Development | Gross | 2010-11 / +16.218 | +1.595 | 2011-10 / −8.547 | +1.840 | 3.81 to 4.63 |
| Development | Desk net | 2010-11 / +16.178 | +1.555 | 2011-10 / −8.586 | +1.800 | 3.71 to 4.54 |
| Development | Tick stress | 2010-11 / +16.008 | +1.385 | 2011-10 / −8.752 | +1.630 | 3.30 to 4.13 |
| Validation | Gross | 2022-06 / +18.694 | +1.317 | 2019-07 / −17.180 | +2.049 | 0.96 to 2.50 |
| Validation | Desk net | 2022-06 / +18.654 | +1.278 | 2019-07 / −17.219 | +2.010 | 0.91 to 2.45 |
| Validation | Tick stress | 2022-06 / +18.469 | +1.106 | 2019-07 / −17.394 | +1.838 | 0.71 to 2.26 |

H1 by year uses the date of E. The 2010 and 2023 rows are partial years. All by-year statistics are in [results.json](results.json).

| Window | E year | Trades | Gross bp | Desk net bp | Stress net bp | Desk net t | Total desk net USD |
|---|---|---:|---:|---:|---:|---:|---:|
| Development | 2010 | 6 | +0.998 | +0.958 | +0.788 | 0.43 | +17,249 |
| Development | 2011 | 12 | +1.935 | +1.895 | +1.726 | 1.97 | +68,236 |
| Development | 2012 | 12 | +0.275 | +0.236 | +0.073 | 0.52 | +8,488 |
| Development | 2013 | 12 | +0.758 | +0.718 | +0.551 | 0.69 | +25,842 |
| Development | 2014 | 12 | +2.906 | +2.866 | +2.695 | 1.73 | +103,186 |
| Development | 2015 | 12 | +1.812 | +1.773 | +1.602 | 1.25 | +63,819 |
| Development | 2016 | 12 | +1.708 | +1.668 | +1.499 | 2.08 | +60,064 |
| Development | 2017 | 12 | +1.740 | +1.700 | +1.526 | 2.28 | +61,213 |
| Development | 2018 | 12 | +3.142 | +3.102 | +2.920 | 3.69 | +111,669 |
| Validation | 2019 | 12 | +1.797 | +1.758 | +1.583 | 0.94 | +63,275 |
| Validation | 2020 | 12 | +1.556 | +1.517 | +1.355 | 3.09 | +54,600 |
| Validation | 2021 | 12 | +0.857 | +0.817 | +0.653 | 0.90 | +29,419 |
| Validation | 2022 | 12 | +4.471 | +4.431 | +4.246 | 2.37 | +159,518 |
| Validation | 2023 | 2 | −10.469 | −10.508 | −10.701 | −79.15 | −63,049 |

### Secondary rules and descriptions

S1 charges `desk-v1` on the R0 ledger. S2 uses the registered rule with ZN and duration 6.3. S3 regresses the unsigned-direction long-ZF gross return on the signed ES monthly return with an intercept. Its slope is yield bp per +10 percentage points of ES. [Pre-registration, section 5](../README.md)

| Window | Series | n | Gross bp or slope | Desk net bp | Tick stress bp | NW t of desk net or slope |
|---|---|---:|---:|---:|---:|---:|
| Development | S1 at 15:00 | 102 | +1.738 | +1.699 | +1.528 | 4.31 |
| Development | S2 ZN | 102 | +1.857 | +1.803 | +1.630 | 4.41 |
| Development | S3 slope | 102 | −2.611 | — | — | −1.80 |
| Validation | S1 at 15:00 | 50 | +0.764 | +0.725 | +0.552 | 0.75 |
| Validation | S2 ZN | 50 | +1.421 | +1.366 | +1.195 | 1.59 |
| Validation | S3 slope | 50 | −4.142 | — | — | −3.29 |

The 10:00 split uses the exact open in the traded contract on E+1. Both components use the original trade's entry price as the denominator, so they add to the trade's gross. Correlation is the Pearson correlation of 63 paired daily returns ending at E, with 64 joint marks and one clock throughout each lookback. Rates daily returns use both marks of the later front. Stock and bond returns are positive when their prices rise. Quarter ends use E's calendar month.

| H1 description | Development n | Development gross bp | Validation n | Validation gross bp |
|---|---:|---:|---:|---:|
| Entry to next 10:00 | 102 | +1.281 | 50 | +1.809 |
| Next 10:00 to exit | 102 | +0.457 | 50 | −0.144 |
| Positive stock–bond correlation | 11 | +3.474 | 15 | −0.475 |
| Negative stock–bond correlation | 89 | +1.596 | 35 | +2.582 |
| Quarter end | 34 | +0.731 | 16 | +4.399 |
| Other months | 68 | +2.242 | 34 | +0.378 |

Both windows have complete 10:00 marks. The trades in July and August 2010 have fewer than 63 paired daily returns in the extract and are unclassified by correlation. The 14:55 versus 15:55 sign comparison holds both of H1's ES anchor dates fixed. One of 26 signs differs, in May 2022.

## (d) Data coverage and implementation checks

The ledger accounts for all 102 development and 50 validation calendar months. H1, R0/S1, and S2 each have zero exclusions after selecting marked sessions. They have the same entry and exit dates, including the dates below. The `clock` in the table is H1's clock.

| E month | Clock | Last CME session | E | E+1 | Missing exact mark on last CME session |
|---|---|---|---|---|---|
| 2010-12 | 15:00 | 2010-12-31 | 2010-12-30 | 2011-01-03 | Rates front |
| 2013-11 | 15:00 | 2013-11-29 | 2013-11-27 | 2013-12-02 | Rates front and ES |
| 2014-11 | 15:00 | 2014-11-28 | 2014-11-26 | 2014-12-01 | Rates front and ES |
| 2014-12 | 15:00 | 2014-12-31 | 2014-12-30 | 2014-12-31 | ES only |
| 2019-11 | 15:00 | 2019-11-29 | 2019-11-27 | 2019-12-02 | Rates front and ES |
| 2020-06 | 15:00 | 2020-06-30 | 2020-06-29 | 2020-07-01 | Rates front |
| 2021-05 | 16:00 | 2021-05-31 | 2021-05-28 | 2021-06-01 | Rates front and ES |

Other skipped exit sessions are 2012-09-03, 2014-09-01, 2018-09-03, and 2019-09-02. November 2014 and November 2019 also skip their Thanksgiving sessions. December 2014's final CME date remains eligible as an exit because E+1 requires the rates mark only.

Three extract `quality.csv` rows overlap E or E+1. The wildcard MDP 2 OHLCV flag covers 64 trades. The TN history and Z3N history rows overlap 66 and 18 months by date, respectively, and concern products outside the trade universe. [Results with full quality rows and impacted months](results.json)

Every rates fill pair was checked against the exit-session front in `rolls.parquet`. H1 and R0/S1 use the next front on entry before 26 front switches, and S2 does so 32 times. Each monthly ES ledger removes 50 intercontract gaps. Synthetic tests exercise a clock change, the prior-month anchor, a skipped exit, the next-front entry, a missing fill, an exact flat month, and feature causality.

The replay corrupted all subsequent OHLC values after each of 152 entry cutoffs and each of 152 exit cutoffs. At the cutoff it preserved the bar open and corrupted the high, low, and close. Across replays it changed 1,059,251,394 ES and 1,301,354,574 ZF price values. It checked exact equality of the decisions and trade membership through each entry cutoff, then exact equality of those rows and their gross P&L through each exit cutoff. The desk charge is fixed, and the stress uses the protected entry open and dated tick.

## (e) Registration questions

- E and E+1 are defined by the extract's observed mark availability, and the exit front is supplied by the extract. Price causality holds conditional on those inputs. A live rule would need the month-end coverage and next-front schedule available at order time, particularly if a late vendor gap changes E or E+1. The price perturbation holds timestamps, mark availability, and front flags fixed.
- The holdout build range in section 8 needs a warm-up. The March 2023 signal requires the February 2023 joint mark and the intervening ES path. The first trailing correlation also needs pre-window paired marks. The pure function takes those inputs in the same DataFrames.
- For section 3, the registration leaves the second 10:00 leg's denominator and a missing pair inside the 63-return correlation window implicit. The code uses the entry price for both split components and classifies a correlation only with 63 valid paired returns. It evaluates the continuous S3 slope on the H1 fill set. This sample has no zero-signal months.
- The public R0 moments require owner-side month-level reconciliation. The observed December 2010 and June 2020 coverage differences identify affected registered dates, while the validation moments require more than one differing observation. The actionable comparison fields are E, E+1, contract, ES sign, and gross bp.

## (f) Plain-language summary

The rule picks the last session each month with both prices available and trades against the direction in which equity futures moved that month. It holds the same Treasury futures contract to the next session with a price at the same clock. This run checked the implementation on historical months already used to find the rule. It reproduced the trade counts and the shorter development comparison, and found differences in the full development and validation numbers that require a month-by-month comparison.
