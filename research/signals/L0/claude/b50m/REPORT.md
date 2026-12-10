# L0 batch 50, screen M (Claude): SR3CVX-1

Binding: `research/signals/L0/batch_2026-12-10_b50_advisers2.md` (card SR3CVX-1 and common rules), the
"Common rules" of `research/signals/L0/batch_2026-12-08_b31_clocks.md` and PROCESS section 1 and 3
(`tick-v1` for STIR). Run id `claude-r0-20261210`. Code `run_b50m.py`, tests `test_run_b50m.py`. This
build was written without reading any other batch 50 build. Reproduce from the repository root:

    uv run --locked python research/signals/L0/claude/b50m/run_b50m.py
    uv run --locked pytest research/signals/L0/claude/b50m/test_run_b50m.py

Everything below is an aggregate: no price level and no cost parameter. Units: rate bp per USD 3k
DV01 per leg; a trade's P&L is the sum of its two legs (front pack 5-8 and deferred pack 13-20).

## 1. Rulings (written before any return was computed)

The same text is the `RULINGS` block of `run_b50m.py`, copied into `results.json`. Arms: H1 (enter
|z| > 1.5, exit |z| < 0.5 or 20 sessions, convexity per R7), S1 (thresholds 2.0 / 0.5), S2 (C = 0).
Sensitivities (not arms, not in Holm, logged): H1siglit (the card's literal sigma = IV x y7),
H1legslit (the card's literal leg wording, the mirror of H1), H1samemark (entry at the signal's own
settlement, not implementable), H1gswlag (GSW row by publication time).

- **R1** seal and windows: nothing dated 2025-01-01 or later is read. The STIR strip and the ZN option-IV table are filtered on trade date (and hive year) inside the query; the GSW CSV is streamed line by line and rows dated after 2024-12-31 are dropped before parsing; the ZN marks (EOM proxy) are read through the harness cut at the recent window's end. Every input passes guard() and results.json records the latest date loaded. Windows by the trade's signal session: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024.

- **R2** roots and sessions: the signal session calendar is the GE quarterly settlement dates before 2022-06-06 and the SR3 quarterly settlement dates from 2022-06-06 (the card's switch; the repo's STIR_SWITCH). 'Sessions' (z window, 20-session stop) count this calendar.

- **R3** 15:00 mark: the CME daily settlement of each contract (strip settle_px, as rate_pct = 100 - price); GE and SR3 settle on the trade at 14:00 Chicago = 15:00 New York, the harness's STIR mark. A settlement is public only from the strip's available_at (17:00 UTC the next calendar day), so the signal of session d is traded at the settlement of the next session d+1 (batch 16 engine: the first 15:00 mark strictly after the input is public). Exits use the same one-session lag. Entering at the signal's own settlement is reported as a sensitivity (H1samemark), not implementable.

- **R4** contract index k: k = the strip's forward_position (live quarterly contracts whose reference period has not started, ranked nearest first; this excludes the accruing SR3 stub and aligns GE k with SR3 k at the switch). k is re-ranked every session, so after a quarterly expiry the contract that was k becomes k-1. The signal of session d uses d's ranking; a trade holds the 12 contracts (k = 5-8 and 13-20 on the signal session) fixed by contract key until exit and is never re-ranked or rolled. A session where any of the 12 has no settlement has no e (no entry, no exit test; the stop still counts).

- **R5** maturities: on session d, T1 and T2 of contract k = (reference_start - d) and (reference_end - d) in days / 365.25 (strip reference dates, third Wednesday to third Wednesday).

- **R6** forward windows: GSW row g = the latest row dated strictly before d with all six Svensson parameters finite (the card: 'the previous session'; no publication lag; the sensitivity H1gswlag takes the latest row with available_at <= 15:00 New York on d, i.e. ten weekdays later). For contract k with reference window [rs, re], tau1 = (rs - g) / 365.25, tau2 = (re - g) / 365.25 and the forward = (tau2 z(tau2) - tau1 z(tau1)) / (tau2 - tau1), the mean of the GSW instantaneous forward over the contract's own window (Svensson zero z, continuously compounded). S_fwd = mean over k = 13-20 minus mean over k = 5-8, the same contracts as S_fut. No compounding or day-count conversion to the futures convention (a near-constant offset; z removes the rolling mean).

- **R7** sigma: IV = the 30-day constant-maturity ZN ATM implied vol (atm_iv_ann) of the latest valuation with available_at <= 15:00 New York on d (normally d-1's). That IV is a Black-76 futures-price vol, so the card's 'implied vol times the yield level' would give a rate vol only for a lognormal yield vol and makes C about one twentieth of its size. Ruling: the card's stated object, a normal vol in rate terms, is sigma_N = IV / D, D = modified duration of a 7-year semiannual par bond at the GSW 7-year par yield y7 (SVENPY07 of the R6 row): D = (1 - (1 + y7/2)^-14) / y7. The literal sigma = IV x y7 is the sensitivity H1siglit.

- **R8** convexity: C = 0.5 sigma_N^2 (mean over k = 13-20 of T1 T2 - mean over k = 5-8 of T1 T2), in rate bp (sigma in rate units per year, T in years).

- **R9** residual and z: S_fut = mean F_13..20 - mean F_5..8 (F = 100 - price, in bp); e = S_fut - S_fwd - C (bp). z_d = (e_d - mean) / sd (ddof 1) of e over the previous 252 sessions with an e (strictly before d); no z until 252 earlier values exist, so the first signals are in mid-2011. The z window runs across the GE->SR3 switch.

- **R10** direction: the card says 'fade' and defines F as a rate, so a too-steep futures slope (z > 1.5) is faded by a futures flattener: BUY the deferred pack (13-20) and SELL the front pack (5-8); z < -1.5 the opposite. The card's leg wording ('sell the deferred pack and buy the front pack' when z > 1.5) is that trade's mirror and would follow the move; it is reported as the sensitivity H1legslit (gross is exactly H1's with the sign flipped).

- **R11** size and P&L: each pack carries USD 3k DV01 (front 4 contracts, back 8, equal contract counts per pack, USD 25 per bp per contract): DV01-neutral. Leg P&L = side x (minus the mean rate change of its contracts, bp); a trade's gross = front leg + back leg, in bp per USD 3k DV01 per leg (USD / 3,000). Marked to market at each settlement; a held contract without a settlement keeps its last one until it has one again.

- **R12** entry and exit: one position at a time per arm. Flat on session s with |z_s| > enter (H1 1.5, S1 2.0, S2 1.5 with C = 0): enter at the settlement of s+1 (all 12 contracts marked there, else no trade). Holding, on each session j from entry with |z_j| < 0.5 (strict): exit at the settlement of j+1; otherwise exit at the settlement 20 sessions after entry. After an exit at session x, z_x may open the next trade (entry at x+1). A trade whose exit would fall after the data end is dropped (seal) and counted. Hold = sessions from entry to exit.

- **R13** the switch: a GE trade keeps its GE contracts to its exit (GE settles to 2023-06); trades signalled from 2022-06-06 use SR3 contracts.

- **R14** costs: tick-v1 per contract per leg (PROCESS 3): each order side of a leg = mean over its contracts of half (one tick of that contract on the order date + USD 2.50 / USD 25), via ustalpha.screen.marks.stir_outright_order_cost_bp; never printed. Round trip = entry and exit sides of both legs. Stress: one extra tick per side (tick_multiple 2).

- **R15** daily series and statistics: the daily net is booked on calendar sessions (MTM pieces, entry-side cost on the entry session, exit-side cost on the exit session); a trade belongs to the window of its signal session; a window's series covers its sessions plus its trades' later sessions; flat = 0. Floored t = mean / max(iid SE, Newey-West lag 10, lag 21) of the daily net. Validation MDE = 2 sd(net per trade) / sqrt(4 x development trades per year).

- **R16** L0 pass (H1, development): floored t >= 2, net > 0 in 2 of 3 sub-periods (2010-12, 2013-15, 2016-18, by signal date), mean gross >= 3x mean round trip, validation MDE <= development net, at least 100 trades (batch 31).

- **R17** batch 16 admission: development and validation net per trade > 0, development floored t >= 1, daily mean without the five best days > 0 in both, top calendar-year share <= 40% (development) and <= 60% (validation), daily correlation with the EOM-1 proxy (long ZN into the last three sessions of each month, harness 15:00 marks) < 0.3 on development + validation pooled (ZN calendar, flat = 0); plus recent net > 0 (batch 31).

- **R18** CLOCKWF-1: daily correlation of each arm's full daily net with the CLOCKWF-1 full-book daily net, test years 2019-2024, rebuilt by the frozen machine (b42_recon, sha-checked), on the CLOCKWF-1 calendar (my series reindexed, flat = 0). A pass needs < 0.3.

- **R19** Holm within the card across H1, S1, S2 per window (two-sided normal p of the floored t). H1 alone decides; sensitivities are reported, logged, not in Holm.

- **R20** post-pass: --post-pass-read is refused unless results.json records an H1 pass (all_gates_pass); it loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only.

## 2. Results (computed after section 1)

Rate bp per USD 3k DV01 per leg (a trade = front leg + deferred leg); `tick-v1` per contract per leg;
stress = one extra tick per side. Floored t = mean / max(iid, NW 10, NW 21 SE) of the daily net.
Trades are assigned to the window of their signal session.

### Arms (Holm within the card, per window)

| arm | window | trades | mean hold (sessions) | gross | net | floored t | gross/RT | net at stress | Holm p |
|---|---|---|---|---|---|---|---|---|---|
| H1 | development | 67 | 12.7 | -0.97 | -2.17 | -1.38 | -0.8 | -3.17 | 0.338 |
| H1 | validation | 45 | 9.2 | -2.93 | -4.13 | -2.18 | -2.4 | -5.13 | 0.088 |
| H1 | recent | 17 | 10.2 | +8.14 | +6.94 | +1.65 | +6.8 | +5.94 | 0.295 |
| S1 | development | 41 | 14.9 | -3.03 | -4.23 | -1.66 | -2.5 | -5.23 | 0.290 |
| S1 | validation | 22 | 9.0 | -0.11 | -1.31 | -0.46 | -0.1 | -2.31 | 0.748 |
| S1 | recent | 13 | 9.6 | +6.09 | +4.89 | +1.08 | +5.1 | +3.89 | 0.295 |
| S2 | development | 73 | 12.2 | -0.27 | -1.47 | -0.99 | -0.2 | -2.47 | 0.338 |
| S2 | validation | 41 | 10.7 | -0.83 | -2.03 | -0.89 | -0.7 | -3.03 | 0.748 |
| S2 | recent | 20 | 10.3 | +7.91 | +6.71 | +1.54 | +6.6 | +5.71 | 0.295 |

| arm | development net by sub-period (2010-12 / 2013-15 / 2016-18) | L0 | validation MDE | batch 16 | recent net > 0 | EOM-1 corr | CLOCKWF-1 corr 2019-24 | all gates |
|---|---|---|---|---|---|---|---|---|
| H1 | +1.11 / -3.90 / -1.59 | fail (every gate) | 4.81 | not admitted | yes | +0.034 | +0.039 | no |
| S1 | -0.28 / -6.93 / -2.21 | fail (every gate) | 7.25 | not admitted | yes | +0.035 | +0.025 | no |
| S2 | +1.91 / -4.38 / -0.60 | fail (every gate) | 4.32 | not admitted | yes | -0.001 | -0.015 | no |

Every L0 gate fails for every arm: development net and gross are negative, one sub-period of three
is positive (H1, S2) or none (S1), gross is below the round trip, the validation MDE exceeds the
(negative) development mean, and each arm has fewer than 100 development trades (the first z needs
252 earlier sessions, so development trading starts mid-2011). Batch 16 admission fails on every
check except the EOM-1 correlation. About 42-51% of development trades end at the 20-session stop
(23-34% in validation and recent), so the residual often does not revert within a month. One H1 trade open at the
data end was dropped (seal); no entry lacked marks and no exit used a stale settlement.

By side (H1 net per trade): after a too-steep z (futures flattener) development -4.23 (32 trades),
validation -2.10 (23), recent +11.95 (9); after a too-flat z (steepener) -0.30 (35), -6.25 (22),
+1.30 (8). The recent gain is one year: 2023 carries 103% of recent net (10 trades), 2024 is
slightly negative (7 trades). With 17 trades and floored t 1.65 it is not evidence.

### Sensitivities (not arms, not in Holm; logged as trials)

| variant | window | trades | mean hold | gross | net | floored t | gross/RT | net at stress |
|---|---|---|---|---|---|---|---|---|
| H1siglit (sigma = IV x y7, literal) | development | 73 | 12.1 | -0.38 | -1.58 | -1.06 | -0.3 | -2.58 |
| | validation | 40 | 11.0 | -0.89 | -2.09 | -0.89 | -0.7 | -3.09 |
| | recent | 20 | 9.8 | +8.38 | +7.18 | +1.66 | +7.0 | +6.18 |
| H1legslit (literal leg wording, the mirror) | development | 67 | 12.7 | +0.97 | -0.23 | -0.14 | +0.8 | -1.23 |
| | validation | 45 | 9.2 | +2.93 | +1.73 | +0.91 | +2.4 | +0.73 |
| | recent | 17 | 10.2 | -8.14 | -9.34 | -2.19 | -6.8 | -10.34 |
| H1samemark (entry at the signal's own settlement) | development | 71 | 12.4 | -0.82 | -2.02 | -1.24 | -0.7 | -3.02 |
| | validation | 45 | 9.2 | -3.83 | -5.03 | -2.54 | -3.2 | -6.03 |
| | recent | 17 | 10.6 | +4.38 | +3.17 | +0.75 | +3.6 | +2.17 |
| H1gswlag (GSW row by publication time) | development | 56 | 12.2 | -0.85 | -2.05 | -1.15 | -0.7 | -3.05 |
| | validation | 42 | 7.7 | +0.68 | -0.52 | -0.25 | +0.6 | -1.52 |
| | recent | 13 | 10.5 | +10.19 | +8.99 | +1.41 | +8.5 | +7.99 |

None passes L0. The literal leg wording (R10) is the mirror of H1: it fails development (net -0.23,
t -0.14, gross 0.8x the round trip) and loses in recent (t -2.19), so the direction ruling does not
decide the verdict. The literal sigma makes C about 1/50 of the R7 term (below), so H1siglit is close
to S2 (C = 0); both fail.

### The residual e and the convexity term C (mean, sd over sessions, bp)

| series | development | validation | recent |
|---|---|---|---|
| e, H1 (C per R7) | -11.53, 17.45 | -8.52, 11.34 | -6.61, 11.56 |
| e, S2 (C = 0) = S_fut - S_fwd | -6.55, 18.12 | -3.29, 9.95 | +3.60, 11.74 |
| C per R7 (sigma_N = IV / D) | 5.00, 2.57 | 5.23, 4.60 | 10.21, 3.07 |
| C literal (sigma = IV x y7) | 0.09, 0.07 | 0.14, 0.26 | 0.62, 0.20 |
| sigma_N (bp a year) | 80.2, 19.7 | 78.4, 31.7 | 117.0, 16.3 |

3,670 signal sessions, 3,669 with e (the first has no earlier GSW row); no session lacked one of the
12 contracts. The C of R7 is the size expected from a Ho-Lee adjustment at years 2-5; it moves e by
its level more than its timing (S2 and H1 trade similar dates).

## 3. Verdict

**SR3CVX-1 fails L0 (H1 and both secondaries) and is not admitted to the book.** Development net
-2.17 bp per trade (t -1.38, gross below the round trip), validation -4.13 (t -2.18); only recent
(2023, 17 trades) is positive. The CLOCKWF-1 correlation is low (0.04) but irrelevant without an
edge. No post-pass read is allowed (`--post-pass-read` is refused: results.json records no H1 pass),
and none was run.

Data loaded: latest date 2024-12-31 for every input (`results.json` `loaded`).
