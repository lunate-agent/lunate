## Context

`scripts/eval/doc_search.py` runs one fixed question set under arms whose configuration is data in
`eval/doc-search/run.json`. Today the loader hard-codes three arm names and refuses a hint on an
`off` arm (`run.json must name exactly the arms tool-off, tool-on and tool-on-hint`; `arm 'tool-off'
is off but carries hint text`). The hinted arm is therefore the only arm that says "locate the answer
first", and it also has the tool, so its five-question lead over `tool-off` (#1060's rerun) cannot be
attributed to `semantic_search` rather than to the instruction.

`grep` and `find` are product tools every arm has (`src/Lunate.Coding/Tools/GrepTool.cs`,
`Tools/FindTool.cs`), so an off arm can be told to locate with them: that is the control.

## Goals / Non-Goals

**Goals:**

- A fourth arm, `tool-off-grep-hint`, that runs exactly like `tool-off` except that its prompt says
  to locate the relevant file with `grep`/`find` first.
- A hint rule expressed as "what the hint points at", with the locator recorded in the summary.
- The three-arm definition keeps loading unchanged.

**Non-Goals:**

- A per-arm cap or an arm-selection flag. The run keeps one shared cap and runs every arm, so the
  arms stay comparable; the maintainer's budget for one arm is a run-time choice, not a second
  configuration shape (`--limit` still smokes a subset of the questions).
- Measuring `grep`/`find` call counts. The comparison's outcome is the answer, and `grep` calls are
  not a `tool_call_start` event the harness already parses by name; adding one is a separate
  measurement change.
- Changing any product code, tool or prompt.

## Decisions

### The arms are a table, and the hint's locator comes from the text

`ARM_HINTS` maps each arm id to the locator its role carries (`None` for no hint) and the arm's
semantic-search state. The loader accepts an id only from that table, requires `tool-off`, `tool-on`
and `tool-on-hint`, and treats the fourth as optional. A hint's locator is read from its own text
(`semantic_search` vs `grep`/`find`) so a definition cannot claim a locator its text does not name —
which is what "the rule is about what the hint points at" means in practice. A hint that names both
locators is refused like one that names none: a hint pointing two ways cannot attribute a result.
Alternative: an explicit `hintLocator` field in `run.json` — rejected because it lets the recorded
locator drift from the text the model actually receives.

### The off/hint rule becomes a locator rule

`arm 'tool-off' is off but carries hint text` becomes two statements: an off arm may not carry a
hint that points at `semantic_search` (the arm has no such tool — the old rule, narrowed to what it
was ever about), and an arm whose role carries no hint may not add one (the "only the hint arm
carries hint text" rule, kept). The `tool-off-grep-hint` role carries `grep`, and `grep`/`find` are
available to every arm, so the new arm is permitted by construction rather than by an exception for
`off`.

### The hint travels with the row, not only with the arm

`run_question` already stores the arm id on each row; it now also stores the hint text and the
locator, and `summarize_arm` records both beside its numbers. The markdown tables gain a `Hint`
column (the locator, `none` when the arm carries no hint) in the arm table and the per-question
table, so one question's four rows read side by side and a flipped question is visible without
cross-referencing the definition.

```mermaid
flowchart LR
    Run["eval/doc-search/run.json<br/>4 arms: off, off+grep hint, on, on+semantic hint"]
    Loader["validate_definition<br/>arm table + hint locator"]
    Harness["doc_search.py<br/>run_question / summarize_arm"]
    Summary["summary.json / summary.md<br/>arm id, hint, locator per row"]
    Run --> Loader --> Harness --> Summary
```

## Risks / Trade-offs

- A hint that mentions `find` inside an unrelated word (`finding`) would be read as the grep locator
  -> the check is a plain substring on the lower-cased hint, and the committed hints are short
  authored sentences; a false positive fails the loader loudly at definition time, never silently.
- Four arms instead of three lengthen a full run and share the same cap -> the arms are budget-model
  arms over 25 questions under a US$2.00 cap, and a run that reaches the cap already records the
  limit stop; `--limit` smokes the sample.
- The four-arm definition makes the run.json no longer the three-arm baseline the #1060 run used ->
  the summary embeds the definition, so the two runs still read as different configurations, and a
  three-arm definition still loads.

## Migration Plan

No data or product migration. `eval/doc-search/run.json` gains the fourth arm; an older three-arm
definition keeps loading. Rollback is the reverse commit.

## Open Questions

None. No in-force ADR governs the benchmark harness's arm definition; this change touches no tool
loop, tool contract or protocol.
