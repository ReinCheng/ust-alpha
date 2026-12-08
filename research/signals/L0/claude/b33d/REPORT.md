# L0 batch 33 cash cards (TWINAUC-1, REOPENPRE-1, OTRPRE-1): screen D (Claude)

Run id `claude-r1-20261208`, cost `desk-v1` (USD 3k DV01 per order; no cost parameter is printed).
Code `run_b33d.py` (sha256 in `results.json` and in every `trials.jsonl` row); tests
`test_run_b33d.py` (17 known-answer tests). Second independent implementation, written from the
card text and the batch files alone, blind to screen C (`claude/b33c`). Aggregates only; no prices.
Windows: development 2018-01-02..2020-12-31, validation 2021-2022, recent 2023-2024, each read on its
own; latest price, rate and SOMA-lending date loaded 2024-12-31 (a test asserts nothing from 2025).

## Verdict

**No card passes L0 and none is a book candidate.**

- **TWINAUC-1 rejected.** The old same-maturity twin does not cheapen at the auction and recover after
  issue: H1 nets -0.05 bp per event in development (t -0.37), +0.09 in validation and -0.37 in recent
  (t -2.63). Gross is about zero (0.1x the round trip). The pre-auction short (S1) and the clean
  twin-versus-new-issue pair (S2) lose in development and validation too.
- **REOPENPRE-1 rejected (not testable as written, and flat where testable).** The literal strict
  bracket leaves 3 development events out of 59: a 30-year reopening has no longer bond to bracket
  it, and the old high-coupon 30-year bonds next to the 10-year notes have shorter durations, so
  the maturity bracket fails. The duration bracket (A2, 16 events) and the 20-year twin hedge (S2)
  are both flat (net -0.04 to +0.01 bp in development). There is no reopened-CUSIP concession.
- **OTRPRE-1 rejected at L0, but it is the strongest cash-lane lead so far.** Shorting the outgoing
  on-the-run against its bracket from the new issue's announcement to the day before issue earns
  +0.53 / +0.42 / +0.50 bp per event (development / validation / recent). Every year from 2018 to
  2024 is positive, gross is 8-10x the round trip, and the one-session delay keeps it. It fails on
  three counts: 46 development events (under 100, so underpowered); floored daily t 1.83 (gate 2.0;
  the date-clustered event t is 3.65); and year shares (2019 is 47% of development net against the
  40% book cap, 2022 is 74% of validation). The twin-hedged secondary S1 (no curve, no fit) agrees:
  +0.51 / +0.46 / +0.39 bp, floored t 2.17 / 1.72 / 1.37. It passes the floored-t gate but misses
  the power gate (2.45) and is underpowered at 52 events. Nearly all of the gain comes after the
  auction: S2, which exits the day before the auction, is +0.20 in development and zero after 2020.
  **Main caveat: special repo.** The SOMA fee takes only 0.02-0.20 bp an event. The break-even
  special spread on the short on-the-run is about 45 / 35 / 41 bp a year for H1 and 56 / 54 / 46 for
  S1. If the outgoing on-the-run trades more special than that between announcement and issue, the
  edge is a repo transfer, not a premium decay. We hold no CUSIP-level repo data that could settle this.

## Summary table

Each cell: events (entry dates), net bp per event (fee version), (t clustered by date / batch-18b
floored daily t). Decision rows are the registered H1s.

| card | variant | development | validation | recent |
|---|---|---|---|---|
| TWINAUC-1 | H1 (decides) `TWINAUC-1/H1/a_to_i5` | 53, -0.05 (-0.37 / -0.16) | 34, +0.09 (+0.43 / +0.30) | 15, -0.37 (-2.63 / -0.67) |
| TWINAUC-1 | S1 `TWINAUC-1/S1/d_to_a1` | 40, -0.13 (-1.17 / -1.00) | 27, -0.13 (-1.05 / -1.02) | 15, +0.08 (+0.52 / +0.36) |
| TWINAUC-1 | S2 `TWINAUC-1/S2/pair_i_to_i10` | 58, -0.21 (-1.08 / -0.88) | 36, -0.17 (-1.11 / -0.67) | 31, +0.20 (+1.29 / +0.61) |
| REOPENPRE-1 | H1 (decides) `REOPENPRE-1/H1/d_to_a1` | 3, -0.36 (-0.75 / -0.77) | 2, -0.24 (-1.23 / -1.00) | 4, +0.07 (+0.62 / +0.30) |
| REOPENPRE-1 | S1 `REOPENPRE-1/S1/sized` | 3, -0.70 (-0.78 / -0.80) | 2, -0.26 (-1.14 / -0.97) | 4, +0.07 (+0.46 / +0.27) |
| REOPENPRE-1 | S2 `REOPENPRE-1/S2/twin20` | 5, -0.04 (-0.41 / -0.34) | 15, +0.00 (+0.09 / +0.04) | 15, -0.03 (-0.38 / -0.28) |
| OTRPRE-1 | H1 (decides) `OTRPRE-1/H1/d_to_i1` | 46, +0.53 (+3.65 / +1.83) | 24, +0.42 (+1.48 / +1.07) | 23, +0.50 (+2.43 / +1.42) |
| OTRPRE-1 | S1 `OTRPRE-1/S1/twin` | 52, +0.51 (+2.36 / +2.17) | 39, +0.46 (+2.66 / +1.72) | 39, +0.39 (+2.91 / +1.37) |
| OTRPRE-1 | S2 `OTRPRE-1/S2/d_to_a1` | 46, +0.20 (+1.86 / +1.62) | 25, -0.05 (-0.25 / -0.26) | 23, -0.01 (-0.05 / -0.04) |

