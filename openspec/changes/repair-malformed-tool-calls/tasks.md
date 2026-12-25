## 1. Tests first

- [ ] 1.1 Add harness tests that feed each broken shape through the production read path — trailing text after
      the object, a single-quoted object, an unescaped newline inside a string value, a call wrapped in prose and
      a call inside a code fence — and assert the tool executes with the expected arguments.
- [ ] 1.2 Add a test that a valid call is untouched: its `ToolCallArgs` arguments JSON is byte-identical and the
      repair pass records no change.
- [ ] 1.3 Add a test that an unrepairable fragment is retried exactly once: the first error result carries the
      parse error and raw fragment, the second malformed attempt fails clearly naming the tool/parse error/fragment,
      the tool never runs, and the history keeps both failed tool results.
- [ ] 1.4 Add a test that a repaired edit-like call records repaired arguments and a non-error result, while an
      unrepairable edit-like call records an error result, so the eval's failed-edit and step counts stay honest.
- [ ] 1.5 Add a parallel read-only batch test with a repaired malformed call and an unrepairable call, and update
      the existing malformed-argument tests for the first-error wording.

## 2. Implementation

- [ ] 2.1 Add an internal argument read/repair helper that extracts the balanced candidate object, repairs the
      listed shapes without re-typing values, parses strictly and returns the repaired JSON, parsed element,
      parse error, offending fragment and repaired flag.
- [ ] 2.2 Wire `ReadArguments` and both `AgentHarness.Tools` and `AgentHarness.ParallelTools` to the helper:
      emit repaired JSON in `ToolCallArgs` when repaired, keep valid arguments byte-identical, and keep the raw
      fragment on failure.
- [ ] 2.3 Add the per-malformed-call retry accounting and the two error results (retry invitation with parse
      error and raw fragment; clear failure naming tool, parse error and offending fragment) and ensure the
      failed call result is appended to history/session.
- [ ] 2.4 Update docs (`docs/dev/guide.md`, `docs/json-events.md`, `eval/README.md` if needed) for repaired
      arguments and the retry/failure stages.

## 3. Verification and archive

- [ ] 3.1 Run the touched test classes, `dotnet csharpier format .`, `openspec validate
      repair-malformed-tool-calls --strict`.
- [ ] 3.2 Add `changes/<pr>.md` and archive the change as the last commit after verification.
