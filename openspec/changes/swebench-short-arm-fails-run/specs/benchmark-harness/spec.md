## ADDED Requirements

### Requirement: A short arm fails the run

The orchestrator SHALL count each arm's total from the instances the arm attempted — one row per
instance the arm ran — aggregated across every per-instance report and summary file that arm
produced, and SHALL NOT take an arm's total from a single per-instance official report whose
`dataset_instances` is one. It SHALL compare each arm's attempted count with the run's sample size,
which is the number of instances selected for that invocation, after any `--limit`. When any arm's
attempted count is below the sample size, the orchestrator SHALL exit nonzero, and `summary.json`
and `summary.md` SHALL record that arm as failed with its attempted and sample counts. A run whose
every arm attempted every selected instance SHALL exit 0 and record no failed arm. A summary SHALL
NOT present a short arm as a complete arm of the comparison.

#### Scenario: The baseline counts aggregate across per-instance reports

- **GIVEN** a baseline arm that ran three instances, each writing its own `*.<run-id>.json` with
  `dataset_instances: 1`
- **WHEN** the orchestrator reads that arm's official counts
- **THEN** the counts total three instances and carry every instance's resolved verdict, and no
  other arm's file is included

#### Scenario: An arm short of the sample fails the run

- **GIVEN** a three-instance sample and an arm that attempted one instance before it stopped
- **WHEN** the orchestrator finishes the run
- **THEN** it exits nonzero, and `summary.json` and `summary.md` record that arm as failed with
  its attempted and sample counts rather than as a complete arm of the comparison

#### Scenario: A complete run exits zero

- **GIVEN** a run where every arm attempted every selected instance
- **WHEN** the orchestrator finishes
- **THEN** it exits 0 and the summary records no failed arm

#### Scenario: A smoke run's sample is its selection

- **GIVEN** a run invoked with `--limit` that selects three instances
- **WHEN** every arm attempts all three
- **THEN** the run is complete and exits 0, because the sample is the selected subset
