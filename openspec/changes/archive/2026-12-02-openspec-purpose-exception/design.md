## Context

`scripts/check-spec-archive.py` fails a pull request that touches `openspec/specs/**` when the same
diff carries no `openspec/changes/archive/<date>-<name>/` entry. It was added because a bash guard
(#241/#313) reached `main` with 33 hand-written spec lines and no change behind them, and the rule it
enforces — a spec is the CLI's output, not a hand edit — stays right for requirements.

A spec's `## Purpose` section is not a requirement. It describes the capability's scope, so a change
that alters that scope leaves the Purpose stale, and no delta can correct it: `openspec archive`
applies the delta's requirements and leaves the Purpose alone. The doc-search change hit exactly this
(#1089): a review asked for a one-line Purpose edit, `AGENTS.md` forbade it, and the only path left was
a person's decision — this card.

## Goals / Non-Goals

**Goals:**

- State the Purpose-only exception in `AGENTS.md` and the `openspec-git-discipline` skill, with the
  delta-only rule and the in-doubt rule beside it.
- Teach the guard to tell a Purpose-only hunk from a hunk that reaches a requirement, so the exception
  is enforced rather than merely written down.
- Cover both guard outcomes with tests.

**Non-Goals:**

- Letting a change re-word a requirement in place. That stays the delta's job.
- Letting the Purpose edit widen the guard for any other prose in a spec (a scenario, a note, the
  requirements heading). Only the `## Purpose` section moves the guard.
- Changing `scripts/archive-only-check.sh` or the tree-check wiring: the guard keeps its place and
  its command line, and only its verdict on a Purpose-only diff changes.

## Decisions

### The guard reads the hunk, not the commit message

The guard already diffs the pull request's range, so the smallest honest check is the diff's own line
numbers: every changed line must lie inside the `## Purpose` section of the spec version it belongs to
(the base version for a hunk's old side, `HEAD` for its new side). A hunk that reaches the
`## Requirements` heading, a requirement or a scenario is outside the section and stays refused.
Alternative: trust the pull request body's claim that the edit is Purpose-only — rejected, because the
guard exists precisely because a claim in a body was not enough last time; the reviewer reads the body,
the guard reads the bytes.

### A whole-file addition, deletion or rename is never Purpose-only

A spec that appears, disappears or moves in a pull request is a structural change, not a Purpose
correction, and `git diff -U0` gives no old or new side to compare for it. The guard refuses those as
before; only an edit to an existing spec file can be Purpose-only.

### Tests reach the hunk classifier through a diff file

The checker already has a `--paths-file` seam so its tests need no git repository. The Purpose check
needs the hunk headers and the file's section bounds, so the seam grows a `--diff-file` beside it: the
tests write a small unified diff against a real spec under `openspec/specs/`, and the checker reads the
section bounds from the worktree copy. No fixture repository, no git command in the test.

## Risks / Trade-offs

- **A spec could lose its `## Purpose` heading while the guard passes a hunk that only touches the
  heading.** Mitigated by reading both sides: with no `## Purpose` section in the new version there
  is nothing for a hunk to be inside, so the guard refuses it.
- **A moved Purpose block (cut here, pasted there) reads as one in-section hunk plus one out-of-section
  hunk.** The refusal is correct: pasting the block somewhere else in the file is not a Purpose-only
  edit.
- **Line-number drift between the worktree and `HEAD`.** The guard reads old and new content from
  `git show <base>:<path>` and `git show HEAD:<path>`, not from the worktree, so an uncommitted local
  edit cannot move the section bounds under the diff it judges.

## Migration Plan

None: the guard's failure message already tells a worker what to do, and the exception only ever
turns a previously red check green for a diff that is entirely inside `## Purpose`.

## Open Questions

None. No in-force ADR governs the guard; the card's decision is a repository workflow rule, recorded
in the `repo-quality` spec rather than an ADR.
