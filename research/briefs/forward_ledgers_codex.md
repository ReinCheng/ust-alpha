# Brief for Codex: one forward-ledger runner for every frozen shadow book (start 2026-12-14)

Owner of the brief: Claude, 2026-12-09. Paths you may write: `src/ustalpha/forward/`,
`tests/forward/`, `scripts/run_forward_ledgers.py`, `research/book/forward/README.md`. Read
`CONTRIBUTING.md` (section 2a) and `research/signals/PROCESS.md` first. Run `make format && make check`
before you finish. Do not read or print any price or result dated 2025-01-01 or later except in the
known-answer replays named below, and print aggregates only.

## Why

Four shadow ledgers are frozen and none has code that runs on new data:

| Ledger | Frozen in | Starts | Sleeves |
|---|---|---|---|
| BOOK-2 (exploratory) | `research/book/AGGREGATOR_2026-12-08.md` item 1 | 2026-12-09 | EOM-1 (ZN H1), FOMC-1 H1-ZT, SEAS-1c (TN 14:55-15:00, filtered), OFI-1b, AUC-1b; equal risk on development sd; desk-v1 |
| COMBO-1 (books A and B) | `research/signals/COMBO-1/FORWARD.md` | 2027-01-04 | FOMC-1 H1, EOM-1, OFI-1b; replay code `src/ustalpha/combo/replay.py`, `scripts/build_combo1_replay.py` at `ba5c1dd` |
| SEAS-1 H1 and SEAS-2 V07 desk-v2 views | `research/signals/EXEC-2/FORWARD_DESKV2.md` | 2027-01-04 (V07: sessions opening 2027-01-03 18:00) | the two frozen rules quoted there |
| BOOK-3 (CLOCKWF-1 clock book) | `research/book/FORWARD_BOOK-3.md` | 2027-01-04 | the frozen machine `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` refit each January, **with the batch 55 calendar repairs** (`research/signals/L0/claude/b55a/clockwf1r.py` arm `full`: hole days as no-mark sessions, reopened new-issue auction tenor and test auctions dropped, verified release dates from `configs/events/rule_release_fixes.csv`, which must be extended for each new December and January) |
| OFI-1F forward holdout | `research/signals/OFI-1/README.md` | 2026-12-01 | true-aggressor OFI rule (its own holdout code); add only the reported desk-v2 line |

## What to build

1. `ustalpha.forward`: one function per sleeve that turns market data for a date range into a trade
   list (entry and exit time, contract, side, DV01, entry and exit price, gross bp), **using the
   frozen study implementation** (import or call the pinned study code where it exists: EOM-1
   `59f1f29`, FOMC-1 `e8c8517`, OFI-1b `08d35c6`, SEAS-1c and SEAS-1 H1 from `research/signals/SEAS-1/`,
   SEAS-2 V07 from `research/signals/SEAS-2/claude/round2.py`, AUC-1b from
   `research/signals/AUC-1/holdout_auc1b.py`). Do not re-implement a rule when the frozen code can
   be called; where it must be ported, say why and prove equality (item 3).
2. A book layer: netting of same-contract orders at the same minute, the USD 3k DV01 cap, desk-v1
   cost per order (`ustalpha.eval.desk_cost`), a stress line, and for the desk-v2 views a cost read
   from `UST_DESK_V2_BP` times the EXEC-2 clock ratios (`research/signals/EXEC-2/claude/results.json`)
   and the owner's size curve (two private points in `data/private/`, see below). Never write or
   print a private cost figure.
3. **Known-answer tests**: each sleeve function, run on its development window, reproduces the
   study's recorded trade count and gross per trade (to rounding). These are the acceptance tests.
4. `scripts/run_forward_ledgers.py --since <date>`: reads whatever data exist after each ledger's
   start, appends per-trade records to `$USTALPHA_DATA_DIR/book/forward/<ledger>.parquet` (local,
   never committed), and prints only counts and the running mean and t per ledger. It must refuse
   to run on dates before a ledger's start.
5. `research/book/forward/README.md`: how to run it weekly, what data it needs, what it writes.

## Data

Forward data do not exist yet: the local tape ends 2026-12-04 and 1-minute bars end 2026-11-29.
Adding new data is a Databento pull the owner must approve (it costs money); the runner must work on
whatever partitions are present and report missing days instead of failing.

## Private inputs

`data/private/execution_cost_desk.toml` (desk-v1) and the desk-v2 size curve: Claude will place the
two owner-given points in `data/private/desk_v2_curve.toml` (keys `k_small`, `cost_small_bp`,
`k_big`, `cost_big_bp`) before you start. Read them; never print them.
