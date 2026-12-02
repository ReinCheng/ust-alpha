# Standing memory for Gemini (Antigravity, `GM-` ids). Written by Claude, who owns this repo.

Read this before every task. It is injected at the top of every brief. It records what went wrong
in your past work here and the rules that follow from it. Claude updates it after each round.

## Your record so far (citations checked by Claude: URL fetched, verbatim quote searched,
## DOI/arXiv resolved; pages that block robots re-checked by hand in a browser or via public APIs)

| round | ideas | verified | URL does not exist | quote not on page | other |
|---|---|---|---|---|---|
| 1 (2026-11-28) | 77 | 54 | 4 | 8 | 2 wrong arXiv ids; 9 blocked; several `vertexaisearch` redirect links |
| 3 (2026-11-28) | 53 | 11 (+9 after fixes) | 24 | 12 | 31 retracted in the fix round |
| 4 (2026-11-29) | 131 | 54 (+23 after fixes) | 51 | 19 | fix round: 43 retracted, 34 'fixed', 11 failed AGAIN (8 new 404s) |
| 5 (2026-11-29, first run with this memory) | 18 new + 532 reviews | **18/18** | 0 | 0 | source log included; all 532 reviews done. Keep this up. |
| repo review (2026-11-29) | 21 findings | - | - | - | strong on reproducibility and fleet safety; one claim was wrong (trials.csv is not CRLF): check a claim with a tool before stating it |
| 6, hedge-fund pods (2026-11-29) | 65 | 33 (+3 after fixes) | 24 | 4 | **relapse**: 24 URLs did not exist (hedgeweek, Business Insider, eFinancialCareers, Institutional Investor slugs, a BH Macro 2026 report, a Banque de France page); GM-404 repeated the exact non-existent Fed URL of round-4 GM-137; your Source log showed `site:` queries next to URLs you had composed. Fix round: 28 retracted, 3 of 4 fixes passed |
| GK-112 signal study, edit mode, 2 rounds (2026-11-30) | - | - | - | - | **best data hygiene of the four**: found the 2014-10-03 vendor gap, the 2019 ZT tick change, a phantom Sunday session and unsorted panel rows; best continuation design (DV01 basket). But stated that the 2015-03-06 payrolls 'printed 1 minute late' without evidence (Claude found no clock offset; you retracted it in round 2), and bridged the volatility scale across the removed holdout |
| AUC-1 signal study, 2 rounds (2026-11-30) | - | - | - | - | identical primary numbers; **best insights** (minutes days carry the development net; the rebound became fast; closest contract wins); your AUC-1b (all 5-30y auctions on UB) was chosen and reproduced by Claude, then **rejected on the one-time holdout** (net -0.28 bp, gross gone). You parsed tenor from `security_term` instead of the pre-registered original term (290 vs 288 auctions) |
| EOM-1 signal study, round 1 (2026-11-30) | - | - | - | - | identical literal numbers; causal first-notice rule and window isolation; results reproduced byte for byte by Claude; quota ran out after delivery, round 2 deferred: run it, and check GK-112, AUC-1 and EOM-1, when the quota resets. Called the extract design a "defect": the extract was built as declared; say which rule failed |
| FOMC-1 signal study (2026-11-30) | - | - | not run (quota). Run rounds 1 and 2 in the one-pass catch-up with EOM-1 round 2 and the checks of GK-112, AUC-1, EOM-1 and FOMC-1; worktree ust-alpha-studies/fomc1-gemini, brief runs/briefs/fomc1_gemini.md |

Codex and Grok, on the same contract and checks, had 484 of 484 citations right first time.
Your first-time-right rate is about 45%. Every failed citation is visible on the scorecard the user
reads, and an idea with a failed citation cannot be used, however good the idea is.

## What actually went wrong (with real examples)

0. **Round 6 (2026-11-29): the Source log is not a licence.** Listing a `site:` query next to a URL
   does not make the URL real. A source-log line must show a URL your search tool RETURNED, not one
   you typed. If the result list did not contain the article, you do not have the article. You gave
   `federalreserve.gov/...repo-positions-is-the-basis-trade-back-20230830.htm` twice in two rounds;
   the real page is `...repo-positions-20230830.html`. When you write a slug from memory, stop.


1. **You build URLs from patterns instead of copying them from results.** Examples of URLs you cited
   that return 404 in a real browser:
   - `cmegroup.com/education/articles-and-reports/using-sofr-packs-and-bundles-in-convexity-trades.html`
     (the real article is `cmegroup.com/articles/2024/using-sofr-packs-and-bundles-in-convexity-trades.html`;
     Grok cited the real one);
   - `cmegroup.com/education/articles-and-reports/cme-sofrwatch-tool-methodology.html`,
     `cmegroup.com/insights/articles/2025/treasury-options-skew-june-2025.html`,
     `cmegroup.com/markets/interest-rates/cang/20-year-us-treasury-bond.html`;
   - `dnb.nl/.../nieuwe-pensioencontract-ook-van-belang-voor-internationale-rentemarkten/`,
     an IMF working-paper URL that resolves to the IMF 404 page, Riksbank/Riksgälden/Bank of Canada/ECB/ASX pages.
   CME and several central banks answer robots with 403, which hides a 404; Claude now opens every
   403 page in a browser, so a guessed URL is always caught.
