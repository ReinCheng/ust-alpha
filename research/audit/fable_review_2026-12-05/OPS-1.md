# OPS-1: Fable review (2026-12-05)

RECOMMENDATION: KEEP

The round-1 result is correct and causal: I re-ran the study and every headline number came back,
and the verdict (kills 1-3 pass, `watch`) follows the rules. But what is alive is narrower and much
stronger than the review says. Almost all of the evidence is one pair, **UB against ZB on days the
Fed buys the 20-30 year sector**: net +0.233 bp a pair in development (daily t 6.3, 272 pairs) and
+0.288 in validation (t 4.1, 121 pairs). The same pair earns nothing on days the Fed buys another
sector (−0.07 and −0.05), the gain peaks in the minute the operation closes in both windows (11:00,
then 10:30 when the Desk moved the close) and is mostly gone a day later, and it breaks even at a
full tick of cost. The 577 pairs in which another future is bought earn +0.11 (t 1.1) and +0.05
(t 0.65) and would fail kill 1 on their own. Two things follow. First, the sleeve is dormant: the
Fed has run no long-end purchase operations since 2022 (the extract ends there; its later
reserve-management purchases are in bills and short maturities). Second, the current plan sends
the pooled round-1 rule straight to the only clean window, Treasury buybacks, where about four
pairs in five come from sectors with no evidence: by my simulation the registered gate rejects
with 55% probability even if the long-end effect transfers in full. Keep the signal, run round 2
before the holdout (the plan skipped it), and put the long-end rule in the same single holdout run.

## 1. What was tested and the result (short)

- **Rule (H1).** On each New York Fed coupon purchase or sale (par accepted ≥ USD 100 million), map
  the operation's maturity range to the futures whose shortest deliverable lies in it; for each
  such future F hold direction × (long F, short the nearest future G that no operation of the day
  covers), USD 3k DV01 per leg, from the 15:00 mark of the session before to the last minute before
  the operation closes. Decision cost `desk-v1` (four orders), stress `tick-v1`.
- **Windows.** Development 2010-08..2018 (operations 2010-08..2014-10), validation 2019..2022,
  holdout = Treasury buybacks 2024-05-01..2026-11-20 (declared, not run).

| | development | validation |
|---|---|---|
| operation days with a pair / pairs | 515 / 532 | 368 / 452 |
| gross / net bp per pair | +0.268 / **+0.185** | +0.199 / **+0.115** |
| daily NW t of the net (Claude / Codex reading) | 3.61 / 3.65 | 1.76 / 1.67 |
| stress `tick-v1`, net per pair | −0.104 | −0.150 |
| H1 minus matched non-operation days | +0.207 (t 2.34) | +0.126 (t 1.20) |

Claude and Codex trade the same 984 pairs and agree to 0.0001 bp. Kill 1 (development net > 0,
t ≥ 1.5), kill 2 (validation net > 0) and kill 3 (beats matched days in development) pass. Verdict
`watch`, stage *in study*; Grok and Antigravity (L2) and the buyback holdout are pending.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked and found right:

- **Reproduction.** A copy of `claude/study.py` run against the extract returns every number in the
  table above, the six secondaries (S1 +0.738, t 4.82; S2 +0.068, 2.12; S3 +0.069, 2.06; S4 +0.163,
  2.37; S5 −0.031, −1.14; S6 +0.206, 4.03) and the operation accounting (1,592 rows = 935 mapped +
  657 excluded). Scripts and outputs: `OPS-1_work/` (`diag_outputs.txt`).
- **Pre-registration.** Operation filter, sector map (TN from 2016-01-11), hedge choice and ties,
  latest close per future, single-contract legs, marks and fallbacks, fixed durations, windows and
  statistics are implemented as written (`claude/study.py:349-388`, `:402-462`).
- **Causality.** The entry is the last bar starting 14:00-14:59 of the session before; the exit is
  the bar that starts one minute before the close time, so it ends before results are published
  (`claude/study.py:402-411`). Positions come from the operation table alone. Both studies scramble
  later prices and the amounts and show unchanged pairs. No look-ahead in prices.
- **Costs.** Four orders at USD 3k DV01, each at its own root's desk cost; the stress is one tick
  plus USD 2.50 a contract on both legs (`claude/study.py:470-477`, `:540-554`). Correct.
- **Verdict.** Follows the kill rules. `watch` is the right label before a holdout.

Findings (none changes the round-1 verdict; 3, 4 and 5 change what should happen next):

1. **Cost in the power note is wrong by a factor of about 2.4.** `README.md:110` says "Desk cost is
   about 0.2 bp a pair". The cost applied by both studies (gross minus net) is 0.083 bp a pair. The
   kill rules use the cost function, so no verdict moves, but the registration's power note was too
   pessimistic and the card's arithmetic should not be reused.
