# Video and podcast scout: Treasury futures methods practitioners describe (2026-12-08)

Scout: Claude (Opus), web search and web fetch only, public pages only. No logins, no paywalls,
no consent clicks, no downloads. No returns were computed. Every trader claim below is the
trader's own and is **unverified**.

## How this was searched, and its limits

- YouTube watch pages could not be read (the fetcher gets only the page frame). Video facts here
  come from search-result snippets, the YouTube oEmbed title/channel record, and the public
  description and chapter pages at videohighlight.com. Transcript sites (summarize.tech,
  youtubetotranscript, youtubesummary) refused or failed. So for most videos we know the title,
  description and chapters, not the spoken rules.
- Podcasts were better. Top Traders Unplugged publishes full transcripts, and one Substack write-up
  of a second interview was public. Chat With Traders, In The Harbor, The Sound Trader and
  Optimus Futures publish show notes only.
- Searches run (with variations): ZN futures trading strategy; treasury futures day trading; bond
  futures order flow / footprint; ZB scalping; TY market profile / volume profile; treasury
  auction trading; trading CPI with treasury futures; SOFR futures trading strategy / packs;
  bond futures opening range; rates trader interview; Chat With Traders, Futures Radio, Top
  Traders Unplugged, Odd Lots, Macro Hive, Flirting with Models, Better System Trader, Trading
  Nut, Sound Trader, Bookmap Trading Depth, Jigsaw, Axia, Orderflows, Topstep, tastylive, Kevin
  Davey, Linda Raschke, Larry Williams, Mark Fisher (ACD), Toby Crabel.
- Overall finding: practitioner video and podcast content on Treasury futures is mostly
  **discretionary order-book reading** (DOM, icebergs, size alerts). That needs depth data we
  do not hold before 2025. Mechanical, Treasury-specific rules are rare. Macro podcasts (Odd
  Lots, Macro Hive, Bloomberg) discuss Treasury plumbing, not intraday rules. **No SOFR-specific
  practitioner trading rule was found**: only CME product education.

Repo checks used for the novelty verdicts: `research/trials.csv`, `research/signals/L0/batch_*.md`
(notably `batch_2026-12-07_ta2.md`, TA wave 2 = `research/lit/technical_analysis/grok/wave2.md`
W01-W45), `research/lit/technical_analysis/catalogue.md`,
`research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md`,
`research/signals/PAT-2/README.md`, and `research/ideas/catalog.csv`.

---

## Usable methods (ranked by how testable and how new they are)

### V1. Prior settlement as a magnet for overnight extremes; follow a break through it

- **Source.** "Topstep Moment of the Week: trade settlements like a pro", Topstep, with Anthony
  Crudele (ex-CBOT pit trader, Futures Radio host) and coach Dan Hodgman, 30-year bond (ZB),
  dated 2019-07-30. URL: https://e.topstep.com/moment-of-the-week-trade-settlements-like-a-pro
  (the page now returns 404; the summary text and date come from the search index).
- **What the trader does.** Uses the prior daily settlement as a level. The stated takeaway:
  settles "tend to act as a magnet for overnight extremes, but when it breaks through, look out."
- **Candidate rule.**
  - Instrument: ZB (as in the source); ZN, ZF, UB to replicate.
  - Level: the prior session's CME settlement S (known at about 15:00 New York; our daily
    settlements file).
  - Clock: Globex session 18:00 to 08:19 New York (the "overnight"), and as a sensitivity the RTH
    session to 14:55.
  - Magnet arm: the first time price comes within one tick of S from one side after 18:00, fade
    it (sell if approaching from below). Stop 3 ticks beyond S. Target 6 ticks. Time stop 60
    minutes.
  - Break arm: if price then trades 3 ticks through S, follow (buy if through from below). Stop
    back at S. Target 6 ticks. Time stop 60 minutes.
  - Diagnostic first (Osler style, as PAT-2 part L1): bounce rate and the distance of overnight
    highs/lows from S, against random levels drawn from the same price range.
- **Trader's claim.** Unverified; no statistics given.
- **Data.** 1-minute bars and daily settlements: **held**.
- **Closest repo tests.** PAT-2 part L tests round numbers and prior session/week/overnight
  highs and lows, **not the prior settlement as a level**. SETMOM-1 and SETREV-1 test the push
  into the 15:00 settle (rejected). GAP-1 fades the weekend gap (rejected). S15 fades the gap
  versus the prior 15:00 close. W42 (Camarilla) is called "a settlement-magnet trade in
  disguise" in wave2.md.
