# MMOM-1 · Codex round 1

**Reject at L1.** H1 earned **+0.055 bp per month** in development (Newey–West t = +0.05, 90 holds) and **−3.418 bp per month** in validation (t = −1.89, 48 holds). It failed all four decision gates. The registered sample called for about **+1.27 bp per month** to reach t = 1.5 at the assumed volatility. At the observed development HAC standard error, that threshold was **+1.53 bp per month**. The holdout remains unspent.

## Replay and conventions

On the tenth ZN C1 grid session of each month, H1 ranked the five roots by the sum of their one-step price returns between grid indices `i−252` and `i−21`. It demeaned those price-bp scores and allocated two units of gross DV01, with the long and short sides each taking one unit. P&L used the change in the chained yield-equivalent index from the decision mark to the next decision mark, weighted by the opening positions. The fixed durations were 1.9, 4.1, 6.3, 13.5 and 18.5 for ZT, ZF, ZN, ZB and UB. The replay used the completed 14:59 New York minute or the last same-contract minute from 14:00 through 14:58. Each roll used both marks on its last joint grid session before the switch, and each step used one contract. [Pre-registration](../README.md)

I charged `desk-v1` on fractional order units at USD 3k DV01. A resize paid on the change in weight, a reversal paid on the close and open, and a roll paid on both contracts. A roll at a decision used the old and new position sizes and was charged once. The `tick-v1` stress looked up each dated contract's tick and charged half a tick plus half the USD 2.50 round-trip fee per order. Costs and positions ran continuously across the sample boundary. The last validation hold exited on 2022-12-14. The next hold is listed with its January 2023 exit outside the extract and has blank ledger fields.

I ran the registered development and validation windows with the frozen gates. For the carry control I skipped Fed rows with no finite Svensson fit and used the last fitted curve available by the decision. I used a US federal holiday calendar for next-business-day EFFR availability, set to 09:00 New York. If S6's extreme scores tie, the frozen root order gives the first tied root to the short and the last to the long. For inference I used Bartlett HAC with the registered lag rule, uncorrected covariance, and Student t tails with `T−1` degrees of freedom for mean tests. Leave-one-year-out statistics recompute HAC on the remaining months in exit order. The carry and static-flattener regressions use those controls' net returns.

## H1 and the gates

Means and dispersion are in yield bp per month. Dollar P&L uses the registered DV01 unit. The two development subperiods are slices of the continuous book.

| Exit sample | Holds | Gross | Desk cost | Net | Net USD/month | Tick stress net | NW t | Annual Sharpe | Net SD | Hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 90 | +0.098 | 0.042 | +0.055 | +166 | −0.143 | +0.05 | +0.017 | 11.33 | 55.6% |
| Validation | 48 | −3.379 | 0.039 | −3.418 | −10,255 | −3.555 | −1.89 | −0.868 | 13.65 | 37.5% |
| 2011–2014 | 42 | +1.319 | 0.039 | +1.280 | +3,841 | +1.096 | +0.83 | +0.390 | 11.36 | 57.1% |
| 2015–2018 | 48 | −0.971 | 0.045 | −1.016 | −3,049 | −1.227 | −0.78 | −0.311 | 11.32 | 54.2% |

| Criterion | Verdict | Evidence |
|---|---|---|
| 1 · Development | Fail | Positive mean, with t = +0.05 against the +1.5 threshold. |
| 2 · Static basket | Fail | H1 minus the development-average basket was −0.336 bp per month (paired t = −0.38). |
| 3 · Level control | Fail | Alpha against the equal-weight gross level basket was −0.441 bp per month (t = −0.47). |
| 4 · Validation | Fail | Net was −3.418 bp per month. |
| 5 · Tick stress | Inapplicable | Gates 1–4 failed. Development stress net was −0.143 bp per month. |
| 7 · Reversal | Unsupported | Development t was +0.05 for H1 and −0.92 for S4. The reversal threshold was −1.5. |

