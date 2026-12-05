# SUP-1 · Ex-Fed duration supply and the ZT-ZN curve (DV01-neutral, monthly): pre-registration

Written by Claude on 2026-12-04, before any supply statistic was computed (only the downloaded
files' row counts per security class and spans were looked at). Changes after this point go under
"Amendments" with a date and a reason; the original text stays.

Category: Supply › Ex-Fed duration supply (book E: a month). Study level **L1** (`PROCESS.md`
section 1; candidate card 29 in `QUEUE_proposal_2026-12-04b.md`), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: SUP-1 / supply.ex_fed_duration_supply / v1
lineage:        Greenwood and Vayanos, "Bond Supply and Excess Bond Returns", RFS 27(3), 2014: the
                maturity-weighted supply of Treasury debt (to GDP) predicts higher long-bond excess
                returns at a one-year horizon, 1952-2007 (a one-sd rise: +259 bp a year on the long
                bond), stronger at longer maturities. Fed holdings were small then and ignored; here
                they are netted out. Refunding-surprise studies (Hartley and Rigon, Hoover 2026) find
                impact effects of supply on the 10-year minus 3-month spread.
mechanism:      Arbitrageurs with limited risk capacity must absorb the duration that private
                investors hold; more duration to absorb raises the term premium per unit of duration,
                and the long end earns it over the following months.
question:       Does a DV01-neutral long-ZN/short-ZT position sized by the 12-month change in privately
                held duration supply (ten-year equivalents net of SOMA, to GDP), held a month, earn
                money after the desk's cost after 2010, and more than the static curve position and
                the same rule on gross supply?
target:         H1 (decides). Monthly P&L in yield bp per unit (USD 3k DV01 per leg), and USD.
inputs+latency: MSPD by CUSIP (month m published about the fourth business day of month m + 1);
                SOMA by CUSIP (weekly, Wednesday as-of, published the Thursday after); nominal GDP
                (quarter usable from the end of the second month after it ends); GSW curve rows
                (usable from available_at); ZT, ZF, ZN, ZB 1-minute bars (15:00 marks).
universe/time:  month ends 2010-06 .. 2026-10; supply history from 2003-07 (SOMA by CUSIP starts).
landing shape:  book E, one decision a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN), 11.5
   (ZB); rolls at 15:00 on the session before the front switches.
2. **Decision.** 15:00 New York on the last trading session of each month m; hold to the next
   decision. At decision m the latest MSPD is month m − 1's (published early in month m).
3. **Securities.** Every fixed-coupon marketable note and bond in MSPD table 3 at the month end
   m − 1 (nominal "Notes" and "Bonds"; bills, FRNs and TIPS excluded from H1), with its outstanding
   amount, minus the SOMA par of the same CUSIP on the last SOMA as-of date on or before that month
   end (zero if absent).
4. **Durations.** Each security's modified duration at month end m − 1 from its coupon, maturity
   and the latest GSW zero curve usable at decision m (yield-to-maturity priced off the curve;
   semiannual coupons); the 10-year par duration from the GSW 10-year par yield.
5. **Supply.** TYE_{m−1} = Σ private par × duration / (10-year par duration), in USD; ratio
   R_{m−1} = TYE / (annualised nominal GDP of the latest quarter usable at decision m).
6. **Signal.** X_m = R_{m−1} − R_{m−13} (the 12-month change); z_m = X_m / (standard deviation of X
   over earlier decisions, from the first available X, 2004-07), at least 36 earlier values.
7. **H1.** Target w_m = clip(z_m, −1, 1) units; one unit = long ZN USD 3k DV01 and short ZT USD 3k
   DV01 (fast growth of private duration supply: long the long end against the front). Trade to the
   target only when |w − w_held| ≥ 0.25. P&L = w × (ZN yield-bp return − ZT yield-bp return).
8. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01, both legs: a
   change of |Δw| pays 2|Δw| orders; a roll of either leg pays 2|w| orders for that leg. **Stress
   (`tick-v1`):** one tick + USD 2.50 per contract per round trip, both legs.

