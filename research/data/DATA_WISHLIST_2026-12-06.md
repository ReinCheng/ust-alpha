# Data wishlist (2026-12-06)

Owner, 2026-12-06: "先列个数据清单" (list the data first), after the research review and the L0
batch screens showed that ideas testable on the data we hold are running out.

## 1. Why now

The 931-row idea catalogue (`research/ideas/screen_2026-12-05/screened.csv`) has 49 open rows
left. 310 rows are blocked only by data we do not hold. Rows by missing data (keyword
classification of the titles, approximate; evidence grade A = peer-reviewed or central bank):

| missing data | blocked rows | grade A | grade B | Bloomberg-only in catalogue |
|---|---:|---:|---:|---:|
| futures basis, CTD, implied repo, delivery | 75 | 17 | 17 | 20 |
| SOFR swaps, swap spreads, invoice spreads | 68 | 25 | 21 | 38 |
| cash curve relative value (on/off-the-run, curve fit, STRIPS) | 34 | 11 | 12 | 6 |
| repo and funding (GC, specials, SOMA lending, fails) | 31 | 13 | 9 | 4 |
| TIPS and breakevens | 11 | 3 | 4 | 4 |
| options vol surfaces, swaptions | 8 | 1 | 2 | 3 |
| bills, auctions detail, flows, credit | 19 | 1 | 10 | 3 |
| other paid (unclassified titles) | 64 | 8 | 26 | 11 |
| **total** | **310** | **79** | **101** | **89** |

The four largest groups (basis, swaps, cash RV, repo: 208 rows, 66 of them grade A) all need the
same core: **daily cash Treasury prices per CUSIP, repo rates, and a swap curve**. That is also
what the slower books in `AGENTS.md` (cash RV, basis, swap spreads) trade, and what the research
review (2026-12-06) named as the missing piece for relative-value work.

## 2. What we hold

CME futures 1-minute bars since 2010 for about 290 roots (all Treasury futures, ICS curve spreads,
SR1, SR3, ZQ, GE, ES, NQ, CL, GC, FX), daily bars, statistics, `tbbo` (about 12 months) and
`mbo` (about 5 weeks); the GSW nominal curve (daily par yields, no CUSIP prices); SOMA, MSPD,
Fed and Treasury operations and buybacks; CFTC legacy COT; FRED macro series; release, FOMC,
auction and refunding calendars. No cash prices per CUSIP, no repo by collateral, no swaps.

## 3. The list, by value per cost

### Tier 0: free, can be built now (no purchase; Claude or Codex builds)

| data | source | history | unlocks |
|---|---|---|---|
| CFTC Traders in Financial Futures (asset managers, leveraged funds, dealers) | CFTC, weekly | 2006- | hedge-demand gap at the roll (GK-171), front-end short covering (GK-071), positioning conditioners |
| TIPS real yields and breakevens | FRED (DFII5, DFII10, T5YIE, T10YIE) | 2003- | 11 TIPS rows at daily frequency |
| Primary dealer positions and financing | NY Fed primary dealer statistics, weekly | 2001- (format change 2013, 2022) | dealer-capacity state (CX-012, GK-314), a gate for order-flow signals |
| GC repo index | DTCC GCF Repo Index, daily | 2005- | funding-stress conditioners before SOFR (2018) |
| SOFR, TGCR, BGCR and volumes | NY Fed reference rates, daily | 2018 (indicative history from 2014) | repo conditioners; short history for development |
| End-of-day cash prices per CUSIP | TreasuryDirect FedInvest daily price file | to verify (the automated download returned 403; a browser download may be needed) | daily cash curve, on/off-the-run spreads, a synthetic CTD and gross basis at the close |
| Foreign holdings (TIC), custody (H.4.1) | Treasury, Fed | monthly; weekly | foreign official flow (CUST-1 is screening now) |

### Tier 1: the core purchase (or the desk's own licence)

| data | typical source | why it is first |
|---|---|---|
| Daily cash Treasury prices and yields per CUSIP (bid/ask or mid), with issue data | Bloomberg (desk terminal export, if the licence allows research use), ICE Data Services, LSEG | basis, CTD, cash RV, on/off-the-run: about 110 blocked rows |
| Repo: GC and specials by CUSIP (daily) | Bloomberg, BrokerTec repo (CME DataMine), DTCC | implied repo vs actual repo, specialness, fails: about 30 rows; makes basis trades real |
| CTD, conversion factor and implied repo per contract (daily) | Bloomberg; or computed from the cash prices above plus CME deliverable lists | turns the RISK-1 proxy into the real thing; every futures signal gets a correct DV01 |
| SOFR OIS swap curve (daily, 2018-; LIBOR swaps before) | Bloomberg, ICE, Tradeweb | swap spreads and invoice spreads: 68 rows, 46 grade A or B |

### Tier 2: later, once Tier 1 shows value

| data | source | use |
|---|---|---|
| Intraday cash Treasuries (on-the-run) | BrokerTec via CME DataMine (licensed, costly) | intraday cash-futures basis, cash order flow |
| Longer `mbp-10` / `mbo` futures depth | Databento (quote with its cost endpoint first) | EXEC-1 execution research, passive fills |
| Swaption and Treasury option vol surfaces | Bloomberg, CME | the 8 vol rows; EVP-1 |
| Economic calendar with consensus and actuals | Bloomberg ECO or a calendar vendor | surprise-based event signals |

## 4. Rules that apply to any purchase

- Vendor data never enters git or the public site (`AGENTS.md`, `CLAUDE.md`); only methods and
  aggregate statistics are published. A licence that forbids even aggregate publication must be
  known before purchase.
