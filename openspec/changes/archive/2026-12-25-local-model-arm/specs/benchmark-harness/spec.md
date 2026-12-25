## ADDED Requirements

### Requirement: A local model arm names an OpenAI-compatible endpoint and context window

A run definition MAY name a local Lunate arm: an arm entry that names `baseUrl` (an absolute
http(s) URL), `apiFamily` (an OpenAI-compatible family name such as `openai-chat`) and a positive
integer `contextWindow`, and carries no `credential` field. The definition loader SHALL refuse a
local arm that is missing `baseUrl`, `apiFamily` or `contextWindow`, names an unknown API family or
a non-positive context window, or carries a `credential` field, naming the arm and the offending
field. The committed local run definition at `eval/swebench/local.json` SHALL name the local
endpoint, the model id and its context window, SHALL name an OpenAI-compatible family, and SHALL
carry no credential field. The local model id SHALL be recorded in
`eval/swebench/litellm-models.json` with zero cost lanes, so the price pre-flight resolves it at
zero from the run's LiteLLM registry and the instance row and arm report charge its token lanes at
zero while still reporting its tokens and steps.

The orchestrator SHALL prepare a local arm's home with `settings.json` and a schema-2 user
`models.json` entry carrying the endpoint, the wire model id, the API family, the declared context
window, tool support and zero pricing, with no provider credential reference, so the product
reaches the foreign endpoint through its existing no-real-key path and resolves sizes and compaction
from the declared context window. The adapter SHALL allow a prepared home that binds a local model
endpoint and names no credential reference to run without forwarding a credential.

#### Scenario: The local config parses with an OpenAI-compatible family and no credential

- **GIVEN** the committed `eval/swebench/local.json`
- **WHEN** the orchestrator loads the definition
- **THEN** its local arm names an http(s) `baseUrl`, a model id, `apiFamily: "openai-chat"` and a
  positive `contextWindow`, and carries no `credential` field

#### Scenario: A local arm's config is validated

- **GIVEN** a run definition whose local arm omits `baseUrl`, `contextWindow` or `apiFamily`, names
  an unknown family, or carries a `credential` field
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the offending field and starts no instance

#### Scenario: A local run prices at zero while reporting tokens and steps

- **GIVEN** the committed local definition and an instance trajectory carrying usage records with
  input and output tokens and tool calls
- **WHEN** the orchestrator reads the row and writes the summary
- **THEN** the row and arm report spend `$0.0000` priced from the registry, and the tokens and steps
  are still reported rather than unknown

#### Scenario: The local home binds the declared context window without a credential

- **GIVEN** the committed local arm
- **WHEN** the orchestrator prepares its home
- **THEN** `models.json` carries the endpoint, API family, declared context window, tool support and
  zero pricing, and neither the home nor the run forwards or names a provider credential

#### Scenario: A local arm runs with no forwarded credential

- **GIVEN** an adapter invocation with a prepared home whose model entry names a local endpoint and
  whose files name no credential reference
- **WHEN** no provider credential is set in the environment
- **THEN** the adapter starts the container with no credential variable forwarded and still records
  the run

### Requirement: An unreachable local endpoint stops the run before the sample

Before the first sample instance starts, the orchestrator SHALL probe each local arm's endpoint. A
transport error, refused connection or timeout SHALL fail the run nonzero as an infrastructure
failure, naming the arm and the endpoint, and SHALL start no instance, write no instance row or
prediction and write its record under `preflight/endpoint/endpoint.json`. Any HTTP response from the
server SHALL count as reachable, including a non-2xx status, because the endpoint answered.

#### Scenario: An unreachable endpoint stops the run before any instance

- **GIVEN** a local definition whose endpoint refuses connections
- **WHEN** the orchestrator runs the local arm
- **THEN** it exits nonzero naming the endpoint, records the infrastructure failure, starts no
  instance and writes no instance row

#### Scenario: A reachable endpoint starts the sample

- **GIVEN** a local definition whose endpoint answers an HTTP request
- **WHEN** the orchestrator runs the local arm
- **THEN** the endpoint pre-flight passes, records it under the run tree, and the sample starts

