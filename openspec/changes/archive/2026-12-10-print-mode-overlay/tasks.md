## 1. Tests first

- [x] 1.1 `SystemPromptTests`: a print composition is the base with the `print` overlay appended
      after the `AGENTS.md` block; an interactive composition is exactly today's base; the budget
      holds for base plus overlay; a replacement directive replaces the overlay too.
- [x] 1.2 `SystemPromptParityTests`: interactive and ACP still send one identical message; print sends
      the base plus overlay, and its prompt names no withheld tool.
- [x] 1.3 `PrintModeTests`: a print run declares none of `ask_user`, `todo`, `web_search`,
      `web_fetch`; a scripted call to `todo` is the unknown-tool result and the run still exits 0
      with only the answer on stdout; `--tools read,web_search` is a usage error naming it.
- [x] 1.4 `PrintQuestionFallbackTests`: the print run offers no question tool, reads no stdin and
      proposes no question decision.
- [x] 1.5 `NativeWebSearchPrintModeTests`: with `tools.nativeSearch` on and a declaring model, a print
      run declares neither the native search nor the local function — the harness gates the native
      declaration on the local tool being registered, not only selected.
- [x] 1.6 `DoctorCommandTests`: the print-path tool table matches the print composition and carries
      none of the four withheld names.
- [x] 1.7 `PrintOverlayTests`: the withheld table is the four names plus every `web_` name; the
      section states the unattended run and the stop; a `web_`-named source tool is withheld from a
      print composition and offered to an interactive one.

## 2. The mode layer

- [x] 2.1 Add `src/Lunate.Coding/SystemPrompt/print.md` and embed it in `Lunate.Coding.csproj`.
- [x] 2.2 Add `PrintOverlay` (section text, withheld names, `Withholds`) and `PromptMode`.
- [x] 2.3 Add the internal mode-aware `SystemPrompt.Compose` overloads; interactive and ACP pass the
      interactive mode (unchanged entry points), print passes print.

## 3. The narrowed tool set

- [x] 3.1 Give `HarnessFactory.CreateTools` and `CreateWorkspaceTools` an optional withholding
      predicate, applied to the composed registry, the extension tools and the inherited tools.
- [x] 3.2 `PrintMode`: do not register `AskUserTool`; filter extension and MCP tools and the inherited
      list with the predicate; pass it to the workspace factory.
- [x] 3.3 Gate the provider-native web search on the local tool being registered, so withholding the
      tool withholds the declaration that would replace it.
- [x] 3.4 `DoctorTools`: build the print-path list without the withheld names and without
      `ask_user`.

## 4. Docs and gates

- [x] 4.1 `docs/print.md`: what a headless run is offered, the approval table without web calls, and
      where it stops.
- [x] 4.2 `docs/how-lunate-works.md`, `docs/security.md`, `docs/ci.md`: the mode layer, the withheld
      tools and the stop.
- [x] 4.3 Run the touched test classes, `openspec validate print-mode-overlay --strict`,
      `dotnet csharpier check .` and the prose gate.
- [x] 4.4 Add `changes/1136.md`, then archive the change as the last commit.

## 5. The rework's selection (review on #1136)

- [x] 5.1 `PrintOverlaySettingTests`: the row is off by default, `true` resolves, a non-boolean value
      is refused by its key, a project settings file cannot carry it, and the setting adds no public
      member.
- [x] 5.2 `SystemPromptTests`: an overlay-off print composition is the public base byte for byte, an
      interactive composition ignores the row, and the overlay-on composition appends the section.
- [x] 5.3 `SystemPromptParityTests` and `PrintModeTests`: a print run composes the overlay only when
      the row selects it, and the withheld tool set needs no row.
- [x] 5.4 `printOverlay` in `settings-schema.json` and the store, `docs/settings.md` regenerated, and
      `docs/print.md`, `docs/ci.md` and `docs/how-lunate-works.md` name the row.
- [x] 5.5 The `agent-config` delta for the row, the selection carried in the `agent-loop` and
      `print-mode` deltas, `openspec validate print-mode-overlay --strict`, and the re-archive as the
      last commit.

