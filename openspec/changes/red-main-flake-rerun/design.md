## Context

`scripts/nightly-issue.sh` reports a red `main` run: it reads the run's jobs, decides which are red, and
files one card per job (or comments on the open one). Today it files on the run's first attempt for every
red that ran, so a runner flake becomes a card. Run 46380909002's `perf (macos-latest)` failed the startup
budget at 376 ms on a busy pool — a measurement the same job passed on a retry in the run before — and was
filed as #1069.

The capacity path already has the missing half: for a red whose jobs never acquired a runner the reporter
defers at the first attempt (it fails, so the rerun includes it), and
`.github/workflows/ci-capacity-retry.yml` reruns the run's failed jobs once via
`POST …/rerun-failed-jobs`, after which the reporter succeeds and says a rerun is the remedy. For a flake
the only remedy in the code is the sentence in the card telling a person to rerun.

Three facts shape the change:

- **A run cannot rerun itself.** GitHub accepts a rerun only for a completed run, and the reporter is a job
  of the run. Whatever retries a flake has to be a workflow `workflow_run: completed` triggers.
- **`rerun-failed-jobs` reruns only failed jobs.** The reporter must therefore be one of the first
  attempt's failures, or it would not run in the rerun at all.
- **A rerun is the same run id.** The first red and the rerun are two attempts of one run, so "names both
  runs" means both attempt links (`…/runs/<id>/attempts/1` and `…/attempts/2`), and the reporter needs the
  first attempt's jobs when the rerun is green.

## Goals / Non-Goals

**Goals:**

- A red `main` run's failed jobs are rerun once before anything is filed, and the card is filed only if
  the rerun is red again, with both attempts named in its body.
- A leg the rerun cleared files no card and comments on that leg's open card when one exists.
- The capacity retry keeps its behaviour and the two retries never touch the same run.
- The decisions stay pure in `scripts/ci-issue-triage`, which the reporter's self-test and a wiring test
  exercise without a network.

**Non-Goals:**

- Retrying inside a job: `scripts/verify.sh` and the gate's test runner already own the in-job flake retry
  and its ledger.
- Retrying a pull request or merge-group run: neither runs macOS, both are re-triggered by a push, and the
  reporter does not report them.
- Changing the matrix, a budget, a timeout or a gate verdict: the rerun adds one attempt, nothing else.
- Filing a card for a capacity red in any attempt: unchanged from #923.

## The flow

Plain Mermaid `sequenceDiagram`, the flake path beside the capacity path:

```mermaid
sequenceDiagram
    participant GH as GitHub Actions
    participant Run as ci.yml (attempt 1)
    participant Rep as red-main-issue
    participant Flake as ci-flake-retry.yml
    participant Cap as ci-capacity-retry.yml

    GH->>Run: push to main / nightly
    Run->>Rep: a job ran and failed
    Rep->>Rep: --flake-json says flake → summary names the red jobs
    Rep-->>GH: exit 1 (the reporter must be in the rerun)
    Run-->>Flake: workflow_run completed, attempt < 2
    Flake->>GH: POST rerun-failed-jobs
    Run-->>Cap: workflow_run completed, attempt < 2
    Cap->>Cap: --capacity-json says flake, not capacity → no rerun
    GH->>Run: attempt 2, failed jobs only
    Run->>Rep: jobs document with filter=all (both attempts)
    Rep->>Rep: rerun red again → card naming attempts 1 and 2
    Rep->>Rep: rerun green → comment the open card, no new card
```

The capacity red keeps the same picture with the roles of the two retry workflows swapped: only
`ci-capacity-retry.yml` reruns it, and the second attempt still files nothing.

## Decisions

