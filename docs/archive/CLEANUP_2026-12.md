# Repository cleanup (2026-12-02)

## Inventory

The inventory covered tracked library and script definitions, tests and fixtures, configs, notebook
source cells, Markdown, the Makefile, CI and pre-commit. The continuation reviewed the worktree diff
and repeated the top-level symbol search on `HEAD` across those paths. It also checked glob-based
consumers such as the numbered notebooks in the Makefile and `configs/events/*.csv` in
`ustalpha.data.events`. Searches of `research/` and `notebooks/` confirmed which study readers and
types have published callers.

| Candidate | Evidence | Decision |
|---|---|---|
| `ustalpha.data.reference._has` | `git grep -n -w _has HEAD` found one definition and no callers, imports or references in the Makefile, CI or docs. The builders use their own file checks. | Removed the private helper. |
| `EVENTS_FILE` in `ustalpha.data.events` and `MAX_QUOTE_WORDS` in `ustalpha.ideas.schema` | Each name appears only at its declaration. Both are public constants, and the event loader reads all CSVs in its directory. | Keep both for Claude to review as potential API removals. |
| `ustalpha.factors` | The package contains only an initializer. The roadmap, contribution rules and causality-check documentation use it as the future factor namespace. | Keep the namespace. |
| `scripts/idea_feedback.py`, `scripts/make_known.py` | Both appear in `research/ideas/README.md`. They regenerate feedback and known-title lists for multiple rounds. | Keep both. |
| `scripts/databento_quote.py` | The fixed quote scenarios are from the initial data strategy. `docs/DATA_STRATEGY.md` and the repository reviews reference the script. | Keep as a historical quote utility. Claude can decide whether to retire or refresh its scenarios. |
| `scripts/data_migrate_layout.py` | The migration text in `docs/DATA_LAYOUT.md` named this script. `git ls-files '*migrate*'` returned no files. The downloader and normalizer both use `data/databento/`. | Replace the stale documentation with the implemented paths. |
| Other modules, scripts, configs and notebook helpers | Each script has a workflow or reference. The seemingly unused event CSV is globbed by `load_events`, split and wave configs feed the downloader, and archived notebook 01 is referenced by the ideas workflow and included by `make notebooks`. `tests/conftest.py::minute_frame` feeds the IC and causality tests. | Keep these files and tests. |
| Existing dataclass constructors | The archived idea notebook constructs `AgentRounds`, tests construct `Shard` and `Page` positionally, and the catalog tests use `AgentRounds.__dict__`. | Preserve the record constructors and layout. Any migration of these callers can be reviewed separately. |

The cleanup removed zero files.

## Library

| Files under `src/ustalpha/` | Change and reason |
|---|---|
| `data/_duckdb.py`, `data/audit.py`, `data/databento_local.py`, `data/features.py`, `data/panels.py`, `data/reference.py`, `data/store.py` | Share one in-memory UTC connection setup and one string literal function for paths in SQL. Retain the existing queries and half-open bar bounds. Remove `reference._has` and clarify units and publication clocks where the builders and readers differ. |
| `data/normalize.py`, `data/yahoo.py` | Type the normalisation log as a `TypedDict`. Keep `unknown_root_rows` optional for older log rows. Drop the obsolete migration comment and document Yahoo's bar clocks, including the handling of naive daily dates. |
| `data/__init__.py`, `eval/__init__.py`, `factors/__init__.py`, `studies/__init__.py` | Describe what belongs in each package so researchers can locate the readers, evaluation tools and factor namespace. |
| `eval/ic.py`, `eval/lookahead.py`, `eval/quick.py`, `units.py` | Clarify the New York calendar-date grouping, UTC timing, event-path reference bar and units. Use the Python 3.15 `type` syntax for the frame callable and NumPy array aliases. |
| `ideas/catalog.py`, `ideas/ranking.py`, `ideas/review.py`, `ideas/verify.py` | Share Markdown cell formatting between the idea scripts. Use typed review rows and modern type aliases while retaining the existing dictionary keys, verdict values and output formats. |
| `studies/_extract.py`, `studies/auc1.py`, `studies/eom1.py`, `studies/fomc1.py`, `studies/gk112.py`, `studies/ofi1.py`, `studies/seas1.py`, `studies/seas2.py`, `studies/xa1.py`, `studies/zq1.py` | Reuse extract lookup, root validation, second-bar queries and Parquet reads. Document UTC timing and units at the study entry points. GK-112 keeps its one-minute lookup by path. The SEAS-1 holdout script continues to use `_extract.bars_1m` with the existing signature. |

