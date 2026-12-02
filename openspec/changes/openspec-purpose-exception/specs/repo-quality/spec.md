## MODIFIED Requirements

### Requirement: Specs change only through the CLI

A conflict under `openspec/specs/**` SHALL be resolved by `git revert` of the archive commit, a merge of
`origin/main` and a re-run of `openspec archive <change> --yes` as the last commit again. A file under
`openspec/specs/**` SHALL NOT be edited by hand to resolve a conflict, because a hand-edited spec is
indistinguishable from a synced one until someone reads the archive. `AGENTS.md` and
`.agents/skills/openspec-git-discipline/SKILL.md` SHALL state both rules.

A change SHALL be allowed to edit a spec's `## Purpose` section directly, in its own diff, when that
change alters the capability's scope — the Purpose is not a requirement, and a Purpose that the change
made stale SHALL be corrected by the change that made it stale. Such an edit SHALL be Purpose-only: it
SHALL stay inside the `## Purpose` section, it SHALL be named in the pull request body, and it SHALL
touch no requirement. Requirements SHALL remain delta-only: a change SHALL NOT re-word, reorder or
otherwise edit a requirement in place, the change's delta under
`openspec/changes/<change>/specs/<capability>/spec.md` SHALL remain the only way a requirement changes,
and the Purpose exception SHALL NOT soften that. When in doubt — when the Purpose edit would need a
requirement to change with it — the Purpose edit SHALL belong to a different change, the one that
changes that requirement.

The guard that fails a pull request editing `openspec/specs/**` without an archive in the same diff
(`scripts/check-spec-archive.py`) SHALL allow a Purpose-only hunk and SHALL keep refusing every hunk that
reaches a requirement, naming the spec it refuses. The guard's two outcomes SHALL each be covered by a
test.

#### Scenario: A spec conflict is reverted, not edited

- **GIVEN** an archive commit that conflicts under `openspec/specs/**`
- **WHEN** the worker resolves it
- **THEN** it reverts the archive commit, merges `origin/main` and re-archives as the last commit, and
  the spec files it commits are the CLI's output

#### Scenario: The documents refuse a hand edit

- **WHEN** a reader looks for how to resolve a spec conflict
- **THEN** both `AGENTS.md` and the `openspec-git-discipline` skill say to revert and re-archive, and
  neither suggests editing a spec by hand

#### Scenario: A stale Purpose is corrected with the change that staled it

- **GIVEN** a change that alters a capability's scope, so the capability's `## Purpose` no longer
  describes it
- **WHEN** the change edits that Purpose line
- **THEN** the edit rides in the same change, stays inside the `## Purpose` section, is named in the
  pull request body, and no requirement moves

#### Scenario: A requirement is never re-worded in place

- **WHEN** a change alters a requirement of a capability
- **THEN** the change carries the requirement's new text in its delta under
  `openspec/changes/<change>/specs/<capability>/spec.md`, and `openspec/specs/**` holds the old text
  until the archive syncs it

#### Scenario: In doubt, the Purpose edit is a different change

- **GIVEN** a change whose Purpose edit would also need a requirement to change
- **WHEN** the worker decides where the Purpose edit belongs
- **THEN** it leaves the Purpose edit to the change that changes that requirement, instead of widening
  this change into a requirement rewrite

#### Scenario: The guard passes a Purpose-only hunk

- **GIVEN** a pull request that edits a spec's `## Purpose` lines and carries no archive
- **WHEN** `scripts/check-spec-archive.py` reads the diff
- **THEN** it passes and says the edit is Purpose-only

#### Scenario: The guard refuses a hunk that reaches a requirement

- **GIVEN** a pull request that edits a line under a spec's `## Requirements` and carries no archive
- **WHEN** `scripts/check-spec-archive.py` reads the diff
- **THEN** it fails, names the spec, and says specs are synced by `openspec archive <change>`
