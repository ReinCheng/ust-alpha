# EQS-1 round 1: Claude's study

Equity sell-offs and unpriced Fed easing in STIR futures. Pre-registration:
`research/signals/EQS-1/README.md`; brief: `research/briefs/signal_eqs1_study.md`. Run id
`claude-r1-20261205`. Every number below is in `results.json` (written by `study.py`). Per-decision
detail is in `events.csv`, the monthly book in `book.csv`, and the trial records in `trials.jsonl`.
Units: bp of rate × units, with 1 unit = USD 3k DV01 (USD = 3,000 × bp). The decision cost is
`tick-v1` and the stress is `tick-1.5`. Secondary 5 (ZT) uses `desk-v1` at USD 3k DV01 per order.

**Round-1 verdict: H1 passes kill criteria 1-3, and none of caps 4-6 is triggered. It goes to L2
(kill 7): blind studies by Grok and Antigravity, then round 2, then one holdout run, which is
partly exposed and capped at `forward watch`.** The pass is real but thin, and several caveats
come with it (section b).

## (a) What I did, and every deviation

I implemented definitions 1-13 as written. The parts that needed care:

- **ES grid and returns (definitions 1-2).**
  - The C1 mark is the close of the 14:59 bar, falling back to the last bar from 14:00 to 14:58.
    Sessions excluded in `quality.csv` have no mark.
  - G has 3,132 sessions. The front comes from `rolls()`, matched on id and symbol.
  - Each daily return uses a single contract. On the day of a roll, the earlier mark is that
    contract's mark as the second contract (51 roll returns). No earlier mark was ever stale.
- **Decisions and signal (definitions 3-4).**
  - d_m is the last G session of month m.
  - FOMC exclusion: for every statement in `fomc_events()`, scheduled or unscheduled, I drop T*
    (the first G session on or after the statement date) and the G session before it. That removes
    215 sessions. In March 2020, 10 sessions of the month are dropped.
  - The decision counts match the pre-registration exactly: development 102 (all G2-on, 19 at
    e ≥ 1.00) and validation 45 (30 G2-on, 14 at e ≥ 1.00).
- **Gates (definition 5).**
  - e_m is the last EFFR observation dated strictly before d_m.
  - π_k uses the latest CPI reference month on or before m − 2. The lag is 2 months for all 147
    decisions.
  - "Hiking" means an increase whose effective date h satisfies d_m − 183 days < h ≤ d_m (my
    reading of "in the 183 days up to d_m").
- **Contract map and splice (definition 7).** I use `eqs1.named_month`, `stir_root` and
  `expiry_month`, then resolve the definition in `instruments()` by root, expiry month and a life
  (first_seen..last_seen) covering d_m. Bar and settlement rows count only when id, symbol and
  date match a definition. This rejected 101 GE, 41 SR3 and 110 ZQ settlement rows, and no bar
  marks.
- **Marks (definition 8).** The order is 14:59 bar → last 14:00-14:58 bar → CME settlement
  (flagged) → none. Where one session has several settlement rows, I take the final-flagged one,
  else the latest `settle_at`.
- **Book (definitions 11-12).** Each tranche's month-end increments sum exactly to its P&L; the
  code asserts this for every tranche of every variant. Costs are booked in the first book month.
  Windows are assigned by decision session, and each window's book is built only from its own
  tranches, with zeros kept: 104 development months and 47 validation months.
- **Exclusions (definition 13).** Every decision ends as a tranche, a zero or a listed exclusion,
  and the code asserts this. H1 has no exclusions:

| window | tranche | zero: r_m ≥ 0 | zero: G2 off | excluded |
|---|---|---|---|---|
| development | 32 | 70 | 0 | 0 |
| validation | 8 | 22 | 15 | 0 |
| buffer (2022-10..12, scored nowhere) | 0 | 0 | 3 | 0 |

**Causality self-checks (all pass, `results.json` → `causality`):**

- **Signal and gates.** For each of the 147 decisions I corrupted every ES price on sessions after
  d_m, EFFR dated on or after d_m, CPI reference months after m − 2, and added a fake hike
  effective on d_m + 1. In every case r_m, e_m, π_k, rising, hiking, G2, the contract and q were
  unchanged.
- **STIR prices.** For each of the 40 H1 tranches I corrupted every STIR bar and settlement after
  the exit. Its P&L and book path were unchanged.
