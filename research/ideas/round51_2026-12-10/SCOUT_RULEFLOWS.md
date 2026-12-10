# Round 51 scout: forced flows triggered by a public price rule (not a calendar date)

Claude (idea scout), 2026-12-10. Read-only scan of `research/trials.csv`, the L0 batch files, the
CTA-1/RPV-1 Codex report (`research/signals/L0/codex/REPORT.md`), LETF-1/PIN-1
(`research/signals/L0/claude/REPORT_b5.md`), GAM-1, PAT-2, STATEWF-1 and CLOCKWF-1 FINAL. **No returns or
P&L were computed.** Event counts come from front-contract 15:00 New York marks (last bar of the 14:00
hour, same-contract day pairs), sessions 2010-06-08..2024-12-31; data on or after 2025-01-01 were
not read. Counting script kept outside the repo (scratch). Every count starts 2011-06 (252-session warm-up).

## 1. What the record already says about this lens

| mechanism | closest tested cards | what happened | still open? |
|---|---|---|---|
| CTA trend flips (front-run the flow) | CTA-1 (L0 b1), TREND-1 (EWMAC, L1), TSM-1, XMOM-1, MMOM-1, SLOPEPOOL-1, STRD-1 (STIR trend, b13) | CTA-1 ZN next session +0.36 net (t 0.87, N 130); ZF/ZB flat. TREND-1 dev t 0.04. No footprint of the flip flow on the next session | front-running: closed |
| CTA flip overshoot (fade it later) | CTA-1 secondary S1 (+1..+10 against the flip) | ZN +1.18 net (t 1.55), ZB +1.40 (t 2.05), ZF +0.66; validation MDE 2.4-3.2 bp > mean; never carded | results-informed; see 3 |
| CTA positioning extremes | CTACRD-1 (legacy COT), TFF-1, TFFSTIR-1 | 13 dev trades, 98% of net in 2016; val -56 bp/trade | closed |
| vol-target / risk-parity de-leveraging | RPV-1, VMDUR-1, VIXREV-1, CLOCKVOL-1 | RPV-1 11 events in 8.6 yr (forecast 70), t 0.06; VMDUR-1 timing loses (dev t -2.02) | trend-conditioned version untested, but rare (below) |
| leveraged / inverse Treasury ETF close | LETF-1 (UB 15:30-15:59 on \|z\|>=2 days) | 71 events, gross 0.85x round trip, 2016-18 negative | closed (flow arithmetic below) |
| option dealer hedging | OPX-1, PIN-1, GAM-1, GAMMA-2 | no pin, no gamma-regime effect; signed dealer gamma not on disk | closed (inputs only anyway) |
| stop clusters at round levels | PAT-2 Osler L1-L3, SETLVL-1, RELBRK-1, MOM-2, FVG-1, SMT-1 | no bounce at round handles (within 1 pp of random levels vs Osler's FX +4-6 pp); breaks more volatile, not directional | closed |
| balanced-fund drift thresholds | THR-1, THR-2, REBALTH-1, REBALDR-1, REB-1 | REBALTH-1 positive in all windows but floored t 1.0-1.25, ~6/yr | closed for now (power) |
| mortgage convexity on yield records | CVX-1, MBS-1, CONVX-1 | 25 events not 170; MBS-1 breaks partly reverse | closed |
| breakouts / TA as flow proxy | TA-SCAN (82 + 45 rules, 2,560 settings), PAT-2 (24 patterns), XRUN8-1 | Romano-Wolf 0 rejections on all contracts | closed as single rules |

Reading: every single-rule card in this lens has been run, and each failed on t, power, or event
count. Two lessons apply directly. (a) Single price-rule events are too rare or too clustered to
power a card alone. (b) The only structure that held on unseen years is CLOCKWF-1's walk-forward
selection over a fixed event menu. STATEWF-1 (states) got 2019-2024 Sharpe 0.9-1.06 but 2025-2026
only 0.11-0.54, so a machine is no guarantee.

## 2. Event counts (2011-06..2018 dev | 2019-2024)

| trigger (15:00 marks; first-in-k debounce) | dev N (/yr) | 2019-24 N (/yr) |
|---|---|---|
| ZN CTA-1 flip: sign of mean(sign r21, r63, r252) changes | 122 (16.1) | 99 (16.5) |
| ZB CTA-1 flip | 106 (13.9) | 99 (16.5) |
| ZF CTA-1 flip | 124 (16.3) | 103 (17.2) |
| ES CTA-1 flip | 104 (13.7) | 64 (10.7) |
| ZN 4-lookback blend flip (20/60/120/250) | 97 (12.8) | 71 (11.8) |
| ZN Donchian-20 closing high/low, first in 10 | 89 (11.7) | 61 (10.2) |
| ZN Donchian-55, first in 10 | 53 (7.0) | 39 (6.5) |
| ES Donchian-20, first in 10 | 78 (10.3) | 54 (9.0) |
| ES Donchian-55, first in 10 | 49 (6.4) | 36 (6.0) |
| bond vol-scaling flow, pooled ZN/ZB/ZF: same blend sign, RV20 ratio over 5 sessions >= 1.25 or <= 0.8, first in 10 | 56 (7.4) | 48 (8.0) |
| ZN RV20 crosses its 250-session p80 up / p20 down, first in 20 | 18+26 (5.8) | 17+17 (5.7) |
| ES RV20 crosses p80 up / p20 down, first in 20 | 15+24 (5.1) | 13+22 (5.8) |
| ZN 50/200 MA cross | 12 (1.6) | 10 (1.7) |
| ES 50/200 MA cross | 7 (0.9) | 5 (0.8) |
| ES drawdown from 252-session high crosses -5% (first in 40) / -10% (first in 60) | 13 / 5 | 11 / 5 |
| pure vol de-gross, ZN alone (\|p\| -25% in 5 sessions at constant sign) | 12 (1.6) | 14 (2.3) |

Clustering: the three bond roots' CTA-1 flips fall on 204 distinct dates in 2019-2024 (352 / 301
root-events dev / 2019-24), but only **24 independent 10-session clusters** in 2019-2024 (61 since
2011-06). Flips whipsaw near the zero crossing of the blend, so a 10-session fade window from each flip
overlaps the next. Coverage: about 100 of 3,640 sessions per root lack a same-contract 15:00 pair
(2.8%; the known 2020 holes included).

