# How a signal is researched, judged and published

This file is the project's single source for process, cost, holdout, status and publication rules
(rewritten 2026-12-04 after the architecture review of 2026-12-03; revised 2026-12-06 after the
research review in `research/audit/alpha_research_review_2026-12-06.md`, reasoning in
`alpha_research_review_2026-12-06_response.md`). `AGENTS.md`, `CLAUDE.md`, the
briefs and the website point here instead of restating it. The skills (`ust-alpha-research`,
`quant-alpha-research`, `quant-signal-fleet`) give general method; where they differ from this file
on a project rule, this file wins. A study keeps the rules frozen in its own pre-registration: a
change here never rewrites a finished or running study.

Three questions this file must answer: when a study opens, where is the one rule that decides it?
When a public number is read, which rule, window, unit and cost produced it? Can a combined book be
recomputed from inputs known at the time, trade by trade and day by day?

## 1. Before pre-registration: the candidate card and the study level

Every candidate in `QUEUE.md` carries a card, written before any data is read. The first four
fields are from 2026-12-04; the last four were added 2026-12-06 and are required for every card
written from then on:

| field | content |
|---|---|
| question | the hypothesis that decides, the simplest benchmark, the result that would falsify it, and the decision it would change |
| sample | independent events, months or effective observations; overlap of holds; the smallest net effect the sample can detect (a long history of bars is coverage, not sample) |
| portfolio fit | overlap with existing sleeves in mechanism, direction, holding period, active window and common stress periods |
| level | L0, L1 or L2 below, with the samples and compute it may use |
| counterparty | who pays us and why they cannot stop: the constraint that forces price-insensitive trading (index rebalancing, benchmark clock, margin call, hedging, issuance, regulation, delivery), and why dealers and fast traders have not competed the edge away. "A paper found it" is not an answer |
| expression | the purest instrument for the mechanism: which curve factor it should move, and the target used (outright, listed spread, or a return with level/slope removed, PROCESS 2c) |
| power gate | N_eff (independent events after overlap), the volatility of the target in the regimes that matter, MDE = 2.0 x sd / sqrt(N_eff), and the largest economically plausible effect. **If the MDE exceeds the plausible effect the candidate stops at L0**: no extract, no dispatch |
| regimes and execution | a pre-mortem written before data: how it should behave in 2010-15 (zero rates, QE), 2022-23 (hikes) and 2024-26 (deficits, term premium), and when it would lose; the normaliser (rolling or cross-sectional by default; expanding only with a reason); when it trades, how liquid the book is at that minute, and whether a listed spread exists |

Levels:

- **L0 check.** Literature and data only: does the effect exist in the paper's data, is the data we
  hold enough? No backtest on our windows. Ends in a note in `research/lit/` or the queue.
- **L0 batch screen (owner, 2026-12-06: speed).** Several Day-0 cards are written in one file
  (`research/signals/L0/batch_<date>.md`) and pushed; one extract per batch holds **development
  sessions only** (`scripts/l0_extract.py`, to 2018-12-31), so validation and holdout stay unread.
  Claude and Codex split the cards (one screen per card, no identity copy) and report the impulse
  path, H1 gross and net, t, sub-periods, concentration and the validation MDE. A card passes to L1
  only if H1 net t >= 2.0, the sign holds in 2 of 3 sub-periods, gross >= 3x the desk round trip and
  the validation MDE is at most the development mean; then a full pre-registration follows, in which
  development is already seen, validation can only veto and the holdout decides (t >= 2.0). Every
  screened number goes to `research/signals/L0/trials.jsonl`.