## Scripts

| Files under `scripts/` | Change and reason |
|---|---|
| `build_final_list.py`, `build_idea_catalog.py` | Use the shared Markdown cell formatter for the same escaping and truncation as before. Print the usage docstring for `--help` or `-h` before starting the build. |
| `build_tickflow.py`, `study_extract_auc1.py`, `study_extract_eom1.py`, `study_extract_fomc1.py`, `study_extract_gk112.py`, `study_extract_ofi1.py`, `study_extract_seas1.py`, `study_extract_seas2.py`, `study_extract_xa1.py` | Use the shared UTC connection and SQL escaping without changing the query text or output paths. Print usage before opening or rebuilding any data when help is requested. |
| `build_site.py`, `databento_quote.py`, `fetch_macro.py`, `study_extract_zq1.py` | Print usage and exit before the normal workflow on `--help` or `-h`. The historical quote utility uses the same `Usage` heading as the other scripts. |

The existing `argparse` entry points already provided help. The new help checks use the existing
docstrings and preserve the scripts' positional roots, default builds and existing flags. The site
builder stays stdlib-only for the site dependency group workflow. The script index links to the
pre-commit configuration for the protected hooks.

## Tests

| File | Change and reason |
|---|---|
| `tests/data/test_data_layer.py` | Check the shared connection's UTC session and view creation over a path containing an apostrophe. |
| `tests/data/test_study_extract.py` | Exercise both public second-bar readers from a repository layout and a worker extract. Cover UTC conversion, the root column, strict end boundaries and overlapping windows. Check the GK-112 minute path and shared session-table reader. |
| `tests/ideas/test_catalog.py` | Check pipe escaping, newlines and numeric values in the shared Markdown formatter. |

All existing tests remain in place.

## Documentation

| File | Change and reason |
|---|---|
| `README.md` | Show the locked Python 3.15 setup, current Make and CI commands, CME roots and project layout. Link to the registry, queue and script index. |
| `docs/SCRIPTS.md` | Index each research and build CLI by workflow and link to its usage. |
| `docs/DATA_LAYOUT.md` | Match the tree to current builder output. Replace the missing migration script, planned table names, missing reader methods and nonexistent automatic quality filter with the implemented paths and flags. |
| `docs/DATA.md`, `docs/DATA_STRATEGY.md` | Link the historical audit and strategy to the active layout and download plan. Correct the strategy's source-table reference. |
| `docs/DATA_PLAN_STANDARD.md` | Include wave E in the table, identify the dated A–D subtotal and link to the implemented downloader and raw retention decision. |
| `docs/ROADMAP.md` | Point readers to the live study queue, registry and data-layer documentation. Preserve the original sequence as a roadmap. |
| `docs/CLEANUP_2026-12.md` | Record the inventory evidence, changes, retained candidates and verification results for review. |

## Verification

- `make format && make check` passed on Python 3.15.2. Ruff and strict mypy passed, and pytest
  reported 189 passed, one network test deselected and 20 Databento deprecation warnings. The
  sandbox run used a writable uv cache in `/tmp` and offline mode.
- All 23 editable CLI entry points passed the `--help` check and have usage docstrings and script
  index entries.
- The idea catalog, peer-review tally and final-list builders produced identical bytes before and
  after the cleanup across 134 files in temporary copies of the idea tree.
- The AUC-1, GK-112 and FOMC-1 readers produced identical results before and after the cleanup on
  synthetic Parquet inputs in both repository and worker layouts. Vendor-backed study reproduction
  was outside these checks.
- All 67 local Markdown links and anchors in `README.md` and `docs/` resolved. `git diff --check`
  passed, and the changed paths were within the brief's allowed scope.
