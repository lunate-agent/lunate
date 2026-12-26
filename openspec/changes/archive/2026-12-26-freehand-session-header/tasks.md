## 1. FreeHand session header (test first)

- [x] 1.1 Add a fixture runtime provider request builder and a test that staging injects the
      request-header hook into the staged copy only, never the cached source.
- [x] 1.2 Add a test that a staged FreeHand request to a local HTTP endpoint carries
      `x-opencode-session` derived from the run id, arm and instance, and differs across runs.
- [x] 1.3 Implement run-derived session header config and staged runtime request-header injection
      in `scripts/eval/swebench_freehand.py`.

## 2. Provider rejection classification

- [x] 2.1 Add a MissingSessionID fixture and tests that the shared classifier and the FreeHand arm
      record HTTP 400 `MissingSessionID` as a `rejected` infrastructure failure naming the provider
      and its error, not an arm result.
- [x] 2.2 Implement `classify_provider_rejection` in `scripts/eval/swebench_infra.py` and
      FreeHand evidence classification in `scripts/eval/swebench_freehand.py`.

## 3. Docs, verification and archive

- [x] 3.1 Update `eval/README.md` with the FreeHand session header and rejection classification.
- [x] 3.2 Run the touched Python test classes, `openspec validate freehand-session-header --strict`,
      `dotnet csharpier check .` and `openspec validate --all --strict`.
- [x] 3.3 Write `changes/<pr>.md` under `### Development` and archive the change as the last
      commit.
