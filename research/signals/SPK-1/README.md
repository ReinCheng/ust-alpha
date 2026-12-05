# SPK-1 · Fed Board speeches outside FOMC meetings (ZF, ZN; minutes to a day): pre-registration

Written by Claude on 2026-12-05, before any futures price conditioned on a speech was read. Only the
speech table built by `scripts/fetch_fed_speeches.py` was looked at (row counts by year, role,
blackout flag and clock time; no price). Changes after this point go under "Amendments" with a date
and a reason; the original text stays.

Category: Macro events › Central bank communication between meetings (book A: minutes; H2 book B:
overnight to intraday). Study level **L1** (`PROCESS.md` section 1), on the fast track (section 2a):
Claude and Codex first, Grok and Antigravity from `research/signals/pending_studies.toml`. Source:
`research/ideas/screen_2026-12-05/SHORTLIST.md`, rows 2-4 and recommendation 1 (CX-053 as H1,
GK-309 as H2, GM-123 as a secondary).

```
name / family / version: SPK-1 / policy_communication.fed_board_speeches / v1
lineage:        CX-053, Swanson (2023), "The Importance of Fed Chair Speeches as a Monetary Policy
                Tool", AEA Papers and Proceedings 113, 394-400 (doi 10.1257/pandp.20231073); the
                long version read here: Swanson and Jayawickrema, "Speeches by the Fed Chair Are More
                Important Than FOMC Announcements" (v1.0, 2023-07-03, NBER conference paper
                f189220). GK-309, Bauer and Swanson, "A Reassessment of Monetary Policy Surprises and
                High-Frequency Identification", NBER WP 29939 (2022), NBER Macroeconomics Annual 37.
                GM-123, Istrefi, Odendahl and Sestieri, "ECB communication and its impact on
                financial markets", Banco de Espana WP 2431 (2024; version of 2025-08 read).
mechanism:      The Chair's speeches and testimony carry policy-path news as large as FOMC statements
                for 2-10 year yields; a 30-60 minute speech plus questions spreads that news over an
                hour or more. If the market under-reacts at the release, the first 15 minutes'
                move continues (H1). If risk is compensated or uncertainty resolved around these
                events as around FOMC meetings (FOMC-1), duration drifts up into them (H2).
question:       H1 (decides): after a Chair speech or testimony outside the FOMC blackout, does
                following ZF's first 15-minute move from minute 16 to minute 120 earn money after the
                desk's event-time cost, and more than the same clock on matched non-speech days?
                H2 (second primary, judged alone): does long ZN from the 15:00 mark of the session
                before to 30 minutes after the start earn money after cost?
target:         P&L per event in yield bp per unit (USD 3k DV01), and USD.
inputs+latency: the Board's speech table (release clock with time zone from each text's cover;
                public at the release); ZF and ZN 1-minute bars; H1 decides at S+15 and fills at the
                close of the next bar; H2 needs the speech scheduled before the 15:00 mark the
                session before (the Board's weekly calendar; section 6).
universe/time:  Chair speeches and testimony 2010-06-07 .. 2026-11-20 (holdout from 2023).
landing shape:  book A, about 9 trades a year (H1); book B, the same days (H2).
kill criteria:  section 7, fixed now.
```

## 0. Evidence read on 2026-12-05