**A second retry workflow, disjoint from the capacity one — not a widened capacity retry.** The card says
the capacity retry keeps its own behaviour and the two must not double-retry a run. A second
`workflow_run` workflow whose decision is the capacity decision's complement keeps
`ci-capacity-retry.yml` byte-for-byte as it is, and makes the disjointness a property of the decision
rather than of two steps racing to rerun the same run. Both workflows carry the same trigger, the same
`run_attempt < 2` guard and the same single `rerun-failed-jobs` call, so neither can rerun a run twice.
Alternative considered: one workflow that reruns any red run and lets the reporter decide what to file. It
is fewer lines, but it rewrites the capacity retry's decision and its wiring test for no gain, and a
single workflow's "capacity or flake" branch is exactly the two decisions anyway.

**The flake decision is the complement of the capacity decision.** `--flake-json` prints `flake` for a red
run that has at least one red job which is neither abandoned nor derived, and for a red run whose only red
jobs are derived ones; it prints nothing for a green run or a capacity red. Because it is defined as "red
and not capacity", the two workflow decisions cannot both act on one run. It also keeps the derived-only
red (`ci-ok` red with every leg green) in the retried set, which the aggregate's own card then follows.

**The reporter fails at the first attempt for a flake, as it already does for capacity.**
`rerun-failed-jobs` reruns only failed jobs, so a reporter that exited green at attempt 1 would never
observe attempt 2. Deferring means: write the red jobs and the promise of a rerun into the job summary,
print the same on stderr, and exit 1. No `gh` write call is made at attempt 1.

**Both attempts are read in one document (`filter=all`).** The reporter decides the *current* attempt's
reds (what to file), the *previous* attempt's reds (what to comment on in the rerun's log) and, when a leg
was red before and is not now, the flake-passed comment — all from the same jobs document. Purity stays in
`ci-issue-triage`: every decision takes `--attempt N`, and a document with no `run_attempt` field (the
`filter=latest` shape, and every existing fixture) is read as one attempt, so nothing that reads a jobs
document today changes its answer.

**Naming both runs in the card body.** At the budget the body keeps the plain `Run:` line and adds the
first red attempt and the rerun as attempt links, so a reader of the card can open either attempt. When the
current attempt is red in a leg that was green in the first attempt, the wording still names both attempt
links: the *run* was red at both attempts, which is the fact the card records.

**The flake-passed comment is per leg, and only on a card that exists.** For every leg red in the previous
attempt and not red now, the reporter looks up the open card by the job's title and comments what happened;
with no open card it does nothing but name the leg in the log and the summary. `gh issue create` is never
called for a leg that passed the rerun.

## Risks / Trade-offs

- **A red card now waits for a second attempt.** A genuine failure is filed one attempt later, and the
  fix still lands in the same session. That is the trade the card asks for and the capacity path already
  makes.
- **The retry workflow is the single point of failure.** If it never fires, no card is ever filed for an
  ordinary red. Mitigation: the reporter job is red at attempt 1 and its summary says a rerun is pending,
  so a missing rerun shows as a red reporter rather than a silent green, and the workflow's wiring is
  pinned by `tests/scripts/test_ci_flake_retry.py` beside the capacity one.
- **A capacity red at attempt 2 after an ordinary first attempt** loses the flake-passed comment for a leg
  the rerun cleared, because the capacity path still opens and writes nothing at any attempt. It keeps the
  capacity rule intact and the leg's first attempt is still in the run's log; the alternative — commenting
  from the capacity path — would change the behaviour #923 pinned.
- **`filter=all` grows the jobs document.** It is one page more in the worst case, and the reporter only
  reads it.

## Migration Plan

No data or session format changes. The new workflow is active once the branch is on `main`; until then the
reporter's deferral is the only visible change on the branch's own runs, and those are pull request runs,
which the reporter does not report on. A rollback is deleting `ci-flake-retry.yml` and restoring the
reporter's attempt-1 filing: a `git revert` of the change, with no state to migrate.

## Open Questions

None. No in-force ADR is revisited: the change touches no budget, matrix size, runner label, tool contract,
protocol or dependency, only the red-run reporter's workflow wiring.
