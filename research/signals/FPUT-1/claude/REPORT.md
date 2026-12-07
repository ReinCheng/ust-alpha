# FPUT-1 round 1 (development and validation): Claude

Study of the rule pre-registered in `research/signals/FPUT-1/README.md` (binding). Code `fput1.py`,
tests `test_fput1.py`, every trade in `trades.csv`, every number in `results.json`, one line per rule
and window in `trials.jsonl`. Extract `data/studies/fput1/` (sessions 2010-06-07..2021-12-31); no bar
after 2021-12-31 was read. Cost: desk-v1 at USD 3k DV01 per order for ZT and ZF, tick-v1 for SR3
(PROCESS section 3). P&L in yield bp per unit DV01; bp figures below are rounded from `results.json`.

**Verdict: rejected at the development gate.** Development mean net +4.74 bp per trade over 12 trades,
simple t 0.83, NW t (daily, lag 20) 0.85; the gate needs t >= 1.0. Validation passes its own gate
(mean net +9.24 bp, 5 trades) but it cannot rescue a development failure. The verdict holds under
every reading I tested (section 2).

## 1. Pre-mortem

Restated from README section 4 and the mechanism before the results were read. This agent did not
commit a separate file before the run, so the timing cannot be audited from git.

- The rule should lose when an equity drawdown does not move the Fed toward easing: drawdowns during
  hiking or tapering cycles (2015 lift-off, 2017-18 hikes and balance-sheet run-off, autumn 2021
  taper, 2022 in the holdout).
- It should win when the Fed backs off: 2011 (euro crisis, end of QE2), early 2016, the late-2018
  pivot, 2020.
- 2011-2015 sit at the zero lower bound: a two-year yield had little room to fall, so development is
  a weak test (README section 4). ZF and the SR3 strip should show the mechanism more clearly there.
- With about 12 development trades and a 60-session sd of about 20 bp, the minimum detectable mean
  is about 14 bp (README section 4).

The trades follow this pattern (section 4), but with 17 trades that is a story fitted after the
fact, not evidence.

## 2. Readings and judgment calls

Where the README leaves a choice open, this is what I chose. R5 and R6 are the ones most likely to
differ from Codex.

