# Research order

> **Status update (2026-12-07).** The tables, target, and candidate cards below are historical
> records as of 2026-12-03/04 (with the 2026-12-06 Day-0 note) and are kept intact for provenance.
> Current position as of 2026-12-07:
>
> - **Target:** USD 5k a day at annual Sharpe 2–3 ([BOOK_2026-12-07.md](../BOOK_2026-12-07.md), replacing the USD 3k/day target stated below).
> - **Registry and studies:** 29 working papers (33 rows in [registry.toml](registry.toml)): two validated thinly (`FOMC-1`, `OPS-1`, both `forward watch`), three on watch (`EOM-1`, plus `OFI-1` and `AUC-2` closed with `use: none`), and 28 rejected. In [in_study.toml](in_study.toml), 16 round-1-rejected studies are closed, `EQS-1` stays in study (`watch`), and `COMBO-1` is frozen for 2027.
> - **Corrections to historical entries below:** `GK-112C` was corrected to `rejected` (2026-12-06); `AUC-1` was corrected to `rejected` (2026-12-05); `OFI-1` was closed with `use: none` (2026-12-06); `REF-1` was **not** the month-end effect in disguise (corrected 2026-12-06: +2.81 bp above other month-end days in development, t 3.22, gone after 2018); all nine studies in rows 10–19 (`STIR-1`, `ATT-1`, `REB-1`, `VOL-1`, `CARRY-1`, `TSM-1`, `HLW-1`, `XMOM-1`, `ANN-1`) are closed and rejected; and the 2026-12-05 `ANN-1` round-1 pass at t 1.54 noted in card 19 below was withdrawn on 2026-12-06 ([ANN-1/FINAL.md](ANN-1/FINAL.md)).
> - **Holdouts and active book:** eleven decision holdout runs through 2026-12-07 are logged in [HOLDOUTS.md](HOLDOUTS.md) (including `SEAS-1b`, `OFI-1b`, `SEAS-2c`, `ONI-1`, `OPS-1` H1/R1, `EMR-1`, `INTRA-2`, and `INTRA-1` A and B; next scheduled: none). Ledger v1.1 ([ledger.md](../book/ledger.md)) admits only `EOM-1`, governed forward by [FORWARD_BOOK-1.md](../book/FORWARD_BOOK-1.md).

> **Queued for Codex (from 2026-12-14):** the forward-ledger runner for BOOK-2, COMBO-1, the EXEC-2
> desk-v2 views and OFI-1F ([brief](../briefs/forward_ledgers_codex.md)). Bigger-edge memo and data
> request: [bigger_edge_2026-12-09.md](../ideas/bigger_edge_2026-12-09.md).

Agreed with the owner on 2026-11-30. The roadmap (`docs/ROADMAP.md`, step 5) fixed only the first
study; after each study the next one is chosen by the rules below, and this file records the order and
the reason for each place. Statuses live in `registry.toml`.

## How the next signal is chosen

1. **Data with a long history.** The test must run on data we hold since 2010 (1-minute bars,
   settlements, STIR futures, options), so that development, validation and a one-time holdout can be
   kept apart. Ideas that need trade-by-trade order flow or depth wait until enough months that no one
   has looked at have accumulated (the free trade window is 12 months, depth 1 month).
2. **Effect at least three times the round-trip cost.** GK-112 and AUC-1 were real intraday effects
   that one tick of cost removed.
3. **Strong public evidence** (peer-reviewed or central-bank research) and a clear mechanism.
4. **An unused holdout for that family of events.** Used: Treasury auctions (AUC-1), month ends
   (EOM-1), FOMC meetings (FOMC-1). Still clean: 08:30 releases 2024-01..2025-07 (GK-112 never
   ran its holdout).
5. **Rotate the books**: intraday (A, B), one to ten days (C, D), weeks (E), STIR.

**Since 2026-12-06 (research review, `research/audit/alpha_research_review_2026-12-06_response.md`)**
a candidate must also pass the Day-0 gate before any extract: a named forced counterparty and why
the edge survives competition; the purest expression (listed spread or level-residual target where
the mechanism is relative); the power gate (MDE at t 2.0 below the plausible effect, or it stops at
L0); and a written regime pre-mortem (PROCESS.md section 1). Order of work now: RISK-1 (curve risk
library), EXEC-1 (execution on `tbbo`/`mbo`), then FEAT-1 (combined forecast of the gross-edge
register); new single rules favour forced-flow mechanisms (index and benchmark clocks, Fed and
Treasury operations, month and quarter ends, delivery).

## Done

