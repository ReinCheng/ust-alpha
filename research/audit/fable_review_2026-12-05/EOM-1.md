# EOM-1: Fable review (2026-12-05)

RECOMMENDATION: KEEP

The result is correct and reproducible, the verdict (`watch`) follows the frozen kill rules, and the
signal is alive: positive after costs in all three windows, +14.0 price bps a month pooled over 196
months (Newey-West t 4.0), and a trailing five-year mean that has never been below +8.6 since 2015
(+11.0 today). The holdout (+5.94, t 0.88) does not show that the effect has gone: it rejects
neither zero nor the development mean (difference from development plus validation: t 1.35), and the
registered placebo shows the gap between month-end days and other days was as wide in the holdout
(+18.2 price bps) as in development (+17.8). No untested version is clearly better than the one
tested, so nothing needs reopening. What is wrong is the plan around it: forward tracking cannot
settle the status for years, the planned "16:00 exit" forward test (EOM-2) cannot decide anything,
there is no retirement rule, and a few statements in the record are wrong (the reversal after month
end, one mis-dated holdout month). Keep the sleeve as frozen, fix those points, and expect an annual
Sharpe of about 0.4 to 1.0, not the development 1.3.

## 1. What was tested and the result (short)

Rule (pre-registered 2026-11-30, family `calendar_flow.month_end_extension`): long ZN from the 15:00
New York mark three trading days before the last trading day of the month (E-3) to the 15:00 mark on
E, one round trip a month, decision cost `tick-v1` (one tick + USD 2.50). Kill rules: development
net <= 0 or t < 2; validation net <= 0; other-days placebo at least half the effect with t >= 2;
holdout net <= 0 rejects, t >= 1.0 validates, otherwise `watch`.

| Window | Months | Net price bps (NW t) | Net bp of yield | Other-days placebo, gross |
|---|---:|---:|---:|---:|
| Development 2010-06..2018-12 | 103 | +17.35 (4.17) | +2.75 | +1.0 (t 0.3) |
| Validation 2019-01..2022-06 | 41 | +15.85 (1.90) | +2.52 | -6.1 (t -1.4) |
| Holdout 2022-07..2026-10 (run once) | 52 | +5.94 (0.88) | +0.94 | -10.6 (t -3.1) |

Round 1: Codex, Grok and Antigravity identical under the literal rule (99/27 months, +16.01, t 3.70).
Round 2 under amendments 1-5: Codex, Grok and Claude identical (103/41). Antigravity's round 2 never
ran. Merged refinement (ZF, same days; reported, never deciding): holdout +1.41 bp of yield, t 1.22.
Desk view at USD 3k DV01: holdout +1.15 bp, t 1.07 (does not change the verdict). Verdict: `watch`.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked and found right:

- **Reproduction.** `claude/study.py` re-run against the extract: all 1,735 fields of `results.json`
  and every row of `events_zn.csv` identical (`EOM-1_work/claude_rerun/`). My own contract rule with
  an exact first-notice date gives the same primary: 103 months +18.79 gross, 41 months +17.24.
- **Pre-registration.** Rule, windows, statistics and kill rules are implemented as written.
  Amendments 1-5 came after round 1 and repair a rule that could not price 19 roll months; they move
  development from +16.01 (t 3.70) to +17.35 (t 4.17), both far above kill 1, so the choice does not
  decide anything. The holdout was judged on the amended primary, as amendment 6 says.
- **Costs.** Registered before 2026-12-01, so `tick-v1` decides and `tick-1.5` is the stress
  (PROCESS section 3): one tick of the dated contract plus USD 2.50 at the entry price, 1.44-1.63
  price bps. Applied correctly in the studies and in `holdout_eom1.py`. The desk view is labelled
  and does not upgrade the verdict. Correct.
- **Causality.** Marks are the close of the last one-minute bar starting before the clock; the
  contract is chosen from the entry session's roll row (previous session's volume leader) and never
  spliced; ticks are dated at entry. Codex, Grok and Antigravity each ran corruption tests. One real
  exception is error 2 below.
- **Verdict.** Kill 1-3 do not fire; holdout +5.94 > 0 with t 0.88 < 1.0 gives `watch`. Correct.
- **Source.** Hartley and Schwarz (2019), Table 8, read in the paper: last three days, 1990-2018,
  5-year +0.12 (s.e. 0.02), 10-year +0.17 (0.02), 30-year +0.27 (0.03) percent. The pre-registration
  quotes it correctly; their on-the-run regressions control for auction days.

