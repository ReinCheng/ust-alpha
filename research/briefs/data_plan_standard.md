ROLE: data engineer and research lead. The same brief goes to Codex, Grok and Gemini; Claude will
compare your plans and decide. Read-only: do not edit files or run commands that change anything.
Answer in English, at most about 1,500 words, in one pass.

CONTEXT (attached): `research/data_quotes/STANDARD_FREE.md` is what the Databento Standard plan gives
us at $0 (probed by Claude today), `docs/DATA.md` and `docs/archive/DATA_STRATEGY.md` describe what we hold
and the earlier purchase plan, and `research/archive/briefs_generated/data_plan_ideas_tier12.csv` lists our
394 tier-1 and tier-2 ideas by holding-period book (A intraday 5-60m ... E weeks+, F conditioners)
with the data each needs.

HARD CONSTRAINT FROM THE USER: no money beyond the $199 Standard subscription. Only data that quotes
$0 under Standard. No other vendor purchases. Personal-use licence.

QUESTIONS (answer each, numbered):
1. The free download set. Exactly which datasets, schemas, symbol sets (parent vs continuous vs
   specific expiries) and date windows to pull first, with sizes, so that we capture as much useful
   history as Standard allows. Say what to skip (e.g. full mbp-1 for SR3 spreads is 1.7 TB) and why.
2. The rolling windows. L1 is free only for the last 12 months and depth for the last month. Design
   the monthly accumulation job (what to pull every month, what to aggregate and keep, what to
   discard after aggregation, e.g. reduce mbp-10/mbo to 1-second or 1-minute features), and how many
   months of each we will have by mid-2027.
3. What this unlocks. For each book (A-F), which tier-1/2 ideas become testable on free data, which
   stay blocked (no cash bonds, repo, swaps, non-CME venues, pre-2025-11 L1), and the best free
   proxies for blocked ones (e.g. invoice spreads need swaps: is there a CME-only proxy? options
   statistics give settlement per strike since 2010: can we build an implied-vol history? SR3/ZQ
   settlements give policy paths since 2018).
4. Pitfalls specific to these schemas: ohlcv bars are built from trades only (no bar if no trade),
   stamps at interval start, statistics record types and publication times (settlement is
   available after the close, so it cannot be used intraday), definitions for rolls and
   deliverables, continuous-symbol roll rules, session boundaries, size of options definitions, and
   anything you know from Databento documentation (cite the doc URL).
5. Your top 10 downloads by research value per GB, and your top 5 free derived datasets to build.

Be concrete (symbols, schemas, windows, GB). State uncertainty. Cite Databento or CME docs with URLs
where you rely on them.
