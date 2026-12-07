# EQS-1: Fable review (2026-12-05)

RECOMMENDATION: KEEP

The round-1 result is computed correctly: I re-ran both studies (zero differences) and rebuilt H1
from the pre-registration in my own code (same 40 tranches, +0.521 bp a book month in development,
NW t 2.43; +0.645 in validation, t 1.42). The code is causal and the verdict (`watch`, use none)
follows the frozen kill rules. But the pass says less than it seems. Kill criteria 1 and 3 test
whether being long these contracts made money, not whether equity falls told us when to be long: the
same exposure placed at random among the gate-on months passes all three kills 19% of the time (the
pre-registration says about 3%). What isolates the signal is the contrast with that random-timing
long: +0.31 bp a month in development (NW t 2.0, permutation p about 0.04), +0.27 in validation
(t 1.0, p 0.19), and exactly zero in validation without the February 2020 tranche. In the regime the
rule would be used in (policy rate above 1%) all the timing evidence is one episode, the fourth
quarter of 2018. So the evidence that the signal adds anything is about p 0.05, from development
only. I keep it because that evidence, although thin, has the sign and size of a thirty-year
published result (Schmeling, Schrimpf and Steffensen), nothing has failed, and carrying it costs one
decision a month. The plan needs four changes: do not let the partly exposed holdout promote it (its
gate cannot tell the signal from a long position), add the timing contrast to the holdout plan before
any holdout price is read, start the forward ledger this month, and run the one study that has real
power and was never run: the same frozen rule on 1990-2008, the regime that matters, on the Fed's
yield-curve data we already hold.

## 1. What was tested and the result (short)

- **Rule (H1).** At 15:00 New York on the last session of each month: if ES fell over the month
  (returns of the two sessions around every FOMC statement removed) and the inflation gate G2 is
  on, buy the STIR contract about four quarters out (eight quarters out when EFFR is below 1.00%),
  weight min(fall / 10%, 1) / 3 units, hold three months. Eurodollar (GE) to 2022-03, SR3 after.
  1 unit = USD 3k DV01. Cost `tick-v1`. G2 is off when core CPI is above 3% and either rising or the
  Fed raised rates in the last 183 days.
- **Windows.** Development 2010-07..2018-12 (102 decisions), validation 2019-01..2022-09 (45),
  holdout 2023-01..2026-08 (declared, not run, labelled partly exposed), forward from 2026-12.
- **Result, both studies identical.**

  | | development | validation |
  |---|---|---|
  | tranches (four quarters out / routed eight quarters) | 32 (5 / 27), all GE | 8 (5 / 3), all GE |
  | mean net per book month (USD) | +0.521 bp (1,562) | +0.645 bp (1,936) |
  | NW t / annual Sharpe | 2.43 / 0.79 | 1.42 / 0.70 |
  | unconditional long, net per unit-month (H1) | 2.42 (5.97) | 5.89 (10.16) |
  | without the best tranche | +0.415 | +0.225 |

- **Gates.** Kill 1 (development mean > 0, NW t ≥ 1.5), kill 2 (H1 per unit-month above the
  unconditional long) and kill 3 (validation mean > 0) pass; caps 4-6 are not triggered. Decision:
  stage *in study*, verdict `watch`, use none; next by the plan: Grok and Antigravity (L2), optional
  round 2, one holdout run, then the forward window.

## 2. Verification (errors found, with file:line; effect on verdict)

**What I checked and found correct.**

