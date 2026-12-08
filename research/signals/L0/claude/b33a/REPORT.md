# L0 batch 33, screen A (Claude): SQZ-1 and FOMCSTIR-1

Run id `claude-r0-20261208`. Binding text: `research/signals/L0/batch_2026-12-08_b33_twins.md`,
`research/ideas/gap_scan_2026-12-08/CARDS_round2.md` (Rank 1, Rank 3, section 2) and the common
rules of `research/signals/L0/batch_2026-12-08_b31_clocks.md`. Screen B's folder was not read.

## Rulings (written 2026-12-08 before any return of either card was computed)

Only calendars, contract definitions, column names and row counts had been looked at when these
were written. Where the binding text is silent, these rulings decide.

### Common

1. **Seal.** SQZ-1 reads nothing dated on or after 2023-01-01: the ROLL-2 study extract (its span
   ends 2022-12-02), the auction file, the SOMA lending details and `basis/v1` are filtered on
   date (partition year and row date) before loading, and its EOM-1 proxy reads development and
   validation only. ROLL-2's 2023-2026 holdout footprint stays unread, so SQZ-1 has no recent
   window. FOMCSTIR-1 reads nothing on or after 2025-01-01 (partition years up to 2024, then a
   session-date filter before loading). The run records the latest date loaded per card and the
   tests check both limits.
2. **Units.** SQZ-1: bp of yield of the front leg per unit (USD 3k DV01 of the front, the same
   contracts in the next; ROLL-2 definition 8 and its fixed durations). FOMCSTIR-1: rate bp per
   USD 3k DV01 (USD 25 per bp per GE/SR3 contract, a quarter of the DV01 in each leg); its S1 in
   ZQ at USD 41.67 per bp per contract.
3. **Event statistics.** Mean gross, cost and net per event; event-level t = mean / (sd / sqrt(n))
   and an event Newey-West t with lag max(floor(4 (n/100)^(2/9)), 2). SQZ-1 also reports the
   roll-date series (mean net of the root-rolls traded on each FND), as ROLL-2 did.
4. **Daily series and floored t.** One value per CBOT business day of the window (ROLL-2 calendar),
   zero when flat. A held position is marked to market at each session's mark (moves on a session
   without a mark land on the next marked one), and the round-trip cost is booked on the exit
   session. Several open SQZ-1 root-rolls add up. Floored daily t = mean / max(iid SE, NW lag 10
   SE, NW lag 21 SE).
5. **Years and sub-periods** are by the exit session (SQZ-1) or the statement day (FOMCSTIR-1).
   Sub-periods 2010-12, 2013-15, 2016-18.
6. **L0 gates** (PROCESS section 1, development): floored daily t >= 2.0; mean net > 0 in at least
   2 of the 3 sub-periods; mean gross >= 3 x the mean round trip; validation MDE
   (2 x sd of event net / sqrt(expected validation events = development events x 4 / 8.57)) <=
   the development mean net per event. Fewer than 100 development events is underpowered: such a
   card is reported as "pass, underpowered: review" at most and is not counted as an L0 pass.
7. **Book admission** (batch 16 plus batch 31): development and validation mean net per event > 0;
   development floored t >= 1.0; daily mean without the five best days > 0 in each window; no
   calendar year above 40% of development net or 60% of validation net (share of the sum of daily
   net); daily correlation with the EOM-1 proxy below 0.3 on development and validation pooled;
   recent mean net > 0. SQZ-1 cannot meet the last check (its recent window is the protected ROLL-2
   holdout) and cannot be a book candidate (batch 33). FOMCSTIR-1 belongs to FOMC-1's family and
   could only replace FOMC-1 in a book.
8. **EOM-1 proxy.** `ustalpha.screen.reference.eom1_mtm` (long ZN over the last three marked
   sessions of each month, net daily MTM), the library's standard proxy. The book ledger's
   exit-booked stream is not read: it holds 2023-2024 rows, which SQZ-1 may not load.

### SQZ-1

9. **Rolls, marks, trade and cost** follow ROLL-2 definitions 1-2, 5-8 and 11 through
   `ustalpha.studies.roll2` and its extract: entry at the mark M of FND-10 (listed spread C1 mark,
   else settlement spread; latest earlier business day with a mark after the previous FND), exit
   at FND-2 (latest earlier day after entry); front price P_f at entry; cost `spread-v1`, stress
   `tick-v1` on two legs. Definition 3 (the listed spread is quoted front minus next) is checked on
   development before scoring, and the sign is applied if it fails. Days with a data-quality
   `exclude` row have no listed-spread mark.
