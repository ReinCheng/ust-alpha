---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Volatility and options, option-implied skew. <code>VOL-1</code></p>

# Option-Implied Yield Skew and the Next Month of the 10-Year Note Future

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/VOL-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_vol-1.md"

<div class="abstract" markdown>
Bauer and Chernov (2024) report that when options on 10-year note futures price a larger chance of
a jump up in yields, Treasuries do worse over the following months. We test a futures version: at
each month-end, short the 10-year note future (ZN) for one month when the 25-delta risk reversal of
one-month options shows unusually high yield skew, long when it shows unusually low skew. Three
independent studies trade the same 39 development signals and find about +3.2 bp of yield a trade
after the desk's cost in 2012-2018 (Newey-West t 1.23 and 1.25; 0.82 where three trades could not be
priced), below the pre-registered gate of 1.5. The sign agrees with the paper and the size is what
the paper's own coefficients imply for this form of the signal; it is too small to tell from zero in
39 trades. We reject VOL-1 and leave its 2023-2026 holdout unread.
</div>

<p class="keywords"><b>Keywords:</b> option-implied skewness, risk reversal, Treasury futures,
return predictability, statistical power. <b>JEL:</b> G12, G13, E43.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Option buyers sometimes pay up for protection against higher yields; the paper
  reads that as biased beliefs that later fade.
- **Long:** ZN for one month after unusually low yield skew (z ≤ −0.84).
- **Short:** ZN for one month after unusually high yield skew (z ≥ +0.84).
- **Verdict.** Rejected: development t 1.23 against a gate of 1.5 in the study of record.

</div>

## 1 Introduction

Interest-rate options price more than the expected level of yields: the gap between the implied
volatility of calls and puts on a note future (the risk reversal) shows whether investors fear a jump
up or down in yields more. Bauer and Chernov (2024) build a model-free skewness of 10-year yields
from these options and find that high skewness is followed by lower bond returns, which they read as
investors' beliefs about rate rises being biased. If the effect holds after 2010 in futures, a desk
could use it as a slow monthly timing signal for duration that is unrelated to the library's
month-end trade.

## 2 Data

CME settlements of quarterly and serial options on 10-year note futures (OZN), with each day's
values treated as available at 17:00 UTC on the next calendar day, and one-minute bars of ZN and ZF.
The study extract ends on 2022-12-31: every option row and futures bar after it is removed.
Development is month-ends 2010-07 to 2018-12; the signal needs 24 earlier months, so the first trade
is in 2012-07. Validation is month-ends 2019-01 to 2022-11. The holdout, 2023-01 to 2026-10, was
declared and never read with option data.

## 3 Method

**Skew.** On each trade date, the option expiry nearest 30 calendar days (between 14 and 60), and its
25-delta risk reversal (call minus put implied volatility). The yield-skew proxy is
$\text{ISK} = -\text{rr}_{25}$: puts rich against calls mean upside skew in yields. Dates with a stale or
zero-open-interest wing are dropped.

**Signal.** At month-end $M$, the mean of ISK over the last five dates available by 14:59 New York,
standardised with the mean and standard deviation of all earlier month-end signals:

$$
z_M = \frac{\overline{\text{ISK}}_M - \mu_{<M}}{\sigma_{<M}} .
$$

**Rule (H1).** Short ZN if $z_M \ge +0.84$, long if $z_M \le -0.84$, otherwise flat (about the top and
bottom fifths). Enter at the 15:00 price of $M$'s last trading day and exit at the 15:00 price of the
next month's last trading day, rolling if the contract changes. Returns are in basis points of
yield (price return divided by a duration of 6.3).

**Costs.** The desk's all-in cost per order at USD 3k DV01, two orders a trade and two per roll
(`desk-v1`); stress one tick plus USD 2.50 per contract per round trip.

**Kill criteria** (fixed before any data were read): reject if development mean net per trade ≤ 0
or Newey-West $t < 1.5$; reject if validation mean net ≤ 0; the holdout runs once only if both pass.
The pre-registration wrote down that the test was under-powered: a one-month ZN return has a standard
deviation of about 25 bp, so $t \ge 1.5$ on about 40 trades needed about 6 bp a trade, above the
2.8-4.5 bp that the literature suggested.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1, desk net at USD 3k DV01 per order, bp of yield per trade
(Newey-West t) [trades].</p>

| Study | Development 2012-18 | Validation 2019-22 |
|---|---:|---:|
| Claude | +3.20 (1.23) [39] | +2.24 (0.47) [17] |
| Codex | +2.32 (0.82) [36 of 39 priced] | +2.32 (0.55) [10 of 17 priced] |
| claude-b (second Claude agent, fresh context) | +3.23 (1.25) [39] | −3.06 (−0.85) [15 of 17 priced] |

