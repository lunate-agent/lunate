"""The FreeHand baseline arm of the pinned SWE-bench run.

FreeHand has no sandbox of its own and no edit tool: the model edits files with shell commands,
and the harness collects the patch externally as a ``git diff`` of the workdir. The arm therefore
runs only inside the official eval container, using FreeHand's session-dir shape staged from the
pinned commit. Its per-instance result comes from ``.state/meta.json``; a missing meta file is an
infrastructure failure, not an arm result.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from swebench_baseline import baseline_counts
from swebench_execution import PATCH_COLLECTOR, container_name
from swebench_infra import (
    PROVIDER_REJECTION,
    classify_infra_failure,
    classify_provider_rejection,
    infra_failure_text,
    no_session_failure,
    signal_failure,
)
from swebench_process import instance_image, run_command, safe, utc_now
from swebench_run_support import (
    arm_chat_model,
    arm_credentials,
    arm_id,
    arm_limits,
    elapsed_seconds,
    evidence_path,
    load_models,
)

REPOSITORY = Path(__file__).resolve().parents[2]
SWEBENCH_DIR = REPOSITORY / "eval" / "swebench"
FREEHAND_CONFIG = SWEBENCH_DIR / "freehand.json"
FREEHAND_DONE = "done"
FREEHAND_FAILURE_STATUSES = ("max_turns", "max_cost_usd", "context_full", "error")
FREEHAND_SOURCE_URL = "https://codeload.github.com/microsoft/FreeHand/tar.gz/{commit}"
FREEHAND_SESSION_HEADER = "x-opencode-session"
FREEHAND_POST_REQUEST = (
    '    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), '
    'method="POST", headers=headers)'
)
FREEHAND_REQUEST_HEADER_HOOK = (
    '    headers = {**(agent.cfg.get("request_headers") or {}), **headers}\n'
)
FREEHAND_FAILED_CALL = re.compile(r"model call failed[^:]*:\s*(HTTP\s+\d+:.*)$")
FREEHAND_PROVIDER = re.compile(r"^([A-Za-z0-9.-]+)\s+answered\s+HTTP\b")
FREEHAND_START_API = re.compile(r"\bapi=(\S+)")
FREEHAND_LOG_STATUS = re.compile(
    r"\bturn\s+(\d+)\s*\|.*?\btotal\s+in\s+([\d,]+)"
    r"(?:\s*\(cached\s+[\d,]+\))?\s+out\s+([\d,]+)"
)
FREEHAND_LOG_FINISHED = re.compile(
    r"finished:\s*\S+\s+after\s+(\d+)\s+turns,\s*"
    r"(?:cost\s+unknown|\$([0-9]+(?:\.[0-9]+)?))"
)

FREEHAND_CONTAINER_SCRIPT = """\
set -u
cd /testbed || exit 90
git ls-files --others --exclude-standard > /freehand-run/baseline-untracked.txt 2>/dev/null || true
export FREEHAND_SESSION=/freehand-session
bash /freehand-session/src/run.sh > /freehand-run/freehand.log 2>&1
code=$?
echo "$code" > /freehand-run/exit-code
python3 /freehand-run/collect_patch.py /testbed /freehand-run/baseline-untracked.txt \\
    /freehand-run/patch.diff > /freehand-run/collector.log 2>&1
echo "$?" > /freehand-run/collector-exit-code
exit 0
"""


def load_freehand_config(path: Path = FREEHAND_CONFIG) -> dict:
    """The committed FreeHand config: parses, pins the commit and names the endpoint."""
    config = json.loads(path.read_text(encoding="utf-8"))
    commit = config.get("commit")
    if (
        not isinstance(commit, str)
        or len(commit) != 40
        or any(character not in "0123456789abcdef" for character in commit)
    ):
        raise ValueError(f"freehand config '{path}' must pin a 40-character commit")
    if config.get("provider") != "openai-chat":
        raise ValueError(
            f"freehand config '{path}' names provider '{config.get('provider')}'; "
            "use 'openai-chat'"
        )
    api_base = config.get("api_base")
    if not isinstance(api_base, str) or not api_base.startswith(("http://", "https://")):
        raise ValueError(f"freehand config '{path}' must name an http(s) api_base")
    return config


def wire_model_id(model_id: str) -> str:
    """The model id the OpenAI-compatible endpoint expects, without the catalog provider prefix."""
    for entry in load_models():
        if entry.get("id") == model_id and entry.get("wireId"):
            return str(entry["wireId"])
    return model_id.split("/", 1)[-1]


def freehand_session_id(
    definition: dict, model: dict, instance_id: str | None = None
) -> str:
    """The x-opencode-session value: the run's own identity, never a constant."""
    parts = [str(definition.get("_run_id") or ""), arm_id(model)]
    if instance_id:
        parts.append(str(instance_id))
    raw = "-".join(part for part in parts if part)
    return "".join(
        character if character.isalnum() or character in "-_." else "-"
        for character in raw
    )


