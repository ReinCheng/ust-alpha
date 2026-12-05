# OPX-1 · Pinning of ZN to the largest open-interest strike on option expiry days: pre-registration

Written by Claude on 2026-12-05, before any futures return or strike-distance statistic conditioned
on an expiry was computed. What was looked at: the open-interest panel's expiry table and, for the
expiring series on the session before each expiry, row counts, receipt times (`available_at`) and
open-interest sizes; the BLS, FOMC and early-close calendars against expiry dates; the volume-roll
table (which contract is front). No futures price, settlement or bar was read. Changes after this
point go under "Amendments" with a date and a reason; the original text stays.

Category: Volatility and options › Expiry pinning (book A: intraday). Study level **L1**
(`PROCESS.md` section 1; candidate card 31 in `QUEUE_proposal_2026-12-05.md`), on the fast track
(section 2a): Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: OPX-1 / options.expiry_pinning / v1
lineage:        Ni, Pearson and Poteshman, JFE 78(1), 2005 (optioned stocks close near strikes on
                expiry Fridays when market makers are net long options); Golez and Jackwerth, JFE
                106(3), 2012 (S&P 500 futures pulled toward at-the-money strikes on serial expiries,
                1992-2009, through market makers' delta hedging and early exercise); Ni, Pearson,
                Poteshman and White, RFS 34(4), 2021. Gemini Deep Research #18
                (research/lit/gemini_app/options_flows_2026-12-05.md): no study of pinning or dealer
                gamma in CME Treasury options exists, and the dealers' sign is unknown. A transfer.
mechanism:      If dealers are long gamma at a strike with large open interest, delta hedging sells
                rallies and buys dips around it, pulling the futures toward the strike into the
                15:00 ET (14:00 CT) settlement that sets the expiring options' moneyness. If dealers
                are short gamma there, the push is away (Avellaneda-Lipkin anti-pinning).
question:       On ZN option expiry days without a BLS 08:30 release or FOMC statement, does holding
                the option's underlying future toward the largest open-interest strike of the
                expiring series, from 10:00 to the 15:00 settlement, earn money after the desk's
                cost, and more than the same rule toward the nearest small-open-interest strike?
target:         H1 (decides). P&L per trade in yield bp per USD 3k DV01, and USD.
inputs+latency: open interest by strike of the expiring series for the previous session, first
                received value with available_at <= 10:00 ET of the expiry day; the underlying's
                1-minute bars 09:45-15:00 ET; BLS, FOMC and auction calendars (published in advance).
universe/time:  ZN option expiry days 2011-01-01 .. 2026-11-20 (holdout declared, not run).
landing shape:  book A, at most one trade per expiry day: about 12 a year in 2011-2016, 22-34 in
                2017-2022, about 80 from 2025 (own estimate: 60% of eligible days in the band).
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.opx1`).

1. **Option series.** Every ZN option series in the panel `features/v1/zn_option_oi`
   (`research/data_reports/zn_option_oi.md`): OZN quarterly and serial monthly; Friday weeklies
   ZN1, ZN2, ZN4 (from 2011-01-24); Wednesday WY1-WY4 (from 2017-06-05); Monday VY2-VY5 (from
   2023-10-30); Tuesday GY1-GY4 and Thursday HY1-HY3 (from 2025-06-16). Roots ZN3, ZN5, VY1, GY5,
   WY5, HY4, HY5 have no outright definitions and no open interest (data report) and are absent.
   **Groups:** *standard* (OZN quarterly and serial), *Friday* (Friday weeklies), *Monday-Thursday*
   (VY, GY, WY, HY).
2. **Expiry day.** d = a series' `expiry_date` (Chicago date of the last trading day, from the
   definitions; holiday shifts included). The panel never has two ZN series expiring on the same day
   (checked: zero cases 2010-2026); if it ever did, the open interest of series with the same
   underlying would be pooled strike by strike.
3. **Exclusions (fixed now; listed with a reason, never dropped silently).** d is not traded if:
   (a) a BLS 08:30 release falls on d (any row of `configs/events/us_bls_0830_2009_2026.csv`:
   employment situation, CPI, PPI, import prices, ECI); (b) an FOMC statement falls on d (any row of
   `configs/calendars/fomc_events.csv`, scheduled or not); (c) the session closes early (expiry time
   12:00 or 12:15 Chicago in the definitions: 2015-12-24, 2016-03-24, 2018-07-03, 2019-07-03,
   2019-12-24, 2019-12-31, 2024-07-03, 2024-12-24, 2024-12-31, 2025-12-24) or is not a CME session
   (2014-10-03 in the roll table's gap, 2018-12-05 national day of mourning); (d) no open interest
   of the series for the previous session is available by 10:00 (item 5); (e) an entry, decision or
   exit bar is missing (item 7).
4. **Underlying.** U = the dated futures contract named in the series' definition (`underlying`,
   `underlying_id`), which may be neither the front nor the second contract (counted: in development
   U is the volume front on 373 of 385 expiry-underlying pairs, the second on 11, neither on 1). If the
   previous session's rows of the series carry two underlyings (2017-06-14 and 2017-08-16), U is the
   one on more rows, ties the one that is front on d. All prices below are U's 1-minute bars
   (`underlying_1m`), checked against `bars_1m` where U is front or second.
5. **Open interest known at 10:00.** The previous session p = the last trade date before d with
   `futures_session` true (holiday rows that repeat the prior session are skipped; 2020-06-30 has
   no futures settlement in the archive but is a regular session and counts). For each strike K and
   side, use the **first-received** `open_interest` of trade date p if its `available_at` ≤ 10:00:00
   on d. A row received later is unknown (not zero) and its strike-side drops out; the 09:30
   morning resends (`open_interest_last`) are not used by H1. A listed strike without a row is
   unknown. If no row of the series for p is available by 10:00, d is listed, not traded. Counted
   now: for ZN no row of the previous session is late on any eligible expiry day in any window
   (the panel's 0.2% of late ZN rows fall on other days); for ZF (secondary 5) 134 rows are late in
   development and about 15 development expiry days (2011-2017 Friday and 2017 Wednesday weeklies)
   have no row by 10:00.
6. **Pin strike.** OI(K) = call plus put open interest at K (item 5). Candidates: strikes with
   |K − P₀| ≤ 1.0 point and |K − S_p| ≤ 1.5 points, where P₀ = close of U's 09:59 bar (start 09:59,
   end 10:00; fallback the last bar 09:45-09:59) and S_p = U's settlement on p (`future_settle_px`
   of the row; the extract keeps strikes within 1.5 points of it). K* = the candidate with the
   largest OI(K); ties: the one nearer P₀, then the lower strike. OI(K*) = 0 → no trade.
7. **Distance and position.** d* = P₀ − K* (points). Trade only if 1/32 ≤ |d*| ≤ 3/8 point. Position
   −sign(d*) × one unit (USD 3k DV01) of U, opened at the open of U's first bar starting at or after
   10:00:00 (within 10:00-10:14, else listed), closed at the close of U's 14:59 bar (`PROCESS.md`
   section 2b C1; fallback the last bar 14:00-14:59 of the same session and contract, else listed).
   The decision uses only P₀ and open interest known at 10:00; the entry fill is the next price.
8. **Returns.** r = −sign(d*) × 10⁴ × (P_exit − P_entry) / P_entry / D, yield bp per unit, with D = 6.3
   for ZN (4.1 for ZF in secondary 5); positive when U moves toward K*. USD = 3,000 × r.
9. **Costs (decision, `desk-v1`).** Entry: the desk's cost of one order of USD 3k DV01. Exit: **two
   times** that cost. The 14:59 exit sits in the settlement minute, where expiring-option hedges and
   settlement orders crowd one side (card risk; DR#18 puts crossing the spread at both ends at
   2-2.6 times our benchmark); `PROCESS.md` section 3 makes `desk-v1` a floor at event time. Depth
   does not collapse as after an 08:30 release, so the factor is two, not PRE-1's four.
   **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip, plus one extra tick on
   the exit.

## 2. Windows (`configs/holdouts.toml`, `[opx1]`; by expiry date)

| window | dates | ZN expiry sessions (standard / Friday / Mon-Thu) | H1-eligible (standard / Friday / Mon-Thu) | eligible inside EOM E−3..E |
|---|---|---|---|---|
| development | 2011-01-01 .. 2018-12-31 | 383 (96 / 212 / 75) | **202** (92 / 59 / 51) | 52 |
| validation | 2019-01-01 .. 2022-12-31 | 347 (48 / 107 / 192) | **207** (48 / 29 / 130) | 41 |
| holdout | 2023-01-01 .. 2026-11-20 | 572 (46 / 104 / 422) | **419** (45 / 39 / 335) | 71 |

Counted from the panel and the calendars, before any price (exclusions a-c; d removes no ZN day).
Development's Monday-Thursday group is Wednesday weeklies only (2017-06..2018); the holdout's is
Monday 119, Tuesday 54, Wednesday 127, Thursday 35. Events remove 178 of the 383 development
sessions, 153 of them Friday weeklies (93 payroll Fridays); validation 137, holdout 149. Eligible
days by year: 22, 17, 21, 20, 17, 18, 37, 50 (2011-2018); 51, 57, 48, 51 (2019-2022); 56, 93, 134,
136 (2023-2026).

Open interest of the expiring series on the previous session (ZN, eligible days, medians, contracts):

| window | group | series OI | largest strike OI | largest strike share | strikes with a row |
|---|---|---:|---:|---:|---:|
| development | standard | 1,244,551 | 116,891 | 9.6% | 55 |
| development | Friday | 87,242 | 15,776 | 21.4% | 14 |
| development | Mon-Thu | 29,164 | 6,810 | 22.4% | 16 |
| validation | standard | 1,791,023 | 126,973 | 8.4% | 120 |
| validation | Friday | 206,236 | 27,635 | 13.5% | 53 |
| validation | Mon-Thu | 31,387 | 6,093 | 19.5% | 29 |
| holdout | standard | 1,958,997 | 162,191 | 7.9% | 103 |
| holdout | Friday | 405,724 | 51,243 | 13.2% | 46 |
| holdout | Mon-Thu | 66,811 | 14,312 | 20.5% | 27 |

(Eligible days before exclusion 3c; all strikes of the series, not only those near the price; the
share is of the whole series.)

Data: `data/studies/opx1` (reader `ustalpha.studies.opx1`, built by `scripts/study_extract_opx1.py`):
the CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions before 2023); `option_oi`
for ZN and ZF series expiring before 2023, trade dates in the 14 calendar days before expiry (never
the expiry date), strikes within 1.5 points of that day's underlying settlement, first and last
values with receipt times, no option settlements; `expiries`; `underlying_1m` (each series' own
underlying, 09:00-15:30, expiry session and 16 days after); the BLS, FOMC and auction calendars
before 2023. Nothing dated, received or expiring on or after 2023-01-01 is in it.

**Prior exposure, stated now.** The panel build and this pre-registration counted expiry days,
receipt times and open-interest sizes only. VOL-1 read month-end option settlements to 2022
(implied skew, not open interest). SEAS-1's holdout read 14:30-15:00 ZN prices of 2023-2026 and
EOM-1's holdout ZN 15:00 marks of month-end days 2022-07..2026-10, both including expiry afternoons;
OFI-1's holdout read ZN and ZF flow 2023-01..2025-07 in US hours; SEAS-2 and CRV-1 read every clock
hour to 2022 unconditionally. No expiry- or strike-conditioned statistic was ever computed.

## 3. Statistics

Per window: eligible days, trades, share long, mean gross and net per trade (bp), NW t on the series
of traded expiry days in date order (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe (trades
per year), hit rate, best and worst trade and the mean without each, leave-one-year-out t range,
the stress, USD per trade and per year; by year; by group (standard, Friday, Monday-Thursday);
long and short trades separately; the listed exclusions with reasons.

**Benchmarks.** (a) Zero. (b) **The identifying test** (decides, section 7): the same rule toward
K_s = the candidate strike (item 6) nearest P₀ among those whose OI(K) is in the bottom third of
the candidates' OI (ties: lower OI, then lower strike; K_s ≠ K*), with the same band, clock and
costs. Reported: H1 − (b) on the daily series of eligible days (zero where a rule does not trade),
with NW t, and both rules on the days where both trade. (c) Non-expiry days: for each H1 trade, the
same K*, U, band, clock and costs on the first two sessions after d (within 16 calendar days) that
are not an expiry day of any ZN series and not excluded by item 3a-c; the mean over those found.

**Diagnostics (reported, not counted, not used to choose a rule).**
1. **Contrary-instruction split.** Standard and Friday series take their moneyness from the 15:00
   settlement and allow contrary instructions until 17:30 CT; Monday-Thursday weeklies stop trading
   at 14:00 CT with no contrary instructions (DR#18, CBOT Chapter 19A, not checked by Claude). H1
   and (b) by group: a pin built on pin-risk management should be stronger in standard and Friday
   series; plain gamma hedging should show in both.
2. **Month-end confounder.** Expiry days inside EOM-1's window (E−3..E, the last four sessions of
   the month: EOM-1 enters at the 15:00 mark of E−3 and holds to E; standard expiries fall on the
   last Friday at least two business days before the month's last business day) against outside:
   H1, (b), and long and short trades separately inside and outside. A month-end duration bid helps
   H1's longs and hurts its shorts; the long-short split shows it.
3. **Sign test.** H1 is one-sided, but the result is reported two-sided: share of trades whose
   |P_exit − K*| is below |P₀ − K*| against the same share for (b) (binomial), and the mean change
   in |P − K*| in points. A development NW t ≤ −1.5 with H1 − (b) < 0 is evidence of a push **away**
   from K* (dealers short gamma); a rule in that direction would be a new registration with its own
   windows, not a variant here.
4. FOMC minutes days (14:00 release inside the hold) and Treasury auction days (13:00 results) apart;
   standard expiries in the week of the quarterly futures roll apart.
5. How often K* changes if `open_interest_last` with `last_changed_at` ≤ 10:00 replaces the first
   value; days where |P₀ − S_p| > 0.5 point (candidate set cut by the 1.5-point extract band).
6. DR#18's dominance subset: OI(K*) ≥ 50,000 and ≥ 2.5 × the median OI of the four strikes on each
   side; and H1 by tercile of OI(K*) / series OI (terciles from earlier days only).
7. Daily correlation with EOM-1 and OFI-1b positions on expiry days (portfolio fit).

## 4. Power, written down now

H1-eligible days: development 202, validation 207, holdout 419 (section 2). The share inside the
distance band cannot be counted without prices; with the card's own estimate of 60% (not checked),
trades are about 121, 124 and 251. Noise of ZN from 10:00 to 15:00: about 2.5 bp (own estimate).
Smallest mean net that reaches NW t = 1.5 in development: 1.5 × 2.5 / √121 ≈ **0.34 bp a trade**
(holdout: t ≥ 1.0 at about 0.16 bp). The transferred equity literature implies about 0.2-0.45 bp
gross (a pull of 10-20% of a typical 0.15-point distance); the cost is about 0.15 bp a trade with
the doubled exit; DR#18's own calibration expects 0.25-0.50 bp gross on far fewer days. The event
exclusion halves development (secondary 3 restores those days at higher noise: about 228 trades).
Development can detect only an effect at the top of the literature's range: **L1**. A null is the
likely outcome and is itself the first Treasury answer on expiry pinning.

## 5. Secondary family (development only; every variant counted; Holm)

1. Entry at the open of the 12:00 bar, decision price the close of the 11:59 bar (pinning
   concentrates late); exit unchanged.
2. Size by open interest: x = the series' OI within 0.5 point of P₀ / V20, V20 = mean daily volume
   (contracts, all hours) of the ZN front over the 20 sessions ending at p; w = x / median of x
   over at least 20 earlier eligible expiries (expanding, strictly earlier; 2010 expiries are
   burn-in), clipped to [0.25, 2] units; costs scale with |w|.
3. Event days included (exclusions 3a-b dropped; 3c-e kept).
4. Standard series only (OZN quarterly and serial: largest open interest).
5. ZF on ZF option expiries (OZF, ZF1/ZF2/ZF4, WF; same point bands, D = 4.1, ZF underlying).
6. K* = the candidate strike with the largest increase in OI(K) over the five futures sessions to
   p (a strike without a row five sessions earlier drops out, unless the series had no rows then,
   when its increase is its level); positive increases only.

6 tests. Reported, not counted: the stress, by year, by group, the benchmarks, the diagnostics.

## 6. Expectations written down now

The dealers' sign in Treasury options is unknown: OTC rate-option dealers were net short options in
the 1990s (Kambhu 1998), event-straddle buying leaves dealers short, and listed open interest is an
unsigned slice of dealer books that are hedged across swaptions, MBS and cash (DR#18). Treasury
futures are deep and releases move ZN across 0.25-point strikes. Expected: H1 near zero, (b) near
zero, a weak pin at most in the standard group, and month-end days noisy. The holdout is the
best-powered window (daily weeklies from 2025); it is declared and unspent.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per trade ≤ 0, or NW t < 1.5 → reject.
2. **Identifying test (development):** H1 − (b) ≤ 0 on the daily series → reject (the card's
   falsifier: no gain over the small-open-interest strike means round-number attraction or noise,
   not hedging flow).
3. **Validation:** mean net per trade ≤ 0 → reject.
4. **Confounder:** if 1-3 pass but the development mean net of expiry days outside E−3..E is ≤ 0, or
   the mean net of long or of short trades is ≤ 0, the verdict is at most `watch` (a month-end or
   duration drift, not a pin).
5. **L1 → L2:** if 1-3 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0 and H1 − (b) > 0, else
   `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b; costs, section 3):
this file and `[opx1]` before any study; Claude and Codex study it alone from
`research/briefs/signal_opx1_study.md`; review; FINAL, `decision.json`, trials, registry, page.

## Amendments

None.
