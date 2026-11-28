# Validation reference (intraday, overlapping labels)

## Sampling and standard errors
- Bars of Δ (default 1m) with horizon h produce overlapping labels (overlap = h/Δ). Use Newey-West / HAC with lags ≥ h/Δ, or evaluate on non-overlapping samples (every h-th bar) as a cross-check.
- Daily IC series: compute IC per day, then ICIR = mean/std * sqrt(252). Report the t-stat from the daily series (robust to intraday overlap).
- Effective sample size is smaller than n_bars; state both.

## Cross-validation
- **Walk-forward** (primary): expanding or rolling train window, monthly test blocks, refit monthly.
- **Purged K-fold with embargo** (de Prado): remove from training any sample whose label window [t, t+h] overlaps the test block; embargo ≥ h + max feature lookback after each test block.
- **CPCV** (combinatorial purged CV) for tuned models: produces a distribution of OOS Sharpe and enables PBO.

## Statistics to report
- IC (Spearman and Pearson), IC t (HAC), hit rate, IC by horizon (decay curve), IC by month/year, by vol tercile, by session regime, event/non-event.
- Quantile analysis: forward return by signal decile; monotonicity (Spearman of decile rank vs mean return).
- Trading: gross and net bp per trade, turnover, holding time, Sharpe (annualized from daily P&L), max drawdown, P&L concentration (top 5 days share).

## Multiple testing
- Log every trial. N = number of variants tried in the family.
- **Deflated Sharpe Ratio** (Bailey & López de Prado 2014): probability the true SR > 0 given N trials, skew, kurtosis, T. Require DSR > 0.95.
- Expected max SR under the null ≈ sqrt(2 ln N) adjustment (approximate; compute exactly with the DSR formula).
- **PBO** via CSCV (Bailey, Borwein, López de Prado, Zhu): require < 0.3.
- Family-wise: Holm-Bonferroni on IC t-stats, or White's Reality Check / Hansen SPA for strategy sets.

## Falsification matrix (all must behave)
| Test | Expectation |
|---|---|
| Delay +1s, +5s, +30s, +1 bar | Smooth decay; a cliff at +1s = latency artifact |
| Within-day time shuffle of signal | IC ≈ 0 |
| Sign flip / random signal | IC ≈ 0 / negative symmetric |
| Out-of-tenor (fit on TY, test FV/US) | Same sign, smaller magnitude OK |
| Out-of-year | Same sign in most years |
| Exclude event windows | Report; know which part is event alpha |
| Exclude roll weeks / month-end | Report |
| Cost stress 1.5x, 2x | Know the break-even cost |
| Stale-quote filter on/off | Should not flip the result |

## Common UST-specific bugs
- Using settlement or last-trade price instead of mid; trades at the bid/ask bounce create fake reversal.
- Roll splice gaps treated as returns; front-month illiquid near expiry.
- Cash OTR switch at auction settlement creating fake yield jumps.
- Event-time data: using the released `actual` before its release timestamp; economic-calendar timestamps in the wrong time zone / DST.
- Full-sample PCA weights for flies (lookahead).
- Bar timestamps labeled at bar open vs close inconsistently between instruments (fake lead-lag).
- Exchange vs receive timestamps mixed across feeds (fake lead-lag of milliseconds-to-seconds).
