"""The per-phase report ADR-0048's gate is read on: steps and tokens by phase, and the verdict.

The orchestrator is ``scripts/eval/swebench_run.py``; these tests need neither Docker nor a live
model, because the phase split is read from a trajectory's own event stream and the gate from the
summary's own rows.
"""

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_phases import PHASES  # noqa: E402
from swebench_run_support import (  # noqa: E402
    mcnemar,
    print_overlay_gate,
    render_markdown,
    summarize_arm,
    trajectory_totals,
)

MODEL = "opencode-go/gpt-6-luna"


def step(input_tokens: int, output_tokens: int) -> dict:
    return {
        "type": "usage_updated",
        "usage": {"inputTokenCount": input_tokens, "outputTokenCount": output_tokens},
    }


def call(call_id: str, tool_name: str, command: str | None = None) -> list[dict]:
    arguments = {"command": command} if command is not None else {"path": "a.py"}
    return [
        {"type": "tool_call_start", "callId": call_id, "toolName": tool_name},
        {"type": "tool_call_args", "callId": call_id, "args": json.dumps(arguments)},
    ]


def result(call_id: str, is_error: bool = False) -> dict:
    return {"type": "tool_call_result", "callId": call_id, "isError": is_error, "output": ""}


def totals(events: list[dict]) -> dict:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "trajectory.jsonl"
        path.write_text(
            "\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8"
        )
        return trajectory_totals(path)


def row(
    instance: str,
    resolved: bool,
    steps: int,
    phases: dict | None = None,
    edits: tuple[int, int] | None = None,
) -> dict:
    return {
        "instanceId": instance,
        "resolved": resolved,
        "spendUsd": 0.01,
        "steps": steps,
        "inputTokens": 1000,
        "outputTokens": 10,
        "phases": phases,
        "editSteps": None if edits is None else edits[0],
        "failedEditSteps": None if edits is None else edits[1],
        "seconds": 10.0,
        "failure": None if resolved else "unresolved",
    }


def phase_counts(explore: int, edit: int, verify: int, after_fix: int) -> dict:
    """One row's phase totals with the same lane counts on every step, so a sum is checkable."""
    return {
        "explore": {"steps": explore, "inputTokens": explore * 1000, "outputTokens": explore * 10},
        "edit": {"steps": edit, "inputTokens": edit * 1000, "outputTokens": edit * 10},
        "verify": {"steps": verify, "inputTokens": verify * 1000, "outputTokens": verify * 10},
        "after-fix": {
            "steps": after_fix,
            "inputTokens": after_fix * 1000,
            "outputTokens": after_fix * 10,
        },
    }


