ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude will compare the four
studies line by line, critique each one, and you will revise once. Work at your maximum rigour:
this is the first signal of the desk and every number will be published with your name on it.

SIGNAL: GK-112, post-release first-minute reversal. The pre-registration is attached
(`research/signals/GK-112/README.md`): it fixes the primary specification, windows, statistics,
placebos, multiple-testing family and kill criteria. Implement it exactly. You may add your own
ideas as clearly labelled EXPLORATORY variants, but every variant you evaluate must be counted and
reported (the multiple-testing family grows with each one).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/GK-112/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else (out-of-scope edits are reverted automatically). Never read
`~/.config/`, `.env` files or anything outside this worktree except the data below. No network.
INDEPENDENCE: do not read other researchers' folders under `research/signals/GK-112/` or their
git history (`git log`/`git show` of those paths); your logs are checked for it.

DATA: `USTALPHA_DATA_DIR` points at the study extract (the holdout 2024-01-01..2025-07-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.gk112`:
- `events()`: 08:30 ET BLS release mornings (`session_date`, `time_utc`, `kinds`);
- `bars_1s(root, start, end)`: front-contract 1-second OHLCV, 07:30-12:30 New York, every weekday
  (release and placebo days), roots ZT ZF ZN TN ZB UB, 2010-06-07..2026-11-20 minus the holdout.
  Bars are trade-only (no row = no trade in that second); `ts` is the second's start (UTC);
  `bars_1s_windows(root, windows)` returns bars for many [start, end) windows in one range
  join: use it (one query per event is far too slow);
- `bars_1m(root)`: front-contract 1-minute panel, full session, with `available_at`,
  `roll_session`, `degraded`, `mdp2_era`;
- `spreads()`: front-contract best bid/ask per second, 08:25-09:05 on release days from
  2025-11-28 (for the cost model);
- `manifest()`: windows and counts. Also in the extract: `instruments.parquet`, `rolls.parquet`,
  `dataset_condition.parquet`, `quality.csv`.
Run Python with `.venv/bin/python <file>` (the environment is already installed; no network).
Tick sizes: ZT 1/256, ZF 1/128, ZN 1/64, TN 1/64, ZB 1/32, UB 1/32 (points); contract face value
$200,000 for ZT, $100,000 otherwise.

WHAT TO DELIVER (all under `research/signals/GK-112/<you>/`):
1. `study.py`: one script that recomputes everything from the extract, deterministic, causal
   (every value at decision time uses only data timestamped before it), with small pure functions.
   Include an `assert_causal`-style self-check: corrupt every bar after the decision time of an
   event and show the signal for that event does not change.
2. `results.json`: machine-readable headline numbers, exactly these keys for the primary spec on
   each window (development, validation, seen): n_events, mean_net_pbps, median_net_pbps,
   nw_t, hit_rate, sharpe_ann, ic_spearman, ic_nw_t, slope_fwd_on_r1, mean_gross_pbps,
   cost_pbps_roundtrip; plus `secondary` (list of every variant with the same keys and its
   parameters), `placebos`, `delay_decay`, `by_kind`, `by_root`, `by_year`, `by_vol_tercile`,
   `by_era`, `n_variants_evaluated`.
3. `REPORT.md`: (a) what you did, step by step, and every deviation from the pre-registration
   with the reason; (b) the primary result per window, with your verdict against each kill
   criterion; (c) robustness, placebos, delay decay, multiple-testing adjustment (Holm on the
   secondary family; deflated Sharpe of the best variant); (d) data problems you found (missing
   bars, roll issues, odd events, cost assumptions), with evidence; (e) what you would change in
   the design and why; (f) a one-paragraph plain-language explanation of how the signal is built
   from raw data to the trade, for the website.
4. Figures (PNG) only if they explain a result: cumulative net P&L by window, average price path
   around the release (t = -5 to +40 minutes) split by the sign of the first-minute move.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. Type hints, docstrings, no hidden state, no
full-sample normalisation, no lookahead, UTC tz-aware timestamps, units in names (`_pbps` price
bps, `_usd`). State uncertainty. If a number looks too good, find the bug before reporting it.
Finish with `make format && make check` passing.
