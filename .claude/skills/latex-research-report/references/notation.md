# Notation

Every number in this file is computed by `scripts/lrr.py`. Do not reimplement it in the
report prose. Cite Lo (2002) when you report a Sharpe standard error. The paper text used
here is the CiteSeerX PDF in `sources.md`.

## t statistic and interval

The t statistic is the estimate divided by its standard error. The standard error must be
positive and both inputs must be finite. With no degrees of freedom, the two-sided
p-value is the standard normal tail, `2 * (1 - Φ(|t|))`, from `scipy.stats`. With `df`,
the reference is Student-t. A statistic of zero has p-value 1.

The interval is equal-tailed: estimate ± critical value × standard error. The default
coverage is 0.95. The normal critical value is `norm.ppf(1 - (1 - level) / 2)`. The
Student critical value uses the same probability and `df`.

Stars printed on an estimate use the p-value from this calculation, or the p-value column
you already stored. The cuts are `STAR_CUTS` in the script. The comparison is strict:
0.01 receives `**`, not `***`.

## Sharpe ratio

The per-period Sharpe ratio is the sample mean divided by the sample standard deviation
with `ddof=1`. Non-finite returns are dropped. Fewer than two finite observations is an
error. Multiplying by `sqrt(periods_per_year)` is reported separately as
`sharpe_annualized_iid`. That scale is the iid conversion only.

Lo (2002), equation (9) as printed in the paper, gives the iid standard error of the
per-period ratio `SR` on `T` observations:

```text
SE(SR) = sqrt( (1 + 0.5 * SR^2) / T )
```

`SR` and `T` are per-period, not annualized. Table 1 of that paper reports 0.188 when
`SR` is 1.50 and `T` is 60, and 0.306 when `SR` is 0.50 and `T` is 12. The same row
reports 0.137 when `SR` is 0.50 and `T` is 60. The script's interval is the normal
interval around the per-period ratio: the paper's equation (10) uses 1.96 for 95 percent,
and the script uses the exact normal quantile at the requested level.

`sharpe_annualized_se_iid` multiplies that standard error by `sqrt(periods_per_year)`.
The paper's own Table 1 and the iid variance show this scaling only in the iid case. The
script does not estimate autocovariances and does not implement the serial-correlation
estimator later in the paper. Say so next to any annualized figure. Do not describe a
monthly Sharpe ratio multiplied by `sqrt(12)` as a general result.
