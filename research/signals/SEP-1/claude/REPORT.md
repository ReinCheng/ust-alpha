# SEP-1 (H1) and DOT-1 (H2): round 1, Claude

Study of `research/signals/SEP-1/README.md` from `research/briefs/signal_sep1_study.md`, on the
extract read through `ustalpha.studies.sep1` (development and validation only; holdout rows are
absent). Code: `study.py` (sha256 in `results.json` and `trials.jsonl`).
Run: `USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/SEP-1/claude/study.py`
(about 80 s). Units: bp of rate × units per event; 1 unit = USD 3k DV01; **w > 0 = short futures**.
Decision cost is `tick-v1`; stress is `tick-1.5`; S4 uses `desk-v1` at USD 3k per order.

**Verdict, round 1: H1 rejected (kills 1 and 3). H2 rejected (kills 1 and 2).**

## (a) What I did, and every deviation

- **Events.** `sep1.sep_events` on the ZT session grid from `rolls()` (3,237 sessions, 2010-06-08
  to 2022-12-30). There are 44 releases. Development has 29 H1 events, and validation has 14. The
  2022-12-14 release is the buffer: it has no exit, so it is listed and not scored. H2 has 28
  development events, because 2012-04-25 is skipped (38-session hold, fewer than 10 sessions after
  T+30), and 14 validation events. Every event is accounted for as traded, zero or listed, and this
  is asserted per window (`exclusion_table`). There were no zero-weight events and no moved exits.
- **Dots.** `sep1.dot_pct(y0+1)` and `sep1.stale_dot_pct`. The check that every release date is on
  or before its statement session T is asserted.
- **Contracts.** `sep1.target_contract(entry, y0+1)` gives the root, named month and expiry month.
  The definition in `instruments()` is matched on root, expiry month and a life covering the
  session. Every bar and settlement is valid only if its id, symbol and date match a definition
  together; 101 GE, 41 SR3 and 110 ZQ settlement rows were rejected this way, and no bar marks were.
  The contracts are GEZ3 through GEZ0 and GEZ1 through GEZ3, then SR3Z3 for the 2022-06 and
  2022-09 events.
- **Marks.** Definition 1 hierarchy: the 14:59 bar close, then the last 14:00-14:58 bar, then the
  settlement (flagged), then none. Bar `ts` is converted from UTC to New York time. Sessions marked
  "exclude" in `quality.csv` have no bar mark.
  - Entry marks: 41 at 14:59 and 2 fallback bars (2017-06-15 and 2019-03-21, exactly as the
    pre-registration counted).
  - Exit and H2 decision marks: all at 14:59. No settlement fallback was used.
- **Basis and EFFR (definition 4).**
  - The window is the 60 grid sessions ending with the session before the mark.
  - b is averaged over the dates in that window that have all three settlements (the root's
    quarterly contract named `basis_named_month(d)` and the two ZQ months `basis_zq_months(N)`);
    at least 40 are required.
  - e = mean(EFFR_d − target midpoint_d) over the same dates.
  - The basis dates actually used were 57-60 per mark. Nothing was excluded for the 40-date rule.
  - Settlement choice: when there are several rows, the final one wins, then the latest
    `settle_at`.
- **Signals.**
  - G: b and e end at T.
  - S: at the pre session, with b and e ending at T−2.
  - R = 100 × (dot − stale dot), and Δ = 100 × (r(entry) − r(pre)).
  - H2 g: at D, with b and e ending at D−1.
  - w = `gap_weight(G)` and w2 = clip(g/25, −1, 1).
- **Costs.** One tick of the entry definition plus USD 2.50 per contract, × |w|. Stress is 1.5 ticks.
- **Benchmarks.**
  - (b) for H1: sign(Δ) × H1's mean |w| in the window. For H2: sign(r(D) − r(entry)) × H2's mean
    |w2|.
  - (c): H1 with the stale dot. (d): w = +1. The exposure-matched versions of (c) and (d) are also
    reported.
- **Secondaries.** S1-S6 on development, with a one-sided p from the NW t (Student t, n−1 df) and
  Holm across all six. Validation is printed for information only.
