# AUC-2: Fable review (2026-12-05)

RECOMMENDATION: PASS

The round-1 numbers are correct: a re-run and my own implementation reproduce them event by event,
and by the letter kill criteria 1-5 pass. But the result is not a 2010-2014 effect that faded. It is
15 auctions in 2010-2011 (+4.1 bp an event, 62% of all development profit). Over the 156 events from
2012 to 2022 the registered trade earned +0.25 bp an event after costs (t 0.6), with a median below
zero and 47% of events positive. I tested the three ways in which the registered trade was not the
mechanism's best form (an exit two hours after the results instead of at the auction, a hedge that
is not level-neutral, and a hedge leg, ZN, that carries the 10-year auction and more than twice the
noise of the nearest clean one), one specification each, declared before it was run. Each lifts the
estimate to about +0.5 bp and none clears the bar I fixed beforehand. The registered holdout cannot
settle the matter: with no auction effect at all its gate passes 42% of the time and returns
`validated` 16% of the time, and an upward drift of the spread of half a basis point per window
(validation had one of that size, downward) moves those figures to 81% and 53%. No outcome of it
would put the rule in the book, and the best honest estimate of the prize is USD 36-140 a day at USD
3k DV01. Close the study now: no Grok or Antigravity run, no round 2, and do not spend the holdout
on this rule.

## 1. What was tested and the result (short)

- **Rule (H1).** For each 30-year auction (from 2010-06) and 20-year auction (from 2020-05): short
  USD 3k DV01 of UB (30-year) or ZB (20-year), long USD 3k DV01 of ZN, from the 15:00 mark five
  sessions before the auction to the 15:00 mark of auction day; windows holding an FOMC statement
  or a month's last three sessions are left out. Cost `desk-v1`, four orders, about 0.10 bp an event.
- **Round 1 (Claude and Codex, identical event by event; yield bp per event, net):**

  | sample | events | net (NW t) | note |
  |---|---|---|---|
  | development 2010-06..2018 | 96 | +1.041 (2.04) | kill 1 passes |
  | development 2015-2018 | 48 | +0.218 (0.40) | kill 2 passes; −0.05 without one event |
  | H1 minus matched non-auction weeks | 46 | +1.468 (1.61) | kill 3 passes |
  | validation 2019-2022 | 75 | +0.006 (0.01) | kill 4 passes by USD 18 an event; −0.36 without one event |
  | tick stress, development | 96 | +0.796 | kill 5 passes; −0.02 for 2015-2018, −0.25 in validation |

  20-year events (validation only): −0.57 (t −0.79, 29 events). Secondary 6 (exit one session before
  the auction): +1.05 (t 2.39) in development, +0.18 (t 0.33) in validation.
- **Status.** `watch`, in study; Amendment 1 written; Grok and Antigravity (L2) pending; round 2
  optional; the holdout (2023-01..2026-11-20, 89 events expected) not run. Its gate (kill 6): H1 net
  above zero and secondary 6 net above zero, `validated` if H1 t ≥ 1.0.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did (scripts, outputs and the list of checks declared before they were run are in
`AUC-2_work/`):

- **Re-run.** `claude/study.py` unchanged against the extract: 831 result fields, all 184 × 29 event
  cells and 54 trial rows identical to the committed files.
- **Independent implementation** (my own code: marks by SQL, the grid, the exclusions in order, the
  contract rule, returns, cost, Newey-West t). Same 184 in-scope auctions, same first exclusion for
  each of the 13 excluded, same 171 events; per-event gross equal to Codex's to floating-point
  precision and to Claude's to its four-decimal rounding; secondary 6 the same; the kill-3
  benchmark the same (46 and 17 matched events, identical control means).
- **Codex's code** read (marks, grid, exclusions, window and scoring functions), not re-run: its
  per-event file equals my own calculation.
- **Causality.** A mark uses only bars of 14:00-14:59 on its own session. Each leg uses the contract
  that is front at exit, and in every kept window that contract was already front at entry. Auction
  date, term, size and closing time are announced before entry. No event was excluded because of
  an unscheduled FOMC statement, so exclusion 4 used no hindsight in fact. All 171 events used true
  14:59 bars on both legs.
- **Costs and kill rules.** Four orders at the desk's cost at USD 3k DV01, as `PROCESS.md` section
  3 says; the stress uses the dated tick. Kill criteria 1-5 pass by the letter; `watch` is the right
  label under the registration.

Errors and weak points (paths under `research/signals/AUC-2/`). None changes the round-1 verdict by
the letter; items 2-5 change how it should be read.

