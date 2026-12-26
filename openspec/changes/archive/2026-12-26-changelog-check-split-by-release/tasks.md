# Tasks

## 1. Split the check by pull request and release

- [x] 1.1 Add failing tests in `tests/scripts/test_changelog_assemble.py`: `--check` passes for a
      new valid fragment with `CHANGELOG.md` untouched, `--check` fails naming the fragment for an
      unknown heading, a missing reference and a refused link, and `--check --strict` fails with a
      leftover fragment and passes when none is left over.
- [x] 1.2 Implement the `--strict` option in `scripts/changelog-assemble`, make plain `--check`
      validate fragments and assembly without comparing against `CHANGELOG.md`, and keep the
      assembled comparison behind `--check --strict`.
- [x] 1.3 Pass `--strict` on the release paths in `.github/workflows/release.yml`,
      `.github/workflows/ci.yml` and `scripts/tree-checks.sh`, and update their wiring tests.

## 2. File the eval fragments under Development

- [x] 2.1 Add failing tests that the first heading of `changes/1225.md`, `changes/1227.md` and
      `changes/1229.md` is `### Development` and that a fixture built from them assembles their
      references under the single Development block, naming every fragment read.
- [x] 2.2 Re-head `changes/1225.md`, `changes/1227.md` and `changes/1229.md` at `### Development`
      with their bullets unchanged.

## 3. Docs, verification and archive

- [x] 3.1 Update `changes/README.md` and `docs/dev/distribution.md` for the pull-request check and
      the strict release check, and write `changes/1234.md` under `### Development`.
- [x] 3.2 Run the affected script test classes, `python3 scripts/changelog-assemble --self-test`,
      `python3 scripts/changelog-guard --self-test`, and `openspec validate --all --strict`.
- [x] 3.3 Sync the delta spec and archive the change with `openspec archive <change> --yes` as the
      last commit.
