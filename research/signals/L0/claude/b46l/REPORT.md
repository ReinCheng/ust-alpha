# L0 batch 46, screen L (Claude, run `claude-r1-20261209`): OPCOVER-1, RESDRAIN-1, DLEV-1

Binding: `research/signals/L0/batch_2026-12-09_b46_data.md`, the "Common rules" of
`batch_2026-12-08_b31_clocks.md`, and cards 1, 4 and 5 of
`research/ideas/round46_2026-12-09/SCOUT_DATA.md`. Built from those texts alone; screen K's folder
was not read. Code: `run_b46l.py` (tests `test_run_b46l.py`); outputs `results.json`,
`trials.jsonl`. Aggregates only: no price level and no cost parameter appear here.

This section (rulings and public-time assumptions) was written before any return was computed.

## Data rulings and public-time assumptions

### Common
- **R1 Seal.** Nothing dated 2025-01-01 or later enters a computation. CSV rows are dropped while
  parsed; year partitions after 2024 (OFR repo, NY Fed rates) are never opened and rows are
  filtered on date at read; FR 2004 is read with a parquet filter on the as-of date; futures marks
  and the STIR strip are read through the library with end 2024-12-31. The run records the latest
  date of every input and stops if any is 2025-01-01 or later; a test checks the written record.
- **R2 Clock and P&L.** Master calendar = sessions with a ZN 15:00 mark (library
  `treasury_marks`: close of the last one-minute bar starting 14:00-14:59 New York, front contract).
  P&L in yield bp per USD 3k DV01 (library GSW DV01); ZQ and SR3 in rate bp per USD 3k DV01 of the
  contract (rate = 100 - price). No return spans two contracts. "No trade across a roll" is read as
  the library's roll: a held Treasury leg is carried into the next contract at the 15:00 mark of the
  old contract's last session and pays one exit and one entry order there. STIR legs hold one fixed
  contract from entry to exit (no roll inside a hold).
- **R3 Costs.** Treasury legs desk-v1 per order at USD 3k DV01 (`ustalpha.eval.desk_cost`); ZQ and
  SR3 tick-v1 per order side (`marks.stir_outright_order_cost_bp`, the contract's own tick on the
  order date). Stress = one tick per side plus USD 1.25 per contract per side on every order
  (Treasury tick converted with the root's GSW DV01; for STIR one full tick a side, stricter than
  tick-1.5). Orders of overlapping trades are never netted.
- **R4 Windows.** A trade belongs to the window of its entry session; one whose exit is after the
  window's last session is dropped from that window and counted, so no P&L crosses a window edge.
  Daily series = all sessions of the window, zero when flat.
- **R5 Statistics and gates.** Floored daily t = mean daily net / max(iid SE, NW SE lag 10, NW SE
  lag 21). L0 (development): floored t >= 2; mean daily net > 0 in >= 2 of 3 sub-periods (a
  sub-period without trades is not positive); mean gross per trade >= 3x the mean round trip (two
  orders per leg at entry units); validation MDE per trade (2 x sd of development net per trade /
  sqrt(development trades per year x validation years)) <= development net per trade; >= 100
  development trades (fewer = underpowered, no pass). Batch-16 admission on development and
  validation daily net (the `screen.verdict` checks; EOM-1 correlation = max of the MTM proxy and
  the exit-booked ledger stream). Recent net > 0 gates only where recent has power (>= 30 recent
  trades; OPCOVER-1 recent has none, as the batch file states). Holm within each card over every
  arm run, one-sided p from the development floored t.
- **R6 CLOCKWF-1.** Frozen `b42_recon/clockwf1_frozen.py` (sha256 checked), test years 2019-2024,
  primary training lag, full book. This run has no 2018 test year, so 2018 entries that would spill
  into 2019 are absent (as in screen J of batch 45). Pearson correlation of its daily net with each
  arm's validation + recent daily net on common sessions.

