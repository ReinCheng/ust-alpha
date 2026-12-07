# Public reference series for 10-year Treasury futures implied volatility

Question (2026-12-07, for VRP-1 and the IV panel `research/data_reports/zn_option_iv.md`): is there a
free, documented daily series we can line up against our Black-76 at-the-money settlement IV?
Search by Grok (`grok/cards.md`, sources with URLs in `grok/sources.md`); no account, terms click or
licensed download. Claude's reading:

- **Only free daily file: FRED `VXTYN` (Cboe/CBOT TYVIX).** 30-day VIX-style strip of `OZN` options,
  percentage price volatility, 365-day year, live 2013-05-23 to 2020-05-15 (FRED rows before 2013-05-23
  are not labelled back-test or live). It is not the same object as ours: a strip sits above the
  at-the-money level because of the smile, and the close time is not documented. Grok's spot check on
  six dates finds FRED 0.2 to 4.0 vol points higher (the large gap is 2020-03-18). Use: a check of
  daily changes and of stress dates, not a level validation.
- **Closest object: CME CVOL `TYAM`** (30-day ATM on `OZN` settlements), but history is licensed
  (DataMine); not found free. `TYVL` (strip) and `TYVY` (yield vol, bp) likewise.
- **MOVE** is a yield-vol basket of OTC options; no free official file found; underlying (Treasury vs
  swap) inconsistent across ICE pages.
- **Academic:** López's TBVIX (thesis, to 2012-02, no file); Choi, Mueller and Vedolin (2017) and
  Bakshi, Crosby, Gao and Hansen (2023) use CME option panels and do not post a daily series.

Consequence: our settlement IV panel cannot be validated against a public series of the same
definition. A daily-change correlation with FRED `VXTYN` over 2013-05..2020-05 is the one available
cross-check; it needs the owner's approval to download the FRED CSV (public, free). VRP-1 does not
depend on it: its P&L uses settlement prices, not the IV level.