## MODIFIED Requirements

### Requirement: Published run definition

The repository SHALL record the published benchmark run as data, not as prose: a pinned subset of
SWE-bench Verified instance ids in `eval/swebench/instances.txt`, the selection rule that produced
it, and an arm list in `eval/swebench/run.json` whose every entry names the tool that runs the arm
(`lunate`, `mini-swe-agent` or `freehand`), the arm's tier, its exact model id and — unless it is a
local arm — its credential environment variable. Arm names SHALL be unique. A Lunate arm SHALL name
`semanticSearch` as `on` or `off`; an `on` arm SHALL name the embeddings model and the credential
variable its prepared home binds to `usages.embeddings`, and an `off` arm SHALL NOT name one. A
Lunate arm MAY instead be a decision arm, named by its `main` model, its `decision` model, its
`decisionLayer` value and a note, and each of those models SHALL name its credential variable. A
Lunate arm MAY be a local arm: it names `baseUrl`, `apiFamily` and `contextWindow`, carries no
`credential` field, and runs against that OpenAI-compatible endpoint with no key. A Lunate arm MAY
name a `framing`: a path, relative to the definition, to a committed prompt template whose text
wraps the problem statement. A Lunate arm MAY name `tools`: the exact list of tool names to pass to
the product's own `--tools` selection, which SHALL be non-empty and SHALL name each tool once. A
Lunate arm MAY name `printOverlay`: a boolean that writes the product's `printOverlay` settings row
into the arm's prepared home, `true` enabling the `-p` mode overlay and `false` or an absent field
running without it; a `printOverlay` arm SHALL run as the only configuration of its home when the
arm also names a semantic-search or decision home, the row SHALL join that home's settings. A
baseline arm (`mini-swe-agent` or `freehand`) SHALL NOT name a framing, a tool selection or
`printOverlay`, because those are Lunate's launch prompt, Lunate's flag and Lunate's settings row. A
run definition MAY name a `reference`: the line the run's comparison is read against, carrying its
name and the resolved count, attempt count, step count and per-phase step counts that line
published. The run definition SHALL record the dataset name and split, the per-instance timeout and
the single cost cap for the run. The pinned definition SHALL name exactly three arms — the Lunate
budget arm `framed` (the committed framing file, all tools), the Lunate budget arm `framed-minimal`
(the same framing file, tools limited to `read`, `write`, `edit` and `bash`) and the Lunate budget
arm `off-fresh` (no framing, no tool selection: the off arm's configuration, unchanged) — and its
subset SHALL be the 100 unique instances at indices 0, 5, 10, …, 495 of the lexicographic order of
the 500-instance Verified test split — containing every id of the previous 50-instance sample at
indices 0, 10, …, 490 and every id of the 27 instances the #1154 runs compared — with the selection
rule recorded beside the ids. Every arm SHALL run every instance of the pinned subset, so the arms
differ in their configuration, never in their sample. Re-running the recorded commands with the
recorded dataset SHALL select exactly the recorded instances and arms, and the summary of a run
SHALL report each of that run's arms, with the framing, tool selection and `printOverlay` state
beside its numbers.

#### Scenario: The subset is pinned and reproducible

- **GIVEN** the committed `eval/swebench/instances.txt` and `eval/swebench/run.json`
- **WHEN** the orchestrator reads them against the official Verified test split
- **THEN** it selects exactly the listed 100 unique instance ids, which are the ids at indices
  0, 5, 10, …, 495 of the recorded lexicographic order, includes every id of the previous
  50-instance sample and of the 27-instance #1154 sample, and it rejects an id the dataset does
  not contain

#### Scenario: Both models run the same subset

- **GIVEN** the pinned run definition
- **WHEN** the orchestrator runs the definition
- **THEN** every arm is invoked on every instance in the pinned subset, and the summary labels each
  arm's tier and exact model id beside the arm's name

#### Scenario: The comparison arms differ only in the tool

- **GIVEN** the two framed Lunate budget arms of the pinned definition
- **WHEN** the orchestrator prepares their configuration
- **THEN** both name the same model id, credential and framing file, `framed` names no `tools`
  selection and so runs the product's full set, and `framed-minimal` names exactly
  `read`, `write`, `edit` and `bash`

#### Scenario: The off-fresh arm is the unchanged off arm

- **GIVEN** the pinned definition's `off-fresh` arm and the off arm's recorded configuration
- **WHEN** the orchestrator prepares the arm
- **THEN** it names `semanticSearch: "off"`, no embeddings model, no framing and no tool selection,
  runs with no prepared home, and differs from the recorded off arm in its name and note only

#### Scenario: A print-overlay arm is the mode layer and nothing else

- **GIVEN** two Lunate arms on one model and one credential that differ only in `printOverlay`, one
  `true` and one absent
- **WHEN** the orchestrator prepares their configuration
- **THEN** the on arm's prepared home carries `printOverlay: true` and no other settings row, the off
  arm runs with no prepared home, both run the same instances, and the on arm's summary records
  `printOverlay: true` while the off arm's records `false`

#### Scenario: A freehand arm is accepted as a baseline

- **GIVEN** a run definition whose arm names `tool: "freehand"` and a model a Lunate arm runs
- **WHEN** the orchestrator loads the definition
- **THEN** it accepts the arm as a baseline, and the baseline pass runs it beside mini-swe-agent

#### Scenario: A local arm is accepted without a credential

- **GIVEN** a run definition whose Lunate arm names `baseUrl`, `apiFamily` and `contextWindow` and
  no `credential`
- **WHEN** the orchestrator loads the definition
- **THEN** it accepts the arm and the local arm runs against the declared endpoint with no key

#### Scenario: An arm with an unknown tool is refused

- **GIVEN** a run definition whose arm names a tool the harness does not run
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted tools, and starts no instance

#### Scenario: A framing or tool selection on a baseline arm is refused

- **GIVEN** a `mini-swe-agent` arm that names a framing file or a tool selection
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the Lunate-only field, and starts no instance

#### Scenario: A print overlay on a baseline arm is refused

- **GIVEN** a `mini-swe-agent` arm that names `printOverlay`
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the Lunate-only settings row, and starts no
  instance

#### Scenario: A non-boolean print overlay is refused

- **GIVEN** a Lunate arm whose `printOverlay` is not a boolean
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted values, and starts no instance

#### Scenario: A reference line with an unknown phase is refused

- **GIVEN** a run definition whose `reference` names a phase outside `explore`, `edit`, `verify` and
  `after-fix`, or a count that is not a non-negative integer
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the reference line and the accepted phases, and starts
  no instance

#### Scenario: An empty tool selection is refused

- **GIVEN** a Lunate arm whose `tools` list is empty or carries an empty name
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the non-empty tool list, and starts no
  instance

#### Scenario: An on arm without an embeddings model is refused

- **GIVEN** a Lunate arm that names `semanticSearch: "on"` and no embeddings model
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the missing embeddings model, and starts no
  instance

#### Scenario: A decision arm without both models is refused

- **GIVEN** a run definition whose `decision` arm lacks a `main` or a `decision` model, or names two
  decision arms
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the decision arm, and starts no instance

#### Scenario: The decision arm carries its configuration as data

- **GIVEN** a run definition whose arm names the `decision` tier, a `main` model, a `decision` model,
  `decisionLayer: "on"` and a note
- **WHEN** the orchestrator runs that arm
- **THEN** it invokes the adapter with the `main` model id, writes the arm's prepared home whose
  settings bind the decision profile to the decision model, forwards each model entry's credential
  variable by name, and records the arm in the summary under its two model ids

### Requirement: Honest preflight and dry-run outcome

Before starting a container the adapter SHALL check Docker, the Lunate binary, the instance
metadata, the model id, the framing file it was given and at least one forwarded credential — except
that a prepared home binding a local model endpoint with no credential reference needs no forwarded
credential — and SHALL exit nonzero with one message per missing prerequisite. A dry run SHALL exit 0
only when the instance produced both artifacts and Lunate exited 0; any other outcome SHALL be a
nonzero exit with the instance's failure reason recorded in `run.json` and on stderr.

#### Scenario: Missing credentials stop before the container

- **GIVEN** no provider key in the environment and no local prepared home
- **WHEN** the adapter starts a dry run
- **THEN** it exits nonzero, names the credential environment variable to set, and starts no container

#### Scenario: A local prepared home needs no credential

- **GIVEN** no provider key in the environment and a prepared home whose model entry names a local
  endpoint
- **WHEN** the adapter starts a dry run with that home
- **THEN** it forwards no credential variable and starts the container for the local model

#### Scenario: A missing framing file stops before the container

- **GIVEN** `--framing` naming a file that does not exist
- **WHEN** the adapter starts
- **THEN** it exits nonzero, names the path it could not read, and starts no container

#### Scenario: A non-zero Lunate exit is an honest failed dry run

- **GIVEN** Lunate exits 2 inside the image after writing its trajectory
- **WHEN** the dry run finishes
- **THEN** the adapter exits nonzero, records `exitCode: 2`, and prints the path to the trajectory and log

### Requirement: Every priced model resolves before the run starts

The orchestrator SHALL resolve the price of every model its own cost model charges before the first
instance of a run and SHALL refuse to start when one has no price. The check SHALL cover each Lunate
arm's chat model, a decision arm's decision model, a semantic-search-on arm's embeddings model, and
each baseline arm's model alias. It SHALL cover the whole definition whatever `--arm` selects: an arm
the pass does not run is still a model the same definition names, so a selected-arm pass SHALL NOT
narrow the check and start while another configured arm is unpriced. A Lunate
model's price SHALL come from an explicit `pricing` entry in the run definition (the catalog's lane
shape: `input`, `output`, `cacheRead`, `cacheWrite` as US dollars per million tokens) or, when the
entry declares none, from the embedded catalog `src/Lunate.Ai/models.json`, or — for a local arm,
whose endpoint is not a hosted provider — from the run's LiteLLM price registry with an all-zero
entry accepted as a zero price. A baseline alias's price SHALL come from the LiteLLM price registry
the definition names (`baseline.priceRegistry`, relative to the definition, defaulting to
`eval/swebench/litellm-models.json`), and a `pricing` entry on the baseline arm SHALL pin or
override the rates of the alias it runs as; the orchestrator SHALL write the registry the baseline
arm is billed from as the committed registry merged with those entries, so a pinned price reaches
LiteLLM instead of only the pre-flight. A semantic-search-on arm's
embeddings model SHALL resolve the same way: from a `pricing` entry on the arm's `embeddings` entry
or, when that entry declares none, from the catalog entry the arm's aggregator overlay copies the
model's facts and price from, and a model that resolves none SHALL be refused by name like any
other. The refusal SHALL name the arm and the model, SHALL say which entry would price it, and SHALL
exit nonzero without starting an instance, writing an instance row or writing a summary. The check
SHALL make no network request and SHALL write its record — one entry per model with its price, its
source and the alias a baseline runs — under the run tree before any instance starts. A `pricing`
entry the check accepts SHALL be the rate the run accounts at, not only the rate it reads: a role
the definition prices — an arm's chat model, including a price a decision arm states on its `main`
entry, a decision arm's decision model or a semantic-search-on arm's embeddings model — SHALL be
charged at that entry's rate from its usage records' token lanes, even when the row also reports the
arm's own cost-limit event, so the spend the cap compares is the rate the pre-flight accepted, and
the models overlay a semantic-search-on arm's prepared home carries SHALL state the entry's rate. A
merge pass SHALL spend nothing and therefore SHALL NOT need the check.