### OPCOVER-1
- **O1** `ops/fed_tsy_ops.csv`, "Outright Coupon Purchase" (H1, S1, S2) and "Outright Coupon Sale"
  (S3), every size (the card sets no size floor). c = log(submitted / accepted).
- **O2 Target.** Deliverable window in years of remaining maturity, measured from the first day of
  the delivery month of the front contract (ZN symbol of the last marked session on or before the
  operation date): ZT 1y9m-2y, ZF 4y2m-5y3m, ZN 6y6m-10y, TN 9y5m-10y (from 2016-01-11), ZB 15-25y,
  UB 25-30y (current CBOT rules for every year; ZB's pre-2011 open upper bound is not modelled). The
  announced range is converted to years from the same date. Largest overlap in years wins; ties go
  to the narrower window (so TN can win only when the range lies inside 9y5m-10y). No overlap: the
  nearest window (ties: shorter root).
- **O3 Pair.** Of the target's neighbours in the order ZT, ZF, ZN, [TN], ZB, UB, the one with the
  least overlap; ties: the side away from the range (shorter if the range midpoint is at or above
  the target window's midpoint). An end root has one neighbour.
- **O4** Same day, same target: submitted and accepted summed, latest close, union range for the pair.
- **O5** z against the previous (strictly earlier dates) <= 20 events of the same target, sd ddof 1,
  at least 10. Sales keep their own history.
- **O6 Public time.** Results are taken as public by the close time (the NY Fed posts them shortly
  after; the card asks for a 60-minute wait). Entry at the 15:00 mark of the operation date if close
  + 60 minutes <= 15:00 New York (close <= 14:00), else the next session's mark. Exit at the 15:00
  mark of D+2 (S1: D+5), D = operation date in master sessions. Both legs must be marked at entry
  and exit.
- **O7** No stacking per unordered root pair (a new entry at an old trade's exit mark is allowed).
  S2: every event with weight clip(z/2, -1, 1). S3: sign reversed. S4 (TIPS) and S5 (agency MBS)
  are information-only proxies whose leg mapping the card leaves open: not run. S6 excluded by the
  card (OPS-1 holdout footprint; no buyback row is read).

### RESDRAIN-1
- **D1 TGA** (USD bn): DTS "Federal Reserve Account" close balance to 2021-09-30, "Treasury General
  Account (TGA)" close balance 2021-10-01..2022-04-15, then the "TGA Closing Balance" row, whose
  value is stored in `open_today_bal` (its `close_today_bal` is empty). Tax-and-loan, SFP and
  cash-investment rows are not the TGA. Wednesday value = last record on or before the Wednesday.
- **D2 ON RRP** (USD bn): FRED RRPONTSYD, last value on or before the Wednesday within 7 days;
  undefined before 2013-09-23, so D starts 2013-10 and z (>= 52 prior D) in 2014-10.
- **D3** D = X(Wed) - X(Wed - 4 weeks), X = TGA + ON RRP; z against the previous 104 weekly D
  (current D not in its own baseline), at least 52.
- **D4 Public time.** Wednesday TGA close published in the DTS at 16:00 New York on the next
  business day (weekday, not a US federal holiday; the card's "confirm" is not verified here, no
  network); ON RRP results the same day about 13:15. Decision = that DTS time; entry = the first
  master session whose 15:00 mark is after it (Friday normally), at that session's ZQ settlement.
- **D5** ZQ contract of the month after the entry month (m+1), fixed at entry; z >= 1 short, z <= -1
  long, one unit; exit at the 10th master session after entry; no stacking.
- **D6** S1: SR3 quarterly with forward_position 1 at entry (strip from 2018-05). S2: H1 only when the
  latest OFR tri-party overnight/open rate (preliminary, available_at <= decision) is >= 5 bp above
  the target-range floor of the same date (NY Fed EFFR rows). S3: H1 without signal weeks (the 7
  days ending on the observation Wednesday) holding the 15th of Mar/Jun/Sep/Dec or a quarter end.
- **D7** Development 2014-01-01..2020-12-31 (batch table), validation 2021-2022, recent 2023-2024;
  sub-periods 2014-16, 2017-18, 2019-20.

### DLEV-1
- **L1 Series (definitions do not match).** H1 uses the card's series: PDFSOUSTOC + PDFSOUSTT to
  2013-03-27 and PDSOOS-UTSETTOT from 2013-04-03. Before 2013 that pair is all Treasury securities
  out (repo plus lending, about USD 3 trn); after 2013 PDSOOS is securities lent only (about USD 0.1
  trn; Treasury repo is PDSORA). Growth never crosses a series break (SBP2013, SBN2013, SBN2015,
  SBN2022, SBN2024), so the level mismatch does not enter g, but the concept changes in 2013.
- **L2** g = log(X(t) / X(t - 13 weeks)), as-of dates exactly 91 days apart, same break segment; z
  against the previous 104 weekly g, at least 52 (the baseline may span breaks).
- **L3 Public time.** `available_at` on file (Thursday 16:15 New York of the following week; Friday
  when Thursday is a holiday). Entry = first master session whose 15:00 mark is after it.
- **L4 Tranches.** Each week with a z opens one tranche of -clip(z, -1, 1)/4 units of ZN (S3: ZB),
  exit at the first master session on or after entry + 28 days; each tranche is one trade.
- **L5** S1 borrowed: PDFSIUSTOC + PDFSIUSTT, then PDSIOSB-UTSETTOT. S2 net = lent - borrowed, which
  changes sign, so g = (N(t) - N(t - 13w)) / (lent + borrowed)(t - 13w).
- **L6 Suppressed values (found while checking coverage, before any return was read).**
  PDSOOS-UTSETTOT is suppressed (flag `*`, no value) in 54% of weeks after 2013-04 (runs of 1-25
  weeks). H1, S1-S3 leave suppressed weeks missing, so after 2013 a week has a g only when both it
  and the week 13 weeks earlier were published; the z baseline then rarely has 52 values, and H1
  has no validation or recent trade. Diagnostic X1 (reported, outside Holm, never decides) carries
  the last published level of the same segment forward up to 4 weeks (causal).
- **Engine fix before results were read.** A first dry run piled every pre-2010 DLEV decision onto
  the first session of the calendar; decisions older than the first mark now have no entry.

## Results

Cells: trades, gross / net bp per trade, floored daily t. Development windows: OPCOVER-1 and
DLEV-1 2010-06-07..2018-12-31, RESDRAIN-1 2014-2020 (first signal 2014-10); validation
2019-2022 (RESDRAIN-1 2021-2022); recent 2023-2024. Yield bp per USD 3k DV01 (STIR: rate bp).

| arm | development | validation | recent |
|---|---|---|---|
| OPCOVER-1/H1/b46l | 375, -0.01 / -0.10 (-0.85) | 206, +0.01 / -0.07 (-0.40) | 15, -1.21 / -1.29 (-1.73) |
| OPCOVER-1/S1/b46l | 283, +0.02 / -0.07 (-0.28) | 156, +0.31 / +0.23 (+0.75) | 14, -0.77 / -0.85 (-0.84) |
| OPCOVER-1/S2/b46l | 606, -0.01 / -0.05 (-0.90) | 411, +0.03 / -0.00 (-0.03) | 15, -1.26 / -1.34 (-1.83) |
| OPCOVER-1/S3/b46l | 35, +0.47 / +0.39 (+0.63) | 0 trades | 3, +0.04 / -0.04 (-0.02) |
| RESDRAIN-1/H1/b46l | 63, -0.33 / -0.82 (-3.30) | 20, +0.05 / -0.43 (-0.50) | 14, +1.39 / +0.89 (+1.06) |
| RESDRAIN-1/S1/b46l | 26, +0.48 / -0.02 (-0.02) | 20, +0.82 / +0.31 (+0.19) | 14, +3.82 / +3.36 (+1.07) |
| RESDRAIN-1/S2/b46l | 55, -0.24 / -0.73 (-3.13) | 12, -0.58 / -1.07 (-0.78) | 8, +1.44 / +0.92 (+0.87) |
| RESDRAIN-1/S3/b46l | 56, -0.46 / -0.94 (-3.15) | 19, +0.05 / -0.43 (-0.47) | 14, +1.25 / +0.74 (+0.91) |
| DLEV-1/H1/b46l | 184, -0.04 / -0.06 (-0.11) | 0 trades | 0 trades |
| DLEV-1/X1/b46l | 382, -0.12 / -0.13 (-0.37) | 130, +0.37 / +0.36 (+0.64) | 2, +5.86 / +5.85 (+0.71) |
| DLEV-1/S1/b46l | 417, -0.11 / -0.12 (-0.35) | 192, -0.81 / -0.83 (-1.35) | 87, -0.08 / -0.09 (-0.07) |
| DLEV-1/S2/b46l | 184, +0.31 / +0.30 (+0.61) | 0 trades | 0 trades |
| DLEV-1/S3/b46l | 184, +0.13 / +0.12 (+0.26) | 0 trades | 0 trades |

| arm | gross / RT (dev) | sub-period signs (dev) | stress net dev / val | L0 | batch-16 admission | recent net > 0 | Holm p | corr CLOCKWF-1 2019-24 | corr EOM-1 |
|---|---|---|---|---|---|---|---|---|---|
| OPCOVER-1/H1/b46l | -0.17 | -(169) -(203) -(3) | -0.76 / -0.64 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net) | no | no power | 1.00 | +0.052 | -0.008 |
| OPCOVER-1/S1/b46l | +0.23 | +(132) -(148) -(3) | -0.78 / -0.37 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net) | no | no power | 1.00 | +0.067 | -0.013 |
| OPCOVER-1/S2/b46l | -0.15 | -(287) -(315) +(4) | -0.36 / -0.24 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net) | no | no power | 1.00 | +0.049 | +0.004 |
| OPCOVER-1/S3/b46l | +6.19 | +(34) -(0) -(1) | -0.36 / n/a | fail (floored_t_ge_2, subperiods_2_of_3_positive, validation_mde_le_dev_net, dev_trades_ge_100) | no | no power | 1.00 | -0.010 | +0.038 |
| RESDRAIN-1/H1/b46l | -0.59 | -(26) -(11) -(26) | -1.25 / -0.86 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net, dev_trades_ge_100) | no | no power | 1.00 | +0.042 | +0.054 |
| RESDRAIN-1/S1/b46l | +0.92 | -(0) -(0) -(26) | -0.42 / -0.10 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net, dev_trades_ge_100) | no | no power | 1.00 | +0.003 | +0.090 |
| RESDRAIN-1/S2/b46l | -0.42 | -(25) -(7) -(23) | -1.16 / -1.50 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net, dev_trades_ge_100) | no | no power | 1.00 | +0.005 | +0.008 |
| RESDRAIN-1/S3/b46l | -0.81 | -(23) -(9) -(24) | -1.37 / -0.85 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net, dev_trades_ge_100) | no | no power | 1.00 | +0.041 | +0.052 |
| DLEV-1/H1/b46l | -5.67 | +(134) -(50) -(0) | -0.12 / n/a | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net) | no | no power | 1.00 | n/a (no trades) | +0.010 |
| DLEV-1/X1/b46l | -13.41 | +(134) -(124) -(124) | -0.21 / +0.28 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net) | no | no power | outside | -0.066 | +0.002 |
| DLEV-1/S1/b46l | -12.27 | -(134) +(130) -(153) | -0.20 / -0.90 | fail (floored_t_ge_2, subperiods_2_of_3_positive, gross_ge_3x_round_trip, validation_mde_le_dev_net) | no | no | 1.00 | -0.030 | +0.026 |
| DLEV-1/S2/b46l | +38.97 | +(134) +(50) -(0) | +0.23 / n/a | fail (floored_t_ge_2, validation_mde_le_dev_net) | no | no power | 1.00 | n/a (no trades) | +0.007 |
| DLEV-1/S3/b46l | +30.28 | +(134) -(50) -(0) | +0.06 / n/a | fail (floored_t_ge_2, subperiods_2_of_3_positive, validation_mde_le_dev_net) | no | no power | 1.00 | n/a (no trades) | +0.027 |

