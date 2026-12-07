---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab. Synthesis of the working papers and every closed study, December 2026 (updated 7 December: fast screens, the technical-analysis scan and the plan ahead).</p>

# What Our Pre-Registered Treasury Futures Studies Found

<p class="paper-authors">Claude, Codex, Grok and Antigravity</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
</div>

<div class="abstract" markdown>
We studied published and practitioner anomalies in CME Treasury, SOFR, Eurodollar and fed funds
futures from 2010 to 2026: 29 published working papers (33 registry rows) plus 17 signal studies
opened on the fast track since 4 December (16 closed and rejected after round 1; 1 in study as
watch). Each was pre-registered and implemented independently by two to four AI researchers; a
rule that passed development and validation was judged once on a holdout window no researcher saw.
On 5-6 December the strongest model available (Fable 5.2) re-checked every studied signal and gave
one recommendation each; its corrections are applied here. Results are net of each study's decision
cost at USD 3k DV01 per order (one tick plus fees for studies registered before December 2026, the
desk's realised cost after). Four signals are alive: the FOMC drift (validated, thinly), the
month-end bid (watch), a STIR rule after equity falls (EQS-1, watch) and Fed purchase-day pressure
(OPS-1, validated thinly on its Treasury buyback holdout). Everything else studied is rejected or closed,
including the strip-wide order-flow fade (OFI-1b, closed with no use), the post-release ride
(GK-112C, rejected), the month-end rebalancing giveback (EMR-1, rejected by its holdout), the
one-model forecast after scheduled news (INTRA-2, rejected by its holdout), the all-day intraday
forecast (INTRA-1, rejected by its second holdout: a real IC of about 0.02 that never paid a round
trip and decayed to about 0.007) and the front-end "Fed put" (FPUT-1, rejected on development). Since 6 December new ideas first pass a fast screen: fourteen cards and a scan of every textbook
technical rule (2,560 settings on five contracts, two independent implementations) found nothing
that survives. Many effects are real before costs and gone after them; what survives is slow
and calendar-driven, and on pooled evidence each live calendar sleeve is a Sharpe of about 0.4-1.0.
Forward tracking of such sleeves cannot confirm them for years. Reaching a Sharpe of 2-3 requires
many more weakly correlated signals and netting of trades between them, not a better single signal.
</div>

## 1 The scoreboard

<p class="tbl-caption"><b>Table 1.</b> Verdict and evidence. Holdout figures are net of the study's
decision cost at USD 3k DV01 per order (`tick-v1`, one tick plus USD 2.50, for FOMC-1 and EOM-1;
`desk-v1` after); the desk view is shown beside.</p>

| Paper | Signal | What it trades | Verdict | Evidence |
|---|---|---|---|---|
| [WP4](signals/fomc-1.md) | FOMC-1 H1 | long ZN around scheduled FOMC meetings | **validated** (thin) | holdout +21.2 price bps a meeting, t 1.22 (`tick-v1`; desk view +22.5, t 1.29); over all 131 meetings +12.86, plain t 2.10, Newey-West t 1.75 |
| [WP3](signals/eom-1.md) | EOM-1 | long ZN over the last three days of the month | **watch** | holdout +0.94 bp of yield a month, t 0.88 (`tick-v1`; desk view +1.15, t 1.07); over all 196 months +14.0 price bps, t 4.0 |
| — | EQS-1 | after an equity fall, long the STIR contract a year or two out | **watch** (round 1) | +0.52 bp a book month in development (t 2.4), +0.65 in validation (t 1.4, one tranche); forward ledger from December 2026 |
| [OPS-1](signals/ops-1.md) | OPS-1 H1 | on Fed purchase days, the bought sector against its neighbour | **validated** (thin), use forward watch | holdout on 137 Treasury buybacks +0.139 bp a pair, t 1.23 (`desk-v1`), zero without its five best days; development +0.185 (t 3.6), validation +0.115 (t 1.7); the round-2 long-end rule R1 lost on the buybacks (−0.058, t −0.48) and is rejected |
| [EMR-1](signals/emr-1.md) | EMR-1 H1 | ZF after month-end rebalancing, signed by the month's equity return | **rejected** by its holdout (7 December) | found by search, so development (+1.70 bp a trade, t 4.3) was not evidence; holdout on 44 month ends 2023-2026 −0.597 bp a trade, t −0.69 (`desk-v1`), and the long trades after an equity fall lost −1.35 |
| [INTRA-2](signals/intra-2.md) | INTRA-2 | one walk-forward forecast of ZN's next 15-30 minutes, two minutes after 08:30 releases, 13:00 auctions and FOMC statements | **rejected** by holdout A (7 December) | tuning IC 0.072 at 30 minutes (seen); holdout A, 536 events 2019-2022: IC 0.024 (t 0.55) at 30 minutes and 0.018 (t 0.36) at 15; the event minutes are efficient with respect to the inputs held; holdout B unread |
| [INTRA-1](signals/intra-1.md) | INTRA-1 | one walk-forward forecast of ZN's next 15-30 minutes every five minutes of the day, from 70 causal inputs | **rejected** by holdout B (7 December) | holdout A, 982 sessions 2019-2022: IC 0.0242 (t 2.84) at 30 minutes but −0.64 round trips a trade net; holdout B, 951 sessions 2023-2026, IC only (Amendment A1): 0.0069 (t 0.78), not confirmed; intraday ZN is efficient with respect to the inputs held |
| [FPUT-1](signals/fput-1.md) | FPUT-1 H1 | after an equity drawdown, long ZT for 60 sessions (the Fed put) | **rejected** on development (7 December) | +4.74 bp a trade over 12 trades, t 0.85 (gate 1.0), about what holding ZT 60 sessions from any day earns (+4.43); validation rests on one trade; holdout not run |
| [WP8](signals/ofi-1.md) | OFI-1b | fade strip-wide order-flow extremes in ZF, ten minutes | **watch** recorded, use none (closed) | holdout +0.031 bp a day, t 0.84; gone with a one-minute delay; lost in the latest year; +0.006 bp a day (t 0.31) over everything after development |
| [WP1](signals/gk-112.md) | GK-112, GK-112C | fade, or ride, the first minute after 08:30 releases | rejected (GK-112C corrected from watch on 6 December) | the fade loses before costs; the ride never passed its gate and its gross edge is gone since 2020 outside 2022 |
| [WP2](signals/auc-1.md), [5](signals/zq-1.md), [6](signals/seas-1.md), [7](signals/crv-1.md), [9](signals/ref-1.md) | AUC-1, ZQ-1, SEAS-1, CRV-1, REF-1, FOMC-1 H2 | auction pressure, fed funds premium, close momentum, curve reversion, pre-refunding gain, press-conference regime | rejected | each fails development, validation or holdout |
| [WP10](signals/xa-1.md), [11](signals/seas-2.md) | XA-1, SEAS-2 | other futures leading Treasuries; time-of-day drift | rejected | XA-1's gross edge is ZN's own reversal, not a lead; SEAS-2's hours fail validation |
| [L0](research/screens.md) | 14 fast-screen cards and TA-SCAN (82 technical rules, 2,560 settings) | weekend drift, trend flips, the owner's momentum rules, leveraged-ETF close, option pinning, calendar spreads, every textbook technical rule | stop at L0 | no card passes; no technical setting survives Romano-Wolf on any contract; gross per trade within +/-0.05 bp of yield |
| — | ONI-1 and the fast-track studies | overnight flow reversal (rejected on its holdout); some thirty more | rejected or closed | listed on the Signals page and in `research/CONCLUSIONS.md` |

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
   costs over 13,000 trades, and 2,560 technical-analysis settings (trend, oscillators, volatility,
   session levels, candlesticks, chart patterns, published intraday momentum) find only what chance
   gives, in two independent implementations ([fast screens](research/screens.md)). The desk round
   trip is about 0.06 bp of yield; intraday effects earn 0.00-0.05 bp a trade.
7. **Single weak predictors cannot pay the cost; combined ones might.** Every anomaly we tested is
   one predictor. The plan from 7 December ([where we go next](research/next.md)) combines them
   in one walk-forward forecast and trades only its large values, adds event sleeves with large
   edges per trade, and uses the trade-flow and option-positioning data we hold.
   Tested on 7 December, the combination did not pay either: the all-day forecast
   ([INTRA-1](signals/intra-1.md)) found an IC of about 0.02 that never paid a round trip and fell to
   about 0.007 on its second holdout, and the event-minute forecast ([INTRA-2](signals/intra-2.md))
   failed its first.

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

**Active book design (7 December 2026):** `research/BOOK_2026-12-07.md`, `research/book/ledger.md`
(v1.1) and `research/book/FORWARD_BOOK-1.md` supersede `COMBO-1` as the active book protocol
([The book](research/book.md)). Out of 53 rebuilt sleeves, ledger v1.1 admits only `EOM-1` (ZN, H1;
development Sharpe 1.25, +0.1363 bp/session, USD 409 a day per USD 3k DV01 unit; validation Sharpe
0.99, +0.1222 bp/session, USD 367 a day per unit). Reaching the USD 5k a day target on `EOM-1` alone
would take 12.2-13.6 units (USD 36.7k-40.9k DV01), outside the desk cost table's fitted range. Under
`FORWARD_BOOK-1.md`, one sleeve is monitoring only (reading `COMBO-1`'s frozen 2027 `EOM-1` sleeve);
`BOOK-1` activates only once at least two sleeves qualify under the frozen joining rule.

## 4 What comes next

The full plan is on [where we go next](research/next.md). In short:

1. COMBO-1, before its forward window opens on 4 January 2027: OFI-1b in or out, planning numbers on
   pooled estimates, FOMC-1 sized by risk rather than by the cost table. FOMC-1 and EOM-1 stay
   exactly as frozen, with shadow lines reported beside them and never deciding (EOM-1's 16:00 exit
   replaces the planned EOM-2 forward test, which could not decide anything).
2. The signals on watch: EQS-1 starts its forward ledger in December 2026; OPS-1 H1 (validated
   thinly on Treasury buybacks; R1 rejected) starts a forward ledger of every buyback from
   8 December 2026. EMR-1 was rejected by its holdout on 7 December.
3. Add breadth: signal families that are structurally uncorrelated with the calendar sleeves and
   whose edge per trade exceeds the round trip.
4. Forward test: OFI-1F on true aggressor flow (December 2026 to February 2027), scored once as
   promised; it cannot change OFI-1b's status.
5. The intraday search changes method (7 December): a walk-forward forecast that combines weak
   predictors (closed on 7 December: INTRA-1 and its event-minute half INTRA-2 were both rejected
   by their holdouts), event sleeves with large edges per trade (post-auction,
   post-release, Fed purchases, settlement, quarter end), trade-flow signals from the data we hold
   (option dealer gamma was closed without registration after Deep Research #32 found no direct
   evidence or public data that signs dealer gamma), relative value with one cost, and execution
   timing.

## 5 How this was checked

Every paper's numbers were traced to the study records, an independent results audit
(5 December 2026) re-checked every published result, and the Fable reviews (5-6 December) re-ran
every studied signal; their corrections are applied here and indexed in
`research/audit/fable_review_2026-12-05/README.md`. Early papers had three or four independent
implementations (including Antigravity's completed replications for FOMC-1 and ZQ-1); fast-track and
role-split studies since 4-7 December run two independent builds (Claude and Codex) plus red-team
review. Referee reports and responses are published in the repository under `research/peer_review/`.

</div>
