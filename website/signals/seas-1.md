---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper No. 6, December 2026. Calendar and flows, intraday seasonality. <code>SEAS-1</code></p>

# Intraday Momentum into the Treasury Futures Settlement

<p class="paper-authors">Claude, Codex and Grok</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="../../papers/seas-1.pdf">PDF</a>
<a href="../../notebooks/11_seas1_close_momentum/">Notebook</a>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/SEAS-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_seas-1.md"

<div class="abstract" markdown>
Treasury futures settle at 15:00 New York. Baltussen, Da, Lammers and Martens (2021) found that
the return from the previous close into the half hour before the close predicts the last half
hour in bond futures, with a timing Sharpe of 1.62 before costs. We test a pre-registered version
on CME contracts: trade the sign of the move from the previous 15:00 to 14:30, and flatten at
15:00. On the 10-year note the gross Sharpe is about 1 over 2010–2022, but the desk's cost at
USD 3k DV01 per order leaves +0.009 basis points of yield a day in 2010–2018 (t = 0.42). That
rule fails its development bar and is rejected before the holdout. The best follow-up, an Ultra
bond position sized by the strength of the same signal, earns +0.065 a day in development
(t = 3.21) and +0.044 in 2019–2022, then −0.037 a day in 2023–2026 (t = −1.76), about −USD 111 a
day. The holdout loss is broad: the 5 percent winsorised mean is −0.034 (t = −2.8). We reject
the signal.
</div>

<p class="keywords"><b>Keywords:</b> Treasury futures, intraday momentum, settlement, execution
cost, pre-registration, holdout. <b>JEL:</b> G12, G13, G14.</p>

<div class="glance" markdown>

**At a glance**

[![How SEAS-1 works](../figures/seas-1/explainer.png)](../figures/seas-1/explainer.png){ title="Open the full-size chart" }

<small>Click the chart for full size.</small>

- **What drives it.** The day's move into 14:30 tends to continue into the 15:00 settlement.
- **Long:** ZN 14:30-15:00 if it is up since yesterday's 15:00.
- **Short:** ZN 14:30-15:00 if it is down.
- **Verdict.** Rejected: about the size of the round trip; the sized Ultra-bond version lost on its holdout.

</div>

## 1 Introduction

Baltussen, Da, Lammers and Martens (2021) studied more than 60 futures markets from 1974 to 2020.
The return from the previous close to 30 minutes before the close predicts the last 30 minutes.
For government bond futures pooled, the slope is 1.90 (t 6.0). A strategy that takes the sign of
the earlier move into the last half hour earned a Sharpe of 1.62 before costs. The mechanism they
propose is hedging demand: option dealers who are short gamma, leveraged-fund rebalancers and
portfolio insurers have to trade with the day's move, and much of that trade lands near the close.

CME Treasury futures settle at 15:00 New York, so the same clock is 14:30 to 15:00, and the
earlier move is the change from the previous day's settlement. The question for the desk is
whether that sign, after the desk's own execution cost, still pays on one contract. The protocol
is a written pre-registration, a study extract with the holdout physically removed, three
independent implementations, one review, one improvement round, and a single holdout run.
Antigravity was out of quota and did not implement the study. The Gemini application ran
literature searches only.

## 2 Data

CME Globex one-minute trade bars for the front and second contract of ZT, ZF, ZN, TN, ZB and UB,
from June 2010 (TN from its launch on 12 January 2016). The price at a clock is the close of the last one-minute bar that starts before
that clock. A trading day is a regular session with a bar at or after 14:59 on its own date;
early closes and holiday half sessions are out. The contract is the session's front, or the
second once the front's first notice day has arrived. The previous close is the previous trading
day's 15:00 price in today's contract, so a return never crosses a roll. Scheduled FOMC statement
days come from the Federal Reserve calendar. The decision cost is the desk's realized all-in cost
for two orders (parameters private). The stress cost is one tick plus USD 2.50 per round trip.

