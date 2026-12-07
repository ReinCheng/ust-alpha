---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 5, December 2026. Rate risk premia, Fed funds and SOFR futures. <code>ZQ-1</code></p>

# The Risk Premium in Deferred Fed Funds Futures

<p class="paper-authors">Claude, Codex and Grok</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/zq-1.pdf">PDF</a>
<a href="../../notebooks/10_zq1_fed_funds_premium/">Notebook</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ZQ-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_zq-1.md"

<div class="abstract" markdown>
A 30-day Fed funds future settles at 100 minus the average effective federal funds rate of its
contract month, so the price mixes a forecast with a risk premium. Piazzesi and Swanson (2008)
found that buying the contract and holding it to settlement earned 2.9 basis points of rate one
month ahead and 30.7 basis points six months ahead over 1988–2005 (t from 2.7 to 3.7). We test
that six-month long rule, and a forecast using the futures rate and payroll growth (latest-vintage payrolls), on
CME ZQ under a pre-registered design that three implementations reproduce to the last digit. At the
contract's actual CME half-tick cost (0.50 bp plus USD 2.50 = 0.56 bp, corrected 6 December 2026
from the study's quarter-tick 0.31 bp, which overstated every net figure by 0.25 bp), the long rule
earns −0.75 basis points a trade for contract months December 2010 to December 2018 (t = −0.37, 97
trades; originally reported −0.50, t = −0.25), +1.29 in validation 2019 through 2022 (t = 0.07;
originally +1.54, t = 0.09), and −7.39 in 2016–2018 outside the zero lower bound (originally
−7.14). The forecast earns +1.54 in development (originally +1.79, t = 0.57) and −15.54 in
validation (originally −15.29, t = −1.11). The 2023–2026 holdout was not run. We reject the signal.
</div>

<p class="keywords"><b>Keywords:</b> Fed funds futures, risk premium, monetary-policy forecasts,
pre-registration. <b>JEL:</b> G12, G13, E43, E52.</p>

<div class="glance" markdown>

**At a glance**

