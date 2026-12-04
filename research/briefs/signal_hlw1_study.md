ROLE: quantitative researcher. You are one of four researchers (Codex, Claude, Grok, Gemini) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: HLW-1, fading the long end's excess sensitivity to short-rate moves (DV01-neutral ZT-ZN
curve). The pre-registration is attached (`research/signals/HLW-1/README.md`); read
`research/signals/PROCESS.md` too. Background: `research/lit/hlw1_hanson_lucca_wright_2021.md`
(Hanson, Lucca and Wright, QJE 2021). H1: on the 10th trading session of each month at 15:00 New
York, if the ZT-implied 2-year yield rose over the last 126 sessions hold the flattener (long ZN DV01,
short ZT DV01, USD 3k DV01 per leg), if it fell the steepener, until the next decision; trade only
when the target changes. Implement the pre-registration exactly (marks, single-contract returns and
rolls, windows, costs, statistics, the static-flattener benchmark, the three diagnostics, the 7-test
secondary family including the exploratory impulse rule, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/HLW-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/HLW-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.hlw1` (the CARRY-1
extract): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours, `is_front`; the
old contract has NO bars on the day the front switches, so roll at 15:00 on the session before the
switch), `gsw()` (the parsed Fed GSW curve, secondary 7 only; use `ustalpha.data.gsw.zero_yield`; every row must only be used at or after its `available_at`), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's
execution-cost table (`ustalpha.eval.desk_cost.load`). FOMC statement dates:
`configs/calendars/fomc_dates.csv` (diagnostic i only). Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS (added 2026-12-04 after the Claude and Codex round-1 review, review_r1.md):
- C1 coverage: a session without a 15:00 mark is skipped; the next return spans it within one
  contract and counts as one of the 126 (or 21, 63, 252). Never make a decision flat because a
  holiday half-session or a vendor gap has no mark.
- Look up a contract's tick by instrument id AND symbol AND date (ids and symbols are reused).

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order and per leg. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A reversal is two orders per leg, entry or exit one, a roll two per leg; a scaled position
  (secondary 5) pays |change in weight| x the 3k order cost per leg. The stress is one tick + USD 2.50
  per contract per round trip per leg.
- Statistics per month (per trade for secondary 6); Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst month, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark and every GSW row not
  usable at it, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No month drops silently (assert months = flattener + steepener + flat + listed exclusions).
- The repository is public: no raw prices, yields or curve values in delivered files; monthly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/HLW-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`HLW-1/H1/base`, `HLW-1/S1/lookback21`, `HLW-1/S2/lookback63`,
  `HLW-1/S3/lookback252`, `HLW-1/S4/zf`, `HLW-1/S5/scaled`, `HLW-1/S6/impulse`, `HLW-1/S7/gsw1y`,
  `HLW-1/B/static-flattener`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_month`, `nw_t`; `net_bp_per_trade` for S6), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/HLW-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, months, reversals, flattener share,
concentration, by year; the benchmark; the three diagnostics; the 7 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Hanson, Lucca and
Wright (Table 3 and appendix Table A.9); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
