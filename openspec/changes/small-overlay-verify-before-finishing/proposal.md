## Why

The shipped `small` class overlay carries the locate-first instruction — find the file that owns a
prose answer before answering — but nothing tells a smaller model to verify its work before
claiming it is finished. A model that locates and edits a file can assert success from memory; the
overlay should also require re-reading the changed file or running the narrow check that
demonstrates the change, and saying what was not verified when no check is available. ADR-0048
keeps the class disabled until the M1 measurement, so the text lands while `small` stays opt-in.

## What Changes

- **Extend `src/Lunate.Coding/small-overlay.md`** with the verify-before-finishing clause after the
  locate-first line: before reporting a task done, re-read the changed file or run the narrow check
  that demonstrates the change and say which evidence was used; if no check is available, say what
  was not verified instead of asserting success.
- **Keep the overlay inside the ADR-0048 budget**: the composed `small` prompt stays under the
  1,000-token ceiling by the documented `chars / 4` estimator.
- **Keep the class opt-in** through `profiles.<id>.promptClass`; `standard` still ships no overlay
  and composes neither instruction.
- **Document what selecting `small` means** in the settings schema, so the generated
  `docs/settings.md` description names both locate-first and verify-before-finishing.
- **Assert it in tests**: the composed `small` prompt carries both instructions in order, the
  composed `standard` prompt carries neither, the composed `small` prompt stays within the budget,
  and the overlay's text is present in the embedded shipped resources.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `agent-loop`: the shipped `small` class overlay carries locate-first and verify-before-finishing
  in that order, `standard` carries neither, the overlay is an embedded resource, and the composed
  `small` prompt stays within the 1,000-token budget.
- `agent-config`: the `profiles.<id>.promptClass` settings reference states what selecting `small`
  composes.

## Impact

- `src/Lunate.Coding/small-overlay.md` — the shipped overlay text.
- `src/Lunate.Coding/settings-schema.json` and the generated `docs/settings.md` — what selecting
  `small` means.
- `tests/Lunate.Coding.Tests/SystemPrompt/SystemPromptTests.cs` — the composition order, embedded
  resource and budget assertions.
- No public API change, no new setting, no new NuGet package, no session-format change: the overlay
  remains opt-in and `standard` remains the default.
