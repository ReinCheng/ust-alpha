ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: ONI-1, an extreme US-afternoon order imbalance across the Treasury futures strip and the
overnight reversal in ZN. The pre-registration is attached (`research/signals/ONI-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind) and `research/signals/OFI-1/README.md`
(how the tick-rule flow was built and its limits). Background:
`research/signals/QUEUE_proposal_2026-12-05.md` card 33. H1: RSV = DV01-weighted signed volume over
13:00-15:59 ET of session t across ZT, ZF, ZN, ZB, UB; z = RSV / expanding sd (at least 250
sessions); if |z| >= 1.28, hold -sign(z) x USD 3k DV01 of ZN from the first bar at or after 18:30 ET
of the evening (session t + 1) to the 02:59 bar close. Implement the pre-registration exactly
(sessions, the Friday-to-Sunday case, bar fallbacks, single-contract trades, windows, costs and the
stress, statistics on the daily series, the three benchmarks, diagnostics, the 6-test secondary
family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/ONI-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/ONI-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar and flow row after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.oni1`: `bars_1m(root)`
for ZT, ZF, ZN, ZB (front and second contract, ALL hours including the evening session, `is_front`;
`ts` is the bar start in UTC; convert to New York time with DST), `tickflow_1m(root)` for ZT, ZF, ZN,
ZB, UB (tick-rule buy, sell and unsigned volume per minute and contract, 07:00-16:00 ET, with
`session_date` and `is_front`), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory
is the desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Run Python with
`.venv/bin/python <file>` (or `uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A change of |dw| units pays |dw| orders; a roll pays 2|w| orders. The stress is one tick + USD 2.50
  per contract per round trip.
- Statistics on the daily series (zero on sessions without a trade) and per trade; Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst trade, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark, and every flow row after 16:00 of the
  signal session, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No session drops silently (assert sessions = scored + listed exclusions).
- The repository is public: no raw prices or volumes in delivered files; daily tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/ONI-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`ONI-1/H1/base`, `ONI-1/S1/long-only`, `ONI-1/S2/0200-0300`, `ONI-1/S3/exit0800`,
  `ONI-1/S4/zn-flow`, `ONI-1/S5/1400-1500`, `ONI-1/S6/continuous`, `ONI-1/B/price-fade`,
  `ONI-1/B/always-long`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_trade`, `net_bp_per_session`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/ONI-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, sessions, trades, long/short shares,
concentration, by year; both benchmarks; the diagnostics; the 6 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Boyarchenko, Larsen and Whelan (2023); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
