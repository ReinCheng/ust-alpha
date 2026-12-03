"""Reconcile published XA-1 and SEAS-2 trials and write the peer-review results."""

import csv
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import norm
from seas2_h2 import (
    SIGNALS,
    WINDOWS,
    FloatArray,
    fixed_desk_bp,
    require_extract,
    window_masks,
)
from seas2_h2 import (
    compute as compute_seas2,
)
from xa1_timing import compute as compute_xa1

from ustalpha.config import REPO_ROOT
from ustalpha.eval.desk_cost import nw_t
from ustalpha.studies import seas2, xa1

type Json = dict[str, Any]
type Sources = dict[str, Json]

HERE = Path(__file__).resolve().parent
STUDIES = ("XA-1", "SEAS-2")
CSV_FIELDS = ("study", "round", "rule_id", "window", "n", "development_t")
REDACTED = {"private_round1", "withheld"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Trial:
    """One dated-window score, or a count-only entry documented in the source."""

    study: str
    round: int
    rule_id: str
    window: str
    n: int | None
    t: float | None
    daily_sharpe: float | None
    p: float | None
    strategy: bool
    status: str


def _metric(record: Json, *keys: str) -> float | None:
    for key in keys:
        value = record.get(key)
        if isinstance(value, (int, float, str)) and value not in ("", "NA", "None"):
            parsed = float(value)
            if math.isfinite(parsed):
                return parsed
    return None


def _count(record: Json) -> int | None:
    n = _metric(
        record,
        "n_days",
        "days",
        "eligible_days",
        "n_session_observations",
        "n_obs",
        "n",
        "dev_n",
        "val_n",
        "n_eligible_dev",
    )
    if n is None:
        left = _metric(record, "n_in", "n_true")
        right = _metric(record, "n_out", "n_false")
        n = left + right if left is not None and right is not None else None
    return int(n) if n is not None else None


class Ledger:
    """Deduplicate aliases within worker, round and window while retaining worker replications."""

    def __init__(self, study: str) -> None:
        self.study = study
        self.rows: dict[tuple[int, str, str], Trial] = {}

    def add(
        self,
        key: str,
        stats: Json | None,
        *,
        round_: int = 1,
        window: str = "development",
        kind: str = "strategy",
        n: int | None = None,
        status: str = "saved",
    ) -> None:
        """Record a strategy score, a two-sided diagnostic, or an unavailable trial slot."""
        data = stats or {}
        net = data.get("desk", data)
        suppressed = status in {"withheld", "unavailable"} or bool(
            data.get("withheld") or net.get("withheld") or data.get("decision") in REDACTED
        )
        count = _count(data)
        if count is None:
            count = _count(net)
        t = (
            None
            if suppressed
            else _metric(
                net,
                "desk_nw_t",
                "nw_t",
                "t_welch",
                "welch_t",
                "t",
                "dev_t",
                "dev_nw_t",
                "val_nw_t",
                "development_nw_t",
                "gross_nw_t",
            )
        )
        use_sharpe = not suppressed and kind == "strategy"
        annual = (
            _metric(net, "annual_sharpe", "sharpe_annual", "desk_annual_sharpe", "sharpe")
            if use_sharpe
            else None
        )
        p = None if suppressed else _metric(net, "p_one_sided", "p_two_sided", "two_sided_p")
        if p is None and t is not None:
            p = (
                float(norm.sf(t))
                if kind in {"strategy", "diagnostic"}
                else float(2 * norm.sf(abs(t)))
            )
        trial = Trial(
            study=self.study,
            round=round_,
            rule_id=key,
            window=window,
            n=count if count is not None else n,
            t=t,
            p=p,
            strategy=kind == "strategy",
            daily_sharpe=annual / math.sqrt(252) if annual is not None else None,
            status=(status if status != "saved" else "withheld") if suppressed else status,
        )
        index = (round_, key, window)
        old = self.rows.get(index)
        if (
            old is not None
            and old.t is not None
            and trial.t is not None
            and not math.isclose(old.t, trial.t, rel_tol=1e-6, abs_tol=1e-7)
        ):
            msg = f"Conflicting scores for {self.study} {key}"
            raise ValueError(msg)
        if old is None or (old.t is None and trial.t is not None):
            self.rows[index] = trial

    def pair(
        self,
        key: str,
        item: Json,
        *,
        round_: int = 1,
        kind: str = "strategy",
        fallback_n: dict[str, int] | None = None,
    ) -> None:
        """Read a published development/validation pair, using the desk view when nested."""
        windows = item.get("stats", item.get("windows", item))
        if windows is None:
            self.add(key, {}, round_=round_, kind=kind, n=0)
            return
        windows = windows.get("desk", windows)
        status = "withheld" if item.get("withheld") or windows.get("withheld") else "saved"
        for window in WINDOWS:
            if window in windows or (window == "development" and status == "withheld"):
                metric = windows.get(window) or {}
                self.add(
                    key,
                    metric,
                    round_=round_,
                    window=window,
                    kind=kind,
                    status=status,
                    n=(fallback_n or {}).get(window),
                )

    def missing(self, prefix: str, count: int, *, status: str = "unavailable") -> None:
        """Reserve one anonymous slot for each source-reported evaluation with missing metrics."""
        if count < 0:
            msg = f"More trial records than reported for {prefix}"
            raise ValueError(msg)
        for i in range(count):
            self.add(f"{prefix}/{i + 1:04d}", None, status=status)


def _files(study: str) -> Sources:
    root = SIGNALS / study
    paths = sorted(root.rglob("*.json"))
    sources = {
        p.relative_to(root).as_posix(): json.loads(p.read_text(encoding="utf-8")) for p in paths
    }
    expected = {f"{w}/results.json" for w in ("claude", "codex", "gemini", "grok")}
    if set(sources) != expected | {"claude/round2.json"}:
        msg = f"Review the {study} result-file inventory before normalizing trials"
        raise ValueError(msg)
    return sources


def _csv(ledger: Ledger) -> None:
    root = SIGNALS / ledger.study
    paths = sorted(root.rglob("*.csv"))
    if paths != [root / "codex" / "trials.csv"]:
        msg = f"Review the {ledger.study} CSV inventory before normalizing trials"
        raise ValueError(msg)
    with paths[0].open(encoding="utf-8", newline="") as handle:
        for ordinal, row in enumerate(csv.DictReader(handle), start=1):
            stage = row.get("version", row.get("group", ""))
            key = row.get("id", row.get("params", ""))
            if row.get("decision") in REDACTED:
                key = f"withheld/csv-row-{ordinal}"
            window = row.get("window", "development")
            round_ = 2 if stage.startswith("round2") else 1
            if stage in {"conditioner", "paired_contrast"}:
                kind = "contrast"
            elif "diagnostic" in stage or stage in {
                "placebo",
                "h1_sensitivity",
                "registered_control",
            }:
                kind = "diagnostic"
            else:
                kind = "strategy"
            ledger.add(f"codex/{key}", row, window=window, round_=round_, kind=kind)


def _xa_cell(row: Json) -> str:
    return f"{row['leader']}/{row['target']}/L{row['L']}/h{row['h']}/z{row['z']:g}"


def _claude(ledger: Ledger, source: Json, followup: Json) -> None:
    if ledger.study == "XA-1":
        h1 = source["h1"]
        for part in ("desk", "contrast_beta_zero", "placebo"):
            ledger.pair(
                f"claude/h1/{part}", h1[part], kind="strategy" if part == "desk" else "diagnostic"
            )
        for cell in source["family"]["cells"]:
            ledger.pair(f"claude/family/{_xa_cell(cell)}", cell)
    else:
        for cell in source["family"]:
            spec = (
                f"{cell['width']}m/t{cell['tmin']:g}"
                if cell["kind"] == "hour_book"
                else cell["exit"]
            )
            ledger.pair(f"claude/family/{cell['kind']}/{cell['root']}/{spec}", cell)
        h1 = source["h1"]
        for b in h1["buckets"]:
            ledger.add(f"claude/hour-screen/{b['start']}", b, kind="gross")
        for clock, metric in h1["per_selected_validation"].items():
            ledger.add(f"claude/hour-screen/{clock}", metric, kind="gross", window="validation")
    for name, contrast in source["conditioners"].items():
        ledger.add(f"claude/contrast/{name}", contrast, kind="contrast")
    for key, pair in followup["variants"].items():
        ledger.pair(f"claude/{key}", pair, round_=2)
    ledger.pair(
        "claude/pick/delay", followup["pick"]["entry_one_minute_later"], round_=2, kind="diagnostic"
    )


def _codex_xa(ledger: Ledger, source: Json) -> None:
    h1 = source["h1"]
    for item in (
        h1,
        source["placebo"],
        source["beta_zero_contrast"],
        *h1["sensitivities"].values(),
    ):
        ledger.pair(f"codex/{item['rule']['id']}", item)
    for item in source["family"]["cells"]:
        ledger.pair(f"codex/{item['id']}", item)
    for item in source["conditioners"]:
        for window in WINDOWS:
            ledger.add(
                f"codex/{item['id']}",
                item[window]["contrasts"]["desk"],
                window=window,
                kind="contrast",
            )
    xp = source["exploratory"]
    winner = xp["winner"]["id"]
    ledger.pair(f"codex/{winner}", xp)
    for name, field, key in (
        ("placebo", "h1_minus_placebo", "h1_minus_earlier_day_placebo"),
        ("beta_zero_contrast", "h1_minus_beta_zero", "h1_minus_beta_zero"),
        ("exploratory", "winner_minus_matched_beta_zero", "exploratory_winner_minus_beta_zero"),
    ):
        ledger.pair(f"codex/{key}", source[name][field], kind="contrast")
    for item in (
        xp["best_by_development_usd_per_day"],
        xp["best_by_development_stress_sharpe"],
        *xp["one_parameter_neighbors_evaluated_in_development"],
    ):
        ledger.pair(f"codex/{item['rule']['id']}", item)
    diagnostics = {
        "exact_exit": winner.rsplit("|", 1)[0] + "|exact_exit",
        "one_minute_delay": winner.rsplit("|", 1)[0] + "|delay_1min",
        "matched_beta_zero": winner.replace("|gap|", "|beta_zero|"),
    }
    for name, item in xp["diagnostics"].items():
        ledger.pair(f"codex/{diagnostics[name]}", item)
    ledger.pair(
        "codex/h1/without-degraded-dates",
        source["data_quality"]["without_vendor_degraded_days"],
        kind="diagnostic",
    )
    r2 = source["round2_followup"]
    pick = r2["spec"]["id"]
    ledger.pair(f"codex/{pick}", r2, round_=2)
    for name, item in r2["diagnostics"].items():
        variant = {"one_minute_delay": "delay_1min", "exact_minute_exit": "exact_exit"}[name]
        ledger.pair(f"codex/{pick.rsplit('|', 1)[0]}|{variant}", item, round_=2)


def _codex_seas(ledger: Ledger, source: Json) -> None:
    for item in source["family"]:
        ledger.pair(f"codex/{item['specification']['id']}", item)
    finalists = [source["H1"], source["H2"], *source["exploratory_finalists"].values()]
    for item in finalists:
        key = f"codex/{item['specification']['id']}"
        for window in WINDOWS:
            ledger.add(key, item[window]["summary"], window=window)
            for suffix, result in item[window]["sensitivity"].items():
                ledger.add(f"{key}/{suffix}", result, window=window, kind="diagnostic")
    for window in WINDOWS:
        for h in source["raw_zn_hour_profiles"][window]:
            ledger.add(f"codex/hour-screen/{h['entry_et']}", h, window=window, kind="gross")
        for h in source["selected_h1_hours"][window]:
            ledger.add(f"codex/selected-hour/{h['entry_et']}", h, window=window, kind="diagnostic")
        for name, spec in source["conditioners"][window].items():
            n = sum(spec[k]["eligible_days"] for k in ("flagged", "other"))
            ledger.add(
                f"codex/contrast/{name}", spec["desk_contrast"], window=window, kind="contrast", n=n
            )
        for group, item in source["placebo"][window].items():
            for key, comparator in item["comparators"].items():
                ledger.add(f"codex/{key}", comparator, window=window, kind="diagnostic")
            perm = item["permutation"]
            ledger.add(
                f"codex/{group}/permutation",
                {"p_one_sided": perm.get("one_sided_gross_p")},
                window=window,
                kind="contrast",
                n=item["observed_on_complete_panel"]["eligible_days"],
            )
    r2 = source["round2_followup"]
    ledger.pair(f"codex/{r2['spec']['id']}", r2, round_=2)
    ledger.pair("codex/pick/delay", r2["one_minute_later_entry"], round_=2, kind="diagnostic")
    ledger.pair("codex/pick/exact-opens", r2["exact_minutes_only"], round_=2, kind="diagnostic")


def _grok_xa(ledger: Ledger, source: Json) -> None:
    for key in ("h1", "beta0", "placebo"):
        ledger.pair(f"grok/{key}", source[key], kind="strategy" if key == "h1" else "diagnostic")
    ledger.pair("grok/contrast/beta-zero", source["beta0_contrast"], kind="contrast")
    for item in source["family"]["cells"]:
        ledger.pair(f"grok/family/{_xa_cell(item)}", item)
    for item in source["conditioners"]:
        ledger.add(f"grok/contrast/{item['name']}", item, kind="contrast")
    xp = source["exploratory"]
    sizes = {w: source["data"][f"{w}_days"] for w in WINDOWS}
    for i, item in enumerate(xp["searched"], start=1):
        ledger.pair(f"grok/exploratory/{i:03d}", item, fallback_n=sizes)
    ledger.missing(
        "grok/exploratory/absent-from-results", xp["n_exploratory"] - len(xp["searched"])
    )
    r2 = source["round2_followup"]
    assert r2["development_grid"] == source["round2_development_locked"]["rows"]
    for item in r2["development_grid"]:
        ledger.add(f"grok/{item['id']}", item, round_=2)
    ledger.add(f"grok/{r2['pick_id']}", r2["validation"], round_=2, window="validation")
    ledger.pair("grok/pick/delay", r2["diagnostics"]["delay_1m"], round_=2, kind="diagnostic")


def _grok_seas(ledger: Ledger, source: Json) -> None:
    for cell in source["family"]:
        ledger.pair(f"grok/family/{cell['name']}", cell)
    for item in source["conditioners"]:
        ledger.add(f"grok/contrast/{item['name']}", item, kind="contrast", window=item["window"])
    for h in source["h1"]["hour_selection_development"]:
        ledger.add(f"grok/hour-screen/{h['clock']}", h, kind="gross")
    for h in source["h1"]["per_hour"]:
        ledger.pair(f"grok/selected-hour/{h['clock']}", h, kind="diagnostic")
    for label in ("exact_minute", "placebo_null_hour", "placebo_rotate_12"):
        ledger.pair(f"grok/h1/{label}", source["h1"][label], kind="diagnostic")
    for i, item in enumerate(source["exploratory"]["variants"], start=1):
        key = f"withheld-{i:03d}" if item.get("withheld") else item["name"]
        ledger.pair(f"grok/exploratory/{key}", item)


def _gemini_variant(spec: Json) -> str:
    digest = sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:12]
    return f"gemini/exploratory/{spec['leader']}-{spec['target']}/{digest}"