A2 duration-bracket sensitivity (written after the first pass; results-informed; never decides):

| variant | development | validation | recent |
|---|---|---|---|
| `TWINAUC-1/H1/a_to_i5/dur` | 68, +0.15 (+1.23 / +0.53) | 44, -0.13 (-0.82 / -0.38) | 50, -0.15 (-1.09 / -0.40) |
| `TWINAUC-1/S1/d_to_a1/dur` | 47, -0.32 (-3.27 / -2.32) | 34, -0.06 (-0.56 / -0.46) | 37, -0.10 (-0.93 / -0.68) |
| `REOPENPRE-1/H1/d_to_a1/dur` | 16, +0.01 (+0.07 / +0.04) | 12, -0.07 (-0.99 / -0.58) | 9, -0.02 (-0.22 / -0.18) |
| `REOPENPRE-1/S1/sized/dur` | 16, -0.01 (-0.07 / -0.04) | 12, -0.06 (-0.65 / -0.39) | 9, -0.04 (-0.34 / -0.33) |
| `OTRPRE-1/H1/d_to_i1/dur` | 65, +0.39 (+3.43 / +1.94) | 44, +0.25 (+1.88 / +1.15) | 42, +0.07 (+0.54 / +0.32) |
| `OTRPRE-1/S2/d_to_a1/dur` | 65, +0.16 (+1.11 / +1.16) | 45, -0.11 (-1.19 / -1.09) | 42, +0.05 (+0.58 / +0.43) |

Holm (development, one-sided floored-t p, within each card's H1 + S1 + S2): TWINAUC-1 and
REOPENPRE-1 all 1.00; OTRPRE-1 S1 0.045, H1 0.068, S2 0.068. Daily
correlation of OTRPRE-1 H1 with REOPENPRE-1 H1 (same family): -0.01 / +0.00 / -0.00 (they rarely overlap).

## Per card and window (registered variants)

Per event, fee version, unless labelled. 'GC' = no SOMA fee (upper bound). 'Delay' = entry and exit
one session later, legs reselected. 'Top-5' = best five events' share of total net (n/a when the
total is not positive). 'EOM r' = daily correlation with the cash EOM-1 proxy over all window sessions.
'Break-even special' = mean net / cost of a 100 bp a year special on the short on-the-run leg (A3).

### TWINAUC-1/H1/a_to_i5

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 53 (54) | 34 (36) | 15 (15) |
| first..last event | 2018-01-10..2020-11-23 | 2021-02-23..2022-11-21 | 2023-02-21..2024-11-20 |
| gross bp/event (fee) | +0.01 | +0.16 | -0.31 |
| net bp/event (fee) | -0.05 | +0.09 | -0.37 |
| net GC bp/event | -0.05 | +0.09 | -0.37 |
| t by date / floored daily t | -0.37 / -0.16 | +0.43 / +0.30 | -2.63 / -0.67 |
| trade-level CR1 t | -0.24 | +0.21 | -2.63 |
| yield statistic bp/event (t) | +0.02 (+0.12) | +0.18 (+0.80) | -0.30 (-2.10) |
| by year net bp/event (events) | 2018 -0.01 (19); 2019 -0.16 (15); 2020 -0.01 (19) | 2021 +0.21 (15); 2022 +0.00 (19) | 2023 -0.28 (10); 2024 -0.55 (5) |
| top-5 share | n/a | 4.28 | n/a |
| 2x cost net (t by date) | -0.11 (-0.79) | +0.03 (+0.14) | -0.43 (-3.02) |
| delay net (t by date) | -0.03 (-0.21) | -0.16 (-1.00) | -0.28 (-1.49) |
| gross / round trip | 0.1x | 2.5x | -5.4x |
| SOMA fee bp/event; short listed | 0.00; 85% | 0.00; 97% | 0.00; 100% |
| break-even special bp/yr | n/a | n/a | n/a |
| month-end holds: net/trade (others) | 46: -0.02 (-0.12) | 32: +0.06 (-0.08) | 13: -0.34 (-0.54) |
| EOM r | +0.05 | +0.04 | +0.05 |
| drops | bracket_duration 39, bracket_size 8, early_close_entry 2, edge 3, no_twin 119 | bracket_duration 29, bracket_size 15, edge 3, no_twin 86 | bracket_duration 47, bracket_size 15, edge 3, no_twin 88 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2, sign_2_of_3_and_year_share_le_60pct, gross_ge_3x_round_trip, delay_net_gt_0; years positive 0 of 3; underpowered True. Book admission: no; failed: dev_net_gt_0, dev_floored_t_ge_1, dev_ex_best5_days_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct, recent_net_gt_0. Recent net > 0: False.

