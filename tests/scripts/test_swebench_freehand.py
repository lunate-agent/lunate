"""FreeHand as a second SWE-bench baseline arm: config, container, patch and statuses."""

import http.server
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_execution import PATCH_COLLECTOR  # noqa: E402
from swebench_process import safe  # noqa: E402
from swebench_pricing import missing_price_error, price_records  # noqa: E402
from swebench_run_support import (  # noqa: E402
    arm_id,
    arm_tool,
    load_definition,
    load_presets,
    summarize_arm,
)
import swebench_freehand  # noqa: E402
import swebench_run  # noqa: E402

EVAL = REPOSITORY / "eval" / "swebench"
FIXTURES = REPOSITORY / "tests" / "fixtures" / "swebench" / "freehand"
MODEL = "opencode-go/deepseek-v4.1-flash"
COMMIT = "e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c"


def make_source(root: Path) -> Path:
    source = root / "FreeHand"
    runtime = source / "src" / "freehand" / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    fixture = (
        REPOSITORY / "tests" / "fixtures" / "swebench" / "freehand" / "providers.py"
    )
    (runtime / "run.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    (runtime / "agent.py").write_text("# freehand runtime\n", encoding="utf-8")
    (runtime / "providers.py").write_text(
        fixture.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (source / "src" / "freehand" / "prompt.md").write_text("freehand prompt\n", encoding="utf-8")
    return source


def freehand_definition(root: Path, *, source: Path | None = None) -> dict:
    return {
        "dataset": "SWE-bench/SWE-bench_Verified",
        "split": "test",
        "instancesFile": "instances.txt",
        "limits": {"maxCostUsd": 10, "maxTimeSeconds": 600},
        "instanceTimeoutSeconds": 60,
        "models": [
            {
                "arm": "freehand",
                "tool": "freehand",
                "tier": "budget",
                "id": MODEL,
                "credential": "OPENCODE_GO_API_KEY",
            }
        ],
        "baseline": {
            "models": {MODEL: "opencode_go/deepseek-v4.1-flash"},
            "stepLimit": 50,
            "costLimitUsd": 3,
            "apiBase": {MODEL: "https://opencode.ai/inference/go/openai/v1"},
        },
        "_docker": "docker",
        "_eval_python": sys.executable,
        "_subset": ["alpha__one-1"],
        "_run_id": "run-1",
        "_started_at": "2026-12-23T00:00:00Z",
        "_problem_statements": {"alpha__one-1": "Fix the bug in the project."},
        "_freehand_source": str(source or make_source(root)),
    }


def fake_run_command(
    meta: object, patch: str = "diff --git a/x b/x\n", stderr_log: str | None = None
):
    """A fake container engine and official harness for one FreeHand instance."""

    def run(command, *, cwd, env, log, timeout=None):
        if command[0] == "docker" and command[1] == "pull":
            return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")
        if command[0] == "docker" and command[1] == "run":
            mount = next(
                part for part in command if part.endswith(":/freehand-run")
            )
            run_dir = Path(mount[: -len(":/freehand-run")])
            if meta is not None:
                state = run_dir / "session" / ".state"
                state.mkdir(parents=True, exist_ok=True)
                (state / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
            if stderr_log is not None:
                log_dir = run_dir / "session" / "log"
                log_dir.mkdir(parents=True, exist_ok=True)
                (log_dir / "stderr.log").write_text(stderr_log, encoding="utf-8")
            if patch is not None:
                (run_dir / "patch.diff").write_text(patch, encoding="utf-8")
            (run_dir / "collector-exit-code").write_text("0\n", encoding="utf-8")
            return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")
        if "--run_id" in command:
            instance = command[command.index("--instance_ids") + 1]
            run_id = command[command.index("--run_id") + 1]
            (Path(cwd) / f"report.{run_id}.json").write_text(
                json.dumps(
                    {
                        "resolved_instances": 1,
                        "unresolved_instances": 0,
                        "dataset_instances": 1,
                        "resolved_ids": [instance],
                    }
                ),
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")
        return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")

    return run


class HeaderCaptureServer:
    """A local HTTP endpoint recording each POST request's headers."""

    def __init__(self) -> None:
        self.headers: list[dict[str, str]] = []
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                stub.headers.append(
                    {key.lower(): value for key, value in self.headers.items()}
                )
                payload = b'{"ok": true}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *arguments: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> str:
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __exit__(self, *exception: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


def load_staged_providers(path: Path) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(f"staged_providers_{id(path)}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SwebenchFreeHandConfigTests(unittest.TestCase):
    def test_the_config_parses_pins_the_commit_and_names_the_opencode_go_endpoint(self) -> None:
        config = swebench_freehand.load_freehand_config()

        self.assertEqual(COMMIT, config["commit"])
        self.assertEqual("openai-chat", config["provider"])
        self.assertEqual("OPENCODE_GO_API_KEY", config["api_key_env"])
        self.assertEqual("api_key", config["auth"])
        self.assertIs(False, config["stream"])
        self.assertIs(False, config["prompt_cache_key"])
        self.assertEqual("/testbed", config["workdir"])
        preset = load_presets()["opencode-go"]
        self.assertEqual(preset["baseUrls"]["openai-chat"], config["api_base"])
        definition = load_definition(EVAL / "run.json")
        self.assertEqual(definition["baseline"]["apiBase"][MODEL], config["api_base"])

    def test_the_runtime_config_overlays_the_arm_model_and_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            definition = freehand_definition(Path(directory))
            model = definition["models"][0]

            config = swebench_freehand.freehand_config_for(definition, model, 2.5)

        self.assertEqual("deepseek-v4.1-flash", config["model"])
        self.assertEqual("https://opencode.ai/inference/go/openai/v1", config["api_base"])
        self.assertEqual(50, config["max_turns"])
        self.assertEqual(2.5, config["max_cost_usd"])


class SwebenchFreeHandPatchAndMetaTests(unittest.TestCase):
    def run_instance(self, meta: object, patch: str | None = "diff --git a/x b/x\n") -> dict:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            definition = freehand_definition(root)
            model = definition["models"][0]
            with mock.patch.object(
                swebench_freehand, "run_command", side_effect=fake_run_command(meta, patch)
            ):
                return swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, work, 10.0
                )

    def test_the_patch_is_the_git_diff_of_the_workdir_not_a_patch_from_meta(self) -> None:
        diff = "diff --git a/src/app.py b/src/app.py\n+fixed\n"
        row = self.run_instance(
            {"status": "done", "cost_usd": 0.04, "turns": 3, "patch": "not the diff"},
            patch=diff,
        )

        self.assertTrue(row["hasPatch"])
        self.assertIsNone(row["failure"])
        self.assertIn('git("diff", "HEAD", "--binary")', PATCH_COLLECTOR)
        self.assertIn("collect_patch.py", swebench_freehand.FREEHAND_CONTAINER_SCRIPT)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            definition = freehand_definition(root)
            model = definition["models"][0]
            with mock.patch.object(
                swebench_freehand,
                "run_command",
                side_effect=fake_run_command(
                    {"status": "done", "cost_usd": 0.04, "turns": 3, "patch": "not the diff"},
                    diff,
                ),
            ):
                swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, work, 10.0
                )
            predictions = list((work / "baseline").glob("*.predictions.jsonl"))
            self.assertEqual(1, len(predictions))
            record = json.loads(predictions[0].read_text(encoding="utf-8"))
            self.assertEqual(diff, record["model_patch"])

    def test_a_missing_meta_json_is_a_no_session_infrastructure_failure(self) -> None:
        row = self.run_instance(None)

        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertIn("no session", row["failure"])
        self.assertFalse(row["completed"])
        arm = summarize_arm("baseline", "budget", MODEL, [row])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])

    def test_a_signal_killed_freehand_run_is_killed_not_no_session(self) -> None:
        def fake_run(command, *, cwd, env, log, timeout=None):
            if command[0] == "docker" and command[1] == "pull":
                return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")
            if command[0] == "docker" and command[1] == "run":
                return subprocess.CompletedProcess(
                    args=command, returncode=137, stdout="", stderr="killed"
                )
            return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            definition = freehand_definition(root)
            model = definition["models"][0]
            with mock.patch.object(swebench_freehand, "run_command", side_effect=fake_run):
                row = swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, work, 10.0
                )

        self.assertEqual(137, row["exitCode"])
        self.assertFalse(row["hasExitCodeFile"])
        self.assertFalse(row["hasPatch"])
        self.assertEqual("killed", row["infraFailure"]["kind"])
        self.assertEqual("SIGKILL", row["infraFailure"]["signal"])
        self.assertIn("SIGKILL", row["failure"])
        arm = summarize_arm("freehand", "budget", MODEL, [row])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])

    def test_spend_comes_from_meta_cost_usd(self) -> None:
        row = self.run_instance({"status": "done", "cost_usd": 0.0423, "turns": 2})

        self.assertAlmostEqual(0.0423, row["spendUsd"])
        self.assertEqual(2, row["steps"])

    def test_a_missing_or_zero_cost_is_unpriced(self) -> None:
        for cost in (None, 0, -1):
            row = self.run_instance({"status": "done", "cost_usd": cost, "turns": 2})
            self.assertIsNone(row["spendUsd"])


