# L0 batch 16 screen (Claude agent B): M10-M14

## Verdict

All five cards fail. None passes L0, and none is a `book-candidate`.

| card | H1 rule | L0 | book admission | main reason |
|---|---|---|---|---|
| M10 JPY-1 | 6J up >2.5% over 5 sessions: ZN long for 5 sessions | fail | fail | net is negative in both windows (dev t -1.56, val t -1.14) |
| M11 OILCRV-1 | CL 10-session log change beyond ±15%: 2s10s steepener or flattener for 10 sessions | fail | fail | dev t 1.84 is below 2.0; validation is flat (t 0.03); 2015 is 67% of dev net |
| M12 VIXREV-1 | VIX up >40% over 5 sessions and above 20: ZN short for 10 sessions | fail | fail | dev t 0.24; validation negative (2020 alone lost -74 bp) |
| M13 STIRCARRY-1 | each Friday, long the pack with the best roll-down/vol, short the worst, for one week | fail | fail | dev t 1.02 comes mostly from 2011; validation negative (t -1.77) |
| M14 STIRMR-1 | red-green slope z beyond ±2: bet on reversion for 15 sessions | fail | fail | loses in both windows (dev t -2.39, val t -1.84): the slope trends, it does not revert |

Units: yield bp (Treasury legs) or rate bp (STIR legs) per USD 3k DV01 unit. Costs are the harness costs: `desk-v1` for Treasury legs, `tick-v1` for STIR legs.

## Rulings that change the result (all fixed in the script docstring before any return was computed)

- **M13, whites.** The card defines roll-down as "rate minus the rate of the adjacent nearer pack, per quarter". So reds use (reds - whites)/4 and greens use (greens - reds)/4. Whites have no nearer futures pack in the strip, so their roll-down cannot be computed. The ranking is therefore over reds and greens only. I added no input the card does not name, such as spot or fed funds. **This is the main judgment call in the batch.**
- **Hold N sessions.** Sessions are counted on the first leg's 15:00 mark calendar. Every session on which the condition holds counts as a trigger. A new trigger restarts the hold, and when two triggers overlap the latest one decides the side.
- **Input timing.**
  - 6J and CL settlements are used from their `available_at`.
  - The STIR strip is used from its `available_at`, around 12:00-13:00 New York the next day.
  - VIX (FRED close of day d) is used from 24:00 of d, so it trades at the next session's 15:00 mark, as the card says.
  - M13's "every Friday" means the latest strip row published before Friday 15:00, usually Thursday's settlement.
- **Holm.** The family is {H1, S1} inside each card. I used the two-sided normal p of the daily-net Newey-West t.

## H1 statistics

| card | sample | trades | gross/trade | net/trade | round trip | gross/RT | NW t | Sharpe | turnover units/yr | top-5 share | EOM-1 r (mtm / booked) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M10 | dev | 19 | -5.26 | -5.32 | 0.054 | <0 | -1.56 | -0.61 | 4.4 | n/a | 0.01 / 0.00 |
| M10 | val | 9 | -6.22 | -6.28 | 0.054 | <0 | -1.14 | -0.41 | 4.3 | n/a | 0.02 / 0.04 |
| M11 | dev | 20 | 3.96 | 3.85 | 0.090 | 43.8 | 1.84 | 0.51 | 8.6 | 0.72 | -0.06 / -0.03 |
| M11 | val | 15 | 0.20 | 0.10 | 0.090 | 2.2 | 0.03 | 0.01 | 14.8 | 26.1 | 0.04 / 0.11 |
| M12 | dev | 16 | 1.40 | 1.34 | 0.054 | 25.7 | 0.24 | 0.10 | 3.7 | 5.76 | -0.06 / -0.03 |
| M12 | val | 10 | -5.79 | -5.85 | 0.054 | <0 | -0.83 | -0.36 | 4.5 | n/a | -0.04 / -0.01 |
| M13 | dev | 32 | 4.47 | 2.99 | 1.20 | 3.7 | 1.02 | 0.34 | 14.5 | 2.33 | 0.06 / 0.02 |
| M13 | val | 17 | -5.88 | -7.44 | 1.20 | <0 | -1.77 | -0.94 | 17.0 | n/a | 0.05 / -0.05 |
| M14 | dev | 23 | -4.44 | -5.78 | 1.20 | <0 | -2.39 | -0.77 | 10.7 | n/a | -0.07 / 0.00 |
| M14 | val | 12 | -6.24 | -7.67 | 1.20 | <0 | -1.84 | -0.88 | 12.0 | n/a | 0.09 / 0.02 |

