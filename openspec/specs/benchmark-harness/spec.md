# benchmark-harness Specification

## Purpose

The reproducible SWE-bench adapter: run Lunate inside the official instance images, keep the patch and trajectory under known paths, forward credentials only by environment-variable name, and hand the predictions to the official evaluation without local scoring.

## Requirements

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

### Requirement: Official evaluation only

The adapter SHALL hand the patch to the official SWE-bench evaluation by writing a predictions JSONL line in the official schema and invoking `python -m swebench.harness.run_evaluation` with the dataset, split, run id, instance ids and predictions path. It SHALL NOT compute resolved counts, pass rates or any other score itself. The official report and summary SHALL be copied into the run directory when the evaluation produces them, and a missing official harness SHALL be reported with the installation command instead of approximated.

#### Scenario: The official harness receives the prediction

- **GIVEN** a completed instance with a non-empty patch and evaluation enabled
- **WHEN** the adapter evaluates
- **THEN** `predictions.jsonl` carries `instance_id`, `model_name_or_path` and `model_patch`, and the adapter invokes `python -m swebench.harness.run_evaluation` with `--dataset_name`, `--split`, `--run_id`, `--instance_ids` and `--predictions_path`

#### Scenario: The adapter reports only the official result

- **GIVEN** the official harness writes a report with a `resolved` verdict
- **WHEN** the adapter finishes
- **THEN** it copies the report and summary into the run directory and prints their verdict without recomputing a score

#### Scenario: A missing official harness is an honest failure

- **GIVEN** an environment where `swebench` cannot be imported
- **WHEN** evaluation is requested
- **THEN** the adapter exits nonzero with a message naming the official `swebench` package and the evaluation command, and does not substitute a local score

### Requirement: Environment-only credentials

The adapter SHALL accept provider credentials only through named environment variables and SHALL forward them to the container by name (`docker run -e NAME`), never by value on a command line. It SHALL write only variable names to `run.json` and logs. Before leaving an artifact on disk it SHALL scan the trajectory, logs, patch, predictions and report for every forwarded value and replace any occurrence with a redaction marker, recording that redaction happened.

#### Scenario: A forwarded key is not written by the adapter

- **GIVEN** `OPENROUTER_API_KEY` is set in the host environment
- **WHEN** the adapter starts a container
- **THEN** the Docker arguments contain `-e OPENROUTER_API_KEY` and not the key's value, and `run.json` lists only the variable name

#### Scenario: A leaked value is redacted before the run is left behind

- **GIVEN** a fake model stream that echoes the forwarded key into the trajectory
- **WHEN** the adapter finishes the instance
- **THEN** every copy of the value in the run directory is replaced with the redaction marker and `run.json` records that a redaction happened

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

### Requirement: ProgramBench boundary is explicit

The adapter SHALL document that ProgramBench is not covered and why: its inference images provide a compiled binary and documentation rather than a git `/testbed`, and its submission is a whole-codebase archive evaluated by `programbench eval`, so the SWE-bench patch handoff does not fit. The documentation SHALL name the separate ProgramBench entry point rather than imply the benchmark was forgotten.

#### Scenario: The docs name the boundary

- **GIVEN** the harness documentation
- **WHEN** a reader looks for ProgramBench coverage
- **THEN** the documentation says it is out of scope, gives the submission-shape reason and names `programbench eval` as the separate official entry point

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

### Requirement: One cost cap per run

A published run SHALL have exactly one cost cap in US dollars. The orchestrator SHALL pass the remaining budget to each Lunate invocation as `--max-cost` so a single instance cannot spend past the run's remaining budget, and SHALL pass the remaining budget to each mini-swe-agent invocation as its own cost limit. It SHALL stop starting new instances when the cap is reached. A cost limit stop SHALL be reported as a limit stop with the cap and the spend reached, not as an agent failure. The committed summary SHALL report the final spend for every arm and the total against the cap. When an instance's spend cannot be priced, in either arm, the run SHALL record that instance as unpriced, SHALL stop before starting another instance, and SHALL report the run total as unknown instead of adding a substitute amount. An unpriced instance SHALL NOT count toward cap exhaustion: `capReached` SHALL be true only when the run's priced spend actually reached the cap, never because a row could not be priced. A merge pass SHALL derive that flag from the priced spend its arm files carry rather than copy a stored one, so an arm file written when an unpriced row set the flag cannot report the cap reached. The committed summary SHALL report the priced spend beside the unknown total as `pricedSpendUsd`, the instances it could not price as `unpricedInstances`, and the basis of the cap comparison as `capBasis` — `priced rows only` when any row is unpriced, `all rows priced` otherwise — and the rendered report SHALL print those unpriced instances and that basis beside the cap line, so a run that stopped for an accounting reason cannot read as a run that spent its budget. An arm that runs more than one model SHALL price each instance from the per-record prices its own trajectory carries, and a role the definition prices with a `pricing` entry SHALL be charged at that rate from the record's own token lanes rather than at the price the product stamped, so the chat, decision and embeddings models are each charged at the rate the pre-flight resolved for them; a usage record no price covers SHALL make that instance unpriced. A missing or non-positive mini-swe-agent `instance_cost` SHALL be treated as unpriced, never as zero spend. A reported total SHALL never exceed the cap on paper. A run whose model has no known price SHALL NOT start with a cap unless the operator explicitly allows unpriced usage.

#### Scenario: The cap stops the run exactly at the limit

- **GIVEN** a run with a cost cap and a remaining budget smaller than the next instance could spend
- **WHEN** an invocation reaches the cap
- **THEN** the agent exits with the cost-limit code, the orchestrator records the spend and the limit stop, and it starts no further instance

#### Scenario: The final spend is reported

