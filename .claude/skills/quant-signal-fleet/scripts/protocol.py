"""Validate registration, worker data, Round 2 selection, gates and blind replay."""

import argparse
import ast
import csv
import operator
import sys
from pathlib import Path

from _evidence import (
    bound_extract,
    extract_receipt,
    replay_receipt,
    same_candidate,
    verified_json,
)
from _inputs import (
    PLACEHOLDER,
    artifact,
    checked_bytes,
    digest,
    encoded,
    file_sha256,
    filled,
    finite,
    identifier,
    identifiers,
    items,
    mapping,
    parse_json,
    read_json,
    sha256,
    write_once,
)
from _registration import Registration, registration

_AST_FIELDS = {
    "SIGNAL_ID": "signal_id",
    "RESEARCHER": "researcher",
    "FAMILY_ID": "family_id",
    "SELECTION_RULE": "selection",
    "DECLARED_VARIANTS": "variants",
}
_RECEIPT_CHECKS = ("causality", "timing", "costs", "calendar", "quality", "robustness")
_CHECKS = (*_RECEIPT_CHECKS, "rounds", "multiplicity", "neighbourhood")
_COMPARE = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
}


def literal(node: ast.AST) -> object:
    if isinstance(node, (ast.Tuple, ast.List)):
        return [literal(element) for element in node.elts]
    if isinstance(node, ast.Dict):
        fields: dict[str, object] = {}
        for key, value in zip(node.keys, node.values, strict=True):
            if not isinstance(key, ast.Constant) or not isinstance(key.value, str):
                raise ValueError("literal declaration objects need string keys")
            if key.value in fields:
                raise ValueError("duplicate literal field")
            fields[key.value] = literal(value)
        return fields
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "VariantSpec"
    ):
        if len(node.args) != 3 or node.keywords:
            raise ValueError("VariantSpec requires literal id, reason and spec")
        return dict(zip(("id", "reason", "spec"), map(literal, node.args), strict=True))
    return ast.literal_eval(node)


def python_declaration(raw: str) -> dict[str, object]:
    declaration: dict[str, object] = {}
    for index, statement in enumerate(ast.parse(raw).body):
        if (
            index == 0
            and isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        ):
            continue
        match statement:
            case ast.Assign(targets=[ast.Name(id=name)], value=value):
                field = _AST_FIELDS.get(name)
            case ast.AnnAssign(target=ast.Name(id=name), value=value):
                field = _AST_FIELDS.get(name)
            case _:
                raise ValueError(
                    "Python declaration may contain only one literal assignment per field"
                )
        if field is None or field in declaration or value is None:
            raise ValueError("unexpected, duplicate or unassigned Python declaration field")
        declaration[field] = literal(value)
    if "family_id" not in declaration and "variants" in declaration:
        declaration["families"] = declaration.pop("variants")
    return declaration


def inventory(data: object, reg: Registration) -> tuple[str, set[str]]:
    declaration = mapping(data, "Round-2 declaration")
    if declaration.get("signal_id") != reg.policy["signal_id"]:
        raise ValueError("declaration signal differs from registration")
    researcher = identifier(declaration.get("researcher"), "researcher")
    if researcher not in identifiers(reg.policy["researchers"], "researcher"):
        raise ValueError("unregistered Round-2 researcher")
    if declaration.get("selection") != reg.selection:
        raise ValueError("use the registered development metric, direction and stable tie rule")
    if "families" in declaration:
        if "variants" in declaration or "family_id" in declaration:
            raise ValueError("declare each family exactly once")
        families = mapping(declaration["families"], "families")
    else:
        family = identifier(declaration.get("family_id"), "family")
        families = {family: declaration.get("variants")}
    if families.keys() != set(reg.families):
        raise ValueError("freeze all registered families together")
    ids: set[str] = set()
    specs: set[bytes] = set()
    for family_rows in families.values():
        variants = items(family_rows, "variants")
        if not 1 <= len(variants) <= reg.variant_cap:
            raise ValueError("variant count is outside the registered per-family cap")
        for variant in variants:
            row = mapping(variant, "variant")
            variant_id = identifier(row.get("id"), "variant")
            filled(row.get("reason"), "variant reason")
            spec = mapping(row.get("spec"), "variant specification")
            serialized = encoded(spec)
            if not spec or PLACEHOLDER.search(serialized.decode()):
                raise ValueError("variant specification must be filled")
            if variant_id in ids or serialized in specs:
                raise ValueError("duplicate variant ID or specification across families")
            ids.add(variant_id)
            specs.add(serialized)
    if len(ids) > reg.total_cap:
        raise ValueError("variants exceed the cumulative registered budget")
    return researcher, ids


