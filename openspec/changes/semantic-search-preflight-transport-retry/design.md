## Context

The doc-search harness (`scripts/eval/doc_search.py`) runs three probes before an on arm's first
question: the prepared home binds its embeddings profile, the composed tool list carries
`semantic_search`, and one real search returns a hit. The third probe runs the product through the
JSON print path, so the harness reads the tool's own error result. Today any failure of that probe
stops the whole run with exit 1. The first rerun after #1079/#1081 stopped on
`An error occurred while sending the request.`, while the same probe run by hand two minutes later
returned 10 hits: a transport blip, reported as a configuration defect (#1087).

The SWE-bench adapter has a sibling preflight (`scripts/eval/swebench_preflight.py`) whose three
probes run inside one container script. This change does not touch it: the card's evidence and
acceptance are the doc-search arm, and this environment cannot run a container to prove a change
there. It stays a follow-up.

## Goals / Non-Goals

**Goals:**

- Distinguish a transport failure from a configuration failure in the doc-search preflight.
- Retry a transport failure once, after a short backoff, before stopping the run.
- Keep both attempts in the preflight artifacts and name the failed attempt in the stop message.

**Non-Goals:**

- Retrying the product's own embedding calls during a question. The card is about the preflight, and
  a product retry would change every run's behaviour and budget.
- Retrying an HTTP status failure (400, 401, 403, 404, 429, 5xx) or an empty result. Those say
  something about the home, the model or the index, not about the network.
- Changing the SWE-bench preflight (see Context).

## Decisions

### The retry lives in the harness, not in the product

The preflight's probe process is the unit that is retried. The card names "the pre-flight's own
calls" and an artifact that records both attempts; a harness loop produces both without touching the
product. Alternative: teach `SemanticSearchTool`/the embeddings client to retry — rejected because it
would change every agent run's latency, spend and error text, and would still leave the preflight
unable to say whether a blip occurred.

### Two attempts, 2.0 s backoff

One retry, as the card asks. The wait matches the repository's existing bounded-retry convention
(`scripts/published_release.py`: two-second first wait, retries narrated on stderr). The constants
sit beside the existing preflight timeouts and are patched by the tests so the suite does not sleep.

### Transport is classified from the probe's own output

The harness reads the `tool_call_result` output the product already returns. A transport failure is
recognised by the product's own text: `An error occurred while sending the request.` plus the usual
socket, DNS, TLS and client-timeout phrases. A status failure, the startup refusal, a missing tool, a
probe with no call and an empty result are not transport failures and stop on their own attempt.
Alternative: classify the exception type in C# and add a new event field — rejected as a product
contract change for a harness-only decision.

### The artifact keeps every attempt beside the decisive one

`search-attempt-1.jsonl/.log` and `search-attempt-2.jsonl/.log` keep each attempt; `search.jsonl` and
`search.log` keep the decisive attempt, so existing readers still find the probe they expect. A
`search-attempts.json` carries, per attempt, the outcome, whether it was a transport failure, its
exit code, its own output and the backoff that followed. The stop message names `attempt N of 2` and
repeats the earlier attempt's reason when there was one; a retry that passes prints one stderr line.

```mermaid
sequenceDiagram
    participant H as doc_search.py preflight
    participant L as lunate -p --json
    participant E as embeddings endpoint
    H->>L: search probe, attempt 1
    L->>E: embed the probe query
    E--xL: transport failure
    L-->>H: tool_call_result isError, product's text
    H->>H: classify transport, write attempt-1, wait 2.0 s
    H->>L: search probe, attempt 2
    L->>E: embed the probe query
    E-->>L: vector
    L-->>H: tool_call_result with hits
    H->>H: write attempt-2 and search-attempts.json, continue the arm
```

## Risks / Trade-offs

- A transport failure twice still stops the run, costing the eval -> accepted: two independent
  transport failures are no longer the "one flaky call" the card names, and the attempts record shows
  both so the maintainer can tell a real outage from a blip.
- A status failure whose text happens to contain a transport marker is retried -> the marker list is
  narrow and phrase-based; a status failure carries the provider's status/body text, not the
  `HttpRequestException` message.
- The second attempt adds one probe process and two seconds to an arm whose first search blips ->
  bounded by one retry; a healthy arm pays nothing.
- The SWE-bench preflight keeps the false positive -> recorded here and in the report as a follow-up
  issue, outside this card's evidence.

## Migration Plan

No data or session migration. The harness's behaviour changes only when the search probe fails with
a transport error; a run that never retried writes the same `search.jsonl` and `search.log` as
before. Rollback is the reverse commit.

## Open Questions

None. No in-force ADR needs revisiting: the retry is inside the benchmark harness, not the product's
tool loop or provider contract.
