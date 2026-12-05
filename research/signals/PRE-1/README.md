# PRE-1 · Price drift before 10:00 ET releases (ZN, minutes): pre-registration

Written by Claude on 2026-12-04, before any statistic conditioned on a 10:00 release was computed
(the release calendar was generated from rules alone; the extract's row counts were looked at, no
price). Changes after this point go under "Amendments" with a date and a reason; the original text
stays.

Category: Macro events › Pre-release drift at 10:00 (book A: minutes). Study level **L2** on the fast
track (`PROCESS.md` sections 1 and 2a; candidate card 30 in `QUEUE_proposal_2026-12-05.md`): Claude and
Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`, and the holdout only
after all four.

```
name / family / version: PRE-1 / macro_events.release_1000_predrift / v1
lineage:        Kurov, Sancetta, Strasser and Wolfe, "Price Drift Before U.S. Macroeconomic News:
                Private Information about Public Announcements?", JFQA 54(1), 2019 (ECB WP 1901,
                2016, read): in E-mini S&P 500 and 10-year Treasury note futures, 2008-01..2014-03,
                seven of 21 market-moving announcements show a drift that starts about 30 minutes
                before the release and is about 40-50% of the total adjustment; five of the seven are
                10:00 releases (CB Consumer Confidence, Existing Home Sales, ISM Manufacturing, ISM
                Non-Manufacturing, Pending Home Sales); order imbalance builds over the same window.
mechanism:      Some traders learn the release early (leakage or superior nowcasts) and trade before
                it; the rest of the adjustment follows at the release in the same direction.
question:       On days with a 10:00 ISM Manufacturing, ISM Services or Conference Board release, does
                a ZN position in the direction of the 09:30-09:58 move, held 09:58-10:05, earn money
                after the desk's cost after 2010 (and after the paper's sample), and more than the same
                rule at 10:00 on days without a release?
target:         H1 (decides). P&L per event in yield bp per USD 3k DV01, and USD.
inputs+latency: ZN 1-second bars (all known by 09:58:00); entry at 09:58:00, exit 10:05:00.
universe/time:  10:00 release days 2010-06-07 .. 2026-11-20.
landing shape:  book A, about three trades a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Events.** The rows of `configs/events/us_1000_rule_releases.csv` (built by
   `scripts/build_calendar_1000.py` from published rules: ISM Manufacturing on the first business day,
   ISM Services on the third, Conference Board on the last Tuesday) with `rule_status = "rule"`
   (January ISM rows are excluded: ISM often moves them). A day with two events counts once.
   **Deviation from the card, stated now:** NAR Existing and Pending Home Sales have no free,
   verifiable historical release calendar here, so they are not in H1; a wrong date adds noise, not
   bias, and the three series kept include the two strongest in the paper's familywise test.
2. **Contract.** The ZN front contract of the session (`is_front` in the CARRY-1 1-minute bars at
   09:30), the same contract for every price below.
3. **Prices.** P(09:30) and P(09:58) = the close of the last 1-second bar starting at or before
   09:29:59 and 09:57:59 (searching back at most 5 minutes). Entry = the open of the first 1-second
   bar starting at or after 09:58:00 (at most 60 seconds later); exit = the close of the last
   1-second bar starting at or before 10:04:59. An event missing any of them is listed, not traded.
4. **Drift.** r_pre = 10⁴ × (P(09:58) − P(09:30)) / P(09:30), in price bp.
5. **Scale and position.** σ̃ = the median |r_pre| over the previous 24 events (strictly earlier
   dates; the first 24 are burn-in); z = clip(r_pre / σ̃, −2, 2); w = z / 2 units of ZN (one unit =
   USD 3k DV01; long after a rising price).
6. **Returns.** Yield bp = −(price return in price bp) / 6.3 (ZN; `PROCESS.md` section 2b).
7. **Costs (decision, `desk-v1`).** Entry (09:58, before the release) at the desk's cost per order at
   USD 3k DV01 × |w|; exit (10:05, after it) at four times that cost (event time: `PROCESS.md`
   section 3, depth about a quarter of normal). **Stress (`tick-v1`):** one tick + USD 2.50 per
   contract per round trip, plus one extra tick on the exit.

