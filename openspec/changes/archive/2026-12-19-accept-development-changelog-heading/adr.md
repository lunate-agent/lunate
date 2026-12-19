# ADR Review Manifest

- Status: completed
- Review date: 2026-12-19

## Review Summary

ADR review completed for this change: `accept-development-changelog-heading` adds `### Development`
to the changelog assembler's accepted heading vocabulary and emits it after `### Fixed`. It changes
one script's string tuple, its diagnostics, its documentation and its tests; no architectural
boundary, technology choice or long-term contract is introduced. The changelog fragment rule is
recorded in `openspec/specs/ci-pipeline/spec.md`, not as a new repository-level ADR.

## In-Force ADRs Reviewed

- `adr/0011-repo-quality-tooling.md` — the repository keeps release tooling in committed scripts
  with tests and self-tests; accepting the heading in the existing assembler and its test suite
  follows that rule and adds no tool or package.
- `adr/0037-ci-gate-sized-by-event.md` — the changelog guard and assembler check remain part of the
  pull request gate; the change adds a heading to their vocabulary without changing which events run
  which gate job.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced and no new repository-level ADR
  files were created.
