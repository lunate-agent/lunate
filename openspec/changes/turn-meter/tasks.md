## 1. The meter value in Lunate.Agent

- [ ] 1.1 Add `TurnMeter` (steps used, step ceiling, spend, elapsed) with `StepsRemaining`, the five-token template renderer, and the culture-invariant `{spend}`/`{elapsed}` formats; add it and `TurnMeterOptions` to `PublicAPI.Unshipped.txt`.
- [ ] 1.2 Add `AgentHarnessOptions.Meter` (`TurnMeterOptions` with the text template and the observe callback); a null value is the disabled meter.
- [ ] 1.3 Track the run's priced spend beside the session spend the cost limit uses, and reset it per run.
- [ ] 1.4 Compose the meter in the request path and append it as one transient trailing user message; keep it out of history, the session and the system message, and call the observer with the same text.

## 2. Settings and overlay resolution in Lunate.Coding

- [ ] 2.1 Add `meter.enabled` and `meter.text` to `AgentSettings`, `SettingsStore` (parse, validate the placeholders and the non-empty text) and `settings-schema.json`.
- [ ] 2.2 Add the meter overlay table and `MeterSettings.Resolve` (base, class, mode, user) with the shipped `interactive`/`print` rows.
- [ ] 2.3 Wire the resolved meter into the interactive session (with the observer into `StatusFooterModel.Meter`), print mode and ACP mode.

## 3. The TUI segment

- [ ] 3.1 Add `StatusFooterModel.Meter` and the footer segment after the cost segment, in the drop order after cost; no segment when absent.

## 4. Tests

- [ ] 4.1 Harness: the meter on the first and second request, the prefix unchanged, the transient message absent from history and session, disabled adds nothing, unpriced spend, sub-cent spend, the subagent spend sum, culture invariance and elapsed formats.
- [ ] 4.2 Settings: defaults, the overlay rows switching it off and changing the text, the user value winning, independent enabled/text, an unknown placeholder refused with the accepted set, empty text refused, project scope refused.
- [ ] 4.3 Footer: the segment after cost verbatim, absent when disabled, and the updated narrow-width drop order.
- [ ] 4.4 Session wiring: the interactive session hands the harness's meter string to the footer.

## 5. Documentation

- [ ] 5.1 `docs/settings.md` (regenerated region plus any prose), `docs/usage.md` for the on-screen segment.
- [ ] 5.2 Correct ADR-0048's Context sentence in decision 7's words.

## 6. Release note, verification, archive

- [ ] 6.1 Add `changes/<pull-request-number>.md`.
- [ ] 6.2 CSharpier, the touched Release builds, the named test classes, `openspec validate turn-meter --strict`.
- [ ] 6.3 Sync the delta specs and archive as the last commit.
