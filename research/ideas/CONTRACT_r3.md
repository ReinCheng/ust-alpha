# Round 3 addendum: global, multilingual idea hunt with self-judgment

Everything in `CONTRACT.md` still binds (schema, grades, accountability, verbatim quotes, no invented
sources). This addendum changes three things.

## 1. Where to look: the whole internet, in every language
Rounds 1-2 were mostly English papers and English practitioner sources. Round 3 is about the places
traders actually talk: forums, community Q&A, chat-board threads, blogs, newsletters, X posts, video
and podcast notes, broker research that is posted publicly, strategy-sharing platforms, and
competition write-ups, in ANY language. Ideas from other markets are welcome when they transfer to
US Treasury futures (e.g. China T/TF/TS/TL treasury futures, JGB futures, Korean KTB futures, Bund /
Bobl / Schatz, BTP, Gilt, Brazil DI1, Mexican M-bono, Indian G-sec, Australian XT/YT, Canadian CGB,
STIR futures anywhere, and equity-index or FX intraday ideas whose mechanism also exists in rates).
Say how it transfers in `mechanism`.

## 2. Extra fields (all required in round 3)
```
"source_language": ISO 639-1 code of the page ("en","zh","ja","ko","ru","de","fr","es","pt","it",...),
"evidence_quote": VERBATIM from the page, in the page's ORIGINAL language (do not translate it),
"quote_en": your English translation of evidence_quote ("" if the page is English),
"self_plausibility": 1-5  (would this survive costs on UST futures at 5-30m? 5 = very likely),
"self_novelty": 1-5       (5 = nothing like it in KNOWN; 1 = a relabel of a KNOWN idea),
"self_verdict": "keep" | "maybe" | "drop",
"self_reasoning": "your own critical judgment in 1-3 sentences: is the mechanism real, what kills it,
                   is it a known idea in disguise, does the source deserve trust",
"testable_now": true/false  (can it be sanity-checked with the CURRENT DATA below?),
"quick_test": "if testable_now: the simplest causal test on CURRENT DATA (what to compute, what
               result would support / kill it). Else: the minimum extra data needed."
```
Judge honestly. Include ideas you would drop if they are interesting enough to record, and mark them
`drop` with the reason: a reasoned rejection is useful. Do not inflate scores; Claude re-scores
everything and the scorecard compares your scores with Claude's.

## 3. CURRENT DATA (what `testable_now` refers to)
- CME Treasury futures ZT, ZF, ZN, TN, ZB, UB, front contract only, 2025-08-01 to 2026-11-20 (339 days),
  07:00-16:59 ET only: 1-second OHLCV; 1-second top of book (bid/ask px and size, last trade px/size/
  aggressor side, which covers only ~10-15% of volume); daily statistics (settlement, open interest).
  Derived 1-minute panel with mid, spread, OFI, trade imbalance, book imbalance, microprice, RV, jumps.
- Yahoo: daily history for any Yahoo symbol (ES=F, CL=F, ^VIX, ^MOVE, JPY=X, TLT, HYG, ...); hourly for
  the last 2 years; 1-minute for the last 30 days.
- US Treasury auction announcements and results 2018 onward (sizes, high yield, bid-to-cover, bidder
  shares, timestamps).
- Public calendars we can reconstruct: FOMC dates and times, BLS/BEA release schedule, CME expiries.
NOT available now: trade-by-trade flow, depth beyond level 1, cash bonds, 3Y/20Y futures, SOFR futures,
Bund, consensus forecasts, CTD/DV01, anything before 2025-08.

## Output
Same as CONTRACT.md: one ```jsonl block (round-3 fields included), then `## Top 10` and `## Gaps`,
plus a short `## Languages and communities covered` section listing where you searched and roughly
how many sources you read in each (be honest; this is audited).
