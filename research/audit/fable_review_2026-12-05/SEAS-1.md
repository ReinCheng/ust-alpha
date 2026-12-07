# SEAS-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and every number I checked reproduces. The registered rule (ZN) failed
development, the follow-up (SEAS-1b, Ultra bond) failed its one holdout run, and the exploratory
five-minute rule (SEAS-1c) missed the bar it was given before the run. My own decomposition makes
the case weaker than the published text says. After 2011 the half-hour rule averages zero (ZN net
+0.001 bp a day from 2012 to 2026, t 0.06): it pays in a few high-volatility episodes, on a
different contract each time, and loses in between. What the studies called "real before costs"
is two crisis years (2010-2011, which alone carried SEAS-1b through its development gate) plus a
last-minute settlement print worth a quarter to one half-tick, part of which reverts within five
minutes. Both pieces turned negative or flat in 2025-2026. The 2023-2026 window has been read for
ZN, UB and TN at this clock, so only forward data are clean, and a forward test cannot detect an
edge of this size in under five years. The one untested variant (momentum into
the 16:00 cash close) has no Treasury evidence and a low prior, argued in section 3. No study is
worth running under this ID.

All figures are basis points of yield per trading day, net of `desk-v1` at USD 3k DV01 per order,
unless they say gross. Newey-West t in parentheses.

## 1. What was tested and the result (short)

- **H1 (registered, decides):** ZN, position sign(previous 15:00 to 14:30), held 14:30 to 15:00,
  every trading day. Development 2010-06..2018 (2,141 days): gross +0.062 (2.91), net +0.009
  (0.42). Validation 2019-2022 (1,001 days): net +0.015 (0.43). Kill 1 (development t < 2.0)
  fires: rejected before the holdout. Codex, Grok and Claude agree to the fourth decimal; a later
  Antigravity replication gives the same numbers.
- **SEAS-1b (README amendment, one holdout run):** UB, sign x min(|z|, 2), same clock. Development
  +0.065 (3.21), validation +0.044 (1.05), gate passed (t >= 2.5, validation > 0). Holdout
  2023-01-01..2026-11-20 (971 days): **-0.037 (-1.76)**; by year +0.046, +0.030, -0.101, -0.134.
  Rejected (holdout mean <= 0).
- **Read beside it on the same holdout run, never deciding:** Codex's pick (UB, sign, scheduled FOMC
  days skipped) -0.053 (-2.98); H1 on ZN +0.057 (1.81), context only; SEAS-1c (TN, 14:55 to 15:00,
  large move and agreeing morning sign; chosen from 8,598 development rules) +0.011 (1.38), below
  the t >= 1.5 set for it; the 11:00 placebo on UB -0.076 (-2.78). One tick of cost makes every row
  negative.

## 2. Verification (errors found, with file:line; effect on verdict)

**What I did** (scripts and outputs in `SEAS-1_work/`):

1. Re-ran `claude/study.py` from a scratch copy on the SEAS-1 extract (outputs kept in
   `SEAS-1_work/claude/`): 2,043 fields of `results.json` compared, all identical except the
   wording of one evidence string.
2. Wrote an independent implementation from the pre-registration text (`lib.py`, `verify_a.py`;
   no code shared with the studies). It reproduces to four decimals: H1 development gross +0.0624
   (2.91) and net +0.0091 (0.42), validation net +0.0146 (0.43); the UB sized rule under the
   round-2 cost convention +0.0687 (3.37) / +0.0484 (1.15) and under the holdout plan's convention
   (each order at its own size) +0.0652 (3.21) / +0.0440 (1.05), which is the result of record.
3. Holdout numbers were not re-run (a holdout is run once). I checked them across
   `holdout_seas1_run_of_record.json`, `HOLDOUT.md`, `FINAL.md`, `registry.toml` and
   `research/trials.csv:43-46`: consistent.
