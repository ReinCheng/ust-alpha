# EQS-1 · Review of round 1 (Claude, 2026-12-05)

This round used the fast track (`PROCESS.md` section 2a). Claude's study is in `claude/`: it was
dispatched at 14:01 and its files are dated 18:43. Codex's study is in `codex/`: it was queued
behind SPK-1 and PFD-1 and reported OK at 14:31. Both worked from
`research/briefs/signal_eqs1_study.md` and the pre-registration commit 95d9588, which was pushed
before dispatch (`runs/eqs1_r1.log`). The study level is L1. Grok and Antigravity are still pending
in `research/signals/pending_studies.toml`. Units throughout: bp of rate × units, where 1 unit =
USD 3k DV01. The decision cost is `tick-v1` and the stress cost is `tick-1.5`.

## The two studies trade the same 40 tranches

| | Codex | Claude |
|---|---|---|
| Decisions, development / validation | 102 / 45 | 102 / 45 |
| Development outcomes: tranche / zero (ES up) / G2 off / excluded | 32 / 70 / 0 / 0 | 32 / 70 / 0 / 0 |
| Validation outcomes: tranche / zero / G2 off / excluded | 8 / 22 / 15 / 0 | 8 / 22 / 15 / 0 |
| Tranches, four quarters out / routed eight quarters (all GE) | dev 5 / 27; val 5 / 3 | dev 5 / 27; val 5 / 3 |
| Book months, all (active) | dev 104 (73); val 47 (17) | dev 104 (73); val 47 (17) |
| **H1 dev, mean net per book month** | **+0.521 bp (USD 1,562)** | **+0.521 bp (USD 1,562)** |
| H1 dev, gross / cost per month | 0.531 / 0.010 | 0.531 / 0.010 |
| **H1 dev, NW t (lag 4) / plain t** | **2.43** / 2.31 | **2.43** / 2.31 |
| **H1 val, mean net per book month** | **+0.645 bp (USD 1,936)** | **+0.645 bp (USD 1,936)** |
| H1 val, NW t (lag 3) / plain t | 1.42 / 1.38 | 1.42 / 1.38 |
| H1 net per unit-month, dev / val | 5.965 / 10.160 | 5.96 / 10.16 |
| sd per month, annual Sharpe, dev / val | 2.295, 0.79 / 3.215, 0.70 | 2.29, 0.79 / 3.21, 0.70 |
| `tick-1.5` stress, mean net per month, dev / val | +0.517 / +0.643 | +0.517 (t 2.42) / +0.643 (t 1.41) |
| Benchmark (b), unconditional long: net per book month / per unit-month, dev | +2.378 / 2.424 | 2.378 (t 1.32) / 2.42 |
| Benchmark (b), val | +3.759 / 5.889 | 3.759 (t 1.47) / 5.89 |
| (c) rally rule, dev / val per book month | +0.359 / +0.735 | 0.359 / 0.735 |
| H1 − (c), dev (NW t) / val (NW t) | +0.162 (0.53) / −0.090 (−0.22) | 0.162 (0.53) / −0.090 (−0.22) |
| (c′) symmetric rule, dev / val | +0.121 / −0.132 | 0.121 / −0.132 |
| Best tranche, dev / val | 2018-10-31 GEU9 +11.01 / 2020-02-28 GEZ0 +19.73 | same |
| Mean per month without the best tranche, dev / val | +0.415 / +0.225 | 0.415 (t 2.28) / 0.225 (t 1.70) |
| Share of net from the top three tranches, dev / val | 49.8% / 97.3% | 50% / 97% |
| Four-quarters tranches, mean net per tranche, dev / val (n) | +3.068 (5) / +5.561 (5) | 3.07 (5) / 5.56 (5) |
| Routed tranches, mean net per tranche, dev / val (n) | +1.438 (27) / +0.842 (3) | 1.44 (27) / 0.84 (3) |
| Leave-one-year-out NW t, dev / val | 2.11-2.40 / 0.90-1.47 (book year) | 2.10-2.38 / 0.89-1.47 |
| Marks, dev: 14:59 bar / earlier bar / settlement | 124 / 3 / 1 | 124 / 3 / 1 |
| Settlement-only marks, dev / val | +0.522 / +0.641 | 0.522 (t 2.43) / 0.641 |
| Deflated Sharpe, H1 dev | 0.912 (21 candidates); val 0.508 | 0.913 (23 trials) |
| Kill criteria 1 / 2 / 3; caps 4 / 5 / 6 | pass / pass / pass; none triggered | pass / pass / pass; none triggered |

