# Idea catalog: signals, papers, folklore, skills, indicators, alternative data

Run on 2026-11-28 by four researchers, each with its own lane:

| Researcher | Model (from run logs) | Lane |
|---|---|---|
| Codex (`CX-`) | GPT-6.2-Sol, xhigh | academic, central-bank and Fed papers; alternative data in research; ML methods |
| Grok (`GK-`) | Grok 4.7, high | practitioners, sell-side public notes, X/Reddit/forums/podcasts, desk folklore |
| Gemini (`GM-`) | Gemini 4 Neon High | technical indicators, code libraries, agent skills/MCP servers, competitions, data vendors |
| Claude (`CL-`) | Claude | gap-filling (LETF flows, prediction markets, convexity, skills) + verification and synthesis |

**Start here:** `notebooks/01_idea_catalog.ipynb`, which loads everything, re-checks a random sample of
citations live, and shows the scorecard, the themes and the shortlist.

## Files

| Path | What |
|---|---|
| `CONTRACT.md` | the binding output contract every agent received (schema, grades, accountability) |
| `raw/<agent>_r1.md`, `.jsonl` | round-1 answer exactly as returned, plus the validated entries |
| `raw/<agent>_r1b.*` | supplementary round (Grok: social/forum sources) |
| `raw/<agent>_r2.*` | round-2 fix-or-retract answer |
| `verification/<agent>_r*.csv` | one row per entry: HTTP status, quote match, DOI/arXiv check, verdict |
| `verification/manual.csv` | entries the robot could not read (bot walls, TLS) that Claude checked by hand |
| `feedback/<agent>_r1_feedback.md` | the failure list sent back to the agent |
| `catalog.csv` | final merged table (every entry, with verdict, owner, theme) |
| `CATALOG.md` | verified entries by category, with links |
| `SCORECARD.md` | per-agent accountability numbers |
| `themes.csv`, `shortlist.csv` | Claude's synthesis: themes and the test-first list |

## How every citation was checked (`src/ustalpha/ideas/verify.py`)

1. Fetch the URL (browser user agent, OS trust store; X posts via a public mirror).
2. Search the page text (HTML or PDF) for the agent's verbatim `evidence_quote` (exact after
   normalisation, or >= 85% fuzzy).
3. Resolve the DOI on Crossref and the arXiv id on the arXiv API, and compare the title.
4. Verdicts: `verified`, `id_verified` (page blocked but DOI/arXiv matches), `quote_not_found`,
   `id_mismatch`, `dead`, `unverifiable` (bot wall / JS), `bad_url` (search/redirect link).
5. Every failure went back to the agent that cited it (round 2): fix with a real source or retract.
   Pages that block robots were checked by Claude in a browser and logged in `manual.csv`.

Limits: a matched quote proves the source exists and contains those words, not that the idea works.
`quote_is_title` marks entries whose "quote" is only the paper title (weaker evidence). Grades are
the agents' own and were spot-checked, not re-derived. Nothing here is a backtest.

## Re-run

```bash
uv run --locked python scripts/verify_ideas.py --agent codex --round 1 --answer runs/<run>/codex.md
uv run --locked python scripts/idea_feedback.py --agent codex
uv run --locked python scripts/build_idea_catalog.py
make notebooks NB=notebooks/01_idea_catalog.ipynb
```
