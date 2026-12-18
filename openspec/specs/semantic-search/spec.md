# semantic-search Specification

## Purpose
The optional `semantic_search` tool proves the `embeddings` capability: it embeds the workspace into
a rebuildable cache and ranks it against a natural-language query, so the agent can find code by
what it does rather than by the words it uses. It is off by default, offered only when an
`embeddings` profile resolves, and it never writes its index into the workspace or a session.

## Requirements

### Requirement: Optional semantic search tool

`semantic_search` SHALL join `grep`, `find` and `ls` as an optional search tool, off by default and
enabled through the same three levers: `tools.extra`, `LUNATE_EXTRA_TOOLS` and `--extra-tools`. It
SHALL be offered to the model only when its name is enabled **and** an `embeddings` usage resolves
to a profile that meets the embeddings requirement. A name that is not enabled SHALL register
nothing and SHALL print no notice, exactly as `grep`, `find` and `ls` stay silent when they are not
enabled: off by default means no chatter about a tool the user did not ask for, and the embeddings
usage of such a run is never resolved. An enabled name whose `embeddings` usage does not resolve
SHALL fail the startup instead of being dropped from the tool set silently: the name was an explicit
request, so the run SHALL NOT continue without the tool, SHALL make no model request, and the
failure's one message SHALL name the setting (`usages.embeddings`) and the reason the profile could
not bind. The tool SHALL NOT be registered in that case, so the model is never told about a tool
that cannot run. The refusal SHALL be every frontend's outcome rather than one frontend continuing
with a reduced tool set: print mode exits 2, the interactive session presents the message as an
error notice without composing a session, and ACP fails `session/new`.
It SHALL be read-only, SHALL require no approval, and SHALL follow the optional tools' name
validation (a core name is refused with the accepted values).

The tool SHALL accept a required non-empty `query` string and an optional `max_results` integer
(default 10, at least 1, at most 50). An unknown argument SHALL be refused with an error naming the
accepted arguments, and an empty query SHALL be refused with an error saying a query is required.

A search SHALL return the best-matching workspace regions in descending similarity order, each with
its workspace-relative path, its 1-based start line, its 1-based end line and a snippet, and the
result SHALL name the query. The result SHALL be bounded by `max_results` and by total UTF-8 output
bytes (8 KiB), with a marker stating the cap when a cap cut the result. A workspace with nothing to
index SHALL return a readable "no files to search" result rather than an error. An embeddings call
that fails SHALL produce an error naming the model, the profile and the provider's reason, with the
next step, never an unhandled exception.

#### Scenario: Disabled by default

- **GIVEN** a settings file without `tools.extra`
- **WHEN** the harness is built
- **THEN** `semantic_search` is not registered, the model is not offered it, no notice names it and
  no embeddings profile is resolved for the run

#### Scenario: Enabled beside grep

- **GIVEN** `tools.extra` set to `["grep", "semantic_search"]` and a resolvable `usages.embeddings`
- **WHEN** the harness is built
- **THEN** `grep` and `semantic_search` are registered and no other optional tool is

#### Scenario: Enabled without an embeddings profile is not offered

- **GIVEN** `tools.extra` set to `["semantic_search"]` and no `usages.embeddings`
- **WHEN** the run starts
- **THEN** the startup fails with one message naming `usages.embeddings`, so `semantic_search` is never offered to the model and no model request is made

#### Scenario: The interactive session refuses the same startup

- **GIVEN** `tools.extra` set to `["semantic_search"]` and no `usages.embeddings`
- **WHEN** the interactive session starts
- **THEN** it shows one error notice naming `usages.embeddings`, does not compose, makes no model request, and exits with the usage-error code

#### Scenario: A search returns ranked path and line hits

- **GIVEN** an index over two files whose third and eleventh lines are the closest matches
- **WHEN** `semantic_search` runs with a query
- **THEN** the result names the query and lists the two regions in descending similarity order with
  their paths, start and end lines and snippets

#### Scenario: The result count is capped

- **GIVEN** an index with more matching regions than requested
- **WHEN** `semantic_search` runs with `max_results` set to the cap
- **THEN** exactly the capped number of regions is rendered, with the truncation marker

#### Scenario: Bad arguments are refused with the accepted set

- **GIVEN** a `semantic_search` call with an unknown argument or an empty query
- **WHEN** the tool validates it
- **THEN** it returns an error naming the accepted arguments or the missing query, and embeds
  nothing

### Requirement: The workspace index is a rebuildable cache

