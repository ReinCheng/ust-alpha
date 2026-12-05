# Re-verification findings (2026-12-05)

Claude, 2026-12-05. Two checks were run:

1. **Top 25.** Every citation in the shortlist was opened and read: the page itself, the PDF text, or
   a search result when the site would not serve a robot.
2. **All catalogue URLs.** Each of the 635 distinct URLs got one HTTP status check from this network.
   I used curl with a browser user agent, a 20-second timeout and a single retry at 45 seconds.

The catalogue itself was not edited. Each finding below proposes a change for the next
`build_idea_catalog.py` run.

## 1. Rows marked `verified` (or `id_verified`) whose status now looks wrong

| id | catalogue verdict | finding | proposed correction |
|---|---|---|---|
| GM-416 | verified | **Effect misquoted, authors wrong.** The catalogue's `reported_effect` gives "2003, 2013" as convexity events. The Liberty Street post (2014-03-24) says MBS hedging was more muted in 2013, and that a convexity event as intense as 1994 or 2003 did not occur. The authors are named, not "NY Fed staff". | Set the effect to "convexity events in 1994 and 2003; muted in 2013". Set the authors to Allan M. Malz, Ernst Schaumburg, Roman Shimonov, Andreas Strzodka. Keep the quote, which is verbatim. |
| GM-137 | id_verified | **Dead URL (HTTP 404).** `.../recent-developments-in-hedge-funds-treasury-futures-and-repo-positions-is-the-basis-trade-back-20230830.htm` no longer resolves. | Use `https://www.federalreserve.gov/econres/notes/feds-notes/recent-developments-in-hedge-funds-treasury-futures-and-repo-positions-20230830.html`. This is the same FEDS Note, already used by GK-171 and verified today. |
| CL-017, CL-016 | verified | **Author attribution.** The catalogue lists "Federal Reserve Board staff (FEDS Notes, incl. Phillip Monin)". The note has a single author, Phillip J. Monin (2026-06-22). The figures check out: USD 830bn, about double the early-2020 peak, 35% of long exposure, and steepener-like trades USD 375bn (16%). | Set the authors to Phillip J. Monin. CL-123 already has it right. |
| CX-207 | verified | **Venue out of date.** The catalogue cites BIS Working Paper 996 (2022). The paper was published as Schmeling, Schrimpf and Steffensen, "Monetary policy expectation errors", *Journal of Financial Economics* 146(3), 2022, 841-858. The quote matches the BIS abstract. | Add the JFE reference and raise the evidence weight. The finding that past stock returns predict excess returns is in the paper's body, not the BIS abstract. |
| GM-121 | quote_not_found | **The catalogue URL now resolves to a page with no paper on it.** Fetching `...discussion-papers/anatomy-of-a-safe-asset-bund-market-structure-and-reform-1013902` returns a navigation page with no title or text. The paper is Bundesbank Discussion Paper 36/2026 (DOI 10.71734/DP-2026-36), at `.../discussion-papers/anatomy-of-a-safe-asset-bund-market-structure-and-reform-1007074`. Its abstract confirms the MiFID dataset and the 35% cut in dealer net settlement. It does not state that foreign officials supply Bunds in both stress regimes. | Fix the URL. Keep the row unverified until the full text is read for the stress-supply claim. |
| GK-578 | verified | **Primary URL now refuses robots (HTTP 401, Reuters).** The quote was confirmed in the syndicated Kitco and Yahoo Finance copies of the same story (2025-03-25). | Keep `verified` and record the mirror URL (`kitco.com/news/off-the-wire/2025-03-25/...`) as the checking source. |
| GK-291 | verified | **Partly legible.** The Sina page now renders with broken character encoding. The numbers (Sharpe above 1.2, 57.4% hit rate, Sharpe 1.54), the broker (Huatai Futures) and the date (2025-12-31) can be read. The author name cannot. It is not clear that the 1.54 figure is out of sample. | Keep `verified`. Add a note that the out-of-sample status is unconfirmed. |

## 2. Top-25 citations confirmed exactly

All 25 were confirmed except GM-121 (unverified, above); three needed the corrections above (CX-207,
GM-416, CL-017). Confirmed: CX-053, GM-123, GK-309, CX-035, CX-012, CX-208, GK-572, GK-171, GK-071,
CX-210, GM-316, CX-250, GK-002, GK-314, GM-408, CX-128, CX-043, CL-113, CX-049, CL-123. Titles,
authors, years and the quoted figures all match the sources. Two notes:

- **CX-208.** The quote "SEP-related anchoring appears most relevant at longer horizons" is verbatim
  in FEDS 2026-026. So is "several tens of basis points".
- **GK-572.** The abstract hedges its claim: hedge funds "appear to have delayed entry".

## 3. Catalogue URLs that failed from this network (not yet judged dead)

The 538 URLs that returned 200, the 74 that returned 202 or 403 (403 is mostly a bot wall) and the
one that answered on retry need no action. Of the remaining 22: 10 returned 404, 2 returned 500, 1
returned 401, and 9 still timed out after one retry. The 404s are listed in section 4.

For the rows still marked verified, these failures are probably bot walls or temporary outages, not
dead links. Check them in a browser before changing any verdict:

| id | verdict | result | host |
|---|---|---|---|
| CX-002, CX-419, CX-420 | verified | timeout x2 | fraser.stlouisfed.org |
| GK-304, GK-305 | verified | timeout x2 | stlouisfed.org (On the Economy, 2026-11) |
| GM-248 | verified | timeout x2 | fedinprint.org |
| CX-135, CX-230 | id_verified | timeout x2 | kansascityfed.org |
| CX-206 | verified | timeout x2 | kansascityfed.org |
| CX-114 | id_verified | timeout x2 | kansascityfed.org (Duffie JH2016) |
| CX-155 | verified | timeout x2 | np-newsimg.dfcfw.com (PDF download link) |
| CX-156 | verified | timeout x2 | kbsec.com |
| CX-231, CX-237 | verified | HTTP 500 x2 | banque-france.fr |

## 4. Already-dead rows, still dead

These rows still return 404, consistent with their `dead` verdict:

- GM-178
- GM-187
- GM-189
- GM-190
- GM-150
- GM-176
- GM-180
- GM-008
- GM-273

## 5. A process note

`final/README.md` counts 912 verified entries. The catalogue has 880 `verified` rows and 32
`id_verified` rows, which also sum to 912, so the counts are consistent.

The URL-level failures above suggest adding two checks to `verify.py`:

- a periodic status re-check;
- an author field compared against the source's byline. The robot today compares only quotes and
  DOI titles, so a wrong author list (GM-416, CL-017) passes.
