# AUC-2 round 1 (Claude): the multi-day long-end auction concession as a futures spread

Run `claude-r1-20261205`; code `study.py` (sha256 in `trials.jsonl`); cost `desk-v1` at USD 3k DV01
per order; stress `tick-v1`. Reproduce from the worktree root with `USTALPHA_DATA_DIR` set to the
AUC-2 extract: `uv run --locked python research/signals/AUC-2/claude/study.py` (about 70 s; the
price-corruption check takes most of it). Deliverables in this folder: `results.json`,
`events.csv`, `trials.jsonl`, `steps_auc2.png`, `cumulative_auc2.png`.

**Round-1 verdict under the pre-registration: kill criteria 1-5 all pass, so H1 is not rejected and
goes to review and the holdout (kill 6).** The pass is thin. Validation net is +0.006 bp an event
(t 0.01). The 2015-2018 half is +0.22 bp (t 0.40). H1 − (b) has t 1.61, and its leave-one-year-out
t falls to 1.03. The edge is a 2010-2014 effect that fades after 2015, as SR 1188 reports. I expect
the holdout to fail and would not treat this as a tradable signal.

## (a) What I did, and every deviation

**Data.** All data came through `ustalpha.studies.auc2`: ZF, ZN, ZB and UB 1-minute bars (front and
second contract), `rolls()`, `instruments()`, `auctions()` and `fomc_dates()`. Exclusion 6 read
`configs/data_quality.csv` (only the 2014-10-03 row applies before 2023). The desk cost came from
`desk_cost.toml` via `desk_cost.load(...)[root].order_cost_bp(3.0)`. Nothing else was read, and no
holdout-dated rows were used.

**Pipeline.**

1. **C1 marks.** For every contract of every root on every session, the mark is the close of the
   bar that starts at 14:59 New York on the session date. The fallback is the last bar starting
   14:00-14:58. Every one of the 171 kept events used true 14:59 marks on both legs at entry and
   exit, so the fallback was never needed.
2. **Grid G.** G holds the sessions on which the ZN front contract (from the roll table) has a C1
   mark: 3,236 sessions from 2010-06-08 to 2022-12-30. The "last three sessions of a month" are
   the last three G sessions of that calendar month.
3. **Auctions in scope.** 184 auctions are in scope: 103 in development (all 30-year) and 81 in
   validation (48 30-year and 33 20-year). Exclusions 1-7 were applied in order, and each auction
   records its first reason and a detail. The script asserts that in-scope = traded + excluded.

| window | in scope | offering < USD 1bn | close not 13:00 | not in G | FOMC | month-end | quality | no mark | **kept** |
|---|---|---|---|---|---|---|---|---|---|
| development | 103 | 0 | 1 (2012-09-13) | 0 | 5 | 0 | 0 | 1 (2010-06-10) | **96** |
| validation | 81 | 1 (2021-12-02) | 0 | 0 | 5 | 0 | 0 | 0 | **75** (46 × 30y, 29 × 20y) |

4. **Contracts.** Each leg uses the contract that is front on the exit session, with C1 marks at
   entry and exit. No H1 window spans a front switch (asserted), so the exit-session front is also
   the entry-session front.
5. **P&L.** Δy = −10⁴ (P_b − P_a)/P_a/D with D = ZF 4.1, ZN 6.3, ZB 13.5, UB 18.5, and
   g = Δy_L − Δy_ZN. Cost is 2c_L + 2c_ZN. The stress uses one tick (matched on instrument id,
   symbol and date) plus USD 2.50 per contract per round trip, in price bps at the entry mark,
   divided by D, on both legs. Net under the stress is gross minus the stress cost.
6. **Statistics.** All statistics run on the event series in auction-date order, using a
   Newey-West t with lag max(floor(4(T/100)^(2/9)), 2). I implemented this locally because the
   library's `nw_t` has no floor of 2. Development and validation are always kept apart.
