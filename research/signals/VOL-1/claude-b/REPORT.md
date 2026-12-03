# VOL-1 round 1: claude-b

Option-implied yield skewness (ISK = −rr25 of the one-month OZN expiry) and the next month of ZN.
Code: `study.py` (deterministic, about 20 s). Numbers: `results.json`. Trades: `trades.csv`. All
returns are bp of yield (price bps / 6.3 for ZN, / 4.1 for ZF). Desk cost is shown only at USD 3k
DV01 per order. The stress cost is one tick + USD 2.50 per contract per round trip.

Note by Claude (orchestrator): claude-b is a separate Claude agent with fresh context, run as a
stand-in third researcher while Grok and Antigravity were out of quota (2026-12-03). It did not read
the other VOL-1 studies; see deviation 15. Its report text was saved by the orchestrator verbatim.

**Verdict: reject.** Development net +3.23 bp a trade, NW t 1.25, below the 1.5 bar (criterion 1).
Validation net −3.06 bp, t −0.85 (criterion 2 also fails under the primary pricing rule). None of
the six secondary tests survives Holm.

## (a) What I did

1. **Daily skew.** For each trade date I took the OZN expiry (quarterly or serial, not the weeklies)
   with time to expiry nearest 30 days, inside 14 to 60 days. ISK = −`rr25_iv_ann`. If the selected
   row had a stale or zero-OI flag on either 25-delta wing, or no rr25, I dropped that trade date.
   That leaves 3,017 of 3,238 trade dates. The 221 dropped dates include 93 holiday rows with no
   marks. Each row keeps its `available_at`, which is 17:00 UTC on the next calendar day.
2. **Month-end signal.** The month-end is the last bond-market day of the month: a session that trades
   past 13:00 New York on its own date (EOM-1 amendment 1), with vendor-degraded days kept as days.
   On that day I took the mean ISK of the last five rows with `available_at` at or before 14:59 New
   York. In 138 of 150 month-ends the latest row is the previous session's. The five rows span a
   median of 6 calendar days and at most 12. The z-score uses the expanding mean and sample SD of
   every earlier month-end signal from 2010-07 on, with at least 24 of them. The first z is therefore
   2012-07: development has 78 signal months (out of 102 month-ends) and validation has 47.
3. **H1.** If z ≥ 0.84, short ZN. If z ≤ −0.84, long ZN. Otherwise flat. The trade runs from the 15:00
   price on one month-end to the 15:00 price on the next. The 15:00 price is the last 1-minute close
   before 15:00 on the session's own date. It must be no more than 30 minutes old, except on a
   scheduled early close, where the day's last trade is used.
4. **Contract and rolls.** At entry I hold the session's front contract from `rolls.parquet`, or the
   second contract if the front's first notice day (FND) is on or before the entry day. The FND is
   the last bond-market day of the month before delivery. If the FND falls inside the hold, the
   position rolls at 15:00 on the FND (two more orders). If the FND is the exit day, the position
   simply exits in the held contract.
5. **Costs.** Desk cost per order comes from `desk_cost.load(...)[root].order_cost_bp(3.0)`. Each
   trade pays it on two orders, plus two per roll. The stress uses one tick from `instruments.parquet`
   (ZN 1/64, ZF 1/128) plus USD 2.50, per round trip per leg, at that leg's entry price.
6. **Statistics** (pre-registration section 3, computed per window and never pooled):
   - per-trade mean, median, hit rate and NW t (Bartlett, lag max(⌊4(T/100)^(2/9)⌋, 2));
   - best and worst trade, the mean without each, and the leave-one-out t range;
   - stress result, by year, and per month with flat months counted as zero;
   - USD at USD 3k DV01;
   - correlation with EOM-1;
   - one-sided Student-t p (df = n − 1), Holm over the six secondary tests;
   - deflated Sharpe of H1 across my development trials.
7. **Causality self-check (passed).** For each of the 126 month-ends that have a z, I corrupted every
   option row (rr25, time to expiry and ATM IV) with `available_at` after that month's 14:59 decision.
   For 8 randomly chosen month-ends I also corrupted every ZN 1-minute close from the 15:00 clock on.
   The signals, z-scores and positions up to each cut were identical (maximum difference 0).
8. **Month accounting.** Each strategy asserts that its non-flat months equal its trades plus its
   listed exclusions in every window, so no month can drop silently.

