"""L0 batch 24, rule R3 (Claude agent P): BILLSR3-1/H1/z175 on the recent window 2023-2024.

Pre-registration: ``research/signals/L0/batch_2026-12-08_b24_recent.md`` (binding). The rule
is batch 20 card E5 exactly as screened in ``research/signals/L0/claude/b20p/`` (rulings R1-R9,
E5-1..E5-8 and amendment R3a: bill ``eod_px`` is a T+1 price). This script imports that file
unchanged (its sha256 is checked) and only points its readers at the recent window and its input
lookback. Run::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b24p/screen_b24p.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file. Nothing dated
2025-01-01 or later is read; the run asserts and reports the last date read per dataset.

Rulings for the recent window (written before any 2023-2024 return was computed)
---------------------------------------------------------------------------------
- W1 Window. Trades enter only on sessions from 2023-01-03 (the first 2023 session) and, by R9, only
  if their latest possible exit falls on or before 2024-12-31. Statistics use the 2023-2024 sessions
  only (flat sessions count as zero).
- W2 Input lookback. The 60-observation z (E5-4) needs each bill's spread history, so inputs from
  2022-01-03 are read for inputs only: FedInvest bill prices (validation sample, 2022), the SR3 and
  SR1 strip partitions for 2022, SOFR and EFFR fixings (validation sample, for the accruing-month
  back-out and financing) and the auction table (all auctions up to 2024-12-31, as in batch 20). No
  trade, return or statistic is computed before 2023. A bill-day in 2022 may enter a 2023 z window;
  the spread uses the same formula there.
- W3 Settlement calendar. ``development_holidays`` covers 2018-2021 only. The recent run uses the
  FedInvest operating calendar: closures = weekdays from 2022-01-03 to 2024-12-31 without a
  FedInvest price date, plus 2025-01-01 (New Year, a fixed holiday needed only for the T+1
  settlement of 2024-12-31; no 2025 data is read). On 2018-2020 this construction equals
  ``development_holidays`` exactly (checked in a calendar-only run). In 2022-2024 it equals the
  rule calendar of the bond-market script plus Columbus and Veterans days, except three priced days
  that the rule calendar closes: 2023-04-07 and 2024-03-29 (Good Friday) and 2023-11-10 (Veterans
  Day observed); they are sessions.
- W4 Early closes. ``cashrv.windows.EARLY_CLOSES`` (2023-2024 entries added 2026-12-08), plus the
  two priced Good Fridays 2023-04-07 and 2024-03-29, which SIFMA recommended as 12:00 early closes
  (my recollection, not checked against SIFMA here; treating them as early closes only removes
  entries and moves exits, the conservative side). 2023-11-10 is a full session.
- W5 EOM-1 correlation. Daily net against the "EOM-1" ledger stream on common 2023-2024 sessions
  (rows dated up to 2024-12-31 only).
- W6 Test (batch 24): daily net mean > 0 with floored t (SE = max(iid, NW 10, NW 21)) >= 1.0; net
  positive in 2023 and in 2024; net without the five best days > 0; gross per trade >= 3 x the
  mean round trip; cost stress (desk-v1 x 2, SR3 at 1.5 ticks, longs at SOFR + 10 bp) net > 0.
  Delay and session-one share are reported, not gated.
"""

import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import financing, windows
from ustalpha.cashrv.cards import se_floor
from ustalpha.config import DATA_DIR
from ustalpha.data.stir_strip import STRIP_PATH, read_stir_strip

type FloatArray = NDArray[np.float64]

HERE: Final = Path(__file__).resolve().parent
FROZEN: Final = HERE.parent / "b20p" / "screen_b20p.py"
FROZEN_SHA256: Final = "f7dc98a62312129f1c2aa6357e3a507070cc83a3fd8f1c7be489294fdfb37b58"
RUN_ID: Final = "claude-r1-20261208"
SAMPLE: Final = "recent"
CARD: Final = "BILLSR3-1/H1/z175"
COST_ID: Final = "desk-v1+tick-v1"
LOOKBACK_START: Final = date(2022, 1, 1)
RECENT_START: Final = date(2023, 1, 1)
RECENT_END: Final = date(2024, 12, 31)
READ_END: Final = date(2025, 1, 1)  # exclusive
NEXT_HOLIDAY: Final = date(2025, 1, 1)
GOOD_FRIDAY_NOON: Final = frozenset({date(2023, 4, 7), date(2024, 3, 29)})
YEARS: Final = (2023, 2024)
BEST_DAYS: Final = 5


