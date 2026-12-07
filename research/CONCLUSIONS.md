# What the research has found so far (Claude, 2026-12-02; corrected 2026-12-05 after the results audit; updated 2026-12-06 after the Fable reviews)

Scope: every signal study opened in this repository up to 2026-12-06 on CME Treasury, SOFR,
Eurodollar and fed funds futures, 2010-2026. Each was pre-registered and studied independently by
two to four AI researchers (Claude, Codex, Grok, Antigravity); the first eleven were reviewed,
improved once where round 2 was run, and, where a rule passed development and validation, judged
once on a holdout window no researcher saw; studies opened on the fast track since 2026-12-04 start
with two studies (Claude and Codex). On 2026-12-05/06 the strongest model available (Fable 5.2)
re-checked every studied signal and gave one recommendation each (PASS, KEEP or REOPEN; index in
`research/audit/fable_review_2026-12-05/README.md`); its corrections are applied here.
Every result below is net of the study's **decision cost** at USD 3k DV01 per order unless it says
gross: `tick-v1` (one tick + USD 2.50) for studies registered before 2026-12-01 (FOMC-1, EOM-1,
AUC-1 and earlier), `desk-v1` (the desk's realized cost) after; the desk view of the older studies
is shown beside, labelled. The owner's target is an annual Sharpe of 2-3, about USD 3k a day on
USD 3k of DV01 (about 1 bp of yield a day).

## 1. The scoreboard

**Alive (four signals; none is a route to the target on its own):**

| Signal | What it trades | Verdict, use | Evidence |
|---|---|---|---|
| FOMC-1 H1 | long ZN from 15:00 two days before each scheduled FOMC statement to 15:00 the day after | **validated** (thin: gate t ≥ 1.0, one of the holdout runs); Fable KEEP as a small premium sleeve | holdout +21.2 price bps (+3.36 bp of yield) a meeting, t 1.22 (`tick-v1`); pooled over all 131 meetings 2010-2026 +12.86 price bps, plain t 2.10, Newey-West t 1.75; from 2012 on +5.74 (t 0.95) |
| EOM-1 | long ZN over the last three trading days of the month | **watch**; Fable KEEP | holdout +0.94 bp of yield a month, t 0.88 (`tick-v1`; desk view +1.15, t 1.07); pooled 196 months +14.0 price bps, t 4.0; month-end-minus-other-days contrast as wide in the holdout (+18.2) as in development (+17.8) |
| EQS-1 | after an equity fall, long the STIR contract about four (or eight) quarters out, three months | **watch** (round 1); Fable KEEP; forward ledger from December 2026 | +0.52 bp a book month in development (t 2.4), +0.65 in validation (t 1.4), but validation rests on one tranche (February 2020) and every trade so far is Eurodollar; the timing contrast against a random-timing long is what must be shown |
| OPS-1 | on Fed purchase days, the bought sector's future against its unpurchased neighbour | **watch** (round 1 and Grok's L2); Fable KEEP; round 2 and the buyback holdout pending | +0.185 bp a pair in development (t 3.6), +0.115 in validation (t 1.7) at the desk cost; nearly all of it is UB against ZB on 20-30-year purchase days, and the Fed has run no long-end purchases since 2022 |

**Rejected by their holdouts (2026-12-07):** EMR-1, ZF giveback in the session after month-end
rebalancing, signed by the month's equity return (found by search; the one holdout run on 44 month
ends lost −0.597 bp a trade net; `research/signals/EMR-1/FINAL.md`); and
INTRA-2, one walk-forward ridge forecast of ZN's next 15 and 30 minutes from about 30 inputs read
two minutes after 08:30 BLS releases, 13:00 coupon auctions and FOMC statements (holdout A, 536
events 2019-2022, run once: IC 0.024, t 0.55 at 30 minutes; 0.018, t 0.36 at 15; gate 1 fails on
both; holdout B unread; `research/signals/INTRA-2/FINAL.md`). This is the efficiency finding for
event minutes the pre-registration promised to publish. Also
INTRA-1, one walk-forward gradient-boosting forecast of ZN's next 15 and 30 minutes from 70 causal
inputs, every five minutes from 08:30 to 14:25 (holdout A, 982 sessions 2019-2022, run once: IC
0.0242, t 2.84 at 30 minutes and 0.0221, t 4.01 at 15, but −0.64 and −0.66 round trips a trade net,
so Amendment A1 sent the IC alone to holdout B; holdout B, 951 sessions 2023-01..2026-11-20, run
once: IC 0.0069, t 0.78 and 0.0074, t 1.27, not confirmed; `research/signals/INTRA-1/FINAL.md`).
This is the efficiency finding for intraday ZN: a real IC of about 0.02 in 2016-2021 that never
paid a round trip and decayed to about 0.007 in 2023-2026. With INTRA-2, the main bet of
`research/STRATEGY_2026-12-07.md` is closed.

**Rejected at the development gate (2026-12-07):** FPUT-1, long ZT for 60 sessions after an equity
drawdown (the front-end "Fed put"): +4.74 bp a trade over 12 trades, NW t 0.85 against a gate of
1.0, about what holding ZT for 60 sessions from any day earns (+4.43); validation rests on one trade
(February 2020); the holdout was not run (`research/signals/FPUT-1/FINAL.md`).

