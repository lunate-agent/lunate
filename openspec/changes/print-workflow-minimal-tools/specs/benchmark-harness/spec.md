## MODIFIED Requirements

### Requirement: Published run definition

The repository SHALL record the published benchmark run as data, not as prose: a pinned subset of SWE-bench Verified instance ids in `eval/swebench/instances.txt`, the selection rule that produced it, and an arm list in `eval/swebench/run.json` whose every entry names the tool that runs the arm (`lunate` or `mini-swe-agent`), the arm's tier, its exact model id and its credential environment variable. Arm names SHALL be unique. A Lunate arm SHALL name `semanticSearch` as `on` or `off`; an `on` arm SHALL name the embeddings model and the credential variable its prepared home binds to `usages.embeddings`, and an `off` arm SHALL NOT name one. A Lunate arm MAY instead be a decision arm, named by its `main` model, its `decision` model, its `decisionLayer` value and a note, and each of those models SHALL name its credential variable. A Lunate arm MAY name a `framing`: a path, relative to the definition, to a committed prompt template whose text wraps the problem statement. A Lunate arm MAY name `tools`: the exact list of tool names to pass to the product's own `--tools` selection, which SHALL be non-empty and SHALL name each tool once. A Lunate arm MAY name `printOverlay`: a boolean that writes the product's `printOverlay` settings row into the arm's prepared home, `true` enabling the `-p` mode overlay and `false` or an absent field running without it; a `printOverlay` arm SHALL run as the only configuration of its home when the arm also names a semantic-search or decision home, the row SHALL join that home's settings. A `mini-swe-agent` arm SHALL NOT name a framing, a tool selection or `printOverlay`, because those are Lunate's launch prompt, Lunate's flag and Lunate's settings row. The run definition SHALL record the dataset name and split, the per-instance timeout and the single cost cap for the run. The pinned definition SHALL name exactly three arms — the Lunate budget arm `framed` (the committed framing file, all tools), the Lunate budget arm `framed-minimal` (the same framing file, tools limited to `read`, `write`, `edit` and `bash`) and the Lunate budget arm `off-fresh` (no framing, no tool selection: the off arm's configuration, unchanged) — and its subset SHALL be the 50 instances at indices 0, 10, …, 490 of the lexicographic order of the 500-instance Verified test split, with the selection rule recorded beside the ids. Every arm SHALL run every instance of the pinned subset, so the arms differ in their configuration, never in their sample. Re-running the recorded commands with the recorded dataset SHALL select exactly the recorded instances and arms, and the summary of a run SHALL report each of that run's arms, with the framing, tool selection and `printOverlay` state beside its numbers.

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

#### Scenario: A print-overlay arm is the mode layer and nothing else

- **GIVEN** two Lunate arms on one model and one credential that differ only in `printOverlay`, one
  `true` and one absent
- **WHEN** the orchestrator prepares their configuration
- **THEN** the on arm's prepared home carries `printOverlay: true` and no other settings row, the off
  arm runs with no prepared home, both run the same instances, and the on arm's summary records
  `printOverlay: true` while the off arm's records `false`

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
