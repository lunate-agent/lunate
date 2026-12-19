## Why

Release notes now have a fourth heading, `### Development`, for eval and dev-tooling changes that
are not user-facing. `scripts/changelog-assemble` only accepts `### Added`, `### Changed` and
`### Fixed`, so a fragment written under `### Development` is refused and dropped, and its pull
request fails the changelog gate. The heading has to be accepted and emitted before workers can use
it.

## What Changes

- `scripts/changelog-assemble` accepts `### Development` as a fourth fragment heading and emits its
  block in a fixed position, after `### Fixed`, in the assembled changelog.
- The unknown-heading and stray-line diagnostics name every accepted heading, including
  `### Development`.
- `changes/README.md` states the four accepted headings, with `### Development` for eval and
  dev-tooling changes.
- `scripts/changelog-guard --self-test` covers that the assembler accepts the new heading.
- The `ci-pipeline` spec records the fourth heading, its fixed order and the updated diagnostics.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-pipeline`: changelog fragments accept `### Development` as a fourth heading, and the changelog
  assembly emits it once after `### Fixed`; diagnostics name all four accepted headings.

## Impact

- `scripts/changelog-assemble`: the `HEADINGS` vocabulary and its diagnostics.
- `scripts/changelog-guard`: the self-test covering the accepted heading vocabulary.
- `changes/README.md`: the fragment rule's heading list.
- `tests/scripts/test_changelog_assemble.py` and `tests/scripts/test_changelog_guard.py`: coverage for
  the new heading, its fixed position, the diagnostics and the self-test.
- No public API, C# source, dependency or session format change.
