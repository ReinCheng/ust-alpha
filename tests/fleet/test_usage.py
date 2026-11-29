"""Offline tests for the fleet usage report (synthetic files in tmp_path)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).parents[2] / ".claude" / "skills" / "ai-fleet" / "scripts" / "usage.py"
NOW = datetime(2026, 11, 29, 6, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def usage() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fleet_usage", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fleet_usage"] = mod
    spec.loader.exec_module(mod)
    return mod


def iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def test_codex_tokens_and_limits(usage: ModuleType, tmp_path: Path) -> None:
    f = tmp_path / "2026" / "11" / "29" / "rollout-x.jsonl"
    f.parent.mkdir(parents=True)

    def tc(ts: datetime, total: int, cached: int, out: int, rl: dict | None) -> str:
        info = {
            "total_token_usage": {"total_tokens": total},
            "last_token_usage": {"cached_input_tokens": cached, "output_tokens": out},
        }
        return json.dumps(
            {
                "timestamp": iso(ts),
                "type": "event_msg",
                "payload": {"type": "token_count", "info": info, "rate_limits": rl},
            }
        )

    reset5 = int((NOW + timedelta(hours=2)).timestamp())
    rl = {
        "plan_type": "plus",
        "primary": {"used_percent": 17.0, "window_minutes": 300, "resets_at": reset5},
        "secondary": {"used_percent": 40.0, "window_minutes": 10080, "resets_at": reset5 + 86400},
    }
    lines = [
        json.dumps(
            {
                "timestamp": iso(NOW),
                "type": "turn_context",
                "payload": {"model": "gpt-6.2-sol", "effort": "xhigh"},
            }
        ),
        tc(NOW - timedelta(days=2), 1000, 800, 50, None),  # inside 7d only
        tc(NOW - timedelta(hours=1), 3000, 1500, 100, rl),  # +2000 inside 5h
    ]
    f.write_text("\n".join(lines) + "\n")
    r = usage.codex(NOW, root=tmp_path)
    assert r.models == ["gpt-6.2-sol (xhigh)"]
    assert (r.tokens_5h.total, r.tokens_7d.total) == (2000, 3000)
    assert r.tokens_5h.cached == 1500
    assert r.plan == "plus"
    five, week = r.limits
    assert (five.name, five.used_percent, week.used_percent) == ("5-hour", 17.0, 40.0)
    assert five.resets_at == datetime.fromtimestamp(reset5, UTC)
    assert five.note == ""


def test_codex_reading_older_than_reset(usage: ModuleType, tmp_path: Path) -> None:
    f = tmp_path / "rollout-y.jsonl"
    old = int((NOW - timedelta(hours=1)).timestamp())
    rl = {"primary": {"used_percent": 90.0, "resets_at": old}}
    f.write_text(
        json.dumps(
            {
                "timestamp": iso(NOW - timedelta(hours=3)),
                "type": "event_msg",
                "payload": {"type": "token_count", "info": None, "rate_limits": rl},
            }
        )
        + "\n"
    )
    (lim,) = usage.codex(NOW, root=tmp_path).limits
    assert "reset" in lim.note


def test_grok_tokens_runs_and_weekly(usage: ModuleType, tmp_path: Path) -> None:
    s = tmp_path / "sessions" / "cwd" / "sid"
    s.mkdir(parents=True)
    turn = {
        "endedAt": iso(NOW - timedelta(hours=1)),
        "totalTokens": 700,
        "cachedReadTokens": 500,
        "outputTokens": 60,
        "primaryModelId": "grok-4.7-build",
    }
    (s / "usage.json").write_text(json.dumps({"turns": [turn]}))
    (s / "summary.json").write_text(json.dumps({"reasoning_effort": "high"}))
    (tmp_path / "logs").mkdir()
    cfg = {"creditUsagePercent": 5.0, "currentPeriod": {"end": iso(NOW + timedelta(days=5))}}
    (tmp_path / "logs" / "unified.jsonl").write_text(
        json.dumps(
            {
                "ts": iso(NOW - timedelta(days=1)),
                "msg": "billing: fetched credits config",
                "ctx": {"config": cfg, "subscriptionTier": "SuperGrok"},
            }
        )
        + "\n"
    )
    r = usage.grok(NOW, home=tmp_path)
    assert (r.runs_5h, r.runs_7d, r.tokens_5h.total) == (1, 1, 700)
    assert r.models == ["grok-4.7-build (high)"]
    week = r.limits[1]
    assert week.used_percent == 5.0
    assert week.as_of == NOW - timedelta(days=1)


def test_gemini_counts_runs_once(usage: ModuleType, tmp_path: Path) -> None:
    log = tmp_path / "log"
    log.mkdir()
    local = datetime.now().astimezone().tzinfo
    start = (NOW - timedelta(hours=1)).astimezone(local)
    line = 'model override to backend: label="Gemini 4 Neon (High)"\nrun conversation=abc\n'
    for sec in (0, 1):  # one start, two log files
        (log / f"cli-{(start + timedelta(seconds=sec)):%Y%m%d_%H%M%S}.log").write_text(line)
    (log / f"cli-{(start + timedelta(minutes=5)):%Y%m%d_%H%M%S}.log").write_text(
        line.splitlines()[0] + "\n"
    )  # `agy models`: no conversation
    r = usage.gemini(NOW, home=tmp_path)
    assert (r.runs_5h, r.runs_7d) == (1, 1)
    assert r.models == ["Gemini 4 Neon (High)"]


def test_claude_dedupes_messages(usage: ModuleType, tmp_path: Path) -> None:
    f = tmp_path / "proj" / "s.jsonl"
    f.parent.mkdir()
    ev = {
        "type": "assistant",
        "timestamp": iso(NOW - timedelta(hours=1)),
        "requestId": "r1",
        "message": {
            "id": "m1",
            "model": "claude-opus-5-5",
            "usage": {
                "input_tokens": 2,
                "cache_creation_input_tokens": 10,
                "cache_read_input_tokens": 100,
                "output_tokens": 5,
            },
        },
    }
    f.write_text((json.dumps(ev) + "\n") * 2)
    r = usage.claude(NOW, root=tmp_path)
    assert (r.tokens_5h.total, r.tokens_5h.cached, r.tokens_5h.output) == (117, 100, 5)
    assert r.models == ["claude-opus-5-5"]


def test_render_mentions_every_tool(usage: ModuleType) -> None:
    text = usage.render([usage.Report(t) for t in ("codex", "grok", "gemini", "claude")], NOW)
    for t in ("CODEX", "GROK", "GEMINI", "CLAUDE"):
        assert t in text