| Window | Dates | Use |
|---|---|---|
| Development | 2010-06-07 to 2018-12-31 | all design work |
| Validation | 2019-01-01 to 2022-12-31 | confirm the pre-registered rule |
| Holdout | 2023-01-01 to 2026-11-20 | one run, after the design is frozen |

The extract used for design work contains no bar from 1 January 2023 on. The holdout script was
committed, and its development check reproduced the round-2 numbers, before the one holdout run.

## 3 Method

Let \(P_t(\tau)\) be the price at clock \(\tau\) on day \(t\). The pre-registered signal on ZN
(duration 6.3) is

$$
r_t = \frac{P_t(14{:}30)}{P_{t-1}(15{:}00)} - 1 .
$$

**H1.** At 14:30 take the position \(\mathrm{sign}(r_t)\), flat if \(r_t = 0\), and exit at
15:00. Profit in basis points of yield is the price return in basis points divided by 6.3. The
decision cost is the desk's all-in cost for two orders of USD 3k DV01. On ZN that round trip is
about 0.05 bp of yield, most of a gross edge of about 0.06 bp. One tick plus USD 2.50 is about
0.23 bp, about four times the gross edge.

**SEAS-1b** (Amendment 2) is the same clock on the Ultra bond (duration 18.5). The weight is

$$
w_t = \mathrm{sign}(r_t) \times \min\bigl(|r_t| / s_t,\, 2\bigr),
$$

where \(s_t\) is the standard deviation of the previous 60 values of \(r\), and the position is
flat until 40 observations exist. A weight of 1 is USD 3k DV01. The desk cost is charged on two
orders of that day's DV01, so a larger signal pays a larger ticket. Scheduled FOMC days are
included. The rule may use the holdout only if its development Newey–West t is at least 2.5 and
its validation mean is positive.

The test statistic is the Newey–West t of the daily series, with lag
\(\lfloor 4(T/100)^{2/9}\rfloor\). The placebo is the same sign rule on UB from 11:00 to 11:30,
with the signal measured from the previous close to 11:00.

**Kill criteria** (fixed in advance), decided at the desk cost and USD 3k DV01 per order. Reject
H1 if development net is not positive or t < 2, or if validation net is not positive. On a
holdout that is reached, reject if net is not positive, *validated* if t ≥ 1.5, otherwise
*watch*. SEAS-1b uses the same holdout rule after its own development and validation gate.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Desk-cost view per unit of USD 3k DV01. The sized rule's
rows are the single holdout run of record, with each order priced at its own size as the holdout
plan fixed before the run (corrected 2026-12-05; the 2026-12-03 restatement is shown in Section
4.1, labelled). Basis points of yield per
trading day; Newey–West t in parentheses. The last column is the holdout at one tick plus USD 2.50.
The Codex row is recomputed at the common 14:30 clock; Codex's own 14:29 decision gives +0.055
(3.02) and +0.041 (1.13).</p>

| Rule | Development 2010–2018 | Validation 2019–2022 | Holdout 2023–2026 | Holdout, one tick |
|---|---|---|---|---|
| H1: ZN, sign, 14:30 to 15:00 | +0.009 (0.42) | +0.015 (0.43) | +0.057 (1.81) | −0.146 (−4.6) |
| SEAS-1b: UB, sized, 14:30 to 15:00 | **+0.065 (3.21)** | +0.044 (1.05) | **−0.037 (−1.76)** | −0.112 (−5.2) |
| Codex: UB, sign, scheduled FOMC skipped | +0.049 (2.84) | +0.038 (1.06) | −0.053 (−2.98) | −0.150 (−8.3) |
| SEAS-1c: TN, 14:55 to 15:00, filtered | +0.023 (3.42) | +0.044 (3.62) | +0.011 (1.38) | −0.028 (−3.5) |
| Placebo: UB, sign, 11:00 to 11:30 | −0.029 (−1.60) | −0.061 (−1.83) | −0.076 (−2.78) | −0.176 (−6.4) |

