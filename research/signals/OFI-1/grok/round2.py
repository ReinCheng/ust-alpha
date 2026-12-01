"""Run the declared OFI-1b and OFI-1F grids. The list is read from results.json.

Round 1 is not recomputed. H1 is restated under C1. Selection uses the design
window only.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from ofi_panel import CLOCKS, N_CLOCK, build_panel, trading_days
from ofi_r2 import (
    FOMC_BLOCK,
    assert_round2,
    book_market,
    bounce_pack,
    desk_view,
    gross_split,
    score_level,
    select_variant,
    strip_z,
    window_row,
)
from ofi_r2_spec import MIN_TRADES_CAL, MIN_TRADES_DEV, cheapest_root, variant_dicts
from ofi_stats import (
    by_year,
    concentration,
    deflated_sharpe,
    holm_adjust,
    one_sided_p,
    sharpe_moments,
)
from study import execute, load_flags, spec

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


def clean(value: Any) -> Any:
    """JSON value. Non-finite floats become null."""
    if isinstance(value, dict):
        return {str(key): clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, (np.floating, float)):
        out = float(value)
        return None if not math.isfinite(out) else out
    if isinstance(value, (np.integer, int)) and not isinstance(value, bool):
        return int(value)
    return value


def _declared(cheap: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The list written before this run. A mismatch with the source grid is an error."""
    payload = json.loads((OUT / "results.json").read_text())
    follow = payload.get("round2_followup")
    forward = payload.get("round2_ofi1f")
    if not isinstance(follow, dict) or follow.get("status") not in {"declared", "complete"}:
        msg = "declare the variants before scoring them"
        raise RuntimeError(msg)
    expected = variant_dicts(cheap)
    if follow.get("variants_declared") != expected:
        msg = "OFI-1b declaration does not match the source grid"
        raise RuntimeError(msg)
    if not isinstance(forward, dict) or forward.get("variants_declared") != expected:
        msg = "OFI-1F declaration does not match the source grid"
        raise RuntimeError(msg)
    return payload, expected


def _h1(panel: Any, flags: dict[str, np.ndarray], models: dict[str, Any]) -> dict[str, Any]:
    """Pre-registered H1 with the FOMC blackout. 14:31-14:55 stays open on other days."""
    fomc = flags["fomc"]
    entry_ok = np.ones((len(panel.days), N_CLOCK), dtype=bool)
    entry_ok[np.ix_(fomc, CLOCKS >= FOMC_BLOCK)] = False
    rule = spec(book="ZN", L=5, h=5, q=0.8, name="H1_C1")
    rule["_entry_ok"] = entry_ok
    ran = execute(panel, rule, flags, {}, ("development", "validation"))
    years = panel.years()
    block: dict[str, Any] = {
        "c1": (
            "Scheduled FOMC statement days: no new entry at or after 13:59. "
            "14:31-14:55 is not skipped on other days."
        ),
        "c2": "Headline enters at the open of t. The later entry enters at t+1 and exits at t+5.",
        "c3": "Desk cost is the decision. Stress is one tick plus USD 2.50 at the entry open.",
        "rule": "ZN L=5 h=5 continuation q=0.80, plus the FOMC blackout",
    }
    for window in ("development", "validation"):
        pack = ran[window]
        block[window] = window_row(pack)
        use = pack["use"]
        block.setdefault("concentration", {})[window] = concentration(
            pack["daily_desk"], leave_one_out=True
        )
        block.setdefault("by_year", {})[window] = by_year(pack["daily_desk"], years[use])
        split = gross_split(ran["pos"], ran["fwd"], panel.forward("ZN", 1), use)
        if float(split["add_up_residual_bp"]) > 1e-6:
            msg = "H1 gross split does not add up"
            raise RuntimeError(msg)
        block.setdefault("gross_split", {})[window] = split
        bounced = bounce_pack(
            panel,
            ran["pos"],
            "ZN",
            5,
            float(ran["cost_bp"]),
            use=use,
            fomc=fomc,
            presettle=False,
        )
        block.setdefault("one_minute_later", {})[window] = window_row(bounced)
    dev, val = block["development"], block["validation"]
    kill_dev = "reject" if not (dev["daily_net_bp"] > 0.0 and dev["nw_t"] >= 2.0) else "pass"
    kill_val = "reject" if not (val["daily_net_bp"] > 0.0) else "pass"
    block["kill"] = {"development": kill_dev, "validation": kill_val, "holdout": "not eligible"}
    block["desk_view"] = {
        "development": desk_view(
            models,
            "ZN",
            ran["development"]["daily_gross"],
            ran["development"]["daily_abs"],
            float(ran["development"]["unit_gross_bp"]),
        ),
        "validation": desk_view(
            models,
            "ZN",
            ran["validation"]["daily_gross"],
            ran["validation"]["daily_abs"],
            float(ran["validation"]["unit_gross_bp"]),
        ),
    }
    block["status"] = "complete"
    return block


