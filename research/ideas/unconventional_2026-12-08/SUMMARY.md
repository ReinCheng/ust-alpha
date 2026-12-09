# Unconventional-source scout: summary (2026-12-08)

**Why:** the owner asked for practitioner methods that live in videos, forums, scripts and
Chinese-language sources rather than in papers.

**Channels used:**
- Four Claude scouts read public pages only: no account, no paywall, no consent clicks.
- They computed no returns.
- Every claim they report is the source's own and is unverified.

**Reports:**
- [`video_podcast.md`](video_podcast.md)
- [`tradingview_scripts.md`](tradingview_scripts.md)
- [`forums_newsletters.md`](forums_newsletters.md)
- [`chinese_sources.md`](chinese_sources.md)

## What the channels gave

**Video and podcast**
- Most Treasury-futures traders read the order book by eye: DOM, icebergs, big-print alerts.
- That needs depth data before 2025, which we do not hold.
- YouTube transcripts could not be fetched, so only titles, descriptions and chapters were read.
- Top Traders Unplugged publishes full transcripts.

**TradingView**
- Only one strategy sits under the ZN1! tag.
- The popular futures scripts map onto rules the repo already rejected: opening range, initial
  balance, VWAP, value area, sweeps, swing breaks, COT, ML classifiers.
- Pine code is not visible to a fetcher, so the rules come from the authors' descriptions.

**Forums and newsletters**
- Reddit, NexusFi and CME refused automated reads, so those rest on search snippets.
- Most ideas found are already tested: month-end, auctions, the close, the roll, CTAs, seasonals.

**Chinese sources**
- The usable rules come from broker and futures-house quant notes on CGB futures.
- 雪球, 知乎 and B站 had nothing on bond futures readable without login.
- Several mechanisms do not transfer to CME: price limits, the lunch break, cash trading after
  the futures close, daily seat disclosure.

## Ranked candidates and where they went

| rank | card | idea | source | novelty | batch |
|---|---|---|---|---|---|
| 1 | TAILREV-1 | 2-of-3-day tail-reversal shape, held next RTH | CICC (chinese A1) | new rule | 36 |
| 2 | ONINV-1 | overnight entirely one side of settlement → fade to settlement | TradingView §4 | new conditioner on S15 | 36 |
| 3 | OPENVOL-1 | volume shock at a regional session open → follow 60 min | Crabel, TTU152 (video V3) | new | 36 |
| 4 | SMT-1 | ZN swing not confirmed by ZB/ZF → fade, or curve trade | TradingView §1 | new | 36 |
| 5 | SETLVL-1 | prior settlement as overnight magnet / break level | Topstep, Crudele (video V1) | new level for PAT-2 L | 36 |
| 6 | RELBRK-1 | release-minute break of prior-session low → follow | PAT-2 screen E lead | results-informed | 36 |
| 7 | FVG-1 | ICT silver-bullet fair value gap retest | TradingView §2 | new family, low prior | 36 |
| 8 | NBTIME-1 | CTD net-basis MA cross times the outright | 东证 / 银河 (chinese A2) | new predictor | 37 |
| 9 | OISHOCK-1 | non-news opening volume shock held 1-5 days | 国泰海通 (chinese A4) | new horizon | 37 |
| 10 | OIACC-1 | price and OI accelerating together | 国泰君安 (chinese A5) | new | 37 |
| 11 | ROLLPRES-1 | roll-spread pressure predicts the outright | 国信 (chinese A3) | new, low power | 37 |
| 12 | XRUN8-1 | 8-day run above SMA5, first close back through | TradingView §5 | new exact rule | 37 |
| 13 | TDM10-1 | trading days 10-12 every month | Kaeppel (forums M3) | extends COUPON15-1 | 37 |

## Not taken now, with reasons

**Need data we do not hold** (owner decision; downloads need permission):
- DTSPAY-1 needs DTS Table IV withheld taxes before 2023.
- ISSLOCK-1 needs an SEC EDGAR daily index of 424B2/FWP filings.
- BPR-1 needs CFTC Bank Participation Report history.
- Sentiment surveys (JPM client survey and others) are paid.
- JGB auction results (forums M13).

**Need depth or order-book data:**
- big-print alerts;
- absorption levels;
- the CICC 30-second footprint imbalance (chinese A6), whose OFI-1 family is already weak at
  desk cost.

**Already tested or decayed:**
- Crabel's 8-tick open rule (Crabel says it has decayed);
- the Treasury leader-laggard trade (STIRLEAD-1 found the lag gone within a minute);
- Asia dip-buying (SEAS-2c);
- month-end, auctions, the close, the roll, CTA levels and seasonals.

**For the owner to watch by hand:** Kevin Davey's TY algorithm video. Its description says the
rules are in the video.
