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
