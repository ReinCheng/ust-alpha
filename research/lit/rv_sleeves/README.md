# Relative-value sleeve cards (one cost)

Literature cards for the "RV with one cost" workstream in `research/STRATEGY_2026-12-07.md` (WS4),
for the book (`research/BOOK_2026-12-07.md`).

- `grok/cards.md`, `grok/sources.md` (Grok 4.7, 2026-12-07): five cards. RV-A listed Treasury
  inter-commodity spreads (FYT 5s10s, NOB 10s30s, TUT, BOB) as one-order tickets; RV-B mean
  reversion of those spreads; RV-C trading only the rich or cheap leg of a 2s5s10s fly; RV-D ZN
  against a fitted value from ZT, ZF, ZB and SR3; RV-E invoice or Eris packages. The only measured
  post-2010 effect is this desk's CRV-1 (+0.045 yield bp gross, rejected), smaller than one spread
  tick. Grok's recommendation: measure the quoted width, size at the touch and the inside-tick fill
  share of FYT and then NOB by hour before any return rule; register no return sleeve until that
  width is a number below the gross edge.

Claude's reading (2026-12-07): agreed. The ICS spread instruments are not in the audited archive
(`docs/DATA.md`), so RV-A needs a Databento quote for spread `bbo-1s` or `mbp-1`, and that is an
owner decision on data spend. Until then the RV workstream is parked; RV-C and RV-D are not
registered (FLY-1 and CRV-1 already failed; no measured cross-tenor lead at minutes).
