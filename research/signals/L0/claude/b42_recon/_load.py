"""Load builds A (b42a) and B (b42b) of CLOCKWF-1 side by side for ``recon.py`` (no placebo)."""

import importlib.util
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

HERE = Path(__file__).resolve().parent
L0 = HERE.parent


def load_module(name: str, path: Path) -> ModuleType:
    """Import a screen script from its file path under ``name``."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


A = load_module("b42a", L0 / "b42a" / "run_b42a.py")
B = load_module("b42b", L0 / "b42b" / "run_b42b.py")


def load_all() -> dict[str, Any]:
    """Inputs of both builds, each cut before 2025-01-01 by its own guard.

    B loads first: it replaces ``marks._gsw`` with the GSW curve cut at 2025-01-01, so A's DV01s
    use the same sealed curve.
    """
    t0 = time.time()
    tm, cal = B.load_treasury()
    desk = B.desk_cost.load()
    pv = B.marks.store.latest_version("rates_1m", B.DATA_DIR)
    bases = {}
    for root in B.TREASURY:
        intr = B.slot_prices(B.DATA_DIR / "panels" / "rates_1m" / str(pv) / f"root={root}", "ts")
        bases[root], _ = B.treasury_base(root, tm, intr, cal, desk[root].order_cost_bp(B.K_DV01))
    bases["PACK"], _ = B.load_pack(cal)
    fps, _ = B.load_footprints(cal)
    clocks_b, _ = B.build_clocks(cal, B.raw_calendars(B.REPO_ROOT))
    print("B loaded", round(time.time() - t0), "s", file=sys.stderr)
    sessions = A.calendar()
    raw = A.clock_dates(sessions)
    minutes = sorted({m for v in raw.values() for _, m in v if m >= 0})
    market = A.load_market(minutes)
    clocks_a, _ = A.clock_events(raw, market.sessions)
    print("A loaded", round(time.time() - t0), "s", file=sys.stderr)
    if max(A.LOADED_MAX).isoformat() >= "2025-01-01" or max(B.LOADED.values()) >= "2025-01-01":
        msg = "seal breached"
        raise ValueError(msg)
    return {
        "cal": cal,
        "bases": bases,
        "fps": fps,
        "clocksB": clocks_b,
        "market": market,
        "clocksA": clocks_a,
    }
