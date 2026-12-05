# MMOM-1 · Round 1 study (Claude)

Run `claude-r1-20261205`; code `study.py` (its SHA-256 is in `results.json` and `trials.jsonl`).
Data: the MMOM-1 extract through `ustalpha.studies.mmom1` only (no holdout row exists in it; none
was sought). Costs: `desk-v1` at USD 3k DV01 per order (decision); `tick-v1` (stress). Level L1:
the holdout is declared and not run.

**Verdict: rejected.** H1 fails kill criteria 1, 2, 3 and 4. Development net +0.06 bp a month
(NW t 0.05, n 90); validation net −3.42 bp a month (NW t −1.89, n 48).

## (a) What I did, and every deviation

I implemented the pre-registration (`README.md`) and the brief as written. All times are New York.

- **Grid and marks.** G = the 3,141 sessions (2010-06-08 .. 2022-12-30) on which the front ZN
  contract (roll table) has a C1 mark: the close of the bar starting 14:59, or the last bar
  starting 14:00-14:58 of the same session and contract. A bar counts only if its New York date
  is its session date. Every root has a mark on every grid session, so nothing was carried. The
  fallback was used for 0.06% of ZT marks, 0.03% of UB marks and never for ZF, ZN or ZB.
- **Rolls and the index.** For each front switch in `rolls()`, the roll mark R is the last grid
  session before the switch at which both contracts have a C1 mark. X_k chains one-step returns,
  10⁴ ΔP/P/D_k, and every step stays inside one contract: steps ending at or before R use the old
  contract, later steps the new one, starting from the new contract's mark at R. The code raises
  an error if a step would span two contracts. There are 50 rolls per root and 3,140 steps.
- **Decisions.** The 10th grid session of each month with grid index ≥ 252. That gives 139
  decisions, 2011-06-14 .. 2022-12-14, exactly the pre-registered set. All five roots are
  eligible at every decision. Holds run from one decision's mark to the next and are assigned to
  windows by exit session:
  - development: 90 holds (42 exiting in 2011-2014, 48 in 2015-2018);
  - validation: 48 holds;
  - listed but not computed: 1 (the 2022-12-14 decision, which exits in the holdout).

  The code asserts that decisions = scored holds + listed holds.
- **Signal and weights.** As registered: R_k = D_k (X_k(G[i−21]) − X_k(G[i−252])) in price bps;
  s = R − mean; w = 2s/Σ|s|.
- **Orders.** Order units per root at a decision are |Δw|. On a sign flip this equals
  |w_old| + |w_new| and counts as two tickets. A roll inside a hold costs 2|w|. The code handles
  a roll mark on a decision session (|w_old| + |w_new|), but no roll mark falls on a decision
  session in this sample. Each unit is charged at the root's desk cost per USD 3k order. The book
  runs continuously across the window boundary.
- **Stress (`tick-v1`).** u × ½ (10⁴ tick/P + 10⁴ × 2.50/(M P)) / D per order. P is the order
  contract's own mark (at a roll, the old contract's mark for the close and the new one's for the
  open). The tick is looked up by instrument id, symbol and date together.
- **Statistics.** NW lag max(⌊4(T/100)^{2/9}⌋, 2), giving 3 in development and 2 in validation.
  The regression standard errors use the same Bartlett HAC.
- **Benchmarks.**
  - (b) w̄ = the mean of the 90 development weight vectors, held from the first decision through
    validation.
  - (c) The equal-weight long basket, 0.4 units per root. Its gross is the regressor, as
    registered.
  - (d) CARRY-1 definition 1 at maturities 1.9 / 4.2 / 7.0 / 17.0 / 25.0 years. It uses the GSW
    row with the latest date among rows whose `available_at` ≤ 15:00 on the decision day, and the
    latest EFFR usable at the decision. EFFR is usable from the next New York business day (US
    federal holiday calendar).
  - (e) HLW-1: the 126-grid-session ZT-implied change, −ΔX_ZT. CARRY-1: the sign of
    carry(7.0) − carry(1.9), with C ≤ 0 giving the steepener. TSM-1: the sign of ZT's 21-session
    ΔX, one unit. Also the static ZT-ZN flattener and the static 2-5-10 fly.

  Every benchmark goes through the same book and cost model.
