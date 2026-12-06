ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: LIQ-1, the liquidity-provision state as a sizing rule for two existing fades. The
pre-registration is attached (`research/signals/LIQ-1/README.md`); read `research/signals/PROCESS.md`
too (sections 2b and 3 bind), the base rules' pre-registrations (`research/signals/ONI-1/README.md`;
`research/signals/OFI-1/README.md`, `HOLDOUT.md` and `claude/round2.py` variant `v01` for OFI-1b) and
their published reports (`research/signals/ONI-1/{claude,codex}/REPORT.md`, `research/signals/OFI-1/`)
for the numbers you must reproduce. Background: `research/signals/QUEUE_proposal_2026-12-05c.md` card
43. H1: every ONI-1 H1 trade (unchanged) takes w = clip(k, 0.5, 2) units, where k = the VIX close
dated strictly before the signal session's date divided by the median of the 252 last closes dated
before it. The decision statistic is Delta = sum over the session's trades of (w / w_bar - 1) x unit
net P&L (w_bar = the window's mean w over its trades), and the Sharpe of the scaled daily series
against the unscaled one. Implement the pre-registration exactly (the reproduction gate first,
definitions 1-7, statistics, benchmarks (a)-(c), diagnostics, the 6-test secondary family, H2 as a
reported line, kill criteria 1-6).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/LIQ-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else (you may import, never modify, the published ONI-1 and OFI-1 study
code). Write EVERY file inside that folder: never the worktree root, never `/tmp`. Never read
`~/.config/`, `.env` files or anything outside this worktree except the data below. No network. One
command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/LIQ-1/` or their git history. You may read the published ONI-1 and OFI-1 folders.

DATA: `USTALPHA_DATA_DIR` points at the LIQ-1 study extract (every bar, flow, session, roll, VIX and
calendar row dated 2023-01-01 or later is physically absent; do not try to obtain it, and do not read
holdout-dated rows of the calendars or of any file under `configs/`). Read it with
`ustalpha.studies.liq1`:
- the top level is the ONI-1 extract unchanged, so `ustalpha.studies.oni1` and the published ONI-1
  study code read it as is: `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, ALL
  hours, `is_front`; `ts` is the bar start in UTC; convert to New York time with DST),
  `tickflow_1m(root)` for ZT-UB (07:00-16:00 ET), `sessions()`, `rolls()`, `instruments()`;
- `vix()`: the VIX close by observation date (FRED VIXCLS, 1990-2022). The value dated d is known
  only after 16:00 New York on d: H1 uses closes dated strictly BEFORE the decision date;
- `fomc_events()`, `fomc_dates()`: FOMC rows before 2023;
- `ofi1_dir()`: OFI-1's extract cut to sessions before 2023 (ZT-UB bars and tick-rule flow,
  07:00-16:00; no true flow, no calibration year). To run OFI-1 code on it, run a separate process
  with `USTALPHA_DATA_DIR` set to that folder; `ofi1_bars_1m`, `ofi1_tickflow_1m`, `ofi1_sessions`
  read it from the main process;
- `desk_cost.toml` (top level and in `ofi1/`) holds the desk's cost per order at USD 3k DV01 for each
  root only (`ustalpha.eval.desk_cost.load(...)[root].order_cost_bp(3.0)`; it refuses any other size,
  so OFI-1 `round2.py`'s desk view by size will fail: use only its 3k path or your own code).
Run Python with `.venv/bin/python <file>` (or `uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds; ONI-1's own definitions bind for its trades.

CONVENTIONS:
- Reproduction gate FIRST: before joining any VIX value, reproduce the unscaled ONI-1 H1 and OFI-1b
  numbers listed in the pre-registration's definition 1 (trades within one, means within 0.002 bp)
  and print them. If you cannot, stop and report the difference; do not tune anything to match.
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. A trade of w units pays w
  orders at the 3k per-order cost (definition 5). Never print or write the cost value per order,
  results at any other order size, a by-size view, a size cap or a max-P&L size. The stress is one
  tick + USD 2.50 per contract per round trip, times w.
- Statistics on the daily series (zero on sessions without a trade) and per trade; Newey-West lag
  max(floor(4(T/100)^(2/9)), 2); development and validation separately, never pooled. w_bar is
  computed per window and per rule. The Sharpe bootstrap: stationary blocks, mean length 20
  sessions, 2,000 draws, seed 20261205, sessions resampled jointly for the scaled and unscaled series.
- Concentration beside every headline: Delta by year and each year's share, leave-one-year-out mean
  and t range, the mean without the session of largest |Delta|. Holm one-sided over S1-S6 on Delta;
  deflated Sharpe across H1 and S1-S6 (benchmarks and H2 reported apart).
- Causality self-check: corrupt every VIX value dated on or after each decision date (H1; for S1,
  after it) and show every w is unchanged; corrupt prices and flow after each ONI-1 decision as the
  ONI-1 brief describes and show signals, positions and weights are unchanged. Assert sessions =
  scored + listed exclusions in every window.
- The repository is public: no raw prices, volumes or VIX values in delivered files; daily tables
  carry dates, positions, k and w, states and derived returns only.
- Records: also write `research/signals/LIQ-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`LIQ-1/H1/vix-ratio`, `LIQ-1/S1/same-day`, `LIQ-1/S2/gate`,
  `LIQ-1/S3/vix-level`, `LIQ-1/S4/long-only`, `LIQ-1/S5/price-fade`, `LIQ-1/S6/continuous`,
  `LIQ-1/B/unscaled`, `LIQ-1/B/rv-scaled`, `LIQ-1/B/inverse-vix`, `LIQ-1/H2/ofi1b`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`delta_bp_per_session`, `delta_nw_t`,
  `sharpe_scaled`, `sharpe_unscaled`, `net_bp_per_trade`), `value`, `unit`, `n_obs`, `cost_id`
  (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/LIQ-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (the reproduction gate; H1 per window: U, S and S / w_bar, Delta with NW t, Sharpe of
each and Delta-SR with its interval, net per unit traded, the state table with high minus low, the
slope regressions, the stress, by year and concentration; benchmarks (b) and (c); the diagnostics;
the 6 secondary tests with Holm p; H2 per window labelled "exposed, reported"; kill_criteria with
each verdict; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Nagel (2012) and
Boyarchenko, Larsen and Whelan (2023), including whether the Sharpe or only the mean rises with the
state; (d) data problems; (e) what you would change in round 2; (f) a plain-language paragraph), and
figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