def _gemini_xa_exploration(ledger: Ledger, searched: Json) -> None:
    prefix = "gemini/exploratory"
    traced: set[str] = set()
    for i, item in enumerate(searched["top10_development_only"], start=1):
        if item.get("withheld"):
            key = f"{prefix}/withheld-top-{i:02d}"
        else:
            key = _gemini_variant(item["spec"])
        traced.add(key)
        ledger.pair(key, item)
    for field in ("best_overall", "best_continuous_intraday", "best_continuous_leader_only"):
        item = searched[field]
        if item.get("withheld"):
            continue  # This may duplicate a withheld ranked entry.
        key = _gemini_variant(item["specification"])
        traced.add(key)
        results = item["results"]
        ledger.pair(key, results)
        for diagnostic in ("exact_minute_marks_desk", "own_return_fade_twin_desk"):
            if diagnostic in results:
                ledger.pair(f"{key}/{diagnostic}", results[diagnostic], kind="diagnostic")
    ledger.missing(
        f"{prefix}/script-summary-only", searched["n_exploratory_variants_in_script"] - len(traced)
    )
    ledger.missing(f"{prefix}/preliminary-probe", searched["prior_dev_probe_variants"])


def _gemini_xa(ledger: Ledger, source: Json) -> None:
    for key in ("h1", "beta_zero_contrast", "leader_only_diagnostic"):
        ledger.pair(f"gemini/{key}", source[key], kind="strategy" if key == "h1" else "diagnostic")
    h1 = source["h1"]
    ledger.pair("gemini/h1/close-marks", h1["exact_minute_marks_desk"], kind="diagnostic")
    for label, item in h1["sensitivities"].items():
        ledger.pair(f"gemini/h1/{label}", item, kind="diagnostic")
    for label in ("leader_shifted_seed7_desk", "full_gap_shifted_seed7_desk"):
        ledger.pair(f"gemini/placebo/{label}", source["placebo"][label], kind="diagnostic")
    for key, diagnostic in (
        ("beta_zero_contrast", "paired_h1_minus_beta0_net"),
        ("placebo", "paired_h1_minus_placebo_net"),
    ):
        ledger.pair(f"gemini/contrast/{diagnostic}", source[key][diagnostic], kind="contrast")
    for item in source["family"]["cells"]:
        ledger.pair(f"gemini/family/{_xa_cell(item)}", item)
    cond = source["conditioners"]
    for label, item in cond["development_contrasts"].items():
        ledger.add(f"gemini/contrast/{label}", item, kind="contrast")
    for label in ("tod_anova_omnibus", "high_leader_vol_dev_median_check"):
        ledger.add(f"gemini/contrast/{label}", cond[label], kind="contrast")
    ledger.add(
        "gemini/contrast/beta_positive",
        cond["validation_beta_positive_check"],
        kind="contrast",
        window="validation",
    )
    _gemini_xa_exploration(ledger, source["exploratory"])
    r2 = source["round2_followup"]
    for item in r2["all_variants_development"]:
        ledger.pair(f"gemini/{item['spec']['id']}", item, round_=2)
    ledger.pair(f"gemini/{r2['spec']['id']}", r2, round_=2)
    for label, variant in r2["one_minute_later_entry"].items():
        ledger.pair(f"gemini/pick/{label}", variant, round_=2, kind="diagnostic")
    for label in ("exact_minute_marks_desk", "beta_zero_contrast", "leader_only_diagnostic"):
        ledger.pair(f"gemini/pick/{label}", r2[label], round_=2, kind="diagnostic")
    ledger.pair(
        "gemini/pick/contrast-beta-zero",
        r2["beta_zero_contrast"]["paired_pick_minus_beta0_net"],
        round_=2,
        kind="contrast",
    )


