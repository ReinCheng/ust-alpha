# L0 batch 30 screen (Claude): NOWCPI-0..3 and CTACRD-1 H1

Binding cards: `research/signals/L0/batch_2026-12-08_b30_nowcast.md` and, for C1,
`batch_2026-12-08_b26_scout.md` card L3. Run id `claude-r0-20261208`, cost `desk-v1`, extract
`data/studies/l0b30/`. Code: `run_b30.py`; tests: `test_run_b30.py`.

## Rulings (written 2026-12-08 14:15 New York, before any return was computed)

The card file is silent on these points. Each ruling is fixed before the first run.

1. **Time.** `ts` is the bar's start in UTC. It is converted to New York time with `zoneinfo`, so
   daylight saving is handled. "The HH:MM close" is the close of the bar that starts one minute
   earlier (08:29 close = bar 08:28; 08:44 close = bar 08:43; 15:00 close = bar 14:59), on the
   session's own New York calendar day.
2. **Missing bars.** The named bar must exist. There is no fallback to an earlier bar. A trade
   whose entry, exit or reaction-start bar is missing is dropped and counted.
3. **Front contract.** The extract has no `is_front` column. Every row is the front contract by
   volume (MANIFEST), and each session holds one contract (checked in the run). Entry and exit must
   be the same contract.
4. **Early close.** No sessions table is in the extract. A session is an early close when its last
   bar starts before 15:00 New York.
5. **Roll day.** `rolled` is true in `rolls.parquet` for the traded root (ZN, or ZT for N1 S2).
6. **FOMC days.** Rows of kind `statement` and `unscheduled_statement`.
7. **Two-session trades** (N1 S1, N3). Both sessions the trade touches must pass every exclusion.
   "Next session" and "session before" are the neighbouring sessions with bars of the traded root.
8. **Units.** Gross yield bp = side x 10^4 x (exit / entry - 1) / D, with D = ZT 1.9, ZF 4.5,
   ZN 6.3, ZB 15 (REL-1). This is bp of yield per USD 3k DV01. Net = gross minus two desk-v1 orders
   at USD 3k DV01, from the extract's `desk_cost.toml` through `ustalpha.eval.desk_cost`.
9. **CPI events.** One event per release date with both a `cpi` and a `core_cpi` row. The window is
   set by the release date. Nowcast cards start on 2013-09-01 in development.
10. **Nowcast timing for N0-N2.** The nowcast is the last vintage of the target month and measure
    dated strictly before the release date. It is rebuilt from the vintages file and must equal
    `nowcast_pct` in the releases file (the run stops otherwise).
11. **Nowcast timing for N3.** At the 15:00 close of session P, the nowcast is the latest vintage
    dated on or before P. This assumes the Cleveland Fed's daily update is public by 15:00 New York
    (it is normally out in the late morning; this was not checked offline). As information only, the
    same rule with the vintage dated strictly before P is reported (`NOWCPI-3/D1/lag`). The trend
    is the mean `actual_pct` of the three previous CPI releases in the file. With fewer than three,
    the event is skipped (the first three releases).
12. **Signs and thresholds.** Thresholds are inclusive and apply to the unrounded values as given.
    A hot core implies a yield rise, so a ZN price fall. N2 "disagree" = the ZN 08:29-08:44 price
    return has the same sign as `s_core` and is nonzero. "Agree" = the opposite sign, nonzero. A
    zero reaction is in neither.
13. **N0.** OLS of the ZN 08:29-08:44 yield change (bp, -10^4 x price return / 6.3) on a constant,
    `s_core` and `s_head`. All eligible CPI days in the window are used, with no size filter. The
    same day exclusions apply. HC1 errors. Usable if, in development, the `s_core` coefficient is
    positive with HC1 t >= 2, or R^2 >= 0.10.
14. **t statistics.** Event cards have one trade per event and no overlap, so t is the iid t of the
    per-trade net. C1 uses the floored SE max(iid, NW lag 10, NW lag 21) on the daily net of all ZN
    marked sessions in the window (flat days are zero). C1's per-trade iid t is also given.
15. **L0 gates** (PROCESS section 1, development only). t >= 2; net mean > 0 in at least 2 of the 3
    sub-periods 2010-06-07..2012, 2013-15 and 2016-18 (the nowcast cards have no 2010-12 events, so
    they need both other periods); mean gross >= 3 x the round trip; validation MDE = 2.0 x sd(net
    per trade) / sqrt(4 x development trades per year) <= development mean net. Under 100
    development trades the card is marked underpowered. If it then passes every gate, the verdict is
    "pass, underpowered: review", not a pass to L1.
