# ATT-1 · Pre-release attention and the days after an 08:30 release: pre-registration

Written by Claude on 2026-12-03, before any statistic conditioning post-release returns on
pre-release activity was computed by this project. Changes after this point go under "Amendments"
with a date and a reason; the original text stays.

Category: Macro events › Releases (book D: one to five days).

```
name / family / version: ATT-1 / event.release_attention / v1
lineage:        Kroner, "How Markets Process Macro News: The Importance of Investor Attention",
                FEDS 2025-022 (working paper): high pre-release attention -> overreaction on days
                0-2 and reversal on days 2-8; low attention -> underreaction (drift). Contested:
                Benamar, Foucault and Vega (RFS 2021) find attention amplifies the first 30 minutes
                but no reversal or drift after payrolls over 1-30 days; Zhou (IMF WP 26/247) finds
                full pass-through. Gemini Deep Research #14 rules 7 and 8
                (research/lit/gemini_app/attention_2026-12-03.md). GK-112 (rejected) studied the
                first minutes and found them too costly to trade; ATT-1 asks about days.
mechanism:      When many traders watch a release, the first reaction overshoots (crowded
                positioning, dealer hedging) and part of it comes back over the next days; when few
                watch, the market underreacts and the move continues. A multi-day move of several
                basis points is large next to the desk's cost of one round trip.
question:       Conditioned on pre-release attention measured from futures activity before 08:30,
                do ZN moves after the main BLS releases reverse (high attention) or continue (low
                attention) over the next days, after costs, out of sample?
target:         H1 (fade, high attention) and H2 (drift, low attention), each decided separately.
                Yield bp per event and USD at USD 3k DV01 per order.
inputs+latency: 1-minute bars of the front Treasury futures, all hours; BLS release calendar
                (configs/events/us_bls_0830_2009_2026.csv). Attention uses bars ending by 08:25;
                the reaction uses 08:30-08:35; entries are later.
universe/time:  BLS releases 2010-06 .. 2025-07: Employment Situation, CPI, PPI.
landing shape:  book D (one to five days), about 36 events a year, a few trades a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York. Data from the study extract (`ustalpha.studies.att1`): 1-minute bars of ZT, ZF,
ZN, TN, ZB, UB (front, or second from the front's first notice day), all hours.

1. **Events.** Every 08:30 release day of the Employment Situation, CPI or PPI in the calendar; a day
   with several of them is one event. Import prices and ECI are excluded (secondary 5).
2. **Pre-release attention A.** ZN front volume 06:00-08:25 on the event day divided by the median
   of the same window over the previous 20 sessions that had no 08:30 BLS release. **High** if A is at
   or above the 70th percentile of A over all earlier events (at least 24 earlier events, expanding);
   **low** if at or below the 30th percentile.
3. **Reaction S.** ZN return from the 08:29 close to the 08:35 open, in yield bp (price bps over
   duration 6.3). **Large** if |S| is at or above the median of |S| over all earlier events
   (expanding, at least 24).
4. **H1 (fade, high attention).** High A and large S: position −sign(S) in ZN from the 15:00 price
   of the event day's next session (T+1) to the 15:00 price of T+5 (four sessions later).
5. **H2 (drift, low attention).** Low A and large S: position sign(S) in ZN from the 08:45 price of
   the event day (T) to the 15:00 price of T+5.
6. **Prices:** the open of the named minute, else the last close before it. A position never crosses
   a contract roll: if the contract changes during the holding period, the trade is closed at the
   last 15:00 price before the roll and not reopened (counted as a shortened trade).
7. **Costs (decision).** The desk's all-in cost per order at USD 3k DV01 (`ustalpha.eval.desk_cost`,
   private parameters), two orders per trade. Overlapping trades are separate trades. **Stress:** one
   tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[att1]`)

| window | events | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design |
| validation | 2019-01-01 .. 2023-12-31 | confirm |
| holdout | 2024-01-01 .. 2025-07-31 | the 08:30 holdout declared for GK-112, never run; run once, by Claude |

