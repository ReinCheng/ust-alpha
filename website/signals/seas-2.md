---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 11, December 2026. Calendar and flows, intraday seasonality. <code>SEAS-2</code></p>

# Time-of-Day Drift in Treasury Futures Across the 23-Hour Session

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/seas-2.pdf">PDF</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/SEAS-2">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_seas-2.md"

<div class="abstract" markdown>
We test whether CME Treasury futures earn predictable returns at fixed clock hours of the 23-hour
Globex session. A pre-registered book that holds the 10-year future (ZN) in each hour whose
development mean is significant earns about zero after the desk's costs in 2010-2018 (−0.012 bp of
yield a day, t −0.23) and loses in 2019-2022 (−0.227, t −3.30); an overnight-reversal rule also loses
in validation. Of the selected hours only the 18:00 reopen clears the same-direction screen before costs in both windows, and at the desk cost it is flat (−0.009 bp a day in development, +0.039 in validation).
In a narrow second round, three independent researchers chose the same variant, long ZN from 18:00
to 19:00 only after the price fell during the previous session's 15:00-17:00 window, and all three find development t of 1.41-1.50,
below the pre-registered gate of 2.5. We reject SEAS-2 and record the reopen reversal as a lead for
a forward test only. The 2023-2026 holdout was spent once by a separate exploratory follow-up
(SEAS-2c, mined after validation), which failed it; later SEAS-2 rules can only be judged forward.
</div>