class SwebenchFreeHandSessionMetricsTests(unittest.TestCase):
    """A FreeHand row records its own session's turns, tokens and spend (#1245)."""

    def run_instance(
        self,
        meta: object,
        stderr_log: str | None = None,
        patch: str | None = "diff --git a/x b/x\n",
    ) -> dict:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            definition = freehand_definition(root)
            model = definition["models"][0]
            with mock.patch.object(
                swebench_freehand,
                "run_command",
                side_effect=fake_run_command(meta, patch, stderr_log=stderr_log),
            ):
                return swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, work, 10.0
                )

    def recorded_session(self, name: str) -> tuple[dict, str]:
        base = FIXTURES / name
        meta = json.loads((base / "meta.json").read_text(encoding="utf-8"))
        log = (base / "stderr.log").read_text(encoding="utf-8")
        return meta, log

    def test_recorded_rows_carry_turns_tokens_spend_and_are_arm_results(self) -> None:
        cases = (
            ("recorded-9-turns", 9, 0.0032, 18432, 512),
            ("recorded-16-turns", 16, 0.0102, 42118, 1204),
        )
        for name, turns, spend, input_tokens, output_tokens in cases:
            with self.subTest(name=name):
                meta, log = self.recorded_session(name)
                self.assertIn(f"total in {input_tokens:,}", log)
                self.assertIn(f"out {output_tokens:,}", log)

                row = self.run_instance(meta, log)

                self.assertTrue(row["resolved"])
                self.assertTrue(row["hasPatch"])
                self.assertEqual("done", row["exitStatus"])
                self.assertEqual(turns, row["steps"])
                self.assertEqual(input_tokens, row["inputTokens"])
                self.assertEqual(output_tokens, row["outputTokens"])
                self.assertAlmostEqual(spend, row["spendUsd"], places=6)
                self.assertIsNone(row["infraFailure"])
                self.assertEqual(0, row["decisionSteps"])
                self.assertEqual(0, row["semanticSearchCalls"])
                arm = summarize_arm("freehand", "budget", MODEL, [row])
                self.assertEqual(0, arm["infrastructureFailureCount"])
                self.assertEqual(1, arm["resolved"])
                self.assertEqual(turns, arm["steps"])
                self.assertEqual(input_tokens, arm["inputTokens"])
                self.assertEqual(output_tokens, arm["outputTokens"])

    def test_a_freehand_rows_steps_reach_steps_per_resolved(self) -> None:
        meta, log = self.recorded_session("recorded-9-turns")
        row = self.run_instance(meta, log)

        arm = summarize_arm("freehand", "budget", MODEL, [row])

        self.assertEqual(9, arm["steps"])
        self.assertEqual(9.0, arm["stepsPerResolved"])

    def test_a_genuinely_empty_freehand_session_is_still_no_session(self) -> None:
        meta = {
            "status": "done",
            "turn": 0,
            "model_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "cost_known": True,
        }
        log = (
            "18:00:00 start: model=gpt-6-luna effort=high "
            "api=https://opencode.ai/inference/go/openai/v1\n"
            "18:00:00 finished: done after 0 turns, $0.00\n"
        )

        row = self.run_instance(meta, log, patch=None)

        self.assertEqual(0, row["steps"])
        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertIn("no session", row["failure"])
        self.assertFalse(row["completed"])
        arm = summarize_arm("freehand", "budget", MODEL, [row])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])

    def test_absent_session_fields_stay_null_not_zero(self) -> None:
        meta = {"status": "done", "turn": 3, "cost_usd": 0.1}

        row = self.run_instance(meta)
        arm = summarize_arm("freehand", "budget", MODEL, [row])

        self.assertEqual(3, row["steps"])
        self.assertIsNone(row["inputTokens"])
        self.assertIsNone(row["outputTokens"])
        self.assertIsNone(arm["inputTokens"])
        self.assertIsNone(arm["outputTokens"])

    def test_log_fallbacks_supply_turns_tokens_and_spend_when_meta_omits_them(self) -> None:
        meta = {"status": "done"}
        log = (
            "12:00:00 turn 5 | context 1,000 tokens | total in 7,500 (cached 1,000) "
            "out 250 | $0.02 | 0.2 min elapsed | 1 tool calls | 9 items\n"
            "12:00:00 finished: done after 5 turns, $0.02\n"
        )

        row = self.run_instance(meta, log)

        self.assertEqual(5, row["steps"])
        self.assertEqual(7500, row["inputTokens"])
        self.assertEqual(250, row["outputTokens"])
        self.assertAlmostEqual(0.02, row["spendUsd"])

    def test_a_signal_killed_freehand_row_with_stats_stays_killed(self) -> None:
        meta = {"status": "done", "turn": 4, "input_tokens": 900, "output_tokens": 80,
                "cost_usd": 0.02}

        def fake_run(command, *, cwd, env, log, timeout=None):
            if command[0] == "docker" and command[1] == "pull":
                return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")
            if command[0] == "docker" and command[1] == "run":
                mount = next(part for part in command if part.endswith(":/freehand-run"))
                run_dir = Path(mount[: -len(":/freehand-run")])
                state = run_dir / "session" / ".state"
                state.mkdir(parents=True, exist_ok=True)
                (state / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
                return subprocess.CompletedProcess(
                    args=command, returncode=137, stdout="", stderr="killed"
                )
            return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = freehand_definition(root)
            model = definition["models"][0]
            with mock.patch.object(swebench_freehand, "run_command", side_effect=fake_run):
                row = swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, root / "work", 10.0
                )

        self.assertEqual(4, row["steps"])
        self.assertFalse(row["hasExitCodeFile"])
        self.assertFalse(row["hasPatch"])
        self.assertEqual("killed", row["infraFailure"]["kind"])
        self.assertEqual("SIGKILL", row["infraFailure"]["signal"])
        arm = summarize_arm("freehand", "budget", MODEL, [row])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])


