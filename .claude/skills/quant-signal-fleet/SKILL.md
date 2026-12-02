---
name: quant-signal-fleet
description: Orchestrate independent AI agents through quantitative trading signal research. Use for multi-agent alpha studies, factor backtests, pre-registration, Round-2 selection, one-time holdout testing, blind replication, or publishing signal results. 适用于多智能体量化研究、交易信号和因子回测、预注册、第二轮改进、一次性留出验证、独立复现及结果发布。
---

# Quant signal fleet

Use [quant-alpha-research](../quant-alpha-research/SKILL.md) for research design, estimators and
validation. Use [ai-fleet](../ai-fleet/SKILL.md) or the local launcher for CLI dispatch, permissions
and quotas. Read the project's contribution and market rules.
The helpers use the Python 3.11+ standard library.

The owner sets risk objectives, write authority and disclosure policy. The orchestrator owns
the queue, registration, reconciliation and closeout. Independent researchers use the same
brief and safe extract in separate worktrees. Count each model family once and route extra
same-family capacity to verification. The custodian alone can read the protected data and claim
its window. Only the authorized maintainer commits, pushes or publishes.

| Stage | Entry | Evidence required to exit |
| --- | --- | --- |
| 0. Queue | Candidate idea and book | Record priority, horizon rotation, history, mechanism, cost hurdle and an unused window for the question. |
| 1. Register | Feasible data, power and cost assumptions | Seal the [pre-registration](assets/preregistration.md), exposure record, gates, ordered kills and roster before scoring. |
| 2. Extract | Approved registration | Produce the worker-safe extract and reader, with fingerprints and row coverage checks. Remove protected raw and derived data physically. |
| 3. Round 1 | Same scope, brief and safe inputs for all lanes | Independently seal study code, machine-readable results, trial rows and the fixed [REPORT.md](assets/report.md) before peer exchange. |
| 4. Intake | Sealed worker outputs from either round | Verify actual runtime model and effort, file scope, privacy, repository checks and the full diff. |
| 5. Review | Every required Round-1 lane passed intake | Complete the [agreement table](assets/review-r1.md), issue binding conventions and append the dated amendment. |
| 6. Round 2 | Review and amendment in each lane | Every lane returns, including after a failed primary. Freeze declarations and scorer before scoring, account for every variant and recompute each development-only pick. Repeat intake. |
| 7. Merge and replay | Reconciled picks and complete trial ledger | Freeze one rule or record no admission. Recheck the merged executable and reconcile trades blind on the safe development extract. |
| 8. Holdout | Eligible rule, matching replay receipt and unused mature window | Seal the [plan](assets/holdout-plan.md) and snapshot. Claim once before the first protected read. Record consumption and outcome, including interrupted runs. |
| 9. Closeout | Recorded verdict or sealed unused window | Write [FINAL](assets/final.md), all trial rows, registry status, notebook and [textbook page](assets/textbook-page.md) for successes and failures. |
| 10. Release audit | Closeout drafts and blind replication evidence | Verify safe notebook execution, downloads, rendered disclosures, and consistency before authorized publication. |

- For registration, timing, both rounds and decision gates, read [study design](references/study-design.md).
  Default follow-up admission is development net t ≥ 2.5 and validation net > 0. The default
  cap is 20 declared variants per researcher per Round-2 family. Positive holdout net with
  t ≥ 1.5 defaults to `validated`. Freeze overrides in the pre-registration.
- For briefs, telemetry, intake, continuations and short owner reports, read
  [fleet operations](references/fleet.md). Keep quota-deferred required lanes pending at the
  approved settings. Checkpoint artifacts and worker memory at every completed stage.
- For first protected access and publication, read [holdout and release](references/release.md).
  Keep private-cost displays at one approved sizing convention per rule. Perform rendered
  and cross-artifact review alongside the staged scan.
- In parallel, use [literature and Deep Research](references/literature.md). Confirm plans,
  read and transcribe completed jobs, and check claims against primary evidence.
- Use the [command reference](references/tools.md) for schemas, invocation and receipt binding.
