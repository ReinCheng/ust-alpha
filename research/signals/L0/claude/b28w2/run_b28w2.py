# ruff: noqa: E501
"""L0 batch 28 item W2 DEBTCEIL-1 (Claude agent): bill kinks around projected debt-limit X-dates.

Binding card: ``research/signals/L0/batch_2026-12-08_b28_noise.md`` (W2). Event study, information
only: no trading rule is judged and no verdict is written. Run from the worktree::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b28w2/run_b28w2.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file. Only yield
differences (bp) are written; no price or yield level is written or printed.

Rulings (fixed before the kink paths were computed; one look at raw 2023 bill quotes on three dates
was taken first to check the data layout, and is disclosed here)
--------------------------------------------------------------------------------------------------
R1 Episodes and dates (cited in REPORT.md). X is the last public projection before the resolution;
   R is the date the resolving law was signed. 2019: X = 2019-09-03 (Treasury letter of 2019-07-12,
   "early September"; first business day of September after Labor Day), R = 2019-08-02.
   2021-10: X = 2021-10-18 (letter of 2021-09-28), R = 2021-10-14. 2021-12: X = 2021-12-15 (letter
   of 2021-11-16), R = 2021-12-16. 2023: X = 2023-06-05 (letter of 2023-05-26), R = 2023-06-03.
   Alternative X (earlier projection, diagnostic only): 2019 2019-10-01 (BPC, 2019-07-08, "most
   likely early October"); 2021-12 2021-12-03 (letter of 2021-10-18); 2023 2023-06-01 (letter of
   2023-05-01). Samples by episode year: 2019 development, 2021 validation, 2023 recent. No data
   dated 2025 or later is read (asserted).
R2 Prices and yields. FedInvest ``buy_px`` (11:30 survey mid) of rows with ``type_raw`` 'MARKET BASED
   BILL' (cash management bills included). Settlement T+0 (data report). Money-market yield
   MMY = (100/P - 1) x 360/n with n = maturity - price date in calendar days. EOD prices are not used.
   Sessions = FedInvest price dates.
R3 Target bills: maturity in [X, X+14] calendar days. Gap: maturities in [X-30, X+60] are excluded
   from the reference curve.
R4 Reference curve on day d (primary). Left anchor: the mean (n, MMY) of the up-to-3 priced bills
   maturing latest before X-30; if none is priced (true from about X-37 on), the overnight SOFR
   published by 11:30 New York on d, placed at n = 1. Right anchor: mean (n, MMY) of the 3 priced
   bills maturing earliest after X+60. The fit at a target bill is the straight line between the two
   anchors at its n. Kink of a bill = MMY - fit (bp); the day's kink = equal-weight mean over the
   priced target bills (bills under 7 days carry no survey price and drop out).
   Diagnostics: A2 left anchor always SOFR; A3 one bill per side (SOFR if no left bill). The splice
   bias = mean(A2 - primary) over days on which the primary uses left bills.
R5 Window: from 60 sessions before the first session on or after X to 30 sessions after the first
   session on or after R; the path ends earlier when no target bill is priced.
R6 Placebo: the same construction with X and R moved one calendar year earlier (2018, 2020 and 2022;
   no debt-limit constraint in any of them).
R7 Per path: baseline = mean kink over sessions -60..-41 relative to X; peak (max kink), its date and
   session relative to X and R; build = first session at or above 25% and 50% of the peak (from the
   window start); at-resolution = kink on the first session on or after R (session 0).
   Closing: counted in sessions from session 0, over sessions at or after both session 0 and the
   peak: "half" = first session with kink <= 50% of the peak; "normal" = first session with kink <=
   the placebo path's 90th percentile kink. If never reached while target bills are priced, the
   value is the number of sessions observed after session 0 and a censored flag is set.

Diagnostics added after the first run (they change no registered number)
D1 The first run showed that the switch from left bills to SOFR as the left anchor (about 26
   sessions before X) shifts the kink by up to -40 bp (2023) and that SOFR-anchored kinks are
   negative in 2019 and in the 2022 placebo (repo-bill basis and expected rate moves, not the X-date).
   D1 is a splice-free kink: target MMY minus the right anchor (mean of the 3 bills maturing first
   after X+60), no slope. Its own placebo and R7 statistics are reported.
D2 Episode minus placebo kink at the same session relative to X (primary and D1).
D3 Every episode's kink fell before the law was signed, so R7 closing counts are 0. D3 counts
   sessions from the peak to the first session at or below 50% of the peak, and gives that date.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from ustalpha.data import cash, funding

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
CARD: Final = "DEBTCEIL-1/W2"
LAST_ALLOWED: Final = date(2024, 12, 31)
PRE: Final = 60
POST: Final = 30
BAND: Final = 14
GAP_LO: Final = 30
GAP_HI: Final = 60
NEAR: Final = 3

EPISODES: Final = [
    {
        "key": "2019",
        "sample": "development",
        "x": date(2019, 9, 3),
        "r": date(2019, 8, 2),
        "x_alt": date(2019, 10, 1),
    },
    {
        "key": "2021-10",
        "sample": "validation",
        "x": date(2021, 10, 18),
        "r": date(2021, 10, 14),
        "x_alt": None,
    },
    {
        "key": "2021-12",
        "sample": "validation",
        "x": date(2021, 12, 15),
        "r": date(2021, 12, 16),
        "x_alt": date(2021, 12, 3),
    },
    {
        "key": "2023",
        "sample": "recent",
        "x": date(2023, 6, 5),
        "r": date(2023, 6, 3),
        "x_alt": date(2023, 6, 1),
    },
]


def year_back(d: date) -> date:
    """Same calendar date one year earlier (no 29 Feb occurs here)."""
    return d.replace(year=d.year - 1)


def load_bills(start: date, end: date) -> pd.DataFrame:
    """Priced FedInvest bills with T+0 MMY (percent) for price dates in [start, end]."""
    assert end <= LAST_ALLOWED, "never read 2025+"
    p = cash.prices(start, end)
    b = p.loc[p["type_raw"].eq("MARKET BASED BILL"), ["date", "cusip", "maturity", "buy_px"]].copy()
    b["n"] = (b["maturity"] - b["date"]).dt.days
    b = b.loc[b["n"].gt(0) & b["buy_px"].gt(0)].copy()
    b["mmy"] = (100.0 / b["buy_px"] - 1.0) * 360.0 / b["n"] * 100.0
    sessions = pd.Index(sorted(p["date"].unique()))
    return b.dropna(subset=["mmy"]), sessions


def load_sofr(start: date, end: date) -> pd.DataFrame:
    """SOFR (percent) with publication time, effective dates in [start - 10d, end]."""
    assert end <= LAST_ALLOWED
    parts = [
        pd.read_parquet(
            funding.RATES_DIR / f"year={y}" / "part.parquet",
            columns=["date", "rate_type", "rate_pct", "available_at"],
        )
        for y in range(start.year - 1, end.year + 1)
    ]
    r = pd.concat(parts, ignore_index=True)
    r = r.loc[r["rate_type"].eq("SOFR")].sort_values("available_at")
    return r[["available_at", "rate_pct"]].reset_index(drop=True)


def sofr_at(sofr: pd.DataFrame, day: pd.Timestamp) -> float:
    """Latest SOFR published by 11:30 New York on ``day``."""
    cut = pd.Timestamp(day.date()).tz_localize("America/New_York") + pd.Timedelta(
        hours=11, minutes=30
    )
    s = sofr.loc[sofr["available_at"].le(cut.tz_convert("UTC")), "rate_pct"]
    return float(s.iloc[-1])


def day_kink(day_bills: pd.DataFrame, x: date, sofr: float) -> dict[str, float] | None:
    """Primary, A2 and A3 kinks (bp) of the target bills on one day (R3, R4)."""
    xt = pd.Timestamp(x)
    tgt = day_bills.loc[day_bills["maturity"].between(xt, xt + pd.Timedelta(days=BAND))]
    if tgt.empty:
        return None
    left = day_bills.loc[day_bills["maturity"].lt(xt - pd.Timedelta(days=GAP_LO))].sort_values(
        "maturity"
    )
    right = day_bills.loc[day_bills["maturity"].gt(xt + pd.Timedelta(days=GAP_HI))].sort_values(
        "maturity"
    )
    if len(right) < NEAR:
        return None

    def line(ln: float, ly: float, rn: float, ry: float) -> float:
        fit = ly + (ry - ly) * (tgt["n"].to_numpy(float) - ln) / (rn - ln)
        return float(np.mean(tgt["mmy"].to_numpy(float) - fit) * 100.0)

    r3, r1 = right.head(NEAR), right.head(1)
    rn3, ry3 = float(r3["n"].mean()), float(r3["mmy"].mean())
    rn1, ry1 = float(r1["n"].iloc[0]), float(r1["mmy"].iloc[0])
    has_left = not left.empty
    if has_left:
        l3, l1 = left.tail(NEAR), left.tail(1)
        prim = line(float(l3["n"].mean()), float(l3["mmy"].mean()), rn3, ry3)
        a3 = line(float(l1["n"].iloc[0]), float(l1["mmy"].iloc[0]), rn1, ry1)
    else:
        prim = line(1.0, sofr, rn3, ry3)
        a3 = line(1.0, sofr, rn1, ry1)
    a2 = line(1.0, sofr, rn3, ry3)
    d1 = float(np.mean(tgt["mmy"].to_numpy(float) - ry3) * 100.0)
    return {
        "kink_bp": prim,
        "a2_bp": a2,
        "a3_bp": a3,
        "d1_bp": d1,
        "left_bills": float(has_left),
        "n_target": float(len(tgt)),
    }


def kink_path(
    bills: pd.DataFrame, sessions: pd.Index, sofr: pd.DataFrame, x: date, r: date
) -> pd.DataFrame:
    """Daily kink path over the R5 window, with session indices relative to X and R."""
    ix = int(sessions.searchsorted(pd.Timestamp(x)))
    ir = int(sessions.searchsorted(pd.Timestamp(r)))
    lo, hi = ix - PRE, min(ir + POST, len(sessions) - 1)
    assert lo >= 0, "window starts before the loaded data"
    assert max(ix, ir) < len(sessions), "window ends after the loaded data"
    by_day = dict(tuple(bills.groupby("date")))
    rows = []
    for i in range(lo, hi + 1):
        d = sessions[i]
        if d not in by_day:
            continue
        k = day_kink(by_day[d], x, sofr_at(sofr, d))
        if k is None:
            continue
        rows.append({"date": d, "rel_x": i - ix, "rel_r": i - ir, **k})
    return pd.DataFrame(rows)


def closing(path: pd.DataFrame, peak: float, peak_rel_r: int, threshold: float) -> tuple[int, bool]:
    """Sessions from session 0 (first on/after R) until kink <= threshold (R7); censored flag."""
    after = path.loc[path["rel_r"].ge(max(0, peak_rel_r))]
    hit = after.loc[after["kink_bp"].le(threshold)]
    if not hit.empty:
        return int(hit["rel_r"].iloc[0]), False
    last = int(path["rel_r"].max())
    return max(last, 0) + 1, True


def summarize(
    path: pd.DataFrame, placebo_p90: float | None, col: str = "kink_bp"
) -> dict[str, object]:
    """R7 statistics of one kink path (``col``: the registered kink or the D1 diagnostic)."""
    path = path.assign(kink_bp=path[col])
    k = path["kink_bp"]
    ipk = int(k.idxmax())
    peak = float(k.loc[ipk])
    base = path.loc[path["rel_x"].between(-PRE, -41), "kink_bp"]
    s0 = path.loc[path["rel_r"].ge(0)]
    out: dict[str, object] = {
        "n_obs": len(path),
        "baseline_kink_bp": float(base.mean()) if len(base) else math.nan,
        "peak_kink_bp": peak,
        "peak_date": str(path.loc[ipk, "date"].date()),
        "peak_rel_x_sessions": int(path.loc[ipk, "rel_x"]),
        "peak_rel_r_sessions": int(path.loc[ipk, "rel_r"]),
        "mean_kink_bp": float(k.mean()),
        "p90_kink_bp": float(k.quantile(0.9)),
        "sd_kink_bp": float(k.std(ddof=1)),
        "kink_at_resolution_bp": float(s0["kink_bp"].iloc[0]) if len(s0) else math.nan,
        "kink_session_before_resolution_bp": float(
            path.loc[path["rel_r"].lt(0), "kink_bp"].iloc[-1]
        )
        if path["rel_r"].lt(0).any()
        else math.nan,
        "sessions_observed_after_resolution": int(s0["rel_r"].max()) + 1 if len(s0) else 0,
        "peak_a2_bp": float(path["a2_bp"].max()),
        "peak_a3_bp": float(path["a3_bp"].max()),
        "splice_bias_a2_minus_primary_bp": float(
            (path["a2_bp"] - path["kink_bp"]).loc[path["left_bills"].eq(1.0)].mean()
        ),
        "last_session_with_left_bills_rel_x": int(
            path.loc[path["left_bills"].eq(1.0), "rel_x"].max()
        )
        if path["left_bills"].eq(1.0).any()
        else 0,
        "mean_target_bills": float(path["n_target"].mean()),
    }
    if peak > 0:
        for share in (0.25, 0.5):
            hit = path.loc[path["kink_bp"].ge(share * peak)]
            out[f"build_{int(share * 100)}pct_rel_x_sessions"] = int(hit["rel_x"].iloc[0])
        peak_rel_r = int(path.loc[ipk, "rel_r"])
        later = path.loc[path["rel_x"].gt(path.loc[ipk, "rel_x"]) & path["kink_bp"].le(0.5 * peak)]
        if later.empty:
            out["d3_sessions_peak_to_half"] = int(path["rel_x"].max() - path.loc[ipk, "rel_x"])
            out["d3_peak_to_half_censored"] = True
        else:
            out["d3_sessions_peak_to_half"] = int(later["rel_x"].iloc[0] - path.loc[ipk, "rel_x"])
            out["d3_peak_to_half_censored"] = False
            out["d3_half_date"] = str(later["date"].iloc[0].date())
        n_half, c_half = closing(path, peak, peak_rel_r, 0.5 * peak)
        out["sessions_to_half_after_resolution"] = n_half
        out["half_censored"] = c_half
        if placebo_p90 is not None:
            n_norm, c_norm = closing(path, peak, peak_rel_r, placebo_p90)
            out["sessions_to_normal_after_resolution"] = n_norm
            out["normal_censored"] = c_norm
            out["normal_threshold_bp"] = placebo_p90
    return out


def run_episode(ep: dict[str, object]) -> dict[str, object]:
    """Episode, its one-year-earlier placebo and the alternative-X diagnostic."""
    x, r, x_alt = ep["x"], ep["r"], ep["x_alt"]
    xp, rp = year_back(x), year_back(r)
    lo = min(xp, rp) - timedelta(days=150)
    hi = max(x, r) + timedelta(days=75)
    bills, sessions = load_bills(lo, hi)
    sofr = load_sofr(lo, hi)
    assert bills["date"].max() < pd.Timestamp("2025-01-01")
    placebo = kink_path(bills, sessions, sofr, xp, rp)
    p_stats = summarize(placebo, None)
    path = kink_path(bills, sessions, sofr, x, r)
    stats = summarize(path, float(p_stats["p90_kink_bp"]))
    d1_placebo = summarize(placebo, None, "d1_bp")
    d1 = summarize(path, float(d1_placebo["p90_kink_bp"]), "d1_bp")
    both = path.merge(placebo, on="rel_x", suffixes=("", "_p"))
    d2 = {
        "n_obs": len(both),
        "d2_mean_excess_kink_bp": float((both["kink_bp"] - both["kink_bp_p"]).mean()),
        "d2_max_excess_kink_bp": float((both["kink_bp"] - both["kink_bp_p"]).max()),
        "d2_mean_excess_d1_bp": float((both["d1_bp"] - both["d1_bp_p"]).mean()),
        "d2_max_excess_d1_bp": float((both["d1_bp"] - both["d1_bp_p"]).max()),
    }
    res: dict[str, object] = {
        "x": str(x),
        "r": str(r),
        "placebo_x": str(xp),
        "placebo_r": str(rp),
        "sample": ep["sample"],
        "episode": stats,
        "placebo": p_stats,
        "d1_episode": d1,
        "d1_placebo": d1_placebo,
        "d2": d2,
        "path": path[
            [
                "date",
                "rel_x",
                "rel_r",
                "kink_bp",
                "a2_bp",
                "a3_bp",
                "d1_bp",
                "left_bills",
                "n_target",
            ]
        ]
        .assign(date=lambda f: f["date"].dt.strftime("%Y-%m-%d"))
        .round(3)
        .to_dict("list"),
        "placebo_path": placebo[["date", "rel_x", "rel_r", "kink_bp", "d1_bp"]]
        .assign(date=lambda f: f["date"].dt.strftime("%Y-%m-%d"))
        .round(3)
        .to_dict("list"),
    }
    if x_alt is not None:
        alt = kink_path(bills, sessions, sofr, x_alt, r)
        res["alt_x"] = str(x_alt)
        res["alt_episode"] = summarize(alt, None)
    return res


UNITS: Final = {
    "sessions": "sessions",
    "censored": "flag",
    "n_obs": "count",
    "target_bills": "count",
}


def unit_of(metric: str) -> str:
    """Unit label from a metric name."""
    for key, unit in UNITS.items():
        if key in metric:
            return unit
    return "bp"


def trial_rows(key: str, res: dict[str, object], code: str) -> list[dict[str, object]]:
    """Finite scalar metrics of one episode as trials rows."""
    rows = []
    groups = [
        ("", res["episode"]),
        ("placebo_", res["placebo"]),
        ("d1_", res["d1_episode"]),
        ("d1_placebo_", res["d1_placebo"]),
        ("d2_", res["d2"]),
    ]
    if "alt_episode" in res:
        groups.append(("alt_x_", res["alt_episode"]))
    n = int(res["episode"]["n_obs"])
    for prefix, stats in groups:
        for m, v in stats.items():
            if isinstance(v, str):
                continue
            value = float(v)
            if not math.isfinite(value):
                continue
            note = {
                "": f"registered W2 kink, X={res['x']} R={res['r']}",
                "placebo_": f"placebo one year earlier, X={res['placebo_x']}",
                "alt_x_": f"diagnostic: earlier projection X={res.get('alt_x')}",
                "d1_": "post-hoc D1: splice-free kink (target minus right anchor)",
                "d1_placebo_": f"post-hoc D1 on the placebo, X={res['placebo_x']}",
                "d2_": "post-hoc D2: episode minus placebo at the same session relative to X",
            }[prefix]
            metric = m if m.startswith("d2_") else prefix + m
            rows.append(
                {
                    "candidate_id": f"{CARD}/{key}",
                    "run_id": RUN_ID,
                    "sample": res["sample"],
                    "cost_id": COST_ID,
                    "code": code,
                    "note": note,
                    "metric": metric,
                    "value": round(value, 6),
                    "unit": unit_of(m),
                    "n_obs": int(stats["n_obs"]) if prefix else n,
                    "status": "ok",
                }
            )
    return rows


def figures(out: dict[str, dict[str, object]]) -> None:
    """Two aggregate figures: kink paths relative to X (fig 1) and to R (fig 2).

    Left panel the registered kink, right panel D1; placebos dashed.
    """
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    for name, col, label in (
        ("fig1_kink_vs_x.png", "rel_x", "sessions relative to the X-date"),
        (
            "fig2_kink_vs_resolution.png",
            "rel_r",
            "sessions relative to the resolution (law signed)",
        ),
    ):
        fig, axes = plt.subplots(1, 2, figsize=(13, 4.8), sharex=True)
        for ax, kcol, title in zip(
            axes,
            ("kink_bp", "d1_bp"),
            (
                "registered kink (bills or SOFR left anchor)",
                "D1: target minus first bills after X+60",
            ),
            strict=True,
        ):
            for i, (key, res) in enumerate(out.items()):
                ax.plot(res["path"][col], res["path"][kcol], color=f"C{i}", lw=1.5, label=key)
                ax.plot(
                    res["placebo_path"][col],
                    res["placebo_path"][kcol],
                    color=f"C{i}",
                    lw=0.8,
                    ls="--",
                    alpha=0.7,
                    label=f"{key} placebo (-1y)",
                )
            ax.axvline(0, color="grey", lw=0.8)
            ax.axhline(0, color="grey", lw=0.6)
            ax.set_xlabel(label)
            ax.set_title(title, fontsize=9)
        axes[0].set_ylabel("bp, bills maturing X..X+14 (11:30 FedInvest MMY)")
        axes[0].legend(fontsize=7, ncol=2)
        fig.suptitle("DEBTCEIL-1 W2: bill kink around debt-limit X-dates")
        fig.tight_layout()
        fig.savefig(HERE / name, dpi=130)
        plt.close(fig)


def main() -> None:
    """Run every episode, write results.json, trials.jsonl and the two figures."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = {ep["key"]: run_episode(ep) for ep in EPISODES}
    rows = []
    for key, res in out.items():
        rows += trial_rows(key, res, code)
    doc = {
        "batch": "research/signals/L0/batch_2026-12-08_b28_noise.md",
        "card": "W2 DEBTCEIL-1 (information only, no verdict)",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "episodes": out,
    }

    def clean(o: object) -> object:
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        if isinstance(o, float) and not math.isfinite(o):
            return None
        if isinstance(o, np.generic):
            return clean(o.item())
        return o

    (HERE / "results.json").write_text(json.dumps(clean(doc), indent=1) + "\n")
    with (HERE / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    figures(out)
    for key, res in out.items():
        print(key, json.dumps(clean({k: v for k, v in res.items() if "path" not in k}), indent=1))


if __name__ == "__main__":
    main()
