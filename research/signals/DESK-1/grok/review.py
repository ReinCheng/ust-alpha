"""DESK-1 review: reprice the studied signals at the desk's execution cost.

Reads the review extract only. Writes results.json and REPORT.md beside this file.
The cost table's coefficients are never written out.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import auc_desk
import eom_desk
import fomc_desk
import gk_desk
from common import clean, cost_table

HERE = Path(__file__).resolve().parent
BARS = {"GK-112": 2.5, "AUC-1": 2.0, "EOM-1": 2.0, "FOMC-1": 1.0}


def _drop_scratch() -> None:
    """Remove probe scripts. They are not part of the deliverable."""
    names = (
        "probe_layout.py",
        "probe_time.py",
        "_fix_lint.py",
        "_lint.json",
        "_drop.py",
        "_report.py",
        "_regen.py",
    )
    for name in names:
        path = HERE / name
        if path.is_file():
            path.unlink()


def _num(block: dict[str, Any] | None, window: str, key: str) -> float:
    """A statistic, or NaN when the block does not have it."""
    if not block:
        return math.nan
    raw = block.get(window, block)
    if isinstance(raw, dict) and key in raw:
        raw = raw[key]
    elif isinstance(block.get(window), dict):
        raw = block[window].get(key)
    else:
        raw = block.get(key)
    try:
        value = float(raw)
    except TypeError, ValueError:
        return math.nan
    return value


def _positive(value: float) -> bool:
    """True when a mean is finite and above zero."""
    return math.isfinite(value) and value > 0


def _fmt(value: float, digits: int = 2) -> str:
    """A short number, or n/a."""
    if not math.isfinite(value):
        return "n/a"
    return f"{value:.{digits}f}"


def _primary_verdict(
    dev_mean: float,
    val_mean: float,
    dev_t: float,
    val_t: float,
    bar: float,
    *,
    patient: bool,
    stress_val: float | None,
) -> str:
    """Yes only for a patient pre-registered primary that clears its own t bar on both windows.

    An urgent or mixed entry cannot be yes: the desk cost is a floor there. A searched design
    never uses this function.
    """
    if not (_positive(dev_mean) and _positive(val_mean)):
        return "no"
    if not patient:
        if stress_val is not None and not _positive(stress_val):
            return "no"
        return "maybe"
    if dev_t >= bar and val_t >= 1.0:
        return "yes"
    return "maybe"


def _searched_verdict(dev_mean: float, val_mean: float, stress_val: float | None) -> str:
    """A design chosen after looking at development. Never yes."""
    if not (_positive(dev_mean) and _positive(val_mean)):
        return "no"
    if stress_val is not None and not _positive(stress_val):
        return "no"
    return "maybe"


def _top(rows: list[dict[str, Any]], n: int = 5) -> list[dict[str, Any]]:
    """Highest development USD per year per 1k, among variants with at least 20 trades."""
    ok = [r for r in rows if int(r["development"].get("n") or 0) >= 20]
    ok.sort(key=lambda r: float(r["development"].get("usd_per_year_per_1k") or -1e99), reverse=True)
    return ok[:n]


def _line(row: dict[str, Any]) -> str:
    """One variant, development first, validation beside it."""
    dev, val = row["development"], row["validation"]
    return (
        f"{row['name']}: dev n {dev.get('n')} mean {_fmt(_num(dev, '', 'mean_net_bp'))} bp "
        f"t {_fmt(_num(dev, '', 'nw_t'))} USD/yr/1k {_fmt(_num(dev, '', 'usd_per_year_per_1k'), 0)}; "  # noqa: E501
        f"val n {val.get('n')} mean {_fmt(_num(val, '', 'mean_net_bp'))} t {_fmt(_num(val, '', 'nw_t'))} "  # noqa: E501
        f"USD/yr/1k {_fmt(_num(val, '', 'usd_per_year_per_1k'), 0)}"
    )


def _window_line(label: str, block: dict[str, Any]) -> str:
    """Primary statistics for one order size."""
    dev, val = block.get("development", {}), block.get("validation", {})
    size = block.get("order_dv01_k")
    size_txt = f", order {_fmt(float(size), 1)}k DV01" if isinstance(size, (int, float)) else ""
    return (
        f"{label}{size_txt}: dev n {dev.get('n')} gross {_fmt(_num(dev, '', 'mean_gross_bp'))} "
        f"net {_fmt(_num(dev, '', 'mean_net_bp'))} bp t {_fmt(_num(dev, '', 'nw_t'))} "
        f"Sharpe/trade {_fmt(_num(dev, '', 'sharpe_trade'))}; "
        f"val n {val.get('n')} gross {_fmt(_num(val, '', 'mean_gross_bp'))} "
        f"net {_fmt(_num(val, '', 'mean_net_bp'))} t {_fmt(_num(val, '', 'nw_t'))}"
    )


def _sizing_text(sizing: dict[str, Any]) -> str:
    """The P&L-maximising size. Development expectation is in sample."""
    note = f" {sizing['note']}" if sizing.get("note") else ""
    return (
        f"Size {_fmt(_num(sizing, '', 'order_dv01_k'), 1)}k DV01 "
        f"({sizing.get('binding')}).{note} "
        f"Development, in sample: {_fmt(_num(sizing, '', 'expected_usd_per_trade'), 0)} USD per trade "  # noqa: E501
        f"(sd {_fmt(_num(sizing, '', 'sd_usd_per_trade'), 0)}), "
        f"{_fmt(_num(sizing, '', 'expected_usd_per_year'), 0)} USD per year "
        f"(sd {_fmt(_num(sizing, '', 'sd_usd_per_year'), 0)}). "
        f"Validation at that same size: "
        f"{_fmt(_num(sizing, '', 'validation_usd_per_trade_at_development_size'), 0)} USD per trade, "  # noqa: E501
        f"{_fmt(_num(sizing, '', 'validation_usd_per_year_at_development_size'), 0)} USD per year."
    )


def _section(title: str, body: list[str]) -> str:
    """A markdown section."""
    return "## " + title + "\n\n" + "\n\n".join(body) + "\n"


def _build_report(out: dict[str, Any]) -> str:
    """Plain-language report. Every variant name was fixed in the pricers before this run."""
    g, a, e, f = (out["signals"][k] for k in ("GK-112", "AUC-1", "EOM-1", "FOMC-1"))
    answer = [
        "# Can the desk make money from the signals it has already studied?",
        "",
        out["answer"],
        "",
        "## How to read the numbers",
        "",
        "P&L is in bp of yield per 1,000 DV01 deployed, unless the name says `_pbps` or `_usd`. "
        "A long futures trade converts price bps by dividing by modified duration, so a ZN price "
        "move of 6.3 price bps is 1 yield bp. Positive means the trade made money.",
        "",
        "The pre-registered primary is the only design that can be called yes. That requires both "
        "windows positive, a development t at or above the signal's own bar (GK 2.5, AUC 2.0, "
        "EOM 2.0, FOMC 1.0), a validation t of at least 1, and a patient entry. Anything chosen "
        "after scanning the grid is a search: it can be maybe, and it cannot be yes.",
        "",
        "Selection, declared before the run: among variants with at least 20 development trades, "
        "maximise development USD per year per 1k DV01. Validation was already in the study and "
        "is reported; it was not used to pick. Holm is a one-sided step-down over the whole "
        "counted family. The deflated Sharpe uses the cross-sectional variance of that family's "
        "per-trade Sharpes (Bailey and Lopez de Prado, 2014). The 08:30 holdout was not opened. "
        "Published holdout figures below are quoted from the studies, not recomputed.",
        "",
        "The desk cost is the realised all-in cost. Its coefficients are not in this report. "
        "For a fill that has to happen within seconds of an 08:30 release, an auction print or "
        "an FOMC statement, that cost is treated as a floor and the public one-tick-plus-2.50 "
        "cost is the stress.",
        "",
    ]
    parts = ["".join(line + "\n" for line in answer)]
    parts.append(
        _section(
            "GK-112, the 08:30 release",
            [
                "Two trades. Fade sells the first minute. Ride buys it. Both have to be in the market "  # noqa: E501
                "within seconds of 08:30, so the desk's passive cost is a floor, not a forecast. "
                f"The z-weighted ZN fade on development is "
                f"{_fmt(g['primary_fade']['check_development_zweighted_gross_pbps'])} "
                f"price bps (n {_fmt(float(g['primary_fade']['check_development_n']), 0)}). "
                "The published study was about -3.22.",
                "Fade at 1k DV01. " + _window_line("1k", g["primary_fade"]["1k"]),
                "Fade at 10k DV01. " + _window_line("10k", g["primary_fade"]["10k"]),
                "The watch-unit ride (ZN, three minutes, sign of the first minute) is one of the 30 "  # noqa: E501
                "declared rides. " + _line(g["primary_ride"]),
                "The same ride at one tick plus 2.50, which is the stress for an 08:31 fill. "
                "Gross and net are the same series here because the stress replaces the desk cost: "
                + _window_line("stress", g["ride_stress_one_tick_plus_2_50"]),
                "Passive 30-second touch on development filled "
                f"{_fmt(100 * _num(g['passive_fill_rate_development'], '', 'fill_rate'))}% of the time. "  # noqa: E501
                "That is a touch test, not a queue. A high fill rate does not show that the "
                "passive order would have been filled at the desk's cost.",
                f"Family: {g['n_preregistered']} pre-registered fade cells plus {g['n_new']} declared rides "  # noqa: E501
                f"({g['n_variants']} counted). Best on development: {_line(g['best'])}. "
                f"Holm p {_fmt(g['multiple_testing']['holm_p_best'], 3)}, "
                f"deflated Sharpe {_fmt(g['multiple_testing']['deflated_sharpe_best'], 3)}.",
                _sizing_text(g["sizing"])
                + " The development winner is a four-root basket. The size is the ZN leg under the "
                "urgent depth cap, Holm does not clear, and the validation t is about 0.5. "
                "The USD figure is not a forecast.",
                "Declared rides: " + ", ".join(g["declared_new"]) + ".",
                "Top of the development ranking (validation was not used to sort):",
                "\n".join("- " + _line(r) for r in _top(g["variants"])),
                f"Verdict: fade {g['verdict_fade']}; ride {g['verdict_ride']}. {g['verdict_why']}",
            ],
        )
    )
    parts.append(
        _section(
            "AUC-1, auction price pressure",
            [
                "Short the two hours before the 13:00 close and own the three hours after. The pre-leg "  # noqa: E501
                "can be worked patiently. The post-leg starts five minutes after the close, so half the "  # noqa: E501
                "round trip is urgent. The hybrid prices the pre-leg at the desk cost and the post-leg "  # noqa: E501
                "at one tick plus 2.50.",
                f"Development gross is {_fmt(a['reproduction_check_development_gross_bp'], 3)} yield bp "  # noqa: E501
                f"(n {_fmt(float(a['reproduction_check_development_n']), 0)}). The published study was 0.441 "  # noqa: E501
                "on 1-second bars. This run uses 1-minute bars and the same clocks.",
                _window_line("Primary 1k, four orders", a["primary"]["1k"]),
                _window_line(
                    "Primary 10k, clipped to each root's fitted range", a["primary"]["10k"]
                ),
                "Hybrid: " + _window_line("pre desk, post tick", a["hybrid_pre_desk_post_tick"]),
                f"Family: {a['n_preregistered']} pre-registered cells plus {a['n_new']} declared variants "  # noqa: E501
                f"({a['n_variants']} counted). Best on development: {_line(a['best'])}. "
                f"Holm p {_fmt(a['multiple_testing']['holm_p_best'], 3)}, "
                f"deflated Sharpe {_fmt(a['multiple_testing']['deflated_sharpe_best'], 3)}.",
                _sizing_text(a["sizing"])
                + " The development winner is a multi-tenor book. The size is the ZN leg "
                "under the urgent depth cap. Holm does not clear, and the USD figure is in sample.",
                "Declared variants: " + ", ".join(a["declared_new"]) + ".",
                "Top of the development ranking:",
                "\n".join("- " + _line(r) for r in _top(a["variants"])),
                "The published AUC-1b holdout (FINAL.md, not recomputed) was gross +0.028 yield bp, t 0.12, "  # noqa: E501
                "net -0.281, t -1.25. The gross effect was gone. That is why a positive seen-sample cell "  # noqa: E501
                "is not a new book.",
                f"Verdict: {a['verdict']}. {a['verdict_why']}",
            ],
        )
    )
    parts.append(
        _section(
            "EOM-1, the month-end duration bid",
            [
                "Long from 15:00 three sessions before month-end to 15:00 on month-end. The entry is "  # noqa: E501
                "patient, so the desk cost is the right cost. The 70-cell family is 6 roots and the "  # noqa: E501
                "ZF/ZN/ZB/UB basket, five holds and two clocks. The four H-E conditioners are contrasts, "  # noqa: E501
                "not extra trades. Thirty filters, curves and clocks were declared on top.",
                f"Development gross is {_fmt(e['reproduction_check_development_gross_pbps'])} price bps "  # noqa: E501
                f"(n {_fmt(float(e['reproduction_check_development_n']), 0)}). The published study was 18.79 "  # noqa: E501
                "on 103 months.",
                _window_line("Primary ZN 1k", e["primary"]["1k"]),
                "On ZN, 1 yield bp is 6.3 price bps. The 1k book is "
                f"{_fmt(_num(e['primary']['1k'], 'development', 'mean_net_bp') * 6.3)} price bps "
                f"in development and {_fmt(_num(e['primary']['1k'], 'validation', 'mean_net_bp') * 6.3)} "  # noqa: E501
                "in validation. That is the published desk view.",
                _window_line("Primary ZN 10k", e["primary"]["10k"]),
                f"Family: {e['n_preregistered']} pre-registered plus {e['n_new']} declared "
                f"({e['n_variants']} counted). Best on development: {_line(e['best'])}. "
                f"Holm p {_fmt(e['multiple_testing']['holm_p_best'], 3)}, "
                f"deflated Sharpe {_fmt(e['multiple_testing']['deflated_sharpe_best'], 3)}. "
                "A searched cell, including a front-end contract that ranks first on development, stays maybe.",  # noqa: E501
                _sizing_text(e["sizing"])
                + " This size belongs to the development-best cell, not to the ZN three-day primary. "  # noqa: E501
                "ZF five-day is inside the original 70. It validates and its Holm p is small, and it "  # noqa: E501
                "is still a searched cell: a maybe inside the same month-end book, not a second study.",  # noqa: E501
                "Declared variants: " + ", ".join(e["declared_new"]) + ".",
                "Top of the development ranking:",
                "\n".join("- " + _line(r) for r in _top(e["variants"])),
                "Published holdout, not recomputed: +5.94 price bps, t 0.88 at the research cost; the desk "  # noqa: E501
                "view of that same holdout was +7.27, t 1.08. Paper trading is how that gets confirmed.",  # noqa: E501
                f"Verdict: {e['verdict']}. {e['verdict_why']}",
            ],
        )
    )
    parts.append(
        _section(
            "FOMC-1, the meeting drift",
            [
                "H1 is long from 15:00 two sessions before the statement to 15:00 the session after. "  # noqa: E501
                "Both clocks are 15:00, so the fill is patient even though the position is open through "  # noqa: E501
                "the statement. H2 trades the press conference and has to be in at the statement move: urgent.",  # noqa: E501
                f"Development gross is {_fmt(f['reproduction_check_development_gross_pbps'])} price bps "  # noqa: E501
                f"(n {_fmt(float(f['reproduction_check_development_n']), 0)}). The published study was 11.33 "  # noqa: E501
                "on 69 meetings.",
                _window_line("H1 primary 1k", f["primary_h1"]["1k"]),
                "On ZN that is "
                f"{_fmt(_num(f['primary_h1']['1k'], 'development', 'mean_net_bp') * 6.3)} price bps "  # noqa: E501
                f"in development (t {_fmt(_num(f['primary_h1']['1k'], 'development', 'nw_t'))}) and "  # noqa: E501
                f"{_fmt(_num(f['primary_h1']['1k'], 'validation', 'mean_net_bp') * 6.3)} "
                f"in validation (t {_fmt(_num(f['primary_h1']['1k'], 'validation', 'nw_t'))}). "
                "The t-statistics clear the bar of 1 by a small margin.",
                _window_line("H1 primary 10k", f["primary_h1"]["10k"]),
                "H2 primary (ZN, regime, exit 60 minutes, lookback 8), desk cost: "
                + _window_line("H2", f["primary_h2"]),
                "Same H2 at one tick plus 2.50: "
                + _window_line("H2 stress", f["h2_research_cost"]),
                f"Family: {f['n_preregistered']} pre-registered (35 H1 + 47 H2) plus {f['n_new']} declared "  # noqa: E501
                f"({f['n_variants']} counted). Best on development: {_line(f['best'])}. "
                f"Holm p {_fmt(f['multiple_testing']['holm_p_best'], 3)}, "
                f"deflated Sharpe {_fmt(f['multiple_testing']['deflated_sharpe_best'], 3)}.",
                _sizing_text(f["sizing"])
                + " This size is the development winner, a payroll filter with 10 validation meetings, "  # noqa: E501
                "not the H1 primary. Holm does not clear. Do not size the filter.",
                "Declared variants: " + ", ".join(f["declared_new"]) + ".",
                "Top of the development ranking:",
                "\n".join("- " + _line(r) for r in _top(f["variants"])),
                "Published H1 holdout, not recomputed: +21.2 price bps, t 1.22. One meeting moves it. "  # noqa: E501
                "H2 was already rejected on the seen validation.",
                f"Verdict: H1 {f['verdict']}; H2 {f['verdict_h2']}. {f['verdict_why']}",
            ],
        )
    )
    ranked = "\n".join(f"{i}. {item}" for i, item in enumerate(out["paper_trade"], start=1))
    dead = "\n".join(f"- {item}" for item in out["dead"])
    parts.append(
        _section(
            "What is worth paper trading, and what is dead",
            [
                "Paper trading means a small live book whose rules are already frozen. It does not mean "  # noqa: E501
                "trading the development winner of a search.",
                ranked or "Nothing clears the bar for a paper book.",
                "Dead at the desk cost, or dead once the urgent fill is priced honestly:",
                dead,
                "Depth used for the size cap is 25% of the median top-of-book size on 08:30 mornings in "  # noqa: E501
                "the quote file. The patient cap uses 08:25-08:30 as a normal-hours proxy, which is "  # noqa: E501
                "conservative for a 15:00 entry because the book is already thinner into a payroll print. "  # noqa: E501
                "The urgent cap uses 08:30-08:35. Contract counts and the resulting DV01 caps are in "  # noqa: E501
                "results.json. Prices are not.",
            ],
        )
    )
    return "\n".join(parts)


def _answer(g: dict[str, Any], a: dict[str, Any], e: dict[str, Any], f: dict[str, Any]) -> str:
    """The first paragraph: the desk's question, in one place."""
    bits = [
        f"EOM-1 primary: {e['verdict']}.",
        f"FOMC-1 H1 primary: {f['verdict']}.",
        f"AUC-1: {a['verdict']}.",
        f"GK-112 fade: {g['verdict_fade']}; ride: {g['verdict_ride']}.",
    ]
    return (
        "With the desk's own execution cost, the patient trades are the ones that can pay. "
        + " ".join(bits)
        + " A yes below is the pre-registered primary only. A maybe is a search, or a trade whose "
        "fill is too urgent for the desk cost to be taken at face value. Numbers are on development "  # noqa: E501
        "and the already-seen validation. No holdout was recomputed."
    )


