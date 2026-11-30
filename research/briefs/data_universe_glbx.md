ROLE: data researcher. The same brief goes to Codex, Grok and Gemini; Claude decides. Read-only: do
not edit files or run commands that change anything. Use web search and fetch. Answer in English, in
one pass, at most about 1,500 words. (Grok: you have a 300-second answer deadline; keep searches short.)

FACTS (probed by Claude with free metadata calls, 2026-11-30):
- Under the user's Databento Standard plan only `GLBX.MDP3` (CME Globex: CME, CBOT, NYMEX, COMEX)
  quotes $0. All 30 other Databento datasets (OPRA, Eurex, ICE, Nasdaq, NYSE, Cboe futures...) cost money.
- Free windows on GLBX: L0 (ohlcv-1s/1m/1h/1d, definition, statistics, status) since 2010-06-06;
  L1 (trades, tbbo, mbp-1, bbo, cbbo, cmbp-1) last 12 months; mbo and mbp-10 last month.
- Already planned and downloading (see attached `docs/DATA_PLAN_STANDARD.md`): Treasury futures 8 roots,
  SR3 SR1 ZQ GE, Treasury and SOFR options (OZN OZB OZF OZT OUB OTN; SR3 S0 S2 S3 OZQ), Eris and
  Treasury-Eris spreads, yield futures, UMBS, 13-week bills, ICS spreads, 15 cross-asset futures
  (ES NQ RTY YM CL NG GC SI HG 6E 6J 6B 6A 6C BTC) at 1-minute, all-CME daily bars.
- The user's goal: download as much FREE data as useful, for many kinds of alpha research (rates
  first, but cross-asset features and other markets as well). Disk: about 650 GB free.

TASKS (answer each, numbered):
1. What else on CME Globex is worth pulling at $0? Search CME and Databento product lists. Cover at
   least: weekly and short-dated Treasury options roots (and how Databento names them), Eurodollar and
   Fed Funds options, SOFR mid-curve and weekly options, ES/NQ/CL/GC/6E options (for implied-vol and
   skew conditioners), micro futures (MES MNQ M2K MYM MCL MGC M6E 10-year micro yield), BTC/ETH futures
   and options, VIX-like CME products (if any), other rates (Ultra 10 options, SOFR swaps futures,
   BrokerTec is NOT on Databento - confirm), ags/livestock/softs (CBOT, for broad cross-asset
   momentum/carry research), FX majors and EM FX futures, equity index sector futures, TAS / BTIC /
   TACO contracts, block and EFP data (in statistics?), and anything in GLBX `status` or `statistics`
   that rates traders use. For each: Databento parent symbol, what research it enables, rough size if
   you can estimate, and whether we should pull L0 history, the 12-month L1, or both.
2. Data quality: Databento `metadata.get_dataset_condition` (degraded days), known GLBX gaps (MDP 2
   before 2015-11-20, missing settlements, implied trades), and how to record them.
3. Folder and data-model design for `data/` (local, never committed): raw vendor files (DBN), a
   normalised Parquet layer, derived research panels, manifests, symbology/roll tables, a data catalog
   that notebooks query (DuckDB?). Propose the layout, partitioning (by schema/root/date), file sizes,
   naming, versioning, and how code in `src/ustalpha/data/` should expose it. Keep it simple enough for
   one person and AI workers to use without breaking causality.
4. Your top 15 additional free downloads ranked by research value per GB.
Cite CME or Databento pages with URLs. State uncertainty; Claude will verify every symbol with a $0 quote.