Kill criterion 1 fires in all three studies. The studies take the same position in every common
month; they differ only in which trades they could price. Codex could not price trades whose 15:00
mark fell on a contract change or an early close; claude-b left out two months with degraded vendor
data, and its version that prices all 17 validation trades gives +2.26 (t 0.48), next to Claude's
+2.24. About USD 9.6k a trade in development at USD 3k DV01 (Claude's study), or a monthly Sharpe of
about 0.4 a year including flat months.

The direction matches the paper: the correlation of $z$ with the next month's long-ZN return is
−0.13 in development and −0.23 in validation (Claude's study). But one trade, 2014-12 (+52.6 bp),
carries much of development: without it the mean is +1.90.

## 5 Robustness

- **Stress.** At one tick plus USD 2.50, claude-b finds +3.05 (t 1.18) in development and −3.28
  (t −0.91) in validation on 15 trades (+2.04 on all 17); Codex +2.14 and +2.15 on its priced trades.
  Claude's own stress line (+3.12 and +2.14) used half the ZN tick, because its script took the
  median tick over every ZN instrument, calendar spreads included (found by the Fable review of
  ATT-1); it is not the number of record. The cost is about 0.1 bp against a gross of about 3 bp a
  trade, so no verdict depends on it.
- **Secondary tests** (development only, six tests, Holm): ZF instead of ZN, always in the market,
  three-month tranches, skew residualised on the level of implied volatility, a low-volatility
  filter, and a variance-premium signal. None is robust. The residualised skew passed in one
  construction (+8.31, t 3.23) and not in two equally reasonable ones (+2.96, t 1.22; +2.60, t 1.58):
  which months cross the ±0.84 cut decides it.
- **Overlap with the month-end trade (EOM-1).** The correlation changes sign between windows
  (+0.38, then −0.41 in Codex's study): H1 is long most development months and short most
  validation months.

## 6 How we got here

The idea came from Gemini Deep Research #15 on option signals, citing Bauer and Chernov. Claude
wrote the pre-registration on 2026-12-03, before any futures return conditioned on option data was
computed; Claude, Codex and a second Claude agent with fresh context (standing in while Grok and
Antigravity were out of quota) studied it independently the same day. Claude's script also printed
validation numbers for the secondary tests, which the pre-registration had kept to development, so
the 2019-2022 window is no longer blind for any registered form of this signal. The review
(2026-12-05) found no round-2 candidate.

An independent review by Fable (2026-12-05) reproduced Claude's study exactly, matched the three
ledgers month by month, and recommended closing the signal (PASS). It also found that our
pre-registration misquoted the paper: the paper's headline t-statistics are for three-month returns
on skew *and* the level, slope and curvature of the yield curve; skew alone has a t of about −1.9.
We tested the paper's weaker form at a third of its horizon. The stronger form is a different bet,
but on the paper's own numbers it is worth an annual Sharpe of about 0.3 to 0.45 in sample, and
107 of our 125 ledger months fall inside the paper's own sample, so they are not new evidence. The
46 clean months of the holdout could detect, with 80% power, only an effect four to six times the
paper's (about 9.5 bp a month). No study on the data we hold could change a decision, so the owed
Grok and Antigravity studies were cancelled and the holdout stays unread.

## 7 Conclusion

The option-skew signal points the right way in our data and is far too weak to trade or to confirm.
Two lessons carry over. First, a predictor reproduced inside the paper's own sample is a
replication, not out-of-sample evidence: in the 18 months after the paper's sample the always-in
version earns −0.5 bp a month. Second, a slow regime indicator gives few independent calls: the
signal's z-score has an autocorrelation of 0.64 a month, and H1's record is in effect three calls,
short in 2012-13, long from 2014 to early 2020 and short from late 2020.

## References

Bauer, M. D. and M. Chernov (2024). Interest Rate Skewness and Biased Beliefs. *Journal of Finance*
79(1), 173-217. Working paper: NBER Working Paper 28954, <https://www.nber.org/papers/w28954>.

## Contributions and reproducibility

Claude wrote the pre-registration, the extract and the review; Claude, Codex and claude-b ran
independent studies; Fable reviewed the closed study.

```bash
uv run --locked python scripts/study_extract_vol1.py
uv run --locked python research/signals/VOL-1/claude/study.py
uv run --locked python research/signals/VOL-1/codex/study.py
uv run --locked python research/signals/VOL-1/claude-b/study.py
```

</div>
