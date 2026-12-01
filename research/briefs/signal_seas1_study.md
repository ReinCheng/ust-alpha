ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the four studies
line by line, critiques each one, and you revise once. The desk wants signals that reach an annual
Sharpe of 2-3 after its real execution cost: push this signal to its limit, honestly.

SIGNAL: SEAS-1, intraday momentum into the 15:00 close. The pre-registration is attached
(`research/signals/SEAS-1/README.md`): H1 = ZN, at 14:30 New York take sign(return from the
previous trading day's 15:00 price to today's 14:30 price), exit at 15:00, every trading day
(Baltussen, Da, Lammers and Martens, JFE 2021: government bond futures, timing Sharpe 1.62 before
costs, 1974-2020). Decisions use the desk's execution cost at USD 3k DV01 per order; the 1-tick
research cost is the stress. Implement the pre-registration exactly (calendar, prices at clocks,
contract, signals, costs, windows, statistics, placebo, the 131-test family, robustness, kill
criteria). Then, clearly labelled EXPLORATORY and counted, search for the best version you can find
on development only (contracts, baskets, curve or DV01-neutral versions, windows, predictors,
sizing, filters known at the decision time) and report its validation.

THE DESK COST is in the extract as `desk_cost.toml`: per order, cost_bp (yield) = c1 + c2 × k with
k the order's DV01 in USD thousands, all-in, valid inside [dv01_min_k, dv01_max_k]; a round trip is
two orders. Load with `ustalpha.eval.desk_cost.load(ustalpha.studies.seas1.study_dir() /
"desk_cost.toml")`; futures are keyed by root. CONFIDENTIAL: never write its parameters (or an
instrument's per-size cost) into a delivered file; report P&L, t and Sharpe only.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/SEAS-1/<you>/` where <you> is codex, grok or gemini. Write EVERY file, scratch
included, inside that folder. Do not edit library code, configs or anything else. Never read
`~/.config/`, `.env` files or anything outside this worktree except the data below. No network. One
command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/SEAS-1/` or their git history. You may read earlier studies
(`research/signals/*/`) for conventions that worked (EOM-1 is closest for the calendar and contract
rules).

DATA: `USTALPHA_DATA_DIR` points at the study extract (everything from 2023-01-01 on is physically
absent). Read it with `ustalpha.studies.seas1`: `bars_1m(root)` (1-minute trade bars of the
session's FRONT and SECOND contract, `is_front`, 07:00-16:00 New York, roots ZT ZF ZN TN ZB UB,
2010-06-08..2022-12-30; no row = no trade that minute; `ts` = minute start, UTC); `sessions()`;
`manifest()`; also `instruments.parquet` (tick = `min_price_increment`; match `instrument_id` AND
`raw_symbol` and the date inside `first_seen`..`last_seen`), `rolls.parquet`, `quality.csv`,
`dataset_condition.parquet`. Calendars in `configs/calendars/` (FOMC statement times in
`fomc_events.csv`) and `configs/events/` (08:30 releases). Durations (fixed): ZT 1.9, ZF 4.1,
ZN 6.3, TN 8.4, ZB 13.5, UB 18.5. Run Python with `.venv/bin/python <file>`.

CONVENTIONS (from earlier reviews): price at a clock = close of the last 1-minute bar starting
strictly before the clock; never splice contracts inside a trade; development and validation never
pooled; any cut point uses only earlier data; Holm with one-sided p for strategy cells and
two-sided for contrasts; deflated Sharpe (Bailey and Lopez de Prado 2014) with the cross-sectional
variance of the trial Sharpes; concentration lines beside every headline; units in names (`_pbps`,
`_bp`, `_usd`); never write raw prices into a delivered file.

DELIVER (under `research/signals/SEAS-1/<you>/`): `study.py` (recomputes everything from the
extract; deterministic, causal; a self-check that corrupting every bar from 14:30 on leaves the
position unchanged), `results.json` (H1 per window at the desk cost and at the stress; USD per day
at USD 3k DV01; annual Sharpe; concentration; by year; placebo; the family with holm_p;
conditioners; robustness; kill criteria; your exploratory best with its specification, variants
searched, development and validation; n_variants_evaluated), `REPORT.md` ((a) what you did and
every deviation; (b) results and kill verdicts; (c) comparison with Baltussen et al.; (d) family,
conditioners, placebo, robustness; (e) data problems; (f) how far the signal can be pushed and
what you would change; (g) a plain-language paragraph). Figures only if they explain a result.
Finish with `make format && make check` passing.
