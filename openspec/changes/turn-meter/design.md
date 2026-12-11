## Context

The harness already owns every number the meter needs. `ExecuteRunAsync` counts the run's model calls
against `AgentHarnessOptions.MaxSteps`, `AccumulateUsage` prices each usage through `AddSpend` into the
run's spend, and `RunAsync` pins a monotonic start timestamp that `Elapsed` reads. None of it reaches
the model, and the status footer shows only the session's token total and the turn's cost.

The pieces the meter must not disturb are fixed by existing specs: the system message's bytes carry
the prompt cache (ADR-0048's consequences pin a cache-stable prefix), the session format is golden-
tested, and `AgentEvent` is a closed union over its case records (ADR-0043) that the JSON event
stream, the remote wire and the sequence validator all enumerate. The meter therefore rides neither
the system message nor a new event.

```text
container: Lunate CLI
  +-------------------------- Lunate.Coding ---------------------------+
  | SettingsStore  -- meter.enabled / meter.text -->  MeterSettings     |
  |   (user and project settings)                     |  resolve(base,   |
  |                                                   |  class, mode,   |
  |                                                   |  settings)      |
  |                                                   v                |
  | InteractiveSession ---- AgentHarnessOptions.Meter (text, observe)   |
  | PrintMode / AcpMode  --'                                            |
  +---------------------------------|-----------------------------------+
                                    v
  +-------------------------- Lunate.Agent ----------------------------+
  | AgentHarness.StreamModelAsync                                       |
  |   TurnMeter(steps used, max, spend, elapsed).Format(text)           |
  |     -> request: [system] [history ...] [meter (user role, transient)]|
  |     -> MeterOptions.Observe(text) ------> host (TUI footer)          |
  +---------------------------------------------------------------------+
                                    |
  +-------------------------- Lunate.Tui ------------------------------+
  | StatusFooterModel.Meter (string) -> StatusFooterRenderer segment    |
  +---------------------------------------------------------------------+
```

## Goals / Non-Goals

**Goals:**

- The model sees steps used/remaining, the turn's spend and the run's elapsed time on every model
  request of a run whose model-context layer is on.
- The person watching sees the identical string in the footer, not a second computation, and the
  footer layer is on by default.
- The two layers are independent settings: the model layer defaults off, so the eval can run it
  explicitly and an unconfigured request keeps its bytes; the footer layer defaults on.
- The meter's on/off and text are settings, resolved through the overlay table so a class or mode
  overlay controls them — the user's own rows from `meter.overlays`, the project file's rows, as
  well as the shipped table — and the shipped default never changes the session format or the
  prefix.
- The session records the meter layers it ran with and prints them without a model call.

**Non-Goals:**

- No `AgentEvent` case, no JSON-event field, no remote-wire change, no new session entry type: the
  layer record rides the existing prompt-section entry.
- No shipped class overlay and no shipped mode overlay that differs from the default: a differing
  text is a prompt change that owes #1110's paired measurement (ADR-0048 decision 6). This card
  ships the table and the resolution order, and the person's own rows supply the differences now;
  the prompt-composition card fills the shipped rows.
- No prompt text layer composition: `profiles.<id>.promptClass` is added here so a class meter row
  can match a real run, not to compose a class prompt. That composition stays with the layer card.
- No eval arm definition change: the `framed` arm in `eval/swebench/run.json` runs the product
  default; the model meter is selected in the eval's settings, because it is off by default.

## Decisions

- **A transient trailing user message, not a prompt section.** `BuildRequestAsync` appends
  `new ChatMessage(ChatRole.User, meterText)` after the hydrated history and never calls
  `AppendHistoryMessage` for it. The alternative — replacing or extending the system message each
  turn — moves the cached prefix on every step, contradicts ADR-0048's cache-stability consequence,
  and would need a session prompt-section record. The transient copy keeps `_historyUtf8`, the
  request digest fixtures and every golden session unchanged.
- **Steps used means completed model calls.** At the first request the meter reads `0/50 · 50 left`;
  at the request after one call it reads `1/50 · 49 left`. This is the number the host can also
  derive (one usage record per completed call), and "remaining" includes the call about to run, so
  a model at `49/50 · 1 left` knows the next call is its last. The alternative (counting the
  in-flight call as used) would say "0 left" only after the ceiling already stopped it.
- **Spend is the run's spend, not the session's.** The footer's cost segment already means the
  current turn, and a meter that opened a new task quoting the session's cumulative spend (which is
  the cost-limit number, seeded from the session file) would read as already spent. `AddSpend`
  returns the priced amount and the run path adds it to a per-run counter; `SeedSpend` ignores the
  return, so a resume keeps the limit's accounting and starts the meter at zero. An unpriced usage
  marks the run's meter spend unknown (`unpriced`) and a priced sum below `$0.0001` renders through
  `CostCalculator.Format` as `<$0.0001` — the footer's own rules.