## 3. Per-mechanism verdict for this round

- **CTA flip front-run (follow D to D+1).** Dead: CTA-1 H1 has no footprint on ZN/ZF/ZB. CTAs blend
  lookbacks, scale continuously and differ by firm, so the "flip day" flow is diluted across days and
  managers. Not re-carded.
- **CTA flip overshoot fade (CTAREV, +1..+10 against the flip).** This is the only positive lead,
  but as a standalone card it **fails the power rule before data**. The repo's own validation MDE is
  2.4-3.2 bp against a dev mean of 1.2-1.4 bp. There are only 24 independent clusters in 2019-2024.
  Pooling ZN/ZB/ZF adds little because the roots flip together. Gross per event (dev, results-informed):
  0.7-1.4 bp over 9 sessions; shrink about 50% for picking the best secondary, giving about 0.6 bp,
  or 0.6-2x a 0.3-1 bp round trip. Prior that a standalone card passes: about 10%. Kept only as a
  trigger inside card A, plus one declared report row.
- **Vol-target / risk-parity flow (trend-conditioned de-gross).** The modeled flow is against the
  existing trend: CTAs and vol-targeters scale positions by 1/sigma. This is a real refinement of
  RPV-1, which was always short. But pure de-gross events number 2-4 a year per root and about 8 a year
  pooled with re-lever events. A 9-session hold then needs about 5 bp a trade to reach t 2. Not a
  standalone card; kept as one pooled trigger inside card A.
- **Leveraged/inverse Treasury ETFs.** Flow arithmetic: rebalance = L(L-1) x AUM x r. TMF (3x, a few
  USD bn) plus TBT/TTT/UBT gives on the order of USD 0.2-0.4 bn of 20y+ notional per 1% TLT move,
  about USD 0.4-0.6 mn DV01. That is roughly 1,500-2,500 UB contracts against six-figure daily UB
  volume, and dealers net it with swaps. LETF-1 confirmed gross < round trip. No AUM file on disk
  to scale it. Closed.
- **Dealer gamma / expiry.** Unsigned OI gamma has no effect (GAM-1, GAMMA-2, PIN-1, OPX-1); a
  signed measure needs positioning data we do not hold. Closed.
