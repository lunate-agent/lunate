## Context

`ci.yml`'s `red-main-issue` job runs after a red `push` to `main` or a red nightly and calls
`scripts/nightly-issue.sh`, whose `issue_body()` composes one card body from what the reporter already
holds: the job name, the run link, the commit, the event, the failing step (from the jobs document) and
the failing tests (from the downloaded job log). Both the `issue create` path and the `issue comment`
path write that same body (spec: "Main-run failure reporting").

The body ends with a standing paragraph that mixes two audiences: `Triage the failing step.` is the
worker's job, and the next sentence — *"If it is a runner flake, rerun the run and comment what you saw
instead of opening a second card."* — is not. A worker in a lane has no GitHub credentials and cannot run
`gh`, so a card that ends on that sentence reads as an unmet acceptance item and the card parks.
#1069 and #1064 parked exactly there.

In-force constraints: ADR-0037 (the gate is sized by event; no job set, trigger or verdict changes here)
and ADR-0038's reporting layer. Neither is revisited.

Component view of the one function this change touches (lightweight C4, ASCII):

```
  run's jobs JSON --->  report()  --->  issue_body()  --->  gh issue create / comment
  job log          /                                  |
                                                    body:
                                                      The <event> `ci.yml` run failed in **<job>**.
                                                      Run: <url> / Commit: <sha>
                                                      The failing step is **`<step>`**.
                                                      The log names these failing tests: <names>
                                                      This job carries ... Triage the failing step.
                                                      ## Maintainer steps          <-- new
                                                      If it is a runner flake, rerun ...
```

## Goals / Non-Goals

**Goals**

- The card's acceptance prose asks only what its worker can do.
- The person-only instruction is still on the card, verbatim, under `## Maintainer steps`.
- The card keeps naming the job, the run link, the step and the tests.

**Non-Goals**

- No change to which jobs are filed, to the milestone, to the area label, or to the duplicate rule.
- No change to the run's job summary or log lines.
- No new problem statement about *why* a step failed; that is the annotations' job (#942, #948).

## Decisions

1. **One unconditional section, after the prose.** The flake instruction belongs to every card the
   reporter files, so `issue_body()` appends it under `## Maintainer steps` on every path, instead of a
   conditional section whose presence depends on the job. A body whose shape does not vary is one a test
   can pin and a reader can trust.
2. **The prose keeps `Triage the failing step.`** Triaging is the worker's first action; dropping it
   would lose the instruction that the card exists to carry.
3. **The instruction text is unchanged.** Same words, one heading further down, so a person who knew the
   old card finds the sentence and a worker no longer reads it as its own.
4. **Assert the two halves in the self-test.** One assertion that the body carries `## Maintainer steps`
   with the instruction under it, and one that the prose above the heading does not carry it — a single
   positive assertion would pass on a body that says the sentence twice.
5. **The requirement, not just the script.** The card's shape is spec'd in the "Main-run failure
   reporting" requirement beside the milestone and area-label rules, so a later change that moves the
   section is a spec change with a delta, not a free edit.

## Risks / Trade-offs

- **A card body that now has a heading** could be read as a template change by a consumer of the body
  text. Nothing parses card bodies in this repository; the duplicate check keys on the title, not the
  body (`existing_issue()`), so the shape is safe to change.
- **The section is unconditional**, so a card for a failure that is plainly not a flake carries it too.
  That is the current body's behaviour as well — the sentence always came with the prose.

## Migration Plan

None. The next card the reporter files carries the new body; cards already open keep theirs.

## Open Questions

None. The one ambiguity the card leaves — whether the triage sentence itself moves — is answered above
(point 2): triage is the worker's, the rerun is the person's.