7. **Causality checks.**
   - For each of the 181 auctions with a defined window, I added noise to every bar starting at or
     after 15:00 on its auction day and reran H1. For every auction dated on or before that cut,
     the status, sessions, contracts, positions and gross were identical: 0 failures in 181 cuts.
   - Randomising all 12 auction-result columns left H1 unchanged.

**Deviations and interpretations**

1. **2010-06-10 dropped.** This auction is excluded under reason 7 because G[i−5] falls before
   the extract's first session. The pre-registration counted 97 development events; I have 96.
2. **One fewer validation event.** My exact G gives 5 FOMC exclusions in validation (2019-12-12,
   2020-06-11, 2020-12-21, 2021-12-21, 2022-06-22) where the pre-registration estimated 4. It
   gives 29 kept 20-year events, not 30. The pre-registration warned that counts could differ by
   one or two.
3. **Benchmark (b): how H1 − (b) is defined.** The control runs the same rule (same legs, same
   four orders), so H1 − (b) is the net-minus-net difference, which equals the gross difference.
   This like-for-like version decides kill 3. The stricter H1 net − (b) gross is reported beside
   it: development +1.37 bp, t 1.50.
4. **Benchmark (c).** The five-session windows overlap, so the NW lag is at least 5. H1 − (c)
   subtracts the carry of each event's own leg pair (UB-ZN or ZB-ZN).
5. **Secondary 1 sessions.** Exclusions use the generic window rule: FOMC dated after T and on or
   before G[i+5], month-end on G[i+1..i+5], and quality on G[i..i+5]. The pre-registration says
   G[i+1..i+5]. The two readings differ only if a quality date falls on T, and none does.
6. **Secondary 6.** S6 uses H1's event set and H1's exclusions 4-6 on (G[i−5], T]. It also needs
   C1 marks at G[i−5] and G[i−1] on the contract that is front at G[i−1]; all 96 + 75 events had
   them.
7. **Diagnostic windows.** "10-year auction inside" means dated in (G[i−5], T]. "30-year auction
   inside" a 20-year window means dated in (G[i−5], T).
8. **Holm p-values.** One-sided p comes from the NW t with a Student t and n−1 degrees of freedom.
9. **Deflated Sharpe.** It uses N = 10 candidate IDs (H1, S1-S6 and the three benchmarks) and,
   separately, N = 7 (the tested rules). The cross-trial Sharpe sd is taken from H1 and S1-S6.
10. **Month-end look-ahead.** Whether a session is among its month's last three is read from the
    month's grid. That is the trading calendar, known ahead, except that a vendor gap late in a
    month could only be known afterwards. The roll table is volume-based. Its switch dates are
    treated as a known calendar (PROCESS 2b), and no window crosses one.
11. **The 2014-10-03 vendor gap.** That day has no bars, so it is not in G. The 2014-10-09 event
    (entry 2014-10-01) therefore spans it in one return. By the letter of exclusion 6 (quality
    dates covering a G session) the event is kept, at +6.63 bp net. Excluding it would move the
    development mean to about 0.98 bp.

## (b) Results

### H1 (desk-v1, USD 3k DV01 per order; per event, yield bp per unit)

| sample | n (new/reopen) | gross (t) | mean cost | **net (NW t)** | median | sd | hit | USD/event | ann. Sharpe | tick-v1 net (t) |
|---|---|---|---|---|---|---|---|---|---|---|
| development 2010-06..2018 | 96 (32/64) | 1.14 (2.24) | 0.10 | **1.04 (2.04)** | 0.11 | 5.33 | 54% | 3,122 | 0.65 | 0.80 (1.56) |
| dev 2010-2014 | 48 | 1.97 (2.46) | 0.10 | 1.86 (2.33) | 0.64 | 6.20 | 60% | 5,591 | 0.97 | 1.61 (2.03) |
| dev 2015-2018 (gate) | 48 | 0.32 (0.59) | 0.10 | 0.22 (0.40) | −0.09 | 4.20 | 48% | 653 | 0.18 | −0.02 (−0.04) |
| validation 2019-2022 | 75 (27/48) | 0.10 (0.15) | 0.10 | **0.006 (0.01)** | −0.61 | 5.60 | 45% | 18 | 0.00 | −0.25 (−0.36) |
| validation, 30-year | 46 | 0.47 | | 0.37 (0.38) | | | | | | |
| validation, 20-year | 29 | −0.49 | | −0.57 (−0.79) | | | | | | |

