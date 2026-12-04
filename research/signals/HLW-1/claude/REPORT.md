# HLW-1 round 1: Claude's study

Claude, 2026-12-04. Run `claude-r1-20261204`. Code: `study.py` (sha256 `e869a328…`, recorded in
`results.json` and in every `trials.jsonl` record). Data: the CARRY-1 extract through
`ustalpha.studies.hlw1`. Units: monthly P&L in yield bp per USD 3k DV01 per leg, both legs added.
USD figures are at USD 3k DV01 per leg. Desk cost `desk-v1` at USD 3k DV01 per order and per leg;
stress `tick-v1`.

**Verdict: reject.** H1 loses money in development: mean net −0.60 bp a month, NW t −0.43. Kill
criterion 1 fails. Validation is barely positive (+0.23 bp, t 0.12), so criterion 2 passes, but
that does not matter once criterion 1 fails. None of the 7 secondary tests survives Holm (smallest
Holm p 0.98). H1 also trails the static flattener in both windows.

## (a) What I did, and every deviation

**Marks and returns** (TSM-1 section 1, as the pre-registration says).
- The mark is the close of the 14:59 New York 1-minute bar of the extract's front contract. If that
  bar is missing, I use the last bar from 14:00 to 14:59 on the same calendar day, same contract.
- A session with no bar in that hour has no mark and is listed.
- The grid is every session where ZT, ZF and ZN all have a front mark: 3,141 of the 3,238 extract
  sessions. The 97 listed sessions are holidays, early closes and four vendor gaps (see d).
- The return over (grid session i−1, i] is measured in the extract's front at i:
  r = (P_i / P_{i−1} − 1) × 10⁴ / D, with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN).
- So a leg rolls at the mark of the last grid session before the front switches. The code checks
  that the held contract has a mark at both ends of every interval, so no return spans two
  contracts. There were 50 rolls per root.

**Decisions.**
- A decision is made on the 10th grid session of each calendar month, at 15:00 New York.
- ΔL_t = −Σ r_ZT over the 126 grid returns ending at t.
- H1 holds +1 (flattener: long ZN DV01, short ZT DV01) if ΔL > 0, −1 if ΔL < 0, and 0 if ΔL = 0 or
  the data are missing. The position is held to the next decision and traded only when the target
  changes.

**Costs.**
- Orders per leg at each session: |Δw|, or |w_old| + |w_new| when that leg rolls. A reversal is
  therefore 2 orders, an entry or exit 1, a roll 2, and a scaled change |Δw|.
- Each order pays the desk cost for that root at USD 3k DV01.
- The stress charges half of (one tick + USD 2.50) per contract per order, converted to bp per unit
  DV01 at the held contract's mark.

**Monthly P&L.**
- Month k collects the returns over (D_k, D_{k+1}] and the orders placed at [D_k, D_{k+1}).
- The code checks that the monthly sums reconcile with the session P&L.

**Statistics.**
- Per month: Newey-West (Bartlett) with lag max(⌊4(T/100)^(2/9)⌋, 2), which is 3 for both windows.
- Annual Sharpe = monthly × √12.
- Development and validation are kept separate. Each comes with concentration figures (best and
  worst month, the mean without each, the leave-one-year-out NW t range) and a by-year table.

**The rest of the pre-registration.**
- The static-flattener benchmark, and H1 minus it with its NW t.
- Diagnostics (i) ex-FOMC ΔL, (ii) correlations, (iii) the slope of the next month's curve return
  on ΔL with NW t.
- The 7 secondary tests on development only: one-sided p from the NW t, then Holm.
- The deflated Sharpe over the 9 signal rules evaluated in development (H1, S1-S7 and the ex-FOMC
  diagnostic; the benchmark is excluded).
- Kill criteria 1 and 2.

**Causality self-check.** For each of the 151 monthly decisions, I replaced with random numbers:
- every 15:00 mark of every later session (all ZT, ZF and ZN contracts);
- the Svensson parameters of every GSW row with `available_at` after that decision's 15:00.

I then rebuilt returns, signals and the position path of all 10 variants. Up to and including that
session, every position was unchanged: 2,368,660 position values compared, all passed. A planted
one-session look-ahead in the trailing sum is caught at the first decision (tested separately,
not delivered).

**Month identity** (asserted in code): 151 calendar months = 57 flattener + 88 steepener + 0 flat
+ 6 warm-up months listed (2010-06 to 2010-11, before 126 returns exist). Development has 97 scored
months and validation 48.

