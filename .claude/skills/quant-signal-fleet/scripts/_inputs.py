"""Strict file contracts shared by the workflow commands."""

import hashlib
import json
import math
import os
import re
from pathlib import Path

PLACEHOLDER = re.compile(r"(?i)YYYY-MM-DD|<[^<>\n]+>")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
_RESTRICTED = re.compile(
    r"(?i)(?:^|[._-])(?:private|credentials?|secrets?|broker|execution)(?:[._-]|$)"
)


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON key")
    return fields


def invalid_constant(_: str) -> object:
    raise ValueError("non-finite JSON constant")


def finite_float(token: str) -> float:
    return finite(float(token), "JSON number")


def parse_json(raw: str) -> object:
    return json.loads(
        raw,
        object_pairs_hook=unique_fields,
        parse_constant=invalid_constant,
        parse_float=finite_float,
    )


def read_json(path: Path) -> object:
    return parse_json(path.read_text(encoding="utf-8"))


def mapping(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise ValueError(f"{label} must be an object")
    return value


def items(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    return value


def filled(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or PLACEHOLDER.search(value):
        raise ValueError(f"fill {label}")
    return value.strip()


def identifier(value: object, label: str) -> str:
    name = filled(value, label)
    if not _IDENTIFIER.fullmatch(name):
        raise ValueError(f"invalid {label} identifier")
    return name


def identifiers(value: object, label: str) -> list[str]:
    names = [identifier(item, label) for item in items(value, label)]
    if len(set(names)) != len(names):
        raise ValueError(f"duplicate {label} identifier")
    return names


def finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{label} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be a finite number")
    return number


def positive_int(value: object, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{label} must be a positive integer")
    return value


def digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise ValueError(f"{label} must be a lowercase SHA-256 digest")
    return value


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def file_sha256(path: Path) -> str:
    if not path.is_file():
        raise ValueError("digest input must be a regular file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encoded(data: object) -> bytes:
    return (json.dumps(data, sort_keys=True, allow_nan=False) + "\n").encode()


def checked_bytes(path: Path, expected: object, label: str) -> bytes:
    if not path.is_file():
        raise ValueError(f"{label} must be a regular file")
    raw = path.read_bytes()
    if sha256(raw) != digest(expected, label):
        raise ValueError(f"{label} differs from the approved digest")
    return raw


def below(root: Path, relative: Path) -> Path:
    """Resolve a relative path without allowing symlinks or parent traversal."""
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("path must be relative to the approved root")
    candidate = root
    for part in relative.parts:
        candidate /= part
        if candidate.is_symlink():
            raise ValueError("symlinks are outside the approved inputs")
    return candidate


def restricted(path: Path) -> bool:
    return any(part.lower().startswith(".env") or _RESTRICTED.search(part) for part in path.parts)


def artifact(root: Path, reference: object, label: str) -> bytes:
    ref = mapping(reference, label)
    path = below(root, Path(filled(ref.get("path"), f"{label}.path")))
    return checked_bytes(path, ref.get("sha256"), label)


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_once(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(path.parent)