#### Scenario: A model with no price refuses the run by name

- **GIVEN** a run definition naming a model that has neither a `pricing` entry nor a catalog price
- **WHEN** the orchestrator resolves the run's prices before its first instance
- **THEN** it exits nonzero, names that model, says which entry would price it, and starts no instance and writes no instance row

#### Scenario: A local model's zero registry entry is a price

- **GIVEN** a local arm whose model id the run's LiteLLM registry carries with all-zero cost lanes
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the record names the source as the registry with zero lane rates, the pre-flight accepts
  it, and the run starts

#### Scenario: A selected arm does not narrow the check

- **GIVEN** a run definition whose selected arm is priced and whose other arm names a model with no price
- **WHEN** the orchestrator resolves the run's prices before its first instance
- **THEN** it exits nonzero naming the unpriced model and its arm, and starts no instance for either arm

#### Scenario: An explicit price entry starts the run

- **GIVEN** a run definition whose model carries a `pricing` entry and whose catalog carries no price for it
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the model resolves from that entry, the record names the source as the definition, and the sample starts

#### Scenario: A decision arm's main price prices its chat model

- **GIVEN** a decision arm whose `main` model the catalog does not price and whose `main` entry states a `pricing` entry
- **WHEN** the orchestrator resolves the run's prices and writes its record
- **THEN** the chat model resolves from the `main` entry, its record names the source as the definition and carries that entry's rate, and the sample starts

