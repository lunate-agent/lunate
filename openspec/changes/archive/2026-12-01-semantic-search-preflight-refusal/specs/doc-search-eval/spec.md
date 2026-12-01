## MODIFIED Requirements

### Requirement: The on home resolves and is preflighted

The doc-search harness's prepared home for a `semanticSearch: "on"` arm SHALL derive the provider
entry's family URLs from the repository's provider preset, including the default `openai-chat` URL
when the preset declares it only through `baseUrl` beside another family. When the pinned embeddings
model is not in the embedded catalog, the home SHALL carry a schema-2 user `models.json` overlay that
declares it under the preset's provider with its wire id, `openai-chat` family and embeddings
capability. A generated on home SHALL resolve an `EmbeddingsBinding` through the product's own
resolution.

Before the first question of an on arm, the harness SHALL run three preflight checks with that arm's
prepared home and SHALL start no question unless all three pass. First, a plain-print session SHALL
prove that the home binds its embeddings profile, recognised by the absence of the product's startup
refusal: an enabled `semantic_search` whose `usages.embeddings` cannot bind fails the startup with
`semantic_search is enabled in 'tools.extra' but ...` and a nonzero exit, so either that line or that
exit fails this check with the line as the reason. A session that ends by its own run limit still
passes this check because the tool set was composed before the limit. Second, the harness SHALL
inspect the first session's composed tool list and require `semantic_search` to be present. Third, the
harness SHALL issue one real `semantic_search` call in this repository through the JSON print path and
require at least one hit.

The preflight sessions SHALL pass no tool-selection launch flag: the composed list they inspect and
the tool they may call SHALL be the prepared home's own composition, the same one the questions run
with. A `--extra-tools` launch flag replaces the home's `tools.extra` list, so a probe that named the
tool there would report it as offered even when the home does not enable it.

A startup that neither refuses nor leaves the tool out of the composed list SHALL NOT be enough to
continue. When the tool is absent from the composed list, when the session makes no `semantic_search`
call, when the call returns an error (including an `HTTP 400` embeddings failure), or when the call
returns an empty result set, the harness SHALL exit nonzero, name the arm and the failure reason, and
start no question. An error or empty result SHALL be reported with the call's own output, not a
generic preflight message. The preflight is not a question row and its tokens do not enter the
summary. The off arm SHALL run no preflight.

#### Scenario: The on arm's provider entry carries the preset's chat URL

- **GIVEN** the pinned on arm over OpenRouter
- **WHEN** the harness writes its prepared home
- **THEN** the entry's `baseUrls` carries `openai-chat` from the preset's `baseUrl`, and the model
  overlay and provider entry together resolve the embeddings profile

#### Scenario: A not-offered on arm fails before the first question

- **GIVEN** an on arm whose home cannot bind its embeddings profile
- **WHEN** the preflight session refuses the startup with the product's
  `semantic_search is enabled in 'tools.extra' but ...` line
- **THEN** the harness exits nonzero, names the arm and that line, and no question's artifacts or row
  are written

#### Scenario: A tool list without semantic_search fails before the first question

- **GIVEN** an on arm whose first session composes successfully but does not list `semantic_search`
- **WHEN** the preflight inspects the composed tool list
- **THEN** the harness exits nonzero, names the arm and the tool list, and writes no question row

#### Scenario: A home that does not enable the tool is not masked by the probe

- **GIVEN** an on arm whose prepared home binds its embeddings profile but does not name the tool in
  `tools.extra`
- **WHEN** the preflight composes its sessions from that home with no tool-selection launch flag
- **THEN** the composed tool list does not carry `semantic_search` and the harness exits nonzero
  before the first question

#### Scenario: A bound on arm passes the preflight

- **GIVEN** an on arm whose generated home resolves its embeddings profile
- **WHEN** the first session lists `semantic_search` and a real call returns at least one hit
- **THEN** the harness runs every question on that arm with the same prepared home

#### Scenario: A search error stops the run with its own message

- **GIVEN** an on arm whose first session lists `semantic_search` and calls it
- **WHEN** the call returns an error such as an embeddings `HTTP 400`
- **THEN** the harness exits nonzero, reports the call's own error, and starts no question

#### Scenario: An empty search result is a failed preflight

- **GIVEN** an on arm whose first session lists `semantic_search` and calls it
- **WHEN** the call returns no hit
- **THEN** the harness exits nonzero, reports the empty result, and starts no question

#### Scenario: A probe that never calls the tool is a failed preflight

- **GIVEN** an on arm whose first session lists `semantic_search` but does not call it
- **WHEN** the preflight inspects the probe trajectory
- **THEN** the harness exits nonzero and starts no question, because a real search was not demonstrated

#### Scenario: The off arm needs no preflight

- **GIVEN** the `tool-off` arm, which carries no prepared home
- **WHEN** the harness starts the run
- **THEN** it runs no semantic-search preflight for that arm
