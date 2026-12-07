---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Curve and relative value, short-rate pass-through. <code>HLW-1</code></p>

# Fading the Long End's Excess Sensitivity to Short-Rate Moves

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/HLW-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_hlw-1.md"

<div class="abstract" markdown>
Hanson, Lucca and Wright (2021) show that since 2000 long-term yields react strongly to short-rate
news and then give part of it back over the following months, so the curve flattens predictably
after the short rate rises. We test a futures version: each month, hold a DV01-neutral flattener
(long the 10-year future ZN, short the 2-year ZT) after the 2-year yield has risen over six months,
and a steepener after it has fallen. In 2010-2018 the rule loses before costs (−0.60 bp of yield a
month after the desk's cost, t −0.43; Codex −0.333, t −0.22) and trails simply holding the flattener
by about 2.9 bp a month. An independent review shows the faithful forms of the paper's rule fail as
well, and that in the paper's own data the timing effect belongs to 2000-2009. We reject HLW-1.
</div>

<p class="keywords"><b>Keywords:</b> excess sensitivity, yield curve, term premium, monetary policy,
Treasury futures. <b>JEL:</b> E43, E52, G12.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Mortgage refinancing and extrapolating investors amplify the long end's
  response to short-rate news; slow arbitrage capital pushes it back over months.
- **Flattener** (long ZN, short ZT, USD 3k DV01 per leg) after the 2-year rose over six months.
- **Steepener** after it fell. Decided on the 10th trading session of each month.
- **Verdict.** Rejected: negative before costs; behind the static flattener.

</div>

## 1 Introduction

In a textbook expectations model a rise in the 2-year yield should move the 10-year little. Hanson,
Lucca and Wright (QJE 2021) find that since 2000 it moves it a lot, and that more than half of that
reverses within about six months, so the slope flattens predictably after the short rate rises. The
simple sign rule on the slope earns a gross Sharpe of 0.36 to 0.56 depending on the look-back
(0.43 at six months, once a swapped appendix table is put right). For a
desk this is a monthly curve sleeve with two liquid legs.

## 2 Data

One-minute bars of ZT, ZF and ZN (15:00 New York marks), from the CARRY-1 extract; the Fed's GSW
zero curve for one secondary test. Development decisions 2010-12 to 2018-12 (97 months), validation
2019-2022 (48). The holdout, 2023-01-01 to 2026-11-20, was removed from the extract and never run.

## 3 Method

**Short-rate change.** $\Delta L_t = -\sum r_{ZT,d}$ over the 126 sessions ending at decision session
$t$: the ZT-implied change in the 2-year yield over about six months, in bp, from single-contract
daily returns $r = (P_d/P_{d-1} - 1)\times 10^4 / D$ with $D = 1.9$.

**Rule (H1).** On the 10th trading session of each month (away from month-end), at 15:00: if
$\Delta L_t > 0$ hold the flattener, if $\Delta L_t < 0$ the steepener, USD 3k DV01 per leg; hold to
the next decision; trade only when the target changes. Monthly P&L of the flattener is
$\sum (r_{ZN} - r_{ZT})$ with $D = 6.3$ for ZN. **Benchmark:** the static flattener.

**Costs.** The desk's all-in cost per order at USD 3k DV01 per leg (`desk-v1`): a reversal or a roll
is two orders per leg. Stress: one tick plus USD 2.50 per contract per round trip per leg.

**Kill criteria** (fixed before data were read): reject if development mean monthly net ≤ 0 or
Newey-West $t < 1.5$; reject if validation mean net ≤ 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Monthly bp of yield at USD 3k DV01 per leg (Newey-West t).</p>

| | Claude | Codex |
|---|---:|---:|
| H1 development, desk net | **−0.60 (−0.43)** [97] | **−0.333 (−0.22)** [91] |
| H1 development, gross | −0.55 (−0.39) | −0.279 |
| H1 validation, desk net | +0.23 (0.12) [48] | +2.442 (1.59) [47, 6 flat] |
| Static flattener, development | +2.29 (1.73) | +2.552 (1.80) |
| H1 minus static, development | −2.89 (−1.21) | −2.884 (−1.13) |

Kill criterion 1 fires in both studies. The rule spent two thirds of development in the steepener
while the curve flattened. Codex's validation figure leaves the rule flat from March to August 2020
because of missing marks, so it is not a second estimate of the registered rule. None of the seven
secondary tests (look-backs of 1, 3 and 12 months, ZF as the long leg, a scaled position, a
two-session impulse rule, the GSW 1-year as the short rate) survives Holm; the impulse rule, the best,
earns +1.39 bp a trade (t 1.08, 55 trades) in both studies.

## 5 Robustness

- **Stress.** With each contract's own tick, −0.92 in development and +0.03 in validation (Fable
  review); Codex −0.564 and +2.243. Claude's original stress line (−2.52 and −2.80) used ticks looked
  up by the vendor's instrument id alone, which the vendor reuses, and is not the number of record.
  The impulse rule stays positive under the correct stress (+0.64 a trade, t 0.49), contrary to our
  first review.
- **Decision day.** Days 1, 5, 15, 20 and the last of the month give development t between −1.4 and
  +0.5; the 10th sits in the middle.
- **Legs.** ZN tracks the Fed's 7-year zero (correlation 0.995) and ZT the 2-year (0.98-0.99), so the
  position is what it claims to be.

## 6 How we got here

Claude registered HLW-1 on 2026-12-04 from the paper and a queue proposal; Claude and Codex studied
it independently and both rejected it. Claude's study noticed that the registered short-rate measure
is not the 2-year yield change: chained futures returns include carry and roll-down, so it averaged
−4.4 bp per six months in development while the GSW 2-year rose 12.9 bp.

An independent review by Fable (2026-12-05) re-ran both studies exactly, rebuilt the rule month by
month, and recommended closing the signal (PASS); the owed Grok and Antigravity studies were
cancelled. It found two reasons the registered test was weaker than we thought. The paper's appendix
table swaps its two rule rows, so the sign rule's six-month Sharpe in the paper's sample is 0.43, not
the 0.63 our pre-registration quoted. And our short-rate measure had the wrong sign against the true
2-year change in 41 of 97 development months. It then tested the faithful forms on the seen windows:
the GSW 2-year sign, and the paper's linear rule with the 2-year or the paper's own 1-year rate. The
best development t is 1.27, and none adds anything to holding the flattener.

The reason is in the paper's own data. On the Fed's curve, replicating seven of the paper's
coefficients to two decimals, the linear rule's timing t is 2.4 in 2000-2009 and 0.6 in 2010-2019.
After 2010 the long end did not give back after short-rate rises; what made the slope rule pay in
2020 and 2022 was the 2-year continuing to move, the front-end momentum question closed under TSM-1.

## 7 Conclusion

The long end's excess sensitivity to short rates is not a tradable monthly curve signal in futures
after 2010. Two lessons carry over: check that the registered signal measures what the paper measures,
and split the source's sample by period before using its headline for power.

## References

Hanson, S. G., D. O. Lucca and J. H. Wright (2021). Rate-Amplifying Demand and the Excess
Sensitivity of Long-Term Rates. *Quarterly Journal of Economics* 136(3).
<https://doi.org/10.1093/qje/qjab011>.

## Contributions and reproducibility

Claude wrote the pre-registration and the review; Claude and Codex ran independent studies; Fable
reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_carry1.py
uv run --locked python research/signals/HLW-1/claude/study.py
uv run --locked python research/signals/HLW-1/codex/study.py
```

</div>
