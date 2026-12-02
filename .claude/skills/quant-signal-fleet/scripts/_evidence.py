"""Read actual input footprints and compare independent development ledgers."""

import csv
import io
import math
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

from _inputs import (
    checked_bytes,
    digest,
    file_sha256,
    filled,
    finite,
    identifiers,
    mapping,
    parse_json,
    sha256,
)
from _registration import Registration, instant

_SPLITS = ("development", "validation")
_CONTEXT = ("contract", "session", "segment")
_FOOTPRINT = {
    "row_id",
    "split",
    "feature_start",
    "available_at",
    "decision_at",
    "entry_at",
    "exit_bar_start",
    "exit_at",
    "deadline_at",
    "mark_status",
    *{f"{prefix}{key}" for prefix in ("", "feature_", "entry_", "exit_") for key in _CONTEXT},
}
_REPLAY_EXACT = ("eligible", "decision_at", "entry_at", "exit_at", "contract", "session", "side")
_REPLAY_NUMBERS = ("position", "entry_mark", "exit_mark", "cost", "gross", "net")


def rows(raw: bytes, required: set[str]) -> Iterator[dict[str, str]]:
    table = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = next(table, [])
    if len(set(header)) != len(header) or not required.issubset(header):
        raise ValueError("CSV has missing or duplicate headings")
    for row in table:
        if len(header) != len(row):
            raise ValueError(f"ragged CSV row at line {table.line_num}")
        yield dict(zip(header, row, strict=True))


def check_footprint(row: dict[str, str], reg: Registration, latency: timedelta) -> None:
    split = row["split"]
    if split not in _SPLITS:
        raise ValueError("worker extract contains an unapproved split")
    window = reg.windows[split]
    feature, available, decision, entry, deadline = (
        instant(row[key], key)
        for key in ("feature_start", "available_at", "decision_at", "entry_at", "deadline_at")
    )
    if not window.start <= feature <= available <= decision < entry <= deadline < window.end:
        raise ValueError("feature, decision or target spills outside causal worker split")
    if entry - decision < latency:
        raise ValueError("entry precedes the registered decision latency")
    if row["mark_status"] == "marked":
        start = instant(row["exit_bar_start"], "exit_bar_start")
        close = instant(row["exit_at"], "exit_at")
        if not window.start <= start < deadline or not max(start, entry) < close <= deadline:
            raise ValueError("exit uses a bar starting at the deadline or closing outside its cut")
    elif row["mark_status"] != "missing" or row["exit_bar_start"] or row["exit_at"]:
        raise ValueError("missing marks must be explicit and may not use a substitute exit")
    for key in _CONTEXT:
        expected = filled(row[key], key)
        prefixes = (
            ("feature_", "entry_", "exit_")
            if row["mark_status"] == "marked"
            else ("feature_", "entry_")
        )
        if any(row[f"{prefix}{key}"] != expected for prefix in prefixes):
            raise ValueError(f"feature or target crosses a {key} boundary")


def extract_receipt(
    reg: Registration, extract: Path, expected: Path, reader: Path, split: str
) -> dict[str, object]:
    data = extract.read_bytes()
    universe = expected.read_bytes()
    ids = mapping(parse_json(universe.decode()), "expected eligible IDs")
    splits = _SPLITS if split == "worker" else (split,)
    if ids.keys() != set(splits):
        raise ValueError("frozen expected IDs must cover the requested splits")
    expected_by_split = {key: set(identifiers(ids[key], "row ID")) for key in splits}
    if any(not ids for ids in expected_by_split.values()):
        raise ValueError("each requested split needs at least one expected row")
    rule = mapping(reg.policy["rule"], "rule")
    latency = timedelta(microseconds=math.ceil(finite(rule["latency_seconds"], "latency") * 1e6))
    seen: set[str] = set()
    for row in rows(data, _FOOTPRINT):
        row_id = row["row_id"]
        available = expected_by_split.get(row["split"], set())
        if row_id in seen or row_id not in available:
            raise ValueError("unexpected, exposed or duplicate row in extract")
        check_footprint(row, reg, latency)
        seen.add(row_id)
    if seen != set().union(*expected_by_split.values()):
        raise ValueError("extract is missing expected rows or a calendar family")
    return {
        "kind": "extract",
        "registration_sha256": reg.sha,
        "split": split,
        "extract_sha256": sha256(data),
        "reader_sha256": file_sha256(reader),
        "calendar_sha256": sha256(universe),
        "counts": {key: len(value) for key, value in expected_by_split.items()},
    }


def bound_extract(raw: bytes, reg: Registration, split: str) -> dict[str, object]:
    receipt = mapping(parse_json(raw.decode()), "extract receipt")
    if (
        receipt.get("kind") != "extract"
        or receipt.get("registration_sha256") != reg.sha
        or receipt.get("split") != split
    ):
        raise ValueError("extract receipt must identify the registered split")
    for key in ("extract_sha256", "reader_sha256", "calendar_sha256"):
        digest(receipt.get(key), key)
    return receipt


def same_candidate(receipt: dict[str, object], reference: dict[str, object]) -> None:
    for key in ("registration_sha256", "candidate_id", "candidate_sha256"):
        if receipt.get(key) != reference.get(key):
            raise ValueError(f"receipt disagrees on {key}")


