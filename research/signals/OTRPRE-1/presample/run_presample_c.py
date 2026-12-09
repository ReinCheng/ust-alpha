"""One-time OTRPRE-1 pre-sample replication with screen C's frozen batch-33 code (PRESAMPLE.md).

Imports ``research/signals/L0/claude/b33c/run_b33c.py`` unchanged and calls its own loader, event
builder, simulator and summary on the ``presample`` cash window, OTRPRE-1 only. Writes
``results_c.json`` here.
"""

import hashlib
import importlib.util
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
FROZEN = HERE.parents[2] / "signals" / "L0" / "claude" / "b33c" / "run_b33c.py"


def main() -> None:
    """Run OTRPRE-1 H1, S1 and S2 on the presample with the frozen code."""
    spec = importlib.util.spec_from_file_location("run_b33c", FROZEN)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    master = pd.read_parquet(mod.cash.SECURITIES_DIR / "securities.parquet")
    ctx = mod.load("presample", master, mod.desk_cost.load())
    events, _ = mod.all_events(ctx)
    # The EOM-1 cash-proxy diagnostic raises on 2011-2017 (a proxy trade lacks funding or DV01);
    # it decides nothing, so a zero series stands in and the correlation is not reported.
    eom = pd.Series(0.0, index=pd.DatetimeIndex(ctx.sessions))
    me = mod.month_end_sessions(ctx.sessions)
    out = {}
    for s in mod.SPECS:
        if s.card != "OTRPRE-1":
            continue
        run = mod.run_variant(ctx, s, events.get(f"{s.card}/{s.variant}", []))
        out[s.candidate_id] = mod.summarise(ctx, run, eom, me)
    payload = {
        "frozen_code": "research/signals/L0/claude/b33c/run_b33c.py",
        "frozen_sha256": hashlib.sha256(FROZEN.read_bytes()).hexdigest(),
        "last_date_read": ctx.last_read,
        "note": "EOM-1 proxy correlation not computed (diagnostic failed on this window)",
        "results": out,
    }
    (HERE / "results_c.json").write_text(json.dumps(payload, indent=2, default=str) + "\n")
    print({k: (v.get("trades"), v.get("net")) for k, v in out.items()})


if __name__ == "__main__":
    main()
