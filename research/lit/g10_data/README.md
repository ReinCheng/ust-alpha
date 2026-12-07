# G10 government bond futures: data map (2026-12-07)

Question: if the book widens beyond US Treasury futures (BOOK_2026-12-07.md; DR#33 says Sharpe 2-3
needs breadth beyond US calendar events), what intraday and daily data exist for Eurex, ICE gilt,
JGB, ASX, Montreal CGB and European short-rate futures, and what do they cost?

- `grok/cards.md`: one card per contract family (vendors, history start, grain, list prices,
  contract facts, event calendars) and a closing table; `grok/sources.md`: every URL opened.
- Main facts (Grok, read 2026-12-07, list prices only, nothing bought):
  - Databento Eurex (`XEUR.EOBI`) history starts in 2025 only (from USD 5/GB): too short for a
    study with development, validation and holdout windows.
  - Databento ICE Futures Europe Financials (`IFLL.IMPACT`: gilts, Euribor, SONIA) starts
    2018-12-23 (from USD 10/GB): about eight years, enough for one development/validation/holdout
    split at a monthly-event frequency only if the events are frequent.
  - Long Eurex histories: Portara/CQG sells per-symbol trade files (USD 695 from 2014, 895 from
    2000, 1,095 full history; minute resolution before 2014); symbol starts not confirmed.
  - JGB: daily only (J-Quants Premium, JPY 16,500 a month); ASX and CGB: no priced intraday source
    found.
  - Dollar totals for a 2010-2026 study need the Databento portal (account) or vendor quotes: an
    owner action.
- Open: dollar totals, symbol inclusion (OAT, BTP, Ultra Long Gilt, FEU3, FST3), yield DV01 per
  contract, free long settlement histories.
