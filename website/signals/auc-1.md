# Treasury auction price pressure `AUC-1`

Macro events › Treasury supply (auctions) &nbsp;·&nbsp;
<span class="badge watch">watch</span> AUC-1 &nbsp; <span class="badge rejected">rejected</span> AUC-1b
&nbsp;·&nbsp; Book B (intraday, hours) &nbsp;·&nbsp; ZF, ZN, ZB, UB &nbsp;·&nbsp; updated 2026-11-30

!!! abstract "In one sentence"
    Treasury futures did cheapen into coupon auctions and recover after them, as the New York Fed
    found in cash bonds, by about 0.44 bp of yield per auction in 2010-2018 (t = 3.0); but that
    is about the cost of trading it twice, and the best improved version **lost money on the
    one-time holdout (Aug 2024 - Nov 2026): the effect is gone.**

!!! info "How to read this page"
    Sections 1-5 are the **pre-registration**, fixed before any auction-day return was computed
    (dated amendments are listed in `README.md`). Sections 6-10 are the results of four
    independent studies (Codex, Grok, Gemini, Claude), which agree to the third decimal, then the
    follow-up design AUC-1b and its single holdout run. The
    [notebook](../notebooks/07_auc1_auction_pressure.ipynb) recomputes every number.

## 1. The idea

The US Treasury sells new 2- to 30-year securities at monthly auctions; bids close at 13:00 ET
and the results come out a few minutes later. The supply is announced days ahead, yet it moves
prices: dealers, who buy a large share of each auction and have limited balance sheet, sell or
hedge in the hours before the close and buy back once they know their allotment.

Fleming, Liu and Nguyen (Federal Reserve Bank of New York Staff Report 1188, 2026) measure this
minute by minute over 33 years (1991-2024) of interdealer cash Treasury trading: yields rise in the
180 minutes before the close and fall in the 180 minutes after the results, 0.7-1.2 bp of yield
in total (0.3-0.9 bp since 2015). The pattern is absent on matched days without an auction, and net
order flow (selling before, buying after) explains most of it.

The question for us: do Treasury **futures** show the same inverted V, and is it big enough to pay
for crossing the bid-offer twice?

## 2. Data in

| Input | Source | Known at |
|---|---|---|
| Auction calendar: date, tenor, closing time, new issue or reopening, size | Treasury FiscalData (TreasuryDirect for auctions FiscalData has not yet published) | days before the auction |
| Auction results and awards by bidder class | same | after the results (used only from close + 5 min) |
| FOMC statement and minutes days | Federal Reserve calendar pages | in advance |
| Front-contract 1-second trade bars, 09:45-16:30 ET | Databento CME Globex (study extract, holdout removed) | bar start + 1 s |
| Tick size by contract and date | Databento definitions | static |
| Quotes (bid/offer, for the cost check) | Databento bbo-1s, from 2025-11-30 | at `ts_recv` |

## 3. Step by step

!!! example "Recipe (pre-registered, `research/signals/AUC-1/README.md`)"
    1. **Auctions.** Nominal fixed-coupon note and bond auctions closing at 13:00 ET. Excluded:
       FOMC statement days, early-close sessions, degraded data days, contingency test auctions.
    2. **Future.** 5-year → ZF, 7- and 10-year → ZN, 20-year → ZB, 30-year → UB (2- and 3-year on
       ZT were tested separately: their cost alone exceeds the effect).
    3. **Pre-leg.** Sell one unit of duration risk at the first trade from 10:00:00 ET; buy it back
       at the last trade before 12:59:00.
    4. **Post-leg.** Buy one unit at the first trade from 13:05:00 (results are public by then);
       sell at the last trade before 16:05:00.
    5. **P&L.** Price change of each leg in basis points divided by the contract's duration
       (ZF 4.1, ZN 6.3, ZB 13.5, UB 18.5), so every tenor is measured in basis points of yield.
    6. **Costs.** One tick plus USD 2.50 per leg at that day's price.

### One auction, worked by hand

30-year bond, 9 February 2012, on UB (one of the best days, chosen to show the mechanics; the median
auction earns nothing):

| Step | Value |
|---|---|
| A: first trade from 10:00:00 (sell) | 153.90625 |
| B: last trade before 12:59:00 (buy back) | 152.96875 → pre-leg −60.91 price bps |
| C: first trade from 13:05:00 (buy) | 153.21875 |
| D: last trade before 16:05:00 (sell) | 153.75000 → post-leg +34.67 price bps |
| gross = (60.91 + 34.67) / 18.5 | +5.17 bp of yield |
| cost = two round trips | 0.24 bp |
| **net** | **+4.93 bp** |

## 4. The decision

A calendar rule, no forecast: on every eligible auction day, short the matching future from 10:00
to 12:59 ET and buy it from 13:05 to 16:05 ET. **Decision: do not trade it.** The effect exists but
is about the size of the cost.

