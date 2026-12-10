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

### Requirement: Mode overlays

On top of the base prompt and the class overlay the selected profile's class composes, the composer
SHALL append at most one **mode overlay**, and only for a print (`-p`) run whose `printOverlay`
settings row is on (the row is `agent-config`'s, and it is user-settings only — a project settings
file cannot select the layer, so a cloned repository cannot change the prompt the run composes): the
embedded `print` overlay section then composes after the base and the class overlay, with the
`AGENTS.md` chain and the notes already substituted, as ADR-0048's fixed order puts the mode layer
last. The layer SHALL merge disabled: with the row unset a print run SHALL compose no mode overlay —
the bytes the composition carried before the layer existed, plus the class overlay when the selected
profile's class ships one, byte for byte — and an interactive run and an ACP run SHALL compose no
mode overlay whether or not the row is on, because the section exists only for the mode with nobody
in it; a class overlay is not a mode overlay and composes on every path, as `System prompt and
project instructions` says. The overlay SHALL be an embedded resource of the binary, so a release
changes it and nothing is fetched at runtime. The 1,000-token budget SHALL cover Lunate's own text —
the base plus every layer composed onto it — and not the `AGENTS.md` chain or the project notes. The
launch directives SHALL keep their rule over the composed prompt: a replacement `--system-prompt` is
the whole prompt and replaces the overlay with it, and an `--append-system-prompt` still appends
last. A layer SHALL change only text, the mode's model-facing tool set and limits — the tool set may
be narrowed and never widened (which tools a print run withholds is `print-mode`'s) — and SHALL NOT
change the approval tier, the tool contract, the provider, the session format or the usage
accounting (ADR-0048 decision 2).

#### Scenario: The print overlay is off by default

- **GIVEN** a print run with no `printOverlay` settings row
- **WHEN** the prompt is composed
- **THEN** it is the composition with no mode overlay section — the base prompt, plus the class
  overlay when the selected profile's class ships one — byte for byte

#### Scenario: The print overlay composes last

- **GIVEN** a print run with `printOverlay` on in a repository whose `AGENTS.md` carries a rule
- **WHEN** the prompt is composed
- **THEN** the prompt is the base with the `AGENTS.md` block substituted, followed by the `print`
  overlay section, which states that the run is unattended and where the model stops

#### Scenario: The mode layer follows the class layer

- **GIVEN** a print run with `printOverlay` on and a profile naming `small`
- **WHEN** the prompt is composed
- **THEN** the prompt is the base prompt, then the small class overlay, then the `print` overlay
  section, in that order

#### Scenario: A project settings row cannot turn the mode layer on

- **GIVEN** a print run whose user settings file carries no `printOverlay` row and whose project
  settings file sets it to `true`
- **WHEN** the prompt is composed
- **THEN** it is the base composition with no mode overlay section, byte for byte, and the run
  reported the ignored project row as a warning

#### Scenario: Interactive and ACP compose the base unchanged

- **GIVEN** an interactive run and an ACP run with the same workspace, tool names, shell and date,
  with the `printOverlay` row on or off
- **WHEN** each composes its prompt
- **THEN** both carry no mode overlay section: each is the base composition, plus the class overlay
  when its selected profile's class ships one, and that text is unchanged from before this rule

#### Scenario: The budget covers every layer

- **GIVEN** an empty `AGENTS.md` chain and a print run with `printOverlay` on
- **WHEN** the prompt is composed
- **THEN** the base plus the `print` overlay measures under 1,000 tokens by the documented estimator

#### Scenario: A replacement directive replaces the overlay too

- **GIVEN** a print run with `printOverlay` on and `--system-prompt <text>`
- **WHEN** the prompt is composed
- **THEN** the composed prompt is exactly `<text>` and carries no mode overlay section
