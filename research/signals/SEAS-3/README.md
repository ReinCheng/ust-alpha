# SEAS-3 · Annual Treasury return cycle (long ZN Sep-Nov, short Mar-May): pre-registration

Written by Claude on 2026-12-05, after the L0 replication (`L0/`, GSW curve 1972-2009, passed) and
before any futures price was read for this study. What was looked at: the L0 results (curve data
before 2010 only), the ZN front-contract session dates and switch dates in
`data/ref/v1/rolls_volume.parquet` (a volume-based reference table, no price), the SEAS-1, SEAS-2
and AUC-2 folders, and `configs/holdouts.toml`. No futures price, yield or return of any date was
read. Changes after this point go under "Amendments" with a date and a reason; the original text
stays.

Category: Calendar and flows › Annual seasonality (book E: weeks to months). Study level **L1**
(`PROCESS.md` section 1; candidate card 38 in `QUEUE_proposal_2026-12-05b.md`), on the fast track
(section 2a): Claude and Codex study development and validation; the holdout is the forward
window (2026-12..2028-11), declared now and absent from the extract. An L1 that passes development and validation may be raised
to L2 (Grok and Antigravity from the same brief; the holdout still unspent).

```
name / family / version: SEAS-3 / calendar.annual_treasury_cycle / v1
                (new family; SEAS-1 is intraday.close_momentum and SEAS-2 intraday.hour_of_day_drift:
                same category, different question, clock and footprint)
lineage:        Kamstra, Kramer and Levi, "Seasonal Variation in Treasury Returns", Critical Finance
                Review 4(1), 45-115, 2015, doi:10.1561/104.00000021 (mean monthly Treasury returns
                vary by more than 80 bp peak to trough, peak October, trough April; tied to a proxy
                for seasonal risk aversion; auction and debt-supply schedules, the FOMC cycle, macro
                seasonals and cross-hedging ruled out). Working-paper sample 1952-2004, 5- to 20-year
                indexes (secondary source; the published sample is unverified). Kamstra, Kramer, Levi
                and Wermers, JFQA 52(1), 2017: mutual-fund flows into safe funds in autumn and risky
                funds in spring. Sources with URLs: L0/README.md.
L0 (done):      GSW 10-year zero, excess returns, long Sep-Nov / short Mar-May: 1972-2003 +52 bp of
                price per active month (about 5 bp of yield; t over years 1.80); 2004-2009 +76 (t
                1.59); with each month's last three days flat, 1972-2003 +31 (t 1.19) and 2004-2009
                +76 (t 2.00). L0/REPORT.md.
mechanism:      Investors' risk aversion rises in autumn and falls in spring; they move toward safe
                assets (Treasuries) in autumn and away in spring, so Treasury returns are higher in
                autumn and lower in spring than their mean.
question:       Does a long-autumn / short-spring ZN rule, flat over every month's last three
                sessions, earn money after the desk's cost after 2010, out of the paper's sample?
target:         H1 (decides). P&L per active month in yield bp per unit (USD 3k DV01), and USD.
inputs+latency: the calendar only (month of the year and the session grid); ZN 15:00 New York marks.
universe/time:  holds 2010-09 .. 2022-11 for development and validation; holdout = the forward
                window 2026-12-01 .. 2028-11-30 (new data only).
landing shape:  book E, six one-month holds a year, two orders each.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.seas3`).

1. **Session grid G.** The CME sessions (`session_date`) on which the ZN contract that is front on
   that session (`is_front` in the bars, `rolls()`) has a C1 mark. **C1 mark** of contract c on
   session s (`PROCESS.md` section 2b): the close of c's 1-minute bar starting 14:59 New York on s;
   fallback, the close of c's last bar starting 14:00-14:58 on s; otherwise no mark. Sessions
   without a ZN mark are not in G and are spanned by the next return. A month's sessions are the G
   sessions whose session date lies in that calendar month.