- **Novelty vs repo: variant of PAT-2 L1/L3 with a new level (prior settle) and a new clock
  (overnight session).**

### V2. Crabel's bond-pit rule: fade inside eight ticks of the open, follow beyond it

- **Source.** "TTU152: Where is the Open? ft. Toby Crabel", Top Traders Unplugged, host Niels
  Kaastrup-Larsen, published 2026-04-15, full transcript:
  https://www.toptradersunplugged.com/podcast/where-is-the-open-ft-toby-crabel/ . Second source:
  "055 - Toby Crabel - Short-Term Futures Trading with Size!", The Algorithmic Advantage,
  2026-08-14: https://algoadvantage.substack.com/cp/211211649 .
- **What the trader does.** Crabel says Chicago floor traders, "particularly in bonds", faded a
  move of "eight ticks above or below the open" and treated a move beyond it as a breakout to
  follow; his early work grew from this (TTU152, about 00:03-00:06). He now says the edge has
  decayed: with 24-hour trading it is "impossible to determine what the open is"; the decay
  began when the CBOT added the evening bond session in the 1980s; the last two or three years
  were as bad as 1960-62 (TTU152, about 00:08). The Substack write-up says the "eight ticks
  above the open" entry is the author's illustration, not a stated Crabel rule.
- **Candidate rule.**
  - Instrument: ZB (literal: 8 ticks of 1/32 = 0.25 points). ZN with the threshold scaled so it
    is the same fraction of the 20-session median RTH range as 8/32 is for ZB.
  - Open O: first trade at or after 08:20:00 New York (pre-registered; Crabel himself says the
    open is now ambiguous, so 18:00 and 07:00 opens are sensitivities only).
  - Fade arm: first touch of O + 6 ticks: sell limit; stop O + 9; target O; flat 14:55.
    Mirror below.
  - Follow arm: first trade at O + 8 ticks: buy stop; stop at O; exit 14:55. Mirror below.
  - Split days with an 08:30 release from quiet days (the release lands 10 minutes after O).
- **Trader's claim.** Historical, unquantified for bonds; Crabel himself says it has decayed.
- **Data.** 1-minute bars: **held**.
- **Closest repo tests.** W01 (Crabel Stretch beyond the first 5-minute range), W02 (0.80 x
  ten-day range from the open), W03-W07 (ORB after contraction), S01-S03 (opening range and
  initial balance), gk127 (ZB 08-09 opening range). All rejected. Stop-order entries paid about
  one tick of slippage in wave 2.
- **Novelty vs repo: variant of W01/W02; the fixed-tick fade-inside / follow-outside pair from
  the 08:20 open is not tested.** Low prior: the source itself says the edge decayed.

### V3. Crabel: "extraordinary volume" at the start of a regional session

- **Source.** TTU152 (above), about 00:40: watch for "extraordinary volume at any point of the
  day", including the start of a daily or regional session. Algorithmic Advantage 055 (above):
  time of day matters and differs by market; he rates the Asian session highly.
- **What the trader does.** Treats unusual volume at a session start as a sign that a large
  participant is acting, and trades with it. No thresholds given.
- **Candidate rule.**
  - Instrument: ZN; ZF, ZB to replicate.
  - Windows: first 15 minutes after 18:00 (Globex reopen), Tokyo open (19:00 or 20:00 New York
    by daylight saving), London open (03:00 New York), US open (08:20).
  - Signal (known at window start + 15 minutes): window volume at or above the 90th percentile of
    the same window over the prior 60 sessions.
  - Entry: at window start + 15 minutes, in the direction of the price change over those 15
    minutes. Exit: 60 minutes later or at the next window's start; no target.
  - Exclude windows that contain a scheduled release.
- **Trader's claim.** Unquantified.
- **Data.** 1-minute bars with volume: **held**.
- **Closest repo tests.** W38 (break of the pre-08:20 London range), ATT-1 (pre-release volume
  as attention, daily), GAP-1 (weekend gap), INTL-1 (weekly foreign-yield spread). None
  conditions session-open momentum on volume.
- **Novelty vs repo: new as stated (volume-conditioned session-open momentum, overnight
  windows).**

