# Workflow command reference

Use Python 3.11+ and the approved interpreter prefix from the
[adapter](fleet.md#adapter-example). The examples use `RUN` for that prefix and assume paths
to scripts in [scripts/](../scripts/). The helper scripts use only the standard library.
Store the source and SHA-256 of each approval in an owner-controlled record. A CLI digest
must come from that record. Keep worker output and any claim of authority it carries in the
untrusted intake area. Store restricted commands and their output privately.

## Registration and extract

```text
RUN protocol.py prereg REG.md
RUN protocol.py prereg REG.md --baseline-sha256 ORIGINAL_SHA
RUN protocol.py extract REG.md SAFE.csv --registration-sha256 REG_SHA --expected-ids IDS.json --reader READER.py
RUN protocol.py extract REG.md DEV.csv --registration-sha256 REG_SHA --expected-ids DEV_IDS.json --reader READER.py --split development
```

Copy [the Markdown template](../assets/preregistration.md). Give the original one fenced
`toml` policy block, with study rationale in prose. For an existing prose registration add
the equivalent machine-readable policy before freezing it. The same fields work in a
standalone TOML original. Use one dated Markdown Amendments section for append-only changes.
The heading is `### YYYY-MM-DD — reason` or a dated bold paragraph. Put evidence and details
beneath each entry. An optional amendment block may tighten `[gates.followup]`. Pass
`--baseline-sha256` on every command against amended Markdown. Preserve all original bytes
up to the Amendments heading.

The `windows` policy lists development, validation, `holdout` and/or `holdout_forward`.
Set `protected_window` if both protected keys appear. UTC instant pairs are half-open and
use ISO timestamps ending in Z or +00:00. Date pairs are inclusive UTC calendar dates. Use
instants for precise session bounds. `seen` takes an empty list, one interval or a list of
intervals. List any known relevant exposure and review it against the active footprint.

Emit a CSV from the actual scoring reader with these columns:

- `row_id, split, feature_start, available_at, decision_at, entry_at, exit_bar_start,
  exit_at, deadline_at, mark_status`
- `contract, session, segment`, repeated with each prefix `feature_`, `entry_` and `exit_`

Use `marked` or `missing` for the mark status. Leave exit clocks empty for a missing mark.
Check actual raw data and derived lineage separately under the approved read policy. The
expected-ID file maps each requested split to the independent complete list of unique row
IDs. The receipt pins the exact extract, reader and expected calendar bytes. Use separate
development-only and validation receipts for the specific scorer inputs.

## Round 2, gate and replay

```text
RUN protocol.py round2 REG.md DECL.py --registration-sha256 REG_SHA --scorer SCORER.py --extract DEV.csv --extract-receipt DEV.json --extract-receipt-sha256 DEV_RECEIPT_SHA --ledger ROUND2_FREEZES
RUN protocol.py round2 REG.md DECL.py --registration-sha256 REG_SHA --scorer SCORER.py --extract DEV.csv --extract-receipt DEV.json --extract-receipt-sha256 DEV_RECEIPT_SHA --ledger ROUND2_FREEZES --frozen-sha256 FREEZE_SHA --scores SCORES.json --scores-sha256 SCORES_SHA --results PICK.json
RUN protocol.py gate REG.md METRICS.json --registration-sha256 REG_SHA --metrics-sha256 METRICS_SHA --profile followup
RUN protocol.py replay REG.md --registration-sha256 REG_SHA --qualification GATE.json --qualification-sha256 GATE_SHA --original ORIGINAL.csv --independent INDEPENDENT.csv --extract DEV.csv --snapshot-sha256 SNAPSHOT_SHA
```

Use the [JSON](../assets/round2-declaration.json) or [Python](../assets/round2_declaration.py)
declaration. Python is parsed as literal assignments without importing the module. Put runtime
code in the separately frozen scorer. A declaration with several families uses `families`
(or a literal family-to-list `DECLARED_VARIANTS`) and a registered cumulative budget. The
first invocation claims the one pre-score freeze for that researcher. Keep its digest privately.
A scorer run uses only pinned development data and the registered metric, and its owner-approved
score file has `freeze_sha256` and `trials`. Trial rows contain `id`, `status: scored` and
`development_score`, or `id`, `status: failed` and `reason`. The pick file has
`scores_sha256` and `pick` (null for all failed). The helper reconciles the complete list
and emits the selection receipt.

The owner-scored metrics object contains:

- `registration_sha256`, `profile`, `candidate_id`, `candidate_sha256`, and artifact
  references `candidate`, `development_extract`, `validation_extract`, `development_ledger`.
- `development` with `net_mean, net_t`, and `validation` with `net_mean`. The completed
  holdout adds `holdout` from the protected result. All values must be finite.
- `evidence` maps checks to approved JSON artifact references. An artifact reference is an
  object with `path` (relative to the metrics directory) and `sha256`. Evidence must carry
  the same registration and candidate identifiers and hashes plus its `check` name.

Use these evidence checks in order:

| Check | Required evidence fields |
| --- | --- |
| `causality, timing, costs, calendar, quality, robustness` | `status` pass/fail and `record` reference to reviewed output of the applicable study checks |
| `rounds` | `round1` references to sealed intake per lane and `round2` references to each lane's reconciled selection. A follow-up needs at least one pick. |
| `multiplicity` | `trial_ledger` and a `record` reference to the registered calculation |
| `neighbourhood` | Finite `net_by_neighbour` covering registered `inference.neighbours`. At least one is positive. |
| Ordered kill IDs | `source` matches the registered evidence ID, with a `record` reference and `values` for the predicate and prerequisite. Decay uses `baseline` and, for a positive baseline, `recent`. |

Trial ledger rows use `id, hypothesis, stage, status` plus `researcher` for Round 1 and
`researcher, variant_id` for Round 2. Use `round1, round2, exploratory, merge, audit`
as stages. Scored rows carry a registered `p_value` and per-period `sharpe`. Failed rows
carry a reason. Exact replays link by hypothesis and count once for inference while retaining
all attempt rows. Reuse [the statistics implementation](../../quant-alpha-research/scripts/qar.py)
for Holm, DSR and neighbourhood evidence or use the registered market estimator. The
calculation record names the `estimator` from `inference.multiplicity` and reports
`raw_p_values`, `per_period_sharpes`, `holm`, `dsr` and `dsr_trial_count`. Give trial IDs
as keys in the p-value and Sharpe maps. The fleet wrapper reconciles the estimator inputs and
applies the registered `inference.min_dsr` floor, which defaults to 0.95.

See [gate defaults](study-design.md#round-2-and-gates). To override numeric cutoffs put
`development_net_floor`, `development_min_net_t`, `validation_net_floor`,
`holdout_net_floor` or `holdout_min_net_t` in the pre-result profile.
`round2.max_variants` overrides the per-family cap. Set `max_total_variants` for multiple
families. For each kill, set `phase` to `qualify` or `holdout`, `predicate` to
`threshold` (metric, operator, threshold) or `decay` (drop limit as a fraction), and
`consequence` to `rejected` or `watch`. Optional `prerequisite` uses the same metric,
operator and threshold fields. Qualify returns 0 for eligible, 1 for blocked or ineligible
and 2 for malformed evidence. In the holdout phase read the registry verdict from the report.

Replay ledgers contain `row_id, eligible, decision_at, entry_at, exit_at, contract,
session, side, position, entry_mark, exit_mark, cost, gross, net`. Eligible is 0/1, side
is −1/0/1, and clocks and signs must agree exactly. Supply distinct ledgers using the safe
development footprint. Register absolute tolerances in `[audit]` for position, marks and P&L.

## Claim and verdict

```text
RUN holdout_once.py snapshot SNAPSHOT.toml
RUN holdout_once.py run PLAN.md --ledger ABSOLUTE_LEDGER --registry-id ID --plan-sha256 PLAN_SHA
RUN protocol.py gate REG.md METRICS.json --registration-sha256 REG_SHA --metrics-sha256 METRICS_SHA --profile followup --phase holdout --claim CLAIM.jsonl --claim-sha256 CLAIM_SHA
```

Freeze the [snapshot manifest](../assets/snapshot.toml), [plan](../assets/holdout-plan.md)
and custody registry in a custodian-only bundle. Have the registry table for the canonical
ID state `family_id`, `footprint`, `protected_window`, its exact interval, `seen`, and
`state = "unused"`. Optional `available_after` is a UTC instant. Mint IDs once per approved
question and footprint; all worktrees use the private absolute ledger from the plan.

The snapshot manifest hashes runner, candidate, dependency and resource bytes. List all
files below its dedicated source directory. `workdir` and `imports` are relative within
that directory. The compiled or packaged environment must be approved and pinned with the
snapshot when required. The helper verifies the interpreter executable, copies exact bytes
to a private directory and starts isolated Python with explicit import directories and a
minimal environment. The runner uses `FLEET_PROTECTED_ROOT` only after the claim and writes
`result.json` with finite `net_mean, net_t` to `FLEET_OUTPUT_DIR`. Captured logs and
diagnostics remain there. The plan's protected input digests must come from approved upstream
inventory without opening the window. The result receipt binds the completed output and
original scored split metrics. Post-run commands consume frozen results only.

Exit 1 means the claim already exists. Exit 2 means preflight failed. Exit 3 means the claim
was consumed and execution failed or was interrupted. Inspect the durable ledger after any
failure. The helper relies on a custodian-controlled filesystem and trusted approvals.

## Briefs, runtime and intake

```text
RUN fleet_ops.py brief TASK.md --root INPUTS --mode edit --memory MEMORY.md --rules RULES.md --allow 'lane/**' --allow-command 'APPROVED_PREFIX' --check 'FORMAT_COMMAND' --check 'CHECK_COMMAND' --continuation
RUN fleet_ops.py verify-model LOG --format stderr --model APPROVED_ID --effort APPROVED_EFFORT --quota-line 'EXACT_ERROR'
RUN fleet_ops.py intake GATE.json --root WORKTREE --scope lane --require lane/REPORT.md --require lane/results.json --require lane/study.py
```

Use `brief` as a fallback if the launcher lacks prompt assembly. Edit mode needs
standing memory, project rules, a scope and individual check commands. Read mode takes approved
attachments and read tools. Add `--include` for each curated file. Keep approved input roots
separate from protected mounts. The builder screens common secret forms and symlink paths.
Execution permissions come from the launcher.

`verify-model` reads separately captured stderr, `--format combined` for a uniquely delimited
launcher log, or `--format jsonl --run-id ID` for launcher-owned `model_used` JSON records.
Such records have `run_id, model, effort, evidence`. With JSONL add `--stderr PATH` to see
quota diagnostics. In raw stderr use actual `model:` and `reasoning effort:` records,
including later updates. Use a normalized feed for providers whose runtime fields differ or
whose stderr includes prompt text. Compare all runtime records to the exact approved preset.
For identities encoding effort, omit the effort option. Repeat `--quota-line` for exact
provider errors or `--quota-code` for structured stderr codes. Exit 3 indicates quota.

`intake` checks the launcher's `changed` paths, `out_of_scope` list, `passed` flag and
integer `make_check_rc`. Require outputs within the lane's scopes. Verify the exit code and
actual telemetry and review the full diff in addition to this check.

## Privacy

```text
RUN privacy_check.py --root STAGING --decision-size 'APPROVED_AMOUNT UNIT' PAGE.md TABLE.csv
RUN privacy_check.py --root STAGING --rule RULE --decision-size 'wing=APPROVED_AMOUNT UNIT' --decision-size 'belly=APPROVED_AMOUNT UNIT' PAGE.md NOTEBOOK.ipynb
RUN privacy_check.py --root STAGING --no-private-cost PAGE.md RESULTS.json
```

Pass one approved rule at a time. A multi-leg convention needs explicit leg labels and a
rule scope. Include a leg in each displayed size field or row. Give approved base units
when sources show them. Supply scoped artifacts from the complete release inventory,
including every staged download. Findings identify artifact ordinal and optional line, with
size values and filenames omitted. Exit 1 flags a disclosure and 2 flags unreadable or
unsupported input. The screen covers textual and structured fields. Use the
[release review](release.md#public-copies) for figures, inference across artifacts and approval.
