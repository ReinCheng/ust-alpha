# L0 batch 16 screen (Claude agent A): M1-M5

## Verdict

All five cards fail both tests. None passes the L0 gate (no card has development net t ≥ 2). None is a book candidate: each one fails at least three admission checks. No card gets an independent second implementation.

| card | H1 rule | dev net t | val net t | L0 | book admission |
|---|---|---|---|---|---|
| M1 EOMC-1 | +ZB / −ZF, mark E-4 to mark E | −1.77 | −2.01 | fail | fail (loses in both windows) |
| M2 PREMAC-1 | +ZN, mark R-2 to mark R-1 (payrolls + CPI) | −0.66 | −0.12 | fail | fail (loses in both windows) |
| M3 AUCMID-1 | short 2y ZT / 5y ZF / 7y ZN, mark A-5 to mark A | −0.55 | −1.23 | fail | fail (loses in both windows) |
| M4 TAXDAY-1 | −ZT, mark T-3 to mark T | −0.55 | +1.25 | fail | fail (dev < 0; 2022 is 84% of val net) |
| M5 QRASIZE-1 | 2s10s steepener if refunding size rose, flattener if cut, 10 sessions | +0.39 | +1.59 | fail | fail (dev t < 1; ex-best-5 < 0 in both; one year = 94% of dev net) |

Units: yield bp per USD 3k DV01 unit, `desk-v1` cost, the shared harness clock. Development is 2010-06-07..2018-12-31 and validation is 2019-2022. Nothing from 2023 on was read as market data. Two calendar files hold dates only, and they are parsed whole (see "Readings").

## H1 detail

| | M1 | M2 | M3 | M4 | M5 |
|---|---|---|---|---|---|
| dev trades | 103 | 205 | 503 harness (103 per tenor) | 35 | 12 (4 up, 8 down) |
| dev gross / trade | −0.760 | −0.165 | −0.196 | −0.439 | +1.373 |
| dev net / trade | −0.833 | −0.219 | −0.222 | −0.475 | +1.283 |
| gross / round trip | −11.0 | −3.0 | −2.5 | −12.2 | 15.2 |
| dev net/day, Sharpe | −0.040, −0.54 | −0.021, −0.23 | −0.052, −0.18 | −0.008, −0.17 | +0.007, +0.14 |
| dev USD/day (1 unit) | −120 | −63 | −157 | −23 | +22 |
| sub-periods 10-12 / 13-15 / 16-18 | − − − | − − + | − − + | − − + | + − + |
| val trades | 48 | 96 | 210 | 16 | 10 |
| val net / trade | −1.596 | −0.068 | −1.472 | +3.847 | +4.401 |
| val net/day, Sharpe | −0.077, −0.94 | −0.007, −0.05 | −0.309, −0.68 | +0.062, +0.58 | +0.044, +0.65 |
| val by year 19/20/21/22 (mean daily net) | −.001/−.171/−.005/−.132 | +.190/−.072/+.001/−.146 | −.698/−.874/+.400/−.073 | +.050/−.024/+.012/+.207 | −.002/+.025/+.040/+.113 |
| ex-best-5 mean, dev / val | −0.058 / −0.111 | −0.048 / −0.072 | −0.114 / −0.547 | −0.024 / −0.021 | −0.012 / −0.001 |
| top-5 trade share (dev) | n/a (total < 0) | n/a | n/a | n/a | 3.65 |
| turnover, units/yr (dev) | 42 | 47 | 72 | 8 | 6 |
| EOM-1 correlation (admission value) | −0.13 | 0.04 | 0.00 | 0.00 | 0.00 |

**Long and short apart.** M1, M2 and M3 trade one direction only. M1 holds the same spread every month, M2 is long only and M3 is short only. M4 H1 is short only. M5 makes money on both sides:

| M5 side | dev trades | dev net / trade | val trades | val net / trade |
|---|---|---|---|---|
| steepeners | 4 | +1.53 | 5 | +3.45 |
| flatteners | 8 | +1.16 | 5 | +5.35 |

