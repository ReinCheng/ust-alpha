# RISK-1 Treasury futures duration and curve exposure

All betas below are saved P&L bp per +1 bp of the indicated yield factor. The study diagnostics
use H1 development and validation P&L.

- **FLY-1 carried level risk of −0.123 in development.** The causal PC1 hedge removed 49.1% of
  matched weekly variance. The mean fell from +0.131 to +0.032 bp and NW t fell from +0.80 to +0.23.
- **OPS-1 carried level risk of −0.100 on ZN/ZF and +0.076 on ZB/ZN.** Pooling the pairs left a
  +0.014 level beta. The dominant UB/ZB sleeve was approximately level-neutral (−0.003) and
  carried a −0.249 slope beta.
- **POL-1 carried modeled level risk of 0.153 in mean absolute entry beta.** The modeled signed
  beta averaged −0.044. The realized rolling level beta averaged −0.005 and the level hedge
  increased variance by 26.5%. The saved positions show a level tilt whose realized beta was
  unstable.
- **MMOM-1 carried level risk of −0.087 across the two windows** (−0.133 in development) and a
  larger −0.425 slope beta. Removing both components took the matched mean from −1.696 to
  −2.790 bp/month and NW t from −1.66 to −2.59.

## DV01 proxy and yearly comparison

