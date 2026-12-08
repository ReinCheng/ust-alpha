# L0 batch 23 screen (Claude): MINUTES-1, the FOMC minutes clock

## Verdict

MINUTES-1 fails. No variant passes L0, and none is a book candidate. All three are **underpowered** (68 development trades, under 100).

H1 is a one-session ZN long into the 14:00 minutes release. It loses in both windows: −0.36 bp a trade in development and −0.57 in validation. Its gross is negative, so cost is not the reason it fails. On minutes days the long earns less than on an average session (Welch t −0.81 in development).

| variant | rule | dev trades | dev net bp/trade | dev NW t | dev Sharpe | dev USD/day | val trades | val net bp/trade | val NW t | val Sharpe | val USD/day | L0 | book |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 `MINUTES-1/H1/pre` | +ZN, mark of D−1 to mark of D | 68 | −0.36 | −0.64 | −0.22 | −35 | 32 | −0.57 | −0.73 | −0.37 | −54 | fail | fail |
| S1 `MINUTES-1/S1/post` | +ZN, mark of D to mark of D+1 | 68 | +0.46 | 0.74 | 0.25 | +44 | 32 | +0.43 | 0.47 | 0.23 | +41 | fail | fail |
| S2 `MINUTES-1/S2/zf` | H1 on ZF | 68 | −0.13 | −0.24 | −0.08 | −13 | 32 | −0.41 | −0.49 | −0.25 | −39 | fail | fail |

**Units and setup:**
- P&L is yield bp per USD 3k DV01 unit, net of `desk-v1` through the harness, on 15:00 New York marks.
- USD/day is for one unit.
- Development is 2010-06-07..2018-12-31. Validation is 2019-2022. Nothing dated 2023 or later was read.

**Holm within the card** over {H1, S1, S2}: every adjusted p is 1.00 in both windows. The raw two-sided p for H1 is 0.52 in development and 0.47 in validation.

## Rulings (written before any return was computed)

1. **Release day D** is each `kind = minutes` date in the FOMC calendar. D is anchored to the first harness-marked session on or after it. If D had no 15:00 mark, PROCESS 2b C1 would apply: hold to the next mark and keep the event. I checked dates only: every minutes day in 2010-2022 is a marked session of ZN and ZF, so this rule never fires. ZN and ZF share one calendar.
2. **Holds:**
   - H1: from the mark of the last marked session before D to D's mark. The 14:00 release falls inside the hold.
   - S1: from D's mark to the next marked session's mark.
   - S2: H1 on ZF.
   - All are +1 unit of the front contract. Rolls are handled by the harness.
3. **Hold clock.** "Mark X to mark Y" means held after the marks of X..Y−1. The target uses date labels set one session earlier, as in b22.
4. **Window edge.** An event is kept only if both its entry and exit sessions are inside the window. No other event is dropped. Coincident events stay in every variant.
5. **Statistics and gates** are the harness's. H1 alone decides. S1 and S2 get Holm within the card. A variant with fewer than 100 development trades is labelled underpowered.
6. **Coincident events** are a diagnostic only. The events are payrolls, CPI (BLS archive), scheduled FOMC statements, and month-end (the last marked session of the month). A release is coincident if it falls within two marked sessions of any of them.
7. **FOMC-1 reference.** The harness has no FOMC-1 series, so I built a proxy as the brief said: +1 ZN from the mark of the session before each scheduled statement day to that day's mark. For information I also report:
   - a proxy of the registered FOMC-1 window (T−2 to T+1);
   - the book ledger's exit-booked `FOMC-1 H1` stream.

   EOM-1 uses the harness proxy.
8. **By year:** the harness's daily table, plus per-trade statistics by entry year.
9. **Benchmark:** the mean one-session long return over all sessions in the window.
10. **Event path:** mean cumulative long return of ZN and ZF from D−5 to D+5.

**Code fix after the first run (no ruling changed).** The first run anchored releases dated before a window's first session to that session. This gave S1 one extra trade in each window: the Feb/Apr 2010 minutes in development, and the 2018-11-29 minutes in validation. Ruling 4 already excluded these, so the code now drops them and a test covers it. H1 and S2 were unaffected.

## H1 detail

| | development | validation |
|---|---|---|
| trades | 68 | 32 |
| gross / net bp per trade | −0.31 / −0.36 | −0.51 / −0.57 |
| gross / round trip | −5.7 | −9.4 |
| NW t net (gross) | −0.64 (−0.54) | −0.73 (−0.66) |
| Sharpe | −0.22 | −0.37 |
| hit rate | 47% | 47% |
| average-session long, mean bp (Welch t of H1 gross vs it) | +0.16 (−0.81) | −0.10 (−0.51) |

**L0 gates (development):**

| gate | result | value |
|---|---|---|
| NW t ≥ 2 | fail | −0.64 |
| sign right in 2 of 3 sub-periods | fail | 0 of 3 positive: −0.004, −0.028, −0.002 bp/day |
| 2016-18 positive | fail | −0.002 bp/day |
| gross ≥ 3 × round trip | fail | −5.7 |
| validation MDE ≤ dev mean per trade | fail | 1.67 bp > −0.36 bp |
| daily MDE (information only) | fail | |