16. **Book admission** (batch 16 plus the batch 26 recent rule). Daily series: each trade's net
    booked on its exit session, zero on other ZN marked sessions (C1: daily mark-to-market). Checks:
    mean > 0 in development and validation; development t >= 1 (the ruling 14 t); mean without the
    five best days > 0 in both; largest calendar-year share <= 40% (development) and <= 60%
    (validation); correlation with an EOM-1 H1 proxy < 0.3 on pooled development and validation
    sessions (the larger of booked-vs-booked and the series vs EOM-1 daily mark-to-market; fewer
    than 250 shared sessions fails); recent mean > 0 and recent mean without the five best days > 0.
    The EOM-1 proxy is built from the same ZN 15:00 closes: long ZN over the last three marked
    sessions of each month. A pass of N1 or N2 is flagged "proxy failed" if N0 fails.
17. **C1 (CTACRD-1 H1).** The b26 rulings R2-R6 and R12 are kept; only the input changes. ZN marks
    are the 15:00 closes; a session without one has no mark. Daily returns stay inside one contract;
    the return of a roll session is zero. A Monday with a mark decides; its features use marks up to
    the last marked session before it. The COT report used is the latest whose release
    (`cot_release_date`, 15:30 New York) is at or before Monday 15:00. Share = (non-commercial long -
    non-commercial short) / open interest, code 043602. zc uses the trailing 156 reports including
    the current one (ddof 1). Hold 10 marked sessions; a new trigger restarts the hold and its side
    wins. A position held through a roll earns nothing on the roll session and pays one extra round
    trip. One continuous path runs from 2010 to 2024; a trade belongs to the window of its entry
    session; a position still open on the last session of 2024 is closed there.
18. **Secondaries.** Holm over each card's arms per window (two-sided normal p of t), for
    information. Diagnostics (N1 headline surprise, N3 lagged vintage) are logged as `D` rows and
    decide nothing.
19. **Window edges.** Event trades belong to the window of the release date. An N1 S1 exit may fall
    in the next window. Nothing after 2024-12-31 exists or is read.

## Data checks

- 136 CPI releases with a nowcast: 64 in development (2013-09..2018-12), 48 in validation, 24 in
  recent. This matches the card file.
- Every nowcast was rebuilt from the vintages file and equals the releases file. Every release
  date to 2022 is in the BLS CPI calendar.
- CPI fell on an FOMC statement day 10 times (7 in development). Those days are excluded.
- No Monday in any window lacked a released COT report.

## Results

Units: bp of yield per trade at USD 3k DV01, net of desk-v1 (two orders). Cells: trades, net bp
per trade (t). Event cards use the iid t per trade (ruling 14). C1 uses the floored daily t.

| arm | development | validation | recent | dev gross | L0 | book |
|---|---|---|---|---|---|---|
| NOWCPI-1/H1/zn | 26, -1.12 (-2.01) | 35, +1.05 (+1.09) | 11, +1.47 (+0.84) | -1.06 | fail | no |
| NOWCPI-1/S1/next | 21, -0.15 (-0.18) | 33, +1.70 (+1.07) | 11, -2.26 (-0.78) | -0.10 | fail | no |
| NOWCPI-1/S2/zt | 25, -0.23 (-0.65) | 35, +1.32 (+1.59) | 11, +0.94 (+0.59) | -0.20 | fail | no |
| NOWCPI-1/D1/head (diag.) | 22, -0.24 (-0.56) | 33, +0.08 (+0.08) | 17, -0.08 (-0.05) | -0.18 | - | - |
| NOWCPI-2/H1/fade | 5, -2.79 (-1.49) | 11, +2.26 (+1.15) | 4, -1.43 (-0.37) | -2.73 | fail | no |
| NOWCPI-2/S1/agree | 20, -0.64 (-1.19) | 24, +0.49 (+0.45) | 7, +3.12 (+1.96) | -0.59 | fail | no |
| NOWCPI-3/H1/pre | 32, -0.95 (-1.66) | 36, -2.54 (-1.97) | 14, +2.95 (+1.17) | -0.89 | fail | no |
| NOWCPI-3/S1/core | 11, -1.23 (-1.20) | 23, -2.13 (-1.20) | 13, +0.13 (+0.05) | -1.17 | fail | no |
| NOWCPI-3/D1/lag (diag.) | 32, -0.95 (-1.66) | 36, -2.54 (-1.97) | 14, +2.95 (+1.17) | -0.89 | - | - |
| CTACRD-1/H1/fade10 | 13, +2.69 (+0.70) | 3, -56.34 (-1.77) | 2, +3.96 (+0.15) | +2.76 | fail | no |

