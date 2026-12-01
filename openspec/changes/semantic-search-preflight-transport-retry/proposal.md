## Why

The doc-search harness's on-arm preflight stops the whole eval on a single transient transport
error from the embeddings endpoint. On 2026-12-01T20:47Z the `tool-on` arm failed with
`An error occurred while sending the request.`, and the identical probe run by hand two minutes
later returned 10 hits (#1087). A blip is not a configuration failure, and the false positive costs
the entire run.

## What Changes

- The doc-search preflight's real-search probe gets one retry with a short backoff when the failed
  attempt is a transport failure. Every failed attempt's trajectory and log are written under the
  preflight directory, plus an attempts record, so a blip and a real failure are distinguishable
  after the fact.
- A failure that is not a transport failure — the startup refusal of an un-bindable home, a
  provider or model rejection, an input-length/chunk-limit `HTTP 400`, a missing tool, a probe that
  never calls the tool, an empty result — still stops the run immediately, without a retry.
- The stop message names the attempt that failed, how many were made, and the call's own output;
  when an earlier attempt failed, its reason is reported beside it. A retry that succeeds prints
  one line to stderr and the run continues.
- The docs describe the retry, what is not retried, and the new preflight artifacts.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `doc-search-eval`: the on-arm preflight retries a transport failure once before stopping, records
  both attempts, and names the failing attempt and its reason.

## Impact

- `scripts/eval/doc_search.py`: the search probe's attempt loop, the attempt artifacts and the stop
  message.
- `scripts/eval/swebench_support.py`: the shared transport-failure classifier for a probe's own
  error output.
- `tests/scripts/test_doc_search.py`: a fake Lunate that drops one search on the transport, the
  retry, the spent retry and the non-transport refusal.
- `docs/dev/eval/doc-search.md`: the retry and the artifacts.
- The SWE-bench adapter's container preflight is untouched: the card's evidence and acceptance are
  the doc-search arm, and that adapter's three probes are one container script that this
  environment cannot run. A follow-up issue carries the same retry there.