- **L1 replication.** One or two studies (Claude, and Codex if needed) on development and
  validation only. The holdout is declared and removed from the extract but not run. Ends in a
  verdict line with the power stated. Used for under-powered questions (a pass would need an
  effect well above the literature's). An L1 that passes development and validation may be raised
  to L2: the other studies start blind from the same brief, and the holdout is still unspent.
- **L2 confirmation.** The full process in section 2: the role-split studies, review, round 2, a
  blind replication, one holdout run. Kept for questions that pass the power gate.

The level is chosen before pre-registration. Studies already registered keep their roster and
gates (XMOM-1 and CARRY-1 are L2 by registration although their power notes say the test is weak;
their negative results are read in the light of that power).

## 2. The steps (L2; L1 stops after step 5 without a holdout)

1. **Pre-registration** (Claude): `research/signals/<ID>/README.md`, written before any result is
   seen: hypothesis, signal, entry and exit, data snapshot, windows (a key in
   `configs/holdouts.toml`), cost ID (section 3), statistics, power, secondary family, kill
   criteria. Later changes go under "Amendments" with a date and a reason.
2. **Study extract**: `scripts/study_extract_<id>.py` writes `data/studies/<id>/` with the holdout
   physically removed; reader `ustalpha.studies.<id>`. A frozen extract is never rebuilt in place:
   a new version gets a new manifest.
3. **Studies by role** (studies registered from 2026-12-07; earlier studies keep their roster). Each
   works alone in its own git worktree (`~/Desktop/ust-alpha-studies/<id>-<agent>`) from one brief
   (`research/briefs/signal_<id>_study.md`, which includes `research/briefs/STUDY_REQUIREMENTS.md`),
   at the highest effort each tool accepts; workers never see each other's folders.
   - **Mechanism researcher (Claude):** the impulse-response path, mechanism fingerprints
     (monotonicity across tenors, size interaction, placebo dates), regime table, level/slope exposure.
   - **Implementation researcher (Codex):** the registered rule exactly, the pure trade function the
     holdout will call, costs and stress, execution sensitivity.
   - Both compute the registered H1 independently; they must agree trade by trade (the old identity
     check, now between two researchers with different jobs).
   - **Red team (Grok or Antigravity, whichever has quota):** after round 1, attacks the shared
     assumptions: duration/DV01 proxy, roll and session boundaries, single-day and single-year
     concentration, overlap with live sleeves, data errors, cost at the trading minute. Writes
     `redteam.md` with findings and the checks run, not a second estimate of the effect.
   - L1 studies use the two researchers only. Four identical copies of one deterministic rule are no
     longer run: they share every common-mode error.
4. **Intake**: `scripts/intake_worker.py <ID> <agent> <worktree>` stages the worker's folder,
   checks every path, type and secret, and moves it into `research/signals/<ID>/<agent>/` only if
   the whole set passes (section 7).
5. **Review** (Claude): `review_r1.md`: what each study did well and badly (causality, costs,
   overfitting, code, statistics), shared conventions, and what round 2 may change.
6. **Round 2**: each worker improves once, with at most ten variants declared before scoring.
   Rules are chosen on development data only; validation can only veto. Every evaluated candidate
   is logged (section 5). A new direction, contract, parameter range or sample proposed after
   results were seen is a follow-up with its own registration.
7. **Blind replication, then holdout.** Before the holdout one agent that wrote none of the frozen
   code re-implements the frozen rule from the README and amendments alone and must match the
   development trades one by one. Then the holdout (Claude only, once): the plan and script are
   committed first; the run claims the
   window once (`quant-signal-fleet/scripts/holdout_once.py` for new studies); the receipt is
   recorded in `HOLDOUT.md`.
8. **Close**: `FINAL.md` (reasoning, limits, reproduction), `decision.json` (section 6), trials,
   `registry.toml`, notebook, website page and paper.

## 2a. Fast track (owner, 2026-12-04)

The owner asked for speed: while Claude and Codex have quota they keep opening new signals, without
waiting for Grok and Antigravity.

- Every new signal is studied first by Claude and Codex (round 1 at once, in parallel). At
  pre-registration it is added to `research/signals/pending_studies.toml`, which lists the Grok and
  Antigravity studies still owed; they work down that list whenever their quota is free, and Claude
  moves each agent to `done` at intake.
- If Claude and Codex both reject a rule in development, `decision.json` records verdict rejected,
  use none, stage *in review*, with "Grok and Antigravity pending" in the gate note; no round 2.
  FINAL, page and registry follow when Grok and Antigravity have reported. A Grok or Antigravity
  study that passes development reopens it.
- If a rule passes development and validation in either study, round 2 may go ahead with Claude and
  Codex, but the holdout waits until Grok and Antigravity have reported (L2 needs four studies).
- Nothing else changes: pre-registration, extracts, intake, review, trials and holdout rules stand.
- **Superseded 2026-12-06** (research review): Grok and Antigravity no longer owe L2 copies of a rule.
  Copies still listed in `pending_studies.toml` for rules Claude and Codex rejected are cancelled
  (they cannot change a verdict); such studies close on the two round-1 studies plus any red-team
  note. Grok and Antigravity now do red-team reviews and blind replications (section 2, step 3 and 7).
- **Order of registration and dispatch** (added 2026-12-05 after the results audit, finding M7): the
  pre-registration commit is pushed before any study is dispatched, and the dispatch time is logged
  in `runs/<key>_r1.log`. For CRV-1, XA-1, REB-1, VOL-1, SEAS-2, CARRY-1 and ANN-1 the README came
  3-14 minutes before the first results commit and no dispatch time was logged: their order of
  registration and study is not auditable from git (recorded, not changed).

## 2b. Shared conventions for daily-mark studies (from the TSM-1, HLW-1 and ANN-1 reviews)

Every brief for a study on 15:00 marks includes these; a study that departs from them says so.

- **C1 coverage.** The mark is the close of the 14:59 New York bar of the front contract (fallback:
  the last bar 14:00-14:59 of the same session and contract). A session with no mark (holiday
  half-session, vendor gap) is skipped: the next return spans it within one contract and counts as
  one return, and "the session before" means the last session with a mark. A missing mark is never
  a reason to drop a trade or make a signal undefined.
- **Ticks.** Look a contract's tick up by instrument id, symbol and date together (Databento reuses
  ids; CME reuses symbols a decade apart).