- **Causality self-checks (`results.json` → `causality`; all pass, failures = []).**
  - Every bar mark, settlement and EFFR value dated after each entry session was multiplied by a
    pseudo-random factor in [0.95, 1.05]. G, S, m, b, e and w were unchanged for all 43 events.
  - The same test after each H2 decision session left g, b, e and w2 unchanged for 42 events.
  - The same test after each exit left the P&L unchanged in 85 checks (H1 and H2).
  - The last basis date is always strictly before the mark session: at least 1 session before
    entry, by construction.

**Deviations and judgment calls (all stated, none tuned):**
1. **Tick.** The literal rule ("tick of the entry definition") gives GE and SR3 ticks of 0.0025.
   That makes the cost 0.35 bp per unit, not the 0.6 bp the pre-registration expected. The only
   exception is GEZ3 for 2022-03-16 (see 2), at 0.005. A sensitivity with every trade at the 0.005
   tick is reported: H1 development falls to +0.10 bp (NW t 0.03), and under the stress cost it is
   −0.10. Same finding as EQS-1.
2. **GEZ3 (Dec 2023).** Its definition carries the 2023-04-14 SOFR-conversion date as its
   expiration, so it was resolved by symbol (GE + Z + 3) with the same life condition. It is
   flagged `resolved_by=symbol` in `events.csv`.
3. **EFFR on CME-open bank holidays.** It is carried forward from the last observation (at most 7
   days back), as fed funds accrue over holidays.
4. **Regime counts.** The registered date boundaries give **15** events in 2012-01..2015-06 and
   **14** in 2015-09..2018-12. The section 2 table says 14 and 15. I used the dates.
5. **(c) sizing.** The primary (c) is the literal "H1 with the stale dot": the stale gap with its
   own clip. The version scaled to H1's mean |w| (scale 1.03 in development) is also reported. Both
   fail the cap by the same margin.
6. **Diagnostic 8, hold40.** Capped at the H1 exit; this matters only for 2012-04-25 (38 sessions).
7. **S4 stress (`tick-v1`).** Uses ZT's DV01 per contract from its entry price, with D = 1.9 and
   USD 2,000 a point. The S4 decision cost is the desk cost per order at USD 3k × |w| × (2 + 2 per
   roll). The cost value itself is never written.
8. **Diagnostic 9.** Uses Claude's published FOMC-1 H1 log (meetings before 2023 only) and
   Claude's EQS-1 round-1 monthly book, matched by calendar overlap. PFD-1's logs are not in this
   worktree.
9. **`make format`.** Run as `ruff format` and `ruff check` on my folder only. The whole repository
   was already formatted, so `make format` would change nothing. `make check` passes (683 tests).

## (b) Results and kill criteria

**Headlines, net per event at `tick-v1` (bp × units; USD = × 3,000).**

| | n | mean net | gross | NW t (lag 2) | plain t | 90% CI | hit | mean \|w\| | per unit | tick-1.5 |
|---|---|---|---|---|---|---|---|---|---|---|
| **H1 development** | 29 | **+0.31** (USD 915) | +0.59 | **0.08** | 0.08 | [−5.8, +6.4] | 59% | 0.82 | +0.37 | +0.20 |
| **H1 validation** | 14 | **−9.09** | −8.81 | −0.78 | −0.72 | [−31.5, +13.4] | 64% | 0.77 | −11.8 | −9.19 |
| H1 validation without the 2019-12 hold | 13 | +0.08 | | 0.01 | | | | | | |
| **H2 development** | 28 | **−2.99** | −2.72 | **−1.49** | −1.21 | [−7.2, +1.2] | 32% | 0.77 | −3.87 | −3.08 |
| **H2 validation** | 14 | **+12.48** | +12.78 | 1.00 | 0.84 | [−13.8, +38.8] | 50% | 0.80 | +15.6 | +12.37 |
| H2 validation without the 2019-12 hold | 13 | +4.66 | | 0.40 | | | | | | |

**H1 concentration (development).**
- Best event: 2017-12-13, +45.5. Without it the mean is −1.31.
- Worst event: 2018-09-26, −37.4. Without it the mean is +1.65.
- Leave-one-year-out NW t: −0.37 to +0.46.
- By year: 2012 +2.4, 2013 +8.2, 2014 −8.5, 2015 −9.9, 2016 +7.7, 2017 +10.6, 2018 −9.0.
- By regime: 2012-01..2015-06 −1.29 (n 15); 2015-09..2018-12 +2.02 (n 14).
- Annual Sharpe: 0.03.
- Deflated Sharpe: 0.07 (26 trials).

