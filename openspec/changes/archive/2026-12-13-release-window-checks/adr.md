# ADR Review Manifest

- Status: completed
- Review date: 2026-12-13

## Review Summary

ADR review completed for this change: `release-window-checks`, which scopes the two release-state
checks (the channel-manifest guard and the README release line) to the release state of the change's
base, so a tree that predates a published release is not red and a change that moves the manifests or
the region is still held to it.

## In-Force ADRs Reviewed

- `adr/0037-ci-gate-sized-by-event.md` — which legs run on which event decides the matrix. No job,
  trigger, matrix entry or verdict changes; the same steps run on the same events and can still fail.
  The one behaviour this change adds to that decision is that the nightly keeps a strict run.
- `adr/0005-budget-calibration.md`, `adr/0005-addendum-startup-floor.md` and
  `adr/0005-addendum-relative-startup-gate.md` — budgets are calibrated from measured baselines;
  nothing is measured or re-budgeted here, and no job's timeout moves.
- `adr/0011-repo-quality-tooling.md` — the gate's checks are pinned tools and committed scripts with
  self-tests. The change adds cases to `tests/scripts/test_fill_release_hashes.py` and to the two
  scripts' self-tests, which the platform profile already runs.
- `adr/0009-memory-budgets.md` — no memory gate is touched.
- `adr/0041-net11-target-frameworks.md` — no target framework or publish shape is affected.
- `adr/0045-decision-model-package.md` — the decision model and its package boundaries are untouched.

## New Durable ADRs Created

- None - no major durable architectural decision was introduced. The change scopes one verdict
  (which release a tree is judged against) inside the distribution contract's existing
  "newest published stable release" definition, using the base-diff pattern the repository already
  uses for the spec-archive, scratch-path and changelog rules. It establishes no pattern, boundary,
  technology or contract later changes would cite, and the rule is written down in
  `openspec/specs/distribution/spec.md` and `docs/dev/distribution.md`, where the guard already
  lives.