#### Scenario: A definition-priced row that hit the cost limit is charged at the definition's rate

- **GIVEN** a run whose arm states a `pricing` entry and whose trajectory carries usage records and the arm's own cost-limit event
- **WHEN** the orchestrator records the instance's spend
- **THEN** the row is charged at the definition's rate from its records' token lanes rather than at the event's spend, so the spend the cap compares is the rate the pre-flight accepted

#### Scenario: A definition price is the rate the run charges

- **GIVEN** a run definition whose decision arm prices its decision model and whose semantic-search-on arm prices its embeddings model, each with a `pricing` entry
- **WHEN** the orchestrator records an instance's spend and prepares that arm's home
- **THEN** the decision model's records are charged at its entry's rate rather than at the price the product stamped, and the overlay the home carries states the embeddings entry's rate, so the price the pre-flight accepted is the price the run accounts at

#### Scenario: A catalog price is enough

- **GIVEN** a run definition whose model declares no `pricing` entry and whose id the embedded catalog prices
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the model resolves from the catalog and the sample starts

#### Scenario: An aggregator embeddings id resolves from the catalog entry it overlays

- **GIVEN** a semantic-search-on arm whose embeddings model is an aggregator id the embedded catalog carries under its bare id or its wire id, with a `pricing` entry on that catalog entry
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the embeddings model resolves from that catalog entry, the record names the source as the catalog, and the sample starts

