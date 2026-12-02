"""Read sealed Markdown policies, amendments and protected windows."""

import re
import tomllib
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Self

from _inputs import (
    PLACEHOLDER,
    digest,
    filled,
    finite,
    identifier,
    identifiers,
    items,
    mapping,
    positive_int,
    sha256,
)

_FIELDS = {
    "": "hypothesis mechanism evidence expectation intended_use",
    "data": "snapshot reader calendar exposure_history",
    "rule": "universe feature eligibility clock entry exit target units gaps calibration",
    "windows": "footprint",
    "costs": "decision stress size_convention",
    "inference": "primary_metric power minimum_sample secondary_family placebo robustness "
    "multiplicity",
}
GATE_DEFAULTS = {
    "development_net_floor": 0.0,
    "development_min_net_t": 2.5,
    "validation_net_floor": 0.0,
    "holdout_net_floor": 0.0,
    "holdout_min_net_t": 1.5,
}
PROTECTED_KEYS = ("holdout", "holdout_forward")
OPERATORS = {">", ">=", "<", "<=", "=="}
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INSTANT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)")
_AMENDMENTS = re.compile(r"^##[ \t]+Amendments[ \t]*$", re.MULTILINE)
_DATED_ENTRY = re.compile(
    r"^(?:###[ \t]+(?:Amendment \d+[ \t]*[—:-][ \t]*)?|\*\*)"
    r"(\d{4}-\d{2}-\d{2})[ \t]*[—:,-][ \t]*(\S.*)$",
    re.MULTILINE,
)
_TOML_FENCE = re.compile(r"^```toml[ \t]*\r?\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
_RESULTS_HEADING = re.compile(
    r"^#{1,6}\s+(?:\d+\.\s*)?(?:results|final|holdout results?)\b", re.MULTILINE | re.IGNORECASE
)
_MEASURED_T = re.compile(r"(?i)\b(?:t(?:[- ]stat(?:istic)?)?)\s*=\s*[+-]?(?:\d|\.\d)")


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    start: datetime
    end: datetime

    def intersects(self, other: Self) -> bool:
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True, kw_only=True)
class Registration:
    policy: dict[str, object]
    sha: str
    original_sha: str
    windows: dict[str, Window]
    active_window: str
    gates: dict[str, dict[str, float]]
    kills: list[dict[str, object]]
    families: list[str]
    variant_cap: int
    total_cap: int
    selection: dict[str, str]


def calendar_date(value: object, label: str) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str) and _DATE.fullmatch(value):
        return date.fromisoformat(value)
    raise ValueError(f"{label} needs a real calendar date")


def instant(value: object, label: str) -> datetime:
    if isinstance(value, datetime) and value.utcoffset() == timedelta(0):
        return value.astimezone(UTC)
    if isinstance(value, str) and _INSTANT.fullmatch(value):
        return datetime.fromisoformat(value)
    raise ValueError(f"{label} needs an explicit UTC instant")


def interval(value: object, label: str) -> Window:
    bounds = items(value, label)
    if len(bounds) != 2:
        raise ValueError(f"{label} needs two bounds")
    first, last = bounds
    if type(first) is date or (isinstance(first, str) and _DATE.fullmatch(first)):
        start = datetime.combine(calendar_date(first, label), time.min, UTC)
        end = datetime.combine(calendar_date(last, label) + timedelta(days=1), time.min, UTC)
    else:
        start, end = (instant(bound, label) for bound in bounds)
    if start >= end:
        raise ValueError(f"{label} must have a positive duration")
    return Window(start=start, end=end)


def exposed_windows(value: object) -> list[Window]:
    seen = items(value, "windows.seen")
    if seen and not isinstance(seen[0], list):
        seen = [seen]
    return [interval(pair, "seen interval") for pair in seen]


def split_windows(policy: dict[str, object]) -> tuple[dict[str, Window], str]:
    protected = [key for key in PROTECTED_KEYS if key in policy]
    if not protected:
        raise ValueError("register a holdout or holdout_forward window")
    active = policy.get("protected_window", protected[0] if len(protected) == 1 else None)
    if not isinstance(active, str) or active not in protected:
        raise ValueError("choose one registered protected_window for this study")
    windows = {
        key: interval(policy.get(key), f"windows.{key}")
        for key in ("development", "validation", *protected)
    }
    development, validation = (windows[key] for key in ("development", "validation"))
    if development.end > validation.start or validation.end > windows[active].start:
        raise ValueError(
            "development, validation and the active holdout must be ordered and disjoint"
        )
    for key in protected:
        window = windows[key]
        if window.intersects(development) or window.intersects(validation):
            raise ValueError("a protected window intersects a worker split")
    if len(protected) == 2 and windows[protected[0]].intersects(windows[protected[1]]):
        raise ValueError("protected windows overlap")
    if any(window.intersects(windows[active]) for window in exposed_windows(policy.get("seen"))):
        raise ValueError("a known exposed interval intersects the active holdout")
    return windows, active