Errors:

1. **The "no reversal" statement is an artefact.** `claude/study.py:159-176` picks the next contract
   only when the exit month is the month before expiry. For the diagnostic that holds from E into
   the next month (`:363-370`) and for the E+1..E+3 profile points (`:336-345`) the expiring front
   is kept, has no bars after the roll, and the month is silently dropped: 30 of 102 development
   months (all roll months). Claude's -0.56 is the mean of the other 72. With full coverage the
   first three sessions of the next month are **-9.06 price bps (t -1.48, 102 months)** in
   development and -5.71 (t -0.58) in validation, which is what Codex (-9.06), Grok (-9.73) and
   Antigravity (-8.52) report. `FINAL.md:40-41` ("no reversal") and `claude/REPORT.md:83` are wrong;
   `website/signals/eom-1.md:129` ("unsettled") can be settled: about half the gain is given back
   on average, not significantly. Verdict unchanged.
2. **The trading calendar is built from realized bars, and one holdout month is mis-dated.**
   `holdout_eom1.py:64-75` keeps a session only if it has more than 300 one-minute bars on its own
   date. On 2025-11-28 (the early-close Friday after Thanksgiving) CME was halted until the morning
   by a data-centre failure (verified in press reports), so that day fails the count, E becomes
   2025-11-26 and the entry 2025-11-21 (`holdout_eom1_months_ZN.csv:42`). The true month end was
   11-28 with entry 11-24. This is also look-ahead in the calendar: the entry date depends on an
   outage a week later. The same thing happens once in validation (2020-06: E moved to 06-29 by a
   truncated vendor file, `claude/events_zn.csv:122`; Codex and Grok flagged it). I did not read
   holdout rows, so the correct month is unknown. Bound: the mis-dated month earned +31.5; the
   holdout t reaches 1.00 only if the correct window earned about 40 price bps more, and the mean
   turns negative only if it earned about 340 less (`EOM-1_work/pooled_zf_power.py`). Verdict
   unchanged for practical purposes; the result of record stands. Audit finding m10 named the class;
   this is the instance.
3. **Placebo in roll months uses the back contract all month.** The same shortcut
   (`claude/study.py:173`, `holdout_eom1.py:127`) switches every placebo hold in February, May,
   August and November to the second contract, which is thin early in the month. This adds noise,
   not bias (Codex's dated rule gives +1.01 against Claude's +0.97). Verdict unchanged.
4. **Order of steps is not auditable from git.** Rounds 1 and 2, the review, the amendments and the
   holdout plan are one commit (59f1f29, 16:35); the holdout script (16:36) and result (16:37)
   follow within two minutes. The declared order is plausible and nothing contradicts it, but git
   cannot show it (same class as audit finding M7).
5. **Wording.** `website/signals/eom-1.md:136,228` says the bid sits on "the last two trading days";
   the data say E-2 (+9.1, t 2.6) and E (+4.8, t 2.1), with E-1 at +4.9 (t 1.6) in development and
   -1.6 in validation. Antigravity's round 2 is still owed (`FINAL.md:21`), so "four studies" holds
   for round 1 only.

None of these changes the verdict.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

As a replication, yes: the primary is the paper's own futures trade, and the 70-cell family shows
it is not a tuned cell (every contract positive at 3-5 days; ZF and the DV01 basket slightly better
than ZN). Points the study could not see or did not weigh, with what I found on development and
validation data only (`EOM-1_work/anatomy.py`):

- **The index strike moved.** Bloomberg moved its USD index pricing from 15:00 to 16:00 on
  2021-01-14 (verified: New York Fed, Liberty Street Economics, 2026-09-22; Callan; NISA). The
  whole holdout lies after the change, and the rule exits an hour before the strike. The registered
  close-window test H-E4 comes from 2010-2018, when 15:00 was the strike, so its null says nothing
  about today. How much does it matter? On the 119 month ends with a 15:00 strike, the last hour
  before the strike earned +1.7 price bps (t 1.8) and the hour after -0.5; on the 18 validation
  month ends after the change, 15:00-16:00 earned +0.65 (s.d. 12.7) and 16:00-16:15 lost 2.7
  (t -1.8). So the mis-timing is real but worth about 1-2 price bps a month. It cannot explain a
  shortfall of 11. The NY Fed post is about volume only; it has no price result.