Sub-period mean daily net, development (2010-12 / 2013-15 / 2016-18):

| card | 2010-12 | 2013-15 | 2016-18 |
|---|---|---|---|
| M10 | − | − | − |
| M11 | − | + | + |
| M12 | − | + | + |
| M13 | + | − | − |
| M14 | − | − | − |

M11 and M12 have the sign right in 2 of 3 sub-periods. Both still fail on t and on MDE.

Long and short trades apart (development, net bp per trade):

| card | first side | second side |
|---|---|---|
| M10 | long only: 19 trades, -5.32 | none |
| M11 | steepeners: 8 trades, -0.32 | flatteners: 12 trades, +6.62 |
| M12 | none | short only: 16 trades, +1.34 |
| M13 | long reds / short greens: 16 trades, -0.33 | long greens / short reds: 16 trades, +6.31 |
| M14 | flatteners: 9 trades, -4.76 | steepeners: 14 trades, -6.43 |

By year: the full table is in `results.json`, and the second figure shows it.
- M10 lost -70 bp in 2013 and -47 bp in 2022.
- M11 made +51 bp of its +77 bp dev net in 2015.
- M13 made +101 bp in 2011, which is more than its whole dev net.

## Gates

L0 gates (development):

| card | t ≥ 2 | sign 2 of 3 | 2016-18 positive | gross ≥ 3×RT | MDE ≤ mean |
|---|---|---|---|---|---|
| M10 | ✗ | ✗ | ✗ | ✗ | ✗ |
| M11 | ✗ (1.84) | ✓ | ✓ | ✓ | ✗ (4.68 > 3.85) |
| M12 | ✗ | ✓ | ✓ | ✓ | ✗ (16.9 > 1.34) |
| M13 | ✗ | ✗ | ✗ | ✓ | ✗ (14.1 > 2.99) |
| M14 | ✗ | ✗ | ✗ | ✗ | ✗ |

Book admission checks (✓ pass, ✗ fail):

| check | M10 | M11 | M12 | M13 | M14 |
|---|---|---|---|---|---|
| dev mean > 0 | ✗ | ✓ | ✓ | ✓ | ✗ |
| val mean > 0 | ✗ | ✓ (+0.002) | ✗ | ✗ | ✗ |
| dev NW t ≥ 1 (ledger t) | ✗ | ✓ 1.76 | ✗ 0.25 | ✗ 0.996 | ✗ |
| dev mean without best 5 days > 0 | ✗ | ✓ | ✗ | ✓ | ✗ |
| val mean without best 5 days > 0 | ✗ | ✗ | ✗ | ✗ | ✗ |
| dev year share ≤ 40% | ✗ | ✗ 67% | ✗ 126% | ✗ 106% | ✗ |
| val year share ≤ 60% | ✗ | ✗ | ✗ | ✗ | ✗ |
| EOM-1 correlation < 0.3 | ✓ 0.01 | ✓ 0.03 | ✓ -0.02 | ✓ 0.06 | ✓ 0.01 |

M13's development t is 1.02 on the L0 statistic but 0.996 on the ledger's own `nw_t`, so it misses the admission t bar by a hair. It also fails on validation.

## Secondaries (Holm inside each card; never admitted on their own)

| card | S1 | dev net/trade, t | val net/trade, t | dev p (Holm) H1 / S1 |
|---|---|---|---|---|
| M10 | threshold 2.0% | -3.82, -1.85 | -4.15, -0.92 | 0.128 / 0.128 |
| M11 | threshold 20% | +6.58, 1.32 (4 trades) | -4.63, -0.85 | 0.132 / 0.188 |
| M12 | ZT instead of ZN | +1.60, 0.50 | -4.53, -0.56 | 1.0 / 1.0 |
| M13 | long-only the best pack | +11.28, 1.61 | -9.72, -0.78 | 0.306 / 0.215 |
| M14 | z threshold 1.5 | -6.17, -2.24 | -11.61, -1.81 | 0.034 / 0.034 |

M14 is the only card that is significant after Holm, and it is significant in the wrong direction: reverting the red-green slope loses money. That is a finding to record. It does not make a flipped rule admissible. M13's long-only secondary also correlates 0.31 with EOM-1.