def _gemini_seas(ledger: Ledger, source: Json) -> None:
    for item in source["family"]["books"]:
        ledger.pair(f"gemini/family/{item['book']}", item)
    for rows, window in (
        (source["h1"]["all_23_hours_dev"], "development"),
        (source["cross_window_diagnostics"]["zn_all_23_hours_val"], "validation"),
    ):
        for item in rows:
            ledger.add(f"gemini/hour-screen/{item['bucket']}", item, window=window, kind="gross")
    for item in source["h1"]["selected_hours"]:
        ledger.pair(f"gemini/selected-hour/{item['bucket']}", item, kind="diagnostic")
    for key in (
        "h1_excluding_early_close_and_degraded",
        "h1_excluding_seas1_hours_11_and_14",
        "h1_exact_minute_bars_only",
    ):
        ledger.pair(f"gemini/{key}", source["data_hygiene"][key], kind="diagnostic")
    ledger.pair(
        "gemini/h2/previous-1500-open",
        source["h2"]["prev_1500_open_sensitivity"],
        kind="diagnostic",
    )
    ledger.pair("gemini/placebo/shifted", source["placebo"]["shifted_plus_6h"], kind="diagnostic")
    for window in WINDOWS:
        for key, contrast in source["conditioners"][window].items():
            ledger.add(f"gemini/contrast/{key}", contrast, window=window, kind="contrast")
    for i, item in enumerate(source["exploratory"]["all_variants"], start=1):
        key = f"withheld-{i:03d}" if item.get("withheld") else item["name"]
        ledger.pair(f"gemini/exploratory/{key}", item)
    r2 = source["round2_followup"]
    for item in r2["all_variants"]:
        ledger.pair(f"gemini/{item['variant_id']}", item, round_=2)
    for label, item in r2["one_minute_later_entry"].items():
        ledger.pair(f"gemini/pick/{label}", item, round_=2, kind="diagnostic")
    ledger.pair(
        "gemini/pick/exact-opens", r2["exact_bar_only_sensitivity"], round_=2, kind="diagnostic"
    )