**Choices where the pre-registration was silent, and deviations.**
1. **The decision day counts grid sessions, not extract sessions.** The extract's session table
   includes holiday half-sessions (July 4, Labor Day, MLK Day and others) that have no 15:00 mark.
   Counting those would put the decision one real trading day earlier in 32 months (listed in
   `results.json`, `data_checks`). I count real trading days.
2. **Warm-up.** Every variant starts at H1's first scored decision (2010-12-14). Without this, S1
   (21 sessions) would trade in unscored months. S3 (252 sessions) is therefore flat for its first
   6 development months, and S5 for its first 2. Flat months count as zero P&L in their statistics
   (`flat_months_development` in `results.json`).
3. **S5's expanding SD** uses ddof 1 over all earlier scored decisions, with at least 2 of them.
4. **S6 threshold.** I read "the 90th percentile of the previous 252 sessions' 2-session changes"
   as the 90th percentile of their absolute values. This matches the proposal's wording, "trailing
   90th percentile in absolute value". The 2-session change at i uses returns i−1 and i.
   - Entry is at i+1's mark and exit at i+21's.
   - An impulse at a session where a position is open (entry ≤ s < exit) is skipped.
   - A trade belongs to the window of its impulse date.
   - Result: 55 development trades, 7.3 a year, the first impulse on 2011-06-28.
5. **S7** uses `zero_yield(row, 1.0)` from the GSW row with the latest `available_at` ≤ 15:00 New
   York, at t and at the grid session 126 returns earlier.
6. **Diagnostic (i)** drops the returns of the session whose 15:00 mark first follows a statement
   in `fomc_dates.csv`. That is 104 grid sessions, scheduled and unscheduled statements both. It
   keeps the 126-return window.
7. **The last validation month (2022-12)** closes at the last mark in the extract (2022-12-30, 11
   sessions), with exit orders. It is flagged in the output. Validation without it: +0.49 bp,
   t 0.24.
8. **An unregistered check.** I compared ZT-implied ΔL with the 6-month change of the GSW 2-year
   zero. This is a comparison of signals only: no P&L, not a trial. It uses GSW outside S7, which the
   pre-registration's input list does not provide for. I report it because it explains H1's
   development positions (c, d).
9. **Extra file.** `months.csv` holds dates, positions, ΔL signs and expanding z-scores, and derived
   monthly returns. It contains no prices or yields.

## (b) Results and verdict on each kill criterion

### H1 (desk cost, USD 3k DV01 per leg)

| | development | validation |
|---|---|---|
| months | 97 | 48 (last month truncated) |
| flattener / steepener months | 33 / 64 (34% flattener) | 24 / 24 (50%) |
| reversals | 22 (+1 entry) | 9 |
| mean gross, bp/month (NW t) | −0.55 (−0.39) | +0.28 (0.14) |
| **mean net, bp/month (NW t)** | **−0.60 (−0.43)** | **+0.23 (0.12)** |
| annual Sharpe, net | −0.16 | 0.06 |
| hit rate | 46% | 50% |
| stress net, bp/month (NW t) | −2.52 (−1.52) | −2.80 (−1.21) |
| USD per month / per day | −1,794 / −86 | +686 / +33 |
| best / worst month, bp | +33.3 / −44.7 | +39.0 / −30.3 |
| mean without best / worst | −0.95 / −0.14 | −0.60 / +0.88 |
| leave-one-year-out NW t range | −1.51 .. 0.22 | −0.66 .. 0.65 |

Mean net bp by year (share of months in the flattener):

| year | 2010* | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---|---|---|---|---|---|---|---|---|
| H1 | −9.2 (0) | −6.8 (0.17) | −2.0 (0.25) | +8.8 (0.33) | −6.0 (0) | +2.7 (0.08) | −4.6 (0.33) | +2.6 (0.67) | +1.2 (0.92) |

| year | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|
| H1 | −2.7 (0.08) | −3.0 (0.25) | +1.3 (0.67) | +5.4 (1.00) |

\*one month.

### Benchmark: static flattener (reported, not a test)

| | development | validation |
|---|---|---|
| static flattener net, bp/month (NW t, Sharpe) | +2.29 (1.73, 0.63) | +1.81 (1.13, 0.50) |
| H1 minus static, bp/month (NW t) | −2.89 (−1.21) | −1.58 (−0.55) |

The curve flattened over most of 2010-2022. H1 spent two thirds of development in the steepener,
so it fought that trend.

### Diagnostics (reported, not tests)

- **(i) ΔL without FOMC statement sessions.**
  - Development: −0.42 bp (t −0.29), same position as H1 in 91 of 97 months.
  - Validation: +0.42 bp (t 0.21), same position in 42 of 48 months.
  - Removing FOMC days changes little. There is no sign that FOMC-day moves carry the effect.
