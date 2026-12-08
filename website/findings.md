---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab. Synthesis of the working papers and closed studies, updated 7 December 2026.</p>

# What Our Pre-Registered Treasury Futures Studies Found

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
</div>

<div class="abstract" markdown>
We studied published and practitioner rules in CME Treasury, SOFR, Eurodollar and fed funds
futures from 2010 to 2026. Studies that reached a holdout tested their frozen rules once on
unseen data. The 7 December results close the technical-analysis scans, the
short-rate trend and momentum rules, and both intraday forecasts. Some rules showed gross gains,
but the gains were too small, too concentrated, or failed to carry over to fresh data. The
original ZN month-end rule (EOM-1) is the only sleeve admitted to the book. FOMC-1 and OPS-1 passed
their individual study gates with thin evidence, and EQS-1 remains on watch. Many effects are real before costs and gone after
them; what survives is slow and calendar-driven, and each live calendar sleeve is a Sharpe of about
0.4-1.0 on pooled evidence. Reaching a Sharpe of 2-3 needs many more weakly correlated sleeves and
netting of trades between them, not a better single signal.
</div>

## 1 The scoreboard

<p class="tbl-caption"><b>Table 1.</b> Verdict and evidence. Net Treasury trading figures use each
study's decision cost at USD 3k DV01 per order.</p>

| Paper | Signal | What it trades | Verdict | Evidence |
|---|---|---|---|---|
| [WP4](signals/fomc-1.md) | FOMC-1 H1 | long ZN around scheduled FOMC meetings | **validated** (thin) | holdout +21.2 price bps a meeting, t 1.22 (`tick-v1`; desk view +22.5, t 1.29); over all 131 meetings +12.86, plain t 2.10, Newey-West t 1.75 |
| [WP3](signals/eom-1.md) | EOM-1 | long ZN over the last three days of the month | **watch** | holdout +0.94 bp of yield a month, t 0.88 (`tick-v1`; desk view +1.15, t 1.07); over all 196 months +14.0 price bps, t 4.0 |
| — | EQS-1 | after an equity fall, long the STIR contract a year or two out | **watch** (round 1) | +0.52 bp a book month in development (t 2.4), +0.65 in validation (t 1.4, one tranche); forward ledger from December 2026 |
| [OPS-1](signals/ops-1.md) | OPS-1 H1 | on Fed purchase days, the bought sector against its neighbour | **validated** (thin), use forward watch | The holdout averaged +0.139 bp of yield per pair across 127 pairs on 137 eligible Treasury buyback days (daily t 1.23). The mean turned slightly negative without the five best days. Development averaged +0.185 (t 3.6), validation +0.115 (t 1.7). The round-2 long-end rule R1 was rejected on buybacks (−0.058 bp per pair, t −0.48). |
| [EMR-1](signals/emr-1.md) | EMR-1 H1 | ZF after month-end rebalancing, signed by the month's equity return | **rejected** by its holdout (7 December) | The rule was selected using development and validation data. Across 44 month ends in the 2023-2026 holdout it averaged −0.597 bp of yield per trade (t −0.69). Long trades after an equity fall averaged −1.35 bp. |
| [INTRA-2](signals/intra-2.md) | INTRA-2 | one walk-forward forecast of ZN's next 15-30 minutes, two minutes after 08:30 releases, 13:00 auctions and FOMC statements | **rejected** by holdout A (7 December) | Across 536 events in 2019-2022 the information coefficient (IC) was 0.024 at 30 minutes (t 0.55) and 0.018 at 15 minutes (t 0.36). Holdout B stayed unread. |
| [INTRA-1](signals/intra-1.md) | INTRA-1 | one walk-forward forecast of ZN's next 15-30 minutes every five minutes of the day, from 70 causal inputs | **rejected** by holdout B (7 December) | At 30 minutes, holdout A (982 sessions in 2019-2022) had IC 0.0242 (t 2.84) and net −0.64 round trips per trade. Holdout B (951 sessions in 2023-2026) judged forecast accuracy alone and did not confirm it (IC 0.0069, t 0.78). |
| [FPUT-1](signals/fput-1.md) | FPUT-1 H1 | after an equity drawdown, long ZT for 60 sessions (the Fed put) | **rejected** on development (7 December) | The 12 development trades averaged +4.74 bp of yield per trade (t 0.85), close to the +4.43 bp from holding ZT without the equity filter. One trade carried validation. The holdout stayed unread. |
| [TREND-1](signals/trend-1.md) | TREND-1 | daily trend following across several lookbacks in ZN, also tested on TN and other maturities | **rejected** on development (7 December) | ZN averaged net +0.005 bp of yield per session in development (t 0.04) and +0.347 in validation (t 1.73). The rule lagged always-long ZN in development. The holdout stayed unread. |
| [EXEC-1](signals/exec-1.md) | EXEC-1 | immediate versus passive ZN execution in a public trade-tape replay | **validated** in the replay, research benchmark only | Using order-book imbalance to time entry reduced simulated execution costs in the confirmation window. The review flagged optimistic passive fills. |
| [WP8](signals/ofi-1.md) | OFI-1b | fade strip-wide order-flow extremes in ZF, ten minutes | **watch** recorded, use none (closed) | holdout +0.031 bp a day, t 0.84; gone with a one-minute delay; lost in the latest year; +0.006 bp a day (t 0.31) over everything after development |
| [WP1](signals/gk-112.md) | GK-112, GK-112C | fade, or ride, the first minute after 08:30 releases | rejected (GK-112C corrected from watch on 6 December) | the fade loses before costs; the ride never passed its gate and its gross edge is gone since 2020 outside 2022 |
| [WP2](signals/auc-1.md), [5](signals/zq-1.md), [6](signals/seas-1.md), [7](signals/crv-1.md), [9](signals/ref-1.md) | AUC-1, ZQ-1, SEAS-1, CRV-1, REF-1, FOMC-1 H2 | auction pressure, fed funds premium, close momentum, curve reversion, pre-refunding gain, press-conference regime | rejected | each fails development, validation or holdout |
| [WP10](signals/xa-1.md), [11](signals/seas-2.md) | XA-1, SEAS-2 | other futures leading Treasuries; time-of-day drift | rejected | XA-1's gross edge is ZN's own reversal, not a lead; SEAS-2's hours fail validation |
| [L0](research/screens.md) | Batches 1–14 and the separate GAM-1 screen | 14 initial cards, three TA waves, event and clock trades, intraday rules, two short-rate trend and momentum rules, and two reversal retests | stopped at L0 | No screen advanced. The technical scans found no surviving setting, the short-rate rules lacked power, and passive entry worsened both reversals. |
| — | ONI-1 and the fast-track studies | overnight flow reversal (rejected on its holdout); some thirty more | rejected or closed | listed on the Signals page and in `research/CONCLUSIONS.md` |

