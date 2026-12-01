ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the four studies
line by line, critiques each one, and you revise once. Work at your maximum rigour: every number is
published on the desk's website with your name on it.

SIGNAL: ZQ-1, the risk premium in Fed funds futures. The pre-registration is attached
(`research/signals/ZQ-1/README.md`): it fixes two hypotheses, each with its own kill criteria.
- H1 (decides the status): buy the 30-day Fed funds future (ZQ) for the month six months ahead at
  the settlement on the last trading day of each month and hold it to final settlement
  (Piazzesi and Swanson, JME 2008: 1988-2005 average excess returns 2.9-30.7 bp per trade for
  horizons 1-6 months, t 2.7-3.7, larger in recessions and when payroll growth is weak).
- H2: the same contract, long or short by the sign of a real-time forecast from an expanding OLS of
  past settled excess returns on the futures rate and 12-month payroll growth.
Implement the pre-registration exactly: entry, realized rate (calendar-day average of the official
EFFR, previous business day's rate on non-business days), excess return, costs, windows by
contract month, statistics (Newey-West lag max(floor(4(T/100)^(2/9)), n-1)), secondary family,
conditioners H-Z1..H-Z5, robustness and kill criteria. Your own ideas are welcome as clearly
labelled EXPLORATORY variants; count and report every variant you evaluate.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/ZQ-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else (out-of-scope edits are reverted). Write EVERY file, scratch probes
included, inside that folder: never the worktree root, never `/tmp`. Never read `~/.config/`, `.env`
files or anything outside this worktree except the data below. No network. One command per shell
call. INDEPENDENCE: do not read other researchers' folders under `research/signals/ZQ-1/` or their
git history; your logs are checked. You may read the earlier studies (`research/signals/GK-112/`,
`AUC-1/`, `EOM-1/`, `FOMC-1/`), their reviews and FINAL.md for conventions that worked.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every settlement after 2022-12-30 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.zq1`:
- `settle(root)`, root ZQ or SR3: daily settlements of outright contracts (`symbol`,
  `instrument_id`, `expiration` = New York date of the last trading day, `tick` =
  `min_price_increment`, `trade_date`, `settle_px`, `open_interest`, `cleared_volume`, `is_final`
  for the exchange final settlement when present: 68 of the ZQ contracts). Use `expiration` to
  identify the contract month: CME reuses symbols across decades.
- `macro(series)`: `effr` and `sofr` (daily, percent, to 2022-12-30) and `payems` (nonfarm payrolls,
  thousands, LATEST vintage, reference months to 2022-11; use reference month t-1 at entry t).
- `manifest()`.
Run Python with `.venv/bin/python <file>` (environment installed; no network). One ZQ contract =
USD 5 million notional; USD 41.67 per bp of rate.

CONVENTIONS (agreed in earlier reviews):
- Headline means per trade; development and validation separately, never pooled; windows by the
  contract month (the month whose rate settles the trade).
- Any cut point, median or regression uses only information available at entry (expanding windows;
  a past trade counts only once its contract has settled).
- Costs = one tick of that contract on the entry date + USD 2.50 per contract, once per trade.
- Count distinct cells for Holm (one-sided p for strategy cells whose sign the rule fixes, two-sided
  for contrasts) and the deflated Sharpe (Bailey and Lopez de Prado 2014 with the cross-sectional
  variance of the trial Sharpes).
- Concentration lines beside every headline: median, 5% winsorised mean (cut points from that
  window), the largest single trade and the mean without it, and the leave-one-out range of t.
- Units in names: `_bp` bp of rate, `_usd`.
- The repository is public: never write raw prices (settlement prices) into any delivered file;
  per-trade tables carry dates, contract months and derived returns only.

WHAT TO DELIVER (all under `research/signals/ZQ-1/<you>/`):
1. `study.py`: one script that recomputes everything from the extract, deterministic, causal, with
   small pure functions, and a self-check (corrupt every settlement after the entry date and show
   the entry price and H2's position are unchanged).
2. `results.json` with `h1` (primary per window: n_trades, mean_net_bp, median_net_bp, nw_t,
   nw_lag, hit_rate, mean_gross_bp, mean_cost_bp, annualized_net_bp; concentration; by_year; zlb vs
   not; secondary 12 horizons with holm_p; conditioners H-Z1..H-Z5; robustness; kill_criteria;
   deflated_sharpe_best), `h2` (per window: n_trades, n_long, n_short, mean_net_bp, nw_t,
   hit_rate; the fitted coefficients at the end of each window; kill_criteria), `sr3_validation`,
   `n_variants_evaluated`, and every excluded trade with its reason.
3. `REPORT.md`: (a) what you did and every deviation with its reason; (b) primary results per
   window and your verdict on each kill criterion (H1 and H2); (c) comparison with Piazzesi and
   Swanson; (d) by year, zero lower bound, conditioners, multiple testing, SR3; (e) data problems
   found, with evidence; (f) what you would change and why; (g) a one-paragraph plain-language
   explanation for the website.
4. Figures (PNG) only if they explain a result: excess return of each trade by contract month;
   cumulative net P&L by window.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. Type hints, docstrings, no hidden state, no
full-sample normalisation, no lookahead, UTC tz-aware timestamps where times appear. State
uncertainty. If a number looks too good, find the bug before reporting it. Finish with
`make format && make check` passing; delete scratch files you do not deliver.
