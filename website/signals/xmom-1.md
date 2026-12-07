---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Cross-asset, equity to bond. <code>XMOM-1</code></p>

# Does the Equity Trend Predict the Next Month of Treasury Futures?

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/XMOM-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_xmom-1.md"

<div class="abstract" markdown>
Pitkäjärvi, Suominen and Vaittinen (2020) find that past equity returns predict bond returns with a
negative sign, and that adding the equity trend to the bond's own trend raises the Sharpe ratio of
time-series momentum across 20 countries. We test the bond leg a Treasury desk can trade: at each
month-end, long the 5-year note future (ZF) when its own 12-month trend is up and the S&P 500
future's is down, short in the mirror case, flat otherwise. In 2011-2018 the rule earns +0.769 bp of
yield a month after the desk's cost (Newey-West t 0.68) against a gate of 1.5; the equity-only and
long-only versions fail as well, and the equity filter makes the rule worse than the bond's own trend
in both windows. The paper's own table implies a bond-leg Sharpe of about 0.15, below buy-and-hold,
so the result is what the paper predicts for this leg. We reject XMOM-1. A by-product of the review,
a one-session reversal after month-end rebalancing, was registered separately as EMR-1 and rejected
on its 2023–2026 holdout on 7 December 2026 (−0.597 bp a trade, t −0.69).
</div>

<p class="keywords"><b>Keywords:</b> cross-asset momentum, time-series momentum, Treasury futures,
equity-bond, replication. <b>JEL:</b> G11, G12, G14.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Slow-moving capital: after strong equity years money leaves bonds and rate
  expectations rise slowly.
- **Long ZF** when its 12-month return is positive and the S&P 500 future's is negative.
- **Short ZF** when its 12-month return is negative and the S&P 500 future's is positive.
- **Verdict.** Rejected: development t 0.68 against a gate of 1.5.

</div>

## 1 Introduction

Time-series momentum, holding an asset in the direction of its own past-year return, is one of the
most documented effects in futures markets. Pitkäjärvi, Suominen and Vaittinen (JFE 2020) add a
cross-asset signal: a bond is bought only if its own trend is up *and* equities have fallen, which in
their 20-country sample lifts the Sharpe ratio from 0.61 to 0.89. A desk that trades Treasuries only
can use the bond leg of that rule. It is slow and calendar-free, and should be uncorrelated with the
library's event-driven sleeves.

## 2 Data

One-minute bars of ES, ZF and ZN futures (the REB-1 study extract, sessions 2010-06-07 to
2023-03-17). Development decisions are month-ends 2011-06 to 2018-12 (91; the first needs 12 months of
history), validation 2019-01 to 2023-02 (50). The holdout, 2023-03-20 to 2026-11-20, was never read
for XMOM-1 (its month-end dates were later tested and neighbour-exposed by EMR-1 on 7 December
2026, which lost −0.597 bp a trade, t −0.69).

## 3 Method

**Returns.** $R_X(12)$ is the 12-month return of contract $X$ to the 14:55 New York mark of the
month's last Treasury session, chained within one contract at a time; futures returns are already in
excess of funding.

**Rules.**