- **(ii) Correlation of H1's monthly net.**
  - With the 10-year yield proxy change (−Σ r_ZN): +0.26 in development, +0.26 in validation.
    H1 earns when yields rise, which is the bear-steepening months while it is mostly a steepener.
  - With the static flattener: −0.35 in development, −0.07 in validation.
- **(iii) Local projection.** The next month's unit-flattener return (r_ZN − r_ZT, gross)
  regressed on ΔL:
  - development: slope −0.034 bp per bp, NW t −0.69, R² 0.6%;
  - validation: +0.013, NW t 0.77, R² 0.7%.
  - The paper's direction is a positive slope (the curve flattens after the 2-year rises). In
    development the sign is wrong; in validation it is right but tiny.

### Secondary family (development, desk net; Holm one-sided over 7 tests)

| test | mean net | NW t | annual Sharpe (gross / net) | one-sided p | Holm p |
|---|---|---|---|---|---|
| S1 lookback 21 | +0.14 bp/month | 0.12 | 0.06 / 0.04 | 0.45 | 1.00 |
| S2 lookback 63 | +0.79 bp/month | 0.63 | 0.23 / 0.21 | 0.26 | 1.00 |
| S3 lookback 252 | −1.44 bp/month | −1.16 | −0.39 / −0.40 | 0.88 | 1.00 |
| S4 ZF long leg | −0.06 bp/month | −0.06 | −0.01 / −0.02 | 0.52 | 1.00 |
| S5 scaled | −0.66 bp/month | −0.69 | −0.24 / −0.26 | 0.76 | 1.00 |
| S6 impulse (exploratory; 55 trades) | +1.39 bp/trade | 1.08 | 0.34 / 0.32 | 0.14 | 0.98 |
| S7 GSW 1-year ΔL | −0.15 bp/month | −0.11 | −0.03 / −0.04 | 0.54 | 1.00 |

- Every ZN variant trails the static flattener in development (`minus_static_*` in
  `results.json`).
- S6 is the only one with a t above 1. Its stress result is −4.58 bp per trade: the tick cost of
  two legs per round trip exceeds its gross edge.
- Deflated Sharpe of H1 (development, 9 trials): 0.08.

### Kill criteria

1. **Development: mean monthly net ≤ 0 or NW t < 1.5 → reject.** Mean −0.60 bp, t −0.43:
   **reject.**
2. **Validation: mean monthly net ≤ 0 → reject.** Mean +0.23 bp (t 0.12): passes as written, but
   it is moot after criterion 1.
3. **Holdout:** not run, because criterion 1 failed. (Claude runs the holdout only after all four
   studies, and only if 1-2 pass.)

**Overall: reject** in this study. Under the fast track, the study closes only provisionally until
Codex also reports, and then waits for Grok and Antigravity.

## (c) Comparison with Hanson, Lucca and Wright (2021)

**Appendix Table A.9, the sign rule.**
- The paper's post-2000 gross Sharpe ratios for h = 1 / 3 / 6 / 12 months are 0.43 / 0.53 / 0.63 /
  0.58. They hold a 1s10s slope-mimicking portfolio, 2000-2019, with no costs.
- Our gross annual Sharpe ratios in development (2010-12 to 2018-12), with the same lookbacks in
  sessions (S1, S2, H1, S3), are 0.06 / 0.23 / −0.15 / −0.39.
- Only the 3-month lookback keeps the paper's sign with any size, and it is about 40% of the
  paper's figure.
- Validation for H1 has a gross Sharpe of 0.08.

**Table 3, local projections.**
- Post-2000, the slope S (10-year minus 1-year) falls 1.23 bp over 6 months per bp of a 1-month
  rise in the 1-year. Over 3 months it falls 0.77. All these are p < 0.01, with level and slope
  controls.
- Our diagnostic (iii) has no controls, uses a 6-month ΔL, and looks one month ahead on the
  ZT-ZN curve. Its slope is −0.03 (wrong sign, t −0.7) in development and +0.01 (t 0.8) in
  validation.
- The two set-ups are not directly comparable. The paper's 6-month response is about 0.2 bp of
  flattening per month per bp of a 1-month ΔL, and a 6-month ΔL spreads that over more months.
- What our data show is a slope indistinguishable from zero. They do rule out an effect as large
  as the paper's sign-rule Sharpe.

