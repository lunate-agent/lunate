## MODIFIED Requirements

### Requirement: One cost cap per run

A published run SHALL have exactly one cost cap in US dollars. The orchestrator SHALL pass the remaining budget to each Lunate invocation as `--max-cost` so a single instance cannot spend past the run's remaining budget, and SHALL pass the remaining budget to each mini-swe-agent invocation as its own cost limit. It SHALL stop starting new instances when the cap is reached. A cost limit stop SHALL be reported as a limit stop with the cap and the spend reached, not as an agent failure. The committed summary SHALL report the final spend for every arm and the total against the cap. When an instance's spend cannot be priced, in either arm, the run SHALL record that instance as unpriced, SHALL stop before starting another instance, and SHALL report the run total as unknown instead of adding a substitute amount. An unpriced instance SHALL NOT count toward cap exhaustion: `capReached` SHALL be true only when the run's priced spend actually reached the cap, never because a row could not be priced. A merge pass SHALL derive that flag from the priced spend its arm files carry rather than copy a stored one, so an arm file written when an unpriced row set the flag cannot report the cap reached. The committed summary SHALL report the priced spend beside the unknown total as `pricedSpendUsd`, the instances it could not price as `unpricedInstances`, and the basis of the cap comparison as `capBasis` — `priced rows only` when any row is unpriced, `all rows priced` otherwise — and the rendered report SHALL print those unpriced instances and that basis beside the cap line, so a run that stopped for an accounting reason cannot read as a run that spent its budget. An arm that runs more than one model SHALL price each instance from the per-record prices its own trajectory carries, and a role the definition prices with a `pricing` entry SHALL be charged at that rate from the record's own token lanes rather than at the price the product stamped, so the chat, decision and embeddings models are each charged at the rate the pre-flight resolved for them; a usage record no price covers SHALL make that instance unpriced. A missing or non-positive mini-swe-agent `instance_cost` SHALL be treated as unpriced, never as zero spend. A reported total SHALL never exceed the cap on paper. A run whose model has no known price SHALL NOT start with a cap unless the operator explicitly allows unpriced usage.

#### Scenario: The cap stops the run exactly at the limit

- **GIVEN** a run with a cost cap and a remaining budget smaller than the next instance could spend
- **WHEN** an invocation reaches the cap
- **THEN** the agent exits with the cost-limit code, the orchestrator records the spend and the limit stop, and it starts no further instance

#### Scenario: The final spend is reported

- **GIVEN** a completed run
- **WHEN** the orchestrator writes the summary
- **THEN** it sums the priced usage from each trajectory (or the limit event's spend) and reports the per-arm and total spend against the cap with invariant decimal formatting

#### Scenario: An unpriced instance does not inflate the total

- **GIVEN** a run where one instance's trajectory yields no price
- **WHEN** the orchestrator writes the summary
- **THEN** it marks that instance as unpriced, stops before starting another instance, reports the run total as unknown rather than as the cap or a value above it, and reports the cap basis as `priced rows only`

#### Scenario: An unpriced row is not cap exhaustion

- **GIVEN** a run with a `$7.50` cap, `$1.3356` of priced rows and one row whose spend could not be priced
- **WHEN** the orchestrator writes the summary
- **THEN** `capReached` is false, `pricedSpendUsd` is `1.3356`, `capBasis` is `priced rows only`, and `unpricedInstances` names that row

#### Scenario: A merge does not copy a stale cap flag

- **GIVEN** an arm file written before this change whose unknown total set `capReached: true`
- **WHEN** a `--arm merge` pass writes the merged summary
- **THEN** `capReached` is false because the priced spend did not reach the cap, and a merge over an arm file whose priced spend did reach the cap still reports it reached

#### Scenario: A multi-model arm prices every record

- **GIVEN** a decision arm whose trajectory carries a main-model usage record and a decision-model usage record, each with its own price
- **WHEN** the orchestrator writes the instance row
- **THEN** the spend is the sum of those two prices, and a record with no price makes the instance unpriced rather than pricing both records at the main model's rate

#### Scenario: A role the definition prices is charged at that rate

- **GIVEN** a decision arm whose decision model states a `pricing` entry and whose trajectory carries a decision-model record the product stamped no price on
- **WHEN** the orchestrator writes the instance row
- **THEN** the record is charged at the definition's rate from its token lanes, so the instance is priced where the catalog would have left it unpriced

#### Scenario: A baseline instance without a positive cost is unpriced

- **GIVEN** a mini-swe-agent baseline trajectory whose `instance_cost` is missing, zero or negative
- **WHEN** the baseline arm records the instance
- **THEN** the instance's spend is unknown, the arm stops before the next instance, `capReached` is false because no priced spend reached the cap, and the run total is reported as unknown rather than zero

## ADDED Requirements

### Requirement: Every priced model resolves before the run starts

The orchestrator SHALL resolve the price of every model its own cost model charges before the first
instance of a run and SHALL refuse to start when one has no price. The check SHALL cover each Lunate
arm's chat model, a decision arm's decision model, a semantic-search-on arm's embeddings model, and
each baseline arm's model alias. It SHALL cover the whole definition whatever `--arm` selects: an arm
the pass does not run is still a model the same definition names, so a selected-arm pass SHALL NOT
narrow the check and start while another configured arm is unpriced. A Lunate
model's price SHALL come from an explicit `pricing` entry in the run definition (the catalog's lane
shape: `input`, `output`, `cacheRead`, `cacheWrite` as US dollars per million tokens) or, when the
entry declares none, from the embedded catalog `src/Lunate.Ai/models.json`. A baseline alias's price
SHALL come from the LiteLLM price registry the definition names (`baseline.priceRegistry`, relative
to the definition, defaulting to `eval/swebench/litellm-models.json`), and a `pricing` entry on the
baseline arm SHALL pin or override the rates of the alias it runs as; the orchestrator SHALL write
the registry the baseline arm is billed from as the committed registry merged with those entries, so
a pinned price reaches LiteLLM instead of only the pre-flight. A semantic-search-on arm's
embeddings model SHALL resolve the same way: from a `pricing` entry on the arm's `embeddings` entry
or, when that entry declares none, from the catalog entry the arm's aggregator overlay copies the
model's facts and price from, and a model that resolves none SHALL be refused by name like any
other. The refusal SHALL name the arm and the model, SHALL say which entry would price it, and SHALL
exit nonzero without starting an instance, writing an instance row or writing a summary. The check
SHALL make no network request and SHALL write its record — one entry per model with its price, its
source and the alias a baseline runs — under the run tree before any instance starts. A `pricing`
entry the check accepts SHALL be the rate the run accounts at, not only the rate it reads: a role
the definition prices — an arm's chat model, including a price a decision arm states on its `main`
entry, a decision arm's decision model or a semantic-search-on arm's embeddings model — SHALL be
charged at that entry's rate from its usage records' token lanes, even when the row also reports the
arm's own cost-limit event, so the spend the cap compares is the rate the pre-flight accepted, and
the models overlay a semantic-search-on arm's prepared home carries SHALL state the entry's rate. A
merge pass SHALL spend nothing and therefore SHALL NOT need the check.