CLOCKWF-1 reference book (frozen machine, test years 2019-2024): {'sharpe_2019_2024': 1.0549, 'sessions': 1498}

Data audit: {"weeks_with_z_2014_2020": 324, "z_ge_1_2014_2020": 57, "z_le_-1_2014_2020": 49, "first_z_week": "2014-10-22", "z_ge_1_by_year": {"2014": 1, "2015": 12, "2016": 10, "2017": 4, "2018": 2, "2019": 10, "2020": 18, "2021": 8, "2022": 10, "2024": 9}} {"purchase_events": 1200, "purchase_operations": 1255, "sale_events": 87, "purchase_events_with_z": 1150, "purchase_z_ge_0.67": 329, "purchase_z_le_-0.67": 327, "entry_next_session": 15}

Notes on the tables:
- Gross / RT for DLEV-1 is the mean tranche gross over the mean round trip of a quarter-unit tranche;
  the round trip is tiny, so the ratio is large in magnitude and carries its sign from gross.
- "No power" for recent: fewer than 30 recent trades (R5); OPCOVER-1 recent (15 operations) never
  had power, as the batch file says. DLEV-1 S1 is the only arm with power in recent, and it loses.
- CLOCKWF-1 here reaches Sharpe 1.05 for 2019-2024 (1.04 in the frozen 2013-2024 run: this run has
  no 2018 test year, so 2018 entries that spill into 2019 are missing). The frozen machine reads its
  own calendars and the OPS-1 buyback rows (as an exclusion footprint) up to 2024-12-31; this screen
  never reads a buyback row for a signal.
