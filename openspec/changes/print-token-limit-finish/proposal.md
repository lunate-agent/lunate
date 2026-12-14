## Why

Print mode's finish dispatch is a string switch over `RunFinished.StopReason` that handles `stop`,
`length`, `step_limit`, `cost_limit`, `time_limit` and `cancelled`, and sends every other value to a
default branch that prints "the run ended without a finish event." The harness also emits the
documented `token_limit` reason — a run whose configured token budget was spent before a model call
(`src/Lunate.Agent/Loop/AgentHarness.cs:640,652`) — so a print run that hits it reports a missing
terminal event it did receive. The run is not missing a finish; it stopped at a known limit, and the
diagnostic says something untrue about it.

## What Changes

- Print mode handles `RunFinished(token_limit)` as a finished run: the final answer (when there is
  one) is written to stdout, stderr carries one diagnostic naming the token limit, and the exit code
  stays 1 — the print-mode contract's "failure before a clean finish" — as before, so a script that
  already treats a budget stop as a failure keeps working.
- The "the run ended without a finish event" diagnostic is narrowed to what it names: a stream that
  carried no stop reason at all. A non-null reason print mode does not map is reported with that
  reason instead of claiming that no finish event arrived.
- The `print-mode` spec states the mapping, so the exit code and the diagnostic are the contract
  rather than a default branch's accident.
- Print mode gets the same `ConfigureHarness` seam `InteractiveSession` already has, so a test can
  hand the run a token budget. A print run wires no top-level budget today, which is why the reason
  was reachable but untested.
- **Not in this change:** the finding's "smallest fix" also proposes making the seven `RunFinished`
  reasons a C# 15 union. That is a change to the contract's shape, which ADR-0043 governs and
  `AGENTS.md` reserves for the maintainer's sign-off; it is reported as a follow-up instead of being
  taken here. The behaviour above and its test do not depend on it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `print-mode`: a `token_limit` stop is reported as a finished run with its own diagnostic and exit
  code 1, and the no-finish diagnostic is reserved for a run that received no stop reason.

## Impact

- `src/Lunate.Coding/Print/PrintMode.cs` (finish dispatch and the harness seam),
  `tests/Lunate.Coding.Tests/Print/PrintModeTests.cs`.
- `openspec/specs/print-mode/spec.md` through this change's delta.
- No public API, no session or event format, no golden fixture, no dependency, no new NuGet package.