**H1 validation by period.**
- The 2019-12 hold (125 sessions, through March 2020) lost −128.4. It was short GEZ0 with the dot
  above the market as the Fed cut to zero.
- 2019 cuts: −18.4 (n 3). 2020-21 zero lower bound: −8.8 (n 7). 2022 hikes: +39.3 (n 3).

**H2 concentration (development).**
- 6 of 7 years are negative (only 2018 is positive, +5.7).
- Without the best event (2018-09-26, +37.4) the mean is −4.48, NW t −3.24.
- Leave-one-year-out NW t: −2.89 to −0.98.
- Deflated Sharpe: 0.006.

**H2 validation.** It is positive, but driven by 2019-12-11 (+114.2). The 2022 events are −29.5.

**Benchmarks.** Same contract, sessions and costs. |w| is matched to the rule's mean.

| | development | validation |
|---|---|---|
| H1 − (b) reaction momentum | +2.33 (NW t 0.51); (b) = −2.03 | −4.14 (t −0.36) |
| H1 − (c) stale dots, 28 common events | **−0.45 (t −0.69), correlation 0.99** | +28.65 (t 1.40) |
| (d) standing short, w = +1 | −3.51 | +11.20 |
| H1 − (d) matched | +3.18 (t 1.47) | −17.70 (t −1.54) |
| H2 − (b) six-week trend | **−1.78 (t −0.46)**; (b) = −1.21 | +5.70 (t 1.99) |
| (d) standing short D → exit, matched | +1.45 | +1.76 |

**Kill criteria (H1).**

| criterion | value | outcome |
|---|---|---|
| 1. development mean > 0 and NW t ≥ 1.5 | +0.31, t 0.08 | **FAIL** |
| 2. development H1 > (b) | +0.31 > −2.03 | pass |
| 3. validation mean > 0 | −9.09 | **FAIL** |
| 4. cap: beats (c) on common events | −0.45 | triggered |
| 4. cap: 2012-01..2015-06 > 0 | −1.29 | triggered |
| 4. cap: 2015-09..2018-12 > 0 | +2.02 | ok |
| 4. cap: without the best event > 0 | −1.31 | triggered |
| 4. cap: tick-1.5 > 0 | +0.20 (−0.10 at the 0.005 tick) | ok (fragile) |
| **Verdict** | | **reject** |

**Kill criteria (H2, DOT-1).**

| criterion | value | outcome |
|---|---|---|
| 1. development mean > 0 and NW t ≥ 1.5 | −2.99, t −1.49 | **FAIL** |
| 2. development H2 > (b) six-week trend | −2.99 vs −1.21 | **FAIL** |
| 3. validation mean > 0 | +12.48 (+4.66 without 2019-12) | pass |
| 4. cap: without the best event > 0 | −4.48 | triggered |
| 4. cap: tick-1.5 > 0 | −3.08 | triggered |
| **Verdict** | | **reject** |

**Secondaries (development, Holm one-sided over six).**

| test | n | mean net | NW t | p | Holm p |
|---|---|---|---|---|---|
| S1 current-year dot in ZQ | 22 | +0.27 | 0.46 | 0.33 | 1.00 |
| S2 20-session hold | 29 | −4.43 | −1.32 | 0.90 | 1.00 |
| S3 S as the signal | 29 | −0.30 | −0.08 | 0.53 | 1.00 |
| S4 ZT at `desk-v1`, USD 3k | 29 | +1.10 | 0.37 | 0.36 | 1.00 |
| S5 H2 at T+20 | 29 | −5.01 | −1.98 | 0.97 | 1.00 |
| S6 H2 if \|g\| > 15 | 28 | −3.11 | −1.56 | 0.93 | 1.00 |

None is significant. S4's `tick-v1` stress is +0.46 in development.

**Diagnostics.**
- **D1, day-0 pass-through.**
  - Δ on S: slope −0.03 (s.e. 0.05) in development, −0.02 in validation. The survey-free S is
    dominated by the standing gap and passes nothing through.
  - Δ on the revision R: slope **0.197 (s.e. 0.061, t 3.2, R² 0.29)** in development and 0.04 in
    validation. With S and R together, S stays at 0.00 and R at 0.20.
