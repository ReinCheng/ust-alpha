# Brief: L0 batch screen 1 (role: <you>)

Read `research/signals/L0/batch_2026-12-06.md` (the cards and the fixed rules), then
`research/signals/PROCESS.md` sections 1 ("L0 batch screen") and 2b (mark conventions), and
`CONTRIBUTING.md` section 2a. Screen only your cards: <cards>.

Data: `$USTALPHA_DATA_DIR` is the frozen extract `data/studies/l0b1/` (development only,
2010-06-07..2018-12-31): `bars_1m/root=<R>/part.parquet` (front contract by volume, all hours;
columns ts UTC, session_date, instrument_id, symbol, open, high, low, close, volume),
`rolls.parquet`, `desk_cost.toml` (cost per order at USD 3k DV01; parse with
`ustalpha.eval.desk_cost`). Marks are the close of the bar ending at the stated New York time.
Never chain returns across a contract change: on a roll session, compute each return within one
contract (both marks from the same instrument_id), or skip it and count the skip.

Write only in `research/signals/L0/<you>/`:
- `screen.py`: one pure function per card (DataFrames in, a trade ledger out, no I/O) plus a
  `main()` that reads the extract and writes the outputs; `test_screen.py` with synthetic known-answer
  tests and a causality test (corrupt prices after each entry: positions unchanged).
- `results.json`: per card, H1 and the declared secondaries: N, N_eff, mean gross and net yield bp,
  NW t, hit rate, sub-periods 2010-12 / 2013-15 / 2016-18, largest single-day share, the impulse
  path (sessions 0..10, mean and 95% band), the validation MDE at t 2.0 for the expected validation
  N, and the pass/fail of each rule in the card file. Aggregates only: no per-row price levels.
- `REPORT.md`: one section per card, short; the verdict line "passes to L1" or "stops at L0" with the
  failing rule named. No variants beyond the declared secondaries; if something looks interesting
  outside them, note it as an idea for a future card, do not test it.
- `trials.jsonl`: every number computed, one row each, schema as in other studies'
  `trials.jsonl` (run `<you>-l0b1-20261206`, candidate `<CARD>/H1` or `<CARD>/S<n>`, sample
  "development", cost_id "desk-v1").

Never read data outside the extract, run anything on validation or later sessions, touch
`data/private`, `.env` or credentials, or write outside your folder. Finish with
`make format && make check` passing.