**How far the agreement goes.** The two studies agree on every decision count, every tranche and
every book statistic of H1, (b), (c) and (c′), to the precision each one prints. The six secondaries
also agree (table below). The code is independent: Codex uses exact rational arithmetic and an
independent vectorised replay, while Claude uses floats with an assertion that each tranche's
monthly increments add up to its P&L. Both pass a causality replay (all ES prices after the decision
corrupted, and all STIR prices after each exit corrupted), and both get unchanged signals, gates,
contracts, weights and P&L.

This agreement is evidence that the code is right. It is not independent evidence that the effect
is real. The common-mode inputs are the same in both: the frozen extract, the registered
contract-map helpers (`eqs1.named_month`, `stir_root`, `expiry_month`), the instrument definitions,
the latest-vintage core CPI and the FOMC event file. Grok and Antigravity will share these too.

**Where the two differ.** None of the differences touches H1 or a kill criterion.

- **Gate-audit diagnostics (the GE renaming at the 2023 conversion; see critique 5).** Without
  G2, validation is −0.832 bp (Codex, 14 tranches) against −1.866 bp, t −1.17 (Claude, 17
  tranches). With only the "hiking" clause it is +0.392 (Codex, 9 tranches) against −0.642
  (Claude, 12 tranches). The gap comes from three GE tranches, dated 2021-11-30, 2022-01-31 and
  2022-02-28, whose definitions carry the April 2023 conversion date. Codex excludes them as
  "no_entry_definition". Claude resolves them by symbol. Both readings give a negative no-G2
  validation, which is the regime the gate was built to exclude.
- **Six-month hold (diagnostic 7), validation.** Codex reports +0.617 and Claude +0.580. They end
  the book tail differently; development agrees at 0.940.
- **Year attribution.** Codex attributes by decision cohort, where 2016 is −2.67. Claude attributes
  by calendar book year, where every development year is positive. Both are correct for what each
  measures. "Every year positive" holds only for the calendar-year view.
- **Diagnostic 1 non-overlapping subsamples.** The three slopes are the same (+1.78, −4.10, −5.47)
  but the two studies label the residue classes m mod 3 differently. Codex's 95% block-bootstrap
  interval for b_neg in development is [−7.62, +2.22]; Claude's 90% interval is [−6.7, +1.2].
- **MDP 2 mark comparison.** Codex finds 34 of 64 distinct marks more than one tick from
  settlement; Claude finds 42 of 87 comparisons. They count differently. Settlement-only H1 is the
  same in both studies.
- **Portfolio fit in down-equity months.** The correlation with FOMC-1 is +0.37 (Codex) against
  +0.13 (Claude); with EOM-1 it is +0.33 against +0.31. Codex conditions on full-month ES falls
  and Claude on r_m. All months: +0.24 / +0.25 with FOMC-1 and +0.14 with EOM-1 in development.
  The crisis hedge expected in section 6 is not there.
- **Extras.** Only Claude ran these: a block bootstrap of the book mean (development 90% interval
  [0.16, 0.94], P(mean ≤ 0) 0.007), the H1 − (b) contrast scaled to H1's exposure (development
  +0.309, NW t 2.00; validation +0.271, t 0.99), and the date-correct-tick sensitivity (critique 3).
  Only Codex ran the paired GE/SR3 shadow by full-unit tranche (critique 4).

### Secondary family (development, one-sided, Holm over 6)

| test | Codex: net/month (NW t), Holm p | Claude: net/month (NW t), Holm p |
|---|---|---|
| S1 ZQ five months out | +0.064 (1.69), 0.166 | 0.064 (1.69), 0.164 |
| S2 strict floor, no routing (5 tranches) | +0.148 (1.04), 0.166 | 0.148 (1.04), 0.164 |
| S3 one-month hold | +1.035 (2.35), 0.056 | 1.035 (2.35), 0.056 |
| S4 bottom-quintile trigger (16 tranches) | +0.607 (1.42), 0.166 | 0.607 (1.42), 0.164 |
| S5 ZT at `desk-v1`, USD 3k per order | +0.222 (1.73), 0.166 | 0.223 (1.74), 0.164 |
| S6 SSS full-month signal (29 tranches) | +0.396 (2.14), 0.080 | 0.396 (2.14), 0.080 |

