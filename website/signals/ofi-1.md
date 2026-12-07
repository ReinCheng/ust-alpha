---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 8, December 2026. Order flow and microstructure, trade flow. <code>OFI-1</code></p>

# Order Flow in Treasury Futures: No Continuation, a Fragile Reversal After Market-Wide Shocks

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge watch">watch</span>
<a href="../../papers/ofi-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/OFI-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_ofi-1.md"

<div class="abstract" markdown>
We test whether recent order flow predicts the next minutes of CME Treasury futures. The
pre-registered rule, trading in the direction of five-minute ZN order-flow imbalance, loses in every
observed year (2010-2022 and the 2025-2026 calibration year): flow is already in the price by the end of the minute, and the next minutes
revert slightly, so the rule pays the cost on 28 trades a day (−1.88 bp of yield a day, t −41). In a
bounded second round, three researchers replicated one alternative that one of them had selected from a large development search:
fade *strip-wide* flow extremes, when the average standardised flow across the five liquid
contracts is extreme, in ZF for ten minutes. It earns +0.056 bp a day in 2010-2018 (t 4.01), +0.013 in 2019-2022, and, on a
holdout no researcher saw (January 2023 to July 2025), +0.031 bp a day (+USD 93 a day at USD 3k
DV01, t 0.84; approximate 95% interval −0.041 to +0.103). Under the one-tick stress it loses in every
window, and a one-minute entry delay turns the holdout to zero; the frozen rule lost in the latest
year (2025-12 to 2026-11). The registered verdict is *watch*; after the Fable review (2026-12-05) its
use is *none*: it is not counted as a sleeve.
</div>