def inject_freehand_request_headers(runtime: Path) -> None:
    """Make the staged runtime merge config request_headers into every _post request.

    The committed pin stays untouched; only this per-session copy is patched. A pin whose request
    builder no longer matches fails staging rather than silently sending no session header.
    """
    providers = runtime / "providers.py"
    source = providers.read_text(encoding="utf-8")
    if FREEHAND_REQUEST_HEADER_HOOK + FREEHAND_POST_REQUEST in source:
        return
    if source.count(FREEHAND_POST_REQUEST) != 1:
        raise RuntimeError(
            "FreeHand runtime has no unique request builder to inject request headers"
        )
    patched = source.replace(
        FREEHAND_POST_REQUEST,
        FREEHAND_REQUEST_HEADER_HOOK + FREEHAND_POST_REQUEST,
        1,
    )
    providers.write_text(patched, encoding="utf-8", newline="\n")


def freehand_config_for(
    definition: dict,
    model: dict,
    remaining: float,
    instance_id: str | None = None,
) -> dict:
    """The per-instance FreeHand config: the committed template plus the arm's model and cap."""
    config = dict(load_freehand_config())
    config["request_headers"] = {
        FREEHAND_SESSION_HEADER: freehand_session_id(definition, model, instance_id)
    }
    config["model"] = wire_model_id(arm_chat_model(model))
    config["workdir"] = "/testbed"
    config["stream"] = False
    config["prompt_cache_key"] = False
    credential = model.get("credential")
    if credential:
        config["api_key_env"] = credential
    api_base = ((definition.get("baseline") or {}).get("apiBase") or {}).get(
        arm_chat_model(model)
    )
    if api_base:
        config["api_base"] = api_base
    limits = arm_limits(definition, model)
    # The shared step ceiling always wins over the pin: an arm allowed its pin's larger ceiling
    # would measure the ceiling rather than the agent it is compared against.
    config["max_turns"] = int(limits["maxSteps"])
    cost_limit = min(float(limits["maxCostUsd"]), remaining)
    if cost_limit > 0:
        config["max_cost_usd"] = round(cost_limit, 4)
    return config


def ensure_freehand_source(
    work_root: Path, commit: str, source_dir: str | Path | None = None
) -> Path:
    """The FreeHand source tree at the pinned commit, cached under the run tree.

    Tests and offline runs may inject a local checkout through ``source_dir``; a real run
    downloads the pinned commit tarball once and extracts only the session-dir files.
    """
    if source_dir is not None:
        root = Path(source_dir)
        if not (root / "src" / "freehand" / "runtime").is_dir() or not (
            root / "src" / "freehand" / "prompt.md"
        ).is_file():
            raise RuntimeError(f"FreeHand source '{root}' lacks src/freehand/runtime or prompt.md")
        return root
    cache = work_root / "freehand" / "source"
    marker = cache / ".commit"
    if (
        marker.is_file()
        and marker.read_text(encoding="utf-8").strip() == commit
        and (cache / "src" / "freehand" / "runtime").is_dir()
        and (cache / "src" / "freehand" / "prompt.md").is_file()
    ):
        return cache
    if cache.exists():
        shutil.rmtree(cache)
    cache.mkdir(parents=True)
    url = FREEHAND_SOURCE_URL.format(commit=commit)
    with urllib.request.urlopen(url, timeout=120) as response:
        archive_bytes = response.read()
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
        for member in archive.getmembers():
            if not member.isfile():
                continue
            parts = Path(member.name).parts
            if len(parts) < 2:
                continue
            relative = Path(*parts[1:])
            name = str(relative)
            if name != "src/freehand/prompt.md" and not name.startswith(
                "src/freehand/runtime/"
            ):
                continue
            target = cache / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            extracted = archive.extractfile(member)
            if extracted is not None:
                target.write_bytes(extracted.read())
    if not (cache / "src" / "freehand" / "runtime").is_dir() or not (
        cache / "src" / "freehand" / "prompt.md"
    ).is_file():
        raise RuntimeError(
            f"FreeHand commit '{commit}' did not provide src/freehand/runtime and prompt.md"
        )
    marker.write_text(commit + "\n", encoding="utf-8", newline="\n")
    return cache


