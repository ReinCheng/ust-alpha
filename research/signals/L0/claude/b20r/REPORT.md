# L0 batch 20 screen (Claude agent R): E9 COUPON15-1 and E10 SLOPEPOOL-1

## Verdict

Both cards fail L0 and book admission. No variant gets a second screen.

| card | H1 rule | dev net t | val net t | L0 | book admission |
|---|---|---|---|---|---|
| E9 COUPON15-1 | +ZN from 3 sessions before the 15th to the payment mark, Feb/May/Aug/Nov | −0.50 | +1.65 | fail | fail (dev loses; 2019 is 60.4% of val net) |
| E10 SLOPEPOOL-1 | equal-risk sum of ZT/ZF, ZF/ZN, ZN/ZB, ZT/ZN; sign of the 63-session slope change; weekly | +0.43 | +0.18 | fail | fail (dev t < 1; ex-best-5 < 0 in both windows; year shares 110% and 281%) |

- **Units:** yield bp per USD 3k DV01 unit, cost `desk-v1` through the harness, 15:00 New York marks.
- **Windows:** development 2010-06-07..2018-12-31 (the first marked session is 06-08) and validation 2019-2022. Nothing from 2023 on was read.
- **Run id:** `claude-r0-20261208`.

## Rulings (written in the script docstring before any return was computed)

1. **R1 Hold clock.** "From the mark of X to the mark of Y" means the position is held after the marks of X..Y-1 and is flat after Y. Calendar targets carry date labels: the session before is the label, and the harness trades it at the next mark.
2. **R2 Sessions.** A session is a harness marked session. ZT, ZF, ZN and ZB have the same marked calendar for 2010-2022. Columbus Day and Veterans Day have marks and count as sessions. Presidents Day, MLK Day and Good Friday have none.
3. **R3 Window edges.** An event whose entry and exit are not both inside the window is dropped.
4. **R4 Statistics.** Trades, gates, admission and the EOM-1 correlation are the harness's. H1 alone decides a card. Holm runs inside each card.
5. **R5 Ids.** Candidate ids are as in the card text.
6. **R6 Payment session (E9).** The payment session P is the first marked session on or after the 15th. Entry is the 3rd marked session strictly before the 15th, which is the same as the 3rd before P. The trade earns three returns.
   - Weekend 15ths move to Monday.
   - The holiday 15ths have no mark and move to the next session: 2010-02-15, 2016-02-15 and 2021-02-15 (Presidents Day) and 2018-01-15 (MLK Day).
7. **R6a (amendment).** 2022-04-15 is a Fedwire business day but has no CME session (Good Friday). The card's text decides: exit at the next session, 2022-04-18. This affects S1 only, in validation. Every other event matched the business-day payment date.
8. **R7 Variants (E9).** H1 is ZN in Feb/May/Aug/Nov. S1 is ZN in every month. S2 is ZB in Feb/May/Aug/Nov.
9. **R8 Diagnostic (E9).** The path around P, from 10 sessions before to 5 after. It is not a variant.
10. **R9 Spread change (E10).** The spread change of a curve is dy(long) − dy(short). Here dy is the harness's futures yield change from one 15:00 mark to the next, always inside one contract, so no roll jump enters.
11. **R10 Signal (E10).** The 63-session change is the sum of the daily spread changes over the 63 sessions ending at the decision session. A missing leg change counts as zero.
    - If the curve steepened, hold a steepener: long the short tenor, short the long tenor.
    - If it flattened, hold a flattener.
    - If the change is exactly zero, the curve is flat.
12. **R11 Risk sizing (E10).** Sigma is the standard deviation (ddof 1) of the curve's daily spread changes over the last 60 sessions, needing at least 50 valid changes.
    - Units per curve = (1/σ_i) / mean_j(1/σ_j). Every curve therefore carries equal ex-ante risk, and the four curves average 1 unit per leg.
    - There is no volatility target on the whole book; the card names none.
    - If any curve is undefined, the whole book is flat.
13. **R12 Weekly rebalance (E10).** The book trades at the last marked session of each ISO week. That is the Friday, or Thursday when Friday has no mark. The decision uses marks through the session before. Units stay fixed until the next rebalance. Decisions made before a window starts enter at its first mark.
14. **R13 Legs and costs (E10).** H1 uses lookback 63 and S1 uses 126; the volatility window is 60 for both. The eight legs are traded separately, with no netting across curves, which is the conservative cost. Per-curve runs, steepener vs flattener and the level beta are diagnostics of the same positions.

