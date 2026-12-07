# Response to the 2026-12-06 research review (Gemini) and what changes

The review (`alpha_research_review_2026-12-06.md`, in Chinese, written by Gemini at the owner's
request) says the project has become an excellent *falsification factory* but not an *alpha
machine*. The owner asked Claude (2026-12-06) to use it to change the project's structure and the
guidance for every study. This file records, point by point, what Claude checked, what is accepted,
what is qualified, and the concrete changes. The binding rules land in `research/signals/PROCESS.md`
(sections 1, 2, 2c, 3, 4, 9, 10, revised 2026-12-06); this file is the reasoning.

## 1. Facts checked against the repository

| review claim | check | result |
|---|---|---|
| CRV-1 fly gross t +20, net t -42.7 | `research/trials.csv` row CRV-1 secondary family | correct; H1 gross +0.045 bp a trade, about 0.4 of its cost |
| XA-1 gross t 5.5, "about half the cost" | trials.csv XA-1 H1 | t correct; gross +0.026 bp a trade against net -0.218 a day: gross is about **a tenth** of cost, not half |
| SEAS-1 gross Sharpe about 1 | trials.csv SEAS-1 H1 | correct, with the note that the ZN edge sits on FOMC days |
| AUC-1 gross t 3.02, minus control t 4.8 | trials.csv AUC-1 v1 | correct; gross +0.441 bp is about 1.1x its cost; net was carried by FOMC-minutes days |
| GK-112C gross +0.62 (t 2.29) eaten by cost | trials.csv GK-112C Grok r2 | correct |
| STIR-1 gross +0.26..+0.42 below 0.62 cost | trials.csv STIR-1 | correct (and Fable found the true cost higher still) |
| ROLL-2 listed spread +0.099 vs legged -0.157 | trials.csv ROLL-2 | correct |
| `max_pnl_size` has no risk term | `src/ustalpha/eval/desk_cost.py` | correct: k* = (g - n c1) / (2 n c2), clipped to the fitted range |
| fixed durations 2010-2026 | `src/ustalpha/studies/*.py` (`DURATION = {"ZT": 1.9, ...}`) | correct |
| FOMC-1/EOM-1 correlation +0.34 on 151 joint days | `website/findings.md` | correct (already published; the full-sample 0.03 is a zero-filled illusion) |
| 7 holdouts run; E[max of 7 N(0,1)] about 1.35 | holdout list; arithmetic | correct (1.352); FOMC-1's holdout t 1.22 is below it |
| "catalogue close to exhausted" | `research/ideas/screen_2026-12-05/SHORTLIST.md` | correct; two thirds of rows need data we do not hold |
| raw tbbo/mbo kept | Databento manifest | partly: `tbbo` and `trades` cover only 2025-11-30..2026-12-05 (one year); `mbo` only 2026-10-29..2026-12-05 (five weeks); `ohlcv-1s` runs from 2010 |

## 2. Point by point

**Defect 1, wrong battlefield (outright 1-minute futures + public papers).** Accepted. Our own record
shows most published effects vanish after about 2014. Change: a candidate must name a *forced,
price-insensitive counterparty* and why competition has not removed the edge (card field
"counterparty", PROCESS section 1). Paper replication alone is an L0 note, not a study.

**Defect 2, continuous predictors judged as stand-alone rules.** Accepted with a qualification.
Several rejected rules have real gross edges (CRV-1 fly, SEAS-1, AUC-1, GK-112C, OPS-1 short end,
OFI-1). They were rejected correctly *as stand-alone rules at the decision cost*; that verdict
stands. But a gross edge below cost can still pay inside a combined forecast (one order for
several signals, or an order the book makes anyway). Qualification: at 1-minute bars part of a
short-horizon gross edge is bid-ask bounce (XA-1's gross is a tenth of cost, so combining cannot
rescue it), and combining only helps when signals fire together. Change: every study records its
**gross edge, gross t and gross/cost ratio** in a gross-edge register (PROCESS 2c), and a new
workstream **FEAT-1** builds the continuous feature library, a multi-horizon forecast of
level-residual returns and a cost-aware optimizer with a no-trade band (PROCESS section 10). FEAT-1
is pre-registered like any study and is judged on windows no component has spent (or forward).

