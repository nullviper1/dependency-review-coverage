# Evidence ledger

The release separates source-derived counts from modeled decision controls. No server configuration, package payload, code suggestion, list of rejected package names, API key, signer identity or untrusted program is included.

## Where the observations came from

- [Pinned project inventory](sources.json). The repository names identify the upstream maintainers. Each entry supplies the path, revision, commit time in UTC and the repository license reported by GitHub at selection. The MIT and Apache-2.0 projects supply metadata for their own builds. The study uses only derived facts. It does not redistribute the lockfiles or any dependency.
- [Official MCP Registry](https://modelcontextprotocol.io/registry/about). The collector follows v0.1 latest-version pages, using official publication times and status. Only tasks with explicit npm or PyPI coordinates enter the sample. No server is contacted. The publisher namespace is the part before the slash. Registry pagination can change during a capture.
- [Open Source Insights](https://docs.deps.dev/api/v3/). GetVersion supplies package publication timestamps and attestation flags for npm, PyPI and Cargo. The service permits caching. See its [API terms](https://docs.deps.dev/api/v3/#terms). This study releases derived counts rather than API responses. The observations reflect the index at lookup, without reconstructing its historical state.
- [Agent Package Firewall](https://github.com/nullviper1/agent-pkg-firewall/tree/9296b6c5c92ab37c358e4afbcf09d32ad5e21ba6) by nullviper1, MIT. The native receipt and curated evidence checks run offline. Their inputs are described in the [implementation notes](../research/implementation.md).

## Reading the anonymous fields

Each evidence.csv row aggregates n tasks with the same cohort, cluster, underlying registry, availability status, integrity flag and verified indicator combination. The code cohorts retain source project names. The MCP clusters are numbered without a public crosswalk. No raw task prompts are released.

|Field|Meaning|
|---|---|
|available|The index returned the requested key and a publication time no later than the source anchor, at whole-second resolution. This does not establish continued availability.|
|future|The reported release date falls after the source anchor.|
|not_indexed, undated, different_key|A 404, absent date or identity mismatch leaves existence unresolved. A failed network request is retried and incomplete collection halts the analysis.|
|integrity|The source listed a supported digest. Python requires at least one artifact SHA-256, Cargo a checksum, npm valid SHA-256/384/512 SRI syntax and MCP a package file SHA-256. No bytes were downloaded for comparison.|
|kinds|Verified type families reported by the index. publish denotes PyPI publish v1, slsa02 and slsa1 indicate SLSA predicates, legacy marks the separate slsaProvenances list, other covers additional types. Combinations count once. none means no verified indicator observed.|

The prompt generator uses only the coordinate, task kind, source, version, cutoff and integrity presence. It never runs the text. Each server task also includes the server version. Prompt text is templated and these tasks do not establish an LLM's tendency to invent a package.

## Runtime records

- signed.csv contains one local verification measurement per prompt and receipt condition. Labels are actual verifier responses. No private keys are serialized.
- contracts.csv counts native evidence checks by modeled fixture. All contextual trust and history attributes in these fixtures are artificial, including the synthetic digest. No real-world attestation has been inferred from this check.
- predicates.csv records 100 elapsed times in nanoseconds per condition-specific block, CPU nanoseconds and elapsed wall nanoseconds for the block, and post-block RSS in bytes. Every policy sees the same randomized inputs. RSS is a process sample and cannot be attributed to one function.
- manifest.json records the ordered sample hash, source and lookup commitments, exclusion counters, and lookup time range. These commitments facilitate audit of a matching cache. They do not make the changing public registry into an immutable snapshot.

The original study measurements and derived tables are available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) to the extent the author holds rights. Credit Adhitya (nullviper1), cite the release, identify modifications and credit the original sources above. Upstream terms remain applicable.