| # | Choice | Reading used | Sensitivity |
|---|---|---|---|
| R1 | ES mark | Close of the 14:59 NY bar of the front contract. Fallback: the last bar 14:00-14:59 (PROCESS 2b C1). A session with neither has no mark and is skipped. All 2,883 ES marks used the exact bar. | none |
| R2 | ZT fill and mark | Close of the 15:00 NY bar. Fallback: the last bar 14:00-15:00 of the same session. 2,886 of 2,892 ZT marks are exact; no H1 entry or exit used the fallback. | entry one bar later (15:01), section 6 |
| R3 | "Treasury session" for the 60-session count | ZT sessions that have a mark (C1: unmarked sessions are skipped). 87 extract sessions have no 14:00-15:00 ZT bar. | counting every extract session instead: section 6 |
| R4 | r20 and z | Built on ES marked sessions. A return is NaN when the two marks are on different contracts (47 roll returns dropped). r20 = rolling sum of 20 returns, at least 18 present. Mean and sample sd (ddof 1) of r20 over the previous 252 marked sessions, at least 200 non-missing. First z: 2011-04-20. | none |
| R5 | Trigger on an exit session | Ignored: the position is still open at the 14:59 trigger mark and only exits at 15:00. This matters once: 2011-08-23 (z < −1.5 on the exit day of trade 1), so trade 2 starts 2011-08-24. | allow re-entry: dev mean 4.65, NW t 0.83 |
| R6 | Roll | The extract holds only the front contract (one instrument per session). A roll is counted whenever the front's id changes between consecutive marks inside the hold; it costs two orders. The return from the old contract's last mark (session s−1) to the new contract's first mark (session s) is not observed and counts zero. The README's "roll at that session's exit clock" and 2b's "15:00 on the session before the switch" give the same P&L with this extract. | none possible with this extract |
| R7 | Yield change | Per contract segment: simple price return × 1e4 / 1.9. Each daily piece is (P_t − P_{t−1}) / P_segment_start, so the daily marks add up exactly to the trade. | none |
| R8 | Costs | One order per entry, one per exit, two per roll. In the daily series each cost is booked on the session of its order. | none |
| R9 | NW t series | Net daily marked P&L of the window's own trades, zero when flat. It runs on marked ZT sessions from the window start to the later of the window end and the last exit. Bartlett kernel, lag 20. | none |
| R10 | Which t decides the development gate | NW t of the daily P&L. "The book's admission bar" in `research/BOOK_2026-12-07.md` is "development NW t >= 1.0". The simple t is reported as well. Both fail, so this choice does not matter. | both reported |
| R11 | Dropped validation triggers | A trigger whose 60th marked session falls after the extract's last session (2021-12-31) is dropped and counted. A dropped trigger is treated as a virtual position, so later sessions are counted separately as dropped sessions. None occurred: the last trade exits 2021-12-23, and no z < −1.5 session follows it. | none |
| R12 | FOMC-1 window | Scheduled meetings only (`configs/calendars/fomc_events.csv`, scheduled == 1). The window covers returns ending on T−1, T and T+1 on the ZT marked calendar (15:00 T−2 to 15:00 T+1). Parts are gross and add up to gross. The 2020-03-03 and 2020-03-15 unscheduled cuts count as outside. | none |
| R13 | Benchmark (b) | Long ZT for 60 marked sessions from every marked session in the window that has a full hold inside the extract (overlapping; rolls costed). Two versions: all sessions, and only sessions where z is defined. | both reported |
| R14 | ZF secondary | Same trigger, ZF's own marked calendar, duration 4.1. That is the project table that also gives ZT 1.9 (`ustalpha.studies.roll2.DURATION`); `ustalpha.ta.engine` uses 4.4, which would scale ZF bp by 0.93 and leave t unchanged. Cost desk-v1 (ZF). | none |
| R15 | SR3 secondary | Triggers from 2018-06-01, simulated on their own (one position at a time). Strip = the 3rd-6th unexpired quarterly outrights at the trigger, ordered by an expiry proxy (third Wednesday three months after the contract month). The same four contracts are held for 60 ZT marked sessions, with no re-strip. Equal DV01 = equal contracts (USD 25 per bp each). P&L = mean over legs of 100 × price change. Mark = last trade at or before the 15:00 bar, carried forward if the contract did not trade (0 of 16 entry and exit leg marks were stale). tick-v1 assumed at 0.5 bp (tick 0.005) + 0.1 bp (USD 2.50 per contract) per round trip; I did not check SR3 tick sizes by date. | none |

## 3. H1: long ZT front, 60 sessions (README sections 3 and 5)

| Statistic | Development | Validation |
|---|---|---|
| Trades | 12 | 5 |
| Mean net per trade (bp) | **+4.74** | **+9.24** |
| Mean gross per trade (bp) | +4.81 | +9.32 |
| sd of net per trade (bp) | 19.75 | 40.83 |
| Simple t (net) | 0.83 | 0.51 |
| NW t, daily marked net, lag 20 | **0.85** | 0.66 |
| Hit rate (net > 0) | 0.42 | 0.60 |
| Mean net without the best trade (bp) | +1.95 | −2.99 |
| FOMC-1 window part, mean gross (bp) | +0.72 | +8.52 |
| Outside part, mean gross (bp) | +4.09 | +0.80 |
| Rolls | 11 | 5 |
| Benchmark (b), all sessions: mean gross / net (bp) | +4.50 / +4.43 (1,893 starts) | +4.71 / +4.64 (939 starts) |
| Benchmark (b), sessions with z defined: mean gross / net (bp) | +2.96 / +2.89 (1,664 starts) | +4.75 / +4.68 (937 starts) |

Gates (README section 5):

- **Development: fail.** The mean net is above 0, but NW t is 0.85 and the simple t 0.83 (gate: t >= 1.0).
- **Validation: pass** (mean net +9.24 > 0).
- **Verdict: rejected.**

