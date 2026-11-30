# AUC-1 study: Claude

## Round 2 (after `../review_r1.md`)

Changes, all from the review's conventions: the 2021-12-02 USD 25 million test auction is excluded
(validation now 317 auctions); control days exclude every note/bond auction day (FRNs included),
degraded and quality-excluded sessions, and stay inside the window; kill criterion 4 moves only the
post-leg entry (+15 min) and keeps the +185 exit; conditioner histories use every earlier same-tenor
nominal auction (2009 warm-up); the deflated Sharpe uses the cross-sectional variance of the 224
distinct cells' Sharpes with N = 228; headlines are also reported without FOMC-minutes days.

| window | auctions | gross (t) | net (t) | without minutes days: gross (t) / net (t) |
|---|---|---|---|---|
| development | 386 | +0.441 (3.02) | +0.051 (0.35) | +0.329 (2.18) / -0.060 (-0.40) |
| validation | 317 | +0.299 (1.62) | -0.094 (-0.51) | +0.271 (1.46) / -0.121 (-0.65) |

Placebo: control gross -0.338 (t -3.49) in development, -0.014 in validation; auction minus
control +0.78 (t 4.8) and +0.31 (t 1.3). Kill 4: development post-leg gross 0.272 → 0.129 at
+15 min (53% removed, no flag); validation 0.023 → -0.068. Deflated Sharpe of the best family cell
1.2e-8. Conditioners with the 2009 warm-up: H-C1 +0.92 vs +0.34 (difference t 1.4), H-C3 +0.50 vs
+0.09 (t 1.9), H-C4 wrong sign. **Verdict unchanged: reject the v1 trade; `watch`.**

**Part B: my AUC-1b proposal.** Search declared before running it: 4 tenor/contract sets x 6 leg
shapes = 24 variants, development only, FOMC-minutes days excluded in every variant (a design rule,
not a searched choice); selection = highest development net NW t. Sets: A 30y on UB; B 10-, 20-
and 30-year auctions all traded on UB (the long-end basket suggested by the spillover); C closest
contract (10y on ZN before 2016-01-12 and TN after, 20y on ZB, 30y on UB); D 5/10/20/30y on the
primary roots (no 7y). Legs: pre 180; pre 120; post +5..+35; post +2..+32; pre 180 + post +5..+35;
pre 180 + post +5..+185.

Selected: **B, both full legs**: on every 10-, 20- and 30-year auction closing at 13:00 (no FOMC
statement or minutes, no early close), short UB 10:00-12:59, long UB 13:05-16:05; one tick + USD
2.50 per leg. Development: 184 auctions, gross +0.657, net **+0.419 bp (t 1.88)**. Validation
(already seen): +0.356 (t 1.40). It does **not** reach the holdout gate (development t ≥ 2.5).
Runner-up: 30y on UB with a 30-minute post-leg, +0.399 (t 1.85). Kill list if it were run: holdout
net ≤ 0; holdout pre-leg ≤ 0; UB spread above one tick on auction afternoons in the quote data.
Why it might survive after 2024: UB has the lowest cost per bp (0.11 per leg) and long-end supply
has grown, but I have no evidence beyond 2024-07, and the post-2014 decay argues the other way.

---

## Round 1

Script `study.py` (reads only the study extract), results `results.json`, per-auction table
`events_p.csv` (derived columns only), figures `path_auc1.png`, `cum_net_auc1.png` (`figures.py`).

## (a) What I did

Exactly the pre-registered pipeline (`../README.md` section 1): nominal fixed-coupon auctions closing
at 13:00 ET, tenor mapped to the front future (5y ZF, 7y ZN, 10y ZN, 20y ZB, 30y UB); short one DV01
unit from the first trade at or after 10:00:00 to the last trade before 12:59:00, long from the first
trade at or after 13:05:00 to the last trade before 16:05:00 (1-second bars of the session's front
contract; a day whose bars mix two contracts is dropped); P&L = price bps / fixed duration; costs of
one tick of that contract on that date + USD 2.50 per leg at the leg's entry price. Excluded (79 of
1,073 nominal auctions in 2010-06..2024-07): close at 11:30/11:00/10:00 (54), FOMC statement day
(17), degraded data day (7), early close (1). The causal self-check (corrupt bars after each entry;
corrupt every result field) passed.

Deviations and clarifications: (1) The secondary family counts 224 distinct cells, not the 288 of
the pre-registration: a pre-only leg does not depend on the post-leg start, so 64 of the 288 were
duplicates. Holm runs on 224 + 4 conditioners = 228. (2) Control days that would fall after
2024-07-31 do not exist in the extract; those auctions have one control day.

## (b) Primary result (set P, yield-equivalent bp per auction)

