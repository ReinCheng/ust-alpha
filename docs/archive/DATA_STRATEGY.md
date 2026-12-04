# Data strategy (decided 2026-11-27)

> On 2026-11-29, the user limited downloads to data included with Databento Standard at $0 beyond
> the subscription. [Databento Standard download plan](../DATA_PLAN_STANDARD.md)

Inputs: the user's proposal (1-minute is enough; broad multi-asset; maybe Yahoo), Claude's measurements (`notebooks/00_data_audit.ipynb`), and independent reviews by Codex (GPT-6.2-Sol xhigh), Grok 4.7 high and Gemini 4 Neon High (`research/design/data_design_*.md`). Vendor facts below were re-checked by Claude (sources at the end).

## Decisions

1. **1-minute is the research clock** for all features and screening labels. The three reviewers agree with the user here.
2. **The Treasury futures we trade get two extras, and only these two:**
   - 1-minute **signed volume** (buy/sell aggressor volume, VWAP, trade count), built by aggregating the `trades` tape in the download job and then discarding the tape. This fixes the ~9–16% aggressor coverage of the existing `bbo-1s` data. Order flow is the main 5–30m mechanism in the literature.
   - **Quotes for cost and latency**: 1-minute BBO for history, plus the existing 1-second BBO (2025-08 → 2026-11) to build a spread/latency table by contract × minute of day, with separate rows for 08:30, 10:00, 13:00 and 14:00 event minutes.
3. **History depth comes before breadth**: 2018 → today, full Globex session (not just 07:00–17:00 ET). 16 months cannot validate event strategies (only ~16 CPIs, ~16 auctions per tenor), and Europe trades before 07:00 ET.
4. **Breadth is staged.** The catalog is built to hold 60+ series, but research starts with Treasury flow, events and a small set of cross-asset conditioners (ES, oil, USDJPY, SOFR strip, VIX). Each added series raises the effective number of trials, and the earlier 101-alpha pod failed for exactly this reason.
5. **Yahoo has a defined role and no more:** daily cross-asset features (decades of history), hourly (2 years) for quick prototypes, and an optional daily forward-archive of 1m/5m bars. It is never the source of intraday history or labels: intraday history is capped at 30–60 days, FX/index series have no volume, and futures carry no roll or bid/ask information.
6. **Treasury ETFs are a separate flow channel, not duplicate duration.** Keep TLT/IEF/IEI/SHY/GOVZ for 16:00 close flows, shares outstanding (creations and redemptions), and leveraged-ETF rebalancing (TMF/TBT). Credit and sector ETFs (HYG, LQD, TIP, XLF, KRE) are genuine new information. Labels always use futures.

## Plan chosen (2026-11-29): Databento Standard, personal research

The user subscribes to Databento **Standard ($199/month, CME dataset)** for personal research.
Terms as shown on https://databento.com/pricing on 2026-11-29 (re-check before relying on them):
16+ years of L0 history (OHLCV-1s/1m/1h/1d, definitions, statistics, status), the last 12 months of
L1 (trades, BBO, TBBO, MBP-1), the last month of L2/L3, live data, pay-as-you-go beyond that.
Licence: **personal use, up to 2 devices; no commercial use or redistribution.** This repo stays
personal research; nothing here goes into firm systems. Open question for Databento support: may
data downloaded during the subscription be kept and used after cancelling?

| need | in the plan | action |
|---|---|---|
| 8 UST futures, 1m bars 2018 -> today, full session | yes (L0) | first download |
| definitions, statistics (settle, OI) 2018 -> | yes (L0) | first download |
| SR1, SR3, ZQ 1m 2018 -> | yes (L0) | first download (books C/D/E) |
| cross-asset 1m (ES, NQ, CL, GC, 6E, 6J, ...) | yes (L0) | first download, small set |
| UST futures trades + BBO, last 12 months | yes (L1) | first download; trades -> 1m signed volume |
| ZN trades before the last 12 months | no, pay as you go | historical scenario in [databento_quote.py](../../scripts/databento_quote.py) |
| MBP-10 depth beyond 1 month | no | later, only if a hypothesis needs it |
| cash Treasuries, CTD/DV01, consensus, Bund history | not on Databento | other sources listed [below](#source-per-data-family) |

## Source per data family

| Family | Source | Status |
|---|---|---|
| UST futures 1m bars + BBO + stats + definitions, 2018→ | Databento `GLBX.MDP3` (`ohlcv-1m`, `bbo-1m`, `statistics`, `definition`) | quote → user approves spend |
| UST signed volume 1m | Databento `trades`, aggregated then discarded (ZN first, then the other 7) | quote |
| SOFR strip, ES/NQ/RTY, CL/NG/GC/HG, 6E/6J/6B, ZQ | Databento `GLBX.MDP3` `ohlcv-1m` | quote |
| VIX futures | Databento `XCBF.PITCH` | later |
| Bund/Bobl/Schatz/Gilt history | Databento Eurex data starts only on 2025-03-10 → one-off FirstRate Data file for 2018–2025 | later, only if a hypothesis needs it |
| US ETFs 1m (credit, sector, Treasury ETFs) | Massive (Polygon) Starter $29/mo = 5y of minute aggregates; Developer $79/mo = 10y + trades | later |
| FX spot 1m | Dukascopy (free) | later |
| Daily macro, curve, liquidity | FRED/ALFRED (point-in-time vintages), Treasury par curve | free, next |
| Auctions | Treasury Fiscal Data API | free, next |
| Economic calendar (actual, consensus, timestamps), CTD / conversion factor / futures DV01 | Bloomberg (ECO, futures fields), exported within the user's license; never committed | needs user's Bloomberg access |
| Daily cross-asset prototype features | Yahoo (`ustalpha.data.yahoo`) | done |

## First research step (consensus)

Pre-registered event baselines on data we can get cheaply, with costs on:
(1) the auction inverted-V around 13:00 ET, (2) drift in the hour before 08:30 on CPI/NFP days, (3) month-end 15:00 vs 16:00 ET. Notebook 00 already shows the volume side of (3) in our data: 14–25% of the day's volume trades in 15:55–16:05 on month-ends.
If these baselines are flat after costs, adding more assets will not rescue them.

## Sources (checked 2026-11-27)
- Databento GLBX.MDP3 coverage since 2010, usage-based from $0.50/GB: https://databento.com/datasets/GLBX.MDP3/futures/GC
- Databento Eurex (XEUR.EOBI) history from 2025-03-10: https://databento.com/blog/eurex-now-available
- Massive (ex-Polygon) plans: https://massive.com/pricing
- Yahoo limits: measured in `notebooks/00_data_audit.ipynb`
- CME 3Y reintroduced 2020, TWE launched 2022 (via Codex, page-verified): https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html