Development is no better than simply holding ZT. The rule's +4.74 bp is about the unconditional
60-session drift (+4.43 bp from all sessions, +2.89 bp from sessions where z is defined). After an
ES drawdown the front end earned 0.3-1.9 bp more than an average 60-session hold. That is far below
the 14 bp the test can detect.

Validation looks better, but one trade carries it: 2020-02-25 (+58.17 bp, net share 1.26). Without
it the mean is −2.99 bp. Validation's gross also sits almost entirely in the FOMC-1 window (+8.52 of
+9.32 bp), which overlaps an existing sleeve.

No trigger was dropped for an exit after 2021-12-31, none lacked a ZT mark, and 220 sessions with
z < −1.5 fell while a position was open.

### Trades (H1)

| Window | Trigger | z | Exit | Rolls | Net (bp) | FOMC part (bp) | Outside (bp) |
|---|---|---|---|---|---|---|---|
| dev | 2011-05-27 | −1.53 | 2011-08-23 | 1 | 29.93 | 12.38 | 17.62 |
| dev | 2011-08-24 | −2.61 | 2011-11-17 | 1 | −2.31 | −4.10 | 1.87 |
| dev | 2011-11-28 | −1.62 | 2012-02-24 | 1 | −2.31 | 1.87 | −4.10 |
| dev | 2012-06-01 | −1.55 | 2012-08-27 | 0 | −1.53 | −2.98 | 1.49 |
| dev | 2012-11-07 | −1.60 | 2013-02-07 | 1 | −0.07 | 2.61 | −2.61 |
| dev | 2013-06-17 | −1.65 | 2013-09-11 | 1 | −9.41 | −8.96 | −0.38 |
| dev | 2014-01-27 | −1.88 | 2014-04-23 | 1 | 7.40 | −2.62 | 10.10 |
| dev | 2014-08-01 | −1.55 | 2014-10-28 | 1 | 25.47 | −1.50 | 27.04 |
| dev | 2015-01-28 | −1.58 | 2015-04-24 | 1 | 20.29 | 4.15 | 16.21 |
| dev | 2015-08-21 | −1.88 | 2015-11-16 | 1 | −14.72 | 2.26 | −16.91 |
| dev | 2016-01-06 | −1.72 | 2016-04-04 | 1 | 35.43 | 14.71 | 20.79 |
| dev | 2017-08-21 | −1.51 | 2017-11-14 | 1 | −31.25 | −9.12 | −22.05 |
| val | 2018-02-05 | −2.07 | 2018-05-02 | 1 | −23.24 | −0.77 | −22.39 |
| val | 2018-10-11 | −2.85 | 2019-01-11 | 1 | 35.03 | 3.12 | 31.98 |
| val | 2019-05-29 | −1.77 | 2019-08-22 | 1 | 16.98 | 24.14 | −7.08 |
| val | 2020-02-25 | −1.73 | 2020-05-21 | 1 | 58.17 | 3.20 | 55.04 |
| val | 2021-09-28 | −1.90 | 2021-12-23 | 1 | −40.72 | 12.91 | −53.56 |

Notes on the table:

- Per-trade gross is omitted at intake: with the roll count it would reveal the desk cost per order.

- Entry is always the trigger session (15:00 NY).
- The trades match the README's count of about 12 in development and about 5 in validation.
- The full list of sessions with z < −1.5 inside the windows is in `results.json`
  (`sessions_with_z_below_-1.5`, 237 sessions with z values).
- The 2012-11-07 gross is a tiny negative that rounds to 0.00. The ZT price ended almost unchanged
  across the two contract segments at the zero lower bound.

## 4. Mechanism diagnostics (reported, never deciding)

**Impulse path.** The table gives the mean cumulative long-ZT gross P&L relative to the trigger
mark, with bands of ±2 se. A negative value before 0 means ZT had already rallied into the trigger.

