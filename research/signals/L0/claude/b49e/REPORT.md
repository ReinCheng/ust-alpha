# L0 batch 49 screen E: REBALTH-1 and FOMCSIGN-1

Independent build E (run id `claude-r0-20261210`) of the two cards in
`research/signals/L0/batch_2026-12-10_b49_advisers.md`, from the card text and the batch 31 common
rules only. Code: `run_b49e.py`; tests: `test_run_b49e.py`. P&L in yield bp per USD 3k DV01 per
leg; costs desk-v1 at USD 3k DV01 per order (`ustalpha.eval.desk_cost`, parameters never shown).

## Data rulings (written before any result was computed)

- **R1** calendar: master sessions are the sessions with a ZN 15:00 New York mark (harness marks.treasury_marks; the CLOCKWF-1 calendar). 'Next session', 'five sessions later' and month-end ranks count master sessions. Data begin 2010-06-08.
- **R2** REBALTH marks: ZN = harness 15:00 mark; R_ZN = mark / previous mark of the held contract - 1 (never two contracts). ES = the same rule on ES 1-minute bars (close of the last bar starting 14:00-14:59 New York on the session date) of the front = previous session's ES volume leader, carried at the roll mark as the harness does. A master session without an ES mark has R_ES = 0 (the next ES return runs from the previous ES mark); a NaN return counts 0.
- **R3** REBALTH state: w = 0.60 on the first session. Each session: update w; on the last session of the month reset w to 0.60 (no trigger); on the second- and third-last sessions no trigger (w keeps drifting); otherwise a trigger fires when |w - 0.60| > delta (strict), the trade sign is sign(w - 0.60) and w resets to 0.60. Each delta has its own state.
- **R4** REBALTH book: three sub-books, each trade USD 3k DV01 per order at its own desk-v1 cost (sub-books are not netted); the book daily P&L is the mean of the sub-books'; per-trade numbers are over sub-book trades.
- **R5** REBALTH S2: the same triggers (ES and ZN weights), only the traded contract is ZB.
- **R6** P&L: leg P&L = side x (exit mark - entry price) x 100 / DV01 of the entry session (harness RISK-1 DV01, price bp per yield bp), yield bp per USD 3k DV01 per leg, marked to market at each 15:00 mark. No trade across a roll: a trade whose held contract changes before its exit mark is skipped and counted. A trade whose exit is after the data end is dropped (seal).
- **R7** costs: desk-v1 round trip per leg at USD 3k DV01 (ustalpha.eval.desk_cost, never printed). Stress: one tick per side plus USD 1.25 per contract per side, converted with the entry DV01; ticks ZT 1/128 point before 2019-01-14 and 1/256 from then (first 1/256 ZT price in the data), ZF 1/128, ZN 1/64, ZB 1/32.
- **R8** daily series: mark-to-market pieces on mark sessions; half the round trip at the first mark at or after entry, half at the exit mark. Trades belong to the window of their entry session; a window's series covers its sessions and its trades' exit sessions; flat = 0.
- **R9** floored daily t = mean / max(iid SE, Newey-West lag 10 SE, lag 21 SE) of the daily net.
- **R10** FOMCSIGN events: scheduled FOMC statements (configs/calendars/fomc_events.csv, scheduled = 1) at statement_et; Chair events: role == Chair, time_usable, not in_blackout, not prerecorded (speech and testimony), t0 = time_et. 08:00 <= t0 < 15:00 New York, on a master session; a duplicate (date, t0) is kept once.
- **R11** release exclusion uses the calendars held: BLS 08:30 (employment, CPI, PPI, import prices, ECI), 10:00 ISM manufacturing, ISM services and Conference Board, Treasury coupon and TIPS auction closes (closing_time_comp, nearly all 13:00), FOMC statements (any) and minutes (14:00). Excluded if a release r has t0 - 10m <= r <= t0 + 25m (the event's own FOMC statement excepted). Weekly claims and other unlisted releases are not held: Chair events near 08:30 and 10:00 are counted in the report.
- **R12** shock prices: price at T = close of the last 1-minute bar (labelled by start) ending at or before T, same session date, starting at or after T - 60m; otherwise missing. T = t0 - 10m and t0 + 20m; no bar starting after t0 + 19m is read by the signal. ES uses the previous session's ES volume leader.
- **R13** pack: the front-year pack is the first four quarterly contracts by forward_position in the STIR strip of the previous strip date (contract identities only), skipping a contract whose last trade date is on or before the event date. GE through 2022-06-06 (the repo's STIR_SWITCH, where SR3 cleared volume overtook GE), SR3 after: 'before SR3 trades' is read as 'before SR3 is the traded front-end contract' (SR3 listed in 2018 but was thin). dR = mean of the four legs' rate changes (100 - price) in bp; all four legs required.
- **R14** classes: pure dovish dR < 0 and dE > 0; pure hawkish dR > 0 and dE < 0; information same nonzero sign; a zero dR or dE is unclassified; only pure shocks trade.
- **R15** size filter: kinds = FOMC statement and Chair (speech and testimony pooled). Threshold = median |dR| of the previous (strictly earlier) up to 20 events of the kind, all classes; at least 8 previous events are required (the data begin in 2010-06: twenty would remove 2010-2012 for FOMC). Traded when |dR| >= threshold.
- **R16** FOMCSIGN trade: entry at t0 + 21m = close of the last bar ending at or before t0 + 21m of the panel front (the contract of that session's 15:00 mark); dovish +1 ZF; hawkish -1 ZT +1 ZN (USD 3k DV01 each, DV01-neutral); exit at the 15:00 mark of the fifth (S1 tenth) master session after the event session; an entry after 15:00 is first marked at the next session. Overlapping trades are all held.
- **R17** admission (batch 16): development and validation net per trade > 0, development floored t >= 1, daily mean without the five best days > 0 in both, top calendar-year share <= 40% (development) and <= 60% (validation), correlation with the EOM-1 proxy (long ZN into the last three sessions of each month) < 0.3 on pooled development + validation; plus recent net > 0 (batch 31).
- **R18** card pass = L0 gates on development (floored t >= 2, 2 of 3 sub-periods positive, gross >= 3x round trip, validation MDE <= development mean, at least 100 trades) and admission and CLOCKWF-1 daily correlation < 0.3 (2019-2024, frozen machine full book, test years 2019-2024). Holm within each card across its arms per window (two-sided normal p of the floored t); a secondary never passes the card on its own.
- **R19** seal: every reader is cut at 2024-12-31 (the GSW curve too, before any DV01) and the latest date loaded is recorded; --post-pass-read loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only.

## Results (computed after the rulings above)

Code sha256 `21f6e41bc4a51c4c...`; latest date loaded 2024-12-31. Per-trade means in yield bp per USD 3k DV01 per leg (FOMCSIGN-1 hawkish trades have two legs and two round trips). "net, stress" = gross less one tick plus USD 1.25 per contract per side. Holm p: two-sided, within the card across its arms, per window.

| card / arm | window | trades | gross bp | net bp | floored t | gross / RT | net, stress | Holm p |
|---|---|---|---|---|---|---|---|---|
| REBALTH-1 H1 | development | 60 | +1.19 | +1.14 | +0.98 | +22.0 | +0.76 | +0.830 |
| REBALTH-1 H1 | validation | 38 | +4.82 | +4.76 | +1.95 | +88.7 | +4.40 | +0.153 |
| REBALTH-1 H1 | recent | 5 | +3.25 | +3.20 | +0.97 | +59.8 | +2.72 | +0.744 |
| REBALTH-1 S1 | development | 60 | +1.86 | +1.80 | +0.84 | +34.2 | +1.42 | +0.830 |
| REBALTH-1 S1 | validation | 38 | +6.54 | +6.48 | +1.62 | +120.3 | +6.12 | +0.153 |
| REBALTH-1 S1 | recent | 5 | +8.14 | +8.08 | +0.99 | +149.8 | +7.61 | +0.744 |
| REBALTH-1 S2 | development | 60 | +1.25 | +1.22 | +1.09 | +42.4 | +0.88 | +0.830 |
| REBALTH-1 S2 | validation | 38 | +4.45 | +4.42 | +1.91 | +151.0 | +4.15 | +0.153 |
| REBALTH-1 S2 | recent | 5 | +3.77 | +3.74 | +1.16 | +127.9 | +3.29 | +0.744 |
| FOMCSIGN-1 H1 | development | 39 | +1.63 | +1.57 | +1.06 | +25.4 | +0.80 | +0.577 |
| FOMCSIGN-1 H1 | validation | 18 | +2.29 | +2.23 | +0.71 | +38.6 | +1.67 | +0.958 |
| FOMCSIGN-1 H1 | recent | 14 | -2.19 | -2.26 | -0.39 | -33.7 | -2.96 | +1.000 |
| FOMCSIGN-1 S1 | development | 37 | +3.65 | +3.58 | +1.70 | +55.6 | +2.79 | +0.340 |
| FOMCSIGN-1 S1 | validation | 18 | +6.95 | +6.89 | +1.46 | +117.1 | +6.33 | +0.577 |
| FOMCSIGN-1 S1 | recent | 13 | +2.83 | +2.77 | +0.37 | +45.0 | +2.09 | +1.000 |
| FOMCSIGN-1 S2 | development | 23 | +0.47 | +0.40 | +0.19 | +7.1 | -0.40 | +0.851 |
| FOMCSIGN-1 S2 | validation | 12 | -1.16 | -1.23 | -0.35 | -17.9 | -1.84 | +0.958 |
| FOMCSIGN-1 S2 | recent | 6 | -3.18 | -3.25 | -0.50 | -49.0 | -3.95 | +1.000 |
| FOMCSIGN-1 S3 | development | 16 | +3.31 | +3.25 | +1.72 | +53.6 | +2.52 | +0.340 |
| FOMCSIGN-1 S3 | validation | 6 | +9.19 | +9.14 | +1.42 | +191.1 | +8.70 | +0.577 |
| FOMCSIGN-1 S3 | recent | 8 | -1.45 | -1.51 | -0.17 | -22.3 | -2.22 | +1.000 |

### Gates

| card / arm | dev sub-periods (2010-12 / 2013-15 / 2016-18 net) | L0 gates failed | batch 16 checks failed | recent net > 0 | corr EOM-1 proxy (dev+val) | corr CLOCKWF-1 2019-2024 | all gates |
|---|---|---|---|---|---|---|---|
| REBALTH-1 H1 | +1.52 / +3.59 / -0.47 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | dev_t_ge_1, dev_ex_best5_gt_0, dev_year_share_le_40 | True | -0.015 | +0.102 | False |
| REBALTH-1 S1 | +3.08 / +4.12 / -0.75 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | dev_t_ge_1, dev_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.025 | +0.080 | False |
| REBALTH-1 S2 | +1.36 / +4.12 / -0.33 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | dev_ex_best5_gt_0, dev_year_share_le_40 | True | -0.018 | +0.094 | False |
| FOMCSIGN-1 H1 | +0.98 / +1.04 / +2.98 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | val_ex_best5_gt_0, dev_year_share_le_40 | False | +0.102 | +0.042 | False |
| FOMCSIGN-1 S1 | +2.49 / +4.26 / +4.08 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | val_year_share_le_60 | True | +0.181 | +0.059 | False |
| FOMCSIGN-1 S2 | -3.98 / +1.86 / +2.91 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | False | +0.089 | +0.041 | False |
| FOMCSIGN-1 S3 | +5.95 / -0.43 / +3.12 | t_ge_2, val_mde_le_dev_mean, trades_ge_100 | val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | False | +0.052 | +0.023 | False |

Validation MDE per trade (2.0 x dev sd / sqrt(4 x dev trades per year)) against the development mean net: REBALTH-1 H1 2.61 vs +1.14; REBALTH-1 S1 4.13 vs +1.80; REBALTH-1 S2 2.43 vs +1.22; FOMCSIGN-1 H1 3.88 vs +1.57; FOMCSIGN-1 S1 4.91 vs +3.58; FOMCSIGN-1 S2 5.68 vs +0.40; FOMCSIGN-1 S3 4.69 vs +3.25.

### FOMCSIGN-1 events by kind and class

| window | kind | events | pure dovish | pure hawkish | information | unclassified (zero move) | size warm-up | pure and passing size |
|---|---|---|---|---|---|---|---|---|
| development | FOMC statement | 69 | 25 | 18 | 25 | 1 | 8 | 23 |
| development | Chair speech/testimony | 91 | 23 | 22 | 37 | 9 | 8 | 21 |
| validation | FOMC statement | 31 | 11 | 7 | 8 | 5 | 0 | 12 |
| validation | Chair speech/testimony | 31 | 12 | 7 | 10 | 2 | 0 | 9 |
| recent | FOMC statement | 16 | 6 | 4 | 6 | 0 | 0 | 6 |
| recent | Chair speech/testimony | 13 | 6 | 5 | 0 | 2 | 0 | 10 |

Filters (2010-06..2024): fomc_scheduled 119, fomc_not_session 3, chair_rows 251, chair_flag_excluded 31, chair_not_session 19, chair_outside_hours 50, chair_release_excluded 15, chair_duplicate 1, chair_kept_near_0830_or_1000 53, events_without_shock 0. Trades lost to the one-contract rule (R6): H1 10, S1 12, S2 0, S3 10 (all Chair events, mostly Jackson Hole in late August next to the September roll, plus three late-February/May/November speeches); REBALTH-1 lost none. Triggers (three sub-books, 2010-06..2024): 103.

### Sensitivity (not an arm, not in Holm): FOMCSIGN-1 rolled through instead of skipped

R6 was written before results; after the run showed that it drops 10 of 40 traded Chair events, the same trades were re-run carrying the leg into the next contract at the roll session's 15:00 mark (the harness rule) with one more round trip per roll. Logged in trials.jsonl as arms `H1roll` ... `S3roll` with a sensitivity note.

| card / arm | window | trades | gross bp | net bp | floored t | gross / RT | net, stress | Holm p |
|---|---|---|---|---|---|---|---|---|
| FOMCSIGN-1 H1roll | development | 44 | +2.09 | +2.02 | +1.42 | +29.6 | +1.18 | n/a |
| FOMCSIGN-1 H1roll | validation | 21 | +1.71 | +1.64 | +0.59 | +25.5 | +1.01 | n/a |
| FOMCSIGN-1 H1roll | recent | 16 | -2.77 | -2.84 | -0.56 | -37.9 | -3.63 | n/a |
| FOMCSIGN-1 S1roll | development | 44 | +3.31 | +3.24 | +1.53 | +45.7 | +2.38 | n/a |
| FOMCSIGN-1 S1roll | validation | 21 | +5.35 | +5.29 | +1.26 | +79.9 | +4.66 | n/a |
| FOMCSIGN-1 S1roll | recent | 15 | +3.42 | +3.34 | +0.50 | +47.5 | +2.57 | n/a |
| FOMCSIGN-1 S2roll | development | 23 | +0.47 | +0.40 | +0.19 | +7.1 | -0.40 | n/a |
| FOMCSIGN-1 S2roll | validation | 12 | -1.16 | -1.23 | -0.35 | -17.9 | -1.84 | n/a |
| FOMCSIGN-1 S2roll | recent | 6 | -3.18 | -3.25 | -0.50 | -49.0 | -3.95 | n/a |
| FOMCSIGN-1 S3roll | development | 21 | +3.87 | +3.79 | +2.07 | +51.1 | +2.91 | n/a |
| FOMCSIGN-1 S3roll | validation | 9 | +5.53 | +5.46 | +1.19 | +79.3 | +4.81 | n/a |
| FOMCSIGN-1 S3roll | recent | 10 | -2.52 | -2.60 | -0.37 | -32.4 | -3.44 | n/a |

### Verdict of screen E

**Both cards fail at L0** (H1 decides; no secondary is significant after Holm in any window).

- **REBALTH-1 H1:** 60 development sub-book trades (103 triggers over 2010-2024 across the three
  thresholds), +1.14 bp net per trade, floored t 0.98; the sign is right in 2010-12 and 2013-15 but
  negative in 2016-18, and 45% of development net comes from one year (2015). Validation is the
  strongest window (+4.76 bp, t 1.95, 20 of 38 trades in 2020) and recent is positive on 5 trades.
  It fails the t gate, the 100-trade floor, the validation MDE and three admission checks. Gross is
  far above the round trip (a one-session ZN hold), so cost is not the problem; the sample is.
  Long trades (equities outperformed) earned +2.79 bp in development, short +0.18.
- **FOMCSIGN-1 H1:** 39 development trades (23 FOMC, 16 Chair), +1.57 bp net, floored t 1.06, all
  three sub-periods positive; validation +2.23 bp (t 0.71), recent -2.26 bp (14 trades). It fails
  t, the trade floor, the MDE, recent net > 0 and two admission checks. Dovish trades (long ZF)
  carry it (+4.24 bp development), the hawkish flattener loses (-1.24). The FOMC-only arm (S2) is
  about zero in development and negative after; the Chair-only arm (S3) and the ten-session hold
  (S1) are the better arms (development t 1.7) but are secondaries on 16-37 trades.
- Correlations with the CLOCKWF-1 2019-2024 book are low (0.02-0.10) and with the EOM-1 proxy
  below 0.2, so neither card would duplicate an existing sleeve; that does not rescue the t.
- The roll-through sensitivity does not change any verdict (H1 development t 1.42, recent still
  negative).

CLOCKWF-1 reference: the frozen machine (sha256 checked) rebuilt with test years 2019-2024 gives a
2019-2024 full-book Sharpe of 1.05 (the frozen 2013-2024 run reports 1.04; the small gap is the
positions that 2018's selection carries into early January 2019, absent when 2019 is the first test
year).
