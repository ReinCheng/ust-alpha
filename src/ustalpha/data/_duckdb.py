"""Shared DuckDB settings for UTC data queries and string literals in SQL."""

from pathlib import Path

import duckdb


def connect_utc() -> duckdb.DuckDBPyConnection:
    """Open an in-memory connection with timestamp conversion set to UTC."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


def sql_string_literal(value: str | Path) -> str:
    """Quote text or a path when SQL requires a literal, such as in a view definition."""
    return "'" + str(value).replace("'", "''") + "'"