def selection_pick(
    scores: dict[str, object], registered_ids: set[str], direction: str
) -> str | None:
    seen: set[str] = set()
    values: dict[str, float] = {}
    for trial in items(scores.get("trials"), "development trial inventory"):
        row = mapping(trial, "development trial")
        variant_id = identifier(row.get("id"), "trial")
        if variant_id in seen or variant_id not in registered_ids:
            raise ValueError("duplicate or undeclared trial")
        seen.add(variant_id)
        if row.get("status") == "scored" and row.keys() == {"id", "status", "development_score"}:
            values[variant_id] = finite(row["development_score"], "development score")
        elif row.get("status") == "failed" and row.keys() == {"id", "status", "reason"}:
            filled(row["reason"], "failed trial reason")
        else:
            raise ValueError("trial needs a development score or a documented failure")
    if seen != registered_ids:
        raise ValueError("score inventory must include every declared trial, including failures")
    select = max if direction == "max" else min
    return select(sorted(values), key=values.__getitem__) if values else None


def round2(args: argparse.Namespace, reg: Registration) -> dict[str, object]:
    raw = args.declaration.read_bytes()
    match args.declaration.suffix.lower():
        case ".py":
            data = python_declaration(raw.decode())
        case ".json":
            data = parse_json(raw.decode())
        case _:
            raise ValueError("use a Python or JSON variant declaration")
    researcher, variant_ids = inventory(data, reg)
    extract = bound_extract(
        checked_bytes(args.extract_receipt, args.extract_receipt_sha256, "extract receipt"),
        reg,
        "development",
    )
    extract_sha = file_sha256(args.extract)
    if extract["extract_sha256"] != extract_sha:
        raise ValueError("development extract differs from the checked bytes")
    freeze = {
        "kind": "round2_freeze",
        "registration_sha256": reg.sha,
        "signal_id": reg.policy["signal_id"],
        "researcher": researcher,
        "variant_ids": sorted(variant_ids),
        "selection": reg.selection,
        "declaration_sha256": sha256(raw),
        "scorer_sha256": file_sha256(args.scorer),
        "extract_sha256": extract_sha,
        "extract_receipt_sha256": args.extract_receipt_sha256,
    }
    raw_freeze = encoded(freeze)
    frozen = args.ledger / f"{freeze['signal_id']}.{researcher}.json"
    if args.results is None:
        if any((args.frozen_sha256, args.scores, args.scores_sha256)):
            raise ValueError("check results and bound scores together")
        write_once(frozen, raw_freeze)
        return {"freeze_sha256": sha256(raw_freeze), "declared": len(variant_ids)}
    if args.scores is None:
        raise ValueError("a reported pick requires owner-bound development scores")
    if checked_bytes(frozen, args.frozen_sha256, "pre-score freeze") != raw_freeze:
        raise ValueError(
            "declaration, scorer or development input differs from the pre-score freeze"
        )
    scores = verified_json(args.scores, args.scores_sha256, "owner-scored development trials")
    if scores.get("freeze_sha256") != args.frozen_sha256 or scores.keys() != {
        "freeze_sha256",
        "trials",
    }:
        raise ValueError("development scores must identify the exact pre-score freeze")
    pick = selection_pick(scores, variant_ids, reg.selection["direction"])
    if read_json(args.results) != {"scores_sha256": args.scores_sha256, "pick": pick}:
        raise ValueError("reported pick differs from the bound development-only selection")
    return {
        "kind": "round2_selection",
        "registration_sha256": reg.sha,
        "researcher": researcher,
        "variant_ids": sorted(variant_ids),
        "development_extract_sha256": extract_sha,
        "pick": pick,
        "declared": len(variant_ids),
        "freeze_sha256": args.frozen_sha256,
        "scores_sha256": args.scores_sha256,
    }


