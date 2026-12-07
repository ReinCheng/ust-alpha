# OPS-1 · Official purchase operations and the purchased sector (DV01-neutral futures pair): pre-registration

Written by Claude on 2026-12-05, before any statistic conditioned on an operation was computed (the
downloaded operation files' row counts by year and type were looked at, no price). Changes after this
point go under "Amendments" with a date and a reason; the original text stays.

Category: Supply › Official purchase operations (book B: overnight to intraday). Study level **L1**
(`PROCESS.md` section 1; candidate card 32 in `QUEUE_proposal_2026-12-05.md`), on the fast track
(section 2a): Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: OPS-1 / supply.official_purchase_operations / v1
lineage:        D'Amico and King, "Flow and stock effects of large-scale treasury purchases", JFE
                108(2), 2013: in the 2009 programme the purchased sector's yields fell about 3.5 bp on
                operation days (local supply). D'Amico, Gillet, Schulhofer-Wohl and Seida, NY Fed
                Staff Report 1183 (2026): 2020-2022 operation flow effects work mostly through
                relative prices within and across sectors, strongest in the 2-7 year sector.
mechanism:      A large price-insensitive buyer in one maturity sector on a pre-announced day; dealers
                pre-position and the sector richens against its unpurchased neighbour into the
                operation's close.
question:       Does a DV01-neutral futures pair, long the future whose deliverable sector the Fed buys
                (short when it sells) and short its nearest unpurchased neighbour, held from the 15:00
                mark of the session before to the close of the operation window, earn money after the
                desk's cost after 2010, and more than the same pair on matched non-operation days?
target:         H1 (decides). P&L per pair in yield bp per unit (USD 3k DV01 per leg), and USD.
inputs+latency: the Desk's published operation schedule (date, window, maturity range; known before
                the session before for scheduled programmes; see section 6 for 2020-03); ZT, ZF, ZN,
                TN, ZB, UB 1-minute bars.
universe/time:  operation days 2010-08-01 .. 2022-12-31; holdout on Treasury buybacks 2024-05..2026-11.
landing shape:  book B, about 120 pair-days a year in purchase years, none in others.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Operations.** Rows of the New York Fed's Treasury operation results (`data/ops/fed_tsy_ops.csv`,
   built by `scripts/fetch_ops.py`) with `operationType` "Outright Coupon Purchase" (direction +1)
   or "Outright Coupon Sale" (direction −1) and par accepted ≥ USD 100 million (the Desk's
   small-value test operations are excluded). TIPS, bills, FRNs and agency debt are excluded. The
   window ends at `closeTime` (New York) on `operationDate`; the range is `maturityRangeStart` ..
   `maturityRangeEnd`.
2. **Sector of a future.** For F in ZT, ZF, ZN, TN (from its launch, 2016-01-11), ZB, UB with minimum
   remaining terms m = 1y9m, 4y2m, 6y6m, 9y5m, 15y, 25y: S_F(d) = the first calendar day of the
   delivery month of F's front contract on session d, plus m_F (the shortest deliverable maturity
   under CME rules, a stated approximation of the cheapest to deliver). Operation o **covers** F if
   maturityRangeStart ≤ S_F(d) ≤ maturityRangeEnd.
3. **Purchased futures of a day.** F is purchased on day d if some operation that day covers it and
   every operation that day covering F has the same direction (mixed directions: F is skipped). Its
   exit time is the latest `closeTime` among those operations.
4. **Hedge leg.** For a purchased F, G = the future nearest to F by |m_G − m_F| (ties: the shorter)
   that no operation of day d (either direction) covers. If none, F is skipped that day.
5. **Position.** One unit per purchased F: direction × (long F USD 3k DV01, short G USD 3k DV01).
   Both legs use the contract that is front on session d (`is_front`), for entry and exit.
6. **Marks.** Entry = the 15:00 mark of the session before d (`PROCESS.md` section 2b, C1: close of
   the 14:59 bar, fallback the last bar 14:00-14:59; the session before = the last session with a
   mark). Exit = the close of the 1-minute bar starting one minute before the exit time (fallback:
   the last bar in the 15 minutes before it, same session); no exit bar → listed, not traded.
7. **Returns.** Leg return in yield bp per unit long = −(price bps) / D with D = ZT 1.9, ZF 4.1,
   ZN 6.3, TN 8.4, ZB 13.5, UB 18.5 (CRV-1). Pair P&L = direction × (r_F − r_G).
8. **Costs (decision, `desk-v1`).** Four orders of USD 3k DV01 per pair (two per leg) at the desk's
   cost per order. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip, both legs.

## 2. Windows (`configs/holdouts.toml`, `[ops1]`; by operation date)

