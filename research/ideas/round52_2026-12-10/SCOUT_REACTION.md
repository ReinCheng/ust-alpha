# Round 52 scout: conditional event-reaction machine

Claude agent (scout), 2026-12-10. Lens: after a scheduled release, follow or fade the market's own
first reaction, with follow/fade, window and instrument chosen walk-forward per release type.
No returns or P&L were computed for this file; only calendar event counts (section 2). Desk-cost
figures are never written; gross is stated only as a multiple of the desk-v1 round trip (RT).

## Bottom line

**Most of this lens is already tested and closed.** At intraday horizons (1 to 120 minutes after the
release) both following and fading the first move have failed on every root and on curves,
in at least 12 cards. At multi-day horizons, per-event follow/fade rules have failed on NFP, CPI,
the BLS days pooled and FOMC. The one adaptive follow/fade selector (FOMC-1 H2) failed when the regime
flipped in 2022. **What has not been tested** is CLOCKWF-1's own machine (all timed clocks,
walk-forward, strict eligibility, placebo) at **session horizons**, with each position signed by
the first reaction. That is card 1. Card 2 swaps the conditioning variable for the ES/ZN joint sign.
The brief's other two suggestions are dropped with reasons (section 3).

## 1. Coverage of the lens so far

| Horizon / question | Card ids | Outcome |
|---|---|---|
| Fade the first minute after 08:30 BLS (30 min) | GK-112 (+ quick test gk112_release_jump_volume) | rejected; wrong sign on every root and type (dev NW t -3.86). The first move extends 1-3 min, then stops |
| Ride the first minute (2-30 min) | GK-112C (4 proposals, 141 variants) | rejected; gross edge was a 2010-2015 feature, gone after 2020 (ZN 2020-23 gross t -0.19) |
| Follow 08:30 reaction when all 4 tenors agree, 08:35-09:55; fade on disagreement | REL-1 (L0 b9) | rejected; H1 t -1.24, S1 t -0.07. Release-day continuation after 08:35 is negative on average |
| Fade the 2s10s first 5 min after 08:30, to 10:01 | EVCRV-1 (+ Amendment 1, desk-v2 step 0) | rejected; gross 2.3x RT, net t 1.30; desk-v2 route closed (t 1.8) |
| Reaction model (about 30 inputs at e+2 min, incl. first-move, cross-asset), 15/30 min | INTRA-2 | rejected in holdout A (IC 0.02, t 0.55); its M0 baseline (first-minute ride) loses |
| Release-minute break of the prior-session low, 60 min | RELBRK-1 | rejected (val floored t 0.65-0.74) |
| Auction futures reaction 12:59-13:02, follow 13:05-14:55 | AUC-3 S1 | rejected (net t -0.58); reversed dealer-share S2 failed desk-v2 step 0 (t 1.8) |
| Chair / Governor speech, follow the first 15 min to 120 min | SPK-1, SPK-2, FEDALIGN-1 | rejected; priced at once (SPK-2 wrong sign, dev t -2.06) |
| FOMC statement to press conference, follow/fade picked by the trailing 8-meeting correlation | FOMC-1 H2 | rejected (dev t 1.16, val -0.74); kept following into the 2022 regime. **The only adaptive follow/fade selector so far** |
| FOMC shock signed by SR3 vs ES (5 sessions); predictable FOMC surprise | FOMCSIGN-1, MPS-1 | rejected; recent negative / validation negative |
| CPI nowcast surprise and the first 15-min reaction, to 15:00 | NOWCPI-1, NOWCPI-2 | rejected (N1 dev t -2.0; N2 only 5 disagreement days) |
| Pre-release drift | PRE-1, PREMAC-1, CLOCKMIN-1 M1/M2 | rejected |
| Unconditional minute windows around all timed clocks (T+1..T+15, T+15..T+60, T+60..T+180) | CLOCKMIN-1 (b47) | rejected (2019-24 Sharpe 0.30; costs ~56% of gross). Clock information is at the session horizon |
| Volume-conditioned follow/fade of 15-min moves | VOLREV-1, gk115 quick test | rejected (gross negative) |
| Release-day move, multi-day follow/fade | ATT-1 (T+1..T+5 by attention), NFPREV-1 (2-sd NFP days, 5 sessions), PFD-1 (FOMC, 20 sessions), FOMCCRV-1 | all rejected. ATT-1: "2022-2024 release moves kept going", low-attention moves partly reversed in dev: signs flip across windows |
| Each tenor converges to its end-of-day beta after a release | EVBETA-1 | rejected (dev gross about 0) |
| Settlement-push and close-push continuation/fade (non-release clocks) | SETREV-1, SETMOM-1, CLOSE16-1, LDNFIX-1 | rejected |
| Unconditional session windows on all clocks | CLOCKWF-1 (held, watch), CLOCKWF-2, CLOCKVOL-1, CLOCKENS-1, CLOCKCASH-1 | CLOCKWF-1 the only held book; every widening/resizing rejected |
| Market states (incl. ZN 5-day return, ES 5-day return) at session horizon | STATEWF-1 | watch (forward only); 2025-26 spent for the state family |