The index SHALL be a cache of chunks and their embedding vectors, stored as a SQLite database under
the Lunate state root's `cache` directory, keyed by the workspace root and the resolved embeddings
model. The key's root SHALL be the one a session resolves — the canonical path, with symlinks
resolved — so a workspace reached through a link and through its target name one cache, never two;
the spelling a caller passes SHALL NOT change the key. The database SHALL record its format version,
the model and the input token limit it was built with, and SHALL hold each chunk's path, its 1-based
start and end lines, the digest of its text, its text and its vector. It SHALL NOT be written inside
the workspace and SHALL NOT be written into a session file, so deleting it loses nothing but the
time needed to embed the workspace again. A missing, unreadable or malformed cache SHALL be treated
as empty and rebuilt, never as an error the model sees. A cache built with a different format
version, model or input token limit SHALL be rebuilt as if no cache existed. A cache write SHALL go
through a temporary database and a replace so a failed write leaves the previous cache usable.

The index SHALL cover the workspace files `grep` and `find` may see: the `.gitignore` chain
honoured, `.git` and directory symlinks excluded, binary files skipped, files above 256 KiB
skipped. Files other than Markdown and without a recognized code language SHALL be split into line
chunks of at most 40 lines. Code files with recognized structure SHALL be split by their structure
into symbol or region chunks rather than fixed line windows: brace-delimited languages by their
top-level brace blocks and nested declarations (types, methods, functions and other declarations),
and Python by its indentation-delimited declarations (`def` and `class`). A structural region that
fits the input token limit SHALL stay one chunk; an oversized structural region SHALL be split into
its nested symbols when it has them, otherwise at line boundaries, so a symbol is not cut by an
arbitrary line window. A Markdown
file (`.md`) SHALL be split by ATX heading into sections: a section starts at a heading of level 1
to 3 — indented by at most three spaces, which is what Markdown allows a heading; four spaces make
the line an indented code block — and runs to the line before the next such heading, so a deeper
heading and a fenced code block never start a section, a section within the input token limit is
never split, and the document's sections cover it whole, including any text before its first
heading.

Every chunk SHALL be bounded by the resolved embedding model's input token limit — the catalog's
context window for that model, lowered by the profile's `contextWindow` when one is set — estimated
from its UTF-8 bytes so that a chunk never knowingly exceeds the limit. A structural region, line
chunk or Markdown section that exceeds the limit SHALL be split at line boundaries into consecutive
chunks; a single line that still exceeds the limit SHALL be split at character boundaries into
consecutive chunks that each fit. A chunk SHALL carry its path, its 1-based start and end lines, the
digest of its text and its vector. A chunk whose text digest and path are unchanged SHALL be reused
instead of being embedded again. The index SHALL be capped at `tools.semanticSearch.maxChunks`
chunks for files other than Markdown — 2,000 when the setting is unset — and at 20,000 chunks for
Markdown files, both in deterministic path order; a file whose own budget is exhausted SHALL be
skipped without stopping the walk. The cap SHALL be stated in the search result when it was reached,
and that marker SHALL say that the index is incomplete and name the setting that bounds it.

Building and updating the index SHALL start in the background at session start in every frontend
when the tool is enabled, and SHALL never block session composition. A recursive file watcher
SHALL watch the workspace while an index is active: a create, modification, deletion or rename
SHALL reconcile the index and its cache in the background, reusing unchanged chunks by path and
text digest and embedding only changed or new chunks, without a full rebuild of the workspace; it
SHALL apply the same excluded-file and chunk-cap rules as the walk and SHALL coalesce a burst of
changes. A watcher that fails or loses events SHALL leave the previous index and cache usable and
SHALL NOT fail the search; the next search SHALL reconcile synchronously. The watcher SHALL stop
when the index's session is cancelled or the index is disposed.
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

- **GIVEN** a cache file containing bytes that are not a SQLite database
- **WHEN** `semantic_search` runs
- **THEN** the tool treats the cache as empty, rebuilds it and returns hits

#### Scenario: The cache is a SQLite database

- **GIVEN** a workspace with indexed files
- **WHEN** the index builds and the cache file is inspected
- **THEN** the cache is a SQLite database recording the model, input token limit and chunks, and no
  JSON cache file is written

#### Scenario: Ignored and binary files are not indexed

- **GIVEN** a workspace whose `.gitignore` excludes `bin/`, one binary file and one matching source
  file
- **WHEN** the index builds
- **THEN** no chunk names a `bin/` path or the binary file, and the source file is indexed

#### Scenario: Code files are chunked by their symbols

- **GIVEN** a source file with two brace-delimited declarations and another with two
  indentation-delimited Python definitions
- **WHEN** the index builds
- **THEN** each declaration is its own chunk with its exact line range, and no fixed line window
  splits a declaration

#### Scenario: An oversized symbol is split without arbitrary line windows

- **GIVEN** a code file whose class exceeds the embedding model's input token limit and contains
  several methods that each fit
- **WHEN** the index builds
- **THEN** the class is split at its method boundaries and no chunk exceeds the limit

#### Scenario: A structural region over the input limit is split

- **GIVEN** a code file with one symbol longer than the embedding model's input token limit and no
  nested symbols
- **WHEN** the index builds
- **THEN** the symbol is split at line boundaries into consecutive chunks that each fit the limit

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

### Requirement: Index cache commands