#### Scenario: An embeddings model with no price refuses the run by name

- **GIVEN** a semantic-search-on arm whose embeddings model has neither a `pricing` entry on the arm nor a catalog entry it resolves to
- **WHEN** the orchestrator resolves the run's prices before its first instance
- **THEN** it exits nonzero, names the arm and the embeddings model, and starts no instance and writes no summary

#### Scenario: A baseline alias without a registry price refuses the run

- **GIVEN** a baseline arm whose alias the run's LiteLLM registry does not price
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the run exits nonzero naming the arm, the model and the alias, and the baseline starts no instance

#### Scenario: A pinned baseline price reaches the registry LiteLLM bills from

- **GIVEN** a run definition whose baseline arm states a `pricing` entry for an alias the committed registry omits
- **WHEN** the orchestrator prepares the baseline arm
- **THEN** the pre-flight resolves that alias from the definition, the registry the arm is given carries the entry, and the arm is billed at the pinned rate

#### Scenario: The pre-flight record names every model's price

- **GIVEN** a run definition whose arms resolve their prices from the definition, the catalog and the registry
- **WHEN** the orchestrator writes its price record under the run tree
- **THEN** the record carries one entry per priced model with its arm, its model id, its price and its source, and no instance row was written

#### Scenario: A merge pass resolves no price

- **GIVEN** a `--arm merge` invocation over an existing run tree
- **WHEN** the orchestrator runs
- **THEN** it resolves no price and starts no instance, because a merge spends nothing
