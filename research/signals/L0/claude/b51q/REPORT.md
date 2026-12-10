# L0 batch 51 screen Q: MPS-1 (fade the predictable FOMC surprise in the statement window)

Independent build Q (run id `claude-r0-20261210`) of card MPS-1 in
`research/signals/L0/batch_2026-12-10_b51_ruleflows.md`, binding rule
`research/ideas/round51_2026-12-10/SCOUT_LITERATURE.md` section 3, and the batch 31 common rules.
Code: `run_b51q.py`; tests: `test_run_b51q.py`. P&L in bp per USD 3k DV01 (ZT yield bp; S1 pack
rate bp), position |w| <= 1 unit; costs desk-v1 via `ustalpha.eval.desk_cost` (S1 tick-v1),
parameters never shown.

## Data rulings (written before any result was computed)

- **R1** calendar: master sessions are the sessions with a ZN 15:00 New York mark (harness marks.treasury_marks; the CLOCKWF-1 calendar); data begin 2010-06-07. 'Session after' and 'session before' count master sessions.
- **R2** events: scheduled statements (scheduled = 1) of configs/calendars/fomc_events.csv at statement_et New York, on a master session; unscheduled statements are excluded and never start or end a news window (the window runs from the previous scheduled statement).
- **R3** news marks: for ES, CL, HG and GC, the 15:00 mark of a root session = close of the last 1-minute bar with volume starting 14:00-14:59 New York on the session date, of the front = the previous root session's volume leader (first session: its own leader). Return into a marked root session = log(front mark / the same contract's mark at the previous marked root session): never two contracts. A missing same-contract previous mark gives 0 (counted). Cumulative log index L per root; a master date reads L as of its latest root mark on or before that date.
- **R4** news window of statement k: from the 15:00 mark of the first master session after the previous scheduled statement's date to the 15:00 mark of the last master session before statement k's date. r_ES = L_ES(end) - L_ES(start); r_COM = mean of the CL, HG, GC changes; all four roots must have a mark on or before the start session inside the data.
- **R5** trailing sd: z_ES = r_ES / sd(r_ES of the 16 previous scheduled windows, k-16..k-1, sample sd ddof 1); z_COM the same on r_COM. All 16 must exist (data begin 2010-06-07: the first full window ends before 2010-08-10, so the first signal is the 17th window). Strictly earlier windows only.
- **R6** signal: c = (z_ES + z_COM) / 2; position w = -clip(c, -1, 1) units of USD 3k DV01; long w > 0 gains when prices rise (yields fall).
- **R7** intraday price at T = close of the last 1-minute bar with volume (labelled by start) starting before T (start <= T - 1m) and at or after T - 60m, same session date and New York date, of the held contract; else the event is dropped (counted). Entry T = t0 - 10m (the bar ending 10 minutes before the statement), exit T = t0 + 20m (the bar ending 20 minutes after).
- **R8** H1: ZT, held contract = the instrument of the harness ZT 15:00 mark of the event session (the rates_1m panel front); bars from norm/v1/ohlcv-1m. Gross = w x (exit - entry) x 100 / DV01 of the event session (harness RISK-1 DV01, GSW curve cut at the data end first), yield bp per USD 3k DV01.
- **R9** costs: desk-v1 ZT round trip (two orders) times |w|, charged at the larger per-bp rate of an order of 3|w|k and of 3k DV01 (never below the decision-size rate; parameters never printed). Stress (one tick): one ZT tick per side plus USD 1.25 per contract per side, times |w|, in yield bp via the event DV01; ZT tick 1/128 point before 2019-01-14, 1/256 from then.
- **R10** S1: the red pack = quarterly contracts ranked 5-8 by forward_position in the STIR strip of the latest trade date strictly before the event date, skipping a contract whose last trade date is on or before the event date; GE through 2022-06-06 (marks.STIR_SWITCH), SR3 after. Prices per leg as R7; all four legs required. Gross = w x mean leg (exit - entry) / 0.01 (rate bp per USD 3k DV01 of pack, equal DV01 per leg). tick-v1: per leg one side = marks.stir_outright_order_cost_bp(root, tick_bp), round trip twice that, pack = mean of legs, times |w|; stress = one full tick per side (tick_multiple 2).
- **R11** S2: same entry as H1; exit at the harness ZT 15:00 mark of the third master session after the event session, marked to market at every ZT mark in between (first piece: event session mark - entry). If the ZT mark instrument changes before the exit (a roll) or the exit session has no ZT mark, the event is skipped (counted). A trade exiting after the data end is dropped.
- **R12** S3: H1 restricted to statements dated 2016-01-01 or later (outside the zero lower bound from the first hike).
- **R13** daily series: master sessions of the window; P&L on the session it is realised (H1, S1, S3: the event session; S2: each mark, half the cost at the event session and half at the exit); an event belongs to the window of its date; a window's series adds its events' exit sessions; flat sessions are 0.
- **R14** floored daily t = mean / max(iid SE, Newey-West lag 10 SE, lag 21 SE) of the daily net.
- **R15** L0 on development: floored t >= 2; net per event > 0 in at least 2 of the 3 sub-periods 2010-12, 2013-15, 2016-18 (empty counts as not positive); mean gross >= 3 x mean round trip; validation MDE = 2 x development sd per event / sqrt(4 x development events per year) <= development mean net; at least 100 development events (batch 31: below 100 a card cannot pass L0; applied as a gate as in the batch 49 screens).
- **R16** batch 16 admission: development and validation net per event > 0; development floored t >= 1; daily mean without the five best days > 0 in both; top calendar-year share of net <= 40% (development) and <= 60% (validation); daily correlation with the harness EOM-1 H1 MTM proxy (ustalpha.screen.reference.eom1_mtm) < 0.3 on pooled development + validation. Plus recent net > 0 (batch 31).
- **R17** card pass = H1 alone: every L0 gate, admission, recent net > 0 and daily correlation < 0.3 with the CLOCKWF-1 full book over 2019-2024 (frozen machine, sha256 checked, test years 2019-2024). Holm within the card across H1, S1, S2, S3 per window (two-sided normal p of the floored t); a secondary never passes the card. Both builds must agree (outside this file).
- **R18** information check (no gate): per window, Pearson and Spearman correlation of c with the ZT statement-window yield change (-(exit - entry) x 100 / DV01, bp) over the H1 events; the paper's sign is positive (a rally predicts a hawkish surprise). Also the share of events where sign(c) matches the yield change sign.
- **R19** seal: every reader is cut at 2024-12-31 (GSW curve before any DV01, the strip, every bar read filtered on partition year and session date) and the latest date loaded is recorded; the run fails if it is 2025-01-01 or later.
- **R20** --post-pass-read: refused unless results.json records an H1 pass; loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only (trailing sd may use earlier windows).

