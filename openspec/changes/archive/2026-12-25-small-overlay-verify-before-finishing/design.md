## Context

ADR-0048 makes the prompt a minimal base plus a shipped class overlay selected by
`profiles.<id>.promptClass`. The only shipped overlay is `small`, embedded from
`src/Lunate.Coding/small-overlay.md` and composed by `SystemPrompt.Compose` after the base whenever
the resolved class is `small`. Today it carries only the locate-first instruction.

The card adds the verify-before-finishing half to the same text. The overlay is already embedded
through the `*-overlay.md` glob in `Lunate.Coding.csproj`, the class is already opt-in, and
`docs/settings.md` is generated from `src/Lunate.Coding/settings-schema.json` by
`scripts/docs-sync`.

## Goals / Non-Goals

**Goals:**

- Carry locate-first and verify-before-finishing in the `small` overlay, in that order.
- Keep the composed `small` prompt within the 1,000-token budget (the documented `chars / 4`
  estimator) and keep `standard` composing neither instruction.
- Record what selecting `small` means in the generated settings reference.
- Assert the text, order, resource embedding and budget with tests.

**Non-Goals:**

- Changing which profiles select `small`, or making it the default (M1 measures before
  recommendation).
- Adding a setting or flag beside `profiles.<id>.promptClass`.
- Changing the base prompt, the mode overlay, tools, limits or the session format.

## Decisions

### One section, two ordered instructions

The verify clause is appended to `small-overlay.md` as a second paragraph after the existing
locate-first sentence, so the composed section keeps locate-first first and verification second.
Alternative: a separate overlay resource was rejected because the card extends the existing `small`
overlay and the composition order already places it after the base.

### Selection stays the profile's `promptClass`

No new boolean row (unlike `printOverlay`) is added: a profile selects `small` through the existing
`profiles.<id>.promptClass` setting, and `standard` still resolves to no overlay. This keeps the
overlay opt-in and leaves existing sessions' prompt bytes unchanged.

### The settings reference is regenerated, not hand-edited

The `profiles.*.promptClass` description in `settings-schema.json` names both instructions, and
`scripts/docs-sync` regenerates the table region in `docs/settings.md`; the generated file is not
edited by hand.

### Tests read the composed prompt and the embedded resource

`SystemPromptTests` composes `small` and `standard` prompts directly, asserts the two instruction
markers occur in order for `small` and neither occurs for `standard`, asserts the composed `small`
prompt stays under the token budget, and reads the embedded resource stream for the overlay to
prove a build cannot drop its text silently.

```mermaid
flowchart LR
    Profile["profile.promptClass"] -->|small| Overlay["embedded small-overlay.md"]
    Profile -->|standard| Base["base system-prompt.md"]
    Overlay --> Compose["SystemPrompt.Compose"]
    Base --> Compose
    Compose --> Prompt["composed request system prompt"]
    Prompt --> Test["SystemPromptTests: order, budget, resource"]
```

## Risks / Trade-offs

- A longer overlay costs tokens on every `small` request -> kept concise and checked by the existing
  budget assertion for the composed prompt.
- A future edit could drop the overlay text from the build -> an explicit test reads the embedded
  resource and asserts both instructions are present.
- The class is still not measured until M1 -> the overlay stays opt-in; this card only adds the
  text and leaves the recommendation to M1.

## Migration Plan

None. An absent or `standard` class composes the base bytes unchanged; only a profile selecting
`small` gains the verify-before-finishing paragraph.

## Open Questions

None. No new repository-level ADR is needed: the change applies ADR-0048's existing prompt-overlay
decision rather than introducing a new architectural commitment.