The H1 net 95% HAC interval was [−1.97, +2.08] bp in development and [−7.06, +0.22] in validation. Median net fell from +0.97 to −2.70 bp. Turnover averaged 0.741 and 0.589 weight units, with 1.333 roll orders per month in each window. Total order units averaged 2.074 and 1.922.

| Net series | Best exit (bp) | Worst exit (bp) | Mean without best | Mean without worst | Leave-one-year-out t | Skew |
|---|---|---|---:|---:|---:|---:|
| H1 development | 2011-08-12 (+30.14) | 2015-05-14 (−39.14) | −0.283 | +0.496 | [−0.52, +0.52] | −0.047 |
| H1 validation | 2019-08-14 (+31.67) | 2021-03-12 (−28.82) | −4.165 | −2.878 | [−2.93, −0.35] | +0.015 |
| H1 2011–2014 | 2011-08-12 (+30.14) | 2012-09-17 (−17.94) | +0.576 | +1.749 | [+0.08, +1.14] | +0.445 |
| H1 2015–2018 | 2015-08-14 (+29.73) | 2015-05-14 (−39.14) | −1.671 | −0.205 | [−1.02, −0.31] | −0.484 |
| H1 − static development | 2011-08-12 (+23.24) | 2015-05-14 (−27.36) | −0.601 | −0.032 | [−0.79, −0.02] | −0.130 |
| H1 − static validation | 2022-11-14 (+28.00) | 2022-12-14 (−34.87) | −4.669 | −3.331 | [−3.36, −0.70] | −0.380 |
| S4 development | 2011-07-15 (+20.74) | 2015-05-14 (−43.92) | −1.283 | −0.557 | [−1.33, −0.31] | −0.615 |
| S4 validation | 2022-06-14 (+35.61) | 2020-03-13 (−31.76) | +0.681 | +2.114 | [−0.27, +1.81] | +0.009 |

Net by exit year, in bp per month. The six 2011 exits carry development's positive mean. The validation loss persists after excluding any one year, including 2021.

| Policy phase | Exit-year net |
|---|---|
| Zero lower bound | 2011 +8.20, 2012 +0.86, 2013 +0.14, 2014 −0.62, 2015 −2.97 |
| Hikes | 2016 −1.57, 2017 −0.38, 2018 +0.85 |
| Cuts | 2019 +3.03 |
| Cuts, then zero lower bound | 2020 −2.92 |
| Zero lower bound | 2021 −12.00 |
| Hikes | 2022 −1.79 |

## Controls and exposures

The fixed basket earned +0.391 bp per month in development and +0.570 in validation. It uses the mean H1 weight from the 90 decisions whose holds exit in development, so the development comparison is in-sample. The timing increment was −0.336 bp in development and −3.988 bp in validation (t = −0.38 and −2.27). The static ZT–ZN flattener earned +2.196 and +2.088 bp per month.

The carry basket applies H1's weight construction to one-month GSW carry and roll-down funded at EFFR, using maturity proxies of 1.9, 4.2, 7, 17 and 25 years. On the monthly clock, HLW-1 flattens after a rise in the 126-session ZT-implied yield, CARRY-1 flattens when ZN carry exceeds ZT carry, and TSM-1 takes the sign of ZT's last 21 sessions. The static fly is long ZF and short half a unit each of ZT and ZN.

| H1 net regressed on | Dev alpha (NW t) | Dev beta | Dev R² | Val alpha (NW t) | Val beta | Val R² |
|---|---:|---:|---:|---:|---:|---:|
| Equal-weight level gross | −0.441 (−0.47) | +0.128 | 0.146 | −3.324 (−1.85) | +0.042 | 0.025 |
| ZN yield-equivalent return | −0.439 (−0.47) | +0.191 | 0.123 | −3.329 (−1.86) | +0.114 | 0.053 |
| Carry basket net | −0.179 (−0.18) | −0.336 | 0.101 | −1.617 (−1.23) | +0.750 | 0.466 |
| Static flattener net | −0.936 (−0.97) | +0.452 | 0.265 | −4.267 (−2.74) | +0.407 | 0.134 |

