ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line
by line, critiques each one, and you revise once. The desk wants signals that reach an annual Sharpe
of 2-3 after its real execution cost, earning about USD 3k a day on USD 3k of DV01: push this
signal to its limit, honestly.

SIGNAL: OFI-1, trade-flow imbalance in Treasury futures. The pre-registration is attached
(`research/signals/OFI-1/README.md`). H1 = ZN; at each minute end t from 08:35 to 14:55 New York,
I_5 = (buy − sell volume) / (buy + sell volume) over the 5 minutes ending at t; when |I_5| is at or
above the 80th percentile of |I_5| at the decision clocks of the previous 20 trading days, take
position sign(I_5) from the open of the bar starting at t to the open of the bar starting at t + 5
minutes; one position at a time. Two flows: OFI-1L uses the tick-rule flow from 1-second bars
(2010-2022: development 2010-06-07..2018-12-31, validation 2019..2022); OFI-1F uses true aggressor
flow in the calibration year 2025-12-01..2026-11-27 (already examined by an early quick test, so it
is for design only; its holdout is data not yet recorded). Implement the pre-registration exactly
(calendar, contract, flows, threshold, decision clocks, prices, costs, windows, daily statistics,
flow-beyond-price contrast, placebo, the 341-test family, kill criteria). Then, clearly labelled
EXPLORATORY and counted, search for the best version you can find on development only: contracts,
baskets and DV01-neutral curve versions, look-backs, horizons, normalisations (by volume, by trailing
volume, z-scores), thresholds, sizing by signal strength, combinations with the past return, time of
day and event filters known at the decision time, cross-contract flow (one contract's flow
predicting another's return). Report its validation. Finally, on the calibration year with TRUE
flow: H1 and your best rule, and how true flow compares with the tick rule on the same days.

THE DESK COST is in the extract as `desk_cost.toml`: per order, cost_bp (yield) = c1 + c2 × k with
k the order's DV01 in USD thousands, all-in, valid inside [dv01_min_k, dv01_max_k]; a round trip is
two orders. Load with `ustalpha.eval.desk_cost.load(ustalpha.studies.ofi1.study_dir() /
"desk_cost.toml")`; futures are keyed by root. CONFIDENTIAL: never write its parameters (or an
instrument's per-size cost) into a delivered file; report P&L, t and Sharpe only.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/OFI-1/<you>/` where <you> is codex, grok or gemini. Write EVERY file, scratch
included, inside that folder. Do not edit library code, configs or anything else. Never read
`~/.config/`, `.env` files or anything outside this worktree except the data below. No network. One
command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/OFI-1/` or their git history. You may read earlier studies
(`research/signals/*/`, SEAS-1 is closest: same calendar and contract rules, `review_r1.md` has
conventions C1-C4).

DATA: `USTALPHA_DATA_DIR` points at the study extract (every session from 2023-01-01 to 2025-11-30
is physically absent). Read it with `ustalpha.studies.ofi1`: `bars_1m(root)` (1-minute trade bars of
the session's FRONT and SECOND contract, `is_front`, 07:00-16:00 New York, roots ZT ZF ZN TN ZB UB;
no row = no trade that minute; `ts` = minute start, UTC); `tickflow_1m(root)` (tick-rule buy, sell
and unsigned volume per minute and contract, same rows); `flow_1m(root)` (true aggressor volume,
calibration year only); `sessions()`; `manifest()`; also `instruments.parquet` (tick =
`min_price_increment`; match `instrument_id` AND `raw_symbol` and the date inside
`first_seen`..`last_seen`), `rolls.parquet`, `quality.csv`, `dataset_condition.parquet`. Calendars in
`configs/calendars/` (FOMC statement times in `fomc_events.csv`) and `configs/events/` (08:30
releases). Durations (fixed): ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4 (TN only from 2016-01-12), ZB 13.5,
UB 18.5. Run Python with `.venv/bin/python <file>`. The panel is large (about 2 million minutes per
contract): vectorise; never loop over minutes in Python.

CONVENTIONS: a decision at minute end t uses only bars and flow of minutes that ended by t; entry at
the open of the bar starting at t; never splice contracts inside a trade; development, validation
and calibration never pooled; any threshold uses only earlier days; Holm with one-sided p for
strategy cells and two-sided for contrasts; deflated Sharpe (Bailey and Lopez de Prado 2014) with
the cross-sectional variance of the trial Sharpes; concentration lines beside every headline; units
in names (`_pbps`, `_bp`, `_usd`); never write raw prices into a delivered file.

DELIVER (under `research/signals/OFI-1/<you>/`): `study.py` (recomputes everything from the extract;
deterministic, causal; a self-check that corrupting every bar and flow row from t on leaves the
decision at t unchanged), `results.json` (H1 per window at the desk cost and at the stress: trades,
trades a day, mean net per trade, daily net, USD per day at USD 3k DV01, NW t, annual Sharpe;
concentration; by year; placebo; flow beyond price; H2; the family with holm_p; conditioners; kill
criteria; the desk view of positive cells; your exploratory best with its specification, variants
searched, development and validation; the calibration-year results; n_variants_evaluated),
`REPORT.md` ((a) what you did and every deviation; (b) results and kill verdicts; (c) comparison
with the literature; (d) family, conditioners, placebo, flow beyond price; (e) data problems; (f) how
far the signal can be pushed and what you would change; (g) a plain-language paragraph). Figures only
if they explain a result. Finish with `make format && make check` passing.
