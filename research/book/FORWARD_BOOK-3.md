# BOOK-3 · Forward ledger of the CLOCKWF-1 clock book (frozen 2026-12-09)

Claude, 2026-12-09, after CLOCKWF-1 passed its one-time 2025-2026 read
(`research/signals/L0/batch_2026-12-09_b42_breadth.md`). Written before any 2027 data exist. A paper
ledger of simulated orders; nothing here places an order. A change to the machine, calendars,
instruments, cost or window after today is a dated amendment and restarts the window.

## Frozen

- Machine: `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, sha256
  `8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19` (automatic training lag; A's
  sizing; W2 ends one minute before the event; the 2025-08-22 framework statement excluded).
- Annual refit: on the first session of each calendar year the machine re-selects its cells from
  every event before that year (2027: training 2010-06..2026-12), exactly as in its walk-forward.
- Calendars: the same files, extended as the Fed, BLS, Treasury and CME publish them; a published
  date change applies from its announcement.
- Cost: desk-v1 at USD 3k DV01 per order (tick-v1 for the SR3 pack); stress one tick per side;
  the clock-adjusted desk-v2 view of `research/signals/EXEC-2/FORWARD_DESKV2.md` reported beside.

## Amendment 1 (2026-12-10, before the window opens): repaired calendars

Batch 55 (`research/signals/L0/batch_2026-12-10_b55_repair.md`) found calendar defects in the frozen
machine. From the 2027 refit BOOK-3 runs the `full` repair of `research/signals/L0/claude/b55a/clockwf1r.py`
(builds A and B identical): vendor-hole days as sessions without marks (events never re-dated);
auction tenor = `security_term` for reopenings whose term is a whole number of years, test auctions
below USD 1bn dropped; Conference Board and ISM dates from `configs/events/rule_release_fixes.csv`,
which is extended with a sourced row for each new December and January release before the refit.
Expected Sharpe at the repaired 2019-2026 level is about 0.9-1.0 (2019-24 0.86, 2025-26 1.20), so one
year's expected t is about 0.9-1.0. The window has not started, so nothing restarts.

## Window and gate

- Window 2027-01-04 .. 2027-12-31, scored once at its end; reported quarterly (aggregates only).
- Gate: Sharpe > 0 and NW t >= 1.0 over the year → `forward watch` continues; Sharpe <= 0 → the
  machine is reviewed with the owner (no automatic change).
- Power, stated now: at the 2019-2026 Sharpe of about 1.1, one year gives an expected t of about 1.1;
  the window can confirm the sign, not the size.

## Relation to other ledgers

BOOK-3 holds month-end and FOMC cells that overlap EOM-1 and FOMC-1 in COMBO-1 and BOOK-2; it is
reported on its own, never summed with them. The forward runner (`research/briefs/forward_ledgers_codex.md`)
gains BOOK-3 as a fifth ledger.