| Control on the same monthly clock | Dev mean bp | Val mean bp | Dev correlation with H1 net | Val correlation with H1 net |
|---|---:|---:|---:|---:|
| Equal-weight level gross | +3.892 | −2.222 | +0.382 | +0.157 |
| Carry basket net | −0.696 | −2.401 | −0.318 | +0.682 |
| HLW-1 sign net | −0.801 | +0.450 | −0.304 | −0.174 |
| CARRY-1 sign net | +0.615 | −1.642 | +0.119 | +0.365 |
| TSM-1 ZT sign net | −0.965 | +8.435 | +0.040 | −0.354 |
| Static flattener net | +2.196 | +2.088 | +0.515 | +0.366 |
| Static belly fly net | +0.324 | +0.204 | +0.171 | +0.489 |

H1 averaged −0.163 ZT, −0.090 ZF, −0.023 ZN, +0.098 ZB and +0.178 UB in development. UB carried the largest absolute weight in 69/90 development months and 35/48 validation months. In development the contemporaneous 2s10s and 10s30s return betas were +0.51 and +0.42 (joint R² 0.39). In validation they were +0.48 and −0.44 (R² 0.27). UB's weight correlated +0.63 and +0.84 with the lagged ZN return. Consecutive score ranks averaged Spearman 0.79 and 0.83 within the two windows. The TSM-1 comparison's largest gain came in 2022, when its ZT sign rule averaged +24.73 bp per month. [Full correlations, five best and worst months, weights and concentration for each series](results.json)

## Secondary tests and literature

| Secondary | Dev net bp | Dev NW t | Dev one-sided p | Dev Holm p | Val net bp | Val NW t |
|---|---:|---:|---:|---:|---:|---:|
| S1 · One-month lookback | +0.906 | +0.70 | 0.242 | 1.000 | −2.872 | −2.51 |
| S2 · Six months with latest month skipped | +1.388 | +1.20 | 0.117 | 0.705 | +1.195 | +0.67 |
| S3 · Exclude UB | +0.472 | +0.41 | 0.342 | 1.000 | −3.829 | −2.21 |
| S4 · Duration-adjusted ranking | −1.038 | −0.92 | 0.819 | 1.000 | +1.409 | +0.88 |
| S5 · Remove FOMC statement steps from signal | −0.027 | −0.02 | 0.509 | 1.000 | −3.328 | −1.75 |
| S6 · Top minus bottom | −0.212 | −0.16 | 0.564 | 1.000 | −4.265 | −1.94 |

For H1, the nominal momentum/reversal p-values were 0.478/0.522 in development and 0.968/0.032 in validation. For S4 they were 0.819/0.181 and 0.193/0.807. S4's development mean stayed negative when either extreme month was dropped, while its validation mean stayed positive. S2 was the strongest momentum secondary in development and its Holm p was 0.705. H1's development deflated Sharpe probability was 19.7% across the seven signal trials and 9.0% across all 15 logged rules. The corresponding validation probabilities were 0.041% and 0.0025%. Each calculation used that window's observed dispersion of monthly Sharpe ratios and is descriptive.

