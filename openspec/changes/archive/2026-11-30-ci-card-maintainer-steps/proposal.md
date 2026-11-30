## Why

The reporter's card body ends its standing paragraph with *"Triage the failing step. If it is a runner
flake, rerun the run and comment what you saw instead of opening a second card."* The second sentence
sits inside the prose, so it reads as an acceptance item of the card — and no sandboxed worker can meet
it: the lane has no GitHub credentials, so it can neither rerun a run nor comment on one. #1069 and
#1064 both parked on exactly that sentence, which is the failure the repository's own filing rule names:
an instruction only a person can carry out belongs under `## Maintainer steps`, never in the body's
acceptance prose.

## What Changes

- `issue_body()` in `scripts/nightly-issue.sh` SHALL keep the triage paragraph ("This job carries the full
  matrix … Triage the failing step.") and SHALL write the rerun-and-comment instruction under its own
  `## Maintainer steps` heading, after it.
- The card SHALL keep naming the failing job, the run link, the failing step and the failing tests,
  unchanged.
- The reporter's self-test SHALL assert the headings: the instruction is under `## Maintainer steps` and
  is not in the prose above it.
- `CONTRIBUTING.md`'s reporter paragraph SHALL say which instruction a card carries as a maintainer step.
- No threshold, trigger, permission, gate verdict, label, milestone or duplicate rule changes.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `ci-pipeline`: the "Main-run failure reporting" requirement gains the rule that a card's acceptance
  prose names only what its worker can carry out, and that an instruction only a person can carry out —
  rerunning the run and commenting what was seen — is written under `## Maintainer steps`.

## Impact

- `scripts/nightly-issue.sh` (`issue_body`, and the header comment that describes the card).
- `scripts/nightly-issue-test.sh` (the card-shape assertions).
- `CONTRIBUTING.md` (the red-run reporter paragraph).
- No product code, no public API, no NuGet dependency, no workflow change.

## Intent decisions

The grill-me questions, answered from the card, the specs and the code (nobody answers an unattended run):

1. **Does a worker really cannot rerun the run or comment on it?** Correct. The lane has no GitHub
   credentials by design, and the session rules forbid `gh`; #1069 and #1064 parked on this sentence
   rather than meeting it. An instruction that the worker cannot carry out is not an acceptance item of
   the card.
2. **Which sentence moves?** Only the flake instruction: "If it is a runner flake, rerun the run and
   comment what you saw instead of opening a second card." "Triage the failing step." stays in the prose,
   because triage is what the worker does.
3. **Does the triage paragraph stay as the body's last prose paragraph?** Yes. The order is the one the
   card body has today — what failed, then the standing paragraph — with the maintainer section after it,
   so a reader who stops at the prose still reads the triage line and a worker who reads to the end sees
   the section it must not treat as its own.
4. **Is `## Maintainer steps` always written, or only when the run is red in some special way?** Always.
   The flake instruction is part of the standing paragraph for every card the reporter files, so the
   section is unconditional and the body's shape does not depend on the job.
5. **Does the heading need to exist in a card format spec?** It does not today: the specs say what a card
   must name (job, run link, step, tests, milestone, area label) and say nothing about headings, and no
   document defines `## Maintainer steps` — the filing rule lives in the repository's agent rules. This
   change adds the rule to the "Main-run failure reporting" requirement so the body's shape is spec'd
   where the rest of the card is.
6. **Should the section also carry the milestone, the area label or anything else only a person
   decides?** No. Everything else in the card is either met by the worker (triage the step, fix the
   failure) or a property of the card the reporter sets itself (labels, milestone). Adding more would
   make the section say things the reporter does not know.
7. **Does removing the sentence from the prose lose it?** No. It is written verbatim under the heading,
   one screen further down, and the self-test asserts both halves: the heading is present and the prose
   above it does not carry the instruction.
8. **Does this change what a card names about the failure?** No. The failing step line, the failing-test
   line, the run link and the job title are untouched, which the existing self-test cases keep asserting.
9. **Does the `ci-ok`-only card or the comment path differ?** No. Comments reuse the same `issue_body()`,
   so a comment carries the section too, which is correct: a person reading a second red run of the same
   job sees the same remedy.
10. **Does this need an ADR?** No. It is one string in one function and one sentence in a requirement; it
    changes no dependency, protocol, loop, tool contract or gate verdict.
11. **Does the product change?** No user-visible product behaviour; CI reporting only. It is still a
    spec-level behaviour change, so it ships as an OpenSpec change with a `ci-pipeline` delta.
