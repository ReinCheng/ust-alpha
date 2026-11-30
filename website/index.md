---
hide:
  - navigation
  - toc
---

<div class="lab-hero" markdown>

# UST Alpha Lab

Alpha research for a US Treasury desk: Treasury futures, SOFR and Fed Funds futures, options and
cross-asset conditioners. Every signal is explained step by step, from the raw exchange message to
the buy or sell decision, and must pass the same validation gates before it is combined.

[Signals](signals/index.md){ .md-button .md-button--primary }
[How the data works](data/index.md){ .md-button }
[Research process](research/index.md){ .md-button }

</div>

--8<-- "_gen/home_cards.md"

## Signals

--8<-- "_gen/signals_table_home.md"

Status: <span class="badge idea">idea</span> catalogued only ·
<span class="badge pre-registered">pre-registered</span> design fixed before any result ·
<span class="badge researching">researching</span> studies running ·
<span class="badge validated">validated</span> passed all gates ·
<span class="badge rejected">rejected</span> failed a gate (kept, with the reason) ·
<span class="badge watch">watch</span> real effect, not tradable yet (reopen conditions stated) ·
<span class="badge paper-trading">paper-trading</span> live without capital.

## How to read this site

<div class="grid cards" markdown>

-   :material-book-open-variant: **Signals**

    One page per signal, written like a textbook chapter: why it should work, which data it reads,
    every processing step, the trading rule, costs, results, robustness and what would kill it.

-   :material-database-cog: **Data**

    Where every number comes from: the free CME Globex data, how raw messages become research
    tables, CME session dates, rolls, and when each value becomes knowable.

-   :material-scale-balance: **Portfolio**

    How validated signals are combined: forecast blending, the risk model and the cost-aware
    optimizer, with the combined backtest.

-   :material-flask-outline: **Research**

    The process (four independent studies, critique, revision, aggregation), the validation gates,
    every logged trial including failures, and the library of 900+ sourced ideas.

</div>

!!! note "What this site is and is not"
    Research only; not investment advice and not a trading system. Signals are tested on historical
    CME data under a personal-use data licence: this site shows methods, aggregate statistics and
    charts, never raw vendor data.

--8<-- "_gen/built.md"
