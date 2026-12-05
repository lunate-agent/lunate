## 1. The gate reads both orders

- [x] 1.1 `tests/scripts/test_perf_comparison.py`: a head over the margin against the release pass
      before it and within the margin of the release pass after it passes, naming both order ratios
      (the incident's shape, run 47501549878); the same the other way round.
- [x] 1.2 `tests/scripts/test_perf_comparison.py`: a head over the margin in both orders still fails,
      with both order ratios in the annotation; the failing-shape assertions for the existing cases
      move to the new message.
- [x] 1.3 `scripts/perf.sh` (`compare_startup`): the verdict is `head_a` over the margin against
      `release_a` **and** `head_b` over the margin against `release_b`; the message keeps the floored
      pair and adds both order ratios; the pass notice and the summary carry the same sentence.

## 2. The record

- [x] 2.1 `CONTRIBUTING.md`'s perf triage paragraph states the both-orders verdict, why a drifting
      machine lands in one order, and the incident that set it (#1101, run 47501549878).
- [x] 2.2 `.github/workflows/ci.yml`'s perf comments describe the verdict the step runs.
- [x] 2.3 `changes/<pull request>.md` carries the release note.
- [x] 2.4 `openspec validate perf-pair-order-verdict --type change --strict` passes before the archive.
