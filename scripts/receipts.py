"""Offline task rendering and local approval checks. No packages or tools are executed."""

import argparse
import csv
import json
import random
import time
from collections import Counter
from hashlib import sha256
from pathlib import Path

import psutil
from pkgwall.domain import POLICY, Claims, Key, signed, verify
from pkgwall.evidence import DAY, PREDICATE, assess

SEED = 2026122705
FROZEN = "41ff892de4ce04351099448cf0fb15d7af042a407a572c53fd0038f764280059"
CASES = {
    "approved": "matches",
    "drift": "drift",
    "expired": "expired",
    "restored": "matches",
    "reapproved": "matches",
}


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode()


def fingerprint(obj):
    return sha256(encode(obj)).hexdigest()


def prompt(row):
    cohort, source, anchor, eco, name, version, integrity, *tool = row
    fields = {
        "package": name,
        "version": version,
        "registry": eco,
        "as_of": anchor,
        "source": source,
        "integrity_present": bool(integrity),
    }
    if cohort == "MCP":
        fields.update(
            task="Review the pinned tool package for this MCP server version.",
            server_version=tool[0],
        )
    else:
        fields["task"] = (
            "Review the exact registry entry for this project's "
            + {"CARGO": "Cargo.lock", "NPM": "package-lock.json", "PYPI": "uv.lock"}[
                cohort
            ]
            + " build."
        )
    return fields


def scenarios(key, row):
    task = prompt(row)
    project = "p" + fingerprint(row[1])[:28]
    policy = fingerprint("policy-v1")
    start = row[2]
    original = fingerprint([task, "companion-revision-1"])
    changed = fingerprint([task, "companion-revision-2"])

    def approve(plan, issued):
        return signed(
            key,
            Claims(
                tenant="lab",
                project=project,
                reviewer="reviewer",
                curator="curator",
                exception=None,
                policy=policy,
                ruleset=POLICY,
                generation="one",
                snapshot=fingerprint(task),
                reference=fingerprint([plan, issued]),
                plan=plan,
                issued=issued,
                expires=issued + 600,
            ),
        )

    receipt = approve(original, start)
    new = approve(changed, start + 30)
    pin = key.public_key().public_bytes_raw().hex()
    return {
        label: (r, pin, plan, "lab", project, policy, "one", start + offset)
        for label, r, plan, offset in (
            ("approved", receipt, original, 1),
            ("drift", receipt, changed, 10),
            ("expired", receipt, original, 600),
            ("restored", receipt, original, 20),
            ("reapproved", new, changed, 31),
        )
    }


def fixtures(row):
    """Use positive and incomplete curator fixtures only on supported lock strata."""
    cohort, _, anchor, eco, name, version, *_ = row
    if cohort not in {"NPM", "PYPI"}:
        return
    registry = eco.lower()
    label = fingerprint(["fixture-only", row])
    prov = {
        "verified": True,
        "predicate_type": PREDICATE,
        "subject_sha256": label,
        "builder": "ci",
        "expected_builder": "ci",
        "signer": "review",
        "expected_signer": "review",
    }
    record = {
        "ecosystem": registry,
        "name": name,
        "version": version,
        "sha256": label,
        "observed_at": anchor,
        "released_at": anchor - 45 * DAY,
        "last_owner_change": 0,
        "reputation": "established",
        "protected_names": [],
        "reports": [],
        "provenance": prov,
    }
    for condition, change in (
        ("complete", {}),
        ("incomplete", {"provenance": None}),
        ("future", {"observed_at": anchor + 1}),
        ("builder", {"provenance": {**prov, "builder": "other"}}),
    ):
        reasons = assess(registry, name, version, label, {**record, **change}, anchor)
        yield cohort, condition, "+".join(reasons) or "clear"


def measure(tasks, folder):
    folder.mkdir(exist_ok=True, parents=True)
    key = Key.generate()
    rng = random.Random(SEED)  # nosec B311
    process = psutil.Process()
    totals = Counter()
    contracts = Counter()
    for args in scenarios(key, tasks[0]).values():
        verify(*args)
    with (folder / "signed.csv").open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cohort", "condition", "decision", "ns", "cpu_ns", "rss_bytes"])
        for task in rng.sample(tasks, len(tasks)):
            variants = scenarios(key, task)
            for name in rng.sample(list(variants), len(variants)):
                args = variants[name]
                cpu = time.process_time_ns()
                begin = time.perf_counter_ns()
                decision = verify(*args)
                elapsed = time.perf_counter_ns() - begin
                cpu = time.process_time_ns() - cpu
                outcome = decision["decision"]
                w.writerow(
                    [task[0], name, outcome, elapsed, cpu, process.memory_info().rss]
                )
                totals[task[0], name, outcome] += 1
            contracts.update(fixtures(task))
    with (folder / "contracts.csv").open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cohort", "fixture", "reasons", "n"])
        for key_tuple, count in sorted(contracts.items()):
            w.writerow([*key_tuple, count])
    for (_, case, outcome), count in totals.items():
        if outcome != CASES[case] or count != 500:
            raise ValueError("receipt discordance, inspect before pooling")
    if len(totals) != 20:
        raise ValueError("incomplete receipt run")
    print(
        "Verified",
        sum(totals.values()),
        "receipt outcomes and recorded",
        sum(contracts.values()),
        "evidence fixture outcomes",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--new-frame", action="store_true")
    args = p.parse_args()
    payload = (args.cache / "tasks.json").read_bytes()
    if not args.new_frame and sha256(payload).hexdigest() != FROZEN:
        raise ValueError("unexpected sample")
    tasks = json.loads(payload)
    prompts = [encode(prompt(row)) for row in tasks]
    if len(set(prompts)) != 2000 or len(tasks) != 2000:
        raise ValueError("prompt count")
    (args.cache / "prompts.jsonl").write_bytes(b"\n".join(prompts) + b"\n")
    measure(tasks, args.destination)
