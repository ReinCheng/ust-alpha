---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Calendar and flows, rebalancing. <code>REB-1</code></p>

# Front-Running 60/40 Rebalancing on the Bond Side Alone

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/REB-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_reb-1.md"

<div class="abstract" markdown>
Harvey, Mazzoleni and Melone (2025) show that the rebalancing of balanced 60/40 funds is
predictable from public returns and moves the next day's stock-minus-bond futures return. A Treasury
desk can trade only the bond side. We build the paper's Threshold and Calendar signals from S&P 500
(ES) and 10-year note (ZN) futures prices and hold ZN from 15:00 to the next session's 15:00 in the
direction the rebalancing flow should push it. Two independent studies find +0.067 and +0.071 bp of
yield a day after the desk's cost in 2010-2018 (t 0.63 and 0.70), against a pre-registered gate of
2.0; each researcher's best of ten declared round-2 variants also fails. An independent review shows
that even this small mean is the rule's average long position in a rising bond market: what the
signal adds by timing is zero. The rebalancing effect in our data is in equities. We reject REB-1;
the month-end part of the mechanism was tested as EMR-1 on 7 December 2026 and rejected on its
2023–2026 holdout (−0.597 bp a trade, t −0.69), neighbour-exposing REB-1's 2023–2026 holdout dates
(any REB-1 follow-up requires a forward window).
</div>

<p class="keywords"><b>Keywords:</b> portfolio rebalancing, balanced funds, flows, Treasury futures,
replication. <b>JEL:</b> G11, G12, G23.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** After stocks beat bonds, 60/40 funds must sell stocks and buy bonds, and the
  trades are predictable from public prices.
- **Long ZN** when the simulated books say rebalancers will buy bonds; **short** when they will sell.
- **Held** from 15:00 to 15:00 the next session, USD 3k DV01 per order.
- **Verdict.** Rejected: development t 0.63 and 0.70 against a gate of 2.0.

</div>

## 1 Introduction

Pension funds, balanced funds and target-date funds keep roughly fixed stock-bond weights. When
stocks outperform, their equity weight drifts up and they must sell stocks and buy bonds, either when
the drift passes a band (Threshold) or at month end (Calendar). Harvey, Mazzoleni and Melone (NBER
Working Paper 33554) report that a one-standard-deviation signal moves the next day's S&P 500 minus
10-year note futures return by about 20 bp over 1997-2023, and a long-short book has a Sharpe of
1.08. The question for a Treasury desk is the bond leg: does ZN rise the day after equities have
outperformed, by enough to pay for trading it daily?

## 2 Data

One-minute bars of the front ES and ZN contracts (ES: the previous day's most traded outright, ZN:
the front or the second from first notice). Development 2010-06-07 to 2018-12-31, validation
2019-01-01 to 2023-03-17; both lie inside the paper's sample. The holdout, 2023-03-20 to 2026-11-20,
after the paper's sample, was removed from the extract and never read for REB-1 (its month-end
dates were later used and neighbour-exposed by EMR-1 on 7 December 2026).

## 3 Method

**Simulated books.** From 2010-06-07, a 60/40 book in ES and ZN futures returns drifts each day. For
each band $\delta \in \{0.0\%, 0.1\%, \dots, 2.5\%\}$ a book rebalances when $|e - 0.6| > \delta$;
the Threshold signal is the equity overweight $e_t - 0.6$ averaged over the 26 books. The Calendar
signal is the overweight of a book rebalanced on each month's last business day.

**Weight and rule (H1).** As in the paper,

$$
w_t = \tfrac{1}{2}\left(-\frac{\text{Threshold}_t}{1.5\%} + m_t\right),
$$

with $m_t$ the month-end term: the sign of minus the Calendar signal in the last five business days
of a month, the sign of the Calendar signal four business days earlier on the first business day, and
zero otherwise. Positive $w$ means rebalancers will sell bonds. H1 holds ZN with sign $-\operatorname{sign}(w_t)$
from the 15:00 New York price of session $t$ to the 15:00 price of $t+1$; the signal uses prices
through the 14:58 bar.

**Costs.** The desk's all-in cost per order at USD 3k DV01 (`desk-v1`); a flip or a roll is two
orders. Stress: one tick plus USD 2.50 per contract per round trip.

