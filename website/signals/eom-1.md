---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 3, December 2026. Calendar and flows, month end. <code>EOM-1</code></p>

# The Month-End Duration Bid in Treasury Futures

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge watch">watch</span>
<a href="../../papers/eom-1.pdf">PDF</a>
<a href="../../notebooks/08_eom1_month_end/">Notebook</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/EOM-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_eom-1.md"

<div class="abstract" markdown>
Benchmarked bond investors extend duration when their indices rebalance at month end. We test
whether this demand is visible and tradable in CME 10-year Treasury futures (ZN): a long position
from 15:00 ET three trading days before the last trading day of the month to 15:00 ET on that day.
Under a pre-registered design and independent implementations that agree to the last digit,
the rule earns +17.35 price basis points a month after one tick plus USD 2.50 in 2010-2018 (t = 4.17,
103 months) and +15.85 in 2019-2022 (t = 1.90). On a holdout window no researcher saw (July 2022
to October 2026) it stays positive, +5.94 a month, but with t = 0.88, below the pre-registered bar
for *validated*. The same hold ending on other days of the month earns nothing, and in the holdout
loses −10.6 (t = −3.1): the effect is specific to month end. We classify the signal as *watch*.
</div>

<p class="keywords"><b>Keywords:</b> Treasury futures, month-end effect, index rebalancing,
pre-registration, holdout. <b>JEL:</b> G12, G14, E43.</p>

<div class="glance" markdown>

**At a glance**

