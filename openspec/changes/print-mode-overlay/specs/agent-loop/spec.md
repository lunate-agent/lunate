## MODIFIED Requirements

### Requirement: System prompt and project instructions

The agent SHALL compose its system prompt from an embedded `system-prompt.md` base template: identity, the available tools by name, and the working rules (read before edit, verify after change). The composer SHALL append the runtime facts (OS, resolved shell, canonical working directory, UTC date) and the contents of every `AGENTS.md` found from the repository root (worktree root when there is no repository) down to the working directory, in root-to-leaf order, each block introduced by its path. It SHALL then append the project notes file, `LUNATE.md`, from the repository root (the worktree root when the repository root is not an ancestor of the worktree), under its own heading: when both files exist, the `AGENTS.md` content comes first and its rules win if a note disagrees, because notes carry facts and `AGENTS.md` carries rules. A missing notes file SHALL add no block. The notes block SHALL be bounded to the first 8,000 characters; above that it SHALL carry a marker naming the omitted character count and pointing at `LUNATE.md` for the rest. When `LUNATE_DATE` is set to an ISO `yyyy-MM-dd` date, the composer SHALL use it as the prompt's UTC date; an invalid value SHALL fail with an error naming the variable and the expected format. The composed prompt SHALL stay under 1,000 tokens (asserted with a documented heuristic), excluding user `AGENTS.md` and `LUNATE.md` content. The composed prompt SHALL be delivered through the harness system prompt so that it leads the model request as its system message.

On top of that base the composer SHALL append at most one **mode overlay**, and only for a print (`-p`) run whose `printOverlay` settings row is on (the row is `agent-config`'s): the embedded `print` overlay section then composes after the base with the `AGENTS.md` chain and the notes already substituted, as ADR-0048's fixed order puts the mode layer last. The layer SHALL merge disabled: with the row unset a print run SHALL compose the base and nothing else — the bytes it composed before the layer existed, byte for byte — and an interactive run and an ACP run SHALL compose the base and nothing else whether or not the row is on, because the section exists only for the mode with nobody in it. The overlay SHALL be an embedded resource of the binary, so a release changes it and nothing is fetched at runtime. The 1,000-token budget SHALL cover Lunate's own text — the base plus every layer composed onto it — and not the `AGENTS.md` chain or the project notes. The launch directives SHALL keep their rule over the composed prompt: a replacement `--system-prompt` is the whole prompt and replaces the overlay with it, and an `--append-system-prompt` still appends last. A layer SHALL change only text, the mode's model-facing tool set and limits — the tool set may be narrowed and never widened (which tools a print run withholds is `print-mode`'s) — and SHALL NOT change the approval tier, the tool contract, the provider, the session format or the usage accounting (ADR-0048 decision 2).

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

- **GIVEN** no `AGENTS.md` and no `LUNATE.md` files
- **WHEN** the prompt is composed
- **THEN** it measures under 1,000 tokens by the documented estimator

#### Scenario: Pinned date for deterministic sessions

- **GIVEN** `LUNATE_DATE=2026-10-18`
- **WHEN** the prompt is composed
- **THEN** the prompt carries `2026-10-18` as its UTC date

#### Scenario: Invalid date pin fails actionably

- **GIVEN** `LUNATE_DATE` set to a non-date value
- **WHEN** the prompt is composed
- **THEN** composition fails with an error naming `LUNATE_DATE` and the expected format

#### Scenario: The print overlay is off by default

- **GIVEN** a print run with no `printOverlay` settings row
- **WHEN** the prompt is composed
- **THEN** it is the base composition with no overlay section, byte for byte

#### Scenario: The print overlay composes last

- **GIVEN** a print run with `printOverlay` on in a repository whose `AGENTS.md` carries a rule
- **WHEN** the prompt is composed
- **THEN** the prompt is the base with the `AGENTS.md` block substituted, followed by the `print` overlay section, which states that the run is unattended and where the model stops

#### Scenario: Interactive and ACP compose the base unchanged

- **GIVEN** an interactive run and an ACP run with the same workspace, tool names, shell and date, with the `printOverlay` row on or off
- **WHEN** each composes its prompt
- **THEN** both equal the base composition with no overlay section, byte for byte, and that text is unchanged from before this rule

#### Scenario: The budget covers every layer

- **GIVEN** an empty `AGENTS.md` chain and a print run with `printOverlay` on
- **WHEN** the prompt is composed
- **THEN** the base plus the `print` overlay measures under 1,000 tokens by the documented estimator

#### Scenario: A replacement directive replaces the overlay too

- **GIVEN** a print run with `printOverlay` on and `--system-prompt <text>`
- **WHEN** the prompt is composed
- **THEN** the composed prompt is exactly `<text>` and carries no mode overlay section
