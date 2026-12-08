# L0 batch 22 screen (Claude): EOMREV-1, the reversal after the month-end rebalance

## Verdict

EOMREV-1 fails both tests. No variant passes L0 and none is a book candidate.

The short earns a little in development (+0.72 bp a trade for H1). It loses in validation (−1.23 bp a trade). Every validation year loses money per trade.

The mechanism checks also go against the idea:
- Quarter-end months are where index buying is largest, and they lose in both windows.
- The reversal is not bigger after bigger EOM-1 rallies.

The daily correlation with EOM-1 is zero, but adding H1 to EOM-1 makes the combined book worse.

| variant | rule | dev trades | dev net bp/trade | dev NW t | val trades | val net bp/trade | val NW t | L0 | book |
|---|---|---|---|---|---|---|---|---|---|
| H1 `EOMREV-1/H1/zf2` | −ZF, ME mark to ME+2 mark | 102 | +0.72 | 1.16 | 47 | −1.23 | −0.83 | fail | fail |
| S1 `EOMREV-1/S1/zf1` | −ZF, ME to ME+1 | 102 | +0.85 | 1.70 | 47 | −1.00 | −0.79 | fail | fail |
| S2 `EOMREV-1/S2/zn2` | −ZN, ME to ME+2 | 102 | +0.70 | 0.96 | 47 | −1.45 | −1.06 | fail | fail |

**Units and setup.**
- P&L is in yield bp per USD 3k DV01 unit, net of `desk-v1`, on 15:00 New York marks.
- Development is 2010-06-07..2018-12-31. Validation is 2019-2022.
- Nothing dated 2023 or later was read.

## Rulings (written before any return was computed)

1. **ME** is the last session of the calendar month that has a harness mark. ME+k counts marked sessions after it. ZF and ZN have identical calendars (I checked dates only).
2. **Month-ends with no 15:00 mark** use the previous marked session as ME. This is the same calendar the EOM-1 proxy closes on.
   - Development: 2010-12-31 (holiday, early close), Good Friday 2013 and 2018, and the day after Thanksgiving in 2013 and 2014.
   - Validation: the day after Thanksgiving 2019, Memorial Day 2021, and two full sessions with a vendor data gap (2020-02-27/28 and 2020-06-30).
   - In the months where a real business month-end exists but has no mark, the short is held across the real month-end. I kept these months for the verdict. A diagnostic drops them.
   - 2a (amendment after the first run, diagnostic only): the clean-month test wrongly flagged 2021-12-31. That is a marked full session that the federal calendar lists as an observed holiday. A month is now flagged only when ME falls before the last federal business weekday. The verdict numbers are unchanged.
3. **Hold clock.** "From mark X to mark Y" means held after the marks of X..Y−1 and flat after Y. The target is written with date labels, each one session earlier than the hold.
4. **Size.** One unit is −1 × USD 3k DV01 of the front contract. Rolls are handled by the harness; H1 had 25 roll orders in development and 0 roll gaps.
5. **Dropped months.** December 2018 is dropped because its exit falls in 2019. December 2022 is dropped because its exit falls in the sealed 2023. That leaves 102 development and 47 validation trades.
6. **Statistics and gates** are the harness's. H1 alone decides. S1 and S2 are corrected with Holm within the card.
7. **EOM-1 reference** is the harness proxy: long ZN over the last three sessions, ME−3 to ME. "EOM-1's own move" is that proxy's gross in the month. "Reversal" is the EOMREV trade's gross. I fit an OLS slope with an HC1 t and compare terciles.
8. **Month groups:** quarter-end months (Mar, Jun, Sep, Dec), year-end (Dec), and the other eight months.
9. **Combined book** = EOM-1 proxy plus the variant, one unit each. This is a "sum of single sleeves" number. Their holding days never overlap. Both pay costs at ME's mark, so ME is the only session where both have nonzero P&L.
10. **Event path:** mean cumulative long return of ZF and ZN from ME−5 to ME+5.

## H1 detail

| | development | validation |
|---|---|---|
| trades | 102 | 47 |
| gross / net bp per trade | +0.76 / +0.72 | −1.19 / −1.23 |
| gross / round trip | 19.2 | −29.9 |
| NW t net (gross) | 1.16 (1.22) | −0.83 (−0.81) |
| Sharpe (annual) | 0.36 | −0.39 |
| USD/day at 1 unit | +103 | −173 |
| hit rate | 49% | 51% |
| top-5 trade share; best day share | 1.10; 0.22 | n/a (total < 0) |

**L0 gates (development):**

| gate | result | value |
|---|---|---|
| NW t ≥ 2 | fail | 1.16 |
| sign right in 2 of 3 sub-periods | pass | 2010-12 −0.023, 2013-15 +0.074, 2016-18 +0.043 bp/day |
| 2016-18 positive | pass | |
| gross ≥ 3 × round trip | pass | 19.2 |
| validation MDE ≤ dev mean per trade | fail | 1.81 > 0.72 bp |
| daily MDE (information only) | fail | |

**Book admission:**

| check | result | value |
|---|---|---|
| dev mean > 0 | pass | +0.034 bp/day |
| val mean > 0 | fail | −0.058 |
| dev NW t ≥ 1 | pass | 1.15 |
| dev mean without best 5 days > 0 | pass | +0.007 |
| val mean without best 5 days > 0 | fail | −0.145 |
| dev year share ≤ 40% | pass | 37% |
| val year share ≤ 60% | fail | undefined, because validation net is negative |
| correlation with EOM-1 < 0.3 | pass | −0.0002 pooled |

