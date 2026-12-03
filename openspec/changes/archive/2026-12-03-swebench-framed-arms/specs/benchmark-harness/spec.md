## ADDED Requirements

### Requirement: The framing is a committed file the definition names

The framing text an arm runs with SHALL live in its own committed file under
`eval/swebench/framings/`, and the arm SHALL name that file in `eval/swebench/run.json` rather than
carry the text inline. The file SHALL carry a comment naming the upstream template it is equivalent
to — mini-swe-agent 2.4.6's `minisweagent/config/benchmarks/swebench.yaml` SWE-bench template — and
it SHALL state that template's three parts: the workflow, the modification boundaries and the
stop. The equivalence SHALL therefore be reviewable by reading the file beside the comment, not
asserted by the harness. The template SHALL carry the problem statement through exactly one
placeholder, `{{problem_statement}}`, and no other placeholder SHALL be required to render it. The
adapter SHALL strip HTML comments from the template before the text becomes the model's prompt, so
the equivalence note addresses the reader and not the agent.

#### Scenario: The framing names what it is equivalent to

- **GIVEN** the committed framing file the pinned definition names
- **WHEN** a reader opens it
- **THEN** its comment names mini-swe-agent 2.4.6's SWE-bench template and the file carries the
  workflow, the boundaries and the stop that template states

#### Scenario: The reader's comment is not the model's prompt

- **GIVEN** the committed framing file, whose equivalence note is an HTML comment
- **WHEN** the adapter renders an instance's prompt from it
- **THEN** the prompt carries the template's prose with the issue and no HTML comment

#### Scenario: The pinned definition references the committed file

- **GIVEN** the committed `eval/swebench/run.json` and `eval/swebench/framings/`
- **WHEN** the orchestrator loads the definition
- **THEN** every framing it names resolves to a committed file, and no arm carries template text
  inline

#### Scenario: The issue travels through the placeholder

- **GIVEN** the committed framing file
- **WHEN** the adapter renders an instance's prompt from it
- **THEN** the template's `{{problem_statement}}` is replaced by that instance's problem statement
  and no `{{problem_statement}}` remains in the rendered prompt

## MODIFIED Requirements

### Requirement: One documented entry point

The repository SHALL provide one harness adapter at `scripts/eval/swebench.py` whose behaviour is driven by documented CLI flags, including a one-instance dry run, the instance id, the model id, the Lunate binary, the output directory, the evaluation mode, the per-run timeout, an optional Lunate home directory so an arm can run with a prepared settings and provider pair, an optional framing file whose text wraps the problem statement, an optional comma-separated tool selection passed to the product's own `--tools` flag, and a semantic-search preflight mode. `--help` SHALL list every flag and state the prerequisites. A run SHALL be reproducible from that command plus an official dataset instance; no environment-specific shell script is required.

#### Scenario: Help lists the dry-run and evaluation flags

- **GIVEN** a checkout with no run directory
- **WHEN** the adapter is invoked with `--help`
- **THEN** it exits 0 and the output names `--dry-run`, `--instance`, `--model`, `--lunate-bin`, `--output-dir`, `--dataset-file`, `--evaluate`, `--lunate-home`, `--framing`, `--tools` and `--preflight`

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

#### Scenario: An empty tool selection is a usage error

- **GIVEN** `--tools` with no tool name in it
- **WHEN** the adapter starts
- **THEN** it exits 2 with a message naming the comma-separated tool list and starts no container

#### Scenario: A preflight runs one instance's image without the sample prompt

- **GIVEN** one selected instance and a prepared home
- **WHEN** the adapter runs with `--preflight --instance <id> --lunate-home <dir>`
- **THEN** it starts one container for that instance, runs the binding, tool-list and real-search
  probes with the home, writes each probe's log and exit code, exits nonzero with the failing
  probe's own reason when any probe fails — including the product's startup refusal — and exits 0
  only when all three pass, without invoking the sample prompt or the official evaluation

