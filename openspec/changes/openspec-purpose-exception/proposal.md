## Why

`AGENTS.md` forbids editing anything under `openspec/specs/**` by hand, and that rule is right for
requirements: a change carries deltas, not rewrites. A `## Purpose` line is not a requirement, and when
a change alters a capability's scope the Purpose is exactly what goes stale. The doc-search change hit
this: a review asked for a one-line Purpose edit, `AGENTS.md` forbade it, revert `4d745363` had enforced
the rule once already, and the only path left was a person's decision (recorded in #1089's
`## Decisions`, filed as #1093).

## What Changes

- `AGENTS.md` and `.agents/skills/openspec-git-discipline/SKILL.md` state the one exception: a change
  **may** edit a spec's `## Purpose` directly, in the same change, when the change alters the
  capability's scope. The edit is Purpose-only, it is named in the pull request body, and it touches no
  requirement.
- The documents keep requirements delta-only: a change never re-words a requirement in place, the delta
  remains the only way a requirement changes, and the exception does not soften that.
- The documents say what to do when in doubt: if the Purpose edit would need a requirement to change
  with it, the Purpose edit belongs in a different change.
- `scripts/check-spec-archive.py` — the guard that fails a pull request editing `openspec/specs/**`
  without an archive in the same diff — allows a Purpose-only hunk and keeps refusing every hunk that
  reaches a requirement, naming the spec. Its tests cover both outcomes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repo-quality`: "Specs change only through the CLI" gains the Purpose-only exception, keeps
  requirements delta-only, states the in-doubt rule, and requires the `openspec/specs/**` guard to
  allow a Purpose-only hunk with a test.

## Impact

- `AGENTS.md`: the specs rule gains the Purpose exception.
- `.agents/skills/openspec-git-discipline/SKILL.md`: the same exception, so the skill stops saying a
  spec is never edited.
- `scripts/check-spec-archive.py`: a Purpose-only hunk passes; anything else stays refused.
- `tests/scripts/test_spec_archive.py`: the Purpose-only pass, the requirement refusal and the
  Purpose-only-note.
- `changes/<pull-request-number>.md`: the release note.

No source, public API, package, workflow or store-format change. This change's own delta is synced by
`openspec archive`, so its own `openspec/specs/**` edit is not a Purpose-only hand edit.
