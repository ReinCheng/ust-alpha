# PFD-1 round 1 · Codex

**Reject at L1.** H1 lost **1.84 bp per meeting** in development (Newey–West
t = −0.95), lost 1.95 bp in post-liftoff development, and lagged the non-FOMC placebo by
2.01 bp. Validation averaged +1.21 bp. Excluding the March 2022 liftoff meeting brings that
mean to −0.77 bp. The verdict uses the registered USD 3,000 DV01 unit and `desk-v1`.

## Replay

I used the frozen pre-2023 extract and the [pre-registration](../README.md). For ZT, ZF, ZN
and ZB, I selected each dated contract's 14:59 New York bar close, with the registered
14:00–14:58 fallback. I used the ZN grid for the meeting clock. Across a front switch,
the switch-session return uses the new contract at both endpoints. Each included switch return
counts toward the roll charge. ZB contributed to the grid audit. ZF and ZT were the registered
alternate trading roots.

For each scheduled statement from 2010-06-23, I summed ZT's single-contract yield changes
from the last ZN grid session before the statement through the entry session, one grid
session after `T*`. The scale used up to 16 earlier defined moves, with eight required.
I held `−w` ZN units for 20 grid sessions. Costs scale by `abs(w)`, with two orders for
entry and exit and two more per roll. The tick stress uses the dated entry contract's tick,
the entry mark and the fee per round trip.

The registered trades, six secondary tests and gates use the specified clocks and windows.
For the requested H1-minus-placebo t statistic, I placed centered influence scores for both means
on the shared ZN entry-session grid and used lag 20. This accounts for shared return paths
and overlapping placebo holds. The standalone placebo t uses lag 20 over its anchor
sequence. H1-minus-(c) and H1-minus-(d) are paired on common statement dates. For the EOM-1
diagnostic I removed C1 returns dated in `(E−3, E]` on the EOM-1 calendar and kept the
original trade costs. The FOMC-1 correlation uses a reconstruction from the extract, including
its regular-session clock, first-notice contract choice and tick cost. The latency diagnostic
requires the exact 14:29 ZT bar and uses its own trailing meeting scale.

## H1 and the five gates

P&L is in yield bp per eligible meeting, including flats, at the USD 3,000 DV01 unit.
Development spans 2010-06-07 through 2018-12-31. Validation spans 2019-01-01 through
2022-12-31. Both use statement date.

| Window | Eligible | Gross bp | Mean cost bp | Net bp | Net USD | NW t | 95% HAC CI, bp | Tick-stress net bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | 61 | −1.80 | 0.046 | **−1.84** | −5,532 | **−0.95** | [−5.67, +1.98] | −1.99 |
| Validation | 30 | +1.27 | 0.057 | **+1.21** | +3,643 | **+0.34** | [−5.86, +8.29] | +1.03 |

| Window | Median net bp | SD bp | Hit rate | Annualised Sharpe | Mean `abs(w)` | Rolls |
|---|---:|---:|---:|---:|---:|---:|
| Development | −0.36 | 15.68 | 45.9% | −0.33 | 0.721 | 13 |
| Validation | +0.42 | 26.32 | 50.0% | +0.13 | 0.774 | 10 |

The meeting-series NW lag is 3 in both headline windows. Sharpe uses eight meetings per
year. Every eligible H1 meeting traded, so its per-meeting and per-trade means coincide.

| Kill criterion | Verdict | Evidence |
|---|---|---|
| 1. Development net > 0 and NW t ≥ 1.5 | **Fail** | −1.84 bp, t = −0.95, 61 meetings |
| 2. Post-liftoff development net > 0 | **Fail** | −1.95 bp, t = −0.84, 25 meetings |
| 3. Development H1 beats placebo | **Fail** | −1.84 versus +0.17 bp, difference −2.01 bp |
| 4. Validation net > 0 | Pass | +1.21 bp across 30 meetings |
| 5. Positive development tick-stress net if 1–4 pass | Not applicable | Stress net is −1.99 bp. Criteria 1–3 failed. |

