# RISK-1 measurement plan

Validate the synthetic CTD duration and conversion factor against the portfolio-hedging
reference scripts. Compare the proxy with the given fixed durations on published GSW curve
dates from 2010 through 2026. Record annual means, observation counts and within-year ranges,
including the 2020, 2022 and 2023 swings.

Fit covariance PCA on 15:00 New York yield changes for ZT, ZF, ZN, ZB and UB. These five roots
give a common basis before and after the TN launch. Use the trailing 250 complete changes and
refit monthly from earlier observations. Build the changes from same-contract marks and
start-session DV01. Use each hold's entry-time basis to project its realized yield changes.
Use the recorded OPS-1 exit clock and the preceding 15 minutes for fallback marks. Require the
exact recorded entry and exit sessions and an available same-contract return for every factor
leg. Count missing marks and warmup separately.

Use the saved net H1 P&L from the studies' development and validation samples. Use a separate
OPS-1 regression for every ordered pair, with a pooled H1 diagnostic beside them. Fit an
intercept and PC1, and separately an intercept with PC1 and PC2, leaving the intercept in
the residual P&L. Use the last 104 complete weekly holds (minimum 26), 36 complete monthly
holds (minimum 18), or 120 complete OPS-1 pairs (minimum 24). The training sample ends
strictly before each entry. Fits carry their trailing history from development into validation.

Report the means of the rolling betas, their mean absolute values and realized variance
reductions for the level and joint hedge, calculated on the same matched observations.
Use the two study windows and their pooled sample. For OPS-1 P&L means and Newey–West inference,
sum pairs by active operation day on each identical raw and residual sample. Use the
quant-alpha-research Bartlett estimator and a minimum lag of two for weekly and monthly
returns. The diagnostic does not regenerate a trade or evaluate a holdout.

## Additional unit and exposure checks

Compare quote-relative durations with the fixed percentage-return denominators using the
general 15:00 futures panel through 2026. Also report the par-based ratios of the public
GSW proxy. The general-market comparison uses no post-2022 sleeve observations.

For the weekly and monthly sleeves, project the signed, saved positions onto the entry-time
PCA basis. Scale each saved weight by the ratio of dynamic quote-relative duration to the
frozen duration from that study. This shows the magnitude of the modeled level exposure
before signed betas cancel across positions. Use the front quote at entry as the
normalization and report the mean signed and absolute exposures.