def collect(study: str) -> Ledger:
    """Read thesis-sized grids, controls, timing probes and scored R2 rules from each source."""
    source = _files(study)
    ledger = Ledger(study)
    _csv(ledger)
    _claude(ledger, source["claude/results.json"], source["claude/round2.json"])
    normalizers = (
        (_codex_xa, _gemini_xa, _grok_xa)
        if study == "XA-1"
        else (_codex_seas, _gemini_seas, _grok_seas)
    )
    for worker, normalize in zip(("codex", "gemini", "grok"), normalizers, strict=True):
        normalize(ledger, source[f"{worker}/results.json"])
    return ledger


def _replay_xa_winner(best: Trial) -> FloatArray:
    """Replay the saved ZF morning lead-fade rule for its daily return moments."""
    base = SIGNALS / "XA-1" / "gemini"
    source = json.loads((base / "results.json").read_text(encoding="utf-8"))
    spec = source["exploratory"]["best_overall"]["specification"]
    assert _gemini_variant(spec) == best.rule_id
    assert (spec["exit_ny"], spec["mode"], spec["filter"], spec["sizing"]) == (
        "15:00",
        "lead_fade",
        "all",
        "unit",
    )
    require_extract(xa1.study_dir(), "XA-1")
    original = run_path(str(base / "study.py"))
    days = original["trading_days"]()
    dev = window_masks(days)["development"]
    target, leader = spec["target"], spec["leader"]
    rolls = pd.read_parquet(xa1.study_dir() / "rolls.parquet")
    instruments = pd.read_parquet(xa1.study_dir() / "instruments.parquet")
    rates = original["RateGrid"](target, days, rolls, instruments)
    x = original["LeaderGrid"](leader, days).ffclose[dev]
    y = rates.ffclose[dev]
    hour, minute = map(int, spec["entry_ny"].split(":"))
    k = (hour - 7) * 60 + minute
    rx = 1e4 * (x[:, k - 1] / x[:, 0] - 1)
    ry = 1e4 * (y[:, k - 1] / y[:, 0] - 1) / rates.duration
    beta = original["session_beta_causal"](rx, ry, window=spec["beta_window_days"], min_days=20)
    pos = -np.sign(beta * rx)
    end = rates.open[dev, 480]
    exit_ = np.where(np.isfinite(end), end, y[:, 479])
    forward = 1e4 * (exit_ / rates.open[dev, k] - 1) / rates.duration
    cost = fixed_desk_bp(target)
    if cost is None:
        msg = "The approved desk table is required for the XA-1 winner's return moments"
        raise FileNotFoundError(msg)
    return np.where(np.isfinite(pos * forward) & (pos != 0), pos * forward - cost, 0.0)


