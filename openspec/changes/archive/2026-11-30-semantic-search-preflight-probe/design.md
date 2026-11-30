## Context

The previous change made both on arms bind their embeddings profile and added a plain-print preflight
that failed only on the product's "not offered" warning. The review of #1083 found that this proves
composition, not the tool: a session can be warning-free while the tool is absent, and a tool that is
offered can still fail every search with `HTTP 400` or return no hits. Both harnesses must prove the
tool list and one successful call before sample spend.

```mermaid
sequenceDiagram
    participant Run as swebench_run / doc_search
    participant Home as Prepared home
    participant Lunate as Lunate (plain -p)
    participant Listed as Lunate (plain -p, --tools probe)
    participant Search as Lunate (JSON -p)
    Run->>Home: render settings, providers, optional models
    Run->>Lunate: binding probe
    Lunate-->>Run: not-offered warning absent
    Run->>Listed: compose with the home and an unknown --tools name
    Listed-->>Run: available tool list
    Run->>Search: one semantic_search prompt in the first repo
    Search-->>Run: tool_call_result (hits or its own error)
    alt list or search fails
        Run-->>Run: stop before sample, name arm and reason
    else all three pass
        Run->>Sample: run the sample with the same home
    end
```

## Goals / Non-Goals

**Goals:**

- Both harnesses stop before sample spend unless the home binds, the first session lists
  `semantic_search`, and one real call returns at least one hit.
- A search error or empty result reaches the operator as the tool's own message.
- The probe evidence is kept with the run.

**Non-Goals:**

- Fixing the JSON print path dropping the product's not-offered warning (#1080).
- Fixing the embeddings chunk-limit failure (#1081); the preflight catches it instead.
- Changing the product's tool composition or settings contract.

## Decisions

### D1 — Keep the plain-print binding probe, add two focused probes

The binding probe stays exactly as it was, because only the plain print path exposes the not-offered
warning, and its limit-stop pass is still valid for composition. The tool list is proved by a second
plain-print session that asks the product to filter to a deliberately unknown `--tools` name. The
product composes the real registry, then exits 2 with `available: <names>` before any model request.
`semantic_search` in that list is the composed list, with no model dependence and no token spend.

Alternative rejected: infer the tool list from the model's behaviour. A model that never calls the
tool would make an absent tool indistinguishable from a disobedient model, and the review asked for
an explicit list check.

### D2 — One real search through the JSON path

A third probe runs `-p --json --yolo --no-session` with the home, `--tools read --extra-tools
semantic_search`, a bounded wall clock and a prompt that asks for one `semantic_search` call in the
first repo. The prompt names the query. `--tools read` plus `--extra-tools semantic_search` narrows
the model's choices to reading or searching, and also makes composition fail before the model request
when the tool is not registered. The harness parses `tool_call_start`/`tool_call_result` pairs.

It passes only when a linked result is not an error and its rendered output has at least one
`path:start-end` hit. An `isError` result is reported with the tool's own output, so an `HTTP 400`
reaches the operator verbatim. An empty result is reported with the tool's own "No indexed files
match" message. A probe with no `semantic_search` call is a failure, not a pass.

Alternative rejected: a plain print search. Plain print does not emit the structured tool result, so
the harness could not tell a hit from an error or from a model answer.

### D3 — The adapter runs all three probes in one container

The SWE-bench adapter writes one container script that runs the three commands in sequence and keeps
`preflight-<probe>.log`, `preflight-<probe>.out` and `preflight-<probe>-exit-code` for each. The
orchestrator still sees one adapter `--preflight` decision; the adapter validates all three and exits
nonzero with the failing probe's message. The search probe's repository is the image's `/testbed`, so
the index it builds is the instance's own repo.

Alternative rejected: three container starts. One image and one mount are enough, and the three probes
share the same prepared home and environment.

## Risks / Trade-offs

- [The model ignores the search instruction] -> The probe fails before the sample with an explicit
  "did not call semantic_search" reason, so the operator can rerun rather than spend the sample. The
  prompt is direct and the tool choice is narrowed with `--tools read --extra-tools semantic_search`.
- [The probe spends a few tokens] -> The call and step limits bound it, and preflight tokens stay out
  of the summary; a failing probe still costs far less than 50 instances.
- [The first instance repo has no searchable text] -> The preflight fails on the empty result, which
  is the intended signal that the tool cannot serve this sample.
- [The tool list probe name becomes reserved] -> It is a deliberately unknown core-style name under
  `--tools`; the product rejects it before any model call, and the test pins the parsing.

## Migration Plan

No data migration. The change is harness-only and takes effect on the next run.

## Open Questions

None. The behavior is fully specified by the two modified requirements; no in-force ADR is revisited.