10. **Scope.** ZT, ZF, ZN, TN (rolls from 2016-02-29, when TN has definitions), ZB and UB, pooled in
    H1. One event is one traded root-roll. Windows by FND: development 2010-06-07..2018-12-31,
    validation 2019-2022.
11. **Signal time** 15:00 New York on FND-11 (ROLL-2 business-day calendar). Front open interest is
    the front instrument's value with the latest `open_interest_at` strictly before that time.
12. **CTD proxy** for FND before 2018-01-01: among notes (ZT, ZF, ZN, TN) or bonds (ZB, UB) whose
    first auction results were out before the signal time, the eligible issue with the earliest
    maturity, using the card's basket table. Remaining term is counted from the first day of the
    delivery month. Original term limits: ZT and ZF at most 5 years 3 months (2-, 3-, 4- and 5-year
    and 5-year-2-month issues); ZN any note of at most 10 years; TN original 10-year notes. Ties on
    maturity go to the higher coupon (lower duration, the cheapest to deliver below a 6% yield),
    then the lower CUSIP. For FND from 2018-01-01: the `basis/v1` survey CTD of the front contract
    (root and delivery month), from the latest survey row with `available_at` before the signal
    time. If there is none, the master proxy is used and counted.
13. **Outstanding par** is the sum of `total_accepted_usd` over the CUSIP's auctions whose results
    were out before the signal time (`results_at_utc`; when that is missing, an auction date before
    the signal date).
14. **z and position.** R = log(front OI x face / par), with face USD 200k for ZT and USD 100k for
    the others. z uses the mean and sd (ddof 1) of the same root's previous 12 defined R values,
    from rolls in the extract only, so the warm-up is spent inside development. At least 6 are
    needed. Long the spread if z >= 0.5, short if z <= -0.5, flat otherwise.
15. **FOMC exclusion** (section 2 of the cards file). A root-roll whose earned sessions (after the
    entry, up to and including the exit) contain a scheduled FOMC statement day is not traded. The
    variant without this exclusion is reported beside H1 as a sensitivity.
16. **S1 (float).** SOMA holdings come from the CTD CUSIP's latest SOMA lending row with
    `operation_date` in the 14 calendar days up to the signal date and `available_at` before the
    signal time. Float = par minus holdings. S1 is undefined (flat) without such a row or when the
    float is not positive. z uses the previous 12 defined S1 values of the root (at least 6).
17. **S2 (fee).** S2 uses the mean `wavg_fee_bp` of the CTD CUSIP's rows dated FND-15..FND-11 with
    `available_at` before the signal time. Missing fees are skipped, and the root-roll is flat if
    no fee remains. z is taken on the fee level, with the previous 12 defined values (at least 6).
17b. **Flat history.** The code had this rule from the first run, but it was written down here
    only after that run. It changes coverage, not the method. If the earlier values have an sd of zero, z is undefined and the root-roll is flat.
    This happens to fees: many CTD fees sit at the 5 bp minimum, so S2 has few defined z values
    (15 in development and 27 in validation, out of 93 and 67 rolls with a fee).
18. **Diagnostics** (no gate): the beta of the long-spread gross to the front leg's yield change
    over the hold (is it a level bet?), the share of marks at each level, and coverage of the CTD,
    SOMA and fee inputs.

### FOMCSTIR-1

19. **Events.** Rows of `configs/calendars/fomc_events.csv` with scheduled = 1. T is the statement
    day. T-2 and T+1 are ROLL-2 calendar business days. The window is set by T.
20. **Legs.** GE when T is in development; SR3 in validation and recent. The legs are the quarterly
    contracts of that root with `forward_position` 5-8 in the STIR strip on trade date T-2 (or its
    latest earlier strip date). They are fixed at entry and equal-weighted.
21. **Marks.** A leg's mark on session d is the close of its last one-minute bar (by instrument id)
    that starts 14:00-14:59 New York on d. If there is none, the mark is the CME settlement of
    trade date d (strip `settle_px`). If neither exists at entry or exit, the event is dropped and
    listed. Mark levels are reported.
22. **P&L.** Long: gross = the mean over the legs of 100 x (exit mark minus entry mark), in rate bp.
    The `tick-v1` round trip is the mean over the legs of (one tick in bp + 0.1 bp of fee). Two
    stresses are reported: `tick-1.5` (1.5 ticks) and one tick per side (2 ticks plus the fee).