def replay_rows(raw: bytes, reg: Registration, tolerance: float) -> list[dict[str, str]]:
    output = list(rows(raw, {"row_id", *_REPLAY_EXACT, *_REPLAY_NUMBERS}))
    ids = identifiers([row["row_id"] for row in output], "replay row ID")
    if not ids:
        raise ValueError("no rows in development replay")
    window = reg.windows["development"]
    for row in output:
        if row["eligible"] not in ("0", "1") or row["side"] not in ("-1", "0", "1"):
            raise ValueError("replay eligibility or sign is invalid")
        side = int(row["side"])
        for key in ("contract", "session"):
            filled(row[key], key)
        for key in ("decision_at", "entry_at", "exit_at"):
            if (row[key] or side or key == "decision_at") and not (
                window.start <= instant(row[key], key) < window.end
            ):
                raise ValueError("replay includes a non-development trade clock")
        position, cost, gross, net = (
            finite(float(row[key]), key) for key in ("position", "cost", "gross", "net")
        )
        if not math.isclose(gross - cost, net, abs_tol=tolerance, rel_tol=0):
            raise ValueError("replay gross, net and cost do not reconcile")
        if row["eligible"] == "0" and side:
            raise ValueError("ineligible replay row has a trade")
        if side and side * position <= 0:
            raise ValueError("replay position disagrees with trade side")
        if not side and any(value != 0 for value in (position, cost, gross, net)):
            raise ValueError("flat events contribute zero to the eligible-event headline")
    return output


def replay_receipt(
    reg: Registration,
    qualified: dict[str, object],
    qualified_sha: str,
    snapshot_sha: str,
    original: Path,
    independent: Path,
    extract: Path,
) -> dict[str, object]:
    if (
        qualified.get("kind") != "gate"
        or qualified.get("phase") != "qualify"
        or qualified.get("status") != "eligible"
        or qualified.get("registration_sha256") != reg.sha
    ):
        raise ValueError("blind replay requires a matching qualification receipt")
    data = checked_bytes(
        extract, qualified.get("development_extract_sha256"), "development extract"
    )
    if original.samefile(independent):
        raise ValueError("supply separate original and independent trade ledgers")
    audit = mapping(reg.policy.get("audit"), "audit tolerances")
    tolerances = {key: finite(audit.get(key), key) for key in ("position", "mark", "pnl")}
    if min(tolerances.values()) < 0:
        raise ValueError("absolute replay tolerances must be nonnegative")
    original_raw, independent_raw = original.read_bytes(), independent.read_bytes()
    if sha256(original_raw) != qualified.get("development_ledger_sha256"):
        raise ValueError("original replay ledger differs from the owner-scored candidate")
    left, right = (
        replay_rows(raw, reg, tolerances["pnl"]) for raw in (original_raw, independent_raw)
    )
    observed = {row["row_id"]: row for row in left}
    expected = {row["row_id"]: row for row in rows(data, _FOOTPRINT)}
    if observed.keys() != expected.keys():
        raise ValueError("development replay does not cover the checked extract")
    for row_id, row in observed.items():
        footprint = expected[row_id]
        if (
            footprint["split"] != "development"
            or any(row[key] != footprint[key] for key in ("decision_at", "contract", "session"))
            or (
                row["side"] != "0"
                and (
                    footprint["mark_status"] != "marked"
                    or any(row[key] != footprint[key] for key in ("entry_at", "exit_at"))
                )
            )
        ):
            raise ValueError("development replay differs from checked marks or timing")
    if [row["row_id"] for row in left] != [row["row_id"] for row in right]:
        raise ValueError("blind replay row IDs or ordering disagree")
    for actual, rebuilt in zip(left, right, strict=True):
        if any(actual[key] != rebuilt[key] for key in _REPLAY_EXACT):
            raise ValueError("blind replay disagrees on eligibility, clocks, instrument or sign")
        for key in _REPLAY_NUMBERS:
            first, second = actual[key], rebuilt[key]
            if not first and not second and "mark" in key and actual["side"] == "0":
                continue
            tolerance_key = "mark" if key.endswith("_mark") else key if key == "position" else "pnl"
            if (
                not first
                or not second
                or not math.isclose(
                    finite(float(first), key),
                    finite(float(second), key),
                    abs_tol=tolerances[tolerance_key],
                    rel_tol=0,
                )
            ):
                raise ValueError(f"blind replay disagrees on {key}")
    return {
        "kind": "blind_replay",
        "status": "pass",
        "registration_sha256": reg.sha,
        "candidate_id": qualified["candidate_id"],
        "candidate_sha256": qualified["candidate_sha256"],
        "development_extract_sha256": qualified["development_extract_sha256"],
        "qualification_sha256": qualified_sha,
        "snapshot_sha256": digest(snapshot_sha, "snapshot"),
        "original_ledger_sha256": sha256(original_raw),
        "independent_ledger_sha256": sha256(independent_raw),
        "rows": len(left),
    }


def verified_json(path: Path, expected: object, label: str) -> dict[str, object]:
    return mapping(parse_json(checked_bytes(path, expected, label).decode()), label)