## E9 COUPON15-1 (all long only, so there is no short side)

| | H1 ZN refunding | S1 ZN all months | S2 ZB refunding |
|---|---|---|---|
| dev trades | 34 | 103 | 34 |
| dev gross / net per trade | −0.76 / −0.81 | +1.16 / +1.10 | −0.26 / −0.29 |
| dev NW t (gross t) | −0.50 (−0.47) | +1.31 (+1.37) | −0.19 (−0.17) |
| dev Sharpe, USD/day | −0.19, −39 | +0.44, +159 | −0.07, −14 |
| val trades | 16 | 48 | 16 |
| val net per trade, t | +2.63, +1.65 | −0.75, −0.60 | +1.91, +1.12 |
| val Sharpe, USD/day | +0.62, +126 | −0.26, −108 | +0.49, +92 |
| EOM-1 correlation (pooled) | 0.00 | 0.00 | 0.00 |
| Holm p, dev / val | 1.00 / 0.29 | 0.57 / 0.55 | 1.00 / 0.53 |

**H1 L0 gates:**

| gate | value | result |
|---|---|---|
| t ≥ 2 | −0.50 | fail |
| sign right in 2 of 3 sub-periods | 10-12 −, 13-15 +, 16-18 − | fail |
| 2016-18 positive | − | fail |
| gross ≥ 3x round trip | −14.0x | fail |
| validation MDE ≤ dev mean | 4.87 bp vs −0.81 | fail |

**H1 admission checks:**

| check | value | result |
|---|---|---|
| dev mean > 0 | −0.013 | fail |
| val mean > 0 | +0.042 | pass |
| dev t ≥ 1 | −0.50 | fail |
| dev mean without the best 5 days > 0 | −0.031 | fail |
| val mean without the best 5 days > 0 | +0.002 | pass |
| dev year share ≤ 40% | undefined (net < 0) | fail |
| val year share ≤ 60% | 60.4% | fail |
| correlation with EOM-1 < 0.3 | 0.00 | pass |

**H1 net by year (bp):**

| | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| net | −19.4 | +5.4 | −2.8 | −5.1 | +36.6 | +3.4 | −32.3 | −2.7 | −10.7 | +25.4 | +16.6 | −4.2 | +4.2 |

**S1 (all months)** is the only E9 variant with dev t above 1. But all of its gain is 2013-15 (t 2.76), it loses in 2010-12 and 2016-18, and 2014 is 49% of dev net. In validation it loses, with 2022 at −76 bp.

**Event path** (fig2): in development ZN drifts down about 0.8 bp over the hold in refunding months. In validation every series falls before P, and refunding months recover only after it. There is no stable pre-payment bid in futures.

## E10 SLOPEPOOL-1

| | H1 lb63 | S1 lb126 |
|---|---|---|
| dev harness trades | 152 | 111 |
| dev gross / net per trade | +0.85 / +0.63 | +0.31 / +0.09 |
| dev NW t (gross t) | +0.43 (+0.58) | +0.05 (+0.17) |
| dev Sharpe, USD/day | +0.13, +135 | +0.01, +14 |
| val trades, net per trade | 71, +0.45 | 56, +2.80 |
| val NW t, Sharpe, USD/day | +0.18, +0.08, +96 | +0.93, +0.42, +471 |
| turnover, units/yr (dev) | 112 | 71 |
| EOM-1 correlation (pooled) | 0.01 | 0.04 |
| level beta to ZN daily return, dev / val | +0.17 / −0.19 | +0.25 / −0.14 |
| Holm p, dev / val | 1.00 / 0.86 | 1.00 / 0.71 |

USD/day is at about 1 unit per leg per curve: four curves, eight legs.

**H1 L0 gates:**

| gate | value | result |
|---|---|---|
| t ≥ 2 | 0.43 | fail |
| sign right in 2 of 3 sub-periods | 10-12 +, 13-15 −, 16-18 + | pass |
| 2016-18 positive | + | pass |
| gross ≥ 3x round trip | 2.44x | fail |
| validation MDE ≤ dev mean | 3.98 bp vs 0.63 | fail |

**H1 admission checks:**

| check | value | result |
|---|---|---|
| dev mean > 0 | +0.045 | pass |
| val mean > 0 | +0.032 | pass |
| dev t ≥ 1 | 0.43 | fail |
| dev mean without the best 5 days > 0 | −0.020 | fail |
| val mean without the best 5 days > 0 | −0.104 | fail |
| dev year share ≤ 40% | 110% | fail |
| val year share ≤ 60% | 281% | fail |
| correlation with EOM-1 < 0.3 | 0.014 | pass |

