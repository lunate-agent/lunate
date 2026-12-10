## Why

A `-p` run today is an interactive session with the lights off: the model is offered `ask_user`,
`todo` and the web tools nobody can answer, watch or grant, and nothing in the prompt tells it that
it is on its own or that its job ends when the fix is verified. The offline SWE-bench arm shows
where that ends: 6 of the off arm's 9 resolves landed exactly at step 50, while the baseline on the
same instances and model finished in 8–40 steps — the run keeps working after the fix because
nothing told it to stop. ADR-0048 makes the prompt a minimal base plus layers chosen per mode; this
change is its `-p` mode overlay (#1110).

## What Changes

- **A mode overlay composes after the base prompt when its setting selects it.** The `print` overlay
  appends one section to the composed prompt — the run is unattended, so make the decision, state
  the assumption and continue; there is no todo list to keep and no web to search — and interactive
  and ACP runs compose the base bytes they compose today. The layer merges **off by default**: the
  `printOverlay` settings row in the **user settings file** turns it on by name, and with the row
  unset a print composition is the current base prompt byte for byte (#1110 decisions 1, 3 and 5).
  The switch is user scope only: a cloned repository must not change the prompt the run composes, so
  a present `printOverlay` row in the workspace's project settings file is ignored with one visible
  warning — it neither selects the layer, nor withdraws the user's own selection, nor refuses the
  run. The overlay is an embedded
  resource, so a release changes it and nothing is fetched at runtime (ADR-0048 decisions 1 and 4).
- **The `print` mode narrows the model-facing tool set, setting or not.** `ask_user`, `todo`,
  `web_search` and `web_fetch` are not registered in a print run — a tool nobody can answer, see or
  grant is not offered to the model, and a provider-native `web_search` is not declared either
  because the local tool it replaces is gone. An invented call to a withheld name gets the loop's
  teaching unknown-tool result. `--tools` selects from what the mode offers and cannot add a withheld
  tool back (ADR-0048 decision 2: a layer narrows, never widens).
- **The stop is explicit and "verified" is defined.** The overlay tells the model to run the
  targeted test that reproduces the issue first and then the tests covering the files it changed,
  that where the repository's full suite cannot run the targeted test is the verification, and that
  it finishes with a short answer and stops after that — no re-reading, no polishing, no second
  opinion.
- **The session records the layers it ran with.** A print run's session gains one `layers`
  prompt-section entry naming the layers it composed in order: `base`, then `print` when the row
  selected the section. A resume recomposes from the current binary and records the selection it now
  runs with — appending when the selection changed and never repeating an unchanged one — and a
  `--system-prompt` replacement owns the whole prompt, so it records no layer. The record rides the
  existing prompt-section entry, so the session format is unchanged (ADR-0048 decision 5), and it is
  a record, not instruction: no layer text is replayed.
- **Interactive sessions are unchanged.** The base prompt bytes, the full tool set (including
  `ask_user`, `todo` and the web tools), the end-on-answer behaviour and the session entries stay
  exactly as they are.
- `doctor`'s print-run tool list names the narrowed set, and the print-mode documentation says which
  tools a headless run offers and why.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `print-mode`: a print run offers no tool that needs a person (`ask_user`, `todo`, `web_*`), its
  prompt says it is unattended and where to stop, and its JSON stream therefore carries no
  `todo_updated` line.
- `agent-sessions`: a print run records the prompt layers it composed by name and in composition
  order as one `layers` prompt-section entry, and a resume records the selection it now runs with.
- `agent-loop`: the composed prompt is the base plus a mode overlay, off by default and selected by
  the `printOverlay` row, the 1,000-token budget covers base plus layers, and interactive composition
  is byte-for-byte unchanged.
- `agent-config`: the `printOverlay` boolean setting: off by default, user scope only so a user row
  turns the layer on and a project row is ignored with a warning, and documented in the generated
  settings reference.
- `agent-tools`: the `todo` tool and the ask tool are registered in the frontends that have a
  person, not in a `-p` run.
- `web-tools`: a mode that withholds the local web tools (print mode) declares neither the local
  tool nor the provider's built-in search, and an `ask`-policy print run never sees a web call to
  decline because the tools are not offered.
- `doctor`: the tools a print run is offered exclude `ask_user`, `todo`, `web_search` and
  `web_fetch`.

## Impact

- `src/Lunate.Coding/SystemPrompt/SystemPrompt.cs` — the composition seam, the `print` section and
  the layer record.
- `src/Lunate.Coding/Settings/SettingsStore.cs`, `SettingsStore.PrintOverlay.cs`,
  `SettingsStore.Project*.cs` and
  `settings-schema.json` — the `printOverlay` row, off by default and user scope only (a project row
  is ignored with a warning).
- `src/Lunate.Coding/Tools/HarnessFactory.cs` — the factory withholds the mode's excluded tools for
  the main registry and the workspace (subagent) factory alike.
- `src/Lunate.Coding/Print/PrintMode.cs` — no `ask_user` registration, the overlays' tool set, and
  the mode's composition selected by the row.
- `src/Lunate.Coding/Commands/DoctorTools.cs` — the print-run tool list.
- `docs/print.md`, `docs/ci.md`, `docs/how-lunate-works.md`, `docs/settings.md` — what a `-p` run
  offers, where it stops, and the row that turns the section on.
- Tests: `SystemPromptTests`, `SystemPromptParityTests`, `PrintOverlayTests`, `PrintModeTests`,
  `PrintQuestionFallbackTests`, `PrintEventJsonTests`, `NativeWebSearchPrintModeTests`,
  `WebToolApprovalTests`, `DoctorCommandTests`, `OptionalToolRegistrationTests`,
  `PrintOverlaySettingTests` and `SettingsSchemaTests`, plus `PrintLayerRecordTests` and the
  `SkillsPrintModeTests` section order — the layer record.
- No public API change (the mode-aware composer overload, the layer record helper and the settings
  property are internal), no new NuGet package and no session-format change: the layer record rides
  the existing prompt-section entry, so the schema and the golden files are unchanged.
- The card's measured outcome is its `## Maintainer steps`: the paired SWE-bench comparison runs
  after merge, on Wall-E, with the layer enabled in its own mode. It is not a merge gate (#1110
  decisions 1–3).