- **Long-only means market risk.** The trade is a three-day long with a standard deviation of about
  50 price bps (8 bp of yield) against a mean of 6-17. In the holdout the same hold on other days
  lost 10.6 (t -3.1). Month end minus other days: +17.8 development, +23.4 validation, +18.2
  holdout. The contrast the paper is about did not shrink; the long-only P&L did. This is
  descriptive (bad news in 2022-2023 landed mid-month) and the short side is not a trade, but it
  argues against reading the holdout as "two thirds gone".
- **The opposite reading is also plausible.** Month-end volume concentration has grown since 2015
  while the price effect fell (2010-2014 +21.7, 2015-2018 +12.3, 2019-2022 +15.8, 2023-2026 +4.7
  price bps); the NY Fed reports lower price impact on the last day. More liquidity is being
  supplied to a known flow. Fifty-two months cannot separate the two readings.
- **No dose-response.** The registered size conditioner (H-E1) is null, and refunding months, where
  the index extension is about twice as large, earned less in development and validation and more
  in the holdout. Martinetti, Soebhag and Verwijmeren (2026) report that the effect scales with the
  extension and moved with the strike time; I could verify that paper only through a secondary
  summary (Absolut Research, 2026-11-03), not the paper itself, so I do not rely on it.
- **Not an auction effect.** The gain does not follow the month-end 7-year auction: the day after
  it earns +0.7 (n 19) when it falls outside the last three days, and the three-day gain is positive
  for every auction position (+12 to +25). REF-1 and the paper's own auction controls agree.
- **Not an FOMC effect.** Holdout months with a statement inside the hold: +7.1 (n 11); without:
  +5.6 (n 41). The dependence runs the other way: FOMC-1's validation profit sits in month-end
  windows (results audit M5).

Versions not run as the primary, and why none justifies a new study now:

| Version | Evidence available | Judgement |
|---|---|---|
| Strike-relative pulse on E (long the last hour into the strike, fade after) | Development +1.7 price bps (t 1.8), about 0.3 bp of yield against 0.1 bp cost; expected holdout t 1.0-1.5 | Under-powered and economically small; an exit-clock detail, not a sleeve |
| Duration-neutral 2s5s30s fly (Antigravity, exploratory) | Development +0.94 bp gross (t 3.1), +0.42 net; validation +0.31 net (t 0.5) | Lower Sharpe than the outright before costs, three legs |
| Short after month end (reversal) | -9.1 (t -1.5) development, -5.7 (t -0.6) validation | Below any gate; payrolls sit in the window |
| Scaling by projected index extension | No series held; proxies null | No support in our data |
| ZF instead of ZN | Pooled 196 months: ZF +2.58 bp (t 4.5), ZN +2.22 bp (t 4.0); holdout correlation 0.97 | Marginally better; not worth restarting the frozen forward book |

## 4. Recommendation in detail (KEEP: next step, and what is wrong with the current plan)

What the evidence supports (ZN, `tick-v1`, from the committed per-month files,
`EOM-1_work/pooled_stats.py`): all 196 months +14.0 price bps (t 4.0, annual Sharpe 0.97); after
the working paper (2019-12 on, 82 months) +8.9 (t 1.46, Sharpe 0.57); holdout +5.9 (Sharpe 0.41).
A holdout mean this low has probability 0.05 if the true mean were still +17 and 0.35 if it were
half that. A fair working number is +6 to +14 price bps a month (1.0-2.2 bp of yield), about USD
3k-6.6k a month per USD 3k DV01. It is a small diversifying sleeve whose dollars scale with the risk
budget (the published desk view shows cost barely matters up to 20.5k DV01), not a route to the
target on its own.

Current plan: `watch`; "measure it every month"; ZN 15:00 primary frozen in the COMBO-1 forward book
for 2027; a forward test of a 16:00 exit (EOM-2) from December 2026.

1. **Keep the frozen sleeve unchanged.** ZN, E-3 to E, 15:00 marks, as in COMBO-1 `FORWARD.md`. Do
   not switch to ZF or to a 16:00 exit: the expected gain is small and a change restarts the window.
   Keep `watch`; the desk-cost t of 1.07 is not a reason to upgrade.
