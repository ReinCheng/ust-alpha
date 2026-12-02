"""Build a scoped brief, verify runtime evidence, or check a launcher intake record."""

import argparse
import html
import re
import shlex
import sys
from pathlib import Path

from _inputs import below, encoded, filled, items, mapping, parse_json, read_json, restricted

_TEXT_TYPES = {".md", ".txt", ".toml", ".json", ".py", ".yaml", ".yml"}
_DENIED = {".git", ".aws", "data", "runs", "holdout", "holdouts", "desk_cost"}
_SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"""(?im:\b(?:[a-z0-9]+_)*(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|"""
    r"""client[_ -]?secret|password|secret(?:[_ -]?access)?[_ -]?key|authorization)"""
    r"""\s*["']?\s*[:=]\s*["']?(?:Bearer\s+)?"""
    r"""[^\s"'`<]{6,})"""
)
_COMPOUND = re.compile(r"[;&|<>\r\n`$]")
_MODEL = re.compile(r"(?i)^\s*(?:(?:runtime |fallback )?model\s*[:=]|fallback to)\s*(.+?)\s*$")
_EFFORT = re.compile(r"(?i)^\s*reasoning effort\s*[:=]\s*(.+?)\s*$")
_VALUE = re.compile(r"[A-Za-z0-9:./_@-]+")


def approved_path(root: Path, path: Path) -> Path:
    if (
        not path.parts
        or restricted(path)
        or any(part.lower().split(".")[0] in _DENIED for part in path.parts)
        or any(part.lower() in _DENIED for part in path.parts)
    ):
        raise ValueError("restricted path in worker scope")
    return below(root, path)


def attachment(root: Path, path: Path, tag: str) -> str:
    file = approved_path(root, path)
    if file.suffix.lower() not in _TEXT_TYPES or not file.is_file():
        raise ValueError("brief inputs must be regular UTF-8 text files")
    body = file.read_text(encoding="utf-8").strip()
    if (
        not body
        or _SECRET.search(body)
        or re.search(
            r"</?(?:your_standing_memory|project_rules|task|file)(?:\s|>)",
            body,
            re.IGNORECASE,
        )
    ):
        raise ValueError("brief input is empty or contains restricted material")
    name = html.escape(path.as_posix(), quote=True)
    return f'<{tag} file="{name}">\n{body}\n</{tag}>'


def command(value: str) -> str:
    if _COMPOUND.search(value) or not shlex.split(value):
        raise ValueError("declare one literal approved command per argument")
    return value


def edit_contract(args: argparse.Namespace, root: Path) -> str:
    if args.memory is None or not args.rules or not args.allow or not args.check:
        raise ValueError("edit briefs require memory, rules, write scope and quality commands")
    for value in args.allow:
        if _COMPOUND.search(value):
            raise ValueError("use a literal relative allowlist path or glob")
        approved_path(root, Path(value))
    checks = [command(value) for value in args.check]
    allowed = [command(value) for value in args.allow_command]
    return "\n".join(
        [
            "## Headless edit contract",
            "Allowed write paths",
            *(f"- `{value}`" for value in args.allow),
            "Use the launcher's allowed tools and the exact command forms below.",
            *(f"- `{value}`" for value in allowed),
            "Run each quality command separately before returning.",
            *(f"- `{value}`" for value in checks),
            "Keep calling tools until the deliverables exist and the checks finish. Skip narration.",
            "Leave commits, pushes and branch operations to the authorized maintainer.",
            "Use the worker-safe extract. Keep credentials and execution systems out of the study.",
            "Use the approved decision-size convention in public files. Keep by-size views private.",
            "Report changed files, check status and open doubts.",
        ]
    )


def brief(args: argparse.Namespace) -> None:
    root = args.root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("brief inputs require a directory root")
    parts = []
    if args.memory is not None:
        parts.append(attachment(root, args.memory, "your_standing_memory"))
    parts.extend(attachment(root, path, "project_rules") for path in args.rules)
    if args.mode == "read":
        if args.allow or args.allow_command or args.check:
            raise ValueError("read briefs may use only the launcher's read tools")
        parts.append(
            "## Headless read contract\nUse the approved read tools. Keep shell and writes disabled. "
            "Return all requested sections in one response."
        )
    else:
        parts.append(edit_contract(args, root))
    if args.continuation:
        parts.append(
            "## Continuation\nInspect the existing scoped artifacts and last successful checkpoint. "
            "Keep verified work, finish the missing outputs and rerun the applicable checks."
        )
    parts.append(
        "Cite tool-returned URLs with verified excerpts in a source log. Retract unverifiable claims."
    )
    parts.append(attachment(root, args.task, "task"))
    parts.extend(attachment(root, path, "file") for path in args.include)
    sys.stdout.write("\n\n".join(parts) + "\n")


def stderr_stream(raw: str) -> str:
    lines = raw.splitlines()
    stdout = [index for index, line in enumerate(lines) if line == "--- stdout"]
    stderr = [index for index, line in enumerate(lines) if line == "--- stderr"]
    if len(stdout) != 1 or len(stderr) != 1 or stdout[0] >= stderr[0]:
        raise ValueError("ambiguous stream boundary; supply the separately captured stderr")
    return "\n".join(lines[stderr[0] + 1 :])


