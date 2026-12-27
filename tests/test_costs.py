"""Recalculate resource and throughput columns without the study code."""

import csv
import unittest
from collections import defaultdict
from decimal import Decimal
from pathlib import Path


def read_rows(filename):
    with Path(filename).open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


class CostTests(unittest.TestCase):
    def test_condition_and_mixed_costs(self):
        groups = defaultdict(list)
        for filename in ("data/predicates.csv", "data/signed.csv"):
            for r in read_rows(filename):
                key = r.get("policy", "Signed")
                item = (
                    [int(s) for s in r["ns"].split()],
                    int(r.get("elapsed_ns", r["ns"])),
                    int(r["cpu_ns"]),
                    int(r["rss_bytes"]),
                )
                groups[key, r["condition"]].append(item)
                groups[key, "mix"].append(item)
        for filename in ("results/timing.csv", "results/timing_by_condition.csv"):
            for r in read_rows(filename):
                blocks = groups.pop((r["profile"], r.get("condition", "mix")))
                times = sorted(t for durations, *rest in blocks for t in durations)
                n = len(times)
                self.assertEqual(int(r["calls"]), n)
                if "condition" in r:
                    self.assertEqual(n, 2000)
                for q in (50, 95, 99):
                    self.assertEqual(int(r[f"p{q}_ns"]), times[n * q // 100 - 1])
                elapsed = sum(b[1] for b in blocks)
                cpu = sum(b[2] for b in blocks)
                rss = max(b[3] for b in blocks)
                self.assertLessEqual(
                    abs(Decimal(r["mean_cpu_ns"]) - Decimal(cpu) / n), Decimal("0.005")
                )
                self.assertLessEqual(
                    abs(Decimal(r["max_sampled_rss_MiB"]) - Decimal(rss) / 2**20),
                    Decimal("0.005"),
                )
                self.assertLessEqual(
                    abs(Decimal(r["calls_per_second"]) - Decimal(n * 10**9) / elapsed),
                    Decimal("0.05"),
                )
        self.assertFalse(groups)
