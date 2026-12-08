"""Run the two reference signals end to end (sanity checks of the screen, not studies).

Usage (from the repo root)::

    USTALPHA_DATA_DIR=<data> uv run --locked python -m ustalpha.screen.examples [--validation]

Logs each card's JSON summary (no prices, no cost parameters). New cards look like this::

    import numpy as np
    from ustalpha.screen import marks, run_card, treasury

    def reversal(w):  # fade 20-session ZN yield moves above 15 bp; decided on the 15:00 mark
        m = marks.treasury_marks(["ZN"], sample=w.sample).set_index("session_date")
        move = m["dy_bp"].fillna(0.0).rolling(20).sum()  # yield change, bp (+ = yields up)
        side = np.sign(move).where(move.abs() > 15, 0.0)  # yields up -> buy futures
        return w.clip(side.fillna(0.0).to_frame("ZN"))  # date labels: trade next session

    def equity_momentum(w):  # settlement inputs: index the decisions by their publish time
        s = marks.settlement_marks(["ES"], sample=w.sample).set_index("available_at")
        mom = s["log_ret"].rolling(20).sum()
        return w.clip((-np.sign(mom)).fillna(0.0).to_frame("ZN"))  # equities up -> short ZN

    result = run_card(reversal, {"ZN": treasury("ZN")}, "REV20-1/H1/zn")
    result.dev.verdict.passed, result.admission.book_candidate
    rows = result.trial_rows()  # append with ustalpha.screen.dumps_rows(rows)
"""

import argparse
import json
import logging

from ustalpha.screen.card import CardResult, run_card
from ustalpha.screen.engine import treasury
from ustalpha.screen.reference import always_long, eom_last3

LOG = logging.getLogger(__name__)


def reference_cards(samples: tuple[str, ...] = ("development",)) -> dict[str, CardResult]:
    """The benchmark (always long ZN) and the EOM-1 H1 proxy on ``samples``."""
    legs = {"ZN": treasury("ZN")}
    return {
        "always_long_zn": run_card(always_long, legs, "REF-SCREEN/B0/longzn", samples=samples),
        "eom_last3_zn": run_card(eom_last3, legs, "REF-SCREEN/B1/eom3zn", samples=samples),
    }


def main() -> None:
    """Log the reference verdicts as JSON."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--validation", action="store_true", help="also run validation")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    samples = ("development", "validation") if args.validation else ("development",)
    for name, card in reference_cards(samples).items():
        LOG.info("%s\n%s", name, json.dumps(card.to_json(), indent=1))


if __name__ == "__main__":
    main()
