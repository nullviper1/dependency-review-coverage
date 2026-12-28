"""Derive anonymous sufficient statistics after the last exact lookup finishes."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from collect_frame import digest, epoch, identity, serialize
from packaging.version import Version

TYPES = {
    "https://docs.pypi.org/attestations/publish/v1": "publish",
    "https://slsa.dev/provenance/v0.2": "slsa02",
    "https://slsa.dev/provenance/v1": "slsa1",
    "slsa-list": "legacy",
}


def audit(task, observed, cache):
    # Reconstruct membership directly from raw response fields.
    eco, name, version = task[3:6]
    url_id = digest(serialize([eco, name, version]))
    file = cache / "versions" / (url_id + ".raw")
    missing = file.with_suffix(".miss")
    if missing.exists():
        if (
            file.exists()
            or observed["status"] != "not_indexed"
            or observed["indicators"]
            or json.loads(missing.read_bytes())["status"] != 404
        ):
            raise ValueError("inconsistent negative lookup")
        return digest(missing.read_bytes())
    raw = file.read_bytes()
    meta = json.loads(file.with_suffix(".meta").read_bytes())
    if digest(raw) != meta["sha256"] or meta["utc"] != observed["stamp"]:
        raise ValueError("input mismatch")
    rec = json.loads(raw)
    key = rec["versionKey"]
    package = identity(eco, key["name"], key["version"])
    matches = False
    if package and key["system"] == eco and package[0] == name:
        matches = (
            Version(package[1]) == Version(version)
            if eco == "PYPI"
            else package[1] == version
        )
    if matches:
        stamp = epoch(rec["publishedAt"]) if rec.get("publishedAt") else None
        expected = (
            "undated"
            if stamp is None
            else ("available" if stamp <= task[2] else "future")
        )
        flags = {
            entry.get("type") or "unspecified"
            for entry in rec.get("attestations") or []
            if entry.get("verified") is True
        }
        if any(
            entry.get("verified") is True for entry in rec.get("slsaProvenances") or []
        ):
            flags.add("slsa-list")
    else:
        stamp, expected, flags = None, "different_key", set()
    if (observed["published"], observed["status"], set(observed["indicators"])) != (
        stamp,
        expected,
        flags,
    ):
        raise ValueError("derived data mismatch")
    return meta["sha256"]


def collapse(tasks, observations):
    if len(tasks) != 2000 or len({tuple(t[3:5]) for t in tasks}) != len(tasks):
        raise ValueError("expected 2000 unique package names within registry")
    if len({r[1] for r in tasks if r[0] == "MCP"}) != 500:
        raise ValueError("MCP identities")
    # Sequential cluster codes, only their within-cluster membership matters.
    namespaces = {}
    counts = Counter()
    for row, record in zip(tasks, observations, strict=True):
        cohort, source, _, eco, _, _, flag, *_ = row
        if cohort == "MCP":
            group = namespaces.setdefault(
                source.split("/", 1)[0], f"m{len(namespaces) + 1:03d}"
            )
        else:
            group = source
        kinds = (
            "+".join(sorted({TYPES.get(t, "other") for t in record["indicators"]}))
            or "none"
        )
        counts[(cohort, group, eco, record["status"], flag, kinds)] += 1
    return counts


def run(folder, out):
    task_bytes = (folder / "tasks.json").read_bytes()
    tasks = json.loads(task_bytes)
    obs = json.loads((folder / "observations.json").read_bytes())
    versions = [audit(t, r, folder) for t, r in zip(tasks, obs, strict=True)]
    counts = collapse(tasks, obs)
    provenance = {
        "algorithm": "sha256",
        "frame": digest(task_bytes),
        "version_responses": digest(serialize(versions)),
        "frame_responses": digest(
            serialize(
                [
                    json.loads(f.read_bytes())["sha256"]
                    for f in sorted(folder.glob("*.meta"))
                ]
            )
        ),
        "lookups_by_utc_day": dict(Counter(r["stamp"][:10] for r in obs)),
        "first_lookup": min(r["stamp"] for r in obs),
        "last_lookup": max(r["stamp"] for r in obs),
        "frame_counts": json.loads((folder / "counts.json").read_bytes()),
    }
    out.mkdir(parents=True, exist_ok=True)
    with (out / "evidence.csv").open("x", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            ["cohort", "cluster", "registry", "status", "integrity", "kinds", "n"]
        )
        for cell, n in sorted(counts.items()):
            w.writerow([*cell, n])
    (out / "manifest.json").write_bytes(
        (json.dumps(provenance, sort_keys=True, indent=2) + "\n").encode()
    )
    print(len(counts), "anonymous cells for", sum(counts.values()), "prompts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.cache, args.output)