- **The two layers are independent, and the model layer is off by default.** `MeterResolution`
  carries `ModelEnabled` and `FooterEnabled`; `TurnMeterOptions.AppendToRequest` says whether the
  request carries the message, and `Observe` feeds the footer. The card's decision 2 makes the
  split explicit: the TUI layer may ship on (it is, by default), while the model layer ships off so
  an unconfigured request is byte-for-byte the unmetered one and an eval opts in with
  `meter.enabled: true`. A footer-only meter still renders and observes; it appends nothing. The
  alternative — one `enabled` switch — is exactly what the first review sent back: it could not
  show the numbers to the person while leaving the model's bytes alone.
- **The TUI is fed the string, not the numbers.** `AgentHarnessOptions.Meter` carries an
  `Action<string>? Observe`; the harness calls it with the exact rendered text it rendered, and
  the interactive session stores it for `StatusFooterModel.Meter`. A second formatter in the TUI
  could drift from the model's text (different spend rounding, a stale step count), and a new event
  would change the closed contract. The observer is display-only: queueing it through the session's
  event pump is not needed because the footer is painted from `UpdateStatus`.
- **Plain `string.Replace` over a formatting engine.** The prompt composer already substitutes
  tokens this way so braces in user text never throw; the unmetered placeholders a user leaves in
  the template are refused at settings load, so the render path cannot silently misformat.
- **The meter is transient for the recording digest too.** `FixtureFormat` hashes a request's
  messages, model id and tool names; the harness marks the meter message with
  `FixtureFormat.TransientContextMarker` and the digest skips a message carrying it. Without that,
  every request of the keyless replay seam differs from a fixture recorded before the meter
  existed, and — because `meter.text` is a user setting — any template change would invalidate a
  recording. The meter is display context, not conversation: history, session and system prefix
  keep their bytes, and a recording made with the meter on or off replays under either.
- **The person's rows are settings, not a test seam.** `meter.overlays` maps a layer name to a row
  naming `class`, `mode` or both and the `enabled`/`text` fields it changes, and `Resolve` applies
  the shipped table, then `meter.enabled`/`meter.text`, then the person's rows in file order. The
  alternatives were shipping a differing class or mode row here — a prompt change owing decision 6's
  measured comparison, and the print-mode text is #1110's — or leaving the resolver's only
  non-shipped rows test-injected, where nothing a person configures can switch the meter by class or
  mode, which is what the card asks for. A row's axes are validated against `frontier`/`standard`/
  `small` and `interactive`/`print`, so a typo is refused at load instead of silently never
  applying; a row that names neither axis, or changes neither field, is refused too, because the
  plain keys already say what every run gets. The row composes after the plain keys so a narrower
  correction wins, mirroring the ADR's rule that a user layer composes after the shipped ones. A
  mode row is live in every build; a class row applies as soon as the layer composer resolves
  `promptClass`, which this card resolves from the chat profile the run selected, with `standard`
  as the default.
- **Overlay order is ADR-0048's: base, class, mode, user, project.** `MeterSettings.Resolve` starts
  from the shipped default and applies each matching shipped row, then the user's settings, then the
  project's — the ADR's decision 4 rule that a user or project layer composes after the shipped
  layers so a correction wins. A row names only the fields it changes. The shipped table carries the
  `interactive` and `print` rows with the same values, which is why no measurement is owed here; the
  mode/class rows that differ arrive with their measured card.
