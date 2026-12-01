## ADDED Requirements

### Requirement: The prepared on home resolves its embeddings binding

The orchestrator's prepared home for a `semanticSearch: "on"` arm SHALL derive the provider entry's
family URLs from the repository's provider preset, never from a hand-picked subset of keys. When a
preset declares its default-family URL only through `baseUrl` and also declares another family in
`baseUrls`, the generated entry SHALL carry the default family URL in `baseUrls` as well, so a
profile for an `openai-chat` embedding model has an endpoint. When the pinned embeddings model is not
in the embedded catalog, the home SHALL carry a schema-2 user `models.json` overlay that declares the
same model under the preset's provider, with its wire id, `openai-chat` family and embeddings
capability; the adapter SHALL copy that optional file beside the home's `settings.json` and
`providers.json` into the in-image `LUNATE_HOME`. A generated on home SHALL resolve an
`EmbeddingsBinding` through the product's own profile, catalog and provider resolution, not merely
look structurally plausible.

#### Scenario: A preset's default family URL reaches the generated entry

- **GIVEN** the pinned on arm over OpenRouter, whose preset declares `baseUrl` and only
  `baseUrls.systemone`
- **WHEN** the orchestrator prepares the arm's home
- **THEN** the provider entry carries `baseUrls.openai-chat` equal to the preset's `baseUrl` and keeps
  the preset's System One URL, headers and credential reference

#### Scenario: The generated home binds the product embeddings profile

- **GIVEN** the generated home for the pinned on arm
- **WHEN** the product resolves `usages.embeddings` from that home
- **THEN** an `EmbeddingsBinding` names the embeddings profile, the OpenRouter provider and
  `openrouter/openai/text-embedding-3-small`, and no warning says the tool is not offered

#### Scenario: The optional model catalog reaches the container

- **GIVEN** a prepared home that includes `models.json`
- **WHEN** the adapter copies the home into an instance
- **THEN** the in-image home contains `settings.json`, `providers.json` and `models.json`, and no other
  file from the source directory is copied

### Requirement: Semantic-search preflight before sample spend

Before the orchestrator starts the sample for an arm whose `semanticSearch` is `on`, it SHALL run a
preflight session with that arm's prepared home through the adapter and the official instance image.
The preflight SHALL use the product's plain print path so the "not offered" warning is not hidden by
the JSON projection. When the preflight log contains the product's `semantic_search is enabled but`
warning, the run SHALL exit nonzero, name the arm and the warning reason, and start no sample
instance. When the warning is absent, the run SHALL continue to the sample; a preflight session that
ends by its own run limit SHALL count as a successful probe because the tool set was composed before
the limit. A passing preflight SHALL NOT add an instance row to the sample.

#### Scenario: A home that cannot bind embeddings fails before the sample

- **GIVEN** an on arm whose prepared home leaves `usages.embeddings` unresolvable
- **WHEN** the preflight session reports the not-offered warning
- **THEN** the orchestrator exits nonzero, names the arm and the warning, and writes no instance row

#### Scenario: A bound home passes the preflight

- **GIVEN** an on arm whose generated home declares every required family URL and model
- **WHEN** the preflight session reports no not-offered warning
- **THEN** the orchestrator starts the sample with the same prepared home

#### Scenario: A limit stop is not a failed preflight

- **GIVEN** a preflight session that composed its tools and then reached its short wall-clock limit
- **WHEN** the preflight log carries no not-offered warning
- **THEN** the run continues to the sample

## MODIFIED Requirements

### Requirement: One documented entry point

The repository SHALL provide one harness adapter at `scripts/eval/swebench.py` whose behaviour is driven by documented CLI flags, including a one-instance dry run, the instance id, the model id, the Lunate binary, the output directory, the evaluation mode, the per-run timeout, an optional Lunate home directory so an arm can run with a prepared settings and provider pair, and a semantic-search preflight mode. `--help` SHALL list every flag and state the prerequisites. A run SHALL be reproducible from that command plus an official dataset instance; no environment-specific shell script is required.

#### Scenario: Help lists the dry-run and evaluation flags

- **GIVEN** a checkout with no run directory
- **WHEN** the adapter is invoked with `--help`
- **THEN** it exits 0 and the output names `--dry-run`, `--instance`, `--model`, `--lunate-bin`, `--output-dir`, `--dataset-file`, `--evaluate`, `--lunate-home` and `--preflight`

#### Scenario: A dry run is one instance

- **GIVEN** a local dataset file containing two instances
- **WHEN** the adapter runs with `--dry-run --instance <one-id> --model <id> --lunate-bin <linux-x64 binary>`
- **THEN** exactly that instance is executed and the run reports one result

#### Scenario: A missing required flag is a usage error

- **GIVEN** no `--instance` and no `--dry-run`
- **WHEN** the adapter starts
- **THEN** it exits 2 with a message that names the missing selection flag and writes no run directory

#### Scenario: A home directory supplies only settings and providers

- **GIVEN** a directory containing `settings.json` and `providers.json`
- **WHEN** the adapter runs with `--lunate-home <dir>`
- **THEN** exactly those two files are copied into the run directory's `lunate-home` and the in-image
  run reads them, and no other file from the directory is copied

#### Scenario: A home directory may also supply a model catalog

- **GIVEN** a directory containing `settings.json`, `providers.json` and `models.json`
- **WHEN** the adapter runs with `--lunate-home <dir>`
- **THEN** exactly those three files are copied into the run directory's `lunate-home` and the in-image
  run reads them, and no other file from the directory is copied

#### Scenario: A home without settings is refused

- **GIVEN** a directory with no `settings.json`
- **WHEN** the adapter runs with `--lunate-home <dir>`
- **THEN** it refuses with a usage error naming the missing file and starts no container

#### Scenario: A preflight runs one instance's image without the sample prompt

- **GIVEN** one selected instance and a prepared home
- **WHEN** the adapter runs with `--preflight --instance <id> --lunate-home <dir>`
- **THEN** it starts one container for that instance, runs the plain-print probe with the home, writes
  its log and exits by the warning result without invoking the official evaluation