- **GIVEN** a completed run
- **WHEN** the orchestrator writes the summary
- **THEN** it sums the priced usage from each trajectory (or the limit event's spend) and reports the per-arm and total spend against the cap with invariant decimal formatting

#### Scenario: An unpriced instance does not inflate the total

- **GIVEN** a run where one instance's trajectory yields no price
- **WHEN** the orchestrator writes the summary
- **THEN** it marks that instance as unpriced, stops before starting another instance, reports the run total as unknown rather than as the cap or a value above it, and reports the cap basis as `priced rows only`

#### Scenario: An unpriced row is not cap exhaustion

- **GIVEN** a run with a `$7.50` cap, `$1.3356` of priced rows and one row whose spend could not be priced
- **WHEN** the orchestrator writes the summary
- **THEN** `capReached` is false, `pricedSpendUsd` is `1.3356`, `capBasis` is `priced rows only`, and `unpricedInstances` names that row

#### Scenario: A merge does not copy a stale cap flag

- **GIVEN** an arm file written before this change whose unknown total set `capReached: true`
- **WHEN** a `--arm merge` pass writes the merged summary
- **THEN** `capReached` is false because the priced spend did not reach the cap, and a merge over an arm file whose priced spend did reach the cap still reports it reached

#### Scenario: A multi-model arm prices every record

- **GIVEN** a decision arm whose trajectory carries a main-model usage record and a decision-model usage record, each with its own price
- **WHEN** the orchestrator writes the instance row
- **THEN** the spend is the sum of those two prices, and a record with no price makes the instance unpriced rather than pricing both records at the main model's rate

#### Scenario: A role the definition prices is charged at that rate

- **GIVEN** a decision arm whose decision model states a `pricing` entry and whose trajectory carries a decision-model record the product stamped no price on
- **WHEN** the orchestrator writes the instance row
- **THEN** the record is charged at the definition's rate from its token lanes, so the instance is priced where the catalog would have left it unpriced

#### Scenario: A baseline instance without a positive cost is unpriced

- **GIVEN** a mini-swe-agent baseline trajectory whose `instance_cost` is missing, zero or negative
- **WHEN** the baseline arm records the instance
- **THEN** the instance's spend is unknown, the arm stops before the next instance, `capReached` is false because no priced spend reached the cap, and the run total is reported as unknown rather than zero

### Requirement: mini-swe-agent baseline on the same subset

The published run SHALL run every arm whose tool is a baseline tool (`mini-swe-agent` or `freehand`) on the same pinned subset and the same model its Lunate counterpart runs, with its own cost limit, and SHALL submit its patches to the official SWE-bench evaluation. A baseline arm SHALL name a model id that a Lunate arm also runs, and the definition loader SHALL refuse a baseline arm whose model no Lunate arm runs. An arm named as a decision arm SHALL NOT be run as a baseline: neither mini-swe-agent nor FreeHand has a decision layer, so inventing one would compare two different things. The baseline's resolved counts, spend, steps and wall time SHALL be recorded in the same committed summary as the Lunate arms. The committed run definition SHALL name the mini-swe-agent version and any provider-specific routing alias that produced the baseline numbers the run is read against, even when the definition runs no baseline arm of its own. A run that names no baseline arm SHALL still load and run its Lunate arms.

#### Scenario: The baseline uses the same instances and models

- **GIVEN** the committed subset and arm list
- **WHEN** the baseline arm runs
- **THEN** it is invoked with the same instance ids and the model id a Lunate arm runs, and a
  provider-specific routing alias is recorded in the run definition

#### Scenario: A baseline with no Lunate counterpart is refused

- **GIVEN** a run definition whose baseline arm names a model no Lunate arm runs
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the baseline arm and the model, and starts no instance

#### Scenario: A FreeHand baseline runs on the same instances and models

- **GIVEN** a run definition whose `freehand` arm names the same model id a Lunate arm runs
- **WHEN** the baseline pass runs
- **THEN** FreeHand is invoked on the same instance ids and model, and its resolved count comes
  from the official evaluation report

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

### Requirement: Committed evidence and honest scope

The repository SHALL commit the run summary and a write-up at `docs/dev/eval/swebench-first-run.md` containing the resolved counts, the spend, the failure modes and an explicit statement of what the run does and does not show. The README's C# claim SHALL cite this write-up and the number it reports, or state no benchmark claim when the run does not support one. A workflow that would publish is not evidence: the summary SHALL come from a completed run whose artifacts are linked. For every instance and arm, the repository SHALL commit the prediction the official harness scored under `eval/swebench/runs/<run-id>/` and, when the instance submitted a non-empty patch, the official evaluation result the resolved count comes from; an instance with no patch has no official evaluation and SHALL commit its empty prediction, and its row SHALL record that it was unresolved. Every instance row of the committed summary SHALL record a repository-relative path to its committed evidence, so a reader of a clean checkout can follow the number to its official verdict without the run host. The orchestrator SHALL write its working tree to that tracked directory by default rather than to a git-ignored or machine-local path. Raw artifacts the run host did not retain SHALL be named as not retained in the run's evidence README and in the write-up; they SHALL NOT be reconstructed to look complete.

#### Scenario: The write-up states the scope

- **GIVEN** a completed run
- **WHEN** a reader opens the write-up
- **THEN** it names the subset size, the two models, the spend against the cap, every failed or unresolved instance, and the limits of a run at that size

#### Scenario: The README claim follows the evidence

- **GIVEN** the committed write-up
- **WHEN** a reader follows the README's C# benchmark sentence
- **THEN** the sentence names the measured result and links the write-up, and no claim precedes the evidence

#### Scenario: A committed summary links evidence a checkout can read

- **GIVEN** the committed run summary
- **WHEN** a reader opens the `workDir` of any instance row
- **THEN** the path is relative to the repository, resolves inside `eval/swebench/runs/<run-id>/`, holds the prediction whose patch presence the row reports, and — when the row reports a patch — holds the official result whose resolved verdict the row reports

#### Scenario: An instance without a patch declares itself

- **GIVEN** an instance whose agent produced no non-empty patch
- **WHEN** the repository commits that run's evidence
- **THEN** the committed directory holds the empty prediction and no official result, and the summary row records the instance as unpatched and unresolved

#### Scenario: A new run writes durable links

- **GIVEN** an otherwise unconfigured orchestrator invocation
- **WHEN** it records an instance row
- **THEN** the working tree it wrote to is the tracked `eval/swebench/runs/<run-id>/`, so the recorded path resolves in the checkout

#### Scenario: Missing raw artifacts are declared, not invented

- **GIVEN** a completed run whose host no longer holds the prediction patch text or the trajectories
- **WHEN** the repository commits that run's evidence
- **THEN** the run's evidence README and the write-up say which artifacts were not retained, and the committed directory contains no substitute produced for them

### Requirement: Adapter runs in an image without ICU

The adapter SHALL set `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1` in the instance container, because the official SWE-bench images do not ship libicu and a self-contained .NET binary otherwise terminates before its first event. Setting the invariant mode SHALL NOT change the adapter's credential handling or the product's culture-invariant output rules.

#### Scenario: A minimal image reaches the first event

- **GIVEN** an official instance image with no libicu
- **WHEN** the adapter starts Lunate in the container
- **THEN** the container environment carries `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1` and Lunate writes its first trajectory event instead of terminating with an ICU failure

### Requirement: Crash artifacts never become a patch

A crashed container leaves core dumps in `/testbed`. The patch collector SHALL exclude core dumps from the patch and the prediction, so a crash cannot look like a model edit. The adapter SHALL still record the crash exit code and keep the log and trajectory.

#### Scenario: A core dump is not a prediction

- **GIVEN** a container run that terminates with a crash and leaves `qemu_*.core` or `core.*` in the testbed
- **WHEN** the adapter collects the patch
- **THEN** the core dump is absent from `patch.diff` and from `predictions.jsonl`, and the instance is reported as failed with its exit code

### Requirement: Per-instance measurements and cost per resolved instance

The committed summary SHALL record, for every instance and every arm, the resolved verdict, the spend in US dollars, the step count, the wall time in seconds, the number of `semantic_search` calls the instance made, the framing it ran with and the tool selection it ran with — `none` for no framing and `all tools` for no tool selection, so an unrestricted arm reads as such rather than as an unrecorded one. It SHALL record for every arm its id, the sum of its instances' `semantic_search` calls, its framing and tool selection, and its `spendPerResolved` and `stepsPerResolved`. An agent step SHALL be a model call of the arm's chat model: a decision-model call SHALL be counted separately as a decision step and SHALL NOT inflate the step count the single-model arms report, so the arms compare like for like. A `semantic_search` call SHALL be a `tool_call_start` event of the trajectory that names the tool, so a tool call inside a step is measured without becoming a step, and an arm that never enables the tool records zero. The wall time SHALL come from the instance's own run record, not from the summary's total runtime.

`spendPerResolved` SHALL be the arm's spend divided by its resolved count, and `stepsPerResolved` SHALL be the arm's step count divided by that same resolved count. Both ratios SHALL be computed over the same instance set that produced the resolved count: a row classified as an infrastructure failure SHALL enter neither numerator nor denominator. Each ratio SHALL be reported as undefined when the arm resolved nothing, and `spendPerResolved` SHALL also be undefined when the arm's spend is unpriced. An undefined ratio SHALL be `null` in `summary.json` and rendered as `undefined` in `summary.md`, never as zero. A defined ratio SHALL be formatted with invariant decimal digits. The rendered summary SHALL show the arm id, the same four numbers per arm, the search call count, the framing, the tool selection, and both per-resolved ratios beside the arm's resolved count, spend and steps.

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

- **GIVEN** an arm with spend, steps and at least one resolved instance
- **WHEN** the summary is written
- **THEN** the arm reports its spend divided by its resolved count as `spendPerResolved` and its
  steps divided by its resolved count as `stepsPerResolved`, and the rendered summary shows both
  numbers beside the arm's resolved count, spend and steps

#### Scenario: An arm with no resolved instance has no cost per resolve

- **GIVEN** an arm that resolved no instance
- **WHEN** the summary is written
- **THEN** its `spendPerResolved` and `stepsPerResolved` are `null` in `summary.json` rather than
  its totals or zero, and its row in `summary.md` renders both as `undefined`

#### Scenario: Infrastructure-failure rows do not enter the per-resolve ratios

- **GIVEN** an arm whose rows include resolved and unresolved instances and a zero-step instance
  classified as an infrastructure failure
- **WHEN** the summary is written
- **THEN** both ratios are derived from the non-infrastructure-failure rows' spend and step totals
  divided by the resolved count, so the zero-step instance enters neither numerator nor denominator,
  and the incomplete set keeps the gate's named missing instances and suppressed delta

### Requirement: A short arm fails the run

The orchestrator SHALL count each arm's total from the instances the arm attempted — one row per
instance the arm ran — aggregated across every per-instance report and summary file that arm
produced, and SHALL NOT take an arm's total from a single per-instance official report whose
`dataset_instances` is one. It SHALL compare each arm's attempted count with the run's sample size,
which is the number of instances selected for that invocation, after any `--limit`. When any arm's
attempted count is below the sample size, the orchestrator SHALL exit nonzero, and `summary.json`
and `summary.md` SHALL record that arm as failed with its attempted and sample counts. A run whose
every arm attempted every selected instance SHALL exit 0 and record no failed arm. A summary SHALL
NOT present a short arm as a complete arm of the comparison.

#### Scenario: The baseline counts aggregate across per-instance reports

- **GIVEN** a baseline arm that ran three instances, each writing its own `*.<run-id>.json` with
  `dataset_instances: 1`
- **WHEN** the orchestrator reads that arm's official counts
- **THEN** the counts total three instances and carry every instance's resolved verdict, and no
  other arm's file is included

#### Scenario: An arm short of the sample fails the run

- **GIVEN** a three-instance sample and an arm that attempted one instance before it stopped
- **WHEN** the orchestrator finishes the run
- **THEN** it exits nonzero, and `summary.json` and `summary.md` record that arm as failed with
  its attempted and sample counts rather than as a complete arm of the comparison

#### Scenario: A complete run exits zero

- **GIVEN** a run where every arm attempted every selected instance
- **WHEN** the orchestrator finishes
- **THEN** it exits 0 and the summary records no failed arm

#### Scenario: A smoke run's sample is its selection

- **GIVEN** a run invoked with `--limit` that selects three instances
- **WHEN** every arm attempts all three
- **THEN** the run is complete and exits 0, because the sample is the selected subset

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

### Requirement: A collector failure is not an empty patch

When the patch collector exits nonzero, the adapter SHALL record that failure as itself: the
collector's exit code, a failure reason distinct from `empty patch`, and the collector's traceback on
the instance row. The container script SHALL write the collector's exit code and output beside the
patch instead of discarding them. The adapter SHALL NOT mark the instance completed, SHALL NOT submit
a partial or stale patch as a prediction, and SHALL keep the collector output and `patch.diff` as
evidence. The committed summary row SHALL carry the collector's failure reason and traceback, not
`empty patch`.

#### Scenario: A raising collector is recorded as a collector failure

- **GIVEN** a container run whose collector writes a traceback and exits 1
- **WHEN** the adapter finishes the instance
- **THEN** the instance row records the collector exit code, a collector failure reason and the
  traceback, the instance is not completed, and the failure is not `empty patch`

#### Scenario: A failed collector submits no patch

- **GIVEN** a container run whose collector exits nonzero after leaving a partial `patch.diff`
- **WHEN** the adapter writes the prediction
- **THEN** the prediction's `model_patch` is empty, no official evaluation is requested for that
  instance, and the partial diff and collector traceback remain on disk as evidence

#### Scenario: The committed summary names the harness failure

- **GIVEN** an instance whose `run.json` row carries a collector failure
- **WHEN** the orchestrator writes the committed summary row
- **THEN** the row's `failure` names the collector failure and carries its traceback, rather than
  reporting `empty patch`

#### Scenario: A successful collector still produces the patch

- **GIVEN** a container run whose collector exits 0 and writes a diff
- **WHEN** the adapter finishes the instance
- **THEN** `patch.diff` is the prediction's `model_patch`, the row is completed when Lunate exited 0,
  and no collector failure is recorded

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

### Requirement: The patch collector runs on the image's Python 3.6

The patch collector the adapter writes into an instance SHALL run on Python 3.6, the oldest interpreter
the official SWE-bench instance images ship. It SHALL NOT use `from __future__ import annotations`. Every
annotation it defines SHALL be a string or use only `typing` names, so Python 3.6 never evaluates a PEP
585 subscript or a PEP 604 union when a function is defined, and the collector SHALL NOT evaluate either
form at module level either. It SHALL NOT pass a `subprocess` keyword that Python 3.6 does not accept,
because such a call raises `TypeError` before the collector reads the testbed.

A test SHALL parse the collector as Python 3.6 syntax and SHALL enforce each of those forms, so a later
convenience import, annotation or `subprocess` keyword fails the test before a fifty-instance run. That
test needs no 3.6 interpreter, so it runs wherever the suite runs. A test SHALL also execute the
collector with the oldest interpreter the host offers over a repository holding an edit, a new file and
a crash dump, and the CI gate SHALL install a Python 3.8 -- the oldest interpreter a standalone build
exists for -- and run the check with it, so the collector is proven by execution rather than by its
source shape alone. A host that does have a Python 3.6 SHALL execute the collector there instead, and
SHALL fail rather than skip when the variable naming it holds another version.

#### Scenario: A 3.6 image defines the collector's functions

- **GIVEN** the collector source the adapter writes into an instance
- **WHEN** it is parsed as Python 3.6 syntax and its annotation and `subprocess` forms are checked
- **THEN** the source parses, every annotation is a string or a `typing` form, no PEP 585 or PEP 604
  expression is evaluated, and every `subprocess` keyword is one 3.6 accepts

#### Scenario: The 3.7 future import fails the check

- **GIVEN** a collector source that defers its annotations with `from __future__ import annotations`
- **WHEN** the collector's Python 3.6 check runs
- **THEN** the check fails, naming the future import, so the defect is caught before a run

#### Scenario: An evaluated PEP 585 subscript or PEP 604 union fails the check

- **GIVEN** a collector source that evaluates a PEP 585 subscript or a PEP 604 union, in an annotation
  or at module level
- **WHEN** the collector's Python 3.6 check runs
- **THEN** the check fails, naming the expression, so the defect is caught before a run

#### Scenario: A 3.7-only subprocess keyword fails the check

- **GIVEN** a collector source that calls `subprocess.run(capture_output=True)`
- **WHEN** the collector's Python 3.6 check runs
- **THEN** the check fails, naming the keyword, so a collector that would raise `TypeError` on 3.6 is
  caught before a run

#### Scenario: The oldest interpreter on the host collects a patch

- **GIVEN** the oldest Python interpreter the host offers and a repository with a tracked edit, an
  untracked new file and a crash core dump
- **WHEN** the collector source the adapter writes into an instance is executed with that interpreter
- **THEN** it exits 0 with no traceback and writes a patch holding the edit and the new file and nothing
  from the crash dump

#### Scenario: The executing check proves its interpreter is old

- **GIVEN** the collector's pre-#1091 form, whose `subprocess.CompletedProcess[bytes]` annotation is
  evaluated at definition time
- **WHEN** it is executed with the same interpreter
- **THEN** it exits nonzero with `TypeError: 'type' object is not subscriptable`, so a newer interpreter
  could not pass the check in its place

#### Scenario: A 3.6 interpreter rejects the pre-fix future import

- **GIVEN** a Python 3.6 interpreter and the collector's pre-#1105 form, which imports `annotations` from
  `__future__`
- **WHEN** it is executed with that interpreter
- **THEN** it exits nonzero with `SyntaxError: future feature annotations is not defined`, so the floor
  is proven by execution wherever a 3.6 interpreter exists

### Requirement: The run executes the collector in each Python version of the sample

Before the orchestrator starts the first sample instance of a run that has a Lunate arm, it SHALL have
the adapter preflight the patch collector. The preflight SHALL read the `python3` version of every
image in the sample, in that image's own container, and SHALL execute the patch collector once in a
container of each distinct `major.minor` version among them, against the image's `/testbed` with an
empty baseline, so the check exercises the interpreter that runs the collector rather than the
operator's. A patch-level difference does not change what the collector can import, and the record
SHALL keep the full version and the image it was read from. The preflight SHALL write, under the run
tree, a record naming each image and its version and each executed version's exit code and collector
log. The executed source SHALL be the collector the adapter writes into an instance; a clean testbed may
yield an empty diff, so the pass condition SHALL be the collector's exit 0. The preflight SHALL make no
model call and SHALL write no instance row, patch or prediction.

The orchestrator SHALL run the preflight before it starts any sample instance. When a version cannot
run the collector, or an image's `python3` version cannot be read, the run SHALL stop nonzero and SHALL
name the version or image, the instance it was read from, and the container's own output. A run with no
Lunate arm SHALL NOT preflight the collector, because neither the baseline arm nor a merge writes one. A
`--resume` pass SHALL skip the preflight only when the run tree already records a pass for the same
sample, so a resumed run does not probe the sample's images again for a check its first pass passed.

#### Scenario: Each distinct Python version executes the collector once

- **GIVEN** a sample whose images' `python3` reports Python 3.6 for some instances and 3.8 for others
- **WHEN** the adapter's collector preflight runs over that sample
- **THEN** the collector is executed once in a 3.6 image and once in a 3.8 image, the record names both
  versions with the images they were read from, and the repeated 3.6 image is probed but not executed

#### Scenario: A version that cannot run the collector stops the run before spend

- **GIVEN** a sample with a Python 3.6 image and a Python 3.8 image, where the collector exits nonzero
  on 3.8 with its own traceback
- **WHEN** the orchestrator preflights the collector before its first instance
- **THEN** the run exits nonzero without starting an instance, and the message names Python 3.8, the
  3.8 image, the instance it was read from and the collector's own output

#### Scenario: A passing preflight starts the sample

- **GIVEN** every distinct version in the sample runs the collector with exit 0
- **WHEN** the orchestrator preflights the collector
- **THEN** it writes the record under the run tree and then starts the sample's first instance, and the
  preflight adds no instance row, patch or prediction

#### Scenario: A run without a Lunate arm does not preflight the collector

- **GIVEN** a run whose selected arm is a baseline arm or a merge
- **WHEN** the orchestrator starts the run
- **THEN** it preflights no collector, because that arm writes none, and no image is probed

#### Scenario: A resumed pass reuses the recorded preflight

- **GIVEN** a run tree whose record names the sample and the versions that passed
- **WHEN** the orchestrator resumes that run over the same sample
- **THEN** it probes no image again and continues the sample from its recorded instances

### Requirement: Provider balance is checked before the sample spends

The orchestrator SHALL ask each provider its arms spend with for the provider's remaining
balance/quota before the first instance of the run and SHALL refuse to start when that remaining
amount is below the run's single cost cap. The run definition SHALL name the endpoints as data:
OpenRouter's `GET https://openrouter.ai/api/v1/credits` and opencode-go's
`GET https://opencode.ai/inference/go/v1/usage` (its rolling, weekly and monthly percent with
`resetsAt`). The refusal SHALL name the provider, the remaining amount and the cap — and the reset
time when the provider states one — and SHALL exit nonzero without starting an instance, writing an
instance row or writing a summary. A provider the definition names no endpoint for, or whose
credential variable is not in the environment, SHALL be recorded as unchecked with its reason
rather than assumed sufficient. An endpoint whose response cannot be read SHALL stop the run before
spend, naming the provider, the endpoint and the request's own error. A provider that states a
percentage quota instead of a balance SHALL be refused when no quota remains, and its record SHALL
state that the percentage cannot be compared with the dollar cap. The check SHALL write its record
under the run tree, SHALL perform its request before any instance starts, and SHALL be exercised
only through a local stub, never a live endpoint.

#### Scenario: A balance below the cap stops the run before any instance

- **GIVEN** a run with a `$3.00` cap whose provider states `$2.46` remaining
- **WHEN** the orchestrator checks the provider balance before its first instance
- **THEN** it exits nonzero, names the provider, `$2.46` and `$3.00`, and starts no instance and
  writes no instance row

#### Scenario: A balance at or above the cap starts the sample

- **GIVEN** a run with a `$3.00` cap whose provider states `$3.00` remaining
- **WHEN** the orchestrator checks the provider balance
- **THEN** it records the remaining amount against the cap and starts the sample's first instance

#### Scenario: The refusal names the reset time when the provider states one

- **GIVEN** a provider that states an exhausted quota with a `resetsAt` time
- **WHEN** the orchestrator refuses to start
- **THEN** the message carries the provider's reset time beside the remaining quota and the cap

#### Scenario: An unreadable balance stops the run before spend

- **GIVEN** a configured balance endpoint that answers with a transport error or a non-200 status
- **WHEN** the orchestrator checks the balance before its first instance
- **THEN** it exits nonzero, names the provider, the endpoint and the request's own error, and
  starts no instance

#### Scenario: A provider without a configured endpoint is recorded as unchecked

- **GIVEN** a run definition that names no balance endpoint for a provider
- **WHEN** the orchestrator prepares the run
- **THEN** it records the provider as unchecked with the reason, starts the sample, and the summary
  carries that record rather than a claim that the balance was verified

#### Scenario: An exhausted percentage quota stops the run

- **GIVEN** an opencode-go arm whose usage endpoint states no remaining rolling, weekly or monthly
  quota
- **WHEN** the orchestrator checks the balance
- **THEN** it refuses to start, naming the exhausted window, its reset time and the run's cap

### Requirement: A provider billing or auth wall stops the run

An instance whose own evidence — a `run_error` event in its trajectory or the run's
`lunate: Run failed:` stderr line — records an `HTTP 401`, an `HTTP 402` or the provider's own
quota message SHALL be recorded as an infrastructure failure: `billing` for 402 and quota messages,
`auth` for 401. An instance whose own evidence records a provider rejection of a model call for a
missing session header — an `HTTP 400` with the provider's `MissingSessionID` error or a missing
`x-opencode-session` message — SHALL be recorded as an infrastructure failure with kind `rejected`,
status 400 and a failure text naming the provider and its error, rather than an arm result. Its
row SHALL carry that failure instead of `exit 1` or `empty patch`, so it cannot read as an instance
that produced no patch. The orchestrator SHALL stop the arm after the instance in flight when a
billing or auth wall is hit: instances already running finish and are recorded and no further
instance starts, so the remaining instances leave no rows rather than 0-step rows. The arm SHALL be
marked failed with the infrastructure failure and, being short of the sample, SHALL still record
its attempted and sample counts, and the run SHALL exit nonzero. `summary.json` SHALL carry the
failure at the top level as `infraFailure` with `kind`, `status`, `message` and `remaining` — the
provider's remaining balance the pre-flight read, or null when none was read — and `summary.md`
SHALL print it, so the run cannot read as a model that resolved nothing. The adapter SHALL record
the same classification on the instance it ran and SHALL stop its own selection after one. A
failure that is not a provider billing or auth wall, a provider session-header rejection or a
no-session instance under "An instance with no session is an infrastructure failure" SHALL keep
its current classification.

#### Scenario: A stubbed 402 on the first instance stops the run

- **GIVEN** a three-instance sample whose first instance records `Run failed: HTTP 402` and a
  provider that states credits remaining
- **WHEN** the orchestrator runs the arm
- **THEN** it starts only that instance, exits nonzero, and records the arm as failed with the
  billing failure

#### Scenario: The remaining instances leave no rows

- **GIVEN** the same run after its first instance hit the 402
- **WHEN** the orchestrator finishes the arm
- **THEN** the second and third instances are not started and appear as no rows at all, not as
  0-step rows

#### Scenario: The summary and the report name the infrastructure failure

- **GIVEN** an arm stopped by the 402 and the balance the pre-flight read
- **WHEN** the summary is written
- **THEN** `summary.json` carries a top-level `infraFailure` with `kind: "billing"`, `status: 402`,
  the provider's message and `remaining`, and `summary.md` prints the same failure

#### Scenario: A 401 is recorded as authentication

- **GIVEN** an instance whose run error records `HTTP 401` for its provider credential
- **WHEN** the orchestrator records the instance
- **THEN** the failure's kind is `auth` and its status is 401, and the run stops as it does for a
  billing wall

#### Scenario: A limited or refused request is not a billing wall

- **GIVEN** an instance whose run error records a rate limit or a model error rather than a
  billing or auth wall
- **WHEN** the orchestrator records the instance
- **THEN** the failure keeps its existing classification and starts no infrastructure stop

#### Scenario: A provider rejection for a missing session header is infrastructure

- **GIVEN** an instance whose own evidence records the provider's HTTP 400 `MissingSessionID`
  rejection for a missing `x-opencode-session` header
- **WHEN** the orchestrator records the instance
- **THEN** the failure's kind is `rejected`, its status is 400, its text names the provider and its
  error, and it is not classified as an arm result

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

### Requirement: Per-phase report

The summary of a run SHALL report each arm's token lanes and split that arm's steps into the four
phases the `-p` overlay's workflow is measured on — `explore`, `edit`, `verify` and `after-fix` —
with each phase's step count and token lanes, and the four step counts SHALL add up to the arm's
step count. A step SHALL be one model call, and the phase split SHALL be read from the run's own
event stream rather than from a second model call or a live service: a step that issued `edit` or
`write` is `edit`, a step that ran a test command after the run's first edit is `verify`, the steps
before that first edit are `explore` — a test run there reproduces the issue rather than verifying
it — and the steps left after it are `after-fix`. An arm whose rows carry no such stream, or no
token lanes, SHALL report the phase split and the token lanes as unknown, never as zero.

A summary SHALL report the paired overlay gate when two of the run's arms share a model and a tier
and differ only in `printOverlay`: the on arm's and the off arm's resolved counts, the instances the
on arm resolved and the off arm did not (gains), the instances the off arm resolved and the on arm
did not (losses), and the pair's verdict against ADR-0048 decision 6 — at least three gains with no
more than one loss. Only the instances both arms ran SHALL be compared, and a pair with a short or
failed arm, or whose set holds an infrastructure failure, SHALL have no verdict rather than a
passing or a failing one; a set holding an infrastructure failure SHALL name its missing instances
instead of reporting a delta. When the definition names a `reference`, the summary SHALL print that
line's name and its resolved, attempt, step and per-phase step counts in the gate section beside
the arms, so the comparison is read against the reference line the card names rather than as if the
off arm were the base.

For each paired entry the summary SHALL also report the discordant counts (gained and lost over the
instances both arms ran) and a paired McNemar result over that same intersection. The result SHALL
be the two-sided exact binomial probability when the total discordant count is below 25, and the
continuity-corrected chi-square approximation with one degree of freedom when it is 25 or more; zero
discordant pairs SHALL give p = 1. When one arm ran fewer instances than the other, the statistic
SHALL use only the intersection and the report SHALL name the omitted instances. A pair refused
because its set holds an infrastructure failure SHALL report no McNemar result.

#### Scenario: The report splits each arm's steps and tokens by phase

- **GIVEN** a trajectory that reads, runs the failing test, edits and then verifies, and one that
  keeps reading after its edit
- **WHEN** the orchestrator summarizes the arm
- **THEN** each step lands in exactly one of `explore`, `edit`, `verify` and `after-fix`, the four
  step counts add up to the arm's `steps`, and the report prints the arm's token lanes and its
  per-phase steps and token lanes

#### Scenario: The gate counts gains and losses against the unframed arm

- **GIVEN** a run whose arms pair an overlay-on arm with the off arm of the same model and tier over
  the same instances
- **WHEN** the orchestrator renders the summary
- **THEN** the gate section names the model, both arms, their resolved counts, the instances gained
  and lost, and each pair's verdict, and the definition's `reference` line is printed beside them

#### Scenario: A short arm leaves the gate without a verdict

- **GIVEN** a paired on and off arm where one attempted fewer instances than the run's sample
- **WHEN** the orchestrator renders the summary
- **THEN** the pair's verdict is `incomplete` and the report says the gate has no verdict, never
  that it passed or failed

#### Scenario: The paired gate reports the discordant counts and McNemar result

- **GIVEN** a paired overlay-on and overlay-off arm with a small discordant table and another pair
  with a large discordant table over their shared instances
- **WHEN** the orchestrator computes the gate and renders the summary
- **THEN** each pair carries the gained and lost counts and its McNemar result — the exact binomial
  p-value for the small table and the chi-square p-value for the large one — in `summary.json` and
  beside the gate in `summary.md`

#### Scenario: A short arm's McNemar result uses only the intersection

- **GIVEN** a paired on and off arm where one ran fewer instances than the other
- **WHEN** the orchestrator computes and renders the gate
- **THEN** the discordant counts and McNemar result use only the instances both arms ran, and the
  report names the omitted instances

#### Scenario: An arm without a token or phase stream reports them as unknown

- **GIVEN** a mini-swe-agent arm whose rows carry no token lanes and no step stream
- **WHEN** the orchestrator summarizes the arm
- **THEN** its token lanes and its phase split are reported as unknown, not as zero

### Requirement: Failed-edit rate per arm

A summary SHALL report, per arm beside its step totals, the arm's failed-edit rate: the arm's failed
edit steps over its edit steps. An edit step SHALL be a step that issued an `edit` or `write` call, so
the count equals the arm's `edit` phase step count; a failed edit step SHALL be an edit step every
`edit`/`write` call of which returned an error, so a step that issued one failed and one successful
edit is an edit step but not a failed edit step. Both counts SHALL be read from the same run event
stream the phase split is read from — a `tool_call_result` whose error flag is set, matched to the
call its `tool_call_start` named — and the report SHALL print the failed and total edit steps with
their percentage to one decimal place. An arm whose rows carry no edit-step counts — a
mini-swe-agent arm, whose harness records no such stream — SHALL report the rate as unknown, never
as zero and never as a percentage.

#### Scenario: The report prints each Lunate arm's failed-edit rate

- **GIVEN** an arm whose trajectory holds four edit steps, one of which returned an error
- **WHEN** the orchestrator summarizes the arm
- **THEN** the summary records four edit steps and one failed edit step, and the report prints
  `1/4 (25.0%)` beside the arm's step totals

#### Scenario: A step with a failed and a successful edit is not a failed edit step

- **GIVEN** a step that issued two `edit` calls, one refused and one applied
- **WHEN** the trajectory's totals are read
- **THEN** the step counts as an edit step and not as a failed edit step

#### Scenario: An arm without a stream reports the rate as unknown

- **GIVEN** a mini-swe-agent arm whose rows carry no edit-step counts
- **WHEN** the orchestrator summarizes the arm
- **THEN** its failed-edit rate is reported as unknown, not as zero

### Requirement: The instance evidence records the tool's build

The adapter SHALL record the identity of the Lunate build each instance ran: the text that binary
prints for `--version`, which carries the commit it was published from, written into the instance's
artifact directory as `lunate-version.txt` and into that instance's entry in the run's `run.json` as
`lunateVersion`, so a run's numbers can be traced to the build that produced them. The version probe
SHALL run before the agent does and SHALL NOT abort the instance when it prints nothing: a binary that
yields no version leaves the record absent rather than failing a completed run. `--version` prints the
version before the home it resolved, so the record SHALL be that output's first line.

#### Scenario: An instance records the version of the binary it ran

- **GIVEN** a published `linux-x64` binary that prints `0.9.0+<commit>` for `--version`
- **WHEN** the adapter runs an instance with it
- **THEN** the instance's generated script writes that output to `lunate-version.txt`, and the run's
  instance entry records its first line as `lunateVersion`

#### Scenario: A binary without a version does not fail the instance

- **GIVEN** a binary whose `--version` prints nothing
- **WHEN** the adapter runs an instance with it
- **THEN** the instance completes and its `lunateVersion` record is absent

### Requirement: The report names the build each arm ran

A summary SHALL record the head the run expected — the checkout's `HEAD` when the run started, or the
commit the run's `--expect-head` named — as `expectedHead`, and every instance row's recorded build as
`lunateVersion`. The rendered summary SHALL print, for every arm, the build its rows recorded, and
SHALL flag an arm whose recorded build names another commit than the expected head. An arm whose rows
recorded no build SHALL be reported as absent, never as a match: an arm's build SHALL be reported as
the expected head only when every row recorded a build and every recorded build names that head. A
build that names no commit SHALL NOT be counted as a match. A build that does not match the expected
head SHALL be flagged in the report and SHALL NOT by itself fail the run.

#### Scenario: The report prints each arm's recorded build

- **GIVEN** a run whose expected head is `abc1234` and whose Lunate arm recorded `0.9.0+abc1234` on
  every instance
- **WHEN** the summary is rendered
- **THEN** the arm's row in the report shows `0.9.0+abc1234` as the build it ran and does not flag it

#### Scenario: A build from another commit is flagged

- **GIVEN** a run whose expected head is `abc1234` and whose arm recorded `0.9.0+def5678`
- **WHEN** the summary is rendered
- **THEN** the arm's build is flagged as not the expected head, and the run's exit code is unaffected

#### Scenario: An absent build is reported as absent

- **GIVEN** an arm whose rows recorded no build — a binary that printed no version, or an arm of a
  harness that records none
- **WHEN** the summary is rendered
- **THEN** its build reads as absent, never as the expected head

### Requirement: An instance with no session is an infrastructure failure

An instance that ends with no session — its run never started: no `run_started` event, no model
call and no terminal event recording a run error or limit — SHALL be classified as an
infrastructure failure with kind `no_session`, not as an arm result. One classification function
SHALL decide no-session for every path — the summary fallback, the run's row classifier and the
baseline arm — and no path SHALL keep its own rule. A recorded terminal event or a completed
baseline run SHALL never be classified as no-session. Its instance row SHALL carry that
`infraFailure`, its failure text SHALL name the missing session rather than `exit 1` or
`empty patch`, and the adapter's `run.json` SHALL record the same classification. A baseline
instance whose trajectory records zero model calls and no completed run SHALL be classified the
same way. An instance whose own stream records a terminal `run_error` or limit event SHALL keep
its existing classification, so a rate limit or budget stop is not read as a no-session host
failure.

The arm and run summaries SHALL count infrastructure failures apart from resolved and unresolved:
each arm SHALL carry `resolved`, `unresolved` and an `infrastructureFailureCount` plus the named
`infrastructureFailures` list, SHALL exclude every infrastructure-failure row from its resolved
count, and SHALL keep the instance in its attempted count because a row was written for it. The
merged `summary.json` SHALL carry the same named list and `complete: false` with `failed: true`
when any instance is an infrastructure failure; the rendered `summary.md` SHALL print the count
and names of the failed instances and state that the run is incomplete. A run holding an
infrastructure failure SHALL exit nonzero, so its host-side hold is not released as finished while
its set is incomplete.

The paired overlay gate SHALL refuse a set that holds an infrastructure failure: when either arm's
rows carry an infrastructure failure, the pair SHALL have verdict `incomplete`, `passed` SHALL be
null, its gained and lost lists SHALL be empty rather than reporting a delta, and the gate section
SHALL name the missing instances and the arm that held each.

#### Scenario: A no-session instance is counted apart and excluded from resolved

- **GIVEN** an arm whose rows include one resolved instance, one unresolved instance and one row
  read from an instance with no session and zero steps
- **WHEN** the orchestrator reads the row, summarizes the arm and renders the report
- **THEN** the row carries the `no_session` infrastructure failure, the arm reports one resolved,
  one unresolved and one infrastructure failure, its `infrastructureFailures` names the no-session
  instance, its resolved count excludes it, and `summary.md` names it

#### Scenario: A started session is not a no-session failure

- **GIVEN** an instance whose trajectory records `run_started` and no model call or terminal event
- **WHEN** the orchestrator records and summarizes the instance
- **THEN** it is not classified as `no_session` and remains an unresolved arm result

#### Scenario: A completed baseline run is not a no-session failure

- **GIVEN** a baseline instance whose run completed with zero model calls and an empty patch
- **WHEN** the baseline arm records and summarizes the instance
- **THEN** it is not classified as `no_session` and remains an arm result

#### Scenario: A recorded race limit is not a no-session failure

- **GIVEN** an instance whose trajectory records `run_started` and a terminal `run_error` carrying
  `HTTP 429` with no usage record
- **WHEN** the orchestrator records the instance
- **THEN** it is not classified as `no_session` and keeps its existing failure classification

#### Scenario: A run holding an infrastructure failure reports incomplete

- **GIVEN** a run whose arm set holds a no-session infrastructure failure
- **WHEN** the orchestrator finishes and writes the summary
- **THEN** the arm file and merged `summary.json` carry `failed: true` and `complete: false`, the
  run exits nonzero, and `summary.md` says the run is incomplete and names the instance

#### Scenario: The gate refuses a set holding an infrastructure failure

- **GIVEN** a paired overlay-on and overlay-off arm where an instance in the set ended with no
  session
- **WHEN** the orchestrator computes and renders the gate
- **THEN** the pair's verdict is `incomplete`, `passed` is null, no gain or loss is reported, and
  the gate section names the missing instance and the arm that held it

### Requirement: A stale container name stops the run before it starts

Before the first sample instance of a run with a Lunate arm starts, the orchestrator SHALL check
the container name each arm and instance the harness names will use against the container engine,
including the semantic-search pre-flight names of every semantic-search-on arm. A container that
already exists under that name SHALL be reported as a stale container naming the container name,
its container id, the arm and the instance, and SHALL stop the run nonzero before any sample
instance starts or any image is pulled for an instance. A missing container SHALL pass the check.
The check SHALL write its record under `preflight/containers/` in the run tree, naming each checked
instance, its container name, whether it is a run or pre-flight name, and the stale container id
when found. A container engine error that does not say the named container is absent SHALL stop
the run with the engine's own output rather than letting the sample fail instance by instance.

Container names SHALL be compared after the truncation the engine applies, not before. A
pre-flight container name SHALL be provably distinct from every sample container name the run
itself will use after truncation, and any pre-flight name that would collide with a run name SHALL
be refused before the sample starts with both names in the message. The container-name check SHALL
remain report-only: it SHALL NOT remove, stop or kill any container.

#### Scenario: A stale container name is reported with its id before the run starts

- **GIVEN** an engine holding a container named for an arm and an instance under the name the run
  will use, with a known container id
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** it exits nonzero without starting an instance, and its output names the stale container
  name, the container id, the arm and the instance

#### Scenario: A clean host passes the container pre-flight

- **GIVEN** an engine where every computed container name is absent
- **WHEN** the orchestrator runs the container pre-flight
- **THEN** it records every checked instance as clear and starts the sample's first instance

#### Scenario: A pre-flight name is distinct from every run name after truncation

- **GIVEN** a run definition with Lunate and baseline arms and an instance id long enough for the
  container name to be truncated
- **WHEN** the harness builds the pre-flight name and every arm and instance run container name for
  that definition
- **THEN** no two names are equal after the truncation the engine applies

#### Scenario: A collision between a pre-flight name and a run name is refused

- **GIVEN** a definition whose computed pre-flight container name equals a computed run container
  name after truncation
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** it exits nonzero naming both the pre-flight name and the run name, and no sample
  instance starts

#### Scenario: A stale container under a pre-flight name is reported and left untouched

- **GIVEN** an engine holding a container owned by another live run under a computed pre-flight
  name, with a known container id
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** the container is not removed, stopped or killed, the pre-flight exits nonzero, and the
  record under `preflight/containers/` names that container name and its container id

### Requirement: FreeHand is a second baseline arm

The SWE-bench harness SHALL run Microsoft FreeHand as a second external baseline tool beside
`mini-swe-agent`, on the same instances and models, through the opencode-go provider's
OpenAI-compatible surface, and only inside the eval container. The arm's committed config at
`eval/swebench/freehand.json` SHALL parse, pin FreeHand commit
`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), name `provider: "openai-chat"` and use the
same `api_base` mechanism the opencode-go provider uses. The harness SHALL stage FreeHand's
session-dir shape into the task container from that pinned commit and run it through the
container's launcher, never on the host. The staged runtime SHALL send the `x-opencode-session`
header the opencode-go endpoint requires on every model request, with a value derived from the
run's own identity rather than a hard-coded constant, configured without a manual step on the run
host and without modifying the cached pinned source. The patch SHALL be collected externally as a
`git diff` of the workdir, because FreeHand reports no patch of its own, and the per-instance result
SHALL be read from `.state/meta.json`. The harness SHALL read FreeHand's own session meta and
`log/stderr.log` into the instance row it keeps for every arm: FreeHand turns become `steps`,
FreeHand's cumulative input and output token totals become `inputTokens` and `outputTokens`, and
the arm's positive `cost_usd` becomes `spendUsd` with the log's reported cost as fallback. A field
the arm's session cannot report SHALL stay null rather than become zero, and fields FreeHand does
not have SHALL stay their existing null or zero values. A resolved FreeHand row carrying its own
turns and tokens SHALL NOT be classified as `no_session` and SHALL contribute its steps to the
arm's steps-per-resolved figure. A run whose `meta.json` is missing and a session whose own
evidence reports zero turns SHALL be classified as an infrastructure failure (`no_session`) rather
than a failed instance through the shared no-session classifier, so the zero-step rule is not
weakened; a FreeHand row killed by a signal with no `exit-code` file and no patch SHALL remain a
`killed` infrastructure failure even when its session carries partial statistics. The arm's stop
reasons SHALL map onto harness statuses: a reply without a tool call (`done`) is a completed run,
while `max_turns`, `max_cost_usd`, `context_full` and `error` are failures with their reason
preserved. A FreeHand model call the provider rejects for a missing session header — carrying the
provider's HTTP 400 `MissingSessionID` error in the arm's own meta or stderr evidence — SHALL be
classified as an infrastructure failure with kind `rejected`, naming the provider and its error,
not as an arm result. The arm SHALL price from `meta.json`'s `cost_usd` field, so no API-price
table entry is required for it.

#### Scenario: The FreeHand config pins the commit and endpoint

- **GIVEN** the committed `eval/swebench/freehand.json`
- **WHEN** the harness parses it
- **THEN** it pins commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, names
  `provider: "openai-chat"`, and its `api_base` is the opencode-go OpenAI-compatible endpoint the
  run definition uses

#### Scenario: The FreeHand request carries the run's session header

- **GIVEN** a FreeHand arm staging a session for a run
- **WHEN** its staged runtime sends a model request to the OpenAI-compatible endpoint
- **THEN** the request carries an `x-opencode-session` header whose value is derived from the run
  id, arm and instance, differs across runs and instances, and is not a hard-coded constant

#### Scenario: The patch is a git diff of the workdir

- **GIVEN** a FreeHand instance whose `meta.json` carries no patch and whose workdir has a
  tracked edit
- **WHEN** the harness collects the instance's patch
- **THEN** the patch is the `git diff` of the workdir, the prediction carries that diff, and the
  arm does not rely on a patch reported by FreeHand

#### Scenario: Recorded FreeHand rows carry their own turns, tokens and spend

- **GIVEN** two resolved FreeHand sessions with `meta.json` and `log/stderr.log` recording 9 and
  16 turns, their cumulative input and output tokens, and costs of `$0.0032` and `$0.0102`
- **WHEN** the harness records and summarizes the rows
- **THEN** each row carries `steps` 9 or 16, non-null `inputTokens` and `outputTokens` matching the
  arm's log, and its spend; neither row is a `no_session` or any other infrastructure failure, and
  each row's steps reach the arm's steps-per-resolved figure

#### Scenario: A genuinely empty FreeHand session is still no_session

- **GIVEN** a FreeHand session whose own meta and log report zero turns and no model session
- **WHEN** the harness records and summarizes the row
- **THEN** the row carries a `no_session` infrastructure failure and is not counted as a resolved
  or unresolved arm result

#### Scenario: A missing meta.json is an infrastructure failure

- **GIVEN** a FreeHand run whose `.state/meta.json` is missing
- **WHEN** the harness records and summarizes the instance
- **THEN** the row carries a `no_session` infrastructure failure, the arm counts it apart from
  resolved and unresolved, and it is not reported as an ordinary failed instance

#### Scenario: A provider rejection for a missing session is an infrastructure failure

- **GIVEN** FreeHand evidence replaying the provider's HTTP 400 `MissingSessionID` rejection for a
  missing `x-opencode-session` header
- **WHEN** the harness records and summarizes the instance
- **THEN** the row carries a `rejected` infrastructure failure with status 400 naming the provider
  and its error, the arm counts it apart from resolved and unresolved, and it is not an arm result

#### Scenario: A signal-killed FreeHand row stays infrastructure

- **GIVEN** a FreeHand row with a signal exit code, no `exit-code` file, no patch and session
  statistics from a partial run
- **WHEN** the harness records and summarizes the row
- **THEN** the row carries a `killed` infrastructure failure naming the signal, not a `no_session`
  or arm result, and the arm counts it apart from resolved and unresolved

#### Scenario: Stop reasons map onto harness statuses

- **GIVEN** FreeHand `meta.json` results with status `done`, `max_turns`, `max_cost_usd`,
  `context_full` and `error`
- **WHEN** the harness maps each result onto its row status
- **THEN** `done` is a completed run and each other status is a failure whose reason preserves
  that status

#### Scenario: FreeHand runs only inside the eval container

- **GIVEN** a FreeHand arm starting an instance
- **WHEN** the harness launches it
- **THEN** the launcher is the container engine's `run` command with the session dir mounted into
  the task image, and FreeHand is never executed on the host

#### Scenario: The arm prices from meta.json cost_usd

- **GIVEN** a FreeHand `meta.json` carrying a positive `cost_usd`
- **WHEN** the harness records the instance's spend and runs the price pre-flight
- **THEN** the row's spend is that `cost_usd`, or the arm log's cost when meta carries none, and the
  pre-flight accepts the arm without an API-price table entry for it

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

### Requirement: The M1 run definition declares all eight arms

The repository SHALL commit `eval/swebench/m1.json` as the M1 run definition over the fixed
100-instance sample in `eval/swebench/instances.txt`. It SHALL declare exactly eight arms: Lunate
base on `opencode-go/gpt-6-luna` and on the budget model `opencode-go/deepseek-v4.1-flash`, Lunate
with the `small`-class overlay on both models, `mini-swe-agent` on both models, and `freehand` on
both models. The two `small`-class arms SHALL select the overlay through `promptClass: "small"`;
the base Lunate arms SHALL NOT name a class. Both FreeHand arms SHALL name `tool: "freehand"` and
SHALL NOT repeat the FreeHand commit or version: the harness SHALL read them from the single pin
in `eval/swebench/freehand.json` (`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, v0.1.6). Every arm
SHALL read `instances.txt`, so the eight arms differ in configuration, never in sample.

