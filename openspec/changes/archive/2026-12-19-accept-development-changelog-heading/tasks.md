# Tasks

## 1. Accept and emit the Development heading

- [x] 1.1 Add failing tests in `tests/scripts/test_changelog_assemble.py`: `parse_fragment` accepts
      and reports `### Development`, an unknown heading names all four accepted headings, a
      Development fragment assembles once after `### Fixed` inside its marker pair, a tree using all
      four headings passes `--check` end to end, and a stray line names every accepted heading.
- [x] 1.2 Add `### Development` to `HEADINGS` in `scripts/changelog-assemble` after `### Fixed`, so
      parsing, loading, assembly and `shape_errors` carry it through and name it in diagnostics.
- [x] 1.3 Extend `scripts/changelog-guard --self-test` with a case proving the assembler accepts the
      Development heading and its unknown-heading message names every accepted heading.
- [x] 1.4 Update `changes/README.md` to state the four accepted headings and when to use
      `### Development`.

## 2. Verify and archive

- [x] 2.1 Run `python3 scripts/changelog-guard --self-test`, `python3 scripts/changelog-assemble
      --self-test`, and the affected script test classes.
- [x] 2.2 `openspec validate accept-development-changelog-heading --type change --strict` and
      `openspec validate --all --strict`.
- [x] 2.3 Write the release-note fragment `changes/<pull-request-number>.md` under
      `### Development`.
- [x] 2.4 Sync the delta spec and `openspec archive accept-development-changelog-heading --yes` as
      the last commit on the branch.