**Kill criteria** (fixed before data were read): reject if development mean daily net ≤ 0 or
Newey-West $t < 2.0$; reject if validation mean net ≤ 0. Round 2 allowed at most ten declared
variants per researcher, picked on development, with the same gate.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Daily desk net at USD 3k DV01 per order, bp of yield
(Newey-West t).</p>

| Rule | Development 2010-18 | Validation 2019-23 |
|---|---:|---:|
| H1, Claude | +0.067 (0.63) | −0.055 (−0.32) |
| H1, Codex | +0.071 (0.70) | +0.028 (0.17) |
| Round 2, Claude's pick: ZB, Threshold only | +0.126 (1.29) | +0.085 (0.56) |
| Round 2, Codex's pick: UB, weight above its median | +0.071 (1.17) | −0.033 (−0.28) |

Kill criterion 1 fires in both studies and both round-2 picks fail. In Claude's study H1 is worth
about USD +201 a day in development at a Sharpe of 0.22. Without the last three trading days of each
month, the days the month-end trade EOM-1 already holds, H1 earns −0.026 in development.

The paper's own two-leg book (ES minus ZN, gross) replicates at +0.85 price bp a day in development
(t 1.12) and +0.98 in validation (t 0.74), about a third of the published size.

## 5 Robustness

- **Timing against a constant position.** H1 is long ZN on 75% of days. Its development gross
  (+0.078) equals what a constant position of the same average size earns (+0.49 × +0.158); the
  timing part is −0.000 (t −0.00) in development and −0.021 (t −0.11) in validation. Always long ZN
  earned twice as much.
- **The paper's regression.** With the paper's momentum control, the ZN coefficient on the
  Threshold signal in development is +0.012 (t 0.29), against +0.084 (t 3.1) in the paper.
- **Stress.** Codex: +0.036 (t 0.35) in development and −0.009 (t −0.06) in validation. Claude's
  stress line used half the ZN tick (its script took the median tick over every ZN instrument,
  calendar spreads included) and is not the number of record.
- **Validation sign.** The two studies differ mostly because of one day, 2022-11-09, when they held
  opposite sides before a 31 bp CPI move; across conventions validation is noise around zero.

## 6 How we got here

The paper came to the queue through Gemini Deep Research and a check by Grok. Claude wrote the
pre-registration on 2026-12-03; Claude and Codex studied it independently the same day and both
rejected it. The review allowed one round of ten declared variants each (long end, Threshold only,
large signals only, two-day holds, skipping release days); both picks failed.

An independent review by Fable (2026-12-05) re-ran both studies byte for byte and recommended
closing the signal (PASS); the owed Grok and Antigravity studies were cancelled. It corrected our own
reading: the reports had called the bond leg "real in sign"; the decomposition shows the mean is a
long bond position, not the flow. It also found that the pooled equity effect (−6.6 price bp per
standard deviation, t −2.2) comes from 2019-2023; in 2010-2018 the equity leg is weak too (−2.4,
t −0.90), and that Claude's TN secondary cell read an older product listed under the TN root in
2010-2012 and is invalid.

While reviewing the neighbouring cross-asset study XMOM-1, Fable found a different footprint of the
same mechanism: Treasuries give back part of the month-end rebalancing flow in the session *after*
the month end. That rule was found by search, so it was registered as **EMR-1** on 2026-12-06 and
was decided on the untouched 2023-2026 month ends: its one holdout run (2026-12-07) lost (−0.597 bp
a trade net), so EMR-1 is rejected ([EMR-1](emr-1.md)).

## 7 Conclusion

The rebalancing signal still predicts equities after 2010, more weakly than in the paper, but the
10-year note does not move on it: a Treasury-only version is a long bond position with no timing.
For later daily sign rules we now report the timing part against a constant position of the same
average size beside the registered mean.

## References

Harvey, C. R., M. Mazzoleni and A. Melone (2025, revised 2026). The Unintended Consequences of
Rebalancing. NBER Working Paper 33554. <https://doi.org/10.3386/w33554>.

## Contributions and reproducibility

Claude wrote the pre-registration, the extract and the review; Claude and Codex ran independent
studies in both rounds; Fable reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_reb1.py
uv run --locked python research/signals/REB-1/claude/study.py
uv run --locked python research/signals/REB-1/claude/round2.py
uv run --locked python research/signals/REB-1/codex/study.py
uv run --locked python research/signals/REB-1/codex/round2.py
```

</div>
