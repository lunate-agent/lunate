## Context

`scripts/eval/swebench_execution.py` embeds one file that runs inside an official instance image: the
patch collector. The instance images are not uniform: the ids that ship Python 3.6 do not have
`from __future__ import annotations` (3.7), so the collector #1091 wrote dies on its first line and the
run records `patch collector failed (exit 1)` for a patch the model did write.

```
Host                     Instance container (/testbed)
----                     ------------------------------
swebench.py
  └─ run_instance  ─────► docker run ─► run.sh
                                       ├─ lunate -p --json ... ─► trajectory.jsonl / lunate.log
                                       ├─ collect_patch.py ────► patch.diff
                                       │     (3.6: SyntaxError on line 1)
                                       └─ collector-exit-code
  ◄────────────────────────────────────┘
  └─ write_predictions ─► predictions.jsonl
```

The floor is set by the image, not by the host: only the file the adapter drops into the instance runs
under the image's `python3`; the adapter and the orchestrator keep running under the operator's
interpreter. The change is therefore confined to that one embedded source and the check that pins it.

## Goals / Non-Goals

**Goals:**

- The collector source defines and runs on Python 3.6, including the standard-library calls it makes.
- A test fails, without needing a 3.6 interpreter, on the future import, an annotation 3.6 evaluates and
  a `subprocess` keyword 3.6 rejects, so a later convenience cannot raise the floor silently.
- Where a 3.6 interpreter exists, the collector is executed on it, and the pre-#1105 form is executed to
  prove the interpreter really is 3.6.

**Non-Goals:**

- Making the harness's own Python modules run on 3.6; they run on the host.
- Changing the patch format, the collector's artifacts, the instance row, the summary schema, or the
  agent's exit code. #1091's failure reporting stays as it is.
- Installing a Python 3.6 in the CI gate, or running an official image in it.

## Decisions

### Quote the annotation instead of deferring it, and target 3.6

The collector's only annotation is the `git` helper's return type. It becomes the string
`"subprocess.CompletedProcess[bytes]"`: a string annotation is never evaluated, so 3.6 keeps the
byte-typed intent without a future feature it does not have. The alternative -- dropping annotations
altogether -- is 3.6-safe too, but it loses the type and gives the check nothing to enforce; the
alternative of `typing.List`-style forms is not needed for one annotation and reads worse than the
quoted form the card names.

### A quoted annotation is not enough: 3.6 also rejects `capture_output` and `text`

`subprocess.run(capture_output=True)` is 3.7. Verified on CPython 3.6.15, the collector's
`capture_output=True` raises `TypeError: __init__() got an unexpected keyword argument 'capture_output'`
once the future import is gone, so a change that only touched the annotation would move the failure from
a `SyntaxError` on line 1 to a `TypeError` on line 8 and still lose the patch. The collector therefore
passes `stdout=subprocess.PIPE, stderr=subprocess.PIPE`, which every 3.6 accepts, and the check rejects
either keyword so the next collector cannot reintroduce it.

### The floor is pinned statically, executed where an interpreter exists

The check is one function with four parts, all on the parsed source:

```
collector source ──► ast.parse(feature_version=(3, 6))
                     ├─ no `from __future__ import annotations`
                     ├─ every annotation: a string, or `typing`-rooted only
                     ├─ no evaluated PEP 585 subscript at module level
                     └─ no `subprocess` keyword added after 3.6
```

`ast.parse(feature_version=(3, 6))` rejects syntax 3.6 cannot compile, but it accepts a subscript it
would fail to evaluate, so the remaining parts walk the tree: annotations must not contain a subscript
outside a `typing` name or a `|` union (PEP 604), a module-level subscript is rejected as before, and a
call on the `subprocess` module must not carry `capture_output` or `text`. No interpreter is needed, so
the gate enforces the floor on every run; a host with a 3.6 executes the collector as well, and a host
without one still runs the check that the card asks for.

The alternative -- executing on a 3.6 in the gate -- was rejected. `python-build-standalone` publishes no
3.6 build (its install-only artifacts start at 3.8), so the gate would need a source build (minutes per
run, and 3.6.15 predates the current toolchain) or a bootstrap through conda/micromamba (another
unverified download beside the 3.8 one #1091 already pins and checksums). The executed proof stays on
the 3.8 the gate installs, which is what shows the collector collecting a patch on an old interpreter;
the 3.6 floor is what the static check pins, and the collector was executed on a real CPython 3.6.15
while this change was written.

### One interpreter lookup, oldest first

The executing tests already find `LUNATE_PYTHON38` or `python3.8`; they now also look for
`LUNATE_PYTHON36` or `python3.6` and take the 3.6 first, because the point of the test is the oldest
interpreter present. A variable that is set and holds another version fails the test rather than
skipping it, the rule #1091 introduced: a leg that lost its interpreter cannot pass silently. The CI
step keeps setting `LUNATE_PYTHON38`, so the executed proof is unchanged there and the new 3.6 tests
skip with their reason.

## Risks / Trade-offs

- [A post-3.6 library API the deny list does not name could still fail on an image.] -> The check names
  the two `subprocess` keywords verified to raise on 3.6 and the source uses nothing newer; a host with a
  3.6 executes the collector, and the failure is now reported as a collector failure with its traceback
  (#1091), not as an empty patch.
- [The static check can be stricter than 3.6.] -> It only rejects forms that are 3.6-intolerant: a
  `typing`-rooted subscript (`typing.List[bytes]`) and a plain `str` annotation both pass.
- [A 3.6 executed check skips in the CI gate.] -> The gate's 3.8 execution still proves the collector runs
  and collects; the floor is proven by the static check plus the local 3.6 run recorded in the pull
  request.
- [The next image could ship an even older Python.] -> #1091's failure reporting keeps that visible as a
  collector failure with its traceback, and lowering the floor is then a one-line parse change plus its
  test.

## Migration Plan

No data migration. The collector is regenerated per instance run, so the next run writes the 3.6 source.
Committed evidence of earlier runs keeps its shape; a 3.6 image's `collector.log` still holds the old
`SyntaxError`, which is now readable as the harness failure it was.

## Open Questions

None. No in-force ADR constrains which Python a generated benchmark helper targets or how the harness
checks it. The change is contained in `scripts/eval/`, `tests/scripts/`, `eval/README.md` and a comment
in `.github/workflows/ci.yml`.
