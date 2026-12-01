# semantic-search — embedding input limit, chunk splitting and reported skips

## Purpose

The optional `semantic_search` tool proves the `embeddings` capability: it embeds the workspace into
a rebuildable cache and ranks it against a natural-language query, so the agent can find code by
what it does rather than by the words it uses. It is off by default, offered only when an
`embeddings` profile resolves, and it never writes its index into the workspace or a session.

## ADDED Requirements

### Requirement: A failing chunk is skipped, never fatal to the search

A single chunk that cannot be embedded SHALL NOT fail the whole search. The index SHALL split the
request and retry when the provider answers with a 400 that names the input length, and a chunk that
still fails SHALL be reported in the result with its workspace-relative path, its line range and the
provider's reason, while the other chunks are still searched and ranked. A search whose only
outcome is skipped chunks SHALL return those skip lines, not an empty result.

An embeddings failure SHALL state the provider's own reason: when the provider sent a message in
its response body, that message SHALL be the reason the error or skip states, not the transport's
status-only text. A search-level failure — one that rejects the search rather than a single chunk —
SHALL still name the model, the profile and the next step, never an unhandled exception. A skip line
is about its chunk, not the search: it SHALL name the chunk's path, its line range and the provider's
reason, and it SHALL NOT be required to repeat the model, the profile or the next step. The skip
lines and the search-level error are what let the caller fall back to `grep` knowing what the search
left out.

#### Scenario: A chunk that cannot be embedded is reported as a skip

- **GIVEN** an index with one chunk the provider answers with a 400 input-length failure even after
  the request is split, and one chunk it embeds normally
- **WHEN** `semantic_search` runs
- **THEN** the result returns the embedded chunk's hit and one skip line naming the failed chunk's
  path, line range and the provider's reason, instead of failing the whole search

#### Scenario: The provider's own message is surfaced

- **GIVEN** an embeddings call that fails with `HTTP 400` and a response body carrying
  `Invalid 'input[55]': maximum input length is 8192 tokens`
- **WHEN** `semantic_search` reports the failure
- **THEN** the error contains that provider message and names the model, the profile and the next
  step, not `HTTP 400 (: )`

## MODIFIED Requirements

### Requirement: The workspace index is a rebuildable cache

The index SHALL be a cache of chunks and their embedding vectors, stored under the Lunate state
root's `cache` directory, keyed by the workspace root, the resolved embeddings model and the model's
input token limit. It SHALL NOT be written inside the workspace and SHALL NOT be written into a
session file, so deleting it loses nothing but the time needed to embed the workspace again. A
missing, unreadable or malformed cache SHALL be treated as empty and rebuilt, never as an error the
model sees. The cache SHALL record the input token limit it was built with, and a cache built with a
different limit SHALL be rebuilt as if no cache existed.

The index SHALL cover the workspace files `grep` and `find` may see: the `.gitignore` chain
honoured, `.git` and directory symlinks excluded, binary files skipped, files above 256 KiB
skipped. Files other than Markdown SHALL be split into line chunks of at most 40 lines. A Markdown
file (`.md`) SHALL be split by ATX heading into sections: a section starts at a heading of level 1
to 3 — indented by at most three spaces, which is what Markdown allows a heading; four spaces make
the line an indented code block — and runs to the line before the next such heading, so a deeper
heading and a fenced code block never start a section, a section within the input token limit is
never split, and the document's sections cover it whole, including any text before its first
heading.

Every chunk SHALL be bounded by the resolved embedding model's input token limit — the catalog's
context window for that model, lowered by the profile's `contextWindow` when one is set — estimated
from its UTF-8 bytes so that a chunk never knowingly exceeds the limit. A line chunk whose 40 lines
would exceed the limit, or a Markdown section that exceeds it, SHALL be split at line boundaries
into consecutive chunks; a single line that still exceeds the limit SHALL be split at character
boundaries into consecutive chunks that each fit. A chunk SHALL carry its path, its 1-based start
and end lines, the digest of its text and its vector. A chunk whose text digest and path are
unchanged SHALL be reused instead of being embedded again. The index SHALL be capped at 2,000
chunks for files other than Markdown and at 20,000 chunks for Markdown files, both in deterministic
path order; a file whose own budget is exhausted SHALL be skipped without stopping the walk, and the
cap SHALL be stated in the search result when it was reached.