But M5 has only 22 events. Without its five best days it loses in both windows, and the validation MDE (6.2-9.2 bp a trade) is far above its mean. It is not an edge we can tell apart from noise.

**The M1 correlation with EOM-1** (M1 is close to EOM-1 by design):

| | dev | val |
|---|---|---|
| MTM proxy | +0.05 | −0.45 |
| exit-booked ledger stream | −0.19 | −0.47 |

On the pooled windows the correlations are −0.13 (MTM proxy) and −0.30 (exit-booked), so it passes the < 0.3 check. The legs show why it loses:

| M1 leg | dev net / month | val net / month |
|---|---|---|
| long ZB | +2.60 | +2.03 |
| short ZF | −3.43 | −3.63 |

Per unit of DV01, ZF gains more than ZB at month end. The DV01-neutral flattener therefore loses. The month-end bid is there, but in DV01 terms it is not a long-end bid.

**M3 by tenor** (net bp per auction):

| tenor | dev | val |
|---|---|---|
| ZT (2y) | +0.35 | −1.29 |
| ZF (5y) | −0.01 | −2.14 |
| ZN (7y) | −1.43 | −3.01 |

There is no pre-auction concession in 2/5/7-year notes. This matches AUC-2's finding (long end only). Validation 2020 alone lost about 217 bp a unit (the February-March 2020 rally).

## Secondaries (Holm inside each card; two-sided p from the daily NW t)

| secondary | dev t | dev Holm p | val t | val Holm p |
|---|---|---|---|---|
| M1 S1 +UB/−ZN | −1.89 | 0.12 | −1.59 | 0.11 |
| M2 S1 payrolls only | −0.67 | 1.00 | +0.04 | 1.00 |
| M3 S1 hold to A+2 | −2.05 | 0.08 | −2.01 | 0.09 |
| M4 S1 +ZT, mark T to mark T+3 | +0.67 | 1.00 | +0.04 | 0.97 |

M3 S1 loses more than H1: a short held through the auction loses to the rally after it. None is significant after Holm, and secondaries are never admitted on their own.

## Readings of the card text (written in the script docstring before any return was computed)

- **M1 clock.** The card says "four sessions before the last session (the EOM-1 clock)". EOM-1's registered H1 actually enters at E-3. I followed the literal text: entry at E-4's mark, exit at E's mark, four returns.
- **M2 clock.** The rule runs from R-2's mark to R-1's mark, which is one session (the title says "two sessions"). The October 2013 shutdown releases are kept at their actual dates. The new dates were announced on 2013-10-17, before both entries.
- **M3 auctions.**
  - Tenor is taken from the term offered (`security_term`), so reopened older notes count as that tenor's auction.
  - Only auctions from 2010 on are used.
  - One auction is dropped: the 2-year of 2015-11-04. It was postponed by the debt limit and announced after its would-be entry. It is the only auction off the monthly pattern, and the script checks this at run time.
  - The harness starts a new trade whenever any leg's sign changes, so the staggered 2/5/7 legs make about five harness trades a month. Per-tenor diagnostics are reported beside the harness numbers.
- **M4 tax date.** The 15th, moved to the next business day after weekends or federal holidays, then to the session on or after that date.
- **M5 size.**
  - "Announced total coupon size" is read as the sum of nominal note and bond offering amounts announced on the statement date (the 3/10/30-year refunding auctions). It is compared with the previous statement's sum.
  - The decision is timed at the later of the statement time and 11:00 New York, so it executes at the statement day's 15:00 mark.
  - The 2013-02-06 statement time is "NOT STATED" and is set to 09:00. This does not change the execution session.
- **Calendar sessions.** Sessions are counted on ZN's marked-session calendar for M1, M2, M3 and M5, and on ZT's for M4.
- **Data access.** Auction data is filtered to the run's window end when it is read. The BLS and refunding calendar files are parsed whole and filtered right away; they hold dates only, no market data.

## Files (in `research/signals/L0/claude/b16a/`)

