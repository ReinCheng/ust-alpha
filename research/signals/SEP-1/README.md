# SEP-1 · STIR convergence toward fresh SEP dots (H1), and DOT-1 · drift away from stale dots (H2): pre-registration

Written by Claude on 2026-12-05, before any futures price, settlement or return was read for this
study. What was looked at:

- the Federal Reserve's 59 SEP pages 2012-01-25..2026-09-16 (dot distributions and Table 1
  medians), entered into `configs/calendars/sep_medians.csv` (definition 3);
- the FOMC calendars (`configs/calendars/fomc_events.csv`, `fomc_dates.csv`), `configs/holdouts.toml`
  and the Federal Reserve's target-range table carried by the EQS-1 extract;
- the ZT session dates in `data/ref/v1/rolls_volume.parquet` (no price), to count sessions per hold;
- row counts only in the EQS-1 extract: whether the December contract of definition 4 has a bar
  starting 14:59 (or 14:00-14:58) New York on each pre-release, entry, DOT-1 decision and exit
  session 2012-2022 (no bar value was read; section 2), and the extract's manifest;
- the two papers below (full text) and the neighbouring studies' READMEs, FINALs and registry rows
  listed under "Prior exposure". PFD-1's round-1 results were **not** read; the orchestrator
  reported it rejected.