The implementation uses the last usable Fed observation date strictly earlier than the CME
session label. It interpolates linearly between the published par tenors at each required
maturity. An all-empty holiday curve supplies no observation. The brief's next-session
availability convention is faster than the Fed's usual weekly update. The CSV is the latest
local vintage and may contain revisions. Historical publication timing remains an uncertainty.
[Federal Reserve nominal curve and publication schedule](https://www.federalreserve.gov/data/nominal-yield-curve.htm)
· [GSW methodology](https://www.federalreserve.gov/pubs/feds/2006/200628/index.html)
· [Local curve documentation](../../data_reports/gsw_curve.md)

| Root | Synthetic remaining term at first delivery-month day | CF rounding | Fixed duration |
|---|---|---:|---:|
| ZT | 1y9m–2y | 1 month | 1.9 |
| ZF | 4y2m–5y3m | 1 month | 4.1 |
| ZN | 6y6m–8y | 3 months | 6.3 |
| TN | 9y5m–10y | 3 months | 8.4 |
| ZB | 15y–25y | 3 months | 13.5 |
| UB | 25y–30y | 3 months | 18.5 |

The midpoint par yield determines which basket endpoint to use. At or below 6% choose the
short endpoint. Above 6% choose the long endpoint. The selected term's par yield is the
synthetic bond's yield to maturity. Its annual coupon is that yield floored at zero and
left continuous. Payments are semiannual with a fractional first period. Use the first-day
delivery term for valuation and normalize the synthetic dirty bond to par. Divide its modified
duration by the CME conversion factor, which uses the root's month rounding and four decimal places.

This applies the brief's bounds throughout history, including the current ZN upper bound before
its September 2023 effective date. The endpoints are limiting maturities for grades with strict
bounds. ZF's upper bound is an original-term limit in the delivery rules. The proxy omits
issue-level coupons and prices, time to delivery, Treasury day-count variation, repo, carry and
delivery optionality. The 6% boundary is a heuristic whose switch can be abrupt.
[CME grades and conversion-factor calculation](https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html)
· [CME ZN rule amendment](https://www.cmegroup.com/notices/ser/2022/12/SER-9102.pdf)

`futures_dv01_bp` and `futures_dv01_bp_series` return price bp of **par** per yield bp. A
same-contract change of one quote point equals 100 price bp of par. In this convention
`yield_change_bp = -100 × (end_px - start_px) / dv01_bp`. For percentage returns,
`quote_relative_duration` multiplies the proxy by `100 / start_px`. Use that denominator with
`10,000 × (end_px / start_px - 1)`. The known-answer tests match the portfolio-hedging
`bond_risk.py` and `futures_ctd.py` references at 3.5%, 6% and 7%, including the fractional
terms, and match `pca_hedge.py` on a synthetic level-and-slope covariance matrix.
[DV01 implementation](../../../src/ustalpha/risk/dv01.py)

The table divides mean **quote-relative** duration by the fixed denominator. It uses available
15:00 marks from `rates_1m/v2`, with marks from June 2010 for the five longer histories, from
January 2016 for TN, and through November 25 in 2026. Each cell averages the root's available
sessions. The general-market duration comparison uses marks past 2022 for this risk question.
The PCA and study diagnostics end in 2022.

| Year | ZT | ZF | ZN | TN | ZB | UB |
|---|---:|---:|---:|---:|---:|---:|
| 2010 | 0.919 | 0.992 | 0.978 | — | 0.872 | 0.865 |
| 2011 | 0.919 | 0.991 | 0.981 | — | 0.886 | 0.882 |
| 2012 | 0.919 | 1.003 | 1.011 | — | 0.974 | 0.998 |
| 2013 | 0.919 | 0.996 | 0.993 | — | 0.922 | 0.930 |
| 2014 | 0.919 | 0.986 | 0.973 | — | 0.929 | 0.946 |
| 2015 | 0.915 | 0.985 | 0.977 | — | 0.915 | 1.023 |
| 2016 | 0.913 | 0.987 | 0.986 | 1.027 | 0.931 | 1.046 |
| 2017 | 0.906 | 0.972 | 0.966 | 1.001 | 0.905 | 0.986 |
| 2018 | 0.892 | 0.947 | 0.939 | 0.972 | 0.879 | 0.957 |
| 2019 | 0.896 | 0.966 | 0.964 | 1.016 | 0.953 | 1.023 |
| 2020 | 0.917 | 1.005 | 1.024 | 1.083 | 1.109 | 1.235 |
| 2021 | 0.921 | 1.000 | 1.011 | 1.042 | 1.029 | 1.111 |
| 2022 | 0.888 | 0.938 | 0.935 | 0.959 | 0.893 | 0.924 |
| 2023 | 0.864 | 0.908 | 0.899 | 0.916 | 0.816 | 0.822 |
| 2024 | 0.867 | 0.910 | 0.896 | 0.912 | 0.805 | 0.789 |
| 2025 | 0.874 | 0.919 | 0.901 | 0.910 | 0.799 | 0.773 |
| 2026 | 0.873 | 0.912 | 0.892 | 0.898 | 0.788 | 0.756 |
| All | 0.901 | 0.965 | 0.960 | 0.977 | 0.908 | 0.948 |

| Quote-relative duration | 2020 mean [daily range] | 2022 mean [daily range] | 2023 mean [daily range] | 2020–23 change in mean |
|---|---:|---:|---:|---:|
| ZB | 14.96 [13.11, 16.15] | 12.05 [10.44, 14.27] | 11.01 [10.19, 11.72] | −26.4% |
| UB | 22.84 [19.20, 26.91] | 17.10 [14.21, 21.42] | 15.20 [13.57, 16.38] | −33.5% |

The **par-based** proxy divided by the fixed numeric table averages 0.969, 1.129, 1.187,
1.299, 1.289 and 1.493 for ZT, ZF, ZN, TN, ZB and UB respectively. For UB that ratio falls
from 2.656 in 2020 to 1.464 in 2022 and 1.086 in 2023. The par-based table in the JSON uses
4,000-plus published curve dates from January 2010 through November 27, 2026. Its TN values
before launch are synthetic estimates of the grade. The JSON has year-by-root counts, means,
minima and maxima for both normalizations. [Results and provenance](results.json)

## Holding-window factors and residuals

The 15:00 New York mark uses the 14:59 minute close and falls back to the last completed
bar from 14:00. Each daily step matches the ending front with the same dated contract on the
previous joint mark date, using the incoming quote on roll steps. Convert price changes using
DV01 for the start session. The five-root panel (ZT, ZF, ZN, ZB and UB) has 3,141 joint mark
sessions and 3,140 complete daily changes. A common basis spans both sides of the TN launch.

On the first grid session of each month, fit covariance PCA to the 250 complete daily changes
strictly before the refit. Use unit-norm loadings, with positive PC1 at all roots and positive
PC2 at UB. The first usable basis is July 1, 2011. Mean trailing variance shares are 90.2% for
PC1 and 8.4% for PC2. The library exposes the decision-time loadings, factor returns and signed
DV01 hedge weights. A pair with a fixed anchor can neutralize PC1. Neutralizing two independent
PCs with a fixed anchor generally needs two freely sized hedge legs. For PC1-only fly hedges the
solver minimizes the adjustment to the starting wing weights.
[PCA implementation](../../../src/ustalpha/risk/pca.py)

For each hold, project the complete same-window yield changes onto its entry-time basis.
Weekly and monthly holds sum consecutive daily changes between their saved endpoints.
OPS-1 uses the saved prior 15:00 entry and operation-close deadline, with the last completed
bar from the preceding 15 minutes as its exit fallback. All 1,720 saved holds have matched
factor-market marks. PCA warmup excludes 113 holds from the factor series (99 OPS-1 pairs,
13 POL-1 months and one MMOM-1 month). Rolling regression warmup accounts for the remaining
89 exclusions in the pooled H1 rows.

Fit separate level-only and joint regressions, with intercepts, to trailing complete holds with
exit strictly before the scored entry. Subtract the estimated factor contributions and keep
the intercept in P&L. The cap/minimum history is 104/26 weeks, 36/18 months and 120/24 OPS-1
pairs. The realized variance share is `1 − var(residual net) / var(saved net)` on identical
observations. A negative share means the fitted hedge increased variance. Newey–West t uses
the Bartlett estimator with at least two lags for weeks and months. OPS-1 betas use pair
observations, and its means, t and variance shares use matched net P&L summed by active
operation day. The 861 pooled matched pairs span 766 active days.
[Measurement plan](PLAN.md)

The separate entry-position check scales each saved signed weight by
`quote_relative_duration / fixed_duration` and projects the resulting DV01 onto the entry
basis. It uses the observed front quote, including on roll dates, as an instantaneous
normalization. Its mean absolute level beta is 0.087 for FLY-1 (448 observations), 0.153 for
POL-1 (137) and 0.138 for MMOM-1 (137). This check captures directional sensitivity when
position signs change. The table uses only estimated P&L betas to remove the factors.

### Saved H1 and matched residual statistics

Counts are scored holds / saved holds. Betas are the means of the rolling joint estimates.
Each P&L cell gives mean net bp / NW t for the same sample.

| Study | Window | Holds | PC1 beta | PC2 beta | PC1 variance | PC1+PC2 variance | Saved net | Ex PC1 | Ex PC1+PC2 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| FLY-1 | Development | 213/240 | −0.123 | +0.156 | 49.1% | 48.9% | +0.131 / +0.80 | +0.032 / +0.23 | +0.017 / +0.12 |
| FLY-1 | Validation | 208/208 | +0.016 | +0.028 | 10.8% | 6.6% | −0.140 / −0.61 | −0.135 / −0.64 | −0.021 / −0.09 |
| FLY-1 | Combined | 421/448 | −0.054 | +0.093 | 28.2% | 25.9% | −0.003 / −0.02 | −0.051 / −0.40 | −0.002 / −0.01 |
| OPS-1 | Development | 409/532 | −0.007 | −0.218 | −5.5% | 4.2% | +0.120 / +2.54 | +0.108 / +2.25 | +0.061 / +1.32 |
| OPS-1 | Validation | 452/452 | +0.034 | −0.251 | 3.8% | 17.5% | +0.142 / +1.76 | +0.174 / +2.03 | +0.170 / +2.13 |
| OPS-1 | Combined | 861/984 | +0.014 | −0.235 | 1.4% | 13.9% | +0.130 / +2.85 | +0.140 / +2.88 | +0.114 / +2.46 |
| POL-1 | Development | 71/103 | +0.011 | +0.135 | −31.5% | −24.1% | −1.123 / −1.11 | −1.534 / −1.35 | −1.324 / −1.22 |
| POL-1 | Validation | 47/47 | −0.028 | −0.067 | −18.0% | −28.3% | −1.253 / −0.90 | −0.388 / −0.26 | −0.831 / −0.59 |
| POL-1 | Combined | 118/150 | −0.005 | +0.055 | −26.5% | −25.9% | −1.175 / −1.45 | −1.077 / −1.17 | −1.127 / −1.30 |
| MMOM-1 | Development | 70/90 | −0.133 | −0.404 | −1.4% | 23.1% | −0.515 / −0.48 | −0.817 / −0.70 | −1.445 / −1.29 |
| MMOM-1 | Validation | 48/48 | −0.020 | −0.456 | −6.7% | −21.7% | −3.418 / −1.89 | −3.766 / −2.09 | −4.751 / −2.64 |
| MMOM-1 | Combined | 118/138 | −0.087 | −0.425 | −4.2% | −1.0% | −1.696 / −1.66 | −2.017 / −1.90 | −2.790 / −2.59 |

### OPS-1 ordered pairs, combined windows

Each row uses its own rolling regression. `F/G` means the saved purchased-or-sold sector
`F` and its hedge `G`, with the original operation direction included in saved P&L.

| Pair | Holds | PC1 beta | PC2 beta | PC1 variance | PC1+PC2 variance | Saved net | Ex PC1 | Ex PC1+PC2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| TN/ZN | 37/61 | −0.032 | −0.265 | 0.9% | 66.5% | +0.392 / +2.87 | +0.386 / +2.91 | +0.093 / +0.98 |
| UB/ZB | 354/393 | −0.003 | −0.249 | −1.2% | 34.2% | +0.262 / +8.14 | +0.276 / +8.44 | +0.163 / +5.85 |
| ZB/TN | 11/35 | +0.081 | −0.208 | 60.1% | 84.9% | −0.671 / −2.37 | −0.412 / −2.69 | −0.426 / −2.83 |
| ZB/ZN | 54/89 | +0.076 | −0.462 | 19.1% | 69.7% | −0.129 / −0.66 | +0.083 / +0.46 | +0.089 / +0.82 |
| ZF/ZN | 59/112 | +0.079 | +0.264 | 5.3% | 57.1% | +0.336 / +3.40 | +0.325 / +3.13 | +0.098 / +1.57 |
| ZN/ZF | 121/175 | −0.100 | −0.206 | 35.0% | 68.4% | −0.048 / −0.51 | −0.083 / −1.30 | −0.093 / −1.72 |
| ZT/ZF | 53/88 | +0.046 | +0.233 | 34.0% | 30.4% | −0.016 / −0.06 | −0.064 / −0.27 | −0.080 / −0.32 |

Fourteen ordered pairs had too few observations for a causal fit. The 11 scored ZB/TN holds
give a weak basis for extrapolation. The P&L estimates also depend on the choice of 250-session
basis and the published next-session GSW convention. For the weekly and monthly rules, early
matched subsets can have different saved means from the full registered samples. For example,
POL-1's development mean is +0.011 bp over all 103 saved months and −1.123 bp over the 71
matched residual months. Both comparisons and the data coverage are recorded in
[results.json](results.json).

### Exposure figures

FLY-1's level beta averages −0.123 in development and +0.016 in validation.

![FLY-1 cumulative matched net bp and rolling PC1 and PC2 betas](fly-1_exposure.png)

OPS-1's pooled estimates show stronger slope than level exposure.

![OPS-1 cumulative matched net bp and rolling PC1 and PC2 betas](ops-1_exposure.png)

POL-1's realized PC1 beta changes sign across months.

![POL-1 cumulative matched net bp and rolling PC1 and PC2 betas](pol-1_exposure.png)

The two-factor residual for MMOM-1 falls further in validation.

![MMOM-1 cumulative matched net bp and rolling PC1 and PC2 betas](mmom-1_exposure.png)

## Reproduction

With the local data root supplied by `USTALPHA_DATA_DIR`, run from the repository root.

```sh
uv run --locked python research/risk/RISK-1/rescore.py
make format && make check
```

The script reads normalized market bars and rolls through `ustalpha.data.store` and
the Fed CSV through the existing `ustalpha.data.gsw` loader. It writes aggregate statistics,
input hashes and four figures. It reads the saved FLY-1 weekly CSV (P&L rounded to 0.001 bp),
OPS-1 Gemini H1 pairs (six decimal places), POL-1 Codex H1 months and MMOM-1 Codex scored
months. The scoped run ledger includes attempts with insufficient history.
[Reproduction script](rescore.py)
· [Run ledger](trials.jsonl)
· [FLY-1 input](../../signals/FLY-1/claude/weeks.csv)
· [OPS-1 input](../../signals/OPS-1/gemini/results.json)
· [POL-1 input](../../signals/POL-1/codex/results.json)
· [MMOM-1 input](../../signals/MMOM-1/codex/months.csv)
