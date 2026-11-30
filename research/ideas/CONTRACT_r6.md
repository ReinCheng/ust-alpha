# Round 6 addendum: what hedge-fund pods trade in rates

`CONTRACT.md`, `CONTRACT_r3.md` and `CONTRACT_r4.md` still bind: schema, grades, verbatim quotes in
the original language, round-3 self-judgment fields, `horizon_class`, accountability. Every citation
is fetched and checked by Claude; failures come back to you with your name on the scorecard.

Round 6 is one question, sent word for word to all four researchers (Codex, Grok, Gemini, Claude):
**what strategies do the well-known multi-manager platforms and rates funds run in US Treasuries,
Treasury futures, SOFR / Fed Funds and the rest of rates, as far as public sources show?**

## 1. Two new fields (required in round 6)
```
"pod_firms": ["Citadel", "Millennium", ...]   firms the SOURCE ties to this strategy; [] if the
                                               source only says "pods", "RV funds", "multi-managers"
"attribution": one of
   "documented"  the firm itself, a regulator, a court record or an official filing says it
   "reported"    named-firm reporting by mainstream financial press (Bloomberg, FT, WSJ, Reuters,
                 Risk.net, Institutional Investor, Hedge Fund Alert, Nikkei, Caixin, ...)
   "hearsay"     forum, social post, interview-prep site, job ad, anonymous "people familiar"
   "inferred"    the author infers it from public data (CFTC, OFR, Fed, Form PF aggregates, 13F)
                 or describes pods in general without a firm
```
`pod_firms` names what the source says, never your guess. If you think a firm runs it but the
source does not say so, leave the firm out and say so in `self_reasoning`.

## 2. Public sources only
- Use only what anyone can read: articles, papers, official documents, podcasts and talks, posts and
  threads, job ads, books. Paywalled press is fine at `read_level: "snippet"` (headline and the public
  standfirst); never use bypass sites, leaked decks, investor letters that were not published by the
  firm, or anything that looks like confidential or non-public information.
- The subject is strategies and market structure, not people: name a portfolio manager only when
  the source does and it matters for the strategy; nothing about anyone's private life or pay.

## 3. Output (one answer)
1. One ```jsonl block, 40-80 objects, the round-3 fields plus `horizon_class`, `pod_firms` and
   `attribution`. A strategy you already find in KNOWN still belongs here when the source ties it to
   pods (set `novel: false` and name the KNOWN title in `self_reasoning`); what we lack is the
   evidence of who runs what, at what size, and how it ends.
2. `## Pod strategy map`: a table, one row per firm or fund type you found evidence for, with the
   strategies, instruments, typical holding period and the ids of your objects that support the row.
3. `## Footprints we can observe`: for each major pod strategy, what public or purchasable data shows
   it building, crowding or unwinding (CFTC TFF, CME open interest and large-trader data, OFR hedge
   fund monitor, Form PF statistics, sponsored repo volumes, swap-spread and basis moves, auction
   allotments...), and the dated episodes (e.g. March 2020, March 2023, April 2025) with sources.
4. `## Top 10`, `## Gaps`, `## Where I searched` (sites, languages, search terms, rough counts;
   audited).
