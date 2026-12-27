"""Cross-check the numbers that reach the LaTeX and SVG output."""

import csv
import unittest
from pathlib import Path
from xml.etree import ElementTree

LABELS = {"PYPI": "PyPI", "NPM": "npm", "CARGO": "crates.io", "MCP": "MCP"}


def csvrows(name):
    with Path("results", name + ".csv").open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def texrows(name):
    rows = []
    for line in Path("results", name + ".tex").read_text(encoding="utf8").splitlines():
        if not line.endswith(r" \\"):
            raise ValueError("row terminator")
        rows.append(line[:-3].split(" & "))
    return rows


class LayoutTests(unittest.TestCase):
    def test_table_projection(self):
        for source, dest, keys in [
            ("coverage", "matrix", "E I P EI EP EIP"),
            (
                "contrast",
                "binding",
                "additional_EI additional_EIP gap gap_pct residual_holds",
            ),
            (
                "contrast",
                "robustness",
                "gap_pct optimistic_gap_pct omit_min_pct omit_max_pct",
            ),
        ]:
            expected = [
                [LABELS[r["cohort"]], *[r[k] for k in keys.split()]]
                for r in csvrows(source)
            ]
            self.assertEqual(texrows(dest), expected)

    def test_totals(self):
        decisions = csvrows("policies")
        for profile, drift, fpct, held, hpct, future, expired in texrows("decisions"):
            profile_rows = [r for r in decisions if r["policy"] == profile]

            def permits(case, rows=profile_rows):
                return sum(int(r["permit"]) for r in rows if r["condition"] == case)

            actual = tuple(map(int, [drift, held, future, expired]))
            self.assertEqual(
                actual,
                (
                    permits("drift"),
                    2000 - permits("approved"),
                    permits("future"),
                    permits("expired"),
                ),
            )
            self.assertEqual(float(fpct), int(drift) / 20)
            self.assertEqual(float(hpct), int(held) / 20)
        for label, *values in texrows("recovery"):
            ref = [
                r
                for r in decisions
                if LABELS[r["cohort"]] == label and r["policy"] == "EIPA"
            ]
            lookup = {r["condition"]: r["permit"] for r in ref}
            self.assertEqual(
                values,
                [
                    lookup[k]
                    for k in (
                        "drift",
                        "restored",
                        "reapproved",
                        "digest_added",
                        "complete",
                    )
                ],
            )

    def test_svg_counts(self):
        # Only the study's own generated figure is read here.
        chart = ElementTree.parse("results/evidence.svg").getroot()
        numbers = [
            int(node.text)
            for node in chart.findall(".//{*}text")
            if node.text.isdecimal()
        ]
        self.assertEqual(
            numbers,
            [
                int(row[key])
                for row in csvrows("coverage")
                for key in ("E", "I", "P", "EIP")
            ],
        )
        self.assertFalse(chart.findall(".//{*}script"))
        self.assertFalse(chart.findall(".//{*}image"))
        self.assertFalse(chart.findall(".//{*}foreignObject"))

    def test_time_rows(self):
        times = csvrows("timing")
        rows = texrows("overhead")
        for source, output in zip(times, rows, strict=True):
            self.assertEqual(
                output[:6],
                [
                    source[k]
                    for k in (
                        "profile",
                        "p50_ns",
                        "p95_ns",
                        "p99_ns",
                        "mean_cpu_ns",
                        "max_sampled_rss_MiB",
                    )
                ],
            )
            self.assertEqual(int(output[6]), round(float(source["calls_per_second"])))
