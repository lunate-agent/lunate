## Context

Release notes have four fragment headings: the user-facing `### Added`, `### Changed` and
`### Fixed`, and the non-user-facing `### Development` for eval and dev-tooling changes.
`scripts/changelog-assemble` keeps the accepted vocabulary in its `HEADINGS` tuple and derives
parsing, assembly, shape diagnostics and error messages from it. Because the tuple lists only the
three user-facing headings, a `### Development` fragment is refused by `parse_fragment`, skipped by
`load_fragments`, and left out of the assembled changelog.

```text
changes/<number>.md
        │  parse_fragment (heading ∈ HEADINGS)
        ▼
load_fragments ──► assemble (one marker region per heading, fixed HEADINGS order)
        │
        ▼
CHANGELOG.md under ## [Unreleased]

scripts/changelog-guard ──► refuses non-release edits of CHANGELOG.md
                            (self-test also proves the Development heading is accepted)
```

## Goals / Non-Goals

**Goals:**

- Accept `### Development` as a fourth fragment heading and emit its block once, after
  `### Fixed`, inside a marker pair.
- Keep the heading vocabulary in one tuple so parsing, assembly, diagnostics and self-tests stay in
  step.
- Name every accepted heading, including `### Development`, in the unknown-heading and stray-line
  messages.
- State the fourth heading in `changes/README.md`.

**Non-Goals:**

- No change to the fragment format: a fragment still names exactly one heading.
- No change to the order of the existing three headings or to entry ordering within a heading.
- No change to `CHANGELOG.md` content, links, release promotion or the changelog guard's decision.

## Decisions

**Append `### Development` to `HEADINGS` after `### Fixed`.** The existing order Added, Changed,
Fixed is preserved and the non-user-facing heading follows the user-facing ones. Every assembly
loop already iterates `HEADINGS`, so `assemble`, `shape_errors` and `load_fragments` pick up the
fourth heading without a second list to maintain.

**Interpret "a fragment whose headings use all four" as the fragment set.** A fragment carries one
heading per the spec; the end-to-end test writes four fragments, one per accepted heading, then
asserts `--check` passes and the assembled section carries the four blocks in order.

**Have the guard's self-test exercise the assembler vocabulary.** The guard's decision does not
read fragment contents, so its self-test loads the sibling assembler and asserts that
`### Development` is in `HEADINGS`, that `parse_fragment` accepts a Development fragment, and that
an unknown heading names every accepted heading. This makes `scripts/changelog-guard --self-test`
fail if the heading later disappears from the aggregator it guards.

## Risks / Trade-offs

- A tree already carrying a `### Development` heading in `CHANGELOG.md` now has that block
  recognized as generated/legacy content rather than an unrecognized block -> the heading is a
  valid section, and duplicate or stray-line rules apply to it like any other heading.
- The guard self-test now reads the sibling script in addition to its own decision table -> both
  files are committed side by side and existing tests invoke the script from the repository.

## Migration Plan

No migration: existing fragments and released sections are unchanged, and a new Development fragment
becomes usable on the branch that carries this change. No rollback steps beyond reverting the commit.

## Open Questions

None.
