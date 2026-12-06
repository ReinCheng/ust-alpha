# EQS-1 · Equity sell-offs and unpriced Fed easing in STIR futures: pre-registration

Written by Claude on 2026-12-05, before any futures price, settlement or return was read for this
study. What was looked at:

- contract definitions in `data/ref/v1/instruments.parquet` (symbols, expirations, ticks) for ES,
  GE, SR3, ZQ and SR1, to fix the contract map and the GE-to-SR3 alignment (definition 7);
- `data/ref/v1/session_volume` (volume per contract and session, no price) for the GE and SR3
  contracts four quarters out, by quarter 2018-2023, to fix the splice date (definition 7);
- row counts only: 1-minute bar rows per root and year, and whether the target contract has a bar
  starting 14:59 or 14:00-14:59 New York on each month-end session (no bar value was read);
- the session dates of ES in `data/ref/v1/rolls_volume.parquet` (no price), to count month-end
  decisions;
- the levels of the two gate inputs, EFFR (`data/macro/effr.csv`) and core CPI
  (`data/macro/core_cpi.csv`), read **after** the gate rules and thresholds in definition 5 were
  written, only to count how many decisions each gate leaves on (section 2);
- `configs/holdouts.toml`, `configs/data_quality.csv`, the FOMC calendars, and the Federal
  Reserve's table of target-range changes (URL in definition 5);
- the published results of neighbouring studies, listed under "Prior exposure" in section 2.

Changes after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Rates and funding › STIR, equity-conditioned (book E: months). Study level **L1**
(`PROCESS.md` section 1; candidate card 39 in `QUEUE_proposal_2026-12-05b.md`; screen row CX-207 in
`research/ideas/screen_2026-12-05/SHORTLIST.md`). It runs on the fast track (section 2a): Claude
and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`. The holdout is
declared and removed from the extract but not run at L1.

```
name / family / version: EQS-1 / stir.equity_conditioned_easing_error / v1
lineage:        Schmeling, Schrimpf and Steffensen (SSS), "Monetary policy expectation errors",
                JFE 146(3), 2022, 841-858 (BIS WP 996 read in full). Fed funds futures 1990:11 and
                OIS 2001:12 to 2021:09, monthly: a fall in the S&P 500 in month t predicts positive
                excess returns on long money-market positions over the next 3-12 months; rises
                predict nothing; the excess returns are expectation errors (the Fed eases more than
                priced after large negative shocks), not term premia. Cieslak and Vissing-Jorgensen,
                RFS 34(9), 2021: the policy reaction itself. Section "Literature" gives the numbers.
mechanism:      After a large equity fall the Fed eases (or delays tightening) by more than the
                futures price, because investors under-learn its reaction to rare negative shocks.
                The forward rate about a year out then drifts down over the following months.
question:       After a month in which S&P 500 futures fell, does a long position in the STIR
                contract about four quarters out (eight at the zero lower bound), sized by the
                fall and held three months, earn money after costs, more per unit of exposure than
                being long the same contract every month?
target:         H1 (decides). Monthly book P&L in bp of rate per unit (1 unit = USD 3k DV01), and USD.
inputs+latency: ES 15:00 New York marks (signal ends at the entry mark); EFFR as published before
                the decision; core CPI with a two-month lag; the Fed's target-range table.
universe/time:  month-end decisions 2010-07 .. 2026-08; forward from 2026-12.
landing shape:  book E, one decision a month, about a third of months open a tranche; up to
                three tranches open, at most 1 unit in all.
kill criteria:  section 7, fixed now.
```

**Sign, stated once.** STIR futures trade at 100 minus a rate. A long position gains when the
contract's rate falls. All P&L is in bp of rate: gross = 100 × (P_exit − P_entry) per unit of
weight, positive when the priced rate fell. SSS's excess return f − i (fixed minus realised) is
positive in the same case.

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.eqs1`).

1. **ES grid and marks** (`PROCESS.md` section 2b). The C1 mark of ES contract c on session s is the
   close of c's 1-minute bar starting 14:59 on s; fallback: the close of c's last bar starting
   14:00-14:58 on s; otherwise no mark. The front contract is `front_id` of the roll table; the
   position "rolls" (for returns) at 15:00 on the session before the front switches. G is the set of
   sessions on which the ES front has a C1 mark. A session excluded in `quality.csv` (`action`
   "exclude", `root` "*" or ES, `schema` "*" or "ohlcv-1m"; in the extract 2014-10-03) has no mark.
   Early-close sessions (for example the day after Thanksgiving) have no bar after 13:15 and so no
   mark.