Gap: no test has signed CLOCKWF-1's **session** windows (rest of day after the reaction; mark D to
D+2) by the reaction itself, across all timed clocks, with the machine choosing follow or fade per
clock. The per-clock choice is exactly what FOMC-1 H2 did on one clock with a short trailing window.
An annual expanding-window refit with two-halves sign agreement is the safer version of that design,
but the same 2022 sign-flip risk applies.

## 2. Recommended cards

Event counts are calendar rows from `configs/calendars/` and `configs/events/` (unique dates
per clock; a session without a ZN 15:00 mark is dropped later by the screen, so these are upper
bounds). Windows: dev 2010-06-07..2018, val 2019-2022, recent 2023-2024.

| clock | dev | val | recent |
|---|---|---|---|
| fomc_statement | 69 | 31 | 16 |
| fomc_minutes | 68 | 32 | 16 |
| nfp / cpi / ppi | 102 / 103 / 103 | 48 / 48 / 48 | 24 / 24 / 24 |
| eci_import | 137 | 64 | 32 |
| ism_mfg / ism_svc / cb_conf | 102 / 102 / 103 | 48 / 48 / 48 | 24 / 24 / 24 |
| auc_2y / 3y / 5y / 7y / 10y | 96 / 103 / 105 / 108 / 103 | 46 / 47 / 45 / 53 / 50 | 24 each |
| auc_20y / auc_30y / auc_tips | 0 / 103 / 101 | 33 / 48 / 49 | 24 / 24 / 24 |
| refunding | 34 | 16 | 8 |
| **18 timed clocks, total** | **1,642** | **802** | **408** |

### Card 1 · RXWF-1: reaction-signed clock machine at session horizons

- **Question.** Does the market's own first reaction to a scheduled event tell the direction of the
  rest-of-day and two-session move, per clock, after costs, beyond fake signs?
- **Clocks.** CLOCKWF-1's 18 timed clocks (event dates and release minutes T from
  `clockwf1_frozen.py` calendar code; untimed month-end, quarter-end and 15th excluded).
- **Conditioning variable.** s5 = sign of the ZN front-contract price change from P_pre (CLOCKWF-1's
  W2 end: last close of bars starting T-60..T-2) to the close of the bar starting T+4. It is known at
  T+5:00 New York. s5 = 0: no trade. One variable, one horizon (5 min: GK-112 shows the first move
  is complete within 1-3 minutes; REL-1 and EVCRV-1 used 5 minutes).
- **Windows (2).** R3 = close of the bar starting T+5 (one-minute delay after the decision) to the
  D 15:00 mark (about 6.4 h for 08:30, 4.9 h for 10:00, 1.9 h for 13:00 auctions, 0.9 h for 14:00
  FOMC). R4 = CLOCKWF-1's W4, mark D to mark D+2.
- **Instruments.** CLOCKWF-1's 12 (ZT, ZF, ZN, TN, ZB, UB, 5 DV01-neutral pairs, SR3/ED red pack),
  USD 3k DV01; desk-v1 (tick-v1 for the pack). Cells: 18 x 2 x 12 = 432.
- **Cell P&L.** gross_e x s5_e. Direction d (follow +1 / fade -1) = sign of the training mean;
  net = d x s5 x gross - cost.
- **Machine (CLOCKWF-1, unchanged).** Each January: training is all events that exit before 1 Jan;
  eligible when n >= 30, auto-lag NW t of net >= 2.5, net mean > 0 in both halves. **One added
  eligibility rule:** the cell's conditional training t must exceed the training t of the same
  clock/window/instrument held unconditionally. This stops a persistently one-signed s5 from
  relabelling a CLOCKWF-1 drift. The highest-t eligible cell per clock is held. Equal risk, one
  scale a year, netting, and CLOCKWF-1's OPS-1 footprint rule apply.
- **Walk-forward.** Training from 2010-06; test years 2013-2024; decision on 2019-2024.
- **Placebo (primary).** 200 runs that permute s5 across events within each clock-year. This keeps the
  sign balance, calendar and windows and breaks the link to the reaction. Must beat the 95th percentile.
  Secondary placebo, reported only: CLOCKWF-1's 200 fake calendars, with s5 measured at the fake time.
