"""Raw Databento DBN files -> ``data/norm/v1`` Parquet (layout: docs/DATA_LAYOUT.md).

One raw file becomes one or more Parquet parts under
``norm/v1/<schema>/root=<ROOT>/{year=YYYY|date=YYYY-MM-DD}/<group>-<stem>-<k>.parquet``.
Rows keep every vendor field except the constant ``rtype`` and ``publisher_id``, plus ``ts_recv``
(UTC, the time Databento received the message), ``symbol`` (raw symbol, as of the record's date),
``root`` and the CME ``session_date``. Prices are floats in the instrument's native units.

The root of a record is the CME ``asset`` of its instrument: read from the record itself for
``definition`` files, and from a raw-symbol -> asset map (built from normalised definitions) for
everything else. Records whose symbol is not in the map go to ``root=_unknown`` and are counted.

Idempotent: a build log (``data/meta/builds/norm_v1.jsonl``) records the sha256 of each raw file
and the parts written; a file already built with the same sha256 is skipped, and a rebuild deletes
the old parts first.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NotRequired, TypedDict

import databento as db
import pandas as pd
import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.sessions import session_date

DATA = DATA_DIR
RAW_ROOT = DATA / "databento"
NORM = DATA / "norm" / "v1"
BUILD_LOG = DATA / "meta" / "builds" / "norm_v1.jsonl"
MANIFEST = RAW_ROOT / "manifest.jsonl"

DENSE = {"trades", "tbbo", "bbo-1s", "bbo-1m", "mbp-1", "cbbo-1s", "cbbo-1m"}  # daily partitions
SKIP = {"mbo", "mbp-10"}  # depth goes to features, not norm
DROP = ["rtype", "publisher_id"]
CHUNK = 4_000_000
UNKNOWN = "_unknown"
QTY_NULL = 2**63 - 1  # Databento's "no value" for statistics quantities


@dataclass(frozen=True)
class RawFile:
    """One downloaded file, as recorded in the download manifest."""

    relpath: str
    schema: str
    group: str
    sha256: str
    bytes: int

    @property
    def path(self) -> Path:
        """Absolute path of the raw file."""
        return RAW_ROOT / self.relpath

    @property
    def stem(self) -> str:
        """Window stamp from the file name (e.g. ``20251201``)."""
        return Path(self.relpath).name.split(".")[0]

    @property
    def wave_group(self) -> str:
        """``<wave>_<group>``, unique across waves (used in part names)."""
        return "_".join(Path(self.relpath).parts[:2])


def raw_files(schema: str | None = None, manifest: Path = MANIFEST) -> list[RawFile]:
    """Non-empty raw files from the download manifest (latest line per path wins)."""
    rows: dict[str, dict[str, Any]] = {}
    if manifest.is_file():
        for line in manifest.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                rows[r["relpath"]] = r
    out = [
        RawFile(r["relpath"], r["schema"], r["group"], r["sha256"], int(r["bytes"]))
        for r in rows.values()
        if int(r["bytes"]) > 0 and (schema is None or r["schema"] == schema)
    ]
    return sorted(out, key=lambda f: f.relpath)


def _git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            check=True,
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return ""


class BuildRow(TypedDict):
    """A normalisation log row with relative file paths and an ISO UTC build time."""

    relpath: str
    schema: str
    sha256: str
    rows: int
    unknown_root_rows: NotRequired[int]
    parts: list[str]
    commit: str
    built_at: str


class BuildLog:
    """Which raw files are normalised, with which parts (JSONL, latest line per raw file wins)."""

    def __init__(self, path: Path = BUILD_LOG) -> None:
        self.path = path
        self.done: dict[str, BuildRow] = {}
        if path.is_file():
            for line in path.read_text().splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.done[r["relpath"]] = r

    def is_current(self, f: RawFile) -> bool:
        """True if ``f`` was built from the same bytes, with every root known, and parts exist."""
        r = self.done.get(f.relpath)
        return (
            r is not None
            and r["sha256"] == f.sha256
            and int(r.get("unknown_root_rows", 0)) == 0  # rebuild once definitions arrive
            and all((NORM.parent.parent / p).is_file() for p in r["parts"])
        )

    def add(self, row: BuildRow) -> None:
        """Record a finished build."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
        self.done[row["relpath"]] = row


