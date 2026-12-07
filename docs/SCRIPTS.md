# Command-line scripts

Run commands from the repository root after [setting up Python 3.15](../README.md#setup-and-commands).
To see a script's usage, run `uv run --locked python scripts/<name>.py --help`. The
[pre-commit configuration](../.pre-commit-config.yaml) lists its own hook entry points.

## Data and calendars

The [local data layout](DATA_LAYOUT.md) describes the inputs and outputs. The [download plan](DATA_PLAN_STANDARD.md)
defines the Databento waves.

| Script | Use |
|---|---|
| [databento_download.py](../scripts/databento_download.py) | Plan wave A–E requests. Use `--wave D --dry-run` to list pending shards. |
| [databento_quote.py](../scripts/databento_quote.py) | Repeat the historical quote scenarios documented in the [November data strategy](archive/DATA_STRATEGY.md). |
| [data_build.py](../scripts/data_build.py) | Run `norm`, `ref`, `flow`, `panel`, `condition` or `all`. `panel` and `all` take `--version`. |
| [build_tickflow.py](../scripts/build_tickflow.py) | Build tick-rule minute flow from 1-second OHLCV. Pass roots such as `ZN ZF` or omit them for the default universe. |
| [fetch_calendars.py](../scripts/fetch_calendars.py) | Refresh the Treasury auction and FOMC calendars in `configs/calendars/`. |
| [fetch_macro.py](../scripts/fetch_macro.py) | Fetch FRED series used by study extracts into `data/macro/`. |
| [fetch_cftc_cot.py](../scripts/fetch_cftc_cot.py) | Fetch CFTC legacy Commitments of Traders open interest (futures only) into `data/cftc/` (COI-1). |
| [fetch_epu.py](../scripts/fetch_epu.py) | Fetch the Baker-Bloom-Davis US policy uncertainty indices (categorical monthly, daily news) into `data/epu/`, keeping each raw vintage (POL-1). |
| [fetch_ops.py](../scripts/fetch_ops.py) | Fetch the New York Fed's Treasury and agency MBS operation results and Treasury buyback operations into `data/ops/` (OPS-1). |
| [fetch_fed_speeches.py](../scripts/fetch_fed_speeches.py) | Fetch the Federal Reserve Board's speech and testimony listings (site feeds, yearly pages, each text's PDF cover time with its zone) and the Board calendar into `data/speeches/`, with FOMC blackout flags (SPK-1). · [Data report](../research/data_reports/fed_speeches.md) |
| [fetch_supply.py](../scripts/fetch_supply.py) | Fetch the Treasury MSPD by security and the New York Fed SOMA holdings by CUSIP into `data/supply/` (SUP-1). |
| [build_supply.py](../scripts/build_supply.py) | Build monthly Treasury supply from MSPD, SOMA, GSW and GDP into `data/features/v1/supply/monthly.parquet`. Accepts `--mspd-publications` for verified Fiscal Data release dates. |
| [build_option_oi.py](../scripts/build_option_oi.py) | Build daily open interest by strike for ZN and ZF futures options into `features/v1/zn_option_oi/` (OPX-1, GAM-1); refuses an existing destination, `--output` names another. · [Data report](../research/data_reports/zn_option_oi.md) |
| [fetch_gsw_curve.py](../scripts/fetch_gsw_curve.py) | Refresh the Fed nominal Treasury curve CSV and download metadata in `data/curves/`. |
| [build_swap_curve.py](../scripts/build_swap_curve.py) | Build USD SOFR/LIBOR par swap curves from SR3/GE strips, swap spreads vs GSW and CME Treasury legs, and Eris checks into `data/swaps/v1` ([report](../research/data_reports/swap_curve.md)). |
| [build_combo1_panel.py](../scripts/build_combo1_panel.py) | Build the COMBO-1 daily P&L panel of surviving rules (gross and desk net at USD 3k DV01) into `$USTALPHA_DATA_DIR/combo1/`. |
| [build_book_ledger.py](../scripts/build_book_ledger.py) | Build the BOOK sleeve ledger (daily desk-net P&L per USD 3k DV01 unit of every studied sleeve, development and validation only), apply the admission rule and build the version-1 book; writes `$USTALPHA_DATA_DIR/book/v1/` and `research/book/ledger.md|json`. |
| [intake_worker.py](../scripts/intake_worker.py) | Copy a worker's `research/signals/<ID>/<agent>/` folder from its worktree: lists out-of-scope edits, refuses data files, strips option values (`*iv_ann`, `*variance_ann`, plus `--strip-key`), runs the secret scan. `--dry-run` first. |
| [RISK-1 rescore.py](../research/risk/RISK-1/rescore.py) | Reproduce the Treasury futures DV01 comparison and causal curve exposure diagnostics for the four saved H1 ledgers. |