### Requirement: Runs inside the official SWE-bench image

For each selected instance the adapter SHALL run Lunate inside the official SWE-bench image for that instance, in the image's `/testbed` checkout, as `lunate -p --json --yolo "<prompt>"` with the model passed through. The prompt SHALL be the instance's problem statement, or, when a framing file is given, that file's text with the problem statement substituted for its `{{problem_statement}}` placeholder; a framing that names no placeholder SHALL be refused before any container starts, because it would drop the issue. When a tool selection is given, the in-image invocation SHALL carry the product's own `--tools <names>` flag with exactly those names, so the restriction is the CLI's tool selection rather than a harness-side filter. The binary SHALL be a self-contained `linux-x64` executable mounted read-only into the container; a non-ELF or non-executable binary SHALL be refused before any container starts. The dataset instance SHALL supply the problem statement and the image name, and an image missing locally SHALL be pulled from the official repository before the run.

#### Scenario: The run executes in the image's testbed

- **GIVEN** an instance whose image is present locally and a valid linux-x64 Lunate binary
- **WHEN** the adapter executes the instance with no framing
- **THEN** the container command runs in `/testbed` and carries `-p --json --yolo` and the instance's problem statement as the prompt

#### Scenario: A framed arm's prompt is the template around the issue

- **GIVEN** a framing file whose text carries the issue at `{{problem_statement}}`
- **WHEN** the adapter executes the instance with `--framing <file>`
- **THEN** `<instance>/prompt.md` is that template with the instance's problem statement in place of
  the placeholder, and the in-image invocation reads that rendered prompt

#### Scenario: A framing without the issue placeholder is refused

- **GIVEN** a framing file that names no `{{problem_statement}}`
- **WHEN** the adapter starts
- **THEN** it exits 2 with a message naming the placeholder the issue would be lost without, and
  starts no container

#### Scenario: A tool selection reaches the product's own flag

- **GIVEN** an arm whose tool selection is `read,write,edit,bash`
- **WHEN** the adapter executes an instance for that arm
- **THEN** the in-image Lunate invocation carries `--tools read,write,edit,bash` exactly

#### Scenario: A host binary cannot run in the Linux image

- **GIVEN** a macOS executable passed as `--lunate-bin`
- **WHEN** the adapter starts
- **THEN** it exits 1 with a message naming the required `linux-x64` self-contained publish command and starts no container

#### Scenario: A missing image is pulled

- **GIVEN** an instance whose official image is absent from the local Docker daemon
- **WHEN** the adapter prepares the instance
- **THEN** it pulls the image named by the instance before the container starts

#### Scenario: A prepared home makes the tool-on arm reproducible

- **GIVEN** a prepared home whose `settings.json` enables `semantic_search` in `tools.extra` and binds `usages.embeddings`
- **WHEN** the adapter runs the same instance subset with and without that `--lunate-home`
- **THEN** both arms run the identical container command apart from the prepared home, and each
  arm's trajectory records its own steps and tokens

### Requirement: Patch and trajectory under known paths

A completed instance run SHALL leave the JSON event stream as `trajectory.jsonl` and the working-tree change as `patch.diff` in `<output-dir>/<run-id>/<instance-id>/`, together with the Lunate stderr log, the process exit code and a `run.json` that records the instance, model, image, exit code, timings, the framing file and the tool selection the instance ran with, and the artifact paths. The patch SHALL be produced from the image's `/testbed` working tree by `git diff`, and the trajectory SHALL be the unmodified `--json` stdout. The paths in `run.json` SHALL be relative to the run root so the directory can be moved.

#### Scenario: A successful run writes both artifacts

- **GIVEN** a Lunate run that edits the testbed and exits 0
- **WHEN** the adapter finishes the instance
- **THEN** `<run-dir>/<instance-id>/trajectory.jsonl` contains the event lines and `<run-dir>/<instance-id>/patch.diff` contains the diff, and `run.json` names both paths