## 6. The rework's layer record (review on #1136)

- [x] 6.1 `PrintLayerRecordTests`: a print run with the row on records `base` then `print`, with the
      row off records `base`, a resume whose row changed appends the new selection without a
      duplicate, and a replacement `--system-prompt` records the `system` directive and no layer.
- [x] 6.2 `SystemPrompt.Layers`/`RecordLayers` name the layers in composition order and write them as
      one `layers` prompt-section entry; `PrintMode` records them once per harness build beside the
      skills index, so the session format is unchanged.
- [x] 6.3 `SkillsPrintModeTests` section order carries the layer record, and `docs/print.md` says the
      session records the layers it ran with.
- [x] 6.4 The `agent-sessions` delta for the record, `openspec validate --all --strict`, the
      changelog line, and the re-archive as the last commit.

## 7. The rework's #1137 coordination (review on #1136)

- [x] 7.1 Move the mode-overlay contract and its scenarios into their own `agent-loop` requirement,
      `Mode overlays`, so #1137's replacement of `System prompt and project instructions` cannot
      drop it, and record the cross-PR coordination in `design.md`.
- [x] 7.2 `openspec validate --all --strict`, then re-archive as the last commit.

## 8. The rework's project scope (review on #1136)

- [x] 8.1 `PrintOverlaySettingTests`: a project settings row turns the layer on, never turns the
      user's selection off, and a non-boolean project row is refused by its key.
- [x] 8.2 `PrintModeTests`: a project settings row selects the overlay for a `-p` run and the
      session records `base` then `print`; a non-boolean project row stops the run.
- [x] 8.3 `SettingsStore.ResolvePrintOverlay`, the project merge and the scope allow-list accept the
      row in both scopes; `settings-schema.json` and the generated `docs/settings.md` carry
      `user, project`.
- [x] 8.4 `docs/print.md`, `docs/ci.md` and `docs/settings.md` name both scopes, `changes/1136.md`
      records the selection, and the re-archive lands as the last commit.

## 9. The rework's user-only switch (review on #1136)

- [x] 9.1 `PrintOverlaySettingTests`: a project settings row does not select the layer, does not
      change the user's selection, and a non-boolean project row is ignored rather than refused.
- [x] 9.2 `PrintModeTests`: a project row alone leaves the composition the base byte for byte, with
      one warning naming the key and the session recording `base`; a user row on beside a
      non-boolean project row keeps the overlay and warns instead of stopping the run.
- [x] 9.3 `SettingsStore.ResolvePrintOverlay` returns the user selection plus the ignored row's
      warning; the project merge no longer carries the row, the project parser skips it in project
      scope, and `settings-schema.json` (with the generated `docs/settings.md`) marks it `user` only.
- [x] 9.4 `SettingsSchemaTests`: the project sink no longer resolves the row, and the user-only
      refusal probe names `printOverlay` as the one ignored-not-refused exception.
- [x] 9.5 `agent-config` and `agent-loop` deltas state the user-only switch and the warning;
      `docs/print.md`, `docs/ci.md` and `docs/how-lunate-works.md` match.
- [x] 9.6 `changes/1136.md` records the user-only switch, `openspec validate --all --strict`, and
      the re-archive lands as the last commit.
- [x] 9.7 `PrintModeTests`: a user row beside a project `false` keeps the selection, and the
      ignored row is a startup warning in the `--json` stream as well as on stderr.

## 10. The rework's inert project value (review on #1136)

- [x] 10.1 `PrintOverlaySettingTests`: a project `printOverlay` value holding an object with a
      provider-looking nested key (`kind`), any other object, or an array resolves through
      `ResolveWithProject` without refusal and leaves the layer off.
- [x] 10.2 `SettingsStore.ValidateProjectScope` skips the whole `printOverlay` value instead of
      sending it through the recursive provider-key scan, so the project row is inert whatever its
      JSON value holds, as the synced `agent-config` requirement states.
- [x] 10.3 `openspec validate --all --strict`, the re-archive as the last commit.
