---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Curve and relative value, carry. <code>CARRY-1</code></p>

# Timing the 2s10s Futures Curve on Its Carry

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/CARRY-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_carry-1.md"

<div class="abstract" markdown>
Carry is what a position earns if the yield curve does not move. Koijen, Moskowitz, Pedersen and
Vrugt (2018) find that carry predicts returns across many assets, including government bonds. We
test a futures version for a Treasury desk: every week, hold a DV01-neutral 2-year against 10-year
futures position (ZT against ZN) in the direction of its one-month carry, flattener when the 10-year
leg carries more per DV01, steepener otherwise. Two independent studies agree on every position and
on net P&L to 0.002 bp a week. The rule loses before costs in both windows: −0.033 bp of yield a
week after the desk's cost in 2010-2018 (t −0.10) and −0.701 in 2019-2022 (t −1.53), about
−USD 2,100 a week at USD 3k DV01 per leg. An independent review shows that the test could not have
passed even if all carry were earned: the carry difference is about 0.4 bp a week against a weekly
standard deviation of 7 bp. We reject CARRY-1 and leave its holdout unread.
</div>

<p class="keywords"><b>Keywords:</b> carry, roll-down, yield curve, Treasury futures, statistical
power. <b>JEL:</b> G12, E43.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** If term premia and slow capital leave carry partly unarbitraged, the slope leg
  that carries more should earn more.
- **Flattener** (long ZN DV01, short ZT DV01) when the 10-year leg's one-month carry is higher.
- **Steepener** otherwise. USD 3k DV01 per leg, re-decided at 15:00 New York on the last session of each week.
- **Verdict.** Rejected: negative before costs in both windows.

</div>

## 1 Introduction

A bond's carry over a month is its yield over the funding rate plus the roll-down: the gain from
sliding down a sloped curve if nothing else changes. Koijen et al. (2018) report a Sharpe ratio of
0.68 for US Treasury carry across maturities in 1971-2012, but most of it is a static tilt toward
the maturities that usually carry more; timing against the running mean earns much less. A
DV01-neutral slope position isolates the difference in carry between its legs and would be the first
weekly, always-in, calendar-free sleeve in the library.

## 2 Data

The Federal Reserve's GSW zero-coupon curve (a row treated as usable ten weekdays after its date),
the effective fed funds rate (usable the next business day), and one-minute bars of ZT, ZF, ZN and ZB
for 15:00 New York marks. Development is 2010-06-07 to 2018-12-31 (447 weeks), validation 2019-01-01
to 2022-12-31 (208 weeks). The holdout, 2023-01-01 to 2026-11-20, was removed from the extract.

## 3 Method

**Carry of a leg** of maturity $T$ per unit DV01 over one month ($h = 1/12$), in bp of yield:

$$
\text{carry}(T) = \frac{100\,\big[h\,(y(T) - r) + (T - h)\,(y(T) - y(T-h))\big]}{T},
$$

with $y$ the GSW zero yield and $r$ the funding rate (EFFR). The contracts are proxied by fixed
maturities, 1.9 years for ZT and 7.0 years for ZN (no cheapest-to-deliver data), and returns are
converted to yield bp with durations 1.9 and 6.3.

**Signal and rule (H1).** $C = \text{carry}(7.0) - \text{carry}(1.9)$. At 15:00 New York on the last
session of each week, hold the flattener if $C > 0$ and the steepener otherwise, USD 3k DV01 per leg,
until the next decision; trade only when the sign changes; roll on the session before the front
contract switches. **Benchmark:** the static steepener over the same weeks.

**Costs.** The desk's all-in cost per order at USD 3k DV01 per leg (`desk-v1`): a sign change or a
roll is two orders per leg. Stress: one tick plus USD 2.50 per contract per round trip per leg.

**Kill criteria** (fixed before data were read): reject if development mean weekly net ≤ 0 or
Newey-West $t < 1.5$; reject if validation mean net ≤ 0; one holdout run only if both pass.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1, weekly bp of yield per USD 3k DV01 per leg (Newey-West
t). Claude's study; Codex's agrees to 0.002 bp.</p>

