# PFD-1 · Post-FOMC drift in ZN, signed by the meeting's 2-year move: pre-registration

Written by Claude on 2026-12-05, before any price, yield or return was read for this study. What
was looked at:

- the FOMC calendars (`configs/calendars/fomc_events.csv`: dates, statement times, scheduled, SEP
  and press-conference flags; `configs/calendars/fomc_dates.csv`);
- the ZN session dates in `data/ref/v1/rolls_volume.parquet` (a volume-based reference table: root,
  session date, contract ids and symbols, no price), used only to count sessions between meetings;
- `configs/data_quality.csv`, `configs/holdouts.toml`, the CARRY-1 extract manifest (row counts);
- the Federal Reserve's table of target-rate changes (URL in section 1);
- the published results of neighbouring studies, listed under "Prior exposure" in section 2.

Changes after this point go under "Amendments" with a date and a reason; the original text stays.

Category: Macro events › Central bank (post-FOMC drift) (book D: weeks). Study level **L1**
(`PROCESS.md` section 1; candidate card 37 in `QUEUE_proposal_2026-12-05b.md`). It runs on the fast
track (section 2a): Claude and Codex first, Grok and Antigravity from
`research/signals/pending_studies.toml`. The holdout is declared and removed from the extract but not
run at L1.

```
name / family / version: PFD-1 / monetary_policy.post_fomc_drift / v1
lineage:        Brooks, Katz and Lustig, "Post-FOMC Announcement Drift in U.S. Bond Markets", NBER
                Working Paper 25127 (October 2018, revised April 2019; not peer-reviewed; partly
                funded by AQR). 157 scheduled meetings 1989-06..2008-10; per 1 bp of Kuttner
                fed-funds surprise the 10-year CMT yield moves 0.17 bp on the day, 0.60 bp by day 20,
                1.41 bp by day 50. The drift comes from meetings with a target change, and mostly
                from positive (hawkish) surprises. Indriawan, Jiao and Tse, JBF 123 (2021):
                post-announcement drift in US and German bond futures after the financial crisis,
                lasting about 15 days (abstract only). Section 4 gives the numbers in full.
mechanism:      A salient policy-rate surprise moves bond-fund investors with a lag. After a hike
                they pull money out of short and intermediate bond funds over the following weeks.
                Arbitrageurs absorb that extra supply slowly, so longer yields keep drifting in the
                direction of the surprise and partly revert after about 50 trading days.
question:       After each scheduled FOMC statement, does a ZN position that follows the meeting's
                2-year move (short after a hawkish move, long after a dovish one), sized by the
                move's scale, entered at 15:00 on the session after the statement and held for 20
                sessions, earn money after the desk's cost? Is it more than generic 2-day ZT
                momentum on non-FOMC dates?
target:         H1 (decides). P&L per meeting in yield bp per unit (USD 3k DV01 at |w| = 1), and USD.
inputs+latency: FOMC statement dates (published a year ahead); ZT and ZN 15:00 New York marks.
                The signal ends at the entry mark (the TSM-1 convention for 15:00-mark studies).
universe/time:  scheduled FOMC meetings 2010-06-23 .. 2026-09-16; forward from 2026-12.
landing shape:  book D, eight trades a year, 20 sessions each, about 60% of sessions in a position.
kill criteria:  section 7, fixed now.
```