- **Causality self-checks (all pass, on all 139 decisions).**
  1. Every bar starting at or after 15:00 on the decision session was scrambled (×U(0.5, 1.5)
     plus noise) and the whole pipeline rebuilt from raw bars. The weights of H1, S1-S6, HLW-1,
     CARRY-1 and TSM-1 at that decision are unchanged.
  2. Every bar from 15:00 on G[i−21] onward (the 21 most recent grid sessions and the decision
     session) was scrambled. The weights of H1, S2, S3, S4, S5 and S6 are unchanged.
  3. Every GSW row not yet available, and every EFFR value not yet usable, was scrambled. The
     carries are unchanged. With every `available_at` and EFFR date shifted one day later, each
     carry used only rows usable under the shifted times, and 124 of the 139 carries changed, so
     the shift binds.
- **Independent replication.** A separate vectorised re-implementation (a scratch file, deleted)
  reproduces H1's 138 monthly gross values to 5×10⁻⁶ bp.

**Deviations and readings I chose** (none changes a verdict):

- One-sided p-values come from the normal approximation to the NW t.
- The (e) "alpha against the static flattener" regresses H1 net on the flattener's monthly
  gross, the same form as (c).
- (c)'s equal-weight basket is also reported net of cost, for information only.
- w̄ is not rescaled: its gross weight is 0.55, not 2, as the pre-registration defines it.
- One caveat on roll timing. The switch session comes from the volume-based roll table, and R
  depends on which sessions have bars up to the switch. Bar availability is not a price, so the
  scramble tests cannot catch it. It matters only if a decision falls between R and the switch
  with the contracts unmarked in between, which never happens here.

## (b) Results

### H1 per window (yield bp a month per unit; USD = bp × 3,000)

| | development | validation |
|---|---|---|
| holds | 90 | 48 |
| mean gross | +0.098 (t 0.10) | −3.379 (t −1.87) |
| mean desk cost | 0.042 | 0.039 |
| **mean net** | **+0.055 (NW t 0.05)** | **−3.418 (NW t −1.89)** |
| 95% CI of the net mean (NW) | [−1.94, +2.05] | [−6.96, +0.13] |
| median, sd | +0.97, 11.33 | −2.70, 13.65 |
| hit rate, skew | 0.56, −0.05 | 0.38, +0.01 |
| annual Sharpe | 0.02 | −0.87 |
| USD a month / a day | +166 / +8 | −10,255 / −488 |
| best month (mean without) | 2011-08-12 +30.1 (−0.28) | 2019-08-14 +31.7 (−4.16) |
| worst month (mean without) | 2015-05-14 −39.1 (+0.50) | 2021-03-12 −28.8 (−2.88) |
| leave-one-year-out t range | −0.52 .. +0.52 | −2.93 .. −0.35 |
| stress (`tick-v1`) net | −0.143 (t −0.14) | −3.555 (t −1.97) |
| turnover Σ\|Δw\|, order units, tickets | 0.74, 2.07, 9.0 | 0.59, 1.92, 8.8 |

The roll order units are 1.33 a month (4 a quarter). Development halves: 2011-2014 +1.28 (t 0.83,
n 42), 2015-2018 −1.02 (t −0.78, n 48).

Net by exit year:

| 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---|---|---|---|---|---|---|
| +8.20 | +0.86 | +0.14 | −0.62 | −2.97 | −1.57 | −0.38 | +0.85 |

| 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|
| +3.03 | −2.92 | −12.00 | −1.79 |

Net by policy phase:

| phase | mean net | t |
|---|---|---|
| zero lower bound 2011-15 | +0.34 | 0.22 |
| hikes 2016-18 | −0.37 | −0.31 |
| cuts 2019 to 2020 Q1 | +0.69 | 0.25 |
| zero lower bound 2020 Q2 to 2021 | −7.29 | −2.93 |
| hikes 2022 | −1.79 | −0.54 |

The five worst development months are 2015-05, 2016-09, 2012-09, 2015-07 and 2017-06. The five
worst validation months are 2021-03, 2020-03, 2022-12, 2022-09 and 2021-07.

The validation loss is concentrated in the 2021 bear steepening. After the 2020 rally H1 was long
the long end, and the long end then sold off (figure `cumulative_net.png`).

### Benchmarks