2. **Daily ES return.** For consecutive G sessions j−1, j and c the front on j:
   ret_j = P_j^c / P_{j−1}^c − 1 with C1 marks of c (c's mark on j−1 is its mark as the second
   contract; if absent, c's last earlier C1 mark, listed). A return never spans two contracts.
3. **Decision session.** d_m = the last G session of calendar month m. Every decision, entry and
   exit happens at the C1 mark (15:00) of a decision session.
4. **Signal.** r_m = Π (1 + ret_j) − 1 over the G sessions j with d_{m−1} < j ≤ d_m, **excluding**
   the returns of the two FOMC sessions of every statement τ in `fomc_events.csv` (scheduled and
   unscheduled): T* = the first G session on or after τ, and the G session before T*. That removes
   the pre-announcement day (the 24-hour pre-FOMC drift ends at the statement) and the announcement
   day itself, so the signal is equity news the Fed may react to, not the equity market's reaction
   to the Fed. SSS use the full calendar-month return; secondary 6 is their exact definition.
5. **Gates at d_m** (fixed before the gate inputs were read).
   - **G1, room to ease (routes the contract; never turns the trade off).** e_m = the last EFFR
     observation dated strictly before d_m (the New York Fed publishes EFFR for day t at about
     09:00 on t+1). If e_m ≥ 1.00 the trade uses the contract four quarters out; if e_m < 1.00 it
     uses the contract eight quarters out (definition 7). Reason: SSS's predicted error per 10%
     fall is 26-35 bp on 6-12-month horizons (Table 5 below), which needs room to ease below the
     priced path. At the zero lower bound the one-year forward is pinned near zero, but the
     two-year forward still prices the liftoff path, and that path is what the Fed moved after
     equity falls when it could not cut. The 1.00% floor is the value proposed in Gemini Deep
     Research #20 (unverified) and is about four 25 bp cuts of room. Secondary 2 drops the routed
     trades (no trade below 1.00%).
   - **G2, not fighting inflation (turns the trade off).** π_k = 100 × (I_k / I_{k−12} − 1), the
     year-on-year change of core CPI (FRED CPILFESL, latest vintage), where k is the latest
     reference month on or before m − 2 that has a value (CPI for month m − 1 is normally released
     in the middle of month m, but releases slip: the October 2013 and late-2025 shutdowns; the
     two-month lag never needs a release calendar). G2 is **off** when π_k > 3.0 **and** either
     π_k > π_{k−6} (inflation rising) or the target range was raised with an effective date in
     the 183 days up to d_m (the Fed is hiking). The hikes come from the Federal Reserve's table
     (https://www.federalreserve.gov/monetarypolicy/openmarket.htm, read 2026-12-05; the extract
     carries its rows effective before 2023 in `calendars/fed_target_range.csv`). Reasons:
     - SSS's mechanism is easing after negative shocks. A Fed hiking against inflation, or facing
       rising inflation above target, does not ease after an equity fall; then stocks fall
       *because* of the policy path. Bauer, Pflueger and Sunderam (2024) show that the perceived
       inflation response in the Fed's rule rose from near zero to about one after the March 2022
       liftoff.
     - 3.0% core CPI is roughly 2.5-2.7% core PCE (the CPI-PCE wedge is a few tenths; own rough
       figure), half a point or more above the 2% target. Gemini's rule uses "core PCE > 3% and
       rising"; core PCE is not held, so CPI is used, which makes the gate slightly stricter.
     - A level threshold alone would not do: SSS's sample includes aggressive easing in 1990-1991
       with core CPI near 5%. The gate needs inflation that is high *and* still worsening or being
       fought.
     - **Honesty:** the rule was written knowing that long STIR lost in 2021-2022 and that the Fed
       hiked through 2023 (Gemini DR#19 and #20, ZQ-1's published validation). Its effect on
       validation is therefore known in outline (it switches off 2021-07..2022-09), and validation
       cannot test G2. G2 is inert in development (π_k ≤ 2.31 throughout). Only the holdout and the
       forward window test it. Diagnostic 5 reports H1 without G2 in validation.
6. **Tranche.** If G2 is on and r_m < 0: open a tranche of weight q_m = min(−r_m / 0.10, 1) / 3
   units. Otherwise (r_m ≥ 0, or G2 off) no tranche; the decision scores zero. Linear sizing in the
   fall is SSS's own specification (their equation 11: a separate slope on negative returns); the
   cap at a 10% fall and the 1/3 keep the book at most 1 unit with three tranches open. No burn-in,
   no fitted threshold.
7. **Contract map and splice.**
   - A quarterly STIR contract is named by an IMM month N (March, June, September, December). Its
     reference quarter starts on the third Wednesday of N. For GE (3-month Eurodollar), N is the
     expiry month: the LIBOR deposit starts at its last trading day (checked in the definitions:
     GEM0 expires 2010-06-14). For SR3 (3-month SOFR), N is the *start* of the averaging period and
     the contract expires three months later (checked: SR3M8 expires 2018-09-18). **So GE named N
     and SR3 named N cover the same reference quarter.** In expiry order this is the "one-contract
     shift" of the splice literature (the n-th expiring GE matches the (n+1)-th expiring SR3; Gemini
     DR#20 cites Acosta, Brennan and Jacobson, FEDS 2024-034, not read here). The map below is by
     named month, so no further shift is applied.
   - **Four quarters out (e_m ≥ 1.00):** the IMM month N in {m+9, m+10, m+11}; the reference
     quarter starts 8.5-11.7 months after d_m; at exit it is still 6-8 months ahead.
   - **Eight quarters out (e_m < 1.00):** the IMM month N in {m+21, m+22, m+23}.
   - **Root:** GE for decisions d_m ≤ 2022-03-31; SR3 for d_m ≥ 2022-04-01. Fixed from volume only:
     the median session volume of the four-quarters-out SR3 contract first exceeded GE's in 2022 Q2
     (about 88k against 75k contracts; GE about 50x SR3 in 2019-2020, 2-6x in 2021, and GE delisted
     in 2023). A tranche keeps its contract to exit; the splice never falls inside a hold.
   - Under the gates, **every H1 tranche of development and validation is GE and every holdout or
     forward tranche is SR3**: no H1 decision is on between 2021-07 and 2022-09. The decision
     instrument in use (SR3, SOFR) is therefore not the one tested before the holdout (GE, LIBOR).
     Diagnostic 4 measures the gap on the same reference quarters.
   - **Resolution:** the outright definition in `instruments()` with that root, the named month
     (GE: expiration month = N; SR3: expiration month = N + 3) and a life covering d_m; matched by
     id, symbol and date together (CME reuses one-digit-year symbols a decade apart).
8. **STIR marks.** For contract c on decision session s, in this order: (i) the close of c's
   1-minute bar starting 14:59; (ii) the close of c's last bar starting 14:00-14:58; (iii) c's CME
   daily settlement for trade date s (`settlements()`, flagged; CME's settlement procedure and time
   for these contracts were not checked here); (iv) none. Coverage counted at registration (rows
   only, on the last GE session of each month 2010-06..2022-12): the GE four-quarters-out contract
   has a 14:59 bar on 144 of 151 month ends and a 14:00-14:59 bar on 146; the rest are early-close
   sessions or a symbol matched to two definitions, so the settlement fallback is expected a handful
   of times. SR3 four quarters out has a 14:59 bar on 10-12 month ends a year from 2021 (0-4 a year
   in 2018-2020); ZQ five months out has a 14:00-14:59 bar on 9-12 a year but a 14:59 bar on only
   1-8, so secondary 1 leans on fallback (ii). Entry with no mark under (i)-(iii): the tranche is
   excluded and listed. Exit with no mark: the next G session with a mark, listed. Expected: none.
   The extract's 1-minute bars of 2010-06-07..2015-11-19 may contain implied spread-leg prints
   (`quality.csv`, "MDP 2 era"); diagnostic 3 compares marks with settlements.
9. **P&L.** Tranche gross g = q × 100 × (P_c(exit) − P_c(entry)) in bp of rate × units; USD =
   3,000 × g. Exit = the C1 mark of d_{m+3} (three months). One contract, no roll.
10. **Costs (decision: `tick-v1`).** GE, SR3 and ZQ have no `desk-v1` entry (`PROCESS.md` section 3),
    so the decision cost is `tick-v1`: one tick of the entry definition (id, symbol and date) plus
    USD 2.50 per contract per round trip. Per unit of weight, in bp of rate:
    c = 100 × tick + 2.50 / V, with V = USD per bp per contract (GE and SR3: 25; ZQ: 41.67). For a
    deferred GE or SR3 contract (tick 0.005) c = 0.5 + 0.1 = 0.6 bp. Tranche cost = q × c, booked in
    the tranche's first book month. Stress (`tick-1.5`): 1.5 ticks plus the same fee.
11. **Book (the decision series).** For calendar month k, the open tranches are those entered at
    d_m with m < k ≤ m + 3. Book gross B_k = Σ_open q_m × 100 × (P_c(d_k) − P_c(d_{k−1})), marks per
    definition 8 on each month-end session; book net = gross − the costs booked in k. The monthly
    book telescopes exactly to the sum of tranche P&L. **Book months are non-overlapping calendar
    returns**, which removes the overlapping-holding-period problem that makes standard tests on
    overlapping 3-12-month returns over-reject (Bauer and Hamilton, RFS 2018; Gemini's claimed
    size of the distortion is unverified). A window's book is built only from tranches whose
    decision lies in the window; its months run from the first decision month + 1 to the last
    decision month + 3, zeros included.
12. **Exposure.** x_k = Σ_open q_m (units); the per-unit return of a rule is Σ_k net_k / Σ_k x_k
    (bp per unit-month).
13. **Exclusions** (in this order; every decision ends as tranche, zero or listed): (1) G2 off;
    (2) r_m ≥ 0; (3) no entry mark (definition 8); (4) outside the extract (none by construction:
    validation decisions end 2022-09, so exits are on or before 2022-12-30).

## 2. Windows (`configs/holdouts.toml`, `[eqs1]`; by decision session d_m)

Counts of decisions and gate states come from the session calendar, the EFFR and core CPI levels
and the Fed's table (exact). Tranche counts need ES returns and are **estimates from public S&P
500 history** (about a third of months fall), to be replaced by the studies' exact counts.

| window | decisions | G2 on | of which e ≥ 1.00 (4 quarters out) | routed, e < 1.00 (8 quarters out) | tranches (estimate) | book months | use |
|---|---|---|---|---|---|---|---|
| development 2010-07-01 .. 2018-12-31 | 102 | 102 | 19 (2017-06 .. 2018-12) | 83 | about 33-36 (about 4 at e ≥ 1.00) | 104 | design; decides |
| validation 2019-01-01 .. 2022-09-30 | 45 | 30 | 14 (2019-01 .. 2020-02) | 16 (2020-03 .. 2021-06) | about 8-10 | 47 (about 15 zero by G2) | veto only (largely known, below) |
| holdout 2023-01-01 .. 2026-08-31 | 44 | 29 | 29 | 0 | about 8-10 | 46 (about 12 zero by G2) | L1: declared, not run; partly exposed |
| forward 2026-12-01 .. 2028-11-30 | 24 | read at run time | — | — | about 8 | — | the one clean confirmation |

- G2 is off in validation for 2021-07 .. 2022-09 (15 decisions) and in the holdout for 2023-01 ..
  2023-12 (hikes) and 2025-03, 2025-11, 2025-12 (core CPI above 3.0% and above its value six
  months earlier). Four holdout decisions and one validation decision (2021-06) have π_k within
  0.1 point of 3.0: the gate's latest-vintage CPI may differ from the first release there.
- **Buffers, scored in no window:** decisions 2022-10 .. 2022-12 (G2 off for all three; their exits
  fall in 2023) and 2026-09 .. 2026-11 (already in the past at registration; exits after it).
- **What this means for power.** The literature's regime (policy rate clearly above zero) gives
  about four development tranches. H1 routes the zero-lower-bound months to the two-year forward to
  keep a testable sample; secondary 2 is the strict-floor version and cannot be tested with power
  before the forward window.

**Data.** `data/studies/eqs1` (reader `ustalpha.studies.eqs1`, built by
`scripts/study_extract_eqs1.py`; sessions 2010-06-01 .. 2022-12-30; nothing dated 2023 or later):
1-minute bars 14:00-14:59 New York of ES and ZT (front and second contract, `is_front`) and of every
outright quarterly GE and SR3 and every outright ZQ contract; CME daily settlements of those STIR
outrights; ES and ZT rolls; outright definitions of the five roots; EFFR observations dated before
2022-12-30; core CPI reference months to 2022-11 (published by 2022-12-13); FOMC calendar rows and
target-range changes effective before 2023; `quality.csv`; the desk's cost per order at USD 3k DV01
for ZT only (secondary 5). SR1 is not included.

**Prior exposure, stated in full.** Family `stir.equity_conditioned_easing_error`. Footprint: GE
and SR3 contracts four and eight quarters out (ZQ five months out in a secondary; ZT in another)
at month-end 15:00 marks, conditioned on the month's ES return.

- **ZQ-1** (rejected; `research/signals/ZQ-1/FINAL.md`). Its studies read ZQ daily settlements
  2010-2022 and SR3 settlements 2018-2022 for an *unconditional* long (six months ahead, held to
  settlement) and a forecast rule. Published by contract year: long ZQ earned at the zero lower
  bound (+3.25 bp, t 3.06), lost in 2017 (−13.8) and 2018 (−12.3) as hikes were priced late, gained
  in 2019 (+14.7) and 2020 (+57.1), lost in 2022 (−64.7); SR3 in validation +2 to +5 bp per trade.
  These are benchmark (b)'s neighbours: **the unconditional long is known to have lost in the
  development years at e ≥ 1.00 (2017-2018)**. Its holdout (contract months 2023-01 .. 2026-10) was
  **not run** (`registry.toml`: "not run (rejected); clean"; there is no ZQ-1 `HOLDOUT.md`). No
  equity-conditioned statistic was computed.
  - The comment in `[stir1]` and STIR-1's README that "the ZQ-1 holdout read outright ZQ
    settlements of 2023-2026" contradicts ZQ-1's FINAL and registry. I treat the FINAL as correct;
    flagged for the orchestrator.
- **STIR-1** (in study; Claude and Codex reject). It read SR1 and ZQ settlements 2018-05 .. 2024-11
  (development and validation) for SR1-ZQ spreads, month-end and tax-date funding turns. Its
  validation (2022-12 .. 2024-11) read ZQ settlement levels inside EQS-1's holdout period, for
  spreads, not outright moves conditioned on equities. Its holdout (2024-12 .. 2026-10) was not run.
- **TSM-1** (rejected). ZT and ZF trends only; its report proposed, and never computed, a rule on
  the SR3/GE strip 4-8 quarters out.
- **Equity reads.** REB-1, XA-1, XMOM-1, VVR-1, TAIL-1 and PRE-1 read ES bars before 2023 (REB-1's
  extract to 2023-03-17); REB-1 and XMOM-1 computed ES month-to-date and trailing returns to
  2023-03; TAIL-1 read the ES option tail panel. None conditioned a STIR contract on them. No
  holdout run has read ES bars of 2023-2026 (XMOM-1's and REB-1's holdouts are unrun).
- **FOMC-1, EOM-1, COMBO-1** read Treasury futures only (no STIR); COMBO-1's frozen forward book
  (2027) holds FOMC-1, EOM-1 and OFI-1b. EQS-1's portfolio-fit diagnostic uses their published
  development and validation trade logs.
- **No holdout run has read GE, SR3, SR1 or ZQ prices** (the four `HOLDOUT.md` files in the repo
  are EOM-1, FOMC-1, OFI-1 and SEAS-1; none reads STIR or ES). No GE price was ever read by any
  study.
- **What the author knows (public history, not data).** The outline of every policy episode in
  every window is public and known to me: the August 2011 calendar guidance, the 2013 taper
  tantrum, the September 2015 delay, the 2016 dot cuts, the December 2018 sell-off and the January
  2019 pivot, the 2019 insurance cuts, the March 2020 cuts, the 2022 hikes, the March 2023 bank
  failures, the 2024-2025 cuts, the April 2025 tariff sell-off, the September 2026 hike (from the
  Fed's table). With about ten tranches a window, **validation is close to known**: its four
  e ≥ 1.00 tranches are expected to include 2019-05 and 2020-02, both followed by cuts. Development
  is only partly blind (its largest tranches, 2011-08/09 and 2018-10/12, are famous episodes), and
  the holdout is partly exposed in the same way.
- **Consequence.** No rule on EQS-1's target was chosen from any price. Under `PROCESS.md`
  section 4 the 2023-2026 window is not spent and stays the holdout, labelled **partly exposed
  holdout**; use is capped at `forward watch` until the forward window (decisions from 2026-12) is
  read.

## 3. Statistics

Per window (development and validation separately, never pooled; the holdout once):

- decisions by outcome (tranche, zero, excluded with reason); tranches by root and horizon (four or
  eight quarters out); mean q; marks by source (definition 8);
- **the book series**: mean gross, cost and net per book month (bp × units, and USD at USD 3k
  DV01 per unit), sd, hit rate of non-zero months, annualised Sharpe (12 months), worst month,
  maximum drawdown; **NW t** with lag max(floor(4(T/100)^(2/9)), 2) on the monthly book, and the
  plain t;
- per tranche: mean gross and net, per unit of weight (Σ net / Σ q) and per unit-month
  (definition 12); best and worst tranche and the mean without each; leave-one-year-out t range; by
  year; the routed (e < 1.00) and four-quarters (e ≥ 1.00) tranches separately; the `tick-1.5`
  stress.

**Benchmarks** ((b) is a test, kill 2; the others are reported):

- (a) **Zero.**
- (b) **Unconditional long** (ZQ-1's question on this contract map): at every decision with G2 on,
  a tranche of q = 1/3 in the same contract (routing included), three months, same costs. Compared
  per unit-month of exposure.
- (c) **Rally rule.** q = min(r_m / 0.10, 1) / 3 after up months (r_m > 0), long, same contracts.
  SSS find rally slopes of about zero. Report H1 − (c) per book month with its NW t.
- (c') **Symmetric rule.** Long after falls (H1) and short after rises with weight min(r_m/0.10,
  1)/3. Report it and its difference from H1.

**Diagnostics** (reported, not tests):

1. **SSS-comparable slopes.** Across G2-on decisions, regress the full-unit three-month change
   ΔR_m = 100 × (P_c(d_{m+3}) − P_c(d_m)) (bp; the H1 contract, also for up months) on
   1{r ≤ 0}, r·1{r ≤ 0}, 1{r > 0}, r·1{r > 0} (SSS equation 11; slope in bp per 1% of ES). Inference
   three ways: NW (lag 2) on all decisions; OLS t on each of the three non-overlapping subsamples
   (decisions m ≡ 0, 1, 2 mod 3), reported separately; and a circular block bootstrap of decision
   months (block 3). The non-overlapping subsamples are the guard against overlap-driven
   over-rejection.
2. **Concentration**: the share of development net from the three largest tranches.
3. **Marks**: H1 with settlement-only marks; the number of 2010-2015 marks that differ from the
   settlement by more than one tick (MDP 2 implied prints).
4. **SR3 shadow of GE tranches**: for every GE tranche from 2018-06 on, the same rule on the
   same-named SR3 contract with settlement marks; the GE − SR3 difference per tranche (the LIBOR-OIS
   basis effect; LIBOR-OIS widened in early 2018 and March 2020).
5. **Gate audit**: H1 without G2 in validation (adds 2021-07 .. 2022-09: the regime the gate was
   built to exclude, known to have lost); G2 with only the "rising" clause and with only the
   "hiking" clause; G1 thresholds 0.25% and 2.00% (routing only).
6. **Latency**: the signal ending at ES's 14:29 bar close, entry unchanged at 15:00.
7. **Other horizons**: the contract two and six quarters out (routing unchanged); a six-month hold.
8. **Portfolio fit**: correlation of the monthly book with FOMC-1 H1 and EOM-1 monthly P&L (from
   their published development and validation trade logs), all months and down-equity months.
9. **Events**: the five largest tranches with their dates, r_m, contract, ΔR and the FOMC actions
   inside the hold.

## 4. Power, written down now

**What SSS measure and what we trade.** SSS's excess return rx(n) = f(n) − i is the *hold-to-
maturity* error of an n-month rate fixed at a month end (n = 3, 6 for fed funds futures; 3-12 for
OIS). Our tranche is a three-month *mark-to-market* revision of a three-month forward rate that
starts about a year ahead. Under SSS's learning story the market prices the error as cuts arrive,
so a fraction φ of the eventual error shows within three months. Own bridge, not a measurement:

- SSS Table 5: per 1% fall, the eventual error is 1.77 bp (FF 3m), 2.57 (FF 6m), 2.60 (OIS 9m) and
  3.45 (OIS 12m); for the forward a year out it is plausibly 3.5-5 bp (expectation errors grow
  with the horizon: Table 1, 6.2 → 24.1 bp from 3 to 12 months).
- With φ between 1/3 and 2/3, the three-month revision is k ≈ 1.2-3.3 bp per 1% fall. A 10% month
  (q = 1/3) gives about 4-11 bp × units, USD 12-33k; a typical 3% fall (q = 0.1) about 0.4-1.0 bp,
  USD 1-3k.
- E[P&L per book month] ≈ P(fall) × E[q × k|r|] = 0.35 × k × E[r²|fall] / 30 ≈ 0.2 k bp, taking
  E[r²|fall] ≈ 17 (%²: mean fall about 3.3%, sd about 2.5%).

**Noise (own estimates).** The monthly change of the traded rate: about 8 bp in development (the
two-year forward at the zero lower bound and the one-year forward in 2017-2018), 15 bp in
validation (2020), 12 bp in the holdout. Book exposure: E[x²] ≈ 3 × 0.35 × E[q²|fall] +
6 × (0.35 × E[q|fall])² ≈ 0.029, so the book's monthly sd ≈ 0.17 × that noise. NW inflation about
1.15.

| sample | book months (active) | book sd, active months (bp) | MDE per active month (t 1.5) | MDE per book month, zeros included | detectable k (bp per 1% fall) |
|---|---|---|---|---|---|
| development | 104 (104) | 1.4 | **0.23** (USD 690) | 0.23 | k ≥ 1.15 |
| validation | 47 (32) | 2.6 | 0.78 | 0.53 | k ≥ 3.9 |
| holdout | 46 (34) | 2.0 | 0.60 | 0.44 | k ≥ 3.0 |
| development, e ≥ 1.00 only (S2) | 104 (21) | about 1.4 | about 0.5 | about 0.1 | not testable (about 4 tranches) |

Zero months (gate off) shrink the mean and the sd together, so the t is about that of the active
months alone; the table gives both scales.

**Verdict on power.**
- Development detects the effect only if at least a third of the literature's eventual error
  appears within three months *and* the zero-lower-bound liftoff channel works like the easing
  channel. It is driven by about 30 routed tranches, a mechanism SSS do not test separately.
- In the regime the literature describes (policy rate above about 1%), the sample before the
  forward window is about eight tranches (four in development, four in validation). No test is
  possible there; the e ≥ 1.00 subset is reported and capped in kill criterion 4, not tested.
- Under no effect, the chance of passing kills 1-3 is about 0.067 × 0.5 × 0.8 ≈ 3%.
- Cost is not the issue: about 0.6 bp × q per tranche, about 0.02 bp per book month against an
  expected 0.2-0.7.
- Money: at k = 2, about 0.4 bp per book month, USD 1.2k a month (about USD 14k a year at 1 unit),
  annual Sharpe near 1 if the noise estimate holds, with heavy tails: one 2020-like month can be a
  year's P&L. STIR depth (four-quarters-out volume 100-350k contracts a day in 2023-2026) leaves
  room to size up; that is a later use question (`PROCESS.md` section 3).

## 5. Secondary family (development only; every variant counted; Holm, one-sided)

1. **ZQ five months out.** The fed funds contract for calendar month m + 5 (expiration month
   m + 5), H1's signal, G2 and weights, no routing (at the zero lower bound it is pinned: the
   censoring test). V = 41.67. Closest to SSS's FF 3-6-month horizons.
2. **Strict floor.** H1 with no trade when e_m < 1.00 (no routing): the regime of the literature.
3. **One-month hold.** Exit at d_{m+1}; weight min(−r_m / 0.10, 1) (no overlap, so no 1/3).
   CX-207's sketch.
4. **Bottom-quintile trigger** (CX-207). A tranche of q = 1/3 when r_m is at or below the 20th
   percentile of r over all earlier decisions from 2010-07 (expanding; at least 24 earlier
   months, so the first decision is 2012-07); G2 and routing as H1.
5. **ZT instead of STIR.** The same signal, G2 and weights; long q × USD 3k DV01 of ZT
   (D = 1.9, USD 2,000 a point), C1 marks, rolls per `PROCESS.md` 2b, three months; `desk-v1`
   at USD 3k per order (entry, exit, two per roll) × q. The two-year Treasury carries the same
   policy-path error, at the desk's own instrument and cost.
6. **SSS's signal.** H1 with r_m the full calendar-month ES return (no FOMC-day exclusion).

6 tests. Reported, not counted: the stress, by year, the routed and four-quarters split, the
benchmarks other than (b), the diagnostics.

## 6. Expectations written down now

- **Development.** About 30 routed tranches 2010-2016 and about 4 four-quarters tranches in 2018.
  The largest falls (2011-08/09, 2012-05, 2015-08/09, 2016-01, 2018-10, 2018-12) were followed by
  dovish turns (calendar guidance, delayed liftoff, fewer dots, the 2019 pivot), so I expect a
  positive mean. But (b) also earned at the zero lower bound (ZQ-1: liftoff priced too early), so
  kill 2 is the real test. My prior: development mean net per book month 0.1-0.4 bp, t near 1-2.
- **Validation.** Positive with high probability from public knowledge (2019-05 and 2020-02 before
  the 2019 and 2020 cuts; 2020-03 routed into the two-year forward after the crash). It vetoes
  only, and passing it is weak evidence.
- **What a result would mean.** A pass gives a small, crisis-convex STIR sleeve that should earn
  when FOMC-1 and EOM-1 are most likely to lose. Its use regime (policy rate near 4%, SR3) is
  tested only in the holdout and the forward window. A fail closes the equity-conditioned STIR
  question at the three-month horizon for this data.

## 7. Kill criteria (fixed now)

Judged at the decision cost `tick-v1` (`desk-v1` for secondary 5 only), unit USD 3k DV01.

1. **Development:** H1 book mean net per month ≤ 0, or NW t < 1.5 → reject.
2. **Development, against the unconditional long:** H1 net per unit-month ≤ benchmark (b)'s net
   per unit-month → reject. Without this the rule is ZQ-1's premium in disguise.
3. **Validation:** H1 book mean net ≤ 0 → reject.
4. **Use-regime cap:** if 1-3 pass but the H1 tranches at e ≥ 1.00 have a mean net ≤ 0 in
   development, or in validation (each separately) → at most `watch`.
5. **Concentration cap:** if 1-3 pass but the development mean net without the single best tranche
   ≤ 0 → at most `watch`.
6. **Stress:** if 1-3 pass but the development mean net under `tick-1.5` ≤ 0 → at most `watch`.
7. **L1 → L2:** if 1-3 pass, Grok and Antigravity study it blind from the same brief, then round 2.
   Then one holdout run by Claude:
   - H1 book mean net ≤ 0 → reject;
   - otherwise `validated` if NW t ≥ 1.0, else `watch`;
   - labelled a partly exposed holdout (section 2), use capped at `forward watch`.

   The forward window (decisions from 2026-12) is read after 24 decisions; mean net > 0 is
   required before any other use.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b):
- this file, `[eqs1]` and a `pending_studies.toml` entry come before any study, and the
  pre-registration commit is pushed before dispatch;
- the extract is built once by `scripts/study_extract_eqs1.py`;
- Claude and Codex study it alone from `research/briefs/signal_eqs1_study.md`; Grok and Antigravity
  use the same brief when their quota is free;
- then review, and round 2 only if a rule passes development and validation;
- the holdout only at L2;
- then FINAL, `decision.json`, trials, registry, page.

## Literature checked (2026-12-05)

- **Schmeling, Schrimpf and Steffensen**, "Monetary policy expectation errors", *Journal of
  Financial Economics* 146(3), 2022, 841-858, doi 10.1016/j.jfineco.2022.09.005 (record:
  https://ideas.repec.org/a/eee/jfinec/v146y2022i3p841-858.html). Read in full as BIS Working
  Paper 996 (January 2022): https://www.bis.org/publ/work996.htm (PDF
  https://www.bis.org/publications/working-paper-996-monetary-policy-expectation-errors.pdf). The
  JFE accepted manuscript (https://openaccess.city.ac.uk/id/eprint/30048/) refused automated
  access today, so table and footnote numbers below are the working paper's; card 39 cites the
  JFE numbering (out-of-sample "IA.10", "footnote 33").
  - Data: FF futures 1990:11-2021:09 (n = 3, 6 months), OIS 2001:12-2021:09 (n = 3, 6, 9, 12);
    Bloomberg; constant-maturity rates sampled at month ends; overlapping n-month excess returns;
    t from a block bootstrap (Politis-White block length).
  - Table 1: mean excess returns 5.91 / 12.19 bp (FF 3m / 6m) and 3.54 / 7.55 / 12.37 / 18.25 bp
    (OIS 3-12m); expectation errors 6.23 → 24.13 bp for OIS 3m → 12m; term premia slightly
    negative.
  - Table 4, Panel A (S&P 500 monthly excess return): slopes −0.89 (t −4.58), −1.44 (−4.22) for
    FF 3m, 6m; −0.91 (−3.95), −1.21 (−3.10), −1.49 (−2.28), −1.92 (−2.71) for OIS 3-12m; R² 0.03-0.07.
    So a 10% fall predicts up to 19 bp. (Gemini's "−5% month → +1.44 bp" misreads the units: the
    slope is per 1%.)
  - Table 5 (asymmetry, equation 11): β_NEG −1.77 (t −3.75), −2.57 (−2.75) for FF 3m, 6m; −1.52
    (−2.81), −2.08 (−2.18), −2.60 (−1.68), −3.45 (−1.66) for OIS 3-12m; β_POS between −0.35 and
    +0.38, all |t| < 0.4.
  - Internet Appendix Table IA.7: a recession dummy adds 20.5-58.5 bp (t 2.4-5.3); the
    non-recession mean is 2.2-13.1 bp. Footnote 29: excess returns are not significant outside
    recessions except for FF futures.
  - Table IA.8: out-of-sample R² of the S&P 500 predictor 0.03-0.06, Clark-West p ≤ 0.02 at every
    horizon (expanding window, five-year start).
  - Table 6: forecaster disagreement (Blue Chip 90-10 range) predicts excess returns, R² up to
    0.19 at 12 months (card 39's secondary 6; dropped: Blue Chip is paid and the NY Fed survey's
    percentile history was not verified free).
  - The zero lower bound is not treated separately for the US in the paper; the "censored at the
    zero lower bound" claim is Gemini's (DR#20), unverified.
- **Cieslak and Vissing-Jorgensen**, "The Economics of the Fed Put", *RFS* 34(9), 2021, 4045-4089
  (record: https://econpapers.repec.org/RePEc:oup:rfinst:v:34:y:2021:i:9:p:4045-4089.; NBER WP
  26894: https://www.nber.org/papers/w26894). The NBER Digest
  (https://www.nber.org/digest/jun20/w26894.shtml) reports that since 1994 a 10% stock decline
  predicted a 32 bp lower fed funds rate at the next meeting and 127 bp lower a year later, and
  that advances do not predict hikes. The paper's own tables were not read here (Gemini quotes
  t 4.11 and 3.05 and a 1994-2008 sample: unverified).
- **Bauer, Pflueger and Sunderam**, "Changing Perceptions and Post-Pandemic Monetary Policy"
  (Jackson Hole, 1 August 2024; read: https://www.kansascityfed.org/documents/10337/pflueger_jh.pdf):
  the perceived inflation coefficient of the Fed's rule (from Blue Chip forecasts) was close to zero
  for years and rose to about one after the March 2022 liftoff; two-year yields responded about
  one-for-one to core CPI surprises from April 2022 and not at all from 2014 to March 2022. Their
  "Perceptions about Monetary Policy" (*QJE* 139(4), 2024, 2227-2278; NBER WP 30480:
  https://www.nber.org/papers/w30480) finds easings perceived as quick and surprising and
  tightenings as gradual (abstract read). Post-2015 evidence for G2.
- **Bauer and Hamilton**, "Robust Bond Risk Premia" (NBER WP 23480, https://www.nber.org/papers/w23480;
  *RFS* 2018, volume not checked): conventional tests with overlapping returns and persistent
  predictors have serious small-sample size distortions. Motivates the book series (definition 11)
  and diagnostic 1.
- **Gemini Deep Research #19 and #20** (`research/lit/gemini_app/stir_2026-12-05.md`,
  `fed_put_2026-12-05.md`): the regime gates, the 1% floor, the FOMC-day exclusion, the splice
  shift. Every Gemini number is unverified unless restated above from a source read.
- Searched and not found: a peer-reviewed test of SSS's equity predictor on SOFR futures after
  2022, or on Eurodollar futures at the zero lower bound.

## Amendments

### Amendment 1 (2026-12-05, after both round-1 studies, before the L2 studies; readings fixed, no rule change)

From the round-1 review (`review_r1.md`), so that the Grok and Antigravity studies read the text the
same way:

1. **Eurodollar contracts listed at the April 2023 conversion** are matched by contract symbol (the
   vendor rewrote their expiry to 2023-04-14); they enter only diagnostics, never H1.
2. **A trade with no entry mark** (no 14:59 bar and no fallback) is excluded and listed (definition
   8); it is not moved to a later session.
3. **Year attribution:** report results by decision year and by exit year.
4. **Subsample D1** (non-overlapping thirds) is labelled by calendar month.
5. **Tick size:** the instrument definitions are used as delivered (Eurodollar ticks of 0.0025); the
   result at 0.005 is reported beside as a stress.

### Amendment 2 (2026-12-06, after the Fable review and before any holdout price is read; holdout gate tightened, no rule change)

From the Fable review (`research/audit/fable_review_2026-12-05/EQS-1.md`):

1. **Timing contrast added to the holdout gate.** The partly exposed holdout can be passed by being
   long the contracts at any time. Besides the H1 gate, `validated` now also requires the timing
   contrast to be positive in the holdout: H1's ledger minus the same exposure (same contracts,
   same size, same three-month hold) placed on the months the rule did not trade, matched by
   gate state. If it is not positive, the verdict is at most `watch`.
2. **Figures of record use the 0.005 deferred Eurodollar tick** for the cost: development +0.514
   bp a month (t 2.41), validation +0.640. The 0.0025 figures in the studies are kept beside.
3. **Forward ledger** starts with the decision at the last ES session of December 2026.
4. **L2 priority lowered**: Grok and Antigravity add little here; EQS-1 moves to the end of their
   queue. A separate historical test of the frozen rule on 1990-2008 (Fed yield-curve data) is the
   study with real power in the regime that matters; it gets its own pre-registration.

### Note (2026-12-06): historical test EQS-1H

The frozen rule on 1990-2008 (`research/signals/EQS-1H/L0/REPORT.md`): timing contrast +0.76 bp a
book month, NW t 1.37 (below its pre-set 1.5; permutation p 0.014), carried by 2000-2008; the
"close" condition (contrast ≤ 0) is not met. EQS-1 stays `watch`; the forward ledger records H1 and
the one-month hold (S3) side by side. No rule change.
