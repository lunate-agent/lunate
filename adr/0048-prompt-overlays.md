# ADR-0048: The prompt is a minimal base plus layers, chosen per model class and mode

- Status: accepted — 2026-12-08 (records the maintainer decision on #1108, per issue #1126)
- Date: 2026-12-09
- Refs: #1108 (the decision), #1126 (this record), #1094 (the framed arms and the doc-search eval the
  ship gate runs on), #1109 (the meter), #1110 (the `-p` mode overlay), #1111 (the locator)

## Context

Lunate composes one embedded `system-prompt.md` into the system message: identity, the model-facing
tools by name, the working rules, the `AGENTS.md` chain and the project notes. The 1,000-token
budget covers Lunate's own text only — the base plus every layer composed onto it — and not the
`AGENTS.md` chain or the project notes, which are substituted into the base template and measured
separately (decision 7). Every model and every mode gets those same bytes. That was right while the
prompt was small and unmeasured, and it is now a compromise on two axes it cannot serve at once.

The first axis is the model. A frontier model does not need the process rule set that a small model
does, and paying for it costs tokens and attention on every turn; a small model without that text
fails on work it could do. Microsoft Freehand states the trade-off in its own prompt design: minimal
for frontier models, and smaller models need more. Lunate today writes one middle prompt that is too
much for one end and too little for the other.

The second axis is the mode. `-p` has nobody to approve a tool call and no interactive affordances,
so the tool set and the step and meter shape differ from an interactive session — differences that
today live in flags and settings rather than in the prompt that describes them to the model.

Two measurements make this a decision rather than an opinion. #1094 added the framed SWE-bench arms
so the gap to mini-swe-agent can be read as the framing rather than the step limit: `framed` and
`framed-minimal` are the same harness with a committed task template around the issue, and the
comparison is read against an unframed control from the same run, with the framing and the tool
selection recorded beside every row. The doc-search eval measures whether a prompt hint changes what
an agent finds in prose, and its `tool-off-grep-hint` arm is the control that makes a hinted arm's win
attributable. Prompt text is a measurable variable in this repository now, so it belongs in the
product rather than only in eval definitions.

The maintainer settled the direction on #1108: the prompt becomes a minimal base plus overlays, one
per class and one per mode, chosen from the model and the mode and recordable in the session.

## Decision

1. **The prompt composes from a minimal base and up to three layers, in a fixed order.** The base is
   the embedded template that exists today, shrunk to what every class and mode needs. On top of it,
   in order: the **class overlay** (`frontier`, `standard`, `small`), the optional **model-family
   tweak**, and the **mode overlay** (`interactive`, `print`). Composition is deterministic, happens
   once per harness build, and concatenates sections in that order. The `AGENTS.md` chain and the
   project notes keep exactly the place they have now (substituted into the base template), and the
   `--system-prompt` / `--append-system-prompt` directives are applied after every layer, unchanged:
   a replacement still replaces the whole composed prompt, an append still appends last.
2. **A layer may change three things: prompt text, the model-facing tool set, and limits.** Text is
   added or replaced as a whole section — never a token rewrite, so a layer stays readable beside the
   base. The tool set may be narrowed (a layer removes tools the mode offers), never widened beyond
   what the mode offers. Limits are the step ceiling and whether the meter runs. **A shipped layer may
   set the step ceiling in either direction** — a raise is a change like any other and goes through the
   same ship gate — while **a user or project layer may only lower it**, never raise it. A layer shall
   not change the approval tier, the tool contract, the provider, the session format or the usage
   accounting: those are not prompt concerns, and a layer that needs one is a different change.
3. **Selection: `promptClass` on the profile, defaults per known model family, overridable at both
   scopes.** The profile gains `promptClass`, one of `frontier`, `standard` and `small`. A known model
   family carries the default class and, optionally, the family tweak; an unknown model gets
   `standard` and no tweak, and the layer report says `default` beside it so the fallback is visible
   rather than silent. The family tweak follows the **model id**, not the provider entry: two profiles
   on one provider get different tweaks when they name different models, and a custom
   OpenAI-compatible entry that serves a known family's model id gets that family's tweak. User
   settings and the project may override both, following the existing scope rule — a project profile
   may set them over an existing provider and may lower a limit, and may still not define a provider.
   The mode overlay is chosen by the mode a run is launched in, never by settings: a setting that
   switched it would make the prompt describe a mode the run is not in.
4. **Source: shipped layers travel in the binary; users add theirs through settings or the project;
   nothing is fetched at runtime.** The base and the shipped overlays are embedded resources, so they
   change with a release and never between two runs of one binary. A user or project layer composes
   after the shipped layers, so a user correcting a shipped phrasing wins. No prompt, layer or
   fragment is downloaded or refreshed from a remote repository at session start or during a run:
   there is no remote prompt store, and an air-gapped or offline run composes the same prompt as an
   online one.
5. **The session records the layers it ran with, and can print them.** Each layer that contributed is
   recorded by name and in composition order. The record rides the existing prompt-section entry
   (and, for a tool-set or limit effect, the existing tools entry), so no session-format version bump
   is needed for it. A session can print its layers — name, order and whether each was defaulted or
   chosen — without a model call. A layer is instruction, not history: the record says what a run
   composed, but a resume recomposes from the current binary and records the layers it now runs with
   rather than replaying a stored layer text, unlike the `--system-prompt` directive, whose recorded
   section does replay. **This card records that requirement; it implements none of it.**
