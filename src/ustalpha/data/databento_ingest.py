"""Download Databento data that is free under the user's Standard plan, with a hard $0 guard.

Rules (docs/DATA_PLAN_STANDARD.md):
- every request is quoted with ``metadata.get_cost`` immediately before it is sent; anything above
  $0 is refused (``CostGuardError``) and nothing is downloaded;
- files land in ``data/databento/<wave>/<group>/<schema>/<start>.dbn.zst`` (``data/`` is
  never committed), written to a temporary name and renamed only when complete;
- every file gets a manifest line (request, size, sha256, quoted cost, time) in
  ``data/databento/manifest.jsonl``; a shard already in the manifest with a matching file is
  skipped, so runs can be resumed;
- the API key comes from the environment or ``~/.config/ust-alpha/secrets.env`` (outside the repo)
  and is never printed or written.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import threading
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol

from ustalpha.config import REPO_ROOT

DATASET = "GLBX.MDP3"
SECRETS = Path.home() / ".config" / "ust-alpha" / "secrets.env"
DATA_ROOT = REPO_ROOT / "data" / "databento"
MANIFEST = DATA_ROOT / "manifest.jsonl"


MIN_FREE_GB = 100.0  # never start a download with less free disk than this


class CostGuardError(RuntimeError):
    """A request would cost money; the plan allows only $0 data."""


class ShardBusyError(RuntimeError):
    """Another process is downloading this shard right now (lock file present)."""


class DiskGuardError(RuntimeError):
    """Free disk space is below ``MIN_FREE_GB``; stop before filling the disk."""


def load_key(env: dict[str, str] | None = None, secrets: Path = SECRETS) -> str:
    """Return the Databento key from the environment or the secrets file outside the repo."""
    env = dict(os.environ) if env is None else env
    key = env.get("DATABENTO_API_KEY", "")
    if not key and secrets.is_file():
        for line in secrets.read_text().splitlines():
            if line.strip().startswith("DATABENTO_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        msg = f"No DATABENTO_API_KEY in the environment or {secrets}"
        raise RuntimeError(msg)
    if (REPO_ROOT / ".env").exists():
        msg = f"{REPO_ROOT / '.env'} exists: move it to {secrets} (AI workers can read the repo)"
        raise RuntimeError(msg)
    return key


@dataclass(frozen=True)
class Shard:
    """One request: a symbol group, one schema, one [start, end) window."""

    wave: str
    group: str
    symbols: tuple[str, ...]
    stype_in: str
    schema: str
    start: str  # ISO date or timestamp, inclusive
    end: str  # exclusive

    @property
    def relpath(self) -> str:
        """Path of the shard's file below the data root."""
        stamp = self.start.replace(":", "").replace("-", "")[:15]
        return f"{self.wave}/{self.group}/{self.schema}/{stamp}.dbn.zst"

    def request(self) -> dict[str, Any]:
        """Keyword arguments for ``metadata.get_cost`` and ``timeseries.get_range``."""
        return {
            "dataset": DATASET,
            "symbols": list(self.symbols),
            "stype_in": self.stype_in,
            "schema": self.schema,
            "start": self.start,
            "end": self.end,
        }


class _Metadata(Protocol):
    def get_cost(self, **kw: Any) -> float: ...


class _Timeseries(Protocol):
    def get_range(self, **kw: Any) -> object: ...


class Client(Protocol):
    """The part of ``databento.Historical`` this module uses."""

    metadata: _Metadata
    timeseries: _Timeseries


def daily_windows(
    start: dt.date, end: dt.date, *, skip_saturday: bool = True
) -> Iterator[tuple[str, str]]:
    """UTC day windows [d, d+1) from ``start`` to ``end`` (exclusive), oldest first.

    CME Globex is closed on UTC Saturdays (Friday close 22:00 UTC, Sunday open 23:00 UTC), so those
    days are skipped by default.
    """
    d = start
    while d < end:
        if not (skip_saturday and d.weekday() == 5):
            yield d.isoformat(), (d + dt.timedelta(days=1)).isoformat()
        d += dt.timedelta(days=1)


def yearly_windows(start: dt.date, end: dt.date) -> Iterator[tuple[str, str]]:
    """Calendar-year windows clipped to [start, end), oldest first."""
    y = start.year
    while dt.date(y, 1, 1) < end:
        a = max(start, dt.date(y, 1, 1))
        b = min(end, dt.date(y + 1, 1, 1))
        if a < b:
            yield a.isoformat(), b.isoformat()
        y += 1