2. **Stop presenting forward tracking as a test.** With 50 price bps of monthly noise, twelve months
   give an expected t of 0.4 (true mean +6) to 1.0 (+14); reaching t 2 takes 51 months at +14, 100
   at +10, 278 at +6. The 2027 window will not move the status in either direction, and the page
   and CONCLUSIONS should say so.
3. **Write a retirement rule now** (none exists). Suggested: at each December review, retire the
   sleeve if the trailing 60-month mean net is <= 0. It has never been below +8.6; it retires a dead
   signal with probability 0.5 per review and a live one with 0.06 (true +10) to 0.18 (true +6).
   Operational stops stay as in `FORWARD.md`.
4. **Drop EOM-2 as a forward test.** It is not pre-registered, and the difference between a 15:00
   and a 16:00 exit has an expected mean of 1-2 price bps and a standard deviation of 6-13 a month:
   no decision for a decade. Instead report the 16:00-exit P&L beside the 15:00 one in the monthly
   tracking, labelled "reported, never deciding" (no rule changes). If the sleeve is ever traded,
   choose the exit clock from execution data.
5. **Record the unread footprint.** No month-end statistic was ever computed on 15:00-17:00 of day
   E in 2022-07..2026-10 (the EOM-1 holdout read the 15:00 marks on E-3 and E for ZN and ZF, and the
   15:00 bid and offer from 2025-11-30). Write this in `configs/holdouts.toml` so it is not spent by
   accident. It should not be spent on the exit-clock question alone (expected t 1.0-1.5). If the
   owner wants that answer anyway, it is one L1 run: one rule (long ZN from the 15:00 mark to the
   last bar before 16:00 on E, EOM-1 contract rule, early closes skipped), one secondary (short
   16:00-17:00), no search, development = the 15:00-strike analogue already read here (+1.7, t 1.8),
   smallest detectable effect about 2.5-3.5 price bps over 52 days.
6. **Use a calendar known in advance.** Month ends and early closes from the exchange holiday
   calendar, never from bar counts; on an early close exit at the last trade. `FORWARD.md` already
   says this; the tracking code should not reuse `holdout_eom1.py:64-75`.
7. **Correct the record** (no verdict change): `FINAL.md:40-41` and `claude/REPORT.md:83` (reversal:
   -9.1, t -1.5, with the cause in error 1); the page lines 129, 136 and 228; a dated note in
   `HOLDOUT.md` on the 2025-11 month; Antigravity's round 2, or a line saying it will not be run.

## 5. Confidence and what would change my mind

- **Verification: high.** Full re-run identical; four implementations agree; the errors found do
  not touch the primary numbers. Not checked: the holdout rows themselves (not read, as instructed),
  so the corrected 2025-11 month is unknown.
- **KEEP rather than PASS: high.** Positive in every window, pooled t 4.0, a mechanism with
  documented flows that are larger than ever, and a placebo contrast that held out of sample.
- **Effect size today: low to moderate.** Anywhere from +6 to +14 price bps a month is consistent
  with the data.
- **Would move me to PASS:** a trailing 60-month mean at or below zero; or the month-end-minus-
  other-days contrast falling below about +5 price bps over a forward window of 36 months or more.
- **Would move me to open a follow-up:** the Martinetti-Soebhag-Verwijmeren paper read in full and
  showing a slope on a projected-extension series that can be rebuilt from public Treasury data;
  then an L0 check on development only. Until then the size channel has no support in our data.
- **Sources verified for this review:**
  - Hartley and Schwarz (2019), Table 8 and section 4, paper read:
    https://www.kristaschwarz.com/EOM.pdf
  - The strike-time change of 2021-01-14 and the shift of month-end volume from 15:00 to 16:00
    (Dyer, Fleming and Shachar, Liberty Street Economics, 2026-09-22, post read; volume only):
    https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/
  - The CME halt of 2025-11-27/28 (press, from search results):
    https://fortune.com/2025/11/30/cme-outage-financial-markets-data-center-cyrusone-aurora-illinois/
  - Not verified at source: Martinetti, Soebhag and Verwijmeren (2026), seen only in a secondary
    summary (https://www.absolut-research.de/detail/n/rebalancing-von-anleiheindizes-als-tradingfaktor);
    every "own calculation" item in the Gemini Deep Research note.

Work files: `EOM-1_work/` (`claude_rerun/`, `anatomy.py` and outputs, `pooled_stats.py`,
`pooled_zf_power.py`, `trailing.py`, `check_calendar.py`). Nothing outside this folder was edited.
