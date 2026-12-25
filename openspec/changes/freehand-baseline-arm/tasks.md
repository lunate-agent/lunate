# Tasks

## 1. FreeHand config and staging (test first)

- [ ] 1.1 Add `eval/swebench/freehand.json` pinned to commit
      `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c`, with `provider: "openai-chat"` and the
      opencode-go OpenAI-compatible `api_base`.
- [ ] 1.2 Add tests that the config parses, pins the commit, names the provider and uses the
      opencode-go `api_base`.
- [ ] 1.3 Implement `scripts/eval/swebench_freehand.py` staging from the pinned commit into the
      session-dir shape, with a local-source injection for tests.

## 2. Container-only execution and patch collection

- [ ] 2.1 Add a test that the FreeHand launcher is the container engine's `run` command and
      never executes FreeHand on the host.
- [ ] 2.2 Add a test that the patch is collected as a `git diff` of the workdir and that the arm
      ignores any patch reported by FreeHand.
- [ ] 2.3 Implement the container script, `git diff` patch collector and official-evaluation
      handoff for the FreeHand arm.

## 3. Result, stop reasons and pricing

- [ ] 3.1 Add tests that `done` maps to a completed run, `max_turns`/`max_cost_usd`/`context_full`/
      `error` map to failures with the reason preserved, and a missing `meta.json` is a
      `no_session` infrastructure failure.
- [ ] 3.2 Add tests that spend comes from `meta.json` `cost_usd` and the price pre-flight accepts
      a FreeHand arm without a registry price.
- [ ] 3.3 Implement the result reader, stop-reason mapping, missing-meta classification and
      pricing integration.

## 4. Harness selection, docs and archive

- [ ] 4.1 Add tests that the definition loader accepts a `freehand` arm and the runner selects it.
- [ ] 4.2 Wire `freehand` into `ARM_TOOLS`, definition validation, runner selection, CLI arm
      selection, summary rendering and price pre-flight.
- [ ] 4.3 Update `eval/README.md` with the FreeHand arm, config, staging, patch collection and
      stop-reason mapping.
- [ ] 4.4 Run the touched Python test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [ ] 4.5 Write `changes/<pr>.md` under `### Development` and archive the change as the last
      commit.