| Sessions from trigger | −20 | −10 | −5 | 0 | +5 | +10 | +20 | +40 | +60 | +80 |
|---|---|---|---|---|---|---|---|---|---|---|
| All 17 (bp) | −6.86 ± 5.00 | −3.71 ± 2.82 | −4.89 ± 2.94 | 0 | +2.00 ± 3.88 | +2.88 ± 6.70 | +2.62 ± 8.24 | +3.98 ± 8.35 | +6.14 ± 12.73 | +8.35 ± 12.03 (n 16) |
| 2010-15 (10) | −9.86 | −4.13 | −3.93 | 0 | −0.37 | −0.75 | −0.89 | +3.02 | +5.35 ± 9.54 | +6.25 |
| 2016-18 (4) | +1.29 | −1.81 | −4.78 | 0 | +0.44 | +2.59 | +0.99 | +1.18 | +4.05 ± 36.23 | +4.22 |
| 2019-21 (3) | −7.73 | −4.85 | −8.24 | 0 | +11.99 | +15.34 | +16.47 | +10.91 | +11.54 ± 57.30 | +27.13 (n 2) |

What the path shows:

- The flight to quality is mostly in the price before the trigger: about 7 bp over the 20 sessions
  before it, the one clearly non-zero segment.
- After the trigger the drift is about 6 bp over 60 sessions, with a band twice that size.
- At the zero lower bound (2010-15) there is no drift for 20 sessions.

**Tenor fingerprint.** The mechanism, an expectation error about the policy path, predicts the
largest effect in the 6-24 month forward segment. On the four validation trades that all three
instruments share (triggers from 2018-10-11), mean net in yield bp is:

- SR3 strip, contracts 3-6: +35.21
- ZF: +26.84
- ZT: +17.36

This ordering fits the mechanism, with three cautions. 2020 dominates all three. The ZF and ZT
scales depend on the fixed durations. SR3 is costed on tick-v1. The ZF ordering in development
(ZF +9.42 bp against ZT +4.74 bp) also fits the zero lower bound: the 2-year yield was pinned and the
5-year was not.

**Depth of the drawdown.** There is no size interaction:

| Window | z ≤ −2 | −2 < z < −1.5 |
|---|---|---|
| Development | n 1, −2.31 bp | n 11, +5.38 bp |
| Validation | n 2, +5.90 bp | n 3, +11.48 bp |

**Placebo: equity rally (z > +1.5), long ZT.** If the effect is one-sided, as the papers claim,
this should be about the unconditional drift.

| Window | Trades | Mean net (bp) | Simple t | NW t |
|---|---|---|---|---|
| Development | 13 | +1.06 | 0.30 | 0.21 |
| Validation | 3 | +3.12 | 0.59 | 0.24 |

One validation placebo trigger (2021-11-01) was dropped because its exit falls after 2021-12-31.
H1 does beat the placebo, but by less than the noise.

**Regimes (by trigger year).**

| Regime | Trades | Mean net (bp) | Simple t | Hit rate |
|---|---|---|---|---|
| 2010-15 | 10 | +5.27 | 1.10 | 0.40 |
| 2016-18 | 4 | +3.99 | 0.22 | 0.50 |
| 2019-21 | 3 | +11.48 | 0.40 | 0.67 |

**Concentration.**

| Measure | Development | Validation |
|---|---|---|
| Best trade's share of net | 0.62 (2016-01-06) | 1.26 (2020-02-25) |
| Best day's share of net | 0.23 | 0.43 |
| Largest share from one trigger year | 0.62 | 1.26 |
| Leave-one-year-out mean net (bp) | +1.95 (without 2016) to +8.01 (without 2017) | −2.99 (without 2020) to +21.73 (without 2021) |
| Daily mean net without the five best days (bp per day) | +0.0018 | −0.0264 |

Under the book's admission rule (no more than 40% of net from one year), development would fail on
concentration as well.

**Exposure.** The trade is an outright long in the front end, directional by construction. No level
or slope residual is computed, because the rule is meant to be a level trade.

## 5. Secondaries (README section 3)