#### Scenario: A failed Lunate run still keeps what it produced

- **GIVEN** a Lunate run that writes the trajectory and then exits 1
- **WHEN** the adapter finishes the instance
- **THEN** the artifacts are still written, `run.json` records exit code 1, and the adapter reports the instance as failed rather than as a completed evaluation

#### Scenario: The run record names the framing and the tool selection

- **GIVEN** an adapter run started with `--framing <file> --tools read,write,edit,bash`
- **WHEN** the run writes its `run.json`
- **THEN** the record carries that framing and that tool selection, so the prompt and the tool set
  that produced the trajectory travel with the artifacts

### Requirement: Honest preflight and dry-run outcome

Before starting a container the adapter SHALL check Docker, the Lunate binary, the instance metadata, the model id, the framing file it was given and at least one forwarded credential, and SHALL exit nonzero with one message per missing prerequisite. A dry run SHALL exit 0 only when the instance produced both artifacts and Lunate exited 0; any other outcome SHALL be a nonzero exit with the instance's failure reason recorded in `run.json` and on stderr.

#### Scenario: Missing credentials stop before the container

- **GIVEN** no provider key in the environment
- **WHEN** the adapter starts a dry run
- **THEN** it exits nonzero, names the credential environment variable to set, and starts no container

#### Scenario: A missing framing file stops before the container

- **GIVEN** `--framing` naming a file that does not exist
- **WHEN** the adapter starts
- **THEN** it exits nonzero, names the path it could not read, and starts no container

#### Scenario: A non-zero Lunate exit is an honest failed dry run

- **GIVEN** Lunate exits 2 inside the image after writing its trajectory
- **WHEN** the dry run finishes
- **THEN** the adapter exits nonzero, records `exitCode: 2`, and prints the path to the trajectory and log

### Requirement: Published run definition

