ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the four studies
line by line, critiques each one, and you revise once. Work at your maximum rigour: every number is
published on the desk's website with your name on it.

SIGNAL: FOMC-1, Treasury returns around FOMC meetings. The pre-registration is attached
(`research/signals/FOMC-1/README.md`): it fixes two hypotheses, each with its own kill criteria.
- H1 (decides the status): long ZN from 15:00 New York on T-2 to 15:00 on T+1, T = the statement
  day of a scheduled meeting (Hillenbrand, RFS 2025: almost all of the decline in long Treasury
  yields since 1989 happened in the three days around FOMC announcements).
- H2: at the start of the Chair's press conference, follow or fade the ZN statement move according
  to the sign of the trailing correlation between statement and press-conference moves over the
  previous 8 press conferences; exit 60 minutes after the start (FRBSF WP 2025-30: that
  correlation was positive before the 2022 liftoff and negative after).
Implement the pre-registration exactly: calendar, contract rule, clocks, costs, windows,
statistics, placebo, decomposition, month-end overlap, secondary families, conditioners and kill
criteria. Your own ideas are welcome as clearly labelled EXPLORATORY variants; count and report
every variant you evaluate.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/FOMC-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else (out-of-scope edits are reverted). Write EVERY file, scratch probes
included, inside that folder: never the worktree root, never `/tmp`. Never read `~/.config/`, `.env`
files or anything outside this worktree except the data below. No network. One command per shell
call. INDEPENDENCE: do not read other researchers' folders under `research/signals/FOMC-1/` or their
git history; your logs are checked. You may read the earlier studies (`research/signals/GK-112/`,
`AUC-1/`, `EOM-1/`), their reviews and FINAL.md for conventions that worked; EOM-1 is the closest
(same calendar and contract rules, same 15:00 clock).

DATA: `USTALPHA_DATA_DIR` points at the study extract (everything from 2023-01-01 on is physically
absent; do not try to obtain it). Read it with `ustalpha.studies.fomc1`:
- `bars_1m(root)`: 1-minute trade bars (no row = no trade that minute; `ts` = the minute's start,
  UTC) of the session's FRONT and SECOND contract (`is_front`), 11:00-17:00 New York, every
  weekday, roots ZT ZF ZN TN ZB UB, 2010-06-08..2022-12-30. Price entry and exit in the SAME
  contract (chosen at entry by the rule in the README), never splice.
- `sessions()`: CME sessions with bar counts, first and last bar time on the session's own
  New York date, and `regular`.
- `manifest()`. Also in the extract: `instruments.parquet` (tick = `min_price_increment`; CME
  reuses `instrument_id`: match on `instrument_id` AND `raw_symbol` and the date inside
  `first_seen`..`last_seen`), `rolls.parquet`, `dataset_condition.parquet`, `quality.csv`.
- Public calendars in `configs/calendars/`: `fomc_events.csv` (every FOMC statement since 2010:
  release time `statement_et`, `scheduled`, `sep`, press-conference start `press_conference_et`;
  New York clock; from the San Francisco Fed USMPD), `fomc_dates.csv` (statement and minutes days
  from the Federal Reserve's pages); `configs/events/*.csv` (BLS releases, for the payroll/CPI
  robustness check). Calendar rows after 2022 are public dates, not market data; you have no prices
  for them.
Run Python with `.venv/bin/python <file>` (environment installed; no network). Contract face value
$200,000 for ZT, $100,000 otherwise. Durations (fixed): ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5,
UB 18.5.

CONVENTIONS (agreed in the GK-112, AUC-1 and EOM-1 reviews):
- "Price at the clock" = close of the last 1-minute bar starting strictly before the clock; on an
  early-close day, the day's last trade.
- Trading day = a regular CME session that trades to at least 13:00 New York on its own date
  (Globex holiday half sessions and Good Friday are not bond-market days).
- Contract = the entry session's front unless its first notice day (last business day of the month
  before its expiry month) is on or before the exit day; then the entry session's second contract.
- Costs = one tick of that contract on that date + USD 2.50 per round trip, at the entry price;
  the 1.5-tick stress scales the tick only. Placebos compare gross with gross.
- Headline means per event; development and validation separately, never pooled.
- Any cut point or regime uses only earlier events (trailing or expanding).
- Count distinct cells for Holm and the deflated Sharpe (Bailey and Lopez de Prado 2014 with the
  cross-sectional variance of the trial Sharpes).
- Units in names: `_pbps` price bps, `_bp` yield-equivalent bp, `_usd`.
- The repository is public: never write raw prices (entry or exit prices, bar values) into any
  delivered file; per-event tables carry dates, contract symbols and derived returns only.

WHAT TO DELIVER (all under `research/signals/FOMC-1/<you>/`):
1. `study.py`: one script that recomputes everything from the extract, deterministic, causal, with
   small pure functions, and a self-check for each hypothesis (corrupt every bar from the entry
   minute on and show the entry price and the decision to trade, including H2's direction, are
   unchanged).
2. `results.json` with:
   - `h1`: for the primary trade on each window (development, validation): n_events,
     mean_net_pbps, mean_net_bp, median_net_bp, nw_t, hit_rate, mean_gross_pbps, gross_nw_t,
     mean_cost_pbps; `decomposition` (T-2..T+2 days and the statement-day split); `placebo`;
     `month_end_overlap` (overlapping vs non-overlapping, each with n, mean_net_pbps, nw_t);
     `secondary` (every cell with parameters and holm_p); `conditioners` (H-F1..H-F4);
     `robustness`; `kill_criteria` (verdict and evidence for each); `deflated_sharpe_best`.
   - `h2`: the primary on each window (n_events, n_traded, mean_net_pbps, nw_t, hit_rate,
     mean_gross_pbps, mean_cost_pbps, n_follow, n_fade); correlation of statement and
     press-conference moves by year; `secondary` (47 tests with holm_p); `kill_criteria`.
   - `n_variants_evaluated`, and every event excluded with its reason.
3. `REPORT.md`: (a) what you did and every deviation with its reason; (b) primary results per
   window and your verdict on each kill criterion (H1 and H2); (c) comparison with Hillenbrand and
   with FRBSF WP 2025-30; (d) placebo, decomposition, month-end overlap, robustness, conditioners,
   multiple testing; (e) data problems found, with evidence; (f) what you would change and why;
   (g) a one-paragraph plain-language explanation for the website.
4. Figures (PNG) only if they explain a result: average cumulative ZN return from T-5 to T+5;
   cumulative net P&L by window.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. Type hints, docstrings, no hidden state, no
full-sample normalisation, no lookahead, UTC tz-aware timestamps. State uncertainty. If a number
looks too good, find the bug before reporting it. Finish with `make format && make check` passing;
delete scratch files you do not deliver.
