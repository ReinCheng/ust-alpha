# Where bigger edges could come from (2026-12-09)

Claude, after the owner asked for "bigger edge ideas" (EXEC-2 showed the cost-bound intraday near
misses cannot reach the target: their edge is a few hundredths of a bp a trade, and the desk's cost
rises with size).

## 1. A census of every rule screened so far

`research/signals/L0/trials.jsonl` holds 66,326 records on 2,860 candidate rules (batches 1-39). Rules
with a development gross of at least 0.5 bp a trade (20 or more trades) **and** a positive validation
gross: **23 of 2,860**. They come from four families, all already known:

| Family | Rules | Development gross, bp a trade (n) | Validation (n) | Where it stands |
|---|---:|---|---|---|
| Month-end index duration (IDXDUR-1, the EOM-1 family) | 6 | +1.95 to +3.02 (49-103) | +1.99 to +3.83 (24-48) | EOM-1 is the book's one admitted sleeve |
| On-the-run premium before the auction, cash (OTRPRE-1) | 4 | +0.51 to +0.61 (46-54) | +0.45 to +0.63 (24-40); recent +0.34 to +0.56 | paper ledger, waiting for FedInvest December data |
| FOMC pre-meeting drift in SR3 (FOMCSTIR-1) | 2 | +0.88, +1.70 (36-69) | +1.11, +2.39 (11-31) | below the STIR tick cost in development (net t 0.3) |
| Small or one-off rules (SLOPEMOM-1, OILCRV-1, QTRBILL-1, SBREG-1, XRUN8-1, SLOPEPOOL-1, AUCRES-1, PAT-2, TAXDAY-1, MINUTES-1) | 11 | +0.52 to +13.9 (20-352) | +0.10 to +5.0 (11-213) | rejected on power, on the recent window, or on the full gate |

Exploratory: this reads results already recorded; no rule is chosen from it.

## 2. What this says

- Large edges a trade exist only where somebody must trade on a known date (month-end index
  extension, the auction cycle, the FOMC clock). Those families are already in the book or on paper.
- Thirty-nine batches of public, futures-only ideas (price, positioning, macro series, cross-asset,
  options as inputs, funding, calendar, practitioner rules, filings, Treasury cash flows) have produced
  no new large edge. More cards from the same data have a hit rate near zero.
- Bigger edges need **information the market prices slowly and we do not hold yet**. Three sources,
  ranked:

| Rank | Source | What it unlocks | Why the edge a trade can be large |
|---:|---|---|---|
| 1 | Consensus forecasts for US releases (median, high, low, number of forecasters, actual, release time), 2010-2024 | a true surprise for every 08:30 and 10:00 release; surprise-based drift over hours to days; surprise against positioning; disagreement (dispersion) as a risk premium | release-day moves are 3-10 bp; every event sleeve so far used the realised move as a stand-in for the surprise, which mixes news with noise |
| 2 | Repo specials by CUSIP (overnight special rate against GC), 2018-2024 | the on-the-run premium net of financing (OTRPRE-1's open risk), the cash-futures basis, CTD squeezes | specialness is often 10-50 bp of carry; DR#43 found only large implied-repo dislocations pay at our cost |
| 3 | When-issued yields before auctions | the auction concession measured from the WI, not from the outright | the concession is 1-3 bp on the auctioned issue |

## 3. Data request (for the owner)

If the desk has a Bloomberg terminal, item 1 is an export from the economic calendar (ECO): for each
release, the fields `ECO_RELEASE_DT`, `ACTUAL_RELEASE`, `FIRST_REVISION`, `BN_SURVEY_MEDIAN`,
`BN_SURVEY_HIGH`, `BN_SURVEY_LOW`, `BN_SURVEY_NUMBER_OBSERVATIONS`, daily history 2010-01-01 to
2024-12-31 (nothing from 2025 is needed; it stays sealed). Releases, in order of importance:

| Release | Typical Bloomberg ticker |
|---|---|
| Nonfarm payrolls (change), unemployment rate, average hourly earnings | `NFP TCH Index`, `USURTOT Index`, `AHE MOM% Index` |
| CPI and core CPI (month on month) | `CPI CHNG Index`, `CPUPXCHG Index` |
| PPI final demand and core | `FDIDFDMO Index`, `FDIDSGMO Index` |
| Retail sales and control group | `RSTAMOM Index`, `RSTAXAGM Index` |
| Initial jobless claims | `INJCJC Index` |
| ISM manufacturing and services | `NAPMPMI Index`, `NAPMNMI Index` |
| GDP advance (annualised), core PCE (month on month) | `GDP CQOQ Index`, `PCE CMOM Index` |
| Durable goods, housing starts, JOLTS openings, ADP | `DGNOCHNG Index`, `NHSPSTOT Index`, `JOLTTOTL Index`, `ADP CHNG Index` |

Tickers are the usual ones and must be checked on the terminal. The export stays in
`data/private/` (vendor data; never committed or published; the site shows aggregates only).

Items 2 and 3 are worth asking about only if item 1 is not available.

## 4. While waiting

- Gemini Deep Research on documented large-edge rules (forced flows on multi-day horizons), once the
  owner approves the Gemini app for this session.
- OTRPRE-1 paper ledger when the December FedInvest prices arrive.
- The forward ledgers of `research/signals/EXEC-2/FORWARD_DESKV2.md` and BOOK-2 need their forward
  script before 2027-01-04.

## 5. Free consensus sources checked (2026-12-09, web search only, nothing downloaded)

- No free, complete per-release archive of survey medians for US releases was found.
- Closest free item: a GitHub project pairing FRED series with consensus values scraped from the
  Investing.com calendar (https://github.com/superpilot69/fred-us-macro-open-data). Its own coverage
  table shows payroll forecasts for only about a third of releases since 2008, and the values come
  from a site whose terms limit reuse. Not usable as a research base.
- The Philadelphia Fed Survey of Professional Forecasters
  (https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters)
  is free but quarterly: no per-release surprise.
- Consensus Economics (https://www.consensuseconomics.com/) sells survey history; monthly country
  forecasts, not release-day medians.

So item 1 of section 3 needs a terminal export (or a paid vendor); there is no free substitute.