2. **Hold of month m.** Entry at the C1 mark of the last G session of month m−1 (session a); exit at
   the C1 mark of the fourth-to-last G session of month m (session b). The last three G sessions of
   every month are flat (EOM-1's window).
3. **Position.** +USD 3k DV01 of ZN (long) if m is September, October or November; −USD 3k DV01
   (short) if m is March, April or May; flat in every other month. These six are the **active
   months**.
4. **Contract per hold.** The ZN contract that is front (`is_front`) on the exit session b; both
   marks (at a and at b) are that contract's C1 marks. A return never spans two contracts and no hold
   is rolled inside. In the roll table every ZN front switch of 2010-2022 falls on the first session
   of a quarter's delivery month or in the last three sessions of the month before it, so the front
   on b is the contract traded through each hold (on a it may still be the second contract, which the
   extract carries); if a switch ever fell inside a hold, this definition still decides.
5. **Exclusions** (a hold is dropped and listed with its first reason): (i) a
   `configs/data_quality.csv` row with `action` "exclude", `root` "*" or "ZN", and `schema` "*" or
   "ohlcv-1m" whose dates cover any G session of the hold (a, b]; (ii) the contract of definition 4
   has no C1 mark at a or at b. No other filter (FOMC meetings, auctions and data releases inside a
   hold are part of the calendar return).
6. **Returns.** Yield change Δy = −10^4 (P_b − P_a) / P_a / D (bp) with D_ZN = 6.3 (ZF 4.1, ZB 13.5:
   the fixed durations of CRV-1, AUC-1 and AUC-2). **H1 gross g = −s · Δy** (s = +1 long, −1 short),
   yield bp per unit; USD per hold = 3,000 × g.
7. **Costs (decision, `desk-v1`).** Two orders a hold (in and out), each USD 3k DV01, at the
   extract's per-order cost for ZN: net n = g − 2 c_ZN. **Stress (`tick-v1`):** one tick of the
   contract on the trade date (`instruments`, matched on id, symbol and date) plus USD 2.50 per
   contract per round trip, in price bps at the entry mark, divided by D.
8. **Windows** are assigned by the month of the hold (section 2).

## 2. Windows (`configs/holdouts.toml`, `[seas3]`; by hold month)

| window | dates | active months | use |
|---|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | **51** (Sep-Nov 2010-2018: 27; Mar-May 2011-2018: 24) | design |
| validation | 2019-01-01 .. 2022-12-31 | **24** (4 cycles) | veto only |
| not used | 2023-01-01 .. 2026-11-30 | | unusable (below); never in this study's data |
| holdout (forward) | 2026-12-01 .. 2028-11-30 | 12 (2 cycles: Mar-May and Sep-Nov of 2027 and 2028) | new data only; run once by Claude, only if raised to L2 |

Counts are from the ZN session dates of the roll table (G approximated by those dates; the studies'
G may differ by a session). Holds span 18.6 sessions on average. The first development hold is
September 2010 (entry at the last session of August 2010).

**Why these windows.** The SEAS-1 and SEAS-2(c) holdout runs read 2023-01-01..2026-11-20 (SEAS-1: ZN,
UB and TN prices 14:30-15:00 and the previous 15:00 close, every session; SEAS-2c: UB and ZB
18:00-00:00, every session). 2023-2026 is also the declared, unrun holdout of CARRY-1, HLW-1, FLY-1,
AUC-2 and others, so its ZN marks stay out of any worker extract: 2023-2026 is unusable for SEAS-3,
both as data and as a holdout. The holdout is therefore the forward window, the only fully clean
one, and validation takes all of 2019-2022 (four cycles). A 2021-2022 holdout (two cycles, with
validation 2019-2020) was considered and dropped for power before any futures price was read.

**Prior exposure, stated in full.**

- **No month-of-the-year statistic of Treasury futures returns** was found in the repository
  (searched 2026-12-05 for month-of-year, calendar-month and seasonal breakdowns in every study
  folder). Workers read ZN prices of 2010-2022 for other questions: monthly or weekly ZN/ZF returns
  (XMOM-1, TSM-1, CYCLE-1, HLW-1 and other CARRY-1-extract studies), month-end returns (EOM-1, the
  window this rule leaves flat) and hour-of-day returns (SEAS-2), none split by month of the year.
- **Validation 2019-2022.** EOM-1's holdout run (2022-07..2026-10) read ZN 15:00 marks over each month's
  last three sessions, i.e. exactly the flat gap between this rule's exit mark and its next entry
  mark, for July-December 2022 (a different question; month-end only). Every other 2019-2022 read was
  in development or validation windows of other studies. Claude, who wrote this file, knows the
  public rate path of 2019-2022 (card 38 names the 2020 spring rally and the 2022 autumn selloff as
  common stresses); validation can only veto, so this cannot tune the rule.
- **Holdout (forward).** No data exist yet; nothing is exposed.
- **L0.** The GSW replication read curve rows dated before 2010 only.
- **SEAS-1 and SEAS-2.** Different family (intraday clocks); their holdout window (2023-2026) is not
  used here at all.

## 3. Statistics

Per window (development and validation separately, never pooled): active holds (long, short),
mean gross, cost and net per active month (yield bp and USD at USD 3k DV01), median, standard
deviation, hit rate, NW t of the active-month series in date order (lag max(floor(4(T/100)^(2/9)),
2)), annualised Sharpe (√6 × mean / sd), the annual contrast per cycle (sum of net over the year's
active months) with its mean and t over years, best and worst month and the mean without each,
leave-one-year-out t range, by year, autumn and spring legs separately, the `tick-v1` stress.

**Benchmarks (reported; none is a gate).**

- (a) **Zero.**
- (b) **Always long in the same months.** Long ZN in all six active months on the same holds: the
  unconditional bond premium in those months. H1 = (b) in autumn and −(b) in spring.
- (c) **Placebo, shifted three months.** Long December-February, short June-August, same hold rule.
  (Card 38 named a six-month shift; that is exactly −H1, so it is replaced by the three-month shift,
  which was also the L0 placebo.)
- (d) **Every month long.** The mean net per month of a long ZN hold in all twelve months (the drift
  the long and short legs share).

## 4. Power, written down now

The sd of ZN's yield change over an 18.6-session hold is about 18.5 bp (card 38: about 20 bp a
month). With 51 development holds the standard error is about 2.6 bp: NW t ≥ 1.5 needs a mean of
about **3.9 bp per active month** (minimum detectable mean, 1.5 × 18.5 / √51). Validation (24
holds) has a standard error near 3.8 bp and the forward holdout (12 holds) near 5.3 bp: both are
sign checks.

