# Round 4 addendum: the whole UST desk, deeper

`CONTRACT.md` and `CONTRACT_r3.md` still bind: schema, grades, verbatim quotes in the original language,
self-judgment fields, accountability. Every citation is fetched and checked by Claude, and every
failure comes back to you with your name on the scorecard. A retraction costs less than a fake source.
This addendum widens the scope and raises the depth bar.

## 1. What we can trade now (wider than before)
- US Treasury cash: on-the-run AND off-the-run notes and bonds (every CUSIP), bills, TIPS, STRIPS.
- CME Treasury futures: TU/ZT, 3Y/Z3N, FV/ZF, TY/ZN, TN, TWE, US/ZB, WN/UB, plus their options.
- STIR: 1M and 3M SOFR futures (SR1, SR3) and SOFR options, including mid-curves; 30-day Fed Funds
  futures (ZQ).
- Hedging and signal instruments: SOFR OIS swaps, swap spreads, invoice spreads, Treasury options.

Horizons: anything a UST desk can monetise. Intraday (1-60 min) is still the main target, but
daily, multi-day and multi-week trades are now welcome too, especially for cash RV, basis and STIR,
where the edge is often slower. Set the new field `horizon_class` on every object:
`"intraday"` (<= 1 session), `"daily"` (next 1-2 sessions), `"multiday"` (3-10 sessions),
`"weekly_plus"` (longer). Keep `horizon_min` as free text, e.g. "2-5 days".

New enum values (use them):
- `category`: `cash_rv` (CUSIP rich/cheap, on/off-the-run, fitted-curve residuals, STRIPS, TIPS vs
  nominals, bills), `stir_policy` (SOFR and Fed Funds futures and options, policy pricing, funding
  fixes), `swaps_spreads` (swap spreads, invoice spreads, asset swaps, SOFR-FF basis).
- `trade_type`: `cusip_rv` (bond vs bond or bond vs curve), `spread` (cross-market spread such as swap
  spread, invoice spread, SOFR-FF, TIPS breakeven), `stir` (SOFR/FF outright, calendar, pack, fly).

## 2. Depth bar: go past what we already have
`KNOWN_r4.md` lists the 355 verified ideas we already hold. An idea that only renames one of them is
worth nothing. To go deeper:
1. **Chase citations.** For each seminal work you know in your lane, open its reference list AND its
   "cited by" list (Google Scholar, Semantic Scholar, SSRN, RePEc/IDEAS, NBER), and look for
   2018-2026 work that refines, contradicts or extends it. Report the newer paper, not the classic.
2. **Hunt mechanical constraints.** The most reliable rates alpha comes from somebody who must trade:
   index rules, delivery rules, settlement and coupon calendars, Treasury and Fed operations (bill and
   coupon schedules, buybacks, SOMA reinvestment, RRP, SRF, TGA), bank balance-sheet dates, margin
   changes, regulatory deadlines, ETF/LETF/pension/insurer/GSE/foreign official flows. For each,
   ask: who is forced, when exactly, in which instrument, and what is the observable footprint?
3. **Ask what changed recently.** Market structure changed a lot in 2020-2026 (central clearing
   mandate, SOFR transition, QT and its end, buybacks, eSLR changes, 20y/ultra issuance, Fed standing
   facilities, stablecoin bill demand, the basis-trade boom). Ideas that rely on these are less likely
   to be crowded.
4. **Read the desk sources too.** Public sell-side research, exchange education pages (CME, ICE),
   Fed/Treasury/OFR/TBAC documents, trade press, Substack newsletters, X threads by rates traders,
   podcasts and conference talks. Gossip and "what desks are saying" are welcome as grade E.
5. **State numbers.** When a source gives an effect size, copy it into `reported_effect`.

## 3. Quantity and honesty
- 50-80 objects per brief. Breadth matters, but each one must be real and checkable.
- At most 3 ideas per URL, and no more than 5 ideas from any one site.
- Self-judge every idea honestly (round-3 fields). Claude re-scores everything.
- Every round ends with a cross-review: the other three researchers will read and critique your
  ideas, and you will critique theirs. Weak reasoning will be visible.

## 4. CURRENT DATA (for `testable_now`)
Same as `CONTRACT_r3.md` section 3: CME Treasury futures 1-second data 2025-08..2026-11 (front
contract, 07:00-16:59 ET), Yahoo daily/hourly cross-asset, Treasury auction results 2018+, public event
calendars. Also free: Treasury Fiscal Data (DTS, auctions, buybacks, debt to the penny), NY Fed
reference rates (SOFR, EFFR, TGCR, BGCR, volumes and percentiles), NY Fed operations (RRP, SRF,
SOMA holdings), FRED. NOT available now: cash bond prices, SOFR/FF futures prices, swaps, options,
CTD/DV01, trade-by-trade flow (we may buy some of these; say in `data_needed` exactly what is needed).

## Output
One ```jsonl block (round-3 fields plus `horizon_class`), then `## Top 10`, `## Gaps`, and
`## Where I searched` (sites, languages, search terms and rough counts; this is audited).