### Every deviation or interpretation (the pre-registration is silent or cannot be followed literally)

1. **Order of the flag filter.** I chose the nearest expiry first and then dropped the date if that
   row was flagged. Filtering first and then choosing the nearest gives identical H1 results.
2. **Definition of the last trading day.** I used EOM-1's amendment-1 rule. Because of it the
   month-end is 2013-03-28 and 2018-03-29 (Good Friday) and 2021-05-28 (Memorial Day).
3. **Definition of the 15:00 price.** Last trade before 15:00 and at most 30 minutes old (my
   threshold).
4. **Roll when the expiring contract is missing.** The extract keeps only the volume front and second
   contracts. After the volume roll it drops the expiring contract, often on the FND itself. When the
   held contract had no valid 15:00 price on its FND (the exit day of January, April, July and October
   entries), I rolled it into the next contract at 15:00 on the last earlier day on which both
   contracts had prices. That is four orders instead of two. It affects 5 H1 trades: 2014-10, 2019-01,
   2020-10, 2021-10 and 2022-10.
5. **Months that cannot be priced are excluded and listed.** These are validation entries 2020-01 and
   2020-02 (both long). The 2020-02-28 session is vendor-degraded, with no bars from 09:00 to 14:59
   New York, and 2020-02-27 has a gap from 14:00 to 15:59. The pre-registration has no rule for this,
   so I kept a strict primary and added a sensitivity that uses the first print within 30 minutes
   after 15:00 on degraded days.
6. **Units.** I converted price returns to yield bp with the project durations (ZN 6.3, ZF 4.1), not
   CTD duration.
7. **S3 (three tranches).** Each monthly tranche is a separate trade of USD 3k DV01 per order, held 3
   months, with its own costs. Its per-trade numbers are three-month returns.
8. **S4 (residual).** At each month-end I regressed the signal on the 5-day mean of the 30-day
   constant-maturity ATM IV over earlier months only (OLS, at least 24 months). The residual is scaled
   by the SD of the fitted residuals, and then the H1 thresholds apply.
9. **S5 (low-volatility regime).** The same 5-day mean IV is compared with the median of the earlier
   month-end values.
10. **S6 (variance premium).** It is the square of the latest available 30-day ATM IV, minus the
    annualised variance of the 21 daily 15:00-to-15:00 returns ending on that IV row's trade date.
    Its z-score is expanding, like H1's. Under the literal rule (z ≥ 0.84) it **never triggers in
    development**: the largest development z is 0.78. Large negative outliers, months when realised
    variance spiked, inflate the SD. S6 therefore enters Holm with p = 1. As an uncounted sensitivity,
    the top expanding quintile gives only 2 trades.