### Concentration and regimes

| Window | Best meeting, net bp | Mean without best | Worst meeting, net bp | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development | 2011-09-21, +36.99 | −2.49 | 2014-09-17, −49.39 | −1.05 | [−1.53, −0.54] |
| Validation | 2022-03-16, +58.61 | −0.77 | 2022-11-02, −50.57 | +3.00 | [−0.53, +0.92] |

| Subset | Development n | Net bp | NW t | Validation n | Net bp | NW t |
|---|---:|---:|---:|---:|---:|---:|
| Hawkish, w > 0 | 27 | −8.63 | −2.61 | 11 | +2.52 | +0.25 |
| Dovish, w < 0 | 34 | +3.54 | +2.14 | 19 | +0.46 | +0.14 |
| Zero lower bound | 36 | −1.77 | −0.59 | 15 | −0.99 | −0.53 |
| Outside zero lower bound | 25 | −1.95 | −0.84 | 15 | +3.42 | +0.40 |
| Target change | 9 | −7.57 | −1.50 | 9 | +7.89 | +0.92 |
| Unchanged target | 52 | −0.85 | −0.36 | 21 | −1.65 | −0.44 |

Hawkish meetings accounted for 44.3% of development and 36.7% of validation. The validation
zero-lower-bound split runs from 2020-03-15 up to the 2022-03-16 liftoff. The other validation
cell includes 2019. The development cell outside the zero lower bound is the registered
2015-12-16 through 2018-12-19 gate sample.

| Development year | Meetings | Net bp | Validation year | Meetings | Net bp |
|---|---:|---:|---|---:|---:|
| 2011 | 5 | +9.54 | 2019 | 8 | −7.67 |
| 2012 | 8 | −6.17 | 2020 | 7 | +7.60 |
| 2013 | 8 | −1.34 | 2021 | 8 | −4.10 |
| 2014 | 8 | −7.66 | 2022 | 7 | +11.07 |
| 2015 | 8 | −3.09 | | | |
| 2016 | 8 | −4.04 | | | |
| 2017 | 8 | +2.63 | | | |
| 2018 | 8 | −0.35 | | | |

### Benchmarks and secondaries

| Benchmark or paired difference | Development n | Net bp | NW t | Validation n | Net bp | NW t |
|---|---:|---:|---:|---:|---:|---:|
| (a) Zero | 61 | 0 | — | 30 | 0 | — |
| (b) Long ZN | 61 | +6.00 | +2.33 | 30 | −2.20 | −0.50 |
| (c) ZN own move | 61 | −2.85 | −1.46 | 30 | +0.23 | +0.07 |
| (d) 21-session ZT trend | 60 | −3.36 | −1.82 | 30 | −1.29 | −0.33 |
| (e) Non-FOMC placebo | 1,902 | +0.17 | +0.34 | 905 | +0.56 | +0.52 |
| H1 − (c) | 61 | +1.00 | +0.68 | 30 | +0.99 | +1.12 |
| H1 − (d) | 60 | +1.49 | +1.04 | 30 | +2.50 | +0.75 |
| H1 − (e) | 61 vs 1,902 | −2.01 | −0.96 | 30 vs 905 | +0.66 | +0.14 |

Benchmark (d) misses 2011-06-22 because the first scheduled meeting lacks 21 preceding ZT
returns, delaying that benchmark's eight-defined-meeting burn-in. The placebo scale uses
signal values from the preceding 252 ZN sessions, with at least 100 eligible anchors.
Its hold can contain scheduled or unscheduled statements.

