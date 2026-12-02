"""Offline fixtures driven through the same CLI entry points as an operator."""

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]


def cli_command(script, *args):
    return [sys.executable, str(SKILL / "scripts" / f"{script}.py"), *map(str, args)]


def child_env(**extra):
    return {
        **{key: value for key, value in os.environ.items() if key != "PYTHONPATH"},
        "PYTHONDONTWRITEBYTECODE": "1",
        **extra,
    }


def run(script, *args, cwd=REPO, **env):
    return subprocess.run(
        cli_command(script, *args),
        cwd=cwd,
        env=child_env(**env),
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )


def passed(result):
    assert result.returncode == 0, result.stderr + result.stdout
    return json.loads(result.stdout)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def write(path, content):
    path.write_text(content, encoding="utf-8")
    return path


def put_json(path, data):
    return write(path, json.dumps(data, sort_keys=True) + "\n")


def put_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    root: Path
    base: datetime

    @property
    def reg(self):
        return self.root / "registration.md"

    @property
    def held(self):
        return self.root / "candidate-metrics.json"

    def clock(self, hours):
        return (self.base + timedelta(hours=hours)).isoformat(timespec="seconds")

    def day(self, offset):
        return (self.base + timedelta(days=offset)).date().isoformat()

    def registration(self, *, primary="", followup="", window_key="holdout", additions=""):
        template = (SKILL / "assets" / "preregistration.md").read_text(encoding="utf-8")
        replacements = {
            "Signal ID": "synthetic",
            "Question family ID": "synthetic-family",
            "Required lane": "lane-a",
            "Registered data footprint ID": "synthetic-footprint",
            "Registered perturbation ID": "later",
            "public, private or proxy": "proxy",
            "First kill ID": "bad_calendar",
            "Evidence metric ID": "missing_events",
            "Evidence record to consult": "calendar-proof",
        }
        raw = re.sub(
            r"<([^<>]+)>", lambda match: replacements.get(match[1], "Synthetic policy"), template
        )
        for name, text in {
            "latency_seconds": "1",
            "position": "0",
            "mark": "0.001",
            "pnl": "0.0001",
            "threshold": "1",
        }.items():
            raw = raw.replace(f'{name} = "Synthetic policy"', f"{name} = {text}")
        raw = raw.replace('registered_on = "YYYY-MM-DD"', f'registered_on = "{self.day(-1)}"')
        for index, key in enumerate(("development", "validation", "holdout")):
            name = window_key if key == "holdout" else key
            raw = raw.replace(
                f'{key} = ["YYYY-MM-DD", "YYYY-MM-DD"]',
                f'{name} = ["{self.day(index * 2)}", "{self.day(index * 2 + 1)}"]',
            )
        raw = raw.replace(
            "# Fill overrides here if the primary needs study-specific cutoffs.", primary
        )
        raw = raw.replace(
            "# Fill overrides here if the follow-up needs study-specific cutoffs.", followup
        )
        extra_kills = """
[[kills]]
id = "decay"
phase = "qualify"
predicate = "decay"
limit = 0.25
evidence = "decay-proof"
consequence = "watch"

[[kills]]
id = "conditional"
phase = "qualify"
predicate = "threshold"
metric = "bad_sign"
operator = ">="
threshold = 1
evidence = "condition-proof"
consequence = "rejected"
prerequisite = { metric = "condition_count", operator = ">", threshold = 0 }
"""
        raw = raw.replace(
            'consequence = "rejected"\n```',
            f'consequence = "rejected"\n{extra_kills}{additions}\n```',
        )
        write(self.reg, raw + "\n")

    def protocol(self, command, *args, **kwargs):
        return run(
            "protocol", command, self.reg, "--registration-sha256", sha(self.reg), *args, **kwargs
        )

    def footprint(self):
        records = []
        for name, split, hour, marked in (
            ("dev-mark", "development", 1, True),
            ("dev-flat", "development", 2, False),
            ("val-mark", "validation", 49, True),
        ):
            offsets = {
                "feature_start": hour - 0.5,
                "available_at": hour - 0.1,
                "decision_at": hour,
                "entry_at": hour + 0.25,
                "deadline_at": hour + 0.75,
            }
            records.append(
                {
                    "row_id": name,
                    "split": split,
                    **{key: self.clock(t) for key, t in offsets.items()},
                    "exit_bar_start": self.clock(hour + 0.5) if marked else "",
                    "exit_at": self.clock(hour + 0.75) if marked else "",
                    "mark_status": "marked" if marked else "missing",
                    **{
                        f"{prefix}{key}": value if prefix != "exit_" or marked else ""
                        for prefix in ("", "feature_", "entry_", "exit_")
                        for key, value in (
                            ("contract", "front"),
                            ("session", split),
                            ("segment", name),
                        )
                    },
                }
            )
        return records

    def extract(self, *, split="development", rows=None):
        expected = {"development": ["dev-mark", "dev-flat"], "validation": ["val-mark"]}
        if split != "worker":
            expected = {split: expected[split]}
        export = self.root / f"{split}.csv"
        records = (
            rows
            if rows is not None
            else [row for row in self.footprint() if row["split"] in expected]
        )
        put_csv(export, records)
        ids = put_json(self.root / f"{split}-ids.json", expected)
        reader = write(
            self.root / "reader.py",
            "import csv\n"
            "def load(source):\n"
            "    with source.open(newline='') as stream:\n"
            "        return list(csv.DictReader(stream))\n",
        )
        result = self.protocol(
            "extract", export, "--expected-ids", ids, "--reader", reader, "--split", split
        )
        receipt = write(self.root / f"{split}-receipt.json", result.stdout)
        return export, receipt, result

    def round2_args(self):
        export, receipt, result = self.extract()
        assert result.returncode == 0, result.stderr
        scorer = write(self.root / "scorer.py", "METRIC = 'net_t'\n")
        ledger = self.root / "round2-freezes"
        ledger.mkdir(exist_ok=True)
        return (
            "--scorer",
            scorer,
            "--extract",
            export,
            "--extract-receipt",
            receipt,
            "--extract-receipt-sha256",
            sha(receipt),
            "--ledger",
            ledger,
        )

    def bind_scores(self, args, *, trials=None, pick="a", declared=None, **kwargs):
        declaration = declared or SKILL / "assets" / "round2-declaration.json"
        freeze = passed(self.protocol("round2", declaration, *args))
        inventory = (
            trials
            if trials is not None
            else [
                {"id": "b", "status": "failed", "reason": "event sample too small"},
                {"id": "a", "status": "scored", "development_score": 2.5},
            ]
        )
        scores = put_json(
            self.root / "scores.json",
            {
                "freeze_sha256": freeze["freeze_sha256"],
                "trials": inventory,
            },
        )
        picked = put_json(self.root / "pick.json", {"scores_sha256": sha(scores), "pick": pick})
        command_args = (
            declaration,
            *args,
            "--frozen-sha256",
            freeze["freeze_sha256"],
            "--scores",
            scores,
            "--scores-sha256",
            sha(scores),
            "--results",
            picked,
        )
        return self.protocol("round2", *command_args, **kwargs), command_args

    def ref(self, file):
        return {"path": file.relative_to(self.root).as_posix(), "sha256": sha(file)}

    def trade_rows(self):
        marked, missing, _ = self.footprint()
        records = []
        for row, side in ((marked, 1), (missing, 0)):
            records.append(
                {
                    **{key: row[key] for key in ("row_id", "decision_at", "contract", "session")},
                    "eligible": 1,
                    "side": side,
                    "position": side,
                    "entry_at": row["entry_at"] if side else "",
                    "exit_at": row["exit_at"],
                    "entry_mark": 100 if side else "",
                    "exit_mark": 102 if side else "",
                    "cost": 1 if side else 0,
                    "gross": 2 if side else 0,
                    "net": 1 if side else 0,
                }
            )
        return records

    def gate(self, bundle, *args):
        put_json(self.held, bundle)
        return self.protocol(
            "gate",
            self.held,
            "--metrics-sha256",
            sha(self.held),
            "--profile",
            bundle["profile"],
            *args,
        )

    def replay(self, eligible, snapshot_sha, *, original=None, independent=None, extract=None):
        root = self.root
        return self.protocol(
            "replay",
            "--qualification",
            eligible,
            "--qualification-sha256",
            sha(eligible),
            "--snapshot-sha256",
            snapshot_sha,
            "--original",
            original or root / "original.csv",
            "--independent",
            independent or root / "independent.csv",
            "--extract",
            extract or root / "development.csv",
        )