- **Gate inputs.** Every gate used EFFR dated strictly before d_m, CPI reference months ≤ m − 2,
  and hikes effective ≤ d_m.

**Deviations and interpretations (each one is flagged):**

1. **GE tick.**
   - The definitions give tick 0.0025 for every GE contract the rule trades, because each
     contract's long-lived definition carries the near-contract tick. The pre-registration expected
     0.005 for deferred contracts, which would cost 0.6 bp.
   - Following the rule ("tick of the entry definition"), the decision cost is 0.25 + 0.10 =
     0.35 bp per unit.
   - At the expected 0.005 tick: development net is 0.514 bp per month (NW t 2.41) and the stress
     at 1.5 × 0.005 is 0.506. Validation net is 0.640. Nothing changes.
2. **GE definitions overwritten by the April 2023 conversion.** Contracts still listed in April
   2023 carry expiration 2023-04-14, so expiry-month resolution fails for them. For those I
   resolve by symbol (GE + month code + year digit) with the same life condition, flagged
   `symbol`. H1 never needs this. Diagnostics no-g2 and g2-hiking use it for 3 validation tranches.
3. **Diagnostic 7: "two and six quarters out (routing unchanged)".**
   - The primary reading moves only the four-quarters leg, to m+3..5 or m+15..17, and leaves the
     routed leg at m+21..23.
   - I also ran the shifted reading (both legs ±2 quarters), logged as `D/quarters2-shifted` and
     `D/quarters6-shifted`.
4. **Diagnostic 6 (latency).** r_m runs from the 15:00 mark of d_{m−1} to the close of the 14:29
   bar of d_m's return contract (fallback: the last bar from 14:00 to 14:28). Entry is unchanged.
5. **Secondary 5 (ZT).**
   - P&L per unit is the sum of daily C1 returns × 10⁴ / 1.9, so DV01 is held constant. Returns
     never cross a roll.
   - Cost is the desk cost per order at USD 3k × q × (2 + 2 per roll inside the hold). The value
     is never written.
   - The ZT vendor gap on 2020-02-28 leaves no ZT mark at that decision. That tranche enters at
     the next ZT mark (2020-03-02, listed) instead of being excluded. One exit is late
     (2020-07-01, gap on 2020-06-30), and two month-end marks are carried.
6. **Late exits** (S1 and S5 only, 2020-03-31 → 2020-07-01) are booked in book month m+3. H1 has
   no late exits and no carried marks.
7. **Holm.** Each one-sided p comes from the development NW t under a normal approximation.
8. **Deflated Sharpe.** It is computed over all 23 evaluated variants, benchmarks and diagnostics
   included, using development monthly Sharpes. The trials are highly correlated, so N = 23
   overstates the effective number of trials and the DSR is conservative.
9. **Diagnostic 8 (portfolio fit)** uses the nearest published monthly logs: my own round-1 trade
   logs of FOMC-1 H1 (`FOMC-1/claude/events_h1.csv`) and EOM-1 ZN (`EOM-1/claude/events_zn.csv`),
   development and validation rows only, summed by calendar month.
10. **Extras, not in the pre-registration and not deciding:**
    - a circular block bootstrap (block 3) of the book mean;
    - H1 minus an exposure-matched benchmark (b): (b) scaled so that its total exposure equals
      H1's, the cleanest test of "conditional versus premium";
    - a no-intercept k for comparison with the power section.

## (b) Results and the kill criteria

### H1, monthly book (the decision series)

| | development (2010-07..2018-12 decisions) | validation (2019-01..2022-09) |
|---|---|---|
| book months (active) | 104 (73) | 47 (17) |
| tranches (four-quarters / routed) | 32 (5 / 27), all GE | 8 (5 / 3), all GE |
| mean q | 0.095 | 0.124 |
| **mean net per book month** | **0.521 bp (USD 1,562)** | **0.645 bp (USD 1,936)** |
| gross / cost per month | 0.531 / 0.010 | 0.653 / 0.007 |
| **NW t (lag) / plain t** | **2.43 (4) / 2.31** | **1.42 (3) / 1.38** |
| block-bootstrap 90% interval of the mean, P(mean ≤ 0) | [0.16, 0.94], 0.007 | [0.04, 1.51], 0.020 |
| sd per month, annual Sharpe | 2.29, 0.79 | 3.21, 0.70 |
| worst / best month, max drawdown | −4.88 / +9.84, 9.17 | −4.11 / +19.93, 4.11 |
| hit rate of active months | 0.55 | 0.65 |
| net per unit-month | 5.96 bp | 10.16 bp |
| stress `tick-1.5`: mean net (NW t) | 0.517 (2.42) | 0.643 (1.41) |
| per tranche: mean net, hit rate, net per unit of weight | 1.69, 0.66, 17.9 bp | 3.79, 0.88, 30.5 bp |
| marks: bar 14:59 / bar fallback / settlement / none | 124 / 3 / 1 / 0 | 31 / 1 / 0 / 0 |