**H1 net by year (bp):**

| | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| net | +55.6 | +89.0 | −64.6 | −47.6 | −35.5 | −4.4 | +106.2 | +100.3 | −102.7 | +41.7 | −46.5 | +89.3 | −52.6 |

The path is a large swing around zero (fig1).

**Per curve, H1 net (bp), dev / val:**

| curve | dev | val |
|---|---|---|
| ZT/ZF | +43.8 (t 0.56) | −46.0 |
| ZF/ZN | −5.0 | +52.3 |
| ZN/ZB | −1.8 | −1.5 |
| ZT/ZN | +59.3 (t 0.71) | +27.0 |

No curve reaches t 1 in development. Mean units per curve run from 0.6 (ZT/ZN) to 1.5 (ZF/ZN), and the maximum is 1.9 units, about USD 5.6k DV01 per order.

**Long vs short (steepener vs flattener, summed over curves, net bp):**

| | dev | val |
|---|---|---|
| H1 steepeners | −71 | −102 |
| H1 flatteners | +168 | +133 |
| S1 steepeners | −156 | −39 |
| S1 flatteners | +166 | +195 |

The harness's own long/short split follows the first leg (a ZT/ZF steepener), so it is not meaningful for this book.

## Doubts

- **E9 is underpowered.** It has 34 dev and 16 val events. The validation MDE (4.9 bp a trade) is six times the size of any plausible effect, so even a real mid-month bid of about 1 bp could not pass.
- **E10's per-trade numbers depend on the harness trade definition.** A "trade" is a run with the same sign on all eight legs, so the gross ≥ 3x round-trip test penalises a pooled book. The verdict does not depend on this: the daily gross t is only 0.58 and no single curve reaches t 1.
- **No netting in E10 is conservative but does not matter.** Dev costs are about 32 bp against about 129 bp gross; gross alone is not significant.
- **Yield changes come from futures.** They use the synthetic-CTD DV01, not par yields. CTD switches in ZB could add noise to the ZN/ZB spread.
- **Steepeners lose and flatteners win in both windows for both lookbacks.** This was seen after the fact. A flattener-only rule would be a new card with its own registration, and it would load on the level (beta changes sign between windows).
- **The single-curve 2s10s momentum seen in batch 16 (M15 SLOPEMOM-1) does not survive pooling, weekly rebalancing and equal risk.** ZT/ZN alone here has dev t 0.71. M15 used GSW yields with a 21-session rebalance, so the gap may be the design or noise. With batch 16, this points to slow curve trend being too weak to be a sleeve at our cost and sample.

## Suggested research/trials.csv rows (one per H1; not written)

```
2026-12-08,COUPON15-1,L0 batch 20 E9 (Claude agent R),"+ZN from 15:00 mark 3 sessions before the 15th (Feb/May/Aug/Nov; next session if not a session) to the payment-session mark; 3k DV01; desk-v1",yield bp per trade,3 sessions,,,-0.815,-0.19,"34 trades 2010-08..2018-11",L0,rejected,"dev NW t -0.50, sub-periods - + -; val +2.63/trade t 1.65 but 2019 is 60.4% of val; S1 all months dev t 1.31 (2013-15 only), val t -0.60; S2 ZB dev t -0.19; EOM-1 r 0.00; underpowered (MDE 4.9 bp)"
2026-12-08,SLOPEPOOL-1,L0 batch 20 E10 (Claude agent R),"sign of 63-session futures yield-spread change on ZT/ZF, ZF/ZN, ZN/ZB, ZT/ZN, equal ex-ante risk (60-session sigma, mean 1 unit), weekly Friday rebalance; 8 legs unnetted; 3k DV01; desk-v1",yield bp per trade,weekly,,,0.634,0.13,"152 harness trades 2010-06..2018-12",L0,rejected,"dev NW t 0.43, gross/RT 2.4x; val t 0.18; ex-best-5 < 0 both windows; year shares 110%/281%; flatteners earn, steepeners lose; S1 lb126 dev t 0.05, val t 0.93; EOM-1 r 0.01"
```

Files are in `research/signals/L0/claude/b20r/`:
- `screen_b20r.py` (rulings in its docstring)
- `test_screen_b20r.py`
- `results.json`
- `trials.jsonl` (433 rows, no nulls)
- `fig1_cumulative_net.png`
- `fig2_e9_event_path.png`
