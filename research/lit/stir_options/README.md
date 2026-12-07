# STIR options: contract facts for a settlement chain (2026-12-07)

Grok 4.7 read CME rule chapters, special executive reports, the fee workbook, the NFA FAQ and two
CME 10-K filings on 2026-12-07 (`grok/cards.md`, every URL in `grok/sources.md`). Purpose: the facts
a Eurodollar and SOFR option settlement chain needs before any STIR variance-risk-premium study
(working name VRP-2; dropped 2026-12-07 because the desk cannot trade options on futures, SOFR options included; the facts stay useful for option-implied inputs to futures signals). Claude's reading follows; where the cards and this note differ, the cards and
their sources win.

## What a chain build must get right

1. **Units.** One basis point is 0.01 index points: USD 25 per contract for Three-Month Eurodollar
   and Three-Month SOFR options, USD 41.67 for One-Month SOFR. Prices are in index points (100
   minus rate), so a normal (Bachelier) implied volatility in basis points is the natural quote;
   CME itself steps volatility quotes by 0.05 percent.
2. **Expiry clocks differ.** A quarterly Eurodollar option expired with its futures (11:00 London,
   second London business day before the third Wednesday). Every SOFR option, quarterly included,
   expires on the Friday before the third Wednesday, and delivers the futures whose reference
   quarter **starts** in the option month, which still has a quarter to run. Serial and mid-curve
   options of both families expire on that Friday too. A chain must not assume option expiry equals
   futures expiry for SOFR.
3. **Mid-curves.** The 1-5 year mid-curves map to the futures 12/24/36/48/60 months beyond the
   option month. The guide prints codes E0, E2..E5 for Eurodollar mid-curves while our files carry
   GE0, GE2..GE5; the chain must map them by definition (underlying instrument), not by code.
4. **Exercise.** American, contrary instructions until 17:30 CT. A short-option simulator must
   allow early assignment of deep in-the-money options or justify ignoring it.
5. **The 2023 seam.** For trade date 2023-04-17 CME converted Eurodollar futures and options
   from September 2023 onward, plus the mid-curves, into SOFR positions 1:1. Futures shift by
   0.26161 (0.2616 in price, the rest cash). Option strikes move to the nearest standard SR3 strike
   (the worked example: ED 98.50 call to SR3 98.75 call) with a premium differential set by CME.
   May and June 2023 Eurodollar contracts kept trading to their own expiry. No study may splice a
   price or a position across 2023-04-14/17; a backtest closes Eurodollar trades by 2023-04-14 (or
   holds only May/June 2023 to expiry) and opens SOFR trades fresh.
6. **Settlements are not trades.** Out-of-the-money settlements are fit to a named list of
   eligible orders and a volatility skew; in-the-money strikes are put-call parity values; a
   strike with no open interest and no volume is not market-based. The settlement grid is 0.0025
   for every SOFR option. Treat a settlement as a mark, never as a fill.
7. **Tick grid changes.** Three-Month SOFR options at launch (2020-01-06) copied the Eurodollar
   grid: 0.0025 when premium <= 0.05, else 0.005 on most front expiries. From 2025-09-22 the four
   nearest quarterlies, serials and monthlies trade at 0.0025 at any premium; deferred quarterlies
   and all mid-curves stay at 0.005 with a 0.0025 cabinet. A cost model must carry the tick by
   date, expiry group and premium.

## What this means for a cost ID (draft, not adopted)

- Exchange fee for a non-member on the 2026-11-23 schedule: USD 0.89 Globex option fill plus
  USD 0.01 NFA = USD 0.90 per contract per side; exercise or assignment USD 0.69 plus the futures
  from exercise at USD 0.75. Earlier years' fees were not read; a study uses the 2026 schedule for
  every year and says so.
- No measured at-the-money bid-ask in ticks was found anywhere. A STIR option cost ID must
  therefore be an assumption (for example two ticks of the prevailing grid per crossing) stressed
  at three, exactly like `opt-v1` / `opt-v1.5` for Treasury options. It needs owner sign-off or a
  desk quote before any verdict uses it.

## Liquidity

SOFR option average daily volume (CME 10-K): about 36k contracts (2021), 440k (2022), 1.73m (2023),
1.58m (2024); Eurodollar options about 1.06m (2021) and 833k (2022). Options open interest about
36m contracts in late October 2026. Most volume prints on the floor. Liquidity is not the binding
constraint for a USD 3k DV01 sleeve; the bid-ask is unknown.

## Open points (from the cards, section 8)

GE0-GE5 vs E0-E5 code history; start date of the Eurodollar 0.05 premium tick; the parity formula
CME uses; the strike table adopted 2026-10-19; whether short-dated SOFR mid-curves (TS2-TS4) still
list; fees and NFA rates before 2026; annual volume 2010-2020; any measured bid-ask.
