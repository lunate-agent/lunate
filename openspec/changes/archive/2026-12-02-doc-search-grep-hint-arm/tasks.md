## 1. The fourth arm and the locator rule

- [x] 1.1 Replace `ARM_NAMES` with the arm table: `tool-off`, `tool-off-grep-hint` (optional),
  `tool-on`, `tool-on-hint`, each with its semantic-search state and the locator its hint names.
- [x] 1.2 Require `tool-off`, `tool-on` and `tool-on-hint`; accept `tool-off-grep-hint`; refuse any
  other id, a duplicate and a missing required arm with the existing message shape.
- [x] 1.3 Add `hint_locator`/`hint_locators`, and validate: a hint names exactly one of
  `semantic_search` and `grep`/`find`; an off arm's hint may not point at `semantic_search`; an arm
  whose role carries no hint may not carry one; a hint arm must carry its hint text.
- [x] 1.4 Name the fourth arm in `eval/doc-search/run.json` with a hint that points at
  `grep`/`find` and a note saying why the control exists.

## 2. The summary carries the hint and its locator

- [x] 2.1 Record the hint text and its locator in every question row and in the per-arm report.
- [x] 2.2 Render a `Hint` column in the arm table and the per-question table of `summary.md`.

## 3. Tests

- [x] 3.1 Extend the fake Lunate fixtures with a `GREP_HINT` and a `four_arms()` definition; keep
  `three_arms()` as the unchanged three-arm definition.
- [x] 3.2 Test that the four-arm definition validates, that the three-arm definition still validates,
  and that the committed `run.json` names the fourth arm off with a grep hint and no embeddings.
- [x] 3.3 Test that a hint on an off arm is accepted and recorded (arm report and question rows), and
  that the grep-hint arm runs with no prepared home, no preflight and zero search calls.
- [x] 3.4 Test that a hint naming no locator, a hint naming both, an off arm's semantic hint and a
  hint on a role without one are each refused with an error naming the arm.

## 4. Documentation and archive

- [x] 4.1 Update `docs/dev/eval/doc-search.md`: four arms, the locator rule, what the summary records.
- [x] 4.2 Update `eval/README.md`'s doc-search arm bullet.
- [x] 4.3 Write `changes/<pull-request-number>.md` and run `dotnet csharpier format .`.
- [x] 4.4 Run `openspec validate doc-search-grep-hint-arm --type change --strict`, sync the delta
  specs, then archive the change as the last commit.
