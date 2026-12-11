## 1. The meter value in Lunate.Agent

- [x] 1.1 Add `TurnMeter` (steps used, step ceiling, spend, elapsed) with `StepsRemaining`, the five-token template renderer, and the culture-invariant `{spend}`/`{elapsed}` formats; add it and `TurnMeterOptions` to `PublicAPI.Unshipped.txt`.
- [x] 1.2 Add `AgentHarnessOptions.Meter` (`TurnMeterOptions` with the text template and the observe callback); a null value is the disabled meter.
- [x] 1.3 Track the run's priced spend beside the session spend the cost limit uses, and reset it per run.
- [x] 1.4 Compose the meter in the request path and append it as one transient trailing user message; keep it out of history, the session and the system message, and call the observer with the same text.

## 2. Settings and overlay resolution in Lunate.Coding

- [x] 2.1 Add `meter.enabled` and `meter.text` to `AgentSettings`, `SettingsStore` (parse, validate the placeholders and the non-empty text) and `settings-schema.json`.
- [x] 2.2 Add the meter overlay table and `MeterSettings.Resolve` (base, class, mode, user) with the shipped `interactive`/`print` rows.
- [x] 2.3 Wire the resolved meter into the interactive session (with the observer into `StatusFooterModel.Meter`), print mode and ACP mode.
- [x] 2.4 Add the person's overlay rows: `meter.overlays` (a layer name to `class`/`mode` and the `enabled`/`text` it changes), validated at load and composed after the shipped table and the plain keys, so production configuration can switch the meter and change its text by class or mode.
- [x] 2.5 Add `meter.overlays.<id>.class`, `.enabled`, `.mode` and `.text` to `settings-schema.json` and regenerate `docs/settings.md`; document the rows in `docs/usage.md`.
- [x] 2.6 Accept the meter at the project scope, because ADR-0048 decision 2 lists whether it runs among a layer's effects: mark every meter key `user, project` in `settings-schema.json`, allow `meter` in the project allowlist, merge the project's `enabled`/`text` over the user's and compose the project's rows after the user's, and document the scope.

## 3. The TUI segment

- [x] 3.1 Add `StatusFooterModel.Meter` and the footer segment after the cost segment, in the drop order after cost; no segment when absent.

## 4. Tests

- [x] 4.1 Harness: the meter on the first and second request, the prefix unchanged, the transient message absent from history and session, disabled adds nothing, unpriced spend, sub-cent spend, the subagent spend sum, culture invariance and elapsed formats.
- [x] 4.2 Settings: defaults, the overlay rows switching it off and changing the text, the user value winning, independent enabled/text, an unknown placeholder refused with the accepted set, empty text refused, the project scope carrying the meter with its fields replacing the user's, its rows composing after the user's and its text validated like the user's.
- [x] 4.3 Footer: the segment after cost verbatim, absent when disabled, and the updated narrow-width drop order.
- [x] 4.4 Session wiring: the interactive session hands the harness's meter string to the footer.
- [x] 4.5 Overlay rows from a settings file: a mode row changes the text the harness receives, a class row switches the meter off for its class, a row composes after the plain keys, file order decides, a lone brace stays literal, and each malformed row (unknown axis, an axis that names nothing, an empty change, an unknown key, a bad flag, a bad placeholder, an empty text) is refused naming its key; the settings row reaches the footer through the session and the print-mode request the model receives.

## 5. Documentation

- [x] 5.1 `docs/settings.md` (regenerated region plus any prose), `docs/usage.md` for the on-screen segment.
- [x] 5.2 Correct ADR-0048's Context sentence in decision 7's words.

## 6. Release note, verification, archive

- [x] 6.1 Add `changes/<pull-request-number>.md`.
- [x] 6.2 CSharpier, the touched Release builds, the named test classes, `openspec validate turn-meter --strict`.
- [x] 6.3 Sync the delta specs and archive as the last commit.

## 7. Rework: two layers, class selection, layer record

- [x] 7.1 Split the meter into an independent model-context layer (`meter.enabled`, default `false`) and TUI layer (`meter.footer`, default `true`); a footer-only meter observes without appending, and `TurnMeterOptions.AppendToRequest` carries the model layer.
- [x] 7.2 Update the settings parser, schema, project merge, docs and generated reference for `meter.footer`; update the delta specs to the corrected defaults.
- [x] 7.3 Add `profiles.<id>.promptClass` (`frontier`, `standard`, `small`, default `standard`) and resolve the run's class from the chat profile in `MeterSettings.ResolvePromptClass`, passing it at the interactive, print and ACP call sites.
- [x] 7.4 Record the contributing meter layers on the session as a `meter-layers` prompt-section entry (name, order, defaulted or chosen, model on/off), and print the latest record from `/session`.
- [x] 7.5 Tests: the two independent layers, a footer-only observer, the default-off request unchanged, a real print-mode run receiving its profile's class row, the profile class default, the session layer record and its `/session` print.
- [x] 7.6 Re-run CSharpier, the touched Release builds, the named test classes and `openspec validate turn-meter --strict`, then sync and re-archive as the last commit.

## 8. Rework: both layer states and the selected profile's class

- [x] 8.1 Record both resolved layer states on the session — the model-context layer and the TUI layer — and record an explicitly selected `meter.footer` as a contributing layer, so a footer-only configuration writes the record too.
- [x] 8.2 Resolve the meter class from the chat profile each frontend actually selected (`chat.Profile` in print and ACP, `chatModel.ProfileName` in the interactive session), not from `usages.chat`; align the `agent-config` delta with the selected-profile rule.
- [x] 8.3 Tests: the selected profile's class wins over the chat usage, a `/model` switch carries the class into the next request, and a footer-only configuration records both layers (unit, print-mode and interactive).

## 9. Rework: the defaulted footer is a recorded layer

- [x] 9.1 Record the shipped default-on TUI layer as a defaulted `meter.footer` layer in an interactive run, so a run that configured nothing still records the layer it ran with; a print run with no meter setting still records nothing, because it shows no footer.
- [x] 9.2 Update the `agent-sessions` delta requirement and scenarios, the proposal, the design and `changes/1134.md` to say the defaulted layer is recorded.
- [x] 9.3 Tests: an unconfigured interactive run records `meter.footer (defaulted)` with both final states, an unconfigured print run records nothing, and the existing record tests carry the defaulted footer in composition order.