def markdown_policy(text: str) -> dict[str, object]:
    blocks = _TOML_FENCE.findall(text)
    if len(blocks) != 1:
        raise ValueError("Markdown requires one fenced TOML policy block")
    return tomllib.loads(blocks[0])


def gate_profile(data: object) -> dict[str, float]:
    overrides = mapping(data, "gate profile")
    if overrides.keys() - GATE_DEFAULTS.keys():
        raise ValueError("unknown gate cutoff")
    return {key: finite(overrides.get(key, default), key) for key, default in GATE_DEFAULTS.items()}


def ordered_kills(value: object) -> list[dict[str, object]]:
    kills = [mapping(row, "kill criterion") for row in items(value, "ordered kills")]
    names = [identifier(row.get("id"), "kill") for row in kills]
    if not kills or len(names) != len(set(names)):
        raise ValueError("register a nonempty ordered kill table with unique IDs")
    for row in kills:
        filled(row.get("evidence"), "kill.evidence")
        if row.get("phase") not in ("qualify", "holdout"):
            raise ValueError("kill.phase must be qualify or holdout")
        if row.get("consequence") not in ("rejected", "watch"):
            raise ValueError("kill.consequence must be rejected or watch")
        predicate = row.get("predicate")
        if predicate == "decay":
            if not 0 <= finite(row.get("limit"), "decay limit") <= 1:
                raise ValueError("decay limit must be a fraction in [0, 1]")
        elif predicate == "threshold":
            comparison(row)
        else:
            raise ValueError("kill predicate must be threshold or decay")
        if "prerequisite" in row:
            comparison(mapping(row["prerequisite"], "kill prerequisite"))
    return kills


def comparison(row: dict[str, object]) -> None:
    identifier(row.get("metric"), "kill metric")
    if not isinstance(row.get("operator"), str) or row["operator"] not in OPERATORS:
        raise ValueError("unknown kill comparison")
    finite(row.get("threshold"), "kill threshold")


def original_policy(text: str, *, markdown: bool) -> dict[str, object]:
    if not markdown:
        return tomllib.loads(text)
    prose = _TOML_FENCE.sub("", text)
    if _RESULTS_HEADING.search(prose) or _MEASURED_T.search(
        re.sub(r"(?im)^##\s+Expectations\b[^#]*", "", prose)
    ):
        raise ValueError("keep measured results out of the frozen original")
    return markdown_policy(text)


def apply_amendments(text: str, registered_on: date, gates: dict[str, dict[str, float]]) -> None:
    entries = list(_DATED_ENTRY.finditer(text))
    if not entries or text[: entries[0].start()].strip():
        raise ValueError("each amendment needs a dated heading and reason")
    for index, entry in enumerate(entries):
        amended_on = calendar_date(entry[1], "amendment")
        if not registered_on <= amended_on <= datetime.now(UTC).date():
            raise ValueError("amendments must follow registration in chronological order")
        registered_on = amended_on
        end = entries[index + 1].start() if index + 1 < len(entries) else len(text)
        body = text[entry.end() : end]
        filled(entry[2].removesuffix("**"), "amendment reason")
        filled(body, "amendment details")
        if re.search(r"(?m)^###\s+", body):
            raise ValueError("each amendment heading needs a real date and reason")
        if not _TOML_FENCE.search(body):
            continue
        changes = markdown_policy(body)
        change_gates = mapping(changes.get("gates"), "amendment gates")
        if changes.keys() != {"gates"} or change_gates.keys() != {"followup"}:
            raise ValueError(
                "amendments may tighten follow-up gates and must preserve the original"
            )
        current = gates["followup"]
        updated = gate_profile({**current, **mapping(change_gates["followup"], "followup")})
        if any(updated[key] < value for key, value in current.items()):
            raise ValueError("an amendment cannot relax a frozen cutoff")
        gates["followup"] = updated