| window | dates | use |
|---|---|---|
| development | 2010-08-01 .. 2018-12-31 | design (operations 2010-08..2014-10; none of size 2014-11..2018) |
| validation | 2019-01-01 .. 2022-12-31 | confirm (reinvestment from 2019-08; the 2020-2022 programme) |
| holdout | 2024-05-01 .. 2026-11-20 | Treasury buybacks; declared now, not run at L1 |

**Holdout rule (declared now, before any buyback-day price is read).** Every Treasury buyback of
nominal coupons (`data/ops/tsy_buybacks.csv`: "Liquidity Support" and "Cash Management") with par
accepted > 0. Its `maturity_bucket` ("a to b", in months or years from the operation date) is the
range, its close time the exit; definitions 2-8 otherwise unchanged, direction +1. 2023-01..2024-04
has no Fed coupon operation of size (QT) and is a gap, not a window.

Data: `data/studies/ops1` (reader `ustalpha.studies.ops1`, built by `scripts/study_extract_ops1.py`):
the CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars, all hours, before 2023) plus TN and UB bars on the
same construction, rolls for all six roots, and the Fed Treasury and agency MBS operation tables
before 2023. No buyback row is in the extract.

**Prior exposure, stated now.** AUC-1b's holdout read UB on auction days 2024-08..2026-11 (some
buybacks fall on auction days: they are reported separately in the holdout); SEAS-1's holdout read
14:30-15:00 marks of 2023-2026, which include holdout entry marks; INV-1 read post-settlement ZN
marks before 2023; CRV-1 read curve pairs at decision times before 2023. No operation- or
buyback-conditioned statistic was ever computed.

## 3. Statistics

