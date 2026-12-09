# L0 batch 38, screen B (Claude, run `claude-r1-20261209`): DTSPAY-1

Second independent implementation, written from `research/signals/L0/batch_2026-12-09_b38_dtspay.md`
(binding, with its own pass rule), the common rules of `batch_2026-12-08_b31_clocks.md`, and section
M1 of `research/ideas/unconventional_2026-12-08/forums_newsletters.md` (context only). Screen A's
folder was not read.

## Rulings (written before any return or correlation was computed)

1. **Seal.** The two DTS files are filtered on `record_date < 2025-01-01` line by line before they
   are parsed; the payroll calendar is filtered on its date; 1-second bars are read only from
   partitions of 2024 or earlier, filtered on `session_date` and instrument before loading. A guard
   raises on any loaded date on or after 2025-01-01, and a test checks it.
2. **Series W.** Table IV, `Withheld Income and Employment Taxes`, `tax_deposit_today_amt`, for record
   dates up to 2023-02-13; table II, Deposits, `Taxes - Withheld Individual/FICA` (Treasury General
   Account), `transaction_today_amt`, from 2023-02-14. USD millions. One value per date (checked).
3. **DTS business days** are the dates with a W record (checked equal to all DTS record dates in both
   files). P-k is the k-th DTS business day strictly before the release day P. A statement for day d
   is taken as available from 16:00 New York on the next DTS business day, so at 15:00 on P-1 the
   latest statement in hand is for P-3 (asserted in code).
4. **N, Y, G.** N is the sum of W over the 20 DTS business days ending on P-3 (inclusive). Y is the
   sum over the 20 DTS business days ending on the last DTS business day on or before P-3 minus 364
   calendar days. G = N / Y - 1.
5. **S.** S = G minus the mean of G at the 12 previous releases of the binding calendar (all 12
   required). The calendar `configs/events/us_bls_0830_2009_2026.csv` starts at 2009-12-04, so S is
   first defined at the 13th release (2010-12-03). No earlier release dates are invented.
6. **Rank and terciles.** c = number of the previous 36 S values below S, plus half the number
   equal; p = c / 36. p > 2/3 is the top tercile (short), p < 1/3 the bottom tercile (long), else
   flat. All 36 previous S are required, so the first ranked release is the 49th (2013-12-06). The
   batch text expected H1 trades from 2011 (about 65 in development); that count needs release
   history before 2009-12 that the binding calendar does not hold. The decision uses the strict
   rule. As a labelled diagnostic that does not change the decision, the same H1 with the rank taken
   against all available previous S (at least 12, at most 36) is also reported.
7. **S3** trades -sign(S) (short when S > 0) at every release with S defined; S = 0 is flat.
8. **Windows** by release date P: development 2010-06-07..2018-12-31, validation 2019-2022, recent
   2023-2024. One run, reported apart.
9. **Clock.** Tz-aware UTC timestamps converted to New York. 1-second bars are labelled by their
   start. "The last trade at or before T" is the close of the last bar with volume > 0 of the traded
   contract that starts strictly before T, on the session whose date is the calendar date of T
   (T = 08:29:59, 08:35:00 or 15:00:00 New York). A mark older than 300 seconds before T counts as
   missing; the event is then not traded (counted and reported).
10. **Contract.** The front of session P-1 in `ref/v1/rolls_volume.parquet` (the prior session's
    volume leader, known at entry). If the front of session P differs, the release is not traded
    (never across a roll; counted). The information test uses the front of session P for both marks.
11. **Units.** Gross bp = side x 10^4 x (exit / entry - 1) / D with D = 6.3 (ZN) and 4.5 (ZF): bp of
    yield per USD 3k DV01 (REL-1). The information-test move is dy = -10^4 x (p(08:35:00) /
    p(08:29:59) - 1) / D, positive when yields rise.
12. **Costs.** Net = gross minus two desk-v1 orders at USD 3k DV01 (`ustalpha.eval.desk_cost`, the
    l0b30 extract). Stress: one tick per side (ZN 1/64, ZF 1/128 of a point) plus USD 1.25 per
    contract per side, in place of desk-v1. desk-v2 only if `UST_DESK_V2_BP` is set; its value is
    never written. No cost parameter is printed.
