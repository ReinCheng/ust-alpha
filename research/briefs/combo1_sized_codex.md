# Brief: COMBO-1 sized-book replay, money against risk (Codex, 2026-12-04)

Read `AGENTS.md`, `CONTRIBUTING.md` and `research/signals/PROCESS.md` (sections 3, 4, 8 and 9 bind
this task; section 3 now carries the owner's risk-budget decision of 2026-12-04: research may use
more than USD 3k DV01; verdicts stay at 3k per order). Your own round 1 is merged:
`research/signals/COMBO-1/codex/REPLAY.md`, `replay.json`, `src/ustalpha/combo/replay.py`,
`scripts/build_combo1_replay.py`. Claude's capacity view is in
`research/signals/COMBO-1/claude/REPORT.md` ("Capacity, no risk cap") and `book.py` (`capacity`).

## Question

How do money, Sharpe and drawdown of the same three frozen sleeves (FOMC-1 H1, EOM-1, OFI-1b) grow
as the book's gross DV01 limit rises above USD 3k? This is a *historical combination baseline* at
several sizes, not a new verdict. Rules, signals, windows and the cost ID (`desk-v1`) do not change.

## Declared variants (fixed before scoring; no others)

Book limits L (USD gross DV01): **3k, 6k, 12k, 24k, 52k**. 52k is the sum of the development
P&L-maximising sizes (about 51.7k), i.e. no binding limit.

Sizing rule at limit L, decided from information known before entry:

1. Target size per sleeve s*_r = its development P&L-maximising order size under `desk-v1`
   (`DeskCost.max_pnl_size` on the development mean gross per trade, as in `book.py`): FOMC-1 H1
   and EOM-1 in ZN, OFI-1b in ZF. Recompute and state them; development data only.
2. A calendar trade's size = min(s*_r, L / n), with n the number of calendar trades scheduled to
   overlap it (from the published schedule, as in round 1).
3. OFI-1b's size = min(s*_OFI, L − calendar DV01 reserved for that session); skip the trade if that
   is below USD 1k DV01. (At L = 3k this reproduces round 1's cap book: OFI-1b only on sessions with
   no calendar reservation. Check that it does, to the cent.)
4. Gross DV01 ≤ L asserted after every position change, both layers (sleeve and dated contract).

## What to report, per limit and window (development, validation, reused holdout)

- Mean net USD per session, daily SD, annual Sharpe, max drawdown, worst day, from 15:00 marks;
  sleeve-order and netted costs; on time and OFI-1b one minute late.
- Cost paid as a share of gross; the largest order size reached per root.
- **Cost-range flag**: whether any order exceeds the largest size inside the fitted range of the
  desk cost table (say yes/no and how many orders; never print the parameters or the range).
- **Stress**: every variant again at 1.5 × `desk-v1` cost per order (a depth haircut; event-time
  depth is thinner than the fitted table). Report net, Sharpe and drawdown under stress.
- One frontier table (L against net USD/session, Sharpe, max drawdown, for validation) and one
  chart `research/signals/COMBO-1/codex/sized_frontier.png` (validation net USD/session and Sharpe
  against L, normal and stressed cost; aggregates only).
- Plain-language paragraph: at which L the owner's USD 3k a session is reached, at what Sharpe and
  drawdown, and what the stress does to it.

## Records

`research/signals/COMBO-1/trials.jsonl`: append one line per variant × window × metric
(`candidate_id` like `COMBO-1/sized/L24k`, `COMBO-1/sized/L24k-stress`; `run_id`
`codex-r2-20261204`; `cost_id` `desk-v1`; samples `development`, `validation`, `reused holdout`).

## Tests (synthetic fixtures, `tests/combo/test_replay.py` or a new `tests/combo/test_sized.py`)

Sizing at L with 0, 1 and 2 scheduled overlaps; OFI-1b skipped below USD 1k of room; L = 3k equals
the round-1 cap book; the assertion fires on a deliberate breach at L; stressed cost is exactly
1.5 × the base cost per order.

## Where to write

Code: extend `src/ustalpha/combo/replay.py` and `scripts/build_combo1_replay.py` (a `--limits` and
`--cost-mult` option), tests under `tests/combo/`. Report: `research/signals/COMBO-1/codex/SIZED.md`
and `sized.json` (aggregates only), the PNG above, and the trials lines. Private outputs in
`data/combo1/`. The bundle is read-only. Never print or write the desk cost parameters or the
fitted range; results by size are public. No raw prices in delivered files. Do not edit
`REPLAY.md`, `replay.json` or `FORWARD_draft.md`. Finish with `make format && make check`.
