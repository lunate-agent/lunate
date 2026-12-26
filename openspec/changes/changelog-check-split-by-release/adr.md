# ADR Review Manifest

- Status: completed
- Review date: 2026-12-26

## Review Summary

ADR review completed for this change: `changelog-check-split-by-release` splits the changelog
assembler's `--check` into fragment validation on pull requests and an explicit strict assembled
comparison for the release path, and re-heads three eval fragments under `### Development`. It
changes one script's check semantics, its callers, its tests and documentation; no architectural
boundary, technology choice or long-term contract is introduced.

## In-Force ADRs Reviewed

- `adr/0011-repo-quality-tooling.md` — the repository keeps release tooling in committed scripts
  with tests and self-tests; the check split stays inside the existing assembler and its tests.
- `adr/0037-ci-gate-sized-by-event.md` — the changelog guard and assembler check remain part of the
  pull request and release gates; `--strict` preserves the release guarantee while pull requests
  validate open fragments.

## New Durable ADRs Created

- None - no major durable architectural decisions were introduced and no new repository-level ADR
  files were created.