- `screen_b16a.py`: the script, with the readings in its docstring.
- `test_screen_b16a.py`: 12 known-answer tests of timing and sign, including one local-data test of calendars and sizes. All pass.
- `results.json`: per variant: verdicts, admission checks, by year, sub-periods, long/short, per-leg diagnostics and Holm. It also lists the M5 events.
- `trials.jsonl`: 801 rows, run_id `claude-b16a-20261207`, `desk-v1`.
- `fig1_cumulative_net.png` and `fig2_net_by_year.png`: aggregate charts, no prices.

`ruff format` and `ruff check` are clean, and pytest gives 12 passed. Nothing was committed.

## research/trials.csv rows (one per H1)

```
2026-12-07,EOMC-1,L0 batch 16 M1 (Claude agent A),"+ZB -ZF DV01-neutral 1 unit each, 15:00 mark E-4 to mark E (literal 'four sessions'); 3k DV01; desk-v1",yield bp per trade,4 sessions,,,-0.833,-0.54,"103 trades 2010-06..2018-12",L0,rejected,"dev net NW t -1.77, 0/3 sub-periods positive; val net -1.60/trade t -2.01; ZB leg +2.60 but ZF short -3.43 bp/month (ZF richens more per DV01); book admission fails; EOM-1 r -0.13 pooled (dev +0.05, val -0.45)"
2026-12-07,PREMAC-1,L0 batch 16 M2 (Claude agent A),"+ZN from 15:00 mark 2 sessions before each payrolls and CPI release to mark 1 session before; 3k DV01; desk-v1",yield bp per trade,1 session,,,-0.219,-0.23,"205 trades 2010-06..2018-12",L0,rejected,"dev net NW t -0.66, only 2016-18 positive; gross -3.0x RT; val net -0.07/trade t -0.12; payrolls-only S1 dev t -0.67 (Holm p 1.0); EOM-1 r 0.04"
2026-12-07,AUCMID-1,L0 batch 16 M3 (Claude agent A),"short tenor future (2y ZT, 5y ZF, 7y ZN) from 15:00 mark 5 sessions before each auction to auction-day mark; postponed 2y 2015-11-04 dropped; 3k DV01; desk-v1",yield bp per trade,5 sessions,,,-0.222,-0.18,"503 harness trades (103 auctions per tenor) 2010-06..2018-12",L0,rejected,"dev net NW t -0.55; per auction ZT +0.35, ZF -0.01, ZN -1.43 bp; val t -1.23 (2020 -217 bp/unit); S1 to A+2 dev t -2.05 (Holm p 0.08): no pre-auction concession in 2/5/7y; EOM-1 r 0.00"
2026-12-07,TAXDAY-1,L0 batch 16 M4 (Claude agent A),"-ZT from 15:00 mark 3 sessions before quarterly corporate tax date (15th, next business day) to tax-date mark; 3k DV01; desk-v1",yield bp per trade,3 sessions,,,-0.475,-0.17,"35 trades 2010-06..2018-12",L0,rejected,"dev net NW t -0.55, only 2016-18 positive; val +3.85/trade t 1.25 but 2022 is 84% of val net and ex-best-5 < 0; post-date long S1 dev t 0.67 (Holm p 1.0); EOM-1 r 0.00"
2026-12-07,QRASIZE-1,L0 batch 16 M5 (Claude agent A),"refunding statement total of 3/10/30y offering amounts vs prior quarter: rise -> +ZT -ZN, cut -> -ZT +ZN, 10 sessions from first 15:00 mark after statement (11:00 ET); 3k DV01; desk-v1",yield bp per trade,10 sessions,,,1.283,0.14,"12 events (4 up, 8 down) 2010-08..2018-10",L0,rejected,"dev net NW t 0.39 (admission needs 1.0), ex-best-5 < 0 in dev and val, one year 94% of dev net, top-5 share 3.65; val 10 events +4.40/trade t 1.59; val MDE 9.2 bp >> mean; EOM-1 r 0.00"
```