13. **Daily ledger.** Each trade's P&L is booked on its exit session P. The ledger is every session
    of the traded root in the window (rolls calendar), flat days zero. Floored daily t = mean / max(iid,
    NW lag 10, NW lag 21) standard error. Event t = iid t of per-trade net.
14. **Information test.** Pearson correlation of S with dy over releases in the window with S defined
    and both marks present; OLS of dy on S with an intercept and the HC1 t of the slope. ZN decides
    (pass item 1); ZF is reported.
15. **Concentration.** Top-5 share = sum of the five largest net trades over total net (not defined
    when total net <= 0). Gross / round trip = mean gross over the desk-v1 round trip.
16. **Cuts (reported, no decision).** Pandemic: P in 2020-03-01..2021-12-31. 2018: P in 2018. Recent
    without splice: recent releases whose 40 N and Y days are not all on one side of 2023-02-14 are
    dropped.
17. **Pass rule** exactly as the batch: (1) ZN correlation > 0 with HC1 t >= 2.0 in development and
    > 0 in validation and recent; (2) H1 mean net > 0 at desk-v1 in all three windows; (3) H1 mean
    gross >= 3x the round trip in development. All three are needed for L1.
18. No exclusion for FOMC days, early closes or holidays beyond ruling 9 (the batch names none).

## Run

One run of `run_b38b.py` (sha256 `aa339b745db0...3326093`, written in `results.json` and every
trials row) read all three windows and the cuts. It was re-run once after a fix that only changed
how one count is written to JSON (a count was written as text); no number changed. Tests:
`test_run_b38b.py`, 15 known-answer tests on synthetic data, all pass; `make format && make check`
pass. Outputs: `results.json` (aggregates only) and `trials.jsonl` (259 rows, cost id `desk-v1`, run
`claude-r1-20261209`, no nulls). desk-v2 was not reported: `UST_DESK_V2_BP` was not set.

Data checks. W covers 4,835 DTS business days from 2005-10-03. Table IV ends 2023-02-13 and table II
starts 2023-02-14, with no gap or overlap. The DTS business days equal the record dates of both
files. The latest date loaded from any input is 2024-12-31 (DTS table II and the rolls calendar);
the bars end 2024-12-06, the last 2024 release. Releases by window: development 102 (S defined for
97, from 2010-12-03), validation 48, recent 24. In recent, 13 of the 24 releases have N and Y days
on both sides of the splice.

Trades not taken (H1): development has 60 middle-tercile or unranked releases, 1 release whose
session is missing from the rolls calendar (2014-10-03) and 1 roll (2018-06-01). Validation and
recent have only middle-tercile releases. S1 also loses one development and one validation release
to a stale 15:00 mark. S3 loses 2 rolls and 1 missing session in development.

## Results

Units: yield bp per event at USD 3k DV01. Net is after desk-v1 (two orders). Event t is the iid t
of trade net. Floored daily t is the mean of the daily net ledger over max(iid, NW10, NW21). Top-5
share is the five best trades over total net ("n/a" when total net <= 0); it exceeds 1 when total
net is close to zero. The one-tick column gives net and floored t under one tick per side plus fees,
in place of desk-v1.