Building and updating the index SHALL happen on the first search call, never at startup, and SHALL
batch the embedding requests (at most 64 inputs per request). A failed rebuild SHALL leave the
previous cache usable.

#### Scenario: The first search builds the index and the second reuses it

- **GIVEN** a workspace with two changed-eligible files and a missing cache
- **WHEN** `semantic_search` runs twice with no file change between the calls
- **THEN** the first call embeds every chunk, the second call embeds none, and both return the same
  hits

#### Scenario: A changed file is re-embedded, the rest are reused

- **GIVEN** a built index
- **WHEN** one file's text changes and `semantic_search` runs
- **THEN** only that file's chunks are embedded again and the other chunks keep their vectors

#### Scenario: A deleted cache costs time, not state

- **GIVEN** a built index whose cache directory is deleted
- **WHEN** `semantic_search` runs
- **THEN** the tool rebuilds the index and returns hits, and no session file or workspace file is
  changed

#### Scenario: A corrupt cache is rebuilt

- **GIVEN** a cache file containing invalid JSON
- **WHEN** `semantic_search` runs
- **THEN** the tool treats the cache as empty, rebuilds it and returns hits

#### Scenario: Ignored and binary files are not indexed

- **GIVEN** a workspace whose `.gitignore` excludes `bin/`, one binary file and one matching source
  file
- **WHEN** the index builds
- **THEN** no chunk names a `bin/` path or the binary file, and the source file is indexed

#### Scenario: A Markdown section is never split

- **GIVEN** a Markdown file whose requirement section runs past 40 lines but within the embedding
  model's input token limit, and is followed by a scenario heading
- **WHEN** the index builds
- **THEN** one chunk runs from the requirement's heading to the last line before the next heading,
  and no chunk boundary falls inside the section

#### Scenario: An indented heading starts its own section

- **GIVEN** a Markdown file whose section is followed by an ATX heading of level 1 to 3 indented by
  one, two or three spaces, and then by a `#` line indented by four
- **WHEN** the index builds
- **THEN** each indented heading starts its own chunk and the four-space line stays content of the
  chunk before it

#### Scenario: A heading in a fenced block starts no section

- **GIVEN** a Markdown section containing a fenced code block whose lines start with `#`
- **WHEN** the index builds
- **THEN** those lines stay in the section's chunk and start no chunk of their own

#### Scenario: Markdown has its own chunk budget

- **GIVEN** a workspace whose Markdown exceeds 2,000 chunks and whose other files exceed their own
  cap
- **WHEN** the index builds
- **THEN** every Markdown section within the Markdown budget is indexed, the other files are capped
  at 2,000, and the search result states that the cap was reached

#### Scenario: A chunk over the input limit is split and searchable

- **GIVEN** a workspace file whose 40-line chunk would exceed the embedding model's input token
  limit
- **WHEN** the index builds and `semantic_search` runs
- **THEN** the file is embedded as consecutive chunks that each fit the limit, and the region past
  the first chunk's boundary is returned as a searchable hit

#### Scenario: A single line over the input limit is split

- **GIVEN** a workspace file with one line longer than the embedding model's input token limit
- **WHEN** the index builds
- **THEN** the line is split into consecutive chunks that each fit the limit, and no chunk is sent
  over it

#### Scenario: A changed input token limit rebuilds the index

- **GIVEN** a built index
- **WHEN** `semantic_search` runs with the same workspace and model but a different input token
  limit
- **THEN** the cache is not reused and every chunk is embedded again with the new limit
