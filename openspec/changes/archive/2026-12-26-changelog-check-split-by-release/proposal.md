## Why

`scripts/changelog-assemble --check` compares `CHANGELOG.md` with the fragments, so a pull request
that leaves its fragment open looks stale even though that is the normal state before a release.
The release path needs the assembled comparison; the pull request path only needs the fragments
validated. Separately, the SWE-bench eval fragments `changes/1225.md`, `changes/1227.md` and
`changes/1229.md` start at `### Added`, although eval-harness notes belong under `### Development`.

## What Changes

- `--check` validates fragments on a pull request: each one parses, starts at a known heading, ends
  its bullets in pull-request references, and would assemble cleanly into the unreleased section.
  It does not touch `CHANGELOG.md` and does not require it to match the fragments.
- A new `--check --strict` option keeps the assembled comparison: it assembles the fragments and
  fails when a fragment is left over, and passes when none is. It is valid only with `--check`.
- The release path passes `--strict` — the Release workflow's tag check, the tree check that runs
  when a tree edits `CHANGELOG.md`, and the pull-request gate when `CHANGELOG.md` changes — while a
  fragment-only pull request runs the non-strict check.
- `changes/1225.md`, `changes/1227.md` and `changes/1229.md` start at `### Development`, with every
  bullet unchanged.
- Tests cover the non-strict check passing with an untouched `CHANGELOG.md`, the named failure for
  an unknown heading, a missing reference and a refused link, the strict check's failure with a
  leftover fragment and success without one, and the three eval fragments assembling under
  `### Development` in a fixture built from the fragments themselves.
- `changes/README.md` and the release runbook describe the pull-request check and the strict release
  check.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-pipeline`: the changelog assembly `--check` no longer requires `CHANGELOG.md` to match open
  fragments; `--check --strict` keeps the assembled comparison for the release path.

## Impact

- `scripts/changelog-assemble`, `scripts/tree-checks.sh`, `.github/workflows/ci.yml`,
  `.github/workflows/release.yml`.
- `tests/scripts/test_changelog_assemble.py`, `tests/scripts/test_release_workflow.py`,
  `tests/scripts/test_tree_checks.py`.
- `changes/1225.md`, `changes/1227.md`, `changes/1229.md`, `changes/1234.md`.
- `changes/README.md`, `docs/dev/distribution.md`.
- No public API, C# source, dependency or session-format change.