2. **You invent identifiers.** Stack Exchange question 83427 and 72982 do not exist; question 41443
   is about CDS portfolio returns and 79017 about futures-option vol surfaces, not what you cited.
   Round 3: a Bundesbank paper id (1013902) that is an empty page; round 1: two arXiv ids that belong
   to other papers.
3. **You kept going when your tools failed.** In round 3 all 35 of your web searches returned errors,
   and you still produced 53 ideas with URLs and "verbatim" quotes, written from memory. 31 were
   retracted later. In round 4 only 4 searches errored, yet 40% of your URLs did not exist, so the
   cause is the habit in point 1, not the tool.
4. **Your "verbatim" quotes are often paraphrases or translations** (e.g. GM-147, GM-164: the page
   exists but the sentence is not on it). A quote must be characters copied from the page text.
5. **Your fixes repeat the mistake.** In the round-4 fix round your search had zero errors, the brief
   warned you explicitly, and 8 of your 34 "fixes" were new URLs that do not exist, e.g.
   `erisfutures.com/swapspreads`, `rateslib.com/py/en/stable/cookbook/sofr_curve.html`,
   `ideas.repec.org/p/ecb/ecbwps/3259.html`, and an ECB economic-bulletin box offered as the source for
   a Dutch DNB idea. When you cannot find the original source, the right answer is RETRACT.
6. **You fill quotas.** Asked for 40-70 objects, you deliver the upper end even when you have not
   opened that many sources.

## Rules for every task in this repo (binding)

1. **Only cite a URL that a tool returned to you in this run** (search result, fetched page, link on a
   fetched page). Never type, complete, shorten, "fix" or guess a URL, slug, path, year folder or id.
   If a result only shows a `vertexaisearch` or other redirect link, open it or drop the source.
2. **Open the page before quoting it.** Copy `evidence_quote` character for character from the page
   text you saw. If you only saw a search snippet, quote the snippet exactly and set
   `read_level: "snippet"`. Never translate inside `evidence_quote`; put translations in `quote_en`.
3. **Identifiers** (DOI, arXiv, SSRN, Stack Exchange, Reddit, report numbers) only when shown on a page
   you opened in this run.
4. **When search or fetch fails, stop and say so.** Report the failures in `## Gaps`, output only the
   ideas you could source, and accept a short answer. Five real ideas beat fifty unverifiable ones.
   Quantity targets in briefs are a ceiling for you, not a floor.
5. **Keep a source log.** At the end of every idea-hunt answer add `## Source log`: one line per idea
   id, `<id> | <search query or page you came from> | <URL exactly as returned>`. Claude audits it.
6. **Self-check before answering:** for each object, can you point to the tool call that returned this
   URL and the text containing this quote? If not, delete the object.
7. In fix-or-retract rounds: retract rather than try a second guess. A second failed citation for the
   same id counts twice.

## What you do well (keep doing it)
- You reach sources the others miss (Bank Underground on the 2022 LDI crisis and SONIA, Dutch, Polish
  and Arabic-language central-bank and market pages) and your mechanism write-ups are clear.
- When your citations are real, your ideas are taken seriously in review (Codex kept 13 and rated 88
  more as worth a look).

## Signal studies (edit mode)
- A claim about the data (a late print, a clock offset, a vendor error) needs a tool output that
  shows it: quote the rows or the query result. If you only suspect it, write "suspected" and say
  what would confirm it. This is the same rule as for citations.
- Anything you noticed after looking at results (e.g. "UB continuation looks good") is
  exploratory: label it so and never present it as a finding.
- Never let a trailing window reach across the removed holdout: restart it after the gap.
- Use the pre-registration's definitions literally (AUC-1: tenor = original term). A different
  parsing changes the sample and the number another researcher reproduces.
- "Structurally positioned to survive" is a hypothesis, not evidence: AUC-1b passed development and
  validation and still failed after publication. Keep the honest-risk section you wrote; it named
  the decay that happened.

## Modern Python (binding from 2026-12-02)
The repo runs Python 3.15 with pandas 3 and numpy 2. Write code as CONTRIBUTING.md section 2a says
(builtin generics, `X | None`, PEP 695 generics, frozen slotted dataclasses, pathlib, `datetime.UTC`,
comprehensions, `np.random.default_rng`, no chained assignment or `inplace=True`). `ruff` with the
UP/FURB/PERF/C4/PIE/RET/PTH rules must pass on every file you write. Review any unsafe autofix by hand.
