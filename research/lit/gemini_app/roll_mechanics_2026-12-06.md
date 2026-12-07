# Gemini Deep Research #24: the quarterly roll in Treasury futures (read 2026-12-06)

Source: Gemini app Deep Research ("US Treasury Futures Quarterly Roll", finished 2026-12-06 09:52,
read by Claude 2026-12-06 evening by scrolling the report; the long literature table and source list
were skimmed, not transcribed). Gemini's claims are leads, not facts: every number below is Gemini's
and must be checked at the primary source before a pre-registration relies on it.

## What it says, in short

1. **No peer-reviewed study shows an unconditional calendar-spread anomaly around first notice that
   clears one spread tick.** The evidence on roll pressure is practitioner research and official
   reports (OFR, Fed FEDS notes), without audited t-statistics. This agrees with ROLL-2 (rejected
   2026-12-06: development +0.099 bp a contract-roll, t 1.39; RREV-1 wrong in sign).
2. **Why pressure stays small:** the roll is announced and uninformative, so liquidity providers
   pre-position ("sunshine trading"; Bessembinder, Carrion, Tuttle and Venkataraman, JFE 2016, on USO
   rolls). Irwin, Sanders and Yan (working paper 2022) find commodity index roll costs fell by more
   than 85% after 2011. The CME calendar-spread book is far deeper than the outright legs in the roll
   window; spreads trade cheaper as spreads than legged (also in 8 of 9 European bond futures, per a
   2026 SSRN paper by Uzun and Stenfors that we have not read).
3. **Who rolls:** asset managers hold about a third of long open interest (Barth, Kahn, Monin and
   Sokolinskiy, FEDS 2024-039; Gemini quotes 31% and 62% of open-interest growth 2021-2023); basis
   funds are the natural buyers of the cheapened spread. Physical delivery is small (median a few per
   cent of open interest, under 2% recently). Rolling is about 97-99% complete by first notice.
4. **Confounder: auctions in the roll window.** 2-, 5- and 7-year auctions fall at month end, inside
   the roll window, and the quarterly refunding (10-, 20-, 30-year) falls in Feb/May/Aug/Nov.
   Auction concessions (Lou, Yan and Zhang, RFS 2013: 5-day concessions of about 4-5 bp in 2y and 5y
   notes, reversed within 5-10 days) can push the deferred contract cheap and add noise to any roll
   study. AUC-1 and AUC-2 already tested the auction concession in futures (rejected / stopped).

## Structural changes that matter for us (check before use)

- **Calendar-spread tick halved**: ZT in January 2019, ZF on 2026-04-27 and ZN on 2026-11-02 (trade
  date), from 1/4 to 1/8 of 1/32 (CME/CBOT SER notices 8171 and 9725 per Gemini). Our cost ID
  `spread-v1` charges one spread tick; for ZN from 2026-11 that tick is half the old one. A future
  roll study on ZF/ZN after these dates would face a lower hurdle; past ROLL-2 numbers are unaffected.
- **Bloomberg roll date**: from May 2026 the Bloomberg Mirror Futures and Duration Hedged indices roll
  on the fourth business day before month end (FND - 4), priced at 15:00 ET, instead of on FND. The
  cash-index clock moved from 15:00 to 16:00 on 2021-01-14 (already used by EOM-1 and EMR-1).
- **Clearing**: SEC mandatory central clearing of Treasury cash trades from 2026-12-31 and repo from
  2027-06-30; CME-FICC cross-margining (Gemini: approved 2026-04-15). Basis-trade size (Gemini,
  citing Fed and OFR notes) near USD 1.2-1.5 trillion in 2026.
- **30-year yields near 6%** (Gemini: about 5.7% in autumn 2026): close to the futures' 6% notional
  coupon, so CTD switches in ZB/UB are live again.

## Gemini's ranked rules and our view

| # | Gemini rule | Our view |
|---|---|---|
| 1 | Conditional liquidity provision: buy the front-deferred spread passively FND-6..FND-2 when the deferred contract's option-adjusted basis net of carry is cheap and asset-manager longs are large (CFTC TFF) | Needs CTD, repo and basis data we do not have; the unconditional version is ROLL-2 (rejected). Not now. |
| 2 | CTD-switch duration-extension tail trade in ZB/UB vs TN when the 30-year nears 6% | Timely, but event-driven with few episodes and needs a CTD model. Possible card if a CTD/basis dataset is built. |
| 3 | Auction-confounded deferred-CTD reversion: after a roll-window auction of the deferred CTD, buy the deferred contract / spread for 5-8 days | Neighbour of AUC-1/AUC-2 (auction concession, rejected / futility). Low priority. |
| 4 | FND-4 Bloomberg index roll: continuation 14:30-14:59:30 ET into the 15:00 settlement, fade after 15:01 for 1-3 days | Only 2026-05 onward exists (about 2-3 events so far): forward-only ledger at most. Cheap to register; low power. |
| 5 | Intraday passive execution in the spread book | Execution research, not alpha. |

## Lessons for the textbook
- The roll is the textbook case of a predictable flow that is pre-positioned against: announced
  flows rarely pay after costs (ROLL-2 confirms in our data).
- Market-structure changes (tick halvings, index clock moves, clearing mandates) break backtests:
  every study must state which regime its windows cover.
