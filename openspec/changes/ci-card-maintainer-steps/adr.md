# ADR Review Manifest

- Status: completed
- Review date: 2026-11-30

## Review Summary

ADR review completed for this change: `ci-card-maintainer-steps`, the reporter's rule that the
rerun-and-comment instruction on a CI-failure card is written under `## Maintainer steps` instead of
inside the card's triage prose.

## In-Force ADRs Reviewed

The change edits one string in one shell function and one requirement paragraph, and touches no budget,
matrix size, runner label, workflow trigger, permission or card-locating rule, so none of these is
revisited:

- `adr/0037-ci-gate-sized-by-event.md` — which legs run on which event decides the matrix; no job, trigger
  or verdict changes.
- `adr/0005-budget-calibration.md` and `adr/0005-addendum-startup-floor.md` — startup budgets are
  re-calibrated from post-merge runs; this change measures nothing.
- `adr/0041-net11-target-frameworks.md` — no target framework, publish shape or budget is affected.

## New Durable ADRs Created

- None - no major durable architectural decision was introduced. The change refines the body text of a
  card inside the existing "Main-run failure reporting" requirement; it establishes no pattern,
  boundary, technology or contract that later changes would cite.
