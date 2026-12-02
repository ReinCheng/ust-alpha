"""Claim one protected window in a shared durable ledger before any protected read."""

import argparse
import os
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from _evidence import same_candidate
from _inputs import (
    PLACEHOLDER,
    artifact,
    below,
    checked_bytes,
    digest,
    encoded,
    file_sha256,
    filled,
    finite,
    identifier,
    items,
    mapping,
    parse_json,
    positive_int,
    sha256,
    sync_directory,
)
from _registration import exposed_windows, instant, interval, markdown_policy, parse_registration

_BOOTSTRAP = """
import runpy
import sys
runner, *paths = sys.argv[1:]
sys.path[:0] = paths
sys.argv[:] = [runner]
runpy.run_path(runner, run_name="__main__")
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class Snapshot:
    sha: str
    runner: Path
    workdir: Path
    imports: tuple[Path, ...]
    executable: Path
    candidate_sha: str
    files: dict[Path, bytes]


def load_snapshot(raw: bytes, root: Path) -> Snapshot:
    if not root.is_dir():
        raise ValueError("missing snapshot parent directory")
    manifest = tomllib.loads(raw.decode())
    source = below(root, Path(filled(manifest.get("directory"), "snapshot directory")))
    if source == root or not source.is_dir():
        raise ValueError("use a dedicated snapshot directory")
    files = {
        Path(name): checked_bytes(below(source, Path(name)), expected, "snapshot file")
        for name, expected in mapping(manifest.get("files"), "snapshot files").items()
    }
    # An undeclared import or resource in the source tree is a change to the snapshot.
    actual = set()
    for path in source.rglob("*"):
        if path.is_symlink():
            raise ValueError("symlink in snapshot")
        if not path.is_dir():
            actual.add(path.relative_to(source))
    if actual != files.keys():
        raise ValueError("snapshot manifest must cover every file")
    runner = Path(filled(manifest.get("runner"), "runner"))
    candidate = Path(filled(manifest.get("candidate"), "candidate"))
    workdir = Path(filled(manifest.get("workdir"), "workdir"))
    imports = tuple(
        Path(filled(value, "import directory"))
        for value in items(manifest.get("imports", []), "imports")
    )
    if runner not in files or runner.suffix != ".py" or candidate not in files:
        raise ValueError("snapshot must contain the frozen Python runner and candidate")
    if any(not below(source, path).is_dir() for path in (workdir, *imports)):
        raise ValueError("snapshot workdir and import paths must be directories in the snapshot")
    executable = Path(sys.executable).resolve(strict=True)
    if file_sha256(executable) != digest(manifest.get("executable_sha256"), "interpreter"):
        raise ValueError("interpreter differs from frozen snapshot")
    return Snapshot(
        sha=sha256(raw),
        runner=runner,
        workdir=workdir,
        imports=imports,
        executable=executable,
        candidate_sha=sha256(files[candidate]),
        files=files,
    )


def path_ref(root: Path, value: object, label: str) -> tuple[Path, bytes]:
    ref = mapping(value, label)
    path = below(root, Path(filled(ref.get("path"), f"{label}.path")))
    return path, checked_bytes(path, ref.get("sha256"), label)


def approved_plan(
    args: argparse.Namespace,
) -> tuple[dict[str, object], Snapshot, dict[str, object]]:
    raw = checked_bytes(args.plan, args.plan_sha256, "holdout plan")
    if PLACEHOLDER.search(raw.decode()):
        raise ValueError("fill all holdout plan fields")
    root = args.plan.resolve().parent
    plan = (
        markdown_policy(raw.decode())
        if args.plan.suffix.lower() == ".md"
        else tomllib.loads(raw.decode())
    )
    for field in ("rule", "verdict", "diagnostics", "outputs"):
        filled(plan.get(field), f"plan.{field}")
    registry_id = identifier(plan.get("registry_id"), "registry ID")
    if registry_id != args.registry_id:
        raise ValueError("holdout ID differs from the sealed plan")
    ledger = args.ledger
    if (
        not ledger.is_absolute()
        or ledger != ledger.resolve(strict=True)
        or not ledger.is_dir()
        or ledger != Path(filled(plan.get("ledger"), "private ledger"))
    ):
        raise ValueError("use the plan's absolute shared custodian ledger")
    protected = Path(filled(plan.get("protected_root"), "protected root"))
    if (
        not protected.is_absolute()
        or ".." in protected.parts
        or any(
            protected.is_relative_to(safe) or safe.is_relative_to(protected)
            for safe in (root, ledger)
        )
    ):
        raise ValueError("protected inputs require a separate absolute mount")

    reg_path, reg_raw = path_ref(root, plan.get("registration"), "registration")
    reg_ref = mapping(plan["registration"], "registration")
    baseline = reg_ref.get("original_sha256")
    reg = parse_registration(
        reg_raw,
        markdown=reg_path.suffix.lower() == ".md",
        baseline_sha=None if baseline is None else digest(baseline, "original registration"),
    )
    registry = tomllib.loads(artifact(root, plan.get("registry"), "custody registry").decode())
    entry = mapping(registry.get(registry_id), "registered holdout")
    if entry.get("state") != "unused" or entry.get("family_id") != reg.policy["family_id"]:
        raise ValueError("holdout is unavailable, exposed or belongs to another family")
    actual = interval(entry.get(reg.active_window), "protected window")
    registered = reg.windows[reg.active_window]
    if (
        actual != registered
        or entry.get("footprint") != mapping(reg.policy["windows"], "windows")["footprint"]
        or entry.get("protected_window") != reg.active_window
        or any(actual.intersects(window) for window in exposed_windows(entry.get("seen")))
    ):
        raise ValueError("custody registry disagrees with the approved unseen footprint")
    available = entry.get("available_after")
    from_available = (
        instant(available, "data availability") if available is not None else actual.end
    )
    if datetime.now(UTC) < max(actual.end, from_available):
        raise ValueError("protected window is still maturing")

    manifest_path, manifest = path_ref(root, plan.get("snapshot"), "snapshot manifest")
    snapshot = load_snapshot(manifest, manifest_path.parent)
    qualify = mapping(
        parse_json(artifact(root, plan.get("qualification"), "qualification").decode()),
        "qualification",
    )
    replay = mapping(
        parse_json(artifact(root, plan.get("replay"), "blind replay").decode()), "blind replay"
    )
    same_candidate(qualify, replay)
    if (
        qualify.get("kind") != "gate"
        or qualify.get("phase") != "qualify"
        or qualify.get("status") != "eligible"
        or qualify.get("registration_sha256") != reg.sha
        or qualify.get("candidate_sha256") != snapshot.candidate_sha
        or qualify.get("profile") != plan.get("profile")
        or qualify.get("profile") not in ("primary", "followup")
        or replay.get("kind") != "blind_replay"
        or replay.get("status") != "pass"
        or replay.get("snapshot_sha256") != snapshot.sha
        or replay.get("qualification_sha256")
        != mapping(plan["qualification"], "qualification")["sha256"]
        or replay.get("development_extract_sha256") != qualify.get("development_extract_sha256")
    ):
        raise ValueError(
            "plan requires a matching eligibility and blind development replay receipt"
        )
    positive_int(replay.get("rows"), "reconciled development rows")
    inputs = mapping(plan.get("protected_inputs"), "protected input inventory")
    if not inputs:
        raise ValueError("pin protected input digests before claiming")
    for name, expected in inputs.items():
        path = Path(name)
        if path.is_absolute() or not path.parts or ".." in path.parts:
            raise ValueError("protected input paths must be relative")
        digest(expected, "protected input")
    evidence = {
        "registry_id": registry_id,
        "protected_window": reg.active_window,
        "registration_sha256": reg.sha,
        "candidate_sha256": snapshot.candidate_sha,
        "candidate_id": identifier(qualify.get("candidate_id"), "candidate"),
        "plan_sha256": args.plan_sha256,
        "snapshot_sha256": snapshot.sha,
        **{
            key: digest(qualify.get(key), key)
            for key in ("development_sha256", "validation_sha256", "qualification_basis_sha256")
        },
        "profile": qualify["profile"],
    }
    return plan, snapshot, evidence


def append_event(stream: BinaryIO, **evidence: object) -> None:
    stream.write(encoded({**evidence, "utc": datetime.now(UTC).isoformat()}))
    stream.flush()
    os.fsync(stream.fileno())


def run_once(args: argparse.Namespace) -> int:
    plan, snapshot, evidence = approved_plan(args)
    root = args.ledger
    claim = root / f"{args.registry_id}.jsonl"
    result_dir = root / f"{args.registry_id}.output"
    # Work on verified bytes in a private copy, outside either study worktree.
    with tempfile.TemporaryDirectory(dir=root) as directory:
        copy = Path(directory)
        for relative, content in snapshot.files.items():
            dest = copy / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        cwd = copy / snapshot.workdir
        cwd.mkdir(parents=True, exist_ok=True)
        for relative in snapshot.imports:
            (copy / relative).mkdir(parents=True, exist_ok=True)
        fd = os.open(claim, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600)
        with os.fdopen(fd, "wb") as stream:
            append_event(stream, **evidence, status="claimed")
            sync_directory(root)
            try:
                protected = Path(str(plan["protected_root"]))
                if protected != protected.resolve(strict=True) or not protected.is_dir():
                    raise ValueError("protected mount must be an existing canonical directory")
                for name, expected in mapping(plan["protected_inputs"], "protected inputs").items():
                    if file_sha256(below(protected, Path(name))) != expected:
                        raise ValueError("protected input differs from the sealed inventory")
                result_dir.mkdir(mode=0o700)
                env = {
                    "FLEET_PROTECTED_ROOT": str(protected),
                    "FLEET_OUTPUT_DIR": str(result_dir),
                    "TZ": "UTC",
                }
                command = [
                    str(snapshot.executable),
                    "-I",
                    "-S",
                    "-B",
                    "-c",
                    _BOOTSTRAP,
                    str(copy / snapshot.runner),
                    *(str(copy / path) for path in snapshot.imports),
                ]
                with (
                    (result_dir / "runner.stdout").open("xb") as stdout,
                    (result_dir / "runner.stderr").open("xb") as stderr,
                ):
                    result = subprocess.run(
                        command,
                        cwd=cwd,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=stdout,
                        stderr=stderr,
                        check=False,
                    )
                if result.returncode != 0:
                    append_event(stream, status="finished", returncode=result.returncode)
                    return 3
                values = mapping(
                    parse_json(below(result_dir, Path("result.json")).read_text(encoding="utf-8")),
                    "protected metrics",
                )
                for key in ("net_mean", "net_t"):
                    finite(values.get(key), key)
                append_event(
                    stream, status="finished", returncode=0, result_sha256=sha256(encoded(values))
                )
            except (OSError, ValueError, RecursionError, KeyboardInterrupt) as exc:
                append_event(stream, status="incomplete", error_type=type(exc).__name__)
                return 3
    return 0


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    snapshot = commands.add_parser("snapshot", help="verify and fingerprint the runner snapshot")
    snapshot.add_argument("manifest", type=Path)
    run = commands.add_parser("run", help="verify, claim and invoke the frozen runner")
    run.add_argument("plan", type=Path)
    run.add_argument("--ledger", type=Path, required=True)
    run.add_argument("--registry-id", required=True)
    run.add_argument("--plan-sha256", required=True)
    args = cli.parse_args()
    try:
        if args.command == "snapshot":
            snapshot_path = args.manifest.resolve(strict=True)
            checked = load_snapshot(snapshot_path.read_bytes(), snapshot_path.parent)
            sys.stdout.buffer.write(encoded({"snapshot_sha256": checked.sha}))
            return 0
        return run_once(args)
    except FileExistsError:
        print("holdout already claimed; inspect the custodian ledger", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(f"holdout preflight failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