### Concentration

| | development | validation |
|---|---|---|
| best tranche | 2018-10-31 (r −6.3%, GEU9 four quarters out, +11.0 bp) | 2020-02-28 (r −9.8%, GEZ0, +19.7 bp) |
| worst tranche | 2015-09-30 (−4.9 bp) | 2019-08-30 (−1.7 bp) |
| mean without best (NW t) | 0.415 (2.28) | 0.225 (1.70) |
| mean without worst | 0.568 | 0.682 |
| share of net from the three largest tranches | 50% | 97% |
| leave-one-year-out NW t range | 2.10 .. 2.38 | 0.89 .. 1.47 |

By calendar year (book net, development):

| 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 (Q1) |
|---|---|---|---|---|---|---|---|---|---|
| 1.8 | 10.3 | 7.2 | 7.6 | 2.1 | 2.7 | 6.6 | 0.5 | 9.4 | 5.9 |

Every year is positive. In validation, 2019 is +5.2, 2020 is +25.2 and 2021 is −0.1; 2022 has no
tranches because G2 was off.

The routed and four-quarters split:

- **Development, four quarters out:** 5 tranches, all in 2018, mean 3.07 bp per tranche, book NW t
  1.04.
- **Development, routed:** 27 tranches, mean 1.44 bp, book NW t 2.14. The routed leg (eight
  quarters out at the zero lower bound) carries the development t.
- **Validation:** four quarters out, 5 tranches with mean 5.56; routed, 3 tranches with mean 0.84.

### Benchmarks