Every card is under 100 development trades, so every card is also marked underpowered.

### N0: is the nowcast surprise a usable stand-in?

OLS of the ZN 08:29-08:44 yield change (bp) on the two surprises (percentage points), HC1 t in
brackets.

| window | days | const | s_core | s_head | R^2 | corr(s_core, s_head) |
|---|---|---|---|---|---|---|
| development | 56 | +0.25 (0.91) | +14.81 (2.43) | +6.64 (1.51) | 0.36 | 0.65 |
| validation | 45 | -0.72 (-0.78) | -3.46 (-0.56) | +16.79 (1.94) | 0.23 | 0.87 |
| recent | 23 | +1.64 (0.91) | +10.04 (0.50) | +21.25 (1.47) | 0.22 | 0.70 |

The proxy passes in development on both tests: the core coefficient has the right sign with t 2.43,
and R^2 is 0.36. So N1 and N2 carry no "proxy failed" flag. The proxy is weaker later. In
validation the headline surprise carries the move and the core coefficient turns negative. The two
surprises are highly correlated there (0.87), so they are hard to separate.

### N1: drift after CPI in the direction of the core surprise

- H1 loses in development (-1.12 bp, t -2.01). That t has the wrong sign. Both sides lose (long
  10 trades -1.62 bp, short 16 trades -0.80 bp). Four of five development years lose.
- Validation and recent are positive (+1.05 and +1.47 bp) but not significant. Without the five
  best trades both turn negative. In validation 2019 alone is 42% of net.
- S1 (exit next day) and S2 (ZT) also lose in development. The headline surprise in place of core
  earns nothing anywhere.
- Split of H1 trades by the first reaction (08:29-08:44 move): agreeing days 20 trades, -0.64 bp in
  development; disagreeing days 5 trades, -2.79 bp. This is N2 by another name.
- Holm p of H1 in development: 0.13 (two-sided; the sign is wrong).

### N2: the model disagrees with the first reaction

- Only 5 development trades on disagreeing days (the card expected 25-35). Too few events, as the
  card allowed. They lose (-2.79 bp).
- Validation is positive (+2.26 bp, 11 trades, t 1.15), and 2022 is 69% of it. Recent loses.
- S1 (agreeing days) loses in development and earns in recent (+3.12 bp, t 1.96, 7 trades).

### N3: the nowcast gap before the release

- H1 loses in development (-0.95 bp, t -1.66) and validation (-2.54 bp, t -1.97). Recent is
  positive (+2.95 bp, 14 trades), but 4 long trades carry it and the rest lose.
- The premise fails. The gap g (nowcast minus the three-release trend) does not predict the
  headline surprise: correlation -0.11 in development, -0.11 in validation, -0.38 in recent. Its
  sign matches the surprise sign on only 44-46% of releases. For core the correlation is about 0.
- Using the vintage dated strictly before the entry day changes no trade.

### C1: CTACRD-1 H1 (fade trend and crowded positioning)

| window | Mondays | signals (long) | trades | net bp/trade | floored t | iid t per trade |
|---|---|---|---|---|---|---|
| development | 402 | 17 (9) | 13 | +2.69 | 0.70 | 0.95 |
| validation | 188 | 5 (5) | 3 | -56.34 | -1.77 | -4.43 |
| recent | 93 | 3 (3) | 2 | +3.96 | 0.15 | n/a |

- Signals are rare: one in about 24 Mondays in development. A signal on a Monday already in a hold
  restarts it, so signals exceed trades.
- Development net is positive (+2.69 bp per trade, 12 of 13 trades in 2016-18) but not
  significant. 2016 is 98% of development net. Without the five best trades it is negative.
- Gross clears 3x the round trip; t, the sub-period signs and the MDE do not.
- All three validation trades are longs in 2022 (fading a crowded short in a falling market). They
  lose a combined 169 bp.

## Verdicts

- **L0:** no card passes. All are underpowered (under 100 development trades). NOWCPI-1 H1 is
  significant with the wrong sign in development.
- **Book admission:** no card is a book candidate. Every card fails development t >= 1 and the
  development mean without the five best days. Correlations with the EOM-1 proxy are all near zero
  (|r| < 0.07).
- **N0:** the nowcast surprise is a usable stand-in in development (core t 2.43, R^2 0.36), weaker
  after 2019. The trading cards fail on their own merits, not because the proxy failed.
- **What was learned:** the CPI surprise is priced within 15 minutes. Nothing drifts after 08:44 in
  the direction of the nowcast surprise. The nowcast does not foresee the sign of the surprise.
  CTACRD-1 fires too rarely in Treasuries to test (18 trades in 14.5 years).