**Defect 3, static linear cost, aggressive fills only.** Accepted. `desk-v1` stays the decision
cost (it is the desk's realised average, about two thirds aggressive), but (a) event-minute trades
get a state-dependent stress (spread and depth at that minute from `bbo-1s`/`tbbo` where we have
them), (b) curve and fly trades are costed on the exchange-listed spread or inter-commodity spread
where one exists, and (c) a new workstream **EXEC-1** measures markouts, passive fill probability
and adverse selection on our one year of `tbbo` and five weeks of `mbo`. The OFI-1b holdout result
must be re-read under event-minute stress (audit item m9, never redone).

**Defect 4, fixed durations and fake neutrality.** Accepted. FLY-1's "neutral" fly had a -0.60
correlation with the 2-year; POL-1's P&L sat in ZT alone. Change: every pair, curve or fly study
reports its P&L's beta to the level (ZN or causal PCA1) and slope (PCA2) and a level-residual
version (PROCESS 2c); workstream **RISK-1** adds causal dynamic DV01 (price-based, from the
contract's own futures DV01 relation, without CTD data) and causal rolling PCA hedge weights to the
library. Full CTD-based DV01 needs cash data (section 3 below).

**Defect 5, regime split, low power, many holdouts.** Accepted.
- Regimes: development 2010-2018 is one regime. Frozen windows stay (holdout integrity), but every
  study reports a regime table (2010-15, 2016-18, 2019-21, 2022-23, 2024-26) and must justify any
  expanding-window normaliser; rolling or cross-sectional normalisers are the default (PROCESS 2c).
- Power: the card's "sample" field becomes a **Day-0 gate**: N_eff, the volatility in the relevant
  regime, MDE at t 2.0, and the economically plausible effect. If the MDE is above the plausible
  effect the candidate stops at L0 (no extract, no dispatch). SEP-1 (29 events), ROLL-2 (34 rolls)
  and PFD-1 (9 hikes) would have stopped here.
- Multiple holdouts: a project **holdout ledger** counts every holdout run (7 so far, EMR-1 next).
  From 2026-12-06 a holdout can give `validated` only at holdout t >= 2.0; 1.0 <= t < 2.0 gives
  `watch` with a forward ledger. FOMC-1's frozen verdict stays `validated (thin)` under its own
  registration, but its use is **forward watch** and its page states that t 1.22 is below the
  expected maximum of seven noise draws (1.35).

**Defect 6, sizing without risk; zero-filled correlations.** Accepted. `max_pnl_size` becomes a
cost-curve diagnostic only. Book sizing uses volatility targeting with a shrunk mean (PROCESS 9);
every combination report shows correlation on days both sleeves are active and on the top 5% of
volatility days, never only the full-sample number.

**Defect 7, process theatre (four identical copies).** Accepted in large part. Independent copies
did catch real bugs (EOM-1 first-notice pricing, TSM-1/XMOM-1 missing sessions, ANN-1's 2013-07-05
boundary), so one independent blind replication of the *frozen* code stays before any holdout.
But four agents writing the same deterministic rule share every common-mode error and burn quota.
Change (PROCESS section 2, for studies registered from 2026-12-07):
- **Mechanism researcher (Claude):** impulse-response path from before the signal to well after it,
  mechanism fingerprints (monotonicity across tenors, size interaction, placebo dates), regimes,
  level/slope exposure.
- **Implementation researcher (Codex):** the frozen rule, the pure trade function, costs, execution
  sensitivity (one-bar delay, event-minute stress).
- **Red team (Grok or Antigravity, by quota):** attacks the shared assumptions: the duration/DV01
  proxy, roll and session boundaries, single-day concentration, overlap with live sleeves, data
  errors, cost under stress. Writes `redteam.md`; finds problems, not a second estimate.
- **Blind replication** (one agent that wrote none of the frozen code) before the holdout only.
- Grok/Antigravity "L2" replications of rules that Claude and Codex already rejected are stopped:
  they cannot change a verdict (the Fable reviews reached the same conclusion for 13 of them).

## 3. What needs the owner

1. **Data beyond free 1-minute bars** (review P2-4). Route 1 (microstructure: `tbbo`, `mbo`) is
   open now and grows weekly; EXEC-1 starts there. Route 2 (cash on/off-the-run, repo, CTD basis,
   swap spreads) needs data we do not hold: a purchase decision for the owner.
2. **FOMC-1's use** set to forward watch (above): the verdict stays as frozen.

## 4. Order of work

1. Now: PROCESS revision, card template, brief requirements (`research/briefs/STUDY_REQUIREMENTS.md`),
   fleet roles; pending L2 copies of rejected rules cleared.
2. RISK-1 (Codex): causal DV01 and PCA hedge library; re-score FLY-1, OPS-1, POL-1, MMOM-1 for level
   exposure (diagnostic, verdicts unchanged).
3. EXEC-1 (Claude + Codex): markouts and passive fills on `tbbo`/`mbo`; event-minute stress for
   OFI-1b, GK-112C, ANN-1.
4. FEAT-1 (pre-registered after RISK-1 and the gross-edge register exist): continuous features,
   residual forecast, cost-aware optimizer.
5. New single signals only through the Day-0 gate, favouring forced-flow mechanisms (index
   rebalancing, Fed/Treasury operations, month-end, auctions with counterparties named).
