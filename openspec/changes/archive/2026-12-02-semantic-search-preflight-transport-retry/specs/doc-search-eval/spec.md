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

When the third check's session fails with a transport failure — the request never reached the
embeddings endpoint, as the product reports `An error occurred while sending the request.` or names a
dropped connection, a refused connection, a name-resolution failure, a TLS handshake failure or a
client timeout — the harness SHALL run that one check once more after a short backoff before it stops
the run. A failure that is not a transport failure SHALL stop the run without a retry: the startup
refusal, a provider or model rejection, an input-length or chunk-limit `HTTP 400`, a missing tool, a
probe that makes no call and an empty result set are each decided on their own attempt. The harness
SHALL write every search attempt's trajectory and log under the preflight directory, beside the
decisive attempt, and an attempts record that names for each attempt whether it was a transport
failure, its exit code, its own output and the backoff that followed it, so a run that needed the
retry reads differently from one that did not. A stop caused by the search check SHALL name the arm,
the attempt that failed out of the attempts made, and that attempt's own output; when an earlier
attempt failed, the message SHALL report its reason too. A retry that returns at least one hit SHALL
continue the arm and SHALL print one line saying the preflight needed the retry.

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

#### Scenario: A transport failure is retried once and both attempts are recorded

- **GIVEN** an on arm whose first real search fails with a transport error such as
  `An error occurred while sending the request.`
- **WHEN** the harness runs the search check again after a short backoff and the second call returns
  at least one hit
- **THEN** the harness continues the arm, prints that the preflight needed the retry, and the
  preflight directory carries both attempts' trajectories, logs and an attempts record

#### Scenario: A transport failure on both attempts stops the run with both attempts

- **GIVEN** an on arm whose real search fails with a transport error on the first attempt and again
  on the retry
- **WHEN** the harness stops the run
- **THEN** it exits nonzero, names the arm, both attempts and the retry's own output, writes no
  question row, and the attempts record carries both failures

#### Scenario: A non-transport failure is not retried

- **GIVEN** an on arm whose real search fails with an input-length or chunk-limit `HTTP 400`
- **WHEN** the search check decides the failure
- **THEN** the harness exits nonzero on that first attempt, names the arm and the call's own output,
  and makes no retry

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
