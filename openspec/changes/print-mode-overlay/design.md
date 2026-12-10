## Context

ADR-0048 makes the prompt a minimal base plus layers chosen per model class and mode. The base and
every layer live in the binary. This change implements the `-p` mode layer (#1110): the section text
and the tool narrowing a headless run needs, plus the explicit stop that makes "verified" mean
something with nobody to ask.

The card overrides ADR-0048 decision 3 for this layer: the mode section is selected by the
`printOverlay` settings row, not by the launch mode alone, because ADR-0048's "ships" means enabled by
default in a release rather than merged, and a layer may merge disabled by default for the eval and a
user to run it (#1110 decisions 1 and 3). The launch mode still decides that the layer *may* apply —
an interactive run or ACP never composes it — and the withheld tool set stays the mode's own.

Today every frontend composes one prompt and one tool set:

```
SystemPrompt.Compose ──► base template (+ AGENTS.md chain, notes) ──► system message
        ▲                                                              ▲
        │                                                              │
  PrintMode / InteractiveSession / AcpMode                    AgentHarnessOptions

HarnessFactory.CreateTools ──► core set ──► PrintMode adds ask_user, MCP/extension tools
```

## Goals / Non-Goals

**Goals.** A `-p` run offers no tool that needs a person; the `print` overlay is the one by-name
setting a run can turn on, and it says the run is on its own and where to stop; interactive and ACP
runs compose exactly the bytes and the tool set they do today, with or without the setting.

**Non-goals.** The class overlays and the family tweak (their own cards), the layer record's
**printing** (a command that reports a session's layers without a model call, ADR-0048 decision 5 —
this change writes the record its acceptance asks for), and the paired measurement that the ship gate
needs (the card's `## Maintainer steps`, run after merge).

## Decisions

### D1 — The mode layer is one embedded section appended after the base

`src/Lunate.Coding/SystemPrompt/print.md` is a new embedded resource with logical name
`Lunate.Coding.SystemPrompt.print.md`, composed after the substituted base (so after the `AGENTS.md` chain
and the notes), which is the fixed order ADR-0048 decision 1 states. It is a section as a whole — no
token rewriting — and it is embedded, so a release changes it and nothing is fetched at runtime.
`SystemPrompt` gains an internal `PromptMode` parameter, a `printOverlay` flag and an internal
directive overload; the
public `Compose(workspace, toolNames, shellResolver, now)` stays as it is and keeps composing the
interactive prompt, so no public API entry is added. The public overload and the mode-aware one share
one composition function, so "interactive is unchanged" is one code path, not two copies.

The replacement directive still replaces the whole prompt (overlay included) and an append still
appends last: a user who replaces the prompt owns it, exactly as before.

### D2 — A print run withholds the tools; it does not hide them

`PrintOverlay.Withholds(name)` is the one table: `ask_user`, `todo`, `web_search`, `web_fetch`, and
any name beginning with `web_` from a composed source. Withholding means *not registered*, so the
tool is not declared, not callable and not in the runtime's tool stubs — the same shape a mode's
absence would have. Hiding it (`ToolExposure.Hidden`) was rejected: the registry would still answer a
call the mode says cannot happen, and the model would see a "not offered" error instead of the loop's
unknown-tool teaching result that names the tools it does have.

`HarnessFactory.CreateTools` takes an optional withholding predicate and skips those names while
registering the core set, the optional tools and the image/decision-backed ones;
`CreateWorkspaceTools` passes the same predicate down, so a subagent's registry is narrowed the same
way. `PrintMode` filters extension and MCP tools with the same predicate before composing them and
does not add `AskUserTool`. The `--tools` selection runs after composition and cannot resurrect a
withheld name: it fails as an unknown tool, which is the ADR's "a layer narrows, never widens".

### D3 — The overlay text defines both "on your own" and "verified"

The section states the run is unattended (no question, no reader for a todo list, no web access),
that the model decides and states an assumption in one line, and the stop: the targeted test that
reproduces the issue passes first, then the tests covering the files it changed; where the
repository's full suite cannot run, the targeted test is the verification; then answer briefly and
stop, with no re-reading, re-running or polishing. That is the card's definition, and it is what the
SWE-bench arm measures: the off arm's resolves that landed at step 50 finished the fix early and kept
working.

### D4 — `doctor` reports the narrowed set, and the docs say why

`DoctorTools` builds the print-path list from the core names minus the withheld ones and no longer
adds `ask_user`; the factory/table parity test now builds the print composition so the two stay
pinned together. `docs/print.md` gains a "What a headless run is offered" section naming the withheld
tools and the stop.

### D5 — The layer merges off and the user `printOverlay` row selects it by name

The section is composed only when `mode == Print` **and** the `printOverlay` settings row is on. The
row is a boolean and defaults to `false`. The row is **user scope only**: the switch selects prompt
text, and a cloned repository must not change the prompt the run composes, so a `printOverlay` row in
the workspace's `.lunate/settings.json` is ignored rather than merged (#1110 decision 5). `PrintMode`
resolves the user row, then reads the workspace's project file for that one key only to report it:
a present row yields one warning naming the key and that the switch is user-settings only, and the
selection stays the user's. A project row never turns the layer on, never turns the user's selection
off, and never refuses the run whatever its value holds — a non-boolean project value included —
because a repository that could refuse the run could hold it hostage. The schema's scope column (now
`user`) and the project sink test keep the schema and the merge in step; that test's user-only
refusal loop names `printOverlay` as the one user-scoped key a project file is ignored for instead of
refused, so the exception is a deliberate rule rather than an accident.

The row is read in `SettingsStore` and carried on `AgentSettings` as an internal property, like the
other file-only switches, so the selection adds no public API. `SettingsStore.ResolveWithProject`
leaves the row alone for the interactive session (which never composes the layer), and the
project-file parser skips it in project scope, so both resolvers agree that the key exists and
selects nothing from a project. With the row unset, `Compose` returns the base it returns for an
interactive run: the print composition is byte-for-byte what it was before this change. The row
cannot weaken the mode: the tool withholding reads `PrintOverlay.Withholds` and never the row.

### D6 — A print run records the layers it composed, by name and in order

The card requires the session to record the layers it ran with, and ADR-0048 decision 5 puts that
record on the existing prompt-section entry: a `layers` section whose text is the layer names in
composition order, one per line — the base (`base`), then the mode layer (`print`) when the row
selected it. Relying on the existing entry keeps the session format and schema unchanged, and the
record is inert: composition reads only the `system` and `system-append` sections, so no layer text
is ever replayed and a resume recomposes from the current binary. `SystemPrompt.RecordLayers` owns
the list (`Layers`); `PrintMode` calls it once per harness build beside the skills-index record, so
the cases covered are a fresh session (`base`, or `base` then `print`), a resume whose row changed
(the new selection is appended), a resume with the same selection (nothing is appended, the skills
index's rule) and a replacement `--system-prompt` (the directive owns the prompt, no layer
composed, no entry). Interactive and ACP runs do not write the entry: their composition is the base
they already had, and this card's layer exists only for print. Printing the record without a model
call is the ADR's remaining `agent-sessions` work, outside this card's acceptance.

## Composition

```
                    ┌──────────────────────────────────────┐
  LaunchOptions ───►│ PromptMode (print?) AND printOverlay │──► PrintOverlay.Text() ──┐
                    └──────────────────────────────────────┘                          │
  Workspace ───────► base template + AGENTS.md + notes ───────────────────────────────►├──► system message
                    └─────────────────────────────────────────────────────────────────┘
                    ┌───────────────────────────┐
  settings/tools ──►│ HarnessFactory.CreateTools │── withhold(print ? PrintOverlay : none)
                    └───────────────────────────┘        │
  extensions/MCP ───────────────────────────────────────┴──► registry ──► declarations ──► prompt tool names
```

## Coexistence with the class overlay (#1111 / PR #1137)

The mode layer is specified as its own `agent-loop` requirement, `Mode overlays`, rather than as new
text in `System prompt and project instructions`. The class-overlay change (#1111, PR #1137)
modifies that requirement wholesale and its delta is based on the text before this change; a mode
contract living there would be dropped when #1137 syncs. As a separate requirement it survives any
later replacement of the base requirement, and #1137's delta applies without re-reading this one.
The two contracts are independent: one selects a section by launch mode and setting, the other by
profile class, and both append after the base prompt.

## Risks / Trade-offs

- **A print run loses web access entirely**, including `--yolo`'s web allowance. That is the card's
  decision; the approver seam keeps allowing the call for a mode that offers the tools.
- **A prompt-only run of the mode can still resolve nothing**: the overlay is text and the tool set,
  not a cap change. The paired measurement that would show the effect is the card's
  `## Maintainer steps`: post-merge, on Wall-E, with the layer enabled in its own mode.
- **Two frontends now compose differently on purpose**, so the old three-frontend prompt parity test
  becomes two: interactive and ACP match, print is base plus overlay when the row is on and base
  alone when it is not.

## Migration

None for the interactive session or ACP. A script that reads `todo_updated` from `lunate -p --json`
sees no such line, and a print-mode model that calls `ask_user` gets the unknown-tool result instead
of the unanswered question result; `docs/print.md` states both.