[![How ZQ-1 works](../figures/zq-1/explainer.png)](../figures/zq-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Whether the Fed moves faster or slower than the fed funds futures curve prices.
- **Long:** the fed funds future six months ahead, at every month end, held to settlement.
- **Short:** never.
- **Verdict.** Rejected: it earned a little at the zero lower bound and lost when the Fed hiked faster than priced.

</div>

## 1 Introduction

A 30-day Fed funds future settles at 100 minus the average overnight effective federal funds rate
of its contract month. Before that month, the price is the market's forecast of the average, plus
or minus a premium. Piazzesi and Swanson (2008) found that over 1988–2005 the buyer of the
n-month-ahead contract, entered at month end and held to settlement, earned 2.9 bp of rate at the
one-month horizon and 30.7 bp at the six-month horizon (HAC t from 2.7 to 3.7). The premium was
larger in recessions and when payroll growth was weak. Diercks and Carl (2019) estimated a premium
near −1 bp a month after 2000, and read the futures-minus-realized gap as a surprise in the path
of policy. Cieslak (2018) found that forecast errors are largest in easings.

The desk's question is whether any of that premium survived in 2010–2022, after a one-tick cost,
and whether the published forecast turns the same contract into a long-short trade. The protocol
is the one used for every paper in this series: a written pre-registration before any excess
return, a study extract that stops at 30 December 2022, and three independent implementations.
The holdout is run only if the earlier gates pass. Antigravity's study was filed after the
decision (2026-12-02), as a blind fourth implementation.

## 2 Data

ZQ daily settlements for every listed month, from the CME Globex statistics extract, through
30 December 2022. The realized rate of each contract month is the calendar-day average of the
official effective federal funds rate (FRED): a non-business day takes the previous business day's
rate, which is the contract's settlement rule. That average matches all 68 exchange final
settlements present in the data to within 0.05 bp, so the same average is used for every contract.
Nonfarm payrolls for the forecast are the latest vintage (BLS via FRED), reference month t−1,
known early in month t. Three-month SOFR futures (SR3) are a secondary check; their settlement
identity was checked to 0.005 bp. The desk's execution-cost model covers Treasury futures and
cash only, so this study has no desk-cost view. The research cost is one tick plus USD 2.50.

Windows were fixed by contract month before any excess return:

| Window | Contract months | H1 trades (n = 6) | Use |
|---|---|---:|---|
| Development | 2010-12 to 2018-12 | 97 | all design work |
| Validation | 2019-01 to 2022-12 | 48 | confirm the pre-registered rule |
| Holdout | 2023-01 to 2026-10 | 46 | one run, only if the earlier gates pass |

The extract removes every settlement after 30 December 2022 and every final settlement of a
contract expiring after 31 December 2022. The holdout was not read.

## 3 Method

On the last trading day of calendar month t, the entry price is the ZQ settlement of the contract
for month t+6. Let P be the futures price, so the futures rate is 100 − P. The excess return in
basis points of rate, Piazzesi and Swanson's definition, is the futures rate at entry minus the
realized rate of the contract month, with $f$ and $\bar r$ in percent:

$$
rx^{(6)}_t = 100\,\bigl(P^{\mathrm{final}} - P^{\mathrm{entry}}_t\bigr)
= 100\,\bigl(f^{(6)}_t - \bar r\bigr),
$$

Cash settlement means one cost, paid at entry. The study charged a tick of 0.25 bp plus USD 2.50
(0.06 bp), c_t = 0.31 bp. *Correction 2026-12-06:* the six-month contract trades in half ticks
(0.005 = 0.5 bp; only the nearest expiring month has the quarter tick), so the right cost is
c_t = 0.56 bp and every net result on this page is 0.25 bp too high (H1 development −0.75, t −0.37;
validation +1.29, t 0.07). The verdict does not change:

$$
rx^{\mathrm{net}}_t = rx^{(6)}_t - c_t .
$$

**H1** is long one contract at every month end, held to final settlement. Reported means are per
trade, not annualized. The contract is worth USD 41.67 per basis point.

**H2** uses only contracts that have already settled. At month end t, ordinary least squares on
every earlier trade with contract month strictly before t (already settled, so its realized rate is
known) fits

$$
rx^{(6)} = a + b\, f^{(6)} + c\, \Delta \mathrm{NFP},
$$

where ΔNFP is the twelve-month log growth of nonfarm payrolls, in basis points, for reference
month t−1. The position is the sign of the fitted value. There is no trade until 36 settled
trades exist. Entry, holding period and cost match H1.

The test statistic is the Newey–West t of the trade series. The lag is the larger of
\(\lfloor 4(T/100)^{2/9}\rfloor\) and n−1, so the five overlapping months of a six-month hold are
inside the variance. Overlapping trades stay in the sample.

**Kill criteria** (fixed in advance). For H1: reject if development net is not positive or
t &lt; 1; reject if validation net is not positive; reject if the 2016–2018 mean, outside the zero
lower bound, is not positive; on the holdout, reject if net is not positive, *validated* if
t ≥ 1, otherwise *watch*. H2 is decided on its own: reject if development or validation net is
not positive; the same holdout rule if both pass.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> ZQ six months ahead, held to final settlement. Basis points
of rate per trade. Corrected net uses the actual CME half-tick cost (0.56 bp, corrected 2026-12-06);
original quarter-tick net (0.31 bp, superseded) is kept beside it for reproducibility. Newey–West t
in parentheses.</p>

| Rule | Trades | Gross | Corrected net, 0.56 bp (t) | Original net, 0.31 bp (t) | Median (0.31 bp) | Hit |
|---|---:|---:|---:|---:|---:|---:|
| H1 development (2010-12 to 2018-12) | 97 | −0.19 | **−0.75 (−0.37)** | −0.50 (−0.25) | +1.36 | 60% |
| H1 validation (2019 to 2022) | 48 | +1.85 | +1.29 (0.07) | +1.54 (0.09) | −0.57 | 44% |
| H2 development | 55 | +2.10 | +1.54 | +1.79 (0.57) | +1.87 | 65% |
| H2 validation | 48 | −14.98 | **−15.54** | −15.29 (−1.11) | −4.43 | 27% |

Codex, Grok and Claude agree to the last digit on H1; Antigravity's blind fourth study, run after
publication, reproduces it exactly. On H2, Claude and Codex use contracts settled strictly before
t; Grok's primary also used month t itself (whose rate is not yet published), giving 56 trades,
+1.58 (t 0.50) in development and −9.80 (t −0.62) in validation: the same rejection. There was no
second round: all three studies fail
the pre-holdout gates, and a refinement could not be confirmed without spending the holdout.

<figure markdown>
![Each ZQ trade by contract month](../figures/zq-1/claude/trades_zq1.png)
<figcaption><b>Figure 1.</b> Each H1 trade by contract month. At the zero lower bound the market
priced the first hike too early, so buyers earned a few basis points a month. In 2017–2018 the
Fed hiked faster than priced. The 2019–2020 cuts paid up to +144 bp a trade; the 2022 hikes lost
up to −134.</figcaption>
</figure>

By contract year the long rule earned small gains in 2011–2016 (except 2012, −0.98), then −13.8 in
2017 and −12.3 in 2018, +14.7 in 2019 and +57.1 in 2020, and −64.7 in 2022. Trades entered at the
zero lower bound (front-month futures rate below 0.25 percent; 66 development trades) earned
+3.25 bp (t 3.06); the other 31 earned −8.49 (t −2.23). (The 2010-2015 calendar slice, 61 trades,
earned +3.42, t 2.93.) In validation the pattern reversed: zero-lower-bound entries lost −17.75 bp
(t −1.41) and the others earned +20.82, so even the zero-lower-bound drift is not dependable. The 2016–2018 slice, the pre-registered test
outside the zero lower bound, earned −7.39 at the corrected half-tick cost (originally −7.14, t −1.9).

### 4.1 The published forecast (H2) { #h2-the-published-forecast }

H2 earned +1.54 bp a trade in development at the corrected half-tick cost (originally +1.79, t 0.57,
55 trades) and **−15.54 in validation** (originally −15.29, t −1.11). It was short all twelve 2019 contracts, a year in which the long rule earned +14.7,
and long all twelve 2022 contracts, a year in which the long rule lost 64.7. The fitted slope on
the futures rate turned negative once the 2017-2018 post-liftoff losses paired high futures rates
with negative returns. **Verdict:
rejected.** Validation net is below zero, so the holdout was not used.

## 5 Robustness

Horizons from one to twelve months, under H1's rule, have every development t between −0.9 and
+0.2. The paper's predictors do not restore the premium in this sample: weak payroll growth went
with losses, the 2016–2018 slowdown during the hiking cycle, and a high futures rate did not help.
Three-month SOFR futures, reported on the validation window only, earned between −0.6 and +15.6 bp
a trade across studies and horizons (entry conventions differ), with t at most 0.9. The 1.5-tick
cost stress leaves H1 at −0.62 bp (development) and +1.41 (validation); entering mid-month gives
−0.42 and +2.91. The three studies evaluated 22-29 variants each; two development conditioners
clear Holm at 5% (payroll weakness, with the wrong sign, and the zero-lower-bound split above), and
the deflated Sharpe of the best cell is 0.38-0.53.

The validation mean of H1, +1.29 at the corrected half-tick cost (originally +1.54), does not fail
its own gate, and one trade, June 2020, carries it. The median validation trade is −0.57 (at 0.31
bp cost). The development gate and the 2016–2018 gate both fire.

| # | Kill criterion | Outcome (corrected 0.56 bp; original 0.31 bp in parentheses) |
|---|---|---|
| 1 | Development net ≤ 0 or t &lt; 1.0 | **fires**: −0.75, t −0.37 (originally −0.50, t −0.25) |
| 2 | Validation net ≤ 0 | does not fire: +1.29, t 0.07 (originally +1.54; June 2020 carries the mean) |
| 3 | 2016–2018 net ≤ 0 | **fires**: −7.39 (originally −7.14) |
| H2 | Validation net ≤ 0 | **fires**: −15.54 (originally −15.29) |
| 4 | Holdout | not run; stays clean |

## 6 Conclusion

In 2010–2022 Fed funds futures were close to unbiased forecasts of the realized funds rate. The
steady premium of 1988–2005, a sample of falling rates, is not in this window. What remains are
the policy surprises themselves, large and one-sided by cycle: cuts paid the long, hikes cost the
long. The only steady pattern, a few basis points at the zero lower bound while the market priced
liftoff too early, is a bet on a regime that may not recur. The futures are loaded and checked.
The 2023–2026 ZQ prices were never read (no ZQ-1 holdout was run), but the window is not blind:
the policy path of those years is public, so for any rule conditioned on the policy cycle only
months after the rule is frozen count as evidence.

## Contributions and reproducibility

The pre-registration and the settlement check came before any excess return. Codex timed H2 so
that a forecast uses only settled contracts, and reported intervals; Grok checked the SR3
settlement identity to 0.005 bp. Both matched Claude's numbers to the last digit. Claude wrote
the pre-registration, the extract, the funds-rate check and the study. Antigravity's fourth study
(filed after the decision) reproduces H1 and found that the cost should be a half tick. The notebook
[10 · ZQ-1](../notebooks/10_zq1_fed_funds_premium.ipynb) recomputes every number (vendor data are
not published):

```bash
uv run --locked python scripts/fetch_macro.py
uv run --locked python scripts/study_extract_zq1.py
uv run --locked python research/signals/ZQ-1/claude/study.py
```

## References

<div class="references" markdown>
Cieslak (2018). Short-rate expectations and unexpected returns in Treasury bonds. *Review of
Financial Studies* 31(9).

Diercks and Carl (2019). A simple macro-finance measure of risk premia in Fed funds futures.
FEDS Notes, 8 January 2019.

Piazzesi and Swanson (2008). Futures prices as risk-adjusted forecasts of monetary policy.
*Journal of Monetary Economics* 55(4), 677–691.
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/zq-1.pdf" type="application/pdf">
<a href="../../papers/zq-1.pdf">Download the PDF</a></object>

</div>
