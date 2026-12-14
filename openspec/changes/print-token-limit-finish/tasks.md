# Tasks

## 1. A token-budget stop is reported as a finished run (test first)

- [ ] 1.1 Add the failing test `A_token_budget_stop_reports_its_finish_reason` to
      `tests/Lunate.Coding.Tests/Print/PrintModeTests.cs`: a scripted run that answers partially, asks
      for a tool call and reports usage, with the harness given `TokenBudget = 1` through
      `PrintModeOptions.ConfigureHarness`, so the harness ends with `RunFinished(token_limit)` before
      the second model call. Assert stdout carries the partial answer, stderr names the token limit,
      the exit code is 1, and no diagnostic says the run ended without a finish event.
- [ ] 1.2 Add the failing case `An_unmapped_finish_reason_is_reported_as_itself` to
      `PrintRunSummaryTests`/`PrintModeTests`: a terminal event with a reason print mode does not map
      is diagnosed with that reason, never as a missing finish event.
- [ ] 1.3 Add `ConfigureHarness` to `PrintModeOptions` and apply it to the composed
      `AgentHarnessOptions` before `new AgentHarness(…)`, mirroring
      `InteractiveSession.ConfigureHarness`.
- [ ] 1.4 Handle `StopReasons.TokenLimit` in `PrintMode.Finish`: write the answer, emit one warning
      notice naming the token limit, return 1. Split the default branch so "the run ended without a
      finish event." is only printed when the stream carried no stop reason, and a non-null unmapped
      reason is reported by name with exit 1.

## 2. Specs, docs and archive

- [ ] 2.1 `dotnet csharpier format .`; run the `PrintModeTests` and `PrintRunSummaryTests` filters.
- [ ] 2.2 `changes/<pr>.md`: the release note under `### Fixed`.
- [ ] 2.3 `openspec validate print-token-limit-finish --strict`, then `openspec validate --all --strict`.
- [ ] 2.4 `openspec archive print-token-limit-finish --yes` as the branch's last commit.
