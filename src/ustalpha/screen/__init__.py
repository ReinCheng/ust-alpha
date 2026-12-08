"""Slow-signal screen: daily target positions -> L0 verdict, validation read and book admission.

Modules: ``windows`` (samples and the sealed 2023+ holdout), ``marks`` (Treasury 15:00 marks, CME
settlements, GE/SR3 packs, session calendar), ``engine`` (execution clock, rolls, costs, trades),
``verdict`` (L0 gates, book admission, trial rows), ``card`` (``run_card``), ``reference`` and
``examples`` (benchmark and EOM-1 proxy).
"""

from ustalpha.screen import marks
from ustalpha.screen.card import CardResult, SampleResult, run_card
from ustalpha.screen.engine import LegSpec, Simulation, simulate, stir_pack, treasury
from ustalpha.screen.verdict import (
    Admission,
    L0Verdict,
    dumps_rows,
    l0_verdict,
    sleeve_admission,
    trial_rows,
)
from ustalpha.screen.windows import HoldoutSealedError, Window, window

__all__ = [
    "Admission",
    "CardResult",
    "HoldoutSealedError",
    "L0Verdict",
    "LegSpec",
    "SampleResult",
    "Simulation",
    "Window",
    "dumps_rows",
    "l0_verdict",
    "marks",
    "run_card",
    "simulate",
    "sleeve_admission",
    "stir_pack",
    "treasury",
    "trial_rows",
    "window",
]