def _judge(results: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Attach verdicts. The rules are the ones fixed at the top of this file."""
    g = results["GK-112"]
    fade = g["primary_fade"]["1k"]
    g["verdict_fade"] = _primary_verdict(
        _num(fade, "development", "mean_net_bp"),
        _num(fade, "validation", "mean_net_bp"),
        _num(fade, "development", "nw_t"),
        _num(fade, "validation", "nw_t"),
        BARS["GK-112"],
        patient=False,
        stress_val=_num(fade, "validation", "mean_net_bp"),
    )
    ride_stress = _num(g["ride_stress_one_tick_plus_2_50"], "validation", "mean_net_bp")
    g["verdict_ride"] = _searched_verdict(
        _num(g["primary_ride"], "development", "mean_net_bp"),
        _num(g["primary_ride"], "validation", "mean_net_bp"),
        ride_stress,
    )
    g["verdict_why"] = (
        "Fade is the pre-registered trade and it does not make money. "
        "Ride was scanned with 245 other cells. It is maybe only when both windows are positive "
        "at the desk cost and the one-tick stress is still positive; otherwise the passive cost "
        "is not a cost the 08:31 print will let us have."
    )
    a = results["AUC-1"]
    hybrid_val = _num(a["hybrid_pre_desk_post_tick"], "validation", "mean_net_bp")
    a["verdict"] = _primary_verdict(
        _num(a["primary"]["1k"], "development", "mean_net_bp"),
        _num(a["primary"]["1k"], "validation", "mean_net_bp"),
        _num(a["primary"]["1k"], "development", "nw_t"),
        _num(a["primary"]["1k"], "validation", "nw_t"),
        BARS["AUC-1"],
        patient=False,
        stress_val=hybrid_val,
    )
    a["verdict_why"] = (
        "The post-leg has to be on within minutes of the auction print, so the verdict uses the "
        "hybrid, not the all-desk-cost number. The published AUC-1b holdout already showed the "
        "gross effect gone. This is not a paper book."
    )
    e = results["EOM-1"]
    e["verdict"] = _primary_verdict(
        _num(e["primary"]["1k"], "development", "mean_net_bp"),
        _num(e["primary"]["1k"], "validation", "mean_net_bp"),
        _num(e["primary"]["1k"], "development", "nw_t"),
        _num(e["primary"]["1k"], "validation", "nw_t"),
        BARS["EOM-1"],
        patient=True,
        stress_val=None,
    )
    e["verdict_why"] = (
        "15:00 is a patient entry. The verdict is the pre-registered ZN three-day trade, "
        "not the development-best cell in the 100."
    )
    f = results["FOMC-1"]
    f["verdict"] = _primary_verdict(
        _num(f["primary_h1"]["1k"], "development", "mean_net_bp"),
        _num(f["primary_h1"]["1k"], "validation", "mean_net_bp"),
        _num(f["primary_h1"]["1k"], "development", "nw_t"),
        _num(f["primary_h1"]["1k"], "validation", "nw_t"),
        BARS["FOMC-1"],
        patient=True,
        stress_val=None,
    )
    f["verdict_h2"] = _primary_verdict(
        _num(f["primary_h2"], "development", "mean_net_bp"),
        _num(f["primary_h2"], "validation", "mean_net_bp"),
        _num(f["primary_h2"], "development", "nw_t"),
        _num(f["primary_h2"], "validation", "nw_t"),
        BARS["FOMC-1"],
        patient=False,
        stress_val=_num(f["h2_research_cost"], "validation", "mean_net_bp"),
    )
    f["verdict_why"] = (
        "H1 enters and exits at 15:00, so the desk cost is the cost. "
        "H2 has to trade off the statement and is judged at the one-tick stress."
    )
    paper: list[str] = []
    if e["verdict"] == "yes":
        paper.append(
            "EOM-1 primary: long ZN from 15:00 three sessions before month-end to 15:00 on "
            "month-end, 1k DV01 to start. Patient. Confirm with paper trading; the published "
            "holdout was positive and thin."
        )
    elif e["verdict"] == "maybe":
        paper.append(
            "EOM-1 primary is positive on both seen windows but does not clear its t bar. "
            "Paper it only as a watch, not as a sized book."
        )
    if f["verdict"] == "yes":
        paper.append(
            "FOMC-1 H1 primary: long ZN from 15:00 on T-2 to 15:00 on T+1. Patient. "
            "The published holdout was positive and concentrated in a few meetings, so the "
            "paper book should be small and the rule must stay frozen."
        )
    elif f["verdict"] == "maybe":
        paper.append(
            "FOMC-1 H1 is positive on both seen windows but short of its t bar. Watch, do not size."
        )
    if g["verdict_ride"] == "maybe":
        paper.append(
            "GK-112 ride is not a paper book yet. Both seen windows and the one-tick stress are "
            "positive, and the 08:30 holdout is still clean. Only Claude should run that holdout. "
            "Do not allocate capital before it."
        )
    dead = [
        "GK-112 fade. Development is negative. Validation of the sign fade is flat, "
        "and the z-weighted fade the study measured is the one that stays negative. "
        "The market keeps the first minute.",
        "FOMC-1 H2, statement versus press conference. Urgent, and the seen validation does not pay.",  # noqa: E501
        "AUC-1 as a stand-alone book. Even where the seen sample is positive at the desk cost, "
        "the post-leg is urgent and the published AUC-1b holdout gross was about zero.",
        "Development winners are not promoted, even when a Holm p is small. "
        "EOM's ZF five-day cell clears Holm and still is not the pre-registered primary. "
        "FOMC's payroll filter and the GK basket do not clear Holm.",
    ]
    if g["verdict_ride"] == "no":
        dead.append(
            "GK-112 ride, once the fill is priced at one tick. The desk cost flatters a trade "
            "that has to be done in the minute after 08:30."
        )
    return {
        "answer": _answer(g, a, e, f),
        "paper_trade": paper or ["Nothing to paper trade."],
        "dead": dead,
    }


def _check(name: str, got: float, target: float, tol: float) -> str:
    """Print a reproduction line. A miss is reported; it does not stop the file write."""
    flag = "OK" if math.isfinite(got) and abs(got - target) <= tol else "MISS"
    print(f"CHECK {name} {got:.4f} vs {target} {flag}", flush=True)
    return flag


def main() -> None:
    """Recompute every signal and write the two deliverables."""
    _drop_scratch()
    print("cost and depth", flush=True)
    costs = cost_table()
    depth = gk_desk.quote_depth()
    print("GK-112", flush=True)
    gk = gk_desk.run(costs, depth)
    print("AUC-1", flush=True)
    auc = auc_desk.run(costs, depth)
    print("EOM-1", flush=True)
    eom = eom_desk.run(costs, depth)
    print("FOMC-1", flush=True)
    fomc = fomc_desk.run(costs, depth)
    checks = {
        "GK-112_zweighted_gross_pbps": _check(
            "GK",
            gk["primary_fade"]["check_development_zweighted_gross_pbps"],
            -3.22,
            0.2,
        ),
        "AUC-1_gross_bp": _check(
            "AUC",
            auc["reproduction_check_development_gross_bp"],
            0.441,
            0.05,
        ),
        "EOM-1_gross_pbps": _check(
            "EOM",
            eom["reproduction_check_development_gross_pbps"],
            18.79,
            0.3,
        ),
        "FOMC-1_gross_pbps": _check(
            "FOMC",
            fomc["reproduction_check_development_gross_pbps"],
            11.33,
            0.3,
        ),
    }
    results = {"GK-112": gk, "AUC-1": auc, "EOM-1": eom, "FOMC-1": fomc}
    judged = _judge(results)
    payload = {
        "cost_model": "desk realized all-in; parameters not reported",
        "selection_rule": (
            "max development USD per year per 1k DV01 among variants with n>=20; "
            "validation not used; Holm one-sided over the counted family; "
            "deflated Sharpe with the family's Sharpe variance"
        ),
        "units": "yield bp per 1k DV01 unless the key says _pbps or _usd",
        "reproduction_checks": checks,
        "depth_share": 0.25,
        "depth_proxy": (
            "25% of median displayed size. Patient: 08:25-08:30. Urgent: 08:30-08:35. "
            "A normal-hours proxy for 15:00 entries, and a release proxy for urgent entries."
        ),
        "depth": depth,
        "signals": results,
        "answer": judged["answer"],
        "paper_trade": judged["paper_trade"],
        "dead": judged["dead"],
    }
    text = json.dumps(clean(payload), indent=2)
    (HERE / "results.json").write_text(text + "\n")
    (HERE / "REPORT.md").write_text(_build_report(payload))
    print(judged["answer"], flush=True)
    for item in judged["paper_trade"]:
        print("PAPER", item, flush=True)
    print("wrote", HERE / "results.json", flush=True)


if __name__ == "__main__":
    main()