### Screens completed on 7 December

- **TA wave 1 (batch 7).** The textbook scan covered 82 rules and 2,560 settings across five
  contracts. No setting survived the multiple-testing correction in either implementation.
  [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_ta.md#results)
- **TA wave 2 (batch 8).** The scan covered 45 practitioner setups, or 90 settings per contract.
  No setting passed on any contract. [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_ta2.md#results)
- **Event trades (batch 9).** Both independent implementations found net losses on the
  post-auction trade (AUC-3) and the post-release continuation trade (REL-1).
  [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_evt.md#results)
- **TA wave 3 (batch 10).** The daily chart-image model (CHART-1) lost after costs. None of
  TAD-1's 148 registered daily and weekly settings survived the multiple-testing correction.
  TREND-1 was the accompanying daily trend study. [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_ta3.md#results)
- **Intraday rules (batch 11).** All six cards stopped. The chart model (CHART-2), listed-spread
  reversion (ICS-1), volume and gamma filters (VOLREV-1 and GAMMA-2), and the short-rate lead
  (STIRLEAD-1) lost after costs. The netted combination (AGG-1) averaged −0.878 bp of yield per
  day (t −9.72) in the development walk-forward replay. [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_intraday.md#results)
- **Clock trades (batch 12).** Four cards stopped, covering reopening gaps (GAP-1), pre-holiday
  drift (HOL-1), and curve trades after auctions and releases (AUCRV-1 and EVCRV-1). The amended
  release reversal averaged net +0.119 bp of yield per trade over 172 trades (t 1.30). An
  independent screen confirmed the result and the failure to pass. [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_b12_clocks.md#results)
- **Short-rate futures (batch 13).** On Eurodollar red packs, trend following (STRD-1) averaged
  net +4.42 rate bp per trade over 25 trades (t 0.59). Asymmetric one-month momentum (SIHV-1)
  averaged net +1.28 over 54 trades (t 0.55). Both failed on statistical strength and power.
  [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_b13_stir.md#results)
- **Execution retest (batch 14).** Passive entry worsened both reversals. R05-PAS averaged net
  −0.206 bp of yield per trade in validation and REV5-PAS averaged −0.131 in development.
  Immediate entry also left both negative. [Batch results](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_b14_passive.md#results)
- **Option open-interest gamma (GAM-1).** The gamma proxy failed to improve the ZN reversal.
  The high-gamma rule averaged net −0.086 bp of yield per trade over 380 development trades
  (t −1.51). [Screen result](https://github.com/ReinCheng/ust-alpha/blob/main/research/signals/L0/batch_2026-12-07_gam.md)

## 2 What we learned

1. **Many published Treasury anomalies are real before costs and gone after them.** Auction
   pressure, close momentum, curve reversion and order-flow reversal show gross t-statistics of 3-6
   in our data; the cost on one or more legs removes them. Two effects first listed here as real
   before costs were not: the "equity lead-lag" is ZN's own reversal (an equity-only rule earns
   nothing before costs), and the post-release ride was a 2010-2015 effect. For intraday rules,
   execution cost, not discovery, is the binding constraint.
2. **What survives is slow and calendar-driven.** The month-end bid and the FOMC drift earn several
   basis points per trade, far more than the round trip, but trade 8-12 times a year; each delivers
   a few hundred dollars a day at USD 3k DV01, and on pooled evidence a Sharpe of about 0.4-0.5
   (FOMC-1) and 0.4-1.0 (EOM-1).
3. **Effects decay, but a weak holdout is not proof of decay.** AUC-1b disappeared, the pre-refunding
   gain was there until 2018 and not after (it was not the month-end effect in disguise, as first
   written), and the overnight reversal (ONI-1) was absent on its holdout. EOM-1's holdout fell to
   about a third of its development mean, yet the gap between month-end days and other days was as
   wide as in development. FOMC-1's holdout was its best window: +21.2 price bps a meeting against
   +12.86 over all meetings.
4. **Independent replication works, and shared conventions are where errors hide.** Where
   implementations measured the same rule they usually agreed to the third decimal. The final review
   found errors that every implementation shared (a quarter-tick cost where the fed funds contract
   trades in half ticks, calendars built from bar counts, a diagnostic that dropped roll months);
   none changed a verdict.
5. **Forward tracking of a slow sleeve is not a test.** FOMC-1 needs about 120 meetings for t = 2;
   a year of EOM-1 months gives an expected t of 0.4-1.0. Each sleeve therefore carries a rule
   written in advance (EOM-1 is retired if its trailing 60-month mean net is at or below zero at a
   December review).

6. **Price-only intraday rules have no edge.** The owner's quiet-hour momentum rules lose before
   costs over 13,000 trades, and three technical-analysis waves (about 2,800 settings: trend,
   oscillators, volatility, session levels, candlesticks, chart patterns, daily trend) find only what
   chance gives, in two independent implementations ([fast screens](research/screens.md)). The desk
   round trip is about 0.06 bp of yield; intraday effects earn 0.00-0.05 bp a trade.
7. **Single weak predictors cannot pay the cost, and combining them did not either.** The all-day
   forecast ([INTRA-1](signals/intra-1.md)) found an IC of about 0.02 that never paid a round trip
   and fell to about 0.007 on its second holdout; the event-minute forecast
   ([INTRA-2](signals/intra-2.md)) failed its first.
8. **Faster or cheaper entry can only help if the edge is still there.** The quiet-hour momentum
   rules lost before costs. In the reversal retest, passive fills came as the market moved
   against the order. The CCI reversal also lost before costs in validation with both immediate
   and delayed crossing.

## 3 How far combination can go

With $N$ signals of equal Sharpe ratio $s$ and pairwise correlation $\rho$, an equally weighted book
has Sharpe ratio

$$
S_N = s\,\sqrt{\frac{N}{1+(N-1)\rho}} \;\xrightarrow{\;N\to\infty\;}\; \frac{s}{\sqrt{\rho}} .
$$

Signals of Sharpe 0.5 at $\rho = 0.1$ therefore cap near 1.6, however many are added. The COMBO-1
book was frozen with three sleeves, FOMC-1, EOM-1 and OFI-1b, and planned on their holdout figures
(about USD 320, 135 and 93 a day, Sharpe 0.73, 0.41 and 0.56; as a *sum of single sleeves* about USD
550 a day at Sharpe about 1.0). After the Fable reviews (6 December) that sum is withdrawn: OFI-1b's
use is now none, and FOMC-1's holdout was its best window; over all 131 meetings it earns about USD
170-195 a day at Sharpe 0.4-0.5. COMBO-1 has not been re-run with these changes; the figures below
are the historical baseline as frozen, with OFI-1b in it.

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
| Sum of single sleeves | withdrawn 6 December (was about USD 550 a day, Sharpe about 1.01, on holdout figures with OFI-1b) | each sleeve's own holdout, added; optimal weights | not a book: assumes zero correlation and ignores the USD 3k gross limit |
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

That 52k DV01 replay (USD 3,730 a session) cleared the former USD 3k a day target (revised on 7
December 2026 to **USD 5k a day** in `research/BOOK_2026-12-07.md`), with a worst validation day of
USD 363,318; the Sharpe stays near 1 at every size. `COMBO-1` is frozen for a forward window from
January 2027; before it opens, its review decides whether OFI-1b stays in.

**What this means for the book.** Of 53 rebuilt sleeves, the ledger admits only the original ZN
month-end rule, EOM-1. At USD 3k DV01 per order, it averaged net +0.1363 bp of yield per session in
development (Sharpe 1.25) and +0.1222 in validation (Sharpe 0.99). Those windows were used for
admission. EOM-1 will be monitored through COMBO-1, and the BOOK-1 forward ledger starts once two
sleeves satisfy the frozen joining rule. The technical-analysis lane, the tested short-rate daily
price rules and the intraday forecast layer are closed. The plan calls for event-driven trades
around Fed operations, settlement and quarter end, signed futures trade flow, execution timing
for existing orders, and slower U.S. rates ideas such as the SOFR quarter-end turn and swap-spread
reversion. Relative value remains on the plan where the trade can be executed as a single order.
[The book](research/book.md) · [Where we go next](research/next.md)

## 4 What comes next

1. COMBO-1, before its forward window opens on 4 January 2027: OFI-1b in or out, planning numbers on
   pooled estimates, FOMC-1 sized by risk rather than by the cost table. FOMC-1 and EOM-1 stay
   exactly as frozen, with shadow lines reported beside them and never deciding (EOM-1's 16:00 exit
   replaces the planned EOM-2 forward test, which could not decide anything).
2. The signals on watch: EQS-1 starts its forward ledger in December 2026; OPS-1 H1 (validated
   thinly on Treasury buybacks; R1 rejected) starts a forward ledger of every buyback from
   8 December 2026.
3. Add breadth: signal families that are structurally uncorrelated with the calendar sleeves and
   whose edge per trade exceeds the round trip, within US Treasuries, SOFR and fed funds futures
   (the desk does not trade other countries' bonds or options on futures).
4. Forward test: OFI-1F on true aggressor flow (December 2026 to February 2027), scored once as
   promised; it cannot change OFI-1b's status.

## 5 How this was checked

Every paper's numbers were traced to the study records, an independent results audit
(5 December 2026) re-checked every published result, and the Fable reviews (5-6 December) re-ran
every studied signal; their corrections are applied here and indexed in
`research/audit/fable_review_2026-12-05/README.md`. Early papers had three or four independent
implementations (including Antigravity's completed replications for FOMC-1 and ZQ-1); fast-track and
role-split studies since 4-7 December run two independent builds (Claude and Codex) plus red-team
review. Referee reports and responses are published in the repository under `research/peer_review/`.

</div>
