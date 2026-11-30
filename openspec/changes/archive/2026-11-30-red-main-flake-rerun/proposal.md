## Why

A red `main` run files its card on the first attempt, so a runner flake or an infra hiccup becomes a
task: `perf (macos-latest)` went red in run 46380909002 on `52ebe30734` at 376 ms on a busy pool, a
measurement the same job passed on a retry the run before, and it was filed as #1069. #889 delivered the
filing; the rerun that should come before it exists only for a runner shortage
(`.github/workflows/ci-capacity-retry.yml`), so for a flake the only remedy is the sentence in the card
telling a person to rerun the run by hand.

## What Changes

- A red `main` run SHALL be rerun once before anything is filed: at its first attempt the reporter defers
  every ordinary red instead of filing, exactly as it already defers a capacity red, and the run's failed
  jobs are rerun once by a workflow that fires when the run completes.
- The card SHALL be filed only for a red that is still red in the rerun, and its body SHALL name both
  runs (the first red attempt and the rerun) instead of one run link.
- A leg that was red in the first attempt and passed in the rerun SHALL file no card; when a card for that
  leg is already open, the reporter SHALL comment on it with what happened, never open a second card.
- The capacity retry SHALL keep its own behaviour: a run whose red jobs never acquired a runner is still
  retried once, still never filed, and its second attempt still says the retry is spent. The two retries
  SHALL be disjoint, so one run is retried at most once.
- The reporter SHALL read the run's jobs across attempts, so the first red and the rerun are both in the
  document it decides from.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `ci-pipeline`: the "Main-run failure reporting" requirement gains the rerun-before-filing rule — the
  deferral at the first attempt, the card only after a red rerun with both runs named, the flake that
  passes on the rerun, and the capacity retry's unchanged behaviour with the two retries disjoint. The
  sentence "a red job that ran SHALL NEVER be retried this way" is replaced by the flake retry it now has.

## Impact

- `.github/workflows/ci-flake-retry.yml` (new): a `workflow_run` retry for a red `main` push or nightly
  that is not a capacity red, mirroring `ci-capacity-retry.yml`'s trigger, budget and one side effect.
- `.github/workflows/ci.yml`: the reporter reads the run's jobs with `filter=all`, so both attempts are in
  the document.
- `scripts/ci-issue-triage`: the red-job decisions take a run attempt, and two new pure decisions answer
  "is this red a flake?" (the complement of a capacity red) and "which first-attempt legs passed in the
  rerun?".
- `scripts/nightly-issue.sh`: the ordinary red defers at the first attempt, files at the budget with both
  runs in the body, and comments on an open card for a leg the rerun cleared.
- `scripts/nightly-issue-test.sh` and a new `tests/scripts/test_ci_flake_retry.py`: the three paths
  (flake passes, flake persists, capacity unchanged) and the retry workflow's wiring.
- `CONTRIBUTING.md`: the red-run paragraph gains the rerun-first rule.
- No product code, no public API, no NuGet dependency, no gate verdict.

## Intent decisions

The grill-me questions, answered from the card, the specs and the code (nobody answers an unattended run):

1. **Who reruns the run, since it cannot rerun itself?** A workflow triggered by `workflow_run:
   completed`, as the capacity retry already is. GitHub accepts a rerun only for a completed run, and
   every job of `ci.yml` runs inside the run it would have to rerun.
2. **Why must the reporter fail at the first attempt?** `rerun-failed-jobs` reruns only failed jobs, so a
   reporter that exited green would not run in the rerun and could never file the card. The capacity
   deferral already fails for exactly this reason; the ordinary red now defers the same way.
3. **Does every red get the rerun, or only a red that looks flaky?** Every red. A "looks flaky" heuristic
   would need the judgement the rerun makes; the card asks for the rerun once for a red `main` run, as a
   person does by hand today.
4. **One retry workflow or two?** Two, with disjoint decisions. The card says the capacity retry keeps its
   own behaviour and the two do not double-retry the same run; a second workflow that acts only when the
   red is not a capacity red keeps `ci-capacity-retry.yml` literally unchanged and makes the disjointness
   the decision's, not a run-time race's.
5. **What does "names both runs" mean when the rerun is the same run id?** The same run's first attempt and
   its rerun: the card body names `.../attempts/1` (the first red) and `.../attempts/<current>` (the
   rerun), and keeps the plain run link.
6. **How does the reporter know the first attempt was red once the rerun passed?** It reads the jobs with
   `filter=all`, which returns every attempt's jobs with their `run_attempt`, and decides the current
   attempt's reds and the previous attempt's reds from that one document.
7. **What is filed when the first attempt was red and the rerun is red in a different leg?** A card for
   the leg red in the rerun, whose body still names both runs (the run was red at both attempts), and a
   comment on the open card of any first-attempt leg the rerun cleared.
8. **What if a first-attempt red leg has no open card and passes in the rerun?** Nothing is filed: the
   rule is "no card for a red that passed on the rerun", and a comment needs a card that exists. The run's
   log and summary name what happened.
9. **Does the capacity retry change at all?** No. It still retries its run's failed jobs once, still files
   nothing, and still says at the second attempt that the retry is spent and a rerun is the remedy. Its
   decision is unchanged and its wiring test stays as it is.
10. **Does an ordinary red's retry also pick up an abandoned leg?** Yes: `rerun-failed-jobs` reruns every
    failed job, so an abandoned leg beside a red that ran gets the rerun it would have had from the
    capacity path, and the flake retry's summary names it as the capacity red it is not.
11. **What if the retry workflow never fires?** The deferral is loud — the run summary and the log say no
    card is filed until the rerun, and the reporter job is red — so the missing rerun is visible as a red
    reporter rather than a silent green. A card cannot be filed without a second attempt, which is the
    same trust the capacity path has placed in its workflow since #923.
12. **What is the budget?** One rerun, `RETRY_BUDGET=2`, the constant the capacity path already holds: a
    run at its second attempt is retried by neither workflow, so a flake costs one extra attempt and never
    a loop.
13. **Does a config or version change the rerun needs?** No; the events, branch and conclusion are the
    same as the capacity retry's (`push` or `schedule`, `main`, `failure`), so a pull request and a merge
    group are never rerun.
14. **Is this an architecture decision?** No: CI reporting wiring only, no loop, tool contract, protocol or
    dependency changes. It needs no ADR.
15. **Does the product change?** No user-visible product behaviour; the change is how the repository
    reports its own red `main` runs, and it ships as a `ci-pipeline` delta.