**Book admission:**

| check | result | value |
|---|---|---|
| dev mean > 0 | fail | −0.012 bp/day |
| val mean > 0 | fail | −0.018 bp/day |
| dev NW t ≥ 1 | fail | −0.64 |
| dev mean without best 5 days > 0 | fail | −0.031 |
| val mean without best 5 days > 0 | fail | −0.046 |
| dev year share ≤ 40% | fail | undefined (net < 0) |
| val year share ≤ 60% | fail | undefined (net < 0) |
| corr with EOM-1 < 0.3 | pass | 0.020 pooled (booked 0.004) |

**Net bp per trade by entry year (trades):**

| 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---|---|---|---|---|---|---|---|
| +3.15 (4) | −1.19 (9) | −0.59 (7) | −4.00 (8) | −1.18 (8) | +2.55 (8) | −2.50 (8) | +1.84 (8) | +0.49 (8) |

| 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|
| +0.40 (8) | +0.14 (8) | −0.82 (8) | −1.99 (8) |

## Coincident-event split (net bp per trade, simple t)

40 of 68 development releases and 16 of 32 validation releases are within two sessions of payrolls, CPI or month-end. In development that is 16 near payrolls, 18 near CPI and 10 near month-end. No release is near an FOMC statement, because minutes come about three weeks after the meeting.

| | H1 dev | H1 val | S1 dev | S1 val | S2 dev | S2 val |
|---|---|---|---|---|---|---|
| coincident | −0.67 (t −0.88, n 40) | −0.59 (−0.45, 16) | +0.05 (0.06, 40) | −0.56 (−0.36, 16) | −0.59 (−0.77, 40) | −0.66 (−0.47, 16) |
| isolated | +0.07 (0.08, 28) | −0.55 (−0.59, 16) | +1.05 (1.03, 28) | +1.43 (1.42, 16) | +0.51 (0.60, 28) | −0.16 (−0.16, 16) |

H1 on isolated releases is flat in development and negative in validation. Removing nearby events does not save it.

## Correlations

| | H1 | S1 | S2 |
|---|---|---|---|
| FOMC-1 proxy (T−1 to T), pooled daily | 0.000 | −0.000 | 0.000 |
| FOMC-1 registered-window proxy, pooled | 0.001 | −0.001 | 0.000 |
| ledger FOMC-1 H1 (booked), dev / val | 0.000 / 0.001 | 0.000 / −0.001 | 0.000 / 0.001 |
| sessions active together with FOMC-1 | 0 | 0 | 0 |
| EOM-1 proxy, pooled daily | 0.020 | 0.087 | 0.016 |
| sessions active together with EOM-1, pooled (corr on those days) | 16 (+0.33) | 21 (+0.88) | 16 (+0.25) |

The FOMC-1 correlation is zero by construction, because the holds never share a day. The FOMC-1 proxy alone earns +0.017 bp/day in development (t 0.62) and +0.043 in validation (t 1.59).

## Secondaries

**S1 (post-release drift)** is positive in both windows but weak:
- NW t is 0.74 in development and 0.47 in validation.
- Sub-periods are −0.034, +0.005 and +0.066 bp/day. It passes the sign gates and the gross ≥ 3× gate (9.5×).
- It fails on t and on MDE (1.83 > 0.46).
- On admission it passes both means but fails four checks:
  - dev t (0.74 < 1);
  - ex-best-5 in both windows (−0.006 and −0.029);
  - dev year share (99.5%, from 2016);
  - val year share (222%).
- The top-5 trade share is 1.41.

**S2 (ZF)** is H1's picture, smaller.

## Event path (gross ZN long, cumulative, D−5 = 0)

| | D−1 | D | D+1 | D+5 |
|---|---|---|---|---|
| development | +1.74 | +1.43 | +1.95 | +5.30 |
| validation | −0.79 | −1.30 | −0.82 | −1.04 |

The development path rises steadily over the whole ±5 window. There is no step at the release. The session into D falls in both windows.

## Doubts

- **Power.** At 8 events a year, the validation MDE is 1.7 bp a trade. A real effect of a few tenths of a bp could not be seen. The card was underpowered by design.
- **The FOMC-1 reference is a proxy** I built, not the registered rule. Since the holds never share a day, any FOMC-1 series gives a correlation of about zero. The ledger stream agrees.
- **S1's isolated-release pattern was seen after the results.** That is +1.05 bp in development and +1.43 in validation on 28 and 16 trades, with t of about 1. It is a diagnostic split, not a rule. It must not become a card without new data. S1 also depends on 2016 for almost all of its development net.
- **Code fix after the first run** (see rulings). It touched S1 only, by one trade in each window. The current S1 numbers are after the fix.
- **Calendar assumption:** every minutes release is at 14:00 New York, as the card states. I did not check this against the Fed's release times for each year.
- **EOM-1 overlap is small:** 16-21 shared sessions pooled. The high correlation on those days for S1 (0.88) is on 21 days only.

Files in `research/signals/L0/claude/b23/`:
- screen_b23.py
- test_screen_b23.py
- results.json
- trials.jsonl (256 rows, run id claude-r0-20261208, no nulls)
- fig1_cumulative_net.png
- fig2_event_path.png