4. Causality. Marks are the close of the last bar starting strictly before the clock in all three
   codes (`claude/study.py:105-110`, `codex/study.py:349-371`); the previous close is taken in
   today's contract; the z scale uses the previous 60 values only (`claude/study.py:167`,
   `holdout_seas1.py:78`). Entry is at the signal print; the one-minute-latency rows do not move.
   I found no look-ahead.
5. Costs follow PROCESS section 3: two orders at USD 3k (`claude/study.py:153`), the sized rule
   priced at each order's own size in the run of record, one tick plus USD 2.50 as the stress.
6. Order: pre-registration commit 408411e (03:04) precedes the round-1 results commit e63d8c9
   (04:10); the holdout plan and script 865e7ec (07:57) precede the result 384a959 (08:07).
7. Kill rules: applied as written, for H1 and for SEAS-1b.

**Findings.** None changes the verdict.

| # | Where | Finding | Effect |
|---|---|---|---|
| E1 | `holdout_seas1.py:82-89`; `holdout_seas1.json`; `seas1_days.csv` | Known audit item C1, half fixed. The committed script, its JSON and the per-day file still use the 2026-12-03 restated cost (3k cost x weight). The result of record is reproduced only by the script at commit a608849. | None on the verdict. Restore the plan's cost function as the default, or state in the script header which commit gives the record. |
| E2 | `README.md:89-90`; `claude/round2.py:69-71`; `HOLDOUT.md` | The era split promised as robustness was reported for H1 only and never applied to the round-2 pick. SEAS-1b's development pass is 353 days: 2010-06..2011-12 earns +0.366 (4.97); 2012-2018 earns +0.004 (0.27; 1,748 days). Codex said as much about its own pick (`codex/REPORT.md:89`) and the review did not act on it. | Verdict unchanged. The holdout was spent on a rule with no development evidence after 2011. |
| E3 | `FINAL.md:3-5`, `FINAL.md:62-67`; `registry.toml:150`; `website/signals/seas-1.md:228-232` | "Real before costs, gross Sharpe about 1" and "last five minutes" overstate and misplace the effect. In 2012-2018 the ZN gross is +0.015 (0.74) and its net -0.038 (-1.84). In every contract and window about half or more of the gross is the last minute before 15:00, not the last five (tables in section 3). | Verdict unchanged. The "what we learned" text should be corrected; it sets the prior for any follow-up. |
| E4 | `website/signals/seas-1.md:204-205` | Says SEAS-1c's positive holdout "makes it a candidate for its own pre-registration". `HOLDOUT.md:36-37` required t >= 1.5; the result is 1.38; `research/trials.csv:46` says "not a candidate". | Page error. Fix the sentence. |
| E5 | `grok/REPORT.md:5-6` | Wrong DOI (ends 2021.06.010). The paper's DOI is 10.1016/j.jfineco.2021.04.029 (checked; `codex/REPORT.md:147` has it right). | Cosmetic. |
| E6 | `holdout_seas1.py:125-126` | SEAS-1c warm-up days are scored as flat instead of excluded (development 744 days against Codex's 683). | None on the holdout, where the 60-day history exists. |
| E7 | `claude/study.py:86-91` | First notice day ignores holidays. | None: Codex's holiday calendar gives identical H1 numbers. |
| E8 | `gemini/REPORT.md:16-17` | Antigravity's study code is not in the repository; its numbers match but cannot be audited, and it ran after the holdout. | None. It is a replication of H1 only. |
| E9 | `HOLDOUT.md:33-39` | H1 (already rejected) and SEAS-1c were read on the holdout "for context". Declared in advance, so not a breach. | The 2023-2026 window is spent for ZN and UB 14:30-15:00, TN and UB 14:55-15:00 and UB 11:00-11:30. Nothing clean is left at this clock. |

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**The test was not narrow.** Baltussen, Da, Lammers and Martens (JFE 142, 2021, 377-403;
https://doi.org/10.1016/j.jfineco.2021.04.029, citation and DOI checked) trade the last 30 minutes before the close in the direction of the day. The
studies implemented that at the Treasury futures settlement, then searched six contracts and a
basket, three predictors, three windows and two sizings (126 registered cells), 8,598 exploratory
rules by Codex (other clocks, large-move and volatility gates, curves, a fly) and 52 declared
round-2 variants. The long end, sizing by signal strength, a large-move gate and the settlement
window were each taken to the holdout. Cost conventions did not kill it: at about 0.04-0.05 bp a
round trip the desk cost is half of what the brief assumes.

**What the data say about the mechanism.** Two decompositions that the studies did not make
(`verify_b.py` on development and validation; `pooled_published.py` on the published per-day file,
which includes the holdout days as published).

By year, desk net:

| Year | ZN sign (H1) | UB sign, skip FOMC | UB sized (SEAS-1b) | TN 14:55 filtered (SEAS-1c) |
|---|---:|---:|---:|---:|
| 2010 | +0.257 | +0.347 | +0.550 | |
| 2011 | +0.197 | +0.302 | +0.298 | |
| 2012 | -0.145 | -0.027 | -0.019 | |
| 2013 | -0.119 | +0.058 | +0.032 | |
| 2014 | -0.016 | -0.018 | +0.043 | |
| 2015 | +0.082 | +0.053 | +0.102 | |
| 2016 | -0.039 | -0.072 | -0.087 | +0.016 |
| 2017 | -0.037 | -0.049 | -0.014 | +0.021 |
| 2018 | +0.009 | -0.022 | -0.002 | +0.032 |
| 2019 | -0.020 | -0.040 | -0.045 | +0.026 |
| 2020 | -0.031 | -0.020 | +0.094 | +0.042 |
| 2021 | -0.021 | +0.048 | +0.022 | +0.040 |
| 2022 | +0.130 | +0.164 | +0.123 | +0.070 |
| 2023 | +0.228 | -0.033 | +0.049 | +0.031 |
| 2024 | +0.133 | +0.036 | +0.033 | +0.023 |
| 2025 | -0.045 | -0.097 | -0.098 | +0.012 |
| 2026 | -0.104 | -0.126 | -0.130 | -0.024 |
| all years | +0.022 (1.34) | +0.022 (1.69) | +0.039 (2.52) | +0.027 (4.51) |
| from 2012 | +0.001 (0.06) | -0.009 (-0.69) | +0.008 (0.54) | same |
| 2025-2026 | -0.073 (-1.91) | -0.111 (-5.2) | -0.113 (-4.3) | -0.005 (-0.45) |

(The sized column is in the restated cost convention of the published file; the difference from
the record is 0.003.) The half-hour rule pays in years of very high rate volatility (2010-2011,
2022, and 2023-2024 on ZN only) and is small or negative in most other years. The 2010-2011 gain
is not a thin-market artefact of the young UB contract: ZN shows the same two years. The contract
that works changes from episode to episode (UB earned nothing in 2023-2024 while ZN had its best
years since 2011), and the last two years are negative before costs on both ZN and UB.

Where the gross sits. The same 14:30 sign positions, marked at three clocks (gross):

| Contract, window | last print before 14:59 | last print before 15:00 | last print before 15:05 |
|---|---:|---:|---:|
| ZN development | +0.031 (1.50) | +0.062 (2.91) | +0.063 (2.81) |
| ZN 2012-2018 | -0.008 (-0.43) | +0.015 (0.74) | +0.030 (1.41) |
| ZN validation | +0.019 (0.64) | +0.068 (1.98) | +0.031 (0.88) |
| UB development | +0.051 (2.68) | +0.101 (5.25) | +0.070 (3.56) |
| UB 2012-2018 | -0.010 (-0.60) | +0.038 (2.34) | +0.025 (1.45) |
| UB validation | +0.020 (0.64) | +0.074 (2.06) | +0.059 (1.50) |
| TN 2016-2018 | +0.007 (0.28) | +0.048 (1.90) | +0.057 (2.14) |
| TN validation | +0.029 (0.89) | +0.095 (2.50) | +0.070 (1.73) |

Outside 2010-2011 a position closed one minute before the settlement earns nothing reliable
before costs (-0.01 to +0.03, every |t| below 1).
The gain is the final minute, which contains the 14:59:30-15:00:00 settlement window, and it is
0.02-0.07 bp, a quarter to one half-tick of these contracts (half a tick is about 0.10 bp of
yield on ZN, 0.07 on TN and 0.05-0.06 on UB). In validation a quarter to
three quarters of it is gone five minutes later. With trade bars I cannot separate real pressure
from the side of the last print; either way a trader who crosses the spread to exit does not
receive it. This agrees with Codex's own check of SEAS-1c (exit at 14:59 earns about nothing,
`codex/REPORT.md:221`).

So the steady hedging drift of the paper is not present in this market after 2011; a drift
appears only in high-volatility episodes. My reading, not a
verified fact: the paper's bond result pools 16 futures from 1974 on, mostly years in which 15:00
was a true close; in a 23-hour electronic market it is a settlement snapshot, and nothing forces
hedgers to finish by it.

**Literature the study did not use.**

- Dyer, Fleming and Shachar (New York Fed, Liberty Street Economics, 22 September 2026,
  https://libertystreeteconomics.newyorkfed.org/2026/09/treasury-trading-at-the-close/; read for
  this review): Bloomberg moved the strike time of its US dollar indexes from 15:00 to 16:00 on
  14 January 2021; the share of cash Treasury volume around 16:00 rose (2.5% in 2021, 3.5% in
  2025) while the 15:00 spike in 2025 was about its 2016 size. The post measures volume only.
- Rosa (Journal of Futures Markets 42(12), 2022, 2218-2234,
  https://econpapers.repec.org/RePEc:wly:jfutmk:v:42:y:2022:i:12:p:2218-2234; abstract only):
  out-of-sample intraday momentum is time-varying and a rule with thresholds beats an always-on
  rule. This matches the by-year table and SEAS-1c.
- Gao, Han, Li and Zhou (JFE 129, 2018, 394-414,
  https://econpapers.repec.org/RePEc:eee:jfinec:v:129:y:2018:i:2:p:394-414): intraday momentum
  into the 16:00 close in SPY and ten other ETFs, one of them a bond fund (the table was not
  read; treat as unverified).
- I found no study, academic or official, of leveraged-ETF or option-hedging pressure in
  Treasuries at either close; the project's own search found none either
  (`research/lit/gemini_app/options_flows_2026-12-05.md`).

**Versions not tested, and my judgement of each.**

1. **Momentum into the 16:00 cash close (15:30 to 16:00, UB or ZB).** The only materially
   different version: leveraged Treasury funds rebalance at 16:00 and index-marked portfolios have
   been struck there since 2021. No study scored it (the SEAS-1 extract ends at 16:00 but no rule
   used it; SEAS-2 scored clock hours unconditionally), and its footprint is unread in every
   window. I did not compute it: a backtest before a pushed pre-registration would break PROCESS
   section 2a. I do not recommend it, for five reasons. (a) No Treasury evidence exists. (b) At
   15:00, where the futures settle, options are marked and the index was struck until 2021, the
   family earns nothing outside crisis years; 16:00 has fewer forcing events, not more. (c) If
   hedging flow had moved to 16:00 in 2021, ZN at 15:00 should have faded after 2021; instead its
   two best years since 2011 are 2023-2024 (+0.18, t 4.0, published holdout days). (d) Futures are
   thinner after 15:00 and `desk-v1` is a floor there. (e) The best case is the 2010-2018 average
   of the best contract, about USD 150-200 a day at USD 3k DV01. I put the chance of a holdout
   pass near 5%, which is no better than an untested idea from the queue, and it would spend a
   clean window on a family that has already failed. My rough arithmetic of leveraged-fund
   rebalancing flow against late-afternoon long-end volume suggests the flow is not trivial, but I
   could not verify fund asset histories, so I give it no weight.
2. **A volatility-regime gate.** It fits the by-year table and the registered high-volatility
   conditioner (same sign in development and validation, not significant after Holm). But the gate
   would be chosen after seeing every window, the holdout years included, so no held data can test
   it, and a forward test waits for the next crisis. Not a study.
3. **Dealer-gamma conditioning.** Public open interest gives no usable sign (Deep Research #18),
   and OPX-1 found no strike effect in ZN. Not testable with data we hold.
4. **The settlement window with quotes or trade-at-settlement (SEAS-1c).** The strongest
   statistic in the family: frozen on 2016-2018, it earned +0.028 (3.68) over 2019-2026. But it is
   the last-minute print above; it fails one tick; its own bar (holdout t >= 1.5) was missed; it
   fell every year from 2022 (+0.070) to 2026 (-0.024); and the published by-size view peaks at
   about USD 42 a day (USD 5k per order) and turns negative above USD 10k. A forward test has a
   one-year detectable effect of 0.032 bp a day, three times the holdout mean.
5. **The multi-day reversal of closing pressure.** A real lead, but it already lives in ONI-1
   (passes development and validation, holdout pending) and in the SEAS-2 reopen-reversal forward
   test. It should not be opened a second time here.
6. **Passive entry.** A momentum entry filled passively is filled when the move stalls. The desk
   cost already reflects the desk's realised fills, and after 2011 the gross edge, not the cost,
   is what is missing.

## 4. Recommendation in detail (PASS reason)

1. **The decision was right and the evidence is weaker than published.** H1 fails its
   development gate by a wide margin. SEAS-1b's development pass was two crisis years, and its
   holdout loss is broad (5% winsorised mean -0.034, t -2.8). Pooled over all 4,113 published
   days, the registered rule earns +0.022 (1.34); from 2012, +0.001 (0.06).
2. **Nothing clean is left at the 15:00 clock.** The 2023-01-01..2026-11-20 window has been read
   for ZN, UB and TN (finding E9). ZF and ZB are unread but are the same family and the same
   minute, and the read contracts say what to expect.
3. **A forward test has no power.** The daily standard deviation of the half-hour rule is about
   0.9 bp. One year detects 0.11 bp a day at t 2, nearly twice the best full-development edge and far
   above the post-2011 estimate of zero. Detecting 0.05 bp a day takes about five years; detecting
   SEAS-1c's holdout mean takes about eight.
4. **The economics do not justify the wait.** At its best full-development average the family is
   USD 150-200 a day at USD 3k DV01, about 5% of the owner's target; SEAS-1c is USD 34-42 a day at
   any size.
5. **The mechanism is not lost to the project.** Closing price pressure and its reversal are
   being tested where the data are better: ONI-1, the SEAS-2 forward lead and EOM-2 (the 16:00
   month-end exit).

Housekeeping, none of it a study: fix E1, E3, E4 and E5; add the two tables of section 3 to the
textbook page as the reason the effect is closed; record this review's re-scorings in
`research/trials.csv` as diagnostics of existing rules (era split of SEAS-1b; the sign rule
marked at 14:59 and 15:05 on ZN, UB, TN; development and validation only; no rule selected, no
new window read).

## 5. Confidence and what would change my mind

- That the published verdict is correct: very high. Two independent recomputations agree with it.
- That no rule at the 15:00 clock deserves a study: about 90%.
- That the 16:00 variant is not worth a study: about 75%. This is the judgement most open to
  dispute. I did not test it, and I say so.

What would change my mind:

1. ONI-1's holdout showing large, reverting afternoon price pressure in 2023-2026. A 16:00
   pressure rule would then be worth designing inside that family, with flow data, not as SEAS-1.
2. A verified measurement that leveraged-fund or option-hedging flow at 16:00 is large against
   long-end futures depth (fund assets by day, late-afternoon volume by contract).
3. A year of forward data after 2026-11-20 in which the 15:00 rule is positive net on both ZN and
   UB during a return of 2010-2011 or 2022 volatility. Watching costs nothing: the notebook can be
   re-run on new data. One contract in one year would not be enough; that is what 2023-2024 was.
4. Quote or trade-at-settlement data showing the last-minute move can be captured at USD 20k DV01
   or more without the cost rising. The published by-size view says it cannot.