class SwebenchFreeHandStopReasonTests(unittest.TestCase):
    def test_done_is_a_completed_run(self) -> None:
        outcome = swebench_freehand.freehand_outcome({"status": "done"})

        self.assertTrue(outcome["completed"])
        self.assertIsNone(outcome["failure"])
        self.assertEqual("done", outcome["exitStatus"])

    def test_failure_stop_reasons_are_preserved(self) -> None:
        for status in ("max_turns", "max_cost_usd", "context_full", "error"):
            outcome = swebench_freehand.freehand_outcome({"status": status})
            self.assertFalse(outcome["completed"])
            self.assertEqual(status, outcome["exitStatus"])
            self.assertIn(status, outcome["failure"])

    def test_the_row_carries_each_stop_reason(self) -> None:
        for status in ("max_turns", "max_cost_usd", "context_full", "error"):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                work = root / "work"
                definition = freehand_definition(root)
                model = definition["models"][0]
                with mock.patch.object(
                    swebench_freehand,
                    "run_command",
                    side_effect=fake_run_command({"status": status, "cost_usd": 0.1, "turns": 4}),
                ):
                    row = swebench_freehand.run_freehand_instance(
                        definition, "alpha__one-1", model, work, 10.0
                    )
            self.assertFalse(row["completed"])
            self.assertEqual(status, row["exitStatus"])
            self.assertIn(status, row["failure"])
            self.assertIsNone(row["infraFailure"])