Per window: operation days, pairs, share of sales, mean gross and net per pair (bp), mean net per day
(sum over the day's pairs) with NW t on the daily series of operation days (lag
max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe (operation days per year), hit rate, best and worst
day and the mean without each, leave-one-year-out t range, the stress, USD per pair and per day; by
year; by purchased future; purchases and sales separately; the overnight part (entry to the close of
the 08:59 bar of day d) and the intraday part (08:59 close to exit) of the pair return.

**Benchmarks (reported, not tests).** (a) Zero. (b) Matched non-operation days: for each traded pair
(F, G, direction, exit clock time) on day d, the same pair with the same entry rule and exit clock on
the dates d − 14, d − 7, d + 7, d + 14 that are sessions with no coupon operation of any size; the mean
over those found. H1 minus (b) per pair with NW t on the daily series. **Diagnostics:** validation
without 2020-03-12..2020-04-30 (schedules then were announced day by day); the correlation of the
daily H1 position with SUP-1's monthly signal by month (both move with QE).

## 4. Power, written down now

Development: about 700 coupon operations on about 600 days, 2010-08..2014-10 (counted from the
operation file by year and type only). A DV01-neutral two-future pair over about 20 hours has a
standard deviation of about 2 bp (own estimate); t ≥ 1.5 needs about 0.12 bp a pair-day. The 2009
security-level estimate is 3.5 bp; futures see a sector through one deliverable bond, so a tenth of
it is the floor tested for. Desk cost is about 0.2 bp a pair.

## 5. Secondary family (development only; every variant counted; Holm)

1. Outright: the purchased future alone (direction × long F, no hedge leg).
2. Entry at the close of the 08:44 bar of day d (no overnight leg).
3. After the operation: the pair from the exit to the 15:00 mark of day d, reversed (does the price
   give back once the buyer is gone?).
4. Size by amount: w = par accepted covering F / (median par accepted of covering operations over the
   previous 60 operation days, at least 20), clipped to [0.25, 2] units.
5. Agency MBS purchases (`fed_ambs_ops.csv`, "Outright TBA Purchase", par accepted ≥ USD 100 million;
   the API starts in late 2013, so development is 2013-12..2018): long ZN short ZF, 15:00 mark of the
   session before to the window close.
6. Purchases only (sales dropped).

6 tests. Reported, not counted: the stress, by year, by future, the benchmarks, the diagnostics.

## 6. Expectations written down now

Operation schedules were published ahead (monthly in 2010-2014 and 2019; tentative calendars in
2020-2022), so dealers may pre-position before the 15:00 mark of the session before: then the
overnight part is empty and the effect, if any, is inside the operation window. In March 2020 the
Desk announced schedules day by day, so the entry may precede the schedule; the diagnostic and
secondary 2 cover it. Futures track one deliverable bond; an operation range that covers the bond's
maturity may still buy mostly on-the-runs. A null is likely; a pass here would be the first official-
flow signal in the library.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per pair ≤ 0, or NW t of the daily net series < 1.5 → reject.
2. **Validation:** mean net per pair ≤ 0 → reject.
3. **Benchmark:** if 1-2 pass but H1 does not exceed benchmark (b) in development, the verdict is at
   most `watch`.
4. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude on buybacks (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else
   `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and `[ops1]`
before any study; Claude and Codex study it alone from `research/briefs/signal_ops1_study.md`; review;
FINAL, `decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-05, after Claude's round-1 study, before Codex's; corrections of wording, no rule change)

1. **Sign in definition 7 (typo).** The P&L of one unit long a future, in yield-bp terms, is
   **+(price bps) / D**: a long gains when the price rises. The minus sign in section 1.7 was a
   wording slip; definition 7's pair formula P&L = direction × (r_F − r_G) is meant with r = the
   long leg's P&L in yield bp. Claude's study applied this reading.
2. **Secondary 4 is not tradable at entry.** Par accepted is published after the operation closes,
   so sizing by it uses information the entry (15:00 the session before) cannot have. Secondary 4
   stays in the family (counted in Holm) but is labelled a diagnostic of size, not a candidate rule;
   a tradable version would use the maximum amount in the published schedule (not in the extract).
   The same holds for the USD 100 million filter of definition 1: it removes the Desk's announced
   small-value test operations, which the schedule labelled in advance.

### Amendment 2 (2026-12-05, after both round-1 studies, before the L2 studies; readings fixed, no rule change)

From the round-1 review (`review_r1.md`), so that the Grok and Antigravity studies read the text the
same way:

1. **Daily series.** The NW t of section 3 is computed on every eligible operation day of the
   window, a day with no tradable pair counting as zero (Codex's reading: 764 development and 405
   validation days). The decision metric, net per pair, is unchanged.
2. **Secondary 4 normaliser.** Size is par accepted divided by the median par accepted of earlier
   operations covering the same future (at least 10 earlier operations; otherwise the pair is not in
   S4). S4 stays a diagnostic (Amendment 1).
3. **08:59 mark.** The overnight / intraday split uses the close of the bar starting 08:59 New York,
   falling back to the last bar starting 08:45-08:58; a pair with neither is left out of the split
   only (not out of H1).
4. **Additional reports (not gates).** H1 without the 18 front-switch pairs, and H1 without
   2020-03-12..2020-04-30.

### Amendment 3 (2026-12-06, after the Fable review, before the L2 studies and before any holdout read; reports added, no rule change)

From the Fable review (`research/audit/fable_review_2026-12-05/OPS-1.md`): nearly all the evidence
comes from one pair (UB against ZB on days the Fed bought the 20-30 year sector). The L2 studies add
three reports (not gates): (1) H1 split by purchased future; (2) the same pairs on days the Fed bought
a different sector (control); (3) the cumulative pair path around the operation close (entry to the
next session's 15:00). After the L2 studies and before the buyback holdout, a round 2 by Claude and
Codex (PROCESS 2a) may choose at most ten variants on development (long-end only, risk-weighted,
with the post-close give-back); the chosen variant and H1 then run in the same single holdout run.
If the holdout is not passed, the long-end rule is kept as a forward watch for the next Fed purchase
programme that covers 20-30 years.

### Amendment 4 (2026-12-06, after the L2 studies and the Grok red team, before round 2 and before any holdout read; the round-2 list is fixed)

Round 2 (Amendment 3) scores, on development only (2010-08..2018-12), the eight variants R1-R8:
R1-R7 exactly as written in `review_l2.md` ("Round 2 under Amendment 3: what to declare"), and

- **R8 clean hedge** (from the red team, `grok_redteam/redteam.md` section 2): H1, except that a
  hedge future whose deliverable basket has at least 25% of its par inside the day's purchase
  ranges is replaced by the nearest future with under 10% inside; pairs with no such future keep
  H1's hedge. Overlap uses the deliverable basket known at entry. **Labelled validation-seen**: the
  red team reported its effect on both windows before this list was written, so R8 can be chosen
  only on development like the others, and its validation number is a veto only.

Selection rule as in `review_l2.md` (highest development daily NW t of desk net with development
`tick-v1` net per pair > 0). Validation can only veto (net per pair ≤ 0 → out). Beside every
variant, round 2 reports, as diagnostics (not gates): the result without the five best development
days, without each development year in turn, and the overnight (15:00 to 08:59) and intraday
(08:59 to 15:00) slices. Every variant is logged and counted with the seven round-1 rules in the
deflated Sharpe. H1 is unchanged. After round 2, the chosen variant gets a blind replication by an
agent that wrote no round-2 code, then the buyback holdout runs H1 and the chosen variant once.