11. **EOM-1 correlation.** EOM-1's monthly series is my own reconstruction: long ZN from 15:00 on E−3
    to 15:00 on E, in the contract given by EOM-1 amendment 2, gross. I aligned it with the H1 trade
    whose hold contains it (H1's exit month).
12. **Deflated Sharpe.** Only trials with at least 10 development trades enter the variance of Sharpe
    ratios. The top-quintile S6, with 2 trades, would otherwise dominate it.
13. **What `trades.csv` leaves out.** It carries gross and stress-net returns but not the per-trade
    desk net, because gross and net side by side would reveal the per-order cost. Desk net is reported
    only as window aggregates.
14. **Commands.** I ran Python with `uv run --locked` (the brief says `.venv/bin/python`). I ran ruff
    on my own files instead of the repo-wide `make check`, as instructed.
15. **Independence disclosure.** Early on, `git log --oneline` showed the subject line of another
    researcher's VOL-1 commit, which states that researcher's headline numbers. I opened none of their
    files. My design choices, listed above, were made from the pre-registration and the data.

## (b) Results (H1, ZN)

| window | trades (L/S) | gross bp (NW t) | desk net bp (NW t) | median net | hit | stress net bp (t) | USD per trade at 3k |
|---|---|---|---|---|---|---|---|
| development 2012-07..2018-12 | 39 (31/8) | +3.28 (1.27) | **+3.23 (1.25)** | −1.21 | 49% | +3.05 (1.18) | +9,682 |
| validation 2019-01..2022-11 | 15 (5/10) | −3.00 (−0.83) | **−3.06 (−0.85)** | −7.04 | 27% | −3.28 (−0.91) | −9,192 |
| validation, degraded-day substitute (not decision) | 17 | +2.33 | +2.26 (0.48) | | 35% | +2.04 | |

- **Per month with flat months as zero:** development +1.61 bp (t 1.13, about USD 4,840 a month at
  3k). Validation −0.98 bp (t −0.74), over 47 months that include the 2 excluded months as zero.
- **Concentration in development:** best trade 2014-12-31, +52.6 bp; the mean without it is +1.93.
  Worst trade 2015-01-30, −29.8 bp; the mean without it is +4.10. Leave-one-out t ranges from 0.78
  to 1.61.
- **Concentration in validation:** best trade 2022-03-31, +48.2 bp; the mean without it is −6.72.
  Worst trade 2022-10-31, −36.8 bp; the mean without it is −0.66. Leave-one-out t ranges from −2.04
  to −0.19.

**By year** (mean net bp per trade, with the number of trades):

| period | years |
|---|---|
| development | 2012 −13.1 (1) · 2013 +5.8 (6) · 2014 +11.2 (6) · 2015 +4.3 (10) · 2016 +3.2 (5) · 2017 −6.3 (4) · 2018 +0.4 (7) |
| validation | 2019 −5.1 (5) · 2020 −3.6 (2) · 2021 −2.5 (4) · 2022 −0.9 (4) |

**Context:**
- Spearman correlation of z with the next month's long-ZN return: −0.086 in development and −0.062 in
  validation. That is the sign the paper predicts, but tiny.
- Long ZN every month earns +0.83 bp gross in development (t 0.43) and −4.52 in validation (t −1.11).
- Correlation of H1's monthly P&L with EOM-1: +0.35 in development (+0.42 on traded months) and −0.37
  in validation (−0.68 on traded months). H1 is long in most development months, short in most
  validation months, and EOM-1 is always long.
- Deflated Sharpe of H1 development: 0.76, across 9 development trials (10 variants evaluated,
  including the IC diagnostic).

**Kill criteria (section 7):**
1. Development: mean net +3.23 > 0, but NW t 1.25 < 1.5. **Reject.**
2. Validation: mean net −3.06 ≤ 0. **Reject.** Under the degraded-day substitute the mean is +2.26,
   so criterion 2 depends on two February 2020 prices, but criterion 1 already decides.
3. Holdout: not run, because criteria 1 and 2 did not pass.

## (c) Comparison with Bauer and Chernov (JF 2024)

The paper (as summarised in the pre-registration and in
`research/lit/gemini_app/options_2026-12-03.md`; I did not re-read it) builds a model-free yield
skewness from the full strike strip of 10-year note futures options. It finds that high skewness
predicts lower Treasury excess returns over one to three months (t −2.83, and −2.40 in 2010-2021).

1. **Direction agrees, size does not.** The direction holds here: the rank correlation of z with the
   next month's return is negative in both windows. But it is small (−0.06 to −0.09), and the
   one-month quintile trade earns +3.2 bp (t 1.25) in development, inside the paper's own sample.
   Pre-registration section 4 said a pass needed about 6 bp a trade.
2. **The three-month version comes closest.** S3, three-month tranches, earns +7.3 bp per three-month
   trade (t 1.51, median +5.2 bp). That fits the paper's stronger three-month evidence, though it is
   not significant after Holm (p 0.31).
3. **Three reasons the replication is weaker:**
   - The 25-delta risk reversal is a crude two-point skew. It is coarsened by the 1/64 settlement tick
     at low volatility (an unverified Gemini note).
   - The trading rule is a quintile switch, where the paper runs a linear regression.
   - The expanding z of a trending series is partly a trend signal. ISK fell by about 0.6 daily SDs
     from the first third of the sample to the last, so in 2014-2018 the rule is mostly long (all 16
     trades in 2014-2015 were long) and in 2021-2022 only short. Long ZN earned +0.8 bp a month in
     development and lost 4.5 bp in validation. Part of H1's development edge over always-long (+3.2
     against +0.8) is timing, and part is luck in a falling-yield stretch (2014-2016).

## (d) Secondary family (development only; one-sided p; Holm over 6)