def freehand_task_text(definition: dict, instance_id: str, work_root: Path) -> str:
    """The instance's problem statement, written to the session's task.md."""
    statements = definition.get("_problem_statements")
    if isinstance(statements, dict) and instance_id in statements:
        return str(statements[instance_id]).rstrip() + "\n"
    dataset_file = definition.get("_dataset_file")
    if dataset_file:
        text = Path(dataset_file).read_text(encoding="utf-8")
        records = json.loads(text) if text.lstrip().startswith("[") else [
            json.loads(line) for line in text.splitlines() if line.strip()
        ]
        for record in records:
            if record.get("instance_id") == instance_id:
                return str(record.get("problem_statement") or "").rstrip() + "\n"
    cache = work_root / "freehand" / "dataset.json"
    records: list[dict] | None = None
    if cache.is_file():
        try:
            records = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            records = None
    if records is None:
        snippet = (
            "import json, sys\n"
            "from datasets import load_dataset\n"
            "dataset = load_dataset(sys.argv[1], split=sys.argv[2])\n"
            "print(json.dumps([dict(record) for record in dataset]))\n"
        )
        result = subprocess.run(
            [
                definition.get("_eval_python") or sys.executable,
                "-c",
                snippet,
                definition["dataset"],
                definition["split"],
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"could not load dataset '{definition['dataset']}': "
                f"{result.stderr.strip() or 'no output'}"
            )
        records = json.loads(result.stdout)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(records), encoding="utf-8", newline="\n")
    for record in records or []:
        if record.get("instance_id") == instance_id:
            return str(record.get("problem_statement") or "").rstrip() + "\n"
    raise RuntimeError(f"instance '{instance_id}' is not in the dataset")


