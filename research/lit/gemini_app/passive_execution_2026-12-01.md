# Passive execution in CME Treasury futures (Gemini Deep Research #5, unverified)

Source: Gemini Deep Research "CME Treasury Futures Passive Execution" (Gemini app, Neon High,
2026-12-01): queue position, fill probability, adverse selection. Transcribed and shortened from
Gemini's numbered list of findings (finding | contract | numbers | condition | source) and its five
desk rules. **All numbers and citations are Gemini's and unverified**; several sources are vendor
blogs or theses ("Daru Finance", "ForTraders", "HistoricalFuturesData", "Dani/mbo-queue"), and
items 28 and 33-34 are Gemini's own synthesis, not measurements. bp = basis point of yield.

## Contract facts (CME, 2024-2026, yields about 4.0-4.6%)
1. ZT: $200k face, tick 1/8 of 1/32 ($7.8125; halved from 1/4 on 2019-01-13/14), DV01 about $38-45,
   1 tick about 0.206 bp; round-trip fees about $0.36 member (0.0095 bp) vs $1.62 non-member
   (0.0426 bp); split FIFO / pro-rata matching (40/60).
2. ZF: $100k, tick 1/4 of 1/32 ($7.8125), DV01 about $45-48, 1 tick about 0.174 bp; fees $0.36 /
   $1.62 (0.0080 / 0.0360 bp); 100% FIFO.
3. ZN: $100k, tick 1/2 of 1/32 ($15.625; calendar spread 1/8 of 1/32), DV01 about $68-73, 1 tick
   about 0.230 bp; fees $0.38 / $1.92 (0.0056 / 0.0282 bp); FIFO outrights (spreads 20/80).
4. TN: tick $15.625, DV01 about $88, 1 tick about 0.178 bp; fees 0.0043 / 0.0218 bp; FIFO.
5. ZB: tick 1/32 ($31.25), DV01 about $165-170, 1 tick about 0.189 bp; fees 0.0023 / 0.0125 bp; FIFO.
6. UB: tick $31.25, DV01 about $205-257, 1 tick about 0.152 bp; fees 0.0019 / 0.0108 bp; FIFO.
7. Aggressive round trip (one full tick plus fees) costs about 0.154-0.235 bp for a member and
   0.163-0.258 bp for a non-member; fees alone are 4 times lower in UB than in ZT. Edges of
   0.01-0.02 bp fail even for a member; 0.05-0.10 bp (0.03-0.05 bp on scheduled drifts) is viable
   only with passive entry. The 3-year contract moved from 40% pro-rata to 100% FIFO in July 2020.

## Volume, depth and queues
8. Treasury futures traded about $774B notional a day in 2024 (cash TRACE about $908B); CME rates
   volume over 14M contracts a day in 2025; record 71.46M contracts on 2026-11-23.
9. ZT: about 1.0M contracts a day; top-of-book depth about 780-890 lots a side; a resting queue
   clears by trades alone in about 1.0-1.2 minutes.
10. ZF: about 1.8M a day; depth about 780-890 lots; queue clears in about 0.6-0.7 minutes.
11. ZN: about 2.3M a day; depth about 500-1,350 lots a side; queue clears in about 0.3-0.8 minutes
    (18-49 seconds).
12. TN, ZB, UB volume about 37%, 25% and 24% of ZN; TN top of book about 330 × 230 lots.
13. ZN mean trade size 16 lots (median 2); clearing a 1,000-lot ZN queue takes about 62 average or
    500 median trades (Lalor and Swishchuk 2024).
14. BrokerTec cash: 1-tick spread about 94% of the time (97% in the 2-year); over 95% of limit
    orders cancelled (Fleming, Mizrach and Nguyen 2018; Adrian, Fleming and Vogt 2023).
15. Over 98% of electronic orders are cancelled; much displayed liquidity is fleeting (cancelled
    within 500 ms); self-trade prevention removes liquidity in about 3.8% of trades.
