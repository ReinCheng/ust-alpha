ROLE: quantitative researcher. You are one of four researchers (Codex, Claude, Grok, Gemini) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: FLY-1, a level- and slope-neutral ZT-ZF-ZN futures butterfly positioned by curvature value
and carry. The pre-registration is attached (`research/signals/FLY-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-04.md` card 20 (Brooks and Moskowitz 2017; Duarte, Longstaff
and Yu 2007) and, for the carry formula, `research/signals/CARRY-1/README.md` section 1. H1: at 15:00
New York on each week's last trading session, S = (z_value + z_carry)/2 of the GSW 2s5s10s fly yield;
target w = clip(S, -1, 1) units (one unit = long ZF USD 6k DV01 as two USD 3k orders, short ZT and ZN
USD 3k each); trade only when the target moves by at least 0.25. Implement the pre-registration
exactly (marks, single-contract returns and rolls, maturity proxies, GSW and EFFR availability,
windows, costs on every leg, statistics, the static long-belly benchmark, diagnostics, the 6-test
secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/FLY-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/FLY-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.fly1` (the CARRY-1
extract): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours, `is_front`; the
old contract has NO bars on the day the front switches, so roll at 15:00 on the session before the
switch), `gsw()` (the parsed Fed GSW curve; use `ustalpha.data.gsw.zero_yield`; every row must only be used at or after its `available_at`), `effr()` (usable from the next New York business day), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's
execution-cost table (`ustalpha.eval.desk_cost.load`). FOMC and auction dates for the
diagnostics: `configs/calendars/`. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order and per leg. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A change of |dw| units pays |dw| x 4 orders (two ZF, one ZT, one ZN); a roll of a leg pays 2|w|
  orders of that leg's size (ZF counts two). The stress is one tick + USD 2.50
  per contract per round trip per leg.
- Statistics per week (per month for secondary 5); Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst week, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark, every GSW row and every EFFR
  value not usable at it, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No week drops silently (assert weeks = scored + warm-up + listed exclusions).
- The repository is public: no raw prices, yields or curve values in delivered files; weekly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/FLY-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`FLY-1/H1/base`, `FLY-1/S1/value`, `FLY-1/S2/carry`,
  `FLY-1/S3/znbelly`, `FLY-1/S4/pca`, `FLY-1/S5/monthly`, `FLY-1/S6/futvalue`,
  `FLY-1/B/static-long-belly`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_week`, `nw_t`; `net_bp_per_month` for S5), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/FLY-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, weeks, mean |w|, turnover,
concentration, by year; the benchmark; the diagnostics; the 6 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Brooks and Moskowitz
and with Duarte, Longstaff and Yu; (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
