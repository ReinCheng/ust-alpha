# VOL-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and reproducible, and no further study is worth running. The rule earned
about +3.2 bp of yield a trade in development (Newey-West t 1.23 against a gate of 1.5), which is
almost exactly what the source paper implies for this form of the signal; the gate could not be
passed by an effect of that size. The study did not test the paper's best-supported form (skewness
orthogonal to the yield curve, three-month horizon, linear position), and that form is a
genuinely different bet in our data. But the paper's own numbers cap it at an annual Sharpe of about
0.3 to 0.45 in sample, our development and validation months are the paper's sample (not new
evidence), and only 46 months are clean. A study of the best form would reject a true effect of the
paper's size about nine times in ten, and a single holdout run would pass a true effect about one
time in three against one in six for no effect. Neither outcome would change a decision. Close it,
cancel the Grok and Antigravity studies still owed, and leave the option-conditioned holdout
unspent.

## 1. What was tested and the result (short)

Rule (pre-registered 2026-12-03; three round-1 studies): at 15:00 New York on each month's
last trading day, ISK = minus the 25-delta risk reversal of the OZN expiry nearest 30 days (14-60),
five-day mean of settlements available by 14:59, expanding z-score (24 months of history). Short ZN
if z ≥ +0.84, long if z ≤ −0.84, hold to the next month-end 15:00. Decision cost `desk-v1` at USD 3k
DV01 per order. Development 2012-07..2018-12 (by entry month, after the 24-month warm-up),
validation 2019-01..2022-11, holdout 2023-01..2026-10 (declared, removed from the extract, not run).

| | Claude | Codex | claude-b |
|---|---|---|---|
| H1 development, net bp a trade (NW t) [trades] | +3.20 (1.23) [39] | +2.32 (0.82) [36 of 39 priced] | +3.23 (1.25) [39] |
| H1 validation | +2.24 (0.47) [17] | +2.32 (0.55) [10 of 17] | −3.06 (−0.85) [15 of 17] |
| Kill 1 (development net ≤ 0 or t < 1.5) | fires | fires | fires |

Verdict in the repository: rejected, use none, stage *in review* until Grok and Antigravity report;
no round 2; holdout unspent. Six registered secondaries: none robust after Holm (the one that
passed, S4 in Claude's study, is a threshold artefact: t 3.23 against 1.22 and 1.58 in the other two
constructions).

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked (scripts and outputs in `VOL-1_work/`):

- **Reproduction.** A copy of `claude/study.py` run against the extract writes `results.json` and
  `trades.csv` identical to the committed files (`claude_rerun/`).
- **Three independent ledgers agree** (`compare_ledgers.py`). Claude and Codex: 125 months, largest
  z difference 0.00005, no position differs. Claude and claude-b: the same side on all 54 common
  trades. Per-trade gross agrees within 0.41 bp (Claude and Codex, 46 trades) and 0.57 bp (Claude
  and claude-b, 54 trades; correlation 0.9999). The disagreement between studies is only which
  trades each could price.
- **Causality.** The option signal uses rows with `available_at` ≤ 14:59 New York on the decision
  day (`claude/study.py:157`); the z-score uses earlier months only (`:162-174`). Codex and claude-b
  each ran a corruption test of later rows and prices and found no change. `available_at` (17:00 UTC
  the next calendar day) is later than CME publishes settlements, so the signal is conservative. No
  look-ahead in the signal.
- **Costs.** Desk cost at USD 3k per order, two orders a trade and two per roll
  (`claude/study.py:329`); stress as registered (`:314-316`, `:330`). Correct. Cost is about 0.1 bp
  against a gross of about 3 bp a trade: it plays no part in the result.
- **Kill rule.** Development t 1.23, 0.82 and 1.25 are below 1.5; kill 1 fires in all three. The
  verdict follows the registered rule.
- **Marks** (`check_marks.py`). Every month-end has a mark. Six month-end marks do not come from the
  15:00 bar; three are used in H1 trades (2013-11-29 and 2014-11-28, early closes, 13:14; 2021-05-31,
  the Memorial Day session, 12:59). The five option rows used on each of those days were available
  one to two days before the mark (`check_early_close.py`). The two exactly-zero monthly returns in
  the ledger (2017-02, 2017-11 entries) are real (claude-b has −0.2 and −0.4 bp with the 14:59
  close); both months are flat in H1.

Errors and weaknesses. None changes the verdict.

