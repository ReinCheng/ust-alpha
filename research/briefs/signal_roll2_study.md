ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signals independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNALS: ROLL-2 (H1) and RREV-1 (H2), judged separately, on one extract. The pre-registration is
attached (`research/signals/ROLL-2/README.md`); read `research/signals/PROCESS.md` too (sections 2b
and 3 bind; the README states its one departure from C1, the settlement fallback of definition 5).
Background: `research/signals/QUEUE_proposal_2026-12-06.md` cards 50-51. H1: in ZN, ZB and UB, at
every quarterly roll, short the listed front-minus-next calendar spread (USD 3k DV01 of the front
leg, the same contracts in the next leg) from the 15:00 mark of FND−10 to the 15:00 mark of FND−2
(business days on the CBOT calendar). H2: over the same hold, take the position −sign(s), with s the
settlement-spread change from FND−16 to FND−11. Implement the pre-registration exactly: the calendar
and roll pairs from `ustalpha.studies.roll2` (`roll_schedule`, `add_business_days`; never infer FND
from volume or bars), the spread price-convention check (definition 3), the mark levels (C1 on the
listed spread, else the settlement spread), entry and exit moves, units with fixed durations, the
`spread-v1` cost by instrument and date, the legged `tick-v1` stress and the desk view, windows by
FND, statistics on the roll-date series, benchmarks (a)-(e), the diagnostics, the six-test secondary
family (Holm within each hypothesis), kill criteria H1 1-6 and H2 1-6.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/ROLL-2/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/ROLL-2/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar, settlement and quality row dated
2023-01-01 or later is physically absent, and so is every roll with FND in 2023 or later; do not try
to obtain them). Read it with `ustalpha.studies.roll2`: `bars_1m(root)` for ZT, ZF, ZN, TN, ZB, UB
(bars starting 14:00-15:14 New York of each roll pair's front, next and listed spread, with `leg`
and `fnd`; a contract appears under two rolls when it is the next of one and the front of the
following one; `ts` is the bar start in UTC, convert with DST), `settlements(root)` (daily settlement
and open interest with publication times), `rolls()` (the schedule: symbols, ids, FND, offsets,
ticks), `instruments()`, `manifest()`, and the helpers `c1_marks`, `points_to_bp`, `spread_v1_bp`,
`tick_v1_legs_bp`, `cbot_holidays`. `desk_cost.toml` in the extract directory holds the desk's cost
per order at USD 3k DV01 for each root only (`ustalpha.eval.desk_cost.load(...)[root]
.order_cost_bp(3.0)`; it refuses any other size). `quality.csv` is in the extract. Run Python with
`.venv/bin/python <file>` (or `uv run --locked python`).

CONVENTIONS:
- Units: bp of yield of the front leg per unit (USD 3k DV01 per leg), and USD = 3,000 × bp. Report the
  spread move in spread ticks as well.
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order (four orders a roll: two per
  leg). Never print or write the cost value per order, results at any other order size, a by-size
  view, a size cap or a max-P&L size.
- Statistics: per contract-roll by root and pooled; inference on the roll-date series (mean of the
  three roots on each FND), ordered by FND, Newey-West lag max(floor(4(T/100)^(2/9)), 2); development
  and validation separately, never pooled. The 2015-2018 half is a gate (kill 2), not a robustness
  check. Report the realised sd of the roll-date series so the power of section 4 can be checked.
- Concentration beside every headline: best and worst roll date, mean without each,
  leave-one-year-out t range; by year; by root; the February and May 2020 rolls.
- Causality self-check: corrupt every price and settlement after each roll's exit and show positions,
  entries, signals and the roll set are unchanged; corrupt every settlement dated FND−10 or later and
  show H2's signals are unchanged; show S2 uses only open interest with `open_interest_at` before the
  15:00 entry. Returns never span two pairs. No roll drops silently (assert in-scope rolls = traded +
  listed, with the reason, by window and root; report the share of marks at each level).
- The repository is public: no raw prices, settlements, open interest or volumes in delivered files;
  roll tables carry dates, root, symbols, mark levels, positions and derived returns in bp only.
- Records: write `research/signals/ROLL-2/<you>/trials.jsonl`, one JSON object per evaluated variant
  and window: `candidate_id` (`ROLL-2/H1/base`, `ROLL-2/S1/peak`, `ROLL-2/S2/oi-dose`, `ROLL-2/S3/tn`,
  `ROLL-2/S4/index-minute`, `RREV-1/H2/base`, `RREV-1/R1/sized`, `RREV-1/R2/signal10`,
  `ROLL-2/B/non-roll`, `RREV-1/B/non-roll`, `RREV-1/B/drift-neutral`, `ROLL-2/B/zt`, `ROLL-2/B/zf`,
  `RREV-1/B/zt`, `RREV-1/B/zf`), `run_id` (`<you>-r1-<yyyymmdd>`), `sample`, `metric`
  (`net_bp_per_roll`, `gross_bp_per_roll`, `nw_t`), `value`, `unit`, `n_obs`, `cost_id` (`spread-v1`),
  `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/ROLL-2/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 and H2 per window: net, gross, cost, stress, desk view, by root, roll-date
statistics, concentration, by year, 2010-2014 and 2015-2018; benchmarks (b)-(e) with the gate
statistics and their NW t; the diagnostics including the per-step decomposition and the open-interest
migration; the six secondary tests with Holm p; kill_criteria with each verdict for H1 and H2;
n_variants_evaluated; the roll table counts), `rolls.csv` (one row per in-scope root and roll: FND,
window, symbols, traded or reason, entry and exit sessions, mark levels, H2 sign, gross, cost and net
in bp for H1 and H2), `trials.jsonl`, `REPORT.md` ((a) what you did and every deviation; (b) results
and your verdict on each kill criterion of each hypothesis; (c) comparison with the OFR blog and Barth
and Kahn (2021) and with Bessembinder et al. (2016); (d) data problems, including the listed spread's
price-convention check and its liquidity; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