<p class="keywords"><b>Keywords:</b> intraday seasonality, Treasury futures, Globex reopen,
transaction costs, pre-registration. <b>JEL:</b> G12, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How SEAS-2 works](../figures/seas-2/explainer.png)](../figures/seas-2/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Some hours of the 23-hour session drift; among the selected hours only the 18:00 reopen clears the screen in both windows, and only before costs.
- **Long:** ZN 18:00-19:00 after the previous session sold off from 15:00 to 17:00 (a lead, not a result).
- **Short:** in the registered hour book, the hours whose development mean was negative.
- **Verdict.** Rejected; the reopen reversal is carried as a lead for a forward test.

</div>

## 1 Introduction

Treasury futures trade almost around the clock, and order flow differs by hour: Asian and European
hours, the 08:30 data releases, the US afternoon and the evening reopen. If some hours earn returns
of a predictable sign, a desk could hold duration only then. Our previous paper (SEAS-1, Working Paper
6) studied the last half hour before the 15:00 settlement; this one covers every hour.

## 2 Data

CME Globex one-minute bars of ZT, ZF, ZN, TN, ZB and UB in all hours, CME sessions from 18:00 the
previous evening to 17:00, the front contract or the second from the front's first notice day.
Sessions with at least 1,200 ZN bars and bars in the first and last hours. Development 2010-06 to
2018-12, validation 2019-01 to 2022-12; the 2023-2026 holdout was removed from the extract. Before
October 2011 the Globex session opened at 18:30.

## 3 Method

For hour $j$ of session $d$, the return in basis points of yield is

$$
r_{d,j} = \frac{10^4}{\text{dur}}\cdot\frac{P_{d}(\tau_{j+1}) - P_d(\tau_j)}{P_d(\tau_j)},
$$

with $P_d(\tau)$ the open of the first minute of the hour (else the last close before it). **H1**:
on development only, each hour with $|t_j| \ge 2$ is held every session in the sign of its development
mean, one round trip per hour. **H2**: position $-\operatorname{sign}$ of the move from the previous
session's 15:00 price to 08:19, held 08:20-15:00. Costs: the desk's all-in round trip at USD 3k DV01
per order; stress one tick plus USD 2.50. Kill criteria: reject H1 if no hour has $|t| \ge 2$ or the
book's development net ≤ 0, or if its validation net, or its net at the stress, is ≤ 0; H2 needs a
development $t \ge 2$ in place of the first condition. Amendment 1 allowed at most ten declared reopen-hour variants per researcher,
reaching the holdout only if development $t \ge 2.5$ and validation net > 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Round 1, desk cost at USD 3k DV01 per order unless marked
gross. Daily basis points of yield (Newey-West t). Codex, Antigravity and Grok reject both hypotheses
as well.</p>

| Rule (Claude's study) | Development 2010-18 | Validation 2019-22 |
|---|---:|---:|
| H1: ZN hour book chosen on development | −0.012 (−0.23) | −0.227 (−3.30) |
| H2: overnight reversal, 08:20-15:00 | +0.020 (0.22) | −0.178 (−1.33) |
| 18:00-19:00 long, gross | +0.045 (2.4) | +0.094 (3.24) |
| 18:00-19:00 long, desk cost | −0.009 (−0.48) | +0.039 (1.36) |

An independent audit reproduced every headline. It also found that Claude's H2 splices prices
across 31 ZN roll days and bridges the 2014-10-03 data gap; same-contract implementations reject H2
too, and a same-contract recomputation (Codex, `research/peer_review/recompute/`) gives +0.016 bp a
day in development (t 0.17) and −0.182 in validation (t −1.35), so the verdict is unchanged. Claude's H1 scores 1,606 of 1,926
eligible development sessions (sessions missing the first or last hour are dropped).

<p class="tbl-caption"><b>Table 2.</b> Round 2: each researcher's development pick among ten declared
reopen-hour variants, desk cost at USD 3k DV01 per order. Daily net basis points of yield (t).</p>

| Study | Pick | Development | Validation |
|---|---|---:|---:|
| Claude | ZN 18:00-19:00 long after a falling 15:00-17:00 close | +0.016 (1.41) | +0.078 (3.82) |
| Antigravity | same | +0.015 (1.41) | +0.077 (3.76) |
| Codex | same | +0.016 (1.50) | +0.078 (3.80) |

Grok's round 2 did not complete (its runs stopped before scoring and its usage balance then ran
out). The gate requires development t ≥ 2.5, so no design reaches the holdout. The three picks are
the same rule on the same data panel, so their agreement shows the result reproduces; it is not three
independent confirmations.

## 5 Robustness

Under one tick plus USD 2.50 the pick loses in development (−0.056 bp a day, t −5.0) and is slightly
negative in validation (−0.003, t −0.15); entering one minute later cuts the validation gain by more than half. The unconditional
reopen hour loses in development, and the same hour after a rising close loses in both windows
(t −2.4 and −2.0). The validation strength of the pick does not count as evidence: the condition was
chosen after round 1 had shown validation results.

### 5.1 SEAS-2c, the evening long in the Ultra bond { #seas-2c }

SEAS-2c is a separate exploratory follow-up, not a SEAS-2 round-2 rule: its contract, window and
sign were mined from the trial ledger after validation had been seen (labelled so on 2026-12-05,
results audit). The reconciled trial ledger of the peer review surfaced one more rule: long the Ultra bond (UB) from
the 18:00 reopen to midnight, every session. It earned +0.088 bp of yield a day at the desk cost in
development (t 3.50) and +0.119 in validation (t 1.70), with the one-tick stress positive in both;
it was chosen after validation had been seen, so it was fixed in Amendment 2 and sent to the unused
SEAS-2 holdout once. In 2023-2026 it lost −0.050 bp a day (t −1.08, about −USD 151 a day), and its
gross return was −0.003: the evening drift is gone. **SEAS-2c is rejected**, and the SEAS-2 family
holdout is spent: no later SEAS-2 rule, including a Grok round-2 pick, can use it, and any such rule
can only be judged on a forward window from 2027.

## 6 Conclusion

The registered fixed clock-hour book and the overnight-reversal rule in ZN do not survive the cost of
trading them; this does not rule out every fixed-clock trade in Treasury futures. The most robust
pattern, a partial reversal of late-session selling at the evening reopen, was found
independently by three researchers but rests on weak development evidence and on a validation window
already seen. SEAS-2 is rejected; its holdout was spent once, by the exploratory follow-up SEAS-2c,
which failed it. The reopen reversal is
carried as a lead for a new pre-registration tested forward from December 2026.

## Contributions and reproducibility

Claude wrote the pre-registration, extract, review and amendment; Codex, Grok and Antigravity ran
independent round-1 studies, Antigravity audited them, and Claude, Codex and Antigravity ran round 2.

```bash
uv run --locked python scripts/study_extract_seas2.py
uv run --locked python research/signals/SEAS-2/claude/study.py
uv run --locked python research/signals/SEAS-2/claude/round2.py
```

## Read the PDF

<object class="paper-pdf" data="../../papers/seas-2.pdf" type="application/pdf">
<a href="../../papers/seas-2.pdf">Download the PDF</a></object>

</div>
