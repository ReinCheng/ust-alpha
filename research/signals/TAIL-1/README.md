# TAIL-1 · Equity left-tail risk and next-month Treasury returns (ZN): pre-registration

Written by Claude on 2026-12-04, before the ES option panel was built and before any ES option value
or tail statistic was seen. Changes after this point go under "Amendments" with a date and a reason;
the original text stays. The panel's estimator, filters and quality rules are fixed in Codex's data
report (`research/data_reports/es_option_tail.md`) before any study reads the panel.

Category: Cross-asset › Equity tail risk (book E: a month). Study level **L1** (`PROCESS.md`
section 1; candidate card 22 in `QUEUE_proposal_2026-12-04.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: TAIL-1 / cross_asset.equity_tail_risk / v1
lineage:        Rubin and Ruzzi, "Equity Tail Risk in the Treasury Bond Market" (working paper,
                arXiv 2007.05933, Bank of Italy Temi 1311, 2020): monthly 1996-2018, the S&P 500
                option-implied left jump tail variation (LJV) of Bollerslev, Todorov and Xu (JFE
                118(1), 2015) predicts higher Treasury excess returns at every maturity, in and out
                of sample (2007-2018), beyond curve factors and Cieslak-Povala.
mechanism:      When investors price equity crash risk, they also demand safe assets and accept that
                bonds earn more later; or the tail-risk premium compensates bond holders for
                flight-to-quality reversals.
question:       Does a ZN position sized by the month-end ES option-implied left tail, held a month,
                earn money after the desk's cost after 2010, and more than the same rule on ATM
                implied volatility?
target:         H1 (decides). Monthly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: the month-end ES option tail panel (`es_tail()`: LJV and ATM implied volatility at
                30 days from that day's settlements; usable at the next decision only if the panel
                marks the month end valid); ZN and ZF 1-minute bars (15:00 New York marks).
universe/time:  month ends 2010-06 .. 2026-10.
landing shape:  book E, one decision a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 4.1 (ZF), 6.3 (ZN); rolls at 15:00 on
   the session before the front switches.
2. **Decision.** The last trading session of each month. ES options settle after 15:00 New York, so
   the month-end m measure is used at the **first trading session of month m + 1** at 15:00, and the
   position is held to the 15:00 mark of the first trading session of month m + 2.
3. **Signal.** z = (LJV_m − mean of LJV over earlier valid month ends) / their standard deviation, at
   least 12 earlier valid months; a month end without a valid LJV gives no new signal (the previous
   target is kept for at most one month, then flat).
4. **H1.** Target w = clip(z, −1, 1) units of ZN, one unit USD 3k DV01, long when tail risk is high;
   trade to the target at each decision.
5. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01; |Δw| orders at a
   trade, 2|w| at a roll. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[tail1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (first signal after 12 valid month ends, about mid-2011) |
| validation | 2019-01-01 .. 2022-12-31 | confirm (after the paper's sample) |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: `data/studies/tail1` (reader `ustalpha.studies.tail1`; built by Codex's
`scripts/study_extract_tail1.py`): the CARRY-1 extract copied unchanged plus the monthly ES tail
table for month ends before 2023-01-01. Development lies inside the paper's 1996-2018 sample (and its
2007-2018 out-of-sample window): a pass there is a replication in futures; validation is new.

**Prior exposure, stated now.** EOM-1's holdout read ZN month-end 15:00 prices 2022-07..2026-10;
XMOM-1 used ES returns (not options) before 2023-03; CYCLE-1 (rejected) used month-end ZF. ES options
were never read before this study; no tail-conditioned statistic was ever computed.

## 3. Statistics

Per window: months, mean |w|, share long / short, mean monthly gross and net (bp per unit), NW t
(lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst month and the mean
without each, leave-one-year-out t range, the stress, USD per month at one unit; by year.

**Benchmarks (reported, not tests).** (a) Always long ZN at one unit. (b) The same rule with ATM
implied volatility at 30 days instead of LJV ("tail, not volatility"); H1 minus (b) with its NW t.
**Diagnostics:** correlation of the monthly position with XMOM-1's 12-month ES sign and with
CYCLE-1's z; the trailing 63-session ES-ZN daily return correlation at each decision, by year.

## 4. Power, written down now

About 90 development months after the burn-in. ZN's monthly yield change has a standard deviation of
about 20 bp; t ≥ 1.5 needs an information coefficient of about 0.16 (annual Sharpe about 0.55). The
paper implies a monthly correlation of about 0.2 in a sample that includes 2008; the effect after
2010 is not reported. Under-powered unless the effect has kept most of its size.

## 5. Secondary family (development only; every variant counted; Holm)

1. ZF instead of ZN.
2. Hold from the first trading session to the fourth-last trading session of month m + 1 (no
   overlap with EOM-1's window).
3. The 25-delta put skew at 30 days instead of LJV.
4. Sign only: w = +1 if LJV_m is above the median of earlier valid month ends, else −1.
5. Conditioned on the safe-haven regime: H1's target only when the trailing 63-session correlation
   of daily ES and ZN returns at the decision is negative, else flat.

5 tests. Reported, not counted: the stress, by year, the benchmarks, the diagnostics.

## 6. Expectations written down now

2010-2020 equity selloffs came with bond rallies (negative stock-bond correlation), so high tail risk
and long ZN should line up then; 2021-2022 turned the correlation positive and high tail risk came with
a bond selloff, so validation may be negative. A pass in development is plausible; it would be the
first options-implied cross-asset sleeve, with secondary 5 telling whether it depends on the regime.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file before the
panel is read; Codex builds the panel and extract (`research/briefs/tail1_panel_codex.md`); Claude and
Codex study it alone from `research/briefs/signal_tail1_study.md`; review; FINAL, `decision.json`,
trials, registry, page.

## Amendments

### Amendment 1 (2026-12-04, before any study; no statistic against Treasury returns was computed)

Reason: the data audit (`research/data_reports/es_option_tail.md`) found that the held archive has
no European-style ES outrights; only the American-style quarterly and serial `ES.OPT` series. CME
moved the serial expiries to the European `EW3` series in 2016, so from 2016 only quarterly expiries
are held, and with the 8-45 day window 87 of 198 month ends (and most of validation) have no
expiry. Only coverage counts and the early-exercise check were seen; no LJV level or Treasury
statistic.

1. **Options.** American-style quarterly and serial ES options, priced with Black-76 on settlements;
   the Barone-Adesi-Whaley check bounds the early-exercise effect on the fitted IVs at 0.004 vol
   points (95th percentile, worst year), so no adjustment is made.
2. **Tenor.** The window becomes 8-100 calendar days, so that a quarterly expiry is available at
   every month end. The 30-day value comes from the two expiries bracketing 30 days when both are
   valid (interpolating total variation), else from the single valid expiry nearest to 30 days:
   LJV scaled per calendar day to 30 days, ATM IV and the 25-delta skew held flat in tenor. Each
   month records the tenor used and a flag.
3. **Statistics added.** H1 is also reported (not a test) on the month ends whose chosen expiry is
   8-45 days, and by chosen tenor tercile.
4. Everything else (windows, H1 rule, benchmarks, secondary family, kill criteria) is unchanged.
