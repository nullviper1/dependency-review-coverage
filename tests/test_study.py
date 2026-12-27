"""Independent SQL, receipt decisions, leave-one-cluster ranges and timing checks."""

import csv
import sqlite3
import unittest
from collections import Counter, defaultdict
from pathlib import Path


def read(path):
    with Path(path).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


class StudyTests(unittest.TestCase):
    def test_primary(self):
        db = sqlite3.connect(":memory:")
        db.execute(
            "create table t(arm,cluster,status,integrity integer,kind,n integer)"
        )
        db.executemany(
            "insert into t values(?,?,?,?,?,?)",
            [
                (
                    r["cohort"],
                    r["cluster"],
                    r["status"],
                    r["integrity"],
                    r["kinds"],
                    r["n"],
                )
                for r in read("data/evidence.csv")
            ],
        )
        primary = read("results/contrast.csv")
        self.assertEqual(len(primary), 4)
        for r in primary:
            key = (r["cohort"],)
            count, lock, strict, gap, high = db.execute(
                """
                select sum(n),sum(n*integrity*(status='available')),
                sum(n*integrity*(status='available')*(kind!='none')),
                sum(n*integrity*(status='available')*(kind='none')),
                sum(n*integrity*(status!='future')*(kind='none')) from t where arm=?""",
                key,
            ).fetchone()
            self.assertEqual(count, 500)
            self.assertEqual(
                (lock, strict, gap, count - strict),
                tuple(
                    int(r[x])
                    for x in (
                        "additional_EI",
                        "additional_EIP",
                        "gap",
                        "residual_holds",
                    )
                ),
            )
            self.assertEqual(high / 5, float(r["optimistic_gap_pct"]))
            omit = db.execute(
                """select cluster,sum(n),sum(n*integrity*(kind='none')*(status='available')) from t where arm=? group by cluster""",
                key,
            ).fetchall()
            rates = [(gap - d) / (500 - size) * 100 for _, size, d in omit]
            self.assertEqual(
                (f"{min(rates):.2f}", f"{max(rates):.2f}"),
                (r["omit_min_pct"], r["omit_max_pct"]),
            )

    def test_policy_counts(self):
        rows = read("results/policies.csv")
        self.assertEqual(len(rows), 4 * 11 * 9)
        for r in rows:
            self.assertEqual(
                sum(
                    int(r[s])
                    for s in (
                        "permit",
                        "date_hold",
                        "integrity_hold",
                        "attestation_hold",
                        "approval_hold",
                    )
                ),
                500,
            )
            self.assertEqual(int(r["forbidden"]) + int(r["authorized_count"]), 500)
            if r["condition"] in {"drift", "expired"} and "A" in r["policy"]:
                self.assertEqual(r["permit"], "0")
            if r["condition"] == "future" and "E" in r["policy"]:
                self.assertEqual(r["permit"], "0")
            if r["condition"] == "complete":
                self.assertEqual(r["permit"], "500")

    def test_receipts(self):
        raw = read("data/signed.csv")
        self.assertEqual(len(raw), 10000)
        bins = Counter((r["condition"], r["decision"]) for r in raw)
        expected = {
            "drift": "drift",
            "expired": "expired",
            "approved": "matches",
            "restored": "matches",
            "reapproved": "matches",
        }
        self.assertEqual(bins, {(k, v): 2000 for k, v in expected.items()})
        flags = {
            "complete": "clear",
            "builder": "builder_mismatch",
            "incomplete": "provenance_unknown",
            "future": "snapshot_future",
        }
        by = {
            (r["cohort"], r["fixture"], r["reasons"]): int(r["n"])
            for r in read("data/contracts.csv")
        }
        self.assertEqual(
            by,
            {
                (cohort, condition, reason): 500
                for cohort in ("PYPI", "NPM")
                for condition, reason in flags.items()
            },
        )

    def test_percentiles(self):
        groups = defaultdict(list)
        for r in read("data/predicates.csv"):
            groups[r["policy"]].extend(int(s) for s in r["ns"].split())
        groups["Signed"] = [int(x["ns"]) for x in read("data/signed.csv")]
        for r in read("results/timing.csv"):
            values = sorted(groups.pop(r["profile"]))
            self.assertEqual(len(values), int(r["calls"]))
            for p in [50, 95, 99]:
                self.assertEqual(
                    values[(len(values) * p - 1) // 100], int(r[f"p{p}_ns"])
                )
        self.assertFalse(groups)
