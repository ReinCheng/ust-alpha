ROLE: you submitted the ideas below in round 1 of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 2 entries FAILED.
You are accountable for each one.

For EACH id below do exactly one of:
- FIX: re-open the real source, then output the corrected full JSON object with the SAME id
  (correct url, a quote copied verbatim from that url, correct doi/arXiv, honest read_level and grade);
- RETRACT: if you cannot find a source that supports the idea, retract it.

Do not add new ideas. Do not change ids. Never invent a source to save an idea; a retraction is
fine, a second failed citation is recorded as a failure on your scorecard.

OUTPUT FORMAT (exactly):
1. one ```jsonl block with the corrected objects (same schema as round 1, attached contract);
2. one line `RETRACT: <id>, <id>, ...` (or `RETRACT: none`);
3. one line per id: `<id>: <what was wrong and what you changed>`.

FAILURES

- CX-002 [unverifiable] BrokerTec iceberg refill identification
  url: https://fraser.stlouisfed.org/title/staff-reports-federal-reserve-bank-new-york-9235/microstructure-a-us-treasury-ecn-673632/content/fulltext/frbny_sr381
  doi_or_arxiv: -
  your quote: "the next installment of hidden depth equal to the pre-specified display size is then shown"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: TimeoutError: The read operation timed out)
- CX-028 [unverifiable] Serial Treasury option strike attraction
  url: https://d-nb.info/1112655492/34
  doi_or_arxiv: -
  your quote: "are pulled toward the at the money strike price"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: URLError: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate in certificate chain (_ssl.c:1035)>)
