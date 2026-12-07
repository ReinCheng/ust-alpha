# Gemini Deep Research #27: CME Treasury futures calendar spreads (2010-2026)

Asked at the owner's request (2026-12-06: "TY, UXY, FV, US, WN calendar spreads; many traders trade
them; analyse in detail"). Read 2026-12-06 in the Gemini app (Neon High, Deep Research), report
"Systematic Analysis of CME US Treasury Futures Calendar Spreads (2010-2026)". Summary by Claude.
Every number is the report's claim and is **unverified**; several cited 2026 documents could not be
checked. No project data or cost figures were sent to Gemini.

## What a calendar spread is, economically

Front minus next quarterly contract. The report splits it into four parts:
1. **Forward repo (carry)**: a synthetic 3-month term repo rate between the two delivery dates;
   about 3.5-3.8 ticks (1/128) per 10 bp of forward repo at 2024-26 yield levels.
2. **Duration and curve mismatch**: when the two contracts have different cheapest-to-deliver bonds
   the spread carries a DV01 tail (CME's roll exhibit: +5.3% ZF, +0.4% ZN, -0.15% ZB, +3.0% UB),
   so a parallel 10 bp move shifts it by about 3 ticks. The same-CTD yield beta flips sign between
   the zero-rate regime and the 2023-26 high-rate regime: a model fitted on 2010-21 mis-hedges now.
3. **Delivery option difference**: below 1 tick in low-rate regimes, large in ZB near 6% yields
   (switch option).
4. **Balance-sheet clearing**: asset managers hold large net long futures (about USD 1.2-1.4 trillion)
   that they must roll; leveraged basis funds hold the matching shorts. The spread is the price at
   which dealers and basis funds absorb the asset managers' roll.

## Microstructure

- Most open interest rolls in the 10 business days before First Notice Day; the benchmark roll
  period is the 9 days ending on First Delivery Day. Large spread prints come about 5 business days
  before FND; top-of-book size peaks 2-4 days before.
- Listed calendar spreads trade at 1/4 of 1/32 on ZN, TN, ZB, UB (1/8 on ZF and now ZN after the
  2026 tick changes); legging the outrights costs much more.
- Matching moved from pro-rata to FIFO-leveling on 2021-11-08, which hurt queue-based market making.
- Depth vanishes about 15 minutes before scheduled releases. The second month settles on the
  30-second spread VWAP at 13:59:30-14:00:00 CT.

## What spread traders do (report's table of seven archetypes)

| Archetype | Edge | Evidence | Post-2019 |
|---|---|---|---|
| Market making in the spread | earn the tick, pro-rata queue | microstructure studies | weakened by FIFO and tick cuts |
| Roll-period liquidity provision | warehouse asset-manager roll imbalances T-10 to T-1 | Bessembinder et al. (JFE 2016); Mixon and Tuzun (FEDS 2018-065): 0.26-0.58 bp yield pressure per USD 1M DV01 of inventory | conditional; bigger rolls since 2021 |
| Relative value vs carry/CTD fair value | buy cheap roll vs implied repo | Fleckenstein and Longstaff (RFS 2020) | basis trade larger |
| Residual mean reversion | fade spread moves not explained by outright and curve beta | Dallas Fed (2025); Siriwardane et al. (JF 2025); no published standalone backtest | needs regime gates |
| Spread momentum | ride multi-day drifts in repo or curve | none published | out-of-sample hypothesis only |
| Cross-tenor roll box | long one tenor's roll, short a neighbour's, to hedge GC repo | OFR OABNOC 2025 | stronger after 2019 |
| Front-running asset-manager rolls | short the spread ahead of forced rolls | counter-evidence: Bessembinder et al. find liquidity supply, not predation | conditional |

Known failure modes: CTD switches near 6% (ZB, UB), repo specialness and squeezes, 2020-style basis
unwinds and margin shocks, tick-size and fee drag (thin per-trade edges of 0.75-2 ticks die under
non-member fees), and regime changes in carry sign (2022-24 inversion).

## The report's eight "testable" rules (condensed)

1. **Pre-FND roll lag and post-FID rebound** (ZF, ZN, TN, ZB, UB): short the spread T-5 08:30 to FID
   14:30 when asset managers lag; long from FID to FND. 6-10 events a year per root.
2. **Outright-beta residual mean reversion, all quarter**: fade |z| > 2 of the 1-3 day spread residual
   after the outright and curve beta; regime gates on yield level and GCF-TGCR. Plausible size
   0.25-0.5 bp of yield.
3. **CTD-carry model drift**: trade the demeaned gap to a reconstructed carry fair value (needs
   deliverable baskets, repo; we cannot build this yet).
4. **GC-repo-neutral cross-tenor roll box** (ZN-TN, ZF-ZN, ZB-UB): 20-35 events a year; eight legs.
5. **Post-CPI/NFP/FOMC spread liquidity fade**: fade spread overshoots against the beta-implied move
   after macro releases (32 events a year).
6. **Quarter-end turn fade and repo kill-switch** (1-3 events a year).
7. **Index-roll execution window**: on roll days, if the spread's beta-adjusted move 08:20-14:00 is at
   least 2 ticks, ride it 14:05-14:59 and fade the settlement push 15:01-16:50.
8. **6% CTD-switch breakout** (ZB, UB): episodic, 2023 and 2026 only.

## What it means for us

- **Already tested**: ROLL-2 (short the front-minus-next spread FND-10 to FND-2, ZN/ZB/UB) and RREV-1
  (reversal of the early-roll move) were both rejected on development. They are the report's rule 1
  and part of archetype 2. Do not reopen them.
- **Testable with the bars we hold** (front and second contract one-minute bars, listed spread
  instruments since 2010): rule 2 (every session, high N), rule 5 (32 events a year, five roots) and
  rule 7 (about 8-9 roll days a quarter per root, so about 150 events a year across five roots).
- **Not testable yet**: rules 3, 4 (need CTD baskets and repo; Codex's D3 data work is the route),
  6 and 8 (too few events).
- Cost is the main risk: a spread round trip is at least one spread tick plus fees. Per the report,
  edges of 0.75-2 ticks die under non-member fees; the screen must use the spread cost (spread-v1)
  and the desk cost for legs, whichever applies.

Candidate cards for L0 batch 6: CSR-1 (rule 2, residual mean reversion, ZN and TN), CSM-1 (rule 5,
macro-release spread fade), CSX-1 (rule 7, roll-day execution window). Counts and MDE must be
computed before the cards are sent.