16. Futures are about 43% of Treasury DV01 volume in US hours, more offshore and on volatile days
    (Baker, McPhail and Tuckman 2020).
17. Depth collapses in the last 60 seconds before 08:30 and 10:00 releases; about 90% of 2-year jumps
    occur within 10 minutes of scheduled releases; the book thins from noon into the 14:00 FOMC and
    refills over about 30 minutes (Engle, Fleming, Ghysels and Nguyen 2012; Jiang et al. 2010).
18. After March 2020, cash 10-year depth took 57 business days to recover 75%; futures recovered
    faster; daily order-flow imbalance explains about 25% of day-to-day yield changes (Dobrev and
    Meldrum 2020; Aronovich, Dobrev and Meldrum 2021).
19. Feed history: MDP 3.0 from December 2014 (sole feed September 2015), nanosecond timestamps from
    November 2015, CBOT market-by-order data from May 2017. Millisecond feeds understate passive
    adverse selection by about 17 percentage points (82% vs 99.5%).

## Fill probability and adverse selection (the core question)
20. Naive 1-lot ZN posting at the touch (TT simulator, 521 fills, 2023-11-21): two-thirds filled;
    after a fill the price moves against the order by about 0.42 tick on average, eating 83% of the
    half-spread and leaving about +0.08 tick (about 0.02 bp) gross (DeLise 2024).
21. Share of fills whose first price move is adverse: ZN 88.8%, CL 82.9%, ES 81.5%, NQ 65.8%;
    calibrated non-adverse fill probability 0.20 (Lalor and Swishchuk 2024/2026).
22. Nanosecond markouts across 13 CME contracts: half-spread +0.654 bp of price vs −0.661 bp drift
    10 seconds after the fill; ZN is the best contract, net about +0.0135 bp of yield per fill in
    calm markets and negative in stress (SVB, COVID, FOMC) (Daru Finance 2026; DeLise 2024).
23. Front-of-queue vs back-of-queue value gap is worth 30-45% of the half-spread (equity proxy;
    Moallemi and Yuan 2016/2017).
24. A queue-aware propagator model adds explained variance out of sample in 2025 (ZN R² 0.31 ->
    0.40); aggressive orders move price 22 times more than passive ones; adverse displacement 0.31
    tick when the consumed side is thin, about 0 when it holds over 70% of level-1 volume (Hafsi,
    Lillo and Szymanski 2026).
25. Latency races: about one a minute, decided in 5-10 microseconds; CME futures and BrokerTec cash
    move together within ±5 ms (Aquilina, Budish and O'Neill 2022; Dobrev and Schaumburg 2015, 2026).
26. Principal trading firms are over 50% of cash and futures volume; at the 14:00 FOMC
    dealer-to-dealer share falls from 14% to 3% (Haynes and Roberts 2015; Joint Staff Report 2015).
27. HFT in ES: about 58-60% passive; mostly-passive firms earn about $0.22-0.34 a contract (Baron,
    Brogaard and Kirilenko 2012; Menkveld 2013).
28. Gemini's estimate of ZN market-maker profit: co-located members $0.30-1.20 a contract (0.004-0.018
    bp); non-member, non-co-located passive quoting without a signal about −$0.50 to +$0.35 (negative
    in stress). Synthesis, not audited.
29. Order-book imbalance predicts fill probability very well (R² 0.95) but predicts returns only
    weakly 200 ms ahead (R² 2.9%); contemporaneous order flow explains about 65% of short-interval
    price changes (Albers et al. 2025; Cont, Kukanov and Stoikov 2014).
30. Queue-aware backtests: for slow-decaying signals passive beats aggressive about 70% of the time;
    0 of 234 Avellaneda-Stoikov market-making cells on CME are significant after fees; cross-contract
    order-flow signals have negative out-of-sample R²; aggressive 2-3 leg curve or fly execution
    costs about 0.35-0.75 bp.
31. Queue-position estimators from 10-level data miss actual fill times by about 0.8-1.0 second
    against market-by-order ground truth (Databento 2025; hftbacktest).