## 2. Windows (`configs/holdouts.toml`, `[pre1]`; by event date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design; 2010-06..2014-03 inside the paper's sample, 2014-04..2018-12 after it |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | one run after four studies (L2) |

Data: `data/studies/pre1` (reader `ustalpha.studies.pre1`, built by `scripts/study_extract_pre1.py`):
the CARRY-1 extract plus every ZN and ZF 1-second bar and every ES 1-minute bar in 09:25-10:35 New
York on weekdays before 2023, and the calendar rows before 2023.

**Prior exposure, stated now.** SEAS-2 read every clock hour of every session before 2023 for an
unconditional hour-of-day question; SEAS-1's holdout read 11:00-11:30 and 14:30-15:00 of 2023-2026;
OFI-1's holdout read intraday ZF flow 2023-01..2025-07; AUC-1 read 09:45-16:30 on auction days. No
statistic conditioned on a 10:00 release was ever computed. The 08:30 holdout is not touched.

## 3. Statistics

Per window: events, trades, mean |w|, mean gross and net per event (bp), NW t on the event series
(lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe (events per year), hit rate, best and worst
event and the mean without each, leave-one-year-out t range, the stress, USD per event at one unit;
by year; by release; the correlation of r_pre with the 09:58-10:05 return.

**Benchmarks (reported, not tests).** (a) Zero. (b) The same rule at 10:00 on non-release weekdays
(no row in the calendar and no January ISM day), with σ̃ from the previous 24 such days; H1 minus
(b) as a difference of means with a two-sample t. **Diagnostic:** H1 on 2010-06..2014-03 and on
2014-04..2018-12 separately.

## 4. Power, written down now

Three series a month, minus January ISM and coincident days: about 290 development events after
burn-in. The 09:58-10:05 ZN yield change on these days has a standard deviation of about 1.2 bp;
t ≥ 1.5 needs about 0.10 bp per event at full size. The paper's 2008-2014 drift implies a gross edge
near 0.25-0.35 bp; a third of it is detectable.

## 5. Secondary family (development only; every variant counted; Holm)

1. Exit at 10:30 instead of 10:05 (exit cost back at one times `desk-v1`).
2. ES drift as the signal for ZN: z from the ES front's 09:30-09:58 1-minute closes, w = −z/2 (a
   rising ES price means a falling ZN price).
3. Drift window 09:45-09:58.
4. ISM Manufacturing and ISM Services only.
5. ZF instead of ZN (D = 4.1).
6. Trade only when |z| ≥ 1 (w = sign(z) × min(|z|/2, 1)).

6 tests. Reported, not counted: the stress, by year, by release, the benchmark, the diagnostic.

## 6. Expectations written down now

If the drift was leakage, procedures tightened after 2013-2014 (and the paper itself publicised
it), so the post-2014 half may be flat. Event-time exit costs eat most of a 0.2 bp edge; secondary 1
tests whether a slower exit keeps the edge.

## 7. Kill criteria (fixed now)

1. **Development:** mean net per event ≤ 0, or NW t < 1.5, or the 2014-04..2018-12 half has mean net
   ≤ 0 → reject.
2. **Validation:** mean net per event ≤ 0 → reject.
3. **Benchmark:** if 1-2 pass but H1 does not exceed benchmark (b) in development, the verdict is at
   most `watch`.
4. **Holdout (after four studies, L2):** one run by Claude; mean net ≤ 0 → reject; `validated` if NW
   t ≥ 1.0, else `watch`.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file, the
calendar and `[pre1]` before any study; Claude and Codex study it alone from
`research/briefs/signal_pre1_study.md`; review; Grok and Antigravity; holdout; FINAL,
`decision.json`, trials, registry, page.

## Amendments