| Registered development test | Eligible | Traded | Net bp | NW t | One-sided p | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| S1 Hawkish only | 61 | 27 | −3.82 | −2.37 | 0.991 | 1.000 |
| S2 Target changes only | 9 | 9 | −7.57 | −1.50 | 0.933 | 1.000 |
| S3 Capped 40-session hold | 61 | 61 | −1.40 | −0.63 | 0.736 | 1.000 |
| S4 Trade ZF | 61 | 61 | −2.10 | −1.12 | 0.870 | 1.000 |
| S5 Trade ZT | 61 | 61 | −1.24 | −1.26 | 0.897 | 1.000 |
| S6 Statement-window signal | 61 | 57 | +1.43 | +0.89 | 0.186 | 1.000 |

The six-test family uses upper normal tails of the HAC t statistics and Holm adjustment.
The trial ledger has 13 distinct candidates and 20 candidate-window records. H1's development
deflated Sharpe probability is 0.00040 using the dispersion of all 13 development Sharpe ratios.
Interpret it descriptively because the candidates share returns, the placebo has overlapping
daily holds and S2 has nine observations.

## Comparison with Brooks, Katz and Lustig

BKL Table 2's 7-year yield response rises from 0.22 bp on day 1 to 0.64 by day 20 for each bp
of hawkish Kuttner surprise, a 0.42 bp drift. The 10-year response rises from 0.17 to 0.60.
The PFD-1 predictor is the ZT yield proxy through the session after the statement. The
response uses futures-implied yield changes after entry. The different predictor, instruments,
starting marks and sample periods limit the comparison. Paper numbers follow the preregistration's
reading of [BKL Working Paper 25127, Tables 2–4](https://www.nber.org/system/files/working_papers/w25127/w25127.pdf).

| PFD-1 response | Development slope | HAC t | Validation slope | HAC t |
|---|---:|---:|---:|---:|
| Impact, a to e | +1.424 | +7.92 | +0.792 | +9.70 |
| 5 sessions after entry | +0.217 | +1.39 | −0.018 | −0.05 |
| 10 sessions after entry | +0.442 | +1.12 | +0.363 | +0.72 |
| 20 sessions after entry | −0.283 | −0.62 | +0.395 | +0.71 |
| Up to 40 sessions after entry | −0.228 | −0.45 | +0.229 | +0.29 |

Slopes are bp of ZN yield-equivalent move per bp of the signal, with an intercept and Newey–West
lag 2 on eligible meetings. The next scheduled meeting's T−2 capped all development
40-session estimates at 23–36 sessions and 29 of 30 validation estimates at 23–40 sessions.

| 20-session split | BKL 7Y day-1 to day-20 drift per bp of surprise | PFD-1 development slope (n) | PFD-1 validation slope (n) |
|---|---:|---:|---:|
| All | +0.42 | −0.283 (61) | +0.395 (30) |
| Target change | +0.65 | −1.896 (9) | +0.650 (9) |
| Unchanged target | −0.13 | +0.040 (52) | −0.123 (21) |
| Positive surprise on target change | +1.98 | −2.801 (4) | −3.870 (3) |
| Negative surprise on target change | | +5.455 (5) | +0.663 (6) |

Table 3 gives the target-change split. BKL Table 4 includes unscheduled meetings and locates most
of the drift in positive surprises with target changes. PFD-1's positive-signal target-change
cells show negative slopes in both windows. Those cells have three or four observations, so the
slopes are descriptive. The all-meeting hawkish branch loses 8.63 bp per trade in development.
The pre-registration's estimated 3.7 bp minimum detectable mean and the observed confidence interval
leave room for effects at the lower end of the paper-based range.

### Timing and overlap diagnostics

| Gross bp per meeting | Sessions 1–5 | Sessions 6–10 | Sessions 11–15 | Sessions 16–20 |
|---|---:|---:|---:|---:|
| Development | +0.54 | +0.07 | −1.65 | −0.76 |
| Validation | +0.26 | +1.12 | −0.57 | +0.47 |

Sign-only sizing returned −2.74 bp in development and −0.29 in validation. The 30-minute
latency diagnostic returned −1.02 bp over 52 development meetings and +1.08 over 29 validation
meetings. Removing EOM-1 returns touched all 91 holds and left −2.24 bp in development and
+2.04 bp in validation. H1 net P&L's correlation with the reconstructed FOMC-1 H1 net is
+0.450 and −0.203, respectively. Its correlation with TSM-1's long sign at entry is +0.110
and −0.092.

The 2019-09-18, 2020-01-29 and 2020-07-29 holds include the unscheduled statements on
2019-10-04, 2020-03-03 and 2020-08-27, respectively. Every eligible validation meeting had a
press conference. In eligible development, the SEP and press-conference labels coincide
(31 meetings, −3.05 bp). Their complement averaged −0.60 bp across 30 meetings. Validation
SEP and non-SEP meetings averaged +6.68 and −3.57 bp, respectively.

## Data quality and verification

| Window | Scheduled | Traded | Flat | Burn-in | Exit beyond extract | No required mark |
|---|---:|---:|---:|---:|---:|---:|
| Development | 69 | 61 | 0 | 8 | 0 | 0 |
| Validation | 31 | 30 | 0 | 0 | 1 | 0 |

The first eight scheduled meetings populate the scale. The 2022-12-14 meeting's
20-session exit is beyond the extract. All 100 `T*` sessions match the statement
date. The closest H1 exit to the next T−2 is three marked sessions away on the observed
C1 grid. That gap differs from the six-session bound in the pre-registration.

- Each root has 3,141 marked front sessions and 96 roll-table sessions without a front C1.
  The next same-contract return spans each missing session. October 3, 2014 is an outright
  vendor exclusion already absent from the roll table. The extract flags 2010-06-07 through
  2015-11-19 for spread-leg prints that can enter OHLCV. I retained that flagged period.
- The ZT front used the earlier-bar C1 fallback on 2017-05-26 and 2018-11-30. Every roll had
  its required previous-grid C1 for the new contract. Ten latency diagnostics lacked the
  exact 14:29 mark. Their dates are in [results.json](results.json).
- I corrupted all ZT and ZN OHLC values strictly after each of 100 entry and 91 exit cutoffs.
  The meeting set and exclusion reasons were invariant. Sizes known by each entry cutoff
  and all P&L earned by each exit cutoff matched exactly. The scale history was independently
  reconstructed for all 100 meetings and checked for truncation and future corruption with
  `assert_causal`. Synthetic cases exercise DST, the deadline bar, a missing grid session,
  dated roll fallbacks, yield direction and cost accounting.
- A separate calculation rebuilt the C1 grid from the extract and matched the 100 meeting
  rows, placebo anchors, desk and tick-stress means and reported all-meeting BKL regressions.
  A fresh replay reproduced all three generated files byte for byte.
- The registered simulation assumes execution at the same mark that ends the signal. Its
  inputs are one-minute trade bars and the two cost models.

From the repository root, replay with `uv run --locked python research/signals/PFD-1/codex/study.py`
and the PFD-1 extract configured. The script writes [results.json](results.json),
[events.csv](events.csv) and [trials.jsonl](trials.jsonl). `make format` and the offline
`make check` passed, with 671 tests passing. I excluded the legacy local-data tests and the
full-calendar loader tests to keep verification inside the assigned data scope. The study
script also passed strict mypy.

## Round 2

This result fails the L1 gates required to advance. A separate replication of the BKL
mechanism would need a pre-registered fed-funds surprise measure, enough actual target changes
to estimate the positive-surprise split, and fresh observations. Any shorter hold belongs in
that new pre-registration and would need its own prospective test.

## Plain language

The rule sold 10-year Treasury futures after the two-year yield rose around a Fed meeting
and bought them after it fell. The two maturities tended to move together during that meeting
window. The follow-through after entry was too inconsistent to pay. The rule lost money before
costs in development and did worse than applying the same idea on ordinary days. One large
gain accounts for the positive average in validation.