class SwebenchPhaseTests(unittest.TestCase):
    def test_the_four_phases_partition_the_steps_and_carry_their_tokens(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "read")],
                # The failing run that reproduces the issue is the workflow's first step, so it
                # counts as exploration rather than verification.
                *[step(2000, 20), *call("c2", "bash", "python -m pytest tests/test_x.py")],
                *[step(3000, 30), *call("c3", "edit")],
                *[step(4000, 40), *call("c4", "bash", "python -m pytest tests/test_x.py")],
                *[step(5000, 50), *call("c5", "read")],
                # The final answer issues no tool call and still belongs to a phase.
                step(6000, 60),
            ]
        )

        self.assertEqual(6, measured["steps"])
        self.assertEqual(2, measured["phases"]["explore"]["steps"])
        self.assertEqual(1, measured["phases"]["edit"]["steps"])
        self.assertEqual(1, measured["phases"]["verify"]["steps"])
        self.assertEqual(2, measured["phases"]["after-fix"]["steps"])
        self.assertEqual(3000, measured["phases"]["explore"]["inputTokens"])
        self.assertEqual(30, measured["phases"]["explore"]["outputTokens"])
        self.assertEqual(11000, measured["phases"]["after-fix"]["inputTokens"])
        self.assertEqual(110, measured["phases"]["after-fix"]["outputTokens"])
        # The step counts are a partition, so they add up to the arm's own step count.
        self.assertEqual(
            measured["steps"], sum(counts["steps"] for counts in measured["phases"].values())
        )

    def test_a_step_that_edits_and_runs_a_test_is_an_edit_step(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "read")],
                *[
                    step(2000, 20),
                    *call("c2", "edit"),
                    *call("c3", "bash", "./tests/runtests.py --settings test"),
                ],
            ]
        )

        self.assertEqual(1, measured["phases"]["edit"]["steps"])
        self.assertEqual(0, measured["phases"]["verify"]["steps"])

    def test_a_non_test_command_after_the_fix_stays_after_fix(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "write")],
                *[step(2000, 20), *call("c2", "bash", "git diff --stat")],
            ]
        )

        self.assertEqual(1, measured["phases"]["edit"]["steps"])
        self.assertEqual(1, measured["phases"]["after-fix"]["steps"])
        self.assertEqual(0, measured["phases"]["verify"]["steps"])

    def test_a_trajectory_that_does_not_exist_still_carries_the_four_phases(self) -> None:
        measured = trajectory_totals(Path(tempfile.gettempdir()) / "no-such-trajectory.jsonl")

        self.assertEqual(list(PHASES), list(measured["phases"]))

    def test_the_arm_summary_sums_the_rows_phase_steps_and_tokens(self) -> None:
        arm = summarize_arm(
            "lunate",
            "frontier",
            MODEL,
            [
                row("alpha__one-1", True, 6, phase_counts(3, 1, 1, 1)),
                row("beta__two-2", False, 6, phase_counts(1, 2, 1, 2)),
            ],
        )

        self.assertEqual(2000, arm["inputTokens"])
        self.assertEqual(20, arm["outputTokens"])
        self.assertEqual(4, arm["phases"]["explore"]["steps"])
        self.assertEqual(3, arm["phases"]["edit"]["steps"])
        self.assertEqual(2, arm["phases"]["verify"]["steps"])
        self.assertEqual(3, arm["phases"]["after-fix"]["steps"])
        self.assertEqual(arm["steps"], sum(counts["steps"] for counts in arm["phases"].values()))

    def test_a_baseline_arm_reports_no_token_or_phase_figures(self) -> None:
        arm = summarize_arm("mini-swe-agent", "frontier", MODEL, [row("alpha__one-1", True, 4)])

        self.assertIsNone(arm["inputTokens"])
        self.assertIsNone(arm["outputTokens"])
        self.assertIsNone(arm["phases"])


def paired_arm(name: str, overlay: bool, rows: list[dict], **extra: object) -> dict:
    arm = summarize_arm("lunate", "frontier", MODEL, rows)
    arm["armId"] = name
    arm["tool"] = "lunate"
    arm["printOverlay"] = overlay
    arm.update(extra)
    return arm


def summary(arms: list[dict], **extra: object) -> dict:
    record = {
        "runId": "run-1",
        "dataset": "SWE-bench/SWE-bench_Verified",
        "split": "test",
        "total": 6,
        "maxCostUsd": 7.5,
        "totalSpendUsd": 0.1,
        "capReached": False,
        "arms": arms,
    }
    record.update(extra)
    record["gate"] = print_overlay_gate(arms)
    return record


