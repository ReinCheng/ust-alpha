# Idea catalog: signals, papers, folklore, skills, indicators, alternative data

Built from 2026-11-28 by four researchers. Every citation is fetched and checked by Claude; every
failure goes back to the researcher who cited it (fix or retract) and is counted on `SCORECARD.md`.

| Researcher | Model (from run logs) | Lanes so far |
|---|---|---|
| Codex (`CX-`) | GPT-6.2-Sol, xhigh | r1 academic/Fed/BIS papers, ML; r3 Chinese/Japanese/Korean; r4 papers + European, Russian, Brazilian sources |
| Grok (`GK-`) | Grok 4.7, high | r1 practitioners, X, forums; r3 X/forums in 6 languages; r4 Chinese/Japanese/Korean + English desk chatter |
| Gemini (`GM-`) | Gemini 4 Neon High | r1 indicators, repos, skills, vendors; r3 Europe/Russia/LatAm/India; r4 English social, exchange/vendor docs, uncovered languages |
| Claude (`CL-`) | Claude | gap-filling every round; verification, cross-review and synthesis |

**Start here:** `final/README.md` (ranked list per book) and `notebooks/03_final_idea_list.ipynb`.
The raw catalog by book is `by_horizon/BOOKS.md`; the round-1 overview is `notebooks/01_idea_catalog.ipynb`.

## Scope and books
Tradable: CME Treasury futures, cash Treasuries (on- and off-the-run, bills, TIPS), SOFR futures and
options, Fed Funds futures. Rounds 1-3 asked for 5-30 minute signals only; from round 4 the hunt
covers the whole desk, including slower cash RV, basis, swap-spread and STIR trades.

Every verified idea is filed in one **book** by the holding period of the trade
(`src/ustalpha/ideas/horizon.py`), so each book can be researched on its own:

| book | holding period |
|---|---|
| `A_intraday_5_60m` | 5-60 minutes (the core 5-30 minute book) |
| `B_intraday_hours` | 1 hour to the end of the session |
| `C_overnight_1_2d` | overnight to 2 sessions |
| `D_multiday_3_10d` | 3-10 sessions |
| `E_weeks_plus` | 2 weeks or longer |
| `F_conditioner` | slow state that gates or sizes other trades |
| `G_method_tool` | methods, libraries, data tools (not a trade by themselves) |

Entries from rounds 1-3 that were written as "daily conditioner" only because of the old
intraday-only rule are re-tagged by their authors in round 5 (`horizon_overrides.csv`).

## Rounds
| round | what |
|---|---|
| 1, 1b | first hunt by lane (1b: Grok's social/forum supplement) |
| 2 | fix-or-retract for round-1 failures |
| 3, 3fix | multilingual communities + self-judgment fields; fix-or-retract |
| 4a, 4b, 4fix | whole-desk deep hunt (4a: cash RV, basis, curves, swap spreads; 4b: STIR, funding, options, events, flows), languages rotated; fix-or-retract |
| 5 | cross-review: re-tag own entries, review every other researcher's idea, build on them |

## Files
| Path | What |
|---|---|
| `CONTRACT.md`, `CONTRACT_r3.md`, `CONTRACT_r4.md`, `CONTRACT_r5.md` | binding output contracts (schema, grades, accountability, scope) |
| `KNOWN_r3.md`, `KNOWN_r4.md` | what each round was told we already have (`scripts/make_known.py`) |
| `raw/<agent>_r<round>.md`, `.jsonl` | every answer exactly as returned, plus the validated entries |
| `verification/<agent>_r<round>.csv` | one row per entry: HTTP status, quote match, DOI/arXiv check, verdict |
| `verification/manual.csv` | entries the robot could not read (bot walls, TLS) checked by Claude in a browser |
| `feedback/` | the failure lists sent back to each researcher |
| `catalog.csv` | final merged table: every entry with verdict, owner, round, book, theme |
| `CATALOG.md` | verified entries by category, with links |
| `by_horizon/BOOKS.md`, `by_horizon/<book>.md` | verified entries by holding period, then category |
| `SCORECARD.md` | per-researcher accountability numbers |
| `reviews/` | round-5 packets, each reviewer's votes, and the vote tally |
| `final/final_list.csv`, `final/<book>.md` | final ranked list: peer votes, tier, duplicate group, our own test result (`scripts/build_final_list.py`) |
| `themes.csv`, `shortlist.csv`, `not_feasible.csv` | round-1 synthesis, superseded by `final/` |

## How every citation is checked (`src/ustalpha/ideas/verify.py`)
1. Fetch the URL (browser user agent, OS trust store; X posts via a public mirror).
2. Search the page text (HTML or PDF, any language, CJK-aware) for the verbatim `evidence_quote`
   (exact after normalisation, or >= 85% fuzzy).
3. If the live page blocks robots or its text does not extract, check the public web.archive.org
   copy instead (never for dead links, so an invented URL cannot pass this way).
4. Resolve the DOI on Crossref and the arXiv id on the arXiv API, and compare the title.
5. Verdicts: `verified`, `id_verified`, `quote_not_found`, `id_mismatch`, `dead`, `unverifiable`
   (bot wall / JS), `bad_url`.

Limits: a matched quote proves the source exists and contains those words, not that the idea works.
`quote_is_title` marks entries whose "quote" is only the title. Grades and self-scores are the
researchers' own; peer votes come from round 5. Nothing here is a backtest.

## Re-run
```bash
uv run --locked python scripts/verify_ideas.py --agent codex --round 4a --answer runs/<run>/codex.md
uv run --locked python scripts/idea_feedback.py --agent codex --round 4a
uv run --locked python scripts/build_idea_catalog.py
uv run --locked python scripts/idea_review.py packet --agent codex
uv run --locked python scripts/run_notebooks.py --include-archived notebooks/01_idea_catalog.ipynb
```