def chunks(path: Path, count: int = CHUNK) -> Iterator[pd.DataFrame]:
    """Decode a DBN file in chunks with float prices, UTC timestamps and raw symbols."""
    store = db.DBNStore.from_file(path)
    it = store.to_df(price_type="float", pretty_ts=True, map_symbols=True, count=count)
    for df in it:
        yield df.reset_index()


def tidy(df: pd.DataFrame, schema: str, asset_of: Mapping[str, str]) -> pd.DataFrame:
    """Drop constant fields, add ``root``, ``session_date`` and the partition key."""
    df = df.drop(columns=[c for c in DROP if c in df.columns])
    if schema == "statistics":
        q = df["quantity"].astype("Int64")
        df["quantity"] = q.mask(q == QTY_NULL)
    if schema == "definition":
        df["root"] = df["asset"].astype(str)
    else:
        df["root"] = df["symbol"].map(asset_of).fillna(UNKNOWN).astype(str)
    df["root"] = df["root"].where(df["root"].str.len() > 0, UNKNOWN)
    t = df["ts_recv"] if "ts_recv" in df.columns else df["ts_event"]  # bars carry ts_event only
    df["session_date"] = session_date(t).to_numpy()
    if schema in DENSE:
        df["_part"] = "date=" + t.dt.strftime("%Y-%m-%d")
    else:
        df["_part"] = "year=" + t.dt.year.astype(str)
    return df


def normalize_file(f: RawFile, asset_of: Mapping[str, str], log: BuildLog) -> BuildRow:
    """Normalise one raw file into Parquet parts; returns the build-log row."""
    if f.schema in SKIP:
        msg = f"{f.schema} is not normalised (depth goes to features)"
        raise ValueError(msg)
    old = log.done.get(f.relpath)
    if old is not None:
        for p in old["parts"]:
            (NORM.parent.parent / p).unlink(missing_ok=True)
    parts: list[str] = []
    rows = unknown = 0
    for k, raw in enumerate(chunks(f.path)):
        df = tidy(raw, f.schema, asset_of)
        rows += len(df)
        unknown += int((df["root"] == UNKNOWN).sum())
        for (root, part), g in df.groupby(["root", "_part"], sort=True):
            out = (
                NORM
                / f.schema
                / f"root={root}"
                / str(part)
                / f"{f.wave_group}-{f.stem}-{k}.parquet"
            )
            out.parent.mkdir(parents=True, exist_ok=True)
            table = pa.Table.from_pandas(
                g.drop(columns=["_part", "root"]).reset_index(drop=True), preserve_index=False
            )
            pq.write_table(table, out, compression="zstd")
            parts.append(str(out.relative_to(NORM.parent.parent)))
    row: BuildRow = {
        "relpath": f.relpath,
        "schema": f.schema,
        "sha256": f.sha256,
        "rows": rows,
        "unknown_root_rows": unknown,
        "parts": parts,
        "commit": _git_commit(),
        "built_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    }
    log.add(row)
    return row


def asset_map(norm: Path = NORM) -> dict[str, str]:
    """raw_symbol -> CME asset from normalised definitions (empty if none yet)."""
    import duckdb  # noqa: PLC0415  (only needed here)

    glob = norm / "definition" / "**" / "*.parquet"
    if not list((norm / "definition").glob("**/*.parquet")):
        return {}
    con = duckdb.connect()
    rows = con.execute(
        "SELECT DISTINCT raw_symbol, asset FROM read_parquet(?, hive_partitioning = true) "
        "WHERE asset IS NOT NULL AND asset <> ''",
        [str(glob)],
    ).fetchall()
    return {str(s): str(a) for s, a in rows}