| # | Signal | Book | Why it came here | Status |
|---|---|---|---|---|
| 1 | [GK-112](https://reincheng.github.io/ust-alpha/signals/gk-112/) fade the first minute after 08:30 releases | A | Roadmap step 5: the only round-3 quick-test survivor testable on 1-minute bars since 2010; release times fixed in advance; hundreds of events | rejected (GK-112C, ride it: watch) |
| 2 | [AUC-1](https://reincheng.github.io/ust-alpha/signals/auc-1/) Treasury auction price pressure | A/B | Roadmap's next two (GK-115, CX-056) need order flow that exists only for the last 12 months, mostly already seen, so no clean holdout; CX-056 was below cost. Auctions: Fed research, minute-exact times, 1,000+ auctions since 2010 | watch (AUC-1b rejected on the holdout) |
| 3 | [EOM-1](https://reincheng.github.io/ust-alpha/signals/eom-1/) month-end duration bid | C | Lesson from 1-2: move to holds of days where the effect is many times the cost; shortlist #2 | watch (first positive holdout) |
| 4 | [FOMC-1](https://reincheng.github.io/ust-alpha/signals/fomc-1/) FOMC-window drift (H1) and statement vs press conference (H2) | C + A | FOMC holdout untouched; moves of several bp against a 1.4 cost; shortlist #1 | H1 validated (holdout +21.2, t 1.22, thin); H2 rejected |
| 5 | [ZQ-1](https://reincheng.github.io/ust-alpha/signals/zq-1/) risk premium in Fed funds futures | E, STIR | Rotate to the STIR book; a published premium (Piazzesi and Swanson 2008) with settlement data since 2010 | rejected (holdout clean) |
| 6 | [SEAS-1](https://reincheng.github.io/ust-alpha/signals/seas-1/) intraday momentum into the 15:00 settlement | A/B | First of the five re-planned signals: daily trades, 16 years of history, a published effect, an unused holdout | rejected (SEAS-1b lost in the holdout, −0.037 bp a day, t −1.76) |
| 7 | [OFI-1](https://reincheng.github.io/ust-alpha/signals/ofi-1/) order-book imbalance and trade flow | A | The highest-frequency candidate and the desk's own execution signal | watch (OFI-1b fade of extreme strip-wide flow: holdout +0.031 bp a day, t 0.84; H1 rejected) |
| 8 | [CRV-1](https://reincheng.github.io/ust-alpha/signals/crv-1/) intraday curve and butterfly reversion | A/B | Spreads revert within minutes to hours; uncorrelated with outright duration | rejected (gross +0.045 bp a trade, about half the legs' cost) |
| 9 | [XA-1](https://reincheng.github.io/ust-alpha/signals/xa-1/) equity and macro futures leading Treasury futures | A | Many trades a day, 16 years of history | rejected (gross edge about half the round trip) |
| + | [REF-1](https://reincheng.github.io/ust-alpha/signals/ref-1/) pre-refunding gain in the long bond | C | A published effect around the quarterly refunding announcement | rejected (lost in 2019-2022; without month-end days nothing is left) |
| + | [SEAS-2](https://reincheng.github.io/ust-alpha/signals/seas-2/) time-of-day drift across the 23-hour session | B/C | Follow-up to SEAS-1 over the whole session | rejected (SEAS-2c lost in the holdout, −0.050 bp a day, t −1.08) |

## Next, in order (re-planned 2026-12-01)

**The owner's target:** a signal or a combination with an annual Sharpe of 2-3 that earns about
USD 3k a day on USD 3k of DV01 (about 1 bp of yield a day), consistently. The desk-cost review
(`DESK-1/SUMMARY.md`) showed that trades firing once a month or once a meeting cannot get there
(EOM-1 and FOMC-1 together: about USD 0.5k a day at USD 3k DV01, Sharpe 0.5-1.3). The target needs
many independent trades a day with small edges that the desk's low execution cost leaves intact,
combined across uncorrelated signals. Every study now pushes its signal to its limit (all
contracts, directions, horizons, filters and sizes, every variant counted) and reports the desk view;
development, validation and one holdout run keep the search honest.

Status on 2026-12-03 (late): 7-9 are done (table above); 10-15 are in study (pre-registered, Claude and
Codex studies in, Grok and Antigravity queued for their quota resets); the home page lists where each
stands. 16-19 come next, in this order.

| # | Signal | Category › subcategory | Why here |
|---|---|---|---|
| 10 | **STIR-1**: the SOFR-EFFR funding basis in SR1-ZQ futures (redefined 2026-12-03) | Rates and funding › STIR basis | Uncorrelated with duration and calendar signals; no published backtest; settlements in hand since 2018 |
| 11 | **ATT-1**: attention-conditioned reaction after 08:30 releases (fade after high pre-release attention, drift after low) | Macro events › Releases | Kroner (FEDS 2025-022); the 08:30 holdout 2024-01..2025-07 is still unused (GK-112 never ran it); attention proxies from futures volume and volatility we hold since 2010 |
| 12 | **REB-1**: pension and 60/40 rebalancing flows (mid-month threshold and month-end), ES against ZN | Calendar and flows › Rebalancing | Harvey, Mazzoleni and Melone (NBER w33554): next-day t −3.5 to −3.7; the mid-month part is not the EOM-1 month-end bid; ES and ZN 1-minute bars since 2010 |
| 13 | **VOL-1**: weekly Treasury variance premium and option-implied skew | Volatility › Options | Uncorrelated with direction and calendar; waits for complete weekly-option data |
| 14 | **COMBO-1**: a book combining the survivors | Portfolio | Uncorrelated small edges are how a Sharpe of 2-3 is reached |
| 15 | **CARRY-1**: 2s10s futures curve carry, weekly, always in (Fed GSW curve + EFFR) | Curve and relative value › Carry | First weekly, calendar-free sleeve; Koijen et al. (JFE 2018); scout proposal 2026-12-03 ranked it first |
| 16 | **TSM-1**: front-end time-series momentum (ZT/ZF, weekly) | Momentum › Policy-path trend | Scout proposal `QUEUE_proposal_2026-12-03.md` |
| 17 | **HLW-1** (= GK-401): fade the long end's overreaction to 2-year impulses (ZT-ZN curve) | Curve and relative value › Short-rate pass-through | Hanson, Lucca and Wright (2021); literature note in `research/lit/` |
| 18 | **XMOM-1**: equity-to-bond cross-asset momentum (ZN, weekly) | Cross-asset › Equity-to-bond | Pitkäjärvi, Suominen and Vaittinen (JFE 2020), checked against the full text (`research/lit/xmom1_psv_2020.md`) |
| 19 | **ANN-1**: the macro-announcement premium on release days | Macro events › Announcement premium | Scout proposal |
| later | 08:30 second design, AUC-1 5-year pre-leg (paper trading), repo, basis, cash relative value | | Lower frequency or missing data |

## Candidate cards (`PROCESS.md` section 1; written 2026-12-04, before any data was read)

Power is the smallest mean net effect that reaches t = 1.5 in development (8.5 years,
2010-06..2018-12) at the noise stated; "literature" is what the cited paper implies for our trade.

**16 TSM-1, front-end time-series momentum (ZT/ZF, weekly).**
- Question: does the sign of ZT's last 21-session excess return predict the next weeks (Sihvonen,
  RF 2024)? Benchmark: always long ZT. Falsified if development net ≤ 0 or t < 1.5. Decision it
  changes: a first trend sleeve that is short in hiking years.
- Sample: about 440 weekly decisions, holds of 4-8 weeks, so about 75 independent sign spells;
  minimum detectable annual Sharpe about 0.5. Literature: 0.3-0.8 (highest at short maturities),
  contested by Huang et al. (JFE 2020).
- Portfolio fit: directional but sign-changing; partly linked to FOMC drift, so its correlation
  with FOMC-1 H1 is measured first; no overlap with EOM-1 or OFI-1b.
- Level: **L1** (Claude and Codex, development and validation; holdout 2023-01..2026-11 declared,
  not run). Raise to L2 only if development t ≥ 1.5.

**17 HLW-1 (= GK-401), fade the long end's overreaction to 2-year impulses (ZT-ZN curve).**
- Question: after a 2-session ZT move beyond its trailing 90th percentile, does the DV01-neutral
  ZT-ZN curve give back part of the long end's move over 20 sessions (Hanson, Lucca and Wright, QJE
  2021)? Benchmark: the same curve position on random dates. Falsified if development net ≤ 0 or
  t < 1.5. Decision: a first calendar-free curve sleeve.
- Sample: about 25 impulses a year, about 13 non-overlapping 20-session holds a year, about 110 in
  development; curve noise about 8 bp per hold, so the minimum detectable edge is about 1.2 bp.
  Literature (own arithmetic): 1-2 bp. Borderline, but the best-powered of the four.
- Portfolio fit: DV01-neutral, outside FOMC windows; may line up with CARRY-1's flattener (measure
  it); opposite of momentum in curve space.
- Level: **L2** (four studies; holdout 2023-01..2026-11 by impulse date, about 100 impulses).

**18 XMOM-1, equity-to-bond cross-asset momentum (ZF, monthly).** Registered 2026-12-03 as L2.
- Sample: about 90 development months, flat in about half; minimum detectable annual Sharpe about
  0.55 against the paper's pooled bond-leg 0.29. Under-powered by its own pre-registration: a
  negative result says the US effect after 2010 is not much larger than the paper's average, no more.
- Portfolio fit: monthly, calendar-free; expected uncorrelated with FOMC-1, EOM-1, OFI-1b.

**19 ANN-1, the announcement-day premium (ZN, NFP/CPI/PPI days).**
- Question: does holding ZN from the 15:00 settlement before a release to the 15:00 settlement on
  release day earn a premium after 2010 (Savor and Wilson, JFQA 2013)? Benchmark: the same hold on
  non-release days. Decision: whether event days deserve a long-duration sleeve.
- Sample: about 200 development trades after FOMC and month-end exclusions; daily noise about 6 bp
  of yield, so the minimum detectable mean is about 0.64 bp against a literature 0.4 bp. The
  holdout (about 50 events) has expected t about 0.3 even if the effect is real.
- Portfolio fit: duration-long on about 15% of days; same days as GK-112 and ATT-1 but a
  close-to-close mean, not the reaction.
- Level: **L1** (Claude only, development and validation); the 08:30 holdout 2024-01..2025-07 stays
  unspent for a better-powered 08:30 question.

The order can change when a study teaches something new; every change is dated here.

- 2026-12-01: SEAS-1 moved first (its data and holdout were ready; XA-1 waits for the cross-asset
  symbol mapping); OFI-1 second, because SEAS-1 showed the money sits in the last minutes before
  the settlement, where order flow is the natural next question.
- 2026-12-03: STIR-1 redefined from "SOFR futures leading the 2-year" (Deep Research #10: no evidence,
  edges far below the cost) to the SR1-ZQ funding basis (Deep Research #13), pre-registered in
  `research/signals/STIR-1/README.md`.
- 2026-12-03: next three fixed after STIR-1 round 1 (owner: study each signal one by one, fully):
  STIR-1 is finished first (round 2; Grok and Antigravity round 1 when their quotas return; FINAL;
  WP12), then ATT-1, REB-1, VOL-1, COMBO-1. ROLL-1 was dropped as a stand-alone study (Deep Research
  #8: no roll drift; its month-end part folds into EOM-2, its spread relative value into the basis
  book).
- 2026-12-03 (later): STIR-1 rounds 1-2 by Claude and Codex: rejected (gross edges +0.26 to +0.42 bp a
  trade below the 0.62 bp two-leg cost; one exchange spread order at 0.37 bp does not rescue it); Grok
  and Antigravity round 1 queued for their quota resets. REB-1 (pre-registered, extract, round 1 by
  Claude and Codex): rejected; the rebalancing effect is in equities, the ZN leg is +0.7 price bp per
  one-s.d. signal (t 0.9). ATT-1 (pre-registered after Deep Research #14, round 1 by Claude and
  Codex): rejected; neither fade-after-high-attention nor drift-after-low-attention holds, and
  2022-2024 release moves kept going. SEAS-2c (long UB 18:00-00:00, found by the reconciled trial
  ledger, SEAS-2 Amendment 2) goes to its one holdout run. Next after these: VOL-1 (Codex is building
  the ZN option implied-volatility panel), then COMBO-1.
- 2026-12-03: while Grok and Antigravity were out of quota, Claude helper agents joined: a stand-in
  third VOL-1 study (claude-b), a scout for signals 15-19 (`QUEUE_proposal_2026-12-03.md`), literature
  notes (CARRY-1, HLW-1, XMOM-1). CARRY-1 pre-registered (07ef327) and its round 1 started (Codex,
  Claude; Grok and Antigravity after their VOL-1).
- 2026-12-03 (late): Done table brought up to date (OFI-1, CRV-1, XA-1, REF-1, SEAS-2); 10-15 marked in
  study; 16-19 (TSM-1, HLW-1, XMOM-1, ANN-1) added from the scout proposal; GK-401 is HLW-1.
- 2026-12-04: candidate cards and study levels added (`PROCESS.md` section 1, after the
  architecture review): TSM-1 and ANN-1 run as L1, HLW-1 as L2; XMOM-1 keeps its L2 registration.
- 2026-12-04 (owner: speed): fast track (`PROCESS.md` section 2a). Claude and Codex open new signals
  without waiting; Grok and Antigravity work down `pending_studies.toml`. TSM-1 (L1) and HLW-1 (L2,
  H1 = the paper's monthly 6-month sign rule; the impulse rule is secondary 6) pre-registered and
  started; ANN-1 next.
- 2026-12-04 (later): TSM-1, HLW-1, ANN-1 round 1 by Claude and Codex: all rejected (ANN-1 at t 1.30,
  after reconciling a holiday-session difference; corrected 2026-12-05, results audit M3: under the
  pre-registered drop rule, README Amendment 1, ANN-1 passes round 1 at t 1.54 and goes to L2). Shared mark conventions moved to `PROCESS.md`
  section 2b. A scout proposed candidates 20-24 (`QUEUE_proposal_2026-12-04.md`): FLY-1 (L2,
  curvature value and carry), INTL-1, TAIL-1, INV-1, CYCLE-1 (L1). FLY-1 pre-registered and started;
  INV-1 next (data held), then INTL-1 and CYCLE-1 (small free downloads), TAIL-1 (ES option panel).
- 2026-12-04 (evening): a second scout proposed candidates 25-29 (`QUEUE_proposal_2026-12-04b.md`):
  EVP-1 (event-day variance premium in ZN weekly options; needs the desk's answer on ZN options and
  their cost), POL-1, COI-1, VVR-1, SUP-1. TAIL-1 pre-registered (Codex building the ES option
  panel); COI-1 and VVR-1 pre-registered (Codex building both extracts; CFTC open-interest history
  fetched); POL-1 pre-registered (published abstract confirms the sign: short-maturity premia fall
  and long-maturity premia rise with policy uncertainty) and its round 1 started. SUP-1 next.
- 2026-12-04 (night): POL-1 round 1 rejected by Claude and Codex. SUP-1 pre-registered (MSPD and
  SOMA fetched, supply table built and reconciled to the NY Fed's SOMA totals) and COI-1, VVR-1, SUP-1
  round 1 started. TAIL-1 Amendment 1: the archive holds no European ES options and the American
  serials end in 2016, so the window is 8-100 days with a single-expiry rule (panel being rebuilt).
  A third scout proposed candidates 30-34 (`QUEUE_proposal_2026-12-05.md`): PRE-1 (drift before
  10:00 releases), OPX-1 (option-expiry pinning), OPS-1 (Fed purchase operations), ONI-1 (overnight
  reversal of afternoon flow imbalance), GAM-1 (option gamma). ONI-1 pre-registered and started (held
  data); PRE-1 next (needs a 10:00 release calendar), then OPX-1 with GAM-1 (one option open-interest
  panel), then OPS-1.
- 2026-12-06 (owner: speed up new signals): the L0 batch screen (`PROCESS.md` section 1) replaces
  one-at-a-time pre-registration for new ideas. Batch 1 (`research/signals/L0/batch_2026-12-06.md`):
  CTA-1, CVX-1, RPV-1 (Codex), THR-1, WKD-1 (Claude) on a development-only extract; BLK-1, QEND-1 and
  QER-1 stopped at Day-0. Batch 2 is drawn from Gemini Deep Research #26 (forced flows on known
  clocks) and the 2026-12-05 idea screen.
- 2026-12-07 (owner): **the desk cannot trade options on futures.** VRP-1 (one-month Treasury option
  strangles) and EVP-1 (event-day weekly straddles) were closed before freezing (no holdout declared,
  no option P&L computed); EVP-1's queue card is retired. Option data stay useful only as inputs to
  futures signals (implied volatility, skew, event-implied moves, the FOMC uncertainty cycle). Kept
  from the option work: the option spread measurement (`research/data_reports/option_spreads.md`),
  the cost IDs `opt-v1`/`opt-v1.5`/`opt-m1`, and the literature notes (`research/lit/option_costs/`,
  `event_variance/`, `stir_options/`, DR#35-#37). The owner then confirmed (2026-12-07) that SOFR
  futures (SR3, SR1, e.g. SFRZ6) are tradable and SOFR options are not: VRP-2 (SOFR option short
  volatility) is dropped, `AGENTS.md` no longer lists SOFR options as tradable, and the STIR option
  chain build stays on hold unless a futures signal needs option-implied inputs.
- 2026-12-07: Antigravity's review of the Treasury option chain fixes
  ([OPTION_CHAIN_FIXES_REVIEW.md](../data_reports/review_agy/OPTION_CHAIN_FIXES_REVIEW.md)): the built
  chain is sound (F1-F3 resolved). Backlog, one chain-maintenance task before any option-implied
  futures feature uses it: N5 (`contract_key` repeats every ten years; joins need the expiry year)
  and coverage cleanup N1-N3. VRP-1 items N4, N6, N7 are moot.