#### Scenario: A model with no price refuses the run by name

- **GIVEN** a run definition naming a model that has neither a `pricing` entry nor a catalog price
- **WHEN** the orchestrator resolves the run's prices before its first instance
- **THEN** it exits nonzero, names that model, says which entry would price it, and starts no instance and writes no instance row

#### Scenario: A selected arm does not narrow the check

- **GIVEN** a run definition whose selected arm is priced and whose other arm names a model with no price
- **WHEN** the orchestrator resolves the run's prices before its first instance
- **THEN** it exits nonzero naming the unpriced model and its arm, and starts no instance for either arm

#### Scenario: An explicit price entry starts the run

- **GIVEN** a run definition whose model carries a `pricing` entry and whose catalog carries no price for it
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the model resolves from that entry, the record names the source as the definition, and the sample starts

#### Scenario: A decision arm's main price prices its chat model

- **GIVEN** a decision arm whose `main` model the catalog does not price and whose `main` entry states a `pricing` entry
- **WHEN** the orchestrator resolves the run's prices and writes its record
- **THEN** the chat model resolves from the `main` entry, its record names the source as the definition and carries that entry's rate, and the sample starts

#### Scenario: A definition-priced row that hit the cost limit is charged at the definition's rate

- **GIVEN** a run whose arm states a `pricing` entry and whose trajectory carries usage records and the arm's own cost-limit event
- **WHEN** the orchestrator records the instance's spend
- **THEN** the row is charged at the definition's rate from its records' token lanes rather than at the event's spend, so the spend the cap compares is the rate the pre-flight accepted

#### Scenario: A definition price is the rate the run charges

- **GIVEN** a run definition whose decision arm prices its decision model and whose semantic-search-on arm prices its embeddings model, each with a `pricing` entry
- **WHEN** the orchestrator records an instance's spend and prepares that arm's home
- **THEN** the decision model's records are charged at its entry's rate rather than at the price the product stamped, and the overlay the home carries states the embeddings entry's rate, so the price the pre-flight accepted is the price the run accounts at

#### Scenario: A catalog price is enough

- **GIVEN** a run definition whose model declares no `pricing` entry and whose id the embedded catalog prices
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the model resolves from the catalog and the sample starts

#### Scenario: An aggregator embeddings id resolves from the catalog entry it overlays

- **GIVEN** a semantic-search-on arm whose embeddings model is an aggregator id the embedded catalog carries under its bare id or its wire id, with a `pricing` entry on that catalog entry
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the embeddings model resolves from that catalog entry, the record names the source as the catalog, and the sample starts

#### Scenario: An embeddings model with no price refuses the run by name

- **GIVEN** a semantic-search-on arm whose embeddings model has neither a `pricing` entry on the arm nor a catalog entry it resolves to
- **WHEN** the orchestrator resolves the run's prices before its first instance
- **THEN** it exits nonzero, names the arm and the embeddings model, and starts no instance and writes no summary

#### Scenario: A baseline alias without a registry price refuses the run

- **GIVEN** a baseline arm whose alias the run's LiteLLM registry does not price
- **WHEN** the orchestrator resolves the run's prices
- **THEN** the run exits nonzero naming the arm, the model and the alias, and the baseline starts no instance

#### Scenario: A pinned baseline price reaches the registry LiteLLM bills from

- **GIVEN** a run definition whose baseline arm states a `pricing` entry for an alias the committed registry omits
- **WHEN** the orchestrator prepares the baseline arm
- **THEN** the pre-flight resolves that alias from the definition, the registry the arm is given carries the entry, and the arm is billed at the pinned rate

#### Scenario: The pre-flight record names every model's price

- **GIVEN** a run definition whose arms resolve their prices from the definition, the catalog and the registry
- **WHEN** the orchestrator writes its price record under the run tree
- **THEN** the record carries one entry per priced model with its arm, its model id, its price and its source, and no instance row was written

#### Scenario: A merge pass resolves no price

- **GIVEN** a `--arm merge` invocation over an existing run tree
- **WHEN** the orchestrator runs
- **THEN** it resolves no price and starts no instance, because a merge spends nothing
