## Context

The benchmark harnesses build a prepared `LUNATE_HOME` from the pinned arm definition. For an on arm,
`semantic_search_home_files` copied the provider preset's literal fields. OpenRouter's preset declares
`baseUrl` plus `baseUrls.systemone`, so the generated entry had no `openai-chat` URL and the product
correctly declined the tool. The JSON print path hides the product's warning, so the run still wrote a
plausible summary. The pinned embeddings id `openrouter/openai/text-embedding-3-small` is also absent
from the embedded models.dev snapshot, which would fail model resolution before the family URL.

The harness is a Python driver around the product CLI. The product is not changed: its warning and
tool-decline behaviour is already correct; the missing warning in `--json` is #1080.

```mermaid
sequenceDiagram
    participant Run as swebench_run / doc_search
    participant Home as Prepared home
    participant Adapter as SWE-bench adapter
    participant Lunate as Lunate (plain -p)
    participant Sample as Sample run
    Run->>Home: render settings, providers, optional models
    Run->>Adapter: preflight first instance with home
    Adapter->>Lunate: probe session (no --json)
    Lunate-->>Adapter: stderr warning absent or not-offered
    Adapter-->>Run: pass / fail with reason
    alt warning present
        Run-->>Run: stop before sample, name arm and reason
    else warning absent
        Run->>Sample: run pinned sample questions/instances
    end
```

## Goals / Non-Goals

**Goals:**

- A generated on home's provider entry serves every family its profile can resolve, derived from the
  preset rather than a hand-picked key list.
- The pinned OpenRouter embedding profile resolves through the product's normal user-catalog path.
- Both harnesses fail before sample spend when an on arm would run without `semantic_search`.
- A C# test proves the generated home produces an `EmbeddingsBinding`, not just JSON structure.

**Non-Goals:**

- Fixing the JSON print path dropping warnings (#1080).
- Changing `semantic_search`, its settings contract or the embedded models.dev snapshot.
- Re-running the benchmark; the card's maintainer steps do that after merge.

## Decisions

### D1 — Derive the default-family URL instead of copying only `baseUrls`

The home builder adds the preset's `baseUrl` under the preset adapter's default family when `baseUrls`
is present but lacks that family. OpenRouter therefore gets both `openai-chat` (the root URL) and
`systemone` (its declared URL). This mirrors `ProviderEntry.Families`, which already treats `baseUrl`
as declaring the default family even when other families are declared.

Alternative rejected: hand-listing `openai-chat` for each preset in the harness. That would drift from
`src/Lunate.Ai/providers.json`, exactly the failure this card is about.

### D2 — Carry a user `models.json` overlay only when the pinned model is not embedded

The embedded catalog has OpenAI's embedding models and Google's, but no OpenRouter embedding entry.
The home therefore carries a schema-2 user catalog overlay whose entry re-keys the catalog's
`text-embedding-3-small` facts under `openrouter/openai/text-embedding-3-small`, with the OpenRouter
wire id, `openai-chat` family and `embeddings` capability. The adapter copies this optional third file
beside `settings.json` and `providers.json`. A model already in the embedded catalog needs no overlay;
the helper returns only the files the arm needs.

Alternative rejected: adding an OpenRouter entry to the generated `src/Lunate.Ai/models.json`. That file
is a committed models.dev snapshot (#ADR-0022); an entry models.dev does not serve would be silently
lost on the next regeneration and would make `scripts/update-models.sh --check` dishonest.

Alternative rejected: switching the pinned route to a Google embedding model. It would work in the
catalog but reintroduce the Google-key dependency #1062 removed.

### D3 — The home reaches the mounted instance directory

The adapter writes the prepared files into the run root for evidence and into each instance's own
run directory, which is the directory mounted as `/lunate-run`; the preflight directory gets the
same treatment. Before this change only the run root held them, so a correct home could still be
absent from the container's `LUNATE_HOME`.

### D4 — Preflight through the plain print path

The doc-search harness runs a probe with the arm's home and no `--json`; the swebench orchestrator asks
the adapter to run the same probe in one official instance image. The probe uses a short wall-clock
limit: tool composition happens before the run loop, so the product's warning (when present) is written
even when the limit stops the probe. The harness looks for the product's stable
`semantic_search is enabled but` prefix and fails with the arm name and the warning. A warning-free
probe that ends by the time limit is a pass; the probe does not create a question row or instance row.

Alternative rejected: inspecting the actual sample's JSON trajectory. It never carries the warning
today (#1080), and requiring a model to call the tool would make the preflight depend on model
behaviour rather than configuration.

### D5 — Test the binding at the product boundary

A generated-home fixture under `tests/fixtures/` is checked against the Python builder and then loaded
by a C# test through `SettingsStore`, `ProviderStore`, `ModelCatalog` and `EmbeddingsUsage.TryResolve`.
The Python test pins the bytes the harness writes; the C# test proves the product accepts them. A
purely structural Python assertion would repeat the original mistake of assuming the profile resolves.

## Risks / Trade-offs

- **Probe cost or latency** -> The probe uses a one-second wall-clock limit and no sample prompt; a
  normal on arm pays one container start for the swebench preflight and one short CLI start for
  doc-search.
- **The product's warning text drifts** -> The harness keys on the stable prefix and tests a real
  warning string; a product change to that sentence updates one constant and its test.
- **The model overlay's facts drift from the embedded OpenAI entry** -> The builder derives
  context/output/pricing from that entry at render time; the fixture and C# binding test fail if the
  derivation breaks.
- **A preflight passes but the sample still lacks the tool** -> The probe uses the same home and binary
  the sample receives; the C# binding test pins the same generated home.

## Migration Plan

No stored format or product behaviour changes. A later benchmark run uses the new home files and stops
early if an on arm cannot bind. Rollback is deleting the change; existing run summaries are unchanged.

## Open Questions

None. The missing JSON warning and the benchmark re-run stay with #1080 and the card's maintainer steps.
