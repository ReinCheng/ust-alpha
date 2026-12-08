# L0 batch 19c: LBASIS-2, long basis only when the carry is high (pre-registration, results-informed)

Written 2026-12-08 08:29 New York by Claude, after batch 19 and 19b (development 2018-2020 fully
read for the long-basis trade). In 19b's pooled diagnostic, net per trade rose monotonically with the
decision row's implied repo minus SOFR, from -0.29 bp (lowest decile) to +1.01 bp (highest decile,
median spread +35 bp); deciles 6-10 were positive. That is what a carry mechanism predicts: the
basis trade earns the gap between the futures-implied financing rate and the actual one. Because
the rule below is chosen after seeing development, **development decides nothing here; the
validation window (2021-01-01..2022-12-31), read once, is the test.** 2023+ stays sealed.

## Rule (fixed now; no further choice is made after any validation number is seen)

- **LBASIS-2 H1 (`LBASIS-2/H1/irr20`):** batch 19 B1 H1 (every session, each of ZT, ZF, ZN, TN, ZB, UB,
  front contract's CTD from the 11:30 survey row available by 13:00; long USD 3k DV01 of the CTD, short
  futures at the CF ratio; 15:30 execution; 10-session hold; FND-2 rule; SOFR financing; desk-v1, four
  orders) **taken only when the decision row's implied repo minus the latest SOFR published by 13:00 is
  at least +20 bp.**
- **Marking fix (applies to the daily series only):** on early-close sessions no daily mark is
  taken; the P&L of that session rolls into the next full session (removes the stale-futures days of
  19b). Trade P&L is unchanged.
- **Statistics:** daily net, floored SE = max(iid, NW lag 10, NW lag 21), as before.

## Test (validation, read once, by the screener under Claude's instruction)

Pass if all of: net mean > 0 with floored daily t >= 1.0; net positive in 2021 and in 2022; net
without the five best days > 0; gross >= 3x the round trip; cost stress (desk-v1 doubled, SOFR + 10
bp) net > 0. A pass makes LBASIS-2 a book candidate (correlation with EOM-1 and the other sleeves
reported); a fail closes the long-basis line until new data (the sealed 2023+ years) is due.

Reported but deciding nothing: the same rule on development 2018-2020 (in-sample), by root and year,
the carry vs net-basis-change split, the 2022 hiking-cycle effect (flat-SOFR implied repo understates
financing when the Fed hikes during a hold).

## Who screens

Claude agent M (batch 19 main and 19b code). Run id `claude-r2-20261208`.

## Results

**Validation 2021-2022: fails all five tests; LBASIS-2 rejected; the long-basis line is closed until
the sealed 2023+ years are due.**

| test | validation | pass | development (in-sample, decides nothing) |
|---|---|---|---|
| net > 0, floored t >= 1 | -0.33 bp/day, t -0.08 | no | +0.53, t 1.80 |
| each year positive | 2021: no trade (spread never reached +20 bp); 2022: -161.7 bp | no | all three years positive |
| without best five days | -5.66 bp/day | no | +0.12 |
| gross >= 3x round trip | -0.26 bp per trade | no | 11.3x |
| cost stress | -0.50 bp/day | no | +0.42 |

In 2022 (491 trades) the carry was earned (+0.48 bp per trade) but the net basis moved against the
long-basis position by more (-0.74), in every root but UB, and the hikes added about 0.18 bp per trade
of financing above the flat-SOFR estimate. Trades entered at a wider spread lost more. Validation was
read in two runs with the same rule (the first stopped in a diagnostic after the tests were saved;
every test number reproduced exactly).
