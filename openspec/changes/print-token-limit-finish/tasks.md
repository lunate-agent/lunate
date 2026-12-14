# Tasks

## 1. A token-budget stop is reported as a finished run (test first)

- [x] 1.1 Add the failing test `A_token_budget_stop_reports_its_finish_reason` to
      `tests/Lunate.Coding.Tests/Print/PrintModeTests.cs`: a scripted run that answers partially, asks
      for a tool call and reports usage, with the harness given `TokenBudget = 1` through
      `PrintModeOptions.ConfigureHarness`, so the harness ends with `RunFinished(token_limit)` before
      the second model call. Assert stdout carries the partial answer, stderr names the token limit,
      the exit code is 1, and no diagnostic says the run ended without a finish event.
- [x] 1.2 Add `tests/Lunate.Coding.Tests/Print/PrintFinishTests.cs` for the branches a scripted run
      cannot reach: the token-budget stop (answer kept, limit named, exit 1), a stream without a stop
      reason (the no-finish diagnostic, exit 1) and a reason print mode does not map (reported by
      name, never as a missing finish event, exit 1). `Finish` becomes `internal` so the dispatch is
      tested where it is written rather than through a reflection shim.
- [x] 1.3 Add `ConfigureHarness` to `PrintModeOptions` and apply it to the composed
      `AgentHarnessOptions` before `new AgentHarness(…)`, mirroring
      `InteractiveSession.ConfigureHarness`.
- [x] 1.4 Handle `StopReasons.TokenLimit` in `PrintMode.Finish`: write the answer, emit one warning
      notice naming the token limit, return 1. Split the default branch so "the run ended without a
      finish event." is only printed when the stream carried no stop reason, and a non-null unmapped
      reason is reported by name with exit 1.

## 2. Docs, changelog and archive

- [x] 2.1 `docs/print.md`: the exit-code table names a `token_limit` stop under code 1.
- [x] 2.2 `dotnet csharpier format .`; run the `PrintModeTests`, `PrintRunSummaryTests` and
      `PrintFinishTests` classes.
- [x] 2.3 `changes/1190.md`: the release note under `### Fixed`.
- [x] 2.4 `openspec validate print-token-limit-finish --strict`, then `openspec validate --all --strict`.
- [x] 2.5 `openspec archive print-token-limit-finish --yes` as the branch's last commit.