1. `claude/REPORT.md:30`: the grid has 3,141 sessions, not 3,236 (the results file is right;
   `review_r1.md` already notes it).
2. `claude/REPORT.md:12`, `review_r1.md:124`: "a 2010-2014 effect" is too generous. By year the net
   is +4.10 (2010), +4.12 (2011), −0.99, +1.88, +1.18, +2.17, −0.38, +0.20, −1.12 (2018). The 15
   events of 2010-2011 carry 61.7 of the 99.9 bp earned in development; the other 81 development
   events average +0.47 (t 0.97; median −0.01; 49% positive). Kill 1 passes because of those 15.
3. `README.md:228` (kill 3): the pass is a mean pulled by one pair. Of the 46 matched events 43%
   beat their control week and the median difference is −0.49 bp; the mean is +0.83 without the
   largest pair (2011-03-10, +30 bp).
4. `README.md:71` (exclusion 4): a statement dated on the entry session does not exclude, which is
   logical (entry is after the statement). But the best development event, 2010-11-10 (+17.2 bp), is
   entered 45 minutes after the statement that announced the second round of asset purchases.
   Without it: +0.87, t 1.83 (kill 1 still passes).
5. `README.md:233-236` (kill 6): the holdout gate tests H1 against zero only. Kill 3 gives
   development a benchmark; the holdout has none (the benchmarks are "reported beside it, not
   gates"). The spread's unconditional drift was −0.45 (UB-ZN) and −0.60 (ZB-ZN) bp per five
   sessions in validation, as large as the effect under test. Section 3.5 gives the consequence.
6. `README.md:188-190` (power note): the holdout standard error of H1 is about 0.47 bp, not 0.69,
   because 20-year events on ZB have a noise of 2.8 bp, not 6.5; the cost is 0.10 bp an event, not
   0.2. Both slips are conservative.
7. `claude/study.py:1181-1185`: the t of "H1 minus static carry" (2.19 in development) treats the
   carry as a known constant. It is a description, not a gate.
8. Kill 4's margin (+0.006 bp) is smaller than the difference between the per-event cost of a
   30-year and a 20-year event: had every validation event paid the 30-year cost, the mean would be
   −0.001. The pass stands by the letter and carries no information.
9. Amendment 1's diagnostic: 7 kept windows in each sample span a session missing from the grid;
   without them development is +0.94 (t 1.68) and validation +0.05. No gate changes.

`decision.json`, the trial rows and `in_study.toml` agree with the results.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

### 3.1 What the seen data say (H1 net, bp per event)

| period | events | mean (NW t) | median | positive |
|---|---|---|---|---|
| 2010-2011 | 15 | +4.11 (3.25) | +2.17 | 80% |
| 2012-2014 | 33 | +0.84 (0.95) | 0.00 | 52% |
| 2015-2018 | 48 | +0.22 (0.40) | −0.09 | 48% |
| 2019-2022 | 75 | +0.01 (0.01) | −0.61 | 45% |
| 2012-2022 pooled | 156 | +0.25 (0.59) | −0.26 | 47% |

The 95% upper bound of the 2012-2022 mean is about +1.0 bp, so the data do not exclude a small
effect; they give no evidence of one. Each window's mean rests on one event that was a macro shock
to the curve, not a supply story: the window entered on the asset-purchase statement (2010-11-10,
+17.2), the global long-end sell-off of May 2015 (2015-05-14, +12.7) and a CPI day (2022-11-10,
+26.9).

### 3.2 Three ways the registered trade was not the mechanism's best form

Each was declared with a bar before it was computed (seen windows only, H1's events): worth a
registration only if the pooled 2012-2022 net has NW t ≥ 2.0 and both 2015-2018 and 2019-2022 are
positive. All three are to be logged as trials (`AUC-2_work/trials_review.jsonl`).

1. **Exit at the auction, not two hours after it.** The concession should peak at the 13:00 close.
   From 12:59 to 15:00 on auction day the spread gives back 0.22 bp on average (t −2.1 over 171
   events; negative in each of the four periods). With the exit at 12:59: development +1.28 (t
   2.69), 2015-2018 +0.43 (t 0.89), validation +0.19 (t 0.29), pooled 2012-2022 +0.48 (t 1.21). Below
   the bar.
2. **A level-neutral hedge.** With fixed durations the spread loads −0.2 on the level of yields.
   Removing it with a beta estimated on earlier non-auction windows only: 2015-2018 +0.66 gross
   (t 1.14), validation +0.53 (t 0.94), pooled 2012-2022 +0.53 (t 1.45; median +0.05; with a
   shorter minimum history so that 2012-2014 is covered). Not significant.
3. **The nearest clean hedge.** The pre-registration itself quotes that 30-year auctions press
   mainly on the 30-year sector. ZN sits some twenty years down the curve and has its own auction
   inside all 142 thirty-year windows. Short UB against long ZB (30-year events, same window, cost
   about 0.08 bp) has a noise of 2.3 bp an event against 5.5:

   | period | events | net (NW t) | median | positive |
   |---|---|---|---|---|
   | 2010-2011 | 15 | +1.28 (3.10) | +1.46 | 67% |
   | 2012-2014 | 33 | +0.39 (1.44) | +0.28 | 64% |
   | 2015-2018 | 48 | −0.04 (−0.13) | −0.13 | 44% |
   | 2019-2022 | 46 | +1.01 (2.18) | +1.03 | 65% |
   | 2012-2022 pooled | 127 | +0.45 (1.93) | +0.29 | 57% |
   | all seen | 142 | +0.54 (2.47) | +0.33 | 58% |

   This is the only form with a usable signal-to-noise ratio: positive in 10 of 13 years, not
   resting on one event (+0.44, t 2.36 without the best), unchanged by a level adjustment or by its
   own drift. It still misses the bar on both counts (t 1.93; 2015-2018 not positive), and under
   AUC-2's own kill 2 it would be rejected in development. It is one of about ten rules now scored
   on these events, so its t of 2.5 is worth less than it looks. I do not propose it (section 4).

### 3.3 Other versions

- **Post-auction rebound and the full inverted V** (registered secondaries 1 and 2, strongest in
  development). In validation, which the studies computed but did not report: rebound +0.44 (t 0.69,
  43 events), inverted V +0.60 (t 0.44, 41 events; −0.34 without its best event).
- **One day only.** The step into the session before the auction is the one positive step in both
  windows (+0.45 pooled, t 3.2). It is one of five steps looked at, 52% of events are positive, it
  is −0.04 in 2015-2018 (33% positive) and −0.10 for 20-year events. A selected fragment, not a rule.
- **A macro-release filter** (named for round 2) cannot exist: 84 of 96 development windows and 55
  of 75 validation windows contain an employment report or a CPI release, and the split by CPI has
  opposite signs in the two windows.
- **20-year auctions.** No support: −0.57 net, −0.10 gross after the level adjustment, +0.11
  against drift (29 events). The lead came from an unverified blog whose sample (2020-2026) covers
  the holdout, so a 20-year pass there would not be clean either. A 20-year butterfly (ZB against ZN
  and UB) has no development sample at all.
- **New issues only** (four events a year, seen after the fact), **outright** (registered
  secondary 5: noise nearly twice the spread's, development t 0.78), **cash or when-issued** (no
  intraday cash data held; the futures spread already tracks the fitted cash curve with correlation
  0.92-0.95): nothing testable.

### 3.4 Literature and mechanism

Lou, Yan and Zhang (RFS 2013) and NY Fed Staff Report 1188 are cited as the pre-registration
records them (the card's author and the AUC-1 reviewer read the texts). I could not open either
source in this review, so I did not re-verify the table values and none of my conclusions rests on
them. What our own data add:

- The primary-dealer share of 30-year awards in our auction calendar was 48% in 2010-2011, 45% in
  2012-2014, 30% in 2015-2018 and 20% in 2019-2022, while the offering grew from USD 14bn to 21bn.
  The effect fell in 2012, before the dealer share did. So the strong years are better explained by
  the crisis-level curve volatility of 2010-2011 than by dealer capacity alone. A rule conditioned
  on such a state would be chosen after seeing where the profit sits, and would trade rarely.
- The intraday recovery after the results (item 1 of 3.2) agrees with AUC-1 and with the paper's
  intraday pattern: it exists and is about 0.2 bp.

### 3.5 What the registered holdout can and cannot show

Simulation from the seen events' joint distribution of H1 and secondary 6, recentred, with the
holdout's mix (43 thirty-year, 46 twenty-year events):

| true state | gate passes | `validated` (t ≥ 1.0) | t ≥ 2.0 |
|---|---|---|---|
| no effect | 42% | 16% | 2% |
| +0.2 bp net | 60% | 27% | 5% |
| +0.5 bp net | 83% | 53% | 17% |
| +1.0 bp net (2010-2018 size) | 98% | 88% | 57% |
| no effect, drift +0.5 bp per window | 81% | 53% | 17% |
| +1.0 bp effect, drift −0.5 | 85% | 53% | 17% |

The gate separates "the 2010-2018 size is back" from "nothing", and nothing else. It cannot separate
an auction effect from a drift of the spread. I have read no holdout price. From public yields, as
far as I know them, the long end cheapened against the 7- to 10-year sector over 2023-2025 (which
pushes towards a pass) while the hedge leg paid negative carry when the curve was inverted (which
pushes the other way); I cannot sign the net. Measured against the other five-session windows
instead of zero, the comparison has a standard error of about 0.7 bp (my estimate), so even a 1 bp
effect gives t near 1.5.

The AUC-1 review expects this holdout to fail. I do not share that as a prediction: by the letter it
is close to a coin flip, and that is the problem. A pass would not be evidence of an auction effect
and a fail would not be evidence against a 0.5 bp one.

## 4. Recommendation in detail (PASS reason)

1. **After 2011 there is no demonstrated effect in the registered trade.** 156 events, +0.25 bp
   (t 0.6), median negative. The development gate passed on 15 crisis-period events, the later-half
   and validation gates on one event each.
2. **The best form does not clear a bar set in advance.** Fixing the exit, the level exposure or the
   hedge leg each gives about +0.5 bp after 2011, with t between 1.2 and 1.9. The nearest miss (UB
   against ZB) fails the bar I declared and the family's own later-half gate.
3. **The remaining registered step is not informative.** See 3.5. A `validated` reached one time in
   six with no effect, and one time in two with a modest drift, would be a label, not a finding;
   the results audit already objected to exactly this kind of gate.
4. **The prize is small and cannot be confirmed.** At +0.25 to +0.5 bp net and 12-24 events a year
   the registered trade is worth USD 36-140 a trading day at USD 3k DV01, annual Sharpe 0.15-0.45;
   confirming +0.5 bp at t 2 needs about 480 events (20 years). The UB-ZB form would be worth USD
   64-77 a day at USD 3k DV01 (Sharpe 0.7-0.8 in sample, less after selection); its 43 unspent
   events have a standard error of 0.35-0.49 bp, so a true +0.5 gives t near 1.2, and a forward
   confirmation needs 7-10 years.

What follows:

- Remove AUC-2 from `pending_studies.toml`; no Grok or Antigravity study, no round 2. Three
  independent implementations already agree to rounding, so two more cannot change anything.
- Do not run the holdout. Record it in a dated Amendment 2 as stopped for futility, with the reasons
  of 3.5. `decision.json`: stage closed, verdict `watch` by the letter (kills 1-5 passed; holdout
  declared, not run), use none. The page should say in plain words that `watch` here means "passed
  its development gates on 2010-2011 events; not pursued", not "promising". The window stays
  unspent for this family and footprint, which is worth more than a coin-flip label.
- If the orchestrator decides the registration's letter (one holdout run) must be honoured, the only
  acceptable form is one run exactly as written, with an amendment committed first that fixes the
  reading: the letter gives the verdict; use stays none unless H1 beats the other five-session
  windows of the holdout with t ≥ 2 on a standard error that counts the benchmark's own noise;
  30-year and 20-year events, median and share positive reported apart. I advise against this path:
  it spends the one clean window on the noisiest form of the idea.
- Log the reviewer's trials. With AUC-1 (intraday) the auction-pressure family is then closed in
  futures at both horizons; REF-1 and INV-1, the neighbouring supply studies, are already rejected.

## 5. Confidence and what would change my mind

About 90% that the registered trade's true effect today is below the 1 bp an event its gates were
built to detect, and about 70% that it is below 0.5 bp; above 95% that no study we can run in the
next two years would establish an effect of the size that remains plausible (0.25-0.5 bp). The PASS
rests on that last point and on the size of the prize, not on proof that the effect is zero. For the
UB-ZB form I put the chance of a real effect near +0.5 bp at roughly one in three: it is the one
result here I cannot dismiss, and I still judge it not worth a study, because it missed a bar fixed
before it was computed, its clean sample cannot confirm it, and a new registration costs four
studies and a page for a sleeve of that size.

I would look again if:

- the owner decides a small, low-noise calendar sleeve (Sharpe near 0.5 after shrinkage, 12 trades a
  year) is worth one holdout claim. Then the rule to register is UB against ZB around 30-year
  auctions, as its own follow-up, judged once on the 43 unspent events at t ≥ 2 (about one chance
  in five if the effect is real at +0.5 bp, one in forty if it is not). Not H1;
- the primary-dealer share of 30-year awards returned above about 40%, or auctions began to fail
  visibly in a period of crisis-level curve volatility: the 2010-2011 conditions;
- intraday cash or when-issued data arrived, so that the concession of the issue itself could be
  measured against futures;
- an error were found in my re-implementation. It matches two independent studies event by event,
  so I think this unlikely.
