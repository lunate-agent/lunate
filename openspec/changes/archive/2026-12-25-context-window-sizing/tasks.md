## 1. Tests first

- [x] 1.1 Add resolver tests deriving the spill threshold and read window at 32k, 128k and 1M
      windows, asserting the formula values and monotonic increase.
- [x] 1.2 Add a test that a 32k model resolves to the current 2,000-token spill and 2,000-line read
      window exactly.
- [x] 1.3 Add tests for an unknown/unmapped model resolving to the 2,000 fallback and for settings
      overrides winning in both directions for both sizes.
- [x] 1.4 Add a test that a run records the resolved window, spill threshold and read window on the
      session and that `/session` prints the record without a model call.
- [x] 1.5 Add read-tool tests that the default and maximum line limit follow the stamped read
      window, plus a test that a harness stamps the resolved spill threshold and read window into
      its tool context.

## 2. Implementation

- [x] 2.1 Add the shared context-window resolver and sizing formula in `Lunate.Agent`; make
      compaction use the same resolver while keeping its 128,000 unknown-window fallback.
- [x] 2.2 Make `AgentHarnessOptions` and `AgentSettings` output sizes nullable overrides, add
      `output.readWindowLines` and `LUNATE_TOOL_READ_WINDOW`, and update project lower-only merging.
- [x] 2.3 Stamp resolved spill/read sizes through `ToolContext`, use the read window as `read`'s
      default and maximum, and use the resolved spill threshold in the harness admission path.
- [x] 2.4 Record the resolved run sizes on the session as a `run-sizes` prompt-section entry at run
      start and print the latest record in `/session`.
- [x] 2.5 Update `PublicAPI.Unshipped.txt` for the changed/added public members.
- [x] 2.6 Update docs (`settings-schema.json`/`docs/settings.md`, `docs/environment-variables.md`,
      `docs/dev/guide.md`, `docs/usage.md`).

## 3. Verification and archive

- [x] 3.1 Run the touched test classes, `dotnet csharpier format .`, `openspec validate
      context-window-sizing --strict`.
- [x] 3.2 Add `changes/<pr>.md`, verify all touched spec requirements/scenarios, and archive the
      change as the last commit.