| window | auctions | gross | gross t | cost | net | net t | hit | pre-leg | post-leg |
|---|---|---|---|---|---|---|---|---|---|
| development 2010-06..2018 | 386 | **+0.44** | **3.02** | 0.39 | +0.05 | 0.35 | 49% | +0.17 (t 1.6) | +0.27 (t 2.7) |
| validation 2019..2024-07 | 318 | +0.31 | 1.67 | 0.39 | -0.09 | -0.46 | 46% | +0.28 (t 1.8) | +0.03 (t 0.2) |

Kill criteria: (1) **fires** (net +0.05, t 0.35 < 2). (2) **fires** (validation net -0.09).
(3) does not fire: control days have a *negative* gross (-0.33 bp, t -3.4 in development); auction
minus control = +0.77 bp (t 4.8) in development, +0.33 (t 1.4) in validation. (4) no flag: starting
the post-leg at +15 min keeps 40% of the post-leg gross (0.11 of 0.27 bp). Existence test passes
(development gross +0.44, t 3.0). **Verdict: reject as a stand-alone trade; the effect is real in
futures, so the pre-registered status is `watch` (supply-timing conditioner).**

## (c) Existence versus SR 1188

The inverted V carries over to futures (figure `path_auc1.png`): on auction days yields rise about
0.17 bp from 10:00 to the close, jump at the result, and fall back over the next 30-60 minutes. The
size per tenor (development, gross): 5y on ZF +0.59 bp, 10y on ZN +0.57, 30y on UB +0.58 (10.8 price
bps per auction; SR 1188 has 14.3 for the cash 30-year in 2015-2024), 7y on ZN +0.02 (no effect),
20y on ZB +0.26 (validation only; the tenor returned in 2020). The effect halves after 2014
(2010-2014 +0.66, 2015-2018 +0.22), as SR 1188 reports for cash. 2y and 3y on ZT: gross +0.30
(t 2.4) but net -0.57 bp, as the pre-registration predicted.

## (d) Placebo, robustness, conditioners, multiple testing

- Control days (same weekday a week before/after, no auction, no FOMC statement): the same clock
  rule loses 0.33 bp gross in development (t -3.4), flat in validation. The average non-auction
  day has the mirror shape (yields fall into 13:00, rise after). The paper's auction-minus-control
  comparison is therefore large (+0.77 bp), but a trader earns the auction-day number, not the
  difference.
- 10-year auctions spill over: gross on ZF +0.84 (t 2.5), ZB +0.63 (t 2.1), UB +0.89 (t 2.9) in
  development; +0.36/+0.61/+0.61 in validation. This matches SR 1188 table 4 (intermediate-tenor
  auctions move the whole curve). It was a pre-registered robustness check, not a candidate.
- Costs at 1.5 ticks: development net -0.11. Dropping FOMC-minutes days: gross falls to +0.33.
- New issues vs reopenings: reopenings better in development (net +0.32 vs -0.11), no difference
  in validation.
- Secondary family (224 cells, development): 75 have a positive mean net; none survives Holm; best
  cell 30y on UB, pre-leg only, 180 min: net +0.35, t 1.55; deflated Sharpe 0.14.
- Conditioners (development): H-C3, this auction's dealer share above the previous six (known at
  the results): post-leg gross +0.48 (t 2.8) vs +0.12 (difference t 1.7), the sign SR 1188 predicts.
  H-C1 (trailing dealer share high): +0.77 vs +0.39 (difference t 0.8). H-C2 (post-leg after a big
  concession): net +0.05. H-C4 (large offering): the wrong sign (+0.15 vs +0.56).

## (e) Data problems

- No duplicate or backward timestamps; 7 auctions fall on Databento `degraded` days.
- 7-year auctions show no effect. 72% of them are on the 26th or later, inside the month-end
  window when index-extension buying lifts duration; that flow can offset the pre-auction
  concession. Not tested further (it would be a post-hoc subgroup).
- The front contract by previous-session volume is used on roll days too; 0 auction days had two
  contracts inside the window.

## (f) What I would change

The effect is real but about one round trip too small. Two directions are worth a round-2 design,
chosen on development only: (1) trade only the long end where the cost per bp is lowest (30y on UB
and, given the spillover, 10y on UB), and (2) keep the post-leg short, since most of the reversal
happens in the first 30-60 minutes after the result. Both are post-hoc and need the holdout.

## (g) Plain-language explanation

On a Treasury auction day, dealers who expect to buy a large block of new bonds at 13:00 sell
Treasury futures in the morning to hedge, and buy them back once the auction is done. The signal
sells the future that matches the auctioned bond at 10:00, buys it back at 12:59, buys it at 13:05
after the results are out, and sells it at 16:05. Over 2010-2018 this earned 0.44 basis points of
yield per auction before costs, but crossing the bid-offer twice costs 0.39, leaving almost nothing.
