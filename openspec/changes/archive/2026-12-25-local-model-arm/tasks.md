## 1. Local config and registry price (test first)

- [x] 1.1 Add `eval/swebench/local.json` for the Wall-E Lemonade endpoint with model id, `openai-chat` family, declared context window and no credential.
- [x] 1.2 Add the local model id to `eval/swebench/litellm-models.json` with zero cost lanes.
- [x] 1.3 Add tests that the committed local config parses, names an OpenAI-compatible family, declares its context window and carries no credential field, and that the zero registry entry prices it.

## 2. Local arm validation, home and report

- [x] 2.1 Add local arm validation and helpers in `swebench_run_support.py`; allow a local arm with no credential and refuse a malformed local arm by arm and field.
- [x] 2.2 Generate the local prepared home (`settings.json` plus schema-2 `models.json` with endpoint, wire id, family, context window, tool support and zero pricing, no credential reference).
- [x] 2.3 Resolve a local arm's missing catalog price from the run's LiteLLM registry, accepting all-zero rates, and use it in the preflight record and instance row spend.
- [x] 2.4 Add a test that a run against the committed local definition reports zero spend while still reporting tokens and steps.

## 3. Endpoint preflight and no-key adapter path

- [x] 3.1 Add an endpoint preflight before the sample that probes local endpoints and fails as an infrastructure failure naming the endpoint, writing `preflight/endpoint/endpoint.json` and starting no instance.
- [x] 3.2 Allow a prepared home binding a local model endpoint with no credential references to run without a forwarded credential.
- [x] 3.3 Add tests that an unreachable endpoint stops the run before any instance, and a local home needs no credential.

## 4. Docs, verification and archive

- [x] 4.1 Update `eval/README.md` with the local arm, config, zero price, prepared home and endpoint preflight.
- [x] 4.2 Run the touched Python test classes and `openspec validate local-model-arm --type change --strict`.
- [x] 4.3 Write `changes/<pr>.md` under `### Development` and archive the change as the last commit.
