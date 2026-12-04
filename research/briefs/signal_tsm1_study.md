ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: TSM-1, front-end time-series momentum in Treasury futures. The pre-registration is attached
(`research/signals/TSM-1/README.md`); read `research/signals/PROCESS.md` too. Background:
`research/signals/QUEUE_proposal_2026-12-03.md` section 16 (Sihvonen, Review of Finance 2024; Huang
et al., JFE 2020, against). H1: at 15:00 New York on each week's last trading session, the sign of
ZT's summed 15:00-to-15:00 returns over the last 21 sessions sets a long or short ZT position of USD
3k DV01, held to the next decision; trade only when the target changes. Implement the
pre-registration exactly (marks, single-contract returns and rolls, windows, costs, statistics, the
always-long benchmark, the FOMC-week diagnostic, the 5-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/TSM-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/TSM-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.tsm1` (the CARRY-1
extract): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours, `is_front`; the
old contract has NO bars on the day the front switches, so roll at 15:00 on the session before the
switch), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's
execution-cost table (`ustalpha.eval.desk_cost.load`). FOMC statement dates:
`configs/calendars/fomc_dates.csv` (diagnostic only). Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS (added 2026-12-04 after the Claude and Codex round-1 review, review_r1.md):
- C1 coverage: a session without a 15:00 mark is skipped; the next return spans it within one
  contract and counts as one of the 21 (or 63). A signal is undefined only when fewer than 21 such
  returns exist. Never drop a week because a holiday half-session has no mark.
- Look up a contract's tick by instrument id AND symbol AND date (ids and symbols are reused).

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. A
  reversal is two orders, entry or exit one, a roll two; a scaled position (secondary 5) pays
  |change in weight| x the 3k order cost. The stress is one tick + USD 2.50 per contract per round trip.
- Statistics per week (per month for secondary 2); Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst week, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark and show the signals and
  positions are unchanged. Returns never cross a contract roll. No week drops silently (assert weeks
  = long + short + flat + listed exclusions).
- The repository is public: no raw prices in delivered files; weekly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/TSM-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`TSM-1/H1/base`, `TSM-1/S1/zf`, `TSM-1/S2/monthly`,
  `TSM-1/S3/longonly`, `TSM-1/S4/lookback63`, `TSM-1/S5/scaled`, `TSM-1/B/always-long`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_week`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/TSM-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, weeks, position changes, long/short/flat
shares, concentration, by year; the benchmark; the diagnostics; the 5 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Sihvonen and with
Huang et al.; (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
