"""Run the independent, development-only TA-SCAN specification and write its aggregates."""

import hashlib
import json
import logging
import math
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
from engine import Signal, Trades, clock_for, replay
from inference import BH_ALPHA, family_tests, newey_west_sd
from market import (
    BAR_SIZES,
    DURATION,
    TICK,
    Calendar,
    FloatArray,
    aggregate,
    load_calendar,
    load_market,
    minute_tape,
)
from patterns import chart_rules
from session_rules import intermarket, multi_timeframe, session_rules
from technical import bar_rules

from ustalpha.eval import desk_cost

OUT = Path(__file__).resolve().parent
RUN_ID = "codex-r0-20261207"
VARIANTS = ("all", "quiet")
PERIODS = ((2010, 2012), (2013, 2015), (2016, 2018))
FAMILIES = {"T": 22, "R": 13, "V": 6, "S": 16, "M": 3, "U": 5, "K": 6, "P": 6, "X": 3, "I": 2}
PER_CONTRACT = 512
ROOTS = ("ZN", "ZF", "TN", "ZB", "UB")
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True, order=True)
class Setting:
    """A single registered rule, decision grid and trade filter."""

    rule: str
    bar: int
    variant: str

    def candidate_id(self, root: str) -> str:
        """Return the cross-replication trial identifier."""
        return f"TA/{self.rule}/{self.bar}m/{self.variant}/{root}/l0b7"


@dataclass(frozen=True, slots=True, kw_only=True)
class Result:
    """Public per-setting aggregates in yield bp, minutes and USD per day."""

    rule: str
    bar: int
    variant: str
    contract: str
    trades: int
    trades_per_day: float
    gross_bp: float | None
    net_bp: float | None
    hit_rate: float | None
    hold_minutes: float | None
    daily_net_bp: float
    daily_net_t: float | None
    daily_gross_t: float | None
    usd_per_day: float
    period_trades: tuple[int, ...]
    period_daily_net_bp: tuple[float | None, ...]
    cutoff_proxies: int
    rw_p: float
    rw_reject: bool
    q_bh: float
    mde_daily_bp: float
    signs: int
    gross_gate: bool
    l1_gate: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class ContractResult:
    """The complete family result, coverage, and SPA for one traded root."""

    root: str
    sessions: int
    period_sessions: tuple[int, ...]
    spa_p: float
    spa_best: str
    settings: list[Result]


def registered_rules() -> dict[str, tuple[int, ...]]:
    """Return all 82 IDs and their preregistered decision grids."""
    rules: dict[str, tuple[int, ...]] = {}
    for family, count in FAMILIES.items():
        for i in range(1, count + 1):
            rule = f"{family}{i:02}"
            if family in "SM":
                rules[rule] = (5,)
            elif family == "X":
                rules[rule] = (15,) if i == 2 else (5,)
            elif family == "I":
                rules[rule] = (15,) if i == 1 else (60,)
            else:
                rules[rule] = BAR_SIZES
    return rules


def assemble_bar_rules(bars: pd.DataFrame) -> dict[str, Signal]:
    """Build each grid's rules with indicators restarting at every roll spell."""
    by_spell = [
        bar_rules(part) | chart_rules(part) for _, part in bars.groupby("spell", sort=False)
    ]
    combined: dict[str, Signal] = {}
    for rule, spec in by_spell[0].items():
        fields = ("entry", "exit_long", "exit_short", "lower", "upper")
        columns = {
            field: pd.concat([getattr(spell[rule], field) for spell in by_spell])
            for field in fields
            if getattr(spec, field) is not None
        }
        combined[rule] = replace(spec, **columns)
    return combined


def _sample_mean(values: FloatArray) -> float | None:
    return float(values.mean()) if values.size else None