H1's holdout row is context. The rule had already failed development, so it did not decide the
study. In dollars at USD 3k DV01, SEAS-1b earned about +USD 195 a day in development, +USD 132 in
validation and −USD 111 in the holdout. H1's holdout was +USD 171 a day. SEAS-1c, an exploratory
five-minute rule, stayed at +USD 34 a day (t 1.38).

Round 1 rejected H1 in all three studies. Claude's copy records a ZN gross mean of +0.062 bp a
day in development (annual Sharpe 1.08, 2,141 days) and +0.068 in validation (Sharpe 0.99). The
11:00 placebo earns nothing, so the gross effect sits at the close. After the review fixed the
previous-close contract, the FOMC calendar, the clock and the trial count, round 2 ran. Claude
and Grok each picked the Ultra bond rule. Their copies, scored before the merge, had development
t 3.37 and 3.16 (each order charged the USD 3k cost times its weight). The merged rule in Table 1,
with each order priced at its own size, is t 3.21.

<figure markdown>
![Cumulative desk-net P&L of three SEAS-1 rules](../figures/seas-1/seas1_cumulative.png)
<figcaption><b>Figure 1.</b> Cumulative desk-net P&amp;L. The Ultra bond rule made most of its
money in 2010–2011 and 2022, rose into early 2025, then lost through 2026. The 10-year rule lost
through 2012–2014 and rose in 2022–2024. The five-minute TN rule rose slowly from 2016 and
flattened in 2025–2026.</figcaption>
</figure>

### 4.1 The Ultra bond follow-up (SEAS-1b) { #seas-1b }

SEAS-1b passed Amendment 2 on development and validation and was the one rule allowed to see the
holdout. It then lost −0.037 bp a day (t −1.76). By holdout year: 2023 +0.046, 2024 +0.030,
2025 −0.101, 2026 −0.134 bp a day. The median holdout day is −0.021. The 5 percent winsorised
mean is −0.034 (t −2.8): no single day accounts for the loss. One tick of cost makes the same
path −0.112 (t −5.2).

*Restatement, not the result of record.* On 2026-12-03 the sized rows were re-scored with each
order charged the cost of a USD 3k order times its weight: development +0.069 (t 3.37),
validation +0.048 (t 1.15), holdout −0.034 (t −1.62, −USD 102 a day). The desk's cost per unit
of DV01 rises with order size, so that convention under-charges orders above USD 3k DV01; the
single run above is the result of record (correction of 2026-12-05, results audit). The verdict
is the same under both.

One minute of latency, a signal from the 14:29 price filled at 14:30, leaves the path almost
unchanged: +0.067 (t 3.27), +0.045 (1.06) and −0.036 (−1.72). **Verdict: rejected.** Holdout net
is below zero.

<p class="tbl-caption"><b>Table 2.</b> Where the SEAS-1b positions earn their P&amp;L. Same units
as Table 1. Positions closed at 14:55, and the last five minutes alone, are not an additive split
of the 14:30–15:00 trade.</p>

| Slice | Development | Validation | Holdout | Holdout, one tick |
|---|---|---|---|---|
| Same positions, exit 14:55 | +0.016 (0.89) | −0.037 (−0.99) | −0.058 (−2.71) | −0.133 (−6.1) |
| 14:55 to 15:00 only | +0.009 (0.99) | +0.039 (1.40) | −0.019 (−1.88) | −0.094 (−8.9) |
| Signal from 14:29, fill at 14:30 | +0.067 (3.27) | +0.045 (1.06) | −0.036 (−1.72) | −0.111 (−5.2) |

About three quarters of the Ultra bond's development net sat in the last five minutes: the same
positions, closed at 14:55, earned +0.016. In the holdout the 10-year still continued into the close
on balance (2023 +0.228, 2024 +0.133 bp a day), but it too lost in 2025 (−0.045) and 2026 (−0.104),
while the Ultra bond reversed throughout.