def quota(stderr: str, lines: set[str], codes: set[str]) -> bool:
    for raw in stderr.splitlines():
        line = raw.strip()
        if line in lines:
            return True
        if codes and line.startswith("{"):
            try:
                event = parse_json(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                error = event.get("error")
                if not isinstance(error, dict):
                    error = event if event.get("event") == "error" else {}
                if isinstance(error.get("code"), str) and error["code"] in codes:
                    return True
    return False


def model_events(raw: str, args: argparse.Namespace) -> int:
    if args.format == "jsonl":
        if args.run_id is None:
            raise ValueError("launcher JSONL requires an approved run ID")
        records = [
            mapping(parse_json(line), "runtime event") for line in raw.splitlines() if line.strip()
        ]
        for row in records:
            if row.get("event") != "model_used" or row.get("run_id") != args.run_id:
                raise ValueError("unexpected launcher event or run ID")
            filled(row.get("evidence"), "runtime evidence source")
            if row.get("model") != args.model or row.get("effort") != args.effort:
                raise ValueError("runtime model or effort differs from the approved preset")
        return len(records)
    models, efforts = [], []
    for line in raw.splitlines():
        model = _MODEL.fullmatch(line)
        effort = _EFFORT.fullmatch(line)
        if model is not None:
            models.append(model[1])
        if effort is not None:
            efforts.append(effort[1])
    if any(model != args.model for model in models) or (
        args.effort is not None
        and (not efforts or any(effort != args.effort for effort in efforts))
    ):
        raise ValueError("runtime model or effort differs from the approved preset")
    return len(models)


def verify(args: argparse.Namespace) -> int:
    for expected in (args.model, args.effort):
        if expected is not None and not _VALUE.fullmatch(expected):
            raise ValueError("provide an exact approved runtime identifier")
    raw = args.log.read_text(encoding="utf-8")
    stderr = {
        "stderr": lambda: raw,
        "combined": lambda: stderr_stream(raw),
        "jsonl": lambda: args.stderr.read_text(encoding="utf-8") if args.stderr else "",
    }[args.format]()
    if args.stderr is not None and args.format != "jsonl":
        raise ValueError("separate stderr is for normalized JSONL runs")
    if quota(stderr, set(args.quota_line), set(args.quota_code)):
        sys.stdout.buffer.write(encoded({"status": "quota"}))
        return 3
    count = model_events(raw if args.format == "jsonl" else stderr, args)
    if count == 0:
        raise ValueError("no trusted runtime model event")
    sys.stdout.buffer.write(encoded({"status": "verified", "model_events": count}))
    return 0


def intake(args: argparse.Namespace) -> None:
    root = args.root.resolve(strict=True)
    gate = mapping(read_json(args.gate), "launcher gate record")
    if (
        gate.get("passed") is not True
        or type(gate.get("make_check_rc")) is not int
        or gate["make_check_rc"] != 0
        or gate.get("out_of_scope") != []
    ):
        raise ValueError("launcher quality or scope gate failed")
    scope = [approved_path(root, path) for path in args.scope]
    for value in items(gate.get("changed"), "changed paths"):
        changed = approved_path(root, Path(filled(value, "changed path")))
        if not any(changed.is_relative_to(path) for path in scope):
            raise ValueError("launcher record includes an out-of-scope change")
    for path in args.require:
        required = approved_path(root, path)
        if (
            not any(required.is_relative_to(route) for route in scope)
            or not required.is_file()
            or required.stat().st_size == 0
        ):
            raise ValueError("missing or out-of-scope worker deliverable")
    sys.stdout.buffer.write(encoded({"status": "checked"}))


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    build = commands.add_parser("brief")
    build.add_argument("task", type=Path)
    build.add_argument("--root", type=Path, required=True)
    build.add_argument("--mode", choices=("read", "edit"), required=True)
    build.add_argument("--memory", type=Path)
    build.add_argument("--rules", type=Path, action="append", default=[])
    build.add_argument("--include", type=Path, action="append", default=[])
    build.add_argument("--allow", action="append", default=[])
    build.add_argument("--allow-command", action="append", default=[])
    build.add_argument("--check", action="append", default=[])
    build.add_argument("--continuation", action="store_true")
    check = commands.add_parser("verify-model")
    check.add_argument("log", type=Path)
    check.add_argument("--format", choices=("combined", "stderr", "jsonl"), required=True)
    check.add_argument("--stderr", type=Path)
    check.add_argument("--run-id")
    check.add_argument("--model", required=True)
    check.add_argument("--effort")
    check.add_argument("--quota-line", action="append", default=[])
    check.add_argument("--quota-code", action="append", default=[])
    copy = commands.add_parser("intake")
    copy.add_argument("gate", type=Path)
    copy.add_argument("--root", type=Path, required=True)
    copy.add_argument("--scope", type=Path, action="append", required=True)
    copy.add_argument("--require", type=Path, action="append", required=True)
    args = cli.parse_args()
    try:
        match args.command:
            case "brief":
                brief(args)
            case "verify-model":
                return verify(args)
            case "intake":
                intake(args)
    except (OSError, UnicodeError, RecursionError) as _exc:
        print("fleet operation could not read an approved input", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"fleet check failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