class SwebenchFailedEditRateTests(unittest.TestCase):
    """The card's measure: failed edit steps over edit steps, per arm (#1146)."""

    def test_a_refused_edit_step_is_counted_over_the_edit_steps(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "read")],
                *[step(2000, 20), *call("c2", "edit"), result("c2")],
                *[step(3000, 30), *call("c3", "edit"), result("c3", is_error=True)],
                *[step(4000, 40), *call("c4", "bash", "python -m pytest tests/test_x.py")],
            ]
        )

        self.assertEqual(2, measured["editSteps"])
        self.assertEqual(1, measured["failedEditSteps"])
        # The denominator is the phase's own count, so the two cannot drift apart.
        self.assertEqual(measured["phases"]["edit"]["steps"], measured["editSteps"])

    def test_a_step_with_one_failed_and_one_successful_edit_is_not_a_failed_edit_step(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "read")],
                *[
                    step(2000, 20),
                    *call("c2", "edit"),
                    result("c2", is_error=True),
                    *call("c3", "write"),
                    result("c3"),
                ],
            ]
        )

        self.assertEqual(1, measured["editSteps"])
        self.assertEqual(0, measured["failedEditSteps"])

    def test_a_repaired_edit_event_records_a_successful_step(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "edit")],
                result("c1"),
            ]
        )

        self.assertEqual(1, measured["editSteps"])
        self.assertEqual(0, measured["failedEditSteps"])

    def test_an_unrepaired_edit_event_records_a_failed_step(self) -> None:
        measured = totals(
            [
                step(1000, 10),
                {"type": "tool_call_start", "callId": "c1", "toolName": "edit"},
                {"type": "tool_call_args", "callId": "c1", "args": '{"path": broken'},
                result("c1", is_error=True),
            ]
        )

        self.assertEqual(1, measured["editSteps"])
        self.assertEqual(1, measured["failedEditSteps"])

    def test_a_non_edit_failure_is_not_a_failed_edit_step(self) -> None:
        measured = totals(
            [
                *[step(1000, 10), *call("c1", "read")],
                result("c1", is_error=True),
                *[step(2000, 20), *call("c2", "edit")],
                result("c2"),
            ]
        )

        self.assertEqual(1, measured["editSteps"])
        self.assertEqual(0, measured["failedEditSteps"])

    def test_the_arm_summary_sums_the_rows_and_a_streamless_arm_is_unknown(self) -> None:
        arm = summarize_arm(
            "lunate",
            "frontier",
            MODEL,
            [
                row("alpha__one-1", True, 6, phase_counts(3, 1, 1, 1), edits=(1, 1)),
                row("beta__two-2", False, 6, phase_counts(1, 2, 1, 2), edits=(2, 1)),
            ],
        )
        baseline = summarize_arm(
            "mini-swe-agent", "frontier", MODEL, [row("alpha__one-1", True, 4)]
        )

        self.assertEqual(3, arm["editSteps"])
        self.assertEqual(2, arm["failedEditSteps"])
        self.assertIsNone(baseline["editSteps"])
        self.assertIsNone(baseline["failedEditSteps"])

    def test_the_report_prints_the_rate_beside_the_steps_and_unknown_without_a_stream(
        self,
    ) -> None:
        measured = paired_arm(
            "frontier-off",
            False,
            [
                row(
                    f"i{i}",
                    i < 2,
                    6,
                    phase_counts(2, 2, 1, 1),
                    edits=(4, 1) if i == 0 else (0, 0),
                )
                for i in range(6)
            ],
        )
        streamless = paired_arm(
            "frontier-mini", False, [row(f"i{i}", i < 2, 6) for i in range(6)]
        )

        markdown = render_markdown(summary([measured, streamless]))

        self.assertIn("Failed edits", markdown)
        self.assertIn("| 1/4 (25.0%) |", markdown)
        self.assertIn("| unknown |", markdown)


