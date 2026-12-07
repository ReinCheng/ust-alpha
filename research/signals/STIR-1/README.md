# STIR-1 · The SOFR-EFFR funding basis in SR1-ZQ futures: pre-registration

Written by Claude on 2026-12-03, before any return of an SR1-ZQ spread was computed by this project.
Looked at so far: the number of SR1 and ZQ settlements per year, and a calendar count of the months
whose last fixing carries into the next month (section 4). Changes after this point go under
"Amendments" with a date and a reason; the original text stays.

Category: Rates and funding › STIR basis (book E: days to a month).

```
name / family / version: STIR-1 / stir.funding_basis / v1
lineage:        Gemini Deep Research #13 (research/lit/gemini_app/stir_basis_2026-12-02.md, rules 1
                and 6, finding 18: no published backtest of SR1-ZQ futures returns); Deep Research
                #10 rule 4 (quarter-end SOFR turn in SR1:ZQ). Cash-market evidence: Anbil, Anderson
                and Senyuz, "Are repo markets fragile? Evidence from September 2019", FEDS 2021-028
                (SOFR minus IOER +15.1 bp at month ends, +6.2 bp mid-month, 2018-2019); Klingler and
                Syrstad, "Life after LIBOR", Journal of Financial Economics 2021 (quarter-end SOFR
                spikes); Copeland, Duffie and Yang, "Reserves were not so ample after all" (repo
                spikes when reserves fall). Citations to be checked before the paper uses them.
mechanism:      SR1 settles on the month's average SOFR, ZQ on the month's average EFFR, both with
                non-business days taking the last business day's rate. SOFR jumps on month ends,
                quarter ends and tax and settlement dates; EFFR barely moves. So the SR1-ZQ price
                spread (= average EFFR minus average SOFR) is a bet on funding pressure. Whoever
                sells funding insurance (long SR1-ZQ: gains when SOFR comes in low against EFFR) may
                earn a premium for carrying the tail of a September 2019; or the market may
                underprice predictable calendar pressure, which would pay the opposite side on
                fixed dates. Which, if either, holds after costs is not known.
question:       Is the SR1-ZQ spread an unbiased forecast of the realized EFFR-SOFR average? Do fixed
                calendar trades on it (the month-end carry-over into the next contract, the
                quarterly tax dates) earn money after costs?
target:         H1-H3 below, each decided separately. P&L in bp of rate per spread (one SR1 and one
                ZQ, USD 41.67 per bp each) and in USD at USD 3k DV01 per leg (72 contracts a leg).
inputs+latency: SR1 and ZQ daily settlements (known at the settlement, about 14:00 Chicago); exchange
                tick sizes from the instrument definitions; daily SOFR and EFFR (published 08:00 and
                09:00 New York the next business day; used only to compute final values after the
                contract month, and to check them against the exchange's final settlements).
universe/time:  SR1 and ZQ contracts for months 2018-05 .. 2026-10 (SR1 listed 2018-05).
landing shape:  book E (a week to a month), STIR; a few trades a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

Data from the study extract (`ustalpha.studies.stir1`, built by `scripts/study_extract_stir1.py`;
nothing after the end of validation, section 2).

1. **Spread.** S_t(m) = P_SR1(m) − P_ZQ(m), the settlement prices of the two contracts of the same
   month m, × 100, in bp. P = 100 − rate, so S = average EFFR − average SOFR priced for month m.
   **Long the spread** = long one SR1, short one ZQ: gains when SOFR comes in low against EFFR.
2. **Final value.** S_final(m) = 100 × (P_SR1 final − P_ZQ final), from the exchange's final
   settlements. Each is also rebuilt from FRED fixings (calendar-day average, non-business days
   taking the previous business day's rate); a contract whose rebuilt and exchange values differ by
   more than 0.5 bp is listed and the exchange value is used.
3. **Business days and inherited days.** Business days are SOFR publication dates. For month m,
   k(m) = the number of calendar days of month m+1 before its first business day; those days take
   month m's last business-day fixing and so belong to SR1(m+1) and ZQ(m+1).
4. **Costs (decision).** Per trade and per leg: one tick of that contract on the entry date (the
   exchange's minimum increment: 0.0025 or 0.005 price points, 0.25 or 0.5 bp) + USD 2.50 per
   contract (0.06 bp). A spread trade pays both legs, held to settlement or not. **Stress:** 1.5
   ticks per leg. CME's SR1-ZQ intercommodity spread may trade at a finer tick; it is reported as a
   secondary cost line only after its tick history is confirmed from CME notices.
5. **Statistics are per trade**, non-overlapping within each hypothesis (one trade per month or per
   event).

### H1 · the basis held to settlement (primary question)

At the settlement on the last trading day of month m−1, **long** S(m) (one SR1(m), one ZQ(m));
hold to final settlement. Excess return = S_final(m) − S_entry(m) in bp. The sign is fixed now:
long is the side that sells funding insurance. A negative mean (the market underprices pressure) is
a finding, not a trade; the opposite sign would need its own pre-registration.

### H2 · the month-end carry-over (Gemini rule 1)

For every month m with k(m) ≥ 1: **short** S(m+1) at the settlement five business days before
month m's last business day; exit at the settlement of the second business day of month m+1 (by
then month m's last fixing, which carries into m+1, is published). P&L = S_entry − S_exit. No
condition on reserves or RRP in the decision rule (they are in the secondary family).

### H3 · the quarterly tax dates (Gemini rule 6)

For each 15 March, 15 April, 15 June, 15 September and 15 December (moved to the next business day if
a holiday): **short** S(m) of that month at the settlement five business days before the date;
exit at the settlement of the business day after it. P&L = S_entry − S_exit. (Gemini lists April,
June, September and December; March is added because corporate taxes and a coupon settlement also
fall on 15 March. Five dates a year.)

## 2. Windows (declared in `configs/holdouts.toml`, section `[stir1]`, by contract month)

| window | contract months | H1 trades | H2 events | H3 events | use |
|---|---|---|---|---|---|
| development | 2018-05 .. 2022-11 | 55 | 18 | 22 | all design work |
| validation | 2022-12 .. 2024-11 | 24 | 7 | 10 | confirm, no re-tuning |
| holdout | 2024-12 .. 2026-10 | 23 | 12 | 10 | run once, by Claude, at the end |

Counts are from the calendar. H1 is assigned by contract month; H2 and H3 by the month of entry
(H2: month m with k(m) ≥ 1), except that an event whose exit falls after the window's last day
belongs to the next window (the November 2024 carry-over exits in December 2024: holdout). The extract removes every SR1 and ZQ settlement
after the last trading day of the validation window (2024-11-29) and every final settlement of a
contract month after 2024-11; SOFR and EFFR are cut at the same date.

**What the holdout is not blind to.** [Corrected 2026-12-06 after the Fable ZQ-1 review: the ZQ-1
holdout was never run (no HOLDOUT.md, script, commit or run log; the ZQ-1 extract stops on 2022-12-30); this sentence first said "the ZQ-1 holdout run read outright ZQ settlements of
2023-2026", which overstated the prior exposure. Claude's round 2 did read SR1-ZQ settlements of 2025-2026 for the price grid only; see `FINAL.md`.] Deep Research #13 describes the 2025-2026 funding episodes (the
Q4 2025 stress, 15 September 2025, the November 2026 squeeze) in detail; the holdout is blind to the
futures prices, not to that history. The three rules are fixed here, mechanically, to keep that
knowledge out of them. From 2026-11 on, every new month is a forward test.

## 3. Statistics

Per window: trades, mean net and gross (bp), Newey-West t (lag max(floor(4(T/100)^(2/9)), 1)),
median, hit rate, **skewness and the worst trade** (the trade is short or long a discrete option),
the mean without the single best and the single worst trade, per-trade Sharpe, annualised mean, USD
per trade at USD 3k DV01 per leg. By year; quarter-end months versus others (H1).

## 4. Power, written down now

H2 and H3 have 18 and 22 development events. With a per-event standard deviation of about 1.5 bp (a
guess from Gemini's 0.5-2 bp edges; not measured), a t of 1.0 needs a mean of about 0.35 bp, and a
t of 2.0 about 0.7 bp, before costs of about 0.6-1.1 bp per spread trade. Only edges at the top of
Gemini's range can pass. H1 (55 development months) is better powered but carries the September
2019 month, which may dominate it. These are small, slow studies: their value is a first published
answer and a clean forward test, not a large P&L.

## 5. Secondary family (development only; every variant counted; Holm)

- H1 by contract: months ahead n = 1, 2, 3 (entry at the end of m−n) × all months / quarter-end
  months / other months = 9.
- H2: k ≥ 1 / k ≥ 2 × no gate / gate "RRP below USD 100 billion at entry" = 4.
- H3: exit the business day after / three business days after × no gate / RRP gate = 4.
17 tests. RRP balances (FRED RRPONTSYD, public, daily) enter the extract with a one-day lag.
Reported, not counted: costs at the stress; H1 without September 2019 (to show how much one month
carries); the rebuilt-versus-exchange final values.

Not in this study (own pre-registration if pursued): Gemini rule 2 (SR3 versus a day-weighted ZQ
strip with the compounding wedge; a model residual with a free threshold), rules 3-5 and 7-10 (too
few events or data we do not hold: SOFR percentiles, SRF take-up, settlement sizes, CFTC positioning),
and the original STIR-1 idea (SOFR futures leading ZT at minutes), which Deep Research #10 found no
support for.

## 6. Expectations written down now

Development holds the scarce-reserve months of 2018-2019 (month-end and mid-month spikes, the
September 2019 blow-out, SR1-ZQ to −23 bp) and the abundant-reserve years 2020-2022, when the
spread should have been dull. Validation holds the RRP drain and the first quarter-end spikes of
late 2024. The holdout holds the late-QT stress of 2025 and the 2026 swings. If insurance sellers
earn a premium, H1 is positive in most months with large losses in a few; if calendar pressure is
underpriced, H2 and H3 are positive and H1 negative. Gemini's item 9 (turns are priced in advance)
predicts all three near zero after costs.

## 7. Kill criteria (fixed now; the same gates as ZQ-1, book E)

For each of H1, H2, H3 separately:
1. **Development:** mean net ≤ 0, or NW t < 1.0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Stress:** development mean net at 1.5 ticks per leg ≤ 0 → reject.
4. **Holdout** (run once, only if 1-3 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0,
   else `watch`.

H1 also: if its development mean net is positive only because of the months before 2020 or only
after removing September 2019, it is reported as such and cannot be `validated`.

The desk's execution-cost model covers Treasury futures and cash only, so STIR-1 has no desk view;
decisions use the research cost in section 1.

## 8. Process

As in `research/signals/PROCESS.md`: this pre-registration and `[stir1]` are committed before the
extract is built; independent studies from one brief (Codex, Grok, Antigravity, Claude, as quotas
allow, at the highest effort each accepts); review, one improvement round with variants declared
before scoring, one holdout run by Claude; FINAL, trials, registry, paper and page.

## Amendments

### Amendment 1 (2026-12-03, when the extract was built; no return computed)
The data hold exchange final settlements for only 33 SR1 and 81 ZQ contract months up to 2024-11
(the first settlement after the last trading day is often absent from the daily statistics). Final
values are therefore **rebuilt from the FRED fixings** for every contract (section 1, item 2), and
the exchange final is used only as a check where it exists: contracts whose rebuilt and exchange
values differ by more than 0.5 bp are listed, and if more than two differ the study stops for a
review before any return is computed. RRP balances (FRED RRPONTSYD, USD billion) are in the extract
for the secondary gates. The research cost uses each contract's tick from its definition: 0.0025
(0.25 bp) for every SR1 month; 0.0025 or 0.005 for ZQ.

### Amendment 2 (2026-12-03, after Claude's round-1 run; verdicts unchanged)
SR1 began trading on 2018-05-07. The extract holds two earlier SR1 settlements (2018-04-27 and
2018-05-04) with no open interest and no volume: placeholders, not tradable prices. SR1 settlements
before 2018-05-07 are excluded, so H1's first trade is the 2018-06 contract (development: 54 trades).
This was found because the 2018-05 trade, entered on 2018-04-27, lost 40.7 bp gross; the result with
the row kept is reported beside the amended one, and no verdict depends on it.

### Amendment 3 (2026-12-03, after round 1 of Claude and Codex)
Convention C1 (missing settlement: the last common settlement within the previous three business
days for entries, the first within the next three for exits) and the round-2 rules in
`review_r1.md`: at most ten variants per researcher, declared before scoring, selected on
development; a pick reaches the holdout only if development mean net > 0 with NW t >= 1.0,
validation mean net > 0, and development net at the stress > 0.
