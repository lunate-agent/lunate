## Context

`ci-capacity-retry.yml` currently runs on `workflow_run: completed` and reruns a capacity-cancelled
CI run's failed jobs once, at attempt two. GitHub cancels a job that no hosted runner acquired in
about fifteen minutes; the macOS arm64 pool is bimodal, so a run can lose one leg while sibling
macOS legs are served. Two hours apart cannot be a sleep inside a job, and GitHub has no native
delayed rerun. The existing reporter reads jobs with `filter=all` and knows a never-acquired job by
its `cancelled` conclusion, zero steps and `runner_id: 0`; `ci-ok` and `smoke.yml` still require a
cancelled macOS leg to have succeeded.

## Goals / Non-Goals

**Goals:**

- Retry a capacity-cancelled run up to three attempts, at least two hours apart, without retrying a
  leg that ran and failed.
- Hold the attempt count in GitHub's run state (`run_attempt`) and the pacing in the scheduled
  re-check, with no repository-side state to lose.
- Make `ci-ok` and the release smoke gate count a never-acquired macOS leg as not run once the
  capacity budget is spent, carrying the capacity note.
- Keep the flake retry's single rerun and the capacity retry disjoint.

**Non-Goals:**

- No change to the flake retry budget or the issue-filing rules for failures that ran.
- No change to Linux or Windows gating: a cancelled leg there stays red.
- No product source, public API or NuGet change.

## Decisions

### A scheduled re-check scans recent runs and reruns due ones

`ci-capacity-retry.yml` runs on a schedule (every fifteen minutes) plus manual dispatch. It lists
recent completed `CI` and `Smoke` workflow runs within a bounded window, filters to eligible events
(CI `push`/`schedule` on `main`; Smoke `workflow_dispatch`), and for each candidate reads its jobs
with `filter=all`. The pure decision in `scripts/ci-issue-triage` says `retry` only when the current
attempt is a capacity red and `attempts_spent < 3`; a leg that ran and failed returns `stop` at any
attempt count. The workflow additionally requires at least 7,200 seconds since the last job of the
current attempt completed, then calls `rerun-failed-jobs`.

- **Where pacing lives:** each scheduled tick computes elapsed time from the jobs document; no sleep
  job and no external timer.
- **Where the attempt count lives:** GitHub's `run_attempt` on the run, read from the run list and
  passed to the pure decision as attempts spent. A rerun increments it atomically.
- **Why not a fixed delayed dispatch:** GitHub has no delayed dispatch API, and a dispatch fired
  from `workflow_run` would fire immediately. A schedule that polls is the native delayed mechanism.
- **Bounded window:** only runs created in the recent window (twelve hours) are considered, so
  deploying the workflow does not replay historical capacity-red runs.

### One classification for retry and not-run

`scripts/ci-issue-triage` owns the never-acquired test (conclusion `cancelled`, present empty steps,
and `runner_id: 0` or an explicit empty `runner_name`) and the capacity test. The retry decision is a
pure function over jobs JSON plus attempts spent. A second pure gate decision reports whether every
red job of the current attempt is a never-acquired macOS job (ignoring derived gate jobs) once the
budget is spent. `ci-ok` and `scripts/smoke-gate` both call that decision; a ran-and-failed macOS job
or a cancelled Linux/Windows job returns no not-run note and keeps the gate red.

```mermaid
flowchart LR
  Schedule[ci-capacity-retry schedule] -->|recent runs + jobs| Triage[ci-issue-triage pure decisions]
  Schedule -->|due capacity red| Rerun[rerun-failed-jobs]
  CI[ci.yml jobs] -->|jobs.json| CiOk[ci-ok.sh]
  CiOk --> Triage
  Smoke[smoke.yml jobs] -->|jobs.json| SmokeGate[smoke-gate]
  SmokeGate --> Triage
  Triage -->|not run capacity| Note[not run runner capacity note]
```

### Gate behavior at the spent budget

`ci.yml`'s `ci-ok` job fetches its run's jobs with `filter=all` and passes the file and run attempt
to `ci-ok.sh`. When the gate decision returns never-acquired macOS legs at the spent budget,
`ci-ok.sh` treats the cancelled verify/perf results as satisfied and prints the
`not run (runner capacity)` note. `smoke.yml` gains a `smoke-gate` aggregate job that reads the
same jobs document through `scripts/smoke-gate`; it passes on the same condition, prints
`not run (runner capacity)` and writes `macOS smoke not run: capacity` to the run summary that the
release record reads.

## Risks / Trade-offs

- [Schedule delay makes a retry arrive later than exactly two hours] -> The check requires at least
  two hours elapsed; a tick granularity of fifteen minutes adds at most the tick interval, which is
  conservative and never retries early.
- [A gate could pass a real macOS failure as capacity] -> The not-run decision requires
  `cancelled`, present empty steps, empty runner identity and an explicit macOS job, and rejects any
  ran-and-failed or non-macOS red in the same attempt.
- [A scheduled workflow could retry a historical run] -> Discovery is bounded to runs created in the
  last twelve hours and requires `status: completed` and `run_attempt < 3`.
- [A rerun in flight could be retried again by the next tick] -> Only completed runs with
  `conclusion: failure` and elapsed time from completed jobs are eligible.

## Migration Plan

The workflow change takes effect when merged to `main` (schedules run from the default branch).
There is no stored state to migrate; existing runs remain red and are not replayed because they fall
outside the twelve-hour discovery window.

## Open Questions

None.