class SwebenchPrintOverlayGateTests(unittest.TestCase):
    """The gate pairs each model's on arm with its own off arm, over the instances both ran."""

    def test_three_gains_and_one_loss_passes_the_pair(self) -> None:
        on = paired_arm(
            "frontier-overlay-on",
            True,
            [row(f"i{i}", i < 5, 6, phase_counts(2, 2, 1, 1)) for i in range(6)],
        )
        off = paired_arm(
            "frontier-overlay-off",
            False,
            [row(f"i{i}", i < 2, 8, phase_counts(4, 2, 1, 1)) for i in range(6)],
        )

        gate = print_overlay_gate([on, off])

        self.assertEqual("frontier-overlay-on", gate["pairs"][0]["onArm"])
        self.assertEqual(["i2", "i3", "i4"], gate["pairs"][0]["gained"])
        self.assertEqual([], gate["pairs"][0]["lost"])
        self.assertEqual("passes", gate["pairs"][0]["verdict"])
        self.assertTrue(gate["passed"])

    def test_two_losses_fail_the_pair(self) -> None:
        on = paired_arm("on", True, [row(f"i{i}", i < 3, 6) for i in range(6)])
        off = paired_arm("off", False, [row(f"i{i}", i in (0, 1, 2, 3, 4), 8) for i in range(6)])

        gate = print_overlay_gate([on, off])

        # Three gains but two losses: the rule allows one.
        self.assertEqual(["i3", "i4"], gate["pairs"][0]["lost"])
        self.assertEqual("fails", gate["pairs"][0]["verdict"])
        self.assertFalse(gate["passed"])

    def test_an_instance_only_one_arm_ran_is_a_gap_not_a_gain(self) -> None:
        on = paired_arm("on", True, [row(f"i{i}", True, 6) for i in range(6)])
        off = paired_arm("off", False, [row(f"i{i}", True, 8) for i in range(4)])

        gate = print_overlay_gate([on, off])

        self.assertEqual([], gate["pairs"][0]["gained"])
        self.assertEqual([], gate["pairs"][0]["lost"])

    def test_a_short_arm_leaves_the_gate_without_a_verdict(self) -> None:
        on = paired_arm(
            "on", True, [row(f"i{i}", True, 6) for i in range(6)], failed=True, shortfall="2 of 6"
        )
        off = paired_arm("off", False, [row(f"i{i}", i < 2, 8) for i in range(6)])

        gate = print_overlay_gate([on, off])

        self.assertEqual("incomplete", gate["pairs"][0]["verdict"])
        self.assertIsNone(gate["passed"])

    def test_an_infrastructure_failure_in_the_set_refuses_a_verdict(self) -> None:
        on_rows = [row(f"i{i}", i < 5, 6, phase_counts(2, 2, 1, 1)) for i in range(6)]
        off_rows = [row(f"i{i}", i < 2, 8, phase_counts(4, 2, 1, 1)) for i in range(6)]
        for rows in (on_rows, off_rows):
            rows[2]["steps"] = 0
            rows[2]["phases"] = None
            rows[2]["resolved"] = False
            rows[2]["failure"] = "no session: instance ended with no session (0 steps)"
            rows[2]["infraFailure"] = {
                "kind": "no_session",
                "status": None,
                "message": "instance ended with no session (0 steps)",
                "source": "trajectory",
            }
        on = paired_arm("frontier-overlay-on", True, on_rows)
        off = paired_arm("frontier-overlay-off", False, off_rows)

        gate = print_overlay_gate([on, off])
        markdown = render_markdown(summary([on, off]))

        pair = gate["pairs"][0]
        self.assertEqual("incomplete", pair["verdict"])
        self.assertIsNone(gate["passed"])
        self.assertEqual(["i2"], pair["missingInstances"])
        self.assertEqual([], pair["gained"])
        self.assertEqual([], pair["lost"])
        self.assertEqual(
            {"frontier-overlay-on", "frontier-overlay-off"},
            {item["arm"] for item in pair["infrastructureFailures"]},
        )
        self.assertIn("No verdict for frontier-overlay-on against frontier-overlay-off", markdown)
        self.assertIn("`i2`", markdown)
        self.assertIn("infrastructure failures", markdown)
        self.assertNotIn("Gained 3", markdown)

    def test_a_signal_killed_arm_in_the_set_refuses_a_verdict(self) -> None:
        on_rows = [row(f"i{i}", i < 5, 6, phase_counts(2, 2, 1, 1)) for i in range(6)]
        off_rows = [row(f"i{i}", i < 2, 8, phase_counts(4, 2, 1, 1)) for i in range(6)]
        on_rows[4].update(
            {
                "exitCode": 137,
                "hasPatch": False,
                "hasExitCodeFile": False,
                "resolved": False,
                "steps": 5,
                "failure": "infrastructure failure: arm killed by signal 9 (SIGKILL)",
            }
        )
        on = paired_arm("frontier-overlay-on", True, on_rows)
        off = paired_arm("frontier-overlay-off", False, off_rows)

        gate = print_overlay_gate([on, off])
        markdown = render_markdown(summary([on, off]))

        pair = gate["pairs"][0]
        self.assertEqual("incomplete", pair["verdict"])
        self.assertIsNone(gate["passed"])
        self.assertEqual(["i4"], pair["missingInstances"])
        self.assertEqual([], pair["gained"])
        self.assertEqual([], pair["lost"])
        self.assertEqual(
            [
                {
                    "arm": "frontier-overlay-on",
                    "instanceId": "i4",
                    "kind": "killed",
                    "signal": "SIGKILL",
                }
            ],
            pair["infrastructureFailures"],
        )
        self.assertIn("No verdict for frontier-overlay-on against frontier-overlay-off", markdown)
        self.assertIn("`i4`", markdown)
        self.assertIn("killed SIGKILL", markdown)
        self.assertNotIn("Gained 3", markdown)

    def test_mcnemar_exact_for_small_discordant_counts(self) -> None:
        on = paired_arm(
            "frontier-overlay-on",
            True,
            [row(f"i{i}", i < 5, 6) for i in range(6)],
        )
        off = paired_arm(
            "frontier-overlay-off",
            False,
            [row(f"i{i}", i < 2, 8) for i in range(6)],
        )

        gate = print_overlay_gate([on, off])
        result = gate["pairs"][0]["mcnemar"]
        # Three gains and no losses: two-sided exact binomial p = 2 * C(3, 0) / 2^3.
        expected = 2 * math.comb(3, 0) / 2**3
        self.assertEqual("exact", result["method"])
        self.assertEqual(3, result["gained"])
        self.assertEqual(0, result["lost"])
        self.assertEqual(3, result["discordant"])
        self.assertIsNone(result["statistic"])
        self.assertAlmostEqual(expected, result["pValue"])
        self.assertAlmostEqual(0.25, mcnemar(3, 0)["pValue"])

    def test_mcnemar_chi_square_for_large_discordant_counts(self) -> None:
        on = paired_arm(
            "large-on",
            True,
            [row(f"i{i}", i < 30, 6) for i in range(35)],
        )
        off = paired_arm(
            "large-off",
            False,
            [row(f"i{i}", i >= 30, 8) for i in range(35)],
        )

        gate = print_overlay_gate([on, off])
        result = gate["pairs"][0]["mcnemar"]
        # 30 gained and 5 lost: continuity-corrected chi-square with one degree of freedom.
        expected_statistic = (abs(30 - 5) - 1) ** 2 / 35
        expected_p = math.erfc(math.sqrt(expected_statistic / 2))
        self.assertEqual("chi-square", result["method"])
        self.assertEqual(30, result["gained"])
        self.assertEqual(5, result["lost"])
        self.assertEqual(35, result["discordant"])
        self.assertAlmostEqual(expected_statistic, result["statistic"])
        self.assertAlmostEqual(expected_p, result["pValue"])
        markdown = render_markdown(summary([on, off]))
        self.assertIn("McNemar", markdown)
        self.assertIn("chi-square", markdown)

    def test_a_short_arm_uses_the_intersection_and_names_omitted_instances(self) -> None:
        # The on arm ran six instances and the off arm only four. The omitted i4 and i5 are
        # resolved on the on arm, so including them would raise the discordant count from two to
        # three and change the p-value.
        on = paired_arm(
            "frontier-overlay-on",
            True,
            [row(f"i{i}", i < 5, 6) for i in range(6)],
        )
        off = paired_arm(
            "frontier-overlay-off",
            False,
            [row(f"i{i}", i < 2, 8) for i in range(4)],
        )

        gate = print_overlay_gate([on, off])
        pair = gate["pairs"][0]
        expected = 2 * math.comb(2, 0) / 2**2
        self.assertEqual(["i2", "i3"], pair["gained"])
        self.assertEqual([], pair["lost"])
        self.assertEqual(["i4", "i5"], pair["omittedInstances"])
        self.assertEqual(
            [
                {"arm": "frontier-overlay-on", "instanceId": "i4"},
                {"arm": "frontier-overlay-on", "instanceId": "i5"},
            ],
            pair["omitted"],
        )
        self.assertEqual(2, pair["mcnemar"]["gained"])
        self.assertEqual(0, pair["mcnemar"]["lost"])
        self.assertAlmostEqual(expected, pair["mcnemar"]["pValue"])
        self.assertEqual("incomplete", pair["verdict"])

        markdown = render_markdown(summary([on, off]))
        self.assertIn("`i4`", markdown)
        self.assertIn("`i5`", markdown)
        self.assertIn("Omitted", markdown)
        self.assertIn("0.5000", markdown)

    def test_a_baseline_arm_is_never_half_of_a_pair(self) -> None:
        baseline = paired_arm("baseline", True, [row("i0", True, 4)])
        baseline["tool"] = "mini-swe-agent"

        self.assertIsNone(print_overlay_gate([baseline]))


