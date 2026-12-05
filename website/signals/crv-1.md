---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 7, December 2026. Curve and relative value, curve and butterfly. <code>CRV-1</code></p>

# Intraday Mean Reversion in Treasury Curves and Butterflies

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/crv-1.pdf">PDF</a>
<a href="../../notebooks/12_crv1_curve_reversion/">Notebook</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/CRV-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_crv-1.md"

<div class="abstract" markdown>
When the two-year and ten-year Treasury futures move apart within an hour, the curve comes back
by about +0.045 basis points of yield a trade. A curve trade pays the desk's execution cost on
both legs, about 0.09 basis points at USD 3k DV01 per leg, about twice that gross. Four
independent studies of a pre-registered fade agree to the second decimal: sell the rich leg when
the 60-minute 2s10s move exceeds two trailing standard deviations, hold 60 minutes. Development,
2010–2018, loses about −0.07 basis points a day (t −2.5); validation, 2019–2022, loses about
−0.05. A 15-minute 5s10s30s butterfly has a gross development t of +20, and three legs of cost
turn it to t −42.7. A second round, at most twenty variants a researcher, produced no rule with
development t of at least 2.5 at this decision size. The holdout was not run. We reject the
signal.
</div>

<p class="keywords"><b>Keywords:</b> Treasury futures, curve, butterfly, mean reversion,
execution cost, pre-registration. <b>JEL:</b> G12, G13, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How CRV-1 works](../figures/crv-1/explainer.png)](../figures/crv-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** Large 60-minute moves in the 2s10s curve partly retrace over the next hour.
- **Long:** a flattener (long ZN, short ZT) after the curve steepens by 2 standard deviations.
- **Short:** a steepener after it flattens by 2 standard deviations.
- **Verdict.** Rejected: the retrace is real but half the cost of trading two legs.

</div>

## 1 Introduction

A large one-sided flow in one tenor, from a hedger, an auction, an index rebalance or a
convexity trade, can push a curve or a butterfly away from its recent level. Relative-value
traders then lean against the move, unless the move is news about the path of policy. The trade
is DV01-neutral, so it does not depend on the direction of yields, and it can fire more than
once a day. The prior evidence is thin. The pre-registration records no peer-reviewed study of
intraday reversion in Treasury futures curves. The question is whether the reversion is large
enough to pay the desk's cost on every leg.

Four implementations (Claude, Codex, Antigravity and Grok) studied one pre-registered rule.
Amendment 2 then allowed one follow-up, chosen from at most twenty declared variants, to use the
holdout if its development t reached 2.5 and its validation mean was positive. The round-1
aggregation states that no follow-up was eligible. The round-2 reports, filed after that note,
reach the same decision: at USD 3k DV01 per leg, no declared design passed the gate, and the
holdout was not read.

## 2 Data

The bars are the SEAS-1 extract: CME Globex one-minute trades in the front and second contract
of ZT, ZF, ZN, ZB and UB, and TN from 12 January 2016, from 7 June 2010 through 31 December
2022. Nothing from 2023 on is in the extract. A trading day is a regular session that trades to
15:00. The contract is the front, or the second from the front's first notice day. Calendars of
FOMC statements, 08:30 releases and Treasury auctions are known before the session. The decision
cost is the desk's all-in cost on every leg (parameters private). The stress is one tick plus
USD 2.50 per contract round trip, on every leg.

| Window | Dates | Use |
|---|---|---|
| Development | 2010-06-07 to 2018-12-31 | all design work |
| Validation | 2019-01-01 to 2022-12-31 | confirm the pre-registered rule |
| Holdout | 2023-01-01 to 2026-11-20 | one run, only if the earlier gates pass |

Claude counts 2,142 development days and 1,001 validation days. The holdout was not used.

## 3 Method

A leg's return in basis points of yield is its price return in basis points divided by a fixed
duration: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5. For the 2s10s curve the 60-minute
move, and its trailing z-score, are

$$
m_{60}(t) = r^{\mathrm{ZN}}_{60}(t) - r^{\mathrm{ZT}}_{60}(t), \qquad
z_{60}(t) = \frac{m_{60}(t)}{s_{20}(t)} .
$$

\(s_{20}(t)\) is the standard deviation of \(m_{60}\) at the decision clocks of the previous 20
trading days, with at least 10 days, and it does not use day t. Decision clocks are every minute
from 08:35 to 14:55 New York. On a scheduled FOMC statement day the clocks 13:59–14:30 are
closed to new entries. **H1** fires when \(|z_{60}| \ge 2\): the position is
\(-\mathrm{sign}(z_{60})\), entered at the next minute's open, held 60 minutes, one position at
a time. Each leg is USD 3k DV01. A positive \(m\) means the curve flattened (ZN outperformed
ZT); the fade then sells ZN and buys ZT.

Curves in the family are the DV01-neutral difference of two leg returns. Butterflies are
\(2 r_{\mathrm{belly}} - r_{\mathrm{short}} - r_{\mathrm{long}}\), with the belly at USD 6k
DV01 and each wing at USD 3k. The daily series sums a day's net trades and is zero when the rule
is flat. Statistics use that daily series. The Newey–West lag is
\(\lfloor 4(T/100)^{2/9}\rfloor\).

The placebo repeats H1 with the signal taken from a random earlier day, one to twenty sessions
back, at the same clock. The registered family is 7 structures (the curves 2s5s, 2s10s, 5s10s,
10s30s and 5s30s, with ZF–UB for 5s30s and ZN–ZB for 10s30s; the flies 2s5s10s and 5s10s30s)
× three lookbacks (15, 60, 180
minutes) × three holds (15 minutes, 60 minutes, to 15:00) × two thresholds (1.5 and 2.5) × fade
or follow, 252 cells.

**Kill criteria**, at the desk cost and USD 3k DV01 per leg. Reject if development daily net is
not positive or t < 2, or if validation daily net is not positive. On a holdout that is reached,
reject if daily net is not positive, *validated* if t ≥ 1.5, otherwise *watch*. Amendment 2
raises the follow-up's development bar to t ≥ 2.5, and requires a positive validation mean,
before that holdout can be run.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1, the 2s10s fade, at USD 3k DV01 per leg. Daily net
basis points of yield and Newey–West t. Gross is per trade, development / validation.</p>

| Researcher | Development 2010–2018 | Validation 2019–2022 | Gross per trade, dev / val |
|---|---|---|---|
| Claude | −0.071 (−2.58) | −0.054 (−1.09) | +0.042 / +0.051 |
| Codex | −0.072 (−2.57) | −0.056 (−1.13) | +0.045 / +0.050 |
| Antigravity | −0.068 (−2.46) | −0.055 (−1.11) | +0.045 / +0.051 |
| Grok | −0.075 (−2.66) | −0.053 (−1.09) | +0.043 / +0.052 |

The four studies agree to the second decimal. The published summary is about 1.5 trades a day,
about −USD 215 a day in development and −USD 165 in validation. Claude counts 1.47 and 1.37
trades a day, and −USD 213 and −USD 161. Round 2 left his H1 numbers unchanged (−0.071,
t −2.58; −0.054, t −1.09). The gross fade is positive in both
windows, about +0.045 bp a trade. Two legs cost about 0.09 bp, about twice the reversion.

<figure markdown>
![Gross versus net P&L of the 2s10s fade](../figures/crv-1/gemini/crv1_summary.png)
<figcaption><b>Figure 1.</b> Antigravity's study: cumulative P&amp;L of the pre-registered 2s10s fade
(H1) at USD 3k DV01 per leg. Gross P&amp;L rises for twelve years while net P&amp;L, after both legs'
cost, falls; the dashed line separates development from validation.</figcaption>
</figure>

### 4.1 The round-2 follow-up (CRV-1b) { #crv-1b }

Each researcher declared at most twenty variants on development only. The gate is a development
daily-net t of at least 2.5 and a positive validation mean, at the desk cost, with each leg at
its decision DV01. The round-1 review allowed smaller order sizes, so most round-2 variants (19 of Claude's 20, 19
of Grok's, all 20 of Antigravity's) were sized below the decision size; their
results stay private and only USD 3k results are shown here. None of Claude's twenty fades reaches
that t (its one USD 3k variant: development t −0.66, validation t −0.98). All four researchers had
seen the 2019-2022 validation results in round 1, so validation was not unseen for any round-2
pick. The holdout stays unread.

Antigravity's selected book was scored at a non-decision order size. Those figures stay private.
An independent re-implementation matches the signals, the trade times and the decision-size
daily P&amp;L with a maximum absolute difference of 0.0 bp. At USD 3k DV01 per wing, and USD 6k
on a fly belly, the book fails the gate.

<p class="tbl-caption"><b>Table 2.</b> Round-2 designs at the decision size, USD 3k DV01 per leg
(USD 6k on a fly belly). Daily net basis points of yield. None passed Amendment 2. Grok's row is
its only variant at the decision size, not its development pick (which was sized below it).</p>

| Design | Window | Daily net (t) | Sharpe | USD a day | Trades |
|---|---|---:|---:|---:|---:|
| Codex: 5s30s, \|z\| ≥ 3.5, 15-minute confirm, exit 15:00 | Development | +0.0110 (+1.61) | +0.52 | +33.13 | 56 |
| Codex, same rule | Validation | +0.0147 (+0.88) | +0.41 | +44.07 | 40 |
| Grok: 2s5s10s, L 180, \|z\| ≥ 2.5, exit 15:00 | Development | +0.0124 (+1.12) | +0.39 | +37 | 324 |
| Grok, same rule | Validation | −0.0221 (−1.30) | −0.63 | −66 | 162 |
| Audit of the three-structure book | Development | +0.0345 (+2.15) | +0.80 | +103 | 505 |
| Audit, same book | Validation | +0.0015 (+0.03) | +0.02 | +5 | 244 |

Codex's rule misses the t bar (1.61 against 2.50). Its validation mean is positive. One tick
plus USD 2.50 leaves that rule positive and small: +0.0046 bp a day in development (t +0.69)
and +0.0058 in validation (t +0.35). The validation path depends on a few days. The best
validation day, 10 March 2020, is about 63 percent of cumulative validation P&amp;L, and the
top five validation days are 67.3 percent of positive-day P&amp;L.

The audited book has development t +2.15, short of 2.50, and +1.84 if the entry is delayed one
minute. Validation is +0.0015 bp a day (t +0.03, about +USD 5), negative in three of the four
validation years, and negative before costs in 2021 (gross −0.028 bp a day) and 2022 (gross
−0.084). One tick of stress is −0.0909 bp a day in development (t −5.31) and −0.1128 in
validation (t −2.30). The book had already been chosen from 3,106 round-1 exploratory trials
and had been seen on the validation window before round 2 was declared. Its deflated Sharpe
across the full search is zero. **Verdict: rejected.** No CRV-1b design may use the holdout.

## 5 Robustness

The reversion is in the gross numbers, and the cost removes it (Table 3). A placebo that
borrows another day's signal earns about nothing gross: −0.012 and +0.015 bp a trade against
H1's +0.043 and +0.052, neither significant. Entering one minute later keeps the gross sign in
both windows. At one tick plus USD 2.50 per leg H1 loses about 1 bp a day. In every structure,
fading beats following.

<p class="tbl-caption"><b>Table 3.</b> H1 robustness at USD 3k DV01 per leg. Daily basis points
of yield and Newey–West t. The placebo trades about 4 times a day, H1 about 1.5.</p>

| Row | Study | Development 2010–2018 | Validation 2019–2022 |
|---|---|---|---|
| H1 gross | Grok | +0.069 (+2.47) | +0.073 (+1.52) |
| H1 at the stress (one tick + USD 2.50 per leg) | Grok | −0.986 (−25.4) | −0.593 (−10.0) |
| Entry one minute later, gross | Codex | +0.045 (+1.68) | +0.074 (+1.56) |
| Entry one minute later, desk cost | Codex | −0.098 (−3.64) | −0.053 (−1.09) |
| Placebo (random earlier day's signal), gross | Grok | −0.050 (−1.21) | +0.063 (+0.93) |
 Claude's 252-cell
family has two cells positive in both windows, both small: a 5s30s follow at +0.014 / +0.049 bp
a day (t 0.35 / 0.66), and a slow 5s30s fade at +0.005 / +0.000. The best development t in that
family is 1.70, and that cell is −0.095 a day in validation (t −1.74). Holm p is 1.0 and the
deflated Sharpe is 0.

Butterflies revert hardest before costs. The 5s10s30s fly over 15 minutes has a gross
development t of +20. About 60 percent of that t survives a one-minute delay of the entry, so
the rest is consistent with bid-ask bounce. Three legs of cost turn the same cell to t −42.7.
The loss is largest on FOMC days and on 08:30 release days, when the curve moves for a reason,
but no conditioner contrast is statistically significant (|t| ≤ 1.24 in every study).

The searches are large and the correction is decisive. Codex logged 4,847 exploratory trials in
round 1 (5,135 development hypotheses over both rounds), Antigravity 3,385, Grok 337 and Claude
281, plus 80 declared round-2 variants.
The best of them, a TN–UB fade on release mornings, has Sharpe 1.49 in development and −0.96 in
validation. Grok declared 64 variants in round 1. Antigravity's curvature portfolios were
profitable in 2010–2015 and in 2020, and broke in the 2021–2022 hiking cycle. Over each
full search the best cell has Holm p 1.0 and deflated Sharpe 0; within the 20-variant round-2 sets
the best are less extreme (Grok's pick Holm p 0.65, deflated Sharpe 0.41; Codex's 0.35), and none
passes the gate.

| # | Kill criterion | Outcome |
|---|---|---|
| 1 | Development daily net ≤ 0 or t < 2.0 | **fires**: about −0.07, t −2.5 (all four studies) |
| 2 | Validation daily net ≤ 0 | **fires**: about −0.05 |
| A2 | A follow-up needs development t ≥ 2.5 and validation mean > 0 | **fires**: no design passes |
| 3 | Holdout | not run; stays clean |

## 6 Conclusion

Intraday curve and butterfly dislocations in Treasury futures do revert, by a few hundredths of
a basis point a trade. Traded leg by leg with aggressive orders, the desk's cost on two legs is
about twice the 2s10s edge, and the cost on three legs overwhelms the butterfly. The second
round, scored at the decision size, does not clear a development t of 2.5. The holdout remains
clean. The remaining lead is execution: the package would have to be one exchange spread order,
or a passive fill, and the desk's cost table does not yet price those orders. That is a lead for
execution design.

## Contributions and reproducibility

The pre-registration came before any curve or butterfly return on this extract. Claude wrote it
and the H1 study, and declared twenty round-2 fades that miss the gate. Codex ran 4,847
exploratory trials and a round-2 5s30s rule that misses the t bar. Antigravity decomposed the
butterfly into a one-minute bounce and a slower reversion, and declared the round-2 book that
the audit repriced at the decision size. Grok declared 64 round-1 variants and twenty round-2
variants; the fly run at USD 3k DV01 misses the gate. The notebook
[12 · CRV-1](../notebooks/12_crv1_curve_reversion.ipynb) recomputes the main numbers (vendor
data are not published):

```bash
uv run --locked python scripts/study_extract_seas1.py
uv run --locked python research/signals/CRV-1/claude/study.py
uv run --locked python research/signals/CRV-1/claude/round2.py
uv run --locked python research/signals/CRV-1/audit/audit.py
```

The second command is H1 and the 252-cell family, the third Claude's twenty round-2 fades, the
fourth the audit of the round-2 three-structure book at the decision size. Table 3 comes from the
Codex and Grok studies (`research/signals/CRV-1/codex/results.json`, keys
`h1.one_minute_later_entry`; `grok/results.json`, keys `h1.*.stress` and `h1.placebo`).

## References

<div class="references" markdown>
The pre-registration and the final aggregation cite no peer-reviewed study of intraday
reversion in Treasury futures curves. The rule was tested because it is uncorrelated with
outright duration and can fire several times a day.
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/crv-1.pdf" type="application/pdf">
<a href="../../papers/crv-1.pdf">Download the PDF</a></object>

</div>
