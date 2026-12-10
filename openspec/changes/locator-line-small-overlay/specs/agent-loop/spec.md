## MODIFIED Requirements

### Requirement: System prompt and project instructions

The agent SHALL compose its system prompt from an embedded `system-prompt.md` template: identity, the available tools by name, and the working rules (read before edit, verify after change). The composer SHALL append the runtime facts (OS, resolved shell, canonical working directory, UTC date) and the contents of every `AGENTS.md` found from the repository root (worktree root when there is no repository) down to the working directory, in root-to-leaf order, each block introduced by its path. It SHALL then append the project notes file, `LUNATE.md`, from the repository root (the worktree root when the repository root is not an ancestor of the worktree), under its own heading: when both files exist, the `AGENTS.md` content comes first and its rules win if a note disagrees, because notes carry facts and `AGENTS.md` carries rules. A missing notes file SHALL add no block. The notes block SHALL be bounded to the first 8,000 characters; above that it SHALL carry a marker naming the omitted character count and pointing at `LUNATE.md` for the rest. When `LUNATE_DATE` is set to an ISO `yyyy-MM-dd` date, the composer SHALL use it as the prompt's UTC date; an invalid value SHALL fail with an error naming the variable and the expected format. The composed prompt SHALL stay under 1,000 tokens (asserted with a documented heuristic), excluding user `AGENTS.md` and `LUNATE.md` content; the ceiling covers Lunate's own text, so it includes every shipped class overlay composed onto the base. The composed prompt SHALL be delivered through the harness system prompt so that it leads the model request as its system message.

The template is the base of the prompt. On top of it the composer SHALL add the shipped **class
overlay** for the prompt class the chat profile resolves to, as its own section after the base and
after the `AGENTS.md` chain and the project notes the base substitutes, joined with one blank line.
A class whose overlay is not shipped SHALL add no section, so a class without an overlay composes the
base alone. The class overlay SHALL compose on every composition path — print, interactive and ACP —
and before any mode overlay a later layer ships; a mode overlay, where one is shipped, SHALL compose
after the class overlay and only in its own mode. Class overlays SHALL be embedded resources and
SHALL never be read from a file, a setting or a remote source at composition time. The composition
SHALL be deterministic: the same workspace, tool names, prompt class and date compose the same bytes.
The launch directives SHALL be applied after every layer: `--system-prompt` still replaces the whole
composed prompt, including the class overlay, and `--append-system-prompt` still appends one section
after it.

#### Scenario: Composed prompt leads the request

- **GIVEN** a harness configured with the composed prompt and a fake model client
- **WHEN** a run starts
- **THEN** the request's first message is the composed system prompt

#### Scenario: AGENTS.md chain is appended root to leaf

- **GIVEN** a repository with `AGENTS.md` at the root and in a nested directory, running in that directory
- **WHEN** the prompt is composed
- **THEN** both files appear, root first, each under its relative path

#### Scenario: Project notes follow the rules

- **GIVEN** a repository whose root carries `AGENTS.md` and `LUNATE.md`
- **WHEN** the prompt is composed from a nested working directory
- **THEN** the `AGENTS.md` blocks appear first and the notes block appears after them, headed as the project notes file from the repository root

#### Scenario: Missing notes file adds nothing

- **GIVEN** a repository with an `AGENTS.md` and no `LUNATE.md`
- **WHEN** the prompt is composed
- **THEN** no notes block or notes heading appears

#### Scenario: The notes read budget is explicit

- **GIVEN** a `LUNATE.md` longer than 8,000 characters
- **WHEN** the prompt is composed
- **THEN** the notes block carries the first 8,000 characters and a marker stating how many characters were omitted and naming `LUNATE.md` for the rest

#### Scenario: Budget holds with an empty chain

- **GIVEN** no `AGENTS.md` and no `LUNATE.md` files and every shipped prompt class in turn
- **WHEN** the prompt is composed
- **THEN** each composed prompt measures under 1,000 tokens by the documented estimator

#### Scenario: Pinned date for deterministic sessions

- **GIVEN** `LUNATE_DATE=2026-10-18`
- **WHEN** the prompt is composed
- **THEN** the prompt carries `2026-10-18` as its UTC date

#### Scenario: Invalid date pin fails actionably

- **GIVEN** `LUNATE_DATE` set to a non-date value
- **WHEN** the prompt is composed
- **THEN** composition fails with an error naming `LUNATE_DATE` and the expected format

#### Scenario: The class overlay follows the base

- **GIVEN** a profile whose prompt class ships an overlay
- **WHEN** the prompt is composed for it
- **THEN** the base template's text comes first and the overlay's text follows it as one section

#### Scenario: The class overlay composes on every path

- **GIVEN** a print run, an interactive session and an ACP session whose selected profile names `small`
- **WHEN** each composes its prompt
- **THEN** each one's composition is the base followed by the small class overlay, and none carries a
  mode overlay

#### Scenario: A class without an overlay composes the base alone

- **GIVEN** a profile whose prompt class ships no overlay
- **WHEN** the prompt is composed for it
- **THEN** the composed prompt is exactly the base prompt for that workspace

#### Scenario: A replaced prompt drops the class overlay

- **GIVEN** a launch that replaces the system prompt and a profile whose class ships an overlay
- **WHEN** the prompt is composed
- **THEN** the composition is the replacement text plus any appended directive, with no base and no overlay