[![How EOM-1 works](../figures/eom-1/explainer.png)](../figures/eom-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Index funds extend duration at month end, so long Treasuries are bid on the last trading days of the month.
- **Long:** ZN from 15:00 three trading days before the last trading day to 15:00 on that day.
- **Short:** never.
- **Verdict.** Watch: strong in 2010-2022, smaller and noisy since.

</div>

## 1 Introduction

Fixed-income indices rebalance at the end of every month: newly issued longer bonds enter, aged
bonds leave, and the index's duration rises. Investors who track the index, notably insurers and
pension funds, buy duration on predictable dates. Hartley and Schwarz (2019) document that from
1990 to 2018 coupon Treasuries earned essentially their entire term premium in the last days of
the month; 10-year futures gained about 0.17% over the last three trading days. The New York Fed
reports that month-end Treasury trading concentrates around the close.

The question for a trading desk is narrower than the academic one: after the paper, and after
costs, does a simple calendar rule in futures still earn the bid? We answer it with the protocol
used for every paper in this series: a written pre-registration, a study extract with the holdout
physically removed, four independent implementations, one review and improvement round, and a
single holdout run (Arnott, Harvey and Markowitz 2019).

## 2 Data

CME Globex one-minute trade bars for ZT, ZF, ZN, TN, ZB and UB from June 2010 to October 2026,
contract definitions (expiry, first notice day, tick size) and CME session dates. A trading day is
a CME session that trades to at least 13:00 ET (holiday sessions have no bond market). Windows were
fixed before any result:

| Window | Dates | Use |
|---|---|---|
| Development | 2010-06 to 2018-12 | all design work |
| Validation | 2019-01 to 2022-06 | confirm the pre-registered rule |
| Holdout | 2022-07 to 2026-10 | one run, after the design is frozen |

## 3 Method

Let $E_m$ be the last trading day of month $m$ and $E_m-3$ the session three trading days earlier.
The contract is the most traded ZN contract on the entry day unless its first notice day falls
inside the holding window (February, May, August, November), in which case the next contract is
used; it never changes inside a trade. With $P$ the last trade price before 15:00 ET, the gross
return in price basis points and the net return are

$$
r_m = 10^{4}\,\frac{P_{E_m} - P_{E_m-3}}{P_{E_m-3}}, \qquad r^{\text{net}}_m = r_m - c_m ,
$$

where $c_m$ is one tick plus USD 2.50 per round trip at that month's entry price. Basis points of
yield divide price returns by the contract's duration. The test statistic is the Newey-West $t$ of
the monthly series,

$$
t = \frac{\bar r^{\,\text{net}}}{\sqrt{\hat\Omega / T}}, \qquad
\hat\Omega = \hat\gamma_0 + 2\sum_{\ell=1}^{L}\Bigl(1-\tfrac{\ell}{L+1}\Bigr)\hat\gamma_\ell ,
$$

with $\hat\gamma_\ell$ the sample autocovariances. The placebo replaces $E_m$ by every other trading
day from the sixth to $E_m-6$.

**Worked example.** June 2015, contract ZNU5: entry 125.609375 at the last trade before 15:00 on
25 June; exit 126.156250 on 30 June; $r = +43.54$ price bps; cost 1.44; net +42.09 price bps
(+6.7 bp of yield). About a third of months lose (June 2016, the week after the Brexit vote, lost
26); the edge is the average.

**Kill criteria** (fixed in advance): reject if development net $\le 0$ or $t < 2$; reject if
validation net $\le 0$; reject if other days earn at least half the effect with $t \ge 2$; on the
holdout, reject if net $\le 0$, *validated* if $t \ge 1$, otherwise *watch*.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Long ZN over the last three trading days of the month, net
of one tick plus USD 2.50. Price basis points a month; Newey-West t in parentheses.</p>

| Window | Months | Gross | Net | Net, bp of yield | Hit |
|---|---:|---:|---:|---:|---:|
| Development 2010-18 | 103 | +18.79 (4.52) | **+17.35 (4.17)** | +2.75 | 66% |
| Validation 2019-22 | 41 | +17.24 (2.06) | +15.85 (1.90) | +2.52 | 56% |
| Holdout 2022-26 | 52 | +7.57 (1.12) | **+5.94 (0.88)** | +0.94 | 56% |

Round 1 under the literal rule gave identical numbers from three researchers (99 months, +16.01,
t 3.70: the literal rule could not price 19 months); after the review
fixed the contract rule for first-notice months, round 2 gave identical numbers again (+17.352,
t 4.175, 103 months). The gain lands mainly on E−2 (+9.1, t 2.6) and on E (+4.8, t 2.1) (Figure 1);
E−1 is weaker (+4.9, t 1.6 in development, −1.6 in validation). About half of the gain is given back
over the first three sessions of the next month, not significantly: −9.06 price bps gross (t −1.48,
102 months) in development and −5.71 (t −0.58) in validation, as Codex, Grok (−9.73) and Antigravity
(−8.52) report. Claude's study first showed no give-back (−0.6), because its contract rule dropped
the 30 roll months from this diagnostic (corrected 2026-12-06 after the Fable review).

<figure markdown>
![Mean ZN return by trading day around month end](../figures/eom-1/claude/profile_eom1.png)
<figcaption><b>Figure 1.</b> Mean ZN return by trading day around month end, development window.
The bid sits mainly on E−2 (the third-to-last trading day) and on E, the last day.</figcaption>
</figure>

<figure markdown>
![EOM-1 on the holdout](../figures/eom-1/holdout_eom1.png)
<figcaption><b>Figure 2.</b> The single holdout run. By year (net price bps a month): 2022 +15.3
(six months), 2023 −0.7, 2024 +10.5, 2025 +15.4, 2026 −8.5 (ten months).</figcaption>
</figure>

**At the desk's execution cost.** Re-priced at the desk's realized all-in cost (parameters private)
at the decision size of USD 3k DV01 per order; bp of yield a month, USD per USD 3k DV01 of risk.

<p class="tbl-caption"><b>Table 2.</b> Desk-cost view at USD 3k DV01 per order. Other sizes are in Table 2b.</p>

| Rule | Window | Gross bp (t) | Net bp (t) | Hit | Annual Sharpe | Net USD a year |
|---|---|---:|---:|---:|---:|---:|
| ZN | development | +2.982 (4.52) | +2.928 (4.44) | 66% | 1.35 | +105,408 |
| ZN | validation | +2.737 (2.06) | +2.683 (2.02) | 56% | 1.05 | +96,574 |
| ZN | holdout | +1.202 (1.12) | +1.147 (1.07) | 58% | 0.49 | +41,306 |
| ZF | holdout | +1.646 (1.42) | +1.606 (1.38) | 58% | 0.65 | +57,821 |

<p class="tbl-caption"><b>Table 2b.</b> Desk-cost view by order size (bp of yield; USD a year at that size).</p>

| Rule | Size (USD k DV01 per order) | Window | Net bp of yield (t) | Annual Sharpe | Net USD a year |
|---|---:|---|---:|---:|---:|
| ZN | 1 | development | +2.935 (4.45) | 1.35 | +35,221 |
| ZN | 1 | validation | +2.690 (2.03) | 1.05 | +32,276 |
| ZN | 1 | holdout | +1.154 (1.08) | 0.50 | +13,853 |
| ZN | 5 | development | +2.921 (4.43) | 1.35 | +175,258 |
| ZN | 5 | validation | +2.676 (2.02) | 1.05 | +160,534 |
| ZN | 5 | holdout | +1.140 (1.07) | 0.49 | +68,421 |
| ZN | 10 | development | +2.903 (4.40) | 1.34 | +348,404 |
| ZN | 10 | validation | +2.658 (2.00) | 1.04 | +318,957 |
| ZN | 10 | holdout | +1.123 (1.05) | 0.48 | +134,730 |
| ZN | 20.5 | development | +2.866 (4.34) | 1.32 | +705,136 |
| ZN | 20.5 | validation | +2.621 (1.98) | 1.03 | +644,769 |
| ZN | 20.5 | holdout | +1.086 (1.02) | 0.47 | +267,105 |
| ZF | 1 | development | +3.208 (4.54) | 1.52 | +38,499 |
| ZF | 1 | validation | +3.133 (2.53) | 1.24 | +37,596 |
| ZF | 1 | holdout | +1.615 (1.39) | 0.65 | +19,381 |
| ZF | 5 | development | +3.190 (4.51) | 1.51 | +191,419 |
| ZF | 5 | validation | +3.115 (2.52) | 1.23 | +186,907 |
| ZF | 5 | holdout | +1.597 (1.38) | 0.65 | +95,830 |
| ZF | 10 | development | +3.168 (4.48) | 1.50 | +380,150 |
| ZF | 10 | validation | +3.093 (2.50) | 1.22 | +371,125 |
| ZF | 10 | holdout | +1.575 (1.36) | 0.64 | +188,972 |
| ZF | 11 | development | +3.163 (4.47) | 1.50 | +417,573 |
| ZF | 11 | validation | +3.088 (2.50) | 1.22 | +407,646 |
| ZF | 11 | holdout | +1.570 (1.35) | 0.63 | +207,278 |

The same view at other order sizes (public since 2026-12-03; file `research/signals/EOM-1/desk_view_eom1.json`). Size barely matters for a trade this large per month: from USD 1k to 20.5k DV01 per order the ZN development Sharpe moves only from 1.35 to 1.32. The P&L-maximising size sits at the largest order the cost model was fitted on (ZN 20.5k, ZF 11k DV01 per order), where the expected P&L is about USD 705k a year for ZN on development and USD 267k on the holdout (ZF: USD 418k and 207k). The unconstrained optimum is far larger, so capacity is set by liquidity, not by cost.

## 5 Robustness

**Placebo.** The same three-day hold ending on any other day of the month earns +1.0 price bps in
development (t 0.3), −6.1 in validation (t −1.4) and −10.6 in the holdout (t −3.1). In the
2022-2023 sell-off ordinary days lost money while the month-end window still earned (+6.2 gross a
month from July 2022 to December 2023, +7.6 over the whole holdout): it
is a month-end effect, not the term premium.

**Contracts and holds.** Net bp of yield a month in development, 15:00 clock:

| Contract | 1 day | 2 days | 3 days | 4 days | 5 days |
|---|---:|---:|---:|---:|---:|
| ZT | 0.42 | 0.73 | 1.64 | 1.60 | 1.71 |
| ZF | 0.87 | 1.60 | 3.03 | 3.12 | 3.77 |
| ZN | 0.53 | 1.31 | 2.75 | 2.76 | 3.51 |
| TN | 0.90 | 0.30 | 2.73 | 2.76 | 3.17 |
| ZB | 0.53 | 0.97 | 2.24 | 1.94 | 2.66 |
| UB | 0.87 | 1.29 | 2.38 | 2.03 | 2.67 |

31 of the 70 cells (six contracts and a DV01 basket, five holds, two clocks; the Holm correction
runs over these 70 plus four conditioners) pass, all positive; Ultra 10-year cells have about 36
months, and February 2020 is the one validation month that could not be priced; the
deflated Sharpe ratio (Bailey and López de Prado 2014) of the best cell is 0.97.

**Stress and subsamples** (development, net price bps, t): costs of 1.5 ticks +16.7 (4.0); a 16:00
clock +17.0 (4.1); months with an FOMC statement or payrolls in the window dropped +19.2 (4.4);
2010-2014 +21.7 (3.7); 2015-2018 +12.3 (2.3); a duration-weighted ZF/ZN/ZB/UB basket +2.60 bp of
yield (4.5). No conditioner helps: month-end coupon issuance, quarter ends and high volatility leave
the effect unchanged or weaker, and the 15:00-16:00 window on the last day adds nothing (the bid
comes before the close window).

| # | Kill criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or t &lt; 2 | does not fire: +17.35, t 4.17 |
| 2 | Validation net ≤ 0 | does not fire: +15.85 |
| 3 | Other days earn at least half with t ≥ 2 | does not fire: +1.0, t 0.3 |
| 4 | Holdout: net ≤ 0 reject; t ≥ 1 validated; else watch | **+5.94, t 0.88: watch** |

## 6 Conclusion

The month-end duration bid is real, specific to the last days of the month, and cheap to trade: the
round-trip cost is under a tenth of the development effect, and a replay of recent months against
the displayed bid and offer at 15:00 found exactly the one-tick spread the cost model assumes.
That replay also lost −9.7 price bps a month over the 11 months from December 2025, a reminder
that the edge is an average. The effect held up in 2019-2022 (+15.85, 91% of development); on the
holdout the point estimate is about a third of development (+5.94), with a 95% interval of roughly
−7 to +19 that rejects neither zero nor the development mean. Its holdout t fell below our bar, so
the signal is on *watch*. The verdict is locked to the pre-registered cost; at the desk's cost the
holdout t is 1.07, above the bar of 1, but that later re-pricing does not upgrade it, and the ZF
refinement does not decide the status. EOM-1 is reported every month and serves as a conditioner
for intraday books in the last days of the month. Monthly trades cannot reach the desk's daily
target alone; its value is as one diversifying sleeve.

**After the Fable review (2026-12-05, KEEP).** An independent re-run reproduced every number. Pooled
over all 196 months the rule earns +14.0 price bps a month (t 4.0), and the gap between month-end
days and other days was as wide in the holdout (+18.2) as in development (+17.8), so the holdout
does not show the effect has gone; a fair working range is +6 to +14 price bps a month, an annual
Sharpe of about 0.4-1.0. Three consequences. (1) Monthly tracking is not a test: with about 50 price
bps of monthly noise, a year of months gives an expected t of 0.4-1.0, so 2027 will not move the
status. (2) A retirement rule now exists: at each December review the sleeve is retired if its
trailing 60-month mean net is at or below zero (it has not been below +8.6 since 2015). (3) The
planned forward test of a 16:00 exit (EOM-2) is dropped: the 15:00-versus-16:00 difference is worth
1-2 price bps a month against 6-13 of noise; the 16:00 exit is reported beside the 15:00 one,
never deciding. One holdout month (November 2025) was scored on the wrong dates because the
holdout calendar was built from bar counts and a CME outage removed 2025-11-28; the result of record
stands (the holdout t would reach 1.0 only if the correct window earned about 40 price bps more).

## Contributions and reproducibility

Pre-registration and holdout declaration came before any result; the study extract excludes the
holdout. Codex added paired month-end-minus-other-days intervals and tied the missing months to
rolls; Grok ran the fullest audit and proposed the ZF refinement; Antigravity built a causal
first-notice rule and window isolation; Claude wrote the pre-registration, extract, calendar and
contract fixes, review and holdout. The notebook
[08 · EOM-1](../notebooks/08_eom1_month_end.ipynb) recomputes every number (vendor data are not
published):

```bash
uv run --locked python scripts/study_extract_eom1.py
uv run --locked python research/signals/EOM-1/claude/study.py
uv run --locked python research/signals/EOM-1/holdout_eom1.py
```

## References

<div class="references" markdown>
Arnott, R., C. R. Harvey and H. Markowitz (2019). A backtesting protocol in the era of machine
learning. *Journal of Financial Data Science* 1(1), 64-74.

Bailey, D. H. and M. López de Prado (2014). The deflated Sharpe ratio. *Journal of Portfolio
Management* 40(5), 94-107.

Hartley, J. and K. Schwarz (2019). Predictable end-of-month Treasury returns. Working paper,
Rodney L. White Center, Wharton.

Federal Reserve Bank of New York (2025). Liberty Street Economics notes on month-end Treasury
trading.
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/eom-1.pdf" type="application/pdf">
<a href="../../papers/eom-1.pdf">Download the PDF</a></object>

</div>