| arm | sample | events | gross bp | net bp | event t | floored daily t | top-5 share | gross/RT | one-tick net bp (t) |
|---|---|---|---|---|---|---|---|---|---|
| H1/zn-0835 | development | 40 | +0.08 | +0.02 | +0.03 | +0.03 | 49.42 | +1.4 | -0.35 (-0.47) |
| H1/zn-0835 | validation | 33 | -1.45 | -1.51 | -1.60 | -1.57 | n/a | -26.7 | -1.87 (-1.90) |
| H1/zn-0835 | recent | 14 | +1.48 | +1.42 | +0.54 | +0.55 | 3.07 | +27.2 | +1.00 (+0.39) |
| H1/zn-0835 | pandemic 2020-03..2021-12 | 16 | -0.69 | -0.74 | -0.68 | -0.69 | n/a | -12.6 | -1.08 (-1.00) |
| H1/zn-0835 | 2018 | 9 | -0.22 | -0.27 | -0.27 | -0.28 | n/a | -4.0 | -0.66 (-0.68) |
| H1/zn-0835 | recent without splice | 8 | +3.44 | +3.38 | +1.16 | +1.14 | 1.54 | +63.2 | +2.96 (+1.02) |
| S1/zn-1500 | development | 39 | +1.13 | +1.07 | +1.27 | +1.26 | 1.23 | +20.8 | +0.70 (+0.83) |
| S1/zn-1500 | validation | 32 | -1.09 | -1.14 | -1.01 | -1.01 | n/a | -20.1 | -1.51 (-1.32) |
| S1/zn-1500 | recent | 14 | +3.52 | +3.46 | +1.12 | +1.11 | 1.68 | +64.8 | +3.04 (+0.98) |
| S1/zn-1500 | pandemic | 15 | -1.00 | -1.06 | -0.87 | -0.87 | n/a | -18.5 | -1.40 (-1.13) |
| S1/zn-1500 | 2018 | 9 | -0.76 | -0.81 | -0.55 | -0.57 | n/a | -13.9 | -1.20 (-0.83) |
| S1/zn-1500 | recent without splice | 8 | +5.34 | +5.29 | +1.52 | +1.41 | 1.39 | +98.3 | +4.86 (+1.32) |
| S2/zf-0835 | development | 41 | +0.31 | +0.27 | +0.35 | +0.36 | 3.90 | +7.9 | -0.03 (-0.04) |
| S2/zf-0835 | validation | 33 | -1.54 | -1.58 | -1.70 | -1.66 | n/a | -38.9 | -1.88 (-1.94) |
| S2/zf-0835 | recent | 14 | +1.37 | +1.33 | +0.48 | +0.50 | 3.43 | +34.6 | +1.00 (+0.37) |
| S2/zf-0835 | pandemic | 16 | -0.59 | -0.63 | -0.79 | -0.79 | n/a | -14.9 | -0.91 (-1.13) |
| S2/zf-0835 | 2018 | 10 | +0.71 | +0.67 | +0.55 | +0.56 | 2.63 | +17.8 | +0.35 (+0.30) |
| S2/zf-0835 | recent without splice | 8 | +3.54 | +3.50 | +1.15 | +1.13 | 1.54 | +89.2 | +3.17 (+1.04) |
| S3/zn-sign | development | 94 | -0.05 | -0.11 | -0.18 | -0.18 | n/a | -0.9 | -0.47 (-0.80) |
| S3/zn-sign | validation | 48 | -0.81 | -0.87 | -1.12 | -1.11 | n/a | -15.0 | -1.23 (-1.56) |
| S3/zn-sign | recent | 24 | +0.51 | +0.46 | +0.23 | +0.23 | 6.73 | +9.4 | +0.03 (+0.02) |
| S3/zn-sign | pandemic | 22 | +0.12 | +0.06 | +0.06 | +0.06 | 21.45 | +2.2 | -0.28 (-0.27) |
| S3/zn-sign | 2018 | 11 | -0.64 | -0.69 | -0.79 | -0.80 | n/a | -11.7 | -1.08 (-1.20) |
| S3/zn-sign | recent without splice | 11 | +5.28 | +5.22 | +1.95 | +1.74 | 1.14 | +97.1 | +4.80 (+1.64) |
| H1, diagnostic rank on 12-36 previous S | development | 56 | +0.13 | +0.08 | +0.12 | +0.12 | 11.01 | +2.5 | -0.29 (-0.43) |

The diagnostic rank matches strict H1 in validation and recent (36 previous S exist there), so only
its development row differs. It does not enter the decision.

