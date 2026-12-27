import unittest
from itertools import product

from scripts.policy import APPROVAL, POLICIES, Cell, flags, gate


class GateTests(unittest.TestCase):
    def test_decision_lattice(self):
        for e, i, p, a in product((False, True), repeat=4):
            case = (e, i, p, a)
            expected = (
                True,
                e,
                i,
                p,
                e and i,
                e and p,
                e and i and p,
                a,
                e and i and a,
                e and p and a,
                e and i and p and a,
            )
            self.assertEqual(
                tuple(gate(profile, case) == "permit" for profile in POLICIES), expected
            )

    def test_hold_priority(self):
        self.assertEqual(gate("EIPA", (False, False, False, False)), "date")
        self.assertEqual(gate("EIPA", (True, False, False, False)), "integrity")
        self.assertEqual(gate("EIPA", (True, True, False, False)), "attestation")
        self.assertEqual(gate("EIPA", (True, True, True, False)), "approval")
        with self.assertRaises(ValueError):
            gate("not-a-policy", (True,) * 4)

    def test_recovery(self):
        valid = {k: v == "matches" for k, v in APPROVAL.items()}
        c = Cell("NPM", "work", "NPM", "available", True, "none", 1)
        self.assertEqual(flags(c, "drift", valid), (True, True, False, False))
        self.assertEqual(flags(c, "reapproved", valid), (True, True, False, True))
        self.assertEqual(flags(c, "complete", valid), (True, True, True, True))
        self.assertFalse(flags(c, "future", valid)[0])

    def test_availability_bound(self):
        for status in (
            "not_indexed",
            "undated",
            "different_key",
            "available",
            "future",
        ):
            c = Cell("MCP", "m001", "NPM", status, False, "legacy", 1)
            self.assertEqual(
                flags(c, "approved", {"approved": True}, True)[0], status != "future"
            )
            self.assertEqual(
                flags(c, "approved", {"approved": True})[0], status == "available"
            )
            self.assertEqual(flags(c, "digest_added", {"approved": True})[1], True)
            self.assertFalse(flags(c, "unknown", {})[2])