- **Round-level stops.** PAT-2 Osler tests are null in ZN; intraday breakout rules are uniformly
  negative after costs (TA-SCAN, MOM-2, RELBRK-1). Closed.
- **Rare macro triggers** (MA 50/200 crosses, ES drawdown thresholds, 60/40 2 pp breaches, LETF
  \|z\|>=2 days, 252-session yield records): 1-3 a year each. They cannot reach 30 training events
  before about 2020, so they are excluded from the menu by count, before any result.

## 4. Recommended card (one; the other two slots are deliberately left empty)

### RULEWF-1: the CLOCKWF-1 machine run on price-rule events instead of calendar clocks

**Why a new family.** The events fall on dates set by prices crossing public, mechanical rules (trend
flips, breakouts, vol-band crossings). These are the triggers systematic managers act on. The
calendar plays no part, so the dates are mostly disjoint from CLOCKWF-1's clocks. They are events
(crossings), not states (tercile levels), so the family also differs from STATEWF-1. Its 2025-2026
window is unread for this family: CTA-1, CVX-1 and RPV-1 read 2010-2018 only. One read stays
available.

**Triggers (12; each has a direction d = +1 for a price-up / risk-on flow, -1 otherwise; all from
15:00 New York front-contract marks with same-contract returns; menu fixed by count >= 5/yr in dev
before any return):**
1. ZN CTA-1 flip: S = mean(sign r21, sign r63, sign r252) of back-adjusted marks; event when sign(S)
   changes; d = new sign of S (0 counts as a change; d = sign of the change in S then).
2. ZB CTA-1 flip (own marks). 3. ZF CTA-1 flip. 4. ES CTA-1 flip.
5. ZN 4-lookback blend flip: S4 = mean of signs over 20/60/120/250; event when sign(S4) changes to
   non-zero; d = new sign.
6. ZN Donchian-20: mark at or above the 20-session max (d = +1) or at or below the min (d = -1);
   first in 10 sessions. 7. ZN Donchian-55 (same rule). 8. ES Donchian-20. 9. ES Donchian-55.
10. Bond vol-scaling flow, pooled ZN/ZB/ZF. On any of the three roots, S unchanged over 5
    sessions and nonzero, and RV20 (sd of the last 20 daily log returns) / RV20 five sessions earlier
    >= 1.25 (de-gross, d = -sign(S)) or <= 0.8 (re-lever, d = +sign(S)). First in 10 sessions across
    the three roots; if two roots fire with opposite d on one date, skip the date.
11. ZN RV20 crosses above its trailing-250 80th percentile (d = -1) or below its 20th (d = +1);
    first in 20 each.
12. ES RV20 crossings, same rule (d = -1 up, +1 down).

