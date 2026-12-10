## 1. The class overlay in the product

- [ ] 1.1 Add `src/Lunate.Coding/overlays/small.md` with the locator line and embed it
  (`Lunate.Coding.csproj`).
- [ ] 1.2 Add the prompt-class type (`frontier` / `standard` / `small`, default `standard`) and
  resolve it onto the profile.
- [ ] 1.3 `SystemPrompt.Compose` takes the class, appends the shipped overlay after the base, and
  keeps the launch directives applied last.
- [ ] 1.4 Pass the selected chat profile's class at the three compose call sites (print, interactive,
  ACP).

## 2. The setting

- [ ] 2.1 `ModelProfile.PromptClass`; parse and validate it in `SettingsStore.Profiles` (unknown value
  names the key and the profile).
- [ ] 2.2 `profiles.*.promptClass` in `settings-schema.json`; regenerate the `docs/settings.md`
  region with `scripts/docs-sync`.
- [ ] 2.3 `MergeProfile` lets a project profile override the class.

## 3. Tests

- [ ] 3.1 A composed prompt for `small` carries the base first and the overlay after it; a class
  without an overlay composes the base alone; a replaced prompt carries neither.
- [ ] 3.2 The token budget covers every shipped class.
- [ ] 3.3 The setting: a valid value resolves, an absent one is `standard`, an unknown one is
  refused, a project file overrides, and the selected profile's class is the composed one.

## 4. The eval arm

- [ ] 4.1 `tool-off-small-class` in the arm table: no hint, class `small`, a prepared home with the
  chat profile's class and no semantic-search configuration, no preflight.
- [ ] 4.2 Validate the class arm's `promptClass` (present, one of the three) and refuse a malformed
  one with an error naming the arm.
- [ ] 4.3 Record the class in the per-arm report and every question row, and render it in
  `summary.md`.
- [ ] 4.4 Name the fifth arm in `eval/doc-search/run.json` with its class and a note saying what it
  measures.
- [ ] 4.5 Tests: the five-arm definition validates, the class arm's home carries the class and no
  tool, the arm runs with no hint, and a missing or unknown class is refused.

## 5. Documentation and archive

- [ ] 5.1 Update `docs/dev/guide.md`'s system-prompt section, `docs/dev/eval/doc-search.md` (five
  arms) and `eval/README.md`'s doc-search bullet.
- [ ] 5.2 Write `changes/<pull-request-number>.md` and run `dotnet csharpier format .`.
- [ ] 5.3 `openspec validate locator-line-small-overlay --strict`, sync the delta specs, then
  archive the change as the last commit.
