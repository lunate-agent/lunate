## 1. The startup warning line in the JSON stream

- [x] 1.1 Add `PrintStartupWarnings`: writes `{"type":"warning","message":"…"}` to the stream writer
      for a `Warning`-level `UserNotice` while it is open, and nothing once closed.
- [x] 1.2 Wire it into `PrintUserInteraction` so warnings still reach stderr and, with `--json` and
      the sink open, also the stream; close the sink when the harness is created and before the run
      loop starts.
- [x] 1.3 Test: a JSON run with a startup warning carries the `warning` line (no `runId`) before
      `run_started` and the `lunate:` stderr line.
- [x] 1.4 Test: a clean JSON run carries no `warning` line, and a mid-run notice (retry) stays on
      stderr with its `retrying` event and no `warning` line.

## 2. The explicit-tool refusal

- [x] 2.1 Turn `EmbeddingsUsage.TryResolve` into `EmbeddingsUsage.Resolve`, throwing
      `OptionalToolUnavailableException` (new type under `src/Lunate.Coding/Tools/`) whose message
      names the reason and the next step; keep the null-returning seam meaning "not offered".
- [x] 2.2 Print mode: catch the exception around harness creation, notify at `Warning` level (so it
      also joins the stream with `--json`) and return exit code 2.
- [x] 2.3 Interactive session: resolve the embeddings binding once, notify the refusal at `Error`
      level and let it end composition (exit 2), so the workspace-tool factory does not repeat it and
      no run starts without the tool.
- [x] 2.4 ACP: let the same exception fail `session/new` with its message.
- [x] 2.5 Update the unit tests that asserted the warning (`EmbeddingsUsageTests`,
      `OptionalToolRegistrationTests`) to the refusal.
- [x] 2.6 Test: a JSON run with an un-bindable `tools.extra` entry exits non-zero, writes the
      `warning` line and the stderr line, and makes no model request.
- [x] 2.7 Test: an interactive session with the same settings shows an error notice naming
      `usages.embeddings`, refuses the startup (no composition, exit 2) and makes no model request.
- [x] 2.8 Test: the healthy path — a resolvable `usages.embeddings` — offers the tool and prints no
      warning in either mode.

## 3. Docs, changelog and close-out

- [x] 3.1 Document the `warning` line in `docs/json-events.md` (a host notice, no runId, before
      `run_started`) and the startup refusal in `docs/print.md`, `docs/settings.md`, `docs/cli.md`
      and `docs/dev/guide.md`.
- [x] 3.2 Write the changelog fragment `changes/<pr>.md`.
- [x] 3.3 `dotnet csharpier format .`, the fast gate on the touched projects, then
      `openspec validate --all --strict`.
- [x] 3.4 Record the #1084 overlap in the design (its semantic-search delta carries the superseded
      notice-only sentence; this change's refusal wins and the pull request that merges second
      re-archives on top of it) and sync the delta specs and archive the change as the last commit.
