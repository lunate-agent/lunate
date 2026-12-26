## Context

`ci-capacity-retry.yml` retries a capacity-cancelled run through a scheduled re-check that holds the
attempt count in GitHub's `run_attempt`. The archived `capacity-retry-three-attempts` change introduced
that mechanism with `CAPACITY_ATTEMPT_BUDGET = 3`, a workflow filter excluding `attempt >= 3`, and gate
and reporter thresholds at attempt three. The 2026-12-25 maintainer Decision says the not-run treatment
applies **after three retries**, so with `run_attempt=1` as the initial run the retries are attempts
2, 3 and 4 and the gate treatment applies on attempt 4.

## Goals / Non-Goals

**Goals:**

- Keep one threshold constant shared by the retry decision, the scheduled filter, the reporter, `ci-ok`
  and the smoke gate: three retries after the initial run.
- Retry at attempts 1-3 and treat a never-acquired macOS leg as not run at attempt 4.
- Cover the boundary in the existing captured-fixture decision and gate tests.

**Non-Goals:**

- No change to the two-hour pacing, the scheduled re-check mechanism, the never-acquired classifier,
  the flake retry, Linux/Windows gating or the issue-filing rules.
- No product source, public API or NuGet change.

## Decisions

### A four-attempt budget expresses three retries

`CAPACITY_ATTEMPT_BUDGET = 4` means four attempts in all: the initial run plus three retries.
`attempts_spent < 4` means attempts 1-3 retry; `attempts_spent >= 4` means the retries are spent and
the not-run gate treatment applies. The workflow's candidate filter uses the same boundary
(`attempt >= 4` is excluded), and the reporter's `CAPACITY_ATTEMPT_BUDGET=4` defers at attempts 1-3
and reports the retry spent at attempt 4. This keeps one comparison (`< budget`) in every place rather
than mixing `<= 3` and `> 3`.

### The archived change is a record; this change corrects the synced specs

The archived `capacity-retry-three-attempts` change stays untouched as history. This change carries the
corrected threshold in its own delta specs so `openspec archive` syncs the main `ci-pipeline` and
`distribution` specs from the CLI.

```mermaid
flowchart LR
  Run["run_attempt N (initial N=1)"] --> Decision["ci-issue-triage: retry_decision"]
  Decision -->|N < 4 and capacity red| Rerun["ci-capacity-retry rerun-failed-jobs"]
  Decision -->|N = 1,2,3| Reporter["reporter defers"]
  Decision -->|N >= 4| Gate["ci-ok / smoke-gate: not-run macOS treatment"]
  Gate --> Note["not run (runner capacity)"]
```

## Risks / Trade-offs

- A capacity red now waits up to eight hours (initial plus three two-hour gaps) before the gates pass
  it as not run -> this is the maintainer's chosen retry budget; the scheduled re-check and the reporter
  still surface the abandoned legs in the run summary at every attempt.
- A stale hard-coded `3` in another script could disagree with the pure decision -> grep and tests pin
  the shared threshold in the workflow, reporter and gates.

## Migration Plan

The workflow change takes effect when merged to `main` (schedules run from the default branch). Existing
runs in the twelve-hour discovery window are judged by their `run_attempt`; no stored state changes.

## Open Questions

None.
