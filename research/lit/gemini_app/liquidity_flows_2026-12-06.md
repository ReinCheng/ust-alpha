# Liquidity, funding and supply flows in Treasury and STIR futures (Gemini Deep Research #25, unverified)

Source: Gemini Deep Research "Systematic Liquidity and Funding Flows in U.S. Treasury and STIR
Futures: Empirical Evidence, Regime Decay, and Testable Rules (2010-2026)" (Gemini app, Neon High,
2026-12-06), read by Claude from the app and summarised (not transcribed in full; about 60% of the
report is a source list). **All numbers, dates and citations are Gemini's and unverified**; several
"2026" facts about the funding regime (rate hike of 2026-09-16, RMP pause in August 2026, SOFR above
the SRF rate) are Gemini's claims and must be checked against NY Fed data (part D2 builds it)
before any card relies on them.

## What the report says survives after 2019 (its own ranking)

1. **Conditional month-end cross-asset rebalancing in ZN** (Harvey, Mazzoleni and Melone, AFA
   working paper, 2025-12-15; 1997-09..2023-03, N 6,226 days). A continuous "threshold rebalancing
   signal" (trailing equity-minus-bond drift against a 60/40 target, tolerance band about 2%):
   one standard deviation predicts **+4.1 bp next-day ZN excess return** (t 3.11 with controls);
   a calendar month-end x week-4 signal +2.3 bp a day (t 2.93); S&P 500 minus ZN -15.9 to -16.9
   bp a day. Pension overlays rebalance through ES and ZN futures; some now act earlier (T-5).
   *Our THR-1 (L0, 2026-12-06) used a band breach and found only 4 events; the continuous daily
   signal is a different, high-N test, and EOM-1 is the month-end sibling.*
2. **Pre-refunding-announcement drift** (Wang and Zhao, Notre Dame/OFR, 2025-07-16; 1991-2023
   intraday): long-duration gains 07:30-17:00 New York on the business day before the refunding
   announcement: 10-year +12.6 bp price (+10.8 vs other days), 30-year +24.3 bp, larger under
   debt-ceiling stress; 4 events a year. *Our REF-1 tested a refunding rule and was rejected (gain
   gone after 2018); the report claims no decay through 2023. Not re-opened without a new reason.*
3. **Curve steepening on refunding duration surprises**: +1.7 bp 2s10s per +1 month of weighted
   average maturity; Hartley and Rigon (Hoover WP 26112, 2026-04): +1% of GDP of 10-year-equivalent
   supply surprise against the dealer survey widens 10Y-3M by 7-20 bp intraday; 3-year surprises
   spill into 10-year yields, 30-year surprises do not. Needs the primary dealer survey medians.
4. **Auction cycle decayed**: Lou, Yan and Zhang (RFS 2013) pre/post-auction pattern fell by more
   than half after 2014 as investment funds took 67-71% of allotments (dealers 14-18%; NY Fed SR
   1188); a narrow intraday concession survives mostly in the 5-year (ZF). Our AUC-1/AUC-2 agree.

## Funding plumbing (background for STIR and basis work; mostly no futures evidence)

- SOFR-IOR moves 4-8 bp per USD 100 bn liquidity drain when reserves are not abundant (Copeland,
  Duffie and Yang, NY Fed SR 974: opening balances of the 10 largest repo dealer banks; Correa, Du
  and Liao 2025: +USD 100 bn TGA -> SOFR-IOR +4.6 bp, GCF-IOR +7.0, TGCR-IOR +3.9). Insignificant in
  2020-2024 abundance (Copeland and Engbretson, SR 1189).
- Quarter-end: foreign banks shrink repo 3-4 business days before quarter-end and about 6 before
  year-end (ECB WP 2771); SOFR-IOR +12.9 bp on quarter-end, -7.6 bp on quarter-start. Klingler and
  Syrstad (JFE 2021): 1-month SOFR futures average +0.77 bp higher in quarter-end months.
- GSE MBS P&I float: Anderson and Huther (FEDS 2016-023): GCF repo +1.8 bp the day after Fannie Mae
  P&I (2013-2014); no post-2019 study on futures.
- Futures implied repo minus actual repo (Fleckenstein and Longstaff, RFS 2020; 1991-2018 ZF):
  averages 58.7 bp, above 200 bp in crises; hedge-fund basis positions about USD 0.8-1.2 trillion
  in 2025-2026 (Gemini's figures).
- Debt ceiling: yields +4-8 bp before projected X-dates (Cashin, Ferris, Klee and Stevens, FEDS
  2017-052); post-resolution bill rebuilds drain reserves once ON RRP is empty.
- Structural break: SEC mandatory central clearing of eligible cash Treasury trades from
  2026-12-31 and repo from 2027-06-30 (Gemini's dates; verify).

## The report's own gaps (useful as negative priors)

No peer-reviewed or official study documents: a systematic effect of TGA swings, bill issuance or
quarter-end repo spikes on the 2s5s10s futures butterfly; a directional drift in ZT-UB futures from
daily TGA swings or tax dates; any futures effect of GSE P&I dates or TBA settlement days after
2019; a profitable SR1-ZQ spread rule around quarter-ends or tax dates.

## Leads taken

- **Batch 3 card**: the continuous threshold-rebalancing signal (item 1) on ZN, daily N about 2,100
  in development: the first high-N card from this line. Write it from the paper's own definition
  (read the paper first; Gemini's description of the band and timing is incomplete).
- STIR quarter-end turn (Klingler and Syrstad) and implied-repo stress filters: wait for part D2's
  repo and reference-rate tables.
