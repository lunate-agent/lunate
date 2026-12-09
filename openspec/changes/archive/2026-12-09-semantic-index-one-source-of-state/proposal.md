## Why

The reds of 2026-12-08/09 are one defect seen five times: the semantic index did not hand out its
own state, so every caller rebuilt it — and three leg runs rebuilt it wrongly on the same push.
The five cards are #1116, #1117, #1118, #1123 and #1124 (pull requests #1121, #1119, #1120
and #1125; #1123 was filed as a duplicate of #1117 and #1119's fix covers it).

The evidence:

- Push `95eb5e481a0b2e3b8cde2db770a3040c65791bc3` — `semantic_search: warm the index at session
  start, a configurable code cap, and index commands (#1107)` — run `48004469306` was red in three
  jobs at once: `verify-powershell (windows)` (#1116, PR #1121), `verify (macos-latest, 1/2)`
  (#1117, PR #1119) and `verify (windows-latest, 2/4)` (#1118, PR #1120). Each of the three cards
  records "The run was red at attempt 1 and again in the rerun at attempt 2" — not a runner flake.
- Push `067757970786ac79e32c96ea02038d33e8ce9a17`, run `48024903481`, red two jobs again:
  `verify (windows-latest, 2/4)` (#1124, PR #1125), whose annotations name
  `Lunate.Coding.Tests.SemanticSearchSessionTests.A_search_records_an_embeddings_usage_the_cost_report_shows`
  and whose commit predates #1120's fix; and `verify (macos-latest, 1/2)` (#1123), whose annotations
  name the same three `IndexCommandTests` as #1119's run. #1123 is the duplicate of #1117 that
  needs closing; #1119's fix covers it and it has no pull request of its own.
- #1119 names its cause: "The three tests wrote their semantic-index cache under the temp
  directory's own spelling and then ran `lunate index status` / `lunate index clear`, which resolve
  the workspace the way a session does: `Workspace` canonicalizes the working directory. On macOS
  `TMPDIR` is `/var/folders/...`, a symlink into `/private/var`, so the cache's workspace hash
  differed".
- #1121's reviewer quotes the other cause: the usage test's `DriveSessionAsync` sent the
  `semantic_search` call "straight after `await host.WaitUntilAsync(() => host.Session.IsComposed)`
  with no cache-write wait". #1120 is the same race ("The test sent its prompt right after
  composition and relied on the warm-up winning that race").

One root cause covers all five: **#1107 gave the index two pieces of state — the cache's key and the
warm-up's readiness — that nothing but the index could answer, and every caller answered them from
its own assumptions instead.** The same push then failed by runner: the slower Windows and
PowerShell legs lost the warm-up race (#1116, #1118, #1124), and macOS's symlinked `TMPDIR` broke
the cache key (#1117, and its duplicate #1123). Two symptoms, one defect: state without an owner.
The fixes landed in attempts and each stayed local (#1119 in the test file, #1120 in one test
method), so the shape —
a test reconstructing the index's state — could recur, and did: #1125 was #1118 again on a later
push.

## What Changes

- The index cache key is the workspace root **a session resolves**: `SemanticIndexCache.FileFor`
  and `FilesFor` canonicalize their root (symlinks resolved, as `Workspace` already does), so the
  spelling a caller passes cannot name a second cache. This removes #1117's failure mode for every
  caller and platform, not just the three tests that were fixed by hand.
- The warm-up is observable: the tool's warm seam returns the background task and the interactive
  session exposes it (`internal`, no public API), so a test waits for the index the session actually
  started instead of guessing a cache file's path and existence.
- The tests use both: one `TempDirectory` spelling helper for the root (no per-test canonicalizing),
  the session's warm-up task instead of `File.Exists`, and an embeddings transport that answers
  slowly, so a test that forgets to wait fails on every machine instead of only on a slow runner.
- No **BREAKING** change: the public API is untouched, the session format is untouched, and a cache
  built under the old spelling is simply rebuilt (the spec already allows a cache to be lost for the
  cost of re-embedding).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `semantic-search`: the index cache is keyed by the canonical workspace root, so every spelling of
  a workspace names one cache; and the warm-up's completion is observable through the tool/session
  that started it, so a caller (a frontend, a test) never has to derive the index's readiness from
  the cache file. Composition still never waits for the warm-up, and a search still never waits for
  it.

## Impact

- `src/Lunate.Coding/Search/SemanticIndexCache.cs`: `FileFor`/`FilesFor` key by the canonical root.
- `src/Lunate.Coding/Tools/SemanticSearchTool.cs`: `Warm` returns the background task.
- `src/Lunate.Coding/Sessions/HarnessFactory.cs`: `WarmSemanticIndex` returns that task;
  `InteractiveSession` keeps it and exposes it internally; `PrintMode` and `AcpMode` discard it.
- `tests/Lunate.Coding.Tests/TempDirectory.cs`: a `WorkspaceRoot` property, one spelling of the
  root for every test.
- `tests/Lunate.Coding.Tests/Commands/IndexCommandTests.cs`, `Sessions/SemanticSearchSessionTests.cs`,
  `Search/SemanticIndexTests.cs`: the canonical-key and warm-up-readiness coverage, and a
  slow-embeddings fixture that makes the race deterministic.
- `changes/<pr>.md`: the fix's changelog line.
- No new package, no ADR (ADR-0047's decision is unchanged: the warm-up still happens at session
  start and still never blocks composition).
