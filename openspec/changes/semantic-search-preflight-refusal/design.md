## Context

`#1082` made an enabled optional tool whose usage cannot bind refuse the startup: print mode exits 2
with one line, `semantic_search is enabled in 'tools.extra' but ...`, and composes no session. Both
benchmark preflights predate that change and recognise the binding check by the warning line it
replaced (`semantic_search is enabled but ... is unavailable, so the tool is not offered`). The
probes still fail — a refusal is a nonzero exit the binding check rejects anyway — but the reason they
report names no line, and the archived specs describe a message the product no longer prints.

```mermaid
sequenceDiagram
    participant Run as swebench.py / doc_search.py
    participant Probe as Lunate -p (plain print, prepared home)
    Run->>Probe: compose with the on arm's home, no tool flag
    alt home binds embeddings
        Probe-->>Run: exit 0 (or the run limit), tool set composed
        Run->>Run: continue to the tool-list and real-search probes
    else usages.embeddings cannot bind
        Probe-->>Run: exit 2, "semantic_search is enabled in 'tools.extra' but ..."
        Run-->>Run: stop before the sample, name the arm and that line
    end
```

## Goals / Non-Goals

**Goals:**

- The binding check names the failure an on arm actually hits: the product's startup refusal line.
- One helper decides what a refusal looks like, shared by both harnesses.
- The two harness specs describe the check the code performs.

**Non-Goals:**

- Changing the product's refusal, its exit code or its message.
- Changing the probes' shape, their flags, or the tool-list and real-search checks.
- Re-running the benchmarks; the card's maintainer steps do that after the merge.

## Decisions

The refusal is recognised by its own stable prefix, `semantic_search is enabled in 'tools.extra' but`,
because the tail carries the provider's resolution error and differs per defect. A refusal is looked
for before the exit code so the operator reads the product's line rather than an exit number: print
mode uses exit 2 for every usage error, so the code alone cannot distinguish a refused home from a
malformed invocation. The exit code stays a check of its own; a session that exits nonzero without
the line is still a failed binding probe, reported with its own last stderr line.

The plain-print binding probe stays plain print. It no longer exists because the JSON path dropped the
warning (`#1080` fixed that); it exists because a short plain session is the cheapest way to compose
the home's tool set and neither probe needs JSON to see a refusal on stderr.

## Risks / Trade-offs

- The helper matches prose, so a product rewording breaks the binding check's *message*; the exit-code
  check keeps the failure itself. The spec pins the prefix, so the next change that rewords the
  refusal updates both in the same delta.
