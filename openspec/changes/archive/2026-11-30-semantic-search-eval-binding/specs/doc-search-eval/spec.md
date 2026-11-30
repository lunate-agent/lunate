## ADDED Requirements

### Requirement: The on home resolves and is preflighted

The doc-search harness's prepared home for a `semanticSearch: "on"` arm SHALL derive the provider
entry's family URLs from the repository's provider preset, including the default `openai-chat` URL
when the preset declares it only through `baseUrl` beside another family. When the pinned embeddings
model is not in the embedded catalog, the home SHALL carry a schema-2 user `models.json` overlay that
declares it under the preset's provider with its wire id, `openai-chat` family and embeddings
capability. A generated on home SHALL resolve an `EmbeddingsBinding` through the product's own
resolution.

Before the first question of an on arm, the harness SHALL run one plain-print preflight session with
that arm's prepared home. If its stderr carries the product's `semantic_search is enabled but` warning,
the harness SHALL exit nonzero, name the arm and the warning reason, and start no question. If the
warning is absent, the harness SHALL start the arm's questions. The preflight is not a question row
and its tokens do not enter the summary.

#### Scenario: The on arm's provider entry carries the preset's chat URL

- **GIVEN** the pinned on arm over OpenRouter
- **WHEN** the harness writes its prepared home
- **THEN** the entry's `baseUrls` carries `openai-chat` from the preset's `baseUrl`, and the model
  overlay and provider entry together resolve the embeddings profile

#### Scenario: A not-offered on arm fails before the first question

- **GIVEN** an on arm whose home cannot bind its embeddings profile
- **WHEN** the preflight session reports the not-offered warning
- **THEN** the harness exits nonzero, names the arm and warning, and no question's artifacts or row
  are written

#### Scenario: A bound on arm passes the preflight

- **GIVEN** an on arm whose generated home resolves its embeddings profile
- **WHEN** the preflight session reports no not-offered warning
- **THEN** the harness runs every question on that arm with the same prepared home

#### Scenario: The off arm needs no preflight

- **GIVEN** the `tool-off` arm, which carries no prepared home
- **WHEN** the harness starts the run
- **THEN** it runs no semantic-search preflight for that arm