**Concentration.**

- **Development.**
  - Best event: 2010-11-10, +17.2 bp; the mean without it is 0.87.
  - Worst event: 2010-12-09, −10.0 bp; the mean without it is 1.16.
  - Leave-one-year-out t: 1.35 (dropping 2011) to 2.52. The mean ranges from 0.68 to 1.35.
  - By year (net bp): 2010 +4.10, 2011 +4.12, 2012 −0.99, 2013 +1.88, 2014 +1.18, 2015 +2.17,
    2016 −0.38, 2017 +0.20, 2018 −1.12.
- **Validation.**
  - Best event: 2022-11-10, +26.9 bp. That was a CPI day: ZN yields fell about 36 bp against
    about 9 bp for UB. The mean without it is **−0.36 bp**.
  - Leave-one-year-out t: −0.24 to 0.19.
  - By year (net bp): 2019 −0.74, 2020 +0.15, 2021 +0.51, 2022 −0.25.
- **Reading.** The sign of the validation mean rests on one macro-release event.

### Benchmarks

- **(a) Zero.** This is the H1 table above.
- **(b) Matched non-auction weeks.**
  - **Coverage.** Many control windows run into month-end or FOMC sessions, so the comparison is
    a subset. Development: 46 of 96 events have at least one valid control (64 valid controls;
    92 invalid for month-end, 36 for FOMC). Validation: 17 of 75 events (23 valid controls).
  - **Development.** The control mean gross is −0.73 bp (t −1.27). On the same 46 events H1
    gross is 0.73. **H1 − (b) = +1.47 bp, NW t 1.61.** Without the best difference (2011-03-10,
    +30 bp) it is 0.83. Its leave-one-year-out t ranges from 1.03 to 2.19.
  - **Validation.** H1 − (b) = +0.10 bp (t 0.11).
- **(c) Static carry (all five-session windows, exclusions 4-7).**
  - Development: UB-ZN carry is +0.03 bp per five sessions (n 1,217); H1 − (c) = 1.12 bp, t 2.19.
  - Validation: UB-ZN carry −0.45 and ZB-ZN carry −0.60; H1 − (c) = 0.61 bp, t 0.87.
  - The spread had a negative drift in 2019-2022 (the curve flattened and then inverted), which
    explains part of the weak validation H1.
- **(d) ZF vs ZN on H1's windows.** Development gross +0.29 bp (t 1.05); validation +0.43
  (t 1.20). Neither is significant. As expected, there is no concession in the 5-year sector
  against ZN.

### Kill criteria (section 7)

| # | criterion | value | outcome |
|---|---|---|---|
| 1 | development net > 0 and NW t ≥ 1.5 | 1.04 bp, t 2.04 | pass |
| 2 | development 2015-2018 net > 0 | +0.22 bp (t 0.40) | pass (barely) |
| 3 | development H1 − (b) > 0 | +1.47 bp (t 1.61; 46 matched events) | pass |
| 4 | validation net > 0 | +0.006 bp (t 0.01) | pass (by 0.006 bp; −0.36 without one event) |
| 5 | development tick-v1 net > 0 (else at most watch) | +0.80 bp (t 1.56) | pass |
| 6 | holdout | not run (Claude, after all four studies and round 2) | pending |

The round-1 verdict is not rejected, with the holdout pending. The deflated Sharpe of H1 in
development is 0.83 with N = 10 (per-event Sharpe 0.195 against a benchmark of 0.104) and 0.86
with N = 7. Both are below 0.95.

### Secondary family (development; one-sided; Holm over 6)

