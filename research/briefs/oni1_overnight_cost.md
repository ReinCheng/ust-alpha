# Brief (Codex): ONI-1 overnight execution cost from ZN top-of-book quotes

Why: the Fable review of ONI-1 (`research/audit/fable_review_2026-12-05/ONI-1.md` in the
fable-review worktree; summary: the gross edge is about one ZN tick, so whether the desk cost holds
at 18:30 New York decides the signal) asks for a direct measure of the overnight round-trip cost,
UNCONDITIONAL on ONI-1's signal, before ONI-1's single holdout run.

Data (read only): ZN 1-second best bid/offer, `data/norm/v1/bbo-1s/root=ZN/date=*` in the main checkout
(2025-11-30 .. 2026-12-01; read it with
`ustalpha.data.store` or pandas/pyarrow directly), plus the ZN contract definitions for the tick
and the front contract by date (`data/ref/v1/rolls_volume.parquet`). Do NOT read any ONI-1 signal,
order-flow feature, trade list or result, and do not compute any return: this is a cost study only.

Task, front ZN contract each session:
1. For each minute 17:00-21:00 New York (and, as a reference, 09:30-15:00), the time-weighted
   quoted spread in ticks, the share of seconds with a one-tick spread, and the bid and ask top
   size (contracts).
2. Order size: a USD 3k DV01 order is about 3,000 / (ZN DV01 per contract); use DV01 per contract
   from the CTD approximation already used in the repo (state the number you use, or 48 contracts
   if none is defined). Report, at 18:30:00-18:30:59 and at 18:00, 19:00, 20:00, the share of
   seconds when the top size on the relevant side is at least that order size.
3. Implied round-trip cost estimates in yield bp for a 3k order at 18:30: (a) half-spread x 2;
   (b) full spread crossing both ways; (c) a conservative "top size insufficient" case that adds one
   extra tick when the top size is below the order size. Give medians and 25/75/90 percentiles
   across sessions, and by quarter.
4. Compare with the desk-v1 cost per order at USD 3k for ZN (read it with
   `ustalpha.eval.desk_cost` from `data/studies/oni1/desk_cost.toml`; never write the table's
   parameters; the single 3k figure may be quoted).

Write ONLY under `research/signals/ONI-1/cost_overnight/`: `cost_overnight.py`, `results.json`
(aggregates only: no prices, no per-second rows), `REPORT.md` (short, plain English: does the desk
cost hold at 18:30?). Run `make format && make check`. Do not edit anything else, do not commit.
