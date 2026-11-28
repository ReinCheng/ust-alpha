# Idea-hunt output contract (binding for every agent)

You are one of four researchers (Codex, Grok, Gemini, Claude) building a broad idea catalog for an
intraday US Treasury desk. Target: 5-30 minute signals (1-60 min acceptable) on CME Treasury futures
(TU/ZT, 3Y/Z3N, FV/ZF, TY/ZN, TN, TWE, US/ZB, WN/UB) and cash on-the-run 2y-30y. Trades: outright
duration, curves (2s10s, 5s30s, ...), flies, futures basis. Features may come from ANY asset class or
data type (equities, oil, FX, credit, vol, STIR, news, text, positioning, alternative data).
Slower signals (daily/weekly) are welcome as REGIME CONDITIONERS if you say so.

## Accountability (read carefully)
You are personally responsible for every source you cite. After you finish, Claude will:
1. fetch every `url` and check it resolves to the source you named;
2. search the fetched text for your `evidence_quote` (verbatim match after whitespace/case normalisation);
3. resolve every DOI (Crossref) and arXiv id and compare title/authors/year;
4. send every failure back to YOU to fix or retract, and publish a per-agent scorecard
   (verified / fixed / retracted / fabricated).
So: never invent a citation, URL, DOI, quote or number. Prefer the canonical landing page
(journal, SSRN abstract page, arXiv abs page, Fed/BIS page, GitHub repo, blog post) over search-engine
or redirect links (no `vertexaisearch`, `google.com/url`, `bing.com` links). If you only saw a snippet,
say `read_level: "snippet"`. Rumours and folklore are welcome, but grade them honestly (grade E) and
link where you saw them.

## Output format (exactly this)
Your final answer must contain ONE fenced block tagged `jsonl`, one JSON object per line, then a short
Markdown section `## Top 10` (your ranking of the most promising NEW ideas net of costs, with one line of
reasoning each) and `## Gaps` (what you looked for and could not find).

Fields of each JSON object (all required; use "" or [] when unknown, never omit):
```
{"id": "<PREFIX>-001",
 "title": "short idea name",
 "category": one of ["order_flow","microstructure","event_macro","auction_supply","calendar_seasonality",
             "cross_asset","curve_rv","basis_repo","vol_options","positioning_flows","technical_indicator",
             "sentiment_text","alternative_data","ml_method","regime_filter","risk_execution","other"],
 "mechanism": "why it should work, 1-2 sentences",
 "signal_definition": "concrete causal formula/rule using only data known at t",
 "horizon_min": "e.g. 5-30 (or 'daily conditioner')",
 "instruments": ["ZN", "2s10s", ...],
 "trade_type": one of ["duration","curve","fly","basis","any","conditioner"],
 "data_needed": ["..."],
 "data_access": one of ["have_databento","databento_buy","free","paid_other","bloomberg","unknown"],
 "source_type": one of ["journal","working_paper","central_bank","preprint","book","blog","forum",
             "social","sell_side_public","podcast_video","repo","skill","vendor_doc","competition","other"],
 "source_title": "exact title", "authors": "as published", "year": 2024,
 "url": "canonical URL you actually opened",
 "doi_or_arxiv": "10.xxxx/... or arXiv:YYMM.NNNNN or ''",
 "evidence_quote": "<= 20 words copied VERBATIM from the page at url that supports the idea",
 "read_level": one of ["full","abstract","snippet"],
 "reported_effect": "numbers as stated by the source (t-stat, R2, bp, Sharpe), or 'none stated'",
 "evidence_grade": one of ["A","B","C","D","E"],
 "intraday_relevance": one of ["direct","transfer","speculative"],
 "costs_risks": "what could kill it: costs, capacity, crowding, data latency, regime",
 "novel": true/false}
```
Grades: A = peer-reviewed/central-bank study with UST or rates intraday evidence; B = rigorous study in
a related asset or horizon; C = working paper/preprint or careful practitioner write-up with numbers;
D = practitioner claim without numbers; E = rumour, folklore, forum/social post.
`intraday_relevance`: direct = tested on UST/rates at <= 60m; transfer = other asset or horizon;
speculative = untested idea.
`novel` = false if the idea is already in the KNOWN list below (still include it if you have NEW
evidence), true otherwise.

## KNOWN (already in our library; prioritise new ideas, don't re-list without new evidence)
Signed aggressor flow; book OFI (Cont-Kukanov-Stoikov); depth imbalance/microprice; cross-tenor flow
lead (TU/FV lead TY/US); large-trade detection; absorption; short-horizon reversal; 15-60m continuation;
intraday momentum (first half hour -> last half hour, Gao-Han-Li-Zhou; Baltussen et al.); ES/NQ, USDJPY,
Bund/Gilt, SOFR futures, oil lead-lag; futures-cash dislocation; ultra vs classic spread; macro-surprise
post-release continuation; pre-announcement drift (pre-FOMC, pre-08:30); auction concession/inverted-V;
refunding/Fed speakers; time-of-day profile; month-end index extension (16:00 ET strike since 2021);
roll-week dynamics; CME 15:00 settle; realized vol/MOVE/VIX conditioners; liquidity conditioners;
CFTC TFF positioning; PCA-residual curve/fly reversion; curve beta to level; curve momentum after data;
auction-tenor cheapening on curve; net basis/implied repo vs SOFR; CTD switch proximity; calendar
spread fair value.

## Quality bar
- Aim for 50-80 objects. Breadth matters, but every object must be real and checkable.
- `signal_definition` must be implementable and causal (no future data, no full-sample normalisation).
- Prefer sources from 2015-2026, but classics are fine.
- No hype: if a source claims a Sharpe of 5 with no costs, say so in `costs_risks`.
- Do not edit any files. Output only your final answer.
