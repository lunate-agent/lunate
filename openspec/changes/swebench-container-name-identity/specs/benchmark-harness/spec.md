## ADDED Requirements

### Requirement: Container names stay unique across arms after truncation

The SWE-bench harness SHALL derive every sample and semantic-search pre-flight container name from
a readable head of the instance id plus a fixed-width, collision-resistant hash component that
the 63-character engine limit cannot truncate. The hash SHALL cover the arm and model identity
and the full instance id, so two arms or two instances cannot compute the same name even when the
readable head is shortened to fit. The readable instance head SHALL stay at the start of the name
for recognition in `podman ps`. The computed name SHALL be stable for the same (instance, arm,
model), so the report-only stale-container pre-flight still attributes a stale container to the
run that made it.

#### Scenario: The committed sample and every M1 arm compute unique names within the limit

- **GIVEN** the 100 instances in `eval/swebench/instances.txt` and all eight arms in
  `eval/swebench/m1.json`
- **WHEN** the harness computes the run container name for every instance and arm
- **THEN** no two computed names are equal and none exceeds 63 characters

#### Scenario: The recorded long-instance pair no longer collides

- **GIVEN** instance `matplotlib__matplotlib-20488` with arms
  `lunate-small-class-gpt-6-luna` and `freehand-gpt-6-luna`
- **WHEN** the harness computes each arm's container name
- **THEN** the two names are distinct

#### Scenario: A name is stable for the same instance, arm and model

- **GIVEN** an instance id, arm id and model id
- **WHEN** the harness computes the container name more than once
- **THEN** every computation yields the same name