- **D2, error correction.**
  - Hold rate change on G: slope **+0.08 (s.e. 0.11; HC1 t 1.0)** in development and −0.54 (0.50)
    in validation. Adding R does not change this (G +0.10).
  - The intercept is −5.0 bp per hold: the market fell across development holds on average.
- **D3, hold split (development, n 28).**
  - H1 gross from entry to D: −1.99 (t −0.59). From D to exit: +2.43 (t 1.01).
  - The second half and H2 are correlated at −0.95, which is the mirror image.
  - So the little convergence there is comes late in the quarter, which is exactly why H2 loses.
- **D4, dots-cycle book.** −2.34 (t −0.65) in development and +3.61 in validation.
- **D6, basis sensitivity (H1 development).**
  - No adjustment: +0.83 (3 of 29 signs of w change). b only: +0.18 (1). e only: +0.91 (2).
  - H2 under each variant: −2.5 to −3.1.
  - No variant changes the conclusion.
- **D7, marks.**
  - Settlement-only marks: H1 +0.41 in development and −9.00 in validation; H2 −3.02 and +12.64.
  - MDP 2 era (to 2015-11-19): 30 of 62 event-session bar marks are more than one tick from the
    settlement. The headline is unchanged, because settlement-only results are close.
- **D8, other hold lengths.** H1 exited at 40 sessions: −1.74 (development), −9.05 (validation).
  H2 at T+40: −2.65 and +7.57.
- **D9, portfolio fit.**
  - H1 against FOMC-1 H1 over overlapping meetings: corr −0.28 in development, −0.49 in validation.
  - H1 against the EQS-1 book: −0.46 and −0.75.
  - H2 has the opposite signs, as expected (H2 is the mirror of H1's second half).
- **Deflated Sharpe.** 26 candidates in `trials.jsonl` (184 rows). H1 0.07, H2 0.006.

## (c) Comparison with the literature and with the power section

- **SR 1204, Figure 1 (day-0 pass-through 0.34 daily, 0.26 intraday, next year).**
  - Our survey-free S passes through nothing (−0.03), as definition 5 warned: S is mostly the
    standing dots-minus-market gap, which the market already knew.
  - The dot **revision** R passes through 0.20 (t 3.2) in development, 2012-2018, close to SR
    1204's 0.19-0.34 range. It is not a survey surprise either, and it is the more natural
    survey-free proxy.
  - So the day-0 effect exists, it is absorbed by T+1 15:00, and H1 enters after it.
- **SR 1204, Figure 3 (Γ2 0.27 at 4 quarters, 0.13 at 8).**
  - Our per-hold (about one quarter) slope of the next-year contract's rate change on G is
    +0.08 ± 0.11 in development. That is consistent with zero, consistent with 0.13 at about 0.5
    s.e., and about 1.7 s.e. below 0.27. Validation is −0.54.
  - Their sample (2015-09..2025-06) only partly overlaps ours. In our 2015-09..2018-12 regime H1
    earned +2.0 bp per event, still far from significant.
  - The data cannot tell 0 from 0.13. A coefficient of 0.27 would have given about 0.27 × 39 bp
    (mean |G|) ≈ 10 bp per event, and that is not seen.
- **Engstrom, Tables 9-10 (anchoring: forecast errors load positively on the market-minus-lagged-SEP
  gap, weakly).**
  - H2 is the mark-to-market version from T+30 to the next SEP. It loses in development: −2.99 bp,
    NW t −1.49, negative in 6 of 7 years.
  - The sign is opposite to drift away from the stale dot. Between D and the next release the
    market moved, if anything, back toward the stale dot (D3).
  - This does not contradict Engstrom's weak hold-to-maturity coefficients (not significant, 1-4
    quarters). It says the anchoring is not monetisable on this clock.
- **Power (section 4).**
  - Realised sd of the hold rate change was 19.9 bp in development (prior 15) and 64 bp in
    validation (prior 25), so the development MDE at t 1.5 is 5.5 bp (prior 4.2).
  - For H2, the sd was 15.3 bp (prior 10.5), and the MDE 4.3 bp (prior 3.0).
  - The power section expected 3-8 bp gross for H1 and gave about a one-half chance of detection.
    The observed 0.6 bp gross is well below that, and its 90% CI [−5.8, +6.4] still includes the
    lower half of the expected range. **H1 is not proven absent; it is not detectable here.**
  - Validation, with 14 events and a 64 bp sd, could veto but not confirm.