### TWINAUC-1/S1/d_to_a1

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 40 (56) | 27 (35) | 15 (16) |
| first..last event | 2018-01-04..2020-11-19 | 2021-02-18..2022-12-22 | 2023-02-16..2024-12-12 |
| gross bp/event (fee) | -0.07 | -0.07 | +0.13 |
| net bp/event (fee) | -0.13 | -0.13 | +0.08 |
| net GC bp/event | -0.13 | -0.13 | +0.08 |
| t by date / floored daily t | -1.17 / -1.00 | -1.05 / -1.02 | +0.52 / +0.36 |
| trade-level CR1 t | -1.53 | -1.14 | +0.36 |
| yield statistic bp/event (t) | -0.07 (-0.63) | -0.07 (-0.57) | +0.14 (+0.97) |
| by year net bp/event (events) | 2018 +0.02 (12); 2019 -0.07 (13); 2020 -0.29 (15) | 2021 -0.28 (12); 2022 -0.01 (15) | 2023 +0.10 (9); 2024 +0.03 (6) |
| top-5 share | n/a | n/a | 2.63 |
| 2x cost net (t by date) | -0.18 (-1.70) | -0.20 (-1.55) | +0.02 (+0.11) |
| delay net (t by date) | +0.18 (+1.69) | -0.01 (-0.05) | +0.06 (+0.36) |
| gross / round trip | -1.2x | -1.1x | 2.3x |
| SOMA fee bp/event; short listed | 0.00; 39% | 0.00; 54% | 0.00; 44% |
| break-even special bp/yr | n/a | n/a | 21 |
| month-end holds: net/trade (others) | 14: +0.04 (-0.25) | 4: +0.10 (-0.22) | 3: -0.13 (+0.09) |
| EOM r | +0.01 | +0.00 | -0.00 |
| drops | bracket_duration 36, bracket_size 9, early_close_entry 3, no_twin 119, zero_gap 2 | bracket_duration 29, bracket_size 14, early_close_entry 2, no_entry_mark 1, no_twin 86, zero_gap 2 | bracket_duration 46, bracket_size 15, no_entry_mark 3, no_twin 88 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2, sign_2_of_3_and_year_share_le_60pct, gross_ge_3x_round_trip; years positive 1 of 3; underpowered True. Book admission: no; failed: dev_net_gt_0, val_net_gt_0, dev_floored_t_ge_1, dev_ex_best5_days_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct. Recent net > 0: True.

### TWINAUC-1/S2/pair_i_to_i10

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 58 (103) | 36 (80) | 31 (77) |
| first..last event | 2018-01-16..2020-11-30 | 2021-02-01..2022-12-01 | 2023-01-31..2024-12-02 |
| gross bp/event (fee) | -0.15 | -0.10 | +0.27 |
| net bp/event (fee) | -0.21 | -0.17 | +0.20 |
| net GC bp/event | -0.20 | -0.16 | +0.20 |
| t by date / floored daily t | -1.08 / -0.88 | -1.11 / -0.67 | +1.29 / +0.61 |
| trade-level CR1 t | -0.96 | -1.69 | +1.12 |
| yield statistic bp/event (t) | -0.16 (-0.80) | -0.12 (-0.81) | +0.22 (+1.39) |
| by year net bp/event (events) | 2018 -0.12 (19); 2019 -0.21 (21); 2020 -0.32 (18) | 2021 -0.25 (18); 2022 -0.08 (18) | 2023 +0.15 (15); 2024 +0.24 (16) |
| top-5 share | n/a | n/a | 1.20 |
| 2x cost net (t by date) | -0.27 (-1.38) | -0.24 (-1.57) | +0.13 (+0.84) |
| delay net (t by date) | -0.17 (-0.81) | -0.17 (-1.03) | +0.25 (+1.53) |
| gross / round trip | -2.5x | -1.5x | 3.9x |
| SOMA fee bp/event; short listed | 0.01; 92% | 0.01; 94% | 0.00; 77% |
| break-even special bp/yr | n/a | n/a | 16 |
| month-end holds: net/trade (others) | 78: -0.02 (-0.79) | 52: -0.27 (-0.14) | 56: +0.01 (+0.56) |
| EOM r | +0.04 | +0.05 | +0.04 |
| drops | edge 3, no_twin 119 | no_session 3, no_twin 86 | edge 3, no_twin 88 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2, sign_2_of_3_and_year_share_le_60pct, gross_ge_3x_round_trip, delay_net_gt_0; years positive 0 of 3; underpowered True. Book admission: no; failed: dev_net_gt_0, val_net_gt_0, dev_floored_t_ge_1, dev_ex_best5_days_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct. Recent net > 0: True.