- **Pass (all).** 2019-2024 Sharpe >= 0.7, daily NW t (lag 10) >= 2.0, >= 4 of 6 years positive,
  above the sign-permutation p95, daily correlation with CLOCKWF-1 < 0.3, equal-risk sum with
  CLOCKWF-1 above CLOCKWF-1 alone on 2019-2024, mean gross per held event >= 3x RT, two independent
  builds agree.
- **Secondaries (reported, never deciding).** S1: R4 signed by the release-day move (P_pre to mark
  D) instead of s5. S2: trade only events with |s5 move| >= the median |move| of the clock's previous
  24 events (this is the brief's reaction-size filter; small reactions carry a noisy sign).
- **Post-pass.** If it passes, one frozen read of 2025-01..2026-11 by Claude, only if Claude rules this
  a new family (`event.reaction_conditional`). The positions differ from CLOCKWF-1's, but the R4
  target is CLOCKWF-1's W4 on the same dates (PROCESS section 4). If Claude rules it the clock
  family, there is no historical read and it goes to the forward ledger only.
- **Closest tested.** FOMC-1 H2 (adaptive follow/fade, one clock), REL-1 (08:35-09:55 follow), ATT-1
  (T+1..T+5), AUC-3 S1 (13:05-14:55 follow), CLOCKWF-1 (same machine, unconditional signs).
- **Expected gross vs RT.** At these horizons the binding gates are t and the placebo, not cost. Any
  cell that clears training t 2.5 over 30+ events at a 1-6 h or 2-session horizon carries gross many
  times RT. CLOCKWF-1's held cells earn 0.73 bp gross per event against a 6.2 bp event sd and are
  "noise-bound, not cost-bound" (capacity report). The R3 windows of 13:00 and 14:00 clocks are
  1-2 h long, so their ratio is thinner. Expected: above 3x RT if anything is held. Below that, the
  held set will be empty or placebo-level.
- **Honest prior.** Low: about 10% to pass L0 and about 5% to survive the 2025-26 read. Against: every
  per-clock test of this idea (REL-1, AUC-3 S1, ATT-1, NFPREV-1, PFD-1) found no stable sign, and ATT-1
  records the sign flipping after 2022. For: none of those used the machine's discipline or session
  windows on all 18 clocks, and the correlation with CLOCKWF-1 should be near zero by construction.
  Expected held cells per year: 0-6.

### Card 2 · JSRX-1: the ES/ZN joint reaction as a news-type label (data clocks only)

- **Question.** Is post-release drift different for discount-rate news (stocks and bonds move the
  same price direction) than for growth news (opposite directions)? Without consensus data, the
  joint sign is our only "surprise type" proxy. The decomposition follows Cieslak and Pang, "Common
  shocks in stocks and bonds" (JFE 2021); the title is from memory and the URL was not checked in
  this scout, so verify before the card cites it.
- **Clocks.** The 7 macro-data clocks: nfp, cpi, ppi, eci_import, ism_mfg, ism_svc, cb_conf (FOMC
  is excluded: FOMCSIGN-1 and MPS-1 already tested it, and the FOMC holdout is spent). Events: dev
  752, val 352, recent 176 (calendar upper bounds). Each class holds roughly half of them.
- **Conditioning variable.** At T+5 as in card 1: s5 (ZN) and e5 = sign of the ES front-contract
  price change over the same span (minute bars on disk, `ohlcv-1m/root=ES`). Class c = s5 x e5
  (+1 discount-rate news, -1 growth news); position sign = s5 within the class.
- **Windows, instruments, machine, walk-forward.** Card 1's R3 and R4, 12 instruments and machine.
  Cells = 7 clocks x 2 classes x 2 windows x 12 = 336. Events outside the cell's class are flat. At most
  one cell per clock. The extra eligibility rule beats both the unconditional cell and card 1's
  unclassed s5 cell.
- **Placebo.** Permute c across events within clock-year (s5 kept), 200 runs; must beat p95.
- **Pass.** Card 1's gates, plus a daily correlation with RXWF-1 < 0.5 when both are built.
- **Closest tested.** FOMCSIGN-1 (SR3 vs ES on FOMC), INTRA-2 (cross-asset reaction inputs, 15/30
  min), XA-1 (ES lead at minutes), STATEWF-1 (ES 5-day state).
- **Expected gross vs RT.** Same as card 1 (session horizons; noise-bound). Halving the events per
  cell makes the n >= 30 rule bind until about 2015 for monthly clocks, so the early test years
  will hold few cells.
- **Honest prior.** Very low, about 5%. INTRA-2's holdout gave its cross-asset reaction inputs no
  lasting IC, and FOMCSIGN-1's hawkish leg lost. Run it in the same build as RXWF-1 (shared code,
  marginal cost small) and decide it on its own gates. If both pass, only one 2025-26 read, declared
  before either is read.