## (d) Data problems

- **Marks.** Two entries use the 14:00-14:58 fallback, as the pre-registration counted, and no
  settlement fallback was used.
  - In the MDP 2 era, about half of the event-session bar marks differ from the settlement by more
    than one tick (spread-leg prints can enter bars). Settlement-only results agree to within 0.1 bp
    in development, so this does not drive anything.
- **Basis.**
  - GE's basis (LIBOR term and credit over EFFR) is 13-50 bp. It is large in 2012 and 2016-2019,
    and it moves by 10-20 bp between releases, so m depends on it.
  - SR3's basis is −1 to −4 bp in 2022.
  - The basis only changes w's sign in 1-5 events per window (D6), and no variant rescues H1.
- **GE-SR3 splice.**
  - Validation is GE to 2022-03 and SR3Z3 for 2022-06 and 2022-09, so the basis root switches.
  - GEZ3 (2022-03-16) needs the symbol fallback because of the conversion expiry.
  - The extract's GE ticks are 0.0025, one per definition; the date-correct deferred tick (0.005)
    cannot be recovered. That is the same reference-data gap as in EQS-1.
- **Zero-lower-bound dots.**
  - In 2012-2013 and 2020-2021 the next-year dot is 0.125 (pre-2014 quarter-point dots recorded at
    0.125). The market rate there is m ≈ dot ± 5-40 bp, and the position is long futures as liftoff
    gets priced.
  - In 2021-H2 the dots lagged a market that then rose 50-115 bp. H1 was long futures and lost −45
    and −25 on two events.
  - The ±0.125 ambiguity of the pre-2014 dots moves G by up to 12.5 bp.
- **Session quality.** 2014-10-03 (vendor gap) is not an event session. The 2020 ZT bar gaps fall
  on no S4 entry or exit.

## (e) What I would change in round 2

H1 and H2 both fail on development, so the process gives no round 2 for these rules. If the topic
is reopened, it should be under a new registration:
1. **Use a survey-based surprise.** The NY Fed SME/SPD/SMP medians against the dot, as in SR 1204.
   R's 0.20 day-0 pass-through suggests the news is in the revision, not in the standing gap.
2. **Enter at T (the statement session), not T+1.** That would test whether any post-statement
   drift exists before the T+1 15:00 mark (it would overlap FOMC-1's window).
3. **Treat H2's reverse sign as a hypothesis, not a finding.** H2's consistent negative development
   (−3.0 bp, t −1.5; S5 at T+20 −5.0, t −1.98) means "late-quarter drift back toward the stale
   dot". It was found after looking and is only a hint, and validation has the opposite sign. It
   would need its own pre-registration and the untouched forward window.
4. **Fix the reference data.** Keep the date-correct GE tick and the pre-conversion GE expirations.

## (f) In plain language

After each quarterly dot plot, we bet that interest-rate futures for the end of next year would
drift toward the Fed's own forecast over the following quarter, sized by how far apart they were.
We also tested a second idea: six weeks later, the market keeps drifting away from a dot that has
gone stale. Neither earned money. From 2012 to 2018 the first bet made about a third of a basis
point per quarter, which is indistinguishable from zero. It lost money in 2019-2022, mostly when
the Fed cut to zero in March 2020 while the dots pointed higher. The second bet lost in six of
seven development years: if anything, the market drifted back toward the old dots late in each
quarter. The dots do move the market, but only on the day itself, by about a fifth of each
revision. That move is already priced by the next afternoon, when these trades would start.

## Files

- `study.py`: the study (deterministic and causal; ruff and `make check` pass).
- `results.json`: every statistic, benchmark, diagnostic, secondary, causality check, exclusion
  table and the `kill_criteria`.
- `events.csv`: one row per release. It holds dates, contract, dots, G, S, R, Δ, b and e (bp), w,
  w2, mark sources, rate changes and P&L. It holds no prices.
- `trials.jsonl`: 26 candidates, 184 rows.