The repository SHALL record the published benchmark run as data, not as prose: a pinned subset of SWE-bench Verified instance ids in `eval/swebench/instances.txt`, the selection rule that produced it, and an arm list in `eval/swebench/run.json` whose every entry names the tool that runs the arm (`lunate` or `mini-swe-agent`), the arm's tier, its exact model id and its credential environment variable. Arm names SHALL be unique. A Lunate arm SHALL name `semanticSearch` as `on` or `off`; an `on` arm SHALL name the embeddings model and the credential variable its prepared home binds to `usages.embeddings`, and an `off` arm SHALL NOT name one. A Lunate arm MAY instead be a decision arm, named by its `main` model, its `decision` model, its `decisionLayer` value and a note, and each of those models SHALL name its credential variable. A Lunate arm MAY name a `framing`: a path, relative to the definition, to a committed prompt template whose text wraps the problem statement. A Lunate arm MAY name `tools`: the exact list of tool names to pass to the product's own `--tools` selection, which SHALL be non-empty and SHALL name each tool once. A `mini-swe-agent` arm SHALL NOT name a framing or a tool selection, because those are Lunate's launch prompt and Lunate's flag. The run definition SHALL record the dataset name and split, the per-instance timeout and the single cost cap for the run. The pinned definition SHALL name exactly three arms — the Lunate budget arm `framed` (the committed framing file, all tools), the Lunate budget arm `framed-minimal` (the same framing file, tools limited to `read`, `write`, `edit` and `bash`) and the Lunate budget arm `off-fresh` (no framing, no tool selection: the off arm's configuration, unchanged) — and its subset SHALL be the 50 instances at indices 0, 10, …, 490 of the lexicographic order of the 500-instance Verified test split, with the selection rule recorded beside the ids. Every arm SHALL run every instance of the pinned subset, so the arms differ in their configuration, never in their sample. Re-running the recorded commands with the recorded dataset SHALL select exactly the recorded instances and arms, and the summary of a run SHALL report each of that run's arms.

#### Scenario: The subset is pinned and reproducible

- **GIVEN** the committed `eval/swebench/instances.txt` and `eval/swebench/run.json`
- **WHEN** the orchestrator reads them against the official Verified test split
- **THEN** it selects exactly the listed 50 instance ids, which are the ids at indices 0, 10, …, 490
  of the recorded lexicographic order, and it rejects an id the dataset does not contain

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

#### Scenario: An arm with an unknown tool is refused

- **GIVEN** a run definition whose arm names a tool the harness does not run
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted tools, and starts no instance

#### Scenario: A framing or tool selection on a baseline arm is refused

- **GIVEN** a `mini-swe-agent` arm that names a framing file or a tool selection
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the Lunate-only field, and starts no instance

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

#### Scenario: The decision arm carries its configuration as data

- **GIVEN** a run definition whose arm names the `decision` tier, a `main` model, a `decision` model,
  `decisionLayer: "on"` and a note
- **WHEN** the orchestrator runs that arm
- **THEN** it invokes the adapter with the `main` model id, writes the arm's prepared home whose
  settings bind the decision profile to the decision model, forwards each model entry's credential
  variable by name, and records the arm in the summary under its two model ids

#### Scenario: A decision arm without both models is refused

- **GIVEN** a run definition whose `decision` arm lacks a `main` or a `decision` model, or names two
  decision arms
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the decision arm, and starts no instance

### Requirement: mini-swe-agent baseline on the same subset

The published run SHALL run every arm whose tool is `mini-swe-agent` on the same pinned subset and the same model its Lunate counterpart runs, with its own cost limit, and SHALL submit its patches to the official SWE-bench evaluation. A baseline arm SHALL name a model id that a Lunate arm also runs, and the definition loader SHALL refuse a baseline arm whose model no Lunate arm runs. An arm named as a decision arm SHALL NOT be run as a baseline: mini-swe-agent has no decision layer, so inventing one would compare two different things. The baseline's resolved counts, spend, steps and wall time SHALL be recorded in the same committed summary as the Lunate arms. The committed run definition SHALL name the mini-swe-agent version and any provider-specific routing alias that produced the baseline numbers the run is read against, even when the definition runs no baseline arm of its own. A run that names no baseline arm SHALL still load and run its Lunate arms.

#### Scenario: The baseline uses the same instances and models

- **GIVEN** the committed subset and arm list
- **WHEN** the baseline arm runs
- **THEN** it is invoked with the same instance ids and the model id a Lunate arm runs, and a
  provider-specific routing alias is recorded in the run definition

#### Scenario: A baseline with no Lunate counterpart is refused

- **GIVEN** a run definition whose baseline arm names a model no Lunate arm runs
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the baseline arm and the model, and starts no instance

#### Scenario: The decision arm has no baseline counterpart

- **GIVEN** a run definition whose arm matrix includes a decision arm
- **WHEN** the baseline arm runs the subset
- **THEN** no baseline row is recorded for the decision arm

#### Scenario: The baseline is scored officially

- **GIVEN** a baseline run that produced predictions
- **WHEN** it finishes
- **THEN** its resolved count comes from the official evaluation report, not a local count

#### Scenario: A definition with only Lunate arms loads and runs

- **GIVEN** the pinned definition, whose three arms all name the `lunate` tool
- **WHEN** the orchestrator loads and runs it
- **THEN** the definition is accepted, the three arms run on the subset, and no baseline arm is
  started or recorded

### Requirement: Per-instance measurements and cost per resolved instance

The committed summary SHALL record, for every instance and every arm, the resolved verdict, the spend in US dollars, the step count, the wall time in seconds, the number of `semantic_search` calls the instance made, the framing it ran with and the tool selection it ran with — `none` for no framing and `all tools` for no tool selection, so an unrestricted arm reads as such rather than as an unrecorded one. It SHALL record for every arm its id, the sum of its instances' `semantic_search` calls, its framing and tool selection and the cost per resolved instance. An agent step SHALL be a model call of the arm's chat model: a decision-model call SHALL be counted separately as a decision step and SHALL NOT inflate the step count the single-model arms report, so the arms compare like for like. A `semantic_search` call SHALL be a `tool_call_start` event of the trajectory that names the tool, so a tool call inside a step is measured without becoming a step, and an arm that never enables the tool records zero. The wall time SHALL come from the instance's own run record, not from the summary's total runtime. Cost per resolved instance SHALL be the arm's spend divided by its resolved count, SHALL be reported as unknown when the arm resolved nothing or its spend is unpriced, and SHALL be formatted with invariant decimal digits. The rendered summary SHALL show the arm id, the same four numbers per arm, the search call count, the framing and the tool selection.

#### Scenario: A decision call is not an agent step

- **GIVEN** a decision-arm trajectory with four usage records, one of which names the arm's decision model
- **WHEN** the orchestrator reads that instance
- **THEN** the instance row records three agent steps and one decision step

#### Scenario: Wall time is the instance's own runtime

- **GIVEN** an instance whose run record starts at one timestamp and finishes at another
- **WHEN** the orchestrator writes the instance row
- **THEN** the row's seconds are that difference, and the arm's seconds are the sum of its instance rows

#### Scenario: The search call count is per instance and per arm

- **GIVEN** a trajectory with two `tool_call_start` events, one naming `semantic_search` and one
  naming `bash`
- **WHEN** the orchestrator reads that instance
- **THEN** the instance row records one `semantic_search` call, and the arm's total is the sum of
  its rows' counts

#### Scenario: An arm without the tool records no search calls

- **GIVEN** the Lunate budget arm with `semantic_search` off
- **WHEN** the orchestrator writes that arm's rows
- **THEN** every row and the arm report zero `semantic_search` calls rather than an unknown value

#### Scenario: Every row records the framing and the tool selection

- **GIVEN** a run of the pinned definition's `framed`, `framed-minimal` and `off-fresh` arms
- **WHEN** the orchestrator writes its summary
- **THEN** every instance row and every arm report carries the arm's framing and its tool selection,
  and the rendered summary shows both beside the arm's other numbers

#### Scenario: Cost per resolved instance is reported for every arm

- **GIVEN** an arm with spend and at least one resolved instance
- **WHEN** the summary is written
- **THEN** the arm reports its spend divided by its resolved count, and the rendered summary shows that number beside the arm's resolved count, spend and steps

#### Scenario: An arm with no resolved instance has no cost per resolve

- **GIVEN** an arm that resolved no instance
- **WHEN** the summary is written
- **THEN** its cost per resolved instance is reported as unknown rather than as its total spend or zero

### Requirement: The baseline arm is priced for the provider it runs as

A baseline arm SHALL run its model under a provider alias that the installed LiteLLM bills from its price map instead of from a provider-stated `usage.cost`, and
`eval/swebench/litellm-models.json` SHALL price that alias under the same provider key, at the same
per-token rates the Lunate arms' catalog charges for that model, so the arms' spend and cost per
resolved instance are comparable. An alias whose provider states the plan's zero charge SHALL NOT
be used: mini-swe-agent raises on a non-positive call cost and aborts the instance, which leaves the
arm short of the sample. The baseline arm SHALL forward the credential variable that provider reads
as well as the OpenAI-shaped one, and SHALL run mini-swe-agent on the container engine the run names
(`--docker`) through `MSWEA_DOCKER_EXECUTABLE`, because mini-swe-agent shells out to a container CLI
itself. The command that documents the run SHALL state the `docker` command the baseline arm needs on
a host whose engine is podman: the `MSWEA_DOCKER_EXECUTABLE` route where the installed mini-swe-agent
honours it, and a `docker`→`podman` shim on `PATH` otherwise. The committed run definition SHALL
record the baseline's version, alias and price registry, so a run that names no baseline arm of its
own still records which baseline numbers it is read against.

#### Scenario: The baseline's per-instance cost is positive

- **GIVEN** the committed price registry and the baseline alias the run definition records
- **WHEN** the baseline arm prices an instance whose provider states a zero `usage.cost`
- **THEN** the price comes from the registry under the alias's own provider key, is positive, and
  the arm continues to the next instance instead of aborting

#### Scenario: The baseline is priced like the Lunate arms

- **GIVEN** the recorded baseline alias and the Lunate arms' catalog
- **WHEN** a reader compares the registry's price for that model with the catalog's price
- **THEN** the per-token input, output and cache-read rates are equal, so the arms' spend and cost
  per resolved instance are comparable

#### Scenario: The baseline runs on the run's own container engine

- **GIVEN** a run started with `--docker podman` on a host with no `docker` command
- **WHEN** the baseline arm starts an instance
- **THEN** mini-swe-agent is given `MSWEA_DOCKER_EXECUTABLE=podman`, and the run's instructions
  state the `docker` shim a mini-swe-agent that ignores that variable still needs

#### Scenario: A complete baseline arm is the whole sample

- **GIVEN** a baseline arm whose instances are all priced positively
- **WHEN** the orchestrator runs the pinned sample
- **THEN** the arm attempted every selected instance, its official reports aggregate to the sample
  size, and the run exits 0

### Requirement: The prepared on home resolves its embeddings binding

The orchestrator's prepared home for a `semanticSearch: "on"` arm SHALL derive the provider entry's
family URLs from the repository's provider preset, never from a hand-picked subset of keys. When a
preset declares its default-family URL only through `baseUrl` and also declares another family in
`baseUrls`, the generated entry SHALL carry the default family URL in `baseUrls` as well, so a
profile for an `openai-chat` embedding model has an endpoint. When an on arm's embeddings model is not
in the embedded catalog, the home SHALL carry a schema-2 user `models.json` overlay that declares the
same model under the preset's provider, with its wire id, `openai-chat` family and embeddings
capability; the adapter SHALL copy that optional file beside the home's `settings.json` and
`providers.json` into the in-image `LUNATE_HOME`. A generated on home SHALL resolve an
`EmbeddingsBinding` through the product's own profile, catalog and provider resolution, not merely
look structurally plausible.

#### Scenario: A preset's default family URL reaches the generated entry

- **GIVEN** an on arm over OpenRouter, whose preset declares `baseUrl` and only
  `baseUrls.systemone`
- **WHEN** the orchestrator prepares the arm's home
- **THEN** the provider entry carries `baseUrls.openai-chat` equal to the preset's `baseUrl` and keeps
  the preset's System One URL, headers and credential reference

#### Scenario: The generated home binds the product embeddings profile

- **GIVEN** the generated home for an on arm over OpenRouter
- **WHEN** the product resolves `usages.embeddings` from that home
- **THEN** an `EmbeddingsBinding` names the embeddings profile, the OpenRouter provider and
  `openrouter/openai/text-embedding-3-small`, and no warning says the tool is not offered

#### Scenario: The optional model catalog reaches the container

- **GIVEN** a prepared home that includes `models.json`
- **WHEN** the adapter copies the home into an instance
- **THEN** the in-image home contains `settings.json`, `providers.json` and `models.json`, and no other
  file from the source directory is copied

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

The preflight sessions SHALL pass no tool-selection launch flag and no framing: the composed list they
inspect and the tool they may call SHALL be the prepared home's own composition, the same one the
sample session runs with. A `--extra-tools` launch flag replaces the home's `tools.extra` list, so a
probe that named the tool there would report it as offered even when the home does not enable it, and
a framing or a `--tools` list would measure a prompt and a tool set the home does not describe.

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
