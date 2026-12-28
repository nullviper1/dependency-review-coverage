# From Hallucinated Dependencies to Verified Execution

**Adhitya (nullviper1)** · Independent preprint · December 2026

[Read the paper](paper/main.pdf) · [Reproduce it](REPRODUCIBILITY.md) · [Inspect the evidence](data/README.md) · [Read the protocol](research/protocol.md)

A coding agent changes a build plan after review. The worker refuses to run it. Did the approval check catch the change, or would the worker have refused the original plan too?

I replayed **2,000 dependency review tasks** in pairs. When a dated version and a digest were required, checking the approval changed 1,499 decisions. Requiring an indexed attestation as well left **289** decisions that depended on approval. Even after fresh approval, the stricter rule held **1,711** tasks.

![Counts by source for timely release, digest, attestation and all three requirements](results/evidence.svg)

The tasks use real lock entries and tool descriptors. The changes to each plan, the review clock and the recovery scenarios are controlled. No sampled code ran. The results say how often a check affected the decision in this sample. They cannot tell us how often a model invents a package or how many attacks a policy would prevent.

## Reproduce the tables

From the repository root with CPython 3.12, run

```sh
python scripts/reproduce_paper.py
```

No network, model key or third-party package is needed. Compare [the four contrasts](results/contrast.csv) with Table II. The analysis reads frozen anonymous evidence counts and original timings. A [separate protocol](REPRODUCIBILITY.md) covers collecting another snapshot and remeasuring costs.

## A maintainer’s casebook

|Case|What the worker sees|What to check next|
|---|---|---|
|A lock with all three signals|The reviewed plan passes. The revised plan carries an old receipt.|Verify that the worker checks the plan it is about to consume. Reapprove the revision and compare.|
|A lock with no attestation in the index|Both plans stop when an attestation is mandatory.|Inspect the evidence source and the publisher policy. Another approval alone cannot supply an attestation.|
|A tool with an attested version|The descriptor omits the package digest required by this rule.|Look for an independent artifact record. Adding a digest in the model clears 129 tool holds with valid approval.|

The last two cases explain why **zero** changed decisions from adding approval can mean different things. All 500 crates.io lock records had digest syntax, but none had a verified indicator in this index. None of the 500 MCP descriptors supplied the supported digest field. This comparison concerns specific formats and records. A listed digest alone does not establish that the retrieved bytes match.

## Evidence and checks

|Question|Where to look|
|---|---|
|How was the sample chosen?|[Pinned sources](data/sources.json), [collection manifest](data/manifest.json), [collection code](scripts/collect_frame.py)|
|What did prior studies measure?|[Literature matrix](research/literature.md) and [references](paper/references.tex)|
|Which rules and assumptions changed?|[Implementation notes](research/implementation.md) and [policy definitions](scripts/policy.py)|
|What happens if one project dominates?|[Group contributions](results/clusters.csv) and [omission results](results/leave_one_out.csv)|
|How often did intended work stop?|[All paired decisions](results/policies.csv) and [receipt experiment](scripts/receipts.py)|
|What did verification cost?|[Latency, CPU and memory](results/timing_by_condition.csv) and [native controls](results/native.csv)|
|How can I audit the result?|[Tests](tests), [editable LaTeX](paper/main.tex), [file hashes](CHECKSUMS.sha256)|

The protocol was committed locally before collection. The SQL cross-check, test suite and clean replay are internal verification. This preprint has no claim of peer review.

## Reuse and deployment

[MIT](LICENSE) covers the code. [CC BY 4.0](LICENSE-MANUSCRIPT.txt) covers original writing and figures. See [data rights and limits](data/README.md) and [citation metadata](CITATION.cff).

Adhitya (nullviper1) maintains [Agent Package Firewall](https://github.com/nullviper1/agent-pkg-firewall). For architectural audits, red-team validation or production deployment, contact [SecureOps AI Studio](https://secureopsai.pages.dev/).
