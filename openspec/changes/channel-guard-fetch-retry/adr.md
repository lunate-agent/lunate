# ADR Review Manifest

- Status: completed
- Review date: 2026-11-30

## Review Summary

ADR review completed for this change: `channel-guard-fetch-retry`, the bounded retry in
`scripts/published_release.fetch_sums` so one lost answer from the GitHub release host cannot red the
`platform` job's "channel manifests" step.

## In-Force ADRs Reviewed

- `adr/0037-ci-gate-sized-by-event.md` — which legs run on which event decides the matrix. No job,
  trigger, matrix entry or verdict changes; the same step runs on the same events and can still fail.
- `adr/0005-budget-calibration.md`, `adr/0005-addendum-startup-floor.md` and
  `adr/0005-addendum-relative-startup-gate.md` — budgets are calibrated from measured baselines. Nothing
  is measured here; the waits around a failed read are not a budget.
- `adr/0011-repo-quality-tooling.md` — the gate's checks are pinned tools and committed scripts with
  self-tests. The change adds cases to `tests/scripts/test_published_release.py`, which the platform
  profile already runs.
- `adr/0009-memory-budgets.md` — no memory gate is touched.
- `adr/0041-net11-target-frameworks.md` — no target framework or publish shape is affected.

## New Durable ADRs Created

- None - no major durable architectural decision was introduced. The change sets one function's failure
  policy (which answers are transient, and how long the gate waits before it decides) inside the
  distribution contract's existing "one definition of the newest published release". It establishes no
  pattern, boundary, technology or contract later changes would cite, and the policy is written down in
  `openspec/specs/distribution/spec.md` and `docs/dev/distribution.md`, where the guard already lives.
