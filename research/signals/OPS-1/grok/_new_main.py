def _attach_unused(
    operations: Sequence[Operation],
    exclusions: list[Exclusion],
    unused_reason: Mapping[str, str],
) -> None:
    """Record eligible operations that no hedged purchase kept."""
    for op in operations:
        if op.operation_id in unused_reason:
            exclusions.append(
                Exclusion(
                    operation_id=op.operation_id,
                    day=op.day.isoformat(),
                    operation_type="coupon",
                    reason=unused_reason[op.operation_id],
                )
            )


def load_market() -> tuple[
    dict[int, ContractRow],
    dict[str, dict[dt.date, Front]],
    dict[str, list[dt.date]],
    list[Operation],
    list[Exclusion],
    int,
    list[Purchase],
    list[Purchase],
    list[dict[str, str]],
]:
    """Contracts, fronts, eligible operations and the purchase map."""
    self_check_algebra()
    contracts = load_contracts()
    fronts = load_fronts()
    sessions = {root: session_list(fronts[root]) for root in ROOTS}
    operations, exclusions = load_operations()
    raw_n = len(ops1.fed_tsy_ops())
    purchases, covers, unused_reason, skips = build_purchases(operations, fronts, contracts)
    _attach_unused(operations, exclusions, unused_reason)
    return contracts, fronts, sessions, operations, exclusions, raw_n, purchases, covers, skips


def load_all_books() -> dict[str, Books]:
    """Minute books for every root. Reject a book that is not quoted in points."""
    books: dict[str, Books] = {}
    for root in ROOTS:
        root_books = build_books(root)
        if not median_price_ok(root_books):
            msg = f"{root} closes are not on the points scale"
            raise RuntimeError(msg)
        print(f"books {root} {len(root_books)}", flush=True)
        books[root] = root_books
    return books


