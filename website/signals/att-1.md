---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Macro events, economic data releases. <code>ATT-1</code></p>

# Pre-Release Activity and the Days After an 08:30 Release

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ATT-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_att-1.md"

<div class="abstract" markdown>
A Federal Reserve working paper (Kroner 2025) argues that when many investors pay attention to a
macro release, yields overreact and then partly reverse over the following days, and that when few
pay attention the move continues. We test a futures version on payroll, CPI and PPI days in
2010-2023, measuring "attention" by how actively the 10-year note future (ZN) traded before 08:30.
Fading large first reactions after busy mornings earns +0.28 bp of yield a trade after the desk's
cost in development (t 0.21) and loses −2.72 bp in validation; following them after quiet mornings
loses in both windows. Each researcher's best of ten round-2 fades also loses in validation. An
independent review shows that morning trading volume is not the attention the paper measures (it
barely predicts the size of the reaction), and that even the paper's own estimate would be too small
to trade over several days. We reject ATT-1 and leave the 08:30 holdout unread.
</div>

<p class="keywords"><b>Keywords:</b> investor attention, macroeconomic announcements, overreaction,
Treasury futures. <b>JEL:</b> E44, G14.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Crowded attention might make the first reaction overshoot; scarce attention
  might make it too small.
- **H1 (fade):** after a busy morning and a large 08:30-08:35 move, hold ZN against the move from
  15:00 the next day to 15:00 four sessions later.
- **H2 (follow):** after a quiet morning and a large move, hold ZN with the move from 08:45 to T+5.
- **Verdict.** Rejected: neither holds; morning volume is not attention.

</div>

## 1 Introduction

Our earlier paper GK-112 found the first minutes after an 08:30 release too costly to trade. ATT-1
asks about days instead: a multi-day move of several basis points is large next to one round trip.
Kroner (FEDS 2025-022) reports that a CPI surprise moves yields more over the first two days when
attention is very high, and that the extra move fades within about eight trading days. Benamar,
Foucault and Vega (RFS 2021) find that attention amplifies the first 30 minutes after payrolls but
find no drift or reversal over 1 to 30 days.

## 2 Data

One-minute bars of the front Treasury futures, all hours, and the BLS release calendar. Events are
Employment Situation, CPI and PPI days (a day with several releases counts once), 482 release days
in all. Development 2010-06 to 2018-12, validation 2019-01 to 2023-12. The holdout, 2024-01 to
2025-07, is the 08:30 window declared for GK-112 and never run.

## 3 Method

**Attention.** $A$ = ZN front volume 06:00-08:25 on the release day divided by the median of the same
window over the previous 20 mornings without a BLS release. High if $A$ is at or above the expanding
70th percentile of earlier events, low if at or below the 30th.

**Reaction.** $S$ = the ZN move from the 08:29 close to the 08:35 open, in bp of yield. Large if
$|S|$ is at or above the expanding median of earlier events.

**Rules.** H1 (high attention, large $S$): position $-\operatorname{sign}(S)$ from 15:00 on the next
session (T+1) to 15:00 on T+5. H2 (low attention, large $S$): position $\operatorname{sign}(S)$ from
08:45 on T to 15:00 on T+5. A position never crosses a contract roll.

**Costs.** The desk's all-in cost per order at USD 3k DV01 (`desk-v1`), two orders a trade. Stress:
one tick plus USD 2.50 per contract per round trip.

**Kill criteria** (fixed before data were read, for H1 and H2 separately): reject if development mean
net per trade ≤ 0 or Newey-West $t < 1.5$; reject if validation mean net ≤ 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Per trade, bp of yield, desk net at USD 3k DV01 per order
(Newey-West t) [trades].</p>

| Rule | Claude | Codex |
|---|---:|---:|
| H1 fade, development | +0.66 (0.48) [42] | +0.28 (0.21) [43] |
| H1 fade, validation | −2.72 (−1.45) [29] | −2.72 (−1.45) [29] |
| H2 follow, development | −2.79 (−1.90) [35] | −2.65 (−1.80) [35] |
| H2 follow, validation | −0.96 (−0.45) [26] | −0.76 (−0.35) [25] |

