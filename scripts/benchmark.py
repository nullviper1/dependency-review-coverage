"""Optional live predicate measurements. Signed receipt timings use receipts.py."""

import argparse
import csv
import random
import time
from pathlib import Path

import psutil
from policy import POLICIES, check_receipts, flags, gate, read_cells


def run(data, output):
    cells = read_cells(data / "evidence.csv")
    receipts = check_receipts(data / "signed.csv")
    rng = random.Random(2026122705)  # nosec B311
    batches = []
    for condition in ("approved", "drift"):
        examples = [
            flags(cell, condition, receipts) for cell in cells for _ in range(cell.n)
        ]
        rng.shuffle(examples)
        for policy in POLICIES:
            for evidence in examples[:100]:
                gate(policy, evidence)
        for i in range(0, len(examples), 100):
            batches.append((condition, examples[i : i + 100]))
    rng.shuffle(batches)
    process = psutil.Process()
    with output.open("x", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(
            ["block", "condition", "policy", "cpu_ns", "rss_bytes", "elapsed_ns", "ns"]
        )
        for block, (condition, batch) in enumerate(batches):
            for name in rng.sample(POLICIES, len(POLICIES)):
                times = []
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                for case in batch:
                    t = time.perf_counter_ns()
                    gate(name, case)
                    times.append(time.perf_counter_ns() - t)
                wall = time.perf_counter_ns() - start
                cpu = time.process_time_ns() - cpu
                writer.writerow(
                    [
                        block,
                        condition,
                        name,
                        cpu,
                        process.memory_info().rss,
                        wall,
                        " ".join(map(str, times)),
                    ]
                )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("data", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    run(args.data, args.output)