def price_h1(
    purchases: Sequence[Purchase],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> tuple[list[Trade], list[tuple[Purchase, str, str, float, float]], list[dict[str, str]]]:
    """H1 trades, path entry prices, and a skip row for each unpriced operation id."""
    h1: list[Trade] = []
    priced: list[tuple[Purchase, str, str, float, float]] = []
    skips: list[dict[str, str]] = []
    for purchase in purchases:
        trade = price_purchase(
            purchase,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            entry_mode="prior15",
            split=True,
        )
        if trade is None:
            reason = fail_reason(purchase, books, sessions, fronts, contracts)
            for oid in purchase.op_ids:
                skips.append(
                    {
                        "day": purchase.day.isoformat(),
                        "root": purchase.root,
                        "reason": reason,
                        "operation_id": oid,
                    }
                )
            continue
        hedge = purchase.hedge
        if hedge is None:
            msg = "priced trade has no hedge"
            raise RuntimeError(msg)
        hedge_front = fronts[hedge][purchase.day]
        leg_f = entry_mark(
            books[purchase.root], purchase.symbol, sessions[purchase.root], purchase.day
        )
        leg_g = entry_mark(books[hedge], hedge_front.symbol, sessions[hedge], purchase.day)
        if leg_f is None or leg_g is None:
            msg = "priced trade lost its entry on a second read"
            raise RuntimeError(msg)
        h1.append(trade)
        priced.append((purchase, purchase.symbol, hedge_front.symbol, leg_f[1], leg_g[1]))
    return h1, priced, skips


def _mark_failures(
    purchases: Sequence[Purchase],
    used_ids: set[str],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> list[Exclusion]:
    """One exclusion per operation whose every purchased future failed to mark."""
    rows: list[Exclusion] = []
    seen: set[str] = set()
    for purchase in purchases:
        if any(oid in used_ids for oid in purchase.op_ids):
            continue
        reason = fail_reason(purchase, books, sessions, fronts, contracts)
        label = f"{purchase.root}:{reason}"
        for oid in purchase.op_ids:
            if oid in used_ids or oid in seen:
                continue
            rows.append(
                Exclusion(
                    operation_id=oid,
                    day=purchase.day.isoformat(),
                    operation_type="coupon",
                    reason=label,
                )
            )
            seen.add(oid)
    return rows


def account_operations(
    operations: Sequence[Operation],
    exclusions: Sequence[Exclusion],
    h1: Sequence[Trade],
    purchases: Sequence[Purchase],
    raw_n: int,
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> tuple[list[Exclusion], set[str]]:
    """Every Treasury row is a mapped operation or one exclusion."""
    used_ids = {oid for trade in h1 for oid in trade.op_ids}
    final = [row for row in exclusions if row.operation_id not in used_ids]
    final.extend(
        _mark_failures(
            purchases,
            used_ids,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
        )
    )
    mapped = [op for op in operations if op.operation_id in used_ids]
    assert_accounts(mapped, final, raw_n)
    if {op.operation_id for op in mapped} != used_ids:
        msg = "mapped id set drifted"
        raise RuntimeError(msg)
    return final, used_ids


def require_day_counts(operations: Sequence[Operation]) -> tuple[list[dt.date], list[dt.date]]:
    """Eligible operation days. The counts are fixed by the operation file."""
    dev_days = eligible_days(operations, "development")
    val_days = eligible_days(operations, "validation")
    if len(dev_days) != 764 or len(val_days) != 405:
        msg = f"unexpected operation-day counts {len(dev_days)} {len(val_days)}"
        raise RuntimeError(msg)
    return dev_days, val_days


def require_gross_scale(h1: Sequence[Trade]) -> float:
    """Development gross dispersion must sit on a yield-bp scale."""
    dev = [trade.gross_bp for trade in h1 if trade.window == "development"]
    gross_sd = float(np.std(dev, ddof=1))
    print(f"h1 pairs {len(h1)} dev_sd {gross_sd:.3f}", flush=True)
    if not 0.05 < gross_sd < 25.0:
        msg = f"development gross sd {gross_sd} is off the yield-bp scale"
        raise RuntimeError(msg)
    return gross_sd


def entry_audit(
    priced_rows: Sequence[tuple[Purchase, str, str, float, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
) -> tuple[int, int | None]:
    """Pairs whose legs enter on different sessions, and the longest lookback."""
    differ = 0
    steps: list[int] = []
    for purchase, symbol_f, symbol_g, _, _ in priced_rows:
        hedge = purchase.hedge
        if hedge is None:
            msg = "priced pair has no hedge"
            raise RuntimeError(msg)
        em_f = entry_mark(books[purchase.root], symbol_f, sessions[purchase.root], purchase.day)
        em_g = entry_mark(books[hedge], symbol_g, sessions[hedge], purchase.day)
        if em_f is None or em_g is None:
            msg = "priced trade lost its entry on a second read"
            raise RuntimeError(msg)
        if em_f[0] >= purchase.day or em_g[0] >= purchase.day:
            msg = "entry is not before the operation day"
            raise RuntimeError(msg)
        steps.append(em_f[2])
        steps.append(em_g[2])
        if em_f[0] != em_g[0]:
            differ += 1
    lookback = max(steps) if steps else None
    return differ, lookback


def _with_par(op: Operation, par: float) -> Operation:
    """Copy of an operation with a different accepted par."""
    return Operation(
        operation_id=op.operation_id,
        day=op.day,
        direction=op.direction,
        start=op.start,
        end=op.end,
        close_minute=op.close_minute,
        close_hhmm=op.close_hhmm,
        par=par,
    )


def _s4_dev_weights(
    operations: Sequence[Operation],
    purchases: Sequence[Purchase],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> list[float | None]:
    """Development secondary-4 weights. None where the history is shorter than 10."""
    history = build_coverage(operations, fronts, contracts)
    return [s4_weight(p, history) for p in purchases if p.window == "development"]


def _same_identity(left: Sequence[Purchase], right: Sequence[Purchase]) -> bool:
    """True when the purchase map, ignoring par, is unchanged."""
    return [identity_key(p) for p in left] == [identity_key(p) for p in right]


def check_par_corruption(
    operations: Sequence[Operation],
    purchases: Sequence[Purchase],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> None:
    """H1 ignores par. Secondary 4 must move when every accepted par is corrupted."""
    base = _s4_dev_weights(operations, purchases, fronts, contracts)
    flat = [_with_par(op, op.par + 1_000_000.0) for op in operations]
    flat_purchases, _, _, _ = build_purchases(flat, fronts, contracts)
    if not _same_identity(purchases, flat_purchases):
        msg = "changing par accepted changed H1"
        raise RuntimeError(msg)
    if _s4_dev_weights(flat, flat_purchases, fronts, contracts) != base:
        return
    tilted = [_with_par(op, op.par * 1.5 + 5_000_000.0) for op in operations]
    tilted_purchases, _, _, _ = build_purchases(tilted, fronts, contracts)
    if not _same_identity(purchases, tilted_purchases):
        msg = "scaling par accepted changed H1"
        raise RuntimeError(msg)
    if _s4_dev_weights(tilted, tilted_purchases, fronts, contracts) == base:
        msg = "changing par accepted left secondary 4 unchanged"
        raise RuntimeError(msg)


def run_price_causality(
    priced_rows: Sequence[tuple[Purchase, str, str, float, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    operations: Sequence[Operation],
    purchases: Sequence[Purchase],
    *,
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
) -> dict[str, object]:
    """Corrupt prices after each exit, then corrupt par, and require the stated invariance."""
    rows = [(purchase, symbol_f, symbol_g) for purchase, symbol_f, symbol_g, _, _ in priced_rows]
    causality = corrupt_prices_check_with_symbols(rows, books, sessions)
    check_par_corruption(operations, purchases, fronts, contracts)
    causality["par_corruption_h1_unchanged"] = True
    causality["par_corruption_s4_changed"] = True
    print("causality", causality, flush=True)
    return causality


def h1_windows(
    h1: Sequence[Trade],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
) -> tuple[dict[str, object], dict[str, object], list[Trade], list[Trade]]:
    """H1 summaries and the two additional reports that are not gates."""
    dev_trades = filter_window(h1, "development")
    val_trades = filter_window(h1, "validation")
    summary: dict[str, object] = {
        "development": summarise(dev_trades, dev_days, with_parts=True),
        "validation": summarise(val_trades, val_days, with_parts=True),
    }
    no_switch_dev = [trade for trade in dev_trades if not trade.front_switch]
    no_switch_val = [trade for trade in val_trades if not trade.front_switch]
    no_covid_val = [trade for trade in val_trades if not in_covid(trade.day)]
    no_covid_days = [day for day in val_days if not in_covid(day)]
    reports: dict[str, object] = {
        "without_front_switch_pairs": {
            "n_front_switch_pairs": sum(trade.front_switch for trade in h1),
            "development": summarise(no_switch_dev, dev_days, with_parts=False),
            "validation": summarise(no_switch_val, val_days, with_parts=False),
            "definition": (
                "Either leg's traded contract was not the front contract "
                "on that leg's entry session."
            ),
        },
        "without_2020_03_12_to_04_30": {
            "development": summary["development"],
            "validation": summarise(no_covid_val, no_covid_days, with_parts=False),
            "n_validation_days_removed": len(val_days) - len(no_covid_days),
            "n_validation_pairs_removed": len(val_trades) - len(no_covid_val),
        },
    }
    return summary, reports, dev_trades, val_trades


def match_benchmark(
    h1: Sequence[Trade],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> tuple[dict[str, object], list[tuple[Trade, float, float]]]:
    """H1 minus the same pair on calendar dates two weeks and one week away."""
    blocked = coupon_days_any_size()
    excess_rows: list[tuple[Trade, float, float]] = []
    match_counts: list[int] = []
    for trade in h1:
        minute = clock_minute(trade.close_hhmm)
        if minute is None or trade.root_g is None:
            continue
        found = matched_mean(
            trade.day,
            trade.root_f,
            trade.root_g,
            trade.direction,
            minute,
            close_hhmm=trade.close_hhmm,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            blocked=blocked,
        )
        if found is None:
            continue
        gross_b, net_b, n_found = found
        excess_rows.append((trade, trade.gross_bp - gross_b, trade.net_bp - net_b))
        match_counts.append(n_found)
    return _benchmark_block(excess_rows, dev_days, val_days, match_counts), excess_rows


def run_secondaries(
    covers: Sequence[Purchase],
    purchases: Sequence[Purchase],
    h1: Sequence[Trade],
    dev_trades: Sequence[Trade],
    dev_days: Sequence[dt.date],
    *,
    history: Sequence[tuple[dt.date, str, float]],
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> tuple[dict[str, object], dict[str, tuple[list[Trade], Sequence[dt.date]]], dict[str, str]]:
    """The six development tests and their Holm-adjusted one-sided p-values."""
    s1 = _secondary_outright(covers, books, sessions, fronts, contracts, costs=costs)
    s2 = _secondary_entry(purchases, books, sessions, fronts, contracts, costs=costs)
    s3 = _secondary_post(h1, purchases, books, fronts, contracts, costs=costs)
    s4 = _secondary_size(
        purchases, history, books, sessions, fronts, contracts=contracts, costs=costs
    )
    s5 = _secondary_mbs(books, sessions, fronts, contracts, costs)
    s6 = [trade for trade in dev_trades if trade.direction > 0]
    s5_days = [day for day, _, _ in load_mbs_days()]
    names = {
        "S1": "outright",
        "S2": "entry at the 08:44 bar",
        "S3": "reversed from the close to 15:00",
        "S4": "sized by par versus the earlier median; not tradable at entry",
        "S5": "agency MBS, long ZN short ZF, 2013-12 through 2018",
        "S6": "purchases only, sale pairs dropped, sale-only days kept as zero",
    }
    inputs: dict[str, tuple[list[Trade], Sequence[dt.date]]] = {
        "S1": (s1, dev_days),
        "S2": (s2, dev_days),
        "S3": (s3, dev_days),
        "S4": (s4, dev_days),
        "S5": (s5, s5_days),
        "S6": (s6, dev_days),
    }
    p_values = [
        one_sided_p(nw_t(daily_values(trades, days, "net_bp"))) for trades, days in inputs.values()
    ]
    adjusted = holm(p_values)
    secondary: dict[str, object] = {}
    paired = zip(inputs.items(), p_values, adjusted, strict=True)
    for (key, (trades, days)), p_raw, p_adj in paired:
        block = summarise(trades, days, with_parts=False)
        block["holm_p_one_sided"] = p_adj
        block["raw_p_one_sided"] = p_raw
        block["description"] = names[key]
        secondary[key] = block
    return secondary, inputs, names


def run_placebo(
    h1: Sequence[Trade],
    purchases: Sequence[Purchase],
    operations: Sequence[Operation],
    *,
    books: Mapping[str, Books],
    sessions: Mapping[str, Sequence[dt.date]],
    fronts: Mapping[str, Mapping[dt.date, Front]],
    contracts: Mapping[int, ContractRow],
    costs: Mapping[str, DeskCost],
) -> dict[str, object]:
    """Same purchase templates on days the Fed bought a different future."""
    templates = sorted(
        {(t.root_f, t.root_g) for t in h1 if t.direction > 0 and t.root_g is not None}
    )
    covered_on = _covered_sets(operations, fronts, contracts)
    return {
        sample: different_sector(
            [(a, b) for a, b in templates if window_has_template(h1, sample, a, b)],
            purchases,
            covered_on,
            books=books,
            sessions=sessions,
            fronts=fronts,
            contracts=contracts,
            costs=costs,
            sample=sample,
        )
        for sample in ("development", "validation")
    }


def decide_kill(
    h1_summary: Mapping[str, object], benchmark: Mapping[str, object]
) -> dict[str, object]:
    """Pre-registered kill criteria. ``l1_pass`` is not a holdout claim."""
    dev = h1_summary["development"]
    val = h1_summary["validation"]
    dev_b = benchmark["development"]
    dev_mean = dev["mean_net_bp_per_pair"] if isinstance(dev, dict) else None
    dev_t = dev["nw_t_daily_net"] if isinstance(dev, dict) else None
    val_mean = val["mean_net_bp_per_pair"] if isinstance(val, dict) else None
    excess = dev_b["mean_excess_net_bp_per_pair"] if isinstance(dev_b, dict) else None
    k1 = (
        isinstance(dev_mean, float) and isinstance(dev_t, float) and dev_mean > 0.0 and dev_t >= 1.5
    )
    k2 = isinstance(val_mean, float) and val_mean > 0.0
    beats = isinstance(excess, float) and excess > 0.0
    if not k1 or not k2:
        verdict = "reject"
    elif not beats:
        verdict = "watch"
    else:
        verdict = "l1_pass"
    return {
        "development_mean_net_positive_and_t_at_least_1_5": {
            "pass": k1,
            "mean_net_bp_per_pair": dev_mean,
            "nw_t": dev_t,
        },
        "validation_mean_net_positive": {"pass": k2, "mean_net_bp_per_pair": val_mean},
        "development_exceeds_matched_days": {
            "pass": beats,
            "mean_excess_net_bp_per_pair": excess,
            "binds_only_if_1_and_2_pass": True,
        },
        "verdict": verdict,
        "verdict_note": (
            "l1_pass means kill criteria 1-3 pass. The holdout is not in this extract "
            "and is not run. validated is not claimed."
        ),
    }


def trial_dispersion(values: Sequence[float]) -> float | None:
    """Sample standard deviation of the finite trial Sharpes."""
    finite_srs = [sr for sr in values if math.isfinite(sr)]
    if len(finite_srs) > 2:
        return float(np.std(finite_srs, ddof=1))
    return None


def sharpe_reports(
    dev_trades: Sequence[Trade],
    dev_days: Sequence[dt.date],
    secondary_inputs: Mapping[str, tuple[list[Trade], Sequence[dt.date]]],
) -> tuple[dict[str, float | int | bool | None], dict[str, float | int | bool | None]]:
    """Deflated Sharpe of development H1, with assumed and observed trial dispersion."""
    pieces = {
        key: daily_values(trades, days, "net_bp")
        for key, (trades, days) in secondary_inputs.items()
    }
    dsr_values = {"H1": daily_values(dev_trades, dev_days, "net_bp"), **pieces}
    trial_srs = [sharpe_moments(series)[0] for series in dsr_values.values()]
    assumed = deflated_sharpe(dsr_values["H1"], n_trials=7, sr_std=None)
    observed = deflated_sharpe(dsr_values["H1"], n_trials=7, sr_std=trial_dispersion(trial_srs))
    return assumed, observed


def _field(block: object, name: str) -> object:
    """One field of a summary block, or None when the block is not a dict."""
    if isinstance(block, dict):
        return block.get(name)
    return None


def assemble_results(
    *,
    h1_summary: Mapping[str, object],
    benchmark: Mapping[str, object],
    reports: Mapping[str, object],
    placebo: Mapping[str, object],
    paths: Mapping[str, object],
    secondary: Mapping[str, object],
    kill: Mapping[str, object],
    dsr: Mapping[str, float | int | bool | None],
    dsr_observed: Mapping[str, float | int | bool | None],
    causality: Mapping[str, object],
    final_exclusions: Sequence[Exclusion],
    skips: Sequence[dict[str, str]],
    h1: Sequence[Trade],
    raw_n: int,
    operations: Sequence[Operation],
    used_ids: set[str],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    gross_sd: float,
    entry_gap: int,
    lookback_max: int | None,
) -> dict[str, object]:
    """The public results document. The path figure is filled in after this is written."""
    dev_block = h1_summary["development"]
    val_block = h1_summary["validation"]
    return {
        "signal": "OPS-1",
        "run_id": RUN_ID,
        "cost_id": "desk-v1",
        "stress_id": "tick-v1",
        "decision_dv01_usd": 3000,
        "n_variants_evaluated": 7,
        "variants_counted": ["H1", "S1", "S2", "S3", "S4", "S5", "S6"],
        "benchmark_logged_not_counted": True,
        "h1": h1_summary,
        "benchmark_b": benchmark,
        "diagnostics": {
            "validation_without_2020_03_12_to_04_30": _field(
                reports["without_2020_03_12_to_04_30"], "validation"
            ),
            "sup1_monthly_correlation": {
                "status": "unavailable",
                "reason": (
                    "SUP-1's monthly signal is the clipped 12-month change in privately held "
                    "ten-year equivalents over GDP. That table is not in the OPS-1 extract, and "
                    "no proxy was substituted."
                ),
            },
        },
        "additional_reports": reports,
        "h1_by_purchased_future": {
            "development": _field(dev_block, "by_future"),
            "validation": _field(val_block, "by_future"),
        },
        "different_sector_placebo": placebo,
        "path": paths,
        "path_figure": None,
        "secondary": secondary,
        "kill_criteria": kill,
        "deflated_sharpe_h1_development": dsr,
        "deflated_sharpe_h1_development_observed_trial_dispersion": dsr_observed,
        "causality": causality,
        "exclusions": [row.__dict__ for row in final_exclusions],
        "future_skips": list(skips),
        "pairs": [trade_record(trade) for trade in h1],
        "checks": {
            "n_treasury_rows": raw_n,
            "n_eligible_operations": len(operations),
            "n_mapped_operations": len(used_ids),
            "n_exclusions": len(final_exclusions),
            "account_balances": len(used_ids) + len(final_exclusions) == raw_n,
            "development_days": len(dev_days),
            "validation_days": len(val_days),
            "development_gross_sd_bp": gross_sd,
            "entry_sessions_differ": entry_gap,
            "lookback_max": lookback_max,
            "front_switch_pairs": sum(trade.front_switch for trade in h1),
        },
    }


def write_trials(
    results: Mapping[str, object],
    *,
    dev_trades: Sequence[Trade],
    val_trades: Sequence[Trade],
    dev_days: Sequence[dt.date],
    val_days: Sequence[dt.date],
    excess_rows: Sequence[tuple[Trade, float, float]],
    secondary_inputs: Mapping[str, tuple[list[Trade], Sequence[dt.date]]],
    names: Mapping[str, str],
) -> None:
    """Write results.json and trials.jsonl. The code hash is the bytes of this file."""
    (HERE / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    note_h1 = "H1 desk net, zero on operation days with no pair"
    note_b = (
        "H1 net minus the mean of matched non-operation days; days with no matched pair are zero"
    )
    trials: list[dict[str, object]] = []
    trials += trial_rows("OPS-1/H1/base", "development", dev_trades, dev_days, code, note=note_h1)
    trials += trial_rows("OPS-1/H1/base", "validation", val_trades, val_days, code, note=note_h1)
    ids = (
        ("S1", "OPS-1/S1/outright"),
        ("S2", "OPS-1/S2/entry0845"),
        ("S3", "OPS-1/S3/post-op"),
        ("S4", "OPS-1/S4/size"),
        ("S5", "OPS-1/S5/mbs"),
        ("S6", "OPS-1/S6/purchases-only"),
    )
    for key, cid in ids:
        trades, days = secondary_inputs[key]
        trials += trial_rows(cid, "development", trades, days, code, note=names[key])
    for sample, days in (("development", dev_days), ("validation", val_days)):
        excess_trades = [
            _excess_trade(trade, net) for trade, _, net in excess_rows if trade.window == sample
        ]
        trials += trial_rows("OPS-1/B/matched-days", sample, excess_trades, days, code, note=note_b)
    lines = [json.dumps(row, separators=(",", ":")) for row in trials]
    (HERE / "trials.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    """Run H1, the benchmark, the diagnostics and the six secondary tests."""
    loaded = load_market()
    contracts, fronts, sessions, operations, exclusions, raw_n, purchases, covers, skips = loaded
    books = load_all_books()
    costs = load(ops1.study_dir() / "desk_cost.toml")
    h1, priced_rows, extra_skips = price_h1(
        purchases,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    skips.extend(extra_skips)
    final_exclusions, used_ids = account_operations(
        operations,
        exclusions,
        h1,
        purchases,
        raw_n,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
    )
    dev_days, val_days = require_day_counts(operations)
    gross_sd = require_gross_scale(h1)
    entry_gap, lookback_max = entry_audit(priced_rows, books, sessions)
    causality = run_price_causality(
        priced_rows,
        books,
        sessions,
        operations,
        purchases,
        fronts=fronts,
        contracts=contracts,
    )
    h1_summary, reports, dev_trades, val_trades = h1_windows(h1, dev_days, val_days)
    history = build_coverage(operations, fronts, contracts)
    benchmark, excess_rows = match_benchmark(
        h1,
        dev_days,
        val_days,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    secondary, secondary_inputs, names = run_secondaries(
        covers,
        purchases,
        h1,
        dev_trades,
        dev_days,
        history=history,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    placebo = run_placebo(
        h1,
        purchases,
        operations,
        books=books,
        sessions=sessions,
        fronts=fronts,
        contracts=contracts,
        costs=costs,
    )
    path_rows = [
        (trade, purchase, symbol_f, symbol_g, entry_f, entry_g)
        for trade, (purchase, symbol_f, symbol_g, entry_f, entry_g) in zip(
            h1, priced_rows, strict=True
        )
    ]
    paths = path_grid(path_rows, books, sessions)
    dsr, dsr_observed = sharpe_reports(dev_trades, dev_days, secondary_inputs)
    kill = decide_kill(h1_summary, benchmark)
    results = assemble_results(
        h1_summary=h1_summary,
        benchmark=benchmark,
        reports=reports,
        placebo=placebo,
        paths=paths,
        secondary=secondary,
        kill=kill,
        dsr=dsr,
        dsr_observed=dsr_observed,
        causality=causality,
        final_exclusions=final_exclusions,
        skips=skips,
        h1=h1,
        raw_n=raw_n,
        operations=operations,
        used_ids=used_ids,
        dev_days=dev_days,
        val_days=val_days,
        gross_sd=gross_sd,
        entry_gap=entry_gap,
        lookback_max=lookback_max,
    )
    write_trials(
        results,
        dev_trades=dev_trades,
        val_trades=val_trades,
        dev_days=dev_days,
        val_days=val_days,
        excess_rows=excess_rows,
        secondary_inputs=secondary_inputs,
        names=names,
    )
    figure = write_path_figure(paths)
    if figure is not None:
        results["path_figure"] = figure
        (HERE / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    dev_block = h1_summary["development"]
    val_block = h1_summary["validation"]
    print(
        "DONE",
        "verdict",
        kill["verdict"],
        "dev_net",
        _field(dev_block, "mean_net_bp_per_pair"),
        "dev_t",
        _field(dev_block, "nw_t_daily_net"),
        "val_net",
        _field(val_block, "mean_net_bp_per_pair"),
        flush=True,
    )