## 3. Dropped ideas

- **Intraday follow/fade machine (T+5 to T+15/30/60/120).** This is closed by GK-112, GK-112C,
  REL-1, EVCRV-1, INTRA-2, RELBRK-1, AUC-3 S1, SPK-1/2 and CLOCKMIN-1 (costs ~56% of gross even
  for the unconditional machine). A conditional sign does not change the cost ratio.
- **Cross-release conditioning (CPI reaction sign -> next NFP W1/W2; NFP -> next FOMC).** 205 / 96 /
  48 NFP-or-CPI days (dev / val / recent), and fewer usable pairs. No forced-flow mechanism. The
  reaction of the last release is mostly inside STATEWF-1's ZN 5-session-return state and FOMC-1's
  ZT-trend refinement. As a state x clock hybrid its 2025-26 window is arguably spent.
- **Reaction-size filter inside CLOCKWF-1's held cells (RXFILT-1).** Only W4 cells of timed clocks
  can use a reaction known before entry (W3 enters at T+1). From the frozen results there are 17
  held W4 cell-years in 2013-18 and 19 in 2019-24, about 200-230 events a period. A top-quartile
  |reaction| skip touches about 50 events a period. That cannot plausibly move book Sharpe by the
  +0.15/+0.10 that CLOCKVOL-1's modification gate requires. It is also close to CLOCKVOL-1
  (vol-scaled sizing), which failed on 2019-24. Kept only as RXWF-1 S2.
- **Multi-day windows (D+5, D+20).** These were tested per event by ATT-1, NFPREV-1, PFD-1, FOMCCRV-1
  and FOMCSIGN-1. Adding them to the menu repeats CLOCKWF-2's lesson that widening adds noise.
- **Volume/attention-conditioned reactions.** Done: ATT-1, VOLREV-1, GK-112 volume, gk115.
- **Surprise from nowcasts or prediction markets.** NOWCPI-1..3 are done. Kalshi (CL-006) has no
  2010-2018 history.
- **FOMC statement vs press conference reversal (GK-029, GM-308).** FOMC-1 H2 covers it, and the
  FOMC holdout is spent.

## 4. Search record

- Read: `AGENTS.md`, `research/signals/PROCESS.md` section 4, `research/signals/CLOCKWF-1/FINAL.md`,
  `research/signals/L0/claude/b42_recon/clockwf1_frozen.py` (clocks, windows, instruments, rulings),
  the held-cell list in `clockwf1_frozen_results.json` (cell keys only), `GK-112/FINAL.md`,
  `INTRA-1/FINAL.md`, `INTRA-2/FINAL.md`, `XA-1/FINAL.md`, `ATT-1/README.md` (head),
  `L0/batch_2026-12-07_evt.md` (AUC-3, REL-1), the b47 (CLOCKMIN/VOL/ENS) and b48 (STATEWF) card and
  result sections, the b30 (NOWCPI) and b14 (passive) excerpts.
- Grepped `research/trials.csv` and `research/signals/L0/batch_*.md` for: drift, momentum, reversal,
  overreact, reaction, fade, continu, release, jump, first-minute, post-event, EVCRV, EVBETA, ANN-1,
  TAIL-1, TAILREV, OISHOCK, PRE-1, FOMC-1, NBTIME, SPK-1/2, INTRA-2, FVG-1, RELBRK, GK-112, ATT-1,
  NFPREV, PFD-1, FOMCCRV, FOMCSIGN, MPS-1, FEDALIGN. Grepped `research/ideas/` (catalog.csv, gap_scan
  2026-12-07 and 2026-12-08, rounds 42, 46, 49, 51) for reaction/continuation/overreaction/drift.
  Checked that the ids RXWF, JSRX and RXFILT are unused.
- Not relevant on inspection: TAIL-1 (option tail, monthly), NBTIME-1 (basis MA), OISHOCK-1 (untestable,
  non-news), FVG-1 (chart pattern), TAILREV-1 (CICC daily shape), PRE-1 (pre-release only).
- Counts: one script over the calendar CSVs (dates only, no prices). Data check: ES 1-minute bars
  are present in the local store (`ohlcv-1m/root=ES`); `docs/DATA.md` line 26 still lists ES as
  missing and looks stale.
