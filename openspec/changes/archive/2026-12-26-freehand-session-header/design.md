## Context

FreeHand v0.1.6's `openai-chat` provider sends only `Content-Type` and `Authorization`, plus an
OpenRouter-specific `x-session-id`; its config has `request_extra` for body fields but no request
headers setting. The opencode-go OpenAI-compatible endpoint requires `x-opencode-session` and
answers HTTP 400 `MissingSessionID` without it. The harness already downloads the pinned commit
once, caches it under the run tree and copies `src/freehand/runtime` and `prompt.md` into each
instance's session dir.

```mermaid
sequenceDiagram
    participant Runner as swebench_freehand
    participant Stage as staged session dir
    participant FreeHand as FreeHand runtime
    participant Go as opencode-go endpoint
    Runner->>Stage: copy pinned runtime + write config.json(request_headers)
    Runner->>Stage: inject request_headers merge into providers._post
    Runner->>FreeHand: run only inside the task container
    FreeHand->>Go: POST /chat/completions with x-opencode-session
    Go-->>FreeHand: 200 stream or 400 MissingSessionID
    Runner->>Runner: read meta.json + log/stderr.log evidence
```

## Goals / Non-Goals

**Goals:**
- FreeHand's model requests carry `x-opencode-session` with a value derived from the run's own
  identity, so a run reaches the model without a manual setup step.
- A provider rejection of that call stays an infrastructure failure named with the provider's
  error, not an arm result.
- Keep the pinned source cache unmodified and keep FreeHand container-only.

**Non-Goals:**
- No change to the pinned FreeHand commit or version.
- No new dependency, proxy process or manual box step.
- No product (C#), public API or session-format change.

## Decisions

- **Inject the header in the staged runtime copy.** FreeHand v0.1.6 has no generic header config,
  so `stage_freehand_session` patches the staged `src/providers.py` `_post` request builder to merge
  `agent.cfg["request_headers"]` before sending. The cached pinned source stays byte-identical and
  the patch fails staging loudly if the pinned line is missing or no longer unique. Alternatives:
  a sidecar HTTP proxy (extra process/network inside the container) and a newer upstream pin
  (changes the benchmark target and the committed pin).
- **Derive the header value from the run identity.** `freehand_session_id(definition, model,
  instance_id)` joins the run's `_run_id`, the arm id and the instance id into a header-safe token.
  It is deterministic, differs across runs, arms and instances, and the config never carries a
  constant value.
- **Classify provider rejection from FreeHand's own evidence.** `meta.json`'s `finish_summary` and
  `log/stderr.log` are the arm's own failure record; a `MissingSessionID` / missing
  `x-opencode-session` provider rejection becomes an infrastructure failure with kind `rejected`,
  status 400, and a message naming the provider host and raw provider error. The shared
  `classify_infra_failure` also recognizes the same rejection so a Lunate-style run error would be
  classified alike. Rejections do not become a billing/auth wall stop, keeping existing stop
  semantics for other failures.
- **Keep the existing stop-reason mapping for ordinary errors.** `error` without provider-rejection
  evidence remains `freehand error`, preserving the current row classification.

## Risks / Trade-offs

- [Pinned upstream `_post` line differs after a future pin bump] → staging raises an explicit
  error and records a staging infrastructure failure rather than silently sending no header.
- [A provider changes its rejection wording] → classification keys on the documented
  `MissingSessionID` code and missing-header phrase; any other 400 keeps its existing classification
  as required by the provider-wall spec.
- [Header value length or characters] → the derived identity is sanitized to alphanumerics,
  hyphen, underscore and dot.

## Migration Plan

Additive harness-only change. Existing definitions and other arms behave unchanged; a rerun of a
FreeHand arm stages the header on the next instance without host preparation. Rollback is reverting
the harness change; no stored data or product state is migrated.

## Open Questions

None. The card's decisions are carried out within scope; no in-force ADR needs revisiting.