None passes Holm at 5%. All six are positive in development. Claude also reports validation for
the secondaries (all positive, t 1.16-1.45).

## Critique

1. **Look-ahead.**
   - **Signal and entry share the 15:00 mark** (the ES 14:59 bar against the GE 14:59 bar). The
     registration allows this, and the 14:29 latency diagnostic leaves H1 unchanged: development
     0.511 (t 2.38), validation 0.663.
   - **FOMC exclusion.** Both studies drop the pre-statement session even when it is d_m itself
     (six scheduled statements in early month m + 1). Those dates are known in advance. Codex
     checks that no future unscheduled statement changes a decision.
   - **Gate inputs.** EFFR is dated strictly before d_m, CPI reference months are ≤ m − 2, and only
     hikes effective ≤ d_m are used. Both studies verify this. On the 183-day window, Claude's
     interval is open on the left and Codex's is closed; Codex shows the one decision on the
     boundary has CPI below 3.0, so the reading does not matter.
   - **Revised CPI.** Core CPI is the latest vintage, a small look-ahead. The one validation
     decision near 3.0 (2021-06, π 2.978) was an ES up month, a zero under either vintage, so H1 is
     unaffected. The holdout has four decisions within 0.1 point of 3.0, and there the vintage may
     matter.
   - **No look-ahead in prices** was found by either study's corruption test or by this review.
