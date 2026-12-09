"""One-time OTRPRE-1 pre-sample run of screen D's frozen batch-33 code (PRESAMPLE.md).

Imports ``research/signals/L0/claude/b33d/run_b33d.py`` unchanged and calls its own window loader
and simulator on the new ``presample`` cash window (OTRPRE-1 variants only). Writes
``results_d.json`` here. Run once with ``uv run --locked python`` on this file.
"""

import hashlib
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
FROZEN = HERE.parents[2] / "signals" / "L0" / "claude" / "b33d" / "run_b33d.py"


def main() -> None:
    """Run OTRPRE-1 H1, S1 and S2 on the presample with the frozen code."""
    spec = importlib.util.spec_from_file_location("run_b33d", FROZEN)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.VARIANTS = [v for v in mod.VARIANTS if v.card == "OTRPRE-1"]
    costs = mod.OrderCosts(models=mod.desk_cost.load())
    book = mod.build_book(mod.cash.auctions(), mod.cash.securities())
    data = mod.load_window("presample")
    stats, _ = mod.run_window("presample", data, book, costs)
    out = {
        "frozen_code": str(FROZEN.relative_to(HERE.parents[3])),
        "frozen_sha256": hashlib.sha256(FROZEN.read_bytes()).hexdigest(),
        "sessions": [str(data.sessions[0]), str(data.sessions[-1]), len(data.sessions)],
        "results": stats,
    }
    (HERE / "results_d.json").write_text(json.dumps(mod.clean(out), indent=2) + "\n")


if __name__ == "__main__":
    main()
