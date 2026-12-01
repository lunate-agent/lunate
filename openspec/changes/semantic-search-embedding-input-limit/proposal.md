## Why

`semantic_search` fails on any workspace that contains a chunk larger than the embedding model's
input token limit: the index sends one oversized chunk with an otherwise valid batch, the provider
answers `HTTP 400: Invalid 'input[55]': maximum input length is 8192 tokens`, and the tool returns an
empty result whose message is the useless `HTTP 400 (: )`. Every later query fails at the same chunk,
so one big file disables the search for the whole workspace.

## What Changes

- **Chunks are bounded by the embedding model's input token limit**, taken from the catalog's
  context window for the resolved embeddings model and lowered by the profile's `contextWindow`
  when set. The limit is estimated from a chunk's UTF-8 bytes, so a chunk never knowingly exceeds it.
- **Oversized material is split rather than sent**: a line chunk or Markdown section over the limit
  is cut at line boundaries; a single line still over the limit is cut at a character boundary.
- **The index records the input token limit it was built with**, and a changed limit invalidates the
  cache, exactly as a changed model does.
- **One failing chunk no longer kills the search**: a 400 whose provider message names the input
  length splits the batch and retries, and a chunk that still fails is recorded as skipped with its
  path, line range and the provider's reason while the remaining chunks are searched.
- **Provider detail reaches the model**: an embeddings failure surfaces the response body's message
  (`Invalid 'input[55]': maximum input length is 8192 tokens`), not `HTTP 400 (: )`.
- **Tests** cover a chunk over the limit split and searchable, a chunk that still fails reported as a
  skip with its path, and the cache rebuilt when the model's limit changes.

## Capabilities

### New Capabilities

- None.

### Modified Capabilities

- `semantic-search`: the index caps and splits chunks by the embedding model's input token limit,
  records that limit in its cache, continues past an unembeddable chunk with a reported skip, and
  surfaces the provider's own message in a failure.

  The capability's delta `ADDED`s a requirement for the skip and the provider message instead of
  restating the `Optional semantic search tool` requirement under `MODIFIED`, because the open
  card #1082 rewrites that requirement's startup paragraph: two deltas that each restate it would
  undo one another in archive order. See the design's matching decision.

## Impact

- `src/Lunate.Coding/Search/SemanticIndex.cs` — input token limit, chunk splitting, limit-aware
  cache, per-chunk retry and skips.
- `src/Lunate.Coding/Models/EmbeddingsUsage.cs` — the resolved limit travels with the binding.
- `src/Lunate.Ai/Providers/ProviderErrorDetails.cs` — classify an input-length 400 and extract the
  provider's message from the response body.
- `src/Lunate.Coding/Tools/SemanticSearchTool.cs` — render skipped chunks and the provider's message.
- `tests/Lunate.Coding.Tests/Search/SemanticIndexTests.cs`,
  `tests/Lunate.Coding.Tests/Tools/SemanticSearchToolTests.cs`,
  `tests/Lunate.Ai.Tests/Providers/ProviderErrorDetailsTests.cs` — the new tests.
- `docs/models-and-providers.md` — the embeddings usage's limit, split and skip behaviour.
- No public API change, no new NuGet package, no session-format change.
