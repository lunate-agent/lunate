## Why

#1091 made the patch collector safe on the images that ship Python 3.8, with
`from __future__ import annotations`. Those images are not the oldest in the dataset: the official
images for the instance ids that ship Python 3.6 do not have that future feature, so the collector dies
on its first line.

```
File "/lunate-run/collect_patch.py", line 1
    from __future__ import annotations
    ^
SyntaxError: future feature annotations is not defined
```

On run `framed-arms-1094` that is 15 of 50 instances reporting `patch collector failed (exit 1)` and a
missing patch — even where the model wrote one — so the framed arm's numbers are confounded with a
harness bug (#1105). It is the same class of loss as #1088 and #1091: a harness failure read as a model
result.

## What Changes

- The collector the adapter writes into an instance targets Python 3.6: no
  `from __future__ import annotations` (3.7), no PEP 585/604 annotation the interpreter evaluates at
  definition time (annotations are quoted or `typing`-based), and no `subprocess` keyword the images'
  3.6 does not know.
- A test parses the collector as Python 3.6 syntax and rejects each of those forms — the future import,
  an evaluated PEP 585 subscript or PEP 604 union in an annotation or at module level, and a 3.7-only
  `subprocess` keyword — so a later convenience cannot raise the floor again before a fifty-instance run.
- Tests that execute the collector and its pre-fix form accept a Python 3.6 interpreter
  (`LUNATE_PYTHON36` or `python3.6` on `PATH`) and run there; the CI gate keeps its Python 3.8 leg, the
  oldest interpreter a standalone build exists for, and executes the collector with it.
- `eval/README.md` names 3.6 as the collector's floor and how the check pins it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: the patch collector runs on Python 3.6, the oldest interpreter an official image
  ships, and the collector's check pins that floor instead of deferring annotations with a 3.7 future
  feature.

## Impact

- `scripts/eval/swebench_execution.py` — the collector source the adapter writes into an instance.
- `tests/scripts/test_swebench_adapter_preflight.py` — the floor check and the executing checks.
- `.github/workflows/ci.yml` — the comment and step name of the existing Python 3.8 leg, which stays
  the executed check.
- `eval/README.md`.
- No product (C#) code, no public API, no new NuGet package, no session-format change, no container run.
