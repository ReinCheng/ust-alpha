---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 10, December 2026. Cross-asset, lead-lag. <code>XA-1</code></p>

# Do Equity, Commodity and Currency Futures Lead Treasury Futures? Real Before Costs, Not Tradable After

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/xa-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/XA-1">Studies and data trail</a></p>
</div>

<div class="abstract" markdown>
We test whether minute-level moves in equity, oil, gold and currency futures predict the next minutes
of CME Treasury futures. The pre-registered rule trades ZN in the direction of the gap between the
move implied by S&amp;P 500 futures (ES) over the previous five minutes and ZN's own move. The lead is
real before costs, +0.026 bp of yield a trade (t 5.5) in 2010-2018, but it is about half the desk's
round trip, and the rule loses at the desk cost in development (−0.218 bp a day, t −5.87) and
validation (−0.373, t −5.63). In a bounded second round, four independent researchers each declared
up to twenty variants before scoring; all four chose gold or the yen leading the 5-year future (ZF)
over fifteen minutes with a large gap. The best development t-statistics are 2.10 to 2.53 and every
pick loses in 2019-2022. We reject XA-1 and leave its holdout unused.
</div>

<p class="keywords"><b>Keywords:</b> lead-lag, cross-asset predictability, Treasury futures,
transaction costs, pre-registration. <b>JEL:</b> G12, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How XA-1 works](../figures/xa-1/explainer.png)](../figures/xa-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Stock futures move first; Treasury futures catch up a little over the next minutes.
- **Long:** ZN for 5 minutes when stocks imply it should be higher (gap of 2 standard deviations or more).
- **Short:** ZN for 5 minutes when stocks imply it should be lower.
- **Verdict.** Rejected: the catch-up is real but half a round trip; the gold and yen versions lose in validation.

</div>

## 1 Introduction

Information reaches different futures markets at different speeds. If equity, commodity or currency
futures absorb macro news before Treasury futures do, the gap between the move a leader implies for
Treasuries and the move Treasuries have made should close, and a desk could trade the closing. The
question is not whether the lead exists, but whether it is large enough to pay the cost of trading
the lagging contract.

## 2 Data

CME Globex one-minute bars, 07:00-16:00 ET, for the Treasury futures ZF, ZN and UB (traded contract:
the front, or the second from the front's first notice day) and for six leaders, each the previous
day's most traded outright: E-mini S&amp;P 500 (ES), E-mini Nasdaq-100 (NQ), WTI crude (CL), gold (GC),
the euro (6E) and the yen (6J). Development 2010-06 to 2018-12 (2,142 sessions), validation 2019-01
to 2022-12 (1,001 sessions); the holdout 2023-01 to 2026-11 was physically removed from the
researchers' extract.

## 3 Method

For leader $X$, target $T$ and lookback $L$, let $r_X(k)$ and $r_T(k)$ be the $L$-minute returns
ending at the close of minute $k-1$, with $r_T$ in basis points of yield. The implied gap and its
standardised size are

$$
g(k) = \hat\beta_d\, r_X(k) - r_T(k), \qquad z(k) = \frac{g(k)}{\hat\sigma_{g,d}},
$$

where $\hat\beta_d$ is the slope of $r_T$ on $r_X$ over non-overlapping $L$-minute clocks of the
previous 20 sessions and $\hat\sigma_{g,d}$ the standard deviation of $g$ over the same sessions.
When $|z(k)| \ge z_{\min}$ the rule takes position $\operatorname{sign} g(k)$ in $T$ at the open of
minute $k$ and holds it $h$ minutes, one position at a time, decisions 08:35-14:55, no new entries
13:59-14:30 on scheduled FOMC days. **H1** (pre-registered): ES leading ZN, $L = h = 5$, $z_{\min} = 2$.
Costs: the desk's all-in round trip at USD 3k DV01 per order; stress one tick plus USD 2.50.
Kill criteria: reject if development net ≤ 0 or $t < 2$, or validation net ≤ 0. A round-2 design
reaches the holdout only if its development Newey-West $t \ge 2.5$ and its validation mean is
positive.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1, ES leading ZN, desk cost at USD 3k DV01 per order. Daily
net basis points of yield, Newey-West t in parentheses.</p>

| Study | Development 2010-18 | Validation 2019-22 | Gross per trade, development |
|---|---|---|---|
| Claude | −0.218 (−5.87) | −0.373 (−5.63) | +0.026 (t 5.5) |
| Antigravity | −0.239 (−6.43) | −0.380 (−5.75) | positive |

Codex (−USD 687 and −USD 977 a session) and Grok (negative in both windows) agree; an independent
audit reproduced the headlines under strictly causal execution. Setting the slope to zero earns about
the same as H1, so most of the gross edge is ZN's own five-minute reversal rather than the equity
lead. None of the 324 cells of the registered family (six leaders, three targets, three lookbacks,
three holds, two thresholds) is positive at the desk cost in both windows.

<p class="tbl-caption"><b>Table 2.</b> Round 2: each researcher's development pick among declared
variants, desk cost at USD 3k DV01 per order. Daily net basis points of yield (t).</p>

| Study (declared) | Pick | Development | Validation |
|---|---|---:|---:|
| Claude (20) | GC → ZF, L 15, h 15, \|z\| ≥ 3 | +0.049 (2.10) | −0.018 (−0.36) |
| Antigravity (20) | 6J → ZF, L 15, h 15, \|z\| ≥ 4 | +0.037 (2.15) | −0.027 (−0.72) |
| Grok (20) | GC → ZF, L 15, h 15, \|z\| ≥ 4 | +0.039 (2.24) | −0.032 (−0.81) |
| Codex (18) | GC → ZF, L 15, h 15, \|z\| ≥ 4 | +0.044 (2.53) | −0.051 (−1.56) |

Grok and Codex chose the same specification; their development t-statistics differ because Codex
applies the FOMC blackout to scheduled dates (a shared convention) and records about 7% fewer trades.
Codex's pick clears the development bar but loses in validation, so no design passes the gate.

## 5 Robustness

Every pick loses under one tick plus USD 2.50 (Claude: −0.109 bp a day in development; Codex:
−USD 46 a day). Entering one minute later cuts the development t-statistic to 1.8-2.0. The gross lead
from gold and the yen into ZF is real in development (Claude: t 3.65) and gone in validation
(t 0.53); by year the Claude pick earns in 2010-2011 and 2014-2015 and loses in 2020.

## 6 Conclusion

Cross-asset lead-lag into Treasury futures at five to thirty minutes exists before costs, is about
half the size needed to pay a round trip, and weakened after 2018. Four researchers working
independently converged on the same best family and all four saw it fail validation, which makes the
negative result unusually robust. Cross-asset moves remain useful as conditioners of other rules, not
as standalone intraday trades. XA-1 is rejected and its holdout stays clean.

## Contributions and reproducibility

Claude wrote the pre-registration, extract, review and round-2 amendment; Codex, Grok and Antigravity
ran independent studies in both rounds; Antigravity audited round 1. Each researcher's code is in
`research/signals/XA-1/<researcher>/` (`study.py`, `round2.py`).

```bash
uv run --locked python scripts/study_extract_xa1.py
uv run --locked python research/signals/XA-1/claude/study.py
uv run --locked python research/signals/XA-1/claude/round2.py
```

## Read the PDF

<object class="paper-pdf" data="../../papers/xa-1.pdf" type="application/pdf">
<a href="../../papers/xa-1.pdf">Download the PDF</a></object>

</div>
