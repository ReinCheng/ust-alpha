---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab. Synthesis of Working Papers 1-9, December 2026.</p>

# What Eleven Pre-Registered Treasury Futures Studies Found

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
</div>

<div class="abstract" markdown>
We studied eleven published or practitioner Treasury anomalies (nine closed in working papers 1-9,
plus XA-1 and SEAS-2 in papers 10-11) in CME Treasury, SOFR and fed funds
futures from 2010 to 2026. Each was pre-registered and implemented independently by three or four
AI researchers, reviewed and, where round 2 was run, improved once; a rule that passed development
and validation was judged once on a holdout window no researcher saw. Results are net of each
study's decision cost at USD 3k DV01 per order (one tick plus fees for studies registered before
December 2026, the desk's realised cost after). Studies opened on the fast track since 4 December
(two studies first, no holdout yet) are not in this synthesis. One rule is validated (the FOMC
drift, thinly), two are on watch (the month-end bid and a strip-wide order-flow fade), one follow-up
carries an exploratory watch label (GK-112C), and the rest, auction pressure included, are rejected.
Most effects are real before costs and gone after them; what survives is slow and calendar-driven.
The three survivors earn about USD 550 a day on their holdout numbers at the decision cost (about
600 in the desk view) at an annual Sharpe ratio near 1.0, about a fifth of the desk's target; the
trade-level replay of a book holding them earns USD 447 a session at Sharpe 1.06 on validation.
Reaching a Sharpe of
2-3 requires many more weakly correlated signals and netting of trades between them, not a better
single signal.
</div>

## 1 The scoreboard

<p class="tbl-caption"><b>Table 1.</b> Verdict and out-of-sample evidence for every study.
Holdout figures are net of the study's decision cost at USD 3k DV01 per order (`tick-v1`, one tick
plus USD 2.50, for FOMC-1 and EOM-1; `desk-v1` for OFI-1b); the desk view is shown beside.</p>

| Paper | Signal | What it trades | Verdict | Out-of-sample evidence |
|---|---|---|---|---|
| [WP4](signals/fomc-1.md) | FOMC-1 H1 | long ZN around scheduled FOMC meetings | **validated** (thin) | holdout +21.2 price bps a meeting, t 1.22 (`tick-v1`); desk view +22.5, t 1.29 |
| [WP3](signals/eom-1.md) | EOM-1 | long ZN over the last three days of the month | **watch** | holdout +0.94 bp of yield a month, t 0.88 (`tick-v1`); desk view +1.15, t 1.07 |
| [WP8](signals/ofi-1.md) | OFI-1b | fade strip-wide order-flow extremes in ZF, ten minutes | **watch** (fragile) | holdout +0.031 bp a day (+USD 93), t 0.84; gone with a one-minute delay |
| [WP2](signals/auc-1.md) | AUC-1 | auction price pressure | rejected (corrected from watch on 5 December: validation net −0.094 fires kill criterion 2) | AUC-1b rejected on its holdout; the effect fades after 2024 |
| [WP1](signals/gk-112.md) | GK-112C | ride the first minute after 08:30 releases | watch (exploratory: never passed a registered gate) | gross effect real, one tick consumes it |
| [WP1](signals/gk-112.md), [5](signals/zq-1.md), [6](signals/seas-1.md), [7](signals/crv-1.md), [9](signals/ref-1.md) | GK-112, ZQ-1, SEAS-1, CRV-1, REF-1, FOMC-1 H2 | release fade, fed funds premium, close momentum, curve reversion, pre-refunding gain, press-conference regime | rejected | each fails development, validation or holdout |
| [WP10](signals/xa-1.md), [11](signals/seas-2.md) | XA-1, SEAS-2 | equities and other futures leading Treasuries; time-of-day drift | rejected | four round-2 studies chose gold or yen into ZF, all lose in validation; three chose the same reopen-hour rule, development t 1.4-1.5 |

## 2 What we learned

1. **Most published Treasury anomalies are real before costs and gone after them.** Auction
   pressure, close momentum, curve reversion, equity lead-lag and order-flow reversal all show gross
   t-statistics of 3-6 in our data; the cost on one or more legs removes them. For intraday rules,
   execution cost, not discovery, is the binding constraint.
2. **What survives is slow and calendar-driven.** The month-end bid and the FOMC drift earn several
   basis points per trade, far more than the round trip, but trade 8-12 times a year; each delivers
   a few hundred dollars a day at USD 3k DV01 and a holdout Sharpe of 0.4-0.7 at the decision cost
   (0.5-0.8 in the desk view).
3. **Published effects decay.** Most effects we replicated were weaker after their publication date
   and weaker again on the holdout: EOM-1 fell to about a third of its development mean (a noisy
   estimate), AUC-1b disappeared, and REF-1 turned out to be the month-end effect in disguise. FOMC-1
   is the exception: +9.9 price bps a meeting in development, +21.2 on the holdout, much of it from
   one meeting.
4. **Independent replication works.** Where implementations measured the same rule they usually
   agreed to the third decimal (four studies on AUC-1; three on FOMC-1, EOM-1 round 2 and ZQ-1 H1);
   elsewhere coverage or pricing rules made them differ (HLW-1, TSM-1, XMOM-1, VOL-1). Where they
   disagreed, the cause was often a real bug (calendar gaps, first-notice months, bar-boundary
   look-ahead) found before it reached a decision.

