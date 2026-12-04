# Roadmap as of 2026-11-29 (archived 2026-12-04; current: [docs/ROADMAP.md](../ROADMAP.md))

End goal: validated signals for a US Treasury desk, filed by holding-period book (A intraday 5-60m
through E weeks+), combined by a cost-aware optimizer into duration, curve, fly, basis, cash-RV and
STIR books. Any live trading is the user's decision and action. [Ranked ideas](../../research/ideas/final/README.md)

## Where to find current work

The repository now has versioned Databento ingest and normalization, CME session dates, reference
tables, minute flow and a front-contract panel. [Local data layout](../DATA_LAYOUT.md)
[Script index](../SCRIPTS.md)

The study queue gives the next research priorities. The registry and trials ledger record published
studies and completed experiments. [Study queue](../../research/signals/QUEUE.md)
[Study registry](../../research/signals/registry.toml) [Trials ledger](../../research/trials.csv)

## Done (2026-11-27 .. 11-29)
- Tooling: project skills, AI fleet (Codex GPT-6.2-Sol xhigh, Grok 4.7 high, Gemini 4 Neon High) with
  model floors, standing memory per worker, scrubbed worker environments, scope-checked edit mode,
  `make usage`.
- Audited the existing Databento 1-second futures panel and drafted the original data strategy.
  [Audit notebook](../../notebooks/00_data_audit.ipynb) [Data inventory](../DATA.md)
  [November strategy](DATA_STRATEGY.md)
- Idea hunt, five rounds: 735 verified ideas, every one peer-reviewed, ranked per book
  (`notebooks/03_final_idea_list.ipynb`). Ten exploratory quick tests (`notebooks/02_r3_quicktests.ipynb`).
- Repository review by all three workers (`research/archive/repo_review/`), fixes applied.
- Round 6: what hedge-fund pods trade in US rates, same brief for all four researchers; 177 verified
  objects, synthesis in `research/pods/README.md`, tables in `notebooks/04_pod_strategies.ipynb`.
  Not yet cross-reviewed, so round-6 objects are not in tier 1.

## Research roadmap

The original sequence from the repository reviews is below. Published studies follow the
[study process](../../research/signals/PROCESS.md).

1. **Data layer**. The original ZN pilot called for
   - a versioned ingest adapter: request parameters, schema version, dated instrument ids, source
     clocks, file hashes and coverage written to a manifest next to the data in `data/`;
   - explicit timing: bar-end and availability times (OHLCV stamps interval start, BBO interval end);
   - a CME session id helper (Treasury futures trade 18:00-17:00 ET), used by IC, quick tests and
     targets instead of the NY calendar date;
   - 1-minute signed volume built from `trades` in the download job (tape then discarded);
   - synthetic Parquet fixtures so loaders and audits are tested in CI.
2. **Targets and experiment harness**.
   - forward returns with explicit entry and exit timestamps, latency, dated contract, roll, session,
     gap and stale-quote masks; labels never in the feature frame;
   - a cost and fill model: bid/ask fills at entry and exit after latency, fees, a position ledger,
     daily net USD P&L; calibrated on the 1-second sample;
   - purged walk-forward with embargo, HAC t-stat (gate G1), delay decay (G2), placebos, DSR and PBO
     (G5); holdout = data after 2026-11-20 or a window written in `configs/` before the run;
   - a structured trials logger: run id, idea id, family, commit, config hash, data manifest, seed,
     units, typed decision; `research/trials.csv` becomes its generated summary.
3. **Factor interface** (`src/ustalpha/factors/`): pure functions of decision-time data whose output
   carries decision time and instrument; every factor ships with an `assert_causal` test. Move the
   round-3 quick tests from `research/quicktests/` into the library and fix the known issues
   (half-hour buckets, full-sample quantiles, roll crossings, zero latency) before re-running them.
4. **Pre-registration**: `research/signals/<idea-id>/README.md` from the research skill's template
   (signal, entry/exit, data snapshot, development and holdout dates, cost assumptions, kill
   criteria), written before the first run.
5. **First experiments, book A**: the three quick-test survivors (GK-112 first-minute reversal after
   08:30 releases, GK-115 order flow after large moves, CX-056 directional semivariance), then the
   tier-1 ideas testable on data we hold. Each goes through the gates end to end.
6. **Slower books (C, D, E)**: a daily panel from free sources (NY Fed reference rates and operations,
   Treasury Fiscal Data, FRED) plus SOFR / Fed Funds futures and cash prices once bought; gates
   adapted to fewer, overlapping observations (block bootstrap, HAC on daily data).
7. **Combination and optimizer** (after at least two signals pass gate G4): ridge / IC-weighted
   baseline, then regime conditioning; EWMA + PCA risk model; cost-aware optimizer per book
   (`ust-portfolio-optimizer` skill; expected P&L is −α'x for yield forecasts α).
8. **Paper trading** at least 4 weeks with drift monitoring and per-signal attribution.

Fleet use in this phase: Codex implements steps 1-3 in edit mode one module at a time; edit runs
move to a separate git worktree without secrets before Codex gets write access; Grok and Gemini review
each module; Claude reviews every diff, runs the gates and owns the decisions.
