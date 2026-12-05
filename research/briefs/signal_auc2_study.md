ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: AUC-2, the multi-day long-end auction concession, traded as a DV01-neutral futures spread.
The pre-registration is attached (`research/signals/AUC-2/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-05b.md` card 35 and `research/signals/AUC-1/` (the intraday
auction study and its holdout). H1: for each 30-year auction (from 2010-06-07) and 20-year auction
(from 2020-05), short USD 3k DV01 of the long-end future (UB for 30-year, ZB for 20-year) and long
USD 3k DV01 of ZN at the 15:00 mark five grid sessions before the auction, close both at the 15:00
mark of auction day; gross P&L = Δy_long − Δy_ZN in yield bp with fixed durations. Implement the
pre-registration exactly (auction filter, the ZN session grid G, exclusions in their order with a
reason per auction, the contract-per-window rule, C1 marks and fallbacks, durations, windows, costs
and the stress, statistics on the event series, benchmarks (a)-(d), the diagnostics, the 6-test
secondary family, kill criteria 1-5).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/AUC-2/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/AUC-2/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar, roll and calendar row dated
2023-01-01 or later is physically absent; do not try to obtain them, and do not read holdout-dated
rows of the calendars under `configs/`). Read it with `ustalpha.studies.auc2`: `bars_1m(root)` for ZT,
ZF, ZN, ZB, UB (front and second contract, ALL hours, `is_front`; `ts` is the bar start in UTC;
convert to New York time with DST), `rolls()`, `instruments()` (ticks, expirations),
`auctions()` (the Treasury note and bond calendar before 2023, every tenor, as published, strings),
`fomc_dates()`, `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory holds the desk's
cost per order at USD 3k DV01 for each root only (`ustalpha.eval.desk_cost.load(...)[root]
.order_cost_bp(3.0)`; it refuses any other size). `configs/data_quality.csv` is in your worktree. Run
Python with `.venv/bin/python <file>` (or `uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds; the pre-registration's definition 6 (one contract per leg per window: the front
contract of the exit session) is how 2b's roll rule applies here.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  value per order, results at any other order size, a by-size view, a size cap or a max-P&L size.
  An H1 event pays four orders (two per leg); secondary 2 pays eight; secondary 5 pays two. The
  stress is one tick + USD 2.50 per contract per round trip, both legs.
- Statistics on the event series ordered by auction date; Newey-West lag
  max(floor(4(T/100)^(2/9)), 2); development and validation separately, never pooled. The
  development 2015-2018 half is a gate (kill 2), not a robustness check.
- Concentration beside every headline: best and worst event, mean without each, leave-one-year-out t
  range; by year; by tenor. Holm one-sided for the secondary family; deflated Sharpe across all your
  trials.
- Causality self-check: corrupt every price after each event's exit and show positions, entries and
  the event set are unchanged; corrupt every auction result column (`total_accepted`,
  `bid_to_cover_ratio`, `high_yield`, allotments) and show H1 is unchanged (only the date, term,
  type, offering amount and closing time may enter the rule; all are announced before entry). Returns
  never cross a contract roll. No auction drops silently (assert in-scope auctions = traded + listed
  exclusions, with the first reason per auction, and print the table by window and reason).
- The repository is public: no raw prices or volumes in delivered files; event tables carry dates,
  tenor, roots, contracts, sessions, positions and derived returns only.
- Records: also write `research/signals/AUC-2/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`AUC-2/H1/base`, `AUC-2/S1/post-rebound`,
  `AUC-2/S2/inverted-v`, `AUC-2/S3/zf-hedge`, `AUC-2/S4/swap-map`, `AUC-2/S5/outright`,
  `AUC-2/S6/pre-day`, `AUC-2/B/matched-weeks`, `AUC-2/B/static-carry`, `AUC-2/B/zf-zn`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_event`, `gross_bp_per_event`, `nw_t`),
  `value`, `unit`, `n_obs`, `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok`
  or `failed`), `note`.

DELIVER (all under `research/signals/AUC-2/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, cost, stress, events by tenor, concentration, by
year, development 2010-2014 and 2015-2018; benchmarks (b)-(d) with H1 − (b) and its NW t; the
diagnostics including the per-step decomposition; the 6 secondary tests with Holm p; secondary 6 in
development and validation; kill_criteria with each verdict; n_variants_evaluated; the exclusion
table), `events.csv` (one row per in-scope auction: date, tenor, window, kept or reason, legs,
contracts, entry and exit sessions, gross, cost, net), `trials.jsonl`, `REPORT.md` ((a) what you did
and every deviation; (b) results and your verdict on each kill criterion; (c) comparison with Lou,
Yan and Zhang (2013) and NY Fed SR 1188 Tables A2-A3; (d) data problems; (e) what you would change
in round 2; (f) a plain-language paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.

AMENDMENT 1 (2026-12-05) of the pre-registration binds: a day with no bars is not a grid session, so exclusion 6 cannot fire on it and windows spanning it are kept (report how many, and H1 without them); the deflated Sharpe counts seven rules (H1, S1-S6), benchmarks reported apart.
