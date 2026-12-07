# STIR strip build notes

The build read the normalized archive under `USTALPHA_DATA_DIR`. The 41-hour snapshots retain
unmarked live contracts, rank marked contracts by last trade date within each family, and retain
the original scheduled expiry month in every key. The structure helpers use the current session's
weights on the same contract keys in both sessions. Their known-answer checks use synthetic data.

| Root | Sessions | Rows | Missing settlements |
| --- | ---: | ---: | ---: |
| GE | 3,352 | 145,700 | 3,085 |
| SR3 | 2,212 | 86,746 | 2,353 |
| SR1 | 2,214 | 31,722 | 945 |
| ZQ | 4,253 | 189,582 | 4,750 |
| Total | | 453,750 | 11,133 |

The in-memory rebuild produced 49 root-year partitions' worth of rows and found zero duplicate
keys and zero receipts at or after their cutoff. The combined GE-to-SR3 volume run lasted from
2022-07-05 to 2022-08-01. The ranks and quantities were all known by 2022-08-02 17:00 UTC. GE is
the source through trade date 2022-08-01. The coverage report gives the separate position dates.

## Contract-card reconciliation

- April 2023 GE remained live through April 17 in the data and the February plan. The April
  clearing advisory calls out May and June. The data confirm last trade dates of May 15 and
  June 19, with a June 20 final settlement reference for the latter. Some old GE aliases kept
  their original dates after CME shortened the converted contracts. The strip caps all affected
  aliases at April 14 and flags 38 closing rows. [CME implementation plan](https://www.cmegroup.com/articles/files/2023/eurodollar-fallbacks-implementation-plan.pdf) [CME clearing advisory](https://www.cmegroup.com/notices/clearing/2023/04/Chadv23-121.pdf)
- September 2024 SR3 last traded on December 17 in the definition and its reference quarter
  ended December 18, the maturity date quoted in CME's example. The 0.0001-point conversion
  increment has a separate purpose from the 0.0025- and 0.005-point trading ticks observed in
  the definitions. [CME conversion specification](https://www.cmegroup.com/clearing/files/libor-fallback-ed-to-sofr-specs-20230201.pdf)
- Twelve 2011 ZQ definition messages across two contracts imply USD 20.835 per bp after display
  scaling, against the brief's USD 41.67. The cause is unresolved. The strip uses each day's
  `min_price_increment` directly from the definition.

## Coverage and publication

- Friday cleared quantities commonly arrive on Monday. The crossover uses first dated
  publications and their receipt times. Strip quantities use the 41-hour snapshot only.
- The all-CME daily files have missing symbol mappings. The swap curve recovery join recovered
  120,173 GE and 49,327 SR3 outright UTC-day bars. The strip's CME session calendar uses minute
  bars and recent trades. [Swap curve inventory](research/data_reports/swap_curve.md#inventory)
- SR3, SR1 and ZQ settlements run through 2026-11-27 and the Globex tape through 2026-12-04.
  The spread report identifies definition-based positions separately from settlement ranks.
  The archive contains no STIR BBO, so the paired estimate includes price movement between prints.
- The tape contains 4,295,438 eligible outright pairs and distinct calendar instruments in all
  three roots. SR3 traded 3,894,995 prints in listed packs and 3,023,754 in listed bundles.
  SR1 and ZQ had monthly strip definitions with zero matching prints.
- The command runner rejected both requests for external write access with `approval request
  failed`. The production parquet publish under `features/v1/stir_strip` is pending. The
  partition writer and point-in-time loader were exercised on synthetic parquet files.
- `make format && make check` passed. Ruff and strict mypy passed, and pytest reported 1,680
  passed with one network test deselected.

Publication command from a workspace with write access to that destination.

```sh
uv run --locked python scripts/build_stir_strip.py
uv run --locked python scripts/measure_stir_spreads.py
```