| test | n | gross | net (NW t) | p | Holm p | concentration: mean without best; LOYO t range |
|---|---|---|---|---|---|---|
| S1 post-auction rebound (T→T+5, reverse spread) | 76 | 0.96 | 0.86 (1.76) | 0.041 | 0.164 | 0.58; 1.35-2.11 |
| S2 full inverted V (8 orders) | 70 | 2.45 | **2.24 (2.51)** | 0.007 | **0.043** | 1.70; 2.04-2.73 |
| S3 ZF hedge | 96 | 0.85 | 0.76 (1.19) | 0.119 | 0.238 | 0.55; 0.47-1.64 |
| S4 swapped map (30-year on ZB) | 96 | 0.75 | 0.67 (1.62) | 0.054 | 0.164 | 0.53; 0.96-2.17 |
| S5 outright short UB | 96 | 0.83 | 0.78 (0.78) | 0.217 | 0.238 | 0.47; 0.17-1.49 |
| S6 T−5 → T−1 only | 96 | 1.16 | **1.05 (2.39)** | 0.010 | **0.048** | 0.93; 1.75-2.71 |
| S6 in validation | 75 | 0.28 | 0.18 (0.33) | | | |

S6 is the holdout gate. Its development result is as strong as H1's, which shows that the
development edge lies entirely before auction day. In validation S6 is +0.18 bp, t 0.33.

### Diagnostics (reported, not tests)

- **Per-step decomposition** (`steps_auc2.png`).
  - Development (bp): into T−4 +0.76 (t 2.35), T−3 +0.33, T−2 −0.37, T−1 +0.42 (t 1.99),
    T −0.02. The steps sum to 1.14, equal to the H1 gross.
  - Validation: −0.27, +0.03, +0.01, +0.49 (t 2.27), −0.19.
  - The step into T (the AUC-1-exposed part) contributes nothing in either window.
  - The step into T−1 is positive in both windows. It is usually the 10-year auction day, when ZN
    itself cheapens, so with the ZN hedge it partly measures the 10-year concession.
- **Level control.** I regressed gross on Δy_ZN over the window. Development: slope −0.26
  (t −4.3), R² 0.26, intercept 1.06 bp (t 2.12). Validation: slope −0.16 (t −2.6), intercept
  +0.51 (t 0.78).
  - With fixed durations the DV01-neutral spread is not level-neutral: it gains when yields fall.
  - The development edge is not a level bet in disguise, since the intercept is about equal to
    the mean.
  - In validation, the 2022 sell-off cost the spread about 0.4 bp an event.
- **10-year auction inside the window.** All 96 development events have one (100%). In
  validation 51 of 75 do (all 30-year events; most 20-year windows do not).
- **20-year events in validation.** With a 30-year auction inside the window: n 17, net −0.74
  (t −0.93). Without: n 12, net −0.33 (t −0.38). The 20-year leg on ZB shows no concession.
- **New issues vs reopenings (net).** Development: new issues 1.40 (n 32, t 1.91), reopenings
  0.86 (n 64, t 1.40). Validation: new issues 1.32 (n 27, t 1.19), reopenings −0.73 (n 48).
  New issues are stronger in both windows. This was not pre-registered, so it is only a round-2
  candidate.

## (c) Comparison with the literature