def _grid(
    panel: Any,
    variants: list[dict[str, Any]],
    fomc: np.ndarray,
    windows: tuple[str, ...],
) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]]:
    """Score every declared variant. The caller selects from the design window alone."""
    levels: dict[tuple[str, int], np.ndarray] = {}
    stored: list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]] = []
    for variant in variants:
        key = (str(variant["norm"]), int(variant["L"]))
        if key not in levels:
            levels[key] = strip_z(panel, int(variant["L"]), str(variant["norm"]))
            finite = float(np.isfinite(levels[key]).mean())
            print("z", key[0], key[1], "finite", round(finite, 3), flush=True)
        ran = score_level(panel, levels[key], variant, fomc, windows)
        stored.append((variant, ran, {window: window_row(ran[window]) for window in windows}))
    return stored


def _design_rows(
    stored: list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]],
    window: str,
) -> list[dict[str, Any]]:
    """Fields the selector is allowed to see."""
    rows: list[dict[str, Any]] = []
    for variant, _ran, packs in stored:
        stat = packs[window]
        rows.append(
            {
                "id": variant["id"],
                "zcut": variant["zcut"],
                "h": variant["h"],
                "delay": variant["delay"],
                "n_trades": stat["n_trades"],
                "nw_t": stat["nw_t"],
            }
        )
    return rows


def _enrich(
    panel: Any,
    variant: dict[str, Any],
    ran: dict[str, Any],
    windows: tuple[str, ...],
    fomc: np.ndarray,
    *,
    models: dict[str, Any],
    presettle: bool,
) -> dict[str, Any]:
    """Bounce, gross split, concentration and the size view for the chosen rule."""
    years = panel.years()
    fwd_1, _stress, _cost = book_market(panel, str(variant["book"]), 1)
    out: dict[str, Any] = {"concentration": {}, "by_year": {}, "gross_split": {}, "desk_view": {}}
    out["one_minute_later"] = {}
    for window in windows:
        pack = ran[window]
        use = pack["use"]
        out["concentration"][window] = concentration(pack["daily_desk"], leave_one_out=True)
        out["by_year"][window] = by_year(pack["daily_desk"], years[use])
        split = gross_split(ran["pos"], ran["fwd"], fwd_1, use)
        if float(split["add_up_residual_bp"]) > 1e-6:
            msg = "gross split does not add up"
            raise RuntimeError(msg)
        out["gross_split"][window] = split
        bounced = bounce_pack(
            panel,
            ran["pos"],
            str(variant["book"]),
            int(variant["h"]),
            float(ran["cost"]),
            use=use,
            fomc=fomc,
            presettle=presettle,
        )
        out["one_minute_later"][window] = window_row(bounced)
        out["desk_view"][window] = desk_view(
            models,
            str(variant["book"]),
            pack["daily_gross"],
            pack["daily_abs"],
            float(pack["unit_gross_bp"]),
        )
    return out


def _why(
    window_name: str,
    dev: dict[str, Any],
    other: dict[str, Any] | None,
    passes: bool | None,
    direction: str,
) -> str:
    """Plain statement of whether a desk would trade the chosen rule."""
    bits: list[str] = []
    sharpe = float(dev["sharpe_annual"])
    if passes is True:
        bits.append("The Amendment-1 gate passes, so the OFI-1L holdout may be run once.")
    elif passes is False:
        bits.append("The Amendment-1 gate fails, so the holdout stays closed.")
    bits.append(f"{window_name} annual Sharpe is {sharpe:.2f}. The desk target is 2 to 3.")
    stress_loss = float(dev["stress_daily_net_bp"]) <= 0.0
    if other is not None and float(other.get("stress_daily_net_bp", 0.0)) <= 0.0:
        stress_loss = True
    if stress_loss:
        bits.append(
            "The one-tick stress loses in a scored window, so the edge is about one round trip."
        )
    if float(dev["daily_net_bp"]) <= 0.0:
        bits.append("The design window loses after the desk cost. A desk would not trade it.")
    elif passes is None:
        bits.append("The rule is frozen for 2026-12-01 to 2027-02-26. That window is not recorded.")
    if direction != "fade":
        bits.append("The selected rule is a continuation, so the fade prior did not win the grid.")
    return " ".join(bits)


