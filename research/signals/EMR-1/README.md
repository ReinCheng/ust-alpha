# EMR-1 · Equity month-end reversal in Treasury futures (ZF, the session after a month end): pre-registration

Written by Claude on 2026-12-06. **This rule was not found by a hypothesis written down before the
data were seen. It was found by search.** The Fable review of XMOM-1
(`research/audit/fable_review_2026-12-05/XMOM-1.md`, section 4.3, and its work folder `XMOM-1_work/`,
`diag3` to `diag7`) looked at about 25 statistics on the development and validation windows along one
search path and found that in the first session after a month end ZF moves against the S&P's return
over the month just ended. **Development and validation are therefore not evidence for EMR-1. They
are used below only to check that the studies' code reproduces what Fable computed. The decision
rests on the holdout window 2023-03-20..2026-11-20, which no one has read for this footprint
(section 2), and on a forward window from December 2026.**

What was looked at for this registration: Fable's review and the outputs in its work folder (numbers
Fable computed; nothing was recomputed), the project records of every earlier study and holdout run
that touches month turns (READMEs, FINALs, HOLDOUT plans, holdout scripts and their committed CSVs,
`configs/holdouts.toml`), the literature notes named in the mechanism paragraph, and the NBER
abstract page of Harvey, Mazzoleni and Melone (fetched 2026-12-06). No price, return or bar was read
by Claude for this registration. Changes after this point go under "Amendments" with a date and a
reason; the original text stays.

Category: Calendar and flows › Month-end rebalancing (book C: one session). Study level **L2**
(`PROCESS.md` section 1), on the fast track (section 2a), with the changes in section 8: round 1 is a
code identity check with no gate, and there is no round 2 variant search.

```
name / family / version: EMR-1 / flows.month_end_rebalancing_reversal / v1
                (alias neighbour of REB-1's flows.balanced_rebalancing: same mechanism, the session
                after the month-end rebalance instead of the days before it; and of EOM-1's
                calendar_flow.month_end_extension: same mark, other side of it)
lineage:        lead from the Fable review of XMOM-1 (2026-12-06), section 4.3 and its draft card;
                mechanism from Harvey, Mazzoleni and Melone, "The Unintended Consequences of
                Rebalancing", NBER WP 33554 (March 2025, revised January 2026),
                https://www.nber.org/papers/w33554 (section "Mechanism").
mechanism:      Balanced funds, pensions and target-date funds rebalance to fixed stock-bond weights
                at month end. After an equity gain they buy bonds into the month-end index mark,
                after a loss they sell. If dealers absorb that flow, Treasuries give part of it back
                in the next session.
question:       In the session after each month end (2023-03..2026-10, then forward), does ZF move
                against the sign of the ES return of the month just ended, enough to pay the desk's
                cost at USD 3k DV01 per order?
target:         H1 (decides). P&L per trade in yield bp per USD 3k DV01 of ZF, and USD.
inputs+latency: ES 1-minute bars (signal ends five minutes before the entry mark); ZF 1-minute bars
                (entry at the mark on the month's last session E, exit at the mark on E+1).
universe/time:  month ends 2010-07 .. 2026-10 (development and validation seen); holdout month ends
                2023-03 .. 2026-10; forward from the 2026-12 month end.
landing shape:  book C, one trade a month held one session, always in (long or short).
kill criteria:  section 7, fixed now.
```

**Candidate card (`PROCESS.md` section 1).**

| field | content |
|---|---|
| question | Does −sign(ES month return) predict ZF over the next session (mark to mark)? Benchmark: zero, and the constant short over the same sessions (ES rises in about two months of three). Falsified by a holdout mean net ≤ 0, NW t < 1.0, or long trades (after an ES fall) that lose. Decision it changes: whether a one-session month-turn sleeve enters the forward book next to EOM-1. |
| sample | One trade a month, no overlap. 44 holdout trades; 24 to 36 forward trades. S.d. about 6.2 bp a trade (Fable, 2011-06..2023-02 at 15:00): the holdout detects a net mean of about 0.9 bp at t 1.0 and 1.4 bp at t 1.5. |
| portfolio fit | Enters at the month-end mark where EOM-1 (long the last three sessions) exits; after an ES-up month it is short duration right after EOM-1's long. One session, about 12 trades a year; no overlap with FOMC-1 holds except when a statement falls on E+1. Common stress: months when stocks and bonds move together (2022). |
| level | L2: one holdout run by Claude, then a forward ledger. Development and validation may be read only to check code. |