1. `README.md:14-15` (lineage) misstates the paper. It says ISK "predicts Treasury excess returns
   over one to three months (... t -2.83 full sample, -2.40 in 2010-2021)". In the paper (NBER
   working paper 28954, December 2021 revision, Tables 4 and B.2, which I read; I could not open the
   typeset Journal of Finance article) both t-statistics are for **three-month** returns **with the
   level, slope and curvature of the yield curve as controls** (−0.34, s.e. 0.12; post-crisis −0.24,
   s.e. 0.10). ISK alone gives −0.19, s.e. 0.10 (t about −1.9), R² 0.02, which the authors call
   "marginally significant". There is no one-month regression. Effect on the verdict: none. Effect on
   the reading: H1 tested the paper's weak form at a third of its horizon (section 3).
2. `claude/study.py:426` and `:455-463` compute, save and print validation for all six secondaries
   (the pre-registration, `README.md` section 5, makes them development-only). `review_r1.md:45-47`
   and `:73-74` record the window as no longer blind "for residualised-skew (S4-type) rules". That
   is too narrow: S2 (always in, validation +4.66, t 1.44) and S3 (three-month tranches, +3.29,
   t 2.14) were printed and saved too. Validation is not blind for any registered form of this
   signal.
3. `claude/study.py:177-191`: the S4 residual is fitted on months up to **and including** the
   decision month. Not look-ahead, but it is what produced t 3.23; the out-of-sample residual
   (Codex, claude-b) gives 1.22 and 1.58. Already recorded in the review.
4. `claude/study.py:89-90` and `:94-104` choose the entry contract and the roll day from the **next**
   session's front. The front in the extract is volume-based, so the switch is known only after
   the fact. This is a one-session look-ahead in contract choice, not in direction; the per-trade
   difference from claude-b, which rolls on first notice, is at most 0.57 bp.
5. `claude/study.py:63-68`: the mark is the open of the 15:00 bar (not the 14:59 close of `PROCESS.md`
   section 2b, which was written later) and the fallback has no staleness limit. Effect: one tick
   on normal days; three early-close marks listed above.
6. claude-b excludes the 2020-01 and 2020-02 entries (`claude-b/study.py:43` and `:127`, a 30-minute
   staleness rule on a vendor-degraded day), which turns its validation mean negative. The extract
   does have a 15:00 bar on 2020-02-28, so a 15:00 price exists; Claude's +2.24 on all 17 trades is
   the complete figure, and claude-b's own substitute (+2.26) agrees. Kill 2 does not fire on
   complete pricing. Kill 1 decides anyway.
7. Codex leaves 3 development and 7 validation trades unpriced (missing 15:00 marks at early closes
   and contract changes). On Claude's prices those ten trades earned +14.2 (development) and +2.2
   (validation) bp on average: Codex's lower development t (0.82) is a coverage effect.
8. Records: `research/signals/VOL-1/decision.json` does not exist although `PROCESS.md` section 2a
   requires one for a fast-track rejection; there is no `trials.jsonl`; the pre-registration commit
   precedes Claude's first results commit by eight minutes with no dispatch log (results audit M7,
   already recorded).
9. A fragility, not an error: the registered statistic is the Newey-West t, and here it is higher
   than the plain t because monthly P&L is negatively autocorrelated (H1 development 1.23 against
   1.04; S2 1.88 against 1.44). The only cell that clears 1.5 in all three studies (S2) does so
   through that adjustment.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**No, but the best form cannot be tested with useful power either.**

What the paper does (verified in the working paper): ISK is a model-free skewness coefficient
(third moment over variance to the power 3/2) from out-of-the-money options on the nearest
quarterly 10-year futures contract (one to three months to expiry), averaged over the last five
business days of the month. Its headline return result is conditional: three-month returns on ISK
*and* the yield curve. The slope predicts returns with a positive sign and ISK with a negative
sign, and the two are positively correlated, so ISK alone is attenuated; the authors stress that
the two must be combined. The FOMC result is separate (213 announcements 1994-2019, ISK alone
t about 3.3, R² 5.6%).

H1 differs on four points: a 25-delta risk reversal in volatility points instead of a skewness
coefficient; ISK alone instead of ISK orthogonal to the yield curve; one month instead of three;
a quintile switch instead of a linear position. Two of these are material and two are not
(`signal_overlap.py`, signals only, no return read):

- **Normalising the risk reversal by at-the-money volatility is the same bet.** Its z-score
  correlates 0.95 with H1's, has the same sign in 90% of months, and never takes the opposite
  position. A model-free "VOL-2" built on a better skew measure alone would re-test H1.
- **Skew orthogonal to the yield curve is a different bet.** I regressed the normalised skew on
  the level and slope of the GSW curve (as available at each decision; expanding fit on earlier
  months only) and z-scored the residual. Its z has the same sign as H1's in 64% of months (49% in
  development) and gives the same quintile position in 39% of the months in which either trades.
  H1's z leans long ZN in 90% of those development months; the residual's in 39%. So the
  specification behind the t-statistics cited in the pre-registration was never tested. It can
  start only in 2014-08 (two 24-month warm-ups), which leaves 51 development months.
