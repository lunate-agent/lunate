## MODIFIED Requirements

### Requirement: The workspace index is a rebuildable cache

The index SHALL be a cache of chunks and their embedding vectors, stored under the Lunate state
root's `cache` directory, keyed by the workspace root, the resolved embeddings model and the model's
input token limit. The key's root SHALL be the one a session resolves — the canonical path, with
symlinks resolved — so a workspace reached through a link and through its target name one cache,
never two; the spelling a caller passes SHALL NOT change the key. It SHALL NOT be written inside the workspace and SHALL NOT be written into a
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
unchanged SHALL be reused instead of being embedded again. The index SHALL be capped at
`tools.semanticSearch.maxChunks` chunks for files other than Markdown — 2,000 when the setting is
unset — and at 20,000 chunks for Markdown files, both in deterministic path order; a file whose own
budget is exhausted SHALL be skipped without stopping the walk. The cap SHALL be stated in the
search result when it was reached, and that marker SHALL say that the index is incomplete and name
the setting that bounds it.

Building and updating the index SHALL start in the background at session start in every frontend
when the tool is enabled, without a file watcher, and SHALL never block session composition.
The warm-up's completion SHALL be observable: the tool the frontend warms SHALL expose the
background task, and the interactive session SHALL expose it, so a caller that needs the index ready
waits for that task instead of deriving the index's state from a cache file's path or existence.
That observability SHALL NOT make composition or a search wait for the warm-up.
Updating it SHALL also happen on a search: a search walks the workspace and re-embeds changed
chunks, so an edit made during the session is indexed by the next search. A search issued before
the warm-up is ready SHALL NOT wait for it: it SHALL rank the chunks already available — the
cache's chunks plus the chunks embedded so far — and SHALL state how far the index has got as the
number of chunks embedded of the number discovered. A search whose only outcome is that state SHALL
return that state rather than a "no files" result. A warm-up that fails SHALL leave the previous
cache usable and SHALL be silent; the next search SHALL rebuild synchronously, so the failure is
reported there with the provider's reason. Embedding requests SHALL be batched (at most 64 inputs
per request).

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
  at `tools.semanticSearch.maxChunks`, and the search result states that the cap was reached and
  that the index is incomplete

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

#### Scenario: The warm-up starts with the session

- **GIVEN** `tools.extra` naming `semantic_search` with a resolvable `usages.embeddings` profile
- **WHEN** the session is composed
- **THEN** the index starts embedding the workspace in the background before any search or model
  request, and composition does not wait for it

#### Scenario: A search before the warm-up is ready reports how far it has got

- **GIVEN** a warm-up that has embedded only part of the workspace
- **WHEN** `semantic_search` runs
- **THEN** the result ranks the chunks already embedded, does not wait for the rest, and states how
  many chunks are embedded of how many were discovered

#### Scenario: A failed warm-up is retried by the next search and keeps the cache usable

- **GIVEN** a built index and a warm-up whose embeddings request fails
- **WHEN** `semantic_search` runs
- **THEN** the search rebuilds synchronously, reuses the cached chunks, and reports the provider's
  reason instead of failing silently

#### Scenario: The code chunk cap is the configured setting

- **GIVEN** `tools.semanticSearch.maxChunks` set to a value below the number of code chunks in the
  workspace
- **WHEN** the index builds and `semantic_search` runs
- **THEN** exactly that many code chunks are indexed, and the result says the index is incomplete
  and names `tools.semanticSearch.maxChunks`

#### Scenario: One cache for every spelling of the workspace

- **GIVEN** a workspace whose root is reached both through a symbolic link and through its target
- **WHEN** the index writes its cache for one spelling and `lunate index status` runs with the other
  as its working directory
- **THEN** both name the same cache file, and the command reports the cache instead of "no cached
  index"

#### Scenario: The warm-up's completion is observable

- **GIVEN** a composed session with `semantic_search` enabled
- **WHEN** a caller awaits the warm-up task the session exposes
- **THEN** the task completes after the cache was written, and neither composition nor a search
  waited for it
