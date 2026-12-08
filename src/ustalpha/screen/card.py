"""One call from a signal function to the L0 verdict, the validation read and book admission.

``run_card(signal, legs, card_id)`` calls ``signal(window)`` once per sample (development, then
validation unless ``samples`` says otherwise), simulates each target (``engine.simulate``), scores
it (``verdict.l0_verdict``) and, with both samples, applies the book admission rule
(``verdict.sleeve_admission``). The signal receives the ``Window`` and must only read data up to
``window.end`` (pass ``sample=window.sample`` to every ``marks`` reader, which enforces it). The
2025+ holdout is sealed everywhere (2023-2024 opened as the "recent" sample on 2026-12-08).
"""

import inspect
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final

import pandas as pd

from ustalpha.screen.engine import LegSpec, Simulation, simulate
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import (
    Admission,
    L0Verdict,
    admission_rows,
    check_candidate_id,
    code_hash,
    l0_verdict,
    sleeve_admission,
    trial_rows,
)
from ustalpha.screen.windows import SAMPLES, Window, window

type SignalFn = Callable[[Window], pd.DataFrame]

PACKAGE_DIR: Final = Path(__file__).resolve().parent


@dataclass(frozen=True, slots=True, kw_only=True)
class SampleResult:
    """Simulation and verdict of one sample."""

    simulation: Simulation
    verdict: L0Verdict


@dataclass(frozen=True, slots=True, kw_only=True)
class CardResult:
    """Everything ``run_card`` produced for one candidate."""

    card_id: str
    run_id: str
    code: str
    results: Mapping[str, SampleResult]
    admission: Admission | None

    @property
    def dev(self) -> SampleResult:
        """Development result."""
        return self.results["development"]

    @property
    def val(self) -> SampleResult:
        """Validation result (KeyError if validation was not run)."""
        return self.results["validation"]

    @property
    def l0_passed(self) -> bool | None:
        """The development L0 gate (None if development was not run)."""
        r = self.results.get("development")
        return None if r is None else r.verdict.passed

    def trial_rows(self, note: str = "") -> list[dict[str, Any]]:
        """``trials.jsonl`` rows of every sample's verdict and of the admission checks."""
        rows = [
            row
            for r in self.results.values()
            for row in trial_rows(r.verdict, run_id=self.run_id, code=self.code, note=note)
        ]
        if self.admission is not None:
            rows += admission_rows(
                self.admission,
                run_id=self.run_id,
                cost_id=self.dev.verdict.cost_id,
                code=self.code,
                dev_n=self.dev.verdict.sessions,
                val_n=self.val.verdict.sessions,
            )
        return rows

    def to_json(self) -> dict[str, Any]:
        """JSON-ready summary: verdicts, admission and diagnostics (no trade ledger, no prices)."""
        return {
            "card_id": self.card_id,
            "run_id": self.run_id,
            "code": self.code,
            "l0_passed": self.l0_passed,
            "book_candidate": None if self.admission is None else self.admission.book_candidate,
            "samples": {
                k: {
                    **r.verdict.to_json(),
                    "roll_orders": r.simulation.roll_orders,
                    "roll_gaps": r.simulation.roll_gaps,
                }
                for k, r in self.results.items()
            },
            "admission": None if self.admission is None else self.admission.to_json(),
        }


def signal_code_paths(signal: SignalFn) -> list[Path]:
    """The signal's source file followed by this package's modules (sorted)."""
    paths = sorted(PACKAGE_DIR.glob("*.py"))
    try:
        src = inspect.getsourcefile(signal)
    except TypeError:
        src = None
    return ([Path(src)] if src else []) + paths


def run_card(
    signal: SignalFn,
    legs: Mapping[str, LegSpec],
    card_id: str,
    *,
    samples: Sequence[str] = ("development", "validation"),
    run_id: str | None = None,
    code: str | None = None,
) -> CardResult:
    """Run one candidate through the screen on the requested samples.

    Args:
        signal: ``signal(window) -> target`` (``engine`` conventions: units of USD 3k DV01 per
            leg, rows = decisions with tz-aware times or New York date labels).
        legs: leg name -> ``LegSpec`` (``engine.treasury("ZN")``, ``engine.stir_pack(5, 8)``).
        card_id: ``CARD-1/H1/variant``.
        samples: subset of ``("development", "validation")``, in that order.
        run_id: trial run id (default ``claude-r0-<today>``).
        code: code hash for the trial rows (default: sha256 of the signal's file + this package).

    Returns:
        ``CardResult`` (``.dev``, ``.val``, ``.admission``, ``.trial_rows()``, ``.to_json()``).
    """
    check_candidate_id(card_id)
    bad = [s for s in samples if s not in SAMPLES]
    if bad or not samples:
        msg = f"samples must be a nonempty subset of {SAMPLES}, got {list(samples)}"
        raise ValueError(msg)
    rid = run_id or f"claude-r0-{date.today():%Y%m%d}"
    digest = code or code_hash(signal_code_paths(signal))
    results: dict[str, SampleResult] = {}
    for s in samples:
        w = window(s)
        sim = simulate(signal(w), legs, sample=s)
        verdict = l0_verdict(
            sim.daily, sim.trades, card_id, sim.cost_id, sample=s, eom1_mtm=eom1_mtm(s)
        )
        results[s] = SampleResult(simulation=sim, verdict=verdict)
    admission = None
    if "development" in results and "validation" in results:
        d, v = results["development"].simulation, results["validation"].simulation
        admission = sleeve_admission(
            d.daily,
            d.trades,
            v.daily,
            v.trades,
            card_id=card_id,
            eom1_mtm=pd.concat([eom1_mtm("development"), eom1_mtm("validation")]),
        )
    return CardResult(
        card_id=card_id, run_id=rid, code=digest, results=results, admission=admission
    )
