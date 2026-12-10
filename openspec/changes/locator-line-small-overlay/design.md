## Context

`SystemPrompt.Compose` (`src/Lunate.Coding/SystemPrompt/SystemPrompt.cs`) reads one embedded
`system-prompt.md`, substitutes the runtime facts, the `AGENTS.md` chain and `LUNATE.md`, and returns
that string; three call sites hand it to the harness — print (`Print/PrintMode.cs`), interactive
(`Sessions/InteractiveSession.cs`) and ACP (`Acp/AcpMode.cs`). The `--system-prompt` /
`--append-system-prompt` directives are applied after it, and only `system` / `system-append`
prompt sections are replayed on resume.

There is no overlay machinery: no class field on `ModelProfile`, no resource beside the template, and
one 1,000-token assertion in `tests/Lunate.Coding.Tests/SystemPrompt/SystemPromptTests.cs`.

The doc-search harness (`scripts/eval/doc_search.py`) puts an arm's `hint` in front of the question
text (`prompt_for`), and its arm table is closed at four ids; an on arm's prepared home is built by
`swebench_run_support.semantic_search_home_files`.

## Goals / Non-Goals

**Goals:**

- The locator line ships as the first line of a `small` class overlay, composed by the product.
- A profile selects the class; an unset class composes today's bytes, so no default changes.
- The composition and the budget are asserted, not described.
- The doc-search set can measure the line carried by the prompt against the base prompt and beside
  the grep-hint arm, in one paired run.
- The session records the class layer it composed with, chosen or defaulted (the card's acceptance
  and ADR-0048 decision 5), on all three composition paths.

**Non-Goals:**

- The per-model-family class defaults, the model-family tweak layer, the mode overlay and the
  layer *report* — ADR-0048's remaining items, owed by their own cards. This change records the
  class layer on the session; it adds no command that prints the record.
- Shrinking the base prompt. This change adds a layer; it does not move text out of the base.
- Any change to the tool set, the step ceiling, the approval tier, the session format or the usage
  accounting. A class overlay is prompt text only (ADR-0048 decision 2).

## Decisions

### The class is a profile field, not a run flag

`ModelProfile` gains `PromptClass`; `settings-schema.json` gains `profiles.*.promptClass` with its
three allowed values and `user, project` scope; the parser refuses an unknown value the way it
refuses an unknown `apiFamily`; `MergeProfile` lets a project overlay it (`overlay.PromptClass ??
existing.PromptClass`). Alternative: a `--prompt-class` launch flag — rejected, because a flag would
make the prompt a per-run variable again and the card is about ending that.

`PromptClass` resolves to `standard` when absent. No family table is added: the embedded catalogue
carries context window, pricing and capabilities but no class, so a family→class map would be
invented data. The card's own model reaches the small overlay through the profile, which is how the
eval arm sets it; the family defaults land with their own evidence.

### Composition appends one section after the base

`Compose` resolves the class's `<class>-overlay.md` at the project root as an embedded resource, and appends it as its own section
after the substituted base, joined by one blank line. Only `small-overlay.md` is shipped here, so
`frontier` and `standard` resolve to no resource and compose the base exactly as today — which is
what keeps the change byte-neutral for every existing session. `--system-prompt` still replaces the
whole composition, because it is applied after the layers (ADR-0048 decision 1).

The line reads: "When the answer lives in the repository's prose, find the file that owns it first —
search for a distinctive phrase or path, then read the section — before you answer."

### The budget covers base plus overlay

The existing assertion becomes a loop over every shipped class: each composed prompt measures under
1,000 tokens by the same `chars / 4` estimator, with the headroom assertion it already makes. The
`AGENTS.md` chain and `LUNATE.md` stay outside the ceiling, as today; the ADR's broader rule that the
budget covers Lunate's text only is already what the test measures.

### The session records the class layer it composed with

ADR-0048 decision 5 asks for the layers a session ran with to be recorded, and the card's
acceptance names that record, so this change writes it for the one layer that exists. Both speak of
layers that **contributed**, which is why a class that ships no overlay records nothing: the record
says what the run composed, so an unset class leaves the session exactly as it was, and the card's
"off is byte for byte the current one" holds for the file as well as for the prompt. The record
rides the existing prompt-section entry (`SessionPromptSectionEntry`), which ADR-0048 names as its
vehicle, so the session format and schema do not move and an older binary still loads the file: a
`prompt-class` section whose text is `<class> (<chosen|defaulted>)`. The words are the ADR's own
(`defaulted or chosen`), so a reader sees the fallback rather than a second inference; today only a
profile can name a class that ships, and that is `chosen` — `defaulted` is what the per-family
defaults will write when they name a shipped class.

It is written where the prompt is composed — `SystemPrompt.RecordLayer`, called beside each of the
three `Compose` call sites with the session that composition belongs to — not at session creation:
the class comes from the chat profile the run resolved, and a `/model` switch composes again. The
same rule as the `skills` section keeps the file quiet: append only when the record differs from
the last one. A `--system-prompt` replacement composes no layer either, so it records none.

Alternative: a new session entry type — rejected, because ADR-0048 names the prompt-section entry
and a new type would be a schema change the record does not need.

### The class arm is a fifth arm, not a variant of the grep-hint arm

`tool-off-small-class` needs a prepared home that only sets a profile's class, which the current arm
table does not describe; a `promptClass` field on `tool-off-grep-hint` would confound the two
measurements. The arm's home is `settings.json` with one chat profile (`bench-chat`) carrying the
definition's chat model and `promptClass: small`, its provider entry from the repository preset with
the arm's credential as an `env:` reference, and `usages.chat` pointing at that profile; no
`tools.extra`, no `usages.embeddings`, no preflight. The arm is launched **without** `--model`,
because the product's parser refuses a profile name containing `/`, so a profile cannot be named the
model id and selected by the flag; the configured chat usage is what selects the profile, and it is
the only way a class reaches the composed prompt. The arm therefore differs from `tool-off` in the
class alone, and still runs the definition's own chat model.

```mermaid
flowchart LR
    Def["eval/doc-search/run.json<br/>tool-off | tool-off-grep-hint<br/>tool-off-small-class | tool-on | tool-on-hint"]
    Prod["Lunate<br/>profile.promptClass -> small-overlay.md"]
    Base["tool-off<br/>base prompt"]
    Class["tool-off-small-class<br/>prepared home: promptClass small"]
    Hint["tool-off-grep-hint<br/>the same instruction in the question"]
    Sum["summary.json / summary.md<br/>class, hint, locator, resolved"]
    Def --> Prod
    Prod --> Base
    Prod --> Class
    Def --> Hint
    Base --> Sum
    Class --> Sum
    Hint --> Sum
```

## Risks / Trade-offs

- A new settings key is public configuration surface before any family default uses it -> it is
  documented in the generated settings reference, and an unset value changes no bytes.
- The `small` overlay's first line is unmeasured until the eval host runs the fifth arm -> the class
  is opt-in (default `standard`), so no session composes the overlay until someone sets it; the
  ship-gate verdict decides whether the class becomes a default, which is the family-default card's
  work.
- A fifth arm lengthens a full run -> it shares the run's one cap and `--limit` smokes the sample,
  exactly as the fourth arm does.
- A project file can now change the prompt class -> that is prompt text, which the project scope
  already owns through `--append-system-prompt` and profiles; it changes no limit or tool.

## Migration

None. An unset `promptClass` resolves to `standard`, which ships no overlay, so an existing session's
composed prompt is unchanged. The layer record uses the existing prompt-section entry, so the session
format and its schema do not move; an older session simply has no `prompt-class` entry and gains one
the next time it composes.