def _holm(rows: list[dict[str, Any]]) -> list[dict[str, float | str]]:
    """One-sided Holm on the design-window t of the declared variants."""
    p_values = np.asarray([one_sided_p(float(row["nw_t"])) for row in rows], dtype=np.float64)
    adjusted = holm_adjust(p_values)
    return [
        {"id": str(row["id"]), "p": float(p_values[i]), "holm_p": float(adjusted[i])}
        for i, row in enumerate(rows)
    ]


def _sharpes(path: Path) -> list[float]:
    """Annual Sharpes already logged, excluding an earlier round-2 pass."""
    found: list[float] = []
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            if str(row["notes"]).startswith("round2"):
                continue
            try:
                found.append(float(row["sharpe"]))
            except ValueError:
                continue
    return found


def _dsr(daily: np.ndarray, annual: list[float], n_trials: int) -> dict[str, Any]:
    """Deflated Sharpe. Trial Sharpes are converted from annual to per day."""
    per_day = [value / math.sqrt(252.0) for value in annual if math.isfinite(value)]
    variance = float(np.var(per_day, ddof=1)) if len(per_day) > 2 else math.nan
    sharpe, skew, kurt = sharpe_moments(np.asarray(daily, dtype=np.float64))
    return deflated_sharpe(
        sharpe,
        int(np.isfinite(daily).sum()),
        n_trials,
        skew,
        kurt,
        sr_variance=variance,
    )


def _line(tag: str, row: dict[str, Any]) -> None:
    """One progress line. No prices and no cost parameters."""
    print(
        tag,
        row.get("id", ""),
        "t",
        round(float(row["nw_t"]), 3),
        "bp",
        round(float(row["daily_net_bp"]), 4),
        "sr",
        round(float(row["sharpe_annual"]), 3),
        "usd",
        round(float(row["usd_per_day"]), 1),
        "n",
        int(row["n_trades"]),
        "stress",
        round(float(row["stress_daily_net_bp"]), 4),
        flush=True,
    )


def _trials(rows: list[dict[str, Any]]) -> None:
    """Replace prior round-2 rows and append this pass."""
    path = OUT / "trials.csv"
    with path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        kept = [row for row in reader if not str(row["notes"]).startswith("round2")]
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(kept)
        writer.writerows(rows)


def _write(h1: dict[str, Any], follow: dict[str, Any], forward: dict[str, Any]) -> None:
    """Merge the round-2 keys into results.json. Round-1 keys stay."""
    path = OUT / "results.json"
    payload = json.loads(path.read_text())
    block = clean({"h1_round2": h1, "round2_followup": follow, "round2_ofi1f": forward})
    _scan(block)
    payload.update(block)
    text = json.dumps(payload, indent=1) + "\n"
    json.loads(text)
    path.write_text(text)


def _pick(
    stored: list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]],
    chosen_id: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]:
    """The stored row whose id the selector returned."""
    for variant, ran, packs in stored:
        if variant["id"] == chosen_id:
            return variant, ran, packs
    msg = f"missing variant {chosen_id}"
    raise RuntimeError(msg)


def _table(
    stored: list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]],
) -> list[dict[str, Any]]:
    """Declared id plus each scored window. No daily arrays."""
    table: list[dict[str, Any]] = []
    for variant, _ran, packs in stored:
        row: dict[str, Any] = {"id": variant["id"]}
        row.update(packs)
        table.append(row)
    return table


def _log_rows(
    signal: str,
    stored: list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]],
    chosen_id: str,
    window: str,
) -> list[dict[str, Any]]:
    """One trials.csv row per declared variant on the design window."""
    rows: list[dict[str, Any]] = []
    for variant, _ran, packs in stored:
        stat = packs[window]
        rows.append(
            {
                "date": "2026-12-01",
                "signal": signal,
                "version": "v1",
                "params": json.dumps(variant),
                "target": variant["book"],
                "h": variant["h"],
                "ic": "",
                "ic_t": stat["nw_t"],
                "net_bp_per_trade": stat["mean_net_per_trade_bp"],
                "sharpe": stat["sharpe_annual"],
                "n_obs": stat["n_days"],
                "gate_reached": "round2",
                "decision": "chosen" if variant["id"] == chosen_id else "variant",
                "notes": f"round2 {window}",
            }
        )
    return rows