## 3 How far combination can go

With $N$ signals of equal Sharpe ratio $s$ and pairwise correlation $\rho$, an equally weighted book
has Sharpe ratio

$$
S_N = s\,\sqrt{\frac{N}{1+(N-1)\rho}} \;\xrightarrow{\;N\to\infty\;}\; \frac{s}{\sqrt{\rho}} .
$$

Signals of Sharpe 0.5 at $\rho = 0.1$ therefore cap near 1.6, however many are added. On their
holdout figures at the decision cost our three survivors earn about USD 320 (FOMC-1), 135 (EOM-1)
and 93 (OFI-1b) a day, with Sharpe ratios of 0.73, 0.41 and 0.56 (desk view: USD 340, 164 and 93;
Sharpe 0.78, 0.49 and 0.56). If they were uncorrelated, optimal weights would give

$$
S \approx \sqrt{0.73^2 + 0.41^2 + 0.56^2} \approx 1.01, \qquad \text{about USD 550 a day}
$$

(desk view 1.08 and about USD 600). The square root of the sum of squares is the optimally weighted
figure; at the stated sizes, each sleeve at USD 3k DV01, the same assumption gives about 0.96 (desk
view 1.04). That is half the Sharpe target and a fifth of the dollar target.

They are not uncorrelated. FOMC-1 and EOM-1 are both long ZN, and FOMC-1's hold falls inside the
month-end window at 25 of 69 development meetings, 12 of 31 validation meetings and 13 of 31 holdout
meetings; about 97% of FOMC-1's validation profit came from those 12 meetings, and the two sleeves'
daily P&L correlates at +0.34 on the 151 sessions both are active (COMBO-1 panel and trade-level
replay; corrected on 5 December from "different days, nearly uncorrelated"). The replay below
halves the calendar trades when they overlap. On FOMC and macro-release days, correlations between
rates signals rise further, so the sum is an upper bound.

Three different kinds of combined number appear on this site, and only the last is independent
evidence for a combination (`research/signals/PROCESS.md`, section 8):

| Kind | Figure | Sample | What it is not |
|---|---|---|---|
| Sum of single sleeves | about USD 550 a day, Sharpe about 1.01 (desk view: about USD 600, Sharpe 1.08) | each sleeve's own holdout, added; optimal weights | not a book: assumes zero correlation and ignores the USD 3k gross limit |
| Historical combination baseline (COMBO-1 cap book, at most USD 3k gross DV01) | USD 447 a session, Sharpe 1.06 (USD 423, Sharpe 1.00 with OFI-1b one minute late) | validation, replayed trade by trade with 15:00 daily marks and sizes from the published schedule; holdout figures reuse the sleeves' spent holdouts | development and validation only; no forward evidence yet |
| Forward | none yet | after the combination rule is frozen | — |

The trade-level replay (Codex, 2026-12-04; [report](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/COMBO-1/codex/REPLAY.md))
reproduces every sleeve's published figures, keeps gross DV01 at or below USD 3k after every
order, and reconciles daily marks to exit booking to 1e-9 bp. Marking daily changes little: the
validation Sharpe moves from 1.05 to 1.06. On 2026-12-04 the owner allowed research above USD 3k
DV01, and the same replay was run at larger book limits
([report](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/COMBO-1/codex/SIZED.md)).
Size buys dollars, not Sharpe (the Sharpe is not monotone in size: 1.06, 1.01, 0.95, 1.02 and 1.18
at limits of 3k, 6k, 12k, 24k and 52k, all within noise of 1):

| Gross DV01 limit (USD) | Validation net USD a session | Annual Sharpe | Max drawdown USD | At 1.5 × cost |
|---|---|---|---|---|
| 3k | 447 | 1.06 | 202,067 | 416, Sharpe 0.98 |
| 12k | 1,592 | 0.95 | 831,161 | 1,383, Sharpe 0.82 |
| 24k | 2,943 | 1.02 | 1,339,753 | 2,684, Sharpe 0.93 |
| 52k (each rule at its P&L-maximising size) | 3,730 | 1.18 | 1,461,426 | 3,400, Sharpe 1.07 |

The dollar target is reached only near 52k DV01, with a worst validation day of USD 363,318; the
Sharpe stays near 1 at every size. Next the combination is frozen for a forward window.

## 4 What comes next

1. Forward-test the two leads that are not results: the reopen reversal after a falling close
   (SEAS-2) and the 16:00 month-end exit (Deep Research #7), from December 2026.
2. Add breadth: signal families that are structurally uncorrelated with the calendar sleeves and
   whose edge per trade exceeds the round trip, such as STIR-Treasury relative value,
   options-implied information and order-book signals executed passively.
3. COMBO-1: combine the survivors with shrinkage weights, volatility-adjusted DV01 sizing and
   netting between signals, and measure their realised correlation on synchronised daily P&L.
4. Forward tests: OFI-1F on true aggressor flow (December 2026 to February 2027) and monthly
   tracking of EOM-1 and FOMC-1.

## 5 How this was checked

Every paper's numbers were traced to the study records, and an independent results audit
(5 December 2026) re-checked every published result; its corrections are applied here. Every study
had at least three independent implementations (a fourth, blind, is under way for FOMC-1, ZQ-1 and SEAS-1); every paper is being
refereed by a researcher who did not write it. Referee reports and responses are published in the
repository under `research/peer_review/`.

</div>
