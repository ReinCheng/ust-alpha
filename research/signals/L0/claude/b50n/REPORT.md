# L0 batch 50 screen N: SR3CVX-1

Independent build N (run id `claude-r1-20261210`) of card SR3CVX-1 in
`research/signals/L0/batch_2026-12-10_b50_advisers2.md`, from the card text and the batch 31
common rules only (screen M was not read). Code: `run_b50n.py`; tests: `test_run_b50n.py`. P&L in
rate bp per USD 3k DV01 per leg (two legs per trade); costs tick-v1 per contract on every leg.

## Rulings (written before any result was computed)

- **R1** data and seal: STIR strip (features/v1/stir_strip, quarterly family) and ZN implied vol (zn_option_iv/constant_maturity) are read only from year partitions up to the run's last year and cut at 2024-12-31; the GSW CSV (one file) is cut at 2024-12-31 straight after parsing. The latest date of every input is recorded and the run fails if one is 2025-01-01 or later. --post-pass-read is refused unless results.json records an H1 pass; it loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only.
- **R2** calendar and root: master sessions are the strip's marked sessions of the signal root: Eurodollar (GE) for sessions before 2022-06-06 and SR3 from 2022-06-06 (the repo's STIR_SWITCH, the cleared-volume crossover; the card says 'Eurodollar before 2022-06-06'). Development trading starts once z exists (252 earlier residuals: about mid-2011).
- **R3** the 15:00 mark: F_k is the CME daily settlement (set at 14:00 Chicago = 15:00 New York) of the contract, rate = 100 - settlement (percent). The strip publishes a session's settlement on the next calendar day (available_at 17:00 UTC, before the next 15:00 settlement; asserted). So the signal of session d is acted on at the settlement of the next master session (batch 13 precedent; the harness clock). Exits decided on session d by |z_d| < exit are also executed at the next settlement. Same-mark execution is the XSAME sensitivity.
- **R4** quarterly index k: k = the strip's forward_position on the session (quarterly contracts whose reference period has not started, marked that day; 1 = nearest), so GE position k and SR3 forward_position k cover the same quarter at the switch and the accruing SR3 stub is never counted. k rolls at each quarterly expiry; the signal of a session always uses that session's k. A trade's legs are the dated contracts at k = 5..8 and 13..20 of the decision session, fixed from entry to exit (no roll is needed: the nearest leg is more than a year from expiry and a hold is at most 20 sessions). A GE trade is held in GE contracts to its exit even after the switch. If any of the 12 contracts lacks a settlement on a session, e is missing that session.
- **R5** forward windows: contract k's window is its reference period [reference_start, reference_end) from the strip (third Wednesday to third Wednesday). S_fwd uses the GSW row dated strictly before the session (the latest such row with finite Svensson parameters and a 7-year par yield; holiday rows are blank). T1, T2 = (reference_start, reference_end - the GSW row's date) / 365.25 years; the forward rate of the window is the average instantaneous Svensson forward over [T1, T2] = (T2 y(T2) - T1 y(T1)) / (T2 - T1), y = Svensson zero (continuously compounded percent, from BETA0..BETA3, TAU1, TAU2). S_fut and S_fwd = mean over k = 13..20 minus mean over k = 5..8, in bp. The compounding and day-count gap between futures rates (simple ACT/360) and the cc curve, and the LIBOR / SOFR basis, are left in e (the 252-session z removes slow levels).
- **R6** convexity: C = 0.5 sigma^2 (mean T1 T2 over k = 13..20 - mean T1 T2 over k = 5..8) x 1e4 bp, T1, T2 = (reference_start, reference_end - session date) / 365.25 years. The ZN implied vol on disk is a Black-76 PRICE vol of the futures (decimal, annual), so the card's literal product 'implied vol times the 7-year yield' is not a rate vol (it would be about 0.1% a year and make C about zero). Ruling: sigma (decimal rate vol a year) = price IV / D_mod, where D_mod is the modified duration of a 7-year semiannual par bond at the GSW 7-year par yield y7 (the card's named yield proxy): D_mod = (1 - (1 + y7/2)^-14) / y7 (about 6.3 at 2.5%). IV = the 30-day constant-maturity ATM IV of the latest valuation with available_at at or before 15:00 New York of the session (the previous session's valuation), at most 7 calendar days old; y7 from the same GSW row as S_fwd. The literal product is the XLIT sensitivity.
- **R7** trade direction: the card's rule is a fade of e ('fade |z| > 1.5', 'futures slope too steep', exit when |z| < 0.5), but its leg words ('sell the deferred pack and buy the front pack' on z > 1.5) would profit only if the futures slope steepens further: selling deferred futures gains when deferred rates rise. The two cannot both hold. Ruling: H1 and the secondaries trade the fade: z > 1.5 -> buy the deferred pack (k = 13..20) and sell the front pack (k = 5..8); z < -1.5 the opposite. The literal leg words are the XLEGS sensitivity (its gross is minus H1's).
- **R8** sizing and P&L: each pack is one leg of USD 3k DV01 (equal contracts per leg: 15 per deferred contract, 30 per front contract at USD 25 per bp; DV01-neutral). Leg P&L = side x -(mean rate change of its contracts) in rate bp per USD 3k DV01; a trade's P&L is the sum of its two legs (bp per USD 3k DV01 per leg). Marked to market at each master session where all 12 legs settle; a session with a missing leg is spanned by the next complete one.
- **R9** state machine: one position at a time. Flat on decision session d with |z_d| > entry -> enter at the next master session where all 12 legs settle (up to 5 sessions). Held: exit at the next settlement after the first session m >= entry with finite |z_m| < exit, or at the 20th master session after entry (time stop), whichever is first; an opposite-sign z beyond the entry threshold does not close or reverse the trade (counted). After an exit at x a new decision may come from session x on. A trade whose exit would fall after the last readable date is dropped and counted.
- **R10** z: z_d = (e_d - mean) / sd of the previous 252 finite residuals (sessions strictly before d, ddof 1), whatever the source root (the GE -> SR3 switch is not restarted; the residual gap between roots before the switch is reported).
- **R11** costs: tick-v1 per contract on every leg: one tick of the contract on the order date plus USD 2.50 per contract per round trip, half per order side; a pack's cost is the mean over its contracts, in rate bp per USD 3k DV01 per leg. Stress: one full tick per side plus the same fee. Cost booked half at the entry settlement and half at the exit settlement.
- **R12** statistics: trades belong to the window of their entry session; a window's daily series covers its sessions plus its trades' exit sessions (flat = 0). Floored daily t = mean / max(iid SE, Newey-West lag 10 SE, lag 21 SE). Holm within the card across H1, S1, S2 per window (two-sided normal p of the floored t); sensitivities X* are not arms of the card and are not in Holm.
- **R13** gates: L0 on development (floored t >= 2, 2 of 3 sub-periods 2010-12 / 2013-15 / 2016-18 with net > 0, gross >= 3x round trip, validation MDE = 2 x sd per trade / sqrt(4 x dev trades per year) <= development mean net, at least 100 trades); batch 16 admission (dev and val net > 0, dev floored t >= 1, daily mean without the 5 best days > 0 in both, top calendar-year share <= 40% dev and <= 60% val, daily correlation with the EOM-1 proxy (long ZN into the last three sessions of each month, harness 15:00 marks) < 0.3 on pooled dev + val); recent net > 0; daily correlation with CLOCKWF-1's 2019-2024 full book (frozen machine, sha256 checked) < 0.3. The card passes only if H1 passes all of them.

