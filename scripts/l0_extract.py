#!/usr/bin/env python3
"""Build a development-only extract for an L0 batch screen (PROCESS.md section 1, fast screen).

Usage: uv run --locked python scripts/l0_extract.py NAME --roots ZT ZF ZN ZB UB ES [--end 2019-01-01]

An L0 screen reads development data only (sessions 2010-06-07 up to, not including, ``--end``,
default 2019-01-01), so that validation and holdout stay unread for every candidate in the batch.
Writes ``data/studies/<NAME>/`` (local, never committed; refuses to overwrite: frozen once built):

- ``bars_1m/root=<R>/part.parquet``: every 1-minute OHLCV bar of each session's front contract
  (every listed contract for roots named in ``--all-contracts``)
  (by volume, ``data/ref/v1/rolls_volume.parquet``), all hours, with ``session_date`` and ``symbol``;
- ``rolls.parquet``: the front and second contract of each root and session;
- ``desk_cost.toml``: the desk-v1 cost per order at USD 3k DV01 for the roots the table covers
  (decision size only; the fitted table never leaves ``data/private``);
- ``MANIFEST.json``.
"""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost

START = "2010-06-07"
DEV_END = "2019-01-01"  # development ends 2018-12-31 for every L0 screen


def desk_toml(text: str, roots: list[str]) -> tuple[str, list[str]]:
    """Each root's desk-v1 cost per order at the decision size only; return text and roots found."""
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (L0 extract); valid at 3k only"]
    found: list[str] = []
    for root in roots:
        m = models.get(root)
        if m is None:
            continue
        found.append(root)
        lines += [
            "",
            f"[instruments.{root}]",
            f'root = "{root}"',
            f"cost1 = {-m.order_cost_bp(k)!r}",
            "cost2 = 0.0",
            f"dv01_min_k = {k!r}",
            f"dv01_max_k = {k!r}",
        ]
    return "\n".join(lines) + "\n", found


def build(
    name: str,
    roots: list[str],
    end: str,
    data: Path,
    all_contracts: tuple[str, ...] = (),
    *,
    cap: str | None = None,
    study: str | None = None,
) -> dict[str, int]:
    """Write ``data/studies/<name>``; return row counts per root.

    ``cap`` is the latest allowed ``end``: development for an L0 screen; an L1 study passes the
    first day of its declared holdout (its own extract script reads it from the holdouts file).
    ``None`` means the module's ``DEV_END`` at call time.
    """
    cap = DEV_END if cap is None else cap
    if end > cap:
        raise ValueError(f"this extract stops at {cap}; got {end}")
    output = (data / "studies" / name).resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; use a new name): {output}")
    rolls = data / "ref" / "v1" / "rolls_volume.parquet"
    con = connect_utc()
    counts: dict[str, int] = {}
    with TemporaryDirectory(prefix=f".{name}-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        rl = ",".join(lit(r) for r in roots)
        con.execute(
            f"COPY (SELECT * FROM read_parquet({lit(rolls)}) WHERE root IN ({rl}) "
            f"AND session_date >= DATE '{START}' AND session_date < DATE '{end}' "
            f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)"
        )
        for root in roots:
            src = data / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
            dst = out / "bars_1m" / f"root={root}"
            dst.mkdir(parents=True)
            front = (
                ""
                if root in all_contracts
                else f"""JOIN (SELECT session_date::DATE AS sd, front_id FROM read_parquet({lit(rolls)})
                      WHERE root = {lit(root)}) f
                  ON f.sd = b.session_date AND b.instrument_id = f.front_id"""
            )
            q = f"""
                SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
                       b.open, b.high, b.low, b.close, b.volume
                FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
                {front}
                WHERE b.session_date >= DATE '{START}' AND b.session_date < DATE '{end}'
                ORDER BY b.ts_event
            """
            part = dst / "part.parquet"
            con.execute(f"COPY ({q}) TO {lit(part)} (FORMAT parquet, COMPRESSION zstd)")
            n = con.execute(f"SELECT count(*), max(session_date) FROM read_parquet({lit(part)})")
            row = n.fetchone()
            counts[root] = int(row[0]) if row else 0
            if row and row[1] is not None and str(row[1]) >= end:
                raise ValueError(f"{root}: a session on or after {end} leaked into the extract")
        desk_roots: list[str] = []
        table = data / "private" / "execution_cost_desk.toml"
        if table.is_file():
            text, desk_roots = desk_toml(table.read_text(), roots)
            (out / "desk_cost.toml").write_text(text)
        manifest = {
            "study": study or f"L0 screen {name}",
            "span": [START, end],
            "excluded": f"every session on or after {end} (validation, holdout and later)",
            "roots": roots,
            "all_contracts": list(all_contracts),
            "source": "Databento GLBX.MDP3 ohlcv-1m (norm v1), front contract by volume",
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Parse the arguments and write the extract."""
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("name")
    p.add_argument("--roots", nargs="+", required=True)
    p.add_argument("--end", default=DEV_END)
    p.add_argument("--all-contracts", nargs="*", default=[], help="roots kept with every contract")
    p.add_argument("--data", type=Path, default=DATA_DIR)
    a = p.parse_args(argv)
    print(json.dumps(build(a.name, a.roots, a.end, a.data, tuple(a.all_contracts)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