- **Rolls.** The old contract has no bars on the day the front switches: positions roll at 15:00 on
  the session before the switch; a return never spans two contracts.

## 2c. What every study must show (from 2026-12-06; `research/briefs/STUDY_REQUIREMENTS.md`)

Round 1 reports these beside the registered statistics. They describe and never change a verdict
unless the pre-registration says so.

1. **Impulse-response path**: the mean cumulative return of the target from well before the signal
   to well after the exit (event time or minutes), with bands, by regime. Drawn on day one, not in
   round 2.
2. **Gross-edge register**: gross mean, gross t and the gross/cost ratio at the decision cost, for H1
   and each secondary, written to `trials.jsonl` with metric `gross_*`, even when net fails. These
   feed FEAT-1 (section 10).
3. **Exposure**: for any pair, curve, fly or basket, the beta of the P&L to the level (ZN, or a
   causal rolling PCA1) and to the slope (PCA2), and the H1 statistics on the level-residual P&L.
   A "neutral" trade whose P&L loads on the level is reported as a directional trade.
4. **Concentration**: share of P&L from the best day and best event, leave-one-year-out, and the
   result without the best 1% of trades.
5. **Regime table**: 2010-15, 2016-18, 2019-21, 2022-23, 2024-26 (the holdout's years only in the
   holdout run).
6. **Execution sensitivity**: entry one bar later; for trades in the first minutes after a release
   or at an auction or fixing, the cost at that minute's spread and depth where `bbo-1s`/`tbbo`
   exist (a stress, beside the decision cost).
7. **Normalisers**: rolling or cross-sectional; an expanding-window z-score needs a written reason.

## 3. Costs: which model decides, and its version

The pre-registration names one **cost ID** for the decision and one for the stress. They never
change for that study.

