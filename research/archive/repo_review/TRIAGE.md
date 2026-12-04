# Repository review 2026-11-29: Claude's triage

Three independent read-only reviews (`2026-11-29_codex.md`: code and architecture;
`2026-11-29_grok.md`: usability and research workflow; `2026-11-29_agy.md`: reproducibility, data
engineering, fleet safety), 60 findings in all. Claude checked each against the code before acting.

## Fixed (with tests where code changed)
| theme | findings | what changed |
|---|---|---|
| books and ranking | Codex 6, 7; Gemini 13, 18; Grok 4, 16 | ranking and book assignment moved into `ustalpha.ideas.{ranking,horizon}` with tests; re-tags beat the original `trade_type` (18 ideas left the conditioner book); `1-4h` and clock times parsed correctly; duplicates merged only within a book (cross-book marks shown as "related"); the tested member leads its group, deterministic tie-break; a quick-test pass no longer auto-promotes (exploratory sample), a clear fail still demotes, "needs data" is not a fail |
| fleet safety | Codex 5, 17; Gemini 1, 21; Grok 12 | worker environment scrubbed of `*KEY/*TOKEN/*SECRET...` (it was passing an access token); scope checked before `make check` runs worker code; already-dirty files hashed; `*` stays inside a directory; runs refuse to start with secret files in the repo; `--context` limited to non-secret repo files; run dirs get a pid suffix; gate inspects the tree even after a failed run |
| secrets | Grok 13; Gemini 20 | Databento key moves to `~/.config/ust-alpha/secrets.env` (outside the repo), errors redacted, quote script runs in this repo's env; `scan-secrets` pre-commit hook; `.gitignore` covers parquet/dbn/key files; CLAUDE.md git rule tightened |
| SQL and data | Grok 9; Gemini 8; Codex 12, 13, 22 | column names validated and quoted, paths and window bounds bound or validated; empty symbol list rejected; signed-flow coverage keeps every traded second (ZN 8.6% not 9.6%); month-end excludes the truncated last month |
| time zones and units | Grok 10, 14; Gemini 16, 17 | naive intraday Yahoo index rejected; unverified contract specs (Z3N, TWE) need an explicit opt-in |
| causality check | Codex 2; Gemini 10 | `assert_causal` adds a truncation check, shuffles non-numeric future inputs, compares non-numeric outputs, refuses input mutation, needs >= 10 timestamps |
| citation cache | Grok 15; Gemini 15 | only stable answers cached (200/404/410), atomic writes, per-key locks; macOS DNS errors recognised; archive year follows the clock |
| skills and docs | Codex 16; Grok 1-3, 6; Gemini 19 | optimizer objective sign fixed (−α'x for yield forecasts); holdout rule no longer contradicts the consumed window; stale paths fixed; README, ROADMAP, new `research/README.md`; round-1 notebook and files marked archived |
| reproducibility | Codex 21; Grok 8; Gemini 3, 4, 9 | `make ideas` rebuilds every idea output; CI runs `make ideas-check` (drift) and `make notebooks-ci`; notebooks declare needs (local data, network) and are skipped loudly; the runner writes only after a clean run under the size limit; generated files carry a banner; generated briefs moved to `research/briefs/generated/` |
| usage tool | Gemini 11 | description now says the Grok refresh starts grok (which contacts its server); binary checked first |

## Planned (in `docs/ROADMAP.md`, next phase)
Codex 1, 3, 4, 8, 10, 11, 14, 15; Grok 1, 5, 7, 11; Gemini 5, 6, 7, 12, 14: targets with latency and
masks, cost and fill model, purged walk-forward and gates G1-G5, structured trials logger, factor
interface, moving and fixing the round-3 quick tests (half-hour buckets, full-sample quantiles, roll
crossings), CME session ids, Databento ingest with manifests, point-in-time event availability,
data-readiness check per idea instead of `data_access` alone, and an isolated git worktree for
fleet edit runs (Codex 5, Gemini 1) before any worker gets write access.

## Not done, with reasons
| finding | reason |
|---|---|
| Gemini 6: `trials.csv` uses CRLF line endings | not true (`file` reports plain CSV text); the schema point is planned |
| Gemini 11: make the Grok refresh opt-in | the user asked for current numbers in one command; the behaviour is now stated plainly and `--no-refresh` exists |
| Codex 18: citation fetches need public-only egress | real but low risk on this machine (agent URLs are public papers); noted for when verification runs unattended |
| Codex 19: separate quote, identity and claim support | agreed in principle; `id_verified` and fuzzy matches will be shown as a separate evidence status when the idea list is next rebuilt |
| Codex 20 / Gemini 14: stricter import validation, catalog performance | partly done (book and ranking code); the rest is minor and scheduled with the catalog refactor |
| Gemini 21: prompts passed as argv | Grok and agy take the prompt as an argument in headless mode; largest prompt so far ~150 KB, well under macOS limits |