## 1. Definitions

All clocks America/New_York. Data from the study extract (`ustalpha.studies.emr1`); the holdout and
forward runs use the same definitions on data they build later.

1. **Index clock.** c(m) = **15:00** for months m up to 2020-12 and **16:00** for months from 2021-01.
   Bloomberg moved the pricing time of its US-dollar bond indices from 15:00 to 16:00 ET on
   14 January 2021 (NISA, Callan and the NY Fed, in `research/lit/eom_refinements_2026-12-01.md`
   section 3); the first month end at 16:00 is 2021-01-29. Both ends of a trade use the clock of the
   month of its entry (the December 2020 trade runs 15:00 on 2020-12-31 to 15:00 on 2021-01-04).
2. **ZF mark** of contract k at clock c on session s (`session_date`): the **open of k's 1-minute
   bar starting at c** on s (the first trade at or after c:00:00). No fallback: without that bar, k
   has no mark at c on s.
3. **ES mark** for clock c on New York date d: the **close of the ES bar starting at c − 6 minutes**
   (14:54 or 15:54), that is the last price five minutes before the entry. No fallback. The ES
   contract is the extract's (the previous New York day's most traded outright).
4. **Month end E_m(c).** The last session of calendar month m (by `session_date`) on which the ZF
   front contract (`is_front`) has a mark at c and ES has a mark at c. A session without both marks
   (early close, holiday, vendor gap) is skipped, as in `PROCESS.md` convention C1.
   **E+1** = the first later session on which the ZF front has a mark at c.
