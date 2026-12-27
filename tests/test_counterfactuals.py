"""Verify every replay cell directly from counts using set intersection."""

import csv
import unittest
from collections import Counter
from pathlib import Path


def rows(name):
    with Path(name).open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


class Counterfactuals(unittest.TestCase):
    def test_every_policy_cell(self):
        data = rows("data/evidence.csv")
        observed = rows("results/policies.csv")
        forbidden = {"drift", "expired", "future"}
        for r in observed:
            case = r["condition"]
            requirements = set() if r["policy"] == "Open" else set(r["policy"])
            working = Counter()
            for row in data:
                if row["cohort"] != r["cohort"]:
                    continue
                evidence = set()
                if row["status"] == "available":
                    evidence.add("E")
                if int(row["integrity"]):
                    evidence.add("I")
                if row["kinds"] != "none":
                    evidence.add("P")
                if case not in ("expired", "drift"):
                    evidence.add("A")
                match case:
                    case "future":
                        evidence.discard("E")
                    case "unknown":
                        evidence -= set("EP")
                    case "complete":
                        evidence = set("EIPA")
                    case "digest_added":
                        evidence.add("I")
                missing = requirements - evidence
                reason = "permit"
                for k, col in zip(
                    "EIPA",
                    (
                        "date_hold",
                        "integrity_hold",
                        "attestation_hold",
                        "approval_hold",
                    ),
                    strict=True,
                ):
                    if k in missing:
                        reason = col
                        break
                working[reason] += int(row["n"])
            for field in (
                "date_hold",
                "integrity_hold",
                "attestation_hold",
                "approval_hold",
                "permit",
            ):
                self.assertEqual(int(r[field]), working[field], (field, r))
            permits = working["permit"]
            expected = (
                (0, 500, 0, 500 - permits)
                if case not in forbidden
                else (500, 0, permits, 0)
            )
            self.assertEqual(
                tuple(
                    int(r[c])
                    for c in (
                        "forbidden",
                        "authorized_count",
                        "false_allow",
                        "false_hold",
                    )
                ),
                expected,
                r,
            )

    def test_evidence_losses(self):
        by = {
            (r["cohort"], r["policy"], r["condition"]): r
            for r in rows("results/policies.csv")
        }
        for s in rows("results/contrast.csv"):
            c = s["cohort"]
            strict = int(s["additional_EIP"])
            self.assertEqual(strict, int(by[c, "EIPA", "drift"]["approval_hold"]))
            self.assertEqual(
                int(s["additional_EI"]), int(by[c, "EIA", "drift"]["approval_hold"])
            )
            self.assertEqual(
                int(s["gap"]), int(by[c, "EIPA", "drift"]["attestation_hold"])
            )
            self.assertEqual(
                int(s["residual_holds"]), int(by[c, "EIPA", "reapproved"]["false_hold"])
            )
            self.assertEqual(
                by[c, "EIPA", "digest_added"]["permit"],
                by[c, "EPA", "approved"]["permit"],
            )
            self.assertEqual(int(by[c, "EIPA", "reapproved"]["permit"]), strict)
            self.assertEqual(int(by[c, "EIPA", "restored"]["permit"]), strict)