<p class="keywords"><b>Keywords:</b> order-flow imbalance, Treasury futures, liquidity provision,
reversal, pre-registration, holdout. <b>JEL:</b> G12, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How OFI-1 works](../figures/ofi-1/explainer.png)](../figures/ofi-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** When buyers or sellers rush all five Treasury futures at once, the price overshoots and partly comes back.
- **Long:** ZF for 10 minutes after a strip-wide selling rush (score S of -3 or below).
- **Short:** ZF for 10 minutes after a strip-wide buying rush (S of +3 or above).
- **Verdict.** Watch (the frozen rule's recorded outcome), use none since 2026-12-06: positive on unseen data but fragile; a one-minute delay or a full tick of cost removes it, and after development it has earned about zero.

</div>

## 1 Introduction

Order flow moves Treasury prices: Brandt and Kavajecz (2004) find that order-flow imbalances explain
up to a quarter of daily Treasury yield changes, and Cont, Kukanov and Stoikov (2014) show that
order-book imbalance explains contemporaneous price changes at short horizons. Contemporaneous
impact does not imply predictability, however. The desk's question is whether flow observed up to a
decision time predicts returns *after* it, by enough to pay a realistic cost. Our pre-registered
hypothesis (H1) was continuation in ZN; the alternative, liquidity-provision reversal after
extreme flow, was left to a bounded second round.

## 2 Data

CME Globex one-minute bars and tick-rule signed volume (from one-second trades) for ZT, ZF, ZN, TN,
ZB and UB, 07:00-16:00 ET, the front contract or the second from the front's first notice day.
Windows: development 2010-06 to 2018-12; validation 2019-01 to 2022-12; holdout 2023-01 to 2025-07,
physically removed from the researchers' extract; a calibration year (December 2025 to November
2026) with true aggressor flow for a second, forward-tested rule (OFI-1F).

## 3 Method

For contract $c$, let $I_{c,L}(k)$ be the signed volume of minutes $k-L,\dots,k-1$ and
$\sigma_{c,L}(k)$ its root-mean-square at the same clock over the previous 20 trading days. The
standardised flow and the strip score are

$$
z_{c,L}(k) = \frac{I_{c,L}(k)}{\sigma_{c,L}(k)}, \qquad
S_L(k) = \frac{1}{|C|}\sum_{c\in C} z_{c,L}(k), \quad C=\{\text{ZT, ZF, ZN, ZB, UB}\}.
$$

**H1** (pre-registered): with $L=5$, go with the sign of ZN's flow when it reaches its causal 80th
percentile, hold five minutes. **OFI-1b** (round 2, merged): with $L = 10$, when $|S_{10}(k)| \ge 3$,
take position $-\operatorname{sign} S_{10}(k)$ in ZF at the open of minute $k$ and exit ten minutes
later; one position at a time; entries blocked 13:59-14:55 on FOMC statement days. The daily net is
the sum of $\text{position}\times\text{return} - \text{cost}$ over the day's trades, at the desk's
all-in cost for USD 3k DV01 per order; the stress is one tick plus USD 2.50. Each researcher
declared at most 20 round-2 variants in code before scoring; the holdout required development
desk-net NW $t \ge 2.5$ and positive validation.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1, ZN continuation, desk cost. Four independent studies.</p>

| Window | Trades a day | Gross per trade | Daily net bp (t) | USD a day |
|---|---:|---:|---:|---:|
| Development 2010-18 | 28.4 | −0.012 | −1.88 (−40.8) | −5,649 |
| Validation 2019-22 | 28.4 | −0.009 | −1.80 (−25.9) | −5,392 |
| Calibration, true flow | 26.4 |  | −1.76 (−13.2) | −5,276 |

<p class="tbl-caption"><b>Table 2.</b> OFI-1b, fade of strip-wide flow in ZF, desk cost at USD 3k DV01
per order. The holdout was run once, after the rule and the script were committed.</p>

| Window | Days | Trades a day | Daily net bp (t) | USD a day | Annual Sharpe | One minute later | Stress |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development 2010-18 | 2,142 | 0.67 | +0.056 (4.01) | +167 | 1.40 | +0.029 (2.07) | −0.059 |
| Validation 2019-22 | 1,001 | 0.59 | +0.013 (0.54) | +38 | 0.28 | +0.021 (0.97) | −0.088 |
| Holdout 2023-01 to 2025-07 | 643 | 0.54 | **+0.031 (0.84)** | **+93** | 0.56 | −0.003 (−0.10) | −0.075 |

Three of four round-2 studies passed the gate with related constructions (Claude, development t 4.01;
Antigravity, t 4.83 with an extra skip of 14:31-14:55; Codex, a one-minute-delayed version, t 2.88);
Grok's version traded in ZB failed validation. A blind re-implementation matched 2,019 trades with
identical gross returns. Control variants locate the edge: flow in ZF alone does nothing (t 0.46),
while the other four contracts' flow keeps most of it (t 3.47). We read this as a market-wide liquidity
shock (a hypothesis, not tested here); the edge accrues after the first minute (holdout gross +0.036 bp a trade in the first minute,
+0.061 after it).

<figure markdown>
![OFI-1b cumulative P&L and gross split](../figures/ofi-1/gemini/fig2_cumulative_pnl.png)
<figcaption><b>Figure 1.</b> Antigravity's round-2 study: cumulative desk-net P&L of the strip
fade in development and validation (left) and the gross split between the first minute and the rest
of the hold (right). The holdout was not available to the researchers.</figcaption>
</figure>

## 5 Robustness

Holdout by year: 2023 +0.001, 2024 +0.076, 2025 +0.006 bp a day. The largest day, 2 August 2024 (a
payrolls release day; first described here as the yen carry unwind, corrected 2026-12-06), is 42% of the total; without it the mean is +0.018. The one-tick
stress loses in every window, and a one-minute delay turns the holdout to zero (in development
and validation the delayed rule stays positive, +0.029 and +0.021). In the calibration
year (2025-12 to 2026-11) the same rule on true aggressor flow earned +0.006 bp a day (t 0.12), and
the frozen rule on tick-rule flow, the version scored on the holdout, lost about −0.088 bp a day
(−USD 264 a day). The largest validation day, 13 July 2022, is a CPI release day and 86% of the
validation total. Triggers whose flow window contains an 08:30, 10:00 or 13:01 minute are about
11-12% of trades but 28% of development net and 58% of validation net. The kill criteria fixed
before the run map a positive holdout with $t < 1.5$ to *watch*.

## 6 Conclusion

Minute-level order flow in Treasury futures does not continue; by the time a minute closes the
flow is in the price. What remains is a small reversal after rare, market-wide flow extremes,
selected from a large development search, positive on unseen data, but too thin to survive a
one-minute delay or a full tick of cost, and statistically indistinguishable from zero on the
holdout. Pooled over everything after development (1,892 sessions) the frozen rule earned +0.006 bp
a day (about USD 17, t 0.31). The gross reversal (0.06-0.12 bp a trade) is smaller than one ZF tick:
it is a premium for providing liquidity, which a taker cannot harvest; at most a desk can use it to
time its own passive orders. The Fable review (2026-12-05, PASS) therefore set its use to *none*;
whether to keep it in the COMBO-1 forward books is left to COMBO-1's own review. The true-flow
version (OFI-1F) is scored once on December 2026 to February 2027 data, as promised; with about 30
trades it cannot change this conclusion.

## Contributions and reproducibility

Claude wrote the pre-registration, extract, review, merge and holdout; Codex, Grok and Antigravity
ran independent studies in both rounds; an Opus model running in Antigravity rebuilt the candidate
blind. Plan and script: `HOLDOUT.md`, `holdout_ofi1.py`; result `holdout_ofi1.json`.

```bash
uv run --locked python scripts/study_extract_ofi1.py
uv run --locked python research/signals/OFI-1/claude/round2.py
```

## References

<div class="references" markdown>
Brandt, M. W. and K. A. Kavajecz (2004). Price discovery in the U.S. Treasury market: the impact of
orderflow and liquidity on the yield curve. *Journal of Finance* 59(6), 2623-2654.

Cont, R., A. Kukanov and S. Stoikov (2014). The price impact of order book events. *Journal of
Financial Econometrics* 12(1), 47-88.
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/ofi-1.pdf" type="application/pdf">
<a href="../../papers/ofi-1.pdf">Download the PDF</a></object>

</div>
