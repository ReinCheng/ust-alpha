ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: VVR-1, the equity volatility-to-volume ratio and ZF in 12 monthly tranches. The
pre-registration is attached (`research/signals/VVR-1/README.md`); read `research/signals/PROCESS.md`
too (sections 2b and 3 bind) and the extract's data report `research/data_reports/coi1_vvr1_extracts.md`.
Background: `research/signals/QUEUE_proposal_2026-12-04b.md` card 28. H1: per month, VVR = mean |daily
ES front log return (15:59 closes, same contract)| / mean daily dollar volume (all ES outrights x
front close x 50, plus MES x 5), using sessions closed before the decision; S = log VVR_t - log
VVR_{t-12}; at each month-end decision (15:00 New York, last trading session) open a tranche of
sign(S)/12 units of ZF (USD 3k DV01), held 12 months; the position is the sum of live tranches.
Implement the pre-registration exactly (marks, single-contract returns and rolls, windows by
calendar month of P&L, costs, statistics incl. the lag-12 NW t, both benchmarks, diagnostics, the
5-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/VVR-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/VVR-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.vvr1` (the CARRY-1
extract plus an equity daily table): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract,
all hours, `is_front`; the old contract has NO bars on the day the front switches, so roll at 15:00 on
the session before the switch), `equity_daily(root)` for ES, MES, NQ, YM, RTY (one row per equity
session: front symbol, same-contract 15:59 close and previous close, all-outright contracts traded,
multiplier, flags; read its docstring), `sessions()`, `manifest()`; `desk_cost.toml` in the extract
directory is the desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Month-end calendar:
the extract's sessions. Run Python with `.venv/bin/python <file>` (or `uv run --locked python`).
XMOM-1's 12-month ES sign for the diagnostic: rebuild it from `research/signals/XMOM-1/README.md` on
the ES closes here, or say you could not.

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
- Causality self-check: corrupt every price after each decision's 15:00 mark, and every equity row of a session
  that closes after it, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No month drops silently (assert months = scored + listed exclusions).
- The repository is public: no raw prices, open interest or volumes in delivered files; monthly tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/VVR-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`VVR-1/H1/base`, `VVR-1/S1/three-index`, `VVR-1/S2/zscore`, `VVR-1/S3/one-month`,
  `VVR-1/S4/zn`, `VVR-1/S5/zt`, `VVR-1/B/always-long`, `VVR-1/B/vol-only`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_month`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/VVR-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, months, mean |w|, long/short shares,
concentration, by year; both benchmarks; the diagnostics; the 5 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Schraeder, Sojli, Subrahmanyam and Tham (2023); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