def checked_evidence(
    root: Path, refs: dict[str, object], name: str, bundle: dict[str, object]
) -> dict[str, object]:
    receipt = mapping(parse_json(artifact(root, refs[name], name).decode()), name)
    same_candidate(receipt, bundle)
    if receipt.get("check") != name:
        raise ValueError("evidence identifier differs from its registered check")
    return receipt


def probability(value: object, label: str) -> float:
    number = finite(value, label)
    if not 0 <= number <= 1:
        raise ValueError(f"{label} must be in [0, 1]")
    return number


def multiplicity(
    receipt: dict[str, object], reg: Registration, root: Path, rounds: dict[str, object]
) -> bool:
    raw = artifact(root, receipt.get("trial_ledger"), "full trial ledger")
    trials = items(parse_json(raw.decode()), "full trial ledger")
    ids: set[str] = set()
    hypotheses: set[str] = set()
    replayed: set[str] = set()
    raw_p: dict[str, float] = {}
    sharpes: dict[str, float] = {}
    first_round: set[str] = set()
    followups: set[tuple[str, str]] = set()
    for item in trials:
        row = mapping(item, "multiplicity trial")
        trial_id = identifier(row.get("id"), "trial")
        hypothesis = identifier(row.get("hypothesis"), "hypothesis")
        if trial_id in ids:
            raise ValueError("duplicate trial in full ledger")
        ids.add(trial_id)
        status = row.get("status")
        stage = row.get("stage")
        if stage == "round1":
            first_round.add(identifier(row.get("researcher"), "researcher"))
        elif stage == "round2":
            pair = (
                identifier(row.get("researcher"), "researcher"),
                identifier(row.get("variant_id"), "variant"),
            )
            if pair in followups:
                raise ValueError("duplicate Round-2 trial inventory row")
            followups.add(pair)
        elif stage not in ("exploratory", "merge", "audit"):
            raise ValueError("trial ledger must identify every trial stage")
        if status == "replay":
            replayed.add(hypothesis)
            continue
        if hypothesis in hypotheses:
            raise ValueError("mark exact repeated hypotheses as replays")
        hypotheses.add(hypothesis)
        if status == "scored":
            raw_p[trial_id] = probability(row.get("p_value"), "registered raw p-value")
            sharpes[trial_id] = finite(row.get("sharpe"), "per-period Sharpe")
        elif status == "failed":
            filled(row.get("reason"), "failed trial reason")
        else:
            raise ValueError("invalid status in full trial ledger")
    if first_round != set(identifiers(reg.policy["researchers"], "researcher")) or followups != {
        (name, variant)
        for name, selection in mapping(rounds.get("round2"), "Round-2 selections").items()
        for variant in identifiers(
            mapping(
                parse_json(artifact(root, selection, "Round-2 selection").decode()), "selection"
            ).get("variant_ids"),
            "variant",
        )
    }:
        raise ValueError("full trial ledger must account for every lane and frozen variant")
    calculation = mapping(
        parse_json(artifact(root, receipt.get("record"), "registered calculation").decode()),
        "registered calculation",
    )
    inference = mapping(reg.policy["inference"], "inference")
    if calculation.get("estimator") != inference["multiplicity"]:
        raise ValueError("multiplicity calculation differs from the registered estimator")
    adjusted = mapping(calculation.get("holm"), "Holm adjusted p-values")
    if not raw_p or adjusted.keys() != raw_p.keys() or replayed - hypotheses:
        raise ValueError("trial, replay and Holm inventories do not reconcile")
    p_inputs = mapping(calculation.get("raw_p_values"), "Holm input p-values")
    sr_inputs = mapping(calculation.get("per_period_sharpes"), "DSR input Sharpes")
    count = calculation.get("dsr_trial_count")
    if (
        type(count) is not int
        or count != len(hypotheses)
        or {key: probability(value, "Holm input p-value") for key, value in p_inputs.items()}
        != raw_p
        or {key: finite(value, "DSR input Sharpe") for key, value in sr_inputs.items()} != sharpes
        or any(
            probability(adjusted[key], "Holm adjusted p-value") < value
            for key, value in raw_p.items()
        )
    ):
        raise ValueError("DSR or Holm evidence does not reconcile with the full search")
    dsr = probability(calculation.get("dsr"), "DSR")
    return dsr >= probability(inference.get("min_dsr", 0.95), "minimum DSR")