## Results (computed after the rulings above)

Code sha256 `169f0947e92ee4c0...`; latest date loaded 2024-12-31. Per-event means in bp per USD 3k DV01 (position |w| <= 1). "net, stress" = gross less the one-tick stress. Holm p: two-sided, within the card across H1, S1, S2, S3, per window.

| arm | window | events | gross bp | net bp | floored t | gross / RT | net, stress | Sharpe | Holm p |
|---|---|---|---|---|---|---|---|---|---|
| H1 | development | 52 | +0.72 | +0.70 | +1.68 | +32.7 | +0.18 | +0.58 | 0.372 |
| H1 | validation | 31 | -0.67 | -0.69 | -1.24 | -32.4 | -0.94 | -0.62 | 0.650 |
| H1 | recent | 16 | +0.70 | +0.68 | +0.95 | +42.7 | +0.47 | +0.68 | 1.000 |
| S1 | development | 52 | +0.83 | +0.47 | +0.92 | +2.3 | +0.17 | +0.32 | 0.715 |
| S1 | validation | 31 | -0.66 | -0.99 | -1.79 | -2.0 | -1.26 | -0.90 | 0.297 |
| S1 | recent | 16 | +0.86 | +0.60 | +0.89 | +3.3 | +0.38 | +0.64 | 1.000 |
| S2 | development | 52 | +1.00 | +0.98 | +1.44 | +45.4 | +0.46 | +0.50 | 0.452 |
| S2 | validation | 31 | -0.43 | -0.45 | -0.27 | -20.8 | -0.70 | -0.17 | 0.788 |
| S2 | recent | 16 | +4.02 | +4.01 | +1.36 | +245.2 | +3.79 | +0.96 | 0.699 |
| S3 | development | 24 | +0.43 | +0.41 | +0.65 | +19.0 | -0.13 | +0.22 | 0.715 |
| S3 | validation | 31 | -0.67 | -0.69 | -1.24 | -32.4 | -0.94 | -0.62 | 0.650 |
| S3 | recent | 16 | +0.70 | +0.68 | +0.95 | +42.7 | +0.47 | +0.68 | 1.000 |

### Gates

