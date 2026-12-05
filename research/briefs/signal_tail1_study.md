ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: TAIL-1, equity left-tail risk (ES option-implied left jump variation) and next-month ZN.
The pre-registration is attached (`research/signals/TAIL-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind) and the panel's data report
`research/data_reports/es_option_tail.md` (estimator, filters, validity flags). Background:
`research/signals/QUEUE_proposal_2026-12-04.md` card 22. H1: the month-end LJV (from that day's ES
option settlements) is standardised against earlier valid month ends (at least 12); w = clip(z, -1, 1)
units of ZN long (one unit = USD 3k DV01), traded at 15:00 New York on the first trading session of
the next month and held to the same mark one month later. Amendment 1 binds: American-style ES options, an 8-100 day window and a single-expiry rule;
report H1 also on month ends whose chosen tenor is 8-45 days and by tenor tercile.
Implement the pre-registration exactly
(validity flags, marks, single-contract returns and rolls, windows, costs, statistics, both
benchmarks, diagnostics, the 5-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/TAIL-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/TAIL-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 and every
month end on or after 2023-01-01 is physically absent; do not try to obtain them). Read it with
`ustalpha.studies.tail1` (the CARRY-1 extract plus the ES tail table): `bars_1m(root)` for ZT, ZF,
ZN, ZB (front and second contract, all hours, `is_front`; the old contract has NO bars on the day the
front switches, so roll at 15:00 on the session before the switch), `es_tail()` (the monthly table:
LJV, ATM implied volatility and 25-delta put skew at 30 days, counts and validity flags, one row per
month end, measured at settlement, so usable only from the next session), `sessions()`,
`manifest()`; `desk_cost.toml` in the extract directory is the desk's execution-cost table
(`ustalpha.eval.desk_cost.load`). ES daily returns for secondary 5 and the diagnostics: use the ES
data the extract provides if any; if it provides none, say so and skip what needs it (never fetch).
Run Python with `.venv/bin/python <file>` (or `uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A change of |dw| units pays |dw| orders; a roll pays 2|w| orders. The stress is one tick + USD 2.50
  per contract per round trip.
- Statistics per month; Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst month, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark, and every es_tail row not usable at it, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No month drops silently (assert months = scored + listed exclusions).
- The repository is public: no raw prices, option values or LJV levels in delivered files; monthly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/TAIL-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`TAIL-1/H1/base`, `TAIL-1/S1/zf`, `TAIL-1/S2/noeom`, `TAIL-1/S3/skew`,
  `TAIL-1/S4/sign`, `TAIL-1/S5/safehaven`, `TAIL-1/B/always-long`, `TAIL-1/B/atm-iv`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_month`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/TAIL-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, months, mean |w|, long/short shares,
concentration, by year; both benchmarks; the diagnostics; the 5 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Rubin and Ruzzi (2020) and Bollerslev-Todorov-Xu (2015); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
