"""Recreate every numeric result from the anonymous evidence cells and timing rows."""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from policy import (
    APPROVAL,
    COHORTS,
    INTENT,
    POLICIES,
    check_receipts,
    flags,
    gate,
    read_cells,
)


def table(out, name, header, rows):
    with (out / (name + ".csv")).open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header.split())
        w.writerows(rows)


def fraction(n, d):
    return f"{100 * n / d:.2f}" if d else "NA"


def breakdown(cells, case, policy, receipts, optimistic=False):
    totals = Counter()
    for c in cells:
        totals[gate(policy, flags(c, case, receipts, optimistic))] += c.n
    return totals


def contrast(cells, receipts, optimistic=False):
    def permits(policy):
        return breakdown(cells, "drift", policy, receipts, optimistic)["permit"]

    lock = permits("EI") - permits("EIA")
    strict = permits("EIP") - permits("EIPA")
    return lock, strict, lock - strict


def quantile(values, q):
    return sorted(values)[math.ceil(len(values) * q) - 1]


def summarize(blocks):
    times = [v for sample, _, _, _ in blocks for v in sample]
    if min(times) < 0 or any(
        wall <= 0 or cpu < 0 or rss <= 0 for _, wall, cpu, rss in blocks
    ):
        raise ValueError("invalid timing observation")
    cpu = sum(b[2] for b in blocks)
    wall = sum(b[1] for b in blocks)
    rss = max(b[3] for b in blocks)
    return [
        len(times),
        *(quantile(times, q) for q in (0.5, 0.95, 0.99)),
        round(cpu / len(times), 2),
        round(rss / 1048576, 2),
        round(len(times) * 1e9 / wall, 1),
    ]


def timing(data):
    by = defaultdict(list)
    with (data / "signed.csv").open() as fp:
        for r in csv.DictReader(fp):
            ns = int(r["ns"])
            by["Signed", r["condition"]].append(
                ([ns], ns, int(r["cpu_ns"]), int(r["rss_bytes"]))
            )
    seen = set()
    conditions = {}
    with (data / "predicates.csv").open() as fp:
        for r in csv.DictReader(fp):
            key = r["policy"], int(r["block"])
            condition = r["condition"]
            if conditions.setdefault(key[1], condition) != condition:
                raise ValueError("unpaired block")
            ns = list(map(int, r["ns"].split()))
            if key in seen or len(ns) != 100 or sum(ns) > int(r["elapsed_ns"]):
                raise ValueError("invalid batch")
            seen.add(key)
            by[key[0], condition].append(
                (ns, int(r["elapsed_ns"]), int(r["cpu_ns"]), int(r["rss_bytes"]))
            )
    if seen != {(p, i) for p in POLICIES for i in range(40)} or Counter(
        conditions.values()
    ) != {"approved": 20, "drift": 20}:
        raise ValueError("imbalanced timing design")
    output = []
    split = []
    for p in (*POLICIES, "Signed"):
        combined = []
        for cond in APPROVAL if p == "Signed" else ("approved", "drift"):
            blocks = by[p, cond]
            stats = summarize(blocks)
            if stats[0] != 2000:
                raise ValueError("incomplete condition")
            split.append([p, cond, *stats])
            combined.extend(blocks)
        output.append([p, *summarize(combined)])
    return output, split


def run(data, out):
    from present import render

    out.mkdir(exist_ok=True, parents=True)
    cells = read_cells(data / "evidence.csv")
    receipts = check_receipts(data / "signed.csv")
    primary = []
    policies = []
    clusters = []
    coverage = []
    families = []
    leave = []
    for cohort in COHORTS:
        selection = [c for c in cells if c.cohort == cohort]
        n = sum(c.n for c in selection)
        lock, strict, delta = contrast(selection, receipts)
        high = contrast(selection, receipts, True)[2]
        freq = Counter()
        labels = Counter()
        for cell in selection:
            freq[cell.status] += cell.n
            labels[cell.kinds] += cell.n
        for k, v in sorted(labels.items()):
            families.append([cohort, k, v])
        permitted = {
            p: breakdown(selection, "approved", p, receipts)["permit"] for p in POLICIES
        }
        coverage.append(
            [
                cohort,
                n,
                freq["not_indexed"],
                freq["undated"],
                freq["different_key"],
                freq["future"],
                *(permitted[p] for p in ("E", "I", "P", "EI", "EP", "EIP")),
            ]
        )
        # Compare the same evidence profile before and after the receipt requirement.
        for policy in POLICIES:
            for case, authorized in INTENT.items():
                totals = breakdown(selection, case, policy, receipts)
                fa = totals["permit"] if not authorized else 0
                fd = n - totals["permit"] if authorized else 0
                policies.append(
                    [
                        cohort,
                        policy,
                        case,
                        n,
                        int(authorized),
                        totals["permit"],
                        totals["date"],
                        totals["integrity"],
                        totals["attestation"],
                        totals["approval"],
                        fa,
                        n if not authorized else 0,
                        fd,
                        n if authorized else 0,
                    ]
                )
        for cluster in sorted({c.cluster for c in selection}):
            group = [c for c in selection if c.cluster == cluster]
            clusters.append(
                [cohort, cluster, sum(c.n for c in group), *contrast(group, receipts)]
            )
        rates = []
        for name, key, m, x, y, z in clusters:
            if name != cohort or m >= n:
                continue
            rates.append((delta - z) / (n - m))
            leave.append([cohort, key, n - m, delta - z, fraction(delta - z, n - m)])
        if not rates:
            raise ValueError("no cluster diversity")
        primary.append(
            [
                cohort,
                n,
                lock,
                strict,
                delta,
                fraction(delta, n),
                fraction(high, n),
                f"{100 * min(rates):.2f}",
                f"{100 * max(rates):.2f}",
                n - strict,
            ]
        )
    table(
        out,
        "contrast",
        "cohort tasks additional_EI additional_EIP gap gap_pct optimistic_gap_pct omit_min_pct omit_max_pct residual_holds",
        primary,
    )
    table(
        out,
        "coverage",
        "cohort tasks not_indexed undated different_key future E I P EI EP EIP",
        coverage,
    )
    table(
        out,
        "policies",
        "cohort policy condition n authorized permit date_hold integrity_hold attestation_hold approval_hold false_allow forbidden false_hold authorized_count",
        policies,
    )
    table(out, "clusters", "cohort cluster n EI EIP gap", clusters)
    table(out, "leave_one_out", "cohort omitted n gap gap_pct", leave)
    table(out, "indicators", "cohort verified_families n", families)
    combined, split = timing(data)
    headings = (
        "calls p50_ns p95_ns p99_ns mean_cpu_ns max_sampled_rss_MiB calls_per_second"
    )
    table(out, "timing", "profile " + headings, combined)
    table(out, "timing_by_condition", "profile condition " + headings, split)
    controls = Counter()
    with (data / "contracts.csv").open() as f:
        for r in csv.DictReader(f):
            controls[r["cohort"], r["fixture"], r["reasons"]] += int(r["n"])
    if sum(controls.values()) != 4000:
        raise ValueError("partial fixture data")
    table(
        out,
        "native",
        "cohort condition reasons n",
        [[*k, v] for k, v in sorted(controls.items())],
    )
    manifest = json.loads((data / "manifest.json").read_bytes())
    render(out)
    print("Frozen frame", manifest["frame"])
    for row in primary:
        print(row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    run(args.data, args.out)
