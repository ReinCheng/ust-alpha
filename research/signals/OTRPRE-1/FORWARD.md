# OTRPRE-1: exploratory paper forward ledger (frozen 2026-12-08)

Owner decision, 2026-12-08: keep a paper record of OTRPRE-1 after its closure by the pre-sample rule
(`PRESAMPLE.md`). This is a watch item only: it is not an admission, it places no orders, and no
forward result can reopen OTRPRE-1 for a book by itself; any later use needs a new, separate
decision by the owner.

## Frozen rule

- Code: screen D's `research/signals/L0/claude/b33d/run_b33d.py` at commit 3946fdb, OTRPRE-1 H1
  (SOMA fee charged) as the record; S1 (twin hedge) reported beside it. No parameter, bracket, cost
  or calendar rule changes.
- Events: every new nominal note or bond whose auction announcement falls on or after 2026-12-09
  (the first session after this decision); the trade runs from the announcement to issue, as in the
  frozen code.
- Data: FedInvest daily prices the owner adds by hand (`data/raw/fedinvest/manual_inbox/`), built
  with `scripts/ingest_fedinvest_inbox.py`; SOMA fees from the New York Fed lending files; desk-v1 at
  USD 3k DV01 per order.

## Reporting

- When the owner adds a month of prices, Claude runs the frozen code on the new events only (a
  `forward` cash sample starting 2026-12-09, added to `src/ustalpha/cashrv/windows.py` when the
  first month arrives) and appends one line per event and a running total to `FORWARD_LEDGER.md`
  (aggregates only: dates, tenor, net bp per event, running mean and t).
- Review at 12 months (December 2027): report the record (events, mean, date-clustered and floored
  daily t, years 2013-2027 positive) to the owner. No automatic consequence.
- The 2025-01-01..2026-12-04 cash holdout stays sealed and is not part of this ledger.