| | dev net (t) | val net (t) |
|---|---|---|
| (b) static basket, w̄ = ZT −0.16, ZF −0.09, ZN −0.02, ZB +0.10, UB +0.18 | +0.39 (1.10) | +0.57 (1.03) |
| **H1 − (b)** | **−0.34 (−0.38)** | −3.99 (−2.27) |
| (c) equal-weight level basket (gross 2) | +3.86 (1.15) | −2.25 (−0.27) |
| (d) carry basket | −0.70 (−0.70) | −2.40 (−1.47) |
| (e) HLW-1 sign rule | −0.80 (−0.54) | +0.45 (0.23) |
| (e) CARRY-1 sign | +0.62 (0.43) | −1.64 (−0.96) |
| (e) TSM-1 ZT sign (outright, 1 unit) | −0.96 (−0.77) | +8.44 (2.18) |
| (e) static ZT-ZN flattener | +2.20 (1.57) | +2.09 (1.27) |
| (e) static 2-5-10 fly | +0.32 (0.78) | +0.20 (0.37) |

- **Level control (c), development.** H1 net on the level basket's gross: alpha **−0.44 bp
  (NW t −0.47)**, beta +0.128 (t 3.74), R² 0.15. On ZN alone: alpha −0.44 (t −0.47), beta 0.19
  (t 3.48). In validation: alpha −3.32 (t −1.85), beta 0.04, R² 0.02. H1 carries a significant
  positive level beta although it is DV01-neutral under the fixed durations: it is long the long
  end after rallies, and long-end yields move more than ZT's near the zero bound.
- **Carry (d).** Correlation with H1 is −0.32 in development and +0.68 in validation. H1's alpha
  on the carry basket is −0.18 (t −0.18) in development and −1.62 (t −1.23) in validation.
- **Static flattener (e).** H1's alpha on the flattener's gross is −0.95 (t −0.98), beta 0.45,
  R² 0.26 in development, and −4.28 (t −2.74) in validation.
- **Correlations of monthly net with H1** (development / validation):
  - static flattener +0.51 / +0.37;
  - static basket +0.61 / −0.05;
  - HLW-1 −0.30 / −0.17;
  - CARRY-1 +0.12 / +0.37;
  - TSM-1 +0.04 / −0.35;
  - fly +0.17 / +0.49.

  The full matrices are in `results.json`.

The static flattener (+2.2 bp a month in development, t 1.57) agrees with HLW-1's reported
+2.3 to 2.6. This independently cross-checks the index.

### Diagnostics

1. **Weights (development).**
   - Mean w: ZT −0.16, ZF −0.09, ZN −0.02, ZB +0.10, UB +0.18.
   - Share of months long: ZB 62%, UB 63%. ZB+UB is net long in 64% of months.
   - UB has the largest |w| in 69 of 90 months (35 of 48 in validation), because the raw-return
     ranking gives the longest contract the most extreme score.
2. **Curve decomposition.**
   - Development: H1 gross = −0.97 + 0.51 × 2s10s (t 5.0) + 0.42 × 10s30s (t 2.3), R² 0.39.
   - Validation: 2s10s +0.48 (t 2.5), 10s30s −0.44 (t −2.3), R² 0.27.
   - The long-end weight (ZB + UB) correlates +0.72 (development) and +0.81 (validation) with
     the lookback's ZN return.

   H1 is mainly a flattener when the market has rallied and a steepener when it has sold off: a
   level-conditioned slope bet, as expected.
3. **Reversal reading.**
   - H1: one-sided p is 0.48 for momentum and 0.52 for reversal in development. In validation
     the reversal p is 0.029 (veto window, not a test).
   - S4 (duration-adjusted, Martellini et al.'s construction): development −1.04 bp (t −0.92,
     reversal p 0.18); validation +1.41 (t 0.88).
4. **Concentration.** See the tables above. No single month or year carries development. The
   validation loss is mostly 2021 (−12.0 bp a month).
5. **Persistence.** The mean Spearman correlation of s across consecutive decisions is 0.79
   (development) and 0.84 (validation).
6. **Mark quality.**
   - No grid session lacks a mark in any root; fallback shares are given in (a).
   - 6-7 roll marks per root are not on the CME session before the switch. In every case that
     session has no 15:00 ZN mark (the Friday after Thanksgiving, Memorial Day 2016 and 2017,
     the vendor-degraded 2020-02-27). R is always the last grid session before the switch.
   - `is_front` in the bars agrees with the roll table on every bar.