class SwebenchPhaseReportTests(unittest.TestCase):
    def test_the_report_prints_tokens_phases_the_reference_line_and_the_gate(self) -> None:
        on = paired_arm(
            "frontier-overlay-on",
            True,
            [row(f"i{i}", i < 5, 6, phase_counts(2, 2, 1, 1)) for i in range(6)],
        )
        off = paired_arm(
            "frontier-overlay-off",
            False,
            [row(f"i{i}", i < 2, 8, phase_counts(4, 2, 1, 1)) for i in range(6)],
        )
        reference = {
            "name": "1044-frontier-framed",
            "note": "the template-with-minimal-tools arm",
            "resolved": 16,
            "attempted": 24,
            "steps": 479,
            "phases": {"explore": 271, "edit": 53, "verify": 45, "after-fix": 110},
        }

        markdown = render_markdown(summary([on, off], reference=reference))

        self.assertIn("In / out tokens", markdown)
        self.assertIn("Explore / edit / verify / after-fix", markdown)
        self.assertIn("| 12/12/6/6 |", markdown)
        self.assertIn("6,000 / 60", markdown)
        self.assertIn("## Steps and tokens by phase", markdown)
        self.assertIn("## ADR-0048 gate", markdown)
        self.assertIn(
            "Reference line `1044-frontier-framed`: 16 of 24 resolved at 479 steps", markdown
        )
        self.assertIn("explore 271, edit 53, verify 45, after-fix 110", markdown)
        self.assertIn("| passes |", markdown)
        self.assertIn("Gained 3: `i2`, `i3`, `i4`", markdown)
        self.assertIn("The paired gate passes on every model of the run.", markdown)

    def test_an_incomplete_pair_says_the_gate_has_no_verdict(self) -> None:
        on = paired_arm("on", True, [row("i0", True, 6)], failed=True)
        off = paired_arm("off", False, [row("i0", False, 8)])

        markdown = render_markdown(summary([on, off]))

        self.assertIn("incomplete", markdown)
        self.assertIn("the gate has no verdict", markdown)
        self.assertNotIn("The paired gate passes", markdown)


if __name__ == "__main__":
    unittest.main()
