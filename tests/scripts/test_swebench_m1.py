"""The M1 run definition: eight arms, one shared limit set and the small-class home."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_baseline import baseline_command  # noqa: E402
from swebench_execution import CONTAINER_SCRIPT  # noqa: E402
from swebench_pricing import missing_price_error, price_records  # noqa: E402
from swebench_run_support import (  # noqa: E402
    arm_chat_model,
    arm_id,
    arm_limits,
    arm_prompt_class,
    arm_tool,
    load_definition,
    load_subset,
    prompt_class_home_files,
)
import swebench  # noqa: E402
import swebench_freehand  # noqa: E402
import swebench_run  # noqa: E402

EVAL = REPOSITORY / "eval" / "swebench"
M1 = EVAL / "m1.json"
FRONTIER = "opencode-go/gpt-6-luna"
BUDGET = "opencode-go/deepseek-v4.1-flash"
EXPECTED_LIMITS = {
    "maxSteps": 50,
    "maxCostUsd": 7.5,
    "maxTimeSeconds": 1800,
    "instanceTimeoutSeconds": 1800,
}


def m1_definition() -> dict:
    return load_definition(M1)


def expected_arms() -> dict[str, dict]:
    return {
        "lunate-base-gpt-6-luna": {
            "tool": "lunate",
            "model": FRONTIER,
            "tier": "frontier",
            "promptClass": None,
        },
        "lunate-base-budget": {
            "tool": "lunate",
            "model": BUDGET,
            "tier": "budget",
            "promptClass": None,
        },
        "lunate-small-class-gpt-6-luna": {
            "tool": "lunate",
            "model": FRONTIER,
            "tier": "frontier",
            "promptClass": "small",
        },
        "lunate-small-class-budget": {
            "tool": "lunate",
            "model": BUDGET,
            "tier": "budget",
            "promptClass": "small",
        },
        "mini-swe-agent-gpt-6-luna": {
            "tool": "mini-swe-agent",
            "model": FRONTIER,
            "tier": "frontier",
            "promptClass": None,
        },
        "mini-swe-agent-budget": {
            "tool": "mini-swe-agent",
            "model": BUDGET,
            "tier": "budget",
            "promptClass": None,
        },
        "freehand-gpt-6-luna": {
            "tool": "freehand",
            "model": FRONTIER,
            "tier": "frontier",
            "promptClass": None,
        },
        "freehand-budget": {
            "tool": "freehand",
            "model": BUDGET,
            "tier": "budget",
            "promptClass": None,
        },
    }


class SwebenchM1DefinitionTests(unittest.TestCase):
    def test_the_config_declares_exactly_the_eight_arm_model_pairs(self) -> None:
        definition = m1_definition()
        arms = {arm_id(arm): arm for arm in definition["models"]}
        expected = expected_arms()

        self.assertEqual(set(expected), set(arms))
        for name, facts in expected.items():
            with self.subTest(arm=name):
                arm = arms[name]
                self.assertEqual(facts["tool"], arm_tool(arm))
                self.assertEqual(facts["model"], arm_chat_model(arm))
                self.assertEqual(facts["tier"], arm["tier"])
                self.assertEqual(facts["promptClass"], arm_prompt_class(arm))

    def test_every_arm_reads_the_committed_hundred_instance_list(self) -> None:
        definition = m1_definition()

        self.assertEqual("instances.txt", definition["instancesFile"])
        subset = load_subset(EVAL / definition["instancesFile"])
        self.assertEqual(load_subset(EVAL / "instances.txt"), subset)
        self.assertEqual(100, len(subset))
        self.assertEqual(100, len(set(subset)))

    def test_freehand_keeps_its_version_single_sourced_from_the_pin(self) -> None:
        definition = m1_definition()
        pin = swebench_freehand.load_freehand_config()

        self.assertEqual("e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c", pin["commit"])
        self.assertEqual("v0.1.6", pin["version"])
        freehand_arms = [
            arm for arm in definition["models"] if arm_tool(arm) == "freehand"
        ]
        self.assertEqual(2, len(freehand_arms))
        for arm in freehand_arms:
            with self.subTest(arm=arm_id(arm)):
                self.assertNotIn("commit", arm)
                self.assertNotIn("version", arm)

    def test_every_model_in_the_m1_definition_resolves_a_price(self) -> None:
        definition = m1_definition()

        records = price_records(definition, definition["models"])

        self.assertIsNone(missing_price_error(records))


class SwebenchM1LimitTests(unittest.TestCase):
    def test_all_eight_arms_resolve_identical_limits(self) -> None:
        definition = m1_definition()

        self.assertEqual(EXPECTED_LIMITS, definition["limits"])
        for arm in definition["models"]:
            with self.subTest(arm=arm_id(arm)):
                self.assertEqual(EXPECTED_LIMITS, arm_limits(definition, arm))

    def test_freehand_read_through_its_pin_shares_the_same_limits(self) -> None:
        definition = m1_definition()
        pin = swebench_freehand.load_freehand_config()

        for arm in definition["models"]:
            if arm_tool(arm) != "freehand":
                continue
            with self.subTest(arm=arm_id(arm)):
                limits = arm_limits(definition, arm)
                runtime = swebench_freehand.freehand_config_for(
                    definition, arm, limits["maxCostUsd"]
                )
                self.assertEqual(pin["commit"], runtime["commit"])
                self.assertEqual(pin["version"], runtime["version"])
                self.assertEqual(limits["maxSteps"], runtime["max_turns"])
                self.assertEqual(limits["maxCostUsd"], runtime["max_cost_usd"])
                self.assertEqual(EXPECTED_LIMITS, limits)

    def test_a_pin_value_of_1000_cannot_leak_into_freehand_max_turns(self) -> None:
        definition = m1_definition()
        arm = next(
            arm for arm in definition["models"] if arm_tool(arm) == "freehand"
        )
        pin = {**swebench_freehand.load_freehand_config(), "max_turns": 1000}

        with mock.patch.object(
            swebench_freehand, "load_freehand_config", return_value=pin
        ):
            runtime = swebench_freehand.freehand_config_for(
                definition, arm, EXPECTED_LIMITS["maxCostUsd"]
            )

        self.assertEqual(50, runtime["max_turns"])
        self.assertEqual(50, arm_limits(definition, arm)["maxSteps"])

    def test_the_shared_step_ceiling_reaches_each_arm_tool(self) -> None:
        definition = m1_definition()
        definition["_adapter"] = str(REPOSITORY / "scripts" / "eval" / "swebench.py")
        definition["_lunate_bin"] = str(REPOSITORY / "artifacts" / "linux-x64" / "lunate")
        definition["_config_dir"] = str(EVAL)
        definition["_eval_python"] = sys.executable
        definition["_docker"] = "docker"
        lunate = next(
            arm for arm in definition["models"] if arm_tool(arm) == "lunate"
        )
        baseline = next(
            arm for arm in definition["models"] if arm_tool(arm) == "mini-swe-agent"
        )
        freehand = next(
            arm for arm in definition["models"] if arm_tool(arm) == "freehand"
        )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            command = swebench_run.adapter_command(
                definition, "alpha__one-1", lunate, 7.5, root / "out"
            )
            baseline_cmd = baseline_command(
                definition,
                "alpha__one-1",
                baseline,
                root / "baseline" / "alpha__one-1.traj.json",
                7.5,
            )
            runtime = swebench_freehand.freehand_config_for(definition, freehand, 7.5)

        self.assertEqual("50", command[command.index("--max-steps") + 1])
        self.assertEqual("1800", command[command.index("--timeout") + 1])
        self.assertIn("agent.step_limit=50", baseline_cmd)
        self.assertIn("agent.cost_limit=7.5000", baseline_cmd)
        self.assertEqual(50, runtime["max_turns"])
        self.assertEqual(7.5, runtime["max_cost_usd"])


    def test_an_older_definition_keeps_its_recorded_limits(self) -> None:
        definition = {
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "instancesFile": "instances.txt",
            "limits": {"maxCostUsd": 3, "maxTimeSeconds": 1800},
            "instanceTimeoutSeconds": 1800,
            "models": [
                {
                    "arm": "lunate",
                    "tool": "lunate",
                    "tier": "budget",
                    "id": BUDGET,
                    "credential": "KEY",
                },
                {
                    "arm": "baseline",
                    "tool": "mini-swe-agent",
                    "tier": "budget",
                    "id": BUDGET,
                    "credential": "KEY",
                },
            ],
            "baseline": {
                "models": {BUDGET: "opencode_go/deepseek-v4.1-flash"},
                "stepLimit": 50,
                "costLimitUsd": 3,
            },
        }

        for arm in definition["models"]:
            self.assertEqual(
                {
                    "maxSteps": 50,
                    "maxCostUsd": 3.0,
                    "maxTimeSeconds": 1800,
                    "instanceTimeoutSeconds": 1800,
                },
                arm_limits(definition, arm),
            )


    def test_the_adapter_accepts_and_forwards_the_step_ceiling(self) -> None:
        args = swebench.parse_args(
            [
                "--instance",
                "alpha__one-1",
                "--model",
                BUDGET,
                "--lunate-bin",
                "/bin/lunate",
                "--max-steps",
                "50",
            ]
        )

        self.assertEqual(50, args.max_steps)
        self.assertIn("LUNATE_MAX_STEPS", CONTAINER_SCRIPT)
        self.assertIn('--max-steps "$LUNATE_MAX_STEPS"', CONTAINER_SCRIPT)


class SwebenchPromptClassHomeTests(unittest.TestCase):
    def overlay_arm(self) -> dict:
        return next(
            arm
            for arm in m1_definition()["models"]
            if arm_id(arm) == "lunate-small-class-budget"
        )

    def base_arm(self) -> dict:
        return next(
            arm
            for arm in m1_definition()["models"]
            if arm_id(arm) == "lunate-base-budget"
        )

    def test_the_overlay_arm_home_sets_the_profile_prompt_class_to_small(self) -> None:
        arm = self.overlay_arm()

        home = prompt_class_home_files(arm)
        settings = home["settings.json"]
        profile_name = settings["usages"]["chat"]
        profile = settings["profiles"][profile_name]
        provider = home["providers.json"]["providers"][0]

        self.assertEqual("small", profile["promptClass"])
        self.assertEqual(arm_chat_model(arm), profile["model"])
        self.assertEqual(profile["provider"], provider["name"])
        self.assertEqual("env:OPENCODE_GO_API_KEY", provider["credentialReference"])
        self.assertNotIn("tools", settings)
        self.assertNotIn("embeddings", settings["usages"])

    def test_the_overlay_arm_home_is_written_into_the_run_tree(self) -> None:
        arm = self.overlay_arm()
        with tempfile.TemporaryDirectory() as directory:
            home = swebench_run.arm_home(Path(directory), arm)
            written = json.loads((home / "settings.json").read_text(encoding="utf-8"))

        profile = written["profiles"][written["usages"]["chat"]]
        self.assertEqual("small", profile["promptClass"])
        self.assertEqual(arm_chat_model(arm), profile["model"])

    def test_the_base_arm_prepares_no_home(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = swebench_run.arm_home(Path(directory), self.base_arm())

        self.assertIsNone(home)

    def test_an_unknown_class_is_refused(self) -> None:
        definition = m1_definition()
        arm = {**self.overlay_arm(), "promptClass": "tiny"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            path.write_text(
                json.dumps({**definition, "models": [arm]}), encoding="utf-8"
            )
            with self.assertRaises(ValueError) as raised:
                load_definition(path)

        self.assertIn("tiny", str(raised.exception))
        self.assertIn("small", str(raised.exception))

    def test_a_class_on_a_baseline_arm_is_refused(self) -> None:
        definition = m1_definition()
        arm = next(
            arm for arm in definition["models"] if arm_tool(arm) == "freehand"
        )
        broken = {**arm, "promptClass": "small"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            path.write_text(
                json.dumps({**definition, "models": [*definition["models"][:2], broken]}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as raised:
                load_definition(path)

        self.assertIn(arm_id(arm), str(raised.exception))
        self.assertIn("promptClass", str(raised.exception))

    def test_the_overlay_arm_uses_the_home_not_a_harness_flag(self) -> None:
        definition = m1_definition()
        definition["_adapter"] = str(REPOSITORY / "scripts" / "eval" / "swebench.py")
        definition["_lunate_bin"] = str(REPOSITORY / "artifacts" / "linux-x64" / "lunate")
        definition["_config_dir"] = str(EVAL)
        definition["_eval_python"] = sys.executable
        definition["_docker"] = "docker"
        overlays = [
            arm
            for arm in definition["models"]
            if arm_id(arm).startswith("lunate-small-class-")
        ]
        bases = [
            arm for arm in definition["models"] if arm_id(arm).startswith("lunate-base-")
        ]

        self.assertEqual(2, len(overlays))
        self.assertEqual(2, len(bases))
        for arm in (*overlays, *bases):
            command = swebench_run.adapter_command(
                definition, "alpha__one-1", arm, 7.5, Path("/tmp/out")
            )
            self.assertNotIn("--framing", command)
            self.assertNotIn("--tools", command)

    def test_the_summary_and_row_record_the_prompt_class(self) -> None:
        definition = m1_definition()
        arm = self.overlay_arm()
        base = self.base_arm()
        definition.update(
            {
                "_run_id": "run-1",
                "_started_at": "2026-12-25T00:00:00Z",
                "_expected_head": None,
                "_keep_images": True,
                "_docker": "docker",
                "_subset": ["alpha__one-1"],
            }
        )

        def row_for(instance_id: str, model: dict) -> dict:
            return {
                "instanceId": instance_id,
                "resolved": True,
                "spendUsd": 0.1,
                "steps": 2,
                "seconds": 5.0,
                "failure": None,
                "promptClass": arm_prompt_class(model),
                "framing": None,
                "tools": None,
            }

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(
                swebench_run,
                "run_lunate_instance",
                side_effect=lambda d, i, m, w, r: row_for(i, m),
            ):
                result = swebench_run.run_arm(
                    definition, ["alpha__one-1"], "lunate", Path(directory)
                )

        by_name = {arm["armId"]: arm for arm in result["arms"]}
        self.assertIsNone(by_name[arm_id(base)]["promptClass"])
        self.assertEqual("small", by_name[arm_id(arm)]["promptClass"])
        self.assertIsNone(by_name[arm_id(base)]["instances"][0]["promptClass"])
        self.assertEqual(
            "small", by_name[arm_id(arm)]["instances"][0]["promptClass"]
        )


class SwebenchContainerNameTests(unittest.TestCase):
    """Every arm and instance of the committed sample computes a distinct container name."""

    def test_the_committed_sample_and_every_m1_arm_compute_unique_names_within_the_limit(self) -> None:
        from swebench_execution import CONTAINER_NAME_LIMIT, container_name

        definition = m1_definition()
        instances = load_subset(EVAL / definition["instancesFile"])
        arms = expected_arms()

        names: dict[str, str] = {}
        for arm_name in arms:
            model = next(
                arm for arm in definition["models"] if arm_id(arm) == arm_name
            )
            for instance_id in instances:
                key = f"{arm_name} \0 {instance_id}"
                name = container_name(
                    instance_id, arm_name, arm_chat_model(model)
                )
                self.assertLessEqual(len(name), CONTAINER_NAME_LIMIT, key)
                self.assertNotIn(name, names, f"{key} collides with {names.get(name, '')}")
                names[name] = key

    def test_the_recorded_long_instance_arm_pair_is_distinct(self) -> None:
        from swebench_execution import container_name

        instance_id = "matplotlib__matplotlib-20488"
        model = "opencode-go/gpt-6-luna"
        lunate = container_name(
            instance_id, "lunate-small-class-gpt-6-luna", model
        )
        freehand = container_name(instance_id, "freehand-gpt-6-luna", model)

        self.assertNotEqual(lunate, freehand)

    def test_a_name_is_stable_for_the_same_instance_arm_and_model(self) -> None:
        from swebench_execution import container_name

        arguments = (
            "matplotlib__matplotlib-20488",
            "lunate-small-class-gpt-6-luna",
            "opencode-go/gpt-6-luna",
        )

        self.assertEqual(
            container_name(*arguments),
            container_name(*arguments),
        )


if __name__ == "__main__":
    unittest.main()