What the L0 implies for H1 (own arithmetic, stated before any futures data):

- With each month's last three days flat, the GSW 10-year zero earned +31 bp of price per active
  month in 1972-2003 (about 3.1 bp of yield) and +76 (about 7.6 bp) in 2004-2009.
- If the effect is a fixed number of yield bp near 3.1, the expected development t is about 1.2; if
  it scales with yield volatility (10-year zero excess sd 342 bp of price a month in 1972-2009, about
  34 bp of yield, against about 20 bp for ZN after 2010), about 0.7; at the 2004-2009 size, about 2.9.
- So a true effect of the paper's era passes the development gate with probability roughly 20-40%.
  **The study is under-powered (L1).** A fail does not show the cycle is absent; a pass at t near
  1.5 would still need the forward window.

There are about **8.5 annual cycles** in development (9 autumns, 8 springs): the annual-contrast t
has 8 degrees of freedom. Desk cost is about 0.1 bp a hold (two orders at about 0.05 bp, the
rounded public figure), negligible against the effect; the stress (one ZN tick, 1/64 point, about
0.23 bp of yield a round trip with the fee) is not.

## 5. Secondary family (development; validation reported; every variant counted; Holm, one-sided)

1. **Shift one month earlier.** Long August-October, short February-April (the onset of the
   seasonal proxy leads the return peak; in the L0 stronger before 2004, weak after).
2. **Month-end included.** Exit at the C1 mark of the last G session of month m (no flat days); the
   L0 put about 40% of the 1972-2003 contrast in month-end days. Overlaps EOM-1's window; reported
   with its correlation to EOM-1's signed month-end return in the same months.
3. **ZF instead of ZN** (D 4.1).
4. **ZB instead of ZN** (D 13.5). Card 38 named UB; the study extract (CARRY-1 roots) holds ZB, the
   long-end contract with a 2010-2022 history, so ZB stands in for UB.
5. **Long autumn only** (flat in spring).

5 tests. Reported, not counted: the L0 (pre-2010, not a futures test), the benchmarks, the stress,
short spring only, by year.

## 6. Expectations written down now

The L0 found the cycle in 1972-2009, but the shape after 2004 is not the paper's: April and May
were weak as published, while September and October were negative and the autumn gain came from
November 2008. The flat month-end, which the futures rule needs to stay apart from EOM-1, removes
about 40% of the 1972-2003 effect. My prior for development: a positive mean of 1-3 bp per active
month with NW t below 1.5 (reject at L1, the cycle not ruled out). A pass would give the library a
calendar sleeve with near-zero correlation to the event sleeves; a fail ends the seasonality claim
for ZN at this power, and the forward window stays open as the only further test.

## 7. Kill criteria (fixed now; desk cost, USD 3k DV01 per order)

1. **Development:** mean net per active month ≤ 0, or NW t < 1.5 → reject.
2. **Validation:** mean net per active month ≤ 0 → reject.
3. **Stress:** if 1-2 pass but the development mean net under `tick-v1` ≤ 0 → at most `watch`.
4. **Placebo:** if 1-2 pass and benchmark (c) earns a development mean net ≥ H1's → at most `watch`
   (the result is a generic month-of-year pattern, not this cycle).
5. **Holdout (the forward window 2026-12..2028-11; only if raised to L2, after four studies and
   round 2; Claude, once, after 2028-11-30):** mean net ≤ 0 → reject; otherwise `validated` if NW t
   ≥ 1.0, else `watch`. With 12 holds a `validated` needs a mean near 5 bp.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file, `[seas3]`
and a `pending_studies.toml` entry before any study (L1: Claude and Codex; Grok and Antigravity only
if raised to L2); the extract built once by `scripts/study_extract_seas3.py`; Claude and Codex study
it alone from `research/briefs/signal_seas3_study.md`; review; at most ten round-2 variants each,
chosen on development only; FINAL, `decision.json`, trials, registry, page.

## Amendments
