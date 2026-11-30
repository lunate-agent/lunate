## MODIFIED Requirements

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
