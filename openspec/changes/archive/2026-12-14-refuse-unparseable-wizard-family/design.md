## Context

The wizard's model check (`WizardModelCheck`) is shared by the interactive walk and
`lunate setup`: it turns a staged choice (provider, credential, entry, model, family) into a
`ModelInfo` and one real request through that model's adapter. For a custom provider the adapter is
derived from the model's API family (`CustomProvider.KindFor`), because a custom entry's name is not
a preset and its kind is only the adapter that speaks the family's wire (ADR-0029 item 2: the family
selects the adapter).

`ModelFor` discarded `ProviderApiFamilies.TryParse`'s result and consumed the out value. Parsing
assigns `default` on failure, and `default(ProviderApiFamily)` is `OpenAiChat`; so a custom choice
with an absent or unknown family produced an OpenAI-chat model, and `RunForAsync` built a client
from it and sent the check through the wrong wire. That is the defect: an unparseable family has no
adapter — the family is what selects it — so it must be refused, not defaulted.

The adapter decision check reaches the same parse: `DecisionModelFor` borrows the chat model's
family for an adapter profile and then calls `ModelFor`; the native `systemone` profile names its
family itself and never parses the choice.

```text
   interactive walk ─┐
                     ├─► WizardModelCheck.RunForAsync / RunDecisionForAsync
   lunate setup ─────┘        │
                              ├─ decision profile? ─► DecisionModelFor ─┐
                              │                                        ├─► ModelFor (custom: family → adapter)
                              └─ chat ────────────────────────────────┘
                                               │
                                               ▼
                              DecisionUsageModels.CreateUsageClient
                                               │
                                               ▼
                              IChatClientFactory.Create(ModelInfo)      ◄─ must not be reached
                                               │                            for an unparseable family
                                               ▼
                              provider adapter → wire request
```

## Goals / Non-Goals

**Goals:**

- An absent or unknown API family on a custom model choice is refused by name, before any client is
  created or credential resolved, for the chat check and the adapter decision check.
- `ModelFor` no longer consumes the enum's zero value: no code path derives an OpenAI-chat adapter
  from a family that did not parse.
- Known families, preset models that ride their preset's own family, and native `systemone`
  decision profiles behave exactly as before.

**Non-Goals:**

- No new interactive prompt or walk step; the wizard's provider step already refuses an unknown
  family before staging, and this closes the check path behind it.
- No change to the flag path's `--api-family` validation, the provider store's load-time family
  validation, or `ProviderApiFamilies` itself.
- No change to a preset choice with a null family: a preset model legitimately rides its preset's
  own family through `ProviderFamilyResolver`, which is the documented precedence (ADR-0029 item 2).

## Decisions

**Refuse in the check, where a result can carry the refusal.** `RunForAsync` and
`RunDecisionForAsync` already turn a failure into a `WizardCheckResult(WizardProgress.Failed,
detail)`, which the wizard records unverified and the summary prints. A guard at the top of each
check returns `ProviderApiFamilies.Unsupported(choice.ApiFamily, "apiFamily")` there, so the person
sees the value and the supported set, the call is skippable/go-back-able like any failed check, and
no exception escapes a step. Guarding in `ModelFor` alone would throw out of the model step's cost
estimate, which calls `ModelFor` before the check prompt.

**Make `ModelFor` total by refusing instead of defaulting.** Its custom branch parses the family and
throws `InvalidOperationException` with the same refusal when it does not parse. The check guard
makes that unreachable from the request path; other callers (the cost estimate, the `--thinking`
reasoning probe) only ever see families that came from a validated provider entry, a validated
catalog, or validated discovery metadata, so the throw documents the invariant rather than changing
those paths. Consuming the default is what the defect was, so leaving a default in `ModelFor` — even
one guarded at the check — would leave the next caller free to repeat it.

**Scope the guard to custom providers.** A preset's adapter is its kind, not its family: a preset
choice with a null family correctly resolves through `ProviderFamilyResolver` to the preset's sole
chat family, and an unknown preset family already fails there with the provider, model and supported
families named. Only the custom branch turns the family into the adapter, so only there is a
default a wrong adapter could be built from.

## Risks / Trade-offs

- A custom choice with an unknown family now fails the check where it used to pass through OpenAI
  chat → the failure detail names the family and the supported set, so the reporter is actionable
  rather than silent.
- `ModelFor` throwing could crash a caller that never expected an exception → the guard runs before
  it on the request path, and every other caller receives families that have already been validated.
- The guard duplicates the refusal string that `ModelFor` throws → one constant expression in the
  same class via a small helper keeps the two in step.

## Migration Plan

None: no stored configuration, profile or session file changes. An existing configuration with an
unknown family is already refused at load by the provider store; only the wizard's check behaviour
changes, and only for choices that cannot currently be staged by a walk.

## Open Questions

None. ADR-0029 already states that the family selects the adapter; refusing a family that does not
parse is a consequence of it, not a new decision.
