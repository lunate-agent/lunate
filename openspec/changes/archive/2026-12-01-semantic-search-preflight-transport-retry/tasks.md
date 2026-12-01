## 1. The retry in the search probe

- [x] 1.1 Add the transport-failure classifier for a probe's own error output to `swebench_support.py` (the product's send-failure text plus socket, DNS, TLS and client-timeout phrases; no status failure).
- [x] 1.2 Split the doc-search search probe into a bounded attempt loop: one retry after a 2.0 s backoff only when the failed attempt is a transport failure, and an immediate stop for every other failure.
- [x] 1.3 Write every attempt's trajectory and log under the preflight directory plus a `search-attempts.json` record, keep the decisive attempt as `search.jsonl`/`search.log`, and make the stop message name the attempt of the total, the failing output and any earlier attempt's reason.

## 2. Tests

- [x] 2.1 Extend the fake Lunate to drop one search per arm on the transport and to return a hit on the retry.
- [x] 2.2 Test that a transport failure is retried once, that both attempts and the retry line are recorded, and that the arm continues.
- [x] 2.3 Test that a transport failure on both attempts stops the run naming both attempts, with no question row.
- [x] 2.4 Test that a chunk-limit `HTTP 400` is not retried and stops on its first attempt with its own output.
- [x] 2.5 Test that a non-transport failure after a transport retry stops with the second attempt's own output.

## 3. Documentation and archive

- [x] 3.1 Update `docs/dev/eval/doc-search.md` for the retry, what is not retried and the attempt artifacts.
- [x] 3.2 Write `changes/<pull-request-number>.md` and run `dotnet csharpier format .`.
- [x] 3.3 Run `openspec validate semantic-search-preflight-transport-retry --type change --strict`, sync the delta specs, then archive the change as the last commit.