Net per event by year (events / net bp):
- H1: 2014 9/+0.38, 2015 4/+0.07, 2016 8/+1.47, 2017 10/-1.22, 2018 9/-0.27 | 2019 6/+0.94,
  2020 7/-2.03, 2021 9/+0.26, 2022 11/-3.96 | 2023 5/+2.65, 2024 9/+0.74.
- S1: 2014 9/+1.22, 2015 3/+1.02, 2016 8/+3.23, 2017 10/+0.93, 2018 9/-0.81 | 2019 6/+1.01,
  2020 7/-2.16, 2021 8/-0.09, 2022 11/-2.44 | 2023 5/+5.45, 2024 9/+2.36.
- S2: 2014 9/+0.26, 2015 4/-0.04, 2016 8/+1.68, 2017 10/-1.10, 2018 10/+0.67 | 2019 6/+1.00,
  2020 7/-1.58, 2021 9/+0.11, 2022 11/-4.37 | 2023 5/+2.54, 2024 9/+0.66.
- S3: 2010 1/+9.87, 2011 12/+2.01, 2012 11/-1.03, 2013 12/-2.03, 2014 11/+1.09, 2015 12/+0.50,
  2016 12/+0.12, 2017 12/-1.67, 2018 11/-0.69 | 2019 12/+1.01, 2020 12/-0.47, 2021 12/+0.15,
  2022 12/-4.15 | 2023 12/-1.28, 2024 12/+2.19.

### Information test

This is the correlation of S with the 08:29:59-to-08:35:00 yield move on release day, with the HC1 t
of the OLS slope. The expected sign is positive.

| root | sample | events | corr | HC1 t |
|---|---|---|---|---|
| ZN | development | 96 | -0.04 | -0.50 |
| ZN | validation | 48 | -0.43 | -3.41 |
| ZN | recent | 24 | +0.07 | +0.37 |
| ZN | pandemic | 22 | -0.60 | -2.54 |
| ZN | 2018 | 12 | -0.08 | -0.35 |
| ZN | recent without splice | 11 | +0.35 | +1.24 |
| ZF | development | 96 | -0.04 | -0.41 |
| ZF | validation | 48 | -0.40 | -3.41 |
| ZF | recent | 24 | +0.06 | +0.34 |
| ZF | pandemic | 22 | -0.59 | -2.72 |
| ZF | 2018 | 12 | -0.06 | -0.23 |
| ZF | recent without splice | 11 | +0.35 | +1.23 |

### Pass rule (batch 38)

1. **Information test: fails.** The development ZN correlation is -0.04 with HC1 t -0.50, so it has
   the wrong sign and is far from t >= 2.0. The validation correlation is -0.43 (t -3.41), also the
   wrong sign. Only recent is positive (+0.07).
2. **H1 net > 0 in all three windows: fails.** Net is +0.02 bp in development, -1.51 in validation
   and +1.42 in recent.
3. **H1 gross >= 3x the round trip in development: fails.** The ratio is 1.4x.

**Verdict of screen B: DTSPAY-1 is rejected at L0 and does not move to L1.**

Reading:
- Withheld-tax growth, measured this way, carries no information about the payroll reaction in
  development (96 releases).
- In 2019-2022 the relation is significantly reversed. Most of that comes from the pandemic period:
  the cut alone has correlation -0.60, and S's standard deviation doubles in validation. Payroll-tax
  deferral and the stimulus-era withholding swings plausibly broke the year-over-year comparison
  (the scout note warns of this). This is a reading, not a tested claim.
- The positive recent numbers rest on 14 H1 trades (8 without the splice) with t near 1. The 2023-02
  splice affects 13 of the 24 recent releases.
- S1 (hold to 15:00) is the best development arm (+1.07 net, t 1.26) but loses in validation.
- No arm has a floored t above 1.3 in development. Every arm loses in validation under desk-v1 and
  under the one-tick stress.
- H1 is underpowered by construction: 40 development trades under the strict rule (ruling 6), not
  the 65 the batch expected. The expected count needed release history before 2009-12. The
  diagnostic rank on the available history gives 56 trades and +0.08 bp net, which does not change
  the verdict.
