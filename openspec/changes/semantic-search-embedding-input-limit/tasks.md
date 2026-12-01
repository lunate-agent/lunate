## 1. Model limit and index cap

- [x] 1.1 `EmbeddingsBinding` carries the resolved embeddings model's input token limit (the profile's validated `contextWindow`, falling back to 8192 when the catalog has no positive value), and `SemanticSearchTool` passes it to the index.
- [x] 1.2 `SemanticIndex` stores the limit, records it in `CacheDocument` (bumping `CacheVersion`), and treats a cache with a different model or limit as empty.
- [x] 1.3 `SemanticIndexTests` covers a cache built with one limit being rebuilt when the same model runs with another limit.

## 2. Chunk splitting

- [x] 2.1 Line chunks are bounded by `ChunkLines` and by the input token limit, estimated from UTF-8 bytes at the conservative rate; a single line over the limit is split at a character boundary.
- [x] 2.2 Markdown sections within the limit stay one chunk; a section over the limit is split at line boundaries into consecutive chunks.
- [x] 2.3 `SemanticIndexTests` covers a 40-line chunk over the limit split and searchable, and a single over-limit line split into fitting chunks.

## 3. Split-and-retry and reported skips

- [x] 3.1 `ProviderErrorDetails` classifies a 400 whose provider message names the input length and extracts the provider's message (`error.message`, `message`, `detail`, then the body) from a `ClientResultException`'s response.
- [x] 3.2 `SemanticIndex.EnsureAsync` splits an input-length batch and retries each half; a single chunk that still fails becomes a `SemanticSkip` with its path, line range and reason, and the remaining chunks are indexed.
- [x] 3.3 `SemanticSearchResult` carries the skips, and `SemanticSearchTool.Render` emits one `skipped: path:start-end reason` line per skip, including when no hit survives; a search-level failure names the model, the profile and the next step, and the tool's failure text uses the provider's message.
- [x] 3.4 `SemanticSearchToolTests` covers a chunk that still fails reported as a skip with its path, and the provider's message surfaced in the error instead of `HTTP 400 (: )`.

## 4. Documentation and verification

- [x] 4.1 `docs/models-and-providers.md` states the input-limit cap, the split behaviour, the skip report and the provider message.
- [x] 4.2 Run the `SemanticIndexTests`, `SemanticSearchToolTests` and `ProviderErrorDetailsTests` filters, `dotnet csharpier format .` then `dotnet csharpier check .`, and `openspec validate semantic-search-embedding-input-limit --type change --strict`.
- [x] 4.3 Write the `changes/<pull-request>.md` fragment and archive the change as the last commit.
