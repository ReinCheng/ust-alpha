import datetime as dt
from pathlib import Path
from typing import Any

import pytest

from ustalpha.data.databento_ingest import (
    CostGuardError,
    DiskGuardError,
    Manifest,
    Shard,
    ShardBusyError,
    daily_windows,
    fetch,
    load_key,
    monthly_windows,
    shards,
    split_shard,
    yearly_windows,
)


class FakeClient:
    def __init__(self, cost: float = 0.0, payload: bytes = b"DBN\x01data") -> None:
        self.cost, self.payload = cost, payload
        self.downloads: list[dict[str, Any]] = []
        outer = self

        class _M:
            def get_cost(self, **kw: Any) -> float:
                return outer.cost

        class _T:
            def get_range(self, **kw: Any) -> object:
                outer.downloads.append(kw)
                Path(kw["path"]).write_bytes(outer.payload)
                return object()

        self.metadata = _M()
        self.timeseries = _T()


SHARD = Shard("D", "ust", ("ZN.v.0",), "continuous", "mbo", "2026-11-02", "2026-11-03")


def test_fetch_downloads_records_and_skips(tmp_path: Path) -> None:
    c, m = FakeClient(), Manifest(tmp_path / "manifest.jsonl")
    row = fetch(c, SHARD, m, root=tmp_path, min_free_gb=0)
    assert (tmp_path / SHARD.relpath).read_bytes() == b"DBN\x01data"
    assert row["bytes"] == 8
    assert row["quoted_cost_usd"] == 0.0
    assert len(row["sha256"]) == 64
    assert not list(tmp_path.rglob("*.part"))
    again = fetch(c, SHARD, Manifest(tmp_path / "manifest.jsonl"), root=tmp_path, min_free_gb=0)
    assert again["skipped"]
    assert len(c.downloads) == 1


def test_cost_guard_refuses_any_charge(tmp_path: Path) -> None:
    c = FakeClient(cost=0.01)
    with pytest.raises(CostGuardError, match="only \\$0"):
        fetch(c, SHARD, Manifest(tmp_path / "m.jsonl"), root=tmp_path, min_free_gb=0)
    assert c.downloads == []
    assert not (tmp_path / SHARD.relpath).exists()


def test_truncated_file_is_downloaded_again(tmp_path: Path) -> None:
    c, m = FakeClient(), Manifest(tmp_path / "m.jsonl")
    fetch(c, SHARD, m, root=tmp_path, min_free_gb=0)
    (tmp_path / SHARD.relpath).write_bytes(b"x")
    fetch(c, SHARD, Manifest(tmp_path / "m.jsonl"), root=tmp_path, min_free_gb=0)
    assert len(c.downloads) == 2


def test_windows() -> None:
    days = list(daily_windows(dt.date(2026, 11, 27), dt.date(2026, 11, 30)))
    assert days == [("2026-11-27", "2026-11-28"), ("2026-11-29", "2026-11-30")]  # Saturday skipped
    assert list(yearly_windows(dt.date(2025, 6, 1), dt.date(2026, 3, 1))) == [
        ("2025-06-01", "2026-01-01"),
        ("2026-01-01", "2026-03-01"),
    ]
    assert list(monthly_windows(dt.date(2025, 12, 15), dt.date(2026, 2, 10))) == [
        ("2025-12-15", "2026-01-01"),
        ("2026-01-01", "2026-02-01"),
        ("2026-02-01", "2026-02-10"),
    ]
    sh = shards("A", "g", ["ZN.FUT"], "parent", ["ohlcv-1m", "status"], [("a", "b"), ("c", "d")])
    assert [(s.schema, s.start) for s in sh] == [
        ("ohlcv-1m", "a"),
        ("status", "a"),
        ("ohlcv-1m", "c"),
        ("status", "c"),
    ]


def test_split_shard_covers_the_window_in_its_own_group() -> None:
    whole = Shard("C", "options", ("OZN.OPT",), "parent", "definition", "2024-02-01", "2024-03-01")
    parts = split_shard(whole, 7)
    assert [(p.start, p.end) for p in parts] == [
        ("2024-02-01", "2024-02-08"),
        ("2024-02-08", "2024-02-15"),
        ("2024-02-15", "2024-02-22"),
        ("2024-02-22", "2024-02-29"),
        ("2024-02-29", "2024-03-01"),
    ]
    assert {p.group for p in parts} == {"options_split"}
    assert all(p.schema == "definition" and p.symbols == whole.symbols for p in parts)
    assert whole.relpath not in {p.relpath for p in parts}


def test_load_key_env_file_and_missing(tmp_path: Path) -> None:
    f = tmp_path / "secrets.env"
    f.write_text("OTHER=1\nDATABENTO_API_KEY='db-test'\n")
    assert load_key({}, f) == "db-test"
    assert load_key({"DATABENTO_API_KEY": "db-env"}, f) == "db-env"
    with pytest.raises(RuntimeError, match="No DATABENTO_API_KEY"):
        load_key({}, tmp_path / "absent.env")


def test_unlisted_symbols_record_an_empty_shard(tmp_path: Path) -> None:
    c = FakeClient()

    def boom(**kw: Any) -> float:
        msg = "422 symbology_invalid_request\nNone of the symbols could be resolved"
        raise RuntimeError(msg)

    c.metadata.get_cost = boom  # type: ignore[method-assign]
    row = fetch(c, SHARD, Manifest(tmp_path / "m.jsonl"), root=tmp_path, min_free_gb=0)
    assert row["bytes"] == 0
    assert row["note"] == "no symbol resolved in this window"
    assert c.downloads == []


def test_other_quote_errors_are_raised(tmp_path: Path) -> None:
    c = FakeClient()

    def boom(**kw: Any) -> float:
        msg = "500 server error"
        raise RuntimeError(msg)

    c.metadata.get_cost = boom  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="500"):
        fetch(c, SHARD, Manifest(tmp_path / "m.jsonl"), root=tmp_path, min_free_gb=0)


def test_disk_guard_stops_before_downloading(tmp_path: Path) -> None:
    c = FakeClient()
    with pytest.raises(DiskGuardError, match="GB free"):
        fetch(c, SHARD, Manifest(tmp_path / "m.jsonl"), root=tmp_path, min_free_gb=1e12)
    assert c.downloads == []


def test_locked_shard_is_left_to_the_other_run(tmp_path: Path) -> None:
    c = FakeClient()
    out = tmp_path / SHARD.relpath
    out.parent.mkdir(parents=True)
    out.with_name(out.name + ".lock").write_text("123")
    with pytest.raises(ShardBusyError):
        fetch(c, SHARD, Manifest(tmp_path / "m.jsonl"), root=tmp_path, min_free_gb=0)
    assert c.downloads == []
    assert not out.exists()