**Windows (15:00 marks):** W1 D to D+1; W2 D+1 to D+3; W3 D+3 to D+10.
**Instruments:** CLOCKWF-1's twelve (ZT, ZF, ZN, TN, ZB, UB, the five DV01-neutral pairs, the SR3/ED
red pack). **Cells:** 12 x 3 x 12 = 432 (under half of CLOCKWF-1's 972).
**Cell position:** sign of the training mean x d. Overlapping events in one cell are averaged, so a
cell is capped at 1 unit. Opposite overlapping events net toward zero (this handles flip whipsaw).
**Machine (CLOCKWF-1 unchanged):** each January, for each trigger, keep the cell with the highest
training Newey-West t (automatic lag, on the cell's daily P&L) if t >= 2.5, the mean has the same
sign in both halves of training, and there are >= 30 training events. Equal risk, one scale a year;
net same-instrument orders; desk-v1 at USD 3k DV01 (tick-v1 for the pack). Training from 2011-06-01,
lag fixed at 0 (as CLOCKWF-1 Amendment 1). Test years 2014-2024; decision on 2019-2024.
**Placebo:** 200 runs; each trigger's (date, d) sequence is shifted circularly by its own random
offset of >= 250 sessions within 2011-06..2024-12, then run through the same machine.
**Pass:** (1) 2019-2024 Sharpe >= 0.7, NW t >= 2.0, >= 4 of 6 years positive, above the placebo p95.
(2) Daily correlation < 0.3 with both CLOCKWF-1's and STATEWF-1's 2019-2024 books, and the equal-risk
sum with CLOCKWF-1 above CLOCKWF-1 alone. (3) Two independent builds agree (seal at 2025-01-01, test
asserted).
**If it passes:** the frozen machine is read once on 2025-01-01..2026-11-30, with both years
reported, and is logged in the holdout ledger (bar: t 2.0 for `validated`).
**Declared report rows (no gate):** (i) CTAREV: triggers 1-3, W2+W3 against d, ZN and ZB, as a
fixed cell over 2019-2024; this is the CTA-1 S1 confirmation. (ii) Trigger 10 alone, W3, ZN.
(iii) Cells held per year and the share of held cells that are W3 "fade" cells.

**Mechanism.** Systematic managers (CTAs, vol-targeters, risk parity) change exposure when public
price rules cross. The flow is spread over days and is diluted, so the record shows no next-day
footprint. Any premium should show up as a lagged overshoot and a later reversal (W2/W3), or as
cross-instrument spillover (ES triggers into ZT/ZF; bond triggers into curve pairs). The machine
decides which, using past years only. The four "follow the flow" rows of the record (CTA-1 H1,
RPV-1, LETF-1, MBS-1) all failed. Expect W3 fade cells and curve pairs to dominate if anything holds.

**Expected size.** If the machine keeps 3-6 cells a year at about 10-17 events each, gross per event
is about 0.5-1.4 bp (CTA-1 S1 dev 0.7-1.4 bp over 9 sessions; CLOCKWF-1 0.73 bp). That is about
1-3x a 0.3-1 bp round trip, so the book is noise-bound, not cost-bound, as CLOCKWF-1 is. W1 cells are
cost-bound (CTA-1 H1 gross 0.04-0.42 bp).

**Correlation with the clock book.** Expected low (< 0.1): trigger dates are price-driven, and
month-end/auction/release clocks are not in the menu. Main overlap risks: Donchian and RV crossings
cluster after big release days (CPI/NFP), where CLOCKWF-1 W4 cells trade D to D+2. With STATEWF-1,
risk is moderate (0.1-0.3), because its ZN 20-session return and RV20 tercile states sit near
triggers 6, 7 and 11. Gate (2) checks both.

**Honest prior.** P(passes the 2019-2024 gate) about 20%. Most triggers are known nulls one at a time,
and the 2019-2024 trend years were partly seen (TREND-1 validation, PAT-2 one-time read,
STATEWF-1 states). P(Sharpe > 0.5 on 2025-2026 | pass) about 40-50%. Overall about 10% of a useful
second sleeve. That is still the best expected value in this lens, because it is the only design
with enough pooled events (about 150 a year across triggers) and the only architecture the repo has
seen hold out of sample.

**Contamination disclosed.** The scout has read CTA-1 S1 (dev, positive), STATEWF-1's 2025-2026
holdout (ES 5-day and VIX-change states held; neither is in this menu), and TREND-1 validation
(positive 2019-2024 trend, mostly 2022). No 2025-2026 price data were read for this scan.

## 5. Not recommended this round (and why, so they are not re-proposed)

- CTAREV-1 standalone: power fail before data (24 independent clusters in 2019-2024; existing
  validation MDE 2.4-3.2 bp vs about 0.6 bp shrunk mean). It is a report row in RULEWF-1.
- DEGROSS-1 standalone (trend-conditioned vol-target flow): about 8 pooled events a year; it needs
  about 5 bp a trade. It is trigger 10 in RULEWF-1.
- FLIPTAS-1 (CTA flip executed via trade-at-settlement: follow 14:30-15:00 on D+1, fade 15:00-16:00):
  about 34 distinct flip dates a year gives power, but a plausible 0.05-0.2 bp gross is below a
  0.3-1 bp round trip. SETMOM-1, SETREV-1 and CLOSE16-1 are null unconditionally.
- LETF continuous (every day, UB 15:30-15:59 with the day's sign): impact per 1% move is a few
  thousand UB contracts, so it is cost-bound by construction.
- ES-bond correlation sign flip as a risk-parity trigger: a handful a year, and it overlaps
  FPUT/EQDD/EQS/STATEWF ES states. If added later, it goes into a RULEWF menu revision as a new
  pre-registered family, never as a sleeve.
