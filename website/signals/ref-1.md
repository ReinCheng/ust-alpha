---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 9, December 2026. Macro events, Treasury supply. <code>REF-1</code></p>

# The Pre-Refunding Gain in the Long Bond: There Until 2018, Gone After

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/ref-1.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/REF-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_ref-1.md"

<div class="abstract" markdown>
Wang and Zhao (2025) report that long-dated Treasuries gain on the day before the Treasury's
quarterly refunding borrowing estimates. We test the futures version: long the long-bond future
(ZB) from 15:00 ET on the trading day before the last trading day ahead of the release to 15:00 ET
on that day. At the desk's cost and USD 3k DV01 per order the rule earns +2.18 bp of yield an event
in 2010-2018 (34 events, t 2.65), replicating the paper, and loses −0.42 bp in 2019-2022 (16 events,
t −0.58). Three studies agree to the last digit and a fourth, with a slightly different price clock,
finds the same signs. In our sample 26 of the 34 development events fall in the last three trading
days of the month: those earn +3.16 bp (t 3.68), the other eight lose −0.99 bp, and none of the 15
registered month-end-free cells passes the development gate. But the pre-refunding day is not just
the month-end duration bid (Working Paper 3): in 2010-2018 it earned about 2.8 bp more than other
month-end days of the same position in the month (t 3.2), and in 2019-2022 that excess was gone. We
reject REF-1 because the gain did not persist, and leave its holdout unused.
</div>

<p class="keywords"><b>Keywords:</b> Treasury refunding, supply announcements, month-end effect,
replication. <b>JEL:</b> G12, G14, H63.</p>

<div class="glance" markdown>

**At a glance**

[![How REF-1 works](../figures/ref-1/explainer.png)](../figures/ref-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** The paper proposes a premium for fiscal uncertainty; in our data the day before the estimates earned more than other month-end days until 2018, and nothing extra after.
- **Long:** the long bond (ZB) for the day before the refunding estimates.
- **Short:** never.
- **Verdict.** Rejected: the gain did not persist after 2018 (kill criterion 2).

</div>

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

in bp of yield, with $c$ the desk's all-in round-trip cost at USD 3k DV01 per order; the stress
cost is one tick plus USD 2.50. Pre-registered kill criteria: reject if development net ≤ 0 or
$t < 1.5$, or if validation net ≤ 0. Both windows lie inside Wang and Zhao's own sample (to 2023), so
neither is a post-publication test; the unused 2023-2026 holdout would be.

## 3 Results

<p class="tbl-caption" markdown><b>Table 1.</b> Long ZB from 15:00 on $D-1$ to 15:00 on $D$, desk cost, USD 3k
DV01. Codex, Grok and Antigravity give identical numbers; Claude's study, which marks the trade at
the 15:00 open rather than the 14:59 close and drops five development sessions, gives 29 events,
+2.27 bp (t 2.49) and −0.41 (t −0.56).</p>

| Window | Events | Net bp an event (t) | USD an event | Annual Sharpe |
|---|---:|---:|---:|---:|
| Development 2010-18 | 34 | +2.18 (2.65) | +6,542 | 0.91 |
| Validation 2019-22 | 16 | −0.42 (−0.58) | −1,253 | −0.29 |
| Development, stress | 34 | +2.04 (2.48) | | |
| Validation, stress | 16 | −0.55 (−0.76) | | |

Development passes its bar (t 2.65 ≥ 1.5); kill criterion 2 fires because the validation mean is
negative. The annual Sharpe ratio is that of a trade made four times a year, not of a daily book.

<p class="tbl-caption"><b>Table 2.</b> The primary rule split by whether the trade day is one of the
last three trading days of the month (desk cost, bp of yield an event).</p>

| Window | Month-end days | Other days |
|---|---:|---:|
| Development | 26 events, +3.16 (t 3.68) | 8 events, −0.99 (t −0.56) |
| Validation | 12 events, +0.05 (t 0.05) | 4 events, −1.81 (t −2.19) |

Across the 15 registered cells with month-end days removed (five contracts, three clocks), the
development mean ranges from −2.15 to +0.73 bp with t at most 0.15 (2 to 8 events each), and all 15
are negative in validation (4 events each). Two of the 30 registered cells survive a Holm correction
in development; neither is positive in validation. A placebo, the day before every other Monday of
the same months, loses in both windows; the rule beats it in development (by +2.41 bp, t 2.56) but not
in validation.

## 4 Conclusion

In 2010-2018, 26 of the 34 trade days fell in the last three trading days of the month, and away
from month end the trade lost in both windows. But the month-end explanation, first given here, is
not what the data show (corrected 2026-12-06 after the Fable review): compared with other month-end
days of the same position in the month, the pre-refunding day earned +2.81 bp more in development
(t 3.22, 26 events) and −0.85 in validation (t −0.97, 12 events). An ordinary month-end day earned
about a seventh of the pre-refunding day in 2010-2018. So this is an effect that was there until 2018
and not after, not an effect that was never there; in ZN, 37% of the development month-end gross
P&L came from the 26 pre-refunding days, which means part of EOM-1's apparent decay is this
vanished second effect. REF-1 is rejected on kill criterion 2. Using the refunding day as a
month-end conditioner is not pursued: it flipped sign in validation. The REF-1 holdout (16 events)
stays clean: even at the paper's size its expected t is 1.2-1.4.

## References

<div class="references" markdown>
Wang and Zhao (2025). Pre-Refunding Announcement Gains in U.S. Treasurys. Working paper, SSRN 4764295 (draft of 16 July 2025).
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/ref-1.pdf" type="application/pdf">
<a href="../../papers/ref-1.pdf">Download the PDF</a></object>

</div>
