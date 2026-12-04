# COI-1 · Commodity open-interest growth and next-month Treasury returns (ZN): pre-registration

Written by Claude on 2026-12-04, before any open-interest statistic was computed (only the CFTC
file's codes, first and last report dates and row counts per code were looked at). Changes after
this point go under "Amendments" with a date and a reason; the original text stays.

Category: Cross-asset › Commodity hedging demand (book E: a month). Study level **L1** (`PROCESS.md`
section 1; candidate card 27 in `QUEUE_proposal_2026-12-04b.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: COI-1 / cross_asset.commodity_open_interest / v1
lineage:        Hong and Yogo, "What Does Futures Market Interest Tell Us about the Macroeconomy
                and Asset Prices?", JFE 105(3), 2012 (NBER WP 16712): monthly 1966-2008, 12-month
                growth of commodity futures open interest predicts lower 10-year Treasury excess
                returns (standardised -0.32, HC t -3.11, Table 7) and drives out commodity returns.
mechanism:      Producers and users hedge more ahead of stronger activity and inflation; rising
                open interest is an early reading of that demand, before it shows in prices and
                yields.
question:       Does a ZN position against commodity open-interest growth, held a month, earn
                money after the desk's cost after 2010, and more than the same rule on 12-month
                commodity returns?
target:         H1 (decides). Monthly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: CFTC legacy futures-only open interest (as of Tuesday, released the Friday after at
                15:30 New York; usable only from then); CME daily statistics (secondary 3,
                `store.stats_asof` publication times); commodity front-contract 1-minute bars
                (benchmark b); ZT, ZF, ZN 1-minute bars (15:00 marks).
universe/time:  month ends 2010-06 .. 2026-10; signal burn-in from 1990.
landing shape:  book E, one decision a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN); rolls
   at 15:00 on the session before the front switches.
2. **Decision.** 15:00 New York on the last trading session of each month (decision t); hold to the
   next decision.
3. **Universe.** Four sectors, as in the paper: energy CL, HO, RB, NG; metals GC, SI, HG, PL, PA;
   agriculture ZC, ZS, ZW, KE, ZL, ZM, ZO; livestock LE, HE, GF (CFTC contract market codes in the
   extract's manifest; a root enters once it has 13 months of reports; predecessor codes are joined
   only where the CFTC names the same contract, and every join is listed).
4. **Growth.** OI_{c,t} = the open interest (all, contracts) of root c in the latest CFTC report
   released before decision t. Monthly growth x_{c,t} = log(OI_{c,t} / OI_{c,t−1}). Sector growth =
   the median over its roots with both values; overall growth = the mean of the sectors present;
   g_t = the mean of overall growth over the last 12 decisions (the 12-month geometric average).
5. **Signal.** z_t = (g_t − mean of g over earlier decisions from 1991) / their standard deviation,
   at least 60 earlier decisions.
6. **H1.** Target w_t = clip(−z_t, −1, 1) units of ZN (one unit = USD 3k DV01; positive = long; short
   when open interest grows fast); trade to the target only when |w_t − w_held| ≥ 0.25.
7. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01; |Δw| orders at a
   trade, 2|w| at a roll. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[coi1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

All after the paper's 1966-2008 sample. Data: `data/studies/coi1` (reader `ustalpha.studies.coi1`,
built by `scripts/study_extract_coi1.py` from `scripts/fetch_cftc_cot.py` and the CME statistics):
the CARRY-1 extract copied unchanged, a monthly table of per-root CFTC open interest (decisions
before 2023), the CME daily open interest per root to 2022-12-31, and the commodity front-contract
month-end marks to 2022-12-31.

**Prior exposure, stated now.** EOM-1's holdout read ZN month-end 15:00 prices 2022-07..2026-10;
XA-1 read CL and GC 1-minute bars before 2023 (a 5-minute lead-lag); CYCLE-1 and INTL-1 (both
rejected) read yield level and spread signals before 2023. No open-interest statistic of any market
was computed in any year.

## 3. Statistics

Per window: months, mean |w|, share long / short, turnover, mean monthly gross and net (bp per unit),
NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst month and the
mean without each, leave-one-year-out t range, the stress, USD per month at one unit; by year.

**Benchmarks (reported, not tests).** (a) Always long ZN at the development mean |w|. (b) The same
rule on the 12-month commodity return (the mean over sectors of the sector-median 12-month
front-contract log return, from CME bars; z with at least 12 earlier months, so it starts later than
H1); H1 minus (b) with its NW t on common months. **Diagnostics:** the correlation of w with INTL-1-
and CYCLE-1-style level signals (the GSW 10-year minus its expanding mean); the overlap of CFTC and CME
monthly growth 2010-2022 (correlation of x per root, of g overall).

## 4. Power, written down now

About 100 development months, but g is a 12-month average, so about 8-12 independent spells. ZN's
monthly yield change has a standard deviation of about 20 bp; t ≥ 1.5 needs an information
coefficient of about 0.16 (annual Sharpe about 0.55). The paper implies about 0.14 in-sample with
heteroskedasticity-consistent (not HAC) errors on a smoothed predictor: below the floor before any
decay. Under-powered; a pass would need the effect to have grown.

## 5. Secondary family (development only; every variant counted; Holm)

1. Treasury futures open interest (ZT, ZF, ZN, ZB, UB from 2010; the median of their growth)
   instead of commodities (the paper's Table 9).
2. ZT instead of ZN.
3. CME daily statistics open interest (all expiries, `stats_asof` before the decision) instead of
   CFTC, from 2010-06 (expanding statistics seeded with the CFTC series through 2010-05).
4. Open interest and commodity return together: w = clip(−(z_t + z_ret,t) / 2, −1, 1), from the
   first month both exist.
5. ZF instead of ZN.
6. Energy and metals sectors only.

6 tests. Reported, not counted: the stress, by year, the benchmarks, the diagnostics.

## 6. Expectations written down now

Commodity open interest rose fast in 2010-2011 and 2021-2022 and fell or stalled in 2014-2016 and
2020. H1 should then be short ZN in 2021-2022 (a good validation outcome) and long in 2015-2016; in
development the long periods of falling yields (2010-2012, 2014-2016) decide it. Index investing
after 2004 may have changed what open interest measures; the paper's sample ends in 2008.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[coi1]` before any study; Codex builds the extract (`research/briefs/coi1_vvr1_data_codex.md`);
Claude and Codex study it alone from `research/briefs/signal_coi1_study.md`; review; FINAL,
`decision.json`, trials, registry, page.

## Amendments
