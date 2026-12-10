# Spec delta — turn-meter

## MODIFIED Requirements

### Requirement: Status footer

The footer SHALL show model, tokens used against the context window with percent, working directory and git branch as one dim line, formatted culture-invariantly. When the thinking level is not `off`, a `think:<level>` segment SHALL appear after the usage segment. When the session's model is a virtual or extension-registered model, the model segment SHALL show the last routed resolution (`auto → deep`), updating as `ModelRouted` events arrive. When the active model is in the favourites list, a `fav:<position>/<count>` segment SHALL appear after the usage segment. When every token lane of the current turn is priced, a cost segment SHALL appear after the favourites segment; an unpriced turn SHALL omit it rather than show zero. When the TUI meter layer is on, a meter segment SHALL appear after the cost segment carrying the harness's rendered meter string verbatim, so the person reads the same steps used, steps remaining, spend and elapsed time the model was given; the TUI layer is independent of the model-context layer and is on by default, and with it off the segment SHALL be absent. Extension status widgets, when registered, SHALL append their segments after the core fields in registration order. It SHALL degrade deterministically at narrow widths (widget segments drop first, then branch, then directory, then thinking, then favourites, then cost, then the meter; model and usage survive) and omit percent when the window is unknown. Below 60 columns the footer SHALL switch to the compact form `model · <pct>%`, dropping the token counts along with the favourites, cost, meter, thinking, directory, branch and widget segments regardless of remaining width. The interactive session SHALL provide a `/context` command showing the context usage plus the resolved subagent limits (concurrency, per-child and per-tree token budgets, the fixed depth) with the current tree usage.

#### Scenario: Narrow width degrades in order

- **GIVEN** a footer too wide for the terminal
- **WHEN** it renders
- **THEN** widgets drop first, then the branch, then the directory, then thinking, then favourites, then cost, then the meter, and model and usage remain

#### Scenario: No repository, no branch

- **GIVEN** a working directory outside a git repository
- **WHEN** the footer renders
- **THEN** the branch segment is absent and the rest renders normally

#### Scenario: Widget segments append after the core fields

- **GIVEN** a registered status widget returning a segment
- **WHEN** the footer renders
- **THEN** the segment appears after model, usage, favourites and cost, and drops before them at narrow widths

#### Scenario: /context lists the subagent limits

- **GIVEN** an interactive session after a subagent ran
- **WHEN** `/context` is entered
- **THEN** the context usage and the resolved subagent limits with the current tree usage are shown

#### Scenario: The footer shows the last route

- **GIVEN** a session on a virtual model
- **WHEN** a call routes to the `deep` backend
- **THEN** the footer's model segment shows `auto → deep`

#### Scenario: The footer shows the thinking level

- **GIVEN** a session with thinking level `medium`
- **WHEN** the footer renders
- **THEN** the segment `think:medium` appears after the usage segment, and at level `off` it is absent

#### Scenario: The compact footer below 60 columns

- **GIVEN** a terminal 40 columns wide with tokens and a context window known
- **WHEN** the footer renders
- **THEN** it reads `model · <pct>%` with no tokens, window, favourites, cost, meter, thinking, directory, branch or widget segments

#### Scenario: An unknown window omits the percent at 40 columns

- **GIVEN** a 40-column terminal whose context window is unknown
- **WHEN** the footer renders
- **THEN** only the model segment appears

#### Scenario: The footer shows the favourite position

- **GIVEN** a favourites list of five with the active model at position two
- **WHEN** the footer renders
- **THEN** it carries `fav:2/5` after the usage segment

#### Scenario: An unpriced turn has no cost segment

- **GIVEN** a turn whose model has no catalog pricing
- **WHEN** the footer renders
- **THEN** the token usage is unchanged and no cost segment appears

#### Scenario: The footer carries the harness's meter

- **GIVEN** a session whose harness reported the meter `[meter] steps 3/50 · 47 left · $0.0123 · 1m02s`
- **WHEN** the footer renders at a wide width
- **THEN** the segment `[meter] steps 3/50 · 47 left · $0.0123 · 1m02s` appears after the cost segment verbatim

#### Scenario: The footer meter stays on while the model layer is off

- **GIVEN** a session whose model-context meter is off and whose TUI meter layer is on
- **WHEN** the footer renders
- **THEN** the meter segment appears with the numbers the model would have been given, and no request carried a meter message

#### Scenario: A disabled TUI layer adds no footer segment

- **GIVEN** a session whose `meter.footer` is false
- **WHEN** the footer renders
- **THEN** no meter segment appears and the rest of the footer is unchanged
