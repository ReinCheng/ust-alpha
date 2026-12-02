---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 9, December 2026. Macro events, Treasury supply. <code>REF-1</code></p>

# The Pre-Refunding Gain in the Long Bond Is the Month-End Effect

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/ref-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/REF-1">Studies and data trail</a></p>
</div>

<div class="abstract" markdown>
Wang and Zhao (2025) report that long-dated Treasuries gain on the day before the Treasury's
quarterly refunding borrowing estimates. We test the futures version: long the long-bond future
(ZB) from 15:00 ET on the trading day before the last trading day ahead of the release to 15:00 ET
on that day. At the desk's cost and USD 3k DV01 per order the rule earns +2.18 bp of yield an event
in 2010-2018 (34 events, t 2.65), replicating the paper, and loses −0.42 bp in 2019-2022 (16 events,
t −0.58). Four independent studies agree, and an independent audit shows why: in our sample the
release usually follows a month end, and once month-end days are removed no specification is
positive in development and every one loses in validation. The effect is the month-end duration bid
(Working Paper 3). We reject REF-1 and leave its holdout unused.
</div>

<p class="keywords"><b>Keywords:</b> Treasury refunding, supply announcements, month-end effect,
replication. <b>JEL:</b> G12, G14, H63.</p>

## 1 Introduction

The Treasury announces its borrowing estimates on the Monday before each quarterly refunding.
Wang and Zhao (2025) find a pre-announcement gain in long Treasuries, strongest around debt-ceiling
episodes. A clean, quarterly, pre-scheduled event is attractive for a desk; the question is whether
the gain is specific to the refunding.

## 2 Data and method

CME one-minute bars of ZB (and ZN, TN, UB for the family), 2010-06 to 2022-12; refunding dates from
the Treasury's calendar, known in advance. Let $D$ be the last regular trading day before the
estimates release and $P_t$ the last trade before 15:00 ET. The trade earns

$$
r = \frac{10^4}{\text{dur}}\cdot\frac{P_{D} - P_{D-1}}{P_{D-1}} - c,
$$

in bp of yield, with $c$ the desk's all-in round-trip cost at USD 3k DV01 per order. Kill criteria:
reject if development net ≤ 0 or $t < 2$, or if validation net ≤ 0.

## 3 Results

<p class="tbl-caption" markdown><b>Table 1.</b> Long ZB from 15:00 on $D-1$ to 15:00 on $D$, desk cost, USD 3k
DV01. Four independent studies give the same numbers.</p>

| Window | Events | Net bp an event (t) | USD an event | Annual Sharpe |
|---|---:|---:|---:|---:|
| Development 2010-18 | 34 | +2.18 (2.65) | +6,542 | 0.91 |
| Validation 2019-22 | 16 | −0.42 (−0.58) | −1,253 | −0.29 |

Kill criterion 2 fires. The audit removes scheduled month-end days: in development every cell then
fails (ZN +0.32 bp, t 0.24; ZB −0.51, t −0.51; TN −0.45, t −0.31) and in validation every cell loses
(ZN −2.68, t −4.89; ZB −2.05, t −4.41; TN −2.70, t −4.76).

## 4 Conclusion

In 2010-2018 most refunding estimates were released on the first business days of February, May,
August and November, so the day before them was a month end and the trade earned the month-end
duration bid. Separated from month end there is nothing to trade. REF-1 is rejected; refunding
information may still condition the month-end trade, which belongs to EOM-2. The REF-1 holdout
stays clean.

## References

<div class="references" markdown>
Wang and Zhao (2025). Pre-Refunding Announcement Gains in U.S. Treasurys. Working paper, SSRN 4764295 (draft of 16 July 2025).
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/ref-1.pdf" type="application/pdf">
<a href="../../papers/ref-1.pdf">Download the PDF</a></object>

</div>