| arm | dev sub-periods (2010-12 / 2013-15 / 2016-18 net) | L0 gates failed | batch 16 checks failed | recent net > 0 | corr EOM-1 (dev+val) | corr CLOCKWF-1 2019-2024 | all gates |
|---|---|---|---|---|---|---|---|
| H1 | +1.31 / +0.89 / +0.41 | t_ge_2, val_mde_le_dev_mean, events_ge_100 | val_net_gt_0, val_ex_best5_gt_0, val_year_share_le_60 | True | -0.011 | +0.002 | False |
| S1 | +1.19 / +0.80 / +0.02 | t_ge_2, gross_ge_3x_rt, val_mde_le_dev_mean, events_ge_100 | val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | -0.006 | -0.009 | False |
| S2 | +1.31 / +1.23 / +0.68 | t_ge_2, val_mde_le_dev_mean, events_ge_100 | val_net_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.023 | +0.009 | False |
| S3 | n/a / n/a / +0.41 | t_ge_2, subperiods_2_of_3, val_mde_le_dev_mean, events_ge_100 | val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | -0.005 | +0.002 | False |

Validation MDE per event (R15) against the development mean net: H1 1.19 vs +0.70; S1 1.49 vs +0.47; S2 1.99 vs +0.98; S3 1.87 vs +0.41.

### Long and short (net bp per event)

| arm | window | long n | long net | short n | short net | mean abs w | share clipped |
|---|---|---|---|---|---|---|---|
| H1 | development | 22 | +0.89 | 30 | +0.56 | 0.60 | 0.27 |
| H1 | validation | 11 | -1.21 | 20 | -0.40 | 0.55 | 0.16 |
| H1 | recent | 6 | +1.01 | 10 | +0.49 | 0.43 | 0.06 |
| S2 | development | 22 | +2.06 | 30 | +0.19 | 0.60 | 0.27 |
| S2 | validation | 11 | -0.01 | 20 | -0.69 | 0.55 | 0.16 |
| S2 | recent | 6 | +3.03 | 10 | +4.59 | 0.43 | 0.06 |

### H1 by year (sum of net bp per event)

| 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| +5.2 (4) | -0.8 (8) | +13.0 (8) | +9.2 (8) | +3.6 (8) | +1.9 (8) | +4.3 (8) | -8.8 (8) | -1.9 (7) | -0.9 (8) | -9.7 (8) | +17.1 (8) | -6.1 (8) |

### Information check (R18; no gate): c against the ZT statement-window yield change

| window | events | IC Pearson | IC Spearman | sign match | sd of window move bp |
|---|---|---|---|---|---|
| development | 52 | +0.324 | +0.380 | 0.64 | 3.92 |
| validation | 31 | -0.111 | -0.338 | 0.37 | 4.95 |
| recent | 16 | +0.192 | +0.097 | 0.60 | 7.68 |

Events: 119 scheduled statements to 2024-12-31; 3 before the data; 17 in the 16-window warm-up (or without a full window); 99 with a signal, the first 2012-08-01. Statement times of the traded events: 12:30 2, 14:00 94, 14:15 3. No event lost to a missing price, pack or roll (H1, S1, S2). News sessions with a zero return (no same-contract previous mark): ES 2, CL 0, HG 2, GC 4.

### Verdict of screen Q

**MPS-1 fails at L0 and at book admission** (H1 decides; no arm is significant after Holm in any
window; `card_pass` false).

- **H1 (ZT, statement window):** 52 development events (the 16-window warm-up leaves 2012-08 to
  2018), +0.72 bp gross and +0.70 bp net per event, floored t 1.68, all three sub-periods positive
  (2010-12 has only four events), gross 33x the desk-v1 round trip. It fails the t gate, the
  100-event floor and the validation MDE (1.19 bp against a +0.70 bp mean). Validation reverses
  (-0.69 bp, t -1.24; 2019 and 2022 carry the loss), so it also fails three admission checks.
  Recent is positive (+0.68 bp on 16 events, all from 2023). The one-tick stress leaves +0.18 bp
  in development: the edge is about one ZT tick per event.
- **Information check:** in development c predicts the window move with the paper's sign (IC
  +0.32 Pearson, +0.38 Spearman, sign right 64%); in validation the sign flips (-0.11, -0.34);
  recent +0.19 / +0.10. The development years lie inside the paper's 1990-2019 sample, which fits
  the authors' own reading that the predictability is ex post (learning the reaction function).
- **Secondaries:** S1 (red pack, tick-v1) has gross only 2.3x the round trip and loses in
  validation (t -1.79); S2 (exit at the third 15:00 mark) is the best development arm (+0.98 bp,
  t 1.44) but still negative in validation; its recent +4.0 bp rests on 16 events. S3 (from 2016)
  is +0.41 bp on 24 development events, t 0.65.
- **Correlations:** H1 with the CLOCKWF-1 2019-2024 full book +0.002, with the EOM-1 proxy -0.011:
  no overlap, but that does not rescue the t or the validation sign.
- The post-pass read (`--post-pass-read`) was not run; it refuses because H1 did not pass.