### REOPENPRE-1/H1/d_to_a1

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 3 (4) | 2 (2) | 4 (4) |
| first..last event | 2019-03-21..2019-10-30 | 2021-06-03..2021-07-08 | 2024-03-07..2024-10-03 |
| gross bp/event (fee) | -0.31 | -0.19 | +0.12 |
| net bp/event (fee) | -0.36 | -0.24 | +0.07 |
| net GC bp/event | -0.36 | -0.24 | +0.09 |
| t by date / floored daily t | -0.75 / -0.77 | -1.23 / -1.00 | +0.62 / +0.30 |
| trade-level CR1 t | -0.57 | -1.23 | +0.62 |
| yield statistic bp/event (t) | -0.31 (-0.64) | -0.20 (-1.01) | +0.15 (+1.51) |
| by year net bp/event (events) | 2019 -0.36 (3) | 2021 -0.24 (2) | 2024 +0.07 (4) |
| top-5 share | n/a | n/a | 1.00 |
| 2x cost net (t by date) | -0.41 (-0.86) | -0.29 (-1.49) | +0.02 (+0.16) |
| delay net (t by date) | +0.14 (+1.67) | -0.30 (-1.29) | +0.05 (+0.38) |
| gross / round trip | -5.8x | -3.8x | 2.4x |
| SOMA fee bp/event; short listed | 0.00; 75% | 0.00; 100% | 0.03; 100% |
| break-even special bp/yr | n/a | n/a | 41 |
| month-end holds: net/trade (others) | 3: -0.54 (+0.67) | 0: n/a (-0.24) | 0: n/a (+0.07) |
| EOM r | -0.00 | +0.00 | -0.00 |
| drops | bracket_duration 27, early_close_entry 5, no_bracket 22, zero_gap 1 | bracket_duration 18, bracket_size 12, early_close_entry 1, no_bracket 16, zero_gap 1 | bracket_duration 16, bracket_size 10, early_close_entry 4, no_bracket 14 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2, sign_2_of_3_and_year_share_le_60pct, gross_ge_3x_round_trip; years positive 0 of 3; underpowered True. Book admission: no; failed: dev_net_gt_0, val_net_gt_0, dev_floored_t_ge_1, dev_ex_best5_days_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct. Recent net > 0: True.

### REOPENPRE-1/S1/sized

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 3 (4) | 2 (2) | 4 (4) |
| first..last event | 2019-03-21..2019-10-30 | 2021-06-03..2021-07-08 | 2024-03-07..2024-10-03 |
| gross bp/event (fee) | -0.61 | -0.21 | +0.12 |
| net bp/event (fee) | -0.70 | -0.26 | +0.07 |
| net GC bp/event | -0.70 | -0.26 | +0.11 |
| t by date / floored daily t | -0.78 / -0.80 | -1.14 / -0.97 | +0.46 / +0.27 |
| trade-level CR1 t | -0.58 | -1.14 | +0.46 |
| yield statistic bp/event (t) | -0.61 (-0.68) | -0.22 (-1.01) | +0.16 (+1.27) |
| by year net bp/event (events) | 2019 -0.70 (3) | 2021 -0.26 (2) | 2024 +0.07 (4) |
| top-5 share | n/a | n/a | 1.00 |
| 2x cost net (t by date) | -0.79 (-0.88) | -0.31 (-1.29) | +0.01 (+0.09) |
| delay net (t by date) | +0.19 (+2.32) | -0.33 (-1.18) | +0.07 (+0.67) |
| gross / round trip | -6.7x | -4.7x | 2.3x |
| SOMA fee bp/event; short listed | 0.00; 75% | 0.00; 100% | 0.04; 100% |
| break-even special bp/yr | n/a | n/a | 39 |
| month-end holds: net/trade (others) | 3: -1.06 (+1.34) | 0: n/a (-0.26) | 0: n/a (+0.07) |
| EOM r | -0.00 | +0.00 | -0.00 |
| drops | bracket_duration 27, early_close_entry 5, no_bracket 22, zero_gap 1 | bracket_duration 18, bracket_size 12, early_close_entry 1, no_bracket 16, zero_gap 1 | bracket_duration 16, bracket_size 10, early_close_entry 4, no_bracket 14 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2, sign_2_of_3_and_year_share_le_60pct, gross_ge_3x_round_trip; years positive 0 of 3; underpowered True. Book admission: no; failed: dev_net_gt_0, val_net_gt_0, dev_floored_t_ge_1, dev_ex_best5_days_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct. Recent net > 0: True.

### REOPENPRE-1/S2/twin20

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 5 (5) | 15 (15) | 15 (15) |
| first..last event | 2020-06-11..2020-12-17 | 2021-01-14..2022-12-15 | 2023-01-12..2024-12-12 |
| gross bp/event (fee) | +0.05 | +0.10 | +0.07 |
| net bp/event (fee) | -0.04 | +0.00 | -0.03 |
| net GC bp/event | -0.04 | +0.01 | +0.04 |
| t by date / floored daily t | -0.41 / -0.34 | +0.09 / +0.04 | -0.38 / -0.28 |
| trade-level CR1 t | -0.41 | +0.09 | -0.38 |
| yield statistic bp/event (t) | +0.05 (+0.43) | +0.10 (+3.01) | +0.12 (+1.49) |
| by year net bp/event (events) | 2020 -0.04 (5) | 2021 +0.05 (8); 2022 -0.05 (7) | 2023 +0.08 (7); 2024 -0.12 (8) |
| top-5 share | n/a | 15.10 | n/a |
| 2x cost net (t by date) | -0.14 (-1.30) | -0.09 (-2.60) | -0.12 (-1.66) |
| delay net (t by date) | -0.03 (-0.36) | -0.05 (-1.00) | +0.03 (+0.52) |
| gross / round trip | 0.5x | 1.0x | 0.7x |
| SOMA fee bp/event; short listed | 0.00; 40% | 0.01; 93% | 0.06; 100% |
| break-even special bp/yr | n/a | 4 | n/a |
| month-end holds: net/trade (others) | 0: n/a (-0.04) | 0: n/a (+0.00) | 0: n/a (-0.03) |
| EOM r | +0.00 | -0.00 | +0.00 |
| drops | none | early_close_entry 1, zero_gap 1 | no_entry_mark 1 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2, sign_2_of_3_and_year_share_le_60pct, gross_ge_3x_round_trip, delay_net_gt_0; years positive 0 of 3; underpowered True. Book admission: no; failed: dev_net_gt_0, dev_floored_t_ge_1, dev_ex_best5_days_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct, recent_net_gt_0. Recent net > 0: False.