- **H1** (the paper's bond leg; decides): long ZF if $R_{ZF}(12) > 0$ and $R_{ES}(12) < 0$, short if
  $R_{ZF}(12) < 0$ and $R_{ES}(12) > 0$, flat otherwise.
- **H1b** (equity only): long ZF if $R_{ES}(12) < 0$, short if positive.
- **H1c** (long only): long ZF if $R_{ES}(12) < 0$, flat otherwise.
- **Benchmarks:** own trend (TSMOM: long ZF if $R_{ZF}(12) > 0$, else short) and buy-and-hold.

Positions fill at the 15:00 mark and are held to the next month-end, USD 3k DV01. Yield bp = price
return × 10⁴ / 4.1.

**Costs.** The desk's all-in cost per order at USD 3k DV01 (`desk-v1`): one order per contract
traded, two for a reversal or a roll. Stress: one tick plus USD 2.50 per contract per round trip.

**Kill criteria** (fixed before data were read, for each rule): reject if development mean monthly net
≤ 0 or Newey-West $t < 1.5$; reject if validation mean net ≤ 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Monthly desk net at USD 3k DV01, bp of yield (Newey-West t).
Claude's study measures every month; Codex's drops months with a missing mark.</p>

| Rule | Claude, development (91) | Claude, validation (50) | Codex, development | Codex, validation |
|---|---:|---:|---:|---:|
| H1 | +0.769 (0.68) | +3.470 (1.25) | +0.930 (0.53), 47 months | −0.669 (−1.06), 14 months |
| H1b | −0.525 (−0.27) | −0.842 (−0.18) | −1.251 (−0.65) | +0.271 (0.05) |
| H1c | +0.789 (1.32) | −1.321 (−0.54) | +0.280 (1.22) | −1.302 (−0.42) |
| H1 minus own trend | −1.280 (−0.89) | −4.293 (−1.24) | −2.309 (−1.20) | −6.664 (−1.15) |

Kill criterion 1 fires for all three rules in both studies. H1 is worth about USD +2,308 a month in
development at a Sharpe of 0.22. Its validation profit rests on early 2022: the best month, 2022-02,
earned +75.0 bp, and without it the mean is +2.010. All ten secondary tests (look-backs of 1 to 24
months, ZN, 12-1 momentum, weekly decisions, volatility scaling, a 3-month equity signal) are near
zero (Holm p 1.0). Codex's validation figure covers 14 months, 13 of them flat, and is not evidence.

## 5 Robustness

- **Stress.** H1 +0.739 in development and +3.443 in validation (Claude); costs are 0.007 bp a month
  against a gross of +0.776.
- **ES chain.** The extract holds one ES contract a session, so the move across each of the 52 ES
  contract changes is dropped. Bridging it flips 7 equity signs; H1 reaches t 0.90 and H1c crosses
  the gate in development (t 1.61) but fails validation (−1.188).
- **Clock.** Moving entry and exit three sessions later changes little (H1 +0.78 to +0.56 in
  development).
- **Shape of the signal.** The slope of the next ZF month on the 3-, 6- and 12-month ES return is
  zero.

## 6 How we got here

Claude wrote the pre-registration on 2026-12-03 after reading the paper in full; Codex and Claude
studied it independently. Both rejected all three rules in development, so there was no round 2, and
the Grok and Antigravity studies were queued.

An independent review by Fable (2026-12-05) rebuilt the study from the bars and agreed with Claude on
all 141 months; it recommended closing the signal (PASS), and the queued studies were cancelled. Its
reading of the paper explains the null. From the paper's Table 1, one country's bond leg under the
agreement rule has an implied Sharpe of about 0.15, below buy-and-hold (0.21) and no better than own
trend (0.16): the paper's gain comes from the equity legs and the breadth of twenty countries. Our
pre-registration had compared the test's power with 0.29, which is the Sharpe of *holding the bond* in
the long regime, not of the rule. In our sample the equity trend was negative in only five episodes,
and in the longest of them, 2022, stocks fell because rates rose, so a long bond position lost. The
holdout could not have tested the signal: the trailing-year equity return was negative at no more than
the first three of its 44 month ends.

One of the review's checks found something else. In the first session after a month end, ZF moves
against the S&P 500's return over the month just ended (development +1.72 bp a trade gross, t 4.09),
consistent with balanced funds rebalancing at the month-end index mark and dealers giving the flow
back. Because it was found by search, it is not a result: it was registered on 2026-12-06 as EMR-1,
to be judged only on the untouched 2023-2026 month ends. Its one holdout run (2026-12-07) lost
(−0.597 bp a trade net), so EMR-1 is rejected ([EMR-1](emr-1.md)).

## 7 Conclusion

The bond leg of cross-asset momentum does not pay in US Treasury futures after 2010, and the source
never said it would. The lesson is to read the source's table for the leg you can trade, and to count
episodes, not months, when a binary signal sits on one side almost all the time.

## References

Pitkäjärvi, A., M. Suominen and L. Vaittinen (2020). Cross-asset signals and time series momentum.
*Journal of Financial Economics* 136(1), 63-85.

## Contributions and reproducibility

Claude wrote the pre-registration and the review; Codex and Claude ran independent studies; Fable
reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_reb1.py
uv run --locked python research/signals/XMOM-1/claude/study.py
uv run --locked python research/signals/XMOM-1/codex/study.py
```

</div>
