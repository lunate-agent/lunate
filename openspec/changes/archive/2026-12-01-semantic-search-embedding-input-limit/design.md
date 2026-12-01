## Context

`semantic_search` builds a workspace index on the first search (`SemanticIndex.EnsureAsync`): it
walks the workspace, cuts files into line or Markdown-section chunks, embeds each chunk through the
resolved `usages.embeddings` client and ranks the vectors against the query. The chunking knows only
line counts, so a 40-line code chunk or a long Markdown section can exceed `text-embedding-3-small`'s
8,192-token input limit. The provider then rejects the whole request with a 400, the client throws,
and the tool surfaces `HTTP 400 (: )` and an empty result; every later query fails at the same
chunk.

The catalog already records an embedding model's input window as its `contextWindow`
(`text-embedding-3-small` is 8191, `text-embedding-3-large` 8191, `gemini-embedding-2` 8192), and a
profile may lower it with `profiles.<id>.contextWindow`. No new setting is needed.

```
  semantic_search tool
        │  query, max_results
        v
  SemanticIndex ──> cache file (state root/cache/semantic-index)
        │  chunks, one vector per chunk
        v
  IEmbeddingsClient ──> ProviderEmbeddingsClient ──> provider /embeddings
        │
        └── 400 input-length -> split request and retry; a still-failing chunk is a skip
```

## Goals / Non-Goals

**Goals:**

- A chunk never knowingly exceeds the resolved embedding model's input token limit.
- A changed model or a changed input token limit invalidates the index cache.
- One unembeddable chunk costs that chunk, not the search; the result says which chunk was skipped
  and why.
- The tool's error carries the provider's response-body message when there is one.

**Non-Goals:**

- A tokenizer dependency. The limit is checked with a conservative bytes-per-token estimate; the
  split-and-retry path covers the remaining error.
- Capping the query. The card is about workspace chunks; a user query is one short string.
- Changing the tool schema, the settings schema, the public API or the session format.
- Caching skips. A skipped chunk is retried on the next search, because a provider or model change
  may make it embeddable.

## Decisions

### The input token limit comes from the resolved embeddings profile

`EmbeddingsUsage.TryResolve` already resolves a `ResolvedModelProfile` with a validated
`ContextWindow` (the catalog's value, lowered by the profile when set). The binding carries that
integer as `InputTokenLimit`; the index copies it. A non-positive value falls back to 8192, the
OpenAI embedding family's documented limit, so an unknown model still has a bound.

*Alternatives considered:* a new settings key (redundant with `contextWindow`); a fixed constant
(ignores the catalog and per-model differences); reading the limit lazily from the catalog inside
the index (the tool would need a catalog dependency it does not have today).

### The index estimates tokens from UTF-8 bytes at 3 bytes per token

There is no tokenizer in the repository; the harness uses UTF-8 bytes / 4 for display estimates.
The index uses `(bytes + 2) / 3` — deliberately more conservative, because code and non-Latin text
tokenize denser than English. A chunk that still overflows is caught by the 400 path, so the
estimate is a first line of defence, not a correctness proof.

*Alternatives considered:* bytes / 4 (matching the display estimate, but too loose for code); a
tokenizer package (forbidden by the no-new-package rule and model-specific).

### Splitting happens at chunk creation, then again on an input-length 400

Chunk creation bounds every chunk so normal material never produces a failing request: a 40-line
chunk over the limit is cut into consecutive line chunks, a Markdown section over the limit is cut
at line boundaries, and a single line over the limit is cut at character boundaries. If a provider
still answers 400 with a message naming the input length (`input length`, `maximum context length`,
`too many tokens`, `too long`), `EnsureAsync` splits the batch in half and retries each half; a
single chunk that still fails is recorded as a `SemanticSkip(path, start, end, reason)` and the loop
continues. A non-input-length failure keeps the old behaviour and fails the search, so an auth or
transport problem is not silently turned into a workspace full of skips.

*Alternatives considered:* per-chunk embedding requests (defeats the 64-input batch and costs the
provider's rate limits); retry all 400s (would hide configuration errors); drop the failing chunk
silently (the card requires naming it).

### A skip is a result line, and the provider message is read from the response body

`SemanticSearchResult` carries the skip list beside the hits. `SemanticSearchTool.Render` appends
one `skipped: <path>:<start>-<end>  <reason>` line per skip, after the hits; an all-skip search still
renders those lines. A skip line names its chunk, not the search: the path, line range and provider
reason are what the caller needs to fall back to `grep`, and repeating the model and profile on every
skip would only crowd the bounded result. A search-level failure is different: it is reported as an
error that names the model, the profile and the next step.

`ProviderErrorDetails` walks the inner-exception chain for `ClientResultException`, reads the raw
response body and parses `error.message`, `message` or `detail`, falling back to the trimmed body.
The tool's failure text uses that message, so the model reads
`Invalid 'input[55]': maximum input length is 8192 tokens` instead of `HTTP 400 (: )`.

*Alternatives considered:* changing the chat loop's provider-error rendering (wider scope, not this
card); logging the body only (the model never sees a log).

### The cache records the limit and the cache version moves to 2

`CacheDocument` gains `InputTokenLimit`, and `LoadCache` requires the same model and limit as the
running index; `CacheVersion` becomes 2 so existing caches from before the field rebuild once. This
is the same invalidation rule the model id already used and needs no separate cache-key arithmetic.

### The delta adds a requirement instead of restating the optional-tool requirement

This change's skip behaviour and provider message could have been carried by restating the whole
`Optional semantic search tool` requirement under `MODIFIED`. They are not: card #1082 (open on
`main`'s spec) rewrites that requirement's startup paragraph — an enabled tool whose embeddings
usage does not resolve refuses the startup instead of being omitted with a notice — and a second
`MODIFIED` restatement from this change would silently undo it, whichever change archived last.
A requirement both deltas own is a merge-order accident waiting to happen. So the skip, the
split-and-retry and the provider-message sentences live in a requirement this change `ADDED`s, and
the `Optional semantic search tool` requirement is left exactly as `main` has it. Archive order no
longer decides the text: #1082's `MODIFIED` restatement and this `ADDED` requirement touch
different requirements, so either archive lands cleanly on top of the other.

## Risks / Trade-offs

- **The estimate undercounts an exotic script or repeated punctuation, so a chunk still hits 400.**
  Mitigation: the split-and-retry path turns it into a skip or a successful half, never a dead
  search.
- **More chunks means more embedding requests and a larger cache.** Mitigation: the 40-line and
  section chunking stays in place; only over-limit material is cut, and the existing 2,000/20,000
  caps bound the total.
- **A skipped chunk is silent to the caller unless it reads the result.** Mitigation: the skip line
  is part of the tool output, so the model sees the path and the reason and can fall back to
  `grep`.
- **`ClientResultException` body parsing depends on the SDK's buffered response.** Mitigation: when
  the body is unavailable the helper returns the original exception message; the classification
  then fails safe by not retrying.
- **An added requirement beside an unchanged one leaves the provider-message rule in two places.**
  Mitigation: `main`'s requirement already asks for "the provider's reason"; the added requirement
  says what that reason is when the provider sent a body, so the two refine rather than contradict,
  and neither has to be restated to stay true.

## Migration Plan

No migration. The cache is a rebuildable optimisation; a version or limit mismatch rebuilds it on
the next search. Rollback is the previous binary, which ignores the new field and rebuilds its own
cache version.

## Open Questions

- None. The limit source (catalog `contextWindow`, profile override) and the fallback (8192) are
  settled by the existing settings model and the provider's documented limit.
