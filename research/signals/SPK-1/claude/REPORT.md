# SPK-1 round 1: Claude's study

Signal: Fed Chair speeches and testimony outside the FOMC blackout, Treasury futures response.
Pre-registration `research/signals/SPK-1/README.md`; brief `research/briefs/signal_spk1_study.md`.
Code `study.py` (deterministic; about 9 s); numbers `results.json`; trials `trials.jsonl`
(28 rows); per-event table `events.csv` (dates, clocks, roles, directions, derived returns only);
item-level exclusions `exclusions.csv`. Run id `claude-r1-20261205`, decision cost `desk-v1` at
USD 3k DV01 per order, stress `tick-v1`. Units: yield bp per unit of USD 3k DV01 (1 bp = USD 3,000).

**Round-1 verdict: H1 reject, H2 reject.** H1 earns +0.15 bp net in development (t 0.83) and is
no better than the same rule at the same clock on matched non-speech days. H2 loses money in both
windows.

## (a) What I did, and every interpretation or deviation

Every item of the pre-registration is implemented. The places where the text needed a reading are
listed here.

1. **Items and filters (definition 2).** Chair rows of `spk1.speeches()` by speech date per
   window. Each item gets the first failing reason, in this order: `time_not_on_cover`
   (`time_source` is not `pdf`), `prerecorded`, `in_blackout` (the table's flag), `not_cme_session`,
   `outside_0800_1445`, `release_in_signal_window` (a release at a clock in [S − 5, S + 16], both
   ends included), `same_day_within_120`. After prices come `missing_price` and `m_zero` (listed,
   not traded). The identity items = trades + listed exclusions is asserted in code. Development
   gives **157 items → 82 events → 78 trades (4 with m = 0)**. That is the pre-registration's
   power count of 82. Its split differs only because the reasons are counted in a different order:
   counted alone, the filters hit 39 outside the window, 13 without a cover time, 13 in the
   blackout, 9 with a release, 9 pre-recorded and 4 on non-session days. Validation gives
   56 → 30 → 28 (2 with m = 0), again the pre-registered 30.
2. **Releases (2a).** 08:30 BLS rows, every 10:00 row (any `rule_status`), 14:00 FOMC minutes
   (from `fomc_dates.csv`; this matches the table's `fomc_minutes_day` on all 842 rows), and note
   or bond auctions whose `closing_time_comp` is 13:00. I read "a 13:00 Treasury note or bond
   auction close" literally. Auctions closing at other times (mostly 11:30 FRNs) are reported but
   not excluded. None of them falls in any H1 signal window, so the reading changes nothing. Every
   calendar was cut to rows dated before 2023 at read time.
3. **Same-day rule (2b).** The earlier item can be any Chair item on that date with a clock (cover
   or feed). It excludes nothing in either window.
4. **Contract and clocks.** Every price of an event comes from the front contract (`is_front`) of
   the session of S. The bars' front map matches `rolls()` on all 3,237 sessions for ZF and ZN.
   P(t) is the close of the last bar starting strictly before t, at most 5 minutes back, in the
   same session. H1 uses P(S) (the bar starting S − 1), P(S + 15) (bar S + 14), the entry P(S + 16)
   (bar S + 15, one bar of latency) and the exit P(S + 120) (bar S + 119). Clock audit: one trade
   per window used a fallback bar somewhere. No entry bar starts at or before the signal bar.
5. **H2.** The C1 mark of the session before is the close of the 14:59 bar, with a fallback to the
   last bar 14:00-14:59. It is taken in the front contract of the session of S, so across a roll
   it is the new front's price (positions roll at 15:00 the session before). The session before is
   the last earlier session with a mark. The H2 event set is the H1 event set after the filters,
   including the 4 + 2 events with m = 0 (H2 does not use m): 82 and 30 trades.
6. **Event-time cost.** I apply 4× the desk cost per order to orders at clocks in (S, S + 30]. The
   pre-registration writes [S, S + 30] and also prices secondary 6's exit at P(S) at 1×. P(S) is the
   close of the bar before S, so the half-open interval satisfies both statements. Result: H1 pays
   4× on entry and 1× on exit, H2 1× on entry and 4× on exit, S4 1× and 1×, S6 1× and 1×. The
   stress is one tick plus USD 2.50 per contract per round trip, plus one tick per event-time order.
   The tick is looked up by instrument id, symbol and date together, and contracts per unit come
   from the DV01 at the entry price with D fixed.
7. **Benchmark (b).** Dates d ± 7 and d ± 14 that are CME sessions with no speech-table row of any
   role, outside my own implementation of the blackout rule (it matches the table's flag on all 842
   rows), not an FOMC statement day (scheduled or unscheduled) or minutes day, and with no
   definition-2a release in the signal window. The same rule runs at the same New York clock. A
   matched day with m = 0 counts as 0 P&L; one with a missing price is skipped.
8. **Statistics.** Newey-West with Bartlett weights, lag max(floor(4(T/100)^(2/9)), 2) = 3 here.
   p-values are one-sided normal (t = 1.5 ↔ p = 0.067, as in kill 1). Holm is applied over
   {H1, H2} and over the six secondaries. The deflated Sharpe covers the 8 strategy variants (H1,
   H2, S1-S6), with the cross-variant standard deviation of per-event Sharpe. The two benchmarks are
   logged as trials but are not strategy variants: `n_variants_evaluated` = 10.
9. **Secondaries.** S2 uses the H1 trades whose title matches the frozen pattern. S3 runs on
   testimony events with S ≤ 13:15 (27 events, 25 trades). S4 applies the H1 filters with the same
   [S − 5, S + 16] release window, the same-day rule within the other-member group, and an exclusion
   within 120 minutes of any timed Chair item. Five S4 trades have a release in (S + 16, S + 31],
   inside their 30-minute signal window; they are listed, not removed. In S5, σ̃'s history is the 24
   previous H1 events with a defined m (m = 0 included); the first 24 are burn-in, leaving 55
   trades.
10. **Causality self-checks (all pass, in both windows).** I scrambled every ZF close from each H1
    event's exit clock on: m, position, entry price and gross were unchanged on all 78 + 28 events.
    Scrambling from S + 15 on left m and position unchanged. Scrambling ZN from each H2 exit left
    entry and gross unchanged on all 82 + 30. Shifting every speech time by +60 minutes changed the
    event set only through the clock window, releases and m = 0 (development 78 → 74 trades;
    validation 28 → 26). No time-independent filter changed (asserted).

## (b) Results

Desk net at USD 3k DV01, per event:

| | window | n | net bp | NW t | gross bp | stress bp | Sharpe/yr | hit | USD/event |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 | development | 78 | +0.150 | 0.83 | +0.249 | −0.119 | 0.23 | 0.53 | +451 |
| H1 | validation | 28 | +0.210 | 0.45 | +0.309 | −0.057 | 0.23 | 0.50 | +630 |
| H2 | development | 82 | −0.219 | −0.52 | −0.083 | −0.507 | −0.18 | 0.49 | −658 |
| H2 | validation | 30 | −0.035 | −0.05 | +0.101 | −0.309 | −0.02 | 0.50 | −106 |

Holm-adjusted one-sided p over {H1, H2}: H1 0.41, H2 0.70. Deflated Sharpe (8 variants): H1 0.21,
H2 0.02.

**Concentration.**
- H1 development: best 2010-08-27 (Jackson Hole) +6.38, worst 2013-05-22 (the taper testimony)
  −7.01. Mean without the best +0.069, without the worst +0.243. Leave-one-year-out t ranges 0.20
  (2010 dropped) to 1.33.
- H1 validation: best 2022-06-17 +8.34. Mean without it −0.091.
- H2 development: best 2011-11-09 +10.5. Mean without it −0.35. Leave-one-year-out t −1.46 to
  +0.06.

**Benchmark (b): matched non-speech days at the same clock.**
- H1 development: matched days for 73 of 78 events (147 days). Benchmark net +0.202 (t 1.17),
  gross +0.286 (t 1.65). H1 − (b) = **−0.029 bp (t −0.12)**.
- H1 validation: H1 − (b) = +0.025 (t 0.06).
- H2 development: H2 − (b) = −0.38 (t −0.72). H2 validation: −0.57 (t −0.82).

Following the first 15 minutes earns about as much on ordinary days at those clocks as on speech
days. The small H1 gross is generic intraday continuation, not a speech effect.

**H1 breakdowns (development, net).**
- By Chair: Bernanke 40 trades +0.41 (t 1.53), Yellen 31 −0.19, Powell 7 +0.16. Validation is all
  Powell (+0.21, n 28).
- By kind: speech 52 trades +0.17, testimony 26 +0.10. Validation: speech +0.45 (23), testimony
  −0.91 (5).
- By time source: every trade has a cover time. By flag: cover and feed agree on 71 trades
  (+0.22); differ on 7 (−0.56).
- By year: positive in 6 of 9 development years, negative in 2013-2015.
- Long trades (after a rising price) lose −0.30 (45); short trades earn +0.77 (33, t 2.9). This
  is descriptive only: development yields drifted up on balance, and the rule has no side
  hypothesis.

**Diagnostics.**
- (ii) corr(m, the H1 holding-period price return): development Pearson 0.14 (p 0.21), Spearman
  0.17; validation 0.27 (p 0.17). Positive but weak and not significant. Gross by |m| tercile is
  flat (+0.18, +0.31, +0.25 bp): larger first moves do not continue more.
- (iii) Board calendar: 2017-2018 has 16 events, 14 after the calendar's first row (2017-03-23);
  13 are on the calendar on the same date and 11 at the same clock. In 2019-2022, 29 of 30 are on
  the same date and 25 at the same clock. H2's assumption (time public the day before) holds for
  about 80-85% of events where it can be checked, and cannot be checked before 2017.
- (iv) Releases in the H1 holding window (S + 16, S + 120): 4 development trades (a CPI release
  and three 13:00 auctions), mean +0.36; without them +0.14. None in validation. On 08:30-release
  days (release before S), development: 20 trades −0.21 vs 58 others +0.27; validation 8 at +0.24
  vs 20 at +0.20. Two development trades fall on FOMC minutes days (mean −3.71; one is 2013-05-22,
  whose 14:00 minutes come after the 12:00 exit). No development trade falls on a statement day.
  Two validation trades fall on unscheduled-statement days, which the pre-registration does not
  exclude: 2019-10-04 (+0.06) and 2020-08-27, the framework statement and Jackson Hole (−3.28).
  Validation net without them is +0.35 (n 26).
- (v) H2 split (gross, ZN yield bp): development overnight −0.25 (t −0.64), rest +0.17 (t 0.87);
  validation +0.03 and +0.07. There is no pre-speech drift in either part.

**Secondary family (development only; Holm one-sided over 6).**

| test | n | net bp | NW t | Holm p |
|---|---:|---:|---:|---:|
| S1 ZN in place of ZF | 78 | −0.047 | −0.21 | 1.00 |
| S2 monetary-policy titles | 44 | +0.578 | 1.94 | 0.157 |
| S3 testimony, exit S + 210 | 25 | −0.032 | −0.06 | 1.00 |
| S4 other Board members (ZN, 30/31/90) | 157 | −0.124 | −1.24 | 1.00 |
| S5 scaled by m / σ̃ | 55 | −0.024 | −0.18 | 1.00 |
| S6 pure pre-speech drift (exit P(S)) | 82 | −0.117 | −0.31 | 1.00 |

H1 on S5's 55 events earns −0.009, so scaling adds nothing. S2 is the only positive line. Its
mean without the best event is +0.44 and its leave-one-year-out t runs 1.37-2.86. It is spread over
all three Chairs (Bernanke +1.00, Yellen +0.28, Powell +0.13), but it does not survive Holm (0.157).

**Kill criteria (section 7).**

| | H1 | H2 |
|---|---|---|
| 1 development: mean > 0 and t ≥ 1.5 | **fail** (+0.150, t 0.83) | **fail** (−0.219, t −0.52) |
| 1 Holm p ≤ 0.067 | fail (0.41) | fail (0.70) |
| 2 validation mean > 0 | pass (+0.210) | **fail** (−0.035) |
| 3 exceeds benchmark (b) in development | fail (−0.029) | fail (−0.383) |
| 4 mean without the best > 0 | pass (+0.069) | fail (−0.352) |
| 5 L1 → L2 | not reached | not reached |
| **verdict** | **reject** | **reject** |

## (c) Comparison with the literature

**Swanson and Jayawickrema (2023), Tables 1-2, through diagnostic (i).** I measured the yield change
over [S − 15, S + 105] for speeches and [S − 15, S + 195] for testimony, on the H1 event set.

| | development ZF | development ZN | validation ZF | validation ZN | paper (Chair) |
|---|---:|---:|---:|---:|---:|
| mean \|Δy\|, all events | 2.12 | 2.28 | 2.22 | 2.10 | 5y 3.34, 10y 2.71 |
| speech / testimony | 1.74 / 2.88 | 1.85 / 3.14 | 1.87 / 3.61 | 1.84 / 3.16 | |
| sd, all events | 2.92 | 3.13 | 3.72 | 3.36 | 10y 3.8, 2y 4.7 |
| mean \|Δy\|, matched non-speech days | 1.33 | 1.41 | 1.45 | 1.52 | |

Chair events move ZF and ZN about 1.6 times as much as the same window on matched days, and
testimony moves them more than speeches, as in the paper. Our levels are about two-thirds of the
paper's. Its 364 speeches were selected ex post because the press linked them to rates, while we
keep every eligible text. Our yields are also futures-implied with fixed durations (ZN is not the
10-year). So impact is replicated in direction and rough size. The paper reports no continuation
or drift, and we find none: the move is real, but its sign after 15 minutes does not predict the
next 104 minutes beyond what the same rule earns on any day (corr 0.14; H1 − (b) ≈ 0).

**Bauer and Swanson (2022).** I read only the abstract: surprises from Fed announcements, Chair
speeches included, are partly predictable from public data released before them. H2 and S6 test
the simplest trading form of that idea, a pre-announcement duration drift into Chair speeches.
There is none: S6 −0.12 bp, H2 −0.22 bp in development, and below matched days. This does not
test their orthogonalisation, which conditions on macro surprises; we did not use one.

## (d) Data problems

- **Time sources.** The rule trades only cover times. 13 development and 3 validation Chair items
  have only the site feed's clock and are listed, not traded. On 7 development trades the feed
  clock disagrees with the cover. Those trades average −0.56, which is noise at n = 7, but shows
  the trade depends on using the cover time. A cover time is an embargo time: delivery can start
  minutes later, and for testimony the questions run for hours after S.
- **Scheduling.** The calendar exists only from 2017-03-23, so H2's "public the day before"
  assumption is checked for 44 of 112 events (about 80-85% at the same clock). For 2010-2016 it is
  assumed.
- **Speeches without text.** Discussions, interviews and panels are not on the Board's speech list
  (about 100 "Discussion" entries on the 2017-2022 calendar), so the sample misses some of the
  Chair's most market-moving remarks. Reserve Bank presidents are absent.
- **Unscheduled statements.** Two validation events coincide with unscheduled FOMC statements
  (2019-10-04, 2020-08-27). The pre-registration's exclusion list does not cover them.
- **Two speech rows share a URL basename across kinds** (2010-06-09, 2010-09-30, 2011-05-12:
  testimony and speech the same day). Item ids are `kind:basename`. In each pair the speech has a
  feed-only time and is not traded.

## (e) What I would change in round 2

1. Fold unscheduled FOMC statements (and any 14:00 or 14:30 Fed release) into the release
   exclusion, and decide before any rerun whether H2 should drop events before 2017, where
   scheduling cannot be shown.
2. Pre-register S2 (monetary-policy titles) as its own hypothesis with validation as the veto. It
   is the only line with a development t near 2, but after Holm it is noise, and the title list was
   written without data, so it is fair to test. Expect about 20 validation events: low power.
3. Judge any continuation rule against benchmark (b) as the primary test, not zero. The same clock
   on non-speech days earns +0.29 bp gross (t 1.65). An absolute test would credit speeches with
   generic intraday momentum.
4. Do not tune the signal or holding windows (5, 10, 30 minutes): with about 9 events a year,
   every extra window is a forking path, and nothing here suggests a better one (gross is flat in
   |m|).

## (f) In plain words

When the Fed Chair gives a speech or testifies on a normal day (not in the quiet period before a
Fed meeting), Treasury futures move more than usual: about 1.6 times the move at the same hour on
ordinary days. We asked two questions. Does the first 15-minute move keep going over the next hour
and three-quarters? Do bonds rise into these speeches from the afternoon before? On 2010-2018 data
the first trade made +0.15 bp per speech after the desk's costs, too little to tell from luck, and
the same trade at the same time on days with no speech made as much. The second trade lost money.
2019-2022 agreed. Both ideas are rejected. The speeches matter for prices, but by the time the
first 15 minutes are over the market has already priced what they say.