2. **The schedule look-ahead is real in principle and harmless in size.** The Desk's statement of
   2011-09-21 says the October schedule would be released on Friday 2011-09-30, and operations
   began on 2011-10-03 (read on the New York Fed's site; no clock time is given). So the first
   operation day of a month is entered at about the time the schedule appeared. Without the first
   operation day of each month, development net is +0.175 a pair (t 3.27) and validation +0.158
   (t 2.40); without the first operation day after any gap of three or more sessions, +0.153
   (t 2.93) and +0.143 (t 2.16). UB/ZB alone without both sets: +0.224 (t 5.8) and +0.316 (t 4.2).
   `review_r1.md:70-75` raised the point and could not test it; this closes it.
3. **The review's reading of the result is too general.** `review_r1.md:109-113` says the future
   in the purchased sector richens against its neighbour. Split by purchased future:

   | net bp per pair (t; pairs) | development | validation |
   |---|---|---|
   | UB bought, hedged with ZB | **+0.233** (6.3; 272) | **+0.288** (4.1; 121) |
   | another future bought | +0.109 (1.1; 254) | +0.053 (0.65; 323) |
   | UB/ZB at `tick-v1` | +0.009 (0.2) | +0.126 (1.8) |
   | another future bought, at `tick-v1` | −0.251 (−2.6) | −0.253 (−3.0) |

   (Daily NW t except the last row, which is per pair; 6 and 8 UB pairs with another hedge are in
   neither group.) Without UB the rule fails kill 1 (t 1.11 < 1.5). `review_r1.md:84-87` saw the
   concentration and worried about the fixed-duration hedge; that worry is unfounded (section 3:
   the pair's beta to the outright move is 0.01 and 0.10), but the concentration itself decides
   the holdout design.
4. **The holdout does not match the registered mechanism.** `README.md:18` names a "large
   price-insensitive buyer"; `README.md:71-75` then makes Treasury buybacks the holdout. Treasury's
   buyback FAQ says offers are judged by how close they are to market prices at the close and by
   relative value, and that Treasury may buy less than the maximum or nothing. A buyback null is therefore weak evidence against the Fed
   result (`review_r1.md:132-134` says so itself), yet `README.md:143-145` makes a holdout mean
   ≤ 0 a rejection.
5. **The plan skips round 2.** `review_r1.md:117-134` goes from the brief update to the L2 studies
   to the holdout. `PROCESS.md:82` allows round 2 for Claude and Codex once a rule passes
   development and validation; nothing in the review uses it. The single clean window would be
   spent on the diluted round-1 rule.
6. **Last-trade marks flatter the exit a little.** With the mean of the last five one-minute closes
   at entry and at exit, gross is +0.248 instead of +0.268 in development (UB/ZB +0.277 instead of
   +0.310) and +0.191 instead of +0.199 in validation (UB/ZB +0.326 instead of +0.365). About a
   tenth of the UB/ZB gross sits in the last minutes before the close. No verdict changes.
7. Already recorded and immaterial: the sign slip (`README.md:58`, Amendment 1); eight test-size
   operations of 2016-2017 pass the filter although `README.md:67` says none (6 pairs); the front
   contract is picked from the previous session's full volume (18 pairs); the USD 100 million filter
   reads par accepted. `claude/REPORT.md:7` says "no amendment" because it predates Amendment 1.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**The mechanism is confirmed where the test has power.** Four diagnostics, all on development and
validation (gross bp per pair; UB long, ZB short, fixed clock 11:00 in development and 10:30 in
validation):

| day type (months with ≥ 5 operation days) | development | validation |
|---|---|---|
| Fed buys 20-30y (UB covered, ZB not) | **+0.309** (t 8.3; 270) | **+0.318** (t 4.9; 120) |
| Fed buys another sector (neither covered) | −0.067 (t −1.7; 429) | −0.050 (t −0.8; 187) |
| Fed buys ZB's sector, not UB's | −0.120 (t −1.1; 45) | −0.018 (t −0.1; 70) |
| no coupon operation | −0.019 (t −0.3; 297) | −0.048 (t −0.9; 262) |
| purchase day minus other-sector day | +0.376 (t 6.9) | +0.368 (t 3.8) |

- **Not a hedge-ratio effect.** The pair's beta to the average outright move of its two legs is 0.01
  (development) and 0.10 (validation); the beta-adjusted purchase-day mean is +0.305 (t 8.2) and
  +0.268 (t 5.3).
- **Timing is that of price pressure.** Cumulative UB/ZB gross from the entry mark, development
  (267 pairs closing at 11:00): +0.06 at 03:00, +0.16 at 08:00, +0.21 at 09:00, +0.20 at 10:15,
  **+0.31 at 11:00**, +0.25 at 11:30, +0.17 at the 15:00 mark, +0.06 at 11:00 the next session.
  Validation (96 pairs closing at 10:30): +0.30 at 09:00, +0.32 at 10:15, **+0.43 at 10:30**, +0.37
  at 11:00, +0.29 at the 15:00 mark, +0.16 the next morning. The peak moved with the close time.
- **Not a calendar artefact.** Positive on every weekday and in every quarter of the month in
  development (each t ≥ 2.7), in every year 2011-2014 and in both 2020 and 2021 (+0.34, +0.35).
  Without 2021 the validation UB/ZB net is +0.301 (t 2.9); the pooled rule's dependence on 2021
  (t 0.32 without it) is a property of the other pairs.
- **The entry is not late.** UB/ZB does not move in the session before the entry (−0.06, t −1.1;
  −0.05, t −0.6).

**Why the long end, and what the literature adds that the studies missed.**

- **The Desk did not buy the cheapest-to-deliver.** The New York Fed's purchase FAQs (2010-12-20
  version; the 2011-10-19 Maturity Extension version; later versions) say the Desk refrains from
  buying securities "cheapest to deliver into active Treasury futures contracts"; a later FAQ
  records one exception, 2020-03-13..04-17. Neither study nor the review mentions it. A future
  therefore feels a purchase only through substitutes, so D'Amico and King's 3.5 bp (verified:
  FEDS 2010-52 abstract) is not a number a future can inherit; about a tenth of it, which is what
  UB/ZB shows, is a reasonable ceiling.
- **Dose is duration, not par.** The 2010 programme put 4% of purchases in 17-30 years; the
  Maturity Extension Program put 29% in 20-30 years (both read in the FAQs). A USD 1.5-2 billion
  20-30 year operation is several times the DV01 of a belly operation of the same par, and UB is
  its natural hedge. Within UB the response to par is flat, but the operations span only USD
  1.25-1.9 billion.
- **Flow effects elsewhere faded.** Kandrac and Schlusche (Economics Letters 121(2), 2013;
  abstract verified) find flow effects only in the early programmes, and small. Our belly pairs
  agree: +0.43 net (t 2.2, 93 pairs) in 2010-08..2011-09, then −0.11 and −0.05 in the Maturity
  Extension Program and QE3, +0.07 in 2020-05..2022. Staff Report 1183 (verified: February 2026,
  "Open-Ended Treasury Purchases") finds flow effects significant in the market-functioning phase.
- **Power, not only size, separates the pairs.** The UB/ZB pair has a standard deviation of 0.62 bp
  in development (0.90 in validation); the others 1.0-3.1 bp. Pairs on other futures are positive
  before costs in both windows (+0.20, daily t 2.0; +0.14, t 1.7), so the effect may be general
  but is too small against their noise and cost.

**Versions not tested** (each has a reason that does not come from the failed parts):

1. **Equal risk instead of equal DV01.** USD 3k DV01 a leg treats a 2s5s pair (sd 3.1 bp) and the
   bond pair (0.62 bp) as the same bet. Sizing each pair by the inverse of its own trailing
   volatility on non-operation days is standard and causal.
2. **The long-end sleeve alone** (operations covering UB, hedge ZB). Chosen by development alone:
   daily t 6.3 against 1.1 for the rest; validation then confirms it out of sample.
3. **The fade after the close.** Registered S3 stops at the same day's 15:00 mark (+0.069, t 2.06).
   The path above says most of the give-back comes later. I saw this on both windows, so it is
   exploratory: only the holdout or a forward test can confirm it.
4. **Announced amounts** for sizing (S4 used par accepted, known after the close). Not in the
   extract; needs the Desk's archived schedules.
5. **Execution as one instrument.** CME lists a bond/ultra-bond inter-commodity spread (ratios vary
   by listing month; check before use). UB/ZB is the only part of H1 that survives a tick.

Checked here and not worth pursuing: an earlier entry (pairs other than UB/ZB gained +0.42, t 3.8,
in the session before the entry in development, all of it in 2010-2012; −0.01 in validation); a
duration-matched hedge ratio (beta is already near zero); sales (15 pairs).

**The buyback holdout as designed.** Public facts (Treasury FAQ and refunding statements; not
price data): the cheapest-to-deliver and on-the-run issues are excluded; the buyer is price
sensitive; the 20-30 year bucket was bought, as reported, twice a quarter until 2025-08-13 and four
times after, up to USD 2 billion each. My estimate is about 145 mapped pairs in the window, about
30 of them UB/ZB. Simulating the registered gate from the empirical pair noise and the applied costs
(20,000 draws; `OPS-1_work/diag4.py`):

| true effect on buyback days (gross bp) | pooled H1: reject / watch / validated | UB/ZB alone: net t ≥ 1 |
|---|---|---|
| none | 78% / 18% / 4% | 6% |
| UB/ZB at full size (0.33), others none | **55%** / 32% / 13% | 83% |
| UB/ZB at half size, others none | 66% / 26% / 7% | 38% |
| every pair at the validation mean (0.20) | 15% / 33% / 53% | 49% |

The pooled test barely separates "nothing" from "the long-end effect transfers in full". The
long-end test does, if the effect is near its Fed size; at half size nothing we hold can see it.

## 4. Recommendation in detail (KEEP: next step and what is wrong with the current plan)

1. **L2 studies (Grok, Antigravity): go ahead, with three reports added to the brief** as a dated
   amendment (reports, not gates; no rule change): results by purchased future with pair-level and
   daily t; the same pair on other-sector operation days; the cumulative path at fixed clocks to
   the next session's 15:00 mark. A third and fourth copy of a deterministic rule on the same
   extract adds little (the first two agree to four decimals); independent recomputation of my
   diagnostics adds a lot, because they are one reviewer's scripts.
2. **Round 2 before the holdout (Claude and Codex; `PROCESS.md:82`).** Variants declared before
   scoring, chosen on development only, validation as veto, Holm across them, `tick-v1` beside
   every number: (a) the long-end sleeve; (b) risk-weighted H1 (weights from the previous 60
   non-operation sessions, clipped to 0.25-2); (c) the chosen rule plus a fade from the close to
   the next session's 15:00 mark. Record that validation by future was already published in both
   round-1 reports and read by this review, so validation is `seen` for these cuts.
3. **One holdout claim for two rules.** A window spent under one ID is spent for the family
   (`PROCESS.md` section 4), so the round-2 rule must be registered before the buyback run and
   scored in the same claim as the registered H1. H1 keeps its frozen gate (`README.md:143-145`);
   the round-2 rule gets its own ID and gate, with the power table above in the plan. The plan
   should also fix, from Treasury's public documents only, the buyback close time used as the exit
   and confirm that the bucket is known by 15:00 the day before (Treasury says the preliminary
   announcement is generally released at least one business day ahead).
4. **Record what each outcome means before the run.** A pooled rejection closes the pooled rule for
   buybacks, as registered. It does not test the Fed-operation result. Whatever the buybacks show,
   set `use` to forward watch for the long-end rule on Fed operations: paper-trade it from the day
   the Desk next publishes a coupon-purchase schedule that covers 20-30 years. That is the only
   clean test of the finding that matters.
5. **Keep expectations small.** At USD 3k DV01 a leg the long-end sleeve earned about USD 74k and
   71k net in 2012 and 2013 and about USD 45k in each of 2020 and 2021, and nothing in the years
   without purchases. On buybacks, about 16 long-end operations a year at the full Fed-era
   edge is about USD 11k a year. The value is an option on the next purchase programme, when it
   would be one of the cleanest sleeves in the library (per-trade Sharpe about 0.3-0.5 on 55-95
   trades a year). Do not size it up on the buyback result.

Windows already read: development and validation (Claude, Codex, this review). Never read with
operation or buyback conditioning: 2024-05-01..2026-11-20 (prior exposure as listed in
`README.md`, section 2). 2023-01..2024-04 has no operations.

## 5. Confidence and what would change my mind

- **High (about 90%)** that the round-1 numbers are right and that UB richened against ZB into the
  Fed's 20-30 year operations in 2011-2022: two windows, a placebo on other-sector days, a peak
  that follows the close time.
- **Low (about 30%)** that it transfers to buybacks at a size that clears the desk cost: the buyer
  is price sensitive, the long-end market is several times larger than in 2012, and the cash
  evidence in the repository's literature note (Zhou, IMF WP 2025/088; not re-read by me) is a few
  cents on listed issues.
- **To PASS:** an L2 study finds a shared input error (sector map, operation table, front choice)
  that removes the UB/ZB result; or the owner decides a dormant sleeve is not worth a queue slot,
  in which case close it as `watch`, dormant, without spending the holdout, rather than reject it.
- **To upgrade:** UB/ZB net t ≥ 1 on buybacks, or a forward record on a new Fed programme.
- **Not verified:** actual cheapest-to-deliver maturities (the studies use the shortest
  deliverable), schedule release clock times, the buyback count by bucket (my estimate from the
  published frequencies), and fills at the close (bars only, no quotes).

Sources read for this review: New York Fed purchase FAQs (2010-12-20, 2011-10-19 and later
versions) and the 2011-09-21 operating policy statement; New York Fed Staff Report 1183; Federal
Reserve FEDS 2010-52 (abstract); Kandrac and Schlusche (2013, abstract); Treasury buyback FAQ;
Treasury's July 2025 refunding changes as reported; CME inter-commodity spread ratio sheets.