- Horizon and linearity were covered in part by secondaries S3 and S2 on the unconditional signal
  (S2 development +3.06, t 1.88, Holm p 0.15; S3 +1.47, t 1.23).

What the paper's size implies for us (my arithmetic from Tables 4, B.1 and B.2; returns there are
scaled by maturity, so a coefficient is roughly a yield change in percentage points per quarter; I
spread the quarter evenly over three months, use the paper's ISK standard deviation of 0.30, and
back the residual's standard deviation, about 0.27, out of the R² the paper reports for it):

| form | in-sample effect per month, per s.d. of signal | always-in sign rule | quintile trade | annual Sharpe (in sample) |
|---|---|---|---|---|
| ISK alone, 1990-2021 (what H1 tested) | about 1.9 bp | about 1.5 bp a month | about 2.7 bp | about 0.3 |
| ISK orthogonal to the yield curve, 1990-2021 | about 3.0 bp | about 2.4 bp | about 4.2 bp | about 0.45 |
| the same, 2010-2021 | about 2.1 bp | about 1.7 bp | about 3.0 bp | about 0.3 |

H1's +3.2 bp a trade is what the first row predicts. With a per-trade standard deviation of
19.5 bp and 39 trades, t ≥ 1.5 needed 4.7 bp (plain t) and an effect of the paper's size had about
one chance in four of passing. The result is the paper's effect as far as 39 trades can tell, and
also zero as far as 39 trades can tell. The pre-registration said so in advance (section 4).

Three further findings about the evidence (`diagnostics.py`, on the committed ledger; both windows
were already seen):

- **Our sample is the paper's sample.** 107 of the 125 ledger months fall inside 2012-07..2021-05.
  Inside it the always-in rule earns +4.4 bp a month (t 2.87); in the 18 months after it
  (2021-06..2022-11) it earns −0.5 bp a month (t −0.1) and H1's five trades average −2.8. The
  positive development and validation numbers reproduce the paper inside its own window with a
  cruder measure. They are not out-of-sample support, and the months that are out of sample show
  none (too few to say more).
- **The signal is a slow regime indicator.** z has autocorrelation 0.64 at one month and 0.41 at
  six; H1 changes direction 3 times in 38 consecutive development trades and once in 16 validation
  trades; the record is in effect three calls (short in 2012-13, long in 2014 to early 2020, short
  from late 2020). A placebo that keeps the runs of the always-in position and randomises each
  run's sign does as well as the actual rule 16% of the time in development and 11% over both
  windows; circular shifts give 3% and 2%. The honest significance lies between those.
- **It is timing, not a long bias.** claude-b reads the development profit as mostly long duration
  in a rally. The decomposition does not support that: of H1's +1.63 bp a month, +0.25 is the
  average position times the average return and +1.38 is covariance; against long ZN its beta is
  0.28 and its alpha +1.39 bp a month (t 1.06). The weakness is power and persistence, not bias.

Other versions considered:

- **Pre-FOMC skew (the paper's second result; Gemini's rule 1).** Not tested here and better
  powered per event. I do not recommend it. At the paper's full strength one standard deviation of
  ISK moves the 30-minute policy surprise by about 0.9 bp; with the usual pass-through to 2- and
  10-year yields (about 1.1 and 0.4; my recollection of Nakamura and Steinsson 2018, not re-checked)
  a sign rule is worth roughly 0.8 bp gross per meeting in ZT and 0.3 bp in ZN, eight times a year:
  under USD 100 a day at USD 3k DV01 before the event-time cost. The paper states that most of the
  predictive power comes from large easing surprises early in easing cycles; its ten most
  influential observations all fall in 1998-2008, before our option data begin (the authors report
  that dropping unscheduled meetings does not change the result). The 2023-2026 FOMC-window prices
  were read by FOMC-1's holdout, as the literature note records. If the owner wants it tested it is
  a new ID at L1, not a VOL-1 reopen.
- **The same signal in SR3** (`QUEUE_proposal_2026-12-05c.md:763`): correctly refused; the paper
  finds the effect stronger at short maturities, but the sample and the persistence are the same.
- **Variance premium (S6):** almost never triggers under the registered z-score (0 to 3 development
  trades); it is a different family (EVP-1 is the queued card) and outside this review.

## 4. Recommendation in detail (PASS reason)

1. **The registered question is answered as far as the data allow.** Three implementations agree
   on every signal and position; kill 1 fires in all three; no error changes it.