23. **Month-end.** A meeting is flagged when its earned sessions (T-1, T, T+1) touch the last three
    business days of a month (EOM-1's earned days). Flagged and other meetings are reported apart.
24. **FOMC-1 H1 proxy.** Long ZT (and ZN, information only) from the 15:00 mark of T-2 to that of
    T+1, using `ustalpha.screen.marks.treasury_marks` (the rolls front, carried within one contract)
    and gross fixed-duration yield bp. The daily MTM series covers T-1, T and T+1 and is zero
    elsewhere. Reported: the daily correlation per window and on development plus validation, the
    per-meeting correlation, and an OLS of FOMCSTIR-1 net per meeting on the ZT proxy gross (slope,
    intercept and the intercept's t).
25. **S1 (ZQ).** The ZQ contract of the calendar month after T's month, with the same clock and
    marks. Gross is 100 x the price change in bp per USD 3k DV01. The cost is one tick plus
    USD 2.50 / 41.67.
26. **S2** trades H1 only when the sum of the ZT proxy's 20 one-day returns ending at the T-2 mark
    is above zero (NaN returns are skipped). This filter is results-informed (FOMC-1's refinement).
27. **Decomposition** (no gate): the mean gross move of the pack on each of T-1, T and T+1.

## Results

Each cell gives events, mean gross / net bp per event, the event iid t and the floored daily t.
Costs are at the decision cost (SQZ-1 `spread-v1`, FOMCSTIR-1 `tick-v1`) with USD 3k DV01 per unit.
SQZ-1's recent window was not read (ROLL-2's protected holdout).

| arm | development | validation | recent |
|---|---|---|---|
| SQZ-1 H1 | 115, -0.31 / -0.53, t -5.29, floored -3.39 | 84, -0.21 / -0.37, t -3.93, floored -2.85 | not read |
| SQZ-1 S1 (float) | 57, -0.23 / -0.35, t -3.78, floored -2.46 | 61, -0.11 / -0.25, t -2.53, floored -2.06 | not read |
| SQZ-1 S2 (fee) | 2, -0.14 / -0.20, floored -1.35 | 3, +0.41 / +0.24, floored +0.25 | not read |
| FOMCSTIR-1 H1 | 69, +0.88 / +0.28, t 0.30, floored 0.30 | 31, +1.11 / +0.51, t 0.23, floored 0.23 | 16, +10.67 / +10.07, t 1.94, floored 1.88 |
| FOMCSTIR-1 S1 (ZQ) | 69, -0.04 / -0.59, t -4.33, floored -3.70 | 31, -0.38 / -0.91, t -1.23 | 16, +1.25 / +0.72, t 0.82 |
| FOMCSTIR-1 S2 (ZT trend > 0; results-informed) | 36, +1.96 / +1.36, t 1.01, floored 1.02 | 11, +2.39 / +1.79, t 0.82 | 6, +18.59 net, t 2.61, floored 1.93 |

**Verdict: both cards fail L0, and neither is a book candidate.**

### SQZ-1

- **Checks.** The roll pairs, marks and spread P&L were checked against ROLL-2's published Claude
  per-roll file. The long-spread move matches minus ROLL-2's short-spread gross on all 199 shared
  root-rolls, to the file's rounding. The definition-3 convention check passes (median listed minus
  settlement spread is 0 front ticks over 1,691 development sessions), so the sign is +1.
- **Coverage.** Development has 182 root-rolls; 146 have z after the warm-up, so trading starts in
  2012. Validation has 96 root-rolls, all with z. The CTD came from the security master for 158
  development rolls and from `basis/v1` for 24 (2018) and for all 96 validation rolls; no CTD was
  missing. SOMA holdings were found for 106 / 81 rolls and a fee for 93 / 67. No roll's hold
  contained a scheduled FOMC day, so H1 and the version without the FOMC exclusion are identical.
- **Direction.** z is mostly positive, because front open interest grows faster than the CTD's par.
  The development share of z >= 0.5 is about 0.7 in ZT, ZF and ZN and 0.24-0.29 in ZB and UB. H1
  is therefore mostly long the spread (96 of 115 development events), and that side loses ROLL-2's
  roll-down. Long events net -0.59 bp and short events -0.22 bp; neither side earns even gross.
  Every root is negative in both windows (development: ZT -1.01, ZF -0.62, ZN -0.50, TN -0.34,
  ZB -0.27, UB -0.08), and so is every year. The roll-date series is -0.46 bp, NW t -3.91
  (development), and -0.38, t -3.16 (validation).
- **Level exposure.** The beta of the long-spread gross to the front yield change is 0.05
  (development) and 0.02 (validation), so the result is not a level bet.
- **Stress.** Legged `tick-v1` gives -0.79 (development) and -0.59 (validation).
- **L0 gates.** Every gate fails: floored t -3.39, sub-periods 0 of 3 positive, gross/round trip
  -1.41, and validation MDE 0.29 against a negative development mean. 115 development events.
- **Book.** It fails every sign check. The EOM-1 correlation is -0.12, and the recent window cannot
  be read.
- **Secondaries.** S1 (float) has the same sign, slightly smaller. S2 (fee) has 2 and 3 trades,
  because most CTD fees sit at the 5 bp floor (ruling 17b), so it says nothing. Holm (development
  floored t, two-sided): H1 0.002, S1 0.028, S2 0.18. These are significant in the **losing**
  direction.
- **Reading.** Open interest against deliverable par does not pick the rolls where the front
  richens. A high ratio comes with a larger roll-down of the spread, which is ROLL-2's drift.
  Trading the opposite sign was not tested here and would be a new, results-informed card.

### FOMCSTIR-1

- **Coverage.** All 69 / 31 / 16 scheduled meetings were traded, with none dropped. Leg marks were
  C1 except 65 of 248 validation marks (SR3 in 2019-2020, settlement fallback).
- **Edge.** Gross is +0.88 (development) and +1.11 (validation) bp against a 0.60 bp round trip.
  Gross/round trip is 1.47, below 3. The development years alternate sign: 2010-11 positive,
  2012-14 negative. The top five meetings carry more than the whole development net (share 3.97).
  Recent (2023-2024) is large and positive (+10.07 net, floored t 1.88), the rate peak and the 2024
  cuts.
- **Stress.** `tick-1.5` gives +0.03 / +0.26 / +9.82; one tick per side gives -0.22 / +0.01 / +9.57.
- **L0 gates.** It fails the floored t (0.30), the 3x gross and the MDE (2.75 against +0.28). The
  sub-periods pass 2 of 3 (2010-12 +2.35, 2013-15 -1.33, 2016-18 +0.09). 69 events, underpowered.
- **Book.** Development t 0.30 is under 1.0, the mean without the best five days is negative in
  both windows, and the year shares are above the limits. The EOM-1 correlation is 0.09 and recent
  net is positive.
- **Family with FOMC-1.** The daily correlation with the FOMC-1 H1 proxy (long ZT, 15:00 T-2 to
  15:00 T+1) is 0.91 (development), 0.96 (validation), 0.98 (recent) and 0.94 on development plus
  validation. With ZN (information) it is 0.79 / 0.81 / 0.93. Per meeting, FOMCSTIR-1 net is about
  1.2-1.5 x the ZT proxy (slope t above 21), and its intercept is negative in every window
  (development -0.50, t -1.49; validation -0.91, t -2.13; recent -0.26, t -0.26). This is the same
  bet as FOMC-1 in ZT, at a higher cost and with no residual, so it cannot replace FOMC-1.
- **Month-end split.** Development: month-end meetings -0.31 (25), others +0.62 (44). Validation:
  +1.84 (12) and -0.33 (19). The split is not stable.
- **Path.** The mean gross by session (T-1, T, T+1) is +0.50, +0.57, -0.19 in development, +0.32,
  +0.54, +0.25 in validation, and -2.78, +8.84, +4.61 in recent. The gain is on the statement day.
- **S1 (ZQ, the month after the meeting)** has about zero gross in development (-0.04) against a
  0.56 round trip and fails.
- **S2 (H1 only after a rising ZT trend; results-informed)** is +1.36 / +1.79 / +18.59 net per
  meeting with floored t 1.02 / 0.83 / 1.93. It is concentrated (development year share 0.97, top
  five 1.38), fails L0 (floored t, MDE) and fails book admission (mean without the best five days
  < 0, year shares). It also inherits the FOMC-1 family restriction.
- **Holm** (development floored t, two-sided): H1 0.76, S2 0.62, and S1 0.0007 in the losing
  direction.

## Files

- `run_b33a.py`: the screen (code sha256 in `trials.jsonl` and `results.json`).
- `test_run_b33a.py`: seals, the z rule, the basket and CTD tie-break, the daily series and the leg
  path.
- `results.json`: every aggregate, gate and check.
- `trials.jsonl`: 115 rows with run id `claude-r0-20261208`. Cost ids: `spread-v1` (SQZ-1
  decision), `tick-v1` (SQZ-1 legged stress and FOMCSTIR-1 decision) and `tick-1.5` (FOMCSTIR-1
  stress).

Reproduce from the worktree root:
`USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python research/signals/L0/claude/b33a/run_b33a.py`.