`lunate index status` SHALL report the cached indexes of the workspace the command runs in, one
report per cache: the embeddings model the cache was built with, its chunk count, its size, the
input token limit it was built with and its path under the state root. It SHALL report that there
is no cache without creating one, and it SHALL make no embeddings request. An unreadable cache file
SHALL be reported as unreadable rather than as absent.

`lunate index clear` SHALL delete exactly the cached indexes of the workspace the command runs in
and nothing else: no other workspace's cache, no workspace file and no session file. It SHALL refuse
with the failure exit and a message naming `LUNATE_HOME` when the state root would be inside the
workspace, before anything is read or deleted, because a delete there answers to the repository
rather than to the user. Both commands SHALL resolve the workspace from the working directory the
way a session does, SHALL print their own `Usage:` line and exit 2 on an unknown argument, and SHALL
exit 1 when the cache directory cannot be read or a cache cannot be deleted.

#### Scenario: Status lists the current workspace's cache

- **GIVEN** a built index for the workspace the command runs in
- **WHEN** `lunate index status` runs
- **THEN** it prints the model, the chunk count, the size and the cache path, and exits 0

#### Scenario: Status without a cache builds nothing

- **GIVEN** no cache for the workspace and no provider credential
- **WHEN** `lunate index status` runs
- **THEN** it says there is no cached index, exits 0, makes no embeddings request and creates no
  file

#### Scenario: Clear deletes only this workspace's cache

- **GIVEN** a cache for this workspace and a cache for another workspace
- **WHEN** `lunate index clear` runs in this workspace
- **THEN** this workspace's cache file is deleted, the other workspace's cache file remains, and
  the workspace's own files are untouched

#### Scenario: Clear with nothing cached

- **GIVEN** no cache for the workspace
- **WHEN** `lunate index clear` runs
- **THEN** it reports that there was nothing to clear and exits 0

#### Scenario: An unknown argument is a usage error

- **GIVEN** `lunate index status unexpected` or `lunate index prune`
- **WHEN** the command validates its arguments
- **THEN** it prints the usage line and exits 2

### Requirement: The upload to the embeddings provider is disclosed

The documentation SHALL state, where the user enables `semantic_search`, that enabling it uploads
the workspace's indexed file text to the embeddings provider, that the local cache under the state
root holds only what was embedded, and that the provider is the one the `usages.embeddings` profile
names. The disclosure SHALL name the setting that bounds the upload (`tools.semanticSearch.maxChunks`)
and the command that reports or clears the cache (`lunate index status`, `lunate index clear`).

#### Scenario: The embeddings documentation states the upload

- **GIVEN** `docs/models-and-providers.md`'s `embeddings` usage section and the settings reference's
  `tools.extra` and `usages.embeddings` entries
- **WHEN** a reader looks up how to enable `semantic_search`
- **THEN** the text says that the workspace's file text is uploaded to the embeddings provider, and
  names the chunk cap setting and the two index commands

### Requirement: The workspace index follows file changes with a watcher

While a session with `semantic_search` enabled has an active index, a recursive file watcher SHALL
observe the canonical workspace root. Events for indexed files SHALL be coalesced and reconciled in
the background: a created or modified file SHALL be re-chunked and only its new or changed chunks
SHALL be embedded, a deleted or renamed-away file SHALL have its chunks removed, and the SQLite
cache SHALL be updated with the resulting set. Unchanged chunks SHALL keep their vectors and SHALL
NOT be embedded again, and a reconcile SHALL apply the same gitignore, binary, size and chunk-cap
rules as the workspace walk. Watching SHALL start with the index in the background, SHALL NOT block
session composition, and SHALL stop when the session is cancelled or the index is disposed. A
watcher failure or overflow SHALL leave the previous index and cache usable and SHALL be silent; the
next search SHALL reconcile synchronously and report any provider failure.

#### Scenario: A watched edit is indexed without a search

- **GIVEN** a warmed index with a watcher and two files
- **WHEN** one file's text changes and the watcher reconciles
- **THEN** only that file's chunks are embedded again, the cache holds the new vectors, and the next
  search embeds only its query and returns the changed file as a hit

#### Scenario: A watched create adds chunks and a watched delete removes them

- **GIVEN** a warmed index with a watcher
- **WHEN** a new source file is created and then deleted
- **THEN** the create embeds the new file's chunks into the index and cache, and the delete removes
  them without re-embedding the other files

#### Scenario: The watcher ignores excluded files

- **GIVEN** a warmed index with a watcher and a `.gitignore` excluding `bin/`
- **WHEN** a file under `bin/`, a binary file or an oversized file changes
- **THEN** the watcher embeds nothing and the index is unchanged

#### Scenario: A burst of changes coalesces

- **GIVEN** a warmed index with a watcher
- **WHEN** one file is written several times in quick succession
- **THEN** the watcher reconciles the final content once without re-embedding the rest of the
  workspace