def _replay_seas_winner(best: Trial) -> FloatArray:
    """Replay the saved coarse-bucket rule for its daily return moments."""
    match = re.fullmatch(r"gemini/exploratory/E2_bkt_([A-Z]+)_(\d+)m_off(\d+)", best.rule_id)
    assert match is not None
    root, width_min, offset_min = match.groups()
    base = SIGNALS / "SEAS-2" / "gemini"
    require_extract(seas2.study_dir(), "SEAS-2")
    original = run_path(str(base / "study.py"))
    days, _ = original["full_sessions"]()
    rolls = pd.read_parquet(seas2.study_dir() / "rolls.parquet").assign(
        session_date=lambda frame: pd.to_datetime(frame["session_date"]).dt.date
    )
    grid = original["build_grid"](root, days, rolls)
    dev = window_masks(grid.days)["development"]
    cost = fixed_desk_bp(root)
    if cost is None:
        msg = "The approved desk table is required for the SEAS-2 winner's return moments"
        raise FileNotFoundError(msg)
    width = int(width_min)
    pnls: list[FloatArray] = []
    for clock in range(int(offset_min), original["N_MIN"] - width + 1, width):
        returns, _ = original["bucket_return_bp"](grid, clock, clock + width)
        returns = returns[dev]
        if abs(nw_t(returns)) >= 2:
            side = np.sign(np.nanmean(returns))
            pnls.append(np.where(np.isfinite(returns), side * returns - cost, 0.0))
    return np.sum(pnls, axis=0)


