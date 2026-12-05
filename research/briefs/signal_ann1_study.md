ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: ANN-1, the announcement-day premium in ZN. The pre-registration is attached
(`research/signals/ANN-1/README.md`); read `research/signals/PROCESS.md` too. Background:
`research/signals/QUEUE_proposal_2026-12-03.md` section 19 (Savor and Wilson, JFQA 2013). H1: long
ZN at USD 3k DV01 from the 15:00 New York mark of the session before each NFP, CPI or PPI release day
to the 15:00 mark of the release day, skipping release days inside FOMC-1's hold or on FOMC
statement days and the last three sessions of a month. Implement the pre-registration exactly
(marks, single-contract returns, events and exclusions, windows, costs, statistics, the non-release
benchmark, the 6-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/ANN-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/ANN-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar from 2024-01-01 on is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.ann1` (the ATT-1
extract): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours, `is_front`; the
old contract has NO bars on the day the front switches; hold each event in the release day's front
contract, as the pre-registration's section 1 says), `events()` (the BLS 08:30 calendar), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's
execution-cost table (`ustalpha.eval.desk_cost.load`). FOMC statement dates:
`configs/calendars/fomc_dates.csv` (exclusions). Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS (added 2026-12-04 after the Claude and Codex round-1 review, review_r1.md):
- ~~C1 coverage: "the session before the release day" is the last session with a 15:00 mark (a CME
  holiday half-session such as July 4 has none and is skipped); never drop an event for that reason.~~
  Replaced 2026-12-05 (README Amendment 1): the pre-registered rule binds ANN-1. "The session before
  the release day" is the previous CME session, a holiday half-session such as July 4 included; if
  the hold has no 15:00 mark there in the held contract, list the event and drop it.
- Look up a contract's tick by instrument id AND symbol AND date (ids and symbols are reused).

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. Two
  orders per event (entry and exit). The stress is one tick + USD 2.50 per contract per round trip.
- Statistics per event (NW across events in date order); Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst event, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each entry's 15:00 mark and show the event list,
  exclusions and positions are unchanged (they use only the published calendars). Returns never
  cross a contract roll. No event drops silently (assert calendar release days = traded + excluded
  by rule + listed data drops).
- The repository is public: no raw prices in delivered files; event tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/ANN-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`ANN-1/H1/base`, `ANN-1/S1/nfp`, `ANN-1/S2/cpi`,
  `ANN-1/S3/zf`, `ANN-1/S4/zb`, `ANN-1/S5/noexcl`, `ANN-1/S6/prerelease`, `ANN-1/B/nonrelease`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_event`, `nw_t`; `net_bp_per_session` for B), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/ANN-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, events, exclusions by rule,
concentration, by year, by series; the benchmark and difference; the 6 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Savor and Wilson; (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