Sensitivities (reported, not arms of the card, not in Holm): `XLEGS` the card's literal leg words (sell deferred, buy front on z > 1.5); `XSAME` execution at the same 15:00 settlement as the signal; `XLIT` sigma = price IV x 7y par yield (literal product); `XGSWLAG` GSW row by its publication lag (available_at <= 15:00 of the session).

## Results (computed after the rulings above)

Code sha256 `d799e2e83054280d...`; latest date loaded 2024-12-31 (every input, CLOCKWF-1's included). 3670 master sessions (3022 GE, 648 SR3); e defined on 3669; first z on 2011-06-07. Per-trade means in rate bp per USD 3k DV01 per leg (two legs). Round trip at tick-v1 = 1.2 bp a trade (both legs; every contract of k = 5..20 has a 0.005 tick in 2010-2024). Stress = one tick per side. Holm p: two-sided, H1/S1/S2 per window.

| arm | window | trades | mean hold (sessions) | gross bp | net bp | floored t | gross / RT | net, stress | t, stress | Holm p |
|---|---|---|---|---|---|---|---|---|---|---|
| H1 | development | 67 | +12.7 | -0.97 | -2.17 | -1.38 | -0.81 | -3.17 | -2.00 | +0.338 |
| H1 | validation | 45 | +9.2 | -2.93 | -4.13 | -2.18 | -2.44 | -5.13 | -2.69 | +0.088 |
| H1 | recent | 17 | +10.2 | +8.14 | +6.94 | +1.65 | +6.78 | +5.94 | +1.42 | +0.295 |
| S1 | development | 41 | +14.9 | -3.03 | -4.23 | -1.66 | -2.53 | -5.23 | -2.04 | +0.290 |
| S1 | validation | 22 | +9.0 | -0.11 | -1.31 | -0.46 | -0.09 | -2.31 | -0.81 | +0.748 |
| S1 | recent | 13 | +9.6 | +6.09 | +4.89 | +1.08 | +5.07 | +3.89 | +0.86 | +0.295 |
| S2 | development | 73 | +12.2 | -0.27 | -1.47 | -0.99 | -0.22 | -2.47 | -1.65 | +0.338 |
| S2 | validation | 41 | +10.7 | -0.83 | -2.03 | -0.89 | -0.69 | -3.03 | -1.33 | +0.748 |
| S2 | recent | 20 | +10.3 | +7.91 | +6.71 | +1.54 | +6.59 | +5.71 | +1.31 | +0.295 |

### Gates

| arm | dev sub-periods net (2010-12 / 2013-15 / 2016-18) | L0 gates failed | val MDE vs dev net | batch 16 checks failed | recent net > 0 | corr EOM-1 proxy (dev+val) | corr CLOCKWF-1 2019-2024 | all gates |
|---|---|---|---|---|---|---|---|---|
| H1 | +1.11 / -3.90 / -1.59 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean, trades_ge_100 | +4.81 vs -2.17 | dev_net_gt_0, val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.034 | +0.039 | False |
| S1 | -0.28 / -6.93 / -2.21 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean, trades_ge_100 | +7.25 vs -4.23 | dev_net_gt_0, val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.035 | +0.025 | False |
| S2 | +1.91 / -4.38 / -0.60 | t_ge_2, subperiods_2_of_3, gross_ge_3x_rt, val_mde_le_dev_mean, trades_ge_100 | +4.32 vs -1.47 | dev_net_gt_0, val_net_gt_0, dev_t_ge_1, dev_ex_best5_gt_0, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | -0.001 | -0.015 | False |

Card pass: **False**.

### Direction split and exits (net bp per trade)

| arm | window | flattener fade (z > +1.5) n, net | steepener fade (z < -1.5) n, net | exits by z | trades that saw an opposite |z| > entry |
|---|---|---|---|---|---|
| H1 | development | 32, -4.23 | 35, -0.30 | +0.55 | 0 |
| H1 | validation | 23, -2.10 | 22, -6.25 | +0.76 | 4 |
| H1 | recent | 9, +11.95 | 8, +1.30 | +0.76 | 0 |
| S1 | development | 22, -6.29 | 19, -1.84 | +0.49 | 0 |
| S1 | validation | 12, -2.83 | 10, +0.51 | +0.68 | 2 |
| S1 | recent | 7, +7.74 | 6, +1.56 | +0.77 | 0 |
| S2 | development | 30, -2.66 | 43, -0.64 | +0.58 | 1 |
| S2 | validation | 27, -0.77 | 14, -4.45 | +0.66 | 4 |
| S2 | recent | 9, +10.29 | 11, +3.77 | +0.75 | 1 |

Trades dropped because the exit would fall after 2024-12-31: H1 1, S1 0, S2 1.

### Residual e and convexity term C (bp, per session)

| window | e mean | e sd | C mean | C sd | e without C mean | e without C sd | C literal (XLIT) mean | sd of daily change of S_fut - S_fwd | share of sessions with abs z > 1.5 |
|---|---|---|---|---|---|---|---|---|---|
| development | -11.53 | +17.45 | +5.00 | +2.57 | -6.55 | +18.12 | +0.09 | +5.16 | +0.25 |
| validation | -8.52 | +11.34 | +5.23 | +4.60 | -3.29 | +9.95 | +0.14 | +5.95 | +0.21 |
| recent | -6.61 | +11.56 | +10.21 | +3.07 | +3.60 | +11.74 | +0.62 | +8.24 | +0.20 |

Root gap at the switch (R10): over the last 60 GE sessions before 2022-06-06, e from SR3 minus e from GE = +0.35 bp (sd +1.01), small against the 11-17 bp sd of e, so not restarting z at the switch is harmless.

### Sensitivities (not arms of the card, not in Holm)

| sensitivity | window | trades | gross bp | net bp | floored t | net, stress |
|---|---|---|---|---|---|---|
| XLEGS (the card's literal leg words (sell deferred, buy front on z > 1.5)) | development | 67 | +0.97 | -0.23 | -0.14 | -1.23 |
| XLEGS (the card's literal leg words (sell deferred, buy front on z > 1.5)) | validation | 45 | +2.93 | +1.73 | +0.91 | +0.73 |
| XLEGS (the card's literal leg words (sell deferred, buy front on z > 1.5)) | recent | 17 | -8.14 | -9.34 | -2.19 | -10.34 |
| XSAME (execution at the same 15:00 settlement as the signal) | development | 67 | -0.69 | -1.89 | -1.18 | -2.89 |
| XSAME (execution at the same 15:00 settlement as the signal) | validation | 45 | -3.48 | -4.68 | -2.40 | -5.68 |
| XSAME (execution at the same 15:00 settlement as the signal) | recent | 17 | +4.74 | +3.54 | +0.85 | +2.54 |
| XLIT (sigma = price IV x 7y par yield (literal product)) | development | 73 | -0.38 | -1.58 | -1.06 | -2.58 |
| XLIT (sigma = price IV x 7y par yield (literal product)) | validation | 40 | -0.89 | -2.09 | -0.89 | -3.09 |
| XLIT (sigma = price IV x 7y par yield (literal product)) | recent | 20 | +8.38 | +7.18 | +1.66 | +6.18 |
| XGSWLAG (GSW row by its publication lag (available_at <= 15:00 of the session)) | development | 56 | -0.85 | -2.05 | -1.15 | -3.05 |
| XGSWLAG (GSW row by its publication lag (available_at <= 15:00 of the session)) | validation | 42 | +0.68 | -0.52 | -0.25 | -1.52 |
| XGSWLAG (GSW row by its publication lag (available_at <= 15:00 of the session)) | recent | 13 | +10.19 | +8.99 | +1.41 | +7.99 |

### Verdict of screen N

**SR3CVX-1 fails at L0** (H1 decides; no arm passes Holm in any window).

- **H1** (fade, thresholds 1.5/0.5): development 67 trades, mean hold 12.7 sessions, gross -0.97 bp,
  net -2.17 bp a trade, floored t -1.38; validation 45 trades, net -4.13 bp, t -2.18; recent 17
  trades, net +6.94 bp, t 1.65. Gross does not cover the 1.2 bp round trip in development or
  validation. Sub-periods are positive only in 2010-12. It fails every L0 gate and every batch 16
  check except the EOM-1 correlation. Only recent is positive, on 17 trades.
- **S1** (2.0/0.5) and **S2** (no convexity term) tell the same story: development and validation
  are negative, recent is positive. Dropping C (S2) or making it about zero (XLIT) changes little.
  The z-scored residual is driven by S_fut - S_fwd. C varies slowly (sd 2.6-4.6 bp against 11-17
  bp for e).
- **Direction (R7).** The card's literal leg words (XLEGS) are the mirror image: development net
  -0.23 (t -0.14), validation +1.73 (t 0.91), recent -9.34 (t -2.19). Neither direction has a
  development edge, so the ruling does not decide the verdict. Screen M should still compare the
  sign convention when reconciling.
- **Timing.** Execution at the same settlement (XSAME) and the GSW row by its real publication lag
  (XGSWLAG) leave development negative too.
- Correlations are near zero with the CLOCKWF-1 2019-2024 book (+0.04) and with the EOM-1 proxy
  (+0.03).