def _adjust(
    label: str,
    rows: list[Trial],
    moments: dict[str, Json],
    qar: Json,
) -> Json:
    development = [r for r in rows if r.window == "development"]
    strategies = [r for r in development if r.strategy]
    best = max((r for r in strategies if r.t is not None), key=lambda r: r.t or 0.0)
    hypotheses = [r.p if r.p is not None else 1.0 for r in development]
    holm = qar["adjust_pvalues"](hypotheses)[development.index(best)]
    sharpes = [r.daily_sharpe for r in strategies if r.daily_sharpe is not None]
    sr_sd = float(np.std(sharpes, ddof=1))
    s = moments[best.study]
    sr0 = qar["expected_max_sr"](len(strategies), sr_sd)
    dsr = qar["psr"](s["sr"], s["n"], s["skew"], s["kurt"], sr0)
    round_counts = Counter((str(r.round), r.window) for r in rows)
    return {
        "family": label,
        "windows_by_round": {
            round_: {w: round_counts[round_, w] for w in WINDOWS} for round_ in ("1", "2")
        },
        "development_hypotheses": len(development),
        "development_hypotheses_with_p": sum(r.p is not None for r in development),
        "strategy_trials_for_dsr": len(strategies),
        "strategy_trials_with_sharpe": len(sharpes),
        "development_slots_by_status": dict(Counter(r.status for r in development)),
        "best_study": best.study,
        "best_rule_id": best.rule_id,
        "round": best.round,
        "n": best.n,
        "development_nw_t": best.t,
        "raw_one_sided_p": best.p,
        "holm_p": holm,
        "winner_daily_sharpe": s["sr"],
        "winner_daily_skewness": s["skew"],
        "winner_daily_pearson_kurtosis": s["kurt"],
        "observed_cross_trial_daily_sharpe_sd": sr_sd,
        "expected_max_daily_sharpe": sr0,
        "deflated_sharpe_probability": dsr,
    }


