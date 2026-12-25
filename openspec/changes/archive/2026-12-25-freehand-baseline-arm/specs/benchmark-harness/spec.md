## ADDED Requirements

### Requirement: FreeHand is a second baseline arm

The SWE-bench harness SHALL run Microsoft FreeHand as a second external baseline tool beside
`mini-swe-agent`, on the same instances and models, through the opencode-go provider's
OpenAI-compatible surface, and only inside the eval container. The arm's committed config at
`eval/swebench/freehand.json` SHALL parse, pin FreeHand commit
`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), name `provider: "openai-chat"` and use the
same `api_base` mechanism the opencode-go provider uses. The harness SHALL stage FreeHand's
session-dir shape into the task container from that pinned commit and run it through the
container's launcher, never on the host. The patch SHALL be collected externally as a `git diff`
of the workdir, because FreeHand reports no patch of its own, and the per-instance result SHALL be
read from `.state/meta.json`. A run whose `meta.json` is missing SHALL be classified as an
infrastructure failure (`no_session`) rather than a failed instance. The arm's stop reasons SHALL
map onto harness statuses: a reply without a tool call (`done`) is a completed run, while
`max_turns`, `max_cost_usd`, `context_full` and `error` are failures with their reason preserved.
The arm SHALL price from `meta.json`'s `cost_usd` field, so no API-price table entry is required
for it.

#### Scenario: The FreeHand config pins the commit and endpoint

- **GIVEN** the committed `eval/swebench/freehand.json`
- **WHEN** the harness parses it
- **THEN** it pins commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, names
  `provider: "openai-chat"`, and its `api_base` is the opencode-go OpenAI-compatible endpoint the
  run definition uses

#### Scenario: The patch is a git diff of the workdir

- **GIVEN** a FreeHand instance whose `meta.json` carries no patch and whose workdir has a
  tracked edit
- **WHEN** the harness collects the instance's patch
- **THEN** the patch is the `git diff` of the workdir, the prediction carries that diff, and the
  arm does not rely on a patch reported by FreeHand

#### Scenario: A missing meta.json is an infrastructure failure

- **GIVEN** a FreeHand run whose `.state/meta.json` is missing
- **WHEN** the harness records and summarizes the instance
- **THEN** the row carries a `no_session` infrastructure failure, the arm counts it apart from
  resolved and unresolved, and it is not reported as an ordinary failed instance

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
- **THEN** the row's spend is that `cost_usd` and the pre-flight accepts the arm without an
  API-price table entry for it

## MODIFIED Requirements

### Requirement: Published run definition

The repository SHALL record the published benchmark run as data, not as prose: a pinned subset of SWE-bench Verified instance ids in `eval/swebench/instances.txt`, the selection rule that produced it, and an arm list in `eval/swebench/run.json` whose every entry names the tool that runs the arm (`lunate`, `mini-swe-agent` or `freehand`), the arm's tier, its exact model id and its credential environment variable. Arm names SHALL be unique. A Lunate arm SHALL name `semanticSearch` as `on` or `off`; an `on` arm SHALL name the embeddings model and the credential variable its prepared home binds to `usages.embeddings`, and an `off` arm SHALL NOT name one. A Lunate arm MAY instead be a decision arm, named by its `main` model, its `decision` model, its `decisionLayer` value and a note, and each of those models SHALL name its credential variable. A Lunate arm MAY name a `framing`: a path, relative to the definition, to a committed prompt template whose text wraps the problem statement. A Lunate arm MAY name `tools`: the exact list of tool names to pass to the product's own `--tools` selection, which SHALL be non-empty and SHALL name each tool once. A Lunate arm MAY name `printOverlay`: a boolean that writes the product's `printOverlay` settings row into the arm's prepared home, `true` enabling the `-p` mode overlay and `false` or an absent field running without it; a `printOverlay` arm SHALL run as the only configuration of its home when the arm also names a semantic-search or decision home, the row SHALL join that home's settings. A baseline arm (`mini-swe-agent` or `freehand`) SHALL NOT name a framing, a tool selection or `printOverlay`, because those are Lunate's launch prompt, Lunate's flag and Lunate's settings row. A run definition MAY name a `reference`: the line the run's comparison is read against, carrying its name and the resolved count, attempt count, step count and per-phase step counts that line published. The run definition SHALL record the dataset name and split, the per-instance timeout and the single cost cap for the run. The pinned definition SHALL name exactly three arms — the Lunate budget arm `framed` (the committed framing file, all tools), the Lunate budget arm `framed-minimal` (the same framing file, tools limited to `read`, `write`, `edit` and `bash`) and the Lunate budget arm `off-fresh` (no framing, no tool selection: the off arm's configuration, unchanged) — and its subset SHALL be the 100 unique instances at indices 0, 5, 10, …, 495 of the lexicographic order of the 500-instance Verified test split — containing every id of the previous 50-instance sample at indices 0, 10, …, 490 and every id of the 27 instances the #1154 runs compared — with the selection rule recorded beside the ids. Every arm SHALL run every instance of the pinned subset, so the arms differ in their configuration, never in their sample. Re-running the recorded commands with the recorded dataset SHALL select exactly the recorded instances and arms, and the summary of a run SHALL report each of that run's arms, with the framing, tool selection and `printOverlay` state beside its numbers.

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