#### Scenario: The definition declares exactly the eight arm and model pairs

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** the orchestrator loads the definition
- **THEN** it names exactly the eight `(arm, model)` pairs across
  `opencode-go/gpt-6-luna` and `opencode-go/deepseek-v4.1-flash`, with Lunate base, Lunate
  `small`-class, `mini-swe-agent` and `freehand` on each model

#### Scenario: Every arm reads the committed instance list

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** the orchestrator loads its subset
- **THEN** every arm runs the 100 unique ids in `eval/swebench/instances.txt`

#### Scenario: The small-class arms name the class and the base arms do not

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** the orchestrator inspects its Lunate arms
- **THEN** both `small`-class arms carry `promptClass: "small"`, both base arms carry none, and the
  pairs differ only in their class field and arm identity

#### Scenario: FreeHand keeps its version single-sourced from the pin

- **GIVEN** the committed `eval/swebench/m1.json` and `eval/swebench/freehand.json`
- **WHEN** the harness runs a FreeHand arm
- **THEN** the committed pin supplies commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` and version
  `v0.1.6`, and the M1 definition carries no duplicate commit or version

### Requirement: All arms of a definition resolve one shared limit set

A run definition's `limits` SHALL state the step ceiling (`maxSteps`), the per-instance cost cap
(`maxCostUsd`), the per-run wall limit (`maxTimeSeconds`) and the instance timeout
(`instanceTimeoutSeconds`), and the loader SHALL resolve those values for every arm of the
definition. Every arm SHALL resolve identical effective limits: the same step ceiling, the same
per-instance cost cap and the same instance timeout. The step ceiling SHALL reach each runner:
Lunate receives it as `--max-steps`, `mini-swe-agent` as its `agent.step_limit`, and FreeHand as
its effective `max_turns`. A FreeHand arm's effective `max_turns` SHALL equal the shared ceiling
whatever value the committed pin or upstream default carries, so a pin value such as 1000 cannot
leak into the comparison. The shared cost cap and timeout SHALL reach Lunate, `mini-swe-agent`
and FreeHand alike. Older definitions that keep the instance timeout at the top level or keep the
baseline `stepLimit`/`costLimitUsd` SHALL continue to load and resolve their existing limits.

#### Scenario: All eight arms resolve identical limits

- **GIVEN** the committed `eval/swebench/m1.json`
- **WHEN** each of its eight arms is resolved to effective limits
- **THEN** every arm has the same 50-step ceiling, the same per-instance cost cap and the same
  instance timeout

#### Scenario: FreeHand's effective max_turns is the shared ceiling

- **GIVEN** a FreeHand arm read through its committed pin, whose own `max_turns` is 1000
- **WHEN** the harness builds the arm's runtime config
- **THEN** its effective `max_turns` is the definition's 50-step ceiling, not 1000

#### Scenario: The shared step ceiling reaches every arm tool

- **GIVEN** a definition with a shared step ceiling
- **WHEN** each arm tool is invoked
- **THEN** the Lunate adapter command carries `--max-steps` with that ceiling, the mini-swe-agent
  command sets `agent.step_limit` to it, and the FreeHand runtime config sets `max_turns` to it

#### Scenario: An older definition keeps its recorded limits

- **GIVEN** an existing definition whose instance timeout is top level and whose baseline step and
  cost limits sit under `baseline`
- **WHEN** the definition loads and its arms resolve
- **THEN** its recorded timeout, step ceiling and cost cap are unchanged

### Requirement: A prompt class selects the small overlay in the prepared home

A Lunate arm MAY name `promptClass` as `frontier`, `standard` or `small`. The orchestrator SHALL
reject an unknown or non-string class and a class on a non-Lunate arm. For a Lunate arm naming a
class, the orchestrator SHALL prepare a home whose `settings.json` sets
`profiles.<id>.promptClass` to that class and binds `usages.chat` to that profile, with the arm's
model and provider entry, so the product composes its own class overlay rather than a harness
flag or framing. The arm SHALL keep the product's tool set and pass no framing or hint. The row
and arm summary SHALL record the class beside the arm's numbers.

#### Scenario: The overlay arm's prepared home sets profiles.<id>.promptClass

- **GIVEN** a Lunate arm naming `promptClass: "small"`
- **WHEN** the orchestrator prepares its home
- **THEN** the home's `settings.json` carries a profile with `promptClass: "small"` and
  `usages.chat` bound to that profile, and the profile names the arm's model

#### Scenario: The base arm runs with no class home

- **GIVEN** a Lunate arm with no `promptClass`
- **WHEN** the orchestrator prepares its home
- **THEN** it prepares no class home and the arm runs with no prepared home

#### Scenario: An unknown class or a class on a baseline arm is refused

- **GIVEN** a run definition whose arm names `promptClass: "tiny"`, or a non-Lunate arm names a
  class
- **WHEN** the orchestrator loads the definition
- **THEN** it refuses with an error naming the arm and the accepted classes, and starts no instance

#### Scenario: The overlay arm measures the product setting, not a harness flag

- **GIVEN** a Lunate `small`-class arm
- **WHEN** the orchestrator builds its adapter command
- **THEN** it passes no framing and no harness prompt hint, and the class reaches the product only
  through the prepared home

#### Scenario: The summary records the class an arm ran with

- **GIVEN** a run whose Lunate arms are base and `small`-class arms
- **WHEN** the orchestrator writes the arm summary and instance row
- **THEN** each names the `promptClass` it ran with, `null` for the base arm and `"small"` for the
  class arm

### Requirement: The semantic-search pre-flight removes only containers it created

The semantic-search pre-flight SHALL NOT remove, stop or kill a container by name before probing.
It SHALL inspect its own distinct pre-flight name before starting a container; when a container
already holds that name, the pre-flight SHALL leave it untouched, name the container and its
container id in its report, and fail before starting another container. When the pre-flight starts
its own container, it SHALL record the container id from its own creation and SHALL clear that
container only by that id, never by name, when a probe times out.

#### Scenario: A container owned by another live run is left untouched and named

- **GIVEN** an engine holding a container with a known id under the pre-flight's computed name
- **WHEN** the semantic-search pre-flight runs for that instance
- **THEN** it issues no remove, stop or kill for that container, fails naming the container name
  and its container id, and the container remains in the engine

#### Scenario: A timed-out pre-flight kills only its own container id

- **GIVEN** a semantic-search pre-flight that created a container with a recorded container id and
  then exceeded its wall-clock timeout
- **WHEN** the pre-flight cleans up the timed-out container
- **THEN** the kill addresses that recorded container id, not the container name, and no other
  container is removed, stopped or killed

### Requirement: An arm killed mid-run by a signal is an infrastructure failure

An instance whose run exited by signal — an exit code of `128 + signal`, such as 137 for SIGKILL or
143 for SIGTERM — with no `exit-code` file and no patch SHALL be classified as an infrastructure
failure with kind `killed`, not as an unresolved arm result. Its `infraFailure` SHALL name the
signal both by its number and its conventional name (`SIGKILL` for 9, `SIGTERM` for 15, and so
on), and its failure text SHALL name the signal rather than leaving a bare exit code. One
classification function SHALL decide the signal-kill rule for every path — the adapter's instance
record, the orchestrator's row reader, the summary fallback, the baseline arm and the FreeHand
arm — and the adapter's `run.json` SHALL record the same classification and whether the
`exit-code` file was present.

An instance that wrote an `exit-code` file SHALL NOT be classified as signal-killed, even when the
file records a failing code or the process returned a signal-shaped code: the arm answered. An
instance that produced a patch SHALL NOT be classified as signal-killed. A provider billing or
auth wall, a provider rejection, a recorded terminal event and a started session SHALL keep their
existing classification. #1205's zero-step rule SHALL continue to hold alongside this one: a
zero-step instance that never started a session, with no signal exit, remains a `no_session`
infrastructure failure rather than an unresolved arm result.

The arm and run summaries SHALL count a signal-killed row apart from resolved and unresolved,
SHALL exclude it from the arm's resolved count and per-resolve ratios, and SHALL name it and its
signal in `infrastructureFailures` and `summary.md`. The merged `summary.json` SHALL carry
`failed: true` and `complete: false` and a run holding a signal-killed instance SHALL exit
nonzero. The paired print-overlay gate SHALL refuse a set that holds a signal-killed instance:
the pair's verdict SHALL be `incomplete`, `passed` SHALL be null, its gained and lost lists SHALL
be empty, and the gate section SHALL name the missing instance and the arm that held it rather
than reporting a delta.

#### Scenario: A signal-killed arm is counted apart from unresolved

- **GIVEN** an arm whose rows include one resolved instance, one unresolved instance and one
  instance whose run exited 137 with no `exit-code` file and no patch — the recorded shape of the
  `framed-minimal` and `off-fresh` smoke arms
- **WHEN** the orchestrator reads the row, summarizes the arm and renders the report
- **THEN** the row carries an infrastructure failure of kind `killed` naming `SIGKILL`, the arm
  reports one resolved, one unresolved and one infrastructure failure, its
  `infrastructureFailures` names the instance and signal, and its resolved count excludes it

#### Scenario: An arm that wrote an exit-code file answered

- **GIVEN** an instance whose run exited with a failing code and wrote an `exit-code` file, with
  no patch
- **WHEN** the adapter records and the orchestrator classifies the instance
- **THEN** it is not classified as signal-killed and remains an ordinary arm failure rather than
  an infrastructure failure

#### Scenario: A signal exit with a patch is not signal-killed

- **GIVEN** an instance whose run exited by signal but produced a patch
- **WHEN** the orchestrator classifies the instance
- **THEN** it is not classified as signal-killed

#### Scenario: The gate refuses a set holding a signal-killed arm

- **GIVEN** a paired overlay-on and overlay-off arm where one instance in the set was killed by a
  signal mid-run
- **WHEN** the orchestrator computes and renders the gate
- **THEN** the pair's verdict is `incomplete`, `passed` is null, no gain or loss is reported, and
  the gate section names the missing instance and the arm that held it

#### Scenario: The zero-step no-session rule still holds beside the signal rule

- **GIVEN** an arm with a zero-step instance that never started a session and exited without a
  signal, beside an instance killed by a signal mid-run
- **WHEN** the orchestrator summarizes the arm
- **THEN** the zero-step instance is classified as `no_session` and the killed instance as
  `killed`, both are counted apart from resolved and unresolved, and neither is an ordinary arm
  result

### Requirement: Container names stay unique across arms after truncation

The SWE-bench harness SHALL derive every sample and semantic-search pre-flight container name from
a readable head of the instance id plus a fixed-width, collision-resistant hash component that
the 63-character engine limit cannot truncate. The hash SHALL cover the arm and model identity
and the full instance id, so two arms or two instances cannot compute the same name even when the
readable head is shortened to fit. The readable instance head SHALL stay at the start of the name
for recognition in `podman ps`. The computed name SHALL be stable for the same (instance, arm,
model), so the report-only stale-container pre-flight still attributes a stale container to the
run that made it.

#### Scenario: The committed sample and every M1 arm compute unique names within the limit

- **GIVEN** the 100 instances in `eval/swebench/instances.txt` and all eight arms in
  `eval/swebench/m1.json`
- **WHEN** the harness computes the run container name for every instance and arm
- **THEN** no two computed names are equal and none exceeds 63 characters

#### Scenario: The recorded long-instance pair no longer collides

- **GIVEN** instance `matplotlib__matplotlib-20488` with arms
  `lunate-small-class-gpt-6-luna` and `freehand-gpt-6-luna`
- **WHEN** the harness computes each arm's container name
- **THEN** the two names are distinct

#### Scenario: A name is stable for the same instance, arm and model

- **GIVEN** an instance id, arm id and model id
- **WHEN** the harness computes the container name more than once
- **THEN** every computation yields the same name
