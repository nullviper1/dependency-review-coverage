# Reproducing the study

## Offline numbers

Use CPython 3.12 from the repository root. No third-party package, network operation or model call is needed for the release analysis.

```sh
python scripts/reproduce_paper.py
python -m unittest discover -s tests
python verify_checksums.py
```

The first command reads anonymous evidence cells, signed decisions, native controls and original timings. SQL tests recompute the primary contrast directly from the evidence counts, independent of the Python policy evaluator. Rerunning the analysis uses measured timing records. Remeasuring latencies gives different numbers.

## Independent refresh

The optional refresh uses a new cache outside the repository. Read [the source and licensing notes](data/README.md) first. The original run used CPython 3.12.16 on Windows 11, AMD64 family 23 model 96. Use an isolated CPython 3.12 environment. The optional measurement stack is pinned in requirements.txt with distribution hashes in requirements.lock. Export the trusted engine at its exact revision to a separate directory. Only the local receipt and evidence library is needed. Never install dependencies named in the sampled tasks. The following example uses a POSIX shell.

```sh
python -m pip install --require-hashes -r requirements.lock
git clone --no-checkout https://github.com/nullviper1/agent-pkg-firewall.git ../reference
git -C ../reference checkout --detach 9296b6c5c92ab37c358e4afbcf09d32ad5e21ba6
python scripts/collect_frame.py ../cache
python scripts/collect_versions.py ../cache
python scripts/aggregate.py ../cache ../observed
PYTHONPATH=../reference python scripts/receipts.py ../cache ../observed --new-frame
python scripts/benchmark.py ../observed ../observed/predicates.csv
python scripts/reproduce_paper.py --data ../observed --out ../refreshed
```

On Windows set PYTHONPATH to the absolute reference directory for the receipt step. The new-frame flag permits a different cohort commitment. Omit it for a cache that matches the original sample. Use a fresh output directory per trial. Collectors resume with the same cache and verify saved payload digests. Use one collector per cache at a time. The public registry can change between pages and between studies. Only the frozen anonymous data support exact reproduction of the published results.

The original experiment stores one row per task, a rendered prompt file and raw source caches privately. To protect operator identities, the public audit boundary begins with aggregate cells. A reader can rerun sampling and extraction with the pinned projects and a new registry snapshot. The original server listing and upstream API responses cannot be recovered from the release.

## Timing protocol

The optional measurement scripts use seed 2026122705 for trial order. Signing keys are generated independently in memory. After one warmup for each receipt condition, a call measures verification of a preconstructed receipt, excluding signing, key creation, plan construction and log output. Wall-clock percentiles use nearest rank. Signed throughput divides sample count by summed timed calls. Histogram cells with positive weight expand to the same number of decision inputs. The predicate benchmark uses approved and changed plans in equal numbers. Each condition has its own warmup. We shuffle blocks of 100 calls across conditions and randomize policy order within each block. See results/timing_by_condition.csv for separate timing summaries and results/timing.csv for the full benchmark mix. Decision outcomes are reported separately by condition. Predicate throughput includes the timing loop. These are different operations. Neither rate describes build throughput. Process CPU includes timing calls, and coarse clock ticks can produce zeros. RSS is maximum sampled resident memory. Model token use and paid inference are inapplicable.
