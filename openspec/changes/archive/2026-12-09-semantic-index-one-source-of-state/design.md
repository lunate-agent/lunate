## Context

`semantic_search` composes an index (`SemanticIndex`) behind a tool (`SemanticSearchTool`). Two
pieces of the index's state are visible outside it:

- **Where its cache lives** — `SemanticIndexCache.FileFor(workspaceRoot, modelId)` hashes the
  workspace root into a file name under `LUNATE_HOME/cache/semantic-index`.
- **Whether it is ready** — `SemanticIndex.WarmAsync` starts a background task at session start
  (ADR-0047); composition never waits for it, and a search issued before it finishes ranks what is
  ready and reports progress.

ADR-0047 keeps both rules. What it does not say is who answers them. Until now nothing did:
`FileFor` hashed whatever spelling its caller passed, and `SemanticSearchTool.Warm` dropped the
task on the floor. Every caller — the tool, the two index commands, the tests — rebuilt the answer
from its own assumptions, and the push that introduced the feature (#1107, `95eb5e48`) failed three
legs when those assumptions were wrong on a slower runner and on a symlinked `TMPDIR` (#1116,
#1117, #1118, #1123) and again later (#1124).

The work is a correctness change inside `Lunate.Coding`, constrained by ADR-0016 (a workspace path
is canonicalized with symlinks resolved) and ADR-0047 (the warm-up does not block composition or a
search).

### Component view (lightweight C4, one container)

```mermaid
flowchart LR
  subgraph frontends[Frontends]
    Session[InteractiveSession]
    Print[PrintMode]
    Acp[AcpMode]
  end
  Session --> Warm["HarnessFactory.WarmSemanticIndex"]
  Print --> Warm
  Acp --> Warm
  Warm --> Tool[SemanticSearchTool]
  Tool --> Index[SemanticIndex]
  Index --> CacheKey["SemanticIndexCache.FileFor: canonical root + model"]
  Cmd["IndexCommand status / clear"] --> CacheKey
  Tests["Tests"] -.->|"awaits the task the session exposes"| Session
  Tests -.->|"asks FileFor for the cache path"| CacheKey
```

The two dotted edges are the fix: a test asks the index (through the session and the cache-key
function) instead of assuming a path or a readiness.

## Goals / Non-Goals

**Goals:**

- One key per workspace: every spelling of the root (a symlinked working directory, a different
  separator) resolves to one cache file for one model.
- One readiness signal per session: the warm-up the session started is observable, so a caller
  waits for the index that exists instead of polling the cache file.
- Make the failure deterministic in the tests: a test that forgets the wait fails everywhere, not
  only on a slow runner.

**Non-Goals:**

- Making composition or a search wait for the warm-up. ADR-0047 stays in force.
- Re-keying for case-insensitive file systems or Windows 8.3 short names: a different spelling
  class, not observed in these reds and not fixed by symlink resolution.
- Changing the cache format, the chunking rules, the settings or the commands' output.
- Touching the CI matrix or the flake retry. The failures repeated at attempt two, so a retry is
  not the answer.

## Decisions

**D1 — `SemanticIndexCache.FileFor`/`FilesFor` canonicalize the root they are given.** They call
`Workspace.Canonicalize` (ADR-0016's rule, symlinks resolved for existing components) before
hashing, instead of `Path.GetFullPath`. The alternative — keep the function dumb and canonicalize
in each caller — is exactly what failed: the tool and the commands happened to pass a canonical
root because they build it from `Workspace`, and the tests did not. Putting the rule in the one
function every caller uses means the next caller cannot get it wrong. Cost: one path walk per
cache-path computation, called once per session, per command and per test fixture.

**D2 — The warm seam returns the task.** `SemanticSearchTool.Warm` returns the `Task` that
`SemanticIndex.WarmAsync` already returns; `HarnessFactory.WarmSemanticIndex` returns it (null when
the tool is not in the registry); `InteractiveSession` keeps it as `internal Task? SemanticWarmUp`;
print and ACP modes discard it. The alternative — a `bool IsWarm` on the index that tests poll — is
a weaker signal (a poll can observe the flag and still race the cache write that follows it) and
another state surface to keep honest. The task is the completion, not a proxy for it. All members
are `internal`: no public API change, no `PublicAPI.Unshipped.txt` entry.

**D3 — Tests use the fixed seams and a slow embeddings wire.** `TempDirectory` grows a
`WorkspaceRoot` property (`new Workspace(Root).WorktreeRoot`) so an assertion about the canonical
root does not re-derive it; `SemanticSearchSessionTests` awaits `Session.SemanticWarmUp` and asks
`SemanticIndex.CacheFile` for the cache path; the cost test's `EmbeddingsTransport` delays each
response, so the warm-up cannot win the race against the prompt. The delay is the regression check:
without the wait the test fails on every machine. The alternative — leave the race to be caught on
a slow runner — is what made this class of bug invisible on developer machines and in review.

**D4 — No ADR.** The decision is not architectural: ADR-0047 still describes the lifecycle, and
ADR-0016 already owns path canonicalization. This change makes the code follow them.

## Risks / Trade-offs

- [A session started through a symlinked directory no longer sees a cache built under the link's
  old spelling] -> It is rebuilt once; the spec already says a lost cache costs time, not state. The
  changelog names it.
- [`FileFor` now walks the path on every call] -> It is called once per session, per command
  invocation and per fixture; the walk is a handful of `stat` calls on a path that is in the page
  cache.
- [`Workspace.Canonicalize` throws on a link loop] -> `FileFor` is called with the process's working
  directory, which the workspace boundary has already resolved; the exception is the same one
  `Workspace` would throw for that run. No new failure path.
- [A slow embeddings transport slows the semantic session tests] -> One delay per request in one
  fixture; the cost test makes two requests and the warm-up test one.

## Migration Plan

No migration. The cache is a rebuildable artefact: a cache written under a different spelling is
simply not found and is rebuilt on the next search or warm-up. Rollback is a code revert; the cache
directory format is unchanged.

## Open Questions

None.
