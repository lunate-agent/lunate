import json
import sys
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_budget import (  # noqa: E402
    BalanceError,
    balance_refusal,
    parse_credits,
    parse_quota,
    read_balance,
)

FIXTURES = REPOSITORY / "tests" / "fixtures" / "swebench" / "infra"
CAP = 3.0
CREDITS = {"url": "https://openrouter.ai/api/v1/credits", "kind": "credits"}
USAGE = {"url": "https://opencode.ai/inference/go/v1/usage", "kind": "quota"}


def fixture(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class SwebenchBudgetCreditsTests(unittest.TestCase):
    """OpenRouter states a balance: credits bought minus credits used."""

    def test_the_credits_body_becomes_the_remaining_dollars(self) -> None:
        record = parse_credits("openrouter", CREDITS, fixture("credits-openrouter.json"))

        self.assertEqual("credits", record["kind"])
        self.assertAlmostEqual(2.46, record["remainingUsd"], places=6)
        self.assertIsNone(record["remainingPercent"])
        self.assertIsNone(record["resetsAt"])

    def test_a_stated_remaining_balance_is_read(self) -> None:
        record = parse_credits("openrouter", CREDITS, {"data": {"remaining": 4.5}})

        self.assertAlmostEqual(4.5, record["remainingUsd"])

    def test_a_credits_body_without_numbers_is_a_balance_error(self) -> None:
        with self.assertRaises(BalanceError):
            parse_credits("openrouter", CREDITS, {"data": {}})


class SwebenchBudgetQuotaTests(unittest.TestCase):
    """opencode-go states a percentage per window; the least remaining window binds."""

    def test_the_least_remaining_window_is_the_binding_one(self) -> None:
        record = parse_quota("opencode-go", USAGE, fixture("usage-opencode-go.json"))

        self.assertEqual("quota", record["kind"])
        self.assertAlmostEqual(5.0, record["remainingPercent"])
        self.assertEqual("rolling", record["window"])
        self.assertEqual("2026-12-10T09:00:00Z", record["resetsAt"])

    def test_an_exhausted_window_leaves_no_percent(self) -> None:
        record = parse_quota(
            "opencode-go", USAGE, fixture("usage-opencode-go-exhausted.json")
        )

        self.assertAlmostEqual(0.0, record["remainingPercent"])
        self.assertEqual("rolling", record["window"])

    def test_a_window_that_states_money_is_a_balance(self) -> None:
        record = parse_quota(
            "opencode-go",
            USAGE,
            {"rolling": {"usedUsd": 4.5, "limitUsd": 6.0, "resetsAt": "2026-12-10T09:00:00Z"}},
        )

        self.assertAlmostEqual(1.5, record["remainingUsd"])

    def test_a_usage_body_without_a_percent_is_a_balance_error(self) -> None:
        with self.assertRaises(BalanceError):
            parse_quota("opencode-go", USAGE, {"rolling": {"resetsAt": "soon"}})


class SwebenchBudgetRefusalTests(unittest.TestCase):
    """The pre-flight refuses before spend, naming both numbers and the reset time."""

    def credits(self) -> dict:
        return parse_credits("openrouter", CREDITS, fixture("credits-openrouter.json"))

    def quota(self, body: dict, name: str = "opencode-go") -> dict:
        return parse_quota(name, USAGE, body)

    def test_a_balance_below_the_cap_refuses(self) -> None:
        message = balance_refusal(self.credits(), CAP)

        self.assertIn("openrouter", message)
        self.assertIn("$2.46", message)
        self.assertIn("$3.00", message)

    def test_a_balance_at_the_cap_starts(self) -> None:
        record = parse_credits("openrouter", CREDITS, {"data": {"remaining": 3.0}})

        self.assertIsNone(balance_refusal(record, CAP))

    def test_an_exhausted_quota_refuses_with_its_reset_time(self) -> None:
        record = self.quota(fixture("usage-opencode-go-exhausted.json"))

        message = balance_refusal(record, CAP)

        self.assertIn("opencode-go", message)
        self.assertIn("2026-12-10T09:00:00Z", message)
        self.assertIn("$3.00", message)
        self.assertIn("percentage", message)

    def test_a_quota_with_a_remaining_percent_starts(self) -> None:
        record = self.quota(fixture("usage-opencode-go.json"))

        self.assertIsNone(balance_refusal(record, CAP))

    def test_a_quota_that_states_money_below_the_cap_refuses(self) -> None:
        record = self.quota(
            {"rolling": {"usedUsd": 4.5, "limitUsd": 6.0, "resetsAt": "2026-12-10T09:00:00Z"}}
        )

        message = balance_refusal(record, CAP)

        self.assertIn("$1.50", message)
        self.assertIn("$3.00", message)


class SwebenchBudgetRequestTests(unittest.TestCase):
    """The request names the endpoint and carries the credential, and nothing else."""

    def test_the_request_carries_the_bearer_token_and_the_endpoint(self) -> None:
        seen: list[tuple[str, dict]] = []

        def fetch(url: str, headers: dict, timeout: float) -> dict:
            seen.append((url, headers))
            return fixture("credits-openrouter.json")

        record = read_balance(
            "openrouter",
            CREDITS,
            "OPENROUTER_API_KEY",
            {"OPENROUTER_API_KEY": "sk-test"},
            fetch=fetch,
        )

        self.assertEqual(CREDITS["url"], seen[0][0])
        self.assertEqual("Bearer sk-test", seen[0][1]["Authorization"])
        self.assertEqual("openrouter", record["provider"])
        self.assertEqual(CREDITS["url"], record["endpoint"])
        self.assertAlmostEqual(2.46, record["remainingUsd"])

    def test_a_missing_credential_is_a_balance_error(self) -> None:
        with self.assertRaises(BalanceError) as raised:
            read_balance("openrouter", CREDITS, "OPENROUTER_API_KEY", {})

        self.assertIn("OPENROUTER_API_KEY", str(raised.exception))

    def test_a_transport_failure_is_a_balance_error(self) -> None:
        def fetch(url: str, headers: dict, timeout: float) -> dict:
            raise BalanceError("HTTP 500 from the provider")

        with self.assertRaises(BalanceError):
            read_balance(
                "openrouter",
                CREDITS,
                "OPENROUTER_API_KEY",
                {"OPENROUTER_API_KEY": "sk-test"},
                fetch=fetch,
            )


if __name__ == "__main__":
    unittest.main()
