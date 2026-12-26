## 1. Container naming and collision checks (test first)

- [x] 1.1 Add tests that the semantic-search pre-flight name differs from every arm/instance run
      name after truncation for a definition with a long instance id, that a stale container under a
      pre-flight name is reported with its id and left untouched, and that a pre-flight/run name
      collision is refused before the sample starts naming both names.
- [x] 1.2 Add `preflight_container_name` beside `container_name` with a distinct prefix and the
      same sanitization and truncation, and extend `swebench_containers.py` to include pre-flight
      names, refuse truncated-name collisions, and keep its report-only behaviour.
- [x] 1.3 Add tests that the semantic-search pre-flight leaves a container owned by another live
      run untouched and names it with its id, and that a timed-out pre-flight kills only the
      container id it created.
- [x] 1.4 Update `swebench_preflight.py` to inspect its own name before starting, never remove a
      container by name, record its created container id, and kill only that id on timeout.

## 2. Docs, verification and archive

- [x] 2.1 Document pre-flight container names, collision refusal and identity-based cleanup in
      `eval/README.md`.
- [x] 2.2 Run the touched Python test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [x] 2.3 Write `changes/<pr>.md` under `### Development` and archive the change as the last
      commit.