## 5. Costs and execution

Two round trips per auction: about 0.39 bp of yield on average (ZF 0.42, ZN 0.46, ZB 0.35, UB
0.24; ZT 0.87 before its tick halved in December 2018). The holdout replay against real UB quotes (48
auctions since 2025-11-30) found a quoted spread of 1.01 ticks on average (maximum 1.25): the
one-tick cost model is accurate.

## 6. Results

Primary set (5-, 7-, 10-, 20-, 30-year auctions), yield-equivalent bp per auction; the four studies
agree to the third decimal:

| Window | Dates | Auctions | Gross (t) | Cost | Net (t) | Pre-leg | Post-leg |
|---|---|---|---|---|---|---|---|
| Development | 2010-06 to 2018-12 | 386 | **+0.441 (3.02)** | 0.391 | +0.051 (0.35) | +0.170 | +0.272 |
| Validation | 2019-01 to 2024-07 | 317 | +0.299 (1.62) | 0.393 | −0.094 (−0.51) | +0.276 | +0.023 |

**The average auction day.** Yields (yield-equivalent change since 10:00) rise into the 13:00
close and fall after the result: the inverted V, in futures. On matched control days without an
auction the shape is the mirror image. The gap between the two is large (+0.78 bp, t = 4.8), but a
trader earns the auction-day line, not the gap.

![Average auction-day path versus control days](../figures/auc-1/claude/path_auc1.png)

![Cumulative gross and net P&L of the pre-registered rule](../figures/auc-1/claude/cum_net_auc1.png)

## 7. Robustness

=== "By tenor"

    | Tenor → contract | Dev gross (t) | Dev net | Val gross (t) | Val net |
    |---|---|---|---|---|
    | 5-year → ZF | +0.585 (1.85) | +0.165 | +0.840 (2.10) | +0.404 |
    | 7-year → ZN | +0.020 (0.12) | −0.436 | −0.157 (−0.49) | −0.626 |
    | 10-year → ZN | +0.573 (1.67) | +0.117 | +0.295 (0.68) | −0.172 |
    | 20-year → ZB | (none before 2020) | | +0.205 (0.77) | −0.151 |
    | 30-year → UB | +0.584 (2.30) | +0.346 | +0.335 (0.51) | +0.111 |

    The 7-year shows nothing in either window; 72% of 7-year auctions fall in the last days of the
    month, when index-extension buying lifts duration.

=== "Over time"

    | Period | Auctions | Gross | Net |
    |---|---|---|---|
    | 2010-2014 | 196 | +0.660 (t 2.78) | +0.270 |
    | 2015-2018 | 190 | +0.215 (t 1.29) | −0.176 |
    | 2019-2024-07 | 317 | +0.299 (t 1.62) | −0.094 |

    The effect halves after 2014, as SR 1188 finds in cash.

=== "Minutes days and costs"

    | Check | Dev net (t) | Val net (t) |
    |---|---|---|
    | without FOMC-minutes days | −0.060 (−0.40) | −0.121 (−0.65) |
    | costs at 1.5 ticks | −0.115 (−0.78) | −0.262 (−1.42) |

    The 22 development auctions on FOMC-minutes days (minutes at 14:00, inside the post-leg)
    averaged +2.3 bp gross and carry the entire development net.

=== "Spillover"

    10-year auctions move the long end too (as SR 1188 table 4 finds for intermediate tenors):

    | 10-year auctions traded on | Dev gross (t) | Dev net | Val net |
    |---|---|---|---|
    | ZF | +0.843 (2.54) | +0.421 | −0.078 |
    | ZB | +0.628 (2.10) | +0.280 | +0.263 |
    | UB | +0.885 (2.86) | +0.648 | +0.382 |

=== "Multiple testing"

    The secondary family (8 tenor-contract maps × 3 leg choices × 4 window lengths × 3 post-leg
    starts = 224 distinct cells, plus 4 conditioners on dealer share, concession size and auction
    size) has no positive cell after Holm; every Holm-significant cell is a loss on 2- and
    3-year auctions traded in ZT. Deflated Sharpe of the best cell: about 1e-8.

## 8. Kill criteria (AUC-1)

| # | Criterion | Outcome |
|---|---|---|
| 1 | Development net ≤ 0 or t < 2 | **fires**: +0.051, t 0.35 |
| 2 | Validation net ≤ 0 | **fires**: −0.094 |
| 3 | Control days show ≥ half the effect with t ≥ 2 | does not fire: control days −0.33 |
| 4 | Post-leg entry at +15 min loses > 75% | no flag: 53% lost |
| — | Existence: development gross > 0 with t ≥ 2 | passes → status `watch` |

## AUC-1b: the improved design and the holdout

In round 2 each researcher proposed one improved design, chosen on development data only, with a
gate fixed beforehand: development net t ≥ 2.5 and a positive validation net.