- **The meter is a project-scope setting, because it is a layer effect.** ADR-0048 decision 2 lists
  "whether the meter runs" among what a layer may change, and decision 4 lets a user *or project*
  layer compose after the shipped ones; a user-only meter would contradict that accepted record. So
  `meter` joins the project settings allowlist and `MergeProject` composes it: the project's
  `enabled`/`text` replace the user's for the field each names, and the project's overlay rows are
  appended after the user's rows, so a project row corrects the user's default for the class or mode
  it names. `settings-schema.json` marks every meter key `user, project`, the schema/scope agreement
  test carries them through the project probe, and `docs/settings.md` is regenerated. Nothing else
  about the field rules changes: a project can still not define a provider or credential, and the
  meter stays display and context only.

- **The run's class comes from the chat profile the run selected.** `profiles.<id>.promptClass`
  joins the profile schema (ADR-0048 decision 3), and `MeterSettings.ResolvePromptClass` reads the
  profile the frontend actually selected for the run — the one resolved from `usages.chat`, `--model`
  or an interactive `/model` — defaulting to `standard` for the profile that names none. Every
  frontend passes that selected profile's name, never a usage read beside it, so a run built on
  another profile does not take the configured chat usage's class. A routing decision selects the
  prompt's class layer per model call and does not re-resolve the meter the run was built with; the
  meter is resolved once so the footer, the request layer and the session record agree on one text.
  The alternative was to leave the class axis test-only until the layer composer lands, which the
  first review correctly refused: production configuration could not switch the meter by class.
- **The layer record rides the prompt-section entry.** The session appends a `meter-layers`
  prompt-section entry whose text names each contributing layer in order, marks it defaulted or
  chosen, and states both layers' final on/off — the model-context layer and the TUI layer. A
  shipped default that contributes is one of those layers: the TUI layer is on by default, so an
  interactive run with no meter setting still records `meter.footer` as defaulted, because a run
  that shows the meter did run with that layer (ADR-0048 decision 5). An explicitly set
  `meter.footer` is a layer of its own, so a footer-only run records it and its resolved state. No
  new entry type, no version bump, and the per-turn meter text and numbers never enter the session.
  A print run with no meter setting records nothing: it has no footer to show and its model layer
  stays off, so no layer ran and golden sessions and unmetered print session bytes are untouched.
  `/session` prints the latest record without a model call; ADR-0048 decision 5 leaves the layer
  text out of the record and has a resume recompose and record again.

## Measurement

The card's measured outcome — #1094's 12 no-patch arm-instances must drop — is a SWE-bench run, not a
unit test. The committed rows of `eval/swebench/runs/framed-arms-1094` are the baseline, and the
model meter is selected explicitly (`meter.enabled: true` in the eval's settings) because it is
off by default, so the same pinned definition measures it:

The run's settings must select the model layer, because it is off by default:

```json
{ "schemaVersion": 2, "meter": { "enabled": true } }
```

```bash
dotnet publish src/Lunate.Coding -c Release -r linux-x64 --self-contained true \
  -p:PublishSingleFile=true -o artifacts/linux-x64
python3 scripts/eval/swebench.py \
  --lunate-bin artifacts/linux-x64/lunate \
  --model opencode-go/deepseek-v4.1-flash \
  --framing eval/swebench/framings/swebench-task-template.md \
  --max-cost 3 --max-time 1800 --evaluate always \
  --output-dir eval/swebench/runs/turn-meter
```

Read the result the way #1094 was read: the number of instances whose `predictions.jsonl` carries an
empty `model_patch`, and the step distribution of the instances that stopped at the 50-step ceiling,
against the card's 12 and the committed `framed` rows. This needs a reachable container engine,
`python3 -m pip install swebench`, a provider credential and roughly $3 of spend. Neither rework
session could run it: the sandbox has no container engine (its `docker` is podman with no machine,
and creating one is refused) and the `swebench` package is not installed, so the run is undelivered
in this pull request and the command above is the one that produces it. What the run has to show is
the card's number: fewer than #1094's 12 arm-instances whose patch is empty, with the step
distribution of the instances that stop at the 50-step ceiling read against the committed `framed`
rows. The `-p` arm reads the same two numbers under the print-mode overlay.