def precondition(
    name: str,
    evidence: dict[str, object],
    reg: Registration,
    root: Path,
    rounds: dict[str, object],
    extract_sha: object,
    *,
    profile: str,
) -> bool:
    if name in _RECEIPT_CHECKS:
        if not artifact(root, evidence.get("record"), f"{name} record").strip():
            raise ValueError("empty precondition evidence record")
        if evidence.get("status") not in ("pass", "fail"):
            raise ValueError(
                "precondition receipts need a pass or fail verdict and source evidence"
            )
        return evidence["status"] == "pass"
    if name == "rounds":
        roster = set(identifiers(reg.policy["researchers"], "researcher"))
        first = mapping(evidence.get("round1"), "Round-1 receipts")
        second = mapping(evidence.get("round2"), "Round-2 selections")
        if first.keys() != roster or second.keys() != roster:
            return False
        picked = False
        for researcher in sorted(roster):
            if not artifact(root, first[researcher], "sealed Round-1 intake").strip():
                return False
            selection = mapping(
                parse_json(artifact(root, second[researcher], "Round-2 selection").decode()),
                "selection",
            )
            variants = identifiers(selection.get("variant_ids"), "variant")
            pick = selection.get("pick")
            if (
                selection.get("kind") != "round2_selection"
                or selection.get("researcher") != researcher
                or selection.get("registration_sha256") != reg.sha
                or selection.get("development_extract_sha256") != extract_sha
                or not variants
                or "pick" not in selection
                or (pick is not None and pick not in variants)
            ):
                return False
            picked |= pick is not None
        return profile == "primary" or picked
    if name == "multiplicity":
        return multiplicity(evidence, reg, root, rounds)
    neighbours = mapping(evidence.get("net_by_neighbour"), "registered neighbour net")
    inference = mapping(reg.policy["inference"], "inference")
    if neighbours.keys() != set(identifiers(inference.get("neighbours"), "neighbour")):
        raise ValueError("neighbourhood must cover the registered perturbations")
    values = [finite(value, "neighbour net") for value in neighbours.values()]
    return bool(values) and max(values) > 0


def matches(rule: dict[str, object], values: dict[str, object]) -> bool:
    metric = str(rule["metric"])
    return _COMPARE[str(rule["operator"])](
        finite(values.get(metric), metric), finite(rule["threshold"], "kill threshold")
    )


def kill_state(rule: dict[str, object], evidence: dict[str, object]) -> str:
    values = mapping(evidence.get("values"), "kill evidence values")
    if "prerequisite" in rule and not matches(
        mapping(rule["prerequisite"], "prerequisite"), values
    ):
        return "not_applicable"
    if rule["predicate"] == "threshold":
        fired = matches(rule, values)
    else:
        baseline = finite(values.get("baseline"), "decay baseline")
        limit = finite(rule["limit"], "decay limit")
        if baseline <= 0:
            return "not_applicable"
        recent = finite(values.get("recent"), "recent decay effect")
        fired = recent < baseline * (1 - limit)
    return "fail" if fired else "pass"


def economics(bundle: dict[str, object], phase: str, floors: dict[str, float]) -> dict[str, str]:
    if phase == "qualify" and "holdout" in bundle:
        raise ValueError("qualification cannot see holdout metrics")
    dev = mapping(bundle.get("development"), "development metrics")
    val = mapping(bundle.get("validation"), "validation metrics")
    decisions = {
        "development_net_floor": finite(dev.get("net_mean"), "development net")
        > floors["development_net_floor"],
        "development_min_net_t": finite(dev.get("net_t"), "development t")
        >= floors["development_min_net_t"],
        "validation_net_floor": finite(val.get("net_mean"), "validation net")
        > floors["validation_net_floor"],
    }
    if phase == "holdout":
        holdout = mapping(bundle.get("holdout"), "holdout metrics")
        decisions |= {
            "holdout_net_floor": finite(holdout.get("net_mean"), "holdout net")
            > floors["holdout_net_floor"],
            "holdout_min_net_t": finite(holdout.get("net_t"), "holdout t")
            >= floors["holdout_min_net_t"],
        }
    return {key: "pass" if passed else "fail" for key, passed in decisions.items()}