def monthly_windows(start: dt.date, end: dt.date) -> Iterator[tuple[str, str]]:
    """Calendar-month windows clipped to [start, end), oldest first."""
    a = start
    while a < end:
        nxt = dt.date(a.year + (a.month == 12), a.month % 12 + 1, 1)
        b = min(end, nxt)
        yield a.isoformat(), b.isoformat()
        a = b


def split_shard(shard: Shard, days: int) -> list[Shard]:
    """Pieces of at most ``days`` days covering ``shard``'s window, in group ``<group>_split``.

    For requests that Databento's gateway times out on (HTTP 504): the pieces live in their own
    group folder, so their file names never collide with the whole-window shard.
    """
    a, end = dt.date.fromisoformat(shard.start[:10]), dt.date.fromisoformat(shard.end[:10])
    out = []
    while a < end:
        b = min(end, a + dt.timedelta(days=days))
        out.append(
            Shard(
                shard.wave,
                f"{shard.group}_split",
                shard.symbols,
                shard.stype_in,
                shard.schema,
                a.isoformat(),
                b.isoformat(),
            )
        )
        a = b
    return out


def shards(  # noqa: PLR0917  (one call per symbol group reads best positionally)
    wave: str,
    group: str,
    symbols: Sequence[str],
    stype_in: str,
    schemas: Iterable[str],
    windows: Iterable[tuple[str, str]],
) -> list[Shard]:
    """All (schema, window) shards for one symbol group, oldest window first."""
    wins = list(windows)
    return [Shard(wave, group, tuple(symbols), stype_in, s, a, b) for a, b in wins for s in schemas]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class Manifest:
    """Append-only JSONL record of completed shards (thread-safe)."""

    def __init__(self, path: Path = MANIFEST) -> None:
        self.path = path
        self._lock = threading.Lock()
        self.done: dict[str, dict[str, Any]] = {}
        if path.is_file():
            for line in path.read_text().splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.done[row["relpath"]] = row

    def has(self, shard: Shard, root: Path) -> bool:
        """True if the shard is recorded and its file is present with the recorded size."""
        row = self.done.get(shard.relpath)
        f = root / shard.relpath
        return row is not None and f.is_file() and f.stat().st_size == row["bytes"]

    def add(self, row: dict[str, Any]) -> None:
        """Append one completed shard."""
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n")
            self.done[row["relpath"]] = row


def fetch(
    client: Client,
    shard: Shard,
    manifest: Manifest,
    root: Path = DATA_ROOT,
    min_free_gb: float = MIN_FREE_GB,
) -> dict[str, Any]:
    """Quote, refuse if not $0, download to a temp file, rename, record. Returns the manifest row.

    Raises:
        CostGuardError: if the quote is above $0 (nothing is downloaded).
        DiskGuardError: if free disk is below ``min_free_gb``.
    """
    if manifest.has(shard, root):
        return {**manifest.done[shard.relpath], "skipped": True}
    probe = root if root.exists() else root.parent
    free_gb = shutil.disk_usage(probe).free / 1e9
    if free_gb < min_free_gb:
        msg = (
            f"only {free_gb:.0f} GB free (< {min_free_gb:.0f} GB): stopping before {shard.relpath}"
        )
        raise DiskGuardError(msg)
    req = shard.request()
    note = ""
    try:
        cost = float(client.metadata.get_cost(**req))
    except Exception as e:
        if "symbology_invalid_request" not in str(e):
            raise
        # none of the symbols was listed in this window (product not yet listed or delisted)
        cost, note = 0.0, "no symbol resolved in this window"
    if cost != 0.0:
        msg = f"{shard.relpath}: quoted ${cost:.4f}, plan allows only $0"
        raise CostGuardError(msg)
    out = root / shard.relpath
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = out.with_name(out.name + ".lock")
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        msg = f"{shard.relpath} is locked by another run ({lock.name})"
        raise ShardBusyError(msg) from e
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        tmp = out.with_name(out.name + ".part")
        tmp.unlink(missing_ok=True)
        if not note:
            client.timeseries.get_range(**req, path=str(tmp))
        if not tmp.is_file():  # no data for the window: record an empty shard so it is not retried
            tmp.write_bytes(b"")
        tmp.replace(out)
    finally:
        lock.unlink(missing_ok=True)
    row = {
        **asdict(shard),
        "symbols": list(shard.symbols),
        "relpath": shard.relpath,
        "bytes": out.stat().st_size,
        "sha256": _sha256(out),
        "quoted_cost_usd": cost,
        "note": note,
        "downloaded_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    manifest.add(row)
    return row
