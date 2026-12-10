# SCOUT_SWAPS: swap spreads and futures invoice spreads (round 56, 2026-12-10)

Claude scout subagent; saved by Claude from the agent's final message. No strategy returns were computed;
the only statistics are coverage counts, spread level and change dispersion, and weekly AR1 of the level.
Costs use public ticks only.

**Verdict: no card.** No real swap or invoice levels exist on disk (they are synthetic, bootstrapped from
strips); development history is LIBOR-only and the 2023 splice jumps; there is no CTD history before 2018;
gross per trade is at or below one round trip (SWSP-1 measured 0.03x); the clock versions duplicate
CLOCKWF-1, whose 2025-26 read is spent. Swap spreads stay features only (as in STATEWF-1).

## 1. What is in `data/swaps/v1`

Not market quotes (not H.15, not dealer OIS or LIBOR). Par rates are bootstrapped from CME quarterly strips
(`src/ustalpha/data/swaps.py`, `research/data_reports/swap_curve.md`):

- GE (3m LIBOR): semiannual 30/360, single curve, 2010-06-08 to 2023-04-14.
- SR3 (SOFR): annual ACT/360, 2018-06-13 onward.
- `primary_benchmark` splices them on 2023-04-17; on the last overlap day the 5y GE rate was 29.7 bp above
  SR3, so the splice carries a level jump.
- Each contract needs at least 100 open interest; convexity is a sensitivity column only.

| table | rows | contents |
|---|---|---|
| `par_swap` | 31,654 | date, benchmark, mark (15:00 ET / settlement), tenor 2/3/5/7/10y, `rate_bp`, `convexity_bias_bp`, annuity, min OI, `strip_symbols`, `available_at` |
| `swap_spread` | 60,924 | the same plus `treasury_source`: `gsw` (Fed curve, about 10-weekday lag before 2021), `cme_yield_future` (2021-08 on) or `cme_delivery_proxy` (synthetic 6% bond, fixed basket term, not the real CTD) |
| `eris_comparison` | 5,849 | Eris packages 2020-10..2026; all level fields empty (no Eris analytics) |
| `inventory_contracts`, `inventory_daily` | 12,699 / 5.85M | contract catalogue with daily bars, OI and settlements |

Coverage (primary benchmark, settlement mark, sessions):

| leg | dev | val | recent | sealed |
|---|---|---|---|---|
| 2y and 5y vs delivery proxy | 2,082 (all LIBOR) | 974 | 501 | 480 |
| 7y | 2,082 | 747 (ends 2022-12) | 0 | 0 |
| 10y | 6 | 0 | 0 | 0 |
| SOFR 2y only | 95 | 1,002 | 503 | - |
| SOFR 5y only (from 2021-11) | 0 | 281 | 503 | - |

About 6% of business days are missing; the 7y series has a 140-day gap in 2020. Usable only as a feature: a
tradable spread must be rebuilt from contract prices (ZT or ZF against a DV01-weighted strip of 8 or 20
GE/SR3 contracts), which is what SWSP-1 did. A true invoice spread needs the real CTD forward yield; the
basis panel starts 2018-01-02.

| series | daily change sd | weekly change sd | weekly AR1 of level |
|---|---|---|---|
| GSW-based 2y/5y | 1.6-1.7 bp | 2.6-3.0 bp | 0.985-0.99 |
| delivery-proxy 2y/5y | 2.0-2.4 bp | 4.3-5.0 bp | 0.97-0.99 |

## 2. Swap work on record

- SWSP-1 (L0 batch 15, Codex): 5y swap-spread z-reversion, ZF against a 20-contract GE strip; gross
  +0.019 bp per trade over 37 trades (0.03x the round trip), 1 of 3 sub-periods positive.
- STATEWF-1 (b48) used the 2-5y swap-spread 20-session change as one of its states; it never held in
  2019-2024.
- Queue proposal 2026-12-05c shelved "ZT against the SOFR strip around quarter-ends" (no futures
  evidence, strip cost, SOFR from 2018 only).

## 3. Candidates

Public-tick round trip: ZT about 0.2 bp, ZF about 0.17 bp, a DV01-weighted SR3/GE strip about 0.5 bp;
about 0.7 bp in all, so a 3x gate needs about 2 bp gross per trade.

- **(a) Weekly or monthly mean reversion via the invoice spread: no card.** With weekly AR1 0.97-0.99 the
  expected pull from a 1.5-sigma deviation over 3 weeks is about 0.5-0.7 bp (back-of-envelope), about 1x
  the round trip; SWSP-1 measured 0.03x; development is LIBOR-only (term bank credit, a different
  instrument).
- **(b) Quarter-end and year-end (G-SIB) clock: no card.** SOFR quarter-ends 3 / 16 / 8 (dev / val /
  recent); validation MDE about 3 bp against a plausible effect of 1 bp or less; quarter- and year-end are
  already CLOCKWF-1 clocks on ZT and the SR3 pack, so it is close to a linear combination of held cells.
- **(c) Swap spread against auction supply: no card (best of the three).** Auction counts 2y 96 / 46 / 24,
  5y 105 / 45 / 24 (7 / 46 / 24 on SOFR only). Strip hedging removes level noise, but the futures CTD is an
  older note, AUC-1 found the 2y/3y ZT auction cells negative, validation MDE about 1.9 bp vs a plausible
  0.5-1 bp gross against 0.7 bp round trip, and the auction clock is already in CLOCKWF-1. Prior about
  3-5%.

## What would reopen this lens

1. Eris PAI analytics (clean SOFR swap levels from 2020-10).
2. The CTD/basis panel extended back to 2010 from FedInvest, giving real invoice spreads with a
   development window.
3. Dealer-quoted OIS swap history (H.15 or a vendor feed).

Even then a SOFR-only invoice study has no development years before 2019 and would need a forward window.