2. **G2 was written knowing 2021-2022, and validation rests on 2020-02-28.**
   - The pre-registration says so itself: G2 switches off 2021-07..2022-09, and without it
     validation loses (−0.83 to −1.87 bp per month). Validation therefore cannot test G2.
   - What validation does test is eight tranches. The 2020-02-28 tranche (r_m −9.8%, q 0.33, GEZ0
     +61 bp full-unit through the 3 and 15 March cuts) gives +19.73 bp, 65% of validation net.
     March 2020 alone gives 66% of the book net, and the top three tranches give 97%.
   - Without that tranche the validation mean is +0.225. Kill 3 is a sign test, so it passes
     literally, but on one famous episode the author named in advance (section 2: "validation is
     close to known").
3. **The GE tick-size finding.**
   - The registration expected a deferred-GE tick of 0.005 (cost 0.6 bp per unit). All 40 GE entry
     definitions in the extract carry 0.0025.
   - Codex traces this to the reference builder, which stores one tick per dated id/symbol pair
     (`src/ustalpha/data/reference.py`). So the date-correct tick for deferred months cannot be
     recovered from the extract. CME's historical Eurodollar rule gave the nearest contract a finer
     tick than deferred months, and this was not checked here.
   - Both studies followed the literal rule ("tick of the entry definition"), giving 0.35 bp per
     unit. Claude reran at 0.005: development 0.514 (t 2.41), stress 0.506, validation 0.640.
   - Cost is about 0.01 bp per book month against a 0.52 bp mean, so the verdict does not depend on
     it. It does matter for the reference data: any GE study that reads ticks from `instruments()`
     inherits the error.
4. **Most development trades are routed to eight-quarter contracts at the zero lower bound.**
   - 27 of 32 development tranches (2010-2016) are the two-year forward at the ZLB, a liftoff-path
     channel that SSS do not test. The routed leg alone has book NW t 2.14.
   - In the regime the literature describes and the rule would be used in (e ≥ 1.00), development
     has 5 tranches, all in 2018 (mean +3.07, book t 1.04), and validation has 5 (mean +5.56).
     Kill 4 is not triggered, but n = 5 + 5 is no test.
   - Every tranche so far is GE (LIBOR). The paired shadow on the same named SR3 quarters keeps most
     of the P&L: as a rule, SR3 earns 0.129 in development (3 tranches) and 0.581 in validation.
     Per full-unit tranche, GE − SR3 is +10.17 bp in development (the late-2018 entries: +12.5,
     +13.0, +5.0, when LIBOR-OIS moved) and +2.63 in validation.
   - The instrument the rule would trade (SR3, SOFR) is tested for the first time in the holdout.
5. **The GE renaming at the 2023 conversion.**
   - GE contracts still open in April 2023, when CME converted Eurodollar positions to SOFR, carry
     expiration 2023-04-14 in the extract's definitions. Resolving by named expiry month therefore
     fails for GEU3, GEZ3 and later.
   - H1 never needs these contracts, because G2 is off from 2021-07 and the root is SR3 from
     2022-04. Only the validation gate audit does (no-G2 and hiking-only, three tranches).
   - Claude's symbol fallback (GE + month code + year digit, same life condition) is a reasonable
     repair. Codex's exclusion is the literal reading of definition 7. Either way the diagnostic
     says the same thing.
   - **Fix:** the L2 brief should state one reading (symbol fallback, flagged). The reference
     builder should keep the original expiration of converted GE contracts.
6. **The ZT gap on 2020-02-28.**
   - ZT front has no 15:00 mark on 2020-02-27, 2020-02-28 or 2020-06-30 (Codex's grid audit). ES
     and GE have marks on those days.
   - This affects only S5 (ZT), and only in validation. Claude enters the 2020-02-28 tranche at the
     next ZT mark (2020-03-02, listed) and exits one tranche late (2020-07-01). This departs from
     definition 8, which excludes a tranche with no entry mark, although definition 8 is written for
     STIR marks.
   - Entering on 2 March, after the largest part of the rally, changes S5's validation number (0.476).
     Codex reports S5 for development only, so there is nothing to compare it with.
   - S5 is a secondary and decides nothing. The L2 brief should fix the rule: exclude and list,
     following definition 8.
7. **Most of H1 is the long-STIR premium.**
   - (b) earned +2.38 bp per book month in development (t 1.32), which is ZQ-1's ZLB premium. After
     rallies the same contracts earned 2.05 bp per unit-month, against 5.96 after falls.
   - H1 − (c) is +0.16 (t 0.53) in development and −0.09 in validation. The symmetric rule earns
     about nothing.
   - Kill 2 passes literally: the ratio is 5.96 against 2.42 per unit-month. But H1 holds 9.1
     unit-months against (b)'s 102, so the per-unit-month comparison favours a rule that trades
     rarely.
   - The cleaner contrast, Claude's (b) scaled to H1's exposure, is t 2.00 in development and 0.99
     in validation.
   - The SSS slope (diagnostic 1) has the right sign and size (b_neg −2.59 bp per 1% fall, b_pos
     +1.06) but is within noise: NW t −1.15, and the bootstrap interval includes zero. Two of the
     three non-overlapping subsamples agree in sign.
8. **Multiple testing.** 21-23 trials were evaluated. The deflated Sharpe of H1 development is
   0.912-0.913, below 0.95; in validation it is 0.508 (Codex). The trials are highly correlated, so
   the effective N is smaller.
9. **Expectations against outcome.**
   - The development mean of 0.52 sits above the registered prior (0.1-0.4 bp, t 1-2), and the
     book sd (2.29) is larger than the power table assumed (1.4).
   - The FOMC-day exclusion turned 2011-08 into a zero (r_m +0.97% without the 8-9 August
     sessions), against section 6's list of expected large tranches.
   - S6 (SSS's full-month signal) is close to H1 (+0.396, t 2.14), so the exclusion neither makes
     nor breaks the result.

## Kill criteria (both studies, `tick-v1`, 1 unit = USD 3k DV01)

1. **Development:** reject if the mean net per book month is ≤ 0 or NW t < 1.5. Result: +0.521,
   NW t 2.43 in both studies. **Pass.**
2. **Against the unconditional long:** reject if H1 net per unit-month ≤ (b)'s. Result: 5.965
   against 2.424. **Pass** (literally; see critique 7).
3. **Validation:** reject if the mean net is ≤ 0. Result: +0.645 (t 1.42). **Pass** (on 2020-02-28;
   critique 2).
4. **Use-regime cap** (the e ≥ 1.00 mean net ≤ 0 in development or in validation): +3.07 (n 5) and
   +5.56 (n 5). Not triggered, but not tested either.
5. **Concentration cap** (the development mean without the best tranche ≤ 0): +0.415. Not
   triggered.
6. **Stress cap** (the development mean at `tick-1.5` ≤ 0): +0.517, or +0.506 at the 0.005 tick.
   Not triggered.
7. **L1 → L2:** criteria 1-3 pass, so Grok and Antigravity study it blind from the same brief, then
   round 2, then one holdout run.

## How weak the evidence is

The rule passes every literal test of its registration, and the two implementations agree to the
last digit. The evidence that equity falls predict unpriced easing is still weak:

- Development t 2.43 comes from the ZLB two-year forward, a channel the literature does not test.
- The contrast that isolates "after falls" from "always long" is t 0.53 against the rally rule,
  and t 2.00 against the exposure-matched long, in development only.
- Validation is one tranche (2020-02-28) on a famous, foreseen episode, behind a gate (G2) written
  knowing what it would switch off.
- The deflated Sharpe is 0.91.
- Every trade so far is a LIBOR Eurodollar contract, while use would be SR3 at a policy rate near
  4%: the regime with 5 + 5 tranches.

What remains to decide is the holdout (about 8-10 SR3 tranches, partly exposed) and the forward
window.

## What the next stage requires

1. **Brief update before the L2 dispatch.** This is wording only, with no change to H1, recorded as
   a README amendment:
   - converted GE definitions are resolved by symbol and flagged;
   - a secondary or diagnostic tranche with no entry mark is excluded and listed (ZT, 2020-02-28);
   - year attribution is reported both by decision cohort and by calendar book year;
   - the D1 residue classes are labelled by calendar month;
   - the exposure-matched H1 − (b) contrast and the 0.005-tick sensitivity are reported as
     diagnostics, not gates.
2. **L2 studies.** Grok and Antigravity, blind, from the same brief and extract
   (`pending_studies.toml`).
3. **Round 2** (optional, `PROCESS.md` 2a), limited to variants declared before scoring. S3 (the
   one-month hold, Holm p 0.056) must not replace H1 after the results were seen; adopting it would
   be a follow-up registration.
4. **Holdout** (Claude, once, after the two L2 studies), as declared in `[eqs1]`: decisions
   2023-01..2026-08, all SR3, labelled a partly exposed holdout. Reject if H1 book mean net ≤ 0;
   `validated` if NW t ≥ 1.0, otherwise `watch`; use capped at `forward watch`. Report it with
   first-release CPI as well, because four holdout decisions sit within 0.1 of the G2 threshold.
   The forward window (decisions from 2026-12) is read after 24 decisions.
5. **Data.** The reference builder should keep the date-correct GE tick and the pre-conversion GE
   expirations (critiques 3 and 5).

## Privacy at intake

- **Codex `book.csv`.** Intake removed the per-row `stress_net_bp` column (the `tick-1.5` stress
  net of each of the 151 monthly book rows). This follows the project rule that per-row stress
  columns are not published, because they can back out entry prices. The SHA-256 in
  `intake_codex.json` is of the redacted file, and the removal is recorded under "redactions".
- **What stays, and why.**
  - Codex's aggregate stress statistics in `results.json`, and its per-tranche `tick-v1` decision
    cost and net: for STIR these are q × (100 × tick + 0.10) bp and carry no price.
  - In both studies, per-tranche rate changes in bp (`d_rate_bp`, `delta_R_bp`, the shadow-pair
    deltas), ES returns in percent, EFFR and CPI levels (public), and dates and contract names.
- **Checked absent.** Neither study writes a per-row STIR or ES price level, a per-row stress array,
  or any `desk-v1` value. S5's desk cost appears only inside aggregates in both studies.
- **Tool folders.** No tool caches were left inside either agent folder, so nothing was deleted.
- **Not for publication.** Claude's `cum_book_eqs1.png` (cumulative book of H1 and (b)) is not
  listed in a `publish.toml` and does not publish.

## Decision

Round 1 passes kill criteria 1-3 in both studies, and caps 4-6 are not triggered. Verdict
**watch**, use none, stage *in study*. The reasons for watch are thin, foreseen validation resting
on 2020-02-28; development carried by the ZLB routed leg; no significant edge over the rally rule;
deflated Sharpe 0.91; and the use regime (SR3, e ≥ 1.00) never traded before the holdout.

Next: the brief update, Grok and Antigravity (L2), optional round 2, then the holdout once, as
declared.
