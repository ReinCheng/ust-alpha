# Round 5: cross-review and build-on

You are one of four researchers (Codex, Grok, Gemini, Claude). The attached packet lists every
verified idea from the OTHER three. Your job has two parts.

## Part 0: re-tag your own earlier entries by holding period
Rounds 1-3 asked for 5-30 minute signals only, so slower trades were often written as "daily
conditioner". The desk now also runs slower books (overnight to weeks: cash RV, basis, swap spreads,
STIR). The brief lists your own entries that are currently filed as conditioners. For each, one line
inside a fenced block tagged `retag`:
```
<id>|<conditioner|intraday|daily|multiday|weekly_plus>|<new horizon_min, e.g. "2-5 days", or ->|<why>
```
Keep `conditioner` when the idea really only gates or sizes other trades. Re-tag when the idea is a
trade in its own right with a longer holding period.

## Part 1: review every idea in the packet
For each id, one line inside a fenced block tagged `review`:
```
<id>|<K|M|D>|<dup_of id or ->|<reason>
```
- K = keep (worth testing on a UST desk), M = maybe, D = drop.
- dup_of = the id (from the packet or from your own earlier ideas) that this idea duplicates, else `-`.
- reason: required for D and for duplicates; optional but welcome for K/M. One line, concrete:
  what kills it (costs, data, causality, crowding, wrong mechanism), or why it is better than it looks.
- Judge as a sceptical rates PM would: is the mechanism real, is it causal, can it pay costs on the
  stated horizon, is it a known idea relabelled? Do not be polite. Do not keep everything.
- Review EVERY id. Missing ids are counted as not reviewed on your scorecard.

## Part 2: build on what you read (new ideas)
Reading the others' lists should suggest ideas none of us has: combinations, conditioners that fix a
weak idea, the same mechanism in another instrument (cash, futures, SOFR, Fed Funds, swaps), or the
missing other side of a trade. Output 15-30 NEW objects in one ```jsonl block, with your usual prefix
and numbering (stated in the brief), following CONTRACT.md + CONTRACT_r3.md + CONTRACT_r4.md, with real
verified citations as always (Claude checks every one). In `self_reasoning`, name the ids it builds on.

## Output
1. ```retag block (Part 0); 2. ```review block (Part 1); 3. ```jsonl block (Part 2); 4. `## Best 15 overall` - your ranking of the 15
most promising ideas from ALL researchers including yourself, one line each.