def _write_csv(ledger: Ledger) -> None:
    path = HERE / f"trial_ledger_{ledger.study.lower().replace('-', '')}.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_FIELDS)
        for row in sorted(ledger.rows.values(), key=lambda r: (r.round, r.rule_id, r.window)):
            writer.writerow(
                (
                    row.study,
                    row.round,
                    row.rule_id,
                    row.window,
                    row.n,
                    row.t if row.window == "development" else None,
                )
            )


def main() -> None:
    """Recalculate each requested result and regenerate the JSON and both trial ledgers."""
    ledgers = {study: collect(study) for study in STUDIES}
    qa = REPO_ROOT / ".claude" / "skills" / "quant-alpha-research" / "scripts" / "qar.py"
    qar = run_path(str(qa))
    moments = {}
    pools = {study: list(ledger.rows.values()) for study, ledger in ledgers.items()}
    for study, replay in (("XA-1", _replay_xa_winner), ("SEAS-2", _replay_seas_winner)):
        candidates = [
            r for r in pools[study] if r.window == "development" and r.strategy and r.t is not None
        ]
        winner = max(candidates, key=lambda r: r.t or 0.0)
        daily = replay(winner)
        moments[study] = qar["sharpe"](daily, 252)
        assert len(daily) == winner.n
        assert winner.t is not None
        assert winner.daily_sharpe is not None
        np.testing.assert_allclose(nw_t(daily), winner.t, atol=1e-10, rtol=0)
        np.testing.assert_allclose(moments[study]["sr"], winner.daily_sharpe, atol=1e-12, rtol=0)
    pools["pooled"] = pools["XA-1"] + pools["SEAS-2"]
    result = {
        "seas2": compute_seas2(),
        "xa1": compute_xa1(),
        "trial_adjustments": {
            label: _adjust(label, rows, moments, qar) for label, rows in pools.items()
        },
    }
    for ledger in ledgers.values():
        _write_csv(ledger)
    (HERE / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
