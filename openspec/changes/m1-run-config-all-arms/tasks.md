# Tasks

## 1. M1 config and prompt-class home (test first)

- [ ] 1.1 Add tests that `eval/swebench/m1.json` declares the eight `(arm, model)` pairs over
      `instances.txt`, names `promptClass: "small"` only on the overlay arms and keeps FreeHand's
      commit and version sourced from `eval/swebench/freehand.json`.
- [ ] 1.2 Add `promptClass` validation and prepared-home support, and record it in the arm summary
      and instance row.
- [ ] 1.3 Commit `eval/swebench/m1.json` with the eight arms and shared `limits`.

## 2. Shared limits across all arms

- [ ] 2.1 Add tests that all eight M1 arms resolve identical limits, that FreeHand's effective
      `max_turns` is the shared 50-step ceiling even against a pin value of 1000, and that the
      ceiling reaches each arm tool.
- [ ] 2.2 Implement shared limit resolution and wire `--max-steps` through the adapter to Lunate,
      the ceiling and cost cap to `mini-swe-agent`, and the ceiling, cost cap and timeout to
      FreeHand.
- [ ] 2.3 Add tests that the base arm runs with no class home, a malformed or baseline class is
      refused, and the overlay arm passes no framing or hint.

## 3. Docs, verification and archive

- [ ] 3.1 Document `eval/swebench/m1.json`, shared limits and the class arm in `eval/README.md`.
- [ ] 3.2 Run the touched Python test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [ ] 3.3 Write `changes/<pr>.md` under `### Development` and archive the change as the last
      commit.
