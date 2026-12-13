## 1. The build record in the instance evidence

- [x] 1.1 Add the `--version` probe to the adapter's generated instance script, before the agent runs and with its failure ignored, writing `lunate-version.txt` into the instance's evidence directory.
- [x] 1.2 Record the first line of that file as the instance's `lunateVersion` in the run's `run.json`, absent (`null`) when the binary printed nothing.

## 2. The expected head and the report

- [x] 2.1 Add `--expect-head` to the orchestrator and default it to the checkout's `HEAD` at the start of a spending pass; record it as `expectedHead` in the per-arm run file and in the merged `summary.json`, so a merge pass reads the head the run recorded rather than the current checkout.
- [x] 2.2 Carry each instance's `lunateVersion` into its summary row.
- [x] 2.3 Add the pure build record (the recorded versions, the instances that recorded none, the commit each names, the verdict against the expected head) and set it per arm; a build is the expected head only when every row recorded one that names it.
- [x] 2.4 Render a `Build` column in `summary.md`: each arm's recorded build, flagged when it is not the expected head, `absent` when nothing was recorded, and the expected head printed with the run's header.

## 3. Tests

- [x] 3.1 Adapter: the generated instance script writes the binary's `--version` output, and the instance record carries its first line as `lunateVersion`; a binary that prints nothing leaves the record absent and the instance completes.
- [x] 3.2 Report: the rendered summary prints each arm's recorded build, flags a build that is not the expected head, and reports an absent record as absent rather than as a match.
- [x] 3.3 Orchestrator: `--expect-head` reaches the arm file and the merged summary as `expectedHead`, and a merge pass carries the run's recorded head rather than re-reading the checkout.

## 4. Documentation, verification, archive

- [x] 4.1 `eval/README.md`: the run tree table gains `lunate-version.txt`, and the run/report sections say what `lunateVersion`, `expectedHead` and the `Build` column mean.
- [x] 4.2 Add `changes/<pr>.md`, run the named Python tests and `openspec validate eval-build-provenance --type change --strict`.
- [x] 4.3 Sync the delta spec and archive as the last commit.