### OTRPRE-1/H1/d_to_i1

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 46 (59) | 24 (28) | 23 (28) |
| first..last event | 2018-01-04..2020-10-22 | 2021-01-21..2022-10-06 | 2023-02-16..2024-12-19 |
| gross bp/event (fee) | +0.58 | +0.48 | +0.56 |
| net bp/event (fee) | +0.53 | +0.42 | +0.50 |
| net GC bp/event | +0.56 | +0.62 | +0.52 |
| t by date / floored daily t | +3.65 / +1.83 | +1.48 / +1.07 | +2.43 / +1.42 |
| trade-level CR1 t | +3.49 | +0.59 | +2.18 |
| yield statistic bp/event (t) | +0.61 (+4.22) | +0.67 (+2.51) | +0.55 (+2.73) |
| by year net bp/event (events) | 2018 +0.61 (17); 2019 +0.63 (18); 2020 +0.23 (11) | 2021 +0.26 (10); 2022 +0.53 (14) | 2023 +0.52 (10); 2024 +0.49 (13) |
| top-5 share | 0.53 | 1.24 | 0.84 |
| 2x cost net (t by date) | +0.47 (+3.26) | +0.36 (+1.28) | +0.44 (+2.15) |
| delay net (t by date) | +0.56 (+4.59) | +0.31 (+1.45) | +0.57 (+2.31) |
| gross / round trip | 10.3x | 8.3x | 9.6x |
| SOMA fee bp/event; short listed | 0.03; 73% | 0.20; 96% | 0.02; 68% |
| break-even special bp/yr | 45 | 35 | 41 |
| month-end holds: net/trade (others) | 45: +0.43 (+0.50) | 21: +0.00 (+0.81) | 27: +0.44 (+0.47) |
| EOM r | +0.00 | -0.05 | -0.05 |
| drops | bracket_duration 83, bracket_size 4, early_close_entry 7, no_bracket 12, no_otr 1 | bracket_duration 65, bracket_size 12, early_close_entry 3, no_bracket 8, no_entry_mark 1, no_exit 2 | bracket_duration 60, bracket_size 18, early_close_entry 2, no_bracket 8, no_entry_mark 4 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2; years positive 3 of 3; underpowered True. Book admission: no; failed: dev_year_share_le_40pct, val_year_share_le_60pct. Recent net > 0: True.

### OTRPRE-1/S1/twin

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 52 (84) | 39 (60) | 39 (62) |
| first..last event | 2018-01-18..2020-12-03 | 2021-01-21..2022-12-08 | 2023-01-19..2024-12-19 |
| gross bp/event (fee) | +0.57 | +0.53 | +0.46 |
| net bp/event (fee) | +0.51 | +0.46 | +0.39 |
| net GC bp/event | +0.57 | +0.57 | +0.41 |
| t by date / floored daily t | +2.36 / +2.17 | +2.66 / +1.72 | +2.91 / +1.37 |
| trade-level CR1 t | +2.48 | +2.16 | +3.55 |
| yield statistic bp/event (t) | +0.62 (+2.89) | +0.63 (+3.95) | +0.44 (+3.22) |
| by year net bp/event (events) | 2018 +0.86 (18); 2019 +0.29 (16); 2020 +0.36 (18) | 2021 +0.13 (20); 2022 +0.81 (19) | 2023 +0.71 (19); 2024 +0.09 (20) |
| top-5 share | 0.69 | 0.58 | 0.61 |
| 2x cost net (t by date) | +0.45 (+2.08) | +0.39 (+2.28) | +0.33 (+2.41) |
| delay net (t by date) | +0.43 (+2.59) | +0.29 (+1.69) | +0.41 (+3.46) |
| gross / round trip | 9.3x | 7.8x | 6.8x |
| SOMA fee bp/event; short listed | 0.06; 89% | 0.11; 93% | 0.02; 68% |
| break-even special bp/yr | 56 | 54 | 46 |
| month-end holds: net/trade (others) | 71: +0.67 (+0.15) | 51: +0.43 (+0.41) | 54: +0.58 (-0.14) |
| EOM r | -0.03 | -0.11 | +0.07 |
| drops | early_close_entry 3, no_otr 1, no_twin 78 | early_close_entry 2, no_exit 2, no_twin 55 | no_entry_mark 2, no_twin 56 |

L0 (development): fail; gates failed: power_t_x_sqrt_2_3_ge_2; years positive 3 of 3; underpowered True. Book admission: no; failed: dev_year_share_le_40pct, val_year_share_le_60pct. Recent net > 0: True.