| per book month (NW t) | development | validation |
|---|---|---|
| (b) unconditional long, q = 1/3 every G2-on decision | 2.378 (1.32); **2.42 per unit-month** | 3.759 (1.47); 5.89 per unit-month |
| (c) rally rule | 0.359 (1.15); 2.05 per unit-month | 0.735 (1.52); 4.07 per unit-month |
| (c') symmetric | 0.121 (0.39) | −0.132 (−0.32) |
| **H1 − (c)** | **0.162 (NW t 0.53, plain 0.45)** | −0.090 (−0.22) |
| (c') − H1 | −0.400 (−1.28) | −0.777 (−1.60) |
| **H1 − exposure-matched (b)** (extra) | **0.309 (NW t 2.00), bootstrap P ≤ 0: 0.028** | 0.271 (0.99), P ≤ 0: 0.18 |

### Kill criteria (section 7), judged at `tick-v1`, 1 unit = USD 3k DV01

| # | criterion | value | outcome |
|---|---|---|---|
| 1 | development mean net > 0 and NW t ≥ 1.5 | 0.521 bp, NW t 2.43 | **pass** |
| 2 | development H1 net per unit-month > (b)'s | 5.96 vs 2.42 bp | **pass** |
| 3 | validation mean net > 0 | 0.645 bp (NW t 1.42) | **pass** |
| 4 | cap: e ≥ 1.00 tranches mean net > 0, development and validation separately | 3.07 (n 5) and 5.56 (n 5) | not triggered (n far too small to test) |
| 5 | cap: development mean net without best tranche > 0 | 0.415 | not triggered |
| 6 | cap: development `tick-1.5` mean net > 0 | 0.517 (0.506 at the 0.005-tick reading) | not triggered |
| 7 | next step | — | **L2**: Grok and Antigravity blind, round 2, one holdout run (partly exposed, `forward watch` cap) |

### Caveats a reader needs

1. **Validation was close to known before it was run** (pre-registration section 2).
   - Its result is one tranche: 2020-02-28 (q 0.33, +61 bp of rate as the Fed cut 150 bp)
     provides most of it. Without that tranche the mean is 0.23; the top three give 97%.
   - Passing kill 3 is weak evidence.
2. **Much of H1 is the long-STIR premium.**
   - (b) earned 2.38 bp per book month in development at t 1.32, which is ZQ-1's zero-lower-bound
     premium.
   - The asymmetry test H1 − (c) is not significant (t 0.53). After rallies the same contract earns
     2.05 bp per unit-month, against 5.96 after falls.
   - The clean contrast, H1 against (b) scaled to H1's exposure, is +0.31 bp per month with NW t
     2.00 in development. In validation it is +0.27, t 0.99. Kill 2 passes comfortably on the
     per-unit-month measure. The evidence that falls add beyond the premium is about t 2 in
     development and is not confirmed in validation.
3. **The development t comes from the routed zero-lower-bound leg** (27 of 32 tranches), a channel
   SSS do not test. In the regime the literature describes (e ≥ 1.00), the sample is 5 + 5 tranches
   and cannot be tested before the holdout or forward window. That is what kill 4 records.
4. **G2 matters and cannot be tested before the holdout.**
   - Without G2, validation would be −1.87 bp per month (17 tranches, t −1.17); the 2021-2022 hikes
     destroy the rule.
   - With only the "rising" clause it is +0.25; with only the "hiking" clause it is −0.64.
   - The gate was written knowing this (pre-registration, definition 5).
5. **Multiple testing.**
   - The deflated Sharpe of H1 development is 0.913 (monthly SR 0.227, 23 trials, expected maximum
     SR0 0.114; skew 1.63, kurtosis 7.2). PSR against 0 is 0.997.
   - None of the six secondaries passes Holm at 5% (below).

### Secondary family (development, one-sided, Holm over 6)

| test | dev mean net (NW t) | one-sided p | Holm p | validation mean net (NW t) |
|---|---|---|---|---|
| S1 ZQ five months out | 0.064 (1.69) | 0.046 | 0.164 | 0.745 (1.23) |
| S2 strict floor (no routing) | 0.148 (1.04), 5 tranches | 0.149 | 0.164 | 0.592 (1.32) |
| S3 one-month hold, weight min(−r/0.1, 1) | 1.035 (2.35) | 0.009 | 0.056 | 1.455 (1.16) |
| S4 bottom-quintile trigger | 0.607 (1.42), 16 tranches | 0.078 | 0.164 | 0.662 (1.37) |
| S5 ZT at `desk-v1` (USD 3k per order) | 0.223 (1.74) | 0.041 | 0.164 | 0.476 (1.29) |
| S6 SSS full-month signal | 0.396 (2.14), 29 tranches | 0.016 | 0.080 | 0.647 (1.45) |

Every secondary is positive in both windows; none survives Holm. S3, the one-month hold, is the
strongest in development, which is consistent with the revision arriving quickly. S6 is close to
H1, so the FOMC-day exclusion neither makes nor breaks the result. It does change single months:
August 2011 is a −6.2% calendar month but +0.97% without the 8-9 August FOMC sessions, so it is a
zero under H1. The pre-registration had listed 2011-08 among the expected large tranches.

### Diagnostics

- **D1, SSS slopes** (full-unit three-month change ΔR of the H1 contract on 1{r≤0}, r·1{r≤0},
  1{r>0}, r·1{r>0}, all G2-on decisions; bp per 1% of ES; negative b_neg = falls predict rate
  declines):

| | development (n 102: 32 down, 70 up) | validation (n 30: 8 down, 22 up) |
|---|---|---|
| b_neg | −2.59 | −2.28 |
| t, NW lag 2 | −1.15 | −0.75 |
| t, circular block bootstrap (block 3) | −1.05; 90% CI [−6.7, +1.2]; P(b_neg ≥ 0) 0.13 | −0.23; CI [−9.1, +8.0] |
| non-overlapping subsamples m ≡ 0 / 1 / 2 mod 3 (OLS t) | −4.10 (−0.78) / −5.47 (−1.14) / +1.78 (+0.39) | +9.97 (0.72) / −11.28 (−2.04) / +3.93 (0.13) |
| b_pos (NW t) | +1.06 (0.85) | −2.65 (−0.82) |
| mean ΔR, down months / up months | 14.3 / 4.6 bp | 25.5 / 15.3 bp |

  The sign matches SSS and the size is in their range. Every inference method puts it within
  noise: two of the three non-overlapping subsamples agree in sign in development.

- **D3, marks.**
  - With settlement-only marks, H1 development is 0.522 (t 2.43) and validation 0.641. The result
    does not depend on the bar marks.
  - Of the 87 bar marks from 2010-2015 that could be compared, 42 differ from the settlement by
    more than one tick (median 0 ticks, maximum 12 ticks = 3 bp). These are ordinary differences
    from the settlement price; the MDP 2 era (2010-2015 bars may carry spread-leg prints) has no
    visible effect.
- **D4, SR3 shadow of the GE tranches from 2018-06**, same named month, settlement marks.
  - Development (3 tranches): GE − SR3 = +4.6 bp in total (GE 18.0, SR3 13.4).
  - Validation (8 tranches): +2.8 bp (GE 30.1, SR3 27.3).
  - SR3 keeps about 75-90% of GE's P&L. The difference is mostly the late-2018 tranches, when
    LIBOR-OIS moved. As a full rule on SR3 from its listing: development 0.129 (3 tranches),
    validation 0.581 (t 1.28).
- **D5, gate audit.**
  - Validation: no-g2 −1.87; g2-rising-only +0.25; g2-hiking-only −0.64.
  - G1 floor 0.25%: development 0.467 (t 2.27). Floor 2.00%: development 0.519 (t 2.42). Routing
    thresholds barely matter.
- **D6, latency (signal to 14:29).** Development 0.511 (t 2.38, 33 tranches); validation 0.663.
- **D7, horizons.**

| variant | development | validation |
|---|---|---|
| two quarters | 0.430 (t 2.42) | 0.696 |
| six quarters | 0.566 (t 2.36) | 0.656 |
| shifted, two quarters | 0.275 (t 2.15) | 0.686 |
| shifted, six/ten quarters | 0.725 (t 2.60) | 0.654 |
| six-month hold | 0.940 (t 2.85; up to 2 units open; 5.54 per unit-month) | 0.580 |

  Further-out contracts earn more at the zero lower bound, which is the liftoff-path channel.

- **D8, portfolio fit.**
  - Correlation with FOMC-1 H1 monthly P&L: +0.25 in development (+0.13 in down-equity months),
    −0.04 in validation.
  - With EOM-1 ZN: +0.14 in development (+0.31 in down months), +0.13 in validation.
  - The expected hedge (earning when FOMC-1 and EOM-1 lose) is not there; the correlation is
    mildly positive (long duration all round).
- **D9, the five largest tranches.**

| decision | r_m | contract | ΔR | net | what happened in the hold |
|---|---|---|---|---|---|
| 2020-02-28 | −9.8% | GEZ0 | +61 bp | +19.7 | cuts on 3 and 15 March |
| 2018-10-31 | −6.3% | GEU9 | +52.5 | +11.0 | the December 2018 hike and then the January pivot |
| 2015-12-31 | −4.1% | GEU7, routed | +69 | +9.4 | the 2016 dot cuts |
| 2019-05-31 | −6.3% | GEH0 | +34 | +7.1 | the July 2019 cut |
| 2013-08-30 | −3.6% | GEM5, routed | +54.5 | +6.6 | the September 2013 no-taper |

## (c) Comparison with SSS (Tables 4-5) and with the power section

- **SSS, hold-to-maturity errors, β per 1% of the S&P 500.**
  - Table 4: −0.89 to −1.92.
  - Table 5, β_NEG: −1.77 (fed funds futures, 3m), −2.57 (6m), −2.60 (OIS 9m), −3.45 (OIS 12m).
  - Their β_POS is about 0.
- **Ours: a three-month mark-to-market revision** of the contract about four quarters out (eight
  quarters out at the zero lower bound).
  - Development b_neg is −2.59 bp per 1%, between SSS's 6- and 12-month values. That is larger
    than the bridge implied, given that only a fraction φ of the eventual error should appear in
    three months.
  - b_pos is +1.06, roughly 0 as in SSS.
  - Precision is far lower (t about −1.1 against their −2 to −4): 102 overlapping observations
    against their 30 years.
- **Power section.** It expected k = 1.2-3.3 bp per 1% fall and E[P&L] ≈ 0.2 k, with development
  able to detect k ≥ 1.15.
  - The realised development mean of 0.52 bp per book month implies k ≈ 2.6, which matches the
    D1 slope (−2.59) and the top of the pre-registered prior (0.1-0.4 bp, t 1-2).
  - The no-intercept k is 4.2 bp per 1% fall (OLS t 2.48, overlapping, so overstated), but it
    includes the premium: up months also average +4.6 bp.
  - The book sd was larger than the power table assumed: 2.29 bp per month in development against
    an estimated 1.4 for active months. Development still cleared t 1.5, because the effect sat at
    the upper end of the prior.

## (d) Data problems

- **Marks.**
  - H1 marks are almost all 14:59 bars: development 124 of 128, with 3 bar fallbacks (early-close
    and quiet sessions) and 1 settlement (2010-11-30, an intermediate month-end).
  - ZQ five months out (S1) leans on fallbacks as expected (bar fallback 76, settlement 18 in
    development).
  - Bars from 2010-2015 differ from settlements by more than one tick in 42 of 87 comparisons,
    with no effect on the result (D3).
- **Vendor gaps.** ZT has no 15:00 mark on 2020-02-28 and 2020-06-30. This affects S5: a late
  entry and a late exit, both listed. ZQ has no mark on 2020-06-30, so one S1 exit is late. ES has
  marks on both days.
- **Definitions.**
  - GE ticks are 0.0025 throughout, not the pre-registration's 0.005 (deviation 1).
  - GE contracts live in April 2023 carry the conversion date as their expiration (deviation 2).
  - One-digit-year symbols are reused a decade apart, which the id + symbol + date matching
    handles; there were no ambiguous resolutions.
  - 252 settlement rows across the three roots failed that matching and were dropped.
- **The splice and the LIBOR basis.**
  - Every H1 tranche of development and validation is GE (LIBOR); the splice to SR3 (from
    2022-04) never falls inside an H1 hold, because G2 is off from 2021-07 to 2022-09.
  - D4 shows that SR3 keeps most of GE's P&L on the same reference quarters (GE − SR3 is +4.6 and
    +2.8 bp in total).
  - The instrument the rule would trade from now on (SR3, SOFR) was never traded by H1 here.
- **CPI vintage.** G2 uses latest-vintage core CPI. The 2021-06 validation decision sits within
  0.1 point of 3.0 (pre-registration section 2); the first release could flip it.

## (e) What I would change in round 2

1. **Make the exposure-matched contrast** (H1 minus (b) scaled to H1's exposure) a co-primary
   statistic. It isolates "falls predict easing" from the long-STIR premium, which kill 2's
   per-unit-month comparison does only in ratio form. Here it is t 2.00 in development and 0.99 in
   validation.
2. **Read the one-month hold (S3) as a sign of how fast the revision arrives.** It has the best
   development t and Holm p 0.056. But it is a secondary, so it must not replace H1 after seeing
   it.
3. **Use first-release core CPI for G2**, or report both versions; the vintage matters near 3.0.
4. **Settle the GE tick question** from CME's historical tick table, and use the date-correct
   tick for deferred contracts.
5. **Report the D1 regression in excess of the unconditional mean.** The down-month intercept
   (a_neg) mixes premium and conditional effect.
6. **Keep the holdout and forward test focused on SR3 four quarters out at e ≥ 1.00**, the only
   use regime. Before that point it has 10 tranches in total.

## (f) In plain language

When US stocks fall in a month, the Fed tends to ease more than the money market expects. So
buying the interest-rate future about a year out (two years out when rates are near zero), in
proportion to the fall, and holding it three months has made money. From 2010 to 2018 that was
about 0.5 bp a month per USD 3k of DV01 (around USD 1,500 a month, an annual Sharpe near 0.8),
positive every year, at t 2.4. The 2019-2022 check was also positive (0.65 bp a month), but almost
all of that came from one trade: buying after the February 2020 crash, just before the emergency
cuts. And we knew those episodes before testing. Much of the profit is the plain reward for being
long these futures, which also paid when stocks rose. The extra from conditioning on falls is
about t 2 in 2010-2018 and is not confirmed afterwards. The rule passes round one, but only
barely, and the regime in which it would actually be used has hardly been tested. It goes to the
next stage of independent studies, with modest expectations.
