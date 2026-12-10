## Why

The doc-search eval (#1094) found that telling the model to locate the file that owns the answer
before answering, then read it, resolves 3–4 more of the 25 prose questions than the bare prompt —
and that a `semantic_search`-shaped hint of the same kind resolves 17 of 25 where the grep-shaped
hint resolves 15. That instruction is worth shipping in the product, but it lives in a per-run
`hint` field of `eval/doc-search/run.json`: every run has to repeat it, and no user gets it.

ADR-0048 (#1108, recorded by #1129) makes the prompt a minimal base plus a `frontier` / `standard` /
`small` class overlay. The locator line is the first line of the `small` overlay: a weak model is the
one that answers from memory instead of finding the file. The override machinery that ADR describes
does not exist in the tree yet — there is one embedded `system-prompt.md` and every model gets it —
so this change builds the class-overlay layer the line needs, and nothing else of ADR-0048.

## What Changes

- **A shipped `small` class overlay** at `src/Lunate.Coding/small-overlay.md`, carrying the locator
  line the eval's grep hint showed: find the file that owns the answer, then read it.
- **`promptClass` on a profile**: `frontier`, `standard` or `small`, user or project scope. Absent
  means `standard`, so the composed prompt of every existing session is unchanged byte for byte
  until someone sets it.
- **Class-overlay composition**: `SystemPrompt.Compose` appends the shipped overlay for the resolved
  class after the base template (and after the `AGENTS.md` chain and project notes it substitutes),
  as its own section. `--system-prompt` still replaces the whole composed prompt and
  `--append-system-prompt` still appends last.
- **The prompt budget covers base plus overlay**: the 1,000-token ceiling asserted by the existing
  test now applies to the composed prompt of every shipped class, not only the base.
- **A fifth doc-search arm, `tool-off-small-class`**: `semantic_search` off, no hint, and a prepared
  home that sets the chat profile's `promptClass` to `small`. It measures the line in the prompt
  against `tool-off` (the base prompt) and beside `tool-off-grep-hint` (the same instruction in the
  question), which is what "the line in the prompt rather than in a per-run hint" means.
- **The summary records the class** an arm ran with, per arm and per question row, so the five rows
  of one question read side by side as they do today for the hint and its locator.
- **The session records the class layer it ran with**: a `prompt-class` prompt-section entry on the
  session each composition belongs to (print, interactive and ACP), carrying the resolved class and
  whether the profile chose it or a default named it, so the layer is visible in the file and a
  resume recomposes from the current binary. It rides the existing entry, so the session format does
  not move; only a class that ships an overlay contributes a layer and records one, so an unset
  class leaves both the prompt and the session as they were, and a `--system-prompt` replacement
  records none.

Not in this change, and owed by the foundation cards ADR-0048 describes: the per-known-family class
defaults (the model catalogue carries no class, so this change cannot default a family to `small`
without inventing the mapping), the model-family tweak layer, the mode overlay and the layer report.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-loop`: the composed prompt is the base plus the shipped class overlay for the profile's
  `promptClass`, and the 1,000-token budget covers Lunate's own text including the overlay.
- `agent-config`: `profiles.<id>.promptClass` is an accepted profile key with its allowed values,
  its default and its scope.
- `doc-search-eval`: the definition may name a `tool-off-small-class` arm whose prepared home carries
  a `promptClass`, no hint and no embeddings; the summary records the class beside the arm and in
  every question row.
- `agent-sessions`: the session records every prompt layer that composed — today the `small` class
  overlay — as a `prompt-class` prompt-section entry carrying the class and whether it was chosen or
  defaulted, written by every composition path and never replayed as instruction.

## Impact

- `src/Lunate.Coding/small-overlay.md` (new embedded resource, a project-root support file) and `Lunate.Coding.csproj`.
- `src/Lunate.Coding/SystemPrompt/SystemPrompt.cs` and a new `PromptClass` type; the three compose
  call sites (`Print/PrintMode.cs`, `Sessions/InteractiveSession.cs`, `Acp/AcpMode.cs`), which also
  record the `prompt-class` section on their session.
- `src/Lunate.Ai/Catalog/ModelProfile.cs` (the profile field), `Settings/SettingsStore.Profiles.cs`,
  `Settings/SettingsStore.Project.Merge.cs`, `settings-schema.json` and the generated
  `docs/settings.md` region.
- `scripts/eval/doc_search.py`, `eval/doc-search/run.json`, `tests/scripts/test_doc_search.py`.
- Tests: `tests/Lunate.Coding.Tests/SystemPrompt/`, `.../Settings/`, `.../Print/`, `.../Sessions/`,
  `.../Acp/`.
- Docs: `docs/settings.md` (generated), `docs/dev/eval/doc-search.md`, `eval/README.md`,
  `docs/dev/guide.md`'s prompt section.
- No public API change, no new NuGet package, no session-format change, no new default behaviour:
  an unset `promptClass` composes exactly today's prompt.
- The measurement itself needs live provider credentials (`OPENCODE_GO_API_KEY`) and runs on the eval
  host; this change commits the arm that produces it and no result it did not observe.