| | Development 2010-18 | Validation 2019-22 |
|---|---:|---:|
| Weeks / sign changes / share in the flattener | 447 / 18 / 44.3% | 208 / 13 / 63.6% |
| Gross | −0.022 (−0.07) | −0.688 (−1.51) |
| Desk net | **−0.033 (−0.10)** | **−0.701 (−1.53)** |
| Static steepener, net | −0.48 (−1.51) | −0.43 (−0.98) |
| H1 minus static | +0.45 (0.84) | −0.27 (−0.43) |
| USD per week | −98 | −2,103 |

Codex: −0.035 (t −0.11) and −0.699 (t −1.53). Both kill criteria fire. H1 beat the static steepener
in development only because the 2s10s curve flattened from 2010 to 2018. None of the six secondary
tests (monthly decisions, sign against the expanding mean, 12-month carry, 5s30s, funding at the
curve's one-month yield, a scaled position) survives Holm; the best, curve funding, earns +0.200 bp a
week (t 0.63).

The pre-registration expected H1 to hold the steepener most of the time; it held the flattener in
44% and 64% of weeks. The sign of $C$ tracks the policy cycle: when the policy rate is near zero the
7-year carries more per DV01, and once hikes are priced into the 2-year the sign turns.

## 5 Robustness

- **Stress.** Codex: −0.102 (t −0.31) in development and −0.755 (t −1.64) in validation. Claude's
  stress line (−0.41 and −1.40) is wrong because its script looked up each contract's tick by the
  vendor's instrument id alone, and the vendor reuses ids; with the outright ticks it matches Codex.
  The cost hardly matters: the rule changes sign 31 times in 12.6 years.
- **Instrument and clock.** The carry implied by the futures' own calendar spreads has the same sign
  as $C$ in 85% of development weeks, a curve with no publication lag in 93-94%, other maturity
  proxies in 95-99%. A better carry measure would trade almost the same positions.
- **Concentration.** Best week +25.6 bp, worst −30.3 bp in development; leaving out any one week
  keeps the t between −0.29 and 0.11.

## 6 How we got here

Claude wrote the pre-registration on 2026-12-03 from the Koijen et al. paper and a queue proposal;
Claude and Codex studied it independently the same day. Both rejected it in development, so under
the fast-track rules there was no round 2 and the Grok and Antigravity studies were queued.

The independent Fable review (2026-12-05) reproduced Claude's study exactly and recommended closing
the signal (PASS); the queued studies were cancelled. It found the test could not have passed:

<p class="tbl-caption"><b>Table 2.</b> Power of the registered test (Fable review).</p>

| | Development | Validation |
|---|---:|---:|
| Mean absolute carry difference, bp a week | 0.37 | 0.47 |
| Standard deviation of the weekly slope return, bp | 6.97 | 6.97 |
| Sharpe if all carry is earned | 0.38 | 0.48 |
| Expected t if all carry is earned | 1.12 | 0.97 |

The pre-registration's power note had used a "US timing Sharpe of 0.31" that is really a
duration-timing number from the paper, and a weekly standard deviation of 4-5 bp instead of 7. On
the Fed curve before our sample, 1971-2010, an exploratory check with the reading rule written first
found the sign rule at a Sharpe of 0.14 (t 0.88), negative since 1991. The review also noted that the
static flattener's profit in 2010-2022 is the realised flattening of one path, not a premium: its
carry summed to −11 bp in development and −31 bp in validation.

## 7 Conclusion

Timing one US curve slope on its carry does not pay in futures, and our sample could not have
confirmed it if it did. The lesson for the library is to write the ceiling Sharpe and the expected t
beside the gate before registering an always-in rule. The holdout stays unread; about 203 weeks would
give an expected t of 0.8-1.0 even at full strength.

## References

Koijen, R. S. J., T. J. Moskowitz, L. H. Pedersen and E. B. Vrugt (2018). Carry. *Journal of
Financial Economics* 127(2), 197-225. <https://doi.org/10.1016/j.jfineco.2017.11.002>.

## Contributions and reproducibility

Claude wrote the pre-registration and the extract; Claude and Codex ran independent studies; Fable
reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_carry1.py
uv run --locked python research/signals/CARRY-1/claude/study.py
uv run --locked python research/signals/CARRY-1/codex/study.py
```

</div>