### OTRPRE-1/S2/d_to_a1

| item | development | validation | recent |
|---|---|---|---|
| events (trades) | 46 (59) | 25 (30) | 23 (28) |
| first..last event | 2018-01-04..2020-10-22 | 2021-01-21..2022-12-22 | 2023-02-16..2024-12-19 |
| gross bp/event (fee) | +0.25 | +0.00 | +0.05 |
| net bp/event (fee) | +0.20 | -0.05 | -0.01 |
| net GC bp/event | +0.20 | +0.02 | -0.00 |
| t by date / floored daily t | +1.86 / +1.62 | -0.25 / -0.26 | -0.05 / -0.04 |
| trade-level CR1 t | +1.82 | -0.30 | -0.22 |
| yield statistic bp/event (t) | +0.25 (+2.41) | +0.07 (+0.32) | +0.05 (+0.39) |
| by year net bp/event (events) | 2018 +0.05 (17); 2019 +0.24 (18); 2020 +0.36 (11) | 2021 -0.10 (10); 2022 -0.02 (15) | 2023 -0.10 (10); 2024 +0.07 (13) |
| top-5 share | 0.86 | n/a | n/a |
| 2x cost net (t by date) | +0.14 (+1.33) | -0.11 (-0.53) | -0.06 (-0.53) |
| delay net (t by date) | +0.18 (+1.56) | +0.28 (+2.11) | +0.56 (+2.62) |
| gross / round trip | 4.5x | 0.1x | 0.9x |
| SOMA fee bp/event; short listed | 0.01; 68% | 0.07; 97% | 0.00; 64% |
| break-even special bp/yr | 44 | n/a | n/a |
| month-end holds: net/trade (others) | 15: +0.18 (+0.18) | 5: +0.34 (-0.14) | 10: -0.12 (+0.03) |
| EOM r | +0.02 | +0.00 | -0.00 |
| drops | bracket_duration 83, bracket_size 4, early_close_entry 5, no_bracket 12, no_otr 1, zero_gap 2 | bracket_duration 65, bracket_size 12, early_close_entry 2, no_bracket 8, no_entry_mark 1, zero_gap 1 | bracket_duration 60, bracket_size 18, early_close_entry 2, no_bracket 8, no_entry_mark 4 |

L0 (development): fail; gates failed: floored_t_ge_2, power_t_x_sqrt_2_3_ge_2; years positive 3 of 3; underpowered True. Book admission: no; failed: val_net_gt_0, val_ex_best5_days_gt_0, dev_year_share_le_40pct, val_year_share_le_60pct, recent_net_gt_0. Recent net > 0: False.

## Rulings (written before any return was computed)

1. **Data and seal.** FedInvest prices per window through windows.read_cash_prices (year partitions
   and dates filtered before loading); SOFR/EFFR through financing.read_rates; SOMA lending details
   through financing.read_seclending (only the window's year partitions are visible); the bond
   calendar through windows.settlement_holidays and market_closures. auctions.parquet is filtered to
   auction_date < 2025-01-01 and the security master to first_auction_date < 2025-01-01 (only
   maturity, type, coupon, call date and issue date are used). data/macro/sofr.csv is not read: the
   funding table carries the same SOFR with release times. The run asserts the latest price, rate
   and lending date loaded is before 2025-01-01.
2. **Universe and marks.** Nominal fixed-coupon non-callable notes and bonds (FedInvest MARKET BASED
   NOTE/BOND; auctions security_type note/bond, no TIPS, FRN or bills). Execution at eod_px of the
   session (batch 18 section 2). A mark is usable when eod_px gives a finite dirty price, DV01 and
   modified duration (street yield, T+1 settlement on the bond calendar), buy_px was released by
   13:00 New York that day, and |eod yield - buy yield| <= 10 bp (18b spike rule).
3. **Sessions and windows.** Offsets count FedInvest survey sessions of the window. A trade belongs
   to the window that contains its entry session and must exit inside it; an event whose due exit
   lies beyond the window's last session is dropped as 'edge' (no trade spans two windows). An entry
   session that is a SIFMA early close is dropped ('early_close_entry'). The event (cluster) date of
   a trade is its entry session; trades sharing an entry session form one event.
4. **Clock.** 'eod of X' is the session X itself; 'X-1' is the last session before X; 'I+k' is the
   last session on or before I plus k sessions. Exit: the due session or the next three that is not
   an early close on which every leg has a usable mark; else the first of them on which every leg
   has an eod price (forced, counted); else dropped ('no_exit'). Entry is never moved: every leg
   must have a usable mark on the entry session ('no_entry_mark' otherwise), except TWINAUC S2
   (R11). An event with exit session <= entry session is dropped ('zero_gap').
5. **Strict cash bracket (batch 21).** On the entry session, among usable nominal notes and bonds
   with at least 1 year to maturity, not excluded: the shorter leg is the latest maturity strictly
   before the traded CUSIP's (ties: CUSIP order), the longer leg the earliest maturity strictly
   after. DV01 shares (w_L, w_H) sum to 1 and match the traded CUSIP's modified duration
   (pnl.bracket_weights). If the duration is not bracketed ('bracket_duration') or a hedge order of
   w x USD 3k DV01 is outside the desk-v1 fitted size range ('bracket_size'), the event is dropped,
   with no single-bond fallback. Exclusions for every bracket: the traded CUSIP; the current on-the-
   runs (R6); CUSIPs auctioned within 10 sessions, meaning any nominal auction dated from the 10th
   session before entry to the entry session, or an auction already announced by the entry session
   and dated after it up to the scheduled exit session; plus each card's own exclusions (TWINAUC: N
   and every CUSIP maturing on M; OTRPRE: P and N).