### V4. Leader and laggard inside the Treasury complex (enter the contract that has not broken yet)

- **Sources.**
  - "Treasuries are like peas in a pod!", Jigsaw Trading blog with an embedded customer video,
    2014-01-18: https://www.jigsawtrading.com/blog/treasuries-like-peas-pod . It says "one of
    the treasuries will often break first so that you can then enter one of the ones that is
    lagging behind." Contracts not named.
  - "How to Trade Treasury Futures {For Big Moves}", YouTube, date not shown (search snippet:
    about 5.5 years old): https://www.youtube.com/watch?v=cIndLjNsmzU ; description at
    https://videohighlight.com/v/cIndLjNsmzU : watch ZN, take trades in ZB, using Bookmap and an
    MBO stop/iceberg tracker.
- **Candidate rule.**
  - Instruments: ZN as leader; ZB, UB, ZF as laggards (and every other ordering, decided on
    development data only).
  - Clock: 1-second bars, RTH 08:20-14:55, quiet windows only.
  - Signal (known at the end of second t): ZN prints one tick beyond its prior 30-minute high
    (low), and the laggard has not printed beyond its own prior 30-minute high (low).
  - Entry: laggard at market at t + 1 second. Exit: 60 seconds or 5 minutes later (two arms).
    Stop: ZN back inside its range.
- **Trader's claim.** Unquantified; the Jigsaw trader "did get shaken out of the trades".
- **Data.** 1-second bars: **held**. Iceberg tracking needs MBO: **not held before 2025**.
- **Closest repo tests.** STIRLEAD-1 (SOFR/GE reds lead ZF: lead absorbed within the first
  minute; ZF net t -5.98), gk151 (ZF order imbalance leads ZN: +0.043 pbps), XA-1 (ES leads ZN:
  rejected).
- **Novelty vs repo: variant of STIRLEAD-1 / gk151 (breakout-conditioned, inside the Treasury
  complex, 1-second).** Prior evidence says the lag is gone within a minute; costs will decide.

### V5. Absorption level: heavy volume at a price that holds, then the stop run when it breaks

- **Sources.**
  - "10 Year Treasury Scalping! Reading Order Flow, Jigsaw DOM, How I Harness The Dark Arts",
    YouTube (creator's site CanadianFuturesTrader.ca), date not shown:
    https://www.youtube.com/watch?v=baw4sBec3rg ; chapters at
    https://videohighlight.com/v/baw4sBec3rg ("Iceberg orders", "Play the highs and lows",
    "Thick order books and queue positions and fills", "Playing the low with a limit order";
    one trade: a 2-tick scalp in ZN for 10 lots).
  - Jigsaw blog video, 2014-09-09, crude oil, not Treasuries:
    https://www.jigsawtrading.com/blog/trade-video-using-order-flow-manage-trades-thin-markets/ .
    A 482-lot absorption on the bid becomes the stop level; once price trades through it the
    author calls it "stop run territory".
- **Candidate rule.**
  - Instrument: ZN; ZF to replicate.
  - Clock: 1-second bars, RTH, quiet windows.
  - Level L (known at the end of the window): the 30-minute low (high) that is touched in at
    least 5 separate seconds within 60 seconds, with volume in those seconds at or above the 99th
    percentile of 60-second volume at that time of day, and no trade beyond L.
  - Hold arm: buy at the first uptick off L; stop one tick below L; target 2 ticks; time stop 5
    minutes.
  - Break arm: if price later trades one tick beyond L within 30 minutes, sell at market; stop
    L + 1 tick; target 4 ticks; time stop 10 minutes.
- **Trader's claim.** Discretionary; unquantified.
- **Data.** 1-second bars with volume: **held** (a proxy only). True iceberg refills and queue
  size need depth/MBO: **not held before 2025**.
- **Closest repo tests.** gk158 (fade or reclaim of prior-session high/low breaks: no edge),
  SWEEP-1 (fade 1-second sweeps: reverted 2010-2014 only), CP22 failed breakout in PAT-2,
  batch b21 (queue).
- **Novelty vs repo: new as a rule (volume concentration at an intraday extreme), but a weak
  proxy for what the traders actually see.**

### V6. Big-print alerts: join large aggressive size and flip it quickly

- **Source.** "My Eyes Deceive Me, My Ears Never Do", The Sound Trader (PriceSquawk), host
  Graham, guest Jeff (@2yrflipper, CBOT member), 2025-05-15: https://pricesquawk.com/2yrflipper/