## Study extracts

Use the builder named in the study brief. The [study process](../research/signals/PROCESS.md)
explains the extract and holdout rules. ZQ-1 uses the daily macro inputs, and OFI-1 uses minute flow
tables. CRV-1 reads the SEAS-1 extract and REF-1 reads the SEAS-2 extract.

| Study | Builder |
|---|---|
| AUC-1 | [study_extract_auc1.py](../scripts/study_extract_auc1.py) |
| EOM-1 | [study_extract_eom1.py](../scripts/study_extract_eom1.py) |
| FOMC-1 | [study_extract_fomc1.py](../scripts/study_extract_fomc1.py) |
| GK-112 | [study_extract_gk112.py](../scripts/study_extract_gk112.py) |
| OFI-1 | [study_extract_ofi1.py](../scripts/study_extract_ofi1.py) |
| SEAS-1, CRV-1 | [study_extract_seas1.py](../scripts/study_extract_seas1.py) |
| SEAS-2, REF-1 | [study_extract_seas2.py](../scripts/study_extract_seas2.py) |
| XA-1 | [study_extract_xa1.py](../scripts/study_extract_xa1.py) |
| ZQ-1 | [study_extract_zq1.py](../scripts/study_extract_zq1.py) |
| STIR-1 | [study_extract_stir1.py](../scripts/study_extract_stir1.py) |
| REB-1 | [study_extract_reb1.py](../scripts/study_extract_reb1.py) |
| ATT-1 | [study_extract_att1.py](../scripts/study_extract_att1.py) |
| VOL-1 | [study_extract_vol1.py](../scripts/study_extract_vol1.py) |
| CARRY-1 | [study_extract_carry1.py](../scripts/study_extract_carry1.py) |
| CYCLE-1 | [study_extract_cycle1.py](../scripts/study_extract_cycle1.py) (the CARRY-1 extract plus core CPI) |
| INTL-1 | [study_extract_intl1.py](../scripts/study_extract_intl1.py) (the CARRY-1 extract plus Bund, Gilt, JGB 10-year yields and GDP from [fetch_intl_yields.py](../scripts/fetch_intl_yields.py)) |
| POL-1 | [study_extract_pol1.py](../scripts/study_extract_pol1.py) (the CARRY-1 extract plus policy uncertainty from [fetch_epu.py](../scripts/fetch_epu.py) and the VIX) |
| ONI-1 | [study_extract_oni1.py](../scripts/study_extract_oni1.py) (the CARRY-1 extract plus OFI-1 tick-rule flow before 2023) |
| PRE-1 | [study_extract_pre1.py](../scripts/study_extract_pre1.py) (the CARRY-1 extract plus 09:25-10:35 ET ZN/ZF 1-second and ES 1-minute bars, and the 10:00 calendar from [build_calendar_1000.py](../scripts/build_calendar_1000.py)) |
| TAIL-1 | [study_extract_tail1.py](../scripts/study_extract_tail1.py) (the CARRY-1 extract plus the monthly ES option tail table from [build_es_option_tail.py](../scripts/build_es_option_tail.py)) |
| COI-1 | [study_extract_coi1.py](../scripts/study_extract_coi1.py) (CARRY-1 plus CFTC monthly OI, CME daily OI and commodity month-end marks) |
| VVR-1 | [study_extract_vvr1.py](../scripts/study_extract_vvr1.py) (CARRY-1 plus same-contract equity futures closes and all-outright session volume) |
| OPS-1 | [study_extract_ops1.py](../scripts/study_extract_ops1.py) (the CARRY-1 research tables plus TN and UB bars, six-root rolls and the Fed operation tables before 2023; no buyback rows) |
| SPK-1 | [study_extract_spk1.py](../scripts/study_extract_spk1.py) (the CARRY-1 extract plus the Board speech table and calendar rows before 2023) |
| SUP-1 | [study_extract_sup1.py](../scripts/study_extract_sup1.py) (the CARRY-1 research tables plus monthly supply published before the holdout) · [Supply data report](../research/data_reports/sup1_supply.md) |
| AUC-2 | [study_extract_auc2.py](../scripts/study_extract_auc2.py) (the CARRY-1 research tables plus UB bars, five-root rolls, the auction and FOMC calendars before 2023 and the desk cost at USD 3k DV01 only; refuses to overwrite a built extract) |
| PFD-1 | [study_extract_pfd1.py](../scripts/study_extract_pfd1.py) (the CARRY-1 extract plus the FOMC calendars before 2023 and the desk cost at USD 3k DV01 only; refuses to overwrite a built extract) |
| OPX-1 | [study_extract_opx1.py](../scripts/study_extract_opx1.py) (the CARRY-1 extract plus open interest by strike of ZN and ZF series expiring before 2023 from [build_option_oi.py](../scripts/build_option_oi.py), each series' own underlying bars, and the BLS, FOMC and auction calendars) |
| SEAS-3 | [study_extract_seas3.py](../scripts/study_extract_seas3.py) (the CARRY-1 extract, rows before 2023 (holdout = the forward window from 2026-12), and the desk cost at USD 3k DV01 only; refuses to overwrite a built extract) · L0 replication: [seas3_l0.py](../research/signals/SEAS-3/L0/seas3_l0.py) (GSW curve rows before 2010 only) |
| MMOM-1 | [study_extract_mmom1.py](../scripts/study_extract_mmom1.py) (the CARRY-1 research tables plus UB bars, five-root rolls, the FOMC calendar before 2023 and the desk cost at USD 3k DV01 only; refuses to overwrite a built extract) |
| EQS-1 | [study_extract_eqs1.py](../scripts/study_extract_eqs1.py) (14:00-14:59 New York bars of ES and ZT (front and second) and every outright GE, SR3 and ZQ contract, STIR settlements, EFFR, core CPI, the FOMC calendars and target-range changes, all before 2023, and the desk cost at USD 3k DV01 for ZT only; refuses to overwrite a built extract) |
| LIQ-1 | [study_extract_liq1.py](../scripts/study_extract_liq1.py) (the ONI-1 extract unchanged plus VIX closes, the FOMC calendars and OFI-1's bars and tick-rule flow (ZT-UB, `ofi1/`), all before 2023, and the desk cost at USD 3k DV01 only; refuses to overwrite a built extract) |
| SEP-1 | [study_extract_sep1.py](../scripts/study_extract_sep1.py) (the frozen EQS-1 extract without ES and core CPI: ZT and every outright GE, SR3 and ZQ contract at 14:00-14:59 New York, STIR settlements, EFFR, FOMC calendars and target-range changes, plus the SEP median dots from `configs/calendars/sep_medians.csv`, all before 2023, and the desk cost at USD 3k DV01 for ZT only; refuses to overwrite a built extract) |
| ROLL-2 / RREV-1 | [study_extract_roll2.py](../scripts/study_extract_roll2.py) (for every quarterly roll of ZT, ZF, ZN, TN, ZB and UB with first notice day before 2023: 14:00-15:14 New York bars of the calendar-chosen front and next outrights and the listed front-next calendar spread from the previous roll's FND to FND+2, their CME settlements and open interest, the roll schedule with ids and ticks, quality rows before 2023, and the desk cost at USD 3k DV01 only; refuses to overwrite a built extract) |
| EMR-1 | [study_extract_emr1.py](../scripts/study_extract_emr1.py) (the frozen REB-1 extract's ES bars, sessions, instruments and quality rows unchanged, plus ZF and ZN front and second 1-minute bars 07:00-17:00 New York, checked equal to REB-1 before 16:00; sessions before 2023-03-20 and the desk cost at USD 3k DV01 for ZF and ZN only; refuses to overwrite a built extract) |
| FPUT-1 | [study_extract_fput1.py](../scripts/study_extract_fput1.py) (front 1-minute bars of ES, ZT and ZF and every SR3 contract, rolls and the desk cost at USD 3k DV01, sessions 2010-06-07 up to 2022-01-01, the layout of `l0_extract.py`; the holdout from 2022 is never extracted; refuses to overwrite) |
| INTRA-2 holdout A | [study_extract_intra2_holdout.py](../scripts/study_extract_intra2_holdout.py) (the layout of the development extract `intra1`: front 1-minute bars of ZT, ZF, ZN, ZB, ES, NQ, CL, GC, 6E and 6J, rolls, the BLS 08:30, coupon auction and FOMC calendars and the desk cost at USD 3k DV01, sessions 2010-06-07 up to 2023-01-01, checked equal to `intra1` before 2019; holdout B from 2023 is never extracted; refuses to overwrite) |
| INTRA-1 holdouts A and B | [study_extract_intra1_holdout.py](../scripts/study_extract_intra1_holdout.py) (the layout of the development extract `intra1`: front 1-minute bars of ZT, ZF, ZN, ZB, ES, NQ, CL, GC, 6E and 6J, rolls, the BLS 08:30, coupon auction, FOMC and Fed Treasury operation calendars, the ZN option open interest and implied volatility partitions and the desk cost at USD 3k DV01. Holdout A (`intra1_ha`): sessions and trade dates 2010-06-07 up to 2023-01-01, checked equal to `intra1` before 2019. Holdout B (`--holdout-b`, `intra1_hb`): sessions and trade dates 2010-06-07 to 2026-11-20 (the 2026 option partitions cut at 2026-11-20), checked equal to `intra1_ha` before 2023, calendars and options with rows in each of 2023-2026; the forward window is never extracted. Refuses to overwrite, a row after the window end, or to rebuild once that holdout has run) · run once: [holdout_intra1.py](../research/signals/INTRA-1/holdout_intra1.py) (`--run-holdout-once` for A, `--run-holdout-b-once` for B: round-6 reproduction first, then the frozen walk-forward; B decides on gates 1 and 4 only, Amendment A1) |
| GAM-1 | [study_extract_gam1.py](../scripts/study_extract_gam1.py) (L0 screen: ZN front 1-minute bars, rolls and the desk cost at USD 3k DV01, plus ZN option open interest by strike from `features/v1/zn_option_oi`, all before 2019-01-01; refuses to overwrite) |

## Ideas, notebooks and website

| Script | Use |
|---|---|
| [verify_ideas.py](../scripts/verify_ideas.py) | Parse an agent's answer and verify its citations. |
| [idea_feedback.py](../scripts/idea_feedback.py) | Generate a round-two feedback brief from the verification results. |
| [make_known.py](../scripts/make_known.py) | Generate the list of verified titles for a new round. |
| [idea_review.py](../scripts/idea_review.py) | Prepare peer-review packets, parse votes and horizon changes, or tally votes. `make ideas` runs `tally`. |
| [build_idea_catalog.py](../scripts/build_idea_catalog.py) | Rebuild catalog tables and scorecards as part of `make ideas`. |
| [build_final_list.py](../scripts/build_final_list.py) | Rebuild ranked lists by holding-period book as part of `make ideas`. |
| [run_notebooks.py](../scripts/run_notebooks.py) | Execute selected notebooks. `make notebooks` and `make notebooks-ci` supply the numbered notebooks and their execution mode. |
| [build_site.py](../scripts/build_site.py) | Prepare generated website content for the `site` and `site-serve` Make targets. |
