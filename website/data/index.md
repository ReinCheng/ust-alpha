# How the data works

Every signal on this site is computed from one local data layer, built from CME Globex market data
(Databento `GLBX.MDP3`, Standard plan, nothing bought beyond it) plus free public calendars. This
page explains, in order, how an exchange message becomes a number a signal can use, and the rules
that keep research honest.

## The pipeline

```mermaid
flowchart TB
    subgraph S["1 · Sources"]
        G["CME Globex via Databento<br/>L0 bars, settlements, definitions since 2010<br/>L1 trades and quotes: last 12 months<br/>order-book depth: last month"]
        P["Public calendars<br/>BLS releases, FOMC, Treasury auctions"]
    end
    subgraph R["2 · raw (immutable)"]
        RD["DBN files exactly as delivered<br/>+ manifest: request, $0 quote, sha256"]
    end
    subgraph N["3 · norm"]
        NP["Parquet per schema / root / year or day<br/>UTC timestamps, raw symbol, CME root, session date"]
    end
    subgraph F["4 · ref and features"]
        I["instruments"]
        DS["daily stats<br/>settle, OI, volume + publication time"]
        RL["rolls<br/>front contract per session"]
        FL["flow_1m<br/>signed volume per minute"]
    end
    subgraph PN["5 · panels"]
        RM["rates_1m<br/>front-contract minute bars, flags"]
    end
    G --> RD --> NP
    NP --> I & DS & RL & FL
    RL --> RM
    NP --> RM
    FL --> RM
    P --> RM
```

### 1 · Sources and the USD 0 rule
Only data that quotes exactly USD 0 under the subscription is downloaded; every request is quoted
first and refused otherwise (`ustalpha.data.databento_ingest`). Bar data, settlements and contract
definitions go back to 2010 for every CME product; trade-by-trade data and quotes cover the last 12
months and keep growing as we download each month; the full order book covers the last month.
[What is in the plan](plan.md).

### 2 · Raw files never change
Files are stored exactly as delivered, with a manifest line per file (what was asked, the USD 0 quote,
size, SHA-256). Everything downstream can be rebuilt from them.

### 3 · Normalised records
Each raw file is decoded into Parquet, split by product (`root=ZN`) and year or day. Prices become
decimals in the contract's quoted units; timestamps are UTC; every row gets its CME **session
date** (below) and its root, taken from the contract definition published the same day.

### 4 · Reference tables and features
- **instruments**: every contract with its class (future, spread, option), expiry, strike, tick size
  and the dates its definition was published.
- **daily stats**: settlement price, open interest and cleared volume per contract and trade date,
  each with the time it was *received*. Settlements arrive in the afternoon; open interest only the
  next morning, so a signal at today's close cannot use today's open interest.
- **rolls**: the front contract for each session is the one that traded most in the *previous*
  session (known before the session opens), and the roll never goes back to an earlier expiry.
- **flow_1m**: for each contract and minute, contracts bought by aggressors, sold by aggressors, and
  unsigned (implied or spread fills), from the full trade tape.

### 5 · Panels
`rates_1m` is the table most signals start from: one row per traded minute of the front contract,
with flags for roll sessions, degraded days and the pre-2015 data era, and signed flow where the
tape exists.

## Time: sessions and availability

!!! tip "The three timing rules"
    1. **Session date, not calendar date.** CME trades Sunday-Friday 17:00-16:00 Chicago time. A
       trade at 17:30 CT on Monday belongs to Tuesday's session; windows and labels never cross the
       16:00-17:00 CT halt.
    2. **A bar is known when it ends.** A 1-minute bar stamped 08:30 covers 08:30:00-08:31:00 and is
       usable from 08:31:00 (`available_at`).
    3. **A statistic is known when it is published.** Each settlement, open-interest and volume
       value carries its own receipt time; readers only return values received before the decision
       time (`store.stats_asof`).

## Quality flags

- **Degraded days**: 36 days Databento marks degraded since 2010 are flagged and excluded by default.
- **Exchange incidents**: a committed blacklist (`configs/data_quality.csv`), e.g. 2025-11-28.
- **MDP 2 era** (before 2015-11-20): bars can include system-priced spread-leg prints and settlements
  carry no final flag; flagged and tested separately.
- **Reused product codes**: TN (2010-11) and Z3N (2010-11) were different contracts from today's
  Ultra 10-year and 3-year; histories are never spliced.

## Checks

The [audit notebook](../notebooks/05_data_layer_audit.ipynb) recomputes inventory, row counts, roll
dates, settlement publication times, minutes per session, signed-flow coverage and a cross-check
against the earlier 1-second archive every time the data is rebuilt.
