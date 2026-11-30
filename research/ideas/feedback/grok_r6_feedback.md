ROLE: you submitted the ideas below in round 6 of our idea hunt. Claude checked every citation
mechanically (URL fetch, verbatim quote search, Crossref/arXiv title match). These 1 entries FAILED.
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

- GK-579 [unverifiable] November 2025 swaption volume spike as a policy-uncertainty hedge
  url: https://www.reuters.com/business/finance/divided-fed-sparks-surge-rate-options-hedging-policy-uncertainty-lingers-2025-11-26/
  doi_or_arxiv: -
  your quote: "U.S. swaption volume rose to $887 billion"
  problem: page blocks automated readers or needs JavaScript; give an open copy (author PDF, NBER, arXiv, Fed/BIS page, archive.org snapshot) where the quote is visible. (detail: HTTP 401)
