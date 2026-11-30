ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the four studies
line by line, critiques each one, and you revise once. Work at your maximum rigour: every number is
published on the desk's website with your name on it.

SIGNAL: EOM-1, the month-end duration bid. The pre-registration is attached
(`research/signals/EOM-1/README.md`): it fixes the calendar, the contract rule, the clocks, the
primary trade (long ZN over the last 3 trading days of the month, 15:00 New York to 15:00), costs,
windows, statistics, placebo, secondary family, conditioners and kill criteria. Implement it
exactly. Your own ideas are welcome as clearly labelled EXPLORATORY variants; count and report
every variant you evaluate. Evidence: Hartley and Schwarz (2019), "Predictable End-of-Month
Treasury Returns": 1990-2018 Treasury futures earn their whole term premium in the last few days of
the month (10-year futures +0.17% over the last 3 days, t about 8); the question is whether this
holds in 2010-2022 futures, and after the paper's sample, net of costs.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/EOM-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else (out-of-scope edits are reverted). Never read `~/.config/`, `.env` files or
anything outside this worktree except the data below. No network. Write temporary files only inside
your folder, never `/tmp`. One command per shell call. INDEPENDENCE: do not read other researchers'
folders under `research/signals/EOM-1/` or their git history; your logs are checked. You may read
the GK-112 and AUC-1 studies (`research/signals/GK-112/`, `research/signals/AUC-1/`), their reviews
and FINAL.md for conventions that worked.

DATA: `USTALPHA_DATA_DIR` points at the study extract (everything from 2022-07-01 on is physically
absent; do not try to obtain it). Read it with `ustalpha.studies.eom1`:
- `bars_1m(root)`: 1-minute trade bars (no row = no trade that minute; `ts` = the minute's start,
  UTC) of the session's FRONT and SECOND contract (`is_front`), 11:00-17:00 New York, every
  weekday, roots ZT ZF ZN TN ZB UB, 2010-06-08..2022-06-30. Month-ends often fall in roll weeks:
  price entry and exit in the SAME contract (the front of the entry session), never splice.
- `sessions()`: CME sessions with bar counts, first and last bar time on the session's own
  New York date, and `regular` (more than 300 one-minute bars).
- `manifest()`. Also in the extract: `instruments.parquet` (tick = `min_price_increment`; CME
  reuses `instrument_id`: match on `instrument_id` AND `raw_symbol` and the date inside
  `first_seen`..`last_seen`), `rolls.parquet`, `dataset_condition.parquet`, `quality.csv`.
- Public calendars in `configs/`: `calendars/treasury_auctions_notes_bonds.csv` (issue dates and
  offering amounts for H-E1), `calendars/fomc_dates.csv`, `events/*.csv` (BLS releases).
Run Python with `.venv/bin/python <file>` (environment installed; no network). Contract face value
$200,000 for ZT, $100,000 otherwise. Durations (fixed): ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5,
UB 18.5.

CONVENTIONS (agreed in the GK-112 and AUC-1 reviews):
- "Price at the clock" = close of the last 1-minute bar starting strictly before the clock; on an
  early-close day, the day's last trade.
- Costs = one tick of that contract on that date + USD 2.50 per round trip, at the entry price.
- Headline means per month; development and validation separately, never pooled.
- Any cut point uses only earlier months (trailing or expanding).
- Count distinct cells for Holm and the deflated Sharpe (Bailey and Lopez de Prado 2014 with the
  cross-sectional variance of the trial Sharpes).
- Units in names: `_pbps` price bps, `_bp` yield-equivalent bp, `_usd`.

WHAT TO DELIVER (all under `research/signals/EOM-1/<you>/`):
1. `study.py`: one script that recomputes everything from the extract, deterministic, causal, with
   small pure functions, and a self-check (corrupt every bar after the entry minute and show the
   entry price and the decision to trade are unchanged).
2. `results.json` with, for the primary trade on each window (development, validation):
   n_months, mean_net_pbps, mean_net_bp, median_net_bp, nw_t, hit_rate, sharpe_ann,
   mean_gross_pbps, gross_nw_t, mean_cost_pbps; plus `daily_profile` (E-9..E+3), `placebo`
   (other-days 3-day hold; first 3 days of next month), `secondary` (every cell with parameters and
   holm_p), `conditioners` (H-E1..H-E4), `robustness`, `kill_criteria` (verdict and evidence),
   `n_variants_evaluated`, `deflated_sharpe_best`, and every month excluded with its reason.
3. `REPORT.md`: (a) what you did and every deviation with its reason; (b) primary result per window
   and your verdict on each kill criterion; (c) comparison with Hartley and Schwarz; (d) placebo,
   daily profile, robustness, conditioners, multiple testing; (e) data problems found, with
   evidence; (f) what you would change and why; (g) a one-paragraph plain-language explanation for
   the website.
4. Figures (PNG) only if they explain a result: the average daily return profile around month end,
   cumulative net P&L by window.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. Type hints, docstrings, no hidden state, no
full-sample normalisation, no lookahead, UTC tz-aware timestamps. State uncertainty. If a number
looks too good, find the bug before reporting it. Finish with `make format && make check` passing;
delete scratch files you do not deliver.