def round2_policy(
    policy: dict[str, object], default_family: str
) -> tuple[list[str], int, int, dict[str, str]]:
    round2 = mapping(policy.get("round2", {}), "round2")
    families = identifiers(round2.get("families", [default_family]), "round2 family")
    cap = positive_int(round2.get("max_variants", 20), "round2.max_variants")
    if not families or (len(families) > 1 and "max_total_variants" not in round2):
        raise ValueError("register a cumulative Round-2 budget for multiple families")
    total = positive_int(round2.get("max_total_variants", cap), "round2.max_total_variants")
    if total < len(families):
        raise ValueError("Round-2 budget must cover every declared family")
    direction = filled(round2.get("direction", "max"), "round2.direction")
    if direction not in ("max", "min"):
        raise ValueError("round2.direction must be max or min")
    metric = identifier(round2.get("metric", "net_t"), "round2 metric")
    selection = {
        "window": "development",
        "direction": direction,
        "metric": metric,
        "tie_break": "variant_id_asc",
    }
    return families, cap, total, selection


def parse_registration(
    raw: bytes, *, markdown: bool, baseline_sha: str | None = None
) -> Registration:
    text = raw.decode("utf-8")
    if PLACEHOLDER.search(text):
        raise ValueError("replace all pre-registration placeholders")
    headers = list(_AMENDMENTS.finditer(text)) if markdown else []
    if len(headers) > 1:
        raise ValueError("append changes under one Amendments heading")
    original = text[: headers[0].start()] if headers else text
    original_sha = sha256(original.encode())
    if (headers or baseline_sha is not None) and original_sha != digest(
        baseline_sha, "original registration"
    ):
        raise ValueError("frozen original registration changed")
    policy = original_policy(original, markdown=markdown)
    for section, fields in _FIELDS.items():
        contents = mapping(policy.get(section), section) if section else policy
        for field in fields.split():
            filled(contents.get(field), f"{section}.{field}".lstrip("."))
    if any(key in policy for key in ("results", "metrics", "development", "validation", "holdout")):
        raise ValueError("keep measured results out of the frozen original")

    registered_on = calendar_date(policy.get("registered_on"), "registered_on")
    if registered_on > datetime.now(UTC).date():
        raise ValueError("registered_on is in the future")
    identifier(policy.get("signal_id"), "signal ID")
    family = identifier(policy.get("family_id"), "family ID")
    if not identifiers(policy.get("researchers"), "researcher"):
        raise ValueError("register the required researcher roster")
    rule = mapping(policy["rule"], "rule")
    if finite(rule.get("latency_seconds"), "rule.latency_seconds") <= 0:
        raise ValueError("latency must be positive")
    costs = mapping(policy["costs"], "costs")
    if costs.get("mode") not in ("public", "private", "proxy"):
        raise ValueError("register a public, private, or proxy decision cost mode")
    inference = mapping(policy["inference"], "inference")
    if not identifiers(inference.get("neighbours"), "neighbour"):
        raise ValueError("register neighbours of the rule or perturbations to its timing")
    if not 0 <= finite(inference.get("min_dsr", 0.95), "minimum DSR") <= 1:
        raise ValueError("minimum DSR must be in [0, 1]")
    audit = mapping(policy.get("audit"), "audit")
    if any(finite(audit.get(key), f"audit.{key}") < 0 for key in ("position", "mark", "pnl")):
        raise ValueError("replay tolerances must be nonnegative")
    windows, active = split_windows(mapping(policy["windows"], "windows"))
    overrides = mapping(policy.get("gates", {}), "gates")
    if overrides.keys() - {"primary", "followup"}:
        raise ValueError("use primary and followup gate profiles")
    gates = {name: gate_profile(overrides.get(name, {})) for name in ("primary", "followup")}
    if headers:
        apply_amendments(text[headers[0].end() :], registered_on, gates)
    families, cap, total, selection = round2_policy(policy, family)
    return Registration(
        policy=policy,
        sha=sha256(raw),
        original_sha=original_sha,
        windows=windows,
        active_window=active,
        gates=gates,
        kills=ordered_kills(policy.get("kills")),
        families=families,
        variant_cap=cap,
        total_cap=total,
        selection=selection,
    )


def registration(path: Path, baseline_sha: str | None, approved_sha: str | None) -> Registration:
    raw = path.read_bytes()
    if approved_sha is not None and sha256(raw) != digest(approved_sha, "registration"):
        raise ValueError("registration differs from the owner's authorized freeze")
    if path.suffix.lower() not in (".md", ".toml"):
        raise ValueError("use a Markdown or TOML registration")
    return parse_registration(raw, markdown=path.suffix.lower() == ".md", baseline_sha=baseline_sha)