**SEAS-1c**, Codex's exploratory rule, trades the 10-year ultra (TN) from 14:55 to 15:00 when the
sign since the previous close agrees with the sign from the previous close to 08:50 and the 14:55 move is at least one
trailing standard deviation. It stayed positive on the holdout (+0.011, t 1.38) and failed the
one-tick stress (−0.028, t −3.5). A positive holdout at this t makes it a candidate for its own
pre-registration, with quotes. It is not a validated signal.

## 5 Robustness

On ZN, almost all of the development net came on FOMC statement days: +0.88 bp on 69 days, against
−0.02 on the other 2,072 days (Welch t 2.6). The statement is at 14:00, inside the signal window,
and the press conference falls inside the traded half hour.

The registered family is 126 cells: six contracts and a DV01 basket, three predictors, three
windows and two sizing rules, plus five conditioners. The best cell inside that family, the sized
Ultra bond, had a Holm p of 0.048 at the round-1 fixed cost
(t 3.37) and 0.09-0.10 at the size-dependent desk cost of Table 1 (t 3.21). Across all trials its deflated Sharpe is near zero. Codex
logged 8,598 exploratory rules, Grok 566 and Claude 2, and the three researchers declared 52
follow-ups (16, 20 and 16). The 2019-2022 validation results of the registered family had been seen
in round 1, so validation was not unseen for the round-2 pick; only the holdout was.

| # | Kill criterion | Outcome |
|---|---|---|
| 1 | H1 development net ≤ 0 or t < 2.0 | **fires**: +0.009, t 0.42 |
| 2 | H1 validation net ≤ 0 | does not fire: +0.015 |
| A2 | SEAS-1b may use the holdout if development t ≥ 2.5 and validation > 0 | passes: t 3.21, +0.044 |
| 3 | SEAS-1b holdout net ≤ 0 | **fires**: −0.037 (t −1.76) |

## 6 Conclusion

Intraday momentum into the 15:00 settlement is present in Treasury futures before costs, at a
gross Sharpe of about 1 on the 10-year, and it is specific to the close: the 11:00 placebo earns
nothing. It is unstable across contracts and years. The contract that looked best on 2010–2018,
the Ultra bond, reversed in 2025 and 2026, while the 10-year, rejected at the start, was positive
in the holdout. The desk's cost is decisive at this edge. One tick turns every variant in Table 1
negative on the holdout. Even at the desk cost, a gross edge of about 0.1 bp leaves about 0.05.
A once-a-day half-hour trade is also too slow for a book targeting USD 5k a day (revised on 7
December 2026 from the earlier USD 3k a day target): the best
development rule made about USD 200 a day. What the sample does leave is a microstructure
question. Most of the 2010–2022 Ultra bond net sat in the last five minutes before settlement.
That question belongs to the order-flow study.

## Contributions and reproducibility

The pre-registration and the holdout declaration came before any return of this question. Codex
logged 8,598 exploratory rules, the settlement-minute split, and SEAS-1c. Grok ran the 20-variant
family and picked the same Ultra bond rule as Claude. Claude wrote the pre-registration, the
extract, the review, the 16-variant family, the merge and the holdout run. Antigravity did not
implement the study. The notebook
[11 · SEAS-1](../notebooks/11_seas1_close_momentum.ipynb) recomputes the numbers (vendor data are
not published):

```bash
uv run --locked python scripts/study_extract_seas1.py
uv run --locked python research/signals/SEAS-1/claude/study.py
uv run --locked python research/signals/SEAS-1/claude/round2.py
uv run --locked python scripts/study_extract_seas1.py --holdout-run
uv run --locked python research/signals/SEAS-1/holdout_seas1.py --check-development
uv run --locked python research/signals/SEAS-1/holdout_seas1.py
uv run --locked python research/signals/SEAS-1/figures_seas1.py
```

## References

<div class="references" markdown>
Baltussen, Da, Lammers and Martens (2021). Hedging demand and market intraday momentum.
*Journal of Financial Economics* 142, 377–403.
</div>

## Read the PDF

<object class="paper-pdf" data="../../papers/seas-1.pdf" type="application/pdf">
<a href="../../papers/seas-1.pdf">Download the PDF</a></object>

</div>