| Rule | Window | Trades | Mean net (bp) | Mean gross (bp) | Simple t | NW t | Hit rate | Without best (bp) | FOMC part (bp) | Outside (bp) |
|---|---|---|---|---|---|---|---|---|---|---|
| ZF, same rule | development | 12 | +9.42 | +9.50 | 0.92 | 0.93 | 0.58 | +2.96 | +2.31 | +7.19 |
| ZF, same rule | validation | 5 | +16.66 | +16.74 | 0.83 | 1.11 | 0.60 | +5.38 | +10.29 | +6.46 |
| SR3 strip 3rd-6th (from 2018-06) | validation | 4 | +35.21 | +35.81 | 1.25 | 1.43 | 0.75 | +13.57 | +6.72 | +29.09 |

- ZF takes the same 17 triggers as ZT.
- SR3 takes the last four validation triggers. The 2018-02-05 trigger comes before 2018-06-01.
- No secondary reaches t 2. None decides anything.

## 6. Execution and reading sensitivity (H1)

| Variant | Dev trades | Dev mean net (bp) | Dev simple t | Dev NW t | Val trades | Val mean net (bp) | Val NW t |
|---|---|---|---|---|---|---|---|
| Registered reading | 12 | +4.74 | 0.83 | 0.85 | 5 | +9.24 | 0.66 |
| Entry and exit one bar later (15:01 close) | 12 | +4.77 | 0.84 | 0.85 | 5 | +9.40 | 0.67 |
| Trigger allowed on an exit session (R5) | 12 | +4.65 | 0.81 | 0.83 | 5 | +9.24 | 0.66 |
| 60 sessions counted on every extract session (R3) | 12 | +4.71 | 0.82 | 0.84 | 5 | +9.45 | 0.68 |

Every variant fails the development gate. The trade lists for the two reading sensitivities are in
`results.json`:

- With exit-session triggers allowed, trade 2 becomes 2011-08-23 to 2011-11-16 (−3.43 bp net).
- On the every-session calendar, exits move 1-3 sessions earlier.

The cost is too small to matter (README section 4), so no cost stress is reported. I omit the
gross/cost ratio that PROCESS 2c asks for, because the brief forbids any ratio that reveals the desk
cost.

## 7. Doubts and notes for review

1. **Roll gap (R6).** 16 of 17 trades contain one roll, so one of the 60 daily returns in each trade
   is unobserved. For a slow long trade its expected contribution is about zero, but it is a real
   omission. Codex will agree trade by trade only if it handles rolls the same way. An extract with
   both contracts on the roll session would remove the gap.
2. **2011-08-23 (R5).** If Codex lets a trigger on the exit session re-enter, trade 2 differs: a
   different trigger date and −3.43 instead of −2.31 bp. Every later trade is unchanged.
3. **Counterparty and power card.** The README has no counterparty, expression or power-gate card
   fields (PROCESS 1, required from 2026-12-06). The counterparty here is money markets learning the
   Fed's reaction function slowly, a behavioural expectation error, not a forced trader. The power
   is as weak as the README says: the observed development edge over the benchmark (0.3-1.9 bp) is
   about a tenth of the 14 bp the test can detect.
4. **Where the signal might live.** The fingerprints (SR3 > ZF > ZT in yield bp, ZT flat at the zero
   lower bound) point to the policy-path segment, not the 2-year future. Testing SR3 or ZF as the
   registered instrument would be a new registration, because it was chosen after seeing these
   results (PROCESS 2 step 6). I write it here only as a proposal.
5. **FOMC overlap.** In validation, 91% of the gross falls in FOMC-1 windows. A book combining this
   with FOMC-1 would double-count that P&L.

## 8. Reproduce

```
uv sync --locked
cd research/signals/FPUT-1/claude
USTALPHA_DATA_DIR=<repo>/data/studies/fput1 uv run --locked python fput1.py
uv run --locked pytest -q test_fput1.py
uv run --locked mypy --strict fput1.py test_fput1.py
```

The script writes `trades.csv`, `results.json` and `trials.jsonl`. It reads the desk cost from the
extract and never prints it.