| cost ID | what it is | used for |
|---|---|---|
| `desk-v1` | the desk's realized all-in cost per order: cost in bp of yield = cost1 + cost2 x order DV01 (in USD 1k), so the USD cost of an order = cost_bp x 1,000 x DV01_k (linear plus quadratic in size; platform, exchange and clearing fees included); `ustalpha.eval.desk_cost`; covers the Treasury futures roots ZT, ZF, ZN, TN, ZB, UB and cash Treasuries in seven tenor buckets (2, 3, 5, 7, 10, 20, 30 years; owner 2026-12-07) | decisions for Treasury futures studies registered from 2026-12-01, at **USD 3k DV01 per order** (baskets: every leg at 3k) |
| `desk-v2` | the owner's lower desk tier (owner, 2026-12-08): a flat cost per order in bp of yield on every contract, about one third of `desk-v1` at the decision size on ZN; the figure is private like `desk-v1` (never committed or published) and is passed to code at run time | reported beside `desk-v1`, never decides until its all-in cost is measured from markouts (`research/audit/desk_v2_sensitivity_2026-12-08.md`, step 0) |
| `tick-v1` | one tick of the contract on the trade date + USD 2.50 per contract per round trip | decisions for studies registered before 2026-12-01 and for contracts outside `desk-v1` (SR1, SR3, ZQ: STIR-1); the stress for `desk-v1` studies |
| `tick-1.5` | 1.5 ticks (tick term only) | the stress for `tick-v1` studies |
| `spread-v1` | one calendar-spread tick of the listed spread on the trade date + USD 2.50 per contract per leg per round trip (added 2026-12-06 for ROLL-2) | decisions for studies that trade exchange-listed calendar spreads, which `desk-v1` does not cover; the stress is `tick-v1` on both outright legs |
| `opt-v1` | Treasury futures options (`OZN`, `OZF`, `OZB`): two ticks of the option per contract per crossing at that date's tick (`OZF` at 1/64 for every year) + USD 1.71 fees per contract per fill; held to expiry: no exit crossing, USD 0.55 per exercised or assigned contract, delivered futures closed at `desk-v1`; delta hedges in futures pay `desk-v1` per order (added 2026-12-07 for VRP-1; evidence `research/lit/option_costs/`; the at-the-money width is an assumption, not measured) | decisions for option studies; a study on it is a research result until the desk confirms the width |
| `opt-v1.5` | `opt-v1` with three ticks per crossing (added 2026-12-07) | the stress for `opt-v1` studies |
| `opt-m1` | `opt-v1` with half a tick (1/128 point for `OZN`, `OZF`, `OZB`) per crossing, the upper end of the effective half-spread measured from Globex outright trades of 2025-12..2026-11 (`research/data_reports/option_spreads.md`; added 2026-12-07) | a measured sensitivity beside `opt-v1`; never the decision cost while the measurement covers one recent year |
| `ics-v1` | a CME listed inter-commodity spread (FYT, NOB, BOB, TUF, TUT, NON) traded as one instrument: per order, half of one listed spread tick (read from the spread's price grid by date) plus USD 1.25 per leg contract, the spread sized so its long-maturity leg carries USD 3k DV01 (added 2026-12-07 for L0 batch 11, card ICS-1) | decision cost for listed-spread rules; the two-leg `desk-v1` cost is always reported beside it |
| `tape-replay` | no trading cost: an execution measurement that replays orders against the public CME tape (cost = fill price minus decision mid; added 2026-12-07 for EXEC-1) | execution studies only; never a signal verdict |

Rules:

- Kill criteria and verdicts are judged at the decision cost and USD 3k DV01 per order.
- Studies decided on `tick-v1` before 2026-12-01 also report a **desk view** (net at `desk-v1`,
  the best development Sharpe at that cost with its validation and holdout, and the P&L-maximising
  order size). The desk view never changes their verdict.
- Event-time trades (08:30 releases, auctions, FOMC) treat `desk-v1` as a floor: top-of-book depth
  falls to about a quarter of normal in the first minutes after a release.
- The `desk-v1` parameters are private: the table lives in `data/private/execution_cost_desk.toml`
  (never committed). Study extracts carry a local copy for the workers' cost function; workers
  never print or write the parameters. New extracts should give workers only the fixed 3k
  per-order cost per root, not the whole table.
- **`desk-v1` is the benchmark for every execution cost** (owner, 2026-12-07 night): cash
  Treasuries and Treasury futures alike, for all studies from now on. The desk's client quotes are
  market-making quotes and are never a research cost. Order sizes stay inside the fitted range and
  at most about USD 10k DV01 per order (UB/WN: its fitted maximum, 9.1k); larger orders are rare in
  practice and are never costed by extrapolation (50k is out of bounds). Cash CUSIPs take the bucket
  nearest their remaining maturity; bills, TIPS and FRNs have no bucket of their own and their
  mapping is a ruling in each pre-registration.
- A change to the desk table is a new cost ID (`desk-v2`), recorded here with its date.
- **Listed spreads first** (2026-12-06): a curve, fly or calendar trade is costed on the exchange-listed
  calendar or inter-commodity spread when one exists for that pair (cost ID `spread-v1`; an `ics-v1`
  for inter-commodity spreads is defined by EXEC-1 before first use); legging each outright is the
  stress, not the decision.
- **`max_pnl_size` is a cost-curve diagnostic**, not a sizing rule: it has no risk term. Sizes for a
  book come from section 9.
- **Risk budget** (owner, 2026-12-04): research may size rules and combinations above USD 3k DV01.
  The 3k per-order gate stays the decision size for verdicts and kill criteria (frozen studies keep
  theirs); a sized result is a *use* question and always states the order size, the book's gross
  DV01 limit, the cost at that size, and whether the size lies inside the fitted range of the
  cost table. Sizes are chosen on development only; validation and holdouts report them.

## 4. Windows and holdout identity

`configs/holdouts.toml` holds every study's dates (`development`, `validation`, `holdout`, any
`seen` or `forward` window) and is what the readers use. A holdout is identified by three things,
not by dates alone:

- **family**: the question it answers (for example `cross_asset.equity_bond_tsmom`);
- **footprint**: the instruments, sessions and clock times it covers;
- **prior exposure**: which earlier runs read prices inside that footprint and window, and whether
  they only read raw prices or chose a rule on the same target.

Each `[section]` states its prior exposure in comments (XMOM-1 is the model: it reuses REB-1's unused
dates, lists which Treasury prices other holdouts read, and records that REB-1 would need a forward
window). Reading prices for another question is allowed and recorded; choosing a rule on the same
target from those prices is not, and makes the window a forward window for that family. A window
spent under one ID is spent for every alias of the same family and footprint.

**The 2023-2024 years opened for research (owner, 2026-12-08).** The shared screens sealed
everything from 2023-01-01. On 2026-12-08 the owner opened 2023-01-01..2024-12-31 for research: it
is the `recent` sample of `ustalpha.screen.windows` (futures lane) and `ustalpha.cashrv.windows`
(cash lane), and the shared seal is now 2025-01-01. Rules:
- New cards may read `recent` (as a further development or validation window, stated in each
  pre-registration). Everything from 2025-01-01 stays sealed.
- A study whose own registered holdout covers 2023-2024 and has **not** been run keeps that
  holdout: no statistic may be computed on its footprint inside it until it is run. Today that is
  OPS-1 (Treasury buyback days from 2024-05-01). Studies that were rejected or closed before their
  holdout ran have nothing left to protect; their declared windows are recorded as opened.
- Reading prices on such days for another question is allowed and recorded, as above.

**Holdout ledger and the bar for `validated`** (2026-12-06). `research/signals/HOLDOUTS.md` lists
every holdout run in order with its t. Seven had been run by 2026-12-06 (AUC-1b, EOM-1, FOMC-1,
SEAS-1b, OFI-1b, SEAS-2c, ONI-1); the expected maximum t of seven pure-noise holdouts is about 1.35.
For studies registered from 2026-12-07 a holdout gives `validated` only at holdout NW t >= 2.0;
1.0 <= t < 2.0 gives `watch` with a forward ledger; frozen studies keep their own gates.

Sample labels used everywhere (pages, papers, trials):

| label | meaning |
|---|---|
| development | design and selection |
| validation | veto only |
| holdout | one run of a frozen rule, never seen before |
| reused holdout | a holdout already spent by a component, read again by a combination (not independent evidence) |
| forward | data after the rule, sizes and combination were frozen (shadow or live paper trading) |

## 5. Trials: candidate and run

`research/trials.csv` stays as the historical index. From XMOM-1 on, each study also writes
structured records (`research/signals/<ID>/trials.jsonl`, one JSON object a line):

- `candidate_id`: the canonical rule, `<ID>/<hypothesis>/<variant>` (for example
  `XMOM-1/H1/base`, `XMOM-1/S3/lookback6`). Exact replications share it.
- `run_id`: one execution, `<agent>-r<round>-<yyyymmdd>` (for example `codex-r1-20261203`).
- `sample` (development | validation | holdout | reused holdout | forward), `metric`, `value`,
  `unit`, `n_obs`, `cost_id`, `code` (commit or file hash), `status` (ok | failed), `note`.

This separates how many times a rule was reproduced, how many distinct candidates were searched,
and how many families were tested; the deflated Sharpe and Holm counts use distinct candidates.

## 6. Status: three fields, kept apart

| field | values |
|---|---|
| **stage** (workflow) | queued · pre-registered · in study · in review · round 2 · holdout · closed |
| **verdict** (statistics) | rejected · watch · validated, with the gate that decided it, the cost ID and the threshold in force |
| **use** (portfolio) | none · research benchmark · combination candidate · forward watch |

`validated` keeps its frozen meaning (FOMC-1 H1 passed the holdout gate t ≥ 1.0 with t = 1.22: thin);
the use field says what the desk may do with it. FOMC-1's use is forward watch: its holdout t is
below the expected maximum of seven noise holdouts (section 4). Nothing reaches live trading from this repository.

Each closed study from XMOM-1 on writes `research/signals/<ID>/decision.json`:

```json
{"id": "XMOM-1", "stage": "closed", "verdict": "rejected", "use": "none",
 "candidate_id": "XMOM-1/H1/base", "gate": "development: mean net <= 0 or NW t < 1.5",
 "cost_id": "desk-v1", "decision_size_dv01_usd": 3000,
 "metrics": [{"sample": "development", "metric": "net_bp_per_month", "value": 0.0,
              "unit": "bp", "n_obs": 0}],
 "evidence": ["research/signals/XMOM-1/review_r1.md"], "date": "2026-12-04"}
```

`scripts/build_site.py` reads `decision.json` when present and the `registry.toml` fields otherwise;
`scripts/check_decisions.py` validates the shape. Studies between pre-registration and close are
listed once in `in_study.toml`; at close they move to `registry.toml`.

## 7. Intake of worker output

Worker output is untrusted data. `scripts/intake_worker.py` copies the worker's folder into a
staging directory, checks every file (allowed paths and types, size, secret scan, no raw vendor
prices, no local paths) and only then moves the whole set into place in one step. If any file
fails, the target folder is left exactly as it was. A manifest with each file's SHA-256 is written
beside the intake; running the same intake twice changes nothing.

## 8. Publication

The repository and the website are public.

- **Public**: methods, code, aggregate statistics, charts, notebooks with outputs, desk-cost
  results at any order size, by-size views, P&L-maximising sizes and capacity (owner, 2026-12-03:
  the desk's cost is street-standard). Verdicts are still judged at USD 3k DV01 per order.
- **Private**: the desk cost table and its parameters, raw vendor prices and option values (VOL-1
  `*_iv_ann` and variance), `data/`, `runs/`, keys, local paths. Nothing private goes to the Gemini
  app or any external service.
- **Figures** reach the site only when listed in `research/signals/<ID>/publish.toml` (or, for
  studies closed before 2026-12-04, in `scripts/build_site.py`'s legacy list). Worker PNGs,
  `results.json` files and notebooks do not publish by sitting in a folder.
- **Combined-book numbers** are always labelled with their kind: *sum of single sleeves* (each
  sleeve's own result added up), *historical combination baseline* (a combination rule run on
  development and validation, with reused holdouts marked), or *forward* (after the combination
  was frozen). Only forward numbers count as independent evidence for a combination.
- `make site` (strict) passes before every push; every English page has a Chinese counterpart.

## 9. Combinations (COMBO-1 and after)

A combination is judged from a trade-level replay, not from added P&L: every sleeve writes a trade
log (rule ID, decision and fill time, dated contract, side, size, fill price, USD DV01, cost);
sizes come from the schedule known before entry; risk statistics use daily marks (exit-date booking
stays as the reconciliation layer); the gross-DV01 limit is checked after every position change.
The combination rule, sleeve versions, limits, priorities, netting, costs and stop conditions are
frozen before a forward window starts. A book above USD 3k gross DV01 (section 3, risk budget) is
replayed under the same rules at each declared limit before any of them is frozen.

From 2026-12-06: sleeve sizes come from volatility targeting (each sleeve's causal trailing
volatility) times a shrunk mean (the development mean pulled toward zero by its standard error),
never from `max_pnl_size`; and every combination report shows the correlation of sleeves on days
both are active and on the top 5% of volatility days, beside the full-sample number (a full-sample
correlation diluted by empty days is not evidence of diversification: FOMC-1 and EOM-1 are 0.03 in
full but +0.34 on their 151 joint days).

## 10. Workstreams beyond single rules (2026-12-06)

Single rules at the decision cost remain the unit of evidence, but three workstreams now run beside
them, each pre-registered like a study:

- **RISK-1, curve risk library** (Codex): causal dynamic futures DV01 and causal rolling PCA hedge
  weights in `src/ustalpha/`, with `assert_causal` tests; then a diagnostic re-score of past pair and
  fly sleeves (FLY-1, OPS-1, POL-1, MMOM-1) for level exposure. Verdicts are unchanged.
- **EXEC-1, execution** (Claude + Codex, `execution-research` skill): markouts at 1 s to 1 h,
  passive fill probability and adverse selection by contract, time of day and event minute, on
  `tbbo` (2025-11-30 on) and `mbo` (2026-10-29 on); the `ics-v1` spread cost; the event-minute
  stress for OFI-1b, GK-112C and ANN-1.
- **FEAT-1, combined forecast** (after RISK-1 and the gross-edge register): continuous features from
  studied mechanisms on one time grid, a multi-horizon forecast of level-residual returns with
  strong shrinkage, and a cost-aware optimizer with a no-trade band so several weak signals share
  one order. Judged only on windows none of its components spent, or forward.