def gate(args: argparse.Namespace, reg: Registration) -> dict[str, object]:
    root = args.metrics.resolve().parent
    bundle = verified_json(args.metrics, args.metrics_sha256, "owner-scored candidate metrics")
    if bundle.get("registration_sha256") != reg.sha or bundle.get("profile") != args.profile:
        raise ValueError("candidate metrics differ from the frozen registration or profile")
    candidate_id = identifier(bundle.get("candidate_id"), "candidate")
    candidate_sha = digest(bundle.get("candidate_sha256"), "candidate")
    if sha256(artifact(root, bundle.get("candidate"), "candidate specification")) != candidate_sha:
        raise ValueError("candidate specification and metrics do not agree")
    extract = bound_extract(
        artifact(root, bundle.get("development_extract"), "development extract receipt"),
        reg,
        "development",
    )
    bound_extract(
        artifact(root, bundle.get("validation_extract"), "validation extract receipt"),
        reg,
        "validation",
    )
    ledger_sha = sha256(
        artifact(root, bundle.get("development_ledger"), "scored development ledger")
    )
    if args.phase == "holdout":
        check_claim(args, reg, bundle)
    elif args.claim is not None or args.claim_sha256 is not None:
        raise ValueError("qualification cannot use a holdout claim")
    numeric = economics(bundle, args.phase, reg.gates[args.profile])
    kills = {str(row["id"]): row for row in reg.kills if row["phase"] in ("qualify", args.phase)}
    if kills.keys() & (set(_CHECKS) | numeric.keys()):
        raise ValueError("kill IDs may not shadow protocol checks")
    checks = dict.fromkeys((*_CHECKS, *kills, *numeric), "not_evaluated")
    refs = mapping(bundle.get("evidence"), "evidence references")
    if refs.keys() - (set(_CHECKS) | kills.keys()):
        raise ValueError("unexpected evidence for this phase")
    report = {
        "kind": "gate",
        "phase": args.phase,
        "profile": args.profile,
        "registration_sha256": reg.sha,
        "original_registration_sha256": reg.original_sha,
        "candidate_id": candidate_id,
        "candidate_sha256": candidate_sha,
        "checks": checks,
        "metrics_sha256": args.metrics_sha256,
        "development_extract_sha256": extract["extract_sha256"],
        "development_ledger_sha256": ledger_sha,
        "development_sha256": sha256(encoded(bundle["development"])),
        "validation_sha256": sha256(encoded(bundle["validation"])),
        "qualification_basis_sha256": qualification_basis(bundle, reg),
    }
    rounds: dict[str, object] = {}
    for name in (*_CHECKS, *kills):
        if name not in refs:
            return {**report, "status": "blocked"}
        evidence = checked_evidence(root, refs, name, bundle)
        if name in kills:
            if (
                evidence.get("source") != kills[name]["evidence"]
                or not artifact(
                    root,
                    evidence.get("record"),
                    "registered kill evidence",
                ).strip()
            ):
                raise ValueError("missing registered source for kill predicate")
            checks[name] = kill_state(kills[name], evidence)
        else:
            if name == "rounds":
                rounds = evidence
            passed = precondition(
                name,
                evidence,
                reg,
                root,
                rounds,
                extract["extract_sha256"],
                profile=args.profile,
            )
            checks[name] = "pass" if passed else "fail"
        if checks[name] == "fail":
            verdict = kills[name]["consequence"] if name in kills else "rejected"
            return {
                **report,
                "status": verdict if args.phase == "holdout" else "ineligible",
                "registry_status": verdict,
            }
    for key, state in numeric.items():
        checks[key] = state
        if state == "fail":
            verdict = "watch" if key == "holdout_min_net_t" else "rejected"
            return {
                **report,
                "status": verdict if args.phase == "holdout" else "ineligible",
                "registry_status": verdict,
            }
    if args.phase == "qualify":
        return {**report, "status": "eligible"}
    return {**report, "status": "validated", "registry_status": "validated"}


def qualification_basis(bundle: dict[str, object], reg: Registration) -> str:
    base = {key: value for key, value in bundle.items() if key != "holdout"}
    final_kills = {str(row["id"]) for row in reg.kills if row["phase"] == "holdout"}
    base["evidence"] = {
        key: value
        for key, value in mapping(base.get("evidence"), "evidence references").items()
        if key not in final_kills
    }
    return sha256(encoded(base))


