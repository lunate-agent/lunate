## Context

`scripts/eval/swebench_run.py` executes the arms `eval/swebench/run.json` names; the adapter
`scripts/eval/swebench.py` runs one instance in the official image and hands its patch to the
official evaluation. The arm shape today is tool, tier, model, credential, `semanticSearch` and,
for a decision arm, two models plus a layer. Nothing carries what the agent is *told*: the adapter
writes `<instance>/prompt.md` as `problem_statement` and runs `lunate -p --json --yolo` with the
product's full tool set. #860's numbers are therefore unframed and unrestricted, which is the one
difference the card identifies between the Lunate arms and mini-swe-agent's 24/27.

The harness already has the pieces this needs. mini-swe-agent's only extra is its
`agent.templates.instance_template`, and the harness drives mini-swe-agent from the same
`run.json`. The product already has the tool selection as its own flag (`--tools <list>`, comma
separated), so the framed-minimal arm does not need a harness-side filter. What is missing is the
data shape that names a framing and a tool selection per arm, the adapter flags that apply them,
and a summary that records both.

## Goals / Non-Goals

**Goals:**

- The three arms are data in `eval/swebench/run.json`: `framed`, `framed-minimal` and `off-fresh`,
  on one model and one 50-instance subset under one US$3.00 cap.
- The framing is a committed file a reader can compare with mini-swe-agent 2.4.6's template.
- `framed-minimal`'s restriction is passed to the product's own `--tools read,write,edit,bash`.
- Every instance row and arm report records the framing and tool selection it ran with.
- `off-fresh` reproduces the existing off arm's configuration, so its numbers separate the
  collector fix from the framing.

**Non-Goals:**

- Changing any product code, prompt or tool default. The framing is benchmark data; `--tools`
  already exists in `src/Lunate.Coding/Cli/LaunchOptions.cs`.
- A third framed arm (for example a framing without the stop, or a different budget model). The
  card measures two framings against the off control; a decomposition of *which* part of the
  template works is a later change.
- Re-running the baseline. `run.json` keeps the baseline record (version, alias, price registry)
  and the run is read against the committed `fifty-instance-baseline-3` numbers.
- Adding a step limit to the harness. Lunate's default is 50 steps
  (`src/Lunate.Coding/Settings/SettingsStore.cs`), which is the limit every arm here runs under;
  mini-swe-agent's 50 comes from the definition's `stepLimit`.

## Decisions

### The framing is a file with one placeholder, named by the definition

`eval/swebench/framings/swebench-task-template.md` holds mini-swe-agent's three parts — workflow,
boundaries, stop — and a comment naming `minisweagent/config/benchmarks/swebench.yaml` as the
template it is equivalent to, including the one deliberate difference: Lunate has no in-session
submit command, so the stop is stated instead of a `cat patch.txt` command. The arm names the file
as `"framing": "framings/swebench-task-template.md"`, resolved against the definition's own
directory. `{{problem_statement}}` is the single placeholder; the adapter refuses a framing without
it, because that framing would silently drop the issue and turn the arm into a generic instruction
against the repository. The adapter strips HTML comments before rendering, so the equivalence note
is read by a person and not sent to the model.

Alternative: inline prompt strings in `run.json`. Rejected: the card asks for a reviewable
equivalence, and a 20-line markdown template inside a JSON string is not reviewable.

Alternative: a `{{working_dir}}` placeholder too, as mini-swe-agent's template has. Rejected: the
adapter always runs in `/testbed`, so the template names `/testbed` and there is one substitution
to get right.

### `tools` is the product's own list, passed through

`framed-minimal` names `"tools": ["read", "write", "edit", "bash"]`; the orchestrator joins it with
commas and passes `--tools read,write,edit,bash` to the adapter, which writes it into the container
environment and the container script adds `--tools "$LUNATE_TOOLS"` to the `lunate` argv. The
harness does not filter tool events or reimplement the selection: the same flag a terminal user
types is what the arm runs with, and the summary records that exact string. The product's own error
for an unknown name ("--tools names unknown tools: …") is what an instance row records if the
definition names a tool the build does not have, because the product is the source of truth for its
tool names.

Alternative: a per-arm prepared home with a `tools` block. Rejected: the home's `tools.extra` adds
optional tools; it does not select the core set, and the card explicitly names the CLI flag.

### The framing and the selection travel with the row

The adapter writes both into its `run.json`, the orchestrator copies them onto every instance row
and arm report (`framing`, `tools`), and `summary.md` gains a `Framing` and a `Tools` column. An
unframed arm records `none` and an unrestricted arm `all tools`, so the off control reads as a
deliberate configuration rather than a missing field. A test asserts the committed definition's
`framed-minimal` arm reaches the adapter as exactly `--tools read,write,edit,bash`.

```mermaid
flowchart LR
    Definition["eval/swebench/run.json<br/>framed · framed-minimal · off-fresh"]
    Template["eval/swebench/framings/<br/>swebench-task-template.md"]
    Orchestrator["swebench_run.py<br/>arm framing + tools"]
    Adapter["swebench.py<br/>--framing · --tools"]
    Container["official image /testbed<br/>lunate -p --json --yolo --tools …"]
    Summary["summary.json / summary.md<br/>framing + tools per row"]
    Definition --> Orchestrator
    Template --> Orchestrator
    Orchestrator --> Adapter --> Container
    Orchestrator --> Summary
```

### `off-fresh` is the old off arm by construction

Its entry is the `semantic-search-off` arm's configuration with a new name and a note: same budget
model, same `OPENCODE_GO_API_KEY`, `semanticSearch: "off"`, no embeddings, no framing, no tool
selection and no prepared home. That is what makes its numbers comparable with
`fifty-instance-off-baseline`: the only difference between the two runs is #1088's collector fix.

### The definition now holds the framed comparison, and older definitions still load

`semantic-search-off` and `semantic-search-on` leave the pinned definition, as the previous
comparison's arms left it in #1052; the on home's code and tests stay, because a definition may
still name an on arm. `framing` and `tools` are optional, so a definition written before this
change (including the one kept under `eval/swebench/runs/rerun-624-bosgame-2/definition/`) loads
unchanged. A `mini-swe-agent` arm refuses both fields: its prompt and tool set come from
mini-swe-agent's own configuration, so a framing there would be dead data.

## Risks / Trade-offs

- A framing without the placeholder would drop the issue -> the adapter refuses it with a usage
  error before Docker is even checked, and a test covers the refusal.
- The framing makes the Lunate arms differ from `fifty-instance-off-baseline` in two ways at once
  (framing and the collector fix) -> `off-fresh` is the unchanged control in the same run, so the
  collector effect is measured and subtracted before the framing is read.
- A tool name the built binary does not know costs an instance -> the product's own refusal is
  recorded on the row; the pinned list is the four core tools every build ships.
- `framed-minimal` loses `web_search`, `web_fetch` and the optional `grep`/`find` tools -> that is
  the arm the card asks for: the baseline ships only a bash-and-edit workflow, so the minimal arm
  measures whether the framing alone carries the gap.
- Three arms on 50 instances under a US$3.00 cap may reach the cap -> the run records the limit
  stop and a short arm fails the run, so a partial comparison cannot read as complete.

## Migration Plan

No data or product migration. `eval/swebench/run.json` changes its arms and cap; a definition
without `framing`/`tools` loads and runs as before. Rollback is the reverse commit.

## Open Questions

None. No in-force ADR governs the benchmark harness's arm definition, and the change touches no
product code, tool loop, tool contract or protocol.
