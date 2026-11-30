## 1. Lane-scoped weight lookup

- [x] 1.1 `scripts/test-parallel.sh`: `VERIFY_SHARD_RID` (default `${RID:-}`) with
      `verify_shard_row` / `verify_shard_weight` / `verify_shard_primary_weight` reading
      `<key>@<rid>` first, then the lane-agnostic `<key>`, then the default weight.
- [x] 1.2 `scripts/test-parallel.sh`: `verify_shard_stale_rows` checks a lane-scoped row on its
      project and reports it as written; `verify_shard_lanes` lists the lanes the table records for,
      reading only rows whose value is a number so the header's prose names no lane.
- [x] 1.3 Gate self-test: a lane with no rows of its own partitions exactly as the lane-agnostic
      scope, and a lane-scoped project row moves its own lane and no other.

## 2. Recorded Windows pre-load

- [x] 2.1 `scripts/verify-shard-weights.tsv`: header text describing the row scopes, plus
      `#primary@win-x64	575` quoted from run 46242361928's `verify-timing-win-x64-1-of-4` artifact
      (796 s wall time − 221 s of tests).
- [x] 2.2 `scripts/verify-shard-weights.tsv`: record the number's provenance and fold the same run's
      `verify-timing-win-x64-<shard>-of-4-<pass>-projects.jsonl` records into `<project>@win-x64` rows
      (the slower of a project's two culture passes), so the Windows lane's project weights are its own
      recorded times rather than the reference run's.

## 3. The fold writes its lane's rows

- [x] 3.1 `scripts/shard-weights.sh weights --from`: writes `<project>@<rid>` and `#primary@<rid>` for
      the lane its records name, keeps every row the fold did not write in the scope it was in, and
      names the lane in the preamble and the summary line.
- [x] 3.2 `scripts/shard-weights.sh weights --from`: refuses a directory whose project records name
      more than one lane, naming the lanes it found.
- [x] 3.3 `scripts/shard-weights.sh --self-test`: covers the lane-scoped fold, another lane's and the
      lane-agnostic rows surviving it, and the mixed-lane refusal.
- [x] 3.4 `scripts/shard-weights.sh`: `record` folds a Windows module path's backslashes to the form
      the root comparison reads, and the fold maps the doubled absolute dll path a pre-#1064 Windows
      record carries back to the `lunate.slnx` project, so a folded row is never an absolute path.
      The self-test pins both shapes.

## 4. The gate checks every lane

- [x] 4.1 `scripts/gate-tests.sh`: iterates the lane-agnostic scope plus every RID the table names and
      runs completeness, non-overlap, determinism, the `#primary` requirement, the longest-processing-time
      bound and the third at the Ubuntu and Windows count against each, naming the lane in every failure.
- [x] 4.2 `scripts/gate-tests.sh`: the macOS two-shard comparison and the pole report stay on the
      lane-agnostic rows, and each lane's planned loads are printed (the Windows lane reports
      645/646/646/644 s of 2581 s, a 25.0 % pole; the reference rows with only the Windows pre-load
      planned 861/960/860/856 s of 3537 s).
- [x] 4.3 `scripts/gate-tests.sh` self-tests: a lane whose own `#primary` row puts one shard over the
      third fails naming that lane while the lane-agnostic scope stays inside it; a stale lane-scoped
      row is reported; a row for a lane the workflow does not run fails the gate.

## 5. Documentation

- [x] 5.1 `.github/workflows/ci.yml`: the verify matrix's comment describes lane-scoped rows.
- [x] 5.2 `CONTRIBUTING.md`: the table's description names the row scopes and the per-lane fallback.
      `docs/dev/guide.md` describes no shard weights, so it carries no change.
- [x] 5.3 `changes/1067.md`: the changelog fragment, with the recorded before numbers, the Windows
      rows and planned loads, and the one thing this pull request cannot measure (a push run on `main`).
- [x] 5.4 `openspec/changes/per-lane-verify-shard-weights/{proposal,design}.md`: the Windows project
      rows land with the pre-load, and the scenario for a recorded module path folded onto a solution
      project.

## 6. Verification

- [x] 6.1 `bash scripts/shard-weights.sh --self-test`, `bash scripts/shard-timing.sh --self-test`,
      `bash scripts/gate-tests.sh`, and the python tests pinning them
      (`test_shard_weights.py`, `test_verify_project_recording.py`, `test_gate_self_test_report.py`,
      `test_verify_step_report.py`).
- [x] 6.2 `openspec validate per-lane-verify-shard-weights --type change --strict`.
- [x] 6.3 Archive as the branch's last commit.
