# Data plan under Databento Standard only (decided 2026-11-29)

The user's Standard subscription sets the data budget. Every batch must quote `get_cost == $0`
immediately before submission. The November plan records the $199/month price and a personal-use
licence for up to two devices. [Dated pricing and coverage probes](../research/data_quotes/STANDARD_FREE.md)
[Original design proposals](../research/design/data_plan_standard/)

## What Standard gives at $0 (CME Globex `GLBX.MDP3` only)
| level | schemas | free window |
|---|---|---|
| L0 | ohlcv-1s/1m/1h/1d, definition, statistics, status | all history, from 2010-06-07 |
| L1 | trades, tbbo, mbp-1, bbo-1s/1m, cbbo, cmbp-1 | rolling last 12 months (now from 2025-11-28) |
| L2/L3 | mbp-10, mbo | rolling last month (now from 2026-10-28) |

Covered products include Treasury futures, SOFR/FF futures, Treasury and SOFR options (incl.
mid-curves), Eris SOFR swap futures and Treasury-Eris spreads (YIT YIW YIB YIY, ETU EWV EBN EYT),
yield futures (2YY 5YY 10Y 30Y), UMBS TBA futures (45U..60U), 13-week bill futures (TBF3),
inter-commodity curve spreads (TUT FYT NOB NON BOB), Eurodollars (GE, pre-SOFR path) and all CME
equity, energy, metals, FX and crypto futures. Not covered: any other venue (cash Treasuries,
Eurex, ICE, OPRA, equities), OTC swaps, repo, L1 before 2025-11-28, depth before 2026-10-28.

## Decisions (where the three plans differed)
| question | Codex | Grok | Gemini | decision |
|---|---|---|---|---|
| trades vs tbbo | trades, tbbo where needed | both | tbbo only (superset) | **tbbo + trades** for UST (11.7 GB): trades is the clean tape for counts, tbbo adds the pre-trade quote |
| depth source | front mbo | front mbo | front mbo | **front + second contract mbo** (~37 GB/month), pulled weekly so a failed job never loses data |
| option IV | settlement-mark IV | stat types 14/15 are blank on GLBX; compute | compute from settlements | **compute** Black-76 / American IV from final settlements per strike; drop theoretical settles |
| Eris / swap-spread proxy | yes | "no listed invoice spread" | yes | **pull**: Claude's probe found all Eris and ETSS roots free on GLBX since 2018 (thin: 200-1,400 daily bars each) |
| cross-asset trades (24.5 GB) | not ranked | skip | 6 core roots | **later**: minute bars are enough for conditioners; add ES and CL tape only if an idea needs it |
| pre-SR3 policy path | - | add GE (Eurodollar) | - | **add GE** statistics + ohlcv-1m |
| full mbp-1 / mbp-10 / option bbo | skip | skip | skip | **skip** (263 GB to 1.7 TB; mbo rebuilds the book; settlements cover vol history) |

## Download waves (billable GB, uncompressed; delivered zstd files are several times smaller)
| wave | what | window | GB | urgency |
|---|---|---|---|---|
| D | UST front and second contract `mbo` | 2026-10-28 → now | ~37 | **first**: the window loses a day every day |
| B | UST 8 parents `trades` + `tbbo` + `bbo-1s`; STIR parents `trades`; Treasury and SOFR options `trades` | 2025-11-28 → now | ~23 | second: same, 12-month window |
| A | UST 8 parents `ohlcv-1m` + `ohlcv-1s` + `statistics` + `definition` + `status`; STIR (SR3 SR1 ZQ GE) `ohlcv-1m` + `statistics` + `definition` + `status`; Eris, ETSS, yield, UMBS, bill and ICS roots (L0); 15 cross-asset roots `ohlcv-1m`; all CME `ohlcv-1d` | 2010-06-07 → now | ~42 | permanent backbone |
| C | Treasury options (OZN OZB OZF OZT OUB OTN, plus weekly roots once resolved) and SOFR/FF options (SR3 S0 S2 S3 OZQ): `ohlcv-1m`, `ohlcv-1d`, `statistics`, `definition` | 2010 → now, by year | ~127 raw, <5 GB after filtering | stream and reduce: keep outright calls/puts, final settlements, OI |
| total for A–D | | | **~230 GB billable**, about 60-80 GB on disk before reduction | 715 GB free at planning time |
| E | everything else the three workers found and Claude verified at $0 (`configs/databento_wave_e.toml`, probe `research/data_quotes/root_probe_20261130.csv`): 108 weekly Treasury option roots, 27 more STIR option roots incl. Eurodollar (GE, GE0, GE2-GE5) and SOFR mid-curves, Eris/MAC/ESTR/TIIE/micro-Treasury/TAS futures, 72 broad futures (grains, livestock, FX majors and EM, sectors, energy, metals, micros, crypto, VOLQ, BTIC/TACO), statistics for the 15 cross-asset roots, status events, main cross-asset option chains (ES NQ LO OG EUU JPU 6E 6J BTC), 12-month trades for ES NQ CL GC 6E 6J | L1 12 m first, then L0 2010+ | ~800 billable (option statistics dominate) | L1 part urgent |

Checked and left out: cross-asset weekly option chains (about 1 TB of statistics and definitions),
micro-future and remaining cross-asset tapes, every non-CME dataset (all 30 quote > $0 on
2026-11-30). [Local data layout](DATA_LAYOUT.md)

The plan calls for new `mbo` days each week, L0 and L1 appends by trade date or month, and daily
`statistics` updates. Open interest and cleared volume print the following UTC day. The data
layout records the raw depth retention decision. [Local data layout](DATA_LAYOUT.md)

The downloader implements the $0 guard, manifests and resume. To preview pending depth shards, run
`uv run --locked python scripts/databento_download.py --wave D --dry-run`. See the
[script index](SCRIPTS.md#data-and-calendars) for build commands.

## What we will have
| by | L0 history | L1 (flow, quotes) | depth (mbo) |
|---|---|---|---|
| after the first pull | 16.5 years (SOFR from 2018) | 12 months, full Globex, 8 roots | 1 month |
| 2027-06-30 (monthly job running) | 17 years | ~19 months | ~8 months |

Plus what we already hold: 1-second OHLCV/BBO for 6 roots, 2025-08-01..2026-11-20, 07:00-16:59 ET.
Clean out-of-sample starts after 2026-11-20.

## What this unlocks (details per idea id in the three plans)
- **Book A (5-60 min)**: every event study on 1-minute and 1-second bars since 2010 (auctions,
  08:30 data, FOMC, month-end, 15:00 settle); signed flow, costs and depth on the last 12 months
  (growing); STIR repricing at FOMC on dated SR3/ZQ.
- **Books C-E**: policy path since 2010 (ZQ, GE, then SR3), quarter-end and funding ideas with NY Fed
  data, meeting-date jumps, curve carry from futures calendars, daily implied-vol and skew surfaces
  since 2010, CFTC positioning; Eris futures as a thin listed swap-spread proxy.
- **Book F**: liquidity, depth, calendar and regime gates.
- **Still blocked at $0**: true cash-futures basis and CTD net basis, cash RV (on/off-the-run, STRIPS,
  TIPS, bills), repo, OTC swap spreads and swaptions, foreign bond futures, intraday option quotes
  before the 12-month window, and order flow before 2025-11-28.

## Open items
- Ask Databento support (user): may downloaded data be kept after cancelling Standard?
- Resolve weekly Treasury option roots and the exact listing dates of Z3N, TWE, SR1 from `definition`.