6. **A shipped overlay must beat the base prompt for its class, on both a prose set and a code
   sample.** An overlay ships only with a committed measurement in which it beat the base for its own
   class on the doc-search set (`eval/doc-search`, the prose question set) **and** on a SWE-bench
   sample (`eval/swebench`, the framed arms). Each class names a **reference model** in the eval config,
   and the comparison runs on it. The comparison is **paired** — the same instances (or questions), the
   same model, one cost cap, and the layer as the only difference between the arms. The overlay ships
   only if it **resolves at least 3 more** doc-search questions or SWE-bench instances than base, **with
   no more than 1 that base resolved and the overlay lost**. The gate applies to **every shipped layer**
   — class overlays, family tweaks and mode overlays alike — and a mode overlay is measured **in its own
   mode**: the `-p` overlay is judged on the SWE-bench sample run in `-p`. A layer that does not beat
   base does not ship, and one that later stops beating it is removed rather than kept for taste. The
   repository already has both harnesses, and the rule that a benchmark framing is a committed file; the
   gate is what they are for.
7. **Overlays are paid for out of the existing prompt budget, not out of a bigger one.** The
   1,000-token budget covers **Lunate's own text only** — the base plus every layer composed onto it —
   and **not** the `AGENTS.md` chain or the project notes, which are substituted into the base template
   and measured as they are today. Text every class needs belongs in the base; text one class needs
   belongs in that overlay; a layer that cannot fit is text the base has not given up yet. Growing the
   ceiling is a separate decision with its own evidence.

## Prior art

- **OpenCode** writes a prompt per provider family. That is the right instinct — the model is the
  variable — and the wrong axis for Lunate: a provider is not a tier, and two models on one provider
  differ more than one model on two providers. Lunate keeps the family as the *tweak* layer and puts
  the class first.
- **Aider** exposes per-model `lazy` and `overeager` settings: behaviour knobs keyed by the model id,
  not by the provider. The family tweak is that idea — chosen from the model id, defaulted rather than
  required — with the class overlay carrying the mechanical process rules Aider leaves out.
- **Microsoft Freehand** keeps its prompt minimal for frontier models and says plainly that smaller
  models need more. That is the asymmetry the class overlay exists to encode, and the reason the base
  stays minimal instead of growing text for the weakest model in the catalogue.

## Consequences

- A profile on a known model family gets its class and tweak with no configuration, and a default
  session stops paying frontier-model process text. An unknown model is `standard` and says so.
- Two models on one provider now get different prompts, and a provider-level prompt becomes impossible
  by construction. That is the decision, not a gap; the family tweak is where a provider-shaped
  difference goes.
- Cache-stable prompt prefixes hold as long as the layers resolve once per build: consecutive turns
  of one harness send identical system bytes, and a class or model change recomposes exactly as
  `/model` already does. The Anthropic cache breakpoints do not move.
- The size budget makes a class overlay compete for the base's text. The `small` overlay will be the
  longest and the most expensive to justify, which is where the ship gate earns its keep.
- Every prompt edit becomes a measured change: two comparison runs per shipped overlay. A cheap prompt
  tweak is no longer a free change, which is the point: #1094's framed arms and the doc-search eval
  exist because the text around a task is worth measuring before it ships.
- A user layer is configuration, not code: it can change text and narrow tools, cannot define a
  provider or a credential, and is not trusted like an extension.
- Nothing changes until an implementing card lands: this record changes no bytes. The three cards that
  wait on it are the meter (#1109), the `-p` mode overlay (#1110) and the locator (#1111).
- The implementing cards owe spec deltas, not only code: `agent-loop`'s composed-prompt requirement
  (base plus layers, and that the budget covers Lunate's own text only), `agent-config` for
  `promptClass` in the settings schema and the settings reference, and `agent-sessions` for the layer
  record and its printing.

## Alternatives rejected

- **Keep one prompt for every model and mode.** It is what ships today, and it is why a frontier model
  reads process rules it ignores while a small model still lacks the ones it needs.
- **One prompt per provider, as OpenCode does.** The provider is not the tier: the class changes how
  much process a model needs, and a provider is a wire and a credential, not a capability class.
- **One hand-maintained prompt per model id.** Every catalogue addition would need a prompt, and the
  copies would drift apart with nothing measuring them.
- **Fetching prompts or layers from a remote repository at runtime.** It makes a run's bytes depend on
  when it ran, breaks offline and air-gapped use, and turns a release into a prompt push nobody
  reviewed with the binary.
- **A forkable prompt file a user edits in place of the template.** It moves the base out of the
  binary, so the ship gate measures a file the user may have replaced, and it makes a prompt edit a
  local change with no release, no review and no measurement.
- **Growing the base prompt so the weakest model works.** It is the present compromise with a bigger
  number, and it spends the frontier model's tokens on text the overlay exists to scope.
- **Making `promptClass` a required setting.** Every session would have to configure the prompt to get
  a decent one, and the default would be whatever a user guessed.
- **Shipping an overlay on the author's judgement.** The doc-search eval's grep-hint control exists
  because a prompt change is easy to measure in a way that credits the wrong thing; without the ship
  gate an overlay is taste with a version number.
