# AUC-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The intraday auction pattern was real in Treasury futures before costs in 2010-2023, and the results
reproduce exactly. But the one out-of-sample test (AUC-1b, 109 auctions, August 2024 to November
2026) found a gross effect of +0.03 bp (t 0.12), and −0.09 bp without one day; with January-July
2024 that is 137 auctions in a row at about zero. The cause is documented: dealers now take about a
tenth of coupon awards (46% in 2010-2012), and the source paper itself reports the pressure fading
as investment funds buy at auction. The family's holdout is spent, so any new version can only be
tested forward, where 48-60 auctions a year with a noise of 2.3-3.0 bp per auction need 10-20 years
to confirm the 0.1-0.2 bp net effect that is the most optimistic honest estimate today. The prize
at that size is about USD 100 a day at USD 3k DV01. No study is worth running. This holds at the
desk's cost too: cost decided the development and validation verdict, but not the holdout, where
there is no gross to pay for.

## 1. What was tested and the result (short)

- **AUC-1 (registered).** On 5- to 30-year nominal auctions closing at 13:00, short the auctioned
  tenor's future 10:00-12:59, long it 13:05-16:05 (5y ZF, 7y and 10y ZN, 20y ZB, 30y UB); cost
  `tick-v1` (one tick + USD 2.50 per round trip, two round trips). Yield-equivalent bp per auction:

  | window | auctions | gross (t) | cost | net (t) |
  |---|---|---|---|---|
  | development 2010-06..2018 | 386 | +0.441 (3.02) | 0.391 | +0.051 (0.35) |
  | validation 2019..2024-07 | 317 | +0.299 (1.62) | 0.393 | −0.094 (−0.51) |

  Kill 1 (development net t < 2) and kill 2 (validation net ≤ 0) fire; the placebo does not
  (auction minus control +0.78, t 4.8, in development). Secondary family of 224 cells and 4
  conditioners: nothing survives Holm. Verdict `rejected` (corrected from `watch` on 2026-12-05).
- **AUC-1b (round-2 design, one holdout run).** Every 5-, 10-, 20- and 30-year auction traded on UB:
  short 10:00-12:59, long 13:05-13:55. Development net +0.346 (t 2.53, 290 auctions), validation
  +0.369 (t 2.28, 248) under the frozen tenor rule. Holdout 2024-08-01..2026-11-20, 109 auctions:
  gross +0.028 (t 0.12; pre-leg +0.059, post-leg −0.031), cost 0.309, **net −0.281 (t −1.25)**;
  control days +0.195, auction minus control −0.167. Kills 1, 3, 4 and 5 fire. Rejected.
- **Desk view (never changes the verdict).** At the desk's cost, about 0.10 bp per auction for the
  four orders, the registered trade is +0.343 (t 2.34) in development and +0.207 (t 1.12) in
  validation.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked (scripts and outputs in `AUC-1_work/`; checks declared in `DECLARED.md` before they
were run):

- **Re-run.** `claude/study.py`, unchanged, against the extract: 6,012 result fields, zero
  differences; the per-auction file is byte-identical.
- **Independent re-implementation** (my own SQL and P&L code, `independent.py`): the registered
  trade matches to the fourth decimal (development gross 0.4411, net 0.0505; validation 0.2990,
  −0.0939; the same t). AUC-1b matches both published versions: original term 290 / 248 auctions,
  +0.346 (2.53) / +0.369 (2.28); auctioned term 288 / 250, +0.382 (2.79) / +0.347 (2.17).
- **Holdout.** I read `holdout_auc1b.py` line by line and recomputed every published aggregate from
  the committed per-auction file (mean, Newey-West t, legs, without minutes days, 1.5 ticks,
  controls): all match to the last digit. I read no holdout price and computed no new rule on
  holdout rows.
