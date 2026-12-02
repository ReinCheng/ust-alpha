# Sources

Only pages retrieved while this skill was written. A live specs page wins over
this list when they disagree.

## Futures contracts, delivery, settlement

- CME, basics of U.S. Treasury futures:
  <https://www.cmegroup.com/trading/interest-rates/basics-of-us-treasury-futures.html>
- CME, 10-year note futures specs (face, outright tick, spread tick, 12:01 p.m.
  CT termination, Globex Sunday-Friday 5:00 p.m.-4:00 p.m. CT):
  <https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note/specs>
- CME, 10-year note options specs (maintenance 4:00-5:00 p.m. CT on that page):
  <https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note/specs/options>
- CME, calculating conversion factors (2024):
  <https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html>
- CME, U.S. Treasury futures delivery process (PDF):
  <https://www.cmegroup.com/trading/interest-rates/files/us-treasury-futures-delivery-process.pdf>
- CME, Treasury futures basis spreads (PDF):
  <https://www.cmegroup.com/education/files/treasury-futures-basis-spreads.pdf>
- CME, delivery-process course, including the March 2017 first-position example:
  <https://www.cmegroup.com/education/courses/introduction-to-treasuries/learn-about-the-treasuries-delivery-process>
- CME, understanding Treasury futures (PDF), including the next-business-day cash
  custom:
  <https://www.cmegroup.com/education/files/understanding-treasury-futures.pdf>
- CME client-systems wiki, Treasury daily settlement (13:59:30-14:00:00 CT):
  <https://cmegroupclientsite.atlassian.net/wiki/spaces/EPICSANDBOX/pages/457219006/Treasuries>
- CME, daily settlement time details:
  <https://www.cmegroup.com/market-data/settlements/settlements-details.html>
- CME, daily settlement time ranges (PDF):
  <https://www.cmegroup.com/market-data/files/Daily-Settlement-Time-Ranges.pdf>
- Quantitative Brokers, 1 February 2022, roll microstructure:
  <https://www.quantitativebrokers.com/blog/basics-of-us-treasury-futures-roll-microstructure>
- CME, micro Treasury futures (outside `SPECS`):
  <https://www.cmegroup.com/education/courses/introduction-to-treasuries/understanding-micro-treasury-futures.html>

## Cash market, auctions, TRACE, releases

- TreasuryDirect, general auction timing:
  <https://treasurydirect.gov/auctions/general-auction-timing/>
- TreasuryDirect, when auctions happen:
  <https://www.treasurydirect.gov/auctions/when-auctions-happen/>
- TreasuryDirect, how auctions work (quarterly refunding Wednesday):
  <https://www.treasurydirect.gov/auctions/how-auctions-work/>
- TreasuryDirect, auctions in depth (noon and 1:00 p.m. "in most cases"):
  <https://treasurydirect.gov/research-center/history-of-marketable-securities/auctions/auctions-indepth/>
- Treasury auction-rules summary (usual bill/FRN versus note/bond/TIPS deadlines;
  when-issued and a noncompetitive bid):
  <https://treasurydirect.gov/files/laws-and-regulations/auction-regulations-uoc/treasury-auction-rules.pdf>
- Example closes: 5-year and bills on 23 December 2025,
  <https://www.treasurydirect.gov/instit/annceresult/press/preanre/2025/SPL_20251218_1.pdf>,
  and a 10-year announcement with a 1:00 p.m. competitive close,
  <https://www.treasurydirect.gov/instit/annceresult/press/preanre/2026/A_20261104_2.pdf>
- 31 CFR 356 Appendix B (bills, and the note/bond formulas this pricer does not
  apply to odd first coupons):
  <https://www.ecfr.gov/current/title-31/subtitle-B/chapter-II/subchapter-A/part-356/appendix-Appendix%20B%20to%20Part%20356>
- SEC T+1 FAQ (government securities excluded from Rule 15c6-1):
  <https://www.sec.gov/exams/educationhelpguidesfaqs/t1-faq>
- SEC small-entity guide for Rules 15c6-1 and 15c6-2:
  <https://www.sec.gov/investment/settlement-cycle-small-entity-compliance-guide-15c6-1-15c6-2-204-2>
- FINRA Regulatory Notice 24-06:
  <https://www.finra.org/rules-guidance/notices/24-06>
- FINRA press release, 28 March 2024:
  <https://www.finra.org/media-center/newsreleases/2024/finra-enhances-post-trade-transparency-us-treasury-securities-market>
- FINRA Rule 6750:
  <https://www.finra.org/rules-guidance/rulebooks/finra-rules/6750>
- FINRA, about Treasury securities data (TRACE on-the-run window):
  <https://www.finra.org/finra-data/fixed-income/about-treasuries>
- Coalition Greenwich, 28 October 2025, Treasury CLOB:
  <https://www.greenwich.com/market-structure-technology/evolution-us-treasury-clob>
- Joint Staff Report, the U.S. Treasury market on 15 October 2014 (PDF):
  <https://home.treasury.gov/system/files/276/joint-staff-report-the-us-treasury-market-on-10-15-2014.pdf>
- Fleming, Liu, Nguyen, Staff Report 1188 (March 2026, revised October 2026):
  <https://www.newyorkfed.org/research/staff_reports/sr1188.html>
  and <https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf>
- Liberty Street Economics, 30 June 2026, "Liquidity Fades as Treasuries Age":
  <https://libertystreeteconomics.newyorkfed.org/2026/06/liquidity-fades-as-treasuries-age/>
- Federal Reserve, 13 March 2013, FOMC statement and press-conference times:
  <https://www.federalreserve.gov/newsevents/pressreleases/monetary20130313a.htm>
- BLS, dissemination (PFEIs at 08:30, other releases at 10:00):
  <https://www.bls.gov/about-bls/dissemination.htm>

## Skills that already existed

- This repo: `ust-alpha-research`, `ust-factor-library`, `ust-portfolio-optimizer`,
  `quant-alpha-research`. Linked from `SKILL.md`. Not copied.
- Execution, any market, not Treasury contract math:
  <https://www.skills.sh/quantskills/skill-quant-execution-microstructure/quant-execution-microstructure>
- Other microstructure skills found on skills.sh are FX, crypto DEX flow, or a
  generic limit-order-book note. None of them is this contract table. See
  `ust-market-microstructure.DESIGN.md`.
