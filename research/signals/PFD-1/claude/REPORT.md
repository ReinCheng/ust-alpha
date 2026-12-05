# PFD-1 · Claude, round 1: post-FOMC drift in ZN

**Verdict: reject.** Kill criteria 1, 2 and 3 fire. Development H1 earns −1.84 bp per meeting
after desk cost (NW t −0.95, n 61). The 25 post-liftoff trades earn −1.95 bp (t −0.84). H1 is
2.0 bp per meeting below the non-FOMC placebo. Validation is +1.21 bp (t 0.34, n 30), so kill 4 does
not fire. Without one meeting (2020-01-29, whose hold ends on the day of the emergency cut)
validation is −0.55 bp.

Files: `study.py` (sha256 in `trials.jsonl` and `results.json`), `results.json`, `events.csv`
(one row per in-scope meeting, no prices), `trials.jsonl` (60 rows: 13 candidates, 20
candidate × sample evaluations). Run:
`USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/PFD-1/claude/study.py` (about 12 s,
including the causality self-check).

Units: yield bp per unit of risk (USD 3k DV01 at |w| = 1); USD = 3,000 × bp. Every cost figure is
at USD 3k DV01 per order (`desk-v1`), pro rata in |w|.

## (a) What I did, and every deviation

I implemented the pre-registration as written. In order:

1. **Meetings.** Scheduled rows of `pfd1.fomc_events()` from 2010-06-23: 69 development and 31
   validation meetings. Unscheduled statements are never traded and are flagged when they fall
   inside a hold.
2. **C1 marks and grids (definition 2).** The close of the bar starting 14:59 New York on the
   session's own calendar day. The fallback is the last bar starting 14:00-14:58. Bars are chosen by
   timestamp only. Sessions excluded by `quality.csv` have no mark (2014-10-03, which is also absent
   from the bars). G_ZT, G_ZF and G_ZN are identical: 3,141 marked sessions out of 3,237. The 96
   unmarked sessions are holidays and early closes, and the next return spans each of them.
3. **Returns and rolls (definition 3).** Δy_j = −10⁴ (P_j / P_{j−1} − 1) / D in the front contract
   of j. On a switch session the new front's previous mark is its mark as the second contract, so
   the position rolls at 15:00 on the session before the switch. In all 50 switches per root, the
   new front had a mark on the previous grid session. The "last earlier mark" fallback was
   implemented and never used. No return spans two contracts. Rolls are counted inside the hold
   only: a switch on e+1 means the entry is made directly in the new contract, so it is not a roll.
4. **Clock (definition 5).** a = last G session before τ; T* = first G session on or after τ;
   e = next G session; x = G[e+20]. The signal is s = ΔY_ZT(a, e]. The scale σ̃ is the median |s|
   of the 16 most recent earlier meetings with a defined s, with at least 8. The size is
   w = clip(s/σ̃, −1, 1). Gross = w × ΔY_ZN(e, x]. Desk cost = |w| c_ZN (2 + 2 rolls). The
   `tick-v1` stress is |w| (1 + rolls) (10⁴ tick/P + 10⁴ 2.50/(1000 P)) / 6.3, at the entry mark.
   The tick is looked up by instrument id, symbol and date.
5. **Exclusions, in order.** 8 development burn-in meetings (2010-06-23..2011-04-27). One validation
   meeting is after the extract (2022-12-14). There are no missing-mark exclusions and no flat
   meetings (s was never exactly 0). In-scope = traded + flat + excluded is asserted:
   69 = 61 + 0 + 8 and 31 = 30 + 0 + 1.
6. **Independent check of signs and units (not delivered, run once).** I compared the ZN hold
   move with the GSW 7-year zero yield change over the same dates (in the extract): correlation
   0.993, slope 0.97. I compared s with the GSW 2-year change over (a, e]: correlation 0.986,
   slope 0.95. So the yield signs and the fixed-duration scaling are right.
7. **Causality self-check (passes).**
   - For each of the 100 meetings, every ZT and ZN bar starting at or after 15:00 on e was given
     a random price (±5%) and the whole pipeline re-run from bars. s, σ̃, w and every outcome and
     reason of that meeting and all earlier meetings were unchanged.
   - For the 91 traded meetings, the same was done after 15:00 on x. Gross, cost, net and the
     roll count were unchanged.
   - σ̃ is asserted to use only earlier meetings.
   - Each placebo scale uses only earlier anchors.

