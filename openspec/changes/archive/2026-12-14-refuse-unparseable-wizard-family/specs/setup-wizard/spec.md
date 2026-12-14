## ADDED Requirements

### Requirement: The model check refuses an API family that does not parse

A staged model choice whose API family does not parse as a known family wire name SHALL be refused
before the model check builds a client or resolves a credential: the check SHALL fail with a detail
naming the value and the supported families, and no request SHALL be sent. A custom provider's
adapter is chosen by its model's family, so an absent or unknown family has no adapter to check; the
check SHALL NOT fall back to the family enum's zero value, `openai-chat`. The refusal SHALL apply to
the chat model check and to the adapter decision check.

A choice that declares a known family, a preset model that rides its preset's own family, and a
native `systemone` decision profile SHALL be checked exactly as before.

#### Scenario: An absent custom family is refused

- **GIVEN** a custom-provider model choice whose API family is unset
- **WHEN** its chat model check runs
- **THEN** the check fails with a detail naming the empty family and the supported families, and no
  chat client is created and no request is sent

#### Scenario: An unknown custom family is refused

- **GIVEN** a custom-provider model choice whose API family is `bogus-wire`
- **WHEN** its chat model check runs
- **THEN** the detail names `bogus-wire` and the supported families, and no chat client is created
  and no request is sent

#### Scenario: A known custom family is still checked

- **GIVEN** a custom-provider model choice whose API family is `anthropic-messages`
- **WHEN** its chat model check runs
- **THEN** the check sends one request through that family's adapter and the detail is unchanged
