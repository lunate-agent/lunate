"""Every model a run prices resolves before the first instance (#1132).

The resolution order is the change's contract, so these tests drive it directly: a definition's own
``pricing`` entry first, the embedded catalog or the run's LiteLLM price registry second, and a
refusal that names the arm and the model when neither carries a price. No Docker, no live model.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_baseline import baseline_command  # noqa: E402
from swebench_run_support import load_definition  # noqa: E402
from swebench_pricing import (  # noqa: E402
    PricingError,
    baseline_alias,
    baseline_registry_for,
    catalog_price,
    declared_role_prices,
    lunate_price,
    merged_registry,
    missing_price_error,
    price_records,
    registry_path,
    registry_price,
)

EVAL = REPOSITORY / "eval" / "swebench"
MODEL = "opencode-go/deepseek-v4.1-flash"


def definition(arms: list[dict], **extra: object) -> dict:
    return {
        "dataset": "SWE-bench/SWE-bench_Verified",
        "split": "test",
        "instancesFile": "instances.txt",
        "limits": {"maxCostUsd": 7.5, "maxTimeSeconds": 60},
        "models": arms,
        **extra,
    }


def lunate_arm(model: str = MODEL, **extra: object) -> dict:
    arm = {"tier": "budget", "id": model, "credential": "KEY"}
    arm.update(extra)
    return arm


def baseline_arm(**extra: object) -> dict:
    arm = {
        "arm": "baseline",
        "tool": "mini-swe-agent",
        "tier": "budget",
        "id": "opencode-go/deepseek-v4.1-flash",
        "credential": "KEY",
    }
    arm.update(extra)
    return arm


def baseline_block(**extra: object) -> dict:
    block = {"models": {"opencode-go/deepseek-v4.1-flash": "opencode_go/deepseek-v4.1-flash"}}
    block.update(extra)
    return block


class SwebenchPricingResolutionTests(unittest.TestCase):
    def record(self, arm: dict, role: str = "chat") -> dict:
        records = price_records(definition([arm]))
        return next(item for item in records if item["role"] == role)

    def test_a_definition_entry_prices_before_the_catalog(self) -> None:
        record = self.record(lunate_arm(pricing={"input": 100, "output": 200}))

        self.assertEqual("definition", record["pricedBy"])
        self.assertEqual({"input": 100.0, "output": 200.0}, record["pricing"])

    def test_the_catalog_prices_a_model_without_an_entry(self) -> None:
        record = self.record(lunate_arm())

        self.assertEqual("catalog", record["pricedBy"])
        self.assertEqual(catalog_price(MODEL), record["pricing"])
        self.assertAlmostEqual(0.15, record["pricing"]["input"])

    def test_the_read_row_uses_the_definition_price_the_preflight_checked(self) -> None:
        arm = lunate_arm(pricing={"input": 100, "output": 200})

        self.assertEqual({"input": 100.0, "output": 200.0}, lunate_price(arm))

    def test_the_roles_a_definition_prices_are_the_rates_the_run_charges(self) -> None:
        arm = {
            "tier": "decision",
            "main": {"id": MODEL, "credential": "KEY", "pricing": {"input": 1, "output": 2}},
            "decision": {
                "id": MODEL,
                "credential": "KEY",
                "pricing": {"input": 3, "output": 4},
            },
            "decisionLayer": "on",
            "note": "advises",
        }

        self.assertEqual(
            {"chat": {"input": 1.0, "output": 2.0}, "decision": {"input": 3.0, "output": 4.0}},
            declared_role_prices(arm),
        )

    def test_a_decision_arms_main_price_is_the_rate_its_chat_record_names(self) -> None:
        # The arm's chat model is the one a decision arm names under `main`, so a price stated there
        # is the chat price: the pre-flight must not read it as a model with no price at all.
        arm = {
            "tier": "decision",
            "main": {
                "id": "opencode-go/unpriced-frontier",
                "credential": "KEY",
                "pricing": {"input": 6, "output": 9},
            },
            "decision": {"id": MODEL, "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises",
        }

        records = price_records(definition([arm]))
        chat = next(item for item in records if item["role"] == "chat")

        self.assertEqual("opencode-go/unpriced-frontier", chat["model"])
        self.assertEqual("definition", chat["pricedBy"])
        self.assertEqual({"input": 6.0, "output": 9.0}, chat["pricing"])
        self.assertEqual(lunate_price(arm), chat["pricing"])
        self.assertIsNone(missing_price_error(records))

    def test_the_arms_own_price_wins_over_its_main_entry(self) -> None:
        arm = {
            "tier": "decision",
            "pricing": {"input": 1, "output": 2},
            "main": {
                "id": "opencode-go/unpriced-frontier",
                "credential": "KEY",
                "pricing": {"input": 6, "output": 9},
            },
            "decision": {"id": MODEL, "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises",
        }

        chat = next(item for item in price_records(definition([arm])) if item["role"] == "chat")

        self.assertEqual("definition", chat["pricedBy"])
        self.assertEqual({"input": 1.0, "output": 2.0}, chat["pricing"])

    def test_a_role_the_definition_does_not_price_is_absent(self) -> None:
        # The row keeps the price the product stamped from the catalog for that role.
        self.assertEqual({}, declared_role_prices(lunate_arm()))

    def test_a_decision_arm_resolves_its_decision_model_too(self) -> None:
        arm = {
            "tier": "decision",
            "main": {"id": MODEL, "credential": "KEY"},
            "decision": {"id": MODEL, "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises",
        }

        records = price_records(definition([arm]))

        self.assertEqual(["chat", "decision"], [item["role"] for item in records])
        self.assertEqual(["catalog", "catalog"], [item["pricedBy"] for item in records])

    def test_an_aggregator_embeddings_model_prices_from_the_catalog_entry_it_overlays(self) -> None:
        arm = lunate_arm(
            semanticSearch="on",
            embeddings={"id": "openrouter/openai/text-embedding-3-small", "credential": "EMBED"},
        )

        records = price_records(definition([arm]))
        embeddings = next(item for item in records if item["role"] == "embeddings")

        # The catalog carries the aggregator id's facts under the bare id and the overlay copies that
        # entry's price, so the pre-flight reads the same rate the arm is charged at.
        self.assertEqual("catalog", embeddings["pricedBy"])
        self.assertAlmostEqual(0.02, embeddings["pricing"]["input"])
        self.assertIsNone(missing_price_error(records))

    def test_an_explicit_embeddings_price_wins_over_the_catalog(self) -> None:
        arm = lunate_arm(
            semanticSearch="on",
            embeddings={
                "id": "openrouter/openai/text-embedding-3-small",
                "credential": "EMBED",
                "pricing": {"input": 5, "output": 0},
            },
        )

        record = self.record(arm, "embeddings")

        self.assertEqual("definition", record["pricedBy"])
        self.assertEqual({"input": 5.0, "output": 0.0}, record["pricing"])

    def test_an_embeddings_model_with_no_price_refuses_by_name(self) -> None:
        arm = lunate_arm(
            semanticSearch="on",
            embeddings={"id": "openrouter/openai/unpriced-embed", "credential": "EMBED"},
        )

        error = missing_price_error(price_records(definition([arm])))

        self.assertIn("arm 'budget'", error)
        self.assertIn("openrouter/openai/unpriced-embed", error)
        self.assertIn("pricing", error)


class SwebenchPricingBaselineTests(unittest.TestCase):
    def test_a_baseline_alias_prices_from_the_registry(self) -> None:
        run = definition([lunate_arm(), baseline_arm()], baseline=baseline_block())

        record = next(
            item for item in price_records(run, [run["models"][1]]) if item["role"] == "baseline"
        )

        self.assertEqual("registry", record["pricedBy"])
        self.assertEqual("opencode_go/deepseek-v4.1-flash", record["alias"])
        self.assertAlmostEqual(0.15, record["pricing"]["input"])
        self.assertAlmostEqual(0.6, record["pricing"]["output"])
        self.assertIsNone(missing_price_error([record]))

    def test_a_baseline_alias_the_registry_omits_refuses_by_name(self) -> None:
        run = definition(
            [lunate_arm(), baseline_arm()],
            baseline={
                "models": {"opencode-go/deepseek-v4.1-flash": "opencode_go/unpriced-model"}
            },
        )

        error = missing_price_error(price_records(run, [run["models"][1]]))

        self.assertIn("arm 'baseline'", error)
        self.assertIn("opencode_go/unpriced-model", error)
        self.assertIn("pricing", error)

    def test_a_pinned_baseline_price_reaches_the_registry_litellm_reads(self) -> None:
        run = definition(
            [
                lunate_arm(),
                baseline_arm(
                    pricing={"input": 4, "output": 20, "cacheRead": 0.2, "cacheWrite": 5}
                ),
            ],
            baseline={"models": {"opencode-go/deepseek-v4.1-flash": "opencode_go/frontier-x"}},
        )

        record = next(
            item for item in price_records(run, [run["models"][1]]) if item["role"] == "baseline"
        )
        merged = merged_registry(run)

        self.assertEqual("definition", record["pricedBy"])
        self.assertAlmostEqual(4.0, record["pricing"]["input"])
        entry = merged["opencode_go/frontier-x"]
        self.assertAlmostEqual(0.000004, entry["input_cost_per_token"])
        self.assertAlmostEqual(0.00002, entry["output_cost_per_token"])
        self.assertAlmostEqual(0.0000002, entry["cache_read_input_token_cost"])
        self.assertEqual("opencode_go", entry["litellm_provider"])
        # The committed entries travel with the pin, so the arm still bills every other alias.
        self.assertIn("opencode_go/deepseek-v4.1-flash", merged)

    def test_the_pinned_registry_is_written_where_the_arm_runs(self) -> None:
        run = definition(
            [
                lunate_arm(),
                baseline_arm(pricing={"input": 4, "output": 20}),
            ],
            baseline={"models": {"opencode-go/deepseek-v4.1-flash": "opencode_go/frontier-x"}},
        )
        with tempfile.TemporaryDirectory() as directory:
            target = baseline_registry_for(run, Path(directory) / "baseline")

            written = json.loads(target.read_text(encoding="utf-8"))

        self.assertEqual("litellm-models.json", target.name)
        self.assertIn("opencode_go/frontier-x", written)
        self.assertIn("opencode_go/deepseek-v4.1-flash", written)

    def test_the_baseline_command_reads_the_pinned_registry(self) -> None:
        run = definition(
            [lunate_arm(), baseline_arm(pricing={"input": 4, "output": 20})],
            baseline={
                "models": {
                    "opencode-go/deepseek-v4.1-flash": "opencode_go/anthropic/claude-opus-5.5"
                },
                "stepLimit": 50,
                "costLimitUsd": 3,
            },
        )
        with tempfile.TemporaryDirectory() as directory:
            trajectory = Path(directory) / "baseline" / "baseline-budget-alpha__one-1.traj.json"
            command = baseline_command(run, "alpha__one-1", run["models"][1], trajectory, 3.0)

            registry = next(
                part.split("=", 1)[1]
                for part in command
                if part.startswith("model.litellm_model_registry=")
            )
            written = json.loads(Path(registry).read_text(encoding="utf-8"))

        # The pin is what LiteLLM bills from, not only what the pre-flight checked.
        self.assertEqual(str((trajectory.parent / "litellm-models.json").resolve()), registry)
        self.assertAlmostEqual(
            0.000004,
            written["opencode_go/anthropic/claude-opus-5.5"]["input_cost_per_token"],
        )

    def test_a_baseline_without_a_pin_keeps_the_committed_registry(self) -> None:
        run = definition([lunate_arm(), baseline_arm()], baseline=baseline_block())

        with tempfile.TemporaryDirectory() as directory:
            target = baseline_registry_for(run, Path(directory))

            self.assertEqual(EVAL / "litellm-models.json", target)
            self.assertEqual([], list(Path(directory).iterdir()))

    def test_a_definition_can_name_its_registry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "prices.json").write_text("{}", encoding="utf-8")
            run = definition([lunate_arm()], baseline={"models": {}})
            run["_config_dir"] = str(root)
            run["baseline"]["priceRegistry"] = "prices.json"

            self.assertEqual((root / "prices.json").resolve(), registry_path(run))

    def test_the_loader_resolves_a_named_registry_from_the_definition_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
            (root / "prices.json").write_text("{}\n", encoding="utf-8")
            (root / "run.json").write_text(
                json.dumps(
                    definition(
                        [lunate_arm(), baseline_arm()],
                        baseline={
                            "models": {"opencode-go/deepseek-v4.1-flash": "opencode_go/x"},
                            "priceRegistry": "prices.json",
                        },
                    )
                ),
                encoding="utf-8",
            )

            loaded = load_definition(root / "run.json")

        self.assertEqual((root / "prices.json").resolve(), registry_path(loaded))

    def test_the_pinned_definition_names_its_price_registry(self) -> None:
        definition = load_definition(EVAL / "run.json")

        self.assertEqual("litellm-models.json", definition["baseline"]["priceRegistry"])
        self.assertEqual(EVAL / "litellm-models.json", registry_path(definition))

    def test_the_alias_falls_back_to_the_model_id(self) -> None:
        run = definition([lunate_arm(), baseline_arm()])

        self.assertEqual(
            "opencode-go/deepseek-v4.1-flash", baseline_alias(run, run["models"][1])
        )

    def test_an_all_zero_registry_entry_is_not_a_price(self) -> None:
        self.assertIsNone(registry_price({"x": {"input_cost_per_token": 0}}, "x"))
        self.assertIsNone(registry_price({"x": {}}, "x"))
        self.assertIsNone(registry_price({}, "x"))


class SwebenchPricingRefusalTests(unittest.TestCase):
    def test_a_model_with_no_price_is_named(self) -> None:
        run = definition([lunate_arm("opencode-go/unpriced-model")])

        error = missing_price_error(price_records(run))

        self.assertIn("arm 'budget'", error)
        self.assertIn("opencode-go/unpriced-model", error)
        self.assertIn("src/Lunate.Ai/models.json", error)

    def test_a_priced_run_names_no_missing_price(self) -> None:
        run = definition([lunate_arm()])

        self.assertIsNone(missing_price_error(price_records(run)))

    def test_an_unusable_pricing_entry_is_refused_by_arm_and_lane(self) -> None:
        for pricing, expected in (
            ({"input": 1}, "must name an 'input' and an 'output' rate"),
            ({"input": "1", "output": 2}, "not a non-negative number"),
            ({"input": -1, "output": 2}, "not a non-negative number"),
        ):
            with self.subTest(pricing=pricing):
                with self.assertRaises(PricingError) as raised:
                    price_records(definition([lunate_arm(pricing=pricing)]))
                self.assertIn(expected, str(raised.exception))
                self.assertIn("arm 'budget'", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