**Sign, stated once.** Brooks, Katz and Lustig (BKL) regress the cumulative yield change from the
day before the meeting on the hawkish surprise (their equation 5: y(τ+j−1) − y(τ−1) on −Δr_u, where
Δr_u is the fed-funds futures *price* change). The slope is positive and grows with the horizon:
yields keep moving in the direction of the surprise. So the trade is continuation in yield: **short
ZN after the 2-year yield rose over the meeting, long ZN after it fell**. (Card 37's phrase "against
the sign of the 2-year move" refers to the ZT *price* move. In yield terms the position is with the
move.)

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.pfd1`). Durations
(fixed, as in CRV-1, AUC-1, TSM-1 and AUC-2): D = ZT 1.9, ZF 4.1, ZN 6.3, ZB 13.5. USD per point
of price: ZT 2,000; ZF, ZN, ZB 1,000.

1. **Meetings in scope.** Rows of `fomc_events.csv` (the extract's copy: `pfd1.fomc_events()`) with
   `scheduled` = "1", by statement date `date`. Unscheduled statements (2019-10-04, 2020-03-03,
   2020-03-15, 2020-03-19, 2020-03-23, 2020-03-31, 2020-08-27) are never traded. They are flagged
   when they fall inside a hold.
2. **C1 mark and grid** (`PROCESS.md` section 2b). The C1 mark of contract c on session s is the
   close of c's 1-minute bar starting 14:59 New York on s. Fallback: the close of c's last bar
   starting 14:00-14:58 on s; otherwise there is no mark. For each root R, the grid G_R is the
   sessions on which R's front contract (`is_front`) has a C1 mark. A session excluded in
   `quality.csv` (`action` "exclude", `root` "*" or R, `schema` "*" or "ohlcv-1m"; in development
   2014-10-03) has no mark. G = G_ZN is the trading clock. A session without a mark is spanned by the
   next return and is never a reason to drop a meeting.
3. **Daily single-contract return.** For root R and consecutive sessions j−1, j of G_R, let c be the
   front contract on j. Then Δy_R,j = −10⁴ (P_j^c − P_{j−1}^c) / P_{j−1}^c / D_R, in yield bp, with
   C1 marks of c. Positive Δy means the yield rose. On the session the front switches, c is the new
   front and its mark on j−1 is its mark as the second contract: the position rolls at 15:00 on the
   session before the switch. If c has no mark on j−1, its last earlier C1 mark is used and the case
   is listed. A return never spans two contracts.
4. **Window move.** ΔY_R(d0, d1] = Σ Δy_R,j over the sessions j of G_R dated after d0 and on or
   before d1.
5. **Meeting clock.** For a statement on date τ:
   - a = the last G session dated before τ (normally T−1);
   - T* = the first G session dated on or after τ (normally T);
   - e = the G session after T* (normally T+1): the **entry** session;
   - x = the 20th G session after e (normally T+21): the **exit** session.

   Minimum spacing (session dates of the roll table): 27 sessions between consecutive scheduled
   statements (2013-12-18 to 2014-01-29), median 30, maximum 64 (2020-01-29 to 2020-04-29). So x is
   always at least six sessions before the next meeting's T−2. That is where FOMC-1 H1 enters, so
   holds never overlap each other or FOMC-1's window.
6. **Signal (surprise proxy).** s = ΔY_ZT(a, e] in 2-year yield bp: ZT from the 15:00 mark before the
   statement to the 15:00 mark of the session after it. Positive s is hawkish. **Why this measure and
   not a 13:55-14:30 ZT move** (secondary 6 tests that one):
   - BKL's surprise and response are close-to-close daily measures. Their drift is measured from the
     close of the meeting day.
   - Press conferences (from 2011-04; every meeting from 2019) carry policy news largely independent
     of the statement. FRBSF WP 2025-30 Table 1, as recorded in FOMC-1's pre-registration: the
     correlation was +0.23 in 2011-2022 and −0.27 after the March 2022 liftoff. A 13:55-14:30 window
     sees only the statement and can mis-sign meetings where the press conference reversed it.
   - Since 2019 the day-0 15:00 mark falls during the press conference. The day +1 mark sees the
     whole reaction and is the entry mark, so the signal is known at entry.
   - Statement times changed (12:30, 14:00, 14:15). The 15:00 marks are the same at every meeting.
   - Cost: the two sessions also carry non-FOMC news (data on day +1). That dilutes the surprise
     and biases toward finding nothing.
7. **Scale and size.** σ̃ = the median of |s| over the 16 most recent earlier scheduled meetings with
   a defined s. At least 8 are needed; development needs 8 meetings of burn-in. The median is taken
   across window boundaries but never uses a later meeting. The size is w = clip(s / σ̃, −1, 1).
   The scale is rolling, so a meeting is sized against its own regime: zero-lower-bound moves are
   small, 2022 moves are large.
8. **H1 position.** Position −w × USD 3k DV01 in ZN, opened at the C1 mark of e and closed at the
   C1 mark of x. It rolls per definition 3. A meeting with w = 0 is flat and scores zero.
9. **P&L.** Gross g = w × ΔY_ZN(e, x] in yield bp per unit; USD = 3,000 × g. A hawkish w > 0 gains
   when ZN's yield keeps rising.
10. **Costs (decision, `desk-v1`).** Each order of |w| × USD 3k DV01 costs |w| × c_ZN, where c_ZN
    is the desk's cost per order at USD 3k DV01 in bp. This is the decision-size rate applied
    pro rata; the extract holds only the 3k cost. Orders per meeting: entry 1, exit 1, two per roll
    inside (e, x]. Cost = |w| × c_ZN × (2 + 2 n_rolls); net n = g − cost.
11. **Stress (`tick-v1`).** One tick of the contract on the trade date (`instruments`, matched on id,
    symbol and date) plus USD 2.50 per contract per round trip. A roll counts as one more round trip.
    The cost is converted to price bps at the entry mark (10⁴ × tick / P + 10⁴ × 2.50 / (V × P), V
    the USD per point), divided by D, and multiplied by |w|.
12. **Exclusions** (in this order; every in-scope meeting ends as traded, flat or listed with its
    first reason):
    1. **burn-in**: fewer than 8 earlier meetings with a defined s;
    2. **after the extract**: x would fall on or after 2023-01-01 (the 2022-12-14 meeting; its
       exit, about 2023-01-17, lies in the removed period);
    3. **no ZT or ZN mark** at a, e or x in the required contracts after the fallbacks of
       definitions 2-3 (expected: none).
13. **Target changes** (secondary 2). These are the scheduled statements that changed the
    fed-funds target, taken from the Federal Reserve's table
    (https://www.federalreserve.gov/monetarypolicy/openmarket.htm, read 2026-12-05; it lists
    effective dates, the day after each statement below):
    - development: hikes on 2015-12-16, 2016-12-14, 2017-03-15, 2017-06-14, 2017-12-13, 2018-03-21,
      2018-06-13, 2018-09-26 and 2018-12-19 (9);
    - validation: cuts on 2019-07-31, 2019-09-18 and 2019-10-30; hikes on 2022-03-16, 2022-05-04,
      2022-06-15, 2022-07-27, 2022-09-21 and 2022-11-02 (9). The hike of 2022-12-14 is excluded by
      12.2. The cuts of 2020-03-03 and 2020-03-15 were unscheduled.

    The decision is public at the statement, before entry. The holdout list is read from the same
    page when the holdout is run.

## 2. Windows (`configs/holdouts.toml`, `[pfd1]`; by statement date)

| window | dates | scheduled meetings | trades (H1) | target changes | use |
|---|---|---|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | 69 (44 at the zero lower bound, 25 from the 2015-12 liftoff) | **61** (8 burn-in) | 9 hikes | design; gate on the 25 post-liftoff trades |
| validation | 2019-01-01 .. 2022-12-31 | 31 | **30** (2022-12-14 excluded) | 3 cuts, 6 hikes kept | veto only |
| holdout | 2023-01-01 .. 2026-09-30 | 30 (2023-02-01 .. 2026-09-16) | 30 | read at run time | L1: declared, not run (raised to L2 only after dev and val pass) |
| forward | 2026-12-01 .. 2028-12-31 | about 16 | about 16 | — | new meetings only: the one fully clean confirmation |

- The 2026-10-28 meeting is a buffer. Its hold (to about 2026-11-26) runs into November 2026, which
  the 2025-08..2026-11 quick-test panel and OFI-1F's calibration period have already read.
- Development trades: 36 at the zero lower bound (2011-06-22 .. 2015-10-28) and 25 after liftoff
  (2015-12-16 .. 2018-12-19). 32 development meetings had a press conference and 35 an SEP. Every
  validation and holdout meeting has a press conference.
- Counts come from the calendars. The exact grid may move an entry or exit by a session, never a
  meeting.

**The zero-lower-bound issue.** From 2010-06 to 2015-11 the target never moved. The 2-year yield
was anchored by calendar and threshold guidance, so its meeting moves were small and carried
balance-sheet and guidance news, not target surprises. BKL's mechanism (salient target increases
lead to fund outflows) cannot work without a target change. Their own Table 3 Panel A (no target
change) shows no drift. Their long sample to 2018-03 (Table A2) adds the zero-lower-bound meetings
with almost no fed-funds-surprise variance, so it neither supports nor refutes the drift in those
years. H1's rolling scale gives zero-lower-bound meetings full weight. Kill criterion 2 therefore
requires the 25 post-liftoff trades to stand on their own, and the zero-lower-bound split is
reported.

**Data.** `data/studies/pfd1` (reader `ustalpha.studies.pfd1`, built by
`scripts/study_extract_pfd1.py`). It is a copy of the CARRY-1 extract: ZT, ZF, ZN and ZB 1-minute
bars, all hours, front and second contract, sessions 2010-06-07..2022-12-30; rolls; instruments;
sessions; quality; GSW; EFFR. Added: `fomc_dates.csv` and `fomc_events.csv` rows dated before
2023-01-01, and the desk's cost per order at USD 3k DV01 for each of the four roots (not the table).
Nothing from 2023-01-01 on is in it.

**Prior exposure, stated in full.** Family `monetary_policy.post_fomc_drift`. Footprint: ZN 15:00
marks from T+1 to T+21 after scheduled statements (ZF, ZT, ZB in secondaries), signed by the ZT
move T−1 → T+1.

- **FOMC-1** (validated, holdout run once on 2026-11-30, `research/signals/FOMC-1/HOLDOUT.md`).
  - Its studies read ZN (and ZT, ZF, TN, ZB, UB in development cells) 15:00 prices from T−2 to T+1
    at every scheduled meeting 2010-2022. The development family included T..T+1 and T−2..T+2
    windows.
  - Its holdout read ZN from T−2 to T+1 at all 31 meetings 2023-02..2026-10. It published the gross
    per meeting (`holdout_fomc1_events.csv`), so **ZN's move over PFD-1's signal window is public
    for every holdout meeting.**
  - It read ZT only as the sum of 20 daily returns ending at T−2, published as a sign
    (`zt_trend_up`). Those sessions overlap most of the previous meeting's PFD-1 hold.
    ZT on T and T+1 of 2023-2026 was never read.
  - Its "other days" placebo read ZN 3-day returns on every session 2023-01..2026-10 more than two
    sessions from any statement (713 windows). That covers almost every PFD-1 hold session, but
    unconditionally and as one aggregate mean.
  - A quote replay read ZN bid and ask at T−2 and T+1 for the 8 meetings from 2025-12.
  - **No statistic of ZN after T+1 conditioned on the meeting's move was ever computed**, in any
    window.
- **What this author saw while writing.** Checking FOMC-1's output files for their columns, I saw
  the holdout JSON's aggregate fields (status, placebo mean and t) and the first two rows of
  `holdout_fomc1_events.csv` (meetings 2023-02-01 and 2023-03-22: ZN T−2..T+1 gross and the ZT trend
  sign). These are published FOMC-1 results. None is a PFD-1 statistic.
- **TSM-1** (rejected in development). It computed a 21-session ZT trend with weekly holds,
  2010-2022. Its FOMC-week diagnostic showed the validation profit concentrated in weeks containing
  a statement in 2020 and 2022 (`TSM-1/claude/REPORT.md`; dev +0.09 bp a week, t 0.14, in 68 FOMC
  weeks). Its review asked for an FOMC-conditioned follow-up, and PFD-1 partly answers it. **So
  PFD-1's validation window is not blind**: I know that pre-meeting ZT trend-following around the
  2020 and 2022 statements paid. Those weeks overlap PFD-1's first one or two hold sessions; the
  meeting-move sign and the 20-session hold were not computed. TSM-1's holdout (2023-2026) was never
  run. TSM-1 is also negative prior evidence on front-end momentum in 2010-2018.
- **ZQ-1** (holdout not run; corrected 2026-12-06 after the Fable ZQ-1 review, this line first said
  "holdout run ... read outright ZQ settlements 2023-2026"). ZQ-1 read ZQ settlements to 2022-12-30
  only; its holdout was never run (no HOLDOUT.md, script, commit or run log; the ZQ-1 extract stops on 2022-12-30). No Treasury future was read.
- **HLW-1** (rejected) read ZT, ZF and ZN marks to 2022 for a 6-month reversal of short-rate moves.
  CARRY-1, FLY-1, CYCLE-1, POL-1 and SUP-1 read the same marks to 2022 for other signals; none
  conditioned on FOMC meetings.
- **Other holdout runs over 2023-2026 Treasury prices**, all unconditional to meetings:
  - EOM-1: ZN 15:00 marks on month-end windows 2022-07..2026-10; almost every PFD-1 hold contains
    one.
  - SEAS-1: 14:30-15:00, 14:55-15:00 and 11:00-11:30 returns every day 2023-2026.
  - SEAS-2c: UB evenings.
  - OFI-1: strip flow and ZF 10-minute returns, 2023-01..2025-07.
  - AUC-1b: UB on auction days 2024-08..2026-11.
  - COMBO-1: the daily P&L panels of these sleeves.
  - The 2025-08..2026-11 quick-test panel and OFI-1F's calibration (2025-12..2026-11) were also
    seen.
- **Published claims about the holdout era.** Gemini app summaries in `research/lit/gemini_app/`
  (unverified) say the drift "flipped sign 2010-2021" (catalogue 2026-12-01) and is "partial after
  2015, no after 2022 (Brooks et al. 2018; Sangani 2025)" (stir 2026-12-02). A search on 2026-12-05
  found no "Sangani 2025" paper and no Treasury replication of BKL. The claims stay unverified.
- **Public knowledge.** The realized policy path and broad yield moves of 2023-2026 are public. For
  example, 10-year yields rose for weeks after the September 2024 cut, a dovish meeting followed by
  higher yields. I know some such episodes in outline, of both signs.
- **Consequence for the holdout.** No rule on PFD-1's target (ZN after T+1, conditioned on the
  meeting move) was chosen or computed from 2023-2026 prices. Under `PROCESS.md` section 4 the
  window is therefore not spent, and it stays the holdout. But the signal window's ZN move is
  public, the author has macro knowledge of the period, and validation is partly seen. So:
  - a holdout result is labelled **partly exposed holdout**;
  - the use field cannot go beyond `forward watch` until the forward window (meetings from
    2026-12-01) is read;
  - the forward window is the one fully clean confirmation.

## 3. Statistics

Per window (development and validation separately, never pooled; the holdout once):

- meetings by outcome (traded, flat, excluded with reason); share hawkish (w > 0) and dovish; mean
  |w|;
- mean gross, mean cost and mean net per meeting (bp, and USD at USD 3k DV01 per unit), median, sd,
  hit rate;
- NW t of the per-meeting series ordered by statement date (lag max(floor(4(T/100)^(2/9)), 2));
  annualised Sharpe (eight meetings a year);
- best and worst meeting and the mean without each, leave-one-year-out t range, by year;
- hawkish and dovish meetings separately; the `tick-v1` stress;
- development also at the zero lower bound (36 trades) and after liftoff (25) separately.

**Benchmarks** ((e) is a test; the others are reported):

- (a) **Zero.**
- (b) **Unconditional ZN after meetings.** Long ZN at |w| = 1 over the same (e, x] windows: the
  post-meeting drift of being long. The same costs apply.
- (c) **ZN's own meeting move.** H1 with s replaced by ΔY_ZN(a, e] and its own rolling σ̃ (16
  meetings, at least 8). This separates the 2-year surprise from long-end momentum. Report H1 − (c)
  per meeting with its NW t.
- (d) **TSM-1-style 1-month ZT trend.** H1 with s replaced by ΔY_ZT over the 21 G_ZT sessions ending
  at e, with its own rolling σ̃. This asks whether the meeting move adds anything to the plain
  1-month trend at the same dates. Report H1 − (d) with its NW t.
- (e) **Non-FOMC placebo (a test).** The same rule anchored on every G session p whose 2-session
  signal window (G[p−2], G[p]] contains no statement, scheduled or not:
  - signal ΔY_ZT(G[p−2], G[p]];
  - scale = the median |signal| over the placebo anchors of the previous 252 G sessions (at least
    100);
  - w clipped at ±1; entry at p, exit at G[p+20]; desk cost as in definition 10;
  - holds may contain FOMC days;
  - the anchor lies in the same window as the meeting sample, and its exit lies before 2023-01-01.

  Report the mean net per anchor (NW t with lag 20 over the overlapping anchors) and **H1 mean net
  minus the placebo mean net**. This is generic 2-day ZT momentum on non-meeting dates.

**Diagnostics** (reported, not tests):

1. **BKL-style slopes**: the OLS slope of ΔY_ZN(e, G[e+k]] on s for k = 5, 10, 20, 40 (capped at
   the next meeting's T−2), and of ΔY_ZN(a, e] on s (the impact), with HAC t (Newey-West, lag 2).
   This is the paper-comparable number: bp of ZN drift per bp of 2-year move.
2. **Where the drift sits**: the mean of w × ΔY_ZN over hold sessions 1-5, 6-10, 11-15 and 16-20.
3. **Sign only**: H1 with |w| = 1.
4. **Latency**: H1 with the signal ending at the close of ZT's 14:29 bar on day e (30 minutes
   before entry).
5. **Overlaps**:
   - H1 with each hold's EOM-1 month-end window returns (E−3 to E 15:00 marks) removed;
   - the holds containing an unscheduled statement, listed;
   - the correlation of the per-meeting P&L with FOMC-1 H1's (T−2..T+1 long ZN) and with TSM-1's
     sign at e.
6. **Subsets**: SEP and non-SEP meetings; press-conference and other meetings (development); target
   changes alone, in both windows.

## 4. Power, written down now

**Noise (own estimate, not a measurement).** ZN's yield-equivalent daily change in 2010-2018 has a
standard deviation of about 5.5 bp (normal volatility near 85 bp a year), so about 24 bp over 20
sessions. Card 37 used 15 bp, which looks low: FOMC-1 measured 60-75 price bps over three days,
about 10-12 bp of yield. With E[w²] ≈ 0.66 (a normal s clipped at its median), the per-meeting P&L
has an sd of about 0.81 × 24 ≈ 19.5 bp.

**Minimum detectable mean** (NW t ≥ 1.5; MDE = 1.5 × sd / √n):

| sample | n | standard error | MDE per meeting |
|---|---|---|---|
| development | 61 | 2.5 bp | **3.7 bp** |
| development, post-liftoff | 25 | 3.9 bp | (kill 2 needs only > 0) |
| validation (sd about 27 bp with 2020 and 2022) | 30 | 4.0 bp | — |
| holdout | 30 | about 3.6 bp | — |
| forward (first two years) | 16 | about 4.9 bp | — |

**Literature size translated to ZN** (own arithmetic from BKL tables read in the PDF; ZN's CTD sits
near the 7-year point, so 7Y rows are used).

1. **The response.** BKL's response from day 1 to day 20, per bp of Kuttner surprise:
   - all scheduled meetings (Table 2): 7Y 0.22 → 0.64, so a drift of about **0.42**; 10Y 0.17 →
     0.60 (HAC SE 0.31 at day 20);
   - target-change meetings (Table 3B): 7Y 0.21 → 0.86, about **0.65**;
   - non-change meetings (Table 3A): 7Y 0.20 → 0.07, **no drift**;
   - positive surprises on target changes (Table 4A, which includes unscheduled meetings): 7Y 0.22 →
     2.20, about **2.0**.
2. **Mapping to the 2-year signal.** The 2-year moves 0.46 bp per bp of surprise on the day. Day 0
   2-year moves are only partly the fed-funds surprise (Table 2, 2Y day-1 R² 0.18), so the drift
   per bp of our 2-year move lies between about 0.15 and 0.9 (all meetings) and up to about 1.4
   (target changes).
3. **The signal's scale.** E[w × s] ≈ 1.1-1.4 σ̃. Own guess of σ̃: 2-3 bp in development, about
   8-10 bp in 2022.
4. **Expected gross per development trade:**
   - all meetings: about 0.4-3 bp (0.15-0.9 × 1.2 × 2.5);
   - BKL's split taken literally (drift only at the 9 hikes): about 0.4 bp averaged over 61
     trades.

   The expected development t is 0.15-1.2, most likely below 0.6.

**Verdict on power.**
- The test detects only an effect at or above the top of the literature's range. A development
  rejection is weak evidence against BKL.
- Under no effect, the chance of passing kill criteria 1-4 is about 0.067 × 0.8 × 0.9 × 0.5 ≈ 2.4%.
- At the literature's central size, the chance is about 10%. Hence L1.
- Desk cost is about 0.1 bp a trade (two orders at about 0.05 bp, the rounded public figure, times
  |w|, plus a roll in about a third of holds). Cost is negligible against the noise, and edge over
  cost is not the issue.
- Money at 1 bp a trade: about USD 24k a year (USD 95 a day), annual Sharpe about 0.15. At 3 bp:
  USD 72k a year, Sharpe about 0.43. A pass is a diversifier, not a book.

## 5. Secondary family (development only; every variant counted; Holm, one-sided)

1. **Hawkish only.** H1 on meetings with w > 0; others flat. This is BKL's asymmetry (Table 4: the
   drift is almost entirely after positive surprises).
2. **Target-change meetings only** (definition 13): 9 trades in development. BKL Table 3: the drift
   comes from target-change meetings.
3. **Long hold.** Exit at the C1 mark of the earlier of G[e+40] and the next scheduled meeting's
   T−2 session. BKL's response peaks near day 50; the cap keeps FOMC-1's window untouched.
4. **ZF instead of ZN** (D 4.1). BKL's drift peaks at 3-5 years; the outflows are from short and
   intermediate funds.
5. **ZT instead of ZN** (D 1.9, USD 2,000 a point). Continuation at the front end itself (Sihvonen's
   1-2 year momentum).
6. **Statement-window surprise.** H1 with s replaced by ZT's yield move from S−5 to S+30 minutes on
   T*, where S is `statement_et`:
   - price at a clock = the close of ZT's last 1-minute bar starting strictly before the clock, in
     the front contract of T* (FOMC-1 definition 3);
   - this is 13:55-14:30 for 14:00 statements;
   - its own rolling σ̃ (16 meetings, at least 8);
   - the same entry, hold and costs as H1.

6 tests. Reported, not counted: the stress, by year, the zero-lower-bound split, the benchmarks
other than (e), the diagnostics.

## 6. Expectations written down now

- **Development.** The 36 zero-lower-bound trades should average near zero (no target changes), with
  a few large guidance and balance-sheet meetings (2013) dominating them. The 25 post-liftoff trades
  hold all 9 hikes, but those hikes were well telegraphed and their 2-year moves small. My prior is a
  development mean net of 0-1 bp with t below 1, so a rejection by kill criterion 1 is the likely
  outcome.
- **Validation.** It contains the 2019 cuts, the 2020 shock (the scheduled March meeting was
  replaced by unscheduled actions) and the 2022 hikes. In 2022 yields kept rising after most
  meetings. Validation will probably look better than development; that is why it only vetoes.
- **What a result would mean.** A pass would give the library its first multi-week policy sleeve,
  starting exactly where FOMC-1 H1 exits. A fail closes post-FOMC drift in ZN at the 20-session
  horizon for this data. Secondaries 2-4 show whether a longer hold or the belly would have done
  better.

## 7. Kill criteria (fixed now)

Judged at `desk-v1`, USD 3k DV01 per unit.

1. **Development:** mean net per meeting ≤ 0, or NW t < 1.5 → reject.
2. **Development, post-liftoff:** mean net over the 25 trades from 2015-12-16 to 2018-12-19 ≤ 0 →
   reject. BKL's mechanism needs target changes.
3. **Placebo:** development H1 mean net minus benchmark (e)'s mean net ≤ 0 → reject. That would be
   generic 2-day ZT momentum, not FOMC drift.
4. **Validation:** mean net per meeting ≤ 0 → reject.
5. **Stress:** if 1-4 pass but the development mean net under `tick-v1` ≤ 0, the verdict is at most
   `watch`.
6. **L1 → L2:** if 1-4 pass, Grok and Antigravity study it blind from the same brief, then round 2.
   Then one holdout run by Claude:
   - H1 mean net ≤ 0 → reject;
   - otherwise `validated` if NW t ≥ 1.0, else `watch`;
   - labelled a partly exposed holdout (section 2), with the use field capped at `forward watch`.

   The forward window (meetings from 2026-12-01) is read after 16 meetings, with mean net > 0
   required before any other use.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b):
- this file, `[pfd1]` and a `pending_studies.toml` entry come before any study, and the
  pre-registration commit is pushed before dispatch;
- the extract is built once by `scripts/study_extract_pfd1.py`;
- Claude and Codex study it alone from `research/briefs/signal_pfd1_study.md`; Grok and Antigravity
  use the same brief when their quota is free;
- then review, and round 2 only if a rule passes development and validation;
- the holdout only at L2;
- then FINAL, `decision.json`, trials, registry, page.

## Literature checked (2026-12-05)

- Brooks, Katz and Lustig, NBER WP 25127. The abstract page https://www.nber.org/papers/w25127
  lists no journal version; neither did a search on 2026-12-05. Its full text was read from
  https://www.nber.org/system/files/working_papers/w25127/w25127.pdf. Read: Tables 1-4, A1-A3;
  section 4.1 (the Kuttner surprise); pp. 2, 10-22.
  - Sample: 157 scheduled meetings 1989-06-05..2008-10-29, 59 with target changes. Robustness: a
    long sample of 224 meetings to 2018-03-21 (64 target changes; Tables A2-A3). Long-sample 10Y
    response: 0.18 (day 1), 0.63 (day 20, HAC SE 0.29), 1.40 (day 50, SE 0.46).
  - Kuttner surprises on meeting days: mean −0.99 bp, sd 6.78 bp; sd 9.58 bp on target-change
    days, 4.30 bp otherwise.
  - Mutual-fund evidence: Tables 5-7, A10-A13; not used for the rule.
- Indriawan, Jiao and Tse, "The FOMC announcement returns on long-term US and German bond futures",
  *Journal of Banking & Finance* 123 (2021), doi 10.1016/j.jbankfin.2020.106027. Record and abstract:
  https://ideas.repec.org/a/eee/jbfina/v123y2021ics0378426620302880.html . The full text was refused
  (HTTP 403), so its sample period, surprise measure and sizes are **unverified**.
- Neuhierl and Weber, "Monetary Momentum", BFI WP (2020): an equity drift around FOMC
  (https://bfi.uchicago.edu/working-paper/monetary-momentum). Not bonds; not used.
- Searched and not found: a peer-reviewed or central-bank replication of BKL on Treasuries after
  2008, and "Sangani 2025".

## Amendments
