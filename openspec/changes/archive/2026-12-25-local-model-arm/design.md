## Context

The SWE-bench harness runs Lunate arms from a committed run definition, builds a prepared home for
an arm that needs one, prices every model before the sample, and stops on infrastructure failures
before spending. The product already supports a user `models.json` entry with a foreign endpoint
and no `auth` reference: `ChatClientFactory.ResolveApiKey` sends the placeholder credential for a
foreign endpoint, so no real key is required and no key can leak. The missing piece is the harness
data and wiring: one local run config, a zero-price registry entry, a generated catalog home, and a
cheap endpoint reachability preflight.

```mermaid
flowchart LR
  config["eval/swebench/local.json"] --> orchestrator["scripts/eval/swebench_run.py"]
  registry["eval/swebench/litellm-models.json"] --> pricing["swebench_pricing.py"]
  pricing --> orchestrator
  orchestrator --> preflight["endpoint preflight<br/>preflight/endpoint/endpoint.json"]
  preflight --> adapter["scripts/eval/swebench.py"]
  orchestrator --> home["prepared home<br/>settings.json + models.json"]
  home --> adapter
  adapter --> container["SWE-bench image<br/>lunate -p --model openai/qwen4"]
  container --> endpoint["Wall-E Lemonade<br/>OpenAI-compatible endpoint"]
```

## Goals / Non-Goals

**Goals:**

- One committed run config hard-codes the local endpoint and model id; the harness stays generic.
- The local arm validates without a credential, binds a declared context window in its prepared
  home, and prices at zero from the committed registry.
- An unreachable local endpoint stops the run before any instance starts, naming the endpoint.

**Non-Goals:**

- No product (C#) change, no new provider preset, no live model or container run in tests.
- No automatic model-server setup on Wall-E and no change to the pinned `run.json` definition.
- No baseline arm for the local endpoint: mini-swe-agent raises on a zero-priced call, so the local
  arm is a Lunate arm only.

## Decisions

- **Config shape.** `eval/swebench/local.json` is a run definition with one Lunate arm:
  `id: "openai/qwen4"`, `baseUrl: "http://wall-e:8000/api/v1"`, `apiFamily: "openai-chat"`,
  `contextWindow: 131072`, `semanticSearch: "off"`, no `credential`. The endpoint URL and model id
  live only in this config (and the model's registry entry); validation accepts `baseUrl`,
  `apiFamily` and `contextWindow` on a local arm and refuses a credential field there.
- **Prepared home, no key.** The harness writes `settings.json` (schema 2) and a schema-2
  `models.json` entry for the model id with provider `openai`, wire id `qwen4`, the endpoint, API
  family, context window, tool support and zero pricing. No `providers.json` entry and no
  credential reference is written, so the product uses its existing foreign-endpoint placeholder
  path. The adapter allows a prepared home with a local model endpoint and no credential reference
  to run with no forwarded credential.
- **Zero price from the registry.** `eval/swebench/litellm-models.json` gains an all-zero entry for
  the local model id. Baseline pricing keeps refusing an all-zero registry entry because
  mini-swe-agent raises on a zero cost; a local Lunate arm resolves its missing catalog price from
  the run's registry, with zero accepted, and both the preflight record and the report use that
  rate.
- **Endpoint preflight.** Before the container and collector preflights, the orchestrator issues a
  short HTTP GET to each local endpoint. Any HTTP response counts as reachable; a connection
  refusal, DNS failure or timeout raises `PreflightError` naming the arm and endpoint, writes
  `preflight/endpoint/endpoint.json` with the infrastructure-failure record, and starts no
  instance.

## Risks / Trade-offs

- [The endpoint URL assumes the container can resolve `wall-e`] -> The URL is a single config field;
  a run host whose network needs another host name edits that one value.
- [A non-2xx response is treated as reachable] -> The probe only proves the server is up before
  spending; a model error during the sample stays the instance's own outcome.
- [Local model prices are fixed at zero] -> The zero registry entry is the committed rate for a
  local endpoint; a future paid local route can state its own registry entry.

## Migration Plan

Additive harness support. Existing definitions without a local arm behave unchanged; a definition
may add one local arm with `baseUrl`, `apiFamily` and `contextWindow`.

## Open Questions

None. The card gives no exact URL or context-window number, so the config uses Lemonade's default
port and `/api/v1` surface on host `wall-e` and a conservative 131072-token window; both are single
config values the maintainer can adjust without code changes.