6. **On-the-runs and tenors.** A new issue is a nominal auction that is not a reopening with
   round(term_years) in {2,3,5,7,10,20,30} (20 only from 2020-05-01). The current on-the-run set on
   day d is, per tenor, the latest new issue auctioned on or before d and, when that issue has not
   yet been issued on d, also the previous new issue (still the traded on-the-run until issue). An
   event's tenor is round(term_years) of the auctioned security.
7. **Twins and outstanding.** A twin of a CUSIP with maturity M on day d is another nominal non-
   callable note or bond in the master with maturity exactly M and issue date before d. Outstanding
   par on d = sum of total_accepted_usd over the CUSIP's nominal auctions dated before d (buybacks
   and SOMA holdings ignored). With several twins, the largest outstanding, ties to CUSIP order. A
   twin without a usable mark at entry drops the event ('no_entry_mark').
8. **P&L.** Each leg is sized at entry in DV01 (one-bp bump of the entry eod yield, fixed for the
   trade): the traded CUSIP at USD 3k DV01 (one unit), bracket legs at w_L and w_H units, a same-
   maturity pair hedge at one unit. Leg return per unit DV01 = (dirty price change + coupons with
   entry settle < coupon date <= mark settle - entry dirty price x ACT/360 SOFR over the nights
   between the T+1 settlement dates (EFFR before 2018-04-02)) / entry DV01; a short leg earns that
   financing (general collateral, 'GC'). Results are bp of yield per unit DV01 of the traded CUSIP
   (USD = bp x 3,000). Daily mark-to-market at each usable eod (an unusable mark carries the
   previous value) gives the daily series.
9. **SOMA fee (batch 18c).** Every short cash leg is also charged its SOMA securities-lending
   weighted-average fee above 5 bp a year (ACT/360 on its entry dirty price) for every financed
   night whose effective operation date (the latest operation on or before the night, at most 3
   calendar days earlier, published by the end of its own New York day) lists the CUSIP; nights
   where it is not listed cost nothing. 'fee' results include this charge; 'GC' results do not and
   are an upper bound. Every variant is decided on the fee version (equal to GC when no short leg is
   listed above 5 bp). The share of trades whose short legs were listed at all is reported.
10. **Costs.** desk-v1 at USD 3k DV01 per order through pnl.OrderCosts: each leg is charged one
   order at entry and one at exit at its own share of USD 3k DV01 and its own cash bucket
   (curve.cash_bucket of remaining maturity on the order date); the order cost in bp of the leg
   times its share. A bracket trade is six orders, a pair trade four. Stress: all costs doubled. The
   round trip is reported only as the ratio gross / round trip; no cost parameter is printed.
11. **TWINAUC-1.** Events: nominal auctions (new or reopening) dated A in the window of N with
   maturity M having a twin O (R7, issue before A). H1: long O, short its bracket, entry eod of A,
   exit eod of I+5 (I = N's issue date). S1: short O, long its bracket, entry eod of the
   announcement day D, exit eod of A-1 (the twin chosen with issue date before D). S2: long O, short
   N at one unit each, entry at the first session from I to I+3 on which N and O both have usable
   marks (N's first FedInvest session), exit eod of I+10. Month-end: a hold whose sessions include
   any of the last four sessions of a month (E-3..E) is reported apart.
12. **REOPENPRE-1.** Events: nominal reopening auctions A of CUSIP R announced on D. H1: short R,
   long its bracket (excluding on-the-runs other than R and recent auctions), entry eod of D, exit
   eod of A-1. S1: H1 scaled by w = clip(ratio / median of the 12 previous reopenings' ratios, 0,
   2), ratio = offering_amt_usd / R's outstanding par before A; 'previous' = nominal reopenings
   announced before D (all public at D); gross, fee and costs all scale by w (cost at the 3k-order
   rate, a linear approximation). S2: the 20-year subset, short R, long R's same-maturity twin (R7,
   issued before D) at one unit instead of the bracket.
13. **OTRPRE-1.** Events: new-issue auctions (R6) of tenor k at A, announced D, issued I. P = the
   latest new issue of tenor k auctioned before A (no P: dropped 'no_otr'). H1: short P, long its
   bracket (excluding P, N, the other on-the-runs and recent auctions), entry eod of D, exit eod of
   the session before I. S1: the subset where P has a twin (R7, issued before D): short P, long the
   twin at one unit. S2: H1 with exit at eod of A-1.
14. **Statistics.** Per event (entry session) the equal-weight mean of its trades; 'net/gross per
   event' are means over events and 't (date-clustered)' is mean / (sd / sqrt(events)). Also: a CR1
   cluster-by-date t over trades; the daily series (each trade weighted 1 / trades in its event,
   every window session, zero when flat) with batch 18b's floored t (SE = max of iid, NW10, NW21;
   cashrv.cards.se_floor); the card's yield statistic (position-signed yield change of the legs,
   positive when the trade gains on yields); by year (entry year); top-5 share (best five event nets
   over total net); 2x-cost stress; fee version; GC version; the one-session delay check (entry and
   exit one session later, legs re-selected by the same rule on the delayed entry session); by
   tenor; and the daily correlation with a cash EOM-1 proxy (long the usable note nearest 5 years to
   maturity from the eod three sessions before a month's last session to that session's eod,
   unhedged, carry-inclusive).
