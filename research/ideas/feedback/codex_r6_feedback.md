ROLE: you submitted the ideas below in round 6 of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 6 entries FAILED.
You are accountable for each one.

For EACH id below do exactly one of:
- FIX: re-open the real source, then output the corrected full JSON object with the SAME id
  (correct url, a quote copied verbatim from that url, correct doi/arXiv, honest read_level and grade);
- RETRACT: if you cannot find a source that supports the idea, retract it.

Do not add new ideas. Do not change ids. Never invent a source to save an idea; a retraction is
fine, a second failed citation is recorded as a failure on your scorecard.

OUTPUT FORMAT (exactly):
1. one ```jsonl block with the corrected objects (same schema as your original round, attached contract);
2. one line `RETRACT: <id>, <id>, ...` (or `RETRACT: none`);
3. one line per id: `<id>: <what was wrong and what you changed>`.

FAILURES

- CX-441 [unverifiable] Caxton's reported U.S. Treasury steepening trade
  url: https://www.marketscreener.com/news/latest/Hedge-fund-Caxton-wins-on-bond-rout-to-claw-back-performance-losses-sources-45236773/
  doi_or_arxiv: -
  your quote: "bets the U.S. Treasury yield curve would steepen"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 403)
- CX-446 [unverifiable] BlueCrest auction inventory and staged reversion
  url: https://data.treasury.ri.gov/dataset/96dcb86f-e97e-4b05-8ce2-a40289e477a6/resource/0c81c0ef-4daa-4027-ac83-e8305983fa5b/download/bluecrest-cliffwater-investment-due-diligence-reportredacted.pdf
  doi_or_arxiv: -
  your quote: "futures basis trades and short term auction supply related government bond trades"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: no readable text (blocked/JS))
- CX-447 [unverifiable] BlueCrest's option-based curve construction
  url: https://data.treasury.ri.gov/dataset/96dcb86f-e97e-4b05-8ce2-a40289e477a6/resource/0c81c0ef-4daa-4027-ac83-e8305983fa5b/download/bluecrest-cliffwater-investment-due-diligence-reportredacted.pdf
  doi_or_arxiv: -
  your quote: "The team focuses on trades that use options"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: no readable text (blocked/JS))
- CX-448 [quote_not_found] Capula GRV's cash, swaps and futures flow distortions
  url: https://www.lacera.gov/sites/default/files/assets/documents/financials/total_fund_performance-3Q2022.pdf
  doi_or_arxiv: -
  your quote: "pricing distortions generally caused by market flows"
  problem: page fetched, but your evidence_quote does not appear in it.
- CX-449 [quote_not_found] Marshall Wace fund holdings show short 5y and 10y futures
  url: https://dl.avl-investmentfonds.de/fds/LU2367651218-HALBJAHRBER-EN-20260331.pdf
  doi_or_arxiv: -
  your quote: "10-Year US Government Treasury Bond"
  problem: page fetched, but your evidence_quote does not appear in it.
- CX-450 [unverifiable] D. E. Shaw discretionary macro across rates and other markets
  url: https://www.deshaw.com/assets/articles/DESCO_Market_Insights_vol_2_no_3_September2010.pdf
  doi_or_arxiv: -
  your quote: "We invest extensively in these markets, too"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: no readable text (blocked/JS))
