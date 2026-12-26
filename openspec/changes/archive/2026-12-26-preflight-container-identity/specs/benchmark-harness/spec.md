## MODIFIED Requirements

### Requirement: A stale container name stops the run before it starts

Before the first sample instance of a run with a Lunate arm starts, the orchestrator SHALL check
the container name each arm and instance the harness names will use against the container engine,
including the semantic-search pre-flight names of every semantic-search-on arm. A container that
already exists under that name SHALL be reported as a stale container naming the container name,
its container id, the arm and the instance, and SHALL stop the run nonzero before any sample
instance starts or any image is pulled for an instance. A missing container SHALL pass the check.
The check SHALL write its record under `preflight/containers/` in the run tree, naming each checked
instance, its container name, whether it is a run or pre-flight name, and the stale container id
when found. A container engine error that does not say the named container is absent SHALL stop
the run with the engine's own output rather than letting the sample fail instance by instance.

Container names SHALL be compared after the truncation the engine applies, not before. A
pre-flight container name SHALL be provably distinct from every sample container name the run
itself will use after truncation, and any pre-flight name that would collide with a run name SHALL
be refused before the sample starts with both names in the message. The container-name check SHALL
remain report-only: it SHALL NOT remove, stop or kill any container.

#### Scenario: A stale container name is reported with its id before the run starts

- **GIVEN** an engine holding a container named for an arm and an instance under the name the run
  will use, with a known container id
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** it exits nonzero without starting an instance, and its output names the stale container
  name, the container id, the arm and the instance

#### Scenario: A clean host passes the container pre-flight

- **GIVEN** an engine where every computed container name is absent
- **WHEN** the orchestrator runs the container pre-flight
- **THEN** it records every checked instance as clear and starts the sample's first instance

#### Scenario: A pre-flight name is distinct from every run name after truncation

- **GIVEN** a run definition with Lunate and baseline arms and an instance id long enough for the
  container name to be truncated
- **WHEN** the harness builds the pre-flight name and every arm and instance run container name for
  that definition
- **THEN** no two names are equal after the truncation the engine applies

#### Scenario: A collision between a pre-flight name and a run name is refused

- **GIVEN** a definition whose computed pre-flight container name equals a computed run container
  name after truncation
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** it exits nonzero naming both the pre-flight name and the run name, and no sample
  instance starts

#### Scenario: A stale container under a pre-flight name is reported and left untouched

- **GIVEN** an engine holding a container owned by another live run under a computed pre-flight
  name, with a known container id
- **WHEN** the orchestrator runs the container pre-flight before its first instance
- **THEN** the container is not removed, stopped or killed, the pre-flight exits nonzero, and the
  record under `preflight/containers/` names that container name and its container id

## ADDED Requirements

### Requirement: The semantic-search pre-flight removes only containers it created

The semantic-search pre-flight SHALL NOT remove, stop or kill a container by name before probing.
It SHALL inspect its own distinct pre-flight name before starting a container; when a container
already holds that name, the pre-flight SHALL leave it untouched, name the container and its
container id in its report, and fail before starting another container. When the pre-flight starts
its own container, it SHALL record the container id from its own creation and SHALL clear that
container only by that id, never by name, when a probe times out.

#### Scenario: A container owned by another live run is left untouched and named

- **GIVEN** an engine holding a container with a known id under the pre-flight's computed name
- **WHEN** the semantic-search pre-flight runs for that instance
- **THEN** it issues no remove, stop or kill for that container, fails naming the container name
  and its container id, and the container remains in the engine

#### Scenario: A timed-out pre-flight kills only its own container id

- **GIVEN** a semantic-search pre-flight that created a container with a recorded container id and
  then exceeded its wall-clock timeout
- **WHEN** the pre-flight cleans up the timed-out container
- **THEN** the kill addresses that recorded container id, not the container name, and no other
  container is removed, stopped or killed
