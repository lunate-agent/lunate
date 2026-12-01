## Context

The preflight added for the first #1083 rework proved the tool list and one real search, but both
probes passed `--extra-tools semantic_search`. The product treats that launch flag as the whole
optional-tool list (`SettingsStore.ApplyLaunch`), so it replaced the prepared home's `tools.extra`.
A home that binds embeddings but never enables the tool therefore passed, while the sample ran
without it — the defect #1079 exists to catch. The probes must observe the home, not reconstruct it.

```mermaid
sequenceDiagram
    participant Run as swebench_run / doc_search
    participant Home as Prepared home (tools.extra)
    participant Listed as Lunate -p --tools <unknown>
    participant Search as Lunate -p --json
    Run->>Home: write settings, providers, optional models
    Run->>Listed: compose from the home only
    Listed-->>Run: available list (home composition, or refusal when warn)
    Run->>Search: one semantic_search prompt, no tool flags
    Search-->>Run: tool_call_result (hits or its own error)
    alt tool absent from the list, no call, error, or no hit
        Run-->>Run: stop before sample, name arm and reason
    else all three pass
        Run->>Sample: run the sample with the same home
    end
```

## Goals / Non-Goals

**Goals:**

- The tool-list probe reports the list the prepared home composes, never one the probe extends.
- The real-search probe may call exactly the tools the sample may call.
- A home without `tools.extra` fails the preflight before the first question or instance.

**Non-Goals:**

- Changing the product's `--extra-tools` semantics or settings contract.
- Fixing the JSON print path dropping the not-offered warning (#1080).
- Replacing the three-probe shape; the binding, list and search checks stay.

## Decisions

### D1 — Drop every tool-selection flag from the tool-list probe

The probe keeps only its deliberately unknown `--tools` value, which the product refuses with
`available: <names>` before any model request. The composition step reads the home's `tools.extra`
before the filter runs, so the printed list is the home's own. Adding `--extra-tools` changed that
list instead of reading it.

Alternative rejected: keep `--extra-tools` and compare the home with the flag. That still reports the
tool when the home lacks it, and the preflight would only fail if a second check disagreed with the
first — more moving parts for the same guarantee.

### D2 — The search probe selects nothing, like the sample

The probe runs `-p --json --yolo --no-session` with the prepared home, a bounded wall clock, a step
limit and a prompt that asks for one `semantic_search` call. `--tools read` alone would have narrowed
the registry and removed the home's optional tool, so it goes too; `--extra-tools` cannot stay for the
reason in D1. The prompt and the step limit keep the probe cheap, and its verdict is still the parsed
`tool_call_start`/`tool_call_result` pair.

Alternative rejected: `--tools read` plus the home's tool merged by hand. The product merges only the
launch's own extra list into a `--tools` filter, so a hand-built merge would need a product change for
a harness-only guarantee.

### D3 — The fake Lunate models the launch override

The doc-search test binary computes its tool list from the home's `settings.json` and applies an
`--extra-tools` value as a replacement, like the product. A probe that reintroduces the flag therefore
stops masking a home without the tool, and the new test asserts both the absent flag and the failing
home.

## Risks / Trade-offs

- [The search probe sees the whole tool set and may call something else] -> The prompt names the tool
  and forbids others, the step limit is 4, and a probe with no search call fails explicitly; the
  preflight still costs far less than the sample.
- [A home that enables `grep`/`find` also offers them to the probe] -> That is what the sample sees,
  which is the point; the probe's verdict only depends on the `semantic_search` call.
- [The tool-list probe name is reserved] -> Unchanged from the previous change; it is a deliberately
  unknown core-style name the product refuses before any model call.

## Migration Plan

No data migration. The change is harness-only and takes effect on the next run.

## Open Questions

None. No in-force ADR is revisited; the probes keep using the product's normal home resolution.
