---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Momentum, time-series momentum. <code>TSM-1</code></p>

# One-Month Momentum in the 2-Year Note Future

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/TSM-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_tsm-1.md"

<div class="abstract" markdown>
Sihvonen (2024) finds that the past month's return of short-maturity US Treasury bonds predicts the
next month's, which fits a Fed that moves gradually and investors who under-forecast how far a cycle
will go. We test the futures version a desk would trade: every week, hold the 2-year note future (ZT)
long or short in the sign of its last 21-session return. In 2010-2018 the rule loses before costs
(−0.401 bp of yield a week gross, −0.412 net, Newey-West t −1.60) and trails simply holding ZT
(t −1.97); the one-sided upper bound of its mean is about +0.01 bp a week. Its 2019-2022 gain comes
from three weeks of policy shocks in 2020 and 2022. The paper's own appendix reports that the
effect fell after the financial crisis and that the short side adds nothing. We reject TSM-1.
</div>

<p class="keywords"><b>Keywords:</b> time-series momentum, yield curve, monetary policy, Treasury
futures. <b>JEL:</b> E43, E52, G12.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Gradual Fed cycles that investors under-forecast would make changes in the
  expected policy path persist.
- **Long ZT** for a week when its last 21 daily returns sum to more than zero.
- **Short ZT** when they sum to less than zero. USD 3k DV01, decided at 15:00 New York each week.
- **Verdict.** Rejected: negative before costs in development; behind always-long ZT.

</div>

## 1 Introduction

Time-series momentum, holding an asset in the direction of its own recent return, is well documented
in futures. Sihvonen (Review of Finance 2024) reports that for US zero-coupon bonds from 1971 to 2019
only the one-month look-back predicts the next month, and that the effect is strongest at short
maturities, where policy expectations dominate. This was registered as an L1 replication: two
studies, a declared holdout that is not run at this level.

## 2 Data

One-minute bars of ZT and ZF (15:00 New York marks: the close of the 14:59 bar), from the CARRY-1
extract. Development weeks 2010-06-07 to 2018-12-31 (443), validation 2019-2022 (208). The holdout,
2023-01-01 to 2026-11-20, was removed from the extract and not run.

## 3 Method

**Returns.** Daily return in yield bp, $r_d = (P_d / P_{d-1} - 1)\times 10^4 / D$ with $D = 1.9$ for
ZT, always within one contract (positions roll at 15:00 on the session before the front switches).

**Signal and rule (H1).** $S_t = \sum r_d$ over the 21 sessions ending at decision session $t$. At
15:00 on the last session of each week: long ZT at USD 3k DV01 if $S_t > 0$, short if $S_t < 0$; hold
to the next decision; trade only when the sign changes. **Benchmark:** always long ZT.

**Costs.** The desk's all-in cost per order at USD 3k DV01 (`desk-v1`): a reversal or a roll is two
orders. Stress: one tick plus USD 2.50 per contract per round trip.

**Kill criteria** (fixed before data were read): reject if development mean weekly net ≤ 0 or
Newey-West $t < 1.5$; reject if validation mean net ≤ 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Weekly bp of yield at USD 3k DV01 per order (Newey-West t).</p>

| | Claude, development | Claude, validation | Codex, development | Codex, validation |
|---|---:|---:|---:|---:|
| Weeks | 443 | 208 | 378 (52% flat) | 171 |
| Gross | −0.401 (−1.56) | +0.660 (0.73) | −0.225 | |
| Desk net | **−0.412 (−1.60)** | +0.650 (0.71) | **−0.231 (−1.32)** | +0.147 (0.45) |
| Always long ZT | +0.255 | −0.890 | +0.215 | −1.488 |
| H1 minus always long | −0.667 (−1.97) | | −0.446 (−1.37) | |

Kill criterion 1 fires in both studies. Claude's H1 is about USD −1,237 a week in development, an
annual Sharpe of −0.53; six of nine development years are negative. Codex's study blanked the signal
for about a month after every session without a 15:00 mark, so half its weeks are flat; both readings
reject. None of the five secondary tests (ZF, monthly decisions, long only, a 63-session look-back, a
scaled position) passes.

## 5 Robustness

- **Stress.** −0.540 (t −2.06) in development, +0.586 (t 0.64) in validation.
- **FOMC weeks.** In validation H1 earns +4.71 bp a week in the 34 FOMC weeks and −0.143 in the rest:
  the gain is the policy shocks of 2020 and 2022. Its best week alone is +56.1 bp.
- **The usual excuses** (Fable review, descriptive): ZF instead of ZT (−0.55, t −1.20); only the
  years after liftoff, 2015-12 to 2018 (−0.08, t −0.17); all weeks with rates off the floor (+0.20,
  t 0.28); weeks scaled by volatility (development Sharpe −0.54). Nothing turns positive.

## 6 How we got here

Claude registered TSM-1 on 2026-12-04 from the paper and a queue proposal; Claude and Codex studied
it independently and both rejected it. The review set a shared convention for days without a 15:00
mark and noted that Claude's study had found a data trap: the vendor reuses instrument ids and the
exchange reuses symbols a decade apart, so a contract's tick must be looked up by id, symbol and date
together. The same trap later turned up in the stress numbers of other studies (CARRY-1, HLW-1).

An independent review by Fable (2026-12-05) reproduced Claude's study byte for byte, rebuilt every
week with separate code, and recommended closing the signal (PASS); the owed Grok and Antigravity
studies were cancelled. It read the paper's appendix, which our power note had missed: the one-month
effect falls after the financial crisis, the short side lowers the Sharpe at every maturity, and the
2-year long/short form has a Sharpe of about 0.39, below buy-and-hold. Our pre-registration had used
"0.3-0.8" for the strategy, but 0.82 is the Sharpe of holding the bond after a positive month. The
review also found why the story fails in futures: in the 2016-2018 hikes the 2-year yield rose about
150 bp, but a short ZT position earned only 43 bp of yield, because the path was already priced in
the forwards. Finally it found that our claim of a clean holdout was wrong: FOMC-1's holdout run had
already computed ZT's 20-session trend sign at the 2023-2026 meetings.

## 7 Conclusion

One-month momentum in the 2-year note future does not pay after 2010, and the source paper says as
much in its appendix. Every nearby version tested in the library (ZF, monthly, long-only, longer
look-backs, the post-FOMC drift PFD-1, cross-tenor momentum MMOM-1, the 12-month trend inside
XMOM-1) is null. A single-market trend with a Sharpe of 0.4 would need about 14 years to reach t 1.5.

## References

Sihvonen, M. (2024). Yield Curve Momentum. *Review of Finance* 28(3), 805-830.

## Contributions and reproducibility

Claude wrote the pre-registration and the review; Claude and Codex ran independent studies; Fable
reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_carry1.py
uv run --locked python research/signals/TSM-1/claude/study.py
uv run --locked python research/signals/TSM-1/codex/study.py
```

</div>