## 2. Windows (`configs/holdouts.toml`, `[sup1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

All after the paper's 1952-2007 sample. Data: `data/studies/sup1` (reader `ustalpha.studies.sup1`,
built by `scripts/study_extract_sup1.py` from `scripts/fetch_supply.py` and `scripts/fetch_macro.py`):
the CARRY-1 extract copied unchanged plus a monthly supply table (decisions before 2023) with TYE and
R for nominal coupons gross and net of SOMA, the bill and coupon totals, and counts.

**Prior exposure, stated now.** EOM-1's holdout read ZN month-end prices; HLW-1, CARRY-1 and POL-1
(round 1 running) read ZT-ZN curve marks before 2023 for other signals; INV-1 read ZN marks after
coupon settlements. No supply-conditioned statistic was ever computed.

## 3. Statistics

Per window: months, mean |w|, share long-curve / short-curve, turnover, mean monthly gross and net (bp
per unit), NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, best and worst month
and the mean without each, leave-one-year-out t range, the stress, USD per month at one unit; by year.

**Benchmarks (reported, not tests).** (a) Zero. (b) The static long-ZN/short-ZT position at the
development mean |w|; H1 minus (b) with its NW t. (c) The same rule on gross supply (no SOMA
netting); H1 minus (c) with its NW t. **Diagnostics:** the correlation of the H1 position with POL-1's
(rebuilt from its README; if above 0.5 in development they are merged before any holdout); the share of
X from SOMA changes versus issuance; by year, the share of months ZT moved less than 1 bp.

## 4. Power, written down now

About 100 development months but only 4-5 supply regimes (QE2, the Twist, QE3, the 2015-2018 issuance
rise with QT1). A DV01-neutral ZT-ZN position has monthly noise of about 12 bp; t ≥ 1.5 needs about
1.8 bp a month at |w| = 1 (annual Sharpe about 0.55). The paper reports a one-year effect in return
units; the monthly per-DV01 effect is unknown. Under-powered, and announced QE and issuance paths may
be priced in advance.

## 5. Secondary family (development only; every variant counted; Holm)

1. ZN outright (the paper's own target): w units of ZN long.
2. The level: z = (R − expanding mean of R) / expanding sd instead of the 12-month change.
3. The bill share of privately held marketable debt (bills / (bills + nominal coupons), net of SOMA)
   as the signal, with the opposite sign (more bills, fewer coupons: short the curve).
4. The ZF-ZB curve (long ZB, short ZF, USD 3k DV01 per leg).
5. Gross supply (no SOMA netting) as the signal (this is benchmark c; counted here once).

5 tests. Reported, not counted: the stress, by year, benchmarks a and b, the diagnostics.

## 6. Expectations written down now

QE2, the Twist and QE3 (2010-2014) cut private duration supply while issuance rose, so X was low or
negative then and H1 short the curve while the curve flattened in 2011-2012 (good) and steepened in
2013 (bad). 2015-2018 issuance and QT1 raised private supply while the curve flattened: H1 long the
curve in a flattening, which works against it. 2020 QE cut supply; 2022 QT raised it while the curve
inverted. A negative development result is plausible.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[sup1]` before any study; Codex builds the extract (`research/briefs/sup1_data_codex.md`); Claude
and Codex study it alone from `research/briefs/signal_sup1_study.md`; review; FINAL,
`decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-04, before any study; no supply statistic was computed)

The extract (`research/data_reports/sup1_supply.md`) prices durations off the latest GSW curve usable
at the MSPD publication time (about the fourth business day of month m), not at the decision at the
end of month m. The curve is then up to about four weeks older than section 1.4 says; it is causal,
and durations move little within a month. Accepted as built. The table is `supply()`: columns
`ratio_private` (H1), `ratio_gross` (benchmark c, secondary 5), `bills_private` and
`coupons_private_par` (secondary 3), each row usable from `mspd_published`.
