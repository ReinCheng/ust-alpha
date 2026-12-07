"""EXEC-1 confirm window: run the frozen estimate code once on 2026-08-01..2026-11-30.

Claude only, once (research/signals/EXEC-1/CONFIRM.md). The measurement is Codex's estimate code
(codex/exec1.py, unchanged; its SHA-256 is recorded) with only the window constants replaced. The
script refuses to run unless this file and codex/exec1.py equal HEAD, the flag is given and the
outputs do not exist. Outputs are aggregates only.

    USTALPHA_DATA_DIR=$PWD/data/studies/exec1_conf uv run --locked python \
        research/signals/EXEC-1/confirm_exec1.py --run-confirm-once
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent
CODE = HERE / "codex" / "exec1.py"
OUT = HERE / "confirm"
CONFIRM_START = date(2026, 8, 1)
CONFIRM_END = date(2026, 11, 30)
GATE_T = 2.0
HEADLINE = ("5-minute grid", "USD 3k DV01")
SECONDARY = ("INTRA-1 clocks", "USD 3k DV01")


def _git_clean(paths: list[Path]) -> None:
    root = HERE.parents[2]
    for p in paths:
        rel = p.relative_to(root).as_posix()
        out = subprocess.run(
            ["git", "status", "--porcelain", "--", rel],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        if out.strip():
            msg = f"{rel} differs from HEAD: commit and push before the confirm run"
            raise SystemExit(msg)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("exec1_frozen", CODE)
    if spec is None or spec.loader is None:
        msg = f"cannot load {CODE}"
        raise SystemExit(msg)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _saving(results: dict[str, Any], clocks: str, size: str) -> dict[str, Any]:
    rows = [
        r
        for r in results["results"]
        if r["policy"] == "P2"
        and r["clocks"] == clocks
        and r["size"] == size
        and r["hour_et"] is None
        and r["volatility_tercile"] is None
    ]
    if len(rows) != 1 or rows[0]["saving_vs_p0"] is None:
        msg = f"P2 saving row not found for {clocks} / {size}"
        raise SystemExit(msg)
    saving: dict[str, Any] = rows[0]["saving_vs_p0"]
    return saving


def main() -> None:
    """Run the confirm window once and write aggregate outputs."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-confirm-once", action="store_true")
    args = ap.parse_args()
    if not args.run_confirm_once:
        raise SystemExit("refusing: pass --run-confirm-once (CONFIRM.md)")
    if OUT.exists():
        raise SystemExit(f"refusing: {OUT} exists; the confirm window is read once")
    _git_clean([Path(__file__).resolve(), CODE])
    data = os.environ.get("USTALPHA_DATA_DIR")
    if not data or not Path(data).name.startswith("exec1_conf"):
        raise SystemExit("USTALPHA_DATA_DIR must point to data/studies/exec1_conf")

    mod = _load()
    # Only the window changes; no full closure in it (half days and rolls are data-driven).
    window: dict[str, object] = {"START": CONFIRM_START, "END": CONFIRM_END, "CLOSED": frozenset()}
    for name, value in window.items():
        setattr(mod, name, value)
    results: dict[str, Any] = mod.measure_estimate(Path(data))
    for trial in results["trials"]:
        trial["sample"] = "confirm"

    estimate = json.loads((HERE / "codex" / "results.json").read_text(encoding="utf-8"))
    decision: dict[str, Any] = {}
    for label, (clocks, size) in (("headline", HEADLINE), ("secondary", SECONDARY)):
        est, conf = _saving(estimate, clocks, size), _saving(results, clocks, size)
        decision[label] = {
            "clocks": clocks,
            "size": size,
            "estimate_saving_bp": est["mean_bp"],
            "estimate_t": est["t"],
            "confirm_saving_bp": conf["mean_bp"],
            "confirm_t": conf["t"],
            "counts": bool(est["t"] >= GATE_T and conf["t"] >= GATE_T),
        }
    results["confirm_decision"] = decision
    results["confirm_code_sha256"] = {
        "codex/exec1.py": hashlib.sha256(CODE.read_bytes()).hexdigest(),
        "confirm_exec1.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }

    report = mod.render_report(results)
    report = report.replace("on the estimate window", "on the confirm window").replace(
        "the estimate leg", "the confirm leg"
    )
    head = decision["headline"]
    verdict = "counts" if head["counts"] else "does not count"
    banner = (
        f"**Confirm window {CONFIRM_START}..{CONFIRM_END}, run once by Claude.** Headline (P2 "
        f"against P0, {head['clocks']}, {head['size']}): saving {head['estimate_saving_bp']:.4f} "
        f"bp (t {head['estimate_t']:.2f}) on the estimate window and "
        f"{head['confirm_saving_bp']:.4f} bp (t {head['confirm_t']:.2f}) on the confirm window: "
        f"the saving {verdict} (t >= {GATE_T:g} in both). The text below is the frozen estimate "
        "report template applied to the confirm window.\n\n"
    )
    OUT.mkdir()
    for name, text in (
        ("results.json", json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False) + "\n"),
        ("REPORT.md", banner + report),
    ):
        with (OUT / name).open("x", encoding="utf-8") as fh:
            fh.write(text)
    print(banner.strip())


if __name__ == "__main__":
    main()