def stage_freehand_session(
    definition: dict,
    model: dict,
    instance_id: str,
    session_dir: Path,
    work_root: Path,
    remaining: float,
) -> Path:
    """Write the session-dir shape FreeHand's benchmark invocation expects."""
    config = load_freehand_config()
    source = ensure_freehand_source(
        work_root, str(config["commit"]), definition.get("_freehand_source")
    )
    session_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source / "src" / "freehand" / "runtime", session_dir / "src", dirs_exist_ok=True
    )
    inject_freehand_request_headers(session_dir / "src")
    shutil.copyfile(source / "src" / "freehand" / "prompt.md", session_dir / "prompt.md")
    (session_dir / "config.json").write_text(
        json.dumps(
            freehand_config_for(definition, model, remaining, instance_id), indent=2
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (session_dir / "task.md").write_text(
        freehand_task_text(definition, instance_id, work_root),
        encoding="utf-8",
        newline="\n",
    )
    (session_dir / "transcript.json").write_text("[]\n", encoding="utf-8", newline="\n")
    (session_dir / "log").mkdir(exist_ok=True)
    (session_dir / ".state").mkdir(exist_ok=True)
    return session_dir


def freehand_command(
    definition: dict,
    instance_id: str,
    model: dict,
    run_dir: Path,
    session_dir: Path,
    image: str,
) -> list[str]:
    """The container-only launcher: FreeHand never runs on the host."""
    docker = definition.get("_docker") or "docker"
    name = container_name(instance_id, arm_id(model), arm_chat_model(model))
    command = [
        docker,
        "run",
        "--rm",
        "--name",
        name,
        "--platform",
        "linux/amd64",
        "--workdir",
        "/testbed",
        "--volume",
        f"{run_dir}:/freehand-run",
        "--volume",
        f"{session_dir}:/freehand-session",
    ]
    for credential in arm_credentials(model):
        command += ["--env", credential]
    command += [
        "--entrypoint",
        "/bin/bash",
        image,
        "-lc",
        "bash /freehand-run/run.sh",
    ]
    return command


def freehand_outcome(meta: object) -> dict:
    """Map FreeHand's meta.json status onto the harness's completed/failure statuses."""
    if not isinstance(meta, dict):
        infra = no_session_failure(steps=0, completed=False)
        return {
            "status": "failed",
            "exitStatus": None,
            "completed": False,
            "failure": infra_failure_text(infra),
            "infraFailure": infra,
        }
    status = str(meta.get("status") or "").strip()
    if status == FREEHAND_DONE:
        return {
            "status": "done",
            "exitStatus": status,
            "completed": True,
            "failure": None,
            "infraFailure": None,
        }
    if status in FREEHAND_FAILURE_STATUSES:
        return {
            "status": "failed",
            "exitStatus": status,
            "completed": False,
            "failure": f"freehand {status}",
            "infraFailure": None,
        }
    return {
        "status": "failed",
        "exitStatus": status or None,
        "completed": False,
        "failure": f"freehand {status or 'unknown status'}",
        "infraFailure": None,
    }


def _freehand_count(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _freehand_money(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return float(value)
    return None


def _prefer_measure(primary: int | None, fallback: int | None) -> int | None:
    """The meta count, or the log count when meta has none or a zero beside a positive log."""
    if primary is None:
        return fallback
    if primary == 0 and fallback is not None and fallback > 0:
        return fallback
    return primary


def freehand_log_report(log_text: str) -> dict:
    """The final counters FreeHand's own stderr log reports."""
    report = {
        "turns": None,
        "inputTokens": None,
        "outputTokens": None,
        "costUsd": None,
    }
    for line in log_text.splitlines():
        status = FREEHAND_LOG_STATUS.search(line)
        if status:
            report["turns"] = _freehand_count(int(status.group(1)))
            report["inputTokens"] = _freehand_count(
                int(status.group(2).replace(",", ""))
            )
            report["outputTokens"] = _freehand_count(
                int(status.group(3).replace(",", ""))
            )
        finished = FREEHAND_LOG_FINISHED.search(line)
        if finished:
            report["turns"] = _freehand_count(int(finished.group(1)))
            if finished.group(2) is not None:
                report["costUsd"] = float(finished.group(2))
    return report


def freehand_turns(meta: object, log_report: dict | None = None) -> int | None:
    """FreeHand's own turn count, or None when neither its meta nor log reports one."""
    meta_turns = None
    if isinstance(meta, dict):
        for key in ("turn", "turns"):
            meta_turns = _freehand_count(meta.get(key))
            if meta_turns is not None:
                break
    log_turns = _freehand_count((log_report or {}).get("turns"))
    return _prefer_measure(meta_turns, log_turns)


def freehand_spend(meta: object, log_report: dict | None = None) -> float | None:
    """The arm's own reported cost, or None when it carries no positive price."""
    if isinstance(meta, dict):
        cost = _freehand_money(meta.get("cost_usd"))
        if cost is not None:
            return cost
    log_cost = _freehand_money((log_report or {}).get("costUsd"))
    return log_cost


def freehand_tokens(
    meta: object, log_report: dict | None = None
) -> tuple[int | None, int | None]:
    """The token lanes FreeHand's meta reports, falling back to its stderr log."""
    meta_input = None
    meta_output = None
    containers = []
    if isinstance(meta, dict):
        containers.append(meta)
        if isinstance(meta.get("tokens"), dict):
            containers.append(meta["tokens"])
    for source in containers:
        if meta_input is None:
            for key in ("input_tokens", "input", "inputTokens", "prompt_tokens"):
                value = _freehand_count(source.get(key))
                if value is not None:
                    meta_input = value
                    break
        if meta_output is None:
            for key in (
                "output_tokens",
                "output",
                "outputTokens",
                "completion_tokens",
            ):
                value = _freehand_count(source.get(key))
                if value is not None:
                    meta_output = value
                    break
    report = log_report or {}
    input_tokens = _prefer_measure(
        meta_input, _freehand_count(report.get("inputTokens"))
    )
    output_tokens = _prefer_measure(
        meta_output, _freehand_count(report.get("outputTokens"))
    )
    return input_tokens, output_tokens


def freehand_session_stats(meta: object, log_text: str = "") -> dict:
    """The turns, token lanes and spend FreeHand's own session meta and log report."""
    report = freehand_log_report(log_text)
    input_tokens, output_tokens = freehand_tokens(meta, report)
    return {
        "steps": freehand_turns(meta, report),
        "inputTokens": input_tokens,
        "outputTokens": output_tokens,
        "spendUsd": freehand_spend(meta, report),
    }


def freehand_log_text(session_dir: Path) -> str:
    try:
        return (session_dir / "log" / "stderr.log").read_text(
            encoding="utf-8", errors="replace"
        )
    except OSError:
        return ""


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _read_meta(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _freehand_provider(summary: object, log_text: str) -> str | None:
    if isinstance(summary, str):
        match = FREEHAND_PROVIDER.search(summary.strip())
        if match:
            return match.group(1)
    match = FREEHAND_START_API.search(log_text)
    if match:
        host = urlparse(match.group(1)).hostname
        if host:
            return host
    return None


def _freehand_failed_call(log_text: str) -> str | None:
    for line in log_text.splitlines():
        match = FREEHAND_FAILED_CALL.search(line.strip())
        if match:
            return match.group(1)
    return None


def freehand_infra_failure(
    meta: object, session_dir: Path, log_text: str | None = None
) -> dict | None:
    """A provider rejection in FreeHand's own evidence is infrastructure, not an arm result."""
    summary = meta.get("finish_summary") if isinstance(meta, dict) else None
    if log_text is None:
        log_text = freehand_log_text(session_dir)
    lines: list[str] = []
    if isinstance(summary, str):
        lines.extend(line.strip() for line in summary.splitlines() if line.strip())
    lines.extend(line.strip() for line in log_text.splitlines() if line.strip())
    for line in lines:
        failure = classify_provider_rejection(line) or classify_infra_failure(line)
        if failure is None:
            continue
        if failure.get("kind") == PROVIDER_REJECTION:
            provider = _freehand_provider(summary, log_text)
            error = _freehand_failed_call(log_text) or str(failure["message"])
            if provider and provider.lower() not in error.lower():
                error = f"{provider}: {error}"
            failure = {**failure, "message": error}
        return {**failure, "source": "freehand"}
    return None


def run_freehand_instance(
    definition: dict, instance_id: str, model: dict, work_root: Path, remaining: float
) -> dict:
    baseline_root = work_root / "baseline"
    baseline_root.mkdir(parents=True, exist_ok=True)
    run_dir = baseline_root / f"{arm_id(model)}-{safe(instance_id)}"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)
    image = instance_image(instance_id)
    pull_log = work_root / "logs" / f"freehand-pull-{arm_id(model)}-{safe(instance_id)}.log"
    run_command(
        [definition.get("_docker") or "docker", "pull", "--platform", "linux/amd64", image],
        cwd=baseline_root,
        env=os.environ.copy(),
        log=pull_log,
        timeout=900,
    )
    session_dir = run_dir / "session"
    started = utc_now()
    try:
        stage_freehand_session(
            definition, model, instance_id, session_dir, work_root, remaining
        )
    except Exception as error:  # staging is host-side infrastructure, not an arm result
        finished = utc_now()
        infra = no_session_failure(steps=0, completed=False)
        infra = {**infra, "message": f"freehand staging failed: {error}", "source": "staging"}
        return {
            "instanceId": instance_id,
            "exitCode": 1,
            "completed": False,
            "hasPatch": False,
            "resolved": False,
            "spendUsd": None,
            "steps": 0,
            "decisionSteps": 0,
            "semanticSearchCalls": 0,
            "framing": None,
            "tools": None,
            "seconds": elapsed_seconds(started, finished),
            "inputTokens": None,
            "outputTokens": None,
            "phases": None,
            "editSteps": None,
            "failedEditSteps": None,
            "limit": None,
            "exitStatus": None,
            "failure": infra_failure_text(infra),
            "infraFailure": infra,
            "workDir": evidence_path(run_dir, work_root),
        }
    (run_dir / "collect_patch.py").write_text(PATCH_COLLECTOR, encoding="utf-8", newline="\n")
    (run_dir / "run.sh").write_text(
        FREEHAND_CONTAINER_SCRIPT, encoding="utf-8", newline="\n"
    )
    log = work_root / "logs" / f"freehand-{arm_id(model)}-{safe(instance_id)}.log"
    docker = definition.get("_docker") or "docker"
    limits = arm_limits(definition, model)
    command = freehand_command(definition, instance_id, model, run_dir, session_dir, image)
    try:
        result = run_command(
            command,
            cwd=baseline_root,
            env=os.environ.copy(),
            log=log,
            timeout=limits["instanceTimeoutSeconds"],
        )
    except subprocess.TimeoutExpired:
        name = container_name(instance_id, arm_id(model), arm_chat_model(model))
        run_command(
            [docker, "kill", name],
            cwd=baseline_root,
            env=os.environ.copy(),
            log=work_root / "logs" / f"freehand-kill-{arm_id(model)}-{safe(instance_id)}.log",
            timeout=60,
        )
        result = subprocess.CompletedProcess(
            args=command, returncode=124, stdout="", stderr="freehand container timed out"
        )
    finished = utc_now()
    log_text = freehand_log_text(session_dir)
    meta = _read_meta(session_dir / ".state" / "meta.json")
    outcome = freehand_outcome(meta)
    stats = freehand_session_stats(meta, log_text)
    patch_path = run_dir / "patch.diff"
    collector_exit = _read_int(run_dir / "collector-exit-code")
    has_patch = (
        patch_path.is_file()
        and patch_path.stat().st_size > 0
        and collector_exit in (None, 0)
    )
    exit_file_present = (run_dir / "exit-code").is_file()
    existing_infra = outcome["infraFailure"] or freehand_infra_failure(
        meta, session_dir, log_text
    )
    killed = signal_failure(
        exit_code=result.returncode,
        exit_file_present=exit_file_present,
        has_patch=has_patch,
        source="exit",
    )
    # A signal kill with no exit-code file and no patch is the host killing the container mid-run,
    # so it replaces a missing-meta no-session outcome; a provider rejection keeps its own kind.
    if killed is not None and (
        existing_infra is None or existing_infra.get("kind") == "no_session"
    ):
        infra_failure = killed
    elif existing_infra is not None:
        infra_failure = existing_infra
    else:
        # A FreeHand session that reports no turns produced no session at all; a missing field is
        # not a zero and does not trigger the zero-step rule.
        infra_failure = no_session_failure(
            steps=stats["steps"], completed=False, source="freehand"
        )
    patch = patch_path.read_text(encoding="utf-8", errors="replace") if has_patch else ""
    predictions = baseline_root / f"{arm_id(model)}-{safe(instance_id)}.predictions.jsonl"
    prediction = {
        "instance_id": instance_id,
        "model_name_or_path": arm_chat_model(model),
        "model_patch": patch,
    }
    predictions.write_text(json.dumps(prediction) + "\n", encoding="utf-8", newline="\n")
    run_id = f"freehand-{arm_id(model)}-{safe(instance_id)}"
    eval_command = [
        definition["_eval_python"],
        "-m",
        "swebench.harness.run_evaluation",
        "--dataset_name",
        definition["dataset"],
        "--split",
        definition["split"],
        "--instance_ids",
        instance_id,
        "--predictions_path",
        str(predictions),
        "--max_workers",
        "1",
        "--run_id",
        run_id,
        "--timeout",
        str(limits["instanceTimeoutSeconds"]),
    ]
    eval_log = work_root / "logs" / f"freehand-eval-{arm_id(model)}-{safe(instance_id)}.log"
    eval_result = run_command(
        eval_command, cwd=baseline_root, env=os.environ.copy(), log=eval_log
    )
    counts = baseline_counts(
        baseline_root,
        f"freehand-{arm_id(model)}",
        definition.get("_subset") or [instance_id],
    )
    resolved = bool(counts and instance_id in (counts.get("resolvedIds") or []))
    failure = outcome["failure"]
    if infra_failure is not None:
        failure = infra_failure_text(infra_failure)
    elif collector_exit not in (None, 0):
        failure = f"patch collector failed (exit {collector_exit})"
    elif outcome["completed"]:
        if result.returncode != 0:
            failure = "freehand run failed"
        elif not has_patch:
            failure = "empty patch"
        elif eval_result.returncode != 0 or counts is None:
            failure = "official evaluation missing"
        elif not resolved:
            failure = "unresolved"
    completed = (
        result.returncode == 0
        and outcome["completed"]
        and collector_exit in (None, 0)
        and infra_failure is None
    )
    return {
        "instanceId": instance_id,
        "exitCode": result.returncode,
        "hasExitCodeFile": exit_file_present,
        "completed": completed,
        "hasPatch": has_patch,
        "resolved": resolved,
        "spendUsd": stats["spendUsd"],
        "steps": stats["steps"],
        "decisionSteps": 0,
        "semanticSearchCalls": 0,
        "framing": None,
        "tools": None,
        "seconds": elapsed_seconds(started, finished),
        "inputTokens": stats["inputTokens"],
        "outputTokens": stats["outputTokens"],
        "phases": None,
        "editSteps": None,
        "failedEditSteps": None,
        "limit": None,
        "exitStatus": outcome["exitStatus"],
        "failure": failure,
        "infraFailure": infra_failure,
        "workDir": evidence_path(run_dir, work_root),
    }
