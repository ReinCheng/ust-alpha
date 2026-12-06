# EQS-1H L0 · data note

Description only. The raw files live in `data/eqs1h/` of the main checkout (local, never
committed); `eqs1h_l0.py fetch` re-creates them and writes `data/eqs1h/manifest.json` (URL, UTC
download time, SHA-256 of every file). Downloaded on **2026-12-06 09:44 UTC**.

| file | source | what is used | SHA-256 (first 16) |
|---|---|---|---|
| `gspc_yahoo.csv` | Yahoo Finance `^GSPC` through `yfinance` 1.8 (`Ticker("^GSPC").history(start="1989-11-01", end="2009-05-01", interval="1d", auto_adjust=False)`); page https://finance.yahoo.com/quote/%5EGSPC/history | daily close of the S&P 500 price index, 4,914 sessions 1989-11-01 .. 2009-04-30 (yearly counts 248-254, 2001 lower for the September closure) | 9ba112bb84f95897 |
| `dff.csv` | FRED `DFF`, https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF | daily effective federal funds rate (gate G1); equals `data/macro/effr.csv` (FRED `EFFR`) on all 2,131 common business days 2000-07 .. 2008-12 | a351b6cb911d8c13 |
| `dfedtar.csv` | FRED `DFEDTAR`, https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTAR | target rate 1982-09 .. 2008-12-15; days it rises = hikes (gate G2); its 1990-2008 hike dates equal the Fed table's (asserted) | 323b6d9fb014cdd8 |
| `openmarket.htm`, `openmarket_archive.htm` | https://www.federalreserve.gov/monetarypolicy/openmarket.htm and `.../openmarket_archive.htm` | target changes 1990-2008 (78 rows; 1993 had none) | 1d7184b34d6dbee8, 4a1017954f920458 |
| `fomchistorical1989.htm` .. `fomchistorical2009.htm` | https://www.federalreserve.gov/monetarypolicy/fomchistorical1990.htm (one page a year) | meeting and conference-call headings, statement links (FOMC-day exclusion; 193 event days 1989-2009, listed in `results.json`) | in the manifest |

Held files read (read only, main checkout):

| file | SHA-256 (first 16) | use |
|---|---|---|
| `data/curves/feds200628.csv` (Gürkaynak, Sack and Wright; https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv) | 87e048ddcd263355 | Svensson parameters; rows 1989-10-02 .. 2009-03-31 parsed, parsing stops at the first later row |
| `data/macro/core_cpi.csv` (FRED `CPILFESL`, latest vintage) | c0f3e31295b508cb | gate G2 |
| `data/macro/effr.csv` (FRED `EFFR`) | f113690ca7b8e30c | check of DFF only |

Terms: Yahoo data are for personal research and are not redistributed; only monthly returns in
percent (derived) appear in `results.json`. FRED and Federal Reserve data are public.