**Lou, Yan and Zhang (2013, RFS 26(8), https://doi.org/10.1093/rfs/hht034).** They find
on-the-run 2-, 5- and 10-year yields rising over the five days before an auction and falling
after, from 1980 to 2008, with no 30-year bond. The sign of the pattern carries over to the
30-year futures spread here:

- the pre-auction cheapening is H1 (+1.14 bp gross);
- the post-auction recovery is S1 (+0.96 bp gross in the reverse spread);
- the inverted V (S2) earns 2.45 bp gross.

The pattern is present in 2010-2014 and weak afterwards.

**Fleming, Liu and Nguyen, NY Fed Staff Report 1188
(https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf), Tables A2-A3.**
I took the paper's numbers from the pre-registration; I did not reread the paper offline. Table A2
gives the on-the-run 30-year pre-auction rise as 2.73 bp in the full sample, 6.31 bp in 2007-2014
and 1.61 bp in 2015-2024 (total, not significant). Table A3 gives 2.76 bp pre-auction for the first
off-the-run.

My hedged futures spread is smaller but decays the same way: 1.97 bp gross in 2010-2014, 0.32 in
2015-2018 and 0.47 for 30-year events in 2019-2022. Three things explain why it is smaller:

1. **Different instrument.** The UB contract tracks an off-the-run cheapest-to-deliver bond, not
   the on-the-run bond. A3 suggests the off-the-run bond cheapens about as much, but the futures
   basis can absorb part of the move.
2. **The hedge cheapens too.** The ZN hedge cheapens into the 10-year auction, which falls inside
   every 30-year window.
3. **Fixed durations.** The DV01 hedge uses fixed durations.

SR 1188's 30-year post-auction leg (−1.07 bp, not significant) matches S1's rebound in sign. The
post-2015 decay that SR 1188 attributes to investment funds taking most awards is visible here as
the flat 2015-2018 half and a zero validation.

## (d) Data problems

- **Start of the extract.** The extract's first session is 2010-06-08, so the 2010-06-10 auction
  has no entry session.
- **2014-10-03 vendor gap.** No bars exist that day. One event spans the gap within one contract
  (see deviation 11).
- **Marks.** No fallback marks were needed. Every kept leg had a 14:59 bar at entry and exit, UB
  in 2010-2011 included.
- **GSW cross-check.** I compared event gross with the change in the GSW 30-year minus 7-year
  zero-yield spread over the same dates: correlation 0.95 in development and 0.92 in validation,
  slope about 0.75. Sign and scale are right. A slope below 1 is expected, since futures CTD
  durations are shorter than 30 and 7 years.
- **Spot checks.** I recomputed three events by hand from raw bars (2010-11-10, 2022-11-10,
  2022-12-21) and matched them to four decimals.
- **Benchmark (b) coverage.** Under the pre-registered validity rules, half the development events
  and three-quarters of the validation events have no valid control. Kill 3 therefore rests on 46
  events.

## (e) What I would change in round 2 (development only, ten variants at most)

1. **Beta-neutral hedge.** Use a hedge ratio estimated on prior data, or an equal-yield-beta hedge
   in place of fixed-duration DV01. The level beta (−0.26, t −4.3) is noise, and in 2022 it cost
   about 0.4 bp an event.
2. **Macro-release filter.** Drop windows that contain CPI or payrolls, or report them apart. The
   validation sign depends on 2022-11-10 (CPI), and the step into T−4 often lands on a payrolls
   Friday. The extract has no release calendar; it would need adding.
3. **New issues only (February, May, August, November).** This was stronger in both windows, with
   the refunding as the mechanism. It is thin, at about four events a year.
4. **The inverted V (S2) as the primary rule.** It is the strongest development rule (Holm p
   0.043), but it doubles the orders and has its own validation risk.
5. **ZF as the hedge (S3).** This keeps the 10-year auction out of the hedge. In development it
   gives up about 0.3 bp.

None of these fixes the main problem: the effect is a 2010-2014 phenomenon.

## (f) In plain language

In the week before the Treasury sells new 30-year bonds, long-dated bonds tend to get a little
cheaper than 10-year notes as dealers make room for the new supply. I tested whether a futures
trade could capture this: sell the long-bond future and buy the 10-year future in equal risk five
days before the auction, and close on auction day.

From mid-2010 to 2018 the trade made about 1 basis point an event after costs, about USD 3,100 per
event at the desk's standard size. Almost all of that came in 2010-2014. In 2019-2022 it made
essentially nothing: +0.006 bp, and a loss if one inflation-report day is removed. Every
pre-registered test was technically passed, so the signal goes to the final out-of-sample check.
The honest reading is that the pattern has faded as the buyers of Treasury auctions have changed,
and it is unlikely to be worth trading.
