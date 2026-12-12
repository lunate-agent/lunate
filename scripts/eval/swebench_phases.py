"""The four phases a ``-p`` run's steps fall into, read from the run's own event stream.

ADR-0048 decision 6 pairs the overlay's arms, and what the pair is asked about is where the steps
go: #1044's template cut ``explore`` and ``after-fix`` while the unframed arm kept working past the
fix. A step is one model call, so the four phases partition an arm's ``steps`` exactly and each
step's tokens travel with it. The classification is small enough to check one trajectory by hand:

- ``edit`` — the step issued ``edit`` or ``write``.
- ``verify`` — after the run's first edit, the step issued ``bash`` running a test command.
- ``explore`` — every other step before that first edit: reading, searching, and the failing run
  that reproduces the issue, which the overlay's first step asks for.
- ``after-fix`` — every other step after it: the churn past the fix that the overlay's fourth
  step, "stop when verified", is meant to remove.

The phase a step is *not* given from its tool calls follows the run's progress at that step, so a
run that only reads stays in ``explore`` and a run that only re-reads after its fix lands in
``after-fix``. Nested subagent calls count with the step that issued them, like any other call.
"""

from __future__ import annotations

import json

PHASES = ("explore", "edit", "verify", "after-fix")
EDIT_TOOLS = ("edit", "write")
SCAN_TOOL = "bash"
# The test commands the SWE-bench instances' repositories run, by the tool the command invokes. A
# command running one of these is the run reproducing (before its first edit) or verifying (after).
VERIFY_COMMANDS = (
    "pytest",
    "unittest",
    "tox",
    "bin/test",
    "runtests.py",
    "manage.py test",
    "dotnet test",
    "npm test",
    "yarn test",
    "pnpm test",
    "go test",
    "cargo test",
    "make test",
    "phpunit",
    "mvn test",
    "gradle test",
    "rspec",
    "ctest",
)


def empty_totals() -> dict:
    """Every phase at zero: the shape a row, an arm and the rendered report all read."""
    return {phase: {"steps": 0, "inputTokens": 0, "outputTokens": 0} for phase in PHASES}


def new_step(input_tokens: int, output_tokens: int) -> dict:
    """One counted model call, before its tool calls name its phase.

    ``editCalls`` and ``failedEditCalls`` carry what the step's ``edit``/``write`` calls did, which
    is the arm's failed-edit rate: a step whose edit calls all failed is one failed edit step.
    """
    return {
        "phase": None,
        "inputTokens": input_tokens,
        "outputTokens": output_tokens,
        "editCalls": 0,
        "failedEditCalls": 0,
    }


def count_edit_call(step: dict) -> None:
    """One ``edit``/``write`` call the step issued, before its result is known."""
    step["editCalls"] += 1


def count_edit_result(step: dict, failed: bool) -> None:
    """The outcome of one edit call: a failed step is one whose edit calls all failed."""
    if failed:
        step["failedEditCalls"] += 1


def tool_phase(tool_name: str | None, arguments: object) -> str | None:
    """The phase a tool call marks its step with, or ``None`` when it marks nothing."""
    if tool_name in EDIT_TOOLS:
        return "edit"
    if tool_name == SCAN_TOOL and runs_tests(arguments):
        return "verify"
    return None


def runs_tests(arguments: object) -> bool:
    """Whether a ``bash`` call's arguments run a test command, so the step is verification."""
    command = bash_command(arguments)
    if not command:
        return False
    lowered = command.lower()
    return any(pattern in lowered for pattern in VERIFY_COMMANDS)


def bash_command(arguments: object) -> str | None:
    """The ``command`` a ``bash`` call's argument JSON names, or ``None`` when it names none."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except ValueError:
            return None
    if not isinstance(arguments, dict):
        return None
    command = arguments.get("command")
    return command if isinstance(command, str) else None


def mark_step(step: dict, phase: str | None) -> None:
    """Attribute one tool call's phase to its step; an edit outranks a test beside it."""
    if phase is None or step["phase"] == "edit":
        return
    if phase == "edit" or step["phase"] is None:
        step["phase"] = phase


def phase_totals(steps: list[dict]) -> dict:
    """The four phase totals over the step list, in event order.

    A step that issued no phase-defining call takes the phase of the run's progress: ``explore``
    before the first edit and ``after-fix`` once one happened. A test step before the first edit is
    the run reproducing the issue, so it counts as ``explore`` rather than ``verify`` — the
    overlay asks for that run first, and only a test after the fix is the verification.
    """
    totals = empty_totals()
    mutated = False
    for step in steps:
        phase = step["phase"]
        if phase == "edit":
            mutated = True
        elif phase == "verify" and not mutated:
            phase = "explore"
        elif phase is None:
            phase = "after-fix" if mutated else "explore"
        totals[phase]["steps"] += 1
        totals[phase]["inputTokens"] += int(step["inputTokens"])
        totals[phase]["outputTokens"] += int(step["outputTokens"])
    return totals


def is_edit_tool(tool_name: object) -> bool:
    """Whether a tool call edits a file, so its step is an edit step and its failure is counted."""
    return tool_name in EDIT_TOOLS


def edit_totals(steps: list[dict], phases: dict) -> dict:
    """The arm's edit steps and failed edit steps: the pair the failed-edit rate is read on.

    The denominator is the ``edit`` phase's step count, so the numerator can never exceed it and the
    rate is the card's "failed edit steps over edit steps". A step that issued a failed and a
    successful edit is an edit step but not a failed edit step: an edit of it landed.
    """
    failed = sum(
        1
        for step in steps
        if step["phase"] == "edit"
        and step["editCalls"] > 0
        and step["failedEditCalls"] == step["editCalls"]
    )
    return {"editSteps": int(phases["edit"]["steps"]), "failedEditSteps": failed}


def sum_totals(rows: list[dict]) -> dict:
    """The four phase totals over an arm's rows, each row carrying its own ``phases``."""
    totals = empty_totals()
    for row in rows:
        phases = row.get("phases") or {}
        for phase in PHASES:
            counts = phases.get(phase) or {}
            for field in ("steps", "inputTokens", "outputTokens"):
                totals[phase][field] += int(counts.get(field) or 0)
    return totals