@pytest.fixture
def skill_dir():
    return SKILL


@pytest.fixture
def invoke():
    return run


@pytest.fixture
def process():
    return lambda script, *args, cwd: subprocess.Popen(
        cli_command(script, *args),
        cwd=cwd,
        env=child_env(),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


@pytest.fixture
def study(tmp_path):
    base = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=14)
    instance = Study(root=tmp_path.resolve(), base=base)
    instance.registration()
    return instance


@pytest.fixture
def gate_files(study):
    def build(profile="followup"):
        root = study.root
        selection, _ = study.bind_scores(study.round2_args())
        assert selection.returncode == 0, selection.stderr
        checked_selection = write(root / "selection.json", selection.stdout)
        _, validation, checked_validation = study.extract(split="validation")
        assert checked_validation.returncode == 0, checked_validation.stderr
        draft = write(
            root / "round1-intake.md",
            "Round 1 primary failed. Scope, privacy and quality checked.\n",
        )
        candidate = write(root / "candidate.py", "RULE = 'approved-rule'\n")
        original = put_csv(root / "original.csv", study.trade_rows())
        put_csv(root / "independent.csv", study.trade_rows())
        bundle = {
            "registration_sha256": sha(study.reg),
            "candidate_id": "selected",
            "candidate_sha256": sha(candidate),
            "candidate": study.ref(candidate),
            "profile": profile,
            "development_extract": study.ref(root / "development-receipt.json"),
            "validation_extract": study.ref(validation),
            "development_ledger": study.ref(original),
            "development": {"net_mean": 0.5, "net_t": 2.5},
            "validation": {"net_mean": 0.25},
            "evidence": {},
        }
        record = study.ref(write(root / "checked.md", "Synthetic reviewed evidence and inputs.\n"))
        trials = [
            {
                "id": "r1",
                "stage": "round1",
                "researcher": "lane-a",
                "hypothesis": "parent",
                "status": "scored",
                "p_value": 0.32,
                "sharpe": -0.04,
            },
            {
                "id": "variant-a",
                "stage": "round2",
                "researcher": "lane-a",
                "variant_id": "a",
                "hypothesis": "synthetic-rule",
                "status": "scored",
                "p_value": 0.02,
                "sharpe": 0.12,
            },
            {
                "id": "variant-b",
                "stage": "round2",
                "researcher": "lane-a",
                "variant_id": "b",
                "hypothesis": "low-sample",
                "status": "failed",
                "reason": "event sample too small",
            },
            {
                "id": "audit-copy",
                "stage": "audit",
                "hypothesis": "synthetic-rule",
                "status": "replay",
            },
        ]
        evidence = {
            name: {"status": "pass", "record": record}
            for name in ("causality", "timing", "costs", "calendar", "quality", "robustness")
        }
        evidence |= {
            "rounds": {
                "round1": {"lane-a": study.ref(draft)},
                "round2": {"lane-a": study.ref(checked_selection)},
            },
            "multiplicity": {
                "trial_ledger": study.ref(put_json(root / "trial-ledger.json", trials)),
                "record": study.ref(
                    put_json(
                        root / "registered-multiplicity.json",
                        {
                            "estimator": "Synthetic policy",
                            "raw_p_values": {"r1": 0.32, "variant-a": 0.02},
                            "per_period_sharpes": {"r1": -0.04, "variant-a": 0.12},
                            "holm": {"r1": 0.32, "variant-a": 0.04},
                            "dsr": 0.97,
                            "dsr_trial_count": 3,
                        },
                    )
                ),
            },
            "neighbourhood": {"net_by_neighbour": {"later": 0.2}},
            "bad_calendar": {
                "source": "calendar-proof",
                "record": record,
                "values": {"missing_events": 0},
            },
            "decay": {"source": "decay-proof", "record": record, "values": {"baseline": 0}},
            "conditional": {
                "source": "condition-proof",
                "record": record,
                "values": {"condition_count": 0},
            },
        }
        for name, body in evidence.items():
            receipt = put_json(
                root / f"{name}.json",
                {
                    **{
                        key: bundle[key]
                        for key in ("candidate_id", "candidate_sha256", "registration_sha256")
                    },
                    "check": name,
                    **body,
                },
            )
            bundle["evidence"][name] = study.ref(receipt)
        return bundle

    return build


