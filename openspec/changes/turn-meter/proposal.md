## Why

A run's step budget, spend and elapsed time are invisible to the model and to the person watching
until a limit stops it. #1094's framed arms show the cost: 12 arm-instances produced no patch at
all while spending every step of 21–50 in `read`/`grep`, because nothing told the model how many
steps it had left or what they were costing. Microsoft's Freehand harness puts that meter in front
of the model after every turn; Lunate has the numbers (the step ceiling, the turn's priced usage,
the run's monotonic clock) but never shows them.

## What Changes

- The harness composes a **turn meter** before every model request — steps used, steps remaining,
  the turn's spend and the run's elapsed time — and appends it to the request as one transient
  user-role context message. The message is never persisted: no history, session or golden-session
  change, and the cache-stable system prefix keeps its bytes.
- The TUI shows **the same meter string** as one status-footer segment, fed by the harness through a
  small observer seam, so a person reads exactly the numbers the model was given. It degrades in the
  footer's documented narrow-width order.
- **The meter has two independent layers.** `meter.footer` (default `true`) shows the segment to the
  person. `meter.enabled` (default `false`) puts the meter in the model's context: with it off the
  request is byte-for-byte the unmetered one, and a run may be configured to carry it through the
  user settings, the project settings or an overlay, so the eval can run it. The footer keeps
  showing the numbers while the model layer stays off.
- The **text is one setting**, `meter.text` (a template over `{steps}`, `{max}`, `{remaining}`,
  `{spend}`, `{elapsed}`; default
  `[meter] steps {steps}/{max} · {remaining} left · {spend} · {elapsed}`), rendered by both layers
  and resolved through a **meter-overlay table** in ADR-0048's composition order: the shipped
  default, then a class overlay, then a mode overlay, then the user's settings. A class or mode
  overlay can therefore switch the model layer and change its text. The shipped table carries the
  `interactive` and `print` rows (identical for now, because a differing mode text is a prompt
  change that owes #1110's measured comparison) and the prompt-composition card adds its rows to it;
  the user's own rows come from `meter.overlays` in the settings file, a layer name to the class or
  mode it applies to and the on/off and text it changes, so production configuration can switch the
  meter by class or mode without a release. Project settings may carry the same meter keys — whether
  the meter runs is a layer effect ADR-0048 decision 2 names — with the project's fields replacing
  the user's and its rows composing after the user's.
- The **run's class** is the `profiles.<id>.promptClass` (`frontier`, `standard` or `small`) of the
  chat profile the run selected — including a profile selected by `--model` or by `/model` —
  defaulting to `standard` as ADR-0048 decision 3 says, so a class overlay row applies to a real run
  rather than only to an injected table. The meter resolves it once, when the run is built; a routed
  selection changes the prompt's class layer per model call and not the meter's class.
- The session **records the meter layers it ran with**: each contributing layer by name, in
  composition order, defaulted or chosen, both layers' final on/off (the model-context layer and
  the TUI layer), riding the existing prompt-section entry under `meter-layers`. A shipped default
  that contributes is recorded as defaulted, so an unconfigured interactive run records its
  default-on footer layer; an explicitly set `meter.footer` is itself a recorded layer, so a
  footer-only run records it. `/session` prints the record without a model call. A print run with
  no meter setting records nothing, because it shows no footer and its model layer stays off, so an
  unmetered print session's entries stay as they were.
- An unpriced turn reads `unpriced`, never `$0`; a spend that is below `$0.0001` reads `<$0.0001`,
  the cost footer's existing formats.
- `adr/0048-prompt-overlays.md`'s Context sentence is corrected: decision 7 scopes the 1,000-token
  budget to Lunate's own text (base plus layers), with the `AGENTS.md` chain and the project notes
  substituted into the base and measured separately.

No session-format, protocol, `AgentEvent` or tool-contract change: the meter rides the request and a
host callback, not the event union.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-loop`: the request carries the turn meter before every model call, the meter's shape and
  culture-invariant formatting, that it is transient (not history, not the session, not the system
  prefix), and that it is absent when disabled.
- `tui`: the status footer gains the meter segment carrying the harness's own meter string, with
  its place in the narrow-width drop order.
- `agent-config`: the settings file gains the two independent meter layers (`meter.enabled`, default
  `false`, and `meter.footer`, default `true`), `meter.text`, the `meter.overlays` rows with their
  defaults, validation (unknown placeholder, empty text, an unknown class or mode, a row that names
  neither axis), the overlay resolution order, and their place at both the user and the project
  scope; a profile gains `promptClass` with `standard` as the default, and the run's class comes from
  the chat profile the run actually selected.
- `agent-sessions`: the meter layer record and its printing.

## Impact

- `src/Lunate.Agent/Loop/TurnMeter.cs` (new), `AgentHarnessOptions.cs`, `AgentHarness.cs`,
  `AgentHarness.Retries.cs`, `PublicAPI.Unshipped.txt`.
- `src/Lunate.Ai/Providers/FixtureFormat.cs`: the recording request digest leaves the marked
  transient meter message out, so a committed replay fixture survives the meter's text and on/off.
- `src/Lunate.Coding/Settings/SettingsStore*.cs`, `settings-schema.json`,
  `src/Lunate.Coding/Settings/MeterSettings.cs` (new), `Sessions/InteractiveSession.cs`,
  `Sessions/InteractiveSession.Events.cs`, `Print/PrintMode.cs`, `Acp/AcpMode.cs`,
  `src/Lunate.Tui/Interaction/StatusFooter.cs`, `StatusFooterRenderer.cs`.
- Docs: `docs/settings.md` (generated region), `docs/json-events.md` is untouched, `docs/usage.md`
  or `docs/how-lunate-works.md` for the on-screen segment, `adr/0048-prompt-overlays.md` (the
  Context correction), `changes/<pr>.md`.
- Tests: `Lunate.Agent.Tests` (request composition, template), `Lunate.Tui.Tests` (footer segment),
  `Lunate.Coding.Tests` (settings parse/validation, overlay resolution, session wiring).
- The card's measured outcome (the 12 no-patch arm-instances of #1094 must drop) is a SWE-bench run
  of the framed arm with the meter on, against those committed rows; see the design's measurement
  section for the command and the committed baseline.
