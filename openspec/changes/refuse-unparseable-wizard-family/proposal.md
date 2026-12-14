## Why

A custom-provider model choice carries its API family as a wire name, and the model check turns
that name into the adapter it checks through. The wizard discarded `ProviderApiFamilies.TryParse`'s
result and consumed the out value, so a family that does not parse (absent or unknown) became the
enum's zero value, `openai-chat`: the check then built an OpenAI client and sent a real request
through the wrong wire instead of refusing the mismatch. The wizard spec requires an unknown family
to be refused by name, and a check to run on the model's resolved family; an unparseable family has
no adapter to resolve, so it must be refused before a client exists.

## What Changes

- The model check refuses a choice whose API family does not parse as a known wire name before it
  builds a client or resolves a credential, for the chat check and the adapter decision check. The
  failure detail names the family value and the supported set
  (`ProviderApiFamilies.Unsupported`), and the model is recorded unverified, exactly as any other
  failed check.
- The staged model no longer derives its adapter kind from the zero value: `ModelFor` refuses an
  unparseable custom family instead of silently producing an OpenAI-chat model.
- **BREAKING** (internal): a wizard model choice with an absent or unknown family no longer reaches
  the model-check request. Valid choices — a known family, a preset that derives its own family, a
  native `systemone` decision profile — behave exactly as before.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `setup-wizard`: the model check refuses an API family that does not parse, by name, before a
  client is created, instead of checking the provider as OpenAI chat.

## Impact

- `src/Lunate.Coding/Setup/WizardModelCheck.cs`: the family parse in `ModelFor` and the check's
  pre-request guard.
- `tests/Lunate.Coding.Tests/Setup/SetupWizardModelCheckTests.cs`: a test over a null and an
  unsupported family asserting the refusal and that the chat factory is never called.
- No public API, no new dependency, no session-format change. The wizard's prompt flow, the flag
  path's validation and the provider store's family validation are unchanged.
