# Round 56 (auto research round, 2026-12-10): no card

Claude, 2026-12-10. Fleet: Grok, Antigravity and Codex out of quota (retries scheduled 12-12, 12-13, 12-14);
Gemini Deep Research paused by the owner. Three Claude scouts looked at the data on disk that the record
seemed to use least:

| scout | lens | verdict | best candidate and prior |
|---|---|---|---|
| `SCOUT_SWAPS.md` | swap and invoice spreads (`data/swaps/v1`) | no card | swap spread vs auction supply, about 3-5%: synthetic levels, LIBOR-only development, cost-bound, duplicates CLOCKWF-1 auction cells |
| `SCOUT_SECLEND.md` | SOMA securities lending, OFR repo, STRIPS, SOMA holdings | no card | LDISTRIP-1 (STRIPS surge into UB vs ZN), about 4%: 6 validation events with \|z\| >= 1, turns into a static flattener in recent |
| `SCOUT_FEATURES.md` | CFTC TFF, foreign 10-year yields, Fed speeches, EPU | no card | TFF extremes x FOMC, 2% or less: about 3 events a year, MDE above the whole FOMC-1 drift |

None of these data sets was actually unused: together they had fed more than 30 earlier cards, every one
rejected or folded into the STATEWF-1 / CLOCKWF-2 machines. No batch was pre-registered and no trial was
run, so `research/trials.csv` is unchanged.

## Reading

This confirms `research/STRATEGY_2026-12-10.md` section 4: on data already held, every lens is tested or
cannot be tested cleanly. The book stays CLOCKWF-1 (honest Sharpe about 0.9-1.2 after the batch 55
calendar repair). What would reopen work, named by the scouts (nothing bought or downloaded):

1. Per-release economist consensus (event sleeves on surprises): the owner's Bloomberg export.
2. CME order-book history 2018+ (paid; needs a quote and the owner's approval).
3. Clean swap levels (Eris PAI analytics, dealer OIS history) or a basis panel extended back to 2010
   from FedInvest cash prices (the latter is on-disk work, but SOFR-era invoice spreads still lack
   development years).
4. CUSIP-level repo specials (DTCC GCF by CUSIP or vendor data).
