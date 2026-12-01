ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line
by line, critiques each one, and you revise once. The desk wants signals that reach an annual Sharpe
of 2-3 after its real execution cost, earning about USD 3k a day on USD 3k of DV01: push this
signal to its limit, honestly.

SIGNAL: SEAS-2, time-of-day drift across the 23-hour CME session. The pre-registration is attached
(`research/signals/SEAS-2/README.md`). H1 = ZN hour book: on DEVELOPMENT ONLY compute each clock
hour's mean return (18:00-19:00 ... 16:00-17:00 New York; from the open of the hour's first minute,
else the last close before it, to the same price of the next hour) and its Newey-West t; hold every
session, for one hour, sign(mean) in every hour with development |t| >= 2.0; desk cost per hour
traded; judged in validation. H2: ZN, position -sign(previous session's 15:00 -> 08:19 return) from
08:20 to 15:00. Implement the pre-registration exactly (full sessions, contract, buckets, H1, H2,
the 42-book family, conditioners, kill criteria with the one-tick stress). Then, clearly labelled
EXPLORATORY and counted, search for the best version on development only: other contracts and
baskets, bucket widths and offsets, hour books chosen by other rules, day-of-week and event filters,
conditioning on the previous session's move, sizing. Report its validation.

THE DESK COST is in the extract as `desk_cost.toml`: per order, cost_bp (yield) = c1 + c2 × k with
k the order's DV01 in USD thousands, all-in, valid inside [dv01_min_k, dv01_max_k]; a round trip is
two orders. Load with `ustalpha.eval.desk_cost.load(ustalpha.studies.seas2.study_dir() /
"desk_cost.toml")`; futures are keyed by root. CONFIDENTIAL: never write its parameters (or an
instrument's per-size cost) into a delivered file; report P&L, t and Sharpe only.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/SEAS-2/<you>/` where <you> is codex, grok or gemini. Write EVERY file, scratch
included, inside that folder. Do not edit library code, configs or anything else. Never read
`~/.config/`, `.env` files or anything outside this worktree except the data below. No network. One
command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/SEAS-2/` or their git history. You may read earlier studies
(`research/signals/*/`, OFI-1 and SEAS-1 are closest, `review_r1.md` has
conventions C1-C4).

DATA: `USTALPHA_DATA_DIR` points at the SEAS-2 study extract (every session from 2023-01-01 on is
physically absent). Read it with `ustalpha.studies.seas2`: `bars_1m(root)` (1-minute trade bars of
the session's FRONT and SECOND contract, `is_front`, ALL hours, CME session from 18:00 the previous
evening to 17:00 New York, roots ZT ZF ZN TN ZB UB; `ts` = minute start, UTC; `session_date` = CME
session); `sessions()` (ZN bar count, first and last bar, first- and last-hour flags); `manifest()`;
also `instruments.parquet`, `rolls.parquet`, `quality.csv`, `dataset_condition.parquet`. Calendars
in `configs/calendars/` and `configs/events/`. Durations (fixed): ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4
(TN only from 2016-01-12), ZB 13.5, UB 18.5. Run Python with `.venv/bin/python <file>`.
Vectorise; never loop over minutes.

CONVENTIONS: a decision at minute end t uses only bars of minutes that ended by t; entry at
the open of the bar starting at t; never splice contracts inside a trade; development and
validation never pooled; any threshold uses only earlier days; Holm with one-sided p for
strategy cells and two-sided for contrasts; deflated Sharpe (Bailey and Lopez de Prado 2014) with
the cross-sectional variance of the trial Sharpes; concentration lines beside every headline; units
in names (`_pbps`, `_bp`, `_usd`); never write raw prices into a delivered file.

DELIVER (under `research/signals/SEAS-2/<you>/`): `study.py` (recomputes everything from the extract;
deterministic, causal; a self-check that corrupting every bar from the decision on leaves the
decision unchanged), `results.json` (H1 per window at the desk cost and at the stress: trades,
trades a day, mean net per trade, daily net, USD per day at USD 3k DV01, NW t, annual Sharpe,
gross; concentration; by year; placebo; H2; the family with holm_p; conditioners;
kill criteria; the desk view of positive cells; your exploratory best with its specification,
variants searched, development and validation; n_variants_evaluated), `REPORT.md` ((a) what you did
and every deviation; (b) results and kill verdicts; (c) comparison with the evidence; (d) family,
conditioners, placebo; (e) data problems; (f) how far the signal can be pushed and what you would
change; (g) a plain-language paragraph). Figures only if they explain a result. Finish with
`make format && make check` passing.
