# Tasks

## 1. The wizard refuses an unparseable API family

- [x] 1.1 Add the failing test to `tests/Lunate.Coding.Tests/Setup/SetupWizardModelCheckTests.cs`:
      `An_unparseable_custom_family_is_refused_before_the_model_check`, a theory over an unset and
      an unsupported family, runs the chat check on a custom provider and asserts the check fails,
      the detail names the value and the supported families, and the chat factory was never called.
- [x] 1.2 Add a check-level family guard to `src/Lunate.Coding/Setup/WizardModelCheck.cs`: one
      helper refuses a custom choice whose family does not parse with
      `ProviderApiFamilies.Unsupported`, used by the chat and adapter-decision checks before a
      client or credential is resolved.
- [x] 1.3 Make `ModelFor` refuse instead of consuming the parsed family's default: its custom branch
      throws the same refusal for a family that does not parse.
- [x] 1.4 Build `tests/Lunate.Coding.Tests` and run
      `dotnet test tests/Lunate.Coding.Tests --filter FullyQualifiedName~SetupWizardModelCheckTests`,
      then the setup-wizard classes that cover the model check (`SetupWizardDecisionCheckTests`,
      `WizardModelCheckWireTests`).

## 2. Verify and archive

- [x] 2.1 `dotnet csharpier format .` after the last code edit.
- [x] 2.2 `openspec validate refuse-unparseable-wizard-family --type change --strict` and
      `openspec validate --all --strict`.
- [x] 2.3 Write the release-note fragment `changes/<pull-request-number>.md` under `### Fixed`.
- [x] 2.4 Sync the delta spec and `openspec archive refuse-unparseable-wizard-family --yes` as the
      last commit on the branch.