**Closed with a recorded `watch` but no use:** OFI-1b (fade strip-wide order-flow extremes in ZF):
holdout +0.031 bp a day, t 0.84, gone with a one-minute delay; the frozen rule lost in
2025-12..2026-11, and pooled after development it earned +0.006 bp a day (t 0.31, 1,892 sessions).
Fable PASS; use set to `none` on 2026-12-06. Whether it stays in the frozen COMBO-1 forward books is
for COMBO-1's own review (decision needed before 2027-01-04; `research/signals/COMBO-1/FORWARD.md`
section 6).

**Rejected or closed (everything else studied):**

| Signals | What they trade | Why |
|---|---|---|
| AUC-1, AUC-1b, GK-112, GK-112C, ZQ-1, SEAS-1, CRV-1, REF-1, FOMC-1 H2 | auction pressure, release fade and ride, fed funds premium, close momentum, curve reversion, pre-refunding gain, press-conference regime | each fails development, validation or holdout (GK-112C corrected from watch to rejected on 2026-12-06: no proposal passed the family's development gate, and its gross edge is gone since 2020 outside 2022) |
| XA-1, SEAS-2 | stocks and other futures leading Treasuries; time-of-day drift | rejected after round 2; XA-1's gross edge is ZN's own reversal, not a lead |
| ONI-1, LIQ-1 | overnight reversal of afternoon strip flow; the same sized by VIX | ONI-1 rejected on its holdout (2026-12-06: 172 trades, −0.033 bp a trade, t −0.22; gross +0.021); LIQ-1 rejected in round 1 |
| STIR-1, ANN-1 | SOFR-fed funds funding basis; macro-announcement premium | closed, rejected (Fable PASS) |
| ATT-1, CARRY-1, VOL-1, REB-1, XMOM-1, TSM-1, HLW-1, INV-1, FLY-1, CYCLE-1, POL-1, SUP-1, COI-1, VVR-1, TAIL-1, INTL-1, MMOM-1, OPX-1, PFD-1, SPK-1, PRE-1, SEP-1, SEAS-3, ROLL-2 | attention drift, slope carry, option skew, equity rebalancing, cross-asset momentum, short-rate trend, rate reversal, settlement flows, butterfly value, macro and supply predictors, option pinning, Fed communication, seasonality, the futures roll | rejected by their first two studies; the remaining Grok and Antigravity replications are being cancelled where the Fable review passed them |
| AUC-2 | long-end auction concession, five sessions | round 1 passed barely (watch); Fable PASS (the result is a 2010-2014 effect); its team is closing it |

## 2. What we learned

1. **Many published Treasury anomalies are real before costs and gone after them.** Auction
   pressure, close momentum, curve reversion and the order-flow reversal show gross t-statistics of
   3-6 in our data; the desk's cost on one or more legs removes them. Two earlier entries in this
   list were wrong (corrected 2026-12-06 after the Fable reviews): the "equity lead-lag" (XA-1) has
   no gross edge at all, because the rule's gross is ZN's own first-minute reversal and a rule that
   trades only on the equity move earns −0.001 bp a trade before costs; and the post-release ride
   (GK-112C) was a 2010-2015 effect, not a current one. Execution cost, not signal discovery, is
   the binding constraint for intraday rules.
2. **What survives is slow and calendar-driven.** The month-end bid and the FOMC drift survive costs
   because each trade earns several basis points; but they trade 8-12 times a year, so each delivers
   at most a few hundred dollars a day at USD 3k DV01. On the pooled evidence FOMC-1 is a Sharpe of
   about 0.4-0.5 and EOM-1 about 0.4-1.0, not the holdout or development figures.
3. **Published effects decay, but a weak holdout is not proof of decay.** AUC-1b disappeared, REF-1's
   pre-refunding gain was there until 2018 and not after (it was not the month-end effect in disguise,
   as first written: in 2010-2018 the pre-refunding day earned about 2.8 bp more than other month-end
   days of the same position, t 3.2), and ONI-1's overnight reversal was absent on its holdout. EOM-1's
   holdout fell to about a third of development, yet its month-end-minus-other-days contrast held;
   the long-only P&L carried the 2022-2023 bear market. FOMC-1's holdout was its best window: the pooled
   estimate (+12.86 price bps a meeting) is well below the holdout's +21.2.
4. **Independent replication works.** Where the implementations measured the same rule they usually
   agreed to the third decimal (four studies on AUC-1; three on FOMC-1, EOM-1 round 2 and ZQ-1 H1;
   three on ONI-1); elsewhere coverage or pricing rules made them differ (HLW-1, TSM-1, XMOM-1,
   VOL-1). Disagreements exposed real bugs before they reached a decision. The Fable reviews found
   the remaining class of error: conventions that every implementation shared (ZQ-1's quarter-tick
   cost where the contract trades in half ticks, calendars built from bar counts in EOM-1 and REF-1,
   a diagnostic that dropped roll months in EOM-1). None changed a verdict.
5. **Forward tracking of a slow sleeve is not a test.** At seven or eight FOMC meetings or twelve
   month ends a year, a year of forward data moves neither status: FOMC-1 needs about 120 meetings
   for t = 2 and EOM-1 four years or more. Each sleeve therefore carries a rule written in advance
   (EOM-1: retire at a December review if the trailing 60-month mean net is at or below zero) and is
   held as an allocation to a published premium, not as a hypothesis awaiting confirmation.
6. **Breadth, not a single signal, is the route to the target.** With signals of Sharpe s and pairwise
   correlation ρ, an equally weighted book reaches at most s/√ρ; Sharpe-0.5 signals at ρ = 0.1 cap
   near 1.6. A Sharpe of 2-3 needs many signals near Sharpe 1 with low correlation, combined with
   netting so that trades cross internally (Gemini Deep Research #11). We have two live calendar
   sleeves of Sharpe 0.4-1.0, correlated with each other, and two signals on watch.

## 3. What a combined book would look like today

The COMBO-1 forward books were frozen with three sleeves: FOMC-1, EOM-1 and OFI-1b. Its *historical
combination baseline* (validation, replayed trade by trade, at most USD 3k gross DV01) earns USD 447
a session at Sharpe 1.06 (`research/signals/COMBO-1/codex/REPLAY.md`). Since then two things have
changed, and COMBO-1 has not been re-run (flagged for Claude in `COMBO-1/FORWARD.md` section 6):

- OFI-1b's use is now `none`; the book either drops it before the window opens on 2027-01-04 or
  reports both versions.
- The planning figures used the holdout estimates, the best of three windows for FOMC-1 (USD 320 a
  day, Sharpe 0.73). On the pooled estimate FOMC-1 is about USD 170-195 a day at Sharpe 0.4-0.5
  (FOMC-1 `FINAL.md`, Fable review section). The former *sum of single sleeves* (about USD 550 a
  day, Sharpe about 1.0) therefore overstates, and is withdrawn until COMBO-1 is re-run.

The calendar sleeves are not on different days (results audit M5; COMBO-1 `panel_report.md`):
FOMC-1's hold falls inside the month-end window at 25 of 69 development meetings, 12 of 31
validation meetings and 13 of 31 holdout meetings; about 97% of FOMC-1's validation profit came from
those 12 meetings; and the two sleeves' daily P&L correlates at +0.34 on the 151 sessions both are
active. Either way the book is a small fraction of the dollar target and about half the Sharpe
target. EQS-1 and OPS-1 are not in it (both are still `watch`, use `none`).

## 4. Next steps (in order)

1. COMBO-1 decisions before 2027-01-04: OFI-1b in or out; planning numbers on pooled estimates;
   FOMC-1 sized by risk, not by the cost table. EOM-1 and FOMC-1 stay exactly as frozen; their
   monthly and per-meeting reports add the shadow lines declared in their FINALs (EOM-1's 16:00
   exit; FOMC-1's exit on T, the ZT-trend refinement and meetings under the new communication
   format), reported, never deciding. The planned EOM-2 forward test of a 16:00 exit is dropped
   (it could not decide anything for a decade).
2. The signals on watch: EQS-1 starts its forward ledger in December 2026 and adds the timing
   contrast to its holdout plan before any holdout price is read; OPS-1 runs round 2 (the long-end
   rule) before its one buyback holdout run. EMR-1 runs round 1 (a code check) and its holdout.
3. Breadth: new, uncorrelated families whose edge per trade exceeds the round trip; the queue is
   `research/signals/QUEUE.md`.
4. Forward tests already scheduled: OFI-1F on true aggressor flow (Dec 2026 - Feb 2027; scored once
   as registered, it opens no follow-up).

## 5. How this was checked

Every study, paper and tool is under independent review (`research/peer_review/PLAN.md`): referee
reports by an agent that did not write the work, blind replications of every holdout candidate,
with-versus-without evaluations of every skill, and Claude's number check of every paper against
the study files. The results audit of 2026-12-05 (`research/audit/results_audit_2026-12-05/`) and the
Fable reviews of 2026-12-05/06 (`research/audit/fable_review_2026-12-05/`) re-checked every result;
their corrections are applied in the study files and on the pages.

## Update 2026-12-07: fast screens, technical analysis, and the plan ahead

Fourteen L0 cards (6-7 December) and TA-SCAN wave 1 (82 textbook technical rules, 2,560 settings on
ZN, ZF, TN, ZB and UB, Claude and Codex independently) found nothing: no card passes L0 and no
technical setting survives Romano-Wolf on any contract; gross per trade sits within +/-0.05 bp of
yield against a desk round trip of about 0.06 bp (website: Research > Fast screens and technical
analysis). TA wave 2 (45 practitioner setups) is pre-registered and running. The project lead's
plan after these results is `research/STRATEGY_2026-12-07.md` (website: Research > Where we go
next): combine weak predictors in one walk-forward intraday forecast (INTRA-1/2), event sleeves
with large edges per trade, option dealer gamma and trade-flow signals from data already held,
relative value with one cost, execution timing, and risk-equal sizing of the survivors.