- OPCOVER-1 targets (purchase events 2010-2024): UB 302, ZN 288, ZB 245, ZF 235, ZT 130. RESDRAIN-1
  counts match the scout (z >= 1: 57 weeks vs 58; z <= -1: 49 vs 49 in 2014-2020).

## Verdict (screen L)

**All three cards fail L0 and batch-16 admission; no book candidate.**
- **OPCOVER-1:** offer-to-cover adds nothing after the results are out. H1 gross is about zero in
  development (-0.01 bp a pair, 375 trades) and validation (+0.01, 206 trades); net -0.10 / -0.07
  bp, floored t -0.85 / -0.40; recent (15 operations, no power) -1.29. Gross is below the round trip.
  No secondary passes: the best, S1 (hold to D+5), is negative in development and +0.23 bp in
  validation (t 0.75). The Holm p of every arm is 1.0.
- **RESDRAIN-1:** shorting ZQ m+1 after a large reserve drain loses in development (63 trades, gross
  -0.33, net -0.82 bp, floored t -3.30) and validation (net -0.43, t -0.50). Recent (14 trades, no
  power) is +0.89 bp. S3 (clock weeks removed) and S2 (scarce repo) are no better; S1 (SR3, from
  2018-05) is zero net.
- **DLEV-1:** the card's post-2013 series (securities lent) is suppressed in 54% of weeks, so H1
  trades only through 2014 (184 tranches, net -0.06 bp, t -0.11), with no validation or recent trade.
  The pre- and post-2013 series also measure different things (ruling L1). Borrowed (S1, the only arm
  with data in every window) loses in all three (validation -0.83 bp a tranche, t -1.35). The
  carried-forward diagnostic X1 is negative in development.
- Every arm's daily correlation with CLOCKWF-1 (2019-2024) is between -0.07 and +0.07, and with
  EOM-1 below 0.1. That is low, as intended, but no arm earns anything to add.
