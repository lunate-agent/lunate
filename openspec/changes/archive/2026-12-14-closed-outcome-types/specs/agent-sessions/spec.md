## ADDED Requirements

### Requirement: Session entry kinds are a closed set

`SessionEntry` SHALL be a C# 15 closed hierarchy: every direct entry record is sealed, the set of
entry kinds is fixed at compile time, and a consumer's switch over the entries is exhaustive without
a fallback arm. Adding an entry kind SHALL fail the build until every exhaustive match handles it.
The runtime boundary SHALL keep rejecting data the code does not know: the parser SHALL still refuse
an unknown `type` discriminator with an actionable error, because a session file written by a newer
Lunate or edited by hand can carry one.

#### Scenario: A consumer's switch covers every entry kind

- **GIVEN** the twelve entry records a session file can contain
- **WHEN** a consumer matches a `SessionEntry` with no fallback arm
- **THEN** it compiles, and a new entry kind fails that match until it is handled

#### Scenario: An unknown entry discriminator is still refused

- **GIVEN** a session line whose `type` is not one of the declared kinds
- **WHEN** the session is parsed
- **THEN** loading fails with an actionable error naming the file and line