Changes after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Macro events › Central bank (dot-plot adjustment) (book E: weeks to months, STIR). Study
level **L1** (`PROCESS.md` section 1; candidate cards 40 SEP-1 and 46 DOT-1 in
`QUEUE_proposal_2026-12-05c.md`; Gemini DR#21 in `research/lit/gemini_app/fomc_minutes_sep_2026-12-05.md`).
One registration covers both cards: they share the data, the contract and the event clock, and
their positions overlap in the same contract. **DOT-1 is H2, judged separately with its own kill
criteria** (section 7), not a secondary of H1: it is a different hypothesis (anchoring to stale
guidance, Engstrom) whose sign is mostly the opposite of H1's in the second half of each quarter,
so putting it in H1's Holm family would mix a test and its counter-test. Fast track (section 2a):
Claude and Codex first, Grok and Antigravity later. The holdout is declared and removed from the
extract but not run at L1.

```
name / family / version: SEP-1 / monetary_policy.dot_plot_convergence / v1
                         DOT-1 (H2) / monetary_policy.dot_plot_anchoring / v1
lineage:        D'Amico, King and Torralba, NY Fed Staff Report 1204 = Chicago Fed Letter 527
                (September 2026): day-0 pass-through of SEP dot surprises 0.19-0.34; a VECM in
                which OIS forwards move toward the SEP by 0.27 (4 quarters ahead) and 0.13 (8
                quarters ahead) of the SEP-market gap per quarter, 2015-09..2025-06. Engstrom, FEDS
                2026-026 (May 2026): futures forecast errors load positively on the gap between the
                market path and the lagged SEP (anchoring), weakly. Section "Literature".
mechanism:      H1: markets discount the dots as conditional forecasts, so a fresh dot that sits
                away from the market is absorbed only partly on the day and the market keeps
                closing the gap over the next quarter. H2: between releases the last dots become a
                stale anchor; news moves the market away from them too slowly.
question:       H1: does a STIR position signed and sized by the gap between the new median dot
                for the end of next year and the market-implied rate for that date, entered at
                15:00 the session after each SEP statement and held to the session before the next
                one, earn money after tick-v1 costs, beyond the market's own reaction?
                H2: does a position in the direction of the market-minus-stale-dot gap, entered 30
                sessions after each statement and held to the same exit, earn money beyond the
                market's own six-week trend?
target:         P&L per SEP event in bp of rate per unit (1 unit = USD 3k DV01), and USD.
inputs+latency: SEP medians (public at the statement, about 14:00, before entry); 15:00 C1 marks;
                CME settlements and EFFR dated up to the session before the mark.
universe/time:  SEP releases with dots 2012-01-25 .. 2026-06-17; forward from the December 2026 SEP.
landing shape:  book E, four trades a year, about 60 sessions each (H2: about 30); one contract.
kill criteria:  section 7, fixed now.
```

**Sign, stated once.** STIR futures trade at P = 100 − r. The position is in units w of USD 3k DV01;
**w > 0 means short futures** (bet that the implied rate rises). Gross P&L per event in bp of rate:
g = w × 100 × (P_entry − P_exit) = w × (r_exit − r_entry), positive when the rate moves in the
direction the gap points. USD = 3,000 × g.

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.sep1`, which encodes
definitions 2-6 as functions so every study resolves the same events, dots and contracts).

1. **Session grid and marks** (`PROCESS.md` section 2b). Sessions = the ZT session dates of
   `rolls()`. The C1 mark of contract c on session s is the close of c's 1-minute bar starting
   14:59 on s; fallback (i) the close of c's last bar starting 14:00-14:58; fallback (ii) c's CME
   daily settlement for trade date s (`settlements()`, flagged; EQS-1 definition 8); otherwise none.
   A session excluded in `quality.csv` (`action` "exclude" for `root` "*" or the root) has no bar
   mark. Contracts are resolved in `instruments()` by root, named month, expiry month and a life
   covering the session, matched on id, symbol and date together.
2. **Event sessions** (`sep1.sep_events`). For SEP release (statement) date τ: T = the first
   session on or after τ; **pre** = T−1; **entry** = T+1; **exit** = the session before the next
   release's T; **DOT-1 decision** D = T+30 sessions, used only if at least 10 sessions remain to
   the exit. Every release with dots since 2012-01-25 is an event (none in March 2020: the SEP was
   cancelled). Entry at T+1 15:00 is FOMC-1's exit mark (FOMC-1 holds ZN from T−2 15:00 to T+1
   15:00), so the H1 hold overlaps FOMC-1's next window by one session (T_next−2 to T_next−1) and
   the non-SEP meeting inside each quarter; PFD-1's ZN hold (T+1 to T+21) overlaps the first third
   of every H1 hold in time. Both are Treasury futures; SEP-1 trades STIR.
3. **The dots** (`configs/calendars/sep_medians.csv`, `sep1.dot_pct`). For a release in year y0,
   `median_y1_pct` is the median of the published dot distribution for the end of y0+1 (the
   **next-year dot**), as published (the Fed's even-count rule: the mean of the two middle dots).
   From 2015-09 every value agrees with the printed Table 1 median to one decimal. Before 2014-09
   dots were plotted on a quarter-point grid with the zero lower bound shown at 0.25; those dots
   are recorded at 0.125 (the midpoint convention used since 2014-09-17), other dots as plotted.
   The **stale dot** for the same date is the previous release's median for the end of y0+1
   (`sep1.stale_dot_pct`; for a January or March release it is December's year-after-next column);
   none for 2012-01-25.
4. **Contract and market rate.** The traded contract is the quarterly STIR named **December of
   y0+1** (`sep1.target_contract`): GE for entries to 2022-03-31, SR3 after (EQS-1's splice, fixed
   from volume only; GE and SR3 with the same named month cover the same reference quarter, from
   the third Wednesday of December y0+1 to that of March y0+2; GE expires in December, SR3 in
   March). It never expires inside a hold. Its reference quarter starts about two weeks before the
   dot's date and covers the rate after the December meeting; it also carries about half a quarter
   of the expected change in early y0+2 (a small, mostly common bias, stated not corrected).
   The market's **policy-midpoint-equivalent rate** at a mark on session s is
   m(s) = r_c(s) − b(s) − e(s), in percent, where r_c = 100 − P_c (C1 mark) and:
   - **b, the root basis** (term and credit for GE, SOFR-EFFR for SR3), from CME settlements: for
     each trade date d, the same root's quarterly contract named N = `sep1.basis_named_month(d)`
     (the IMM month in month(d)+1..3) and the two ZQ contracts for the calendar months
     `sep1.basis_zq_months(N)` (fully inside its reference quarter):
     b_d = (100 − S_N,d) − mean(100 − S_ZQ1,d, 100 − S_ZQ2,d). b(s) = the mean of b_d over the 60
     trade dates ending with the session before s on which all three settlements exist; at least
     40 such dates or the event is excluded and listed (expected: none).
   - **e, EFFR versus the midpoint**: the mean over the same 60 dates of EFFR_d − midpoint_d
     (`effr()` by observation date; `sep1.target_midpoint_pct` from `target_range()`).
   - Fixed now and not tuned. Reason: 3-month LIBOR is no longer served by FRED (the fetch failed
     on 2026-12-05) and is not held; a futures-implied basis on the same root uses only held data,
     is known before the mark and puts GE and SR3 on one footing. Diagnostic 6 reports G without
     b and without e.
5. **H1 signal and position.** Gap G = 100 × (dot_{y0+1} − m(entry)), bp, with b and e ending at
   T (the statement session). w = `sep1.gap_weight`(G) = clip(G / 25, −1, 1) units: short futures
   when the new dot lies above the market. Enter at the entry C1 mark, exit at the exit C1 mark,
   one contract, no roll. If G is exactly 0, no position (zero P&L, counted).
   - **Survey-free surprise** (fixed now, used in diagnostic 1 and secondary S3):
     S = 100 × (dot_{y0+1} − m(pre)), the gap between the new dot and the market at 15:00 the
     session before the statement (b and e ending at T−2). We hold no SME, SPD/SMP or Bloomberg
     survey of the dots, so S is **not** the papers' surprise: it contains the standing gap between
     dots and market as well as the news. Its news part is isolated two ways: the dot revision
     R = 100 × (dot_{y0+1} − stale dot) (benchmark (c)), and the market reaction
     Δ = 100 × (r_c(entry) − r_c(pre)) (benchmark (b)).
6. **H2 (DOT-1) signal and position.** At D (definition 2): g = 100 × (m(D) − dot_{y0+1}) with the
   **same** dot (the one released at τ, by then stale), b and e ending at D−1; w2 = clip(g / 25,
   −1, 1), short futures when the market already sits above the stale dot (bet it keeps moving
   away). Same contract as H1, enter at D's C1 mark, exit at H1's exit. If D is undefined (fewer
   than 10 sessions left) the event is skipped and listed.
   - **The two rules point opposite ways whenever the market has not crossed the dot**: under H1
     the market moves toward the dot; at D, g has the sign of −G unless it crossed. H2 therefore
     tests whether convergence is over by D and reverses. Diagnostic 3 splits H1's P&L at D, which
     links the two.
7. **Costs (decision: `tick-v1`).** GE, SR3 and ZQ have no `desk-v1` entry (`PROCESS.md` section 3).
   Per unit and round trip, in bp of rate: c = 100 × tick + 2.50 / V, the tick of the entry
   definition (id, symbol and date), V = USD per bp per contract (GE and SR3 25, ZQ 41.67). For the
   deferred GE or SR3 contract (tick 0.005) c = 0.5 + 0.1 = **0.6 bp × |w|** per event. Stress
   (`tick-1.5`): 1.5 ticks plus the same fee (0.85 bp × |w|). A unit is 120 GE/SR3 contracts.
8. **Exclusions** (each event ends as traded, zero or listed): no dot for y0+1 (none expected); no
   entry mark under definition 1 (excluded); no exit mark (the next session with a mark, listed);
   fewer than 40 basis dates (excluded). Every event in a window is in its table.

## 2. Windows (`configs/holdouts.toml`, `[sep1]`; by release date) and counts

Counts come from the SEP table and the session calendar (exact). Coverage of the December contract
was counted on rows only.

| window | releases | H1 events | H2 (DOT-1) events | root | holds (sessions) | use |
|---|---|---|---|---|---|---|
| development 2012-01-01 .. 2018-12-31 | 29 (2012-01-25 .. 2018-12-19) | 29 | 28 (2012-04-25 skipped: 38-session hold) | GE | 38-74, median 62 | design; decides |
| validation 2019-01-01 .. 2022-09-30 | 14 (2019-03-20 .. 2022-09-21) | 14 | 14 | GE to 2022-03, SR3 2022-06 and 09 | 58-125 | veto only |
| holdout 2023-01-01 .. 2026-06-30 | 14 (2023-03-22 .. 2026-06-17) | 14 | 14 | SR3 | 57-68 | L1: declared, not run; neighbour-exposed |
| forward 2026-12-01 .. 2028-12-31 | about 8 with holds ending in the window | — | — | SR3 | — | the one clean confirmation |

- **Buffers, scored in no window:** 2022-12-14 (its hold runs to 2023-03-21; the extract stops at
  2022-12-30) and 2026-09-16 (its hold runs into December 2026, across this registration and the
  consumed window 2026-10-01..11-20).
- **Coverage (rows only):** the GE December contract has a 14:59 bar on every pre-release, entry,
  DOT-1 decision and exit session of development and validation, except two entries with only a
  14:00-14:58 bar (2017-06-15, 2019-03-21). SR3Z3 (2022-06 and 2022-09 events) has 14:59 bars on
  all four sessions. No settlement fallback is expected.
- **One long hold:** 2019-12-11 → 2020-06-09 (125 sessions, no March 2020 SEP) spans the March 2020
  cuts; validation is reported with and without it.
- **Regimes inside development:** 2012-01..2015-06 (14 events; the next-year dot at or near the
  zero lower bound until 2014, then far above the market) and 2015-09..2018-12 (15 events; the
  window SR 1204 also covers).

**Data.** `data/studies/sep1` (reader `ustalpha.studies.sep1`, built by
`scripts/study_extract_sep1.py` from the frozen EQS-1 extract; sessions 2010-06-01..2022-12-30;
nothing dated 2023 or later): 1-minute bars starting 14:00-14:59 New York of ZT (front and second,
`is_front`) and every outright GE, SR3 and ZQ contract; CME settlements of the STIR outrights; ZT
rolls; outright definitions; EFFR observations dated before 2022-12-30; FOMC calendars and
target-range changes before 2023; `quality.csv`; the SEP median table (releases before 2023, with
its source note); the desk's cost per order at USD 3k DV01 for ZT only (secondary S4). ES bars and
core CPI are dropped. SOFR is not needed (definition 4 uses futures settlements).

**Prior exposure, stated in full.** Footprint: GE and SR3 contracts named December of the next
year (ZQ January contracts and ZT in secondaries) at 15:00 marks from T−1 to the session before the
next SEP, signed by the dots.

- **FOMC-1** (validated, holdout spent 2023-2026). Its holdout read ZN from T−2 15:00 to T+1 15:00
  at every meeting 2023-01..2026-10 and published the gross per meeting. No STIR. SEP-1's entry is
  FOMC-1's exit mark; SEP-1's benchmark (b) and surprise S use STIR marks at T−1 and T+1, inside
  FOMC-1's window but on a different instrument.
- **PFD-1** (pre-registered 2026-12-05; reported rejected by the orchestrator; its round-1 files are
  not in this worktree and were not read). ZN from T+1 for 20 sessions, signed by the ZT move over
  the meeting, on development and validation only; its holdout (2023-01..2026-09) was declared and
  not run. Its signal is the market's own reaction, which is SEP-1's benchmark (b): if PFD-1 failed
  because the reaction carries no drift, that is information about (b), not about the dots.
- **ZQ-1** (rejected). Read ZQ settlements 2010-2022 and SR3 settlements 2018-2022 for an
  unconditional long six months ahead held to settlement; published by year (long ZQ earned at the
  zero lower bound, lost in 2017-2018 and 2022). That is close to benchmark (d) here. Its holdout
  was not run.
- **STIR-1** (Claude and Codex reject). Read SR1 and ZQ settlements 2018-05..2024-11 for SR1-ZQ
  spreads and funding turns; its validation (2022-12..2024-11) read ZQ settlement levels inside
  SEP-1's holdout dates, for spreads, not outright moves conditioned on dots. Its holdout was not
  run.
- **EQS-1** (in study; Claude and Codex round 1 running). Its studies read GE and SR3 contracts four
  and eight quarters out at month-end marks 2010-07..2022-12, conditioned on ES returns. These are
  often the same December contracts (eight quarters out at the zero lower bound, four from 2017):
  the same prices, another question (recorded under `PROCESS.md` section 4). Its holdout was not
  run.
- **TSM-1** (rejected): ZT and ZF trends only; its proposed SR3/GE strip rule was never computed.
- **No holdout run has read GE, SR3, SR1 or ZQ prices**, and no STIR statistic conditioned on the
  dots has been computed by this project in any window.
- **What the author knows (public history, not data).** The dot table read for this registration
  shows the dots of every window, holdout included, and the outline of the policy path is public:
  the next-year dot at the zero lower bound in 2012-2013; dots well above market pricing in
  2014-2016 that then came down (the risk named in card 40); the 2015 and 2016 liftoff delays; the
  2018 hikes; the 2019 cuts; March 2020; flat dots in 2020-2021 while the market priced liftoff; the
  2022 hikes outrunning the dots; the 2023-2025 path; the September 2026 hike. With 14 events,
  **validation is close to known in sign for several events** (2021-2022: market above the dots, the
  Fed then outran both). Development is partly blind (the dots are known; the futures path between
  them was not read). Consequence: the 2023-2026 window is not spent and stays the holdout,
  labelled **neighbour-exposed**; use is capped at `forward watch` until the forward window
  (releases from December 2026) is read.

## 3. Statistics

Per window (development and validation separately, never pooled; the holdout once, at L2):

- events by outcome (traded, zero, excluded with reason); marks by source; mean |w|; G, S, R and Δ
  by event;
- **per event**: mean gross, cost and net (bp per unit-weighted event, and USD at USD 3k DV01),
  sd, hit rate, worst event, the net without the best and without the worst event, the
  leave-one-year-out t range, by year, by root, by regime (definition note in section 2);
  annualised Sharpe (4 events a year); **NW t** with lag max(floor(4(n/100)^(2/9)), 2) and the
  plain t (holds do not overlap, so the plain t is valid; NW is the guard against serial
  correlation of consecutive events);
- **per unit of exposure**: Σ net / Σ |w| (bp per unit) and per unit-session (Σ net / Σ |w| × hold);
- the `tick-1.5` stress.

**Benchmarks** ((b) is a test, kill 2; (c) is a cap, kill 4; the others are reported). Same
contract, entry, exit and costs as the rule; sized with |w| equal to the rule's mean |w| in the same
window so that the comparison is per unit of exposure:
- (a) **Zero.**
- (b) **Reaction momentum** (PFD-1's signal type, on the same contract): sign of
  Δ = r_c(entry) − r_c(pre) (short futures if the rate rose over the meeting). For H2: **six-week
  trend**, the sign of r_c(D) − r_c(entry).
- (c) **Stale dots**: H1 with the stale dot in place of the new one (definition 3); separates the
  new release's information from a standing dots-minus-market gap. Undefined for 2012-01-25 (not
  traded in (c); H1 − (c) is computed on the 28 common events).
- (d) **Standing short**: w = +1 (short futures) at every event: the "dots above market" bias in
  pure form; the mirror of ZQ-1's long.

**Diagnostics** (reported, not tests):
1. **Day-0 pass-through.** OLS of Δ on S across events (bp per bp), with and without the stale-dot
   revision R as a second regressor; compare with SR 1204's next-year daily coefficient 0.34 (s.e.
   0.09) and intraday 0.26, which are against a survey surprise (not comparable in level; S
   includes the standing gap).
2. **Error-correction slope.** OLS of the hold's rate change r_c(exit) − r_c(entry) on G (and on G
   and R): the slope is the quarterly convergence coefficient, to compare with SR 1204's Γ2 of 0.27
   (4 quarters ahead) and 0.13 (8 quarters ahead); the next-year dot is 4-7 quarters ahead at our
   entries.
3. **Hold split.** H1 gross from entry to D and from D to exit (events with D); the correlation of
   H1's second half with H2.
4. **The dots-cycle book.** H1 + H2 per event with the positions netted in the one contract
   (w from entry to D, w + w2 from D to exit; cost on the traded change in position), per window.
5. **By regime, year and root**: 2012-01..2015-06 versus 2015-09..2018-12; GE versus SR3
   (validation); the 2019-12 hold separately.
6. **Basis sensitivity.** G and g with m = r_c (no b, no e), with b only, and with e only; the share
   of events whose sign of w changes.
7. **Marks.** H1 and H2 with settlement-only marks; the count of 2012-2015 marks (MDP 2 era) more
   than one tick from the settlement.
8. **Other hold lengths.** H1 exited 40 sessions after entry; H2 decided at T+20 and at T+40.
9. **Portfolio fit.** Correlation of H1 and H2 event P&L with FOMC-1 H1 (published trade logs),
   with PFD-1 and EQS-1 development trade logs when available, matched by calendar overlap.

## 4. Power, written down now

**Noise (own priors, not measured).** Change of the next-year December contract's rate over a
typical 62-session hold: about 8 bp in 2012-2014 (pinned near the zero lower bound), 15-20 bp in
2015-2018, about **15 bp across development**; 25 bp in validation (2020, 2022); about 20 bp in the
holdout. Over 30 sessions (H2): about √(30/62) × 15 ≈ **10.5 bp**. Own prior for the gap: |G| of
10-60 bp, so |w| is often near 1 (the MDEs below are at |w| = 1).

| sample | H1 events | H1 MDE (t 1.5) | H2 events | H2 MDE |
|---|---|---|---|---|
| development | 29 | 1.5 × 15 / √29 = **4.2 bp** an event (USD 12.5k) | 28 | 1.5 × 10.5 / √28 = **3.0 bp** |
| validation | 14 | 10.0 bp | 14 | 7.0 bp |
| holdout | 14 | 8.0 bp | 14 | 5.6 bp |

**What the literature implies (own arithmetic).** SR 1204's market error-correction coefficient
Γ2 is 0.27 per quarter at 4 quarters ahead and 0.13 at 8 (linear in the horizon in their model), so
about 0.17-0.27 per quarter at our 4-7-quarter horizon. With |G| of 15-40 bp the expected gross is
0.2 × |G| ≈ 3-8 bp an event at |w| ≈ 1: **at the development MDE**, so power is about one half if
the effect is as large as the VECM's point estimate, and lower if their 2015-2025 sample does not
carry to 2012-2014 (when the dots, not the market, did most of the moving; Γ1 = −0.10 and −0.09).
Their market regression has adjusted R² 0.02, and their VECM intercepts were not reported, so a
standing drift could be part of Γ2.

H2: Engstrom reports no mark-to-market magnitude. His hold-to-maturity coefficients on the SEP gap
(0.19-1.28 from 1 to 4 quarters, Table 10 Panel A, not significant) suggest that if 10-20% of the
eventual error shows within 30 sessions on a 20 bp gap, H2 earns 1-4 bp: **at or below its MDE**.

Under no effect, passing kill 1 has a chance of about 7% for each hypothesis, about 13% that at
least one of H1 and H2 passes. Costs are not the issue (0.6 bp × |w| against an expected 3-8 bp).
Money at the expected size: 4 events × 4 bp net × USD 3k ≈ USD 48k a year per unit, annual Sharpe
about 0.5 (4 / 15 × √4); STIR depth would allow more units (a use question, section 3 of
`PROCESS.md`).

## 5. Secondary family (development only; every variant counted; Holm, one-sided, six tests)

H1 (four):
- **S1 Current-year dot in ZQ.** Dot for the end of y0; the ZQ contract for January of y0+1
  (averages EFFR after the December meeting); m = r − e (no root basis; ZQ is EFFR); V = 41.67.
  December releases are skipped (the current-year surprise is always zero there, SR 1204): 22
  development events.
- **S2 Twenty-session hold.** H1 exited 20 sessions after entry (tests whether the convergence is
  front-loaded; 40 sessions is diagnostic 8).
- **S3 Survey-free surprise as the signal.** H1 with S (definition 5) in place of G.
- **S4 ZT instead of STIR.** H1's w in USD 3k DV01 of the ZT front contract (D = 1.9, USD 2,000 a
  point), C1 marks, rolls per `PROCESS.md` 2b; `desk-v1` at USD 3k per order (entry, exit, two per
  roll) × |w|; stress `tick-v1`. The two-year Treasury at the desk's own instrument and cost.

H2 (two):
- **S5 Decision at T+20** (wider window of drift away from the dot).
- **S6 Threshold.** H2 only when |g| > 15 bp (w2 as H2), else no trade.

Reported, not counted: the stress, by year and regime, benchmarks (a), (c), (d), the diagnostics.

## 6. Expectations written down now

- **H1, development.** The next-year dot sat at the zero lower bound in 2012-2013 while GE
  December contracts priced some liftoff, so H1 is mostly long futures then; in 2014-2016 the dots
  stood far above the market and came down, so H1 was short futures into a market that did not
  rise much; 2017-2018 the market rose toward the dots. My prior: mean net per event −2 to +5 bp, t
  between −0.5 and 1.5. Benchmark (d) probably loses in 2014-2016 and (c) is close to H1 in that
  period (dots barely moved), so kill 2 and the (c) cap are informative.
- **H1, validation.** 2019 (dots above market as the Fed cut: H1 short into a rally, likely loses),
  2020-2021 (flat dots below a market that priced liftoff: H1 long futures, the market then rose
  further: likely loses), 2022 (dots above market early, the Fed outran them: likely gains). Close
  to known in sign; it vetoes only.
- **H2.** Roughly the mirror of H1's second half: gains where H1 loses late in the quarter
  (2021-2022), loses where convergence continues.
- **What a result would mean.** A pass gives a quarterly STIR sleeve on a clock no survivor uses. A
  fail closes the survey-free dot-gap question for this data; a survey-based surprise (the papers'
  measure) would need the NY Fed survey history and would be a new registration.

## 7. Kill criteria (fixed now)

Judged at the decision cost `tick-v1` (`desk-v1` for S4 only), one unit = USD 3k DV01. H1 and H2 are
judged separately; each verdict stands alone.

**H1 (SEP-1):**
1. Development: mean net per event ≤ 0, or NW t < 1.5 → reject.
2. Development: H1 mean net per event ≤ benchmark (b)'s (reaction momentum, matched |w|) → reject:
   the dots must add to the market's own reaction.
3. Validation: mean net per event ≤ 0 → reject.
4. Caps (if 1-3 pass, at most `watch`): H1 ≤ benchmark (c) (stale dots) on the common development
   events; mean net ≤ 0 in either development regime (2012-01..2015-06 or 2015-09..2018-12);
   development net without the single best event ≤ 0; development net under `tick-1.5` ≤ 0.

**H2 (DOT-1):**
1. Development: mean net per event ≤ 0, or NW t < 1.5 → reject.
2. Development: H2 mean net ≤ benchmark (b) for H2 (six-week trend, matched |w|) → reject.
3. Validation: mean net ≤ 0 → reject.
4. Caps (at most `watch`): without the best event ≤ 0; `tick-1.5` ≤ 0.

**Both:** 5. **L1 → L2.** If 1-3 pass, Grok and Antigravity study it blind from the same brief,
then round 2; then one holdout run by Claude: mean net ≤ 0 → reject; otherwise `validated` if NW
t ≥ 1.0, else `watch`; labelled neighbour-exposed, use capped at `forward watch`. The forward window
is read after 8 releases; mean net > 0 is required before any other use. If H1 and H2 both pass,
the netted dots-cycle book (diagnostic 4) is the combination candidate, judged in COMBO-1.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b):
- this file, `[sep1]` and a `pending_studies.toml` entry come before any study; the
  pre-registration commit is pushed before dispatch, and the dispatch time is logged;
- the extract is built once by `scripts/study_extract_sep1.py` (from the frozen EQS-1 extract);
- Claude and Codex study it alone from `research/briefs/signal_sep1_study.md`; Grok and Antigravity
  use the same brief when their quota is free;
- review, then round 2 only if a rule passes development and validation; holdout only at L2;
- FINAL, `decision.json`, trials, registry, page.

## Literature checked (2026-12-05; both papers read in full from the PDFs)

- **D'Amico, King and Torralba**, "How Do Market Expectations React to the FOMC Dot Plot?", Federal
  Reserve Bank of New York Staff Reports no. 1204, September 2026, https://doi.org/10.59576/sr.1204
  (PDF https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1204.pdf; page
  https://www.newyorkfed.org/research/staff_reports/sr1204.html). **The same paper is Chicago Fed
  Letter no. 527** (stated on its cover; https://www.chicagofed.org/publications/chicago-fed-letter/2026/527).
  DR#21 and card 40 cite them as two sources; they are one.
  - Surprise = median SEP dot minus the **NY Fed survey** expectation (SME; before 2025 the pooled
    SPD and SMP), at matched horizons; Bloomberg survey for the macro controls from 2017. Standard
    deviations 12-26 bp across horizons; the December current-year surprise is always zero.
  - Market expectations: daily OIS forwards (Bloomberg); intraday 30-minute windows from fed funds
    futures, Eurodollar (pre-2021) and SOFR (2021-23) futures, OIS forwards from September 2023.
  - Figure 1 (2015-09..2026-06): day-0 coefficient pooled 0.22 (s.e. 0.04, daily OIS) and 0.20
    (0.02, intraday); **next year 0.34 (0.09) daily, 0.26 (0.05) intraday**; current year 0.19/0.24;
    following year 0.20/0.13; year after 0.10 (0.13). The DR#21 "t 3.8-10.0" is consistent with
    these (0.34/0.09 to 0.20/0.02).
  - Figure 3 (VECM, quarterly, 2015-09..2025-06, horizons 0-13 quarters, 133 observations): the
    market's error-correction coefficient **Γ2 = 0.27 at 4 quarters (5% level) and 0.13 at 8
    quarters (10%)**; the SEP's own Γ1 = −0.10 and −0.09 (10%); adjusted R² 0.02 for the market
    equation. DR#21's "+13% of the remaining gap per quarter" is the 8-quarter value only, and its
    "half-life about 2.8 quarters" is not in the paper (unverified).
  - Figure 4: after a 25 bp surprise eight quarters ahead and a 5 bp day-0 move, the OIS forward
    reaches about 18 bp after about two quarters; 90% bands wide.
- **Engstrom**, "Anchored to the Dot Plot: Central Bank Projections and Interest Rate
  Expectations", FEDS 2026-026, May 14, 2026, https://doi.org/10.17016/FEDS.2026.026 (PDF
  https://www.federalreserve.gov/econres/feds/files/2026026pap.pdf; page
  https://www.federalreserve.gov/econres/feds/anchored-to-the-dot-plot-central-bank-projections-and-interest-rate-expectations.htm).
  - Market expectations: Eurodollar futures to 2004Q4, fed funds futures from 2005Q1 (plus a
    constant 25 bp), horizons 1-4 quarters, quarterly; SEP sample 2012Q1-2026Q1 (56 observations).
    The dependent variable is the hold-to-maturity forecast error (futures rate minus realized
    rate), not a mark-to-market return.
  - Table 9 Panel A (SEP gap = current forecast minus lagged SEP, simple baseline): 0.05, 0.17,
    0.42, 0.76 at 1-4 quarters, none significant; Panel B (with macro-financial controls): 0.19,
    0.56, 0.98, 1.30, p 0.07 at 3-4 quarters. Table 10 Panel A (no controls): 0.19-1.28, t
    1.44-1.83, bootstrap p 0.14-0.24. "To a weaker extent" for markets than for surveys (abstract).
    No survey is needed for the market-based SEP gap, which is what H2 uses.
- **Gemini DR#21** (`research/lit/gemini_app/fomc_minutes_sep_2026-12-05.md`): the lead and its
  claims; every Gemini number is unverified unless restated above from the papers.
- **Data source**: Federal Reserve SEP pages, one per release, URL per row in
  `configs/calendars/sep_medians.csv` (fetched 2026-12-05).

## Amendments
