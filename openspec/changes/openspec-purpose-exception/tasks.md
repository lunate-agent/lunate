## 1. The documents state the exception

- [ ] 1.1 Add the Purpose-only exception to `AGENTS.md`: a change may edit a spec's `## Purpose` when it alters the capability's scope, Purpose-only, named in the pull request body, no requirement touched; requirements stay delta-only; in doubt, it belongs to a different change.
- [ ] 1.2 State the same exception, delta-only rule and in-doubt rule in `.agents/skills/openspec-git-discipline/SKILL.md`, and drop the skill's unqualified "never by hand" wording where it would contradict the exception plus its red-flag line.

## 2. The guard allows a Purpose-only hunk

- [ ] 2.1 Parse the changed line ranges out of `git diff -U0 <base>...HEAD -- openspec/specs/` and read each spec's `## Purpose` bounds from the merge-base and `HEAD` blobs.
- [ ] 2.2 Pass when every hunk's two sides lie inside the `## Purpose` section, and keep refusing every other spec diff, naming the spec; print the Purpose-only note on the pass.
- [ ] 2.3 Refuse a whole-file addition, deletion or rename as before.

## 3. Tests

- [ ] 3.1 Test that a Purpose-only hunk with no archive passes and says the edit is Purpose-only.
- [ ] 3.2 Test that a hunk reaching a requirement with no archive is refused, naming the spec.
- [ ] 3.3 Keep the existing hand-edit, archive-present and code-change cases green.

## 4. Documentation and archive

- [ ] 4.1 Write `changes/<pull-request-number>.md`.
- [ ] 4.2 Run `python3 -m unittest tests.scripts.test_spec_archive`, `bash scripts/check-openspec-skills.sh` and `openspec validate openspec-purpose-exception --type change --strict`.
- [ ] 4.3 Sync the delta specs, then archive the change as the last commit.
