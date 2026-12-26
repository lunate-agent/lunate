## Context

`scripts/changelog-assemble` parses `changes/<pr>.md` fragments, validates them, and either
rewrites `CHANGELOG.md` (`--write`), promotes a release (`--release`), or compares the assembled
result with the current file (`--check`). The comparison is right for a release, where every
fragment must already be assembled, and wrong for a pull request, where an open fragment is the
normal state. The change keeps one assembler and splits the check by an explicit `--strict`
option.

## Goals / Non-Goals

**Goals:**

- Make `--check` validate fragments on a pull request without requiring or touching `CHANGELOG.md`.
- Keep the assembled comparison behind `--check --strict` and use it on every release path.
- Re-head `changes/1225.md`, `changes/1227.md` and `changes/1229.md` at `### Development` without
  changing their bullets.
- Cover every acceptance case with tests that name the fragment files.

**Non-Goals:**

- No new assembly mode, no fragment grammar change, no change to `--write` or `--release`, and no
  change to the four accepted headings or their fixed order.
- No change to `CHANGELOG.md` itself.

## Decisions

**Run the same assembly for both checks and compare only in strict mode.** `--check` still runs
`assemble` so it reports the same malformed fragments, shape errors, missing unreleased section and
link refusals; it simply does not fail when the assembled text differs from the current
`CHANGELOG.md`. `--check --strict` adds the existing comparison, including the per-fragment
`changes/<n>.md is missing from CHANGELOG.md` diagnostic. This keeps one validation path and makes
the split a single condition.

**Make `--strict` a check-only option like `--tag`.** Passing `--strict` with `--write` or
`--release` is a usage error and writes nothing, matching `--tag`'s guard. `--tag` remains
independent; the release workflow and tree checks combine `--strict` with `--tag`.

**Keep the release path strict explicitly.** The release workflow runs
`--check --strict --tag <tag>`, `scripts/tree-checks.sh` runs `--check --strict --tag v<version>`
when a tree edits `CHANGELOG.md`, and the pull-request changelog job runs `--check --strict` for a
tree that edits `CHANGELOG.md` (the release pull request) and `--check` for a fragment change. A
fragment left over therefore still fails the release gate.

**Read each eval fragment from the repository in the test.** The fixture for #1225, #1227 and
#1229 is built from the committed files themselves, so editing one back to `### Added` fails both
the per-file first-heading assertion and the assembled fixture assertion, each naming the file.

## Risks / Trade-offs

- [A release path could forget `--strict`] -> The Release workflow and tree-checks invocations run
  `--check --strict --tag`, pinned by the workflow and tree-check tests.
- [A non-strict check could pass a stale `CHANGELOG.md` on a release pull request] -> The
  pull-request changelog job detects a `CHANGELOG.md` change and passes `--strict`, and the
  tree-check and tag checks do the same.
- [The check no longer proves drift on a normal pull request] -> That is the intended split; the
  release pull request and release tag still prove it, and `--write` remains the way to assemble.

## Migration Plan

No data migration. Existing callers that mean the assembled comparison must add `--strict`; the
repository's release paths do so in this change. A caller that wants only fragment validation uses
`--check` as before.

## Open Questions

None.