- **Causality, costs, kill rules.** Entry is the open of the first 1-second bar at or after the
  clock, exit the close of the last bar starting before it, one contract a day, a pure calendar
  rule; no result field enters a decision. Costs follow `PROCESS.md` section 3 for a study
  registered before 2026-12-01 (`tick-v1`, stress 1.5 ticks). `rejected` follows kill 2; the
  `watch` clause covers kill 1 only. The 2026-12-05 correction is right.

Errors and weak points (none changes the verdict):

1. `holdout_auc1b.py:86-97`: the early-close test does not work from Tuesday to Friday. It takes
   the latest clock time of the full-session 1-minute panel grouped by CME session date, which
   includes the previous evening, so the "last bar" is always after 18:00. (The study code is fine:
   the extract's panel is cut to 09:45-16:30.) No holdout event is affected: none of the 109 dates
   is an early-close day I know of, and auctions on such days close at 11:30 and are excluded
   already. A control day could be an early-close day, which touches kill 4 only; kills 1, 3 and 5
   do not use controls.
2. `AUC-1b.md:16,21` and `FINAL.md:54`: the table gives Gemini's statistics (+0.382, t 2.79), which
   belong to its auctioned-term rule (288 auctions), beside "290 development auctions"; the rule
   frozen at `AUC-1b.md:36-37` is the original term (290 auctions, +0.346, t 2.53). Under the
   frozen rule the holdout gate (t ≥ 2.5) was cleared by 0.03. The text says so two lines later; the
   table should carry the frozen rule's numbers.
3. `FINAL.md:72-74`: "only the 10-year stays positive (+0.32 net on 28 auctions)" is one event.
   Without 2025-04-09 (+12.2 bp gross) the 10-year net is −0.11 and the whole holdout gross is
   −0.085. The text rightly calls the subgroup "not evidence"; the point is stronger than stated.
4. Stale status: `QUEUE.md:26` ("watch"), `trials.csv:18` ("reject (watch)"),
   `COMBO-1/panel_report.md:22` ("AUC-1 · watch"), `FINAL.md:3-6,85-86` (old text beside the
   correction). `QUEUE.md:64` still lists "AUC-1 5-year pre-leg (paper trading)": in the holdout the
   5-year pre-leg on UB is +0.009 bp (t 0.02, 25 auctions). Remove the line.
5. `claude/study.py:222`: the small-value flag is keyed by date, not by auction; `:265`: control
   days are screened with ZN's quality rows for every root. No case in the sample; no effect.
6. Order of the holdout: the AUC-1b registration, the script and the result were committed 1 min 47 s
   and 33 s apart (git dates; the history was rewritten later). The order cannot be audited more
   finely. A failed holdout raises no incentive question.
7. As registered, UB's duration is fixed at 18.5. At 2024-2026 prices its true duration is shorter
   (by my estimate a tenth to a sixth), so holdout P&L and cost in "yield bp" are both understated
   by that factor. Signs and t-statistics do not move.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**Cost convention.** In development and validation the registered trade died on `tick-v1`. At the
desk's cost kills 1 and 2 would not have fired (section 1). The result is sensitive: at a flat
0.10 bp per round trip (0.20 an auction) development net is +0.241 (t 1.65) and kill 1 fires again.
So the registered trade never had its own out-of-sample run at today's decision cost. That does not
reopen it, for two reasons.

- The out-of-sample evidence is about gross, not cost: +0.028 bp on UB.
- The UB result carries over to the registered contracts. On the same auctions in development and
  validation, the pre-leg on the matched contract and on UB correlate 0.76 (5-year), 0.86 (10-year)
  and 0.96 (20-year); the two-leg gross of the registered trade and of the UB design correlate
  0.69; the mean difference (registered minus UB design) is −0.002 in development and −0.17 in
  validation (t −0.9). The effect was a move of the whole curve, and UB caught all of it. Nothing
  in the seen data says the matched contracts held an effect that UB lacked.

**Path of the effect** (gross bp per auction; the last three columns are the holdout):

| design | 2010-12 | 2013-18 | 2019-21 | 2022-23 | 2024 Jan-Jul | 2024 Aug-Dec | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| registered trade | +0.81 | +0.29 | +0.48 | +0.18 | −0.11 | not run | not run | not run |
| AUC-1b design (UB) | +1.22 | +0.33 | +0.77 | +0.56 | −0.08 | +0.14 | +0.01 | −0.01 |

From January 2024 to November 2026 the UB design has 137 auctions with a mean gross of about
+0.01 bp (standard error 0.20). Against a true 0.5 bp that is z −2.4; against 0.3 bp, z −1.4. The
holdout alone cannot exclude a small effect. Note also that the unselected registered trade had
already faded by 2022 (+0.11 on 155 auctions, 2022 to July 2024), while the UB design, chosen in
round 2 with validation already seen (171 variants), still showed +0.56 in 2022-2023. Part of the
UB design's validation strength was selection.

**Mechanism and literature (checked against the source).** Fleming, Liu and Nguyen, NY Fed Staff
Report 1188 (March 2026, revised October 2026): I read the paper's text. It reports an intraday
swing of 0.7-1.2 bp over the full sample and 0.3-0.9 bp after 2014; pooled pressure falls from
1.32 bp (2007-2014) to 0.56 bp (2015-2024), a fall it attributes entirely to changed determinants,
led by the rise of investment funds to about 70% of awards; it adds that funds "exploit arbitrage
opportunities around auctions". The paper uses cash on-the-run securities only; the futures
evidence is ours. Our auction calendar agrees: the primary-dealer share of 5- to 30-year awards
was 46% in 2010-2012, 28-30% in 2016-2018, 13-15% in 2022-2024 and 10-12% in 2025-2026. Lou, Yan
and Zhang (RFS 2013; verified) is the multi-day version; SR 1188 says its size does not persist.

**Versions not tested before, checked here on the seen windows only** (one specification each; to
be logged as trials):

- *Post-leg conditioned on the result* (registered conditioner H-C3, dealer share above the
  previous six; reported for development only). Development post-leg +0.49 (t 3.1) against +0.08;
  validation −0.03 (t −0.1) against +0.07. It did not hold.
- *Volatility state* (new; dealer risk capacity in SR 1188 and Lou-Yan-Zhang): ZN 20-session
  realised volatility above its expanding median. Gross +0.56 against +0.34 in development and
  +0.34 against +0.22 in validation, neither difference significant. The pre-leg sits in the
  high-volatility state in both windows (+0.48 and +0.38, t 1.8 each, against +0.01 and +0.08).
  This is suggestive, but it is one more look after about 400; most holdout auctions fall in the
  high state by this definition, and the holdout pre-leg was +0.06 (−0.03 without one day); and
  the high state has a noise of 3.5 bp per auction, so power is worse, not better.
- *Holding across the results* (12:59 to 13:05, which no leg held): mean +0.01 bp in development,
  −0.10 in validation (t −1.4), noise 1.4 bp. No edge.

**Versions considered and set aside.**

- *2- and 3-year auctions on ZT.* Left out at registration for tick cost only; gross +0.30 (t 2.4)
  and +0.48 (t 1.8). Their holdout days were not read by AUC-1b, so this is the one unread corner.
  It is not worth a run: at about 0.10 bp per auction (the desk's figure for the other contracts)
  development net is about +0.20 with t about 1.6 (it would fail kill 1 as well); the holdout window has 56 events with a noise near 2.8 bp, so a
  standard error near 0.37 bp against an effect of at most 0.3-0.5 bp; a pass would be worth about
  USD 85 a day at USD 3k DV01; and the mechanism has died where the duration supplied is largest.
- *Curve-hedged version.* The effect is a level move (above), so a hedge removes it. AUC-2 finds
  the same: the step into auction day adds nothing to the long-end spread.
- *Passive execution.* SR 1188 finds depth above normal before auctions, and the desk's cost is
  already near passive. Cost is not what is missing.
- *Cash on-the-run or when-issued* (the paper's instrument). We hold no intraday cash data, and
  the paper's own cash effect has fallen to 0.3-0.9 bp.

## 4. Recommendation in detail (PASS reason)

1. **Out of sample the effect is absent.** Gross +0.03 bp on 109 auctions, auction minus control
   negative, every holdout year flat, and seven flat months before the holdout began.
2. **There is a documented reason**, written by the authors of the source paper and visible in our
   own calendar. A fourfold fall in the dealer share is not something a redesign of clocks fixes.
3. **No clean test is left.** Development and validation have been read by four studies and about
   400 variants; the holdout is spent for the family and its per-auction results are public. A new
   version is forward-only. With 48 auctions a year and a noise of 2.4 bp, two years give a standard
   error of 0.25 bp (smallest effect detectable with 80% power: about 0.7 bp). My most optimistic
   estimate of today's effect, shrinking the selected in-sample gross to about 0.4 and combining it
   with the holdout, is about 0.28 gross, 0.18 net of the desk's cost. Confirming 0.18 at t = 2
   needs about 700 auctions, 15 years.
4. **The prize is small.** 0.18 bp on 48 auctions is about USD 26k a year at USD 3k DV01, USD 100 a
   day, annual Sharpe about 0.5. The COMBO-1 panel already found that adding AUC-1 lowered the
   combined validation Sharpe (0.58 against 1.19).

Housekeeping that follows: fix the stale statuses and remove the "5-year pre-leg (paper trading)"
queue line (section 2, item 4); the yearly re-measurement in `FINAL.md` is not a research
obligation; record the three exploratory checks of section 3 in the trial ledger.

**What this means for AUC-2 (multi-day long-end concession, in study).**

- Same mechanism, same decay, and AUC-2's own numbers already show it: +1.86 bp in 2010-2014,
  +0.22 in 2015-2018, +0.006 in 2019-2022, the last two positive by one event each. AUC-1 adds that
  the auction-day part has been at zero since January 2024. I expect AUC-2's holdout to fail.
- Do not spend round 2 or new variants on it. If its registered holdout is run, run it once as
  written. Read the outcome with care: under no effect, the gate (H1 and S6 both above zero) is
  passed about two times in five, and `validated` (t ≥ 1.0) is reached about one time in six (my
  estimate from the registered standard errors), so only a clear t counts as evidence.
- The 20-year "exception" has no support in our data: 20-year auctions show −0.57 bp in AUC-2's
  validation and a pre-leg of −0.40 bp (t −1.7) on UB in the AUC-1b holdout.
- AUC-1b's exposure of AUC-2's holdout is mild: it read UB outright, and the auction-day effect was
  a level move that a ZN hedge removes. The S6 gate handles what is left.
- If AUC-2 fails, the auction-supply family in futures is closed at both horizons, beside INV-1 and
  REF-1 (both rejected).

## 5. Confidence and what would change my mind

About 85-90% that there is no tradable intraday auction effect in Treasury futures today at USD 3k
DV01; above 95% that no study we could run in the next two years would establish one. The PASS
rests on four things together (zero out of sample, a documented cause, no power, a small prize),
not on proof that the effect is exactly zero: the holdout by itself cannot exclude 0.3 bp.

I would look again if:

- the primary-dealer share of 10- to 30-year awards returned above about 25% for several quarters,
  or a run of disorderly auctions showed dealers visibly constrained, **and** the UB pre-leg over the
  next 100 or more auctions averaged above 0.3 bp;
- intraday cash on-the-run or when-issued data arrived: the concession of the issue itself against
  futures is a different trade from the one tested here;
- an error were found in how the holdout chose events or prices. I could not see holdout prices;
  the script reads correctly, the per-auction file reproduces every published number, and the one
  defect found does not touch the events.