def _finite(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _statistics(
    root: str, dated: pd.DatetimeIndex, trades: dict[Setting, Trades], order_cost_bp: float
) -> ContractResult:
    settings = sorted(trades)
    n = len(dated)
    days = np.asarray(dated.year)
    subperiods = [(days >= start) & (days <= end) for start, end in PERIODS]
    daily_gross = np.column_stack(
        [np.bincount(trades[s].session, weights=trades[s].gross_bp, minlength=n) for s in settings]
    )
    counts = np.column_stack([np.bincount(trades[s].session, minlength=n) for s in settings])
    daily_net = daily_gross - 2 * order_cost_bp * counts
    tests = family_tests(daily_net)
    daily_mean = daily_net.mean(axis=0)
    gross_se = newey_west_sd(daily_gross) / np.sqrt(n)
    gross_t = np.divide(
        daily_gross.mean(axis=0), gross_se, out=np.full(len(settings), np.nan), where=gross_se > 0
    )
    results: list[Result] = []
    for i, setting in enumerate(settings):
        trade = trades[setting]
        gross = trade.gross_bp
        net = gross - 2 * order_cost_bp
        mean_gross = _sample_mean(gross)
        period_net = tuple(_sample_mean(daily_net[period, i]) for period in subperiods)
        signs = sum(mean is not None and mean > 0 for mean in period_net)
        gross_gate = mean_gross is not None and mean_gross >= 3 * 2 * order_cost_bp
        pass_l0 = (
            tests.t[i] >= 2 and signs >= 2 and gross_gate and tests.mde_daily_bp[i] <= daily_mean[i]
        )
        results.append(
            Result(
                rule=setting.rule,
                bar=setting.bar,
                variant=setting.variant,
                contract=root,
                trades=len(gross),
                trades_per_day=len(gross) / n,
                gross_bp=mean_gross,
                net_bp=_sample_mean(net),
                hit_rate=_sample_mean((net > 0).astype(np.float64)),
                hold_minutes=_sample_mean(trade.minutes),
                daily_net_bp=float(daily_mean[i]),
                daily_net_t=_finite(tests.t[i]),
                daily_gross_t=_finite(gross_t[i]),
                usd_per_day=float(daily_mean[i] * 3_000),
                period_trades=tuple(int(counts[period, i].sum()) for period in subperiods),
                period_daily_net_bp=period_net,
                cutoff_proxies=trade.cutoff_proxies,
                rw_p=float(tests.rw_p[i]),
                rw_reject=bool(tests.rw_reject[i]),
                q_bh=float(tests.q_bh[i]),
                mde_daily_bp=float(tests.mde_daily_bp[i]),
                signs=signs,
                gross_gate=gross_gate,
                l1_gate=bool(pass_l0 and tests.rw_reject[i]),
            )
        )
    return ContractResult(
        root=root,
        sessions=n,
        period_sessions=tuple(int(period.sum()) for period in subperiods),
        spa_p=tests.spa_p,
        spa_best=settings[tests.spa_best].candidate_id(root),
        settings=results,
    )


def screen(
    extract: Path,
    root: str,
    rolls: pd.DataFrame,
    calendar: Calendar,
    es: dict[int, pd.DataFrame],
    *,
    es_dates: pd.DatetimeIndex,
    order_cost_bp: float,
) -> ContractResult:
    """Run 512 settings for one root and compute their joint daily net tests."""
    market = load_market(extract, root, rolls)
    tape = minute_tape(market)
    bars = {size: aggregate(market, size) for size in BAR_SIZES}
    fixed = (
        session_rules(bars[5], market, tape, TICK[root])
        | multi_timeframe(bars[5], bars[15], bars[60])
        | {
            "I01": intermarket(bars[15], market.dates, es[15], es_dates, 15),
            "I02": intermarket(bars[60], market.dates, es[60], es_dates, 60),
        }
    )
    catalogue = registered_rules()
    trades: dict[Setting, Trades] = {}
    for size, frame in bars.items():
        rules = assemble_bar_rules(frame) | {
            name: value for name, value in fixed.items() if size in catalogue[name]
        }
        expected = {rule for rule, sizes in catalogue.items() if size in sizes}
        if rules.keys() != expected:
            raise AssertionError(f"{size}-minute rule mismatch: {rules.keys() ^ expected}")
        for variant in VARIANTS:
            clock = clock_for(frame, tape, market.dates, calendar, quiet=variant == "quiet")
            for rule, signal in rules.items():
                if not signal.entry.index.equals(frame.index):
                    raise AssertionError(f"{rule}: signal timestamps differ from the decision grid")
                trades[Setting(rule=rule, bar=size, variant=variant)] = replay(
                    signal, clock, DURATION[root]
                )
        LOGGER.info("%s %dm: completed both filters", root, size)
    if len(trades) != PER_CONTRACT:
        raise AssertionError(f"{root}: expected {PER_CONTRACT} settings, got {len(trades)}")
    return _statistics(root, market.dates, trades, order_cost_bp)


def _key(row: Result) -> Setting:
    return Setting(rule=row.rule, bar=row.bar, variant=row.variant)


def _leads(results: list[ContractResult]) -> tuple[list[str], dict[str, list[str]]]:
    zn = results[0].settings
    passed = [_key(row).candidate_id("ZN") for row in zn if row.l1_gate]
    breadth = {
        contract.root: {_key(row) for row in contract.settings if row.rw_reject}
        for contract in results[1:]
    }
    leads: dict[str, list[str]] = {}
    for row in zn:
        setting = _key(row)
        nearby = [root for root, rejects in breadth.items() if setting in rejects]
        if not row.l1_gate and len(nearby) >= 2:
            leads[setting.candidate_id("ZN")] = nearby
    return passed, leads


def _json(value: object) -> str:
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def _digest() -> str:
    sources = sorted(path for path in OUT.glob("*.py") if not path.name.startswith("test_"))
    material = b"".join(path.name.encode() + b"\0" + path.read_bytes() for path in sources)
    return hashlib.sha256(material).hexdigest()


def _write_trials(results: list[ContractResult], digest: str) -> None:
    metrics = ("trades", "gross_bp", "net_bp", "daily_net_t", "rw_reject", "q_bh")
    records = (
        {
            "candidate_id": _key(row).candidate_id(contract.root),
            "run_id": RUN_ID,
            "sample": "development",
            "cost_id": "desk-v1",
            "code": digest,
            "status": "ok",
            "metrics": {metric: getattr(row, metric) for metric in metrics},
        }
        for contract in results
        for row in contract.settings
    )
    (OUT / "trials.jsonl").write_text("".join(f"{_json(record)}\n" for record in records))


def _fmt(value: float | None, decimals: int = 3) -> str:
    return "—" if value is None else f"{value:.{decimals}f}"


def _gross_map(results: list[ContractResult], variant: str) -> list[str]:
    grouped: dict[tuple[str, int, str], list[tuple[int, float]]] = {}
    for contract in results:
        for row in contract.settings:
            if row.variant == variant and row.gross_bp is not None:
                key = (row.rule[0], row.bar, contract.root)
                grouped.setdefault(key, []).append((row.trades, row.gross_bp))
    header = ["| Family | Bar | ZN | ZF | TN | ZB | UB |", "|---|---:|---:|---:|---:|---:|---:|"]
    registered = registered_rules()
    for family in FAMILIES:
        for size in sorted(
            {b for rule, sizes in registered.items() if rule[0] == family for b in sizes}
        ):
            values: list[str] = []
            for root in ROOTS:
                cell = grouped.get((family, size, root), [])
                pooled = (
                    sum(count * gross for count, gross in cell) / sum(n for n, _ in cell)
                    if cell
                    else None
                )
                values.append(_fmt(pooled))
            header.append(f"| {family} | {size}m | " + " | ".join(values) + " |")
    return header


def _report(results: list[ContractResult], passed: list[str], leads: dict[str, list[str]]) -> None:
    zn = results[0]
    decision = (
        f"**{len(passed)} ZN settings pass to L1.**"
        if passed
        else "**No ZN setting passes to L1.**"
    )
    lines = [
        "",
        decision,
        f"The development scan evaluated {sum(len(c.settings) for c in results):,} settings.",
        f"ZN has {sum(row.rw_reject for row in zn.settings)} Romano-Wolf rejections at 5% and "
        f"{sum(row.q_bh <= BH_ALPHA for row in zn.settings)} BH rejections at 10%.",
        f"The breadth rule identifies {len(leads)} cross-contract leads.",
        *[f"- {candidate} → {', '.join(roots)}" for candidate, roots in leads.items()],
        *[f"- {candidate} → L1 with ZF, TN, ZB and UB breadth." for candidate in passed],
        "",
        "## Contract families",
        "",
        "| Root | Sessions | RW rejects | BH rejects | SPA p | SPA best | Cutoff proxies |",
        "|---|---:|---:|---:|---:|---|---:|",
    ]
    for contract in results:
        rows = contract.settings
        best = "/".join(contract.spa_best.split("/")[1:4])
        lines.append(
            f"| {contract.root} | {contract.sessions:,} | {sum(r.rw_reject for r in rows)} | "
            f"{sum(r.q_bh <= BH_ALPHA for r in rows)} | {_fmt(contract.spa_p, 4)} | {best} | "
            f"{sum(r.cutoff_proxies for r in rows):,} |"
        )
    top = sorted(
        zn.settings,
        key=lambda r: r.daily_net_t if r.daily_net_t is not None else -math.inf,
        reverse=True,
    )[:20]
    lines.extend(
        [
            "",
            "## Top 20 ZN settings by daily net t",
            "",
            f"Hansen's SPA p for the whole ZN family is **{_fmt(zn.spa_p, 4)}**. "
            "Gross and net columns are yield bp per trade. MDE is yield bp per eligible day.",
            "",
            "| Rule | Bar | Variant | Trades | Gross | Net | Net t | RW p | RW? | BH q | MDE |",
            "|---|---:|---|---:|---:|---:|---:|---:|---|---:|---:|",
            *[
                f"| {r.rule} | {r.bar}m | {r.variant} | {r.trades:,} | {_fmt(r.gross_bp)} | "
                f"{_fmt(r.net_bp)} | {_fmt(r.daily_net_t)} | {_fmt(r.rw_p, 4)} | "
                f"{'Yes' if r.rw_reject else 'No'} | {_fmt(r.q_bh, 4)} | "
                f"{_fmt(r.mde_daily_bp, 4)} |"
                for r in top
            ],
            "",
            "## Gross mean per trade by family",
            "",
            "Yield bp, weighted by trade count across settings. A dash represents zero trades.",
            "",
            "### All",
            "",
            *_gross_map(results, "all"),
            "",
            "### Quiet",
            "",
            *_gross_map(results, "quiet"),
            "",
            "Reproduce with `uv run --locked python research/signals/L0/codex/ta_scan/scan.py` "
            "and the frozen development extract in `USTALPHA_DATA_DIR`.",
            "",
            "[Technical-analysis catalogue](../../../../lit/technical_analysis/catalogue.md) · "
            "[L0 batch 7 pre-registration](../../batch_2026-12-07_ta.md)",
            "",
        ]
    )
    report = OUT / "REPORT.md"
    beginning, marked = report.read_text().split("<!-- scan results begin -->")
    _, readings = marked.split("<!-- scan results end -->")
    report.write_text(
        beginning
        + "<!-- scan results begin -->\n"
        + "\n".join(lines)
        + "\n<!-- scan results end -->"
        + readings
    )


def main() -> None:
    """Score the frozen extract and export the required public aggregates."""
    if not (location := os.environ.get("USTALPHA_DATA_DIR")):
        raise ValueError("set USTALPHA_DATA_DIR to the frozen l0b7 development extract")
    extract = Path(location)
    rolls = pd.read_parquet(extract / "rolls.parquet")
    calendar = load_calendar(extract)
    costs = desk_cost.load(extract / "desk_cost.toml")
    es_market = load_market(extract, "ES", rolls)
    es = {size: aggregate(es_market, size) for size in (15, 60)}
    es_dates = es_market.dates
    del es_market
    results = [
        screen(
            extract,
            root,
            rolls,
            calendar,
            es,
            es_dates=es_dates,
            order_cost_bp=costs[root].order_cost_bp(desk_cost.DECISION_K),
        )
        for root in ROOTS
    ]
    passed, leads = _leads(results)
    digest = _digest()
    output = {
        "run_id": RUN_ID,
        "code": digest,
        "sample": "development",
        "periods": PERIODS,
        "l1_zn": passed,
        "breadth_leads": leads,
        "contracts": [
            {key: value for key, value in asdict(contract).items() if key != "settings"}
            for contract in results
        ],
    }
    settings = ",\n".join(_json(asdict(row)) for contract in results for row in contract.settings)
    (OUT / "results.json").write_text(
        _json(output)[:-1] + ',\n"settings":[\n' + settings + "\n]}\n"
    )
    _write_trials(results, digest)
    _report(results, passed, leads)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    main()