32. CME Messaging Efficiency Program: message-to-trade ratios above limits cost $1,000-10,000;
    Modify counts once, Cancel three times. ZN roll-day price jumps of +1/32 to −2/32 in 2025.

## Gemini's estimated savings from passive rules (synthesis)
33. A passive layer cuts the cost from one tick (0.15-0.23 bp) to about 0.05-0.30 tick (0.01-0.06
    bp): slow-decay passive entry (at least 5 minutes, 60-180 second exit) saves 0.07-0.17 bp net of
    25-35% missed fills; backing off when own-side depth share falls below 25-30% saves 0.03-0.08 bp;
    seeding the queue 60-180 seconds early saves 0.03-0.08 bp; blackouts around releases, auctions,
    FOMC and wide spreads save 0.02-0.05 bp.
34. Focusing on high-DV01 FIFO contracts (UB, ZB, TN, ZN) and member fees saves 0.009-0.033 bp; listed
    inter-commodity spreads for curve and fly trades save 0.10-0.25 bp; small clips (2-5% of top of
    book) and in-place Modify save 0.01-0.03 bp each.

## Gemini's five desk rules
1. Put 0.05-0.10 bp entries in high-DV01 FIFO contracts (UB, ZB, TN, ZN) rather than ZT/ZF; keep each
   resting clip at 2-5% of top-of-book depth; trade curves and flies through listed spreads.
2. Never chase a favourable imbalance at the back of a 1,000-lot queue; seed resting orders 60-180
   seconds before known time-of-day windows to get front-quartile priority (worth 0.14-0.26 tick a
   side).
3. Pull or step back one tick when own-side level-1 share drops below 25-30% or ZN top of book below
   about 200 lots; use in-place Modify with a 2-5 second deadband.
4. No passive orders 60-120 seconds before 08:30, 10:00 and 13:00, 15-30 minutes before the 14:00
   FOMC, or when the spread is over 1 tick or 1-minute volatility is above its 90th percentile.
5. Work passive entries for 1-2 times the queue clearing time (about 60-180 seconds in ZN/ZF); cross
   the rest only if the remaining edge exceeds the spread; test every parameter on market-by-order
   data with realistic cancel latency first.

## Claude's reading

**It explains why the desk's realized cost is so much lower than one tick, and what that cost
assumes.** The desk executes passive-first, which is the
idea behind Gemini's rules 2-3. Our desk cost is an average over the desk's
real fills, so it already contains the adverse selection of items 20-22. What it may not contain:
- **Signal-conditional adverse selection.** Items 20-22 say about 80-90% of passive fills are
  followed by an adverse move. A signal that fires when the market is moving (OFI-1, the 08:30
  fades, SEAS-1's last minutes) gets filled passively mostly when it is wrong. The desk average
  understates that cost for such signals. Every minute-horizon study should therefore keep the
  one-tick stress next to the desk cost, as PROCESS.md already requires, and the OFI-1b candidate
  (which only works after the first minute) must be judged mainly on its stress line.
- **Missed fills.** A 25-35% miss rate (item 33) removes the best trades of a momentum-type signal;
  a backtest at the desk cost assumes every trade fills.

**Contract choice.** Fees and queue structure favour ZN, TN, ZB and UB over ZT and ZF (items 1-7, 34).
That matches our results: OFI-1b survives in ZF only in development and is thin; any intraday rule
that also works in ZN or UB would be cheaper to run.

**Event windows are the worst place to rest orders** (items 17, 22, 26; rule 4). The calendar signals
we keep (EOM-1 at the 15:00 settle, FOMC-1 around 14:00) trade exactly there. Their desk-cost P&L
should be read as a floor estimate of cost, not a certainty.

**What could be done with our data:** we hold 12 months of trades and 1 month of market-by-order
data. A small study of fill probability and post-fill drift for passive ZN/ZF orders, conditioned on
the OFI-1 signal and on time of day, would turn items 20-22 into our own numbers. Queued as a
research note for after OFI-1's holdout.