### Secondary family (development decides; Holm one-sided over 6)

| test | dev net (t) | dev Sharpe | Holm p | val net (t) |
|---|---|---|---|---|
| S1 1-month lookback | +0.91 (0.70) | 0.29 | 1.00 | −2.87 (−2.51) |
| S2 6-1 lookback | +1.39 (1.20) | 0.43 | 0.70 | +1.19 (0.67) |
| S3 without UB | +0.47 (0.41) | 0.13 | 1.00 | −3.83 (−2.21) |
| S4 duration-adjusted ranking | −1.04 (−0.92) | −0.29 | 1.00 | +1.41 (0.88) |
| S5 FOMC steps removed | −0.03 (−0.02) | −0.01 | 1.00 | −3.33 (−1.75) |
| S6 top minus bottom | −0.21 (−0.16) | −0.05 | 1.00 | −4.27 (−1.94) |

No secondary test is significant. The smallest Holm p is 0.70 (S2).

**Deflated Sharpe.** H1's monthly development Sharpe is 0.005.

- Among the 7 rules (H1, S1-S6): cross-trial sd 0.069, SR₀ 0.095, **DSR 0.20**.
- Among all 15 evaluated series: DSR 0.09.
- PSR against zero: 0.52.

`n_variants_evaluated` = 15 (7 rules + 8 benchmarks).

### Kill criteria

| criterion | value | outcome |
|---|---|---|
| 1 development: mean net ≤ 0 or NW t < 1.5 | +0.055 bp, t 0.05 | **reject** |
| 2 development H1 − (b) ≤ 0 | −0.34 bp (t −0.38) | **reject** |
| 3 development alpha on (c) ≤ 0 | −0.44 bp (t −0.47) | **reject** |
| 4 validation mean net ≤ 0 | −3.42 bp (t −1.89) | **reject** |
| 5 stress (applies only if 1-4 pass) | development stress net −0.14 | not applicable; it would also fail |
| 6 level | L1; holdout not run | — |
| 7 reversal (development t ≤ −1.5) | H1 t +0.05; S4 t −0.92 | not triggered |

**Power and uncertainty.**

- The development sd is 11.3 bp a month, not the 8 bp the pre-registration assumed. The NW
  standard error of the mean is 1.02 bp, so t 1.5 needed about 1.53 bp a month.
- The one-sided 95% upper bound on the development mean is +1.73 bp, an annual Sharpe of about
  0.53. Durham's long-short IR range (0.42-1.01) is ruled out above about 0.5 in development.
  Its lower end is not.
- Validation is negative with an upper 95% bound of −0.44 (one-sided).

## (c) Comparison with the literature

- **Durham (NY Fed SR 657, 2013; FAJ 2015).** Raw-return 2-12 ranking, long-short,
  duration-neutral: IR 0.42-1.01, best at n = 12, positive skew. On US Treasury futures since
  2011 the same ranking (H1, linear weights in place of his linear programme) has development
  Sharpe 0.02 and validation −0.87, and skew near zero. Durham's sample ends in 2013 and is mostly
  a secular bull market with a positively sloped curve, where "long the tenor that rallied most"
  meant being long duration-rich tenors during a falling-yield trend. In 2011-2022 the same tilt is
  mostly the static long-end tilt. Once that tilt is removed (H1 − (b) −0.34) or the level is
  controlled (alpha −0.44), nothing remains.
- **Martellini, Rebonato and Maeso (JFI 2022).** They find raw-return cross-sectional momentum
  insignificant at every length, which H1 matches: t 0.05 in development, and if anything
  reversal-signed in validation. With the duration adjustment they find reversal (Sharpe 0.34 at
  12 months). S4 is reversal-signed in development (Sharpe −0.29, t −0.92, close to their size)
  but momentum-signed in validation (+0.36). It does not reach kill criterion 7, so the futures
  data do not confirm a stable reversal either.
- **Sihvonen (RF 2024).** At the 1-month horizon he reports a cross-sectional Sharpe of about
  0.09. S1 has development Sharpe 0.29 (t 0.70) and validation −0.79 (t −2.51): no reliable
  effect, consistent with his reading that momentum in Treasuries is a level phenomenon that a
  DV01-neutral cross-section removes.