An event belongs to the window of its date; an event whose exit falls after a window's last day
belongs to the next window. The extract ends at 2023-12-31. **What the holdout is not blind to:**
GK-112's extract removed only the 08:25-09:05 windows of 2024-01..2025-07; other studies' holdout runs
read some 2024-2025 prices (EOM-1 month-end days, FOMC-1 windows, SEAS-1 14:30-15:00, AUC-1b auction
days, REF-1 refunding days); none computed a post-release statistic. Deep Research #14 reports that
CPI sensitivity fell after the September 2024 cuts, so the holdout is expected to be a hard test.

## 3. Statistics

Per window and hypothesis: events, mean net and gross per trade (bp), NW t (lag
max(floor(4(T/100)^(2/9)), 4), trades overlap), median, hit rate, worst and best trade and the mean
without each, stress, USD per trade at USD 3k DV01; by year; by regime (2010-2015 zero lower bound;
2016-2021; 2022-03..2024-09 hiking and plateau; later).

## 4. Power, written down now

About 36 events a year, 30% high and 30% low attention, half of each large: about 5 trades a year
per hypothesis, about 45 in development. A per-trade standard deviation of about 8 bp (a five-day ZN
move) gives t ≈ 1.0 for a mean of 1.2 bp. Only an edge near the top of Gemini's range (1.5-3 bp) can
reach the development bar below.

## 5. Secondary family (development only; every variant counted; Holm)

1. Attention from realized volatility instead of volume (06:00-08:25 ZN realized variance against the
   same 20-day baseline). 2. 80th/20th percentile cut points instead of 70th/30th. 3. H1 exit at T+3.
4. H1 entry at 15:00 on T instead of T+1. 5. Import prices and ECI added. 6-7. ZF and ZB instead of ZN
(H1 and H2: 4 cells). 12 tests. Reported, not counted: CPI and payrolls separately; the regime split;
the stress.

## 6. Expectations written down now

Development (2010-2018) was mostly a low-sensitivity regime (zero lower bound to 2015, forward
guidance): release-day moves were small and both hypotheses may be flat. Validation (2019-2023)
includes the 2021-2023 inflation surge, where Kroner's high-attention effect is strongest. The
peer-reviewed evidence (no multi-day reversal after payrolls) predicts H1 about zero; Kroner predicts
H1 positive. H2 has the weakest evidence.

## 7. Kill criteria (fixed now)

For H1 and H2 separately:
1. **Development:** mean net per trade ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean net per trade ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else
   `watch` (about 8 trades: weak power, stated now).

## 8. Process

`research/signals/PROCESS.md`: this file and `[att1]` before the extract; independent studies from one
brief; review; one improvement round (at most ten variants declared before scoring); one holdout run
by Claude; FINAL, trials, registry, paper and page.

## Amendments

### Amendment 1 (2026-12-03, after round 1 of Claude and Codex)
Convention C1 (attention baseline) and the round-2 rules in `review_r1.md`: at most ten variants per
researcher, declared before scoring, picked on development; the holdout needs development net > 0
with NW t >= 1.5 and validation net > 0.

### Amendment 2 (2026-12-06, at close; corrections and roster, no rule change)
From the Fable review (`research/audit/fable_review_2026-12-05/ATT-1.md`, PASS):
1. **Roster.** The Grok and Antigravity studies owed under the fast track were cancelled; ATT-1
   closes on the Claude and Codex studies (rounds 1 and 2).
2. **Citation.** "Zhou (IMF WP 26/247)" in the lineage could not be found by search (review item 5);
   it is marked unverified and carries no weight. Kroner (FEDS 2025-022) and Benamar, Foucault and
   Vega (RFS 2021) were read by the review.
3. **What was measured.** Kroner's attention is the share of Bloomberg news on the release topic over
   the five trading days before it, a slow regime variable; A here is ZN volume on the release
   morning, which in our data barely predicts the size of the reaction (rank correlation +0.12 in
   development, −0.05 in validation). ATT-1 tested a volume proxy, not the paper's attention.
4. **Round 2 was a new direction.** Fades of large reactions regardless of attention were allowed
   after both round-1 windows were seen; under `PROCESS.md` section 2 step 6 that is a follow-up.
   Validation vetoed both picks, so nothing reached the holdout.
5. **Window wording.** "2022-2024" in the round-1 reports and review means 2022-03..2023-12: the
   extract ends on 2023-12-29.
