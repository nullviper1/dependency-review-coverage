"""Generate publication inputs from replay tables. No network or rendering dependencies."""

import csv
from collections import Counter

from policy import COHORTS, POLICIES

LABELS = {"PYPI": "PyPI", "NPM": "npm", "CARGO": "crates.io", "MCP": "MCP"}


def get(out, name):
    with (out / (name + ".csv")).open(encoding="utf8", newline="") as fp:
        return list(csv.DictReader(fp))


def save(out, file, text):
    (out / file).write_bytes((text.rstrip() + "\n").encode())


def rows(out, name, values):
    lines = [" & ".join(map(str, row)) + r" \\" for row in values]
    save(out, name + ".tex", "\n".join(lines))


def diagram(out, cov):
    # Each mark is an absolute count on a common per-column scale.
    keys = ["E", "I", "P", "EIP"]
    labels = ["Dated release", "Source digest", "Verified signal", "All three"]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1290" height="532" viewBox="0 0 1290 532">',
        "<title>Evidence in four dependency review cohorts</title>",
        '<rect width="1290" height="532" fill="white"/>',
        '<g fill="black" font-family="Arial, sans-serif">',
        '<text x="44" y="48" font-size="17" letter-spacing="3">SOFTWARE SUPPLY CHAIN   /   FIELD NOTES</text>',
        '<text x="1244" y="48" text-anchor="end" font-size="18">ADHITYA</text>',
        '<path d="M44 68H1246 M44 460H1246" stroke="black" stroke-width="2"/>',
        '<text x="44" y="129" font-size="46" font-family="Georgia,serif">What can the reviewer actually verify?</text>',
    ]
    xs = [238, 494, 750, 1006]
    for x, label in zip(xs, labels, strict=True):
        svg.append(f'<text x="{x}" y="188" font-size="23">{label}</text>')
    for i, k in enumerate(COHORTS):
        r = cov[k]
        y = 235 + 62 * i
        svg.append(
            f'<text x="44" y="{y + 6}" font-size="24" font-weight="bold">{LABELS[k]}</text>'
        )
        for x, key in zip(xs, keys, strict=True):
            count = int(r[key])
            width = 165 * count / int(r["tasks"])
            svg.append(
                f'<rect x="{x}" y="{y - 10}" width="165" height="14" stroke="black" fill="white"/>'
            )
            if count:
                svg.append(
                    f'<rect x="{x}" y="{y - 10}" width="{width:.2f}" height="14"/>'
                )
            svg.append(
                f'<text x="{x + 220}" y="{y + 5}" text-anchor="end" font-size="21">{count}</text>'
            )
    if {r["tasks"] for r in cov.values()} != {"500"}:
        raise ValueError("plot scale")
    svg.append(
        '<text x="44" y="501" font-size="20">500 review tasks per row. Signal means the index reports a verified attestation for that version.</text></g></svg>'
    )
    text = "\n".join(svg)
    save(out, "evidence.svg", text)


def render(out):
    cov = {r["cohort"]: r for r in get(out, "coverage")}
    delta = {r["cohort"]: r for r in get(out, "contrast")}
    policies = get(out, "policies")
    lookup = {(r["cohort"], r["policy"], r["condition"]): r for r in policies}
    if len(lookup) != len(policies):
        raise ValueError("repeated policy cell")
    diagram(out, cov)
    rows(
        out,
        "matrix",
        [
            [LABELS[k], *[cov[k][p] for p in ("E", "I", "P", "EI", "EP", "EIP")]]
            for k in COHORTS
        ],
    )
    rows(
        out,
        "binding",
        [
            [
                LABELS[k],
                *[
                    delta[k][p]
                    for p in (
                        "additional_EI",
                        "additional_EIP",
                        "gap",
                        "gap_pct",
                        "residual_holds",
                    )
                ],
            ]
            for k in COHORTS
        ],
    )
    rows(
        out,
        "robustness",
        [
            [
                LABELS[k],
                *[
                    delta[k][p]
                    for p in (
                        "gap_pct",
                        "optimistic_gap_pct",
                        "omit_min_pct",
                        "omit_max_pct",
                    )
                ],
            ]
            for k in COHORTS
        ],
    )
    rows(
        out,
        "recovery",
        [
            [
                LABELS[k],
                *[
                    lookup[k, "EIPA", case]["permit"]
                    for case in (
                        "drift",
                        "restored",
                        "reapproved",
                        "digest_added",
                        "complete",
                    )
                ],
            ]
            for k in COHORTS
        ],
    )
    totals = Counter()
    for r in policies:
        for key in ("permit", "false_allow", "false_hold", "n"):
            totals[r["policy"], r["condition"], key] += int(r[key])
    summary = []
    for profile in POLICIES:

        def count(case, profile=profile):
            return totals[profile, case, "permit"]

        denominator = totals[profile, "approved", "n"]
        holds = totals[profile, "approved", "false_hold"]
        drift = totals[profile, "drift", "false_allow"]
        summary.append(
            [
                profile,
                drift,
                f"{100 * drift / denominator:.2f}",
                holds,
                f"{100 * holds / denominator:.2f}",
                count("future"),
                count("expired"),
            ]
        )
    rows(out, "decisions", summary)
    runtime = []
    for r in get(out, "timing"):
        runtime.append(
            [
                r["profile"],
                *[
                    r[x]
                    for x in (
                        "p50_ns",
                        "p95_ns",
                        "p99_ns",
                        "mean_cpu_ns",
                        "max_sampled_rss_MiB",
                    )
                ],
                round(float(r["calls_per_second"])),
            ]
        )
    rows(out, "overhead", runtime)
    # ASCII command names and integer values only.
    macros = {
        "TaskCount": sum(int(r["tasks"]) for r in cov.values()),
        "LockChange": sum(int(r["additional_EI"]) for r in delta.values()),
        "StrictChange": sum(int(r["additional_EIP"]) for r in delta.values()),
        "HeldAfter": sum(int(r["residual_holds"]) for r in delta.values()),
        "UnknownDate": sum(
            int(r[key])
            for r in cov.values()
            for key in ("undated", "different_key", "not_indexed")
        ),
        "LaterDate": sum(int(r["future"]) for r in cov.values()),
        "GapCount": sum(int(r["gap"]) for r in delta.values()),
        "DigestHelp": totals["EIPA", "digest_added", "permit"]
        - totals["EIPA", "reapproved", "permit"],
        "ContractCount": sum(int(r["n"]) for r in get(out, "native")),
        "SignedCount": sum(
            int(r["calls"]) for r in get(out, "timing") if r["profile"] == "Signed"
        ),
    }
    if (
        macros["GapCount"] != macros["LockChange"] - macros["StrictChange"]
        or macros["TaskCount"] != macros["HeldAfter"] + macros["StrictChange"]
    ):
        raise ValueError("count identity")
    save(
        out,
        "numbers.tex",
        "\n".join(
            "\\newcommand{\\study" + k + "}{" + str(v) + "}" for k, v in macros.items()
        ),
    )
