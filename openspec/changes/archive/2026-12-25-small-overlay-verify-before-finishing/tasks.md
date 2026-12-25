## 1. Tests first

- [x] 1.1 `SystemPromptTests` asserts the composed `small` prompt contains locate-first then verify-before-finishing in that order, and composed `standard` contains neither.
- [x] 1.2 `SystemPromptTests` asserts the composed `small` prompt stays within the class overlay's token budget.
- [x] 1.3 `SystemPromptTests` asserts the `small` overlay's text is present in the embedded shipped resources.

## 2. Overlay text and documentation

- [x] 2.1 Extend `src/Lunate.Coding/small-overlay.md` with the verify-before-finishing clause after the locate-first instruction.
- [x] 2.2 Update the `profiles.*.promptClass` description in `src/Lunate.Coding/settings-schema.json` to state what selecting `small` now means, and regenerate `docs/settings.md` with `scripts/docs-sync`.

## 3. Verification and archive

- [x] 3.1 Run the named test classes, `dotnet csharpier check .`, and `openspec validate small-overlay-verify-before-finishing --strict`.
- [x] 3.2 Write `changes/<pull-request-number>.md`, then sync the delta specs and archive the change as the last commit.