15. **L0 gates (batch 18 section 5, development, fee version, H1 decides): (1) floored daily t >=
   2.0; (2) power: t x sqrt(2/3) >= 2.0; (3) net positive in at least two of 2018-2020 and no
   calendar year above 60% of development net (daily series by calendar year; a non-positive total
   fails); (4) gross (fee) per event >= 3 x the mean round trip; (5) delay: the one-session delayed
   net per event > 0.** Under 100 development events (dates) is underpowered and cannot pass L0 on t
   alone: 'L0 pass' needs (1)-(5) and at least 100 events. Holm across each card's H1 and two
   secondaries on one-sided floored-t p-values, reported only.
16. **Book admission (batch 16) plus batch 31's recent rule: net > 0 in development and validation;
   development floored daily t >= 1.0; daily mean without the five best days > 0 in development and
   validation; no calendar year above 40% of development or 60% of validation net; |daily
   correlation with the EOM-1 proxy| < 0.3 in development; recent net > 0.** OTRPRE-1 and
   REOPENPRE-1 are one family: their H1 daily correlation is reported.

## Amendments (written after the first pass; each is labelled and none changes a decision row's trades)

- **A1** (written after the first pass had been run and its returns seen; it changes no trade's
  entry, exit, legs or total) Daily marking. A trade is marked only on sessions on which every leg
  has a usable mark (its final session also with an eod price); otherwise the whole trade carries
  its previous mark. The first pass carried each leg separately, which left one-day unhedged
  artefacts: one bracket leg failing the spike rule on the 2018-05-29 rally gave a -12.5 / +11.9 bp
  swing in OTRPRE-1 H1's daily series. Only the daily series (floored t, year shares, best days,
  EOM-1 correlation) changes.
- **A2** (written after the first pass; results-informed sensitivity, never decides) Duration
  bracket. The literal maturity bracket of R5 drops 37% of TWINAUC-1 H1, 52% of OTRPRE-1 H1 and 90%
  of REOPENPRE-1 H1 development events, mostly because neighbouring maturities with different
  coupons do not bracket the traded CUSIP's duration (old high-coupon 30-year bonds sit among the
  10-year notes; the 30-year on-the-run has no longer neighbour). Variants marked '/dur' pick the
  two legs by modified duration instead: among the same eligible, non-excluded issues, and excluding
  every CUSIP maturing on the traded CUSIP's maturity date, the largest duration below and the
  smallest above the traded CUSIP's (ties: nearer maturity, then CUSIP); shares, size check and
  everything else as R5. They are logged as separate trials.
- **A3** (written after the first pass; diagnostic, no gate) Special-repo break-even. The SOMA fee
  is a partial specials charge. For the short leg most exposed to special repo (the traded CUSIP
  when it is short; the new issue N in TWINAUC-1 S2) the cost of a 100 bp a year special spread over
  the trade's financed nights (ACT/360 on the entry dirty price, per unit DV01) is computed; the
  break-even special spread = mean net (fee version) / mean cost per 100 bp x 100, in bp a year,
  reported when net > 0.

A1 changed only daily-series statistics. Before it, OTRPRE-1 H1's development floored t was 1.10 and
its EOM r -0.37 (both driven by the 2018-05-29/30 artefact); after it, 1.83 and +0.00. Per-event
numbers did not change. No verdict changed.

## Notes

- Coverage reproduces the scout's counts exactly: TWINAUC-1 106 / 83 / 80 auctions with a twin,
  OTRPRE-1 166 development new issues, REOPENPRE-1 59 development reopenings. Losses after that are
  rule drops (listed per table). The literal maturity bracket is the main loss; A2 shows it is not
  what decides the verdicts: TWINAUC-1 and REOPENPRE-1 stay flat or negative, and OTRPRE-1 stays
  positive in development and validation (it weakens to +0.07 in recent).
- Two t statistics disagree for OTRPRE-1. The date-clustered event t treats events as independent;
  the floored daily t also absorbs overlapping holds and autocorrelated daily marks. Batch 18 gates
  on the floored daily t, and this report does too.
- OTRPRE-1 H1 by tenor: the 2-year carries most of development and recent (+0.59 and +0.60 bp per
  trade); in validation the 3-year leads (+0.98) and the 2-year is +0.12. The 5- and 7-year issues are
  near zero or negative. The 2-year is also where special repo costs the most per bp of yield.
- Citations on the cards were not verified (scout had no network); nothing here rests on them.
- The cash EOM-1 proxy is long the note nearest 5 years from three sessions before month-end,
  unhedged (no futures data in this brief). All |r| <= 0.11 for the registered variants.