- **What the trader does.** Sets sound alerts on 30-year bond trades by size: 20+, 25-49 and 50+
  lots. When he hears size, he will "catch time on this and ... flip this quick." He reports
  about 1,000 round turns a day at 20 lots (self-reported).
- **Candidate rule.**
  - Instrument: ZB (as in the source); ZN to replicate.
  - Signal (end of second t): one-second volume of at least 50 lots and a one-tick move in that
    second (a stand-in for the aggressor side).
  - Entry: same direction at t + 1 second. Exit: +1 tick, or -1 tick stop, or 10 seconds.
  - Better framed as an EXEC conditioner (do not sell into a big buy print) than as alpha.
- **Trader's claim.** Unverified; a scalper's edge that depends on queue position and fees.
- **Data.** 1-second bars: **held**. Trade-by-trade aggressor side: **not held before 2025**
  (as far as this scout knows; check the Databento holdings).
- **Closest repo tests.** SWEEP-1 (fade 1-second sweeps at the 99.9th percentile volume:
  rejected), OFI-1 (5-minute flow continuation: rejected).
- **Novelty vs repo: variant of SWEEP-1 (follow, not fade; seconds, not minutes).** Low priority.

---

## Leads with no extractable rule (spoken content not reachable)

| Source | What is public | Closest repo test | Verdict |
|---|---|---|---|
| "Algo Trading Strategy Revealed - 10 Year Treasury Notes", Algo Trading With Kevin Davey, YouTube, date not shown: https://www.youtube.com/watch?v=rQHLaMavoVM (channel from YouTube oEmbed; description at https://videohighlight.com/v/rQHLaMavoVM) | Description: a fully disclosed TY (ZN) algo; "All rules and Tradestation code show in this video"; chapters include walk-forward testing and an equity curve. Rules not in the text. | unknown | Lead only. Worth a human watching once; would need its rules written down before any test. |
| "How To Trade 30 Year Bond Auction With Futures Trading", YouTube, date not shown: https://www.youtube.com/watch?v=_LMlblgsg70 (description at https://videohighlight.com/v/_LMlblgsg70) | Live ZB trade on the 30-year auction using proprietary "JOBB" software. No rules. | AUC-1, AUC-1b, AUC-2, AUC-3, AUCRES-1, AUCRV-1, AUCMID-1 | Already tested heavily (auctions). Skip. |
| "148: John Grady - The Order Book", Chat With Traders, 2017-10-26: https://chatwithtraders.com/148 | Grady "primarily trades Treasury bonds", discretionary order-flow scalper. Show notes list topics only. | needs depth | Lead only; depth not held before 2025. |
| "136: Mike Agne - Take Care of the Short Term...", Chat With Traders, 2017-08-03: https://chatwithtraders.com/episode/136-mike-agne-take-care-of-the-short-term-take-care-of-the-long-term | Former large 30-year Treasury basis trader at TransMarket; now "relative value". No method in notes. | LBASIS-1/2, CRV-1 | Lead only. |
| "Chuck Proctor on Life on the CBOT Floor", In The Harbor #16, 2025-12-05: https://www.buzzsprout.com/2468098/episodes/18301993-16-chuck-proctor | 30-year bond futures spread trader; history of the pits. No method in notes. | ROLL-2, SQZ-1 | Lead only. |
| "How I Use Treasury Futures To Better Execute The E-mini S&P 500", Anthony Crudele, TradingView video, 2022-06-06: https://id.tradingview.com/chart/ZN1!/VbQWetnP-How-I-Use-Treasury-Futures-To-Better-Execute-The-E-mini-S-P-500 | Says technical signals in index futures are less reliable "when the Bond & Treasury Markets are on the move". | XA-1, EQS-1 | Already tested direction (cross-asset). Possible conditioner only: switch off ZN technical rules when ZN 30-minute range is high. |
| "Moritz Heiden & Moritz Seibert - Trend-Following Spreads (S7E25)", Flirting with Models, 2026-01-12: https://app.podcastguru.io/podcast/1402620531/episode/moritz-heiden-moritz-seibert-trend-following-spreads-s7e25-b530e2c1577cb649748f1155704bbc8c | Title only reached; trend following on futures spreads. | SLOPEMOM-1, SLOPEPOOL-1, CRV-1 | Already tested as SLOPEMOM-1 / SLOPEPOOL-1 for Treasury curve spreads. |
| "Futures Trader 71 - Understanding areas of acceptance", Chat With Traders EP 037: https://chatwithtraders.com/?p=620 (search snippet) | Market profile and volume profile reading. | S13, S14, W26-W31 | Already tested (market profile, TA wave 2). |
| "Day Trading Bond Futures", Small Exchange, YouTube: https://www.youtube.com/watch?v=4v-ebLMtiWI | Product promotion (Small Yield futures); the "whip" in 30-year moves. No rules. | n/a | Skip. |
| "5 Simple Steps to DOMINATE Your ZN-ZB-UB Bond Futures" and "Bond Trading Made Simple", Jonathan Rose: https://www.youtube.com/watch?v=rlp5YhXn6pM , https://www.youtube.com/watch?v=CZ4UhaVuPbU | Descriptions are promotional; no steps in text. | n/a | Skip. |

