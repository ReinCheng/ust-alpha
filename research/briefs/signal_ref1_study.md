ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line
by line, critiques each one, and you revise once. The desk wants signals that reach an annual Sharpe
of 2-3 after its real execution cost, earning about USD 3k a day on USD 3k of DV01: push this
signal to its limit, honestly.

SIGNAL: REF-1, pre-refunding gains in Treasury futures. The pre-registration is attached
(`research/signals/REF-1/README.md`). Evidence: Wang and Zhao (2025 draft): on the trading day before
each Treasury Refunding Announcement (TRA = the Monday 15:00 ET borrowing-estimates release), 30-year
cash Treasuries earn +24 bp of price on average, 10-year +12.6 bp (1991-2023, t about 3), weaker
with end-of-month controls. H1 = long ZB from 15:00 on the trading day before D to 15:00 on D, where D
is the last regular trading day before the TRA date (`estimates_date` in
`configs/calendars/treasury_refunding.csv`); desk cost at USD 3k DV01 per order. Implement the
pre-registration exactly (event dating, contract, prices, H1, placebo, month-end split, the 30-cell
family, kill criteria). Then, clearly labelled EXPLORATORY and counted, search for the best version
on development only: contracts and baskets, entry and exit clocks (overnight hold into Monday, the
New York open on D, through the 15:00 TRA release), conditioning on expected issuance changes known
before D (for example the sign of the previous refunding's coupon-size change), debt-ceiling periods,
month-end interaction, sizing. Report its validation. Power is low (34 development events): report
t, bootstrap intervals and every event.

THE DESK COST is in the extract as `desk_cost.toml`: per order, cost_bp (yield) = c1 + c2 × k with
k the order's DV01 in USD thousands, all-in, valid inside [dv01_min_k, dv01_max_k]; a round trip is
two orders. Load with `ustalpha.eval.desk_cost.load(ustalpha.studies.ref1.study_dir() /
"desk_cost.toml")`; futures are keyed by root. CONFIDENTIAL: never write its parameters (or an
instrument's per-size cost) into a delivered file; report P&L, t and Sharpe only.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/REF-1/<you>/` where <you> is codex, grok or gemini. Write EVERY file, scratch
included, inside that folder. Do not edit library code, configs or anything else. Never read
`~/.config/`, `.env` files or anything outside this worktree except the data below. No network. One
command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/REF-1/` or their git history. You may read earlier studies
(`research/signals/*/`, OFI-1 and SEAS-1 are closest, `review_r1.md` has
conventions C1-C4).

DATA: `USTALPHA_DATA_DIR` points at the SEAS-2 study extract (every session from 2023-01-01 on is
physically absent). Read it with `ustalpha.studies.ref1`: `bars_1m(root)` (1-minute trade bars of the
session's FRONT and SECOND contract, `is_front`, ALL hours, CME session from 18:00 the previous evening
to 17:00 New York, ZT ZF ZN TN ZB UB; `ts` = minute start, UTC; `session_date` = CME session);
`sessions()`; `manifest()`; also `instruments.parquet`, `rolls.parquet`, `quality.csv`,
`dataset_condition.parquet`. The TRA calendar is `configs/calendars/treasury_refunding.csv` (public,
compiled from Treasury press releases; `estimates_date` = TRA date). Other calendars in
`configs/calendars/` and `configs/events/`. Durations (fixed): ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4 (TN only
from 2016-01-12), ZB 13.5, UB 18.5. Run Python with `.venv/bin/python <file>`.

CONVENTIONS: a decision at minute end t uses only bars of minutes that ended by t; entry at
the open of the bar starting at t; never splice contracts inside a trade; development and
validation never pooled; any threshold uses only earlier days; Holm with one-sided p for
strategy cells and two-sided for contrasts; deflated Sharpe (Bailey and Lopez de Prado 2014) with
the cross-sectional variance of the trial Sharpes; concentration lines beside every headline; units
in names (`_pbps`, `_bp`, `_usd`); never write raw prices into a delivered file.

DELIVER (under `research/signals/REF-1/<you>/`): `study.py` (recomputes everything from the extract;
deterministic, causal), `results.json` (H1 per window at the desk cost and at the stress: events,
mean net per event in yield bp and USD at USD 3k DV01, t, hit rate, median, largest event and the mean
without it, every event's date and net; placebo; month-end split; the family with holm_p; your
exploratory best with its specification, variants searched, development and validation;
n_variants_evaluated), `REPORT.md` ((a) what you did and every deviation; (b) results and kill
verdicts; (c) comparison with Wang and Zhao; (d) family, placebo, month-end overlap with EOM-1;
(e) data problems; (f) how far the signal can be pushed; (g) a plain-language paragraph). Finish with
`make format && make check` passing.
