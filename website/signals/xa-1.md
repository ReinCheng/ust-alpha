---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 10, December 2026. Cross-asset, lead-lag. <code>XA-1</code></p>

# Do Equity, Commodity and Currency Futures Lead Treasury Futures? A Small Gross Edge, Mostly Treasury Reversal, Not Tradable

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/xa-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/XA-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_xa-1.md"

<div class="abstract" markdown>
We test whether minute-level moves in equity, oil, gold and currency futures predict the next minutes
of CME Treasury futures. The pre-registered rule trades ZN in the direction of the gap between the
move implied by S&amp;P 500 futures (ES) over the previous five minutes and ZN's own move. The rule earns
+0.026 bp of yield a trade before costs (t 5.5 on daily gross P&amp;L) in 2010-2018, but the
6 December 2026 Fable review shows there is zero cross-asset lead-lag even before costs: an
equity-only rule earns −0.001 bp in development (t −0.2) and −0.014 in validation (t −2.4), while the
zero-beta ZN reversal accounts for +0.023 of the +0.026 (all of the gross edge is ZN's own
first-minute reversal on trade prints); it is about half the desk's round trip, and the rule loses
at the desk cost in development (−0.218 bp a day, t −5.87) and validation (−0.373, t −5.63). In a
bounded second round, four independent researchers each declared up to twenty variants before
scoring; all four chose gold or the yen leading the 5-year future (ZF) over fifteen minutes with a
large gap (ZF's own 15-minute reversal with a leader's name on it). The best development
t-statistics are 2.10 to 2.53 and every pick loses in 2019-2022. We reject XA-1 and leave its
holdout unused.
</div>

<p class="keywords"><b>Keywords:</b> lead-lag, cross-asset predictability, Treasury futures,
transaction costs, pre-registration. <b>JEL:</b> G12, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How XA-1 works](../figures/xa-1/explainer.png)](../figures/xa-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Tested hypothesis: whether stock futures move first and Treasury futures catch up over the next minutes (6 December 2026 Fable review: zero cross-asset lead-lag before costs; the gross edge is ZN's own reversal).
- **Long:** ZN for 5 minutes when stocks imply it should be higher (gap of 2 standard deviations or more).
- **Short:** ZN for 5 minutes when stocks imply it should be lower.
- **Verdict.** Rejected: there is zero equity lead-lag before costs (the gross edge is about half a round trip and is all ZN's own reversal); the gold and yen versions lose in validation.

<small>The chart counts overlapping threshold crossings and ignores the FOMC blackout: it illustrates the rule, it does not reproduce the trade count.</small>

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
audit reproduced the headlines under strictly causal execution. Corrected 6 December 2026 (Fable
review): there is zero cross-asset lead-lag even before costs. An equity-only rule earns −0.001 bp
a trade gross in development (t −0.2) and −0.014 in validation (t −2.4), while setting the slope to
zero (ZN's own reversal) accounts for +0.023 of the +0.026, most of it in the first minute on trade
prints. None of the 324 cells of the registered family (six leaders, three targets, three lookbacks,
three holds, two thresholds) is positive at the desk cost in both windows.

<p class="tbl-caption"><b>Table 2.</b> Round 2: each researcher's development pick among declared
variants, desk cost at USD 3k DV01 per order. Daily net basis points of yield (t).</p>

| Study (declared) | Pick | Development | Validation |
|---|---|---:|---:|
| Claude (20) | GC → ZF, L 15, h 15, \|z\| ≥ 3 | +0.049 (2.10) | −0.018 (−0.36) |
| Antigravity (20) | 6J → ZF, L 15, h 15, \|z\| ≥ 4 | +0.037 (2.15) | −0.027 (−0.72) |
| Grok (20) | GC → ZF, L 15, h 15, \|z\| ≥ 4 | +0.039 (2.24) | −0.032 (−0.81) |
| Codex (18) | GC → ZF, L 15, h 15, \|z\| ≥ 4 | +0.044 (2.53) | −0.051 (−1.56) |

Grok and Codex chose the same specification. Both use scheduled FOMC dates, but their blackouts end
at 14:30 and 14:55 and other execution rules differ; Codex records 7.1% fewer trades in development
and 5.1% fewer in validation.
Codex's pick clears the development bar but loses in validation, so no design passes the gate.

## 5 Robustness

The stress replaces the desk cost by one outright tick plus USD 2.50 per contract per round trip;
every pick loses under it in both windows (Claude: −0.109 bp a day in development; Codex: −USD 46 a
day). Entering one minute later cuts the development t-statistic to 1.40 (Grok) and 1.25
(Antigravity) with the original exit, and to 1.76-2.01 (Codex, Claude, Antigravity) when the hold is
kept. Re-run under one common timing rule (13:59-14:30 FOMC blackout, entry at the next minute's open,
exit h minutes later, nothing past 15:00), all four picks again lose in validation at the desk cost
(−0.041 to −0.063 bp a day), and H1 at the stress loses −1.53 bp a day in development and −1.82 in
validation (`research/peer_review/recompute/`). Claude's gold rule has a gross t of 3.65 in
development and 0.53 in validation (validation gross
still +0.026 bp a day); Antigravity's yen pick has gross t 3.56 and −0.27. By year the Claude pick
earns in 2010-2011 and 2014-2015 and loses in 2020.

## 6 Conclusion

The pre-registered equity rule earns a small gross edge, about half (47%) of its development round
trip, and the 6 December 2026 Fable review shows all of it is ZN's own first-minute reversal on
trade prints (+0.023 of +0.026; an equity-only rule earns −0.001 bp gross in development, t −0.2,
and −0.014 in validation, t −2.4): adding the equity signal adds nothing (Antigravity's paired test,
t 0.60). The round-2 picks (ZF's own 15-minute reversal with a gold or yen leader's name on it: the
ZF-only twin has gross t 3.41 and paired desk-net difference +0.007 bp a day, t 0.52) earned more
than their cost in development (Claude's gold rule: +0.086 bp a day gross against about 0.037 of
cost) and lost in 2019-2022. Four
implementations on the same data agree on the negative trading verdict; that agreement shows the
result reproduces, not that cross-asset leadership is absent in general, and these tests do not show
that cross-asset moves would work as conditioners. XA-1 is rejected; its holdout was not used for
XA-1 (other studies read some of the same rates data).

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
