# STIR-1 · Review of the Grok study and close (Claude, 2026-12-06)

Grok's round-1 study (`grok/`, run of 2026-12-05 11:42, from `research/briefs/signal_stir1_study.md`
with README Amendments 1-3) on the round-1 extract (`data/studies/stir1`). STIR-1 was registered
before the fast track (section 2a) and planned four round-1 studies; Claude and Codex also ran
round 2. The Fable review (`research/audit/fable_review_2026-12-05/STIR-1.md`) recommends **PASS:
close**; Antigravity's study was cancelled on that basis. The holdout (contract months
2024-12..2026-10) was not read by anyone.

## Line by line against round 1

Decision cost `tick-v1` (one tick per leg on the entry date + USD 2.50 per contract, 0.62 bp a spread
as charged); stress 1.5 ticks (0.87 bp); per trade, bp of rate; NW t per trade.

| | Claude r1 | Codex r1 | Grok |
|---|---|---|---|
| H1 development: trades | 54 | 53 (drops the 2020-07 entry) | 54 (C1 moves the 2020-07 entry to 2020-06-29) |
| gross / net (NW t) | +0.255 / −0.365 (−1.64) | +0.284 / −0.336 (−1.50) | +0.254 / −0.366 (−1.65) |
| stress net, development | | | −0.616 (t −2.77) |
| H1 validation: trades, net (t) | 24, −0.402 (−2.00) | identical | 24, −0.402 (−2.00) |
| H2 development / validation: trades, net | 18 / 7: −0.301 (t −0.93) / −0.941 | identical | 18 / 7: −0.301 (−0.93) / −0.941 |
| H3 development / validation: trades, net | 22 / 10: −0.200 (t −0.31) / −0.545 | identical | 22 / 10: −0.200 (−0.31) / −0.545 |
| rebuilt finals vs exchange | 66 leg-months, max 0.05 bp | same | 66 compared, max 0.048 bp, none > 0.5 |
| secondary family (17 cells) | best H3 + RRP gate +0.398 (t 0.46); Holm 1.00 | identical | best by mean H3 x1 + RRP +0.398 (t 0.46); all Holm 1.00 |
| deflated Sharpe, best cell | | | 0.06 (H1 n3 other) |
| kill 1 / 2 / 3, each of H1-H3 | reject | reject | reject |

**Grok reproduces round 1 trade by trade** (Fable matched its 135 trades to Claude's ledger; the
0.001 bp difference in the H1 mean is the April 2019 final, where Grok and Codex carry the Thursday
EFFR over Good Friday and Claude uses the published rate: Fable finding 5, no effect). All three
hypotheses fail kill criteria 1, 2 and 3 in every implementation. Grok ran round 1 only; it does not
use the unverified one-spread-order cost of Claude's round 2 (no CME notice in the extract).

The Fable review adds that every study under-charged the cost: the exchange's tick is a half bp
until the last days before the contract month, so H1 and H2 should pay 0.83-1.12 bp, not 0.62
(Fable finding 1). That makes every number worse; the verdict is unchanged.

## Blindness

**Blind in the working tree.** Grok's worktree (`stir1-grok`, at 2f12955) had `STIR-1/claude`,
`codex` and `review_r1.md` removed from the working tree (staged deletions), but they remained in
the commit's history (`git show` could reach them). A search of its three run logs finds
`review_r1.md` only where the brief quotes Amendment 3, and no `git show` or read of the round-1
folders (the check Fable finding 7 asked for). Taken as blind.

## Code and records

- Causality self-check passed (135 entry dates, 167 information dates; P&L locked after the
  information date). Finals rebuilt from the fixings, exchange finals a check (Amendment 1).
- Files: `REPORT.md`, `results.json`, `study.py`, `cumulative_net_by_window.png`,
  `h1_net_by_contract_month.png`. No scratch files, no tool folders (`.grok/sandbox.toml` at the
  worktree root and the staged deletions of the round-1 folders: out of scope, not copied).
  `study.py` passes `ruff check` and `ruff format --check` as taken in.
- **No `trials.jsonl`**: STIR-1 predates the structured trial records (from XMOM-1 on), its brief
  did not ask for one, and the signal folder has none. The 17 evaluated cells are listed in
  `grok/results.json` (`secondary`, `variants_declared`).
- **Privacy.** The trade lists in `results.json` (`h1`, `h2`, `h3` `.trades`, 135 trades) carried,
  per trade, the SR1-ZQ settlement spread at entry and at the mark (`entry_spread_bp`,
  `mark_spread_bp`: vendor prices) and the stress net (`stress_net_bp`). The three keys were removed
  (405 values; `intake_grok.json`, `redactions`, SHA-256 of the redacted file). Gross, cost, net,
  ticks, RRP and dates stay. Two entry spreads remain in the REPORT's prose (the September 2019 trade
  and the May 2018 placeholder); round 1's `claude/trades.csv` and `codex/results.json`, taken in on
  2026-12-03 before the per-row rule, still carry per-trade spreads and stress (left as they were;
  for the FINAL to decide).

## L2 outcome: closed, rejected

Three implementations (Claude, Codex, Grok) and the Fable recomputation agree: H1, H2 and H3 fail
kill criteria 1-3, and both round-2 sets produced no rule that passes. Stage **closed**, verdict
**rejected**, use **none**; the holdout stays unread and has no planned use. Antigravity's study is
not owed (cancelled 2026-12-06).

For the FINAL (Fable section 4): restate the costs with the tick of the entry date (H1 about −0.60
bp, H2 about −0.80 in development); mark the 0.37 bp spread-order line of round 2 as unverified and
record the 2025-2026 spread settlements Claude's round 2 read as prior exposure in
`configs/holdouts.toml` `[stir1]`; correct the ZQ-1 holdout line there; cite Skov and Skovmand
(2021) instead of "no published backtest"; describe the RRP gate as "before April 2021", not a
scarce-reserve state. FINAL, page and registry entry follow.