- **Which sign the futures curve shows.**
  - Under the raw-return ranking (H1): none in development (t +0.05), and reversal-signed in
    validation (t −1.89, driven by 2021).
  - Under the duration-adjusted ranking (S4): reversal-signed in development (t −0.92), the
    Martellini direction, and momentum-signed in validation (t +0.88).

  The two rankings disagree with each other and across windows. The weight vectors of H1 and S4
  correlate only 0.49, because dividing by D removes most of the long end's extreme scores.

## (d) Data problems

- **Vendor-degraded dates.** `dataset_condition` lists 22 degraded dates before 2023. Three are
  used as signal endpoints:
  - 2014-06-13 as G[i−21];
  - 2017-11-13 as G[i−252];
  - 2019-01-15 as G[i−21].

  None is a decision or roll session. 2020-02-27 has no ZN mark and moves that quarter's roll
  mark one session earlier.
- **Isolated 14:59 prints.** These are marks at least 3 coarse ticks away from both the 14:58 and
  the 15:00 close, in the same direction. Counts for the held contract: ZT 4, ZF 57, ZN 38, ZB 55,
  UB 192. They are no more frequent in the MDP 2 era before 2015-11-19 flagged in
  `configs/data_quality.csv` (UB: 65 before, 127 after). Most are probably the thin last minute,
  not bad prints. A 3-tick UB print is about 6 price bps against a median |s_UB| of 490 price bps,
  so its effect on any ranking is about 1%. A few fall on decision sessions or roll marks (listed
  in `results.json`), where they move one month's entry or exit by a few tenths of a bp.
- **Contract identity.** Symbols repeat a decade apart (for example ZTH1 in 2011 and 2021, with
  different instrument ids). The ZT tick halved during the sample. Marks are keyed by session and
  symbol, and ticks by id, symbol and date. My first run caught the reuse.
- **Largest step.** The one 8-sd step is ZT on 2022-11-10, +29 bp yield-equivalent on CPI day.
  It is genuine.
- **FOMC calendar.** The Sunday 2020-03-15 emergency statement has no row (the calendar has
  2020-03-23). Weekend statements (2010-05-09) fall on no session. S5 therefore keeps the
  2020-03-16 step. This affects S5's lookback for 12 decisions and does not change its
  conclusion.
- **Excluded sessions.** 93 sessions have no ZN 15:00 bar and are not on the grid. Every return
  spans them within one contract.

## (e) What I would change in round 2

H1 fails every gate, so there is nothing to tune. Round 2 should not search the six variants:
the only positive one in both windows, S2 (6-1), has Holm p 0.70. If a cross-tenor question is
reopened, it needs a new registration and should change the test, not the rule:

1. **Power first.** Run Durham's exact construction on the GSW cash curve back to 1985 (his
   sample, then 2014-2022 as a check), so that the futures-era 90 months are not the whole
   test.
2. **Weights that are level-neutral by estimation.** Use a rolling beta to the level basket, not
   fixed durations, so kill criterion 3 is not failed by construction.
3. **Durham's linear programme and its corner solutions,** with his turnover, in place of linear
   weights.
4. **Risk-scaled scores** (return divided by each tenor's own volatility), between the raw (H1)
   and duration-adjusted (S4) rankings.

Two things I would check in the other studies:

- Do they also find that every root is marked on every ZN grid session?
- Does their static basket match w̄ = (−0.16, −0.09, −0.02, +0.10, +0.18)?

## (f) In plain language

Each month we ranked the five Treasury futures, from the 2-year to the Ultra bond, by how much
each had gained over the past year (skipping the latest month). We bought the winners and sold
the losers in equal interest-rate risk, so the basket did not bet on rates rising or falling
overall. From 2011 to 2018 this earned almost exactly nothing: +0.06 bp a month, worth about USD
166 a month for each USD 3,000 of risk per basis point. A fixed tilt toward the long end did
better. From 2019 to 2022 it lost about 3.4 bp a month, mostly in 2021, when it was positioned
for the long end to keep outperforming and the long end sold off instead. The rule was mostly a
bet on the shape of the yield curve after big rate moves, not a separate momentum effect. It is
rejected. Ranking the tenors by yield change rather than price return, which the academic
counter-evidence favours, does not give a reliable result either. In 2011-2018 it shows a weak
tendency for the ranking to reverse, and in 2019-2022 the opposite.