- **Swanson and Jayawickrema (2023, v1.0; long version of Swanson 2023 AEA P&P, whose full text is
  paywalled and was not read)**, sections 2-3 read
  ([PDF](https://conference.nber.org/conf_papers/f189220.pdf)). Sample 1988-2019. The Chair gave
  847 speeches; the 364 kept are those that WSJ or NYT market commentary mentioned as having
  implications for interest rates (an **ex-post** filter we cannot use; secondary 2 is our ex-ante
  stand-in), plus 102 Vice Chair speeches. Times from 2010 come from the Board's text release time,
  the source used here. Windows: speeches S − 15 to S + 105 minutes, testimony S − 15 to S + 195.
  Table 1: standard deviation of the 10-year yield change 3.8 bp (Chair) vs 3.7 (FOMC), 2-year
  4.7 vs 5.2; mean changes about zero (10-year −0.1 bp). Table 2: mean absolute change per event,
  5-year 3.34 bp (Chair) vs 2.98 (FOMC), 10-year 2.71 vs 2.28; Vice Chair 10-year 1.14 bp. The
  paper measures impact only: no continuation, drift or trading result.
- **Bauer and Swanson (2022), NBER WP 29939** (abstract read, body not): adding Chair speeches
  doubles the number and importance of announcements; surprises are correlated with macro and
  financial data published before the announcement, which they remove by orthogonalising. That
  predictability is the paper's evidence that surprises are partly forecastable from public data;
  it is not a trading rule.
- **Istrefi, Odendahl and Sestieri, Banco de Espana WP 2431** (2025-08 version read in part): 304
  ECB meetings and about 5,100 inter-meeting events, 1999-2024; 90-minute windows for speeches with
  15-minute pre- and post-event medians. Inter-meeting events move markets about as much as or more
  than meetings at longer maturities (cumulative abnormal impact at one-year OIS 549 bp for meetings
  vs 658 bp for inter-meeting events, larger beyond that); about 60% of events move at least one
  asset abnormally. Euro area only; impact only.
- Not found: any paper reporting continuation after, or drift before, Fed speeches in Treasury
  prices (a short search; Neuhierl and Weber, JME 2019, relates speech tone to the fed funds futures
  slope and stock returns; abstract seen in a search result, not read).

## 1. Definitions

All clock times New York (America/New_York, with daylight saving). Prices from the study extract
(`ustalpha.studies.spk1`, built by `scripts/study_extract_spk1.py`); speeches from
`spk1.speeches()`.

1. **Items.** Rows of `spk1.speeches()` (one per speech or testimony text on federalreserve.gov).
   S = `time_et` on `date`: the release time printed on the text's cover ("For release on
   delivery, 12:00 p.m. EST"), converted to New York. Only rows with `time_source = "pdf"` are
   eligible; rows whose time comes from the site feed alone are listed, not traded (reason
   `time_not_on_cover`): where both exist the feed clock disagrees with the cover on 57 of 1,197
   rows, usually by hours, because before 2016 it often records the posting time.
2. **H1 events.** Items with `role` = "Chair" (Chair Pro Tempore included), `in_blackout` false
   (the Board's rule, the second Saturday before a scheduled meeting to the day after it; for
   meetings before 2017-01-31 from the Tuesday of the week before; `fed_speeches.md`),
   `time_source` "pdf", `prerecorded` false, `date` a CME session, and 08:00 ≤ S ≤ 14:45. Excluded and listed, with a
   reason: (a) a scheduled release inside [S − 5, S + 16]: an 08:30 BLS release
   (`configs/events/us_bls_0830_2009_2026.csv`), a 10:00 release
   (`configs/events/us_1000_rule_releases.csv`, any `rule_status`), the 14:00 FOMC minutes
   (`fomc_minutes_day`), or a 13:00 Treasury note or bond auction close
   (`configs/calendars/treasury_auctions_notes_bonds.csv`); (b) a second Chair item on the same date
   starting within 120 minutes of an earlier one (the earlier one is kept).
3. **Contract.** The front contract (`is_front`) of the session of S, for every price of the event.
   A return never spans two contracts (`PROCESS.md` section 2b).
4. **Price at a clock** P(t) = the close of the last 1-minute bar starting strictly before t, in
   that contract, searching back at most 5 minutes in the same session. A missing price: listed,
   not traded.
5. **H1 rule.** m = 10⁴ × (P(S + 15) − P(S)) / P(S), ZF price bp. Position sign(m) × one unit of ZF
   (USD 3k DV01; long after a rising price); m = 0: no trade, listed. Entry at P(S + 16) (the close of
   the bar starting at S + 15: one bar of latency), exit at P(S + 120).
6. **H2 rule.** Long one unit of ZN from the 15:00 mark of the session before the session of S
   (`PROCESS.md` section 2b, C1: close of the 14:59 bar, fallback the last bar 14:00-14:59; the
   session before = the last session with a mark) to P(S + 30). Same H1 event set.
7. **Returns.** P&L in yield bp per unit = position × (price bp) / D, price bp = 10⁴ × (P_exit −
   P_entry) / P_entry, D = ZT 1.9, ZF 4.1, ZN 6.3, ZB 13.5 (CRV-1). Positive is a profit.
8. **Costs (decision, `desk-v1`).** One order at USD 3k DV01 per leg end at the desk's cost per
   order; an order at a clock inside [S, S + 30] pays **four times** that cost (event time:
   `PROCESS.md` section 3, top-of-book depth about a quarter of normal; the PRE-1 convention). H1
   pays 4× at entry and 1× at exit; H2 pays 1× at entry and 4× at exit. **Stress (`tick-v1`):** one
   tick + USD 2.50 per contract per round trip, plus one extra tick for each event-time order.

## 2. Windows (`configs/holdouts.toml`, `[spk1]`; by speech date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design; Bernanke, Yellen, Powell's first year; inside Swanson and Jayawickrema's 1988-2019 sample |
| validation | 2019-01-01 .. 2022-12-31 | confirm (veto only) |
| holdout | 2023-01-01 .. 2026-11-20 | L1: declared now, not run; after the paper's sample |

Data: `data/studies/spk1` (reader `ustalpha.studies.spk1`): the CARRY-1 extract (ZT, ZF, ZN, ZB
1-minute bars, all hours, sessions before 2023) plus the speech table and the Board calendar rows
dated before 2023. The speech table was fetched on 2026-12-05 (`research/data_reports/fed_speeches.md`).

**Prior exposure, stated now.** Blackout days hold every FOMC-1 window (15:00 on T−2 to 15:00 on
T+1 lies inside the blackout, which runs to the end of T+1), so FOMC-1's development, validation and
holdout never read an SPK-1 event window. SEAS-1's holdout read 11:00-11:30 and 14:30-15:00 returns
of 2023-2026 and OFI-1's holdout read ZF 10-minute returns 2023-01..2025-07, both unconditional;
EOM-1's holdout read month-end 15:00 marks; SEAS-2 read every clock hour before 2023,
unconditionally. GK-112's 08:30 holdout (2024-01..2025-07, 08:25-09:05 on release days) stays untouched:
a holdout run would drop any event that reads a price inside that footprint (it is declared now). The screen of 2026-12-05 read no data. **Published facts
known about later years:** the Swanson and Jayawickrema sample ends in 2019; a 2025 seminar version
extends it to 2023 (title page seen in a search result, not read). No speech-conditioned price
statistic of any year was ever computed by this project.

## 3. Statistics

Per window: items, events, trades, exclusions by reason; mean gross and net per event (bp); NW t on
the event series (lag max(floor(4(T/100)^(2/9)), 2)); annualised Sharpe (events per year); hit rate;
best and worst event and the mean without each; leave-one-year-out t range; the stress; USD per
event at one unit; by year; by Chair (Bernanke to 2014-01-31, Yellen to 2018-02-03, Powell); by kind
(speech, testimony); by `time_source`.

**Benchmarks (reported, not tests).** (a) Zero. (b) Same clock on non-speech days: for each traded
event on date d at clock S, the same rule (same clock, windows, contract rule and costs) on the dates
d − 14, d − 7, d + 7, d + 14 that are CME sessions with no Board item of any role, outside every
blackout, not an FOMC statement or minutes day, and with no excluded release (definition 2a) in the
signal window; the mean over those found. H1 minus (b) per event, NW t on the event series.

**Diagnostics (reported).** (i) The impact: the ZF and ZN yield change over Swanson's window
[S − 15, S + 105] (testimony [S − 15, S + 195]): standard deviation and mean absolute value, against
the paper's Table 2. (ii) The correlation of m with the H1 holding-period return. (iii) For 2017-2018
events, the share listed on the Board calendar (`board_calendar()`) at the same clock (a check that
the time was public in advance; H2 needs it). (iv) Events with a scheduled release or auction inside
the holding window (not the signal window), reported separately. (v) H2 split into the overnight
part (15:00 mark to the close of the 08:59 bar of the session of S) and the rest.

## 4. Power, written down now

Counts from the speech table and the calendars (no price): development has 157 Chair items (dated
2010-06-07 .. 2018-12-31). Definition 2 removes 31 outside 08:00-14:45, 13 with no cover time,
12 in the blackout, 9 with a release in the signal window, 6 pre-recorded and 4 at weekends,
leaving **82 H1 events** (28 testimony; CME holidays and missing prices may remove a few more).
Validation: 30 of 56; holdout (not run): 24 of 38. Secondary 4 (other Board members): 183
development events.

- **H1.** The ZF yield change from S + 16 to S + 120 has a standard deviation of about 2 bp on speech
  days (own prior: 1.2-1.5 bp an hour on ordinary days, raised for event days; not measured). With
  n ≈ 82, t ≥ 1.5 needs a mean of about 1.5 × 2 / √82 ≈ 0.33 bp net; the cost with the
  event-time entry is about 0.25 bp (the screen's 0.1 bp round trip with four times on entry), so a
  pass needs a gross edge near 0.6 bp. The paper's mean absolute 2-hour 5-year change on (ex-post
  selected) Chair speeches is 3.34 bp; continuation of a sixth of it would be detectable. The paper
  gives no continuation figure.
- **H2.** A 15:00-to-S + 30 ZN hold spans about 20 hours, standard deviation about 5 bp: t ≥ 1.5
  needs about 0.84 bp a speech. FOMC-1's development drift was about +10 price bp (1.6 yield bp) per
  meeting over three days; nothing is published for speeches.

L1 is right: neither hypothesis has a literature effect the sample can detect with confidence.

## 5. Secondary family (development only; every variant counted; Holm, one-sided)

1. **ZN.** H1 with ZN in place of ZF (D = 6.3).
2. **Monetary-policy titles.** H1 on events whose `title` matches (case-insensitive) the frozen
   pattern `outlook|monetary policy|econom|inflation|labor market|employment|interest rate|balance
   sheet|normali[sz]ation|recovery`. Titles are on the Board's calendar before the event; this is
   the ex-ante stand-in for the paper's ex-post press filter.
3. **Testimony, long window.** H1 on testimony events only, exit at P(S + 210) (the paper's
   3.5-hour testimony window), S ≤ 13:15.
4. **Other Board members (GM-123).** Items with `role` in Vice Chair, Vice Chair for Supervision,
   Governor; the H1 filters and exclusions, also excluding any within 120 minutes of a Chair item;
   ZN; m over [S, S + 30]; entry at P(S + 31) (1× cost), exit at P(S + 90).
5. **Scaled.** H1 with w = clip(m / σ̃, −2, 2) / 2, σ̃ = the median |m| over the previous 24 H1
   events (strictly earlier; the first 24 are burn-in); costs × |w|.
6. **Pure pre-speech drift.** H2 with the exit at P(S) (before the release; 1× cost).

6 tests. Reported, not counted: the stress, by year, by Chair, the benchmarks, the diagnostics.

## 6. Expectations written down now

The prepared text reaches newswires at S, so most of the repricing should happen in the first
minutes; continuation needs news in the question period or slow diffusion, and a null is the likely
result. 2010-2015 sits at the zero lower bound, which damps ZT and part of ZF. The release time is
the text's embargo time; for testimony the hearing often starts at the same time but questions run
two to three hours. H2 assumes the speech was public by the 15:00 mark the session before: the Board
publishes the next week's speaking schedule on its calendar, but the archive here holds the
calendar only from 2017 (diagnostic iii). Speeches with no prepared text (moderated discussions,
interviews) are not on the Board's speech list and are not in the sample. Reserve Bank presidents
are not included: no free source with release times was found (data report).

## 7. Kill criteria (fixed now)

1. **Development:** mean net per event ≤ 0, or NW t < 1.5 → reject. H1 and H2 are judged
   separately; the Holm-adjusted one-sided p over {H1, H2} is reported, and a hypothesis whose
   adjusted p exceeds 0.067 (t = 1.5) is at most `watch`.
2. **Validation:** mean net per event ≤ 0 → reject.
3. **Benchmark:** if 1-2 pass but the rule does not exceed benchmark (b) in development, at most
   `watch`.
4. **Concentration:** if the development mean net without the best event is ≤ 0, at most `watch`.
5. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`).

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[spk1]` before any study; Claude and Codex study it alone from `research/briefs/signal_spk1_study.md`;
review; FINAL, `decision.json`, trials, registry, page.

## Amendments