- **Durham.** Staff Report 657 finds positive raw-return maturity momentum on Treasury index buckets, with a 12-month long-short IR of 1.01. The 2015 FAJ abstract reports 0.46 for its long-only average across 20 windows. Here the raw-return momentum sign was weakly positive in development and negative in validation. The post-2010 futures sample, linear weights and fixed-DV01 hedge differ from Durham's index construction and linear-programme weights. [NY Fed Staff Report 657](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr657.pdf) · [FAJ abstract](https://rpc.cfainstitute.org/research/financial-analysts-journal/2015/can-long-only-investors-use-momentum-to-beat-the-us-treasury-market)
- **Martellini, Rebonato and Maeso.** Raw-return cross-sectional momentum was insignificant at the tested horizons. Their working-paper Table 8 reports an annual Sharpe of 0.34 for duration-adjusted reversal with a 12-month lookback and holding period. H1's weak development result fits the first observation. S4's development sign points toward reversal at our one-month holding horizon, with t = −0.92 and a positive validation mean. That sign change limits the case for a futures reversal rule. [JFI article record](https://doi.org/10.3905/jfi.2021.1.127) · [EDHEC working paper](https://www.edhec.edu/sites/default/files/ckeditor-inlines/Factor-Investing-in-Fixed-Income-Cross-Sectional-and-Times-Series-Momentum-in-Sovereign-Bond-Markets.pdf)
- **Sihvonen.** The 2021 draft's cross-sectional test reports annualized Sharpe 0.087 for its one-month lookback and attributes the small effect to a dominant common level factor. S1's +0.70 development t and negative validation return provide little evidence that a one-month cross-section earns a persistent return here. H1's positive development level beta and negative level-adjusted alpha are consistent with that mechanism, while they leave much of the month's variation unexplained. [Review of Finance record](https://econpapers.repec.org/RePEc:oup:revfin:v:28:y:2024:i:3:p:805-830) · [2021 draft, section 8.6](https://www.aeaweb.org/conference/2022/preliminary/paper/zGaBAAG8)

The paper comparisons use the pre-registration's source notes. The FAJ figure is from the abstract, the Martellini et al. figures are from the working paper, and the Sihvonen cross-section is from the draft.

## Data and verification

- The grid contains 3,141 of 3,238 listed sessions. Of the 97 excluded sessions, 93 ended before 14:00 New York and four had a later bar but lacked a front ZN mark in the C1 window. The documented 2014-10-03 vendor gap was outside the grid. On the grid every root had a mark, including UB from 2010-06-08. Two ZT front marks and one UB front mark used the fallback. All 250 rolls landed on the immediately preceding grid session. Relative to the full listed session calendar, 33 rolls landed earlier because the preceding listed session was outside the grid. The MDP 2 spread-leg-print flag applies through 2015-11-19. [Data quality register](../../../../configs/data_quality.csv)
- Price shocks left the weights unchanged at all 139 pre-cut decision marks. The check perturbed 1,397,989 future C1 inputs and 20,514 inputs in the 21 skipped return sessions (`i−20` through `i`). The `i−21` mark stayed as the lookback endpoint. Removing future prices and switch dates left the historical indices identical. A separate chronological replay checked 15,700 grid steps. Synthetic cases covered the minute cutoff under both DST offsets, a missing mark, a roll marked early, and a reversal with and without a coincident roll.
- An independent daily replay reconciled gross, desk net, tick stress and order units for all 138 H1 holds using the dated contracts in the ledger. A fresh run reproduced the JSON, CSV and trial records byte-for-byte.
- There were 705 GSW rows without a finite curve. At 15 scored decisions the latest timestamped row was blank, so the carry controls used the previous fitted row. Delaying GSW availability and the EFFR observation date by one day changed the selected rows at 123 and 108 decisions, respectively. The as-of audit and perturbation of unreleased inputs detected zero uses of unavailable data. Every scored hold stayed in the sample.
- The execution model assumes fills at the C1 marks and uses a volume-based roll schedule fixed in the extract. The prefix tests establish decision-weight causality. The ability to commit to a particular roll by 15:00 and the impact of changing CTD duration remain execution questions.

## Round 2

I would close the L1 signal at the registered gates. If a second round is requested, I would attribute the 2021 loss across tenors and check the exposure regressions against contemporaneous CTD DV01 as a measurement sensitivity. A new reversal rule would need its own registration and unseen outcomes. S2's adjusted p and S4's sign change give weak grounds for choosing either here.

Buying the Treasury futures maturities with the strongest trailing returns and shorting the weakest earned almost nothing in the first period and lost money in the second. Holding the same average mix throughout did better. Adjusting for how much each contract moves when rates change flipped the early result, but the flip did not persist.

With `USTALPHA_DATA_DIR` set to the frozen MMOM-1 extract, reproduce the study from the repository root.

```sh
uv run --locked python research/signals/MMOM-1/codex/study.py
```
