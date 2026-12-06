ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: OPS-1, the New York Fed's scheduled Treasury coupon purchase (and sale) operations and the
purchased sector, traded as a DV01-neutral futures pair. The pre-registration is attached
(`research/signals/OPS-1/README.md`); read `research/signals/PROCESS.md` too (sections 2b and 3
bind). Background: `research/signals/QUEUE_proposal_2026-12-05.md` card 32. H1: for each coupon
operation (par accepted >= USD 100 million) map its maturity range to the futures whose shortest
deliverable maturity (first day of the front contract's delivery month + the CME minimum term) lies
inside it; for each purchased future F, hedge with the nearest future G that no operation of the day
covers; hold direction x (long F, short G), USD 3k DV01 per leg, from the 15:00 mark of the session
before to the close of the operation window. Implement the pre-registration exactly (operation
filter, sector map with TN only from 2016-01-11, mixed-direction skip, hedge choice and ties, latest
close time per future, single-contract legs, marks and fallbacks, durations, windows, costs and the
stress, statistics on the daily series of operation days, benchmark (b) on matched days, the
diagnostics, the 6-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/OPS-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/OPS-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar and operation row after 2022-12-31
is physically absent and no buyback row is present; do not try to obtain them). Read it with
`ustalpha.studies.ops1`: `bars_1m(root)` for ZT, ZF, ZN, TN, ZB, UB (front and second contract, ALL
hours, `is_front`; `ts` is the bar start in UTC; convert to New York time with DST), `rolls()`,
`instruments()` (expirations), `fed_tsy_ops()` and `fed_ambs_ops()` (as published, strings; times
are New York clock times on `operationDate`), `sessions()`, `manifest()`; `desk_cost.toml` in the
extract directory is the desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Run Python
with `.venv/bin/python <file>` (or `uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A pair pays four orders (two per leg); a size w pays 4|w| orders. The stress is one tick + USD 2.50
  per contract per round trip, both legs.
- Statistics on the daily series of operation days (sum over the day's pairs) and per pair;
  Newey-West lag max(floor(4(T/100)^(2/9)), 2); development and validation separately, never
  pooled. Any expanding statistic uses only earlier operations.
- Concentration beside every headline: best and worst day, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each pair's exit and show positions and entries
  are unchanged; corrupt every operation's amount accepted and show H1 is unchanged (only secondary 4
  uses size). Returns never cross a contract roll. No operation drops silently (assert operations =
  mapped + listed exclusions, with a reason per exclusion).
- The repository is public: no raw prices or volumes in delivered files; daily tables carry dates,
  futures, directions, positions and derived returns only.
- Records: also write `research/signals/OPS-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`OPS-1/H1/base`, `OPS-1/S1/outright`, `OPS-1/S2/entry0845`,
  `OPS-1/S3/post-op`, `OPS-1/S4/size`, `OPS-1/S5/mbs`, `OPS-1/S6/purchases-only`,
  `OPS-1/B/matched-days`), `run_id` (`<you>-r1-<yyyymmdd>`), `sample`, `metric`
  (`net_bp_per_pair`, `net_bp_per_day`, `nw_t`), `value`, `unit`, `n_obs`, `cost_id` (`desk-v1`),
  `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/OPS-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, operation days, pairs, share of sales,
concentration, by year, by future, overnight and intraday parts; benchmark (b); the diagnostics; the
6 secondary tests with Holm p; kill_criteria; n_variants_evaluated; the exclusion table),
`trials.jsonl`, `REPORT.md` ((a) what you did and every deviation; (b) results and your verdict on
each kill criterion; (c) comparison with D'Amico and King (2013) and NY Fed SR 1183; (d) data
problems; (e) what you would change in round 2; (f) a plain-language paragraph), and figures only if
they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.

AMENDMENT 2 (2026-12-05) of the pre-registration binds: daily series includes every eligible operation day (no pair = 0); S4 normaliser = median par accepted of at least 10 earlier operations on the same future; 08:59 mark with an 08:45-08:58 fallback; also report H1 without the 18 front-switch pairs and without 2020-03-12..04-30.

AMENDMENT 3 (2026-12-06) adds three reports (not gates): H1 split by purchased future; the same pairs on days the Fed bought a different sector; the cumulative pair path from entry to the next session 15:00 around the operation close.