- New data start with a data report (`docs/DATA_PLAN_STANDARD.md`) and a holdout declaration before
  any study reads them.
- The owner approves every spend; Claude gets quotes but does not buy.

## 5. Questions for the owner

1. Does the desk already have Bloomberg (or ICE/LSEG) cash, repo, CTD and swap data that this
   research may use and store locally? That would be the cheapest route to Tier 1.
2. If not, which Tier 1 items should we get quotes for?
3. Tier 0 needs no purchase: build it now?

## 6. Without the desk's Bloomberg (owner, 2026-12-06: the firm's terminal cannot be used to download data for this research)

Searched 2026-12-06. Sources, with what each can rebuild:

**A. Free, built in house (recommended first).**

| source | what | history | rebuilds |
|---|---|---|---|
| TreasuryDirect FedInvest "Historical Prices" | end-of-day clean buy/sell prices of every marketable Treasury by CUSIP | at least 2010 (an R package pulls from 2010); form-based, our scripted request got HTTP 403, so a browser download or a slower polite fetch is needed; the price time of day is to be verified | a daily cash curve per CUSIP; on/off-the-run spreads; with issue data (Treasury Fiscal Data) and the CME conversion-factor formula (RISK-1 already implements it), the CTD, gross basis and implied repo at the daily close |
| NY Fed SOMA securities lending results | weighted average lending fee per CUSIP, each day at 12:15 | many years (bulk download to verify) | a specialness proxy by CUSIP (catalogue row "SOMA lending fee is the specialness spread") |
| OFR Short-term Funding Monitor (public API) | DVP and GCF repo rates and volumes by collateral type, tri-party | DVP/GCF from 2018-05 | repo conditioners, funding stress |
| DTCC GCF Repo Index | GC repo rate | 2005- | GC repo before SOFR, implied-repo comparison |
| SR3 and GE futures strips (held) | futures-implied forward rates | GE 2010-2023, SR3 2018- | an approximate front-end swap curve (to about 3-5 years) and 2-year swap spreads against the cash curve |
| DTCC public price dissemination (CFTC rates slices) | every reported swap trade print | 2013-; how far back the bulk files go is to be verified | SOFR (and earlier LIBOR) swap rates by tenor rebuilt from prints, so longer swap spreads |
| CFTC TFF, FRED TIPS and breakevens, NY Fed primary dealer statistics | positioning, real yields, dealer positions | 2001-2006 onwards | as in Tier 0 above |

**B. Paid, open to an individual buyer.**

| source | what | history | note |
|---|---|---|---|
| CME GovPX End-of-Day (CME DataMine) | 3, 4 and 5 p.m. prices for every Treasury issue (bills, notes, bonds, TIPS, FRNs), on and off the run, by CUSIP | 2009- | the best paid fit: its 3 p.m. price lines up with the futures settlement; no public price, quote from cmedatasales@cmegroup.com |
| BrokerTec U.S. Treasury historical (CME DataMine) | intraday on-the-run cash order book and trades | many years | Tier 2; costly |
| FINRA Treasury End-of-Day TRACE file | individual on-the-run trades | 2024-03- | USD 750 a month for professionals; history too short |
| ICE Swap Rate history | daily USD swap rates, 1-30 years | 2014- | paid ICE channels |
| BlueGamma | SOFR swap rates by tenor with Excel download | to verify | commercial, terms unverified |

**C. Academic.** If anyone on the team has a university WRDS login: GovPX, TRACE and the CRSP
Treasury file (daily prices by CUSIP since 1961) are there, under academic licence terms that
usually forbid commercial use.

**Recommendation.** Build A first: FedInvest prices, SOMA lending fees, OFR repo, the SR3/GE swap
approximation. Together they rebuild a daily cash curve, CTD and basis, specialness and front-end
swap spreads, enough to test most of the basis, cash RV and repo rows at a daily horizon. Ask CME
for a GovPX quote in parallel; it removes the time-of-day mismatch of FedInvest. Intraday cash and
long swap tenors wait.

Sources:
[FINRA Treasury trade transparency](https://www.finra.org/media-center/newsreleases/2024/finra-enhances-post-trade-transparency-us-treasury-securities-market),
[FINRA Regulatory Notice 24-06](https://www.finra.org/rules-guidance/notices/24-06),
[CME GovPX End-of-Day](https://www.cmegroup.com/market-data/browse-data/catalog/govpx-us-treasury-end-of-day.html),
[GovPX EOD fact sheet](https://www.cmegroup.com/market-data/browse/files/govpx-eod-fact-sheet.pdf),
[BrokerTec historical data](https://cmegroup.com/market-data/brokertec-us-treasury.html),
[FedInvest data in an R package](https://rdrr.io/github/grfiv/ustreasuries/man/FedInvestData.html),
[OFR Short-term Funding Monitor data sets](https://financialresearch.gov/short-term-funding-monitor/datasets/repo),
[NY Fed securities lending operations](https://www.newyorkfed.org/markets/desk-operations/securities-lending),
[DTCC public price dissemination dashboard help](https://dtcclearning.com/helpfiles_secure/rds/noa_lp/Content/Topics/service_helps/noa/coveo_exclude/ppd_dashboard.htm),
[ICE Swap Rate](https://developer.ice.com/fixed-income-data-services/catalog/ice-swap-rate),
[CME conversion factors](https://www.cmegroup.com/trading/interest-rates/treasury-conversion-factors.html),
[WRDS GovPX](https://wrds-www.wharton.upenn.edu/pages/about/data-vendors/govpx).