Also from Crabel (TTU152, about 00:17-00:24): his firm works against "larger interest above and
below previous day's highs and lows"; follow-through after taking out a prior high or low fell
from about 63% to about 58% (TTU152). The Substack write-up gives 51-52% instead
(https://algoadvantage.substack.com/cp/211211649). The two numbers disagree. **Already tested**
as gk158, S04/S05, CP21/CP22 (PAT-2) and W21/W22.

Mark Fisher's ACD method (opening range plus a fixed "A" offset) was found only as a passing
mention by Crabel in TTU152 and in forum and indicator pages, not in a Fisher video or podcast.
It is close to W01 (Stretch beyond the opening range). **Already tested as W01.**

## Seen while searching, but not video or podcast (for the record only)

- "A Scalping Strategy for Bond Futures (/ZB, /ZN)", Day Trading Toolkit (web article),
  2025-09-11, updated 2026-11-18:
  https://daytradingtoolkit.com/strategies/scalping-strategy-bond-futures-zb-zn . "Fade" setup:
  after an 08:30 spike, short the retest of the "pre-data line" (last price before the release),
  stop a few ticks beyond it, target the spike extreme. One hypothetical example, no statistics.
  Closest: GK-112 (first-minute release moves reverse: rejected after costs), NFPREV-1, REL-1.
  Variant of GK-112 (entry on the retest of the pre-release price).
- NexusFi data article on auctions: claims Treasury futures "almost always sell off in the 30-90
  minutes before a major auction" (forum claim):
  https://nexusfi.com/a/data/treasury-auction-data-bond-futures . Already tested as AUC-1.
- Mortgage News Daily: 08:20 is the bond market's "unofficial opening bell"; there are two
  times that could be "the open": https://www.mortgagenewsdaily.com/markets/mbs-morning-04012024 .
  Supports pre-registering 08:20 as O in V2.
- Edgeful FOMC guide (blog): peak volume usually during the 14:30 press conference:
  https://www.edgeful.com/blog/posts/trading-fomc-federal-reserve-data-strategy-guide . Already
  tested as FOMC-1 press-conference follow/fade.

## Data sources traders mention

- **Bookmap** with an MBO stop/iceberg tracker (cIndLjNsmzU description; Bookmap ZN/ZB video
  https://www.youtube.com/watch?v=Q0C5VCMtD20 per search snippet). Needs MBO depth: not held
  before 2025.
- **Jigsaw daytradr** DOM, pulling/stacking and "volume clustering" (Jigsaw posts above).
  Depth: not held before 2025.
- **Trading Technologies (TT) sound alerts by trade size** (Sound Trader episode). Trade-level
  size and aggressor: check holdings; 1-second bars are a partial stand-in.
- **CME daily settlement (15:00 New York) and TAS** (Topstep segment): held (daily settlements).
- **TreasuryDirect auction calendar** (NexusFi article): held (auction calendar in repo).
- **Edgeful** opening-range and gap statistics (web product): not needed; we can compute these.

## Bottom line for the queue

Only V1 and V3 are both cheap (1-minute bars, data held) and not yet covered. V2 is a cheap
variant but its own source says the edge has decayed. V4-V6 need 1-second bars and will be
decided by costs; prior repo evidence (STIRLEAD-1, SWEEP-1, OFI-1) is negative. Nothing here
needs consensus forecasts or desk flow. No SOFR method was found.