Both hypotheses fail both kill criteria in both studies. The H1 development difference is one trade:
Claude's script left three early events out of the history used to define a "large" reaction;
Codex's reading follows the pre-registration, so +0.28 is the number of record. H1 lost −4.70 bp a
trade (t −1.84) in 2022-03 to 2023-12 (Claude), the inflation-era regime in which the paper's effect
should be strongest: large release-day moves kept going. None of the twelve registered secondary
tests survives Holm.

<p class="tbl-caption"><b>Table 2.</b> Round 2: each researcher's development pick among ten declared
fades of large reactions.</p>

| Study | Pick | Development | Validation |
|---|---|---:|---:|
| Claude | ZN, CPI days only | +1.80 (1.88) [36] | −0.16 (−0.08) [35] |
| Codex | ZN, low attention | +2.09 (2.18) [35] | −0.28 (−0.21) [25] |

Both pass development and both lose in validation, so neither reaches the holdout. Round 2 fades
large moves regardless of attention, a direction allowed only after round 1 had shown validation; we
now count it as a follow-up, not as part of the registered test.

## 5 Robustness

- **Stress.** Codex: H1 +0.11 and −2.90; H2 −2.82 and −0.95. Claude's stress column used half the
  ZN tick (its script took the median tick over every ZN instrument, calendar spreads included) and
  is not the number of record.
- **Instruments.** ZF and ZB give the same signs as ZN.
- **The paper's horizon.** Holding the H1 fade from T+2 to T+8, as the paper's eight-day reversal
  suggests, gives −0.77 (t −0.44) in development and −1.04 (t −0.38) in validation.

## 6 How we got here

The idea came from Gemini Deep Research #14 on attention. Claude wrote the pre-registration on
2026-12-03; Claude and Codex studied it independently and both rejected H1 and H2. The review allowed
one round of ten fades each; both picks failed validation. Grok and Antigravity studies were queued.

An independent review by Fable (2026-12-05) re-ran all four scripts exactly and recommended closing
the signal (PASS); the queued studies were cancelled. It found that the study did not test what the
paper claims. Kroner's attention is the share of Bloomberg news about a release over the five
trading days before it, a slow regime variable; ours was trading volume on the release morning. In
our data that ratio barely predicts the size of the reaction (rank correlation +0.12 in development,
−0.05 in validation) and did not rise on CPI mornings in 2022, when reactions were five times their
usual size. Even a perfect measure would not help: the paper's estimates leave about 1.5 bp of
10-year reversal at very high attention, against 8 to 14 bp of noise in a multi-day hold, about five
trades a year.

The review also found one post hoc pattern: large CPI-day reactions faded from T+2 to T+8 earned
+2.34 bp (t 3.07) in development and +4.41 (t 1.95) in validation. It was found among about 130
cells, a selection-adjusted p of 0.052, with no mechanism and too few clean trades to confirm. It is
recorded as a lead for a forward paper log only.

## 7 Conclusion

Neither fading busy-morning moves nor following quiet-morning moves pays over days in Treasury
futures. The lesson is to check that a proxy behaves like the quantity it stands for before testing
what it predicts: attention should at least enlarge the reaction, and morning volume did not.

## References

Benamar, H., T. Foucault and C. Vega (2021). Demand for Information, Uncertainty, and the Response of
U.S. Treasury Securities to News. *Review of Financial Studies* 34(7), 3403-3455.

Kroner, T. N. (2025). How Markets Process Macro News: The Importance of Investor Attention. Finance and
Economics Discussion Series 2025-022, Federal Reserve Board. <https://doi.org/10.17016/FEDS.2025.022>.

## Contributions and reproducibility

Claude wrote the pre-registration, the extract and the review; Claude and Codex ran independent
studies in both rounds; Fable reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_att1.py
uv run --locked python research/signals/ATT-1/claude/study.py
uv run --locked python research/signals/ATT-1/claude/round2.py
uv run --locked python research/signals/ATT-1/codex/study.py
uv run --locked python research/signals/ATT-1/codex/round2.py
```

</div>
