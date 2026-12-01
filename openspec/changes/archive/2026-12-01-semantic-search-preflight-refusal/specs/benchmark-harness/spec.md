## MODIFIED Requirements

### Requirement: Semantic-search preflight before sample spend

Before the orchestrator starts the sample for an arm whose `semanticSearch` is `on`, it SHALL run the
adapter's preflight with that arm's prepared home and the official first instance image. The preflight
SHALL perform three checks in order and SHALL start no sample instance unless all three pass. First, a
plain-print session SHALL prove that the home binds its embeddings profile, recognised by the absence
of the product's startup refusal: an enabled `semantic_search` whose `usages.embeddings` cannot bind
fails the startup with `semantic_search is enabled in 'tools.extra' but ...` and a nonzero exit, so
either that line or that exit fails this check with the line as the reason. A session that ends by its
own run limit still passes this check because the tool set was composed before the limit. Second, the
preflight SHALL inspect the first session's composed tool list and require `semantic_search` to be
present. Third, the preflight SHALL issue one real `semantic_search` call in the first instance's
`/testbed` repository and require at least one hit.

The preflight sessions SHALL pass no tool-selection launch flag: the composed list they inspect and
the tool they may call SHALL be the prepared home's own composition, the same one the sample session
runs with. A `--extra-tools` launch flag replaces the home's `tools.extra` list, so a probe that named
the tool there would report it as offered even when the home does not enable it.

A startup that neither refuses nor leaves the tool out of the composed list SHALL NOT be enough to
continue. When the tool is absent from the composed list, when the session makes no `semantic_search`
call, when the call returns an error (including an `HTTP 400` embeddings failure), or when the call
returns an empty result set, the run SHALL exit nonzero, name the arm and the failure reason, and
start no sample instance. An error or empty result SHALL be reported with the call's own output, not a
generic preflight message. A passing preflight SHALL NOT add an instance row to the sample.

#### Scenario: A home that cannot bind embeddings fails before the sample

- **GIVEN** an on arm whose prepared home leaves `usages.embeddings` unresolvable
- **WHEN** the preflight's binding session refuses the startup with the product's
  `semantic_search is enabled in 'tools.extra' but ...` line
- **THEN** the orchestrator exits nonzero, names the arm and that line, and writes no instance row

#### Scenario: A limit stop is not a failed preflight

- **GIVEN** a preflight session that composed its tools and then reached its short wall-clock limit
- **WHEN** the preflight log carries no startup refusal
- **THEN** the binding check continues to the tool-list and real-search checks

#### Scenario: A tool list without semantic_search fails before the sample

- **GIVEN** an on arm whose first session composes successfully but does not list `semantic_search`
- **WHEN** the preflight inspects the composed tool list
- **THEN** the orchestrator exits nonzero, names the arm and the tool list, and writes no instance row

#### Scenario: A home that does not enable the tool is not masked by the probe

- **GIVEN** an on arm whose prepared home binds its embeddings profile but does not name the tool in
  `tools.extra`
- **WHEN** the preflight composes its sessions from that home with no tool-selection launch flag
- **THEN** the composed tool list does not carry `semantic_search` and the orchestrator exits nonzero
  before the sample

#### Scenario: A bound home passes the preflight

- **GIVEN** an on arm whose generated home binds every required family URL and model
- **WHEN** the first session lists `semantic_search` and a real call in `/testbed` returns a hit
- **THEN** the orchestrator starts the sample with the same prepared home

#### Scenario: A search error stops the run with its own message

- **GIVEN** an on arm whose first session lists `semantic_search` and calls it
- **WHEN** the call returns an error such as an embeddings `HTTP 400`
- **THEN** the orchestrator exits nonzero, reports the call's own error, and starts no sample instance

#### Scenario: An empty search result is a failed preflight

- **GIVEN** an on arm whose first session lists `semantic_search` and calls it
- **WHEN** the call returns no hit
- **THEN** the orchestrator exits nonzero, reports the empty result, and starts no sample instance

#### Scenario: A probe that never calls the tool is a failed preflight

- **GIVEN** an on arm whose first session lists `semantic_search` but does not call it
- **WHEN** the preflight inspects the probe trajectory
- **THEN** the orchestrator exits nonzero and starts no sample instance, because a real search was not
  demonstrated
