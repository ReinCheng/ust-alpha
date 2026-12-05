ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: COI-1, commodity futures open-interest growth and next-month ZN. The pre-registration is
attached (`research/signals/COI-1/README.md`); read `research/signals/PROCESS.md` too (sections 2b
and 3 bind) and the extract's data report `research/data_reports/coi1_vvr1_extracts.md` (release
times, code joins, coverage). Background: `research/signals/QUEUE_proposal_2026-12-04b.md` card 27.
H1: at 15:00 New York on the last trading session of each month, per root the log change of CFTC open
interest (latest report released before the decision) against the previous decision; sector median,
mean over sectors, 12-month average g; z = expanding z-score of g from 1991 (at least 60 earlier
values); w = clip(-z, -1, 1) units of ZN (USD 3k DV01; short when open interest grows fast), traded
when |dw| >= 0.25, held a month. Implement the pre-registration exactly (availability, sectors, marks,
single-contract returns and rolls, windows, costs, statistics, both benchmarks, diagnostics, the
6-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/COI-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/COI-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.coi1` (the CARRY-1
extract plus open interest): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours,
`is_front`; the old contract has NO bars on the day the front switches, so roll at 15:00 on the
session before the switch), `monthly_oi()` (CFTC open interest per root and month-end decision, with
the report's release time; decisions from 1990), `daily_oi()` (CME outright open interest per root and
trade date with `available_at`, for secondary 3), `month_end_marks()` (commodity front closes before
15:00 at each decision, for benchmark b and secondary 4), `gsw()` (for the diagnostic; rows usable
from `available_at`), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the
desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Month-end calendar: the extract's
sessions. Run Python with `.venv/bin/python <file>` (or `uv run --locked python`).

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
- Causality self-check: corrupt every price after each decision's 15:00 mark, every open-interest row
  released after it and every commodity mark after it, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No month drops silently (assert months = scored + listed exclusions).
- The repository is public: no raw prices, open interest or volumes in delivered files; monthly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/COI-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`COI-1/H1/base`, `COI-1/S1/treasury-oi`, `COI-1/S2/zt`, `COI-1/S3/cme-oi`,
  `COI-1/S4/oi-plus-ret`, `COI-1/S5/zf`, `COI-1/S6/energy-metals`, `COI-1/B/always-long`,
  `COI-1/B/commodity-return`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_month`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/COI-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, months, mean |w|, long/short shares,
concentration, by year; both benchmarks; the diagnostics; the 6 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Hong and Yogo (2012); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