def check_claim(args: argparse.Namespace, reg: Registration, bundle: dict[str, object]) -> None:
    if args.claim is None:
        raise ValueError("holdout verdict requires a completed custodian claim")
    raw = checked_bytes(args.claim, args.claim_sha256, "completed custodian claim")
    records = [mapping(parse_json(line), "claim record") for line in raw.decode().splitlines()]
    if len(records) != 2:
        raise ValueError("holdout claim has no completed run")
    claimed, finished = records
    same_candidate(claimed, bundle)
    if (
        claimed.get("status") != "claimed"
        or claimed.get("registration_sha256") != reg.sha
        or claimed.get("profile") != args.profile
        or finished.get("status") != "finished"
        or type(finished.get("returncode")) is not int
        or finished["returncode"] != 0
        or finished.get("result_sha256") != sha256(encoded(bundle.get("holdout")))
        or claimed.get("development_sha256") != sha256(encoded(bundle.get("development")))
        or claimed.get("validation_sha256") != sha256(encoded(bundle.get("validation")))
        or claimed.get("qualification_basis_sha256") != qualification_basis(bundle, reg)
    ):
        raise ValueError("holdout results differ from the admitted candidate or completed run")


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    for name in ("prereg", "extract", "round2", "gate", "replay"):
        command = commands.add_parser(name)
        command.add_argument("registration", type=Path)
        command.add_argument("--baseline-sha256", help="original Markdown digest before amendments")
        command.add_argument("--registration-sha256", required=name != "prereg")
    extract = commands.choices["extract"]
    extract.add_argument("extract", type=Path)
    extract.add_argument("--expected-ids", type=Path, required=True)
    extract.add_argument("--reader", type=Path, required=True)
    extract.add_argument(
        "--split", choices=("worker", "development", "validation"), default="worker"
    )
    rnd = commands.choices["round2"]
    rnd.add_argument("declaration", type=Path)
    for arg in ("scorer", "extract", "extract-receipt", "ledger"):
        rnd.add_argument(f"--{arg}", type=Path, required=True)
    rnd.add_argument("--extract-receipt-sha256", required=True)
    rnd.add_argument("--frozen-sha256")
    rnd.add_argument("--scores", type=Path)
    rnd.add_argument("--scores-sha256")
    rnd.add_argument("--results", type=Path)
    decide = commands.choices["gate"]
    decide.add_argument("metrics", type=Path)
    decide.add_argument("--metrics-sha256", required=True)
    decide.add_argument("--profile", choices=("primary", "followup"), required=True)
    decide.add_argument("--phase", choices=("qualify", "holdout"), default="qualify")
    decide.add_argument("--claim", type=Path)
    decide.add_argument("--claim-sha256")
    replay = commands.choices["replay"]
    for arg in ("qualification", "original", "independent", "extract"):
        replay.add_argument(f"--{arg}", type=Path, required=True)
    replay.add_argument("--qualification-sha256", required=True)
    replay.add_argument("--snapshot-sha256", required=True)
    return cli


def main() -> int:
    args = parser().parse_args()
    try:
        reg = registration(args.registration, args.baseline_sha256, args.registration_sha256)
        status = 0
        match args.command:
            case "prereg":
                report = {
                    "registration_sha256": reg.sha,
                    "original_registration_sha256": reg.original_sha,
                    "gates": reg.gates,
                }
            case "extract":
                report = extract_receipt(
                    reg, args.extract, args.expected_ids, args.reader, args.split
                )
            case "round2":
                report = round2(args, reg)
            case "gate":
                report = gate(args, reg)
                status = int(report["status"] in {"blocked", "ineligible"})
            case "replay":
                qualified = verified_json(
                    args.qualification, args.qualification_sha256, "qualification receipt"
                )
                report = replay_receipt(
                    reg,
                    qualified,
                    args.qualification_sha256,
                    args.snapshot_sha256,
                    args.original,
                    args.independent,
                    args.extract,
                )
            case _:
                raise ValueError("unknown subcommand")
        sys.stdout.buffer.write(encoded(report))
    except (
        OSError,
        ValueError,
        TypeError,
        SyntaxError,
        OverflowError,
        RecursionError,
        csv.Error,
    ) as exc:
        print(f"protocol check failed: {exc}", file=sys.stderr)
        return 2
    return status


if __name__ == "__main__":
    raise SystemExit(main())
