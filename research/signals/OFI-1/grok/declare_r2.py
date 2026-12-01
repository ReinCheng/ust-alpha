"""Write the OFI-1b and OFI-1F variant lists before any return is computed."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ofi_r2_spec import SELECTION, cheapest_root, variant_dicts

from ustalpha.eval.desk_cost import load
from ustalpha.studies import ofi1

OUT = Path(__file__).resolve().parent
FORBIDDEN = {
    "c1_bp",
    "c2_bp_per_k",
    "dv01_min_k",
    "dv01_max_k",
    "cost1",
    "cost2",
    "round_trip_bp",
}


def _scan(value: Any) -> None:
    """Raise if a delivered object names a cost parameter or a fitted bound."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in FORBIDDEN:
                msg = f"refusing to write {key}"
                raise RuntimeError(msg)
            _scan(item)
    elif isinstance(value, list):
        for item in value:
            _scan(item)


def main() -> None:
    """Resolve the cheap book from the cost model and store the grid."""
    models = load(ofi1.study_dir() / "desk_cost.toml")
    cheap = cheapest_root(models)
    variants = variant_dicts(cheap)
    shared = {
        "strip": ["ZT", "ZF", "ZN", "ZB", "UB"],
        "norm_sv": "L-minute signed volume / trailing 20-session same-minute RMS",
        "norm_imb": "L-minute imbalance / trailing 20-session same-minute RMS",
        "trail": 20,
        "min_hist": 10,
        "all_five_finite": True,
        "fomc": "no new entry at or after 13:59 on a scheduled statement day",
        "presettle": "no new entry at or after 14:31 on any day",
        "position": "one at a time, flat overnight, hold equals h from the entry",
        "cheap_book": cheap,
        "cheap_rule": "lowest desk round trip at USD 3k DV01 among ZT ZF ZN ZB UB; TN excluded",
        "selection": SELECTION,
    }
    block = {
        "h1_round2": {"status": "not_run"},
        "round2_followup": {
            "status": "declared",
            "spec": shared,
            "variants_declared": variants,
            "n_variants": len(variants),
            "development": None,
            "validation": None,
            "passes_gate": None,
        },
        "round2_ofi1f": {
            "status": "declared",
            "spec": shared,
            "variants_declared": variants,
            "n_variants": len(variants),
            "calibration": None,
            "validation": None,
            "why_a_desk_would_trade_it": None,
        },
    }
    _scan(block)
    path = OUT / "results.json"
    payload = json.loads(path.read_text())
    payload.update(block)
    text = json.dumps(payload, indent=1) + "\n"
    json.loads(text)
    path.write_text(text)
    print("declared", len(variants), "cheap_book", cheap)


if __name__ == "__main__":
    main()
