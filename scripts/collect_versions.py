"""Read only public version metadata for the frozen list. Cache outside the release."""

import argparse
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote

from collect_frame import digest, epoch, fetch, identity, serialize
from packaging.version import Version


def observe(row, cache):
    eco, name, version = row[3:6]
    if identity(eco, name, version) != (name, version):
        raise ValueError("invalid input key")
    request_id = digest(serialize([eco, name, version]))
    path = cache / (request_id + ".raw")
    miss = path.with_suffix(".miss")
    url = "https://api.deps.dev/v3/systems/{}/packages/{}/versions/{}".format(
        eco, quote(name, safe=""), quote(version, safe="")
    )
    if not miss.exists():
        try:
            raw = fetch(url, path)
        except HTTPError as exc:
            if exc.code != 404:
                raise
            miss.write_bytes(
                serialize(
                    {
                        "status": 404,
                        "utc": datetime.now(UTC).isoformat(),
                        "urlhash": digest(url.encode()),
                    }
                )
            )
    if miss.exists():
        return {
            "status": "not_indexed",
            "stamp": json.loads(miss.read_bytes())["utc"],
            "published": None,
            "indicators": [],
        }
    record = json.loads(raw)
    key = record["versionKey"]
    pair = identity(eco, key["name"], key["version"])
    matched = (
        key["system"] == eco
        and pair
        and pair[0] == name
        and (
            Version(pair[1]) == Version(version)
            if eco == "PYPI"
            else pair[1] == version
        )
    )
    indicators = set()
    if matched:
        for item in record.get("attestations", []) or []:
            if item.get("verified") is True:
                indicators.add(item.get("type") or "unspecified")
        for item in record.get("slsaProvenances", []) or []:
            if item.get("verified") is True:
                indicators.add("slsa-list")
    stamp = json.loads(path.with_suffix(".meta").read_bytes())["utc"]
    published = (
        epoch(record["publishedAt"]) if matched and record.get("publishedAt") else None
    )
    status = (
        "different_key"
        if not matched
        else "undated"
        if published is None
        else "future"
        if published > row[2]
        else "available"
    )
    return {
        "status": status,
        "stamp": stamp,
        "published": published,
        "indicators": sorted(indicators),
    }


def main(cache, limit):
    tasks = json.loads((cache / "tasks.json").read_bytes())
    if len(tasks) != 2000 or len({tuple(t[3:5]) for t in tasks}) != 2000:
        raise ValueError("unfrozen frame or duplicate identity")
    versions = cache / "versions"
    versions.mkdir(exist_ok=True)
    findings = []
    counts = Counter()
    for i, row in enumerate(tasks[:limit]):
        result = observe(row, versions)
        findings.append(result)
        counts[result["status"]] += 1
        if (i + 1) % 25 == 0 or i + 1 == limit:
            print(i + 1, counts, flush=True)
        if (i + 1) % 250 == 0 and counts["different_key"] > 0.2 * (i + 1):
            raise ValueError("review identity mapping before continuing")
    if limit == len(tasks):
        (cache / "observations.json").write_bytes(serialize(findings))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("--limit", type=int, default=2000)
    args = p.parse_args()
    main(args.cache, args.limit)
