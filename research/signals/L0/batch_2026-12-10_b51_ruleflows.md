# L0 batch 51: price-rule events, the predictable FOMC surprise, and an options-expiry clock (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of these cards was computed.
Auto research round 51 (owner's standing order of 2026-12-10). Scouts:
`research/ideas/round51_2026-12-10/SCOUT_RULEFLOWS.md`, `SCOUT_LITERATURE.md`, `SCOUT_CLOCKS.md`.
The exact rules below are the scouts' cards, which are binding as written there except where this
file says otherwise. Two independent builds per card.

## Cards

### RULEWF-1: the CLOCKWF-1 machine run on price-rule events (new family)

Binding rule: `SCOUT_RULEFLOWS.md`, section "RULEWF-1" (12 triggers from 15:00 New York front-contract
marks; windows W1 D..D+1, W2 D+1..D+3, W3 D+3..D+10; CLOCKWF-1's twelve instruments; 432 cells;
position = sign of training mean x d, overlapping events averaged; each January per trigger the cell
with the highest training NW t (automatic lag) if t >= 2.5, same-sign halves, >= 30 training events;
equal risk, one scale a year; netting; desk-v1 at USD 3k DV01, tick-v1 for the pack; training from
2011-06-01; test years 2014-2024; decision 2019-2024; 200 circular-shift placebos, offset >= 250
sessions per trigger). **Pass:** 2019-2024 Sharpe >= 0.7, NW t >= 2.0, >= 4 of 6 years positive,
above the placebo 95th percentile; daily correlation < 0.3 with both CLOCKWF-1's and STATEWF-1's
2019-2024 books; equal-risk sum with CLOCKWF-1 above CLOCKWF-1 alone; both builds agree. Declared
report rows (no gate) as in the scout file. **If it passes:** one read of 2025-01-01..2026-11-30 by
Claude with the frozen code (this family has never read it), logged in the holdout ledger.

### MPS-1: fade the predictable FOMC surprise in the statement window

Binding rule: `SCOUT_LITERATURE.md`, section 3, "Exact rule" (Bauer and Swanson 2023: news since
the previous statement, c = (z_ES + z_COM) / 2 with z_COM the equal-weight CL, HG, GC log change, each
divided by its trailing sd; position -clip(c, -1, 1) x USD 3k DV01 in front ZT from the close of the
bar 10 minutes before the statement to the close of the bar 20 minutes after; scheduled statements
only). The trailing sd for each z is the sd of the same news-window change over the previous 16
scheduled inter-meeting windows (strictly earlier). Secondaries (Holm): S1 the SR3/ED red pack
(contracts 5-8) instead of ZT, tick-v1; S2 exit at the 15:00 mark three sessions later; S3 only
statements from 2016 (outside the zero lower bound). Batch 31 common rules (below). **If it passes:**
one read of 2025-01..2026-11 (a conditional-sign rule on FOMC days; those days were read by FOMC-1's
and CLOCKWF-1's holdouts for different rules, which is allowed and recorded).

### OPXCLK-1: Treasury options expiry added to the clock machine (forward-only)

Binding rule: `SCOUT_CLOCKS.md`, card A (expiry = the last Friday at least two business days before
the month's last business day, session before if not a session; windows W1 D-3..D-1 and W2 D-1..D
only, dropping any window ending after month-end minus 3; frozen `clockwf1_frozen.py` with the clock
list extended to 22). **Pass (2019-2024; 2013-2018 reported):** the 22-clock book's Sharpe at least
CLOCKWF-1's 1.04; the OPX-held-cells sub-book net positive and above the 90th percentile of both the
frozen placebo and the shifted-Friday placebo (same rule one and two weeks earlier); the
ex-month-end-overlap book not below 0.80; both builds agree. No 2025-2026 read (the clock family's
window is spent): a pass means a forward ledger beside BOOK-3. **Report row (no gate), CASHDAY-1:**
`SCOUT_CLOCKS.md` card C, on the frozen CLOCKWF-1 run (split months vs normal months).

## Common rules for MPS-1

Batch 31 rules: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, seal
2025-01-01; development floored daily t >= 2, gross >= 3x the round trip, batch 16 admission on
development and validation, recent net > 0; Holm within card; daily correlation with CLOCKWF-1's
2019-2024 book reported (a pass needs below 0.3); both builds agree. desk-v1 via
`ustalpha.eval.desk_cost` (never printed), tick-v1 for STIR, one-tick stress.

## Who screens what

- RULEWF-1: O (`claude/b51o/`, `claude-r0-20261210`) and P (`claude/b51p/`, `claude-r1-20261210`).
- MPS-1: Q (`claude/b51q/`, r0) and R (`claude/b51r/`, r1).
- OPXCLK-1 (+ CASHDAY-1 report): S (`claude/b51s/`, r0) and T (`claude/b51t/`, r1).

Trial ids `<ID>/<arm>/<build>` (one hyphen in the ID).

## Results

(filled after the screens)