def _mean(values: Sequence[float]) -> float:
    return float(np.mean(values)) if len(values) else math.nan


def load_frozen() -> ModuleType:
    """Import the batch-20 screen unchanged; refuse if its bytes differ from the screened file."""
    digest = hashlib.sha256(FROZEN.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen rule file changed: {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("l0b20p_frozen_rule", FROZEN)
    if spec is None or spec.loader is None:
        msg = "cannot load the frozen rule"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ pure window rules


def operating_closures(price_days: Iterable[date], lo: date, hi: date) -> frozenset[date]:
    """W3: weekdays in [lo, hi] without a FedInvest price date, plus the next fixed holiday."""
    have = set(price_days)
    out = {
        lo + timedelta(days=i)
        for i in range((hi - lo).days + 1)
        if (lo + timedelta(days=i)).weekday() < 5 and lo + timedelta(days=i) not in have
    }
    return frozenset(out | {NEXT_HOLIDAY})


def mask_entries_before(issuance: pd.Series, start: date) -> pd.Series:
    """W1: no entry before ``start`` (E5-6 enters only when net issuance > 0)."""
    days = pd.Index(issuance.index)
    return issuance.where([d >= start for d in days], -math.inf)


def without_best_days(daily: FloatArray, k: int = BEST_DAYS) -> float:
    """Sum of daily net after removing the k largest days."""
    if len(daily) <= k:
        return math.nan
    return float(np.sort(daily)[:-k].sum())


def recent_test(daily_net: FloatArray, years: NDArray[np.int64], **parts: float) -> dict[str, bool]:
    """W6 gates from the daily net, its years and the per-trade gross, cost and stress figures."""
    inf = se_floor(daily_net)
    return {
        "net_positive_and_t_ge_1": bool(inf.mean_bp > 0 and inf.t >= 1.0),
        "net_positive_2023_and_2024": bool(all(daily_net[years == y].sum() > 0 for y in YEARS)),
        "net_without_best_5_days_positive": bool(without_best_days(daily_net) > 0),
        "gross_ge_3x_round_trip": bool(
            parts["trades"] > 0 and parts["gross_bp"] >= 3 * parts["round_trip_bp"]
        ),
        "cost_stress_positive": bool(parts["stress_daily_bp"] > 0),
    }


# ------------------------------------------------------------------ readers (recent + lookback)


def read_prices() -> pd.DataFrame:
    """FedInvest prices: 2022 (validation sample, lookback inputs) and 2023-2024 (recent)."""
    frames = [
        windows.read_cash_prices(sample="validation", start=LOOKBACK_START),
        windows.read_cash_prices(sample=SAMPLE),
    ]
    out = pd.concat(frames, ignore_index=True)
    if pd.Timestamp(out["date"].max()).date() > RECENT_END:
        msg = "price read past the recent window"
        raise AssertionError(msg)
    return out


def read_rates() -> pd.DataFrame:
    """SOFR and EFFR fixings: validation (lookback) and recent samples, none dated 2025."""
    out = pd.concat(
        [financing.read_rates(sample="validation"), financing.read_rates(sample=SAMPLE)],
        ignore_index=True,
    )
    if pd.Timestamp(out["date"].max()).date() > RECENT_END:
        msg = "rates read past the recent window"
        raise AssertionError(msg)
    return out


def read_strip_root(root: str, scratch: Path) -> pd.DataFrame:
    """SR3 or SR1 strip from the 2022-2024 partitions only, trade dates before 2025-01-01."""
    view = scratch / f"root={root}"
    for year in (2022, 2023, 2024):
        target = view / f"year={year}"
        target.mkdir(parents=True)
        source = STRIP_PATH / f"root={root}" / f"year={year}" / "part.parquet"
        (target / "part.parquet").symlink_to(source.resolve())
    out = read_stir_strip(root, LOOKBACK_START, READ_END, path=scratch)
    return out.loc[out["rate_pct"].notna()]


def point_frozen_readers(m: ModuleType, holidays: frozenset[date]) -> None:
    """Redirect the frozen rule's readers to the recent window; the rule code is untouched."""
    m.read_cash_prices = lambda **_: read_prices()
    m.read_rates = lambda **_: read_rates()
    m.development_holidays = lambda: holidays
    m._read_strip_root = read_strip_root
    m.DEV_START, m.DEV_END = RECENT_START, RECENT_END
    m.SAMPLE = SAMPLE
    m.EARLY_CLOSES = windows.EARLY_CLOSES | GOOD_FRIDAY_NOON


def eom_correlation(sessions: Sequence[date], net: FloatArray) -> dict[str, float]:
    """W5: correlation with the EOM-1 ledger stream on common 2023-2024 sessions."""
    path = DATA_DIR / "book" / "v1" / "admission_streams.parquet"
    eom = pd.read_parquet(path, columns=["session_date", "net_bp", "sleeve"])
    eom = eom.loc[eom["sleeve"].eq("EOM-1")]
    day = pd.to_datetime(eom["session_date"]).dt.date
    eom = eom.assign(day=day).loc[(day >= RECENT_START) & (day <= RECENT_END)]
    series = eom.groupby("day")["net_bp"].sum()
    mine = pd.Series(net, index=pd.Index(sessions))
    common = mine.index.intersection(series.index)
    a, b = mine.reindex(common).to_numpy(float), series.reindex(common).to_numpy(float)
    ok = len(common) > 2 and a.std() > 0 and b.std() > 0
    return {
        "corr": float(np.corrcoef(a, b)[0, 1]) if ok else math.nan,
        "common_sessions": float(len(common)),
        "last_session_ordinal": float(max(series.index).toordinal()),
    }


# ------------------------------------------------------------------ run


def _year_table(
    m: ModuleType, sessions: Sequence[date], booked: Sequence[object]
) -> dict[int, dict[str, float]]:
    years = np.asarray([d.year for d in sessions])
    out = {}
    for y in YEARS:
        trades = [x for x in booked if sessions[x.plan.entry].year == y]
        net = m.ledger(len(sessions), booked, "net")[years == y]
        out[y] = {
            "trades": float(len(trades)),
            "net_bp": float(net.sum()),
            "net_daily_bp": float(net.mean()),
            "net_daily_t": float(se_floor(net).t),
            "gross_bp_per_trade": _mean([x.gross.sum() for x in trades]),
            "net_bp_per_trade": _mean([x.net.sum() for x in trades]),
        }  # fmt: skip
    return out


def evaluate(m: ModuleType) -> dict[str, object]:
    """Build the signal, plan with entries from 2023, print round trips, then score."""
    panel, prices = m._read_panel(eod_t_plus_one=True)
    auctions = m._read_auctions()
    strip = m._read_strip()
    costs = m.Costs(model=m.desk_cost.load()[m.COST_BUCKET], clamped=[])
    sig = m.build_signal(panel, strip, auctions)
    sig_trade = replace(sig, issuance=mask_entries_before(sig.issuance, RECENT_START))
    plans, counts = m.plan_e5(panel, sig_trade, strip, auctions)
    if any(panel.sessions[p.entry] < RECENT_START for p in plans):
        msg = "an entry precedes the recent window"
        raise AssertionError(msg)
    preview = m.round_trip_preview(panel, strip, costs, plans)
    print("ROUND TRIPS before returns:", json.dumps(preview, indent=1))
    marks = m._sr3_on_sessions(strip, panel.sessions)
    booked = [m.book(panel, strip, marks, costs, p) for p in plans]
    late = [m.book(panel, strip, marks, costs, p) for p in m.delayed(panel, strip, plans)]
    first = next(i for i, d in enumerate(panel.sessions) if d >= RECENT_START)
    sessions = panel.sessions[first:]
    n = len(panel.sessions)
    net = m.ledger(n, booked, "net")[first:]
    gross = m.ledger(n, booked, "gross")[first:]
    stress = (
        gross - (m.ledger(n, booked, "stress_cost") + m.ledger(n, booked, "stress_fund"))[first:]
    )
    for name, daily in (
        ("net", m.ledger(n, booked, "net")),
        ("gross", m.ledger(n, booked, "gross")),
    ):
        total = math.fsum(float(getattr(x, name).sum()) for x in booked)
        if not math.isclose(math.fsum(daily), total, rel_tol=0, abs_tol=1e-9):
            msg = f"daily and trade {name} do not conserve"
            raise AssertionError(msg)
        if abs(math.fsum(daily[:first])) > 0:
            msg = "P&L booked before the recent window"
            raise AssertionError(msg)
    g = np.asarray([x.gross.sum() for x in booked])
    c = np.asarray([x.cost.sum() for x in booked])
    s1 = np.asarray([x.gross[1] for x in booked if len(x.gross) > 1])
    inf = se_floor(net)
    years = np.asarray([d.year for d in sessions])
    trades = len(booked)
    parts = {
        "trades": float(trades),
        "gross_bp": float(g.mean()) if trades else math.nan,
        "round_trip_bp": float(c.mean()) if trades else math.nan,
        "stress_daily_bp": float(stress.mean()),
    }
    test = recent_test(net, years, **parts)
    eom = eom_correlation(sessions, net)
    metrics = {
        "trades": trades,
        "sessions": len(sessions),
        "gross_bp_per_trade": parts["gross_bp"],
        "round_trip_bp_per_trade": parts["round_trip_bp"],
        "net_bp_per_trade": float((g - c).mean()) if trades else math.nan,
        "gross_over_round_trip": parts["gross_bp"] / parts["round_trip_bp"] if trades else math.nan,
        "hit_rate": float(((g - c) > 0).mean()) if trades else math.nan,
        "mean_hold_sessions": _mean([x.plan.exit - x.plan.entry for x in booked]),
        "net_daily_bp": inf.mean_bp,
        "net_daily_usd": inf.mean_bp * m.DV01_USD,
        "net_iid_se_bp": inf.iid_se_bp,
        "net_nw10_se_bp": inf.nw10_se_bp,
        "net_nw21_se_bp": inf.nw21_se_bp,
        "net_floor_se_bp": inf.se_bp,
        "net_daily_t": inf.t,
        "gross_daily_bp": float(gross.mean()),
        "gross_daily_t": se_floor(gross).t,
        "net_total_bp": float(net.sum()),
        "net_without_best_5_days_bp": without_best_days(net),
        "stress_net_daily_bp": parts["stress_daily_bp"],
        "stress_net_bp_per_trade": float(stress.sum() / trades) if trades else math.nan,
        "delayed_trades": len(late),
        "delayed_gross_bp_per_trade": _mean([x.gross.sum() for x in late]),
        "session1_gross_bp_per_trade": float(s1.mean()) if len(s1) else math.nan,
        "session1_share": (
            _mean(list(s1)) / parts["gross_bp"] if parts["gross_bp"] > 0 else math.nan
        ),
        "eom1_corr": eom["corr"],
    }  # fmt: skip
    return {
        "panel": panel,
        "prices": prices,
        "auctions": auctions,
        "strip": strip,
        "sig": sig,
        "plans": plans,
        "counts": counts,
        "booked": booked,
        "sessions": sessions,
        "first": first,
        "net": net,
        "preview": preview,
        "clamped": len(costs.clamped),
        "test": test,
        "metrics": metrics,
        "eom": eom,
        "years": _year_table(m, panel.sessions, booked),
    }


def diagnostics(m: ModuleType, run: Mapping[str, object]) -> dict[str, object]:
    """Legs, concentration, exposure, cost variants, exits and the mechanism paths."""
    panel, booked, plans, sig = run["panel"], run["booked"], run["plans"], run["sig"]
    first = int(run["first"])
    n = len(panel.sessions)
    net = np.asarray(run["net"], dtype=float)
    gross = m.ledger(n, booked, "gross")[first:]
    sessions = run["sessions"]
    active = np.zeros(n, dtype=bool)
    for x in booked:
        active[x.plan.entry : x.plan.exit + 1] = True
    active = active[first:]
    levels = m.level_changes(sessions)  # ZN/ZT marks of the recent sample, on its sessions
    out: dict[str, object] = {}
    for root, dy in levels.items():
        beta, _ = m._ols(np.where(active, gross, np.nan), np.where(active, dy, np.nan))
        resid = np.where(active & np.isfinite(dy), net - beta * np.nan_to_num(dy), net)
        out[f"gross_beta_bp_per_bp_{root}"] = beta
        out[f"net_daily_t_level_residual_{root}"] = se_floor(resid).t
    total = float(net.sum())
    trade_net = np.asarray([x.net.sum() for x in booked])
    k = max(1, len(trade_net) // 100)
    out["best_day_share"] = float(net.max() / total) if total > 0 else math.nan
    out["best_5_days_share"] = (
        float(np.sort(net)[-BEST_DAYS:].sum() / total) if total > 0 else math.nan
    )
    out["best_trade_share"] = (
        float(trade_net.max() / total) if total > 0 and len(trade_net) else math.nan
    )
    out["net_bp_per_trade_without_best_1pct"] = (
        float(np.sort(trade_net)[:-k].mean()) if len(trade_net) > k else math.nan
    )
    out["cash_leg_gross_bp_per_trade"] = (
        float(np.mean([x.cash.sum() for x in booked])) if len(trade_net) else math.nan
    )
    out["hedge_leg_gross_bp_per_trade"] = (
        float(np.mean([x.hedge.sum() for x in booked])) if len(trade_net) else math.nan
    )
    cash_d = m.ledger(n, booked, "cash")[first:]
    hedge_d = m.ledger(n, booked, "hedge")[first:]
    out["cash_hedge_daily_corr_active"] = (
        float(np.corrcoef(cash_d[active], hedge_d[active])[0, 1]) if active.sum() > 2 else math.nan
    )
    out["half_tick_net_daily_t"] = se_floor(gross - m.ledger(n, booked, "half_tick_cost")[first:]).t
    out["desk_only_stress_net_daily_bp"] = float(
        (gross - m.ledger(n, booked, "stress_cost")[first:]).mean()
    )
    out["funding_only_stress_net_daily_bp"] = float(
        (net - m.ledger(n, booked, "stress_fund")[first:]).mean()
    )
    out["exit_reasons"] = {t: sum(p.tag == t for p in plans) for t in ("z", "time")}
    out["by_exit"] = {
        t: {"trades": float(sum(x.plan.tag == t for x in booked)),
            "net_bp_per_trade": float(np.mean([x.net.sum() for x in booked if x.plan.tag == t]))}
        for t in ("z", "time") if any(x.plan.tag == t for x in booked)
    }  # fmt: skip
    eligible = (panel.days_left >= m.ENTRY_MIN_DAYS) & (panel.days_left <= m.ENTRY_MAX_DAYS)
    rec = slice(first, None)
    spread_rec = sig.spread.where(eligible).to_numpy()[rec]
    out["funnel"] = {
        **run["counts"],
        "eligible_spread_bill_days_recent": int(np.isfinite(spread_rec).sum()),
        "eligible_z_bill_days_recent": int(
            np.isfinite(sig.z.where(eligible).to_numpy()[rec]).sum()
        ),
        "net_issuance_positive_share_recent": float((sig.issuance.iloc[rec] > 0).mean()),
        "spread_bp_p10_p50_p90_eligible_recent": [
            float(v) for v in np.nanpercentile(spread_rec, [10, 50, 90])
        ],
    }  # fmt: skip
    out["spread_path"] = m.spread_path(panel, sig, plans)
    marks = m._sr3_on_sessions(run["strip"], panel.sessions)
    costs = m.Costs(model=m.desk_cost.load()[m.COST_BUCKET], clamped=[])
    out["pnl_path"] = m.fixed_hold_path(panel, run["strip"], marks, costs, plans)
    return out


def _clean(obj: object) -> object:
    match obj:
        case dict():
            return {str(k): _clean(v) for k, v in obj.items()}
        case list() | tuple():
            return [_clean(v) for v in obj]
        case bool() | str():
            return obj
        case float() | int() | np.floating | np.integer:
            v = float(obj)
            return v if math.isfinite(v) else "nan"
        case None:
            return "none"
        case _:
            return str(obj)


def unit_of(name: str, base: object) -> str:
    """Trials unit: test flags, per-year counts, else the batch-20 naming rule."""
    if name.startswith("test_"):
        return "flag"
    if name.endswith("_trades"):
        return "count"
    return str(base(name))


def trial_rows(
    flat: Mapping[str, object], n: int, code: str, base: object
) -> list[dict[str, object]]:
    """Finite scalar metrics as trials.jsonl rows (sample ``recent``)."""
    rows = []
    for k, raw in flat.items():
        value = float(raw) if isinstance(raw, (bool, int, float)) else math.nan
        if not math.isfinite(value):
            continue
        rows.append({
            "candidate_id": CARD, "run_id": RUN_ID, "sample": SAMPLE, "metric": k,
            "value": round(value, 6), "unit": unit_of(k, base), "n_obs": n,
            "cost_id": COST_ID, "code": code, "status": "ok",
            "note": "recent 2023-2024, read once; frozen batch-20 E5 rule with R3a",
        })  # fmt: skip
    return rows


def figures(sessions: Sequence[date], net: FloatArray, diag: Mapping[str, object]) -> None:
    """Fig 1 cumulative daily net; fig 2 spread path and mean cumulative gross after entry."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting is optional and loaded last

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(pd.DatetimeIndex(list(sessions)), np.cumsum(net) * 3.0)
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_title("BILLSR3-1/H1/z175 on 2023-2024: cumulative net at USD 3k DV01")
    ax.set_xlabel("session")
    ax.set_ylabel("cumulative net, USD thousands")
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=130)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    sp, pp = diag["spread_path"], diag["pnl_path"]
    if sp:
        axes[0].plot(sp["k"], sp["mean_bp"], label="mean")
        axes[0].fill_between(sp["k"], sp["p25_bp"], sp["p75_bp"], alpha=0.25, label="25-75%")
        axes[0].axvline(0, color="grey", lw=0.8)
        axes[0].legend()
    axes[0].set_title("Bill-SOFR spread around entry")
    axes[0].set_xlabel("sessions from entry")
    axes[0].set_ylabel("spread change, bp")
    if pp:
        axes[1].plot(pp["k"], pp["mean_cum_gross_bp"])
    axes[1].axhline(0, color="grey", lw=0.8)
    axes[1].set_title("Mean cumulative gross, 20-session hold")
    axes[1].set_xlabel("sessions from entry")
    axes[1].set_ylabel("gross, bp of entry DV01")
    fig.tight_layout()
    fig.savefig(HERE / "fig2_paths.png", dpi=130)
    plt.close(fig)


def main() -> None:
    """Point the frozen rule at the recent window, run it once, write the outputs."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    m = load_frozen()
    price_days = pd.DatetimeIndex(read_prices()["date"].unique()).date
    holidays = operating_closures(price_days, date(2022, 1, 3), RECENT_END)
    point_frozen_readers(m, holidays)
    run = evaluate(m)
    strip = run["strip"]
    last_read = {
        "fedinvest_prices": str(pd.Timestamp(run["prices"]["date"].max()).date()),
        "auctions": str(pd.Timestamp(run["auctions"]["auction_date"].max()).date()),
        "sr3_strip": str(max(strip.sr3_rate.index)),
        "sr1_strip": str(max(strip.sr1_rate.index)),
        "sofr_effr": str(pd.Timestamp(read_rates()["date"].max()).date()),
        "eom1_stream": str(date.fromordinal(int(run["eom"]["last_session_ordinal"]))),
    }  # fmt: skip
    for k, v in last_read.items():
        if date.fromisoformat(v) > RECENT_END:
            msg = f"{k} read past 2024-12-31: {v}"
            raise AssertionError(msg)
    last_read["zn_zt_marks"] = "2023-2024 only (cash-lane reader, sample recent)"
    first_read = {
        "fedinvest_prices": str(pd.Timestamp(run["prices"]["date"].min()).date()),
        "sr3_strip": str(min(strip.sr3_rate.index)),
        "sofr_effr": str(pd.Timestamp(read_rates()["date"].min()).date()),
    }  # fmt: skip
    print("LAST DATE READ:", last_read)
    diag = diagnostics(m, run)
    metrics = run["metrics"]
    out = {
        "batch": "research/signals/L0/batch_2026-12-08_b24_recent.md",
        "rule": CARD,
        "frozen_rule_file_sha256": FROZEN_SHA256,
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "window": [str(RECENT_START), str(RECENT_END)],
        "code_sha256": code,
        "input_lookback_first_date_read": first_read,
        "last_date_read": last_read,
        "calendar": {"holidays_2022_2024": sorted(str(d) for d in holidays),
                     "good_friday_early_closes": sorted(str(d) for d in GOOD_FRIDAY_NOON)},
        "round_trips_bp_per_trade": run["preview"],
        "cost_orders_clamped_to_fitted_range": run["clamped"],
        "test": run["test"],
        "all_tests_pass": all(run["test"].values()),
        "metrics": metrics,
        "by_year": run["years"],
        "eom1": run["eom"],
        "diagnostics": diag,
    }  # fmt: skip
    (HERE / "results.json").write_text(json.dumps(_clean(out), indent=1) + "\n")
    flat: dict[str, object] = dict(metrics)
    flat.update({f"test_{k}": float(v) for k, v in run["test"].items()})
    for y, row in run["years"].items():
        flat.update({f"y{y}_{k}": v for k, v in row.items()})
    flat.update({k: v for k, v in diag.items() if isinstance(v, float)})
    rows = trial_rows(flat, int(metrics["trades"]), code, m.metric_unit)
    with (HERE / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    figures(run["sessions"], run["net"], diag)
    print(
        json.dumps(
            _clean({"test": run["test"], "metrics": metrics, "by_year": run["years"]}), indent=1
        )
    )


if __name__ == "__main__":
    main()
