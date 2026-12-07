# XMOM-1 · Equity-to-bond cross-asset momentum in Treasury futures: pre-registration

Written by Claude on 2026-12-03, before any return of ZF or ZN conditioned on past ES returns was
computed by this project. Nothing from the extract was read for this purpose. Changes after this
point go under "Amendments" with a date and a reason; the original text stays.

Category: Cross-asset › Equity-to-bond (book E: one month).

```
name / family / version: XMOM-1 / cross_asset.equity_bond_tsmom / v1
lineage:        Pitkäjärvi, Suominen and Vaittinen, "Cross-asset signals and time series
                momentum", JFE 136(1), 2020, 63-85 (20 countries, Jan 1980-Dec 2016, monthly;
                XTSMOM Sharpe 0.89 vs TSMOM 0.61, 45% higher; 19 of 20 countries; alpha over TSMOM
                0.25%/month, t 3.16; no US bond-leg figure in the paper). Notes, checked against
                the full text: research/lit/xmom1_psv_2020.md. Proposal:
                research/signals/QUEUE_proposal_2026-12-03.md section 18.
mechanism:      Slow-moving capital across asset classes: after strong equity years money leaves
                bonds and rate expectations rise slowly, so past equity returns predict bond
                returns with a negative sign; own-bond trends add time-series momentum.
question:       Do the paper's bond-leg rule, or its equity-only part, earn money in CME Treasury
                futures after the desk's cost, out of sample?
target:         H1 (decides). Monthly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: ES, ZF and ZN 1-minute bars; signals use the 14:55 New York marks (the close of the
                14:54 bar); trades fill at the 15:00 New York mark (open of the 15:00 bar).
universe/time:  months 2011-06 .. 2026-11 (the first decision needs 12 months of history).
landing shape:  book E, one decision a month, often flat (H1) or always in (H1b).
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks.** For each root the extract's volume front (as in SEAS-1 and REB-1); a month-end mark is
   the 14:55 bar close (signal) or the 15:00 bar open (fill) on the last Treasury Globex session of
   the calendar month. Returns never cross a roll: a k-month return is the product of the
   front-contract returns between consecutive month-end marks, each computed inside one contract
   (if the front switches inside a month, that month's return is chained at the 15:00 mark of the
   last session before the switch, in the old contract up to it and the new one after it).
2. **Excess return.** Futures returns are already excess of funding; no bill rate is subtracted.
   R_X(k) is X's cumulative return over the last k months to the signal mark.
3. **H1 (the paper's bond leg, §4.2; decides the status).** At each month-end decision:
   long ZF if R_ZF(12) > 0 and R_ES(12) < 0; short ZF if R_ZF(12) < 0 and R_ES(12) > 0; flat
   otherwise. Hold to the next month-end 15:00 mark.
4. **H1b (equity only; Table 1 Panel B).** Long ZF if R_ES(12) < 0, short if R_ES(12) > 0.
5. **H1c (long only).** Long ZF if R_ES(12) < 0, flat otherwise.
6. **Benchmark (reported, not a test).** TSMOM: long ZF if R_ZF(12) > 0, short otherwise; and
   buy-and-hold ZF. The paper's headline is H1 against TSMOM: report H1 minus TSMOM monthly, with NW t.
7. **Instrument and size.** ZF (closest to the paper's five-year index), USD 3k DV01 per order when
   active. P&L in yield bp = price return × 10⁴ / 4.1 (the project's fixed ZF duration).
8. **Costs (decision).** The desk's all-in cost per order at USD 3k DV01 (ZF): a position change
   costs one order per contract traded (flat to long: one; long to short: two), a roll of an open
   position two. **Stress:** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[xmom1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (first decision 2011-06) |
| validation | 2019-01-01 .. 2023-03-17 | confirm |
| holdout | 2023-03-20 .. 2026-11-20 | run once, by Claude |

**Data.** XMOM-1 uses the REB-1 study extract unchanged (`data/studies/reb1`, reader
`ustalpha.studies.xmom1`, which reads it): ES and ZT-UB 1-minute bars of sessions 2010-06-07 ..
2023-03-17; nothing from 2023-03-18 on. The last validation hold (from the February 2023 decision)
ends at the last 15:00 mark in the extract (2023-03-17) and is reported as a short month.
**What the holdout is not blind to:** REB-1 declared the same holdout and never ran it (rejected in
development by Claude and Codex); EOM-1, FOMC-1, SEAS-1 and COMBO-1 holdout runs read some 2023-2026
ZN and UB prices; ES bars from 2023-03-18 on were never read; no equity-conditioned Treasury
statistic of 2023-2026 was ever computed. If REB-1 later passes development in another study, it
needs a forward window (recorded in `[xmom1]`).

## 3. Statistics

Per window: months, months active (long, short), position changes, mean monthly gross and net (bp),
NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe (√12), hit rate, worst and best month and
the mean without each, stress, USD per month and per day (÷ 21) at USD 3k DV01; by year; mean return
in each of the four sign regimes (bond ±, equity ±) as in the paper's Table 1 Panel B; correlation of
monthly net with (a) TSMOM, (b) the monthly change in the 5-year yield, (c) EOM-1's monthly trade.

## 4. Power, written down now

About 90 development months. A five-year future moves about 20 bp of yield a month (standard
deviation). NW t ≥ 1.5 over 90 months needs an annual Sharpe of about 0.55, near twice the paper's
pooled bond Sharpe in the long regime (0.29). H1 is flat in roughly half the months, which lowers the
t further. The test is underpowered: a pass would need the US effect after 2010 to be stronger than
the paper's average across 20 countries.

## 5. Secondary family (development only; every variant counted; Holm)

1. Lookback 1 month (H1 rule). 2. Lookback 3. 3. Lookback 6. 4. Lookback 9. 5. Lookback 24.
6. ZN instead of ZF (duration 6.3). 7. 12-1 momentum (skip the last month in both returns).
8. Weekly decisions (last session of the week) with the 12-month lookback. 9. Position scaled by the
inverse of ZF's trailing 12-month volatility, capped at USD 3k DV01 (cost: |weight| × the 3k order
cost). 10. H1b with the 3-month equity return.
10 tests. Reported, not counted: H1b, H1c (own verdict lines), the benchmarks, the stress, by year,
the regime table.

## 6. Expectations written down now

The US is one of 20 countries and the paper gives no US bond-leg figure. The sample is mostly a bull
market for bonds until 2020, then 2022's selloff with equities also down (H1: own bond negative,
equity negative, flat). The stock-bond correlation turned positive after 2021, which may weaken the
channel. A flat or negative result is the likely outcome; the reason to test it is that it is slow,
calendar-free and should be uncorrelated with FOMC-1, EOM-1 and OFI-1b.

## 7. Kill criteria (fixed now; for H1, and separately for H1b and H1c)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): mean monthly net ≤ 0 → reject; `validated` if NW t ≥
   1.0, else `watch`.
The status of XMOM-1 is H1's. H1b and H1c get their own verdict lines (like FOMC-1 H2); if more than
one reaches the holdout, all that reach it are run once, together, and Holm is reported across them.

## 8. Process

`research/signals/PROCESS.md`: this file and `[xmom1]` before any study reads the extract;
independent studies from one brief (Codex and Claude now; Grok and Antigravity when their quotas
return); review; one improvement round (at most ten variants declared before scoring); one holdout
run by Claude; FINAL, trials, registry, paper and page.

## Amendments

### Amendment 1 (2026-12-06, at close; corrections and roster, no rule change)
From the Fable review (`research/audit/fable_review_2026-12-05/XMOM-1.md`, PASS):
1. **Power comparator (error 1).** Section 4 calls the detectable Sharpe of about 0.55 "near twice
   the paper's pooled bond Sharpe in the long regime (0.29)". The 0.29 is the Sharpe of holding the
   bond in the months when the rule is long; it contains the bond premium. The rule's implied
   bond-leg Sharpe from the paper's Table 1 Panel B is about 0.15, so the gap is nearer four times
   than two, and the null says even less about the paper than this registration stated.
2. **ES return as registered is not measurable in this extract (error 2).** The extract holds one ES
   contract a session, so both studies drop the move between the old contract's last close and the
   new one's first open at each of 52 ES contract changes. Claude's bridged diagnostic flips 7 of 141
   equity signs; H1 stays below the gate (t 0.68 to 0.90) and H1c fails validation under either link.
3. **Roster.** The Grok and Antigravity studies owed under the fast track were cancelled; XMOM-1
   closes on Claude's full study and Codex's partial-coverage study (Codex voids months with a
   missing mark; its H1 validation figure covers 14 months, 13 of them flat).
4. **By-product.** The review's section 4.3 finding (ZF against the ES month in the first session
   after a month end) is not part of XMOM-1; it was registered separately as EMR-1 on 2026-12-06.