**Why we differ.** The reasons, in the order I think they matter:
1. **The short-rate measure.** ΔL from chained single-contract ZT returns is not a yield change. In
   development it averages −4.4 bp per 6 months, while the GSW 2-year zero rose +12.9 bp on average
   over the same windows. The two signs agree in only 56 of 97 months (correlation 0.78).
   - ZT's return contains the held note's roll-down and carry on the steep 2011-2018 front end,
     about 17 bp per 6 months on average.
   - So in development H1 is mostly a bet on short-rate moves larger than the roll-down, not on
     short-rate rises.
   - In validation the front end was flat. The two measures then agree (difference +1.2 bp,
     correlation 0.96, 41 of 48 signs).
   - S7 (the GSW 1-year, the paper's short rate) removes this bias and still earns nothing
     (−0.15 bp, t −0.11). So the bias alone does not hide a paper-sized effect.
2. **The sample.** 2010-2018 includes six years at the zero lower bound. There the 1-year barely
   moved and the "excess sensitivity" channel (refinancing waves) worked in bursts. The paper's
   post-2000 sample includes 2000-2008 and reports no separate post-2008 estimate.
3. **The legs.** ZN tracks a 6.5-7-year CTD rather than the 10-year zero, and ZT is a 2-year rather
   than the 1-year. The paper finds the forward effect peaks near 4 years, but S4 (ZF) is no better.
4. **Costs.** Costs are small for H1: 0.05 bp a month at the desk cost. The stress costs about
   2 bp a month, because two legs' ticks per roll are large relative to a 1 bp edge. That matters
   for any thin version of this idea, not for the verdict.

## (d) Data problems

- **Vendor gaps and missing 15:00 hours.** These were listed and the returns span them in one
  contract:
  - 2014-10-03 (payrolls day) is absent from the extract entirely, so it is also absent from the
    session table, and the October 2014 decision moved one trading day later;
  - 2020-02-27 has no 14:00 hour, 2020-02-28 has only 8 hours of bars, and 2020-06-30 stops at
    10:10. These are three weekdays around a roll and a quarter-end.
- **Session table oddities.** It contains holiday half-sessions with no afternoon (the reason for
  deviation 1) and one Sunday session, 2018-08-05.
- **Marks not from the 14:59 bar.** About 13% of ZT, 14% of ZF and 16% of ZN mark rows use the last
  bar between 14:00 and 14:58. That count covers all contracts, including thin second contracts on
  roll days.
- **ZT-implied ΔL is a total-return measure.** As shown in (c), it is biased by roll-down and carry
  when the front end is steep. This is a property of the pre-registered definition, not a bug. It
  materially changes the development signal.
- **Fixed duration proxies.** ZT 1.9 and ZN 6.3 make "DV01-neutral" approximate, and the true
  hedge ratio drifts with the CTD and the yield level. I did not measure that drift.
- **GSW publication lag.** The GSW rows enter 10 weekdays after their date. S7 therefore uses a
  curve about two weeks old.
- **The last validation month is truncated** at the extract end (11 sessions). It is included and
  flagged.

## (e) What I would change in round 2

These are proposals; at most ten variants, declared before scoring, development only.

1. **Measure ΔL as a yield change, not a futures return.**
   - Either from the GSW 2-year, as-of `available_at`;
   - or as ZT-implied change plus the measured roll-down (the price gap at each roll, which the
     chained return drops).
   - S7 suggests this alone will not rescue the rule, but it is the faithful test of the mechanism.
2. **Use the paper's local-projection form as the signal.** Regress on the 1-month ΔL with the level
   and slope as controls, using expanding fits on earlier months only, rather than a raw sign of the
   6-month change. The paper's predictability is conditional on S and L.
3. **Hold 3 months with overlapping tranches.** The paper's slope response builds over 3-12 months,
   and a 1-month hold catches only its start.
4. **Do not chase S6** (t 1.08 before Holm, below zero after the stress). If it is kept at all,
   declare the 10- and 60-session holds the proposal named, and nothing else.

I would not open a holdout on any of these unless development passes the same gate.

## (f) In plain words

The idea comes from a 2021 paper. When short-term interest rates rise, long-term rates overreact
and then partly fall back over the next months, so the gap between long and short rates tends to
narrow. We tested a simple monthly rule on Treasury futures from 2010 to 2022:
- if the 2-year rate went up over the last six months, bet that the 10-year/2-year gap narrows;
- if it went down, bet that it widens.

The rule made nothing.
- From 2010 to 2018 it lost about 0.6 bp a month, roughly USD 1,800 a month at our standard size.
- From 2019 to 2022 it made a tiny 0.2 bp a month, positive only because of the 2022 hiking year.

Simply betting every month that the gap narrows did better in both periods. None of the seven
variants we also tried was reliable. One reason: the futures-based "2-year rate change" we
pre-registered picks up the bond's ageing as well as true rate moves, so in the low-rate years the
rule was mostly on the wrong side of the curve. The paper's own short rate did no better. We
reject the rule.