5. **Signal.** x_m = the ES return from the ES mark on E_{m−1}(c(m)) to the ES mark on E_m(c(m)),
   chained across the days in between inside one ES contract; at a change of the day's ES contract
   the move from the old contract's last close of the earlier day to the new contract's first open of
   the later day is dropped (Fable's convention; changes fall mid-quarter, not at month ends). For
   every month except January 2021 E_{m−1}(c(m)) is simply last month's E.
6. **Position.** s_m = −sign(x_m): **short ZF after an ES gain, long after an ES loss.** x_m = 0 → no
   trade (listed). Size: **USD 3k DV01 of ZF per order**, fixed; no scaling by |x| or volatility.
7. **Contract.** The ZF front (`is_front`) of session E+1 (`PROCESS.md` section 2b: a position is
   rolled at the mark of the session before the switch, so a trade opened on E when the front
   switches on E+1 is opened in the new front). Entry = that contract's mark at E, exit = its mark at
   E+1. If it has no mark at E, the month is excluded and listed.
8. **Returns.** Gross g_m = s_m × 10^4 × (P_exit / P_entry − 1) / 4.1 (yield bp; the project's fixed
   ZF duration; ZN 6.3 in secondary 2). USD per trade = 3,000 × net.
9. **Costs (decision, `desk-v1`).** Two orders a trade (in and out), each USD 3k DV01, at the desk's
   ZF cost per order (`desk_cost.toml` of the extract). Net n_m = g_m − 2c. One session a month at the
   month-end mark is a liquidity peak (15:55-16:05 carried about 20% of month-end cash volume in
   2025; lit note above), so `desk-v1` is used as is, not as an event-time floor.
   **Stress (`tick-v1`):** one tick of the contract on the trade date (`instruments`, matched on id,
   symbol and date) plus USD 2.50 per contract per round trip, in price bps at the entry mark
   (10^4 × tick / P_entry + 10^4 × 2.50 / (1,000 × P_entry)), divided by 4.1.
10. **Windows** are assigned by the date of E (section 2). Rows of `quality.csv` touching E or E+1
    are listed, never used to exclude a month.

**Departure from Fable's sketch (one, stated).** Fable's card used the 14:55 ES mark at both clocks.
This registration moves the ES mark with the clock (15:55 from 2021-01), so the signal covers the
month up to the same index close that sets the rebalancing trade. Before 2021 the two are identical;
from 2021 the studies count the months where the two give different signs (a description, no P&L).

## 2. Windows (`configs/holdouts.toml`, `[emr1]`; by the date of E)

| window | month ends E | trades | clock | status | use |
|---|---|---|---|---|---|
| development | 2010-07 .. 2018-12 | 102 | 15:00 | **seen by search (Fable)** | code identity check only |
| validation | 2019-01 .. 2023-02 | 50 | 15:00 to 2020-12 (24), 16:00 from 2021-01 (26) | **seen at 15:00**; the 16:00 version of the last 26 never computed | identity check and description; no gate |
| holdout | 2023-03 .. 2026-10 | 44 | 16:00 | **never read for this footprint** (below) | decides reject or watch, once |
| forward | 2026-12 .. 2028-11, then .. 2029-11 | 24, then 36 | 16:00 | data that do not exist yet | decides validated |

The month turn 2026-11-30 → 2026-12-01 lies after the holdout end and before this registration: it is
a buffer, scored in no window. The first development trade uses the 2010-06-30 mark only as the start
of its ES month.

Data: `data/studies/emr1` (reader `ustalpha.studies.emr1`, built by `scripts/study_extract_emr1.py`):
the frozen REB-1 extract's ES bars, sessions, instruments and quality rows unchanged, plus ZF and ZN
1-minute bars (front and second contract) 07:00-17:00 New York rebuilt on the REB-1 construction and
checked equal to it before 16:00; sessions 2010-06-07..2023-03-17; the desk's cost per order at
USD 3k DV01 for ZF and ZN only.

### 2a. Why development and validation are not evidence: the search, stated in full

Fable's review of XMOM-1 decomposed XMOM-1's one-month look-back (a month-long ZF hold) by session
and then tested the month-end session from several sides. Its own count is **about 25 statistics on
one search path**, all on development and validation at the 15:00 clock (ES 14:55 marks, ZF 15:00 bar
open, gross yield bp per trade):

| look (Fable work file) | what was computed | result |
|---|---|---|
| diag3 | slope of the ZF return over the first k = 1, 2, 3, 5, 10 sessions after month end, and over the rest of the month, on the calendar-month ES return; development, validation, pooled | first session −3.85 bp per 10% (t −3.73) pooled; the rest of the month −3.86 (t −0.79); no growth after one session |
| diag3 | first three sessions split by the sign of the ES month; sign rule by year | up −2.37, down +1.79 (t of the difference −2.45) |
| diag4 | placebo: next-session ZF on the trailing 21-session ES return for every entry session E−5 .. E+4, development, validation, pooled; all other days | only E reaches \|t\| ≥ 1.5 (−3.36 per 10%, t −2.98); other days +0.16 (t 0.6, 2,976 days) |
| diag4 | sign rule at E with the 21-session ES return, ZF and ZN, by year; unconditional; up/down split | ZF dev +1.731 (NW t 4.11), val +0.566 (0.53); unconditional first-session long ZF −0.25 (t −0.49) |
| diag5 | sign rule, calendar-month vs 21-session ES, ZF and ZN, through a second code path | **ZF calendar-month: development 102 trades +1.683 (NW t 4.26), validation 50 trades +1.268 (1.16)**; ZN +1.823 (4.46) / +1.118 (1.10); 13 of 14 years positive |
| diag6 | first-session ZF on the ES month and ZF's own month together | ES −1.59 bp per s.d. (t −3.50) pooled; own bond month +0.54 (t 0.91) |
| diag7 | the calendar-month rule on XMOM-1's 141 decision months (2011-06..2023-02) | dev 91: +1.722 (4.09), hit 63%, s.d. 4.43, without best +1.61; val 50: +1.268 (1.16), hit 56%, s.d. 8.53, without best +0.76; pooled +1.561 (3.29), s.d. 6.18 |
| diag7 | after the index clock moved | **the 26 months 2021-01..2023-02: −0.08 bp a trade**; January and February 2023 lost about 23 bp together |

**Trial count registered: N = 25** (Fable's count). A stricter count of distinct candidate rules on
the path (hold 1-10 sessions, entry E−5..E+4, two ES look-backs, ZF or ZN, not all crossed) lies
between 25 and about 50. One-sided Bonferroni bars: 2.88 at N = 25, 3.09 at N = 50. Development
(t 4.09-4.26) clears both; validation alone (t 1.16) clears neither; the pooled 141-month t 3.29 clears
both one-sided bars, clears N = 25 two-sided (3.09) and sits exactly on the N = 50 two-sided bar (3.29). None of this counts as evidence,
because the rule was chosen after these windows were seen; the count is stated so that the holdout
result is read with it in mind. Fable's looks are the record of run `claude-f-r0-20261206` for this ID (the trial schema allows only the four fleet agents; Fable 5.2 is a Claude model).

**The post-2021 weakness.** At the 15:00 clock the rule earned nothing in the 26 months after the
index clock moved (−0.08 bp a trade). Three readings, which the seen data cannot separate: the effect
moved to 16:00 with the index mark (then the holdout at 16:00 should show it); it ended when the
stock-bond correlation turned positive in 2021-2022; or it was never there. **The registered 16:00
clock has never been tested by anyone in any window.** Secondary 1 (15:00 throughout) is kept so that
the holdout can tell the first reading from the others.

### 2b. Prior exposure, stated in full

**Development and validation (2010-06..2023-03-17): fully seen.**

- **Fable's XMOM-1 review** (2026-12-06): the 25 looks above, on this exact footprint at 15:00.
- **XMOM-1** (Claude and Codex round 1, 2026-12-03/04; Grok's L2 study running, same extract):
  month-long ZF holds from the month-end 15:00 fill, signed by ES look-backs of 1 to 24 months
  (secondary 1 is the one-month look-back). The first session after month end is inside every hold,
  never split out by the studies.
- **REB-1** (Claude and Codex, rounds 1-2): daily ZN 15:00-to-15:00 positions (ZF, TN, ZB, UB as
  secondaries) whose month-end weight on E is sign(−Calendar): **long bonds over E → E+1 after
  equities beat bonds, the opposite of EMR-1**, mixed into a daily series; Codex's "last five signal
  dates only" cell +0.006 bp a day (t 0.13). Fable's REB-1 review: ZN in the last five business days
  split by the Calendar signal, difference −0.19 (t −0.41), development.
- **EOM-1** (four studies, 2010-06..2022-06): the unconditional daily profile E−9 .. E+3 and the
  first-three-sessions placebo on ZN: "no reversal in the first days of the next month" (FINAL). This
  read the unconditional E → E+1 session; it was never conditioned on equities.
- **EQS-1** (Claude and Codex): the ES month return at month-end 15:00 marks 2010-2022, conditioning
  STIR contracts and ZT three-month holds (which contain E → E+1).
- XA-1, VVR-1, TAIL-1 and PRE-1 read ES before 2023 for other questions. Gemini Deep Research #7
  (`research/lit/gemini_app/month_end_2026-12-02.md`, unverified, external) reported its own month-end
  ZN figures through 2026-09 and proposed a post-16:00 fade (TN, 16:00 on E to 09:45 on E+1, after a
  day-E rally), not conditioned on equities.

**Holdout dates (2023-03-20..2026-11-20): never read for this footprint.** Checked against every
holdout run in the repository (AUC-1b, EOM-1, FOMC-1, OFI-1, ONI-1, SEAS-1, SEAS-2c; COMBO-1 replays
them) and every data build:

- **The ZF return from E to E+1 was never computed, at either clock, conditioned or not.**
- **EOM-1's holdout** (2022-07..2026-10) read ZF and ZN at the 15:00 marks of E−3 and E only (the
  close of the last bar before 15:00; per month in `holdout_eom1_months_ZF.csv`). Its placebo holds
  start on a month's third session (`holdout_eom1.py`, `range(firsts + 5, i_e − 5)` with entry three
  sessions earlier), so **no E+1 mark was read**. No 16:00 mark was read. So the 15:00 entry mark of
  secondary 1 is known; its exit is not.
- **FOMC-1's holdout** read ZN 15:00 three-session holds that span E → E+1 at four meetings in the
  window (2023-11-01, 2024-01-31, 2024-05-01, 2024-07-31), gross per meeting published
  (`holdout_fomc1_events.csv`); a ZF/ZN/ZB/UB basket was reported on its conditional subset. ZN, 15:00,
  unconditional on equities.
- **SEAS-1's holdout** read, on every session to 2026-11-20 (E+1 included), the ZN, UB and TN move
  from the previous 15:00 to 14:30 and 14:30-15:00 (signal inputs and daily P&L, unconditional, never
  grouped by month turn). The 15:00-to-14:30 move of ZN on E+1 is most of a 15:00 version of
  secondary 2. No ZF rule was scored.
- **OFI-1's holdout** read ZF 10-minute fades 08:35-14:55 and five-root tick-rule flow to 2025-07;
  **ONI-1's** read ZN 18:30-03:00 after strip flow 13:00-16:00 (ZF flow included) on every session to
  2026-11-20, and ZN top of book at 18:30 for its cost; SEAS-2c and AUC-1b read UB and ZB; all
  unconditional on equities.
- **ES:** no ES bar dated 2023-03-18 or later was read by any extract or holdout run. ES futures
  settlements of 2023-2026, month ends included, were read by the TAIL-1 option panel build
  (`scripts/build_es_option_tail.py`, `research/data_reports/es_option_tail.md`) to price options; it
  published implied-volatility aggregates, no ES return and nothing about Treasuries. **The S&P 500's
  monthly path of 2023-2026 is public knowledge to the author** (the sign of most months is known);
  the ZF move in the following session is not. Footnote 32 of Harvey et al. (via Fable's REB-1 review)
  says their equity-minus-bond results are stronger through 2025: public information about these
  years, for the equity leg.
- **Unrun holdouts that share the dates and hold ZF or ZN month turns:** `[reb1]` and `[xmom1]`
  (same dates, ES-conditioned), `[eqs1]`, `[pre1]` (ZF, ZN and ES 09:30-10:30 on ISM days, which
  include every E+1), `[vvr1]`, `[tail1]`, `[cycle1]`, `[mmom1]`, `[tsm1]`, `[hlw1]`, `[fly1]`,
  `[roll2]` (FND is E in February, May, August and November). This run reads ZF and ZN at E and E+1
  (16:00 and 15:00 marks, and the 10:00 mark of E+1 for one description) and ES month-end marks.
  Afterwards an XMOM-1 or REB-1 holdout on these dates is neighbour-exposed and needs a forward window
  (`[xmom1]` already records this for REB-1), and the others list this run as prior exposure.

**Label: holdout, never read for this footprint, neighbour reads recorded.** The forward window is the
only fully clean confirmation, and the verdict text says so.

## 3. Statistics

Per window, never pooling development with validation, the holdout read once: trades (long, short),
mean gross, mean cost and mean net per trade (bp; USD at USD 3k DV01; USD a year), median, s.d., hit
rate, NW t of the trade series in date order (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe
(√12), best and worst trade and the mean without each, leave-one-year-out t range, by year, the
`tick-v1` stress; long trades (ES fell) and short trades (ES rose) separately.

**Benchmark (b), reported, not a gate:** the constant short ZF over the same sessions and contracts;
H1 − (b) with its NW t. H1 − (b) is twice the mean of the long trades spread over all months, so it
measures what the ES sign adds to a month-turn short.

**Descriptions (holdout and round 1; not tests, never filters):**

- the **10:00 split**: g from the mark on E to the open of the 10:00 bar on E+1, and from there to the
  mark on E+1 (ISM Manufacturing is released at 10:00 on the first business day: a flow reversal
  should sit before it, a data-day effect after it);
- the **stock-bond correlation sign**: trades split by the sign of the correlation of daily ES and ZF
  mark-to-mark returns over the 63 sessions ending at E (causal);
- quarter-end months against the others; months where the 14:55 and 15:55 ES marks give different
  signs (count only).

## 4. Power, written down now

S.d. about 6.2 bp a trade (Fable, 141 months at 15:00), so the holdout's standard error is about
0.93 bp. Fable's pooled gross is 1.56 bp; the desk cost is about 0.1 bp a trade (two orders), so a net
of about 1.46 bp if the pooled number held: expected holdout t ≈ 1.6, P(t ≥ 1.0) ≈ 0.72. At half of it,
Fable's allowance for selection: expected t ≈ 0.8, P(t ≥ 1.0) ≈ 0.41. At zero: P(t ≥ 1.0) ≈ 0.16, and
about 0.08 once the long-trade check (gate 3, about 10-15 long trades if the public index history is a
guide) is added. **The holdout can reject the rule or put it on watch; it cannot validate it.** Forward:
with 24 more trades the pooled holdout-and-forward standard error is about 0.75 bp (expected t ≈ 1.95
at the pooled net, ≈ 1.0 at half; P(t ≥ 2.0) about 0.48 and 0.15); with 36 it is about 0.69 bp
(expected t ≈ 2.1). At the pooled net the sleeve makes about USD 4,400 a trade, USD 53k a year at
USD 3k DV01.

## 5. Secondary family (at most three; reported in every window, never decide; Holm one-sided)

1. **S1, the 15:00 clock throughout** (ZF; ES 14:55 marks): Fable's development clock. If H1 at 16:00
   works in the holdout and S1 does not, the effect moved with the index mark; if neither works, it
   decayed or was not there.
2. **S2, ZN** in place of ZF at the registered clocks (duration 6.3; the desk's ZN cost per order).
3. **S3, the slope**: OLS of the ZF gross return over E → E+1 on x_m (bp per 10% ES move) at the
   registered clocks, with NW t. The continuous form of the hypothesis.

3 tests. Reported, not counted: benchmark (b), the stress, the descriptions, by year.

## 6. Expectations written down now

The seen windows say +1.6 bp a trade at 15:00 to 2020 and nothing in 2021-2023. Expect the holdout
mean to be well below Fable's pooled number: the effect was selected as the best of about 25 looks,
its validation t was 1.16, and its last 26 seen months were flat. My prior that the holdout passes
the watch gate is about one in three. A pass would make it the first equity-conditioned Treasury
signal to survive out of sample (XMOM-1, REB-1 and VVR-1 have not); a fail closes the month-turn
corner of the rebalancing family in futures.

## 7. Gates (fixed now)

**Round 1 (development and validation): no gate.** The studies check their code against Fable's
numbers (section 8, brief). A study that cannot reproduce them must explain every difference before
the holdout plan is written; a mismatch is a code question, never a verdict.

**Holdout** (Claude, once, H1 at `desk-v1`, USD 3k DV01 per order, the 44 trades of 2023-03..2026-10):

1. mean net ≤ 0 → **rejected**;
2. NW t of the net series < 1.0 → **rejected**;
3. mean net of the long trades (x < 0) ≤ 0 → **rejected** (applied only with at least 5 long trades;
   with fewer the verdict note says the conditional leg could not be checked);
4. otherwise → **watch**, use **forward watch**. No `validated` from the holdout.

**Forward** (only after a watch; trades with E from 2026-12, the same rule and clocks, recorded each
month by a ledger script committed before the 2026-12-31 trade):

5. at 24 forward trades (E 2026-12..2028-11): forward mean net ≤ 0 → **rejected**; forward mean net
   > 0 and the holdout-plus-forward NW t ≥ 2.0 → **validated** (use stays forward watch until the
   owner decides on sizing); otherwise watch continues;
6. at 36 forward trades (E 2026-12..2029-11), once more: mean net ≤ 0 → rejected; pooled t ≥ 2.0 →
   validated; otherwise **closed as watch, use none**.

Stage, verdict and use are written to `decision.json` at each step; the `tick-v1` stress, S1-S3 and
benchmark (b) are reported beside every verdict and never change it.

## 8. Process

`research/signals/PROCESS.md` applies, with these changes, fixed now:

- **Round 1 (Claude and Codex, fast track): a code identity check, not a study of the effect.** From
  `research/briefs/signal_emr1_study.md`, each re-derives development and validation blind from this
  registration (not from Fable's files). Required: (a) the **Fable replica R0** (15:00 clock
  throughout, ES 14:55 marks, ZF): development 102 trades +1.683 bp (NW t 4.26), validation 50 trades
  +1.268 (1.16), and on 2011-06..2023-02 (141 trades) dev 91 +1.722 (4.09), pooled +1.561 (3.29),
  s.d. 6.18, gross; the same month counts, means within 0.01 bp and t within 0.02; (b) H1 as
  registered (identical to R0 before 2021), net and stress, with the 26 validation months at 16:00 as
  a description; (c) S1-S3 and the descriptions in both windows; (d) the causality self-check and the
  exclusion table. No verdict, no variants beyond these.
- **No round 2 variant search.** Every nearby variant has already been looked at; a round 2, if any,
  fixes implementation only. A new direction, contract, clock or hold is a new registration with a
  forward window.
- **Grok and Antigravity** studies are owed before the holdout under section 2a. Their task would be
  the same identity check; the owner may waive them by an amendment written before the holdout run.
- **Holdout**: plan and script committed first (the script reuses one study's trade function on an
  extract built for 2023-03-20..2026-11-20 with ZF and ZN to 17:00 and ES to 16:00); one run; receipt
  in `HOLDOUT.md`. Then FINAL, `decision.json`, trials, registry, page; on watch, the forward ledger.
- **Trials**: Claude records Fable's looks in `research/signals/EMR-1/trials.jsonl` (run
  `claude-f-r0-20261206`, candidates `EMR-1/F/<n>`) and in `research/trials.csv` before dispatch; the
  studies add `EMR-1/R0/fable-15h`, `EMR-1/H1/base`, `EMR-1/S1/clock-15h`, `EMR-1/S2/zn`,
  `EMR-1/S3/slope`, `EMR-1/B/const-short`.

## Mechanism and sources

Balanced funds, pensions and target-date funds hold roughly fixed stock-bond weights and many
rebalance on a calendar, at month end. After a month in which stocks rose they hold too much equity
and too little in bonds, so they sell stocks and buy bonds, and they trade at the index close, where
their benchmark is struck: 15:00 ET for US bond indices until 14 January 2021, 16:00 after. If that
bond buying is absorbed by dealers at a concession, Treasuries are rich at the mark and give part of it
back once the flow is done, in the next session. After a month in which stocks fell the flow and the
giveback reverse. The trade bets on the giveback, so its entry is the mark itself.

- **Verified today (2026-12-06):** the abstract of NBER WP 33554 (Harvey, Mazzoleni and Melone; issue
  date March 2025, revised January 2026; https://www.nber.org/papers/w33554): rebalancing on calendar
  schedules or on drift from targets has market-wide impact and predictable price patterns; when stocks
  are overweight, funds sell stocks and buy bonds; equity returns fall about 17 bp over the next day.
  **The abstract gives no bond-side number and does not mention a reversal** (Fable's XMOM-1 review
  attributes the two-week reversal to the abstract; it is not there).
- **Verified in project notes, not re-read today:** the paper's body, read in full for REB-1
  (2026-12-03) and by Fable's REB-1 review (both versions): bond-leg evidence in Table 3 (Calendar ×
  last week +0.036, t 2.8, next-day 10-year futures, 1997-09-10..2023-03-17); Figure 4, the Calendar
  effect bottoms after about two days and reverts within about two weeks. The paper's bond evidence is
  for the days before the rebalance; **no source shows the conditional giveback in the session after
  it**: that part of the mechanism is a hypothesis. The index clock change: NISA (1 March 2021),
  Callan and the NY Fed, in `research/lit/eom_refinements_2026-12-01.md`.
- **Competing explanations, to be read from the descriptions:** a first-session data effect (ISM at
  10:00, some payrolls) correlated with the equity month; the stock-bond correlation regime (negative
  before 2021, positive in 2022); month-end cash raising (Etula, Rinne, Suominen and Vaittinen, RFS
  2020, in the same lit note), which works on the days before the month end; and chance after search.
  EOM-1 found no unconditional reversal after the index-extension bid, so an EMR-1 effect, if real, is
  the equity-conditioned part only.

## Amendments

**Amendment 1 (2026-12-06, after round 1, before any holdout work; Claude).** Written after the
two round-1 studies, which read development and validation only; no holdout bar has been read.

1. **Sessions with a mark count.** A session whose vendor data are degraded or partial still counts
   as E or E+1 when the required ZF (or ZN) and ES marks exist at the clock, as definition 4 reads
   literally and as both round-1 studies did (2020-02-28 is such a day). The holdout script applies
   the same rule; no session is dropped by hand.
2. **Fable replica R0 failed its tolerance; this does not block the holdout.** Claude and Codex agree
   on all 152 months (entry and exit sessions, contract, side; gross within 0.0001 bp). Both match
   Fable on 2011-06..2018-12 (91 trades, +1.722, t 4.09) and on 2021-01..2023-02 (26 trades,
   -0.08), and both differ from Fable's full-window aggregates (development +1.738 vs +1.683;
   validation +0.764 vs +1.268). Fable computed them on a ratio-adjusted continuous index built for
   XMOM-1, a different code path; its validation numbers are reproduced only if 2020-02-28 (a
   degraded day with a 15:00 bar) is skipped. The registered numbers were a search result, never
   evidence, so the two independent researchers' agreement is the identity check of record.
3. **Roster under PROCESS.md as revised 2026-12-06.** The Grok and Antigravity identity copies of
   section 8 are replaced by one red team (`redteam.md`, PROCESS.md section 3) and one blind
   replication of the frozen rule (step 7) before the holdout. The holdout itself is unchanged.