| test | trades | gross bp | desk net bp (NW t) | median | hit | stress net | p | Holm p |
|---|---|---|---|---|---|---|---|---|
| S1 ZF instead of ZN | 39 | +2.86 | +2.82 (1.09) | −1.15 | 46% | +2.63 | 0.141 | 0.42 |
| S2 always in, −sign(z) | 78 | +3.05 | +3.00 (1.84) | −0.35 | 49% | +2.81 | 0.035 | 0.21 |
| S3 three-month tranches (per 3-month trade) | 39 | +7.39 | +7.30 (1.51) | +5.24 | 51% | +7.00 | 0.070 | 0.31 |
| S4 ISK residual on IV level | 32 | +2.66 | +2.60 (1.58) | −0.14 | 50% | +2.43 | 0.062 | 0.31 |
| S5 H1 only when IV below its expanding median | 26 | +3.33 | +3.27 (0.83) | −4.03 | 38% | +3.10 | 0.208 | 0.42 |
| S6 variance premium z ≥ 0.84, long | 0 | | | | | | 1 | 1.00 |

Nothing survives Holm at 5%. All five tests that trade are positive, but they are the same signal in
the same, mostly long, months, so they are not independent evidence.

## (e) Data problems

1. **Only front and second contracts.** The extract drops the expiring contract once volume rolls,
   which is often on its FND. That FND coincides with the month-end exit of every January, April, July
   and October entry. This is the main roll trap: without the fallback, 5 H1 trades (and 10 S3 trades)
   would have no exit price and would drop. The code flags each fallback.
2. **Vendor gaps on month-ends.** On 2020-02-28 (degraded) ZN has bars only 03:00-08:59 and
   15:00-16:59 New York, and ZNH0 has no bars at all. 2020-02-27 has a gap from 14:00 to 15:59. On
   2020-06-30 (degraded) the bars stop at 10:10. The February gaps remove two validation trades worth
   about +85 bp together, which flips the sign of the validation mean. June 2020 is flat in H1.
3. **Holiday rows.** The option panel has rows for holiday trade dates with every mark missing (93 of
   the selected rows). They are dropped.
4. **Flags and marks.**
   - Stale or zero-OI 25-delta wings remove about 4-10% of dates a year.
   - Theoretical-mark flags are unreliable before 2015-11-20; 9 selected rows carry theoretical marks.
   - 323 selected rows have boundary marks on a bracket leg.
5. **March 2020 extremes.** The risk reversal reached about +8 vol points (2020-03-09). Every z after
   that uses an SD inflated by those days.
6. **Trend in ISK.** The daily ISK mean is about 0.6 SD lower in the last third of the sample than in
   the first. Together with the 24-month burn-in, this gives the strong long/short imbalance by period.
7. **Only quarterly futures.** Serial option expiries settle into the quarterly futures. 34% of the
   selected expiries are quarterly. The selected time to expiry ranges from 14.0 to 46.1 days, mean
   29.7.

## (f) What I would change in round 2 (to declare before scoring)

1. Roll every position at 15:00 on the bond day before the FND, which is desk practice and needs no
   fallback. Alternatively, rebuild the extract so that it keeps the expiring contract through its FND.
2. Pre-declare a rule for vendor-degraded clocks, such as the first print within N minutes after
   15:00. Without one, validation depends on two February 2020 prices.
3. Remove the trend from the signal: a rolling 36-month z, or the change in ISK. Report H1 against an
   always-long benchmark (a regression on long-ZN returns) so that timing is separated from the
   duration bias.
4. Scale the skew: rr25 / ATM IV, or a model-free skewness from the strike strip (closer to the paper).
5. Use the paper's horizon: three-month holds (S3) as the main variant.
6. Use robust scaling (rank or median/MAD) for the variance premium, which never triggers under the
   SD z.

## (g) Plain-language paragraph for the website

Option prices let traders bet on big moves in Treasury yields. When protection against a jump in
yields gets expensive relative to protection against a fall, academic work (Bauer and Chernov, 2024)
finds that bonds tend to do worse over the next one to three months. We tested a simple version on
10-year note futures. Each month-end we looked at how expensive the put side of the options was, went
short when it was unusually expensive and long when it was unusually cheap, and held for a month.
From 2012 to 2018 the trade made about 3 basis points of yield a month on the months it traded. That
is about USD 9,700 per trade on USD 3,000 of risk per basis point, but it was too noisy to count as
real (t 1.25 against a bar of 1.5). From 2019 to 2022 it lost money. Most of its early profit came
from being long bonds while yields fell, not from reading the options. Variants with a 5-year
contract, a three-month hold, or a volatility filter did no better once we accounted for trying
several ideas. Verdict: rejected.