@pytest.fixture
def holdout_files(study, gate_files):
    def build(
        *,
        crash=False,
        result_t=1.5,
        window_key="holdout",
        profile="followup",
        primary="",
        registry_state="unused",
    ):
        study.registration(window_key=window_key, primary=primary)
        bundle = gate_files(profile)
        root = study.root
        approval_run = study.gate(bundle)
        assert approval_run.returncode == 0, approval_run.stderr + approval_run.stdout
        approval = write(root / "qualification.json", approval_run.stdout)
        vault = root / "custody"
        vault.mkdir()
        hidden = root / "protected-fixture"
        hidden.mkdir()
        source_file = write(hidden / "observation.txt", "2\n")
        files = root / "snapshot-tree"
        files.mkdir()
        (files / "sandbox").mkdir()
        candidate = files / "candidate.py"
        candidate.write_bytes((root / "candidate.py").read_bytes())
        dependency = write(
            files / "calculator.py",
            f"""def net(observation):
    return {{"net_mean": observation / 8, "net_t": float({str(result_t)!r})}}
""",
        )
        runner = write(
            files / "execute.py",
            """import json
import os
from pathlib import Path
from calculator import net
from candidate import RULE

assert RULE == "approved-rule"
assert Path.cwd().name == "sandbox"
assert "FLEET_TEST_LEAK" not in os.environ
protected = Path(os.environ["FLEET_PROTECTED_ROOT"])
output = Path(os.environ["FLEET_OUTPUT_DIR"])
entry = output / "one-read"
with entry.open("x") as marker:
    marker.write("runner entered")
observation = int((protected / "observation.txt").read_text())
"""
            + (
                "os._exit(9)\n"
                if crash
                else '(output / "result.json").write_text(json.dumps(net(observation)))\n'
            ),
        )
        template = (SKILL / "assets" / "snapshot.toml").read_text()
        for key, value in {
            "<Dedicated safe source directory>": files.name,
            "<Relative Python runner>": runner.name,
            "<Relative candidate bytes>": candidate.name,
            "<Relative imported dependency>": dependency.name,
            "<Digest of the approved underlying interpreter>": sha(Path(sys.executable)),
            'workdir = "."': 'workdir = "sandbox"',
        }.items():
            template = template.replace(key, value)
        for file in (runner, candidate, dependency):
            template = template.replace("<SHA-256>", sha(file), 1)
        manifest = write(root / "snapshot.toml", template)
        snapshot = passed(run("holdout_once", "snapshot", manifest))["snapshot_sha256"]
        replay = study.replay(approval, snapshot)
        assert replay.returncode == 0, replay.stderr
        replay_file = write(root / "replay.json", replay.stdout)
        # Put the bundle in a dedicated private plan directory, separate from protected bytes.
        plan_root = root / "plan"
        plan_root.mkdir()
        for to_copy in (study.reg, approval, replay_file, manifest):
            (plan_root / to_copy.name).write_bytes(to_copy.read_bytes())
        dest_tree = plan_root / files.name
        dest_tree.mkdir()
        (dest_tree / "sandbox").mkdir()
        for file in (runner, candidate, dependency):
            (dest_tree / file.name).write_bytes(file.read_bytes())
        registry = write(
            plan_root / "registry.toml",
            f"""[synthetic-window]
state = "{registry_state}"
family_id = "synthetic-family"
footprint = "synthetic-footprint"
protected_window = "{window_key}"
{window_key} = ["{study.day(4)}", "{study.day(5)}"]
seen = []
""",
        )
        template = (SKILL / "assets" / "holdout-plan.md").read_text(encoding="utf-8")
        data = {
            "Canonical custody ID": "synthetic-window",
            "Absolute shared claim directory": vault.as_posix(),
            "Absolute protected mount": hidden.as_posix(),
            "primary or followup": profile,
            "Relative path to Markdown registration": study.reg.name,
            "Authorized registration digest": sha(study.reg),
            "Original registration digest": sha(study.reg),
            "Relative path to custody registry": registry.name,
            "Approved registry digest": sha(registry),
            "Relative path to the snapshot manifest": manifest.name,
            "Verified snapshot digest": snapshot,
            "Relative path to eligibility receipt": approval.name,
            "Approved qualification digest": sha(approval),
            "Relative path to blind replay receipt": replay_file.name,
            "Approved replay digest": sha(replay_file),
            "Relative input name": source_file.name,
            "Trusted inventory digest": sha(source_file),
        }
        plan = write(
            plan_root / "HOLDOUT.md",
            re.sub(
                r"<([^<>]+)>",
                lambda match: data.get(match[1], "Synthetic plan policy"),
                template,
            ),
        )
        return {
            "plan": plan,
            "registry": registry,
            "vault": vault,
            "protected": source_file,
            "claim": vault / "synthetic-window.jsonl",
            "output": vault / "synthetic-window.output",
            "snapshot": dest_tree,
            "bundle": bundle,
            "data": data,
        }

    return build
