# ADR Review Manifest

- Status: completed
- Review date: 2026-06-11

## Review Summary

ADR review completed for this change: `red-main-flake-rerun`, the red-run reporter's rule that a red
`main` run's failed jobs are rerun once before a card is filed, with the flake retry disjoint from the
capacity retry.

## In-Force ADRs Reviewed

The change touches no budget, matrix size, runner label, dependency, protocol or gate verdict, so none of
these is revisited:

- `adr/0037-ci-gate-sized-by-event.md` — which legs run on which event decides the matrix; the job set and
  the `ci-ok` aggregate are unchanged, and so is its verdict.
- `adr/0005-budget-calibration.md` and `adr/0005-addendum-startup-floor.md` — startup budgets are
  re-calibrated from post-merge runs, never guessed; this change measures nothing and moves no budget.
- `adr/0041-net11-target-frameworks.md` — no target framework or publish shape is affected.

## New Durable ADRs Created

- None - no major durable architectural decision was introduced. The change adds one CI retry workflow and
  extends the existing "Main-run failure reporting" requirement; it establishes no pattern, boundary,
  technology or contract that later changes would cite.
