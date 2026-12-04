ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: INTL-1, the US-foreign 10-year spread and next-week US yields. The pre-registration is
attached (`research/signals/INTL-1/README.md`); read `research/signals/PROCESS.md` too (sections 2b
and 3 bind). Background: `research/signals/QUEUE_proposal_2026-12-04.md` card 21 (Kim and Ochoa,
JFQA 2023). H1: at 15:00 New York on each week's last trading session, the spread of the GSW US
10-year zero over the GDP-weighted Bund, Gilt and JGB 10-year yields feeds an expanding regression
(from 2000) of next-week US 10-year changes; target w = clip(-forecast / sd of fitted values, -1, 1)
units of ZN (one unit = USD 3k DV01), traded only when the target moves by at least 0.25. Implement
the pre-registration exactly (availability of every input, the regression, marks, single-contract
returns and rolls, windows, costs, statistics, the benchmark, diagnostics, the 5-test secondary
family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/INTL-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/INTL-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.intl1` (the
CARRY-1 extract plus foreign yields and GDP): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours, `is_front`; the
old contract has NO bars on the day the front switches, so roll at 15:00 on the session before the
switch), `gsw()` (the parsed Fed GSW curve; use `ustalpha.data.gsw.zero_yield`; every row must only be used at or after its `available_at`), `foreign_yield('bund10' | 'gilt10' | 'jgb10')` (a value dated d is usable from 15:00 New York on the next business day), `gdp_usd()` (year Y - 2 in year Y), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's
execution-cost table (`ustalpha.eval.desk_cost.load`). Event hours for the diagnostic: `configs/events/` and `configs/calendars/fomc_dates.csv`. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A change of |dw| units pays |dw| orders; a roll pays 2|w| orders (secondary 5: per leg). The stress is one tick + USD 2.50
  per contract per round trip.
- Statistics per week; Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst week, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark, every GSW row and every foreign
  yield not usable at it, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No week drops silently (assert weeks = scored + listed exclusions).
- The repository is public: no raw prices, yields or curve values in delivered files; weekly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/INTL-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`INTL-1/H1/base`, `INTL-1/S1/zscore`, `INTL-1/S2/zf`,
  `INTL-1/S3/equalweights`, `INTL-1/S4/dewgb`, `INTL-1/S5/curve`, `INTL-1/B/always-long`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_week`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/INTL-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, weeks, mean |w|, long/short shares,
turnover, concentration, by year; the beta path; the benchmark; the diagnostics; the 5 secondary
tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Kim and Ochoa; (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
