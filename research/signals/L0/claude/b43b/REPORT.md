# L0 batch 43, screener B (Claude, run `claude-r1-20261209`): XFLOW-1 and EVBETA-1

Second independent implementation, written from `batch_2026-12-09_b43_breadth2.md`, the common rules of
`batch_2026-12-08_b31_clocks.md` and sections 2 and 5 of
`research/ideas/round42_2026-12-09/SCOUT_BREADTH.md` only (no other b43 folder was read). Script
`run_b43b.py`, tests `test_run_b43b.py`, aggregates in `results.json`, trial rows in `trials.jsonl`.
Aggregates only: no price level, no trade ledger, no cost parameter.

## Rulings (written 2026-12-09 before any return was computed)

**Common to both cards**

1. **Data.** Prices: `data/panels/rates_1m/v2` (front-contract 1-minute bars; `ts` = minute start, the
   bar is complete at its end). Flow: `data/features/v1/tickflow_1m`, the tick-rule buy and sell volume
   per minute and contract built from the 1-second bars (`norm/v1/ohlcv-1s`, normalised from the
   card's `data/databento/A/ust/ohlcv-1s/` files) by `scripts/build_tickflow.py`: the OFI-1L
   construction the card names. Volume before the first non-zero tick of a contract (`unsigned`) is
   dropped. Only partitions `year <= 2024` are opened and rows are filtered to session dates before
   2025-01-01 before conversion; the run asserts the latest session loaded.
2. **Contract and sessions.** Front = `front_id` of `data/ref/v1/rolls_volume.parquet` (set from the
   prior session's volume). A root-session is usable only if the panel's bars that session are of
   that front contract (mismatches counted and dropped). The session calendar is the ZN panel sessions
   2010-06-07..2024-12-31 with at least one ZN bar 08:20-15:00 New York. A roll session of a root is a
   session whose `roll_session` flag is set in the panel or whose `front_id` differs from the previous
   session's.
3. **Price at T.** P(T) = close of the last front bar with volume that starts in [T - 10 min, T - 1 min]
   of the same session (the batch clock rule plus a 10-minute staleness limit); otherwise missing.
   Yield change in bp = -(P1 / P0 - 1) x 1e4 / D with the library durations
   (`ustalpha.book.mtm_sources.DURATION`: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5). P&L is in
   bp of yield per USD 3k DV01 per side; no trade spans two sessions, so none crosses a roll.
4. **Whole-day exclusions (both cards).** The data-quality days of `configs/data_quality.csv` that touch
   1-minute Treasury bars (2014-10-03, 2020-02-27, 2020-02-28, 2020-06-30) and, from 2024-05-01, every
   Treasury buyback operation date of `data/ops/tsy_buybacks.csv` (OPS-1 rule).
5. **Costs.** desk-v1 order cost at USD 3k DV01 per root through `ustalpha.eval.desk_cost.load()` (the
   private table; never printed). Stress (replaces desk-v1): per order, one tick of the leg at its entry
   price in bp of yield plus USD 1.25 per contract (contract DV01 = P x face / 100 x D x 1e-4; ticks and
   face from `ustalpha.units`; ZT's tick there is 1/256 for all years, so if ZT's tick was coarser in
   early years its stress is understated: not checked).
6. **Statistics.** A trade is one basket (XFLOW-1) or one (event, pair) (EVBETA-1). Daily series = net
   P&L summed per session over every calendar session of the window, zero on no-trade sessions; floored
   t = mean / max(iid SE, Newey-West Bartlett lag 10, lag 21). Per-trade iid t beside it. Sub-periods
   2010-12, 2013-15, 2016-18 (sign of mean net per trade). Validation MDE = 2 x development per-trade
   net sd / sqrt(development trades x 4 / 8.57).
7. **L0 gate** (development; H1 decides, secondaries reported): at least 100 trades, floored t >= 2.0,
   net > 0 in at least 2 of 3 sub-periods, gross >= 3x the round trip (mean gross / mean round trip),
   validation MDE <= development net mean.
8. **Book admission** (batch 16 plus batch 31): net > 0 in development and validation; development
   floored t >= 1.0; net without the five best sessions > 0 in each window; no calendar year above 40%
   (development) or 60% (validation) of the window's net (fails when net <= 0); |daily correlation with
   the EOM-1 proxy| < 0.3 on development and validation together; recent net > 0. EOM-1 proxy: long ZN
   one unit from P(15:00) of E-3 to P(15:00) of E (E = last calendar session of the month), booked
   daily on E-2, E-1 and E against the previous session's P(15:00) of the same contract (zero when the
   front changed or a price is missing), gross.
9. **Holm** within each card over its secondaries: two-sided normal p from the development floored t
   (XFLOW-1: S1 and S2; EVBETA-1: S1 alone, so its Holm p equals its raw p).

**XFLOW-1**

10. **Era and universe.** Before 2016-01-12 the strip is ZT, ZF, ZN, ZB, UB; from 2016-01-12 TN is added
    (`data_quality.csv`: the older TN code is another contract). A session is eligible only if every
    root of its era is usable (ruling 2) and none is in a roll session ("roll sessions excluded" is
    applied to the whole strip because S and the hedges need every root), and ruling 4 does not remove
    it.
11. **Bars.** Grid t = 08:40, 08:50, ..., 14:40 New York (37 bars). The 10-minute bar ending at t covers
    the minute bars starting t-10..t-1. F_r = sum(buy - sell) x contract DV01 at P(t) (USD per bp;
    ruling 5 formula). dy_r = yield change from P(t - 10) to P(t). A bar is valid only if every era root
    has both prices; S = sum of F_r over the era roots.
12. **Exclusion intervals** (New York, per session): [08:25, 08:50] on BLS 08:30 days
    (`us_bls_0830_2009_2026.csv`: employment, CPI, PPI, import prices, ECI); [09:55, 10:20] on 10:00
    release days (`us_1000_rule_releases.csv`: ISM manufacturing, ISM services, Conference Board);
    [12:55, 13:20] on coupon-auction days (`treasury_auctions_notes_bonds.csv` rows closing at 13:00
    that are not FRNs: nominal notes, bonds and TIPS); on FOMC days (scheduled meetings and any
    statement inside the session, `fomc_events.csv`) everything after min(13:55, statement - 5 min)
    (statements were at 14:15 in 2010-12 and at 12:30 on eight dates); [14:45, 15:05] every session; on
    the last calendar session of each month everything after 14:30. A trigger at t with hold H is
    taken only if (t - 10, t + 1 + H] (flow window plus trade life) touches no interval. The settlement
    rule can bind only through the trade life (no grid point lies in 14:45-15:05), which is why the whole
    life is checked. Estimation bars (ruling 13) are valid bars whose flow window (t - 10, t] touches no
    interval.
13. **Estimation** (each session, from the previous 20 eligible sessions of the same era, strictly
    earlier; all 20 and at least 100 estimation bars required). beta_r = OLS slope through the origin of
    F_r on S over the estimation bars; I_r = F_r - beta_r S; sd of I_r per grid slot ("time block" read
    as the same 10-minute clock slot) across the 20 sessions, ddof 1, at least 12 estimation bars in
    that slot; z_r = I_r / sd. Displacement: OLS through the origin of dy_r on the other era roots' dy
    over the estimation bars; e_r = today's dy_r minus its fitted value; its sd = sd (ddof 1) of the
    in-sample residuals over the estimation bars.
14. **Trigger.** |z_r| >= 3, sign(e_r) = -sign(z_r) (buy flow pushes yields down) and |e_r| >= sd.
15. **Trade.** Entry P(t + 1 min) (close of the bar starting at t), exit P(t + 1 + H), H = 10 min (H1)
    or 30 min (S1). Basket: root r against the equal-DV01 average of its neighbours in the era's
    maturity order (ZT against ZF only, UB against ZB only; ZN against ZF and ZB before 2016-01-12 and
    ZF and TN after; ZB against ZN or TN, and UB). P&L = -sign(e_r) x (dy_r - mean of the neighbours'
    dy) over the hold, 3k DV01 per side. Any missing leg price: no trade (and the root is not blocked).
    A trigger on r is skipped while an earlier r trade exits after the new entry (entry at the previous
    exit is allowed); different roots may trade at the same time. S2 = the H1 trades whose trigger root
    is ZN.
16. **XFLOW-1 cost.** Round trip = 2 x the sum over legs of the 3k order cost, each neighbour leg
    charged a full 3k order (PROCESS: "every leg at 3k"; the card's own 0.10-0.15 bp for two to three
    legs). Information only: net with each neighbour leg charged at its DV01 share. Stress: ruling 5 on
    every leg, each leg a full order.
17. **EXEC-2 clock factors** are not rebuilt here; as information, H1 net by entry block (08:41-10:59,
    11:00-12:59, 13:00-14:44).

**EVBETA-1**

18. **Events.** Every date of `us_bls_0830_2009_2026.csv` (release time 08:30) and of
    `us_1000_rule_releases.csv` (10:00), one event per (date, release time), on calendar sessions not
    removed by ruling 4 where ZT, ZF, ZN, ZB and UB are all usable. Roll sessions and FOMC days are kept
    (the card excludes neither; the front is fixed within a session).
19. **Signal.** m = ZF yield change from P(T) (the bar before the release, i.e. the bar starting
    T - 1 min) to P(T + 5); dy5_k the same for k in {ZT, ZN, ZB, UB}; EOD_k = k's change from P(T) to
    P(15:00). b_k = OLS slope (with intercept) of EOD_k on m over the previous 40 events of the same
    release time with m, dy5_k and EOD_k defined (strictly earlier dates; exactly 40 required).
    u_k = dy5_k - b_k m (as written, no intercept). sd(u_k) = sd (ddof 1) of u over the same 40 events
    computed with today's b_k. Weight w = clip(|u_k| / sd, 0, 2); w = 0 is no trade.
20. **Trade.** Entry P(T + 6), exit P(15:00) (H1) or P(T + 90) (S1). Position -sign(u_k) in (k - ZF),
    DV01-neutral: P&L = w x -sign(u_k) x (dy_k - dy_ZF) over the hold, in bp per 3k DV01 unit. The four
    pairs of an event are separate trades; the ZF legs are not netted. Missing price: no trade.
21. **EVBETA-1 cost.** w x 2 x (order cost of k + order cost of ZF) at the 3k per-order rate (the order
    is w x 3k, at most 6k DV01; the batch fixes desk-v1 at 3k, so the size dependence of the fit is not
    used). Stress: w x ruling 5 on both legs. Gross / round trip = mean weighted gross / mean weighted
    round trip. At release time desk-v1 is a floor (PROCESS section 3).

## Results

One run on 3,753 ZN sessions 2010-06-08..2024-12-31 (latest session loaded 2024-12-31; seal held).
Ruling 4 removes 40 sessions; panel and rolls fronts agree on every root-session; 58 roll sessions per
root (TN 37). XFLOW-1: 3,627 eligible sessions, 3,587 with a fitted model, 125,293 estimation bars;
triggers 3,960 / 1,652 / 707 (development / validation / recent), about 410-470 a year, inside the
card's 280-560. EVBETA-1: 748 events at 08:30 and 514 at 10:00 (about 52 and 35 a year); the first 40
of each release time are burn-in, so development starts in 2011. Net at desk-v1, USD 3k DV01 per order;
t = daily floored t; stress = one tick per side on every leg.

| arm | window | trades | gross bp | net bp | floored t | gross / RT | stress net bp | gross daily t |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| XFLOW-1 H1 | development | 3,103 | +0.026 | -0.076 | -11.81 | 0.25 | -0.875 | +4.69 |
| XFLOW-1 H1 | validation | 1,269 | +0.012 | -0.090 | -11.88 | 0.12 | -0.851 | +1.76 |
| XFLOW-1 H1 | recent | 535 | -0.008 | -0.110 | -6.84 | -0.08 | -1.013 | -0.62 |
| XFLOW-1 S1 (30 min) | development | 2,694 | +0.044 | -0.058 | -6.58 | 0.43 | -0.857 | +5.04 |
| XFLOW-1 S1 | validation | 1,119 | +0.008 | -0.094 | -7.78 | 0.08 | -0.857 | +0.70 |
| XFLOW-1 S1 | recent | 470 | -0.005 | -0.106 | -5.28 | -0.05 | -1.006 | -0.28 |
| XFLOW-1 S2 (ZN trigger) | development | 382 | +0.022 | -0.105 | -9.02 | 0.17 | -1.103 | +2.16 |
| XFLOW-1 S2 | validation | 112 | -0.011 | -0.146 | -6.99 | -0.08 | -1.080 | -0.63 |
| XFLOW-1 S2 | recent | 62 | +0.002 | -0.133 | -4.53 | 0.01 | -1.233 | +0.09 |
| EVBETA-1 H1 | development | 2,602 | +0.002 | -0.054 | -1.10 | 0.03 | -0.498 | +0.03 |
| EVBETA-1 H1 | validation | 1,362 | +0.036 | -0.026 | -0.31 | 0.58 | -0.508 | +0.42 |
| EVBETA-1 H1 | recent | 660 | +0.133 | +0.078 | +0.54 | 2.44 | -0.409 | +0.91 |
| EVBETA-1 S1 (T+90) | development | 2,610 | -0.004 | -0.060 | -2.03 | -0.07 | -0.506 | -0.14 |
| EVBETA-1 S1 | validation | 1,366 | +0.024 | -0.038 | -0.77 | 0.39 | -0.520 | +0.49 |
| EVBETA-1 S1 | recent | 664 | +0.055 | +0.000 | +0.00 | 1.00 | -0.485 | +0.51 |

| arm | dev sub-periods net (2010-12 / 2013-15 / 2016-18) | val MDE bp | L0 | book admission | recent net > 0 | corr EOM-1 | Holm p (dev, secondaries) |
|---|---|---:|---|---|---|---:|---:|
| XFLOW-1 H1 | -0.077 / -0.067 / -0.085 | 0.016 | fail | no | no | +0.01 | - |
| XFLOW-1 S1 | -0.046 / -0.048 / -0.080 | 0.024 | fail | no | no | +0.03 | < 1e-6 (a loss) |
| XFLOW-1 S2 | -0.124 / -0.094 / -0.096 | 0.028 | fail | no | no | +0.05 | < 1e-6 (a loss) |
| EVBETA-1 H1 | -0.067 / +0.060 / -0.162 | 0.105 | fail | no | yes | -0.01 | - |
| EVBETA-1 S1 | -0.125 / -0.008 / -0.078 | 0.065 | fail | no | yes | -0.00 | 0.042 (a loss) |

Holm p values are two-sided (ruling 9); every small one comes from a negative t, so no secondary is
significant in the card's favour.

**XFLOW-1.** The fade is real before costs in development (gross +0.026 bp a basket, gross daily t
4.7; S1 +0.044, t 5.0) and decays to zero by 2023-2024, but it is a twentieth to a half of the round
trip of two or three legs. Net is negative in every development and validation year (H1 -0.05 to
-0.13 bp a trade). Charging the neighbour legs at their DV01 share only (information) leaves H1 at
-0.054 bp in development. Net by entry block (information) is negative in all three blocks of every
window. Hit rate about 0.30. Most trades trigger on the outer roots (ZT and UB 1,558 of 3,103 in
development), where the hedge has only one leg.

**EVBETA-1.** No end-of-day catch-up toward the past-40-event beta: development gross +0.002 bp per
weighted pair trade (t 0.03), validation +0.036, recent +0.133 (t 0.9, 2.4x the round trip). Per-year
H1 net ranges from -0.36 (2018) and -0.30 (2022) to +0.45 (2015); development fails the L0 gate on
every rule. The 90-minute exit is no better (development t -2.0 net).

**Verdict (screen B): both cards fail L0 on H1 and are not book candidates.** XFLOW-1 fails on gross
(0.25x the round trip; the card's own stop: per-bet gross needed about 0.3 bp). EVBETA-1 fails on gross
and t; its recent-window positive net is not supported by development or validation.
