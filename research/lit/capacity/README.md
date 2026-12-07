# Capacity: what a larger order costs in Treasury futures

Web cards for the book-size question in `research/BOOK_2026-12-07.md` (USD 5k a day needs about
22-23 units of USD 3k DV01 at the version-1 ledger's mean, about USD 66-69k DV01 an order).

- `grok/cards.md`, `grok/sources.md` (Grok 4.7, 2026-12-07). Public numbers only; the desk's cost
  table was neither used nor inferred. Findings: daily volume does not bind a USD 70k or USD 150k
  DV01 order in ZF or ZN (0.05-0.20% of 2025 ADV); a CFTC study of worked ZN parent orders of at
  least 1,000 contracts (2012-2017, about 80 minutes each) found a mean cost of about 0.04 yield bp
  (customer urgent orders about 0.09) with a one-sd band near 1 yield bp; the displayed touch may
  bind ZF near USD 70k (2018 average touch 1,319 contracts vs 1,667 needed); CME's 2025 cost to
  sweep 1,000 ZF / 500 ZN lots is about 1.2 / 1.0 ticks (0.23 / 0.26 yield bp). Not found: any
  post-2018 depth in contracts and any depth at 15:00 New York or event clocks.

Claude's reading (2026-12-07): agrees with Gemini DR#33 (`../gemini_app/book_construction_2026-12-07.md`):
capacity is not what stops the book at USD 5k a day; breadth and out-of-sample decay are. The one
open measurement (depth near 15:00 on month-end sessions, ZF) can be taken from Databento `bbo-1s`
or `mbp-10` once held for ZF; EXEC-1 measures ZN top-of-book for 2025-12..2026-11 already.
