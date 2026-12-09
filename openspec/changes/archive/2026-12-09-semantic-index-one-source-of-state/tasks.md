## 1. Reproduce the two failure modes as tests

- [x] 1.1 Add the canonical-key test: a cache written for a workspace reached through a symbolic
  link is the same file as one written for its target, and `lunate index status` run through either
  spelling reports it. Confirm it fails on the current tree (the two spellings hash to two files).
- [x] 1.2 Add the readiness check: `SemanticSearchSessionTests`' embeddings transport delays its
  response, and the cost test does not wait for the warm-up. Confirm it fails on the current tree
  (the search arrives before a chunk is published and charges no embedding).

## 2. Give the index ownership of its state

- [x] 2.1 `SemanticIndexCache.FileFor` and `FilesFor` key by `Workspace.Canonicalize(root)`, so the
  spelling a caller passes cannot name a second cache (design D1).
- [x] 2.2 `SemanticSearchTool.Warm` returns the background task; `HarnessFactory.WarmSemanticIndex`
  returns it; `InteractiveSession` keeps it as `internal Task? SemanticWarmUp`; `PrintMode` and
  `AcpMode` discard it (design D2).

## 3. Make the tests ask the index

- [x] 3.1 Add `TempDirectory.WorkspaceRoot` and drop the per-test `SessionRoot` helper from
  `IndexCommandTests`; key every fixture cache through `SemanticIndex.CacheFile` alone.
- [x] 3.2 `SemanticSearchSessionTests` awaits `Session.SemanticWarmUp` before the prompt and asks
  `SemanticIndex.CacheFile` for the cache path instead of re-deriving it.
- [x] 3.3 Confirm the two tests from group 1 are green, and that removing the warm-up wait makes
  the cost test fail again on this machine (red on the old behaviour).

## 4. Verify, document, archive

- [x] 4.1 Run the touched test classes, a Release build of `Lunate.Coding` and its test project, and
  `dotnet csharpier format .`; then `openspec validate semantic-index-one-source-of-state --strict`
  and `openspec validate --all --strict`.
- [x] 4.2 Write `changes/<pr>.md` with all five cards and their runs, and no edit to
  `CHANGELOG.md`.
- [x] 4.3 Sync the delta into `openspec/specs/semantic-search/spec.md` and archive the change as
  the last commit.
