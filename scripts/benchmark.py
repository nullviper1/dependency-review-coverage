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
    examples = [
        flags(cell, case, receipts)
        for case in ("approved", "drift")
        for cell in cells
        for _ in range(cell.n)
    ]
    rng = random.Random(2026122705)  # nosec B311
    rng.shuffle(examples)
    for policy in POLICIES:
        for evidence in examples[:100]:
            gate(policy, evidence)
    process = psutil.Process()
    with output.open("x", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(["block", "policy", "cpu_ns", "rss_bytes", "elapsed_ns", "ns"])
        for block in range(40):
            batch = examples[block * 100 : (block + 1) * 100]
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