class SwebenchFreeHandSessionHeaderTests(unittest.TestCase):
    def stage(self, root: Path, run_id: str, instance_id: str) -> tuple[Path, dict]:
        definition = freehand_definition(root)
        definition["_run_id"] = run_id
        model = definition["models"][0]
        session = root / f"session-{run_id}-{safe(instance_id)}"
        swebench_freehand.stage_freehand_session(
            definition, model, instance_id, session, root / "work", 10.0
        )
        config = json.loads((session / "config.json").read_text(encoding="utf-8"))
        return session, config

    def test_the_staged_request_carries_the_run_derived_session_header(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, first_config = self.stage(root, "run-1", "alpha__one-1")
            second, second_config = self.stage(root, "run-2", "alpha__one-1")
            source = root / "FreeHand" / "src" / "freehand" / "runtime" / "providers.py"
            self.assertNotIn("request_headers", source.read_text(encoding="utf-8"))

            definition = freehand_definition(root)
            definition["_run_id"] = "run-1"
            first_header = first_config["request_headers"]["x-opencode-session"]
            second_header = second_config["request_headers"]["x-opencode-session"]
            self.assertEqual(
                swebench_freehand.freehand_session_id(
                    definition, definition["models"][0], "alpha__one-1"
                ),
                first_header,
            )
            self.assertIn("run-1", first_header)
            self.assertIn("alpha__one-1", first_header)
            self.assertIn("run-2", second_header)
            self.assertNotEqual(first_header, second_header)

            capture = HeaderCaptureServer()
            with capture as url:
                for session, config in ((first, first_config), (second, second_config)):
                    providers = load_staged_providers(session / "src" / "providers.py")
                    providers._post(
                        types.SimpleNamespace(cfg=config),
                        url + "/chat/completions",
                        {"Content-Type": "application/json"},
                        {"model": config["model"], "messages": []},
                        lambda response: response,
                    )
                sent = [request["x-opencode-session"] for request in capture.headers]
            self.assertEqual([first_header, second_header], sent)


class SwebenchFreeHandProviderRejectionTests(unittest.TestCase):
    def test_a_missing_session_400_is_a_rejected_infrastructure_failure(self) -> None:
        failure_log = (
            REPOSITORY
            / "tests"
            / "fixtures"
            / "swebench"
            / "infra"
            / "freehand-missing-session.log"
        ).read_text(encoding="utf-8")
        meta = {
            "status": "error",
            "turns": 1,
            "cost_usd": 0.0,
            "finish_summary": (
                "opencode.ai answered HTTP 400: Request is missing x-opencode-session "
                "and cannot be routed efficiently."
            ),
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = freehand_definition(root)
            model = definition["models"][0]
            with mock.patch.object(
                swebench_freehand,
                "run_command",
                side_effect=fake_run_command(meta, stderr_log=failure_log),
            ):
                row = swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, root / "work", 10.0
                )

        self.assertIsNotNone(row["infraFailure"])
        self.assertEqual("rejected", row["infraFailure"]["kind"])
        self.assertEqual(400, row["infraFailure"]["status"])
        self.assertIn("MissingSessionID", row["infraFailure"]["message"])
        self.assertIn("opencode.ai", row["infraFailure"]["message"])
        self.assertIn("provider rejected error", row["failure"])
        self.assertFalse(row["completed"])
        arm = summarize_arm("freehand", "budget", MODEL, [row])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])


