## Context

`PrintMode.RunAsync` streams the harness's events into a `PrintRunSummary` and, when the run ends,
`Finish` maps the summary's stop reason onto stdout and an exit code. The mapping is a switch over
the `StopReasons` string constants: `stop` → 0, `length`/`step_limit` → 2, `cost_limit` → 3,
`time_limit` → 4, `cancelled` → 130, and a default branch that reports a missing terminal event and
exits 1. `token_limit` is a documented reason (`agent-events`) and the harness emits it, but no case
names it, so a token-budget stop takes the default branch and claims `RunFinished` never arrived.

```text
AgentHarness ── RunFinished(token_limit) ──► PrintRunSummary.StopReason
                                                        │
                                              Finish(summary)
                                              ├─ stop                → stdout answer, 0
                                              ├─ length/step_limit   → stdout answer, 2
                                              ├─ cost_limit          → stdout answer, 3
                                              ├─ time_limit          → stdout answer, 4
                                              ├─ cancelled           → 130
                                              └─ default             → "no finish event", 1   ← token_limit
```

A print run composes its harness without `TokenBudget`, so the branch is only reachable when the
options carry a budget; the other modes' top-level runs are the same. The `PrintModeOptions` seam
that `InteractiveSession` already has for tests (`ConfigureHarness`) is absent, which is why the
default branch went unnoticed.

## Goals / Non-Goals

**Goals:**

- A `token_limit` terminal event is a finished run in print mode: the answer is written, the
  diagnostic names the limit, the exit code stays 1.
- The no-finish diagnostic only ever describes a stream that carried no stop reason.
- A test drives the real harness into `token_limit` and asserts stdout, stderr and the exit code.

**Non-Goals:**

- Reshaping `RunFinished`'s reason from a string into a C# 15 union. ADR-0043 makes the contract's
  shape a maintainer decision and `AGENTS.md` asks for sign-off; changing it here would also break
  every public event construction site and move the API version. It is a follow-up.
- Changing any other reason's exit code, or turning a budget stop into a success.
- Offering subagents (whose `token_limit` results already exist) in print mode.

## Decisions

- **Explicit case, no shared table.** `case StopReasons.TokenLimit:` sits beside the other five and
  writes the answer, emits one warning notice and returns 1. A mapping table or an enum round-trip
  would hide the exit codes from the place the print-mode contract is written down, and the file is
  the contract's only implementation. Rejected: deriving the exit code from the reason's prefix
  (`*_limit` → 2, 3, 4) — the spec assigns those numbers per reason, not per family.
- **Diagnostic text** is `the run stopped at the token limit.`, the wording `TurnNotifier` already
  uses for the interactive notice ("stopped at the token limit"), so the two frontends describe the
  same event the same way. It is a `UserNotice` at `Warning`, like the step, cost and time limits, and
  lands on stderr only — stdout stays the answer.
- **Exit code 1, unchanged.** The card keeps the current failure code and the print-mode contract's
  list has no `token_limit` entry, so it remains "a failure before a clean finish". A budget stop is
  not a length cut-off (2): the run stopped before a model call, with no cut-off answer to report.
- **The default branch splits.** `StopReason is null` keeps "the run ended without a finish event."; a
  non-null reason keeps its own truthful diagnostic naming the reason. This is the second half of the
  finding — an unmapped reason must not masquerade as a missing event — and costs one branch.
- **`ConfigureHarness` seam on `PrintModeOptions`.** The record already carries test seams
  (`Factory`, `SettingsPath`, `Clipboard`, `TimeProvider`), and `InteractiveSession.ConfigureHarness`
  is the established shape for "the harness options a test needs". It is applied to the composed
  `AgentHarnessOptions` immediately before the harness is built; production leaves it null.

## Risks / Trade-offs

- [A new reason in `StopReasons` again lands in the default branch] → the default branch now reports
  the reason by name and exits 1, so the worst case is an un-pinned exit code, never a false "no
  finish event"; the union follow-up removes the class of bug.
- [The `ConfigureHarness` seam lets a test change any harness option] → it is internal to
  `Lunate.Coding` (the options record is `internal`), mirrors the session's seam, and production never
  sets it.
- [Wording drift with `TurnNotifier`] → both strings say "at the token limit"; a change to one is
  visible in the other's test.

## Migration Plan

No data, session or wire format moves. A script that already treats exit 1 as a failure is unchanged;
one that reads the diagnostic now reads a true sentence instead of "ended without a finish event".

## Open Questions

- Whether `RunFinished.StopReason` should become a C# 15 union (the card's smallest fix) is a
  contract-shape decision under ADR-0043 and needs the maintainer's sign-off; it is not decided here.