**Deviations and interpretive choices** (none changes a kill criterion's outcome):

- **Placebo (benchmark e).**
  - "Contains a statement" is read by date: a statement dated τ with G[p−2] < τ ≤ G[p], using all
    rows of `fomc_events`, scheduled or not.
  - A statement dated G[p−2] itself is not in the window: its release precedes the window's first
    mark. The press conference can run past 15:00, though.
  - An anchor belongs to the window of its own date. Its scale needs at least 100 valid anchors
    among the previous 252 G sessions, so development anchors start on 2010-11-11 (1,902 anchors)
    and validation anchors on 2019-01-02 (905). The scale may look back across the window
    boundary; it is causal.
  - Its NW t uses lag 20.
- **t of H1 − placebo.** SE = √(se_H1² + se_placebo²), treating the two means as independent. They
  overlap in time, so this t is approximate. Kill 3 uses only the sign of the difference.
- **Secondary tests.**
  - Each test is a per-meeting series over all 61 development meetings in date order. It scores
    0 where the variant takes no position (S1 at dovish meetings, S2 at non-target-change
    meetings).
  - The one-sided p comes from the NW t, Student t with n − 1 df; Holm is applied over the 6 tests.
  - Trade-only means are reported beside them.
- **Horizon cap.** "Long hold" (S3) and the k = 40 slope are capped at the next scheduled meeting's
  T−2 as the pre-registration says. Meetings are 27-64 sessions apart, so almost every k = 40
  window is capped: 61 of 61 in development, and 29 of 30 in validation (all but 2020-01-29, 64
  sessions before the next meeting). The cap binds at about 25-30 sessions after e, not at 40. BKL's day-50 horizon cannot be reached without entering FOMC-1's
  window.
- **Latency diagnostic.** The 14:29 ZT bar is missing on 10 of 91 entry sessions (illiquid minutes
  in 2011-2017, and 2020-11-06). There I used the last bar starting 14:00-14:28, the same fallback
  style as definition 2. The resulting signal correlates 0.994 (development) and 0.998
  (validation) with s.
- **Month-end overlap.** E_m = the last G session of each month. The removed returns are those of
  the sessions in (E−3, E] (EOM-1's 3-day window), on my grid rather than EOM-1's
  "more than 300 bars" trading-day rule.
- **FOMC-1 and TSM-1 correlations.**
  - FOMC-1 H1's per-meeting P&L is recomputed on my grid as long ZN over (G[T*−2], e], using H1's
    roll rule rather than FOMC-1's never-switch contract rule.
  - TSM-1's position at e is −sign of the 21-session ZT yield sum ending at e (long after prices
    rose).
- **Deflated Sharpe.** The trials are the 12 per-meeting development candidates (H1, S1-S6,
  benchmarks b-d, sign-only, latency30). The placebo's per-anchor Sharpe is not comparable, so it
  is counted in `n_variants_evaluated` but not in the Sharpe variance.
- **File access.** `quality.csv`, `desk_cost.toml` and `instruments.parquet` are read from
  `pfd1.study_dir()`. The instruments table is read with a filtered pyarrow read on the held
  instrument ids, because it has 22.8M rows. `research/trials.csv` (outside my folder) was not
  touched.
- **Per-meeting cost column.** `events.csv` carries each meeting's desk cost at USD 3k DV01 per
  unit, because the brief asks for it. It is a decision-size result. No per-order parameter, other
  size or by-size view is written.

## (b) Results and each kill criterion

**H1 per window (desk-v1, USD 3k DV01 per unit)**

| | development | validation |
|---|---|---|
| meetings traded / flat / excluded | 61 / 0 / 8 | 30 / 0 / 1 |
| hawkish (w > 0) / dovish | 27 / 34 | 11 / 19 |
| mean \|w\|; share at \|w\| = 1 | 0.72; 43% | 0.77; 60% |
| mean gross, bp | −1.80 (t −0.92) | +1.27 (t 0.35) |
| mean desk cost, bp | 0.046 | 0.057 |
| **mean net, bp (NW t)** | **−1.84 (−0.95)** | **+1.21 (0.34)** |
| median net, sd, hit rate | −0.36, 15.7, 46% | +0.42, 26.3, 50% |
| net USD per meeting; Sharpe (8/yr) | −5,532; −0.33 | +3,643; +0.13 |
| net under `tick-v1` stress | −1.99 | +1.03 |
| best meeting (mean without) | 2011-09-21 +37.0 (−2.49) | 2022-03-16 +58.6 (−0.77) |
| worst meeting (mean without) | 2014-09-17 −49.4 (−1.05) | 2022-11-02 −50.6 (+3.00) |
| leave-one-year-out t range | −1.53 .. −0.54 | −0.53 .. +0.92 |
| hawkish only: mean net (t, n) | **−8.63 (−2.61, 27)** | +2.52 (0.25, 11) |
| dovish only: mean net (t, n) | **+3.54 (2.14, 34)** | +0.46 (0.14, 19) |

By year (mean net, bp): 2011 +9.5 (5 trades), 2012 −6.2, 2013 −1.3, 2014 −7.7, 2015 −3.1,
2016 −4.0, 2017 +2.6, 2018 −0.4; 2019 −7.7, 2020 +7.6 (7), 2021 −4.1, 2022 +11.1 (7).

Development split: at the zero lower bound (36 trades, 2011-06-22..2015-10-28) −1.77 bp (t −0.59).
After liftoff (25 trades, 2015-12-16..2018-12-19) −1.95 bp (t −0.84).

**Benchmarks**

| | development | validation |
|---|---|---|
| (a) zero | 0 | 0 |
| (b) long ZN \|w\| = 1 over (e, x], net | +6.00 (t 2.33) | −2.20 (t −0.50) |
| (c) ZN's own meeting move, net | −2.85 (t −1.46) | +0.23 (t 0.07) |
| H1 − (c), per meeting | +1.00 (t 0.68) | +0.99 (t 1.12) |
| (d) 21-session ZT trend at e, net | −3.28 (t −1.80) | −1.29 (t −0.33) |
| H1 − (d), per meeting | +1.43 (t 1.01) | +2.50 (t 0.75) |
| (e) non-FOMC placebo, net per anchor (lag-20 NW t) | +0.17 (t 0.34), 1,902 anchors | +0.56 (t 0.52), 905 |
| **H1 − (e)** | **−2.01 (t ≈ −1.00)** | +0.66 (t ≈ 0.17) |

s correlates 0.76 with ZN's own meeting move and 0.49 with the 21-session ZT trend.

**Kill criteria**

| # | criterion | value | outcome |
|---|---|---|---|
| 1 | development mean net ≤ 0 or NW t < 1.5 | −1.84 bp, t −0.95 | **fires** |
| 2 | post-liftoff (25) mean net ≤ 0 | −1.95 bp | **fires** |
| 3 | development H1 − placebo ≤ 0 | −2.01 bp | **fires** |
| 4 | validation mean net ≤ 0 | +1.21 bp | does not fire |
| 5 | stress (only if 1-4 pass) | development `tick-v1` −1.99 bp | not applicable |

Round-1 verdict: **reject**. The deflated Sharpe of development H1 is 0.001 (PSR 0.18, 12 trials).

**Secondary family (development only, one-sided, Holm over 6)**

| test | mean net, bp (t), n = 61 | trades only | one-sided p | Holm p |
|---|---|---|---|---|
| S1 hawkish only | −3.82 (−2.37) | −8.63 (−2.61, 27) | 0.99 | 1.00 |
| S2 target changes only | −1.12 (−1.40) | −7.57 (−1.50, 9; 8 of 9 lose) | 0.92 | 1.00 |
| S3 long hold (capped at next T−2) | −1.40 (−0.63) | | 0.73 | 1.00 |
| S4 ZF | −2.10 (−1.12) | | 0.87 | 1.00 |
| S5 ZT | −1.24 (−1.26) | | 0.89 | 1.00 |
| S6 statement-window surprise | +1.43 (0.89) | | 0.19 | 1.00 |

None passes. S6's signal agrees in sign with s at 67% of development meetings (correlation 0.65).

**Diagnostics**

- **Where the P&L sits (development, hold sessions).** Mean w × ΔY_ZN by block:

  | sessions | mean, bp | t |
  |---|---|---|
  | 1-5 | +0.54 | 0.82 |
  | 6-10 | +0.07 | |
  | 11-15 | −1.65 | −1.52 |
  | 16-20 | −0.76 | |

  The only positive part is the first week, and it is small. Validation: +0.26, +1.12, −0.57,
  +0.47.
- **Sign only.** Development −2.74 (t −1.15); validation −0.29.
- **Latency 30 minutes.** Development −1.86 (t −0.93); validation +1.16.
- **Month-end windows removed.** Development −2.21 (t −1.07); validation +1.49.
- **Holds containing an unscheduled statement** (all validation):

  | meeting | unscheduled statement |
  |---|---|
  | 2019-09-18 | 2019-10-04 |
  | 2020-01-29 | 2020-03-03: the hold exits at 15:00 on the day of the emergency cut and earns +52.4 bp |
  | 2020-07-29 | 2020-08-27 |
- **Correlation of per-meeting net** with FOMC-1 H1 (long ZN T−2..T+1): development +0.45,
  validation −0.20. With TSM-1's sign at e: +0.11 and −0.09. With long ZN over the hold: −0.11
  and −0.13.
- **Subsets (mean net).**
  - Development: SEP or press-conference meetings (the same 31 meetings in 2011-2018) −3.05
    (t −1.44); the other 30 −0.60; target changes −7.57 (n 9); others −0.85.
  - Validation: SEP +6.68 (n 14), non-SEP −3.57; target changes +7.89 (t 0.92, n 9: 3 cuts and
    6 hikes), others −1.65.
- **Power, realised.** The development net sd is 15.7 bp (the pre-registration guessed 19.5), so
  the SE is 1.95 bp and the MDE at t 1.5 is 2.9 bp. The point estimate is −1.8. A true mean of
  +3 bp would lie 2.4 SE above it.

## (c) Comparison with Brooks, Katz and Lustig (BKL), Tables 2-4

The BKL-style regressions use OLS on s with an intercept and HAC t (Newey-West lag 2). The slope is
bp of ZN yield per bp of the 2-day ZT move. k is in G sessions after e; k = 40 is capped at the next
meeting's T−2 (all but one meeting).

| sample | impact (a, e] | drift k 5 | k 10 | k 20 | k 40 (capped) |
|---|---|---|---|---|---|
| development, all 61 | 1.42 (t 7.9) | 0.22 (1.39) | 0.44 (1.12) | **−0.28 (−0.62)** | −0.23 (−0.45) |
| dev, target changes (9) | 1.06 | −0.04 | −0.57 (−2.98) | **−1.90 (−1.90)** | −1.49 |
| dev, s > 0 (27) | 1.42 | 0.57 | 0.74 | **−0.77 (−0.96)** | −1.25 |
| dev, s < 0 (34) | 1.41 | 0.20 | 1.39 (2.52) | **+1.92 (2.22)** | +2.32 (2.21) |
| validation, all 30 | 0.79 (t 9.7) | −0.02 | 0.36 | **+0.40 (0.71)** | +0.23 |
| val, target changes (9) | 0.78 | 0.01 | 0.40 | +0.65 (0.84) | +0.22 |
| val, s > 0 (11) | 0.29 | −0.47 | 0.06 | +0.79 (0.81) | +1.16 |
| val, s < 0 (19) | 0.90 | 0.28 | 0.95 | +0.79 (1.37) | +0.81 |

**The BKL target.** BKL's drift from day 1 to day 20 per bp of Kuttner surprise:

| sample | 7-year drift |
|---|---|
| all scheduled meetings (Table 2) | about 0.42 |
| target-change meetings (Table 3B) | about 0.65 |
| positive surprises at target changes (Table 4A) | about 2.0 |
| non-change meetings (Table 3A) | about 0 |

The pre-registration maps this to 0.15-0.9 bp per bp of our 2-year move (all meetings) and up to
about 1.4 (target changes).

- **All meetings, development.** The 20-session slope is −0.28 with SE 0.46: 95% interval about
  −1.2 to +0.6. It excludes the top of the mapped range (0.9) and cannot exclude the bottom (0.15).
  The R² is 0.005.
- **Target changes, development** (the 9 hikes of 2015-2018). −1.90 (t −1.9), the opposite sign
  to BKL Table 3B. Eight of the nine hikes lost money.
- **Asymmetry.** BKL find the drift almost entirely after hawkish surprises. Development
  2011-2018 shows the reverse:
  - after hawkish moves yields partly reverted (k 20 −0.77);
  - after dovish moves they kept falling (k 20 +1.92, t 2.2).

  This is the decade-long fall in yields and the term premium (long ZN earned +6.0 bp per hold,
  t 2.3, benchmark b), not a fund-flow drift. That reading is mine and is not tested here.
- **Validation (2019-2022).** It points BKL's way: all +0.40, target changes +0.65, s > 0 +0.79.
  Every t is below 1.4. 2022 dominates (σ̃ lagged the regime, so every 2022 meeting was at
  |w| = 1).
- **Impact.** ZN moves 1.4 bp per bp of ZT over the meeting in 2011-2018 (the front end was
  pinned by guidance) and 0.8 in 2019-2022. Our "surprise" is therefore a 2-year move that
  understates long-end news at the zero lower bound. This is the measurement problem the
  pre-registration anticipated.

## (d) Data problems

- **ZT fallback marks.** ZT has no 14:59 bar on 2017-05-26 and 2018-11-30; the fallback bar was
  used. ZN and ZF have none.
- **Carried-back marks.** None: the second contract always had a mark on the session before a
  switch.
- **Unmarked sessions.** 96 sessions (holidays and early closes) are spanned by the next return.
  2014-10-03 (vendor gap) is excluded by `quality.csv` and absent from the bars anyway.
- **MDP 2 era (to 2015-11-19).** `quality.csv` flags that spread-leg prints can enter 1-minute
  OHLCV bars. A 15:00 mark is then a slightly noisier price. This affects s more than the
  20-session hold, because the ZT 2-day moves are small (development mean |s| 3.8 bp). It is not
  corrected.
- **Latency diagnostic.** The ZT 14:29 bar is missing on 10 entry sessions; the fallback above was
  used.
- **One validation meeting dominates.** The 2020-01-29 hold ends on 2020-03-03, the day of the
  unscheduled cut. That one meeting turns validation from −0.55 to +1.21 bp.

## (e) What I would change in round 2

No rule passes development, so under PROCESS there is no round 2 for H1. If the review wants more
evidence, the questions worth asking:

1. **A cleaner surprise.** Use ZQ or SR3 over (a, e], or the 13:55-14:30 ZT move with the press
   conference added (S6 extended to S+90). At the zero lower bound the 2-year move is mostly
   guidance and balance-sheet news, and ZN moved 1.4× ZT.
2. **Separate the term premium from the drift.** Regress the hold move on s with an intercept
   (done above: the development intercept absorbs the long-duration drift), or hedge with benchmark
   (b). The dovish "continuation" in 2011-2018 is very likely the secular rally.
3. **Placebo sensitivity.** Also drop anchors with a statement on G[p−2] (press conferences can run
   past 15:00). Also block-bootstrap H1 − placebo instead of assuming independence.
4. **The BKL day-50 horizon cannot be reached** without entering FOMC-1's next window. A long-hold
   test has to accept the overlap or skip alternate meetings.

None of these would rescue the 2011-2018 result. Development points the wrong way, in sign and in
the hawkish/dovish asymmetry.

## (f) In plain words

After each scheduled Fed meeting we looked at how much the 2-year Treasury yield moved over the
meeting. We then bet that the 10-year futures would keep moving the same way for the next month,
as a 2018 paper found for 1989-2008. From 2011 to 2018 the bet lost about 1.8 bp a meeting
(USD 5,500 a meeting at USD 3k DV01). That is not statistically different from zero, but it is on
the wrong side. After hawkish meetings yields tended to fall back rather than keep rising, and
eight of the nine rate hikes of 2015-2018 lost money. The bet also did worse than the same rule
applied on ordinary days. In 2019-2022 it made about 1.2 bp a meeting, but that came from a few
big meetings in 2020 and 2022 and is far from significant. With about eight trades a year this test
can only see a large effect, and a large effect is not there. The signal is rejected.
