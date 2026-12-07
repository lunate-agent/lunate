## 1. Tests first

- [x] 1.1 Replace the collector's Python 3.8 check with a Python 3.6 check: parse at
      `feature_version=(3, 6)`, reject `from __future__ import annotations`, reject an annotation that is
      not a string or `typing`-rooted, reject a module-level PEP 585 subscript, and reject a
      `subprocess` keyword 3.6 does not accept (`capture_output`, `text`).

- [x] 1.2 Add a test that the check fails a collector carrying each rejected form, naming it, so the
      check cannot pass everything and stay green.

- [x] 1.3 Make the executing tests take the oldest interpreter on the host: `LUNATE_PYTHON36` or
      `python3.6` first, then `LUNATE_PYTHON38` or `python3.8`, and fail rather than skip when a named
      variable holds another version.

- [x] 1.4 Add a 3.6-only test that executes the pre-#1105 collector form and requires
      `SyntaxError: future feature annotations is not defined`, so a host with a 3.6 proves the floor by
      execution.

- [x] 1.5 Confirm each new test fails before the collector change: the floor check on the current source
      (future import, unquoted PEP 585 annotation, `capture_output`), and the 3.6-executed collector on
      CPython 3.6.15.

## 2. The collector

- [x] 2.1 Rewrite the collector source for Python 3.6: no future import, the `git` return annotation as a
      string, and `stdout`/`stderr` pipes instead of `capture_output=True`.

- [x] 2.2 Execute the new collector with CPython 3.6.15 over a repository holding a tracked edit, an
      untracked new file and a crash dump; assert exit 0 and the patch content.

## 3. Docs, gate comment and tasks

- [x] 3.1 Update `eval/README.md`: the collector's floor is 3.6, how the check pins it, and which
      interpreter the CI gate executes.

- [x] 3.2 Update the `platform` job's Python 3.8 comment and step name in `.github/workflows/ci.yml` so
      it says what the leg is now: the executed check on the oldest interpreter a standalone build
      exists for, not the collector's floor.

- [x] 3.3 Run the touched test class, `openspec validate swebench-collector-python36 --type change
      --strict` and `openspec validate --all --strict`.

- [x] 3.4 Add the change line to `changes/<pull-request-number>.md`.

- [x] 3.5 Archive the change with `openspec archive swebench-collector-python36 --yes` as the last
      commit. The review reopened it for the missing per-version container preflight, so the revert
      restores this change and 4.6 redoes the archive.

## 4. The per-version container preflight (rework after review)

- [x] 4.1 Tests first: the adapter's preflight reads each sample image's `python3`, executes the
      collector once per distinct `major.minor` version, writes the record under the run tree, and
      writes no instance row, patch or prediction; a repeated version is probed but not executed.

- [x] 4.2 Tests first: a version whose collector exits nonzero stops the preflight, naming the
      version, the image, the instance and the collector's own output.

- [x] 4.3 Tests first: the orchestrator preflights the collector over the whole sample before the
      first instance call, starts no instance after a failure, does not preflight a baseline-only or
      merge pass, and reuses the recorded pass on `--resume`.

- [x] 4.4 Add the adapter's `--collector-preflight` mode and the module that probes the images and
      executes the collector per distinct version, removing an image it pulled once probed.

- [x] 4.5 Call the mode from the orchestrator before the arms, keep its record under the run tree,
      and raise the preflight error that names the version and stops the run.

- [x] 4.6 Document the preflight in `eval/README.md` and the run-tree evidence table, run the touched
      test classes and the fast gate, `openspec validate --all --strict`, then re-archive the change
      with `openspec archive swebench-collector-python36 --yes` as the last commit.

## 5. The unreadable-version failure names the instance (rework after review)

- [x] 5.1 Tests first: the unreadable-version test asserts the image, the instance it was read from
      and the container's own output, in both the run's message and the recorded failure.

- [x] 5.2 Pass the instance id into `python_version`, so one failure path cannot name the image and
      the output while omitting the sample row the requirement names.

- [x] 5.3 Give `test_swebench_collector_preflight.py` its `unittest.main()` entry point, as its sibling
      SWE-bench test modules have one, so the suite the gate runs executes these tests.

- [x] 5.4 Run the touched test classes and the fast gate, `openspec validate --all --strict`, then
      re-archive the change with `openspec archive swebench-collector-python36 --yes` as the last
      commit.
