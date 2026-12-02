import ast
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from swebench_adapter_support import (
    ADAPTER,
    REPOSITORY_ROOT,
    AdapterTestCase,
    load_adapter_module,
)


def python38_problems(source: str) -> list[str]:
    """Why the collector source is not safe on the images' Python 3.8, empty when it is.

    `ast.parse(feature_version=(3, 8))` rejects syntax 3.8 cannot compile, but a PEP 585
    subscript is legal syntax there and only fails when it is evaluated: the future import defers
    annotations, while a module-level value such as `NAMES = list[int]` is still evaluated at
    import time, so the source must have the one and no such value.
    """
    tree = ast.parse(source, feature_version=(3, 8))
    problems = []
    deferred = any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in tree.body
    )
    if not deferred:
        problems.append(
            "the collector must defer its annotations for the images' Python 3.8"
        )
    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for node in ast.walk(statement):
            if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
                problems.append(
                    "the collector evaluates a PEP 585 subscript at module level "
                    f"on line {node.lineno}"
                )
    return problems


def python38_interpreter() -> str | None:
    """The Python 3.8 interpreter to execute the collector with, None when the host has none.

    `LUNATE_PYTHON38` names the interpreter the CI gate installs. A value that is missing or is not
    3.8 fails the calling test instead of skipping it, so a leg that lost its interpreter cannot
    quietly pass without executing the collector on the images' oldest Python.
    """
    named = os.environ.get("LUNATE_PYTHON38")
    candidates = [named] if named else []
    found = shutil.which("python3.8")
    if found:
        candidates.append(found)
    for candidate in candidates:
        try:
            result = subprocess.run(
                [candidate, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                capture_output=True,
                text=True,
                check=False,
            )
            version = result.stdout.strip()
        except OSError as error:
            version = f"cannot run: {error}"
        if version == "3.8":
            return candidate
        if candidate == named:
            raise AssertionError(
                f"LUNATE_PYTHON38={candidate} is not a Python 3.8 interpreter ({version})"
            )
    return None


class SwebenchAdapterPreflightTests(AdapterTestCase):
    def on_home(self) -> Path:
        home = self.tmp / f"home-{self._testMethodName}"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "usages": {"embeddings": "embeddings"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )
        return home

    def test_help_lists_the_documented_flags(self) -> None:
        result = self.run_adapter("--help")

        self.assertEqual(0, result.returncode, result.stderr)
        for flag in (
            "--dry-run",
            "--instance",
            "--model",
            "--lunate-bin",
            "--dataset-file",
            "--dataset-name",
            "--split",
            "--output-dir",
            "--run-id",
            "--evaluate",
            "--env",
            "--timeout",
            "--max-cost",
            "--max-time",
            "--max-workers",
            "--lunate-home",
            "--preflight",
        ):
            self.assertIn(flag, result.stdout)
        self.assertIn("ProgramBench", result.stdout)

    def test_a_missing_instance_is_a_usage_error_without_a_run_directory(self) -> None:
        result = self.run_adapter(*self.base_arguments("--dry-run"))

        self.assertEqual(2, result.returncode)
        self.assertIn("--instance", result.stderr)
        self.assertFalse(self.output.exists())

    def test_a_lunate_home_without_settings_is_a_usage_error(self) -> None:
        home = self.tmp / "home-missing-settings"
        home.mkdir()
        (home / "providers.json").write_text("{}", encoding="utf-8")

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-home",
                "--lunate-home",
                str(home),
            )
        )

        self.assertEqual(2, result.returncode)
        self.assertIn("settings.json", result.stderr)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.docker_args.exists())

    def test_a_preflight_the_startup_refuses_fails_before_the_sample(self) -> None:
        home = self.tmp / "home-on"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "usages": {"embeddings": "embeddings"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_PREFLIGHT_LOG=(
                    "lunate: semantic_search is enabled in 'tools.extra' but the embeddings "
                    "profile 'embeddings' is unavailable (provider 'bench-openrouter' declares "
                    "no URL for family 'openai-chat'); fix the profile or remove "
                    "'semantic_search' from 'tools.extra'.\n"
                )
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("semantic_search preflight failed", result.stderr)
        self.assertIn("tools.extra", result.stderr)
        self.assertFalse((self.run_root("run-preflight") / "predictions.jsonl").exists())

    def test_a_clean_or_limit_stopped_preflight_passes(self) -> None:
        home = self.tmp / "home-on"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "usages": {"embeddings": "embeddings"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-ok",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_EXIT="4"),
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("preflight passed", result.stderr)
        self.assertFalse((self.run_root("run-preflight-ok") / "predictions.jsonl").exists())
        self.assertTrue(
            (
                self.run_root("run-preflight-ok")
                / "preflight"
                / "alpha__one-1"
                / "lunate-home"
                / "settings.json"
            ).is_file()
        )

    def test_the_preflight_composes_the_home_tool_set_without_forcing_the_tool(self) -> None:
        home = self.on_home()

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-home",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        script = (
            self.run_root("run-preflight-home") / "preflight" / "alpha__one-1" / "preflight.sh"
        ).read_text(encoding="utf-8")
        # --extra-tools would replace the home's tools.extra list and add the tool itself.
        self.assertNotIn("--extra-tools", script)
        self.assertNotIn("--tools read", script)
        self.assertIn("--tools __semantic_search_preflight_probe__", script)

    def test_a_tool_list_without_semantic_search_fails_before_the_sample(self) -> None:
        home = self.on_home()

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-tools",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_PREFLIGHT_TOOLS_LOG=(
                    "lunate: --tools names unknown tools: "
                    "'__semantic_search_preflight_probe__'; available: read, write\n"
                )
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("not in the first session's tool list", result.stderr)
        self.assertFalse((self.run_root("run-preflight-tools") / "predictions.jsonl").exists())

    def test_a_search_error_fails_with_the_calls_own_message(self) -> None:
        home = self.on_home()
        error = (
            "semantic_search could not embed 'semantic search preflight' with the embeddings "
            "profile 'embeddings': HTTP 400 bad request"
        )
        search = (
            json.dumps(dict(type="tool_call_start", callId="p1", toolName="semantic_search"))
            + "\n"
            + json.dumps(
                dict(type="tool_call_result", callId="p1", output=error, isError=True)
            )
            + "\n"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-search-error",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_SEARCH=search),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("HTTP 400", result.stderr)
        self.assertFalse(
            (self.run_root("run-preflight-search-error") / "predictions.jsonl").exists()
        )

    def test_an_empty_search_result_fails_before_the_sample(self) -> None:
        home = self.on_home()
        search = (
            json.dumps(dict(type="tool_call_start", callId="p1", toolName="semantic_search"))
            + "\n"
            + json.dumps(
                dict(
                    type="tool_call_result",
                    callId="p1",
                    output="No indexed files match 'semantic search preflight'",
                    isError=False,
                )
            )
            + "\n"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-search-empty",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_SEARCH=search),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("No indexed files match", result.stderr)
        self.assertFalse(
            (self.run_root("run-preflight-search-empty") / "predictions.jsonl").exists()
        )

    def test_a_probe_that_never_calls_the_tool_fails_before_the_sample(self) -> None:
        home = self.on_home()

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-no-call",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_SEARCH=""),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("did not call semantic_search", result.stderr)
        self.assertFalse(
            (self.run_root("run-preflight-no-call") / "predictions.jsonl").exists()
        )

    def test_a_non_elf_binary_is_refused_before_docker(self) -> None:
        text_binary = self.tmp / "text-binary"
        text_binary.write_text("#!/bin/sh\n", encoding="utf-8")
        text_binary.chmod(0o755)
        arguments = self.base_arguments(
            "--dry-run",
            "--instance",
            "alpha__one-1",
            "--run-id",
            "run-3",
            "--env",
            "FAKE_API_KEY",
        )
        arguments[arguments.index("--lunate-bin") + 1] = str(text_binary)

        result = self.run_adapter(*arguments)

        self.assertEqual(1, result.returncode)
        self.assertIn("linux-x64 ELF", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_a_missing_credential_stops_before_the_container(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-4",
                "--env",
                "MISSING_PROVIDER_KEY",
            ),
            environment=self.adapter_environment(MISSING_PROVIDER_KEY=""),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("MISSING_PROVIDER_KEY", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_a_missing_official_harness_is_an_honest_failure(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-6",
                "--env",
                "FAKE_API_KEY",
                "--evaluate",
                "always",
            ),
            environment=self.adapter_environment(with_harness=False),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("pip install swebench", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_the_old_dataset_image_name_is_derived(self) -> None:
        module = load_adapter_module("swebench_adapter")

        self.assertEqual(
            "swebench/sweb.eval.x86_64.alpha_1776_one-1",
            module.instance_image({"instance_id": "alpha__one-1"}),
        )
        self.assertEqual(
            "example/alpha-one:latest",
            module.instance_image({"instance_id": "alpha__one-1", "image": "example/alpha-one:latest"}),
        )

    def test_the_current_official_dataset_is_the_default(self) -> None:
        module = load_adapter_module("swebench_adapter_default")

        self.assertEqual("SWE-bench/SWE-bench_Verified", module.DEFAULT_DATASET)

    def test_the_patch_collector_parses_as_python38_and_defers_its_annotations(self) -> None:
        module = load_adapter_module("swebench_adapter_patch_python38")

        self.assertEqual([], python38_problems(module.PATCH_COLLECTOR))

    def test_the_python38_check_fails_a_collector_a_38_image_cannot_import(self) -> None:
        problems = python38_problems(
            "import subprocess\n"
            "NAMES = list[int]\n"
            "def git(*args: str) -> subprocess.CompletedProcess[bytes]:\n"
            "    return None\n"
        )

        self.assertTrue(
            any("defer its annotations" in problem for problem in problems), problems
        )
        self.assertTrue(
            any("PEP 585 subscript at module level on line 2" in problem for problem in problems),
            problems,
        )

    def collect_a_patch(
        self, interpreter: str, source: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run the collector source over a repo holding every artifact kind the patch must sort.

        `interpreter` is the Python the collector runs on; `source` defaults to the collector the
        adapter writes into an instance, and a test passes an older form to prove the check bites.
        """
        if shutil.which("git") is None:
            self.skipTest("git is not available")
        if source is None:
            source = load_adapter_module("swebench_adapter_patch").PATCH_COLLECTOR
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        subprocess.run(
            ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True
        )
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
        (repo / "tracked.txt").write_text("before\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "tracked.txt"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "initial"], check=True)
        baseline = self.tmp / "baseline.txt"
        baseline.write_text("preexisting.txt\n", encoding="utf-8")
        (repo / "preexisting.txt").write_text("image setup\n", encoding="utf-8")
        (repo / "tracked.txt").write_text("after\n", encoding="utf-8")
        (repo / "new-file.txt").write_text("agent output\n", encoding="utf-8")
        (repo / "qemu_lunate_20261108-083421_27.core").write_bytes(b"\x7fELF core")
        (repo / "core.1234").write_bytes(b"core dump")
        collector = self.tmp / "collect_patch.py"
        collector.write_text(source, encoding="utf-8")
        destination = self.tmp / "patch.diff"

        return subprocess.run(
            [interpreter, str(collector), str(repo), str(baseline), str(destination)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_the_patch_collector_keeps_new_files_and_skips_baseline_untracked(self) -> None:
        result = self.collect_a_patch(sys.executable)

        self.assertEqual(0, result.returncode, result.stderr)
        patch = (self.tmp / "patch.diff").read_text(encoding="utf-8")
        self.assertIn("new-file.txt", patch)
        self.assertIn("tracked.txt", patch)
        self.assertNotIn("preexisting.txt", patch)
        self.assertNotIn("qemu_lunate", patch)
        self.assertNotIn("core.1234", patch)

    def test_the_patch_collector_runs_on_the_images_python_38(self) -> None:
        interpreter = python38_interpreter()
        if interpreter is None:
            self.skipTest(
                "no Python 3.8 interpreter on this host; install one (uv python install 3.8) "
                "and export LUNATE_PYTHON38; the CI gate installs one"
            )

        result = self.collect_a_patch(interpreter)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stderr, "the collector raised on the images' Python 3.8")
        patch = (self.tmp / "patch.diff").read_text(encoding="utf-8")
        self.assertIn("new-file.txt", patch)
        self.assertIn("tracked.txt", patch)

    def test_the_python38_run_reproduces_the_subscript_the_images_cannot_evaluate(self) -> None:
        interpreter = python38_interpreter()
        if interpreter is None:
            self.skipTest(
                "no Python 3.8 interpreter on this host; install one (uv python install 3.8) "
                "and export LUNATE_PYTHON38; the CI gate installs one"
            )

        result = self.collect_a_patch(
            interpreter,
            source=(
                "import subprocess\n"
                "def git(*args: str) -> subprocess.CompletedProcess[bytes]:\n"
                "    return None\n"
            ),
        )

        # A newer interpreter would define this function and exit 0, so the failure is what proves
        # the check above executed a real 3.8 rather than the host's own Python.
        self.assertNotEqual(0, result.returncode)
        self.assertIn("TypeError: 'type' object is not subscriptable", result.stderr)

    def test_programbench_is_documented_as_out_of_scope(self) -> None:
        documentation = (REPOSITORY_ROOT / "eval" / "README.md").read_text(encoding="utf-8")

        self.assertIn("ProgramBench", documentation)
        self.assertIn("programbench eval", documentation)
        self.assertIn("whole", documentation.lower())

    def test_the_adapter_module_imports_from_its_own_directory(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ADAPTER), "--help"],
            capture_output=True,
            text=True,
            check=False,
            cwd=self.tmp,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("--dry-run", result.stdout)


if __name__ == "__main__":
    unittest.main()