- **Reproduction.** Both `study.py` files re-run unchanged against the frozen extract: Claude 1,098
  result fields, Codex 4,612, zero differences; `events.csv` byte-identical in both; `book.csv`
  identical (Codex's differs only by the stress column removed at intake).
- **Independent rebuild** (`EQS-1_work/indep.py`, written from README definitions 1-13 without either
  study's code): 102 / 45 decisions, 19 / 14 gate-on decisions at EFFR ≥ 1.00, 32 / 8 tranches,
  exposure 9.081 / 2.985 unit-months, H1 +0.5208 (NW t 2.429) and +0.6453 (t 1.418), benchmark (b)
  +2.378 a month, 2.424 per unit-month. Three implementations now agree to the last digit.
- **Order.** The pre-registration commit (95d9588, 14:01:48) precedes the dispatch log line (14:01,
  "pushed") and Codex's run folder (14:02:52); results were committed at 23:40. Rule M7 is met.
- **Causality.** No look-ahead found.
  - Six decision sessions lose their own return because a statement falls on the next session; all
    six are scheduled meetings, known in advance. None of the eight unscheduled statements removes a
    session dated before it was known (`checks_b.json`).
  - EFFR is dated strictly before the decision, CPI is the reference month two months back, hikes
    count only when already effective. The contract is chosen from definitions alive on the day.
  - Signal and entry share the 15:00 mark; the 14:29 signal gives the same result (0.511, t 2.38).
- **Kill rules.** Applied as written. The verdict by rule is `watch`, as recorded.

**Errors and weaknesses.** None changes the round-1 verdict.

1. **Decision cost uses the wrong tick** (`claude/study.py:471` and `:689-693`;
   `codex/study.py:949-952`; source: `src/ustalpha/data/reference.py:63` keeps the last tick seen
   for each id and symbol, which for an expired Eurodollar contract is the finer tick it had as the
   nearest contract).
   - All 40 entries are charged 0.0025 (0.35 bp per unit of weight). CME's Eurodollar tick was 0.005
     for every month except the nearest (CME's "Eurodollar futures: foundational concepts" guide, as
     quoted in search results; the PDF itself did not load today). `PROCESS.md` section 3 says the
     tick "on the trade date", so the decision cost is 0.6 bp.
   - `README.md:501-502` (Amendment 1, item 5), written after the results, keeps 0.0025 as the
     decision cost and calls 0.005 a stress. That is the cheaper reading chosen after the fact.
   - Effect: development +0.514 (t 2.41), validation +0.640, stress +0.506. No gate moves. The
     0.005 figures should be the numbers of record.
2. **The pre-registered false-pass rate is wrong by a factor of six** (`README.md:353`: "under no
   effect, the chance of passing kills 1-3 is about 3%").
   - That figure assumes a long position earns zero. It does not: the contracts carried a known
     premium (item 3 of section 3). I re-assigned H1's weights at random among the gate-on decisions
     of each window, 20,000 times, and applied the three kills to each draw: kill 1 passes 21%,
     kill 2 49%, kill 3 91%, all three **19%** (`checks_c.json`).
   - Kills 1 and 3 therefore test "long STIR made money", and kill 2 is a coin flip without timing.
     The pass is weaker evidence than the registration implied. The verdict by rule is unchanged.
3. **The review's contrast with the rally rule understates the signal** (`review_r1.md:175-176`,
   "H1 − (c) is +0.16 (t 0.53)"). Rule (c) holds 18.2 unit-months against H1's 9.1, so the
   difference of book means compares unequal positions. Per unit of exposure it is 18.2 bp against
   6.5 bp per tranche-unit. The fair test is the random-timing contrast in section 3.
4. **The review places the development evidence in the wrong leg** (`review_r1.md:139-142` and
   `:218`). The routed zero-lower-bound leg has the book t (2.14), but most of that is premium: its
   timing contrast is +0.14 (t 1.2, p 0.17). The timing evidence sits in the five 2018 tranches
   (+0.20, t 1.9, p 0.013), which are one episode.
5. **The review's reading of validation is too kind** (`review_r1.md:124-126`). Without the
   2020-02-28 tranche the mean is +0.225, but random timing with the remaining weights earns +0.231.
   Outside one tranche validation shows no effect of the signal at all (p 0.44).
6. **Stale timestamp** (`research/signals/pending_studies.toml:13`): the comment dated "13:40" says
   EQS-1 "passed round 1", twenty minutes before its pre-registration commit. The words were added
   at 23:40 to an older line. Cosmetic, but it reads as results before registration; fix the time.
7. **Small.** `decision.json` quotes 5.97 where the studies print 5.965 and 5.96. Claude's S5 (ZT)
   enters one validation tranche a session late; Amendment 1 already fixes the rule.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

All figures in this section are mine (`EQS-1_work/checks_a.json` to `checks_e.json`), on development
and validation only, and are descriptions, not new candidates. "Timing contrast" means the H1 book
minus the same total exposure spread evenly over the gate-on decisions of the window; p is the
one-sided share of 20,000 random re-assignments of H1's weights that earn at least as much.

1. **Signal or long position.** bp per book month.

   | | development | validation |
   |---|---|---|
   | H1 gross | 0.531 | 0.653 |
   | same exposure at random dates | 0.22 | 0.38 |
   | **timing contrast (NW t; p)** | **+0.309 (1.98; 0.04)** | **+0.271 (0.99; 0.19)** |
   | p when weights stay inside their regime (routed or not) | 0.023 | 0.34 |
   | without the best tranche (p) | 0.087 | 0.44 |
   | with the paper's own full-month signal (S6) | +0.185 (1.22; 0.16) | +0.192 (0.74; 0.28) |
   | zero-lower-bound routed leg | +0.138 (1.20; 0.17), 27 tranches | +0.065 (1.38; 0.05), 3 tranches |
   | EFFR ≥ 1.00 leg | +0.204 (1.86; 0.013), 5 tranches, all 2018 | +0.055 (0.23; 0.40), 5 tranches |

   - About 40% of the development profit is what any long position of that size earned.
   - The signal's own contribution is significant at about 5% in development and not in validation.
   - It needs the FOMC-day exclusion: with the paper's definition the contrast is t 1.2.
   - In validation at EFFR ≥ 1.00 every long made money (rates fell through 2019 and March 2020): a
     long entered at any gate-on month earned 40 bp a quarter per unit, H1's tranches 44.
2. **Use regime.** Pooling the 33 gate-on months with EFFR ≥ 1.00 (2017-06..2020-02, across both
   windows, description only): the three-month fall in the rate averaged 26.8 bp after the 10 down
   months and 6.4 bp after the 23 others (p 0.11). That is the whole record for the regime the rule
   would trade in, and it is two episodes: late 2018 and early 2020.
3. **Roll-down.** In development 65% of H1's gross (36.1 of 55.2 bp) is the slope of the curve at
   entry: the contract one quarter nearer traded 12 bp higher on average, so the position earned that
   if nothing moved. Net of it the book mean is +0.17 bp a month (t 0.9). In the use regime there is
   no such cushion: at the validation tranches with EFFR ≥ 1.00 the slope was −10 bp a quarter.
   The development Sharpe of 0.8 will not carry over.
4. **Speed.** The effect arrives in the first month and then stops. Gross per unit by month of the
   hold: 12.0, 5.8, 0.4 bp in development, against 2.6, 2.3, 2.7 for all gate-on months; 22.3, 0.1,
   8.4 against 6.6, 6.1, 5.4 in validation.
   - Timing contrast of the first month alone, at the weights of the registered one-month secondary
     S3: +0.83 (t 2.3, p 0.007) in development and +1.04 (t 1.0, p 0.04) in validation. Months two
     and three: +0.04 (p 0.38) and −0.06.
   - In development this does not rest on the famous episodes: without the three 2018 Q4 tranches
     p 0.007, also without 2015-12 p 0.03. In validation it is 2020-02 alone (p 0.44 without it).
   - So the three-month hold triples the time in the market for no added signal. The one-month hold
     is the better form. It was registered as a secondary and missed Holm (p 0.056), and I found the
     pattern after seeing results, so it cannot replace H1. It can be tracked beside it.
5. **Dose.** The registration sizes by the fall. Development does not show it: by thirds of the fall
   (0.8%, 2.4%, 5.5%) the rate fell 12, 16 and 15 bp. Each mean is ± 9 bp, so this rejects nothing,
   but the mechanism (large rare shocks) is not what the sample displays: small dips work as well.
6. **Not momentum.** Down months for stocks are up months for the contract (correlation −0.19), so
   this could have been trend-following in rates, which TSM-1 rejected. It is not: the contract's own
   move in month m predicts nothing (t 0.5), and the equity slope keeps its size beside it (−2.9 bp
   per 1% fall, t −1.8; alone −3.1, t −2.0).
7. **G2** cannot be judged on any data read so far. It is inert in development and was written
   knowing what it removes from validation (the registration says so). Without it validation loses.
8. **Literature.**
   - Schmeling, Schrimpf and Steffensen (BIS Working Paper 996; abstract re-read today): excess
     returns on money-market instruments are expectation errors, because investors underestimate how
     much the central bank eases after rare large negative shocks. Their evidence is 1990-2021,
     held to maturity. Our 2.6-3.1 bp per 1% fall in three months is the size of their twelve-month
     slope (3.45, as the README reads their Table 5; I did not re-read the tables), so the size is
     plausible only if the revision is fast, which item 4 supports.
   - Bauer and Swanson, "A Reassessment of Monetary Policy Surprises and High-Frequency
     Identification" (NBER WP 29939; abstract read today): policy surprises are predictable from
     public data before the announcement. My memory that the stock market is among their predictors
     was not re-checked today.
   - The 2022 regime change (Bauer, Pflueger and Sunderam, cited in the README) is the main reason to
     doubt that a 1990-2021 result still holds; only new data answer that.
   - **What the study missed:** the literature's evidence, and all the months with the policy rate
     above 1% and a normal curve, lie before 2010. The project holds the Federal Reserve's fitted
     Treasury curve from 1961 (`data/curves/feds200628.csv`, used for SEAS-3's replication) and core
     CPI from 1957. The same rule can be run on 1990-2008. Card 39 did not propose it.
9. **Cost and execution** are not the issue: about 0.01-0.02 bp a book month against 0.5. ZT at the
   desk cost (S5) shows the same sign (+0.22, t 1.7), so the desk's own instrument could carry it.
10. **Portfolio role.** It is not the hedge the card hoped for: correlation with FOMC-1 and EOM-1 is
    +0.1 to +0.4, because all three are long duration.

## 4. Recommendation in detail (KEEP: next steps and what is wrong with the plan)

**Status.** `watch`, use none, is right and should not rise on anything available before 2028. Size
for planning: the signal's own part is about 0.3 bp a month per unit (about USD 930 a month, USD 45 a
trading day, at a 1-unit cap). The published USD 1,562 a month includes the zero-lower-bound premium
and should not be used for the regime ahead.

**What is wrong with the current plan, in order of importance.**

1. **The holdout cannot do what the plan asks of it.**
   - Its gate is the sign of the book mean (then NW t ≥ 1.0 for `validated`). Item 2 of section 2
     shows that a long position with no timing passes such a gate most of the time when rates fell
     (91% in validation).
   - It is not blind. I have read no holdout data, but like the author I know the public history:
     2023 is gated off; the largest gate-on down month, April 2024, was followed by a large fall in
     one-year-forward rates into the September 2024 cut; March 2025 is gated off; the other down
     months I recall are small. The likely outcome is validation again: a positive mean on one known
     tranche.
   - **Fix, before any holdout price is read:** a dated amendment that only tightens. (a) The
     holdout plan reports the timing contrast with its permutation p, for H1 and for S3, and the book
     net of entry roll-down. (b) `validated` needs the registered conditions **and** a timing
     contrast above zero; otherwise `watch`. (c) Reject stays as registered (mean net ≤ 0). (d) G2
     with first-release CPI beside, as the review already asks.
2. **Grok and Antigravity add no evidence here.** The rule is deterministic and three
   implementations agree to the digit. `PROCESS.md` 2a requires the two studies before the holdout,
   so they run, but EQS-1 should not sit ahead of other signals in their queue.
3. **No round 2.** Nothing can be chosen on development now that is not chosen from results already
   seen (items 4 and 5 of section 3 are exactly that kind of finding). H1 stays frozen; S3 stays a
   secondary.
4. **Start the forward ledger now.** The first forward decision is the last ES session of December
   2026. Record on the day: the signal, the gate inputs as published that day, the SR3 contract and
   its 15:00 mark, H1 and S3 side by side, and the even-exposure benchmark. With about eight tranches
   in two years the forward window can show a sign, not a t.
5. **Cost of record.** Use the 0.005 tick (item 1 of section 2) and fix the reference builder.

**The study worth adding: EQS-1 on 1990-2008 (L0, pre-registered, before or beside the holdout).**

- **Hypothesis and mechanism.** Unchanged: after a month in which stocks fell, the rate expected
  about a year ahead falls over the next months by more than it does at other times.
- **Rule.** H1 as frozen, one decision each month end: same signal with S&P 500 index daily closes
  in place of ES, same FOMC-day exclusion (meeting and decision dates from the Federal Reserve's
  historical calendar; the registration must say what replaces a statement before 1994), same G1
  and G2, same weights, three-month hold. Target: the fitted instantaneous forward rate for the date
  15 months ahead at entry, read again three months later at 12 months (27 and 24 months when EFFR
  is below 1.00%), so the position ages like a futures contract and includes roll-down. S3
  (one-month hold) as the single secondary.
- **Data.** Held: the fitted curve and core CPI. To fetch, all public and free: S&P 500 daily closes,
  the daily funds rate and target changes before 2008, FOMC dates before 2010.
- **Windows.** Decisions 1990-01..2008-09 (exits by 2008-12). No study here has read any of it; the
  paper's own sample covers it, so a positive sign is expected and is not a discovery. Already read
  for this family: development and validation of the futures sample (2010-07..2022-09), in detail,
  by two studies and this review. Untouched: the 2023-2026 holdout and the forward window.
- **Statistic and gates, fixed before any yield is read.** Primary: the timing contrast with its
  permutation p. Close EQS-1 if it is ≤ 0. Call it support if it is above zero with p ≤ 0.10.
  Report beside it, never as gates: G2-on against G2-off months (the first test of G2 on data its
  author did not know: 1990 and 1994-95 switch it off), the first month against months two and
  three, and thirds of the fall.
- **Size against cost.** At the development slope (2.6-3.1 bp per 1% fall) a tranche earns about
  18 bp per unit of weight before costs, against 0.6 bp (`tick-v1`) or about 0.1 bp of yield a round
  trip in ZT. Cost does not decide this study.
- **Power.** About 225 decisions and 80 tranches, eight times the tranches at EFFR ≥ 1.00 in
  everything read so far. Rates moved about three times as much a month then, so the smallest
  detectable slope is about 2.3 bp per 1% fall at t 1.5: power near one half at our estimate, more
  if the effect scales with volatility. The test is informative both ways: a contrast at or below
  zero has about a 5% chance if the development effect is real and 50% if there is none.
- **Guard against mining.** One frozen rule and one secondary, both registered before this review;
  no parameter is set on the new sample; the patterns found in section 3 enter only as reported
  lines; two agents run it once from one brief.

## 5. Confidence and what would change my mind

- **High** that the numbers are right (two re-runs, one independent rebuild) and that the code is
  causal.
- **High** that the round-1 gates overstate the evidence: the 19% random-timing pass rate and the
  validation result without February 2020 are direct calculations.
- **Moderate** that the signal is real: about 60%. For: a published thirty-year result, the right
  sign in both windows, a first-month effect in development that survives dropping the famous
  episodes, and it is not rate momentum. Against: p about 0.05 on one window, t 1.2 with the paper's
  own signal, no dose-response, one episode in the use regime, and a policy regime since 2022 in
  which the Fed has answered inflation first.
- **Low** that it matters much for the target even if real: about USD 45 a day per unit from the
  signal itself, positively correlated with the two calendar sleeves. Its case is depth (STIR can
  be sized up) and its payoff in sharp sell-offs.
- **I would move to PASS** if the 1990-2008 timing contrast is at or below zero, or if the holdout
  book mean is at or below zero (the registered reject), or if the forward window's first eight
  tranches show a negative timing contrast.
- **I would support `forward watch` at a small weight** if 1990-2008 shows a positive contrast with
  p ≤ 0.10 in the G2-on months and the holdout contrast is positive. Nothing before the forward
  window justifies more than that.
- **Limits of this review.** My section 3 adds about thirty descriptive cuts to a family that
  already had 21-23 trials; none is a candidate. The power figures for 1990-2008 are rough (rate
  volatility from memory, not from the file, which I did not open). The CME tick rule is quoted from
  a search excerpt, not from the rulebook.
