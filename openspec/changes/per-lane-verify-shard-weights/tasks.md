## 1. Lane-scoped weight lookup

- [ ] 1.1 `scripts/test-parallel.sh`: add `VERIFY_SHARD_RID` (default `${RID:-}`) and make the project
      and `#primary` lookups read `<key>@<rid>` first, then the lane-agnostic `<key>`, then the default
      weight; keep `#primary` required for the lane-agnostic scope.
- [ ] 1.2 `scripts/test-parallel.sh`: report a lane-scoped row naming a project `lunate.slnx` no longer
      has as stale, and keep `@<rid>` rows out of the project match.
- [ ] 1.3 Gate self-test: a lane whose own `#primary` row differs from the lane-agnostic one pre-loads
      its own shard 1, and a lane with no rows of its own partitions exactly as before.

## 2. Recorded Windows pre-load

- [ ] 2.1 `scripts/verify-shard-weights.tsv`: header text describing the row scopes and the measured
      Windows pre-load, plus `#primary@win-x64	575` quoted from run 46242361928's
      `verify-timing-win-x64-1-of-4` artifact (796 s wall − 221 s of tests).
- [ ] 2.2 `scripts/verify-shard-weights.tsv`: record the provenance of that number and the fact that the
      Windows project rows still come from the reference run until a Windows run is folded.

## 3. The fold writes its lane's rows

- [ ] 3.1 `scripts/shard-weights.sh weights --from`: write `<project>@<rid>` and `#primary@<rid>` for the
      lane the records name, keep the rows the run did not cover in their scope, and name the lane in the
      preamble and in the summary line.
- [ ] 3.2 `scripts/shard-weights.sh weights --from`: refuse a directory whose project records name more
      than one lane, naming the lanes it found.
- [ ] 3.3 `scripts/shard-weights.sh --self-test`: cover the lane-scoped fold, the untouched
      lane-agnostic rows, and the mixed-lane refusal.

## 4. The gate checks every lane

- [ ] 4.1 `scripts/gate-tests.sh`: iterate the lane-agnostic scope plus every RID the table names, and
      run completeness, non-overlap, determinism, the `#primary` requirement, the longest-processing-time
      bound and the third at the Ubuntu and Windows count against each, naming the lane in every failure.
- [ ] 4.2 `scripts/gate-tests.sh`: keep the macOS two-shard comparison and the pole report on the
      lane-agnostic rows, and report each lane's planned loads.
- [ ] 4.3 `scripts/gate-tests.sh` self-tests: a fixture lane whose own rows put one shard over the third
      fails naming that lane, and the lane-agnostic partition stays inside it.

## 5. Documentation

- [ ] 5.1 `.github/workflows/ci.yml`: the verify matrix's comment describes lane-scoped rows.
- [ ] 5.2 `CONTRIBUTING.md` and `docs/dev/guide.md`: the description of the table names the row scopes
      and the per-lane fold.
- [ ] 5.3 `changes/1067.md`: the changelog fragment, with the recorded before numbers and what the
      pull request can and cannot measure.

## 6. Verification

- [ ] 6.1 `bash scripts/shard-weights.sh --self-test`, `bash scripts/shard-timing.sh --self-test`,
      `bash scripts/gate-tests.sh` and the python tests that pin them.
- [ ] 6.2 `openspec validate per-lane-verify-shard-weights --type change --strict`.
- [ ] 6.3 Archive as the branch's last commit.