| Proposer | Design | Dev net (t) | Val net (t) | Gate |
|---|---|---|---|---|
| Gemini | 5/10/20/30-year auctions all on UB; short 10:00-12:59, long 13:05-13:55 | +0.382 (2.79) | +0.347 (2.17) | pass, **chosen** |
| Codex | 10-year reopenings on UB; long 13:05-13:30 | +0.336 (2.66) | +0.072 (0.44) | pass (51 auctions) |
| Claude | 10/20/30-year auctions on UB; both full legs | +0.419 (1.88) | +0.356 (1.40) | fail |
| Grok | 10/30-year auctions on UB; long 13:05-14:05 | +0.209 (2.03) | −0.075 (−0.52) | fail |

Gemini's design uses UB for every auction because UB has the lowest cost per basis point of yield,
and it exits before the 14:00 minutes release. Claude reproduced it with independent code
(development +0.346, t 2.53; validation +0.369, t 2.28). Its pre-registration (`AUC-1b.md`) and the
holdout script were committed before the holdout was read.

![AUC-1b in development and validation (Gemini)](../figures/auc-1/gemini/fig4_auc1b_proposal.png)

**The holdout, run once:** 109 auctions, 2024-08-01 to 2026-11-20.

| | Auctions | Gross (t) | Cost | Net (t) |
|---|---|---|---|---|
| All | 109 | +0.028 (0.12) | 0.309 | **−0.281 (−1.25)** |
| Without minutes days | 91 | +0.050 (0.24) | 0.308 | −0.259 (−1.27) |
| Costs at 1.5 ticks | 109 | | | −0.424 (−1.89) |
| Control days | 109 | +0.195 | | auction minus control −0.167 |

![AUC-1b on the holdout](../figures/auc-1/holdout_auc1b.png)

Kills 1 (net ≤ 0), 3 (net without minutes days ≤ 0), 4 (auction minus control ≤ 0) and 5 (net at
1.5 ticks ≤ 0) fire: **AUC-1b is rejected.** Every holdout year is negative. The cost model was
right (quoted UB spread 1.01 ticks); what disappeared is the gross effect. That fits SR 1188's own
finding that non-dealer buyers now absorb more of each auction.

## Desk view: P&L at the desk's execution cost

The same trades re-priced at the desk's realized execution cost (all-in; its parameters are private), at the decision size of USD 3k DV01 per order. Gross is before any cost, net after the desk cost; bp of yield an auction; USD per USD 3k DV01 of risk. Source: `research/signals/AUC-1/desk_cost_decision.json` written by `desk_view_auc1.py`. Results at other sizes stay private.

**Primary**

| window | trades | gross bp (t) | net bp (t) | net hit rate | net annual Sharpe | net USD an auction | net USD a year |
|---|---|---|---|---|---|---|---|
| development | 386 | +0.441 (3.02) | +0.343 (2.34) | 56% | 0.80 | +1,028 | +46,428 |
| validation | 317 | +0.299 (1.62) | +0.207 (1.12) | 53% | 0.51 | +621 | +35,531 |

## 9. How we got here

1. **Pre-registration** and holdout declaration before any result; study extract with the holdout
   physically removed (and without the GK-112 holdout's 08:30 windows).
2. **Round 1**: four independent studies at maximum reasoning effort; identical primary numbers.
3. **Review** (`review_r1.md`): seven shared conventions; Codex found a gap in the auction calendar
   (FRN auctions missing), Gemini a USD 25 million test auction; both fixed.
4. **Round 2**: each study re-ran and proposed one design (171 variants searched in total).
5. **AUC-1b**: Gemini's design, reproduced, pre-registered, run once on the holdout: rejected.

| Researcher | Best contribution |
|---|---|
| Codex | the strictest inference: HAC intervals, paired control days with clustered dates, 36.5 million corrupted inputs in the causal check; found the FRN calendar gap |
| Gemini | the sharpest insights: minutes days carry the development net, the rebound became fast, the closest contract wins; designed AUC-1b |
| Grok | the most disciplined reading: refused to oversell `watch`, split the 2015 exchange-feed change, audited fills and contracts |
| Claude | pre-registration, extract, review, independent reproduction of AUC-1b, the holdout run |

Every study, the review and the final summary:
[research/signals/AUC-1](https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/AUC-1);
every variant tried is in the [trials log](../research/trials.md).

## 10. Reproduce

- **Notebook:** [07 · AUC-1 walk-through](../notebooks/07_auc1_auction_pressure.ipynb).
- **Commands** (need the local Databento data, which is not published):

```bash
uv run --locked python scripts/fetch_calendars.py
uv run --locked python scripts/study_extract_auc1.py
uv run --locked python research/signals/AUC-1/claude/study.py
uv run --locked python research/signals/AUC-1/holdout_auc1b.py
```
