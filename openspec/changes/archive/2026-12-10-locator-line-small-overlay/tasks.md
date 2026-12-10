## 1. The class overlay in the product

- [x] 1.1 Add `src/Lunate.Coding/small-overlay.md` (a project-root support file) with the locator line and embed it
  (`Lunate.Coding.csproj`).
- [x] 1.2 Add the prompt-class type (`frontier` / `standard` / `small`, default `standard`) and
  resolve it onto the profile.
- [x] 1.3 `SystemPrompt.Compose` takes the class, appends the shipped overlay after the base, and
  keeps the launch directives applied last.
- [x] 1.4 Pass the selected chat profile's class at the three compose call sites (print, interactive,
  ACP).

## 2. The setting

- [x] 2.1 `ModelProfile.PromptClass`; parse and validate it in `SettingsStore.Profiles` (unknown value
  names the key and the profile).
- [x] 2.2 `profiles.*.promptClass` in `settings-schema.json`; regenerate the `docs/settings.md`
  region with `scripts/docs-sync`.
- [x] 2.3 `MergeProfile` lets a project profile override the class.

## 3. Tests

- [x] 3.1 A composed prompt for `small` carries the base first and the overlay after it; a class
  without an overlay composes the base alone; a replaced prompt carries neither.
- [x] 3.2 The token budget covers every shipped class.
- [x] 3.3 The setting: a valid value resolves, an absent one is `standard`, an unknown one is
  refused, a project file overrides, and the selected profile's class is the composed one.

## 4. The eval arm

- [x] 4.1 `tool-off-small-class` in the arm table: no hint, class `small`, a prepared home with the
  chat profile's class and no semantic-search configuration, no preflight.
- [x] 4.2 Validate the class arm's `promptClass` (present, one of the three) and refuse a malformed
  one with an error naming the arm.
- [x] 4.3 Record the class in the per-arm report and every question row, and render it in
  `summary.md`.
- [x] 4.4 Name the fifth arm in `eval/doc-search/run.json` with its class and a note saying what it
  measures.
- [x] 4.5 Tests: the five-arm definition validates, the class arm's home carries the class and no
  tool, the arm runs with no hint, and a missing or unknown class is refused.

## 5. The session's layer record

- [x] 5.1 `PromptClasses` resolves the class together with whether the profile chose it or a
  default named it, and says whether that class ships an overlay.
- [x] 5.2 `SystemPrompt.RecordLayer` appends a `prompt-class` prompt-section entry
  (`<class> (<chosen|defaulted>)`) when the class ships an overlay and the record differs from the
  last one; it records none for a class that ships no overlay or under a `--system-prompt`
  replacement.
- [x] 5.3 The print, interactive and ACP composition sites call it on their session.
- [x] 5.4 Tests: a chosen and a defaulted class layer are recorded, a class without an overlay and a
  replacement record none, a repeat records once, a differing record appends, the record does not
  replay, and each composition path records it.

## 6. Documentation and archive

- [x] 6.1 Update `docs/dev/guide.md`'s system-prompt section, `docs/dev/eval/doc-search.md` (five
  arms) and `eval/README.md`'s doc-search bullet.
- [x] 6.2 Document the layer record where the session's prompt sections are documented, and write
  `changes/<pull-request-number>.md`; run `dotnet csharpier format .`.
- [x] 6.4 Reconcile the class layer with the `-p` mode overlay (#1136): the class overlay composes
  on every path and before any mode layer, and its `prompt-class` record is a separate entry from
  the mode layer's `layers` record. The design and both delta specs state the coordination.
- [x] 6.5 Merge `origin/main` (#1136's `-p` mode overlay) and reconcile the two layers: the
  composition is base, class overlay, mode overlay; a print run records both the class's
  `prompt-class` entry and the mode's `layers` entry; and the delta amends `Mode overlays` and
  `Prompt-layer record` so "no mode overlay" never reads as "no class overlay" on the interactive
  and ACP paths.
- [x] 6.3 `openspec validate locator-line-small-overlay --strict`, sync the delta specs, then
  archive the change as the last commit.