**Net bp per trade by entry year:**

| | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---|---|---|---|---|---|---|---|---|
| development | +1.75 (7) | −2.79 | +0.88 | +0.70 | +0.56 | +2.66 | +0.54 | +0.61 | +2.11 (11) |

| | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|
| validation | −2.44 | −0.88 | −1.16 | −0.35 (11) |

## Quarter-end versus other months (H1, net bp per trade, simple t)

| | dev quarter-end | dev year-end | dev other | val quarter-end | val year-end | val other |
|---|---|---|---|---|---|---|
| trades | 34 | 8 | 68 | 15 | 3 | 32 |
| net / trade | −0.80 | −0.99 | +1.48 | −2.80 | −0.51 | −0.49 |
| t | −0.94 | −0.53 | 1.83 | −1.05 | −0.09 | −0.27 |

All of the development gain comes from ordinary months. Quarter-ends, where index extension is largest, lose in both windows. That is the opposite of what a price-pressure reversal predicts.

## Reversal against EOM-1's own move that month (H1)

| | dev | val |
|---|---|---|
| OLS slope (HC1 t), corr | −0.05 (−0.57), −0.06 | −0.10 (−0.44), −0.09 |
| reversal gross in move terciles low / mid / high | +1.70 / +0.62 / −0.05 | +1.02 / −4.30 / −0.48 |
| mean move in those terciles | −5.7 / +3.4 / +10.3 | −6.2 / +2.2 / +14.0 |

- The reversal is not proportional. The biggest month-end rallies are not given back over the next two sessions.
- Using ZF's own move gives the same picture.
- S1 in validation has a significantly wrong slope (−0.34, t −2.11).

## Correlation with EOM-1 and the combined book (H1)

| | EOM-1 proxy alone | H1 alone | EOM-1 + H1 | daily corr |
|---|---|---|---|---|
| dev Sharpe (NW t) | 1.10 (3.52) | 0.36 (1.16) | 1.09 (3.55) | −0.002 |
| val Sharpe (NW t) | 1.14 (2.22) | −0.39 (−0.83) | 0.47 (1.00) | +0.002 |
| pooled Sharpe (NW t) | 1.11 (4.12) | 0.04 (0.17) | 0.85 (3.29) | −0.000 |

S1 + EOM-1: dev 1.25, val 0.58, pooled 0.99. S2 + EOM-1: pooled 0.81.

## Secondaries

| | S1 dev | S1 val | S2 dev | S2 val |
|---|---|---|---|---|
| net bp/trade | +0.85 | −1.00 | +0.70 | −1.45 |
| NW t | 1.70 | −0.79 | 0.96 | −1.06 |
| Sharpe | 0.58 | −0.39 | 0.31 | −0.50 |
| USD/day | +121 | −141 | +100 | −205 |
| Holm p | 0.27 | 0.86 | 0.49 | 0.86 |

- S1 is positive in all three development sub-periods (+0.007, +0.024, +0.086 bp/day). It fails L0 on t and on MDE (1.46 > 0.85), and every validation year loses.
- S2 also fails admission on dev t (0.96) and dev year share (45%).
- H1's Holm p is 0.49 in development and 0.86 in validation.

## Clean-month sensitivity (H1)

| | months dropped | result on clean months only |
|---|---|---|
| development | 4 (these won +2.80 each) | 98 trades, +0.64 bp/trade, t 0.99 |
| validation | 3 (2019-11, 2020-02, 2020-06; these lost −13.9 each, Feb 2020 is COVID) | 44 trades, −0.36 bp/trade, t −0.26 |

The validation loss is not only the calendar ruling.

## Event path (gross, mean cumulative ZF long, ME−5 = 0)

| | at ME | ME+1 | ME+2 | ME+3 | ME+5 |
|---|---|---|---|---|---|
| development | +3.83 | +2.95 | +3.07 | +2.60 | +2.82 |
| validation | +3.80 | +4.75 | +4.98 | +2.93 | +1.28 |

- In development about 0.9 bp comes back on ME+1, then the path stays flat.
- In validation, prices keep rising through ME+2 and fall afterwards.

## Doubts

- **The validation drop after ME+2 was seen after the results.** It is absent in development. It must not become a new rule from this screen; a later-window card would have to say why, with development already seen and flat there.
- **Low power.** At 12 trades a year, the validation MDE (1.8 bp a trade) is about 2.5 times the development mean. Even a real small reversal could not be confirmed.
- **EOM-1 reference is a proxy.** It is the harness's ZN last-three-days proxy, not the registered EOM-1 ZF sleeve. The correlation and the combined book depend on that proxy.
- **Calendar rulings are needed in 9 of 156 months.** The two 2020 vendor gaps put the short across real month-ends during big rallies. The clean-month check shows this does not change the sign.
- **2011 is the worst development year.** Its loss of −2.79 bp a trade is roughly the US downgrade and safe-haven rally. Without it, development looks a bit better, but validation still fails.

Files are in `research/signals/L0/claude/b22/`:
- screen_b22.py
- test_screen_b22.py
- results.json
- trials.jsonl
- fig1_cumulative_net.png
- fig2_event_path.png
