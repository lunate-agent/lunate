import sys
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_infra import classify_infra_failure, instance_infra_failure  # noqa: E402

FIXTURES = REPOSITORY / "tests" / "fixtures" / "swebench" / "infra"


class SwebenchInfraClassificationTests(unittest.TestCase):
    """A provider billing/auth wall is infrastructure, not an instance without a patch."""

    def test_a_402_run_error_is_a_billing_failure(self) -> None:
        failure = instance_infra_failure(
            FIXTURES / "credits-402.jsonl", FIXTURES / "credits-402.log"
        )

        self.assertEqual("billing", failure["kind"])
        self.assertEqual(402, failure["status"])
        self.assertIn("exceed your available credits", failure["message"])
        self.assertNotIn("Run failed:", failure["message"])
        self.assertEqual("trajectory", failure["source"])

    def test_a_401_run_error_is_an_auth_failure(self) -> None:
        failure = instance_infra_failure(
            FIXTURES / "tool-output-402.jsonl", FIXTURES / "auth-401.log"
        )

        self.assertEqual("auth", failure["kind"])
        self.assertEqual(401, failure["status"])
        self.assertEqual("log", failure["source"])

    def test_a_402_in_tool_output_is_not_an_infrastructure_failure(self) -> None:
        self.assertIsNone(
            instance_infra_failure(
                FIXTURES / "tool-output-402.jsonl", FIXTURES / "missing.log"
            )
        )

    def test_a_rate_limit_is_not_an_infrastructure_failure(self) -> None:
        self.assertIsNone(
            instance_infra_failure(
                FIXTURES / "rate-limit-429.jsonl", FIXTURES / "missing.log"
            )
        )

    def test_the_trajectory_wins_over_the_log(self) -> None:
        failure = instance_infra_failure(
            FIXTURES / "credits-402.jsonl", FIXTURES / "auth-401.log"
        )

        self.assertEqual(402, failure["status"])

    def test_a_quota_message_without_a_status_is_billing(self) -> None:
        failure = classify_infra_failure(
            "You exceeded your current quota, please check your plan and billing details"
        )

        self.assertEqual("billing", failure["kind"])
        self.assertIsNone(failure["status"])

    def test_a_tool_failure_line_is_not_a_run_error(self) -> None:
        # Only the run's own failure is the provider wall; a tool's 402 text is test output.
        self.assertIsNone(
            instance_infra_failure(
                FIXTURES / "missing.jsonl", FIXTURES / "tool-failure-402.log"
            )
        )


if __name__ == "__main__":
    unittest.main()