class SwebenchFreeHandContainerTests(unittest.TestCase):
    def test_the_launcher_is_the_container_engine_and_never_the_host(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = freehand_definition(root)
            model = definition["models"][0]
            run_dir = root / "run"
            session = run_dir / "session"
            command = swebench_freehand.freehand_command(
                definition, "alpha__one-1", model, run_dir, session, "image:latest"
            )

        self.assertEqual("docker", command[0])
        self.assertEqual("run", command[1])
        self.assertIn("image:latest", command)
        self.assertIn("--entrypoint", command)
        self.assertIn("/bin/bash", command)
        self.assertIn(f"{session}:/freehand-session", command)
        self.assertIn("bash /freehand-run/run.sh", command)
        self.assertNotIn(str(session / "src" / "run.sh"), command)
        self.assertNotEqual("bash", command[0])

    def test_staging_writes_the_session_dir_and_runs_only_through_docker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            work = root / "work"
            definition = freehand_definition(root)
            model = definition["models"][0]
            commands: list[list[str]] = []
            fake = fake_run_command({"status": "done", "cost_usd": 0.1, "turns": 1})

            def recording(command, *, cwd, env, log, timeout=None):
                commands.append(list(command))
                return fake(command, cwd=cwd, env=env, log=log, timeout=timeout)

            with mock.patch.object(swebench_freehand, "run_command", side_effect=recording):
                swebench_freehand.run_freehand_instance(
                    definition, "alpha__one-1", model, work, 10.0
                )

            session = work / "baseline" / f"{arm_id(model)}-{safe('alpha__one-1')}" / "session"
            self.assertTrue((session / "src" / "run.sh").is_file())
            self.assertTrue((session / "prompt.md").is_file())
            self.assertTrue((session / "config.json").is_file())
            self.assertTrue((session / "task.md").is_file())
            self.assertTrue((session / "transcript.json").is_file())
            self.assertTrue((session / "log").is_dir())
            self.assertTrue((session / ".state").is_dir())
            self.assertEqual("Fix the bug in the project.\n", (session / "task.md").read_text())
            config = json.loads((session / "config.json").read_text())
            self.assertEqual("openai-chat", config["provider"])
            self.assertEqual("/testbed", config["workdir"])
            # Only the container engine and the official evaluation run; FreeHand's run.sh is
            # never invoked as a host command.
            for command in commands:
                self.assertTrue(
                    command[0] == "docker" or command[0] == sys.executable,
                    command,
                )
                self.assertNotIn(str(session / "src" / "run.sh"), command)
                self.assertFalse(command[0] == "bash")


class SwebenchFreeHandPricingAndSelectionTests(unittest.TestCase):
    def test_the_price_preflight_accepts_freehand_without_a_registry_entry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            definition = freehand_definition(Path(directory))
            records = price_records(definition, definition["models"])

        self.assertEqual(1, len(records))
        self.assertEqual("freehand", records[0]["tool"])
        self.assertIsNotNone(records[0]["pricedBy"])
        self.assertIsNone(missing_price_error(records))

    def test_the_definition_loader_accepts_a_freehand_arm(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
            definition = freehand_definition(root)
            definition["models"] = [
                {
                    "arm": "lunate",
                    "tool": "lunate",
                    "tier": "budget",
                    "id": MODEL,
                    "credential": "OPENCODE_GO_API_KEY",
                    "semanticSearch": "off",
                },
                definition["models"][0],
            ]
            path = root / "run.json"
            path.write_text(json.dumps(definition), encoding="utf-8")

            loaded = load_definition(path)

        self.assertEqual(["lunate", "freehand"], [arm_tool(arm) for arm in loaded["models"]])

    def test_a_freehand_arm_without_a_lunate_counterpart_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = freehand_definition(root)
            definition["models"] = [
                {
                    "arm": "lunate",
                    "tool": "lunate",
                    "tier": "budget",
                    "id": "opencode-go/other-model",
                    "credential": "OPENCODE_GO_API_KEY",
                    "semanticSearch": "off",
                },
                definition["models"][0],
            ]
            path = root / "run.json"
            path.write_text(json.dumps(definition), encoding="utf-8")

            with self.assertRaises(ValueError) as raised:
                load_definition(path)

        self.assertIn("which no lunate arm runs", str(raised.exception))

    def test_the_baseline_pass_runs_both_external_baselines(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = freehand_definition(root)
            definition["models"] = [
                {
                    "arm": "mini",
                    "tool": "mini-swe-agent",
                    "tier": "budget",
                    "id": MODEL,
                    "credential": "OPENCODE_GO_API_KEY",
                },
                definition["models"][0],
            ]
            definition["_run_id"] = "run-1"
            definition["_started_at"] = "2026-12-23T00:00:00Z"
            definition["_expected_head"] = None
            definition["_keep_images"] = True
            called: list[str] = []

            def row(instance_id: str, model: dict) -> dict:
                called.append(arm_tool(model))
                return {
                    "instanceId": instance_id,
                    "resolved": True,
                    "spendUsd": 0.1,
                    "steps": 2,
                    "seconds": 5.0,
                    "failure": None,
                }

            with mock.patch.object(
                swebench_run,
                "run_baseline_instance",
                side_effect=lambda d, i, m, w, r: row(i, m),
            ), mock.patch.object(
                swebench_run,
                "run_freehand_instance",
                side_effect=lambda d, i, m, w, r: row(i, m),
            ):
                arm = swebench_run.run_arm(
                    definition, ["alpha__one-1"], "baseline", root / "work"
                )

        self.assertEqual(["mini-swe-agent", "freehand"], called)
        self.assertEqual(
            ["mini-swe-agent", "freehand"],
            [item["tool"] for item in arm["arms"]],
        )

    def test_the_runner_selects_the_freehand_runner_by_tool(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            definition = freehand_definition(root)
            definition["_run_id"] = "run-1"
            definition["_started_at"] = "2026-12-23T00:00:00Z"
            definition["_expected_head"] = None
            definition["_keep_images"] = True
            calls: list[str] = []

            def runner(definition, instance_id, model, work_root, remaining):
                calls.append(instance_id)
                return {
                    "instanceId": instance_id,
                    "resolved": True,
                    "spendUsd": 0.1,
                    "steps": 2,
                    "seconds": 5.0,
                    "failure": None,
                }

            with mock.patch.object(swebench_run, "run_freehand_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    definition, ["alpha__one-1"], "freehand", root / "work"
                )

        self.assertEqual(["alpha__one-1"], calls)
        self.assertEqual("freehand", arm["arms"][0]["tool"])
        self.assertEqual("freehand", arm["arms"][0]["armId"])


if __name__ == "__main__":
    unittest.main()