## research/trials.csv rows (one per H1)

```
2026-12-07,JPY-1,L0 batch 16 M10 (Claude agent B),"6J 5-session chained change > +2.5% -> ZN long 5 sessions from first 15:00 mark after settlement available_at; 3k DV01; desk-v1",yield bp per trade,5 sessions,,,-5.320,-0.61,"19 dev trades (val 9)",L0,rejected,"dev NW t -1.56, val t -1.14 (net/trade -6.28); no sub-period positive; gross negative; S1 2.0% also negative; EOM-1 r 0.01; book admission fails"
2026-12-07,OILCRV-1,L0 batch 16 M11 (Claude agent B),"CL 10-session log change > +15% steepener (long ZT/short ZN) / < -15% flattener, 10 sessions; 3k DV01 each leg; desk-v1",yield bp per trade,10 sessions,,,3.846,0.51,"20 dev trades (val 15)",L0,rejected,"dev NW t 1.84 < 2.0; MDE 4.68 > 3.85; 2015 = 67% of dev net; val net/trade +0.10 (t 0.03), val ex-best-5 negative; flatteners +6.62, steepeners -0.32; EOM-1 r 0.03"
2026-12-07,VIXREV-1,L0 batch 16 M12 (Claude agent B),"VIX 5-obs rise > 40% and VIX > 20 -> ZN short 10 sessions from next session 15:00; 3k DV01; desk-v1",yield bp per trade,10 sessions,,,1.337,0.10,"16 dev trades (val 10)",L0,rejected,"dev NW t 0.24; MDE 16.9 > 1.34; val net/trade -5.85 (t -0.83, 2020 -74 bp); S1 ZT also fails; EOM-1 r -0.02"
2026-12-07,STIRCARRY-1,L0 batch 16 M13 (Claude agent B),"weekly (Fri, Thu settlement) roll-down/4 over 63-session vol, reds vs greens (whites have no nearer pack: not ranked); long best/short worst 1 unit each, 1 week; tick-v1",rate bp per trade,1 week,,,2.991,0.34,"32 dev trades (val 17)",L0,rejected,"dev NW t 1.02 (ledger t 0.996), 2011 = 106% of dev net, only 2010-12 positive; val net/trade -7.44 (t -1.77); S1 long-only dev t 1.61, val -0.78, EOM-1 r 0.31"
2026-12-07,STIRMR-1,L0 batch 16 M14 (Claude agent B),"green-red pack slope z over 126 sessions; z >= 2 flatten (long greens/short reds), z <= -2 steepen, 15 sessions; tick-v1",rate bp per trade,15 sessions,,,-5.778,-0.77,"23 dev trades (val 12)",L0,rejected,"dev NW t -2.39 (Holm p 0.034, wrong sign: slope trends), val t -1.84; all sub-periods negative; S1 z 1.5 also negative; EOM-1 r 0.01"
```

## Files and checks

All files are in `research/signals/L0/claude/b16b/`. Nothing was committed and nothing outside this folder was changed.

- `screen_b16b.py`: rulings docstring, pure signal functions, and the `run_card` calls.
- `test_screen_b16b.py`: 16 known-answer tests on synthetic data. They cover:
  - entry at the first mark strictly after an input is published;
  - an N-session hold, checked against the engine;
  - re-triggers and overlaps;
  - the 6J, CL, VIX, carry and slope signs and thresholds;
  - Friday as-of timing;
  - no use of future rows in the z-score;
  - Holm;
  - dropping rows dated after the window ends.
- `results.json`: per card, H1 and S1 summaries, the full harness verdicts, admission checks, by year, long/short apart, Holm, and trigger counts.
- `trials.jsonl`: 910 harness rows plus Holm rows, run_id `claude-b16b-r0-20261207`.
- `fig1_cumulative_net.png` and `fig2_net_by_year.png`: H1 rules only, aggregate, no prices.

Checks run:
- `ruff format`: no changes needed.
- `ruff check`: all checks passed.
- `pytest` on the test file: 16 passed.
- No row dated 2023 or later was read. No local paths are in the outputs. No cost parameter is printed.

Caveats:
- When a settlement exists on a day that is not a roll session (for example 24 December), the harness's `log_ret` spans that day. I used it as given.
- The M14 slope also jumps when packs are re-formed and at the GE to SR3 switch on 2022-06-06. The card's definition implies this, so I left it unadjusted.