def _assemble(
    shared: dict[str, Any],
    variants: list[dict[str, Any]],
    stored: list[tuple[dict[str, Any], dict[str, Any], dict[str, dict[str, Any]]]],
    design: str,
    floor: int,
    *,
    panel: Any,
    fomc: np.ndarray,
    models: dict[str, Any],
    annual: list[float],
    n_trials: int,
    presettle: bool,
    passes: bool | None,
) -> tuple[dict[str, Any], dict[str, Any], np.ndarray]:
    """Choose on the design window, then attach the other windows already scored."""
    design_rows = _design_rows(stored, design)
    winner = select_variant(design_rows, floor)
    variant, ran, packs = _pick(stored, str(winner["id"]))
    extra = _enrich(panel, variant, ran, tuple(packs), fomc, models=models, presettle=presettle)
    dev = packs[design]
    others = [name for name in packs if name != design]
    other = packs[others[0]] if others else None
    other_name = others[0] if others else ""
    spec_out = dict(shared)
    spec_out["chosen"] = variant
    body: dict[str, Any] = {
        "status": "complete",
        "spec": spec_out,
        "variants_declared": variants,
        "n_variants": len(variants),
        "chosen_id": variant["id"],
        "trade_floor": floor,
        "trade_floor_met": int(winner["n_trades"]) >= floor,
        "variant_results": _table(stored),
        "holm": _holm(design_rows),
        "deflated_sharpe": _dsr(ran[design]["daily_desk"], annual, n_trials),
        "why_a_desk_would_trade_it": _why(design, dev, other, passes, str(variant["direction"])),
    }
    body[design] = dev
    if other is not None:
        body[other_name] = other
    body.update(extra)
    return body, variant, ran[design]["daily_desk"]


def main() -> None:
    """Restate H1, score the declared grids, and write results.json."""
    probe = OUT / "_rt_probe.py"
    if probe.is_file():
        probe.unlink()
    assert_round2()
    print("self_check_ok", flush=True)
    models = load(ofi1.study_dir() / "desk_cost.toml")
    cheap = cheapest_root(models)
    payload, variants = _declared(cheap)
    shared = dict(payload["round2_followup"]["spec"])
    n_round1 = int(payload["n_variants_evaluated"])
    prior = _sharpes(OUT / "trials.csv")
    days, _audit = trading_days()
    panel = build_panel(days, models, "tick")
    flags, _counts = load_flags(panel)
    print("tick_panel", len(panel.days), flush=True)
    h1 = _h1(panel, flags, models)
    _line("H1dev", h1["development"])
    _line("H1val", h1["validation"])
    stored = _grid(panel, variants, flags["fomc"], ("development", "validation"))
    dev_annual = prior + [float(packs["development"]["sharpe_annual"]) for _v, _r, packs in stored]
    follow, chosen, _daily = _assemble(
        shared,
        variants,
        stored,
        "development",
        MIN_TRADES_DEV,
        panel=panel,
        fomc=flags["fomc"],
        models=models,
        annual=dev_annual,
        n_trials=n_round1 + len(variants),
        presettle=True,
        passes=None,
    )
    dev = follow["development"]
    val = follow["validation"]
    gate = bool(
        math.isfinite(float(dev["nw_t"]))
        and float(dev["nw_t"]) >= 2.5
        and math.isfinite(float(val["daily_net_bp"]))
        and float(val["daily_net_bp"]) > 0.0
    )
    follow["passes_gate"] = gate
    follow["why_a_desk_would_trade_it"] = _why(
        "Development", dev, val, gate, str(chosen["direction"])
    )
    _line("Bdev", {**dev, "id": chosen["id"]})
    _line("Bval", {**val, "id": chosen["id"]})
    print("gate", gate, "floor", follow["trade_floor_met"], flush=True)
    logs = _log_rows("OFI-1b", stored, str(chosen["id"]), "development")
    del stored, panel
    true_panel = build_panel(days, models, "true")
    true_flags, _true_counts = load_flags(true_panel)
    print("true_panel", len(true_panel.days), flush=True)
    true_stored = _grid(true_panel, variants, true_flags["fomc"], ("calibration",))
    cal_annual = dev_annual + [
        float(packs["calibration"]["sharpe_annual"]) for _v, _r, packs in true_stored
    ]
    forward, f_chosen, _f_daily = _assemble(
        shared,
        variants,
        true_stored,
        "calibration",
        MIN_TRADES_CAL,
        panel=true_panel,
        fomc=true_flags["fomc"],
        models=models,
        annual=cal_annual,
        n_trials=n_round1 + 2 * len(variants),
        presettle=True,
        passes=None,
    )
    forward["validation"] = None
    forward["validation_note"] = "2026-12-01..2027-02-26 is not recorded and was not run."
    cal = forward["calibration"]
    forward["why_a_desk_would_trade_it"] = _why(
        "Calibration", cal, None, None, str(f_chosen["direction"])
    )
    _line("Fcal", {**cal, "id": f_chosen["id"]})
    logs.extend(_log_rows("OFI-1F", true_stored, str(f_chosen["id"]), "calibration"))
    _trials(logs)
    _write(h1, follow, forward)
    print("wrote", chosen["id"], f_chosen["id"], flush=True)


if __name__ == "__main__":
    main()
