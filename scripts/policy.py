"""Policy replay uses only observed flags and the signed control outcomes."""

import csv
from dataclasses import dataclass
from pathlib import Path

COHORTS = ("PYPI", "NPM", "CARGO", "MCP")
POLICIES = ("Open", "E", "I", "P", "EI", "EP", "EIP", "A", "EIA", "EPA", "EIPA")
APPROVAL = {
    "approved": "matches",
    "drift": "drift",
    "expired": "expired",
    "restored": "matches",
    "reapproved": "matches",
}
INTENT = {
    "approved": True,
    "drift": False,
    "expired": False,
    "restored": True,
    "reapproved": True,
    "future": False,
    "unknown": True,
    "digest_added": True,
    "complete": True,
}


@dataclass(frozen=True)
class Cell:
    cohort: str
    cluster: str
    registry: str
    status: str
    integrity: bool
    kinds: str
    n: int

    @property
    def unknown(self):
        return self.status in {"not_indexed", "undated", "different_key"}


def read_cells(path: Path):
    cells = []
    with path.open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            if (
                r["cohort"] not in COHORTS
                or r["integrity"] not in ("0", "1")
                or int(r["n"]) <= 0
            ):
                raise ValueError("invalid cell")
            cell = Cell(
                r["cohort"],
                r["cluster"],
                r["registry"],
                r["status"],
                r["integrity"] == "1",
                r["kinds"],
                int(r["n"]),
            )
            if not cell.unknown and cell.status not in ("available", "future"):
                raise ValueError("status")
            cells.append(cell)
    if any(sum(c.n for c in cells if c.cohort == k) != 500 for k in COHORTS):
        raise ValueError("cohort quota")
    return cells


def check_receipts(path):
    # Pool only if every individual outcome matches the intervention.
    outcomes = {}
    with path.open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            key = r["cohort"], r["condition"]
            if r["decision"] != APPROVAL[key[1]]:
                raise ValueError("unexpected receipt decision")
            outcomes[key] = outcomes.get(key, 0) + 1
    if outcomes != {(k, c): 500 for k in COHORTS for c in APPROVAL}:
        raise ValueError("receipt coverage")
    return {case: APPROVAL[case] == "matches" for case in APPROVAL}


def flags(row, case, receipts, optimistic=False):
    if case not in INTENT:
        raise ValueError("unregistered condition")
    exists = row.status == "available" or (optimistic and row.unknown)
    integrity = row.integrity
    provenance = row.kinds != "none"
    if case == "future":
        exists = False
    if case == "unknown":
        exists = provenance = False
    if case == "digest_added":
        integrity = True
    if case == "complete":
        exists = integrity = provenance = True
    return exists, integrity, provenance, receipts.get(case, True)


def gate(policy, evidence):
    if policy not in POLICIES:
        raise ValueError("policy")
    e, i, p, a = evidence
    if "E" in policy and not e:
        return "date"
    if "I" in policy and not i:
        return "integrity"
    if "P" in policy and not p:
        return "attestation"
    if "A" in policy and not a:
        return "approval"
    return "permit"