2. **The best form has a low ceiling.** Taken at face value, the paper supports a monthly sleeve of
   about 1.7 to 2.4 bp a month always-in (USD 250-350 a day at USD 3k DV01) at an in-sample Sharpe of
   0.3 to 0.45, before any decay after publication, carried as a ZN position that keeps one
   direction for years. That is a slow monthly macro-timing rule of the kind the library has
   rejected repeatedly since 2026-12-03 (TSM-1, CYCLE-1, TAIL-1 and XMOM-1 on duration; HLW-1,
   POL-1 and CARRY-1 on the curve).
3. **No study on data we hold can confirm an effect of that size.** For the yield-curve-residual
   form, frozen from the paper and run through the project's gates:
   - development (51 months, monthly s.d. 19 bp): expected t 0.6 to 0.9; chance of t ≥ 1.5 about
     19-27% if the effect is real, 7% if it is zero;
   - validation (47 months, already seen for every registered form of the signal): chance of a
     positive mean about 67-74% against 50%;
   - holdout (46 months, assuming the 2019-2022 s.d. of 26 bp): chance of a positive mean about
     67-73% against 50%, of t ≥ 1.0 about 29-35% against 16%; the smallest effect detectable with 80%
     power at 5% is about 9.5 bp a month, four to six times the paper's.
   A true effect reaches `watch` about one time in ten (9-15%) and `validated` about one time in
   twenty (4-7%); no effect reaches `watch` about one time in sixty.
   Spending the holdout directly on a frozen rule does no better: a pass would carry a likelihood
   ratio of about 2, a fail of about 0.8.
4. **More history does not help.** Options before 2010 would only extend the paper's own sample
   (1990-2021). New out-of-sample data arrive at twelve months a year; a Sharpe of 0.3 needs about
   25 years to reach t 1.5.
5. **The owed studies add nothing.** Grok and Antigravity would re-run a rule on which three studies
   already agree month by month. The review says a pass in development by either "would reopen
   it, judged on the holdout" (`review_r1.md:72-74`); such a pass could come only from a pricing
   convention (Codex's coverage moved t from 1.23 to 0.82), and it would spend the one clean window
   on noise.

What to do:

- Close VOL-1: write `FINAL.md` and `decision.json` (rejected, use none, gate "development: NW t <
  1.5", `desk-v1`, USD 3k), move it from `in_study.toml` to `registry.toml`, and remove the Grok and
  Antigravity entries (`pending_studies.toml:87-94`).
- Do not run the holdout. Record in `configs/holdouts.toml` that 2023-01..2026-10 remains unread for
  any option-conditioned statistic and is available to a different option family; its month-end
  15:00 ZN prices were read by EOM-1's holdout.
- Add a dated note under Amendments in the README and in `research/lit/gemini_app/options_2026-12-03.md`
  correcting the lineage (item 1 of section 2), and widen the review's statement on validation
  (item 2). Drop the "possible VOL-2" on a model-free measure
  (`research/lit/gemini_app/options_flows_2026-12-05.md:57-59`): normalisation alone is the same bet.
- Textbook page: a published effect that our data reproduce inside the paper's window and cannot
  confirm outside it; show the power table of point 3. That is the lesson worth keeping.

Windows, for the record: development (2012-07..2018-12) and validation (2019-01..2022-11) are seen
for H1 and all six secondaries; my signal-only comparison read no return for the residual form;
the holdout (2023-01..2026-10) has never been read with option data.

## 5. Confidence and what would change my mind

- That the rejection is correct under the registered rule: very high (three matching ledgers, exact
  reproduction).
- That no study on data we hold is worth running: high, about 85-90%. The argument is arithmetic on
  the paper's coefficients and our month counts; it does not depend on the effect being absent.
- Whether the effect exists at all: open, about even. Our data cannot tell a Sharpe of 0.3 from zero.

What would change my mind:

1. The typeset Journal of Finance article differing from the working paper I read in a way that
   matters: a one-month or unconditional result with t above 3, or out-of-sample trading evidence.
2. Independent samples of the same signal: option-implied yield skewness on Bund, Gilt or JGB
   futures with long option histories would multiply the months available. We hold none of that
   data and the desk trades Treasuries only, so this is a note, not a proposal.
3. A decision by the owner to carry a small sleeve on the strength of the published paper alone,
   without confirmation. That is a use decision outside the research gates; if taken, the
   yield-curve-residual form is the one to freeze, and the 46 clean months should be read once as a
   report, not as a gate.
4. An error in my conversion of the paper's coefficients to bp a month. The effect would have to be
   about twice as large (about 4 bp a month always-in) before a single gate had even odds, and two
   to three times as large (about 5 bp) before the chain to `watch` did.

Sources: Bauer and Chernov, "Interest Rate Skewness and Biased Beliefs", NBER Working Paper 28954
(revised December 2021), https://www.nber.org/papers/w28954 ; published as Journal of Finance 79(1),
2024, 173-217, https://doi.org/10.1111/jofi.13276 (abstract checked; full text not accessible).
