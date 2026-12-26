## Why

The FreeHand baseline arm cannot make a single model call: opencode-go rejects its OpenAI-compatible
requests with HTTP 400 `MissingSessionID` because they carry no `x-opencode-session` header, so both
FreeHand arms end as `freehand error` with zero steps and $0.00 and count as infrastructure rather
than arm results. The pinned FreeHand v0.1.6 runtime has no configurable request headers, so the
harness must provision the header itself without a manual step on the run host.

## What Changes

- Stage the pinned FreeHand runtime with a request-header hook and give the per-instance
  `config.json` an `x-opencode-session` header whose value is derived from the run id, arm id and
  instance id, never a hard-coded constant.
- Keep provisioning self-contained: the pinned commit tarball is still downloaded and cached as
  today; only the per-session staged copy is patched.
- Record a provider request rejection carried by FreeHand's own evidence (for example HTTP 400
  `MissingSessionID`) as a `rejected` infrastructure failure naming the provider and its error, not
  as an arm result.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the FreeHand baseline arm sends the opencode-go session header derived from
  the run's identity, and a provider session-header rejection is classified as a `rejected`
  infrastructure failure named with the provider's error rather than an arm result.

## Impact

- `scripts/eval/swebench_freehand.py` — staging-time runtime header injection, run-derived session
  header config and FreeHand provider-rejection classification.
- `scripts/eval/swebench_infra.py` — recognize a provider session-header rejection as infrastructure.
- `tests/scripts/test_swebench_freehand.py`, `tests/scripts/test_swebench_infra.py` and fixtures
  under `tests/fixtures/swebench/` — acceptance tests for the request header and the replayed 400.
- `eval/README.md` — document the header and rejection classification.
- No product (C#) code, public API, NuGet package or session-format change. Docker, the official
  images and live credentials stay on the run host; tests use local fake endpoints and fixtures.
