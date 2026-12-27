"""Container execution and official-evaluation handoff for the SWE-bench adapter.

The module starts the official instance image, writes the patch and trajectory artifacts, and
invokes ``swebench.harness.run_evaluation``. It contains no scoring logic.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from swebench_infra import (
    infra_failure_text,
    instance_infra_failure,
    no_session_failure,
    signal_failure,
    trajectory_no_session_evidence,
)
from swebench_support import fail, instance_image, run_command, utc_now

FRAMING_PLACEHOLDER = "{{problem_statement}}"
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)

PATCH_COLLECTOR = '''\
# Python 3.6 is the oldest interpreter an official instance image ships: 3.6 evaluates an annotation
# when the function is defined, so the return type is a string, and it rejects the 3.7 `subprocess`
# keywords `capture_output` and `text`, so the pipes are named instead.
import subprocess
import sys
from pathlib import Path

repo, baseline_path, destination = sys.argv[1:4]


def git(*args: str) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(
        ["git", "-C", repo, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def is_crash_artifact(name: str) -> bool:
    """A crashed emulator or runtime leaves a core dump; it is not a model edit."""
    leaf = name.rsplit("/", 1)[-1]
    return (
        leaf == "core"
        or leaf.startswith("core.")
        or leaf.endswith(".core")
        or leaf.startswith("qemu_")
        or leaf.startswith("vgcore.")
    )


baseline_path = Path(baseline_path)
baseline = set(baseline_path.read_text(encoding="utf-8", errors="replace").splitlines()) if baseline_path.exists() else set()
untracked = [
    line
    for line in git("ls-files", "--others", "--exclude-standard").stdout.decode(errors="replace").splitlines()
    if line and line not in baseline and not is_crash_artifact(line)
]
if untracked:
    git("add", "-N", "--", *untracked)
diff = git("diff", "HEAD", "--binary")
Path(destination).write_bytes(diff.stdout)
sys.exit(diff.returncode)
'''
CONTAINER_SCRIPT = """\
set -u
cd /testbed || exit 90
export LUNATE_HOME=/lunate-run/lunate-home
/opt/lunate/lunate --version > /lunate-run/lunate-version.txt 2> /dev/null || true
git ls-files --others --exclude-standard > /lunate-run/baseline-untracked.txt 2>/dev/null || true
args=(-p --json --yolo --model "$LUNATE_MODEL")
if [ -n "${LUNATE_MAX_COST:-}" ]; then args+=(--max-cost "$LUNATE_MAX_COST"); fi
if [ -n "${LUNATE_MAX_TIME:-}" ]; then args+=(--max-time "$LUNATE_MAX_TIME"); fi
if [ -n "${LUNATE_MAX_STEPS:-}" ]; then args+=(--max-steps "$LUNATE_MAX_STEPS"); fi
if [ -n "${LUNATE_TOOLS:-}" ]; then args+=(--tools "$LUNATE_TOOLS"); fi
/opt/lunate/lunate "${args[@]}" "$(cat /lunate-run/prompt.md)" \\
    > /lunate-run/trajectory.jsonl 2> /lunate-run/lunate.log
code=$?
echo "$code" > /lunate-run/exit-code
python3 /lunate-run/collect_patch.py /testbed /lunate-run/baseline-untracked.txt \\
    /lunate-run/patch.diff > /lunate-run/collector.log 2>&1
echo "$?" > /lunate-run/collector-exit-code
cat /lunate-run/collector.log >> /lunate-run/lunate.log
exit 0
"""


def ensure_image(args, image: str, run_dir: Path) -> None:
    inspect = run_command([args.docker, "image", "inspect", image], timeout=60)
    if inspect.returncode == 0:
        return
    print(f"pulling {image}", file=sys.stderr)
    pulled = run_command(
        [args.docker, "pull", "--platform", "linux/amd64", image], timeout=args.timeout
    )
    (run_dir / "image-pull.log").write_text(
        pulled.stdout + pulled.stderr, encoding="utf-8", newline="\n"
    )
    if pulled.returncode != 0:
        fail(
            f"could not pull official image '{image}'; build it with the official "
            "swebench harness or check Docker connectivity"
        )


CONTAINER_NAME_LIMIT = 63
CONTAINER_HASH_LENGTH = 10
RUN_CONTAINER_PREFIX = "lunate-swebench-"
PREFLIGHT_CONTAINER_PREFIX = "lunate-preflight-"


def _container_digest(instance_id: str, arm: str, model: str) -> str:
    """Fixed-width identity of an invocation's (instance, arm, model), always retained."""
    identity = "\0".join((str(instance_id), str(arm), str(model))).encode("utf-8")
    return hashlib.sha256(identity).hexdigest()[:CONTAINER_HASH_LENGTH]


def _named_container(
    prefix: str, instance_id: str, arm: str, model: str
) -> str:
    """A readable instance head plus an identity hash the 63-character cap cannot cut."""
    safe = "".join(
        character if character.isalnum() or character in "_.-" else "_" for character in instance_id
    )
    digest = _container_digest(instance_id, arm, model)
    head_room = CONTAINER_NAME_LIMIT - len(prefix) - 1 - len(digest)
    return f"{prefix}{safe[:head_room]}-{digest}"


def container_name(instance_id: str, arm: str, model: str) -> str:
    """The sample container name for one instance, arm and model.

    The readable instance head stays at the front for recognition in ``podman ps``; the
    fixed-width hash of the full instance, arm and model sits after it where truncation cannot
    reach, so no two arms of an invocation compute the same name at the cap.
    """
    return _named_container(RUN_CONTAINER_PREFIX, instance_id, arm, model)


def preflight_container_name(instance_id: str, arm: str, model: str) -> str:
    """The semantic-search pre-flight container name, distinct after truncation.

    The prefix differs from ``container_name``'s within the retained portion, so no truncation of
    a pre-flight name can equal a truncated sample container name whatever the instance, arm or
    model.
    """
    return _named_container(PREFLIGHT_CONTAINER_PREFIX, instance_id, arm, model)


def load_framing(path: Path) -> str:
    """The framing template text that wraps an instance's problem statement.

    The committed template carries an HTML comment naming the upstream template it is equivalent
    to; that note is for the reader, so it is removed before the text becomes the model's prompt.
    A template without the issue placeholder is refused: its prompt would silently drop the issue.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        fail(f"usage: --framing '{path}' could not be read: {error}")
    text = HTML_COMMENT.sub("", text)
    if FRAMING_PLACEHOLDER not in text:
        fail(
            f"usage: --framing '{path}' names no {FRAMING_PLACEHOLDER}; the issue text "
            "would be lost"
        )
    return text


def render_prompt(framing: str | None, problem_statement: str) -> str:
    """The prompt for one instance: the bare issue, or the framing around the issue."""
    statement = problem_statement.rstrip()
    if framing is None:
        return statement + "\n"
    return framing.replace(FRAMING_PLACEHOLDER, statement).strip() + "\n"


def run_instance(args, instance: dict, run_dir: Path, forwarded: dict[str, str]) -> dict:
    instance_id = str(instance["instance_id"])
    image = instance_image(instance)
    ensure_image(args, image, run_dir)
    (run_dir / "prompt.md").write_text(
        render_prompt(args.framing_text, str(instance["problem_statement"])),
        encoding="utf-8",
        newline="\n",
    )
    (run_dir / "run.sh").write_text(CONTAINER_SCRIPT, encoding="utf-8", newline="\n")
    (run_dir / "collect_patch.py").write_text(PATCH_COLLECTOR, encoding="utf-8", newline="\n")
    name = container_name(instance_id, args.arm, args.model)
    run_command([args.docker, "rm", "-f", name], timeout=60)
    command = [args.docker, "run"]
    if not args.keep:
        command.append("--rm")
    command += [
        "--name",
        name,
        "--platform",
        "linux/amd64",
        "--workdir",
        "/testbed",
        "--volume",
        f"{run_dir}:/lunate-run",
        "--volume",
        f"{args.lunate_bin}:/opt/lunate/lunate:ro",
        "--env",
        "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1",
        "--env",
        f"LUNATE_MODEL={args.model}",
    ]
    if args.max_cost is not None:
        command += ["--env", f"LUNATE_MAX_COST={args.max_cost}"]
    if args.max_time is not None:
        command += ["--env", f"LUNATE_MAX_TIME={args.max_time}"]
    if args.max_steps is not None:
        command += ["--env", f"LUNATE_MAX_STEPS={args.max_steps}"]
    if args.tools is not None:
        command += ["--env", f"LUNATE_TOOLS={args.tools}"]
    for variable in forwarded:
        command += ["--env", variable]
    command += ["--entrypoint", "/bin/bash", image, "-lc", "bash /lunate-run/run.sh"]
    started = utc_now()
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=args.timeout,
        )
        container_stderr = result.stderr
        client_code = result.returncode
    except subprocess.TimeoutExpired:
        run_command([args.docker, "kill", name], timeout=60)
        container_stderr = f"container exceeded {args.timeout}s and was killed"
        client_code = 124
    (run_dir / "docker.log").write_text(container_stderr, encoding="utf-8", newline="\n")
    exit_file = run_dir / "exit-code"
    exit_file_present = exit_file.is_file()
    try:
        lunate_exit = int(exit_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        lunate_exit = client_code
    patch = run_dir / "patch.diff"
    patch_present = patch.is_file() and patch.stat().st_size > 0
    trajectory = run_dir / "trajectory.jsonl"
    collector_exit = _read_int(run_dir / "collector-exit-code")
    session_evidence = trajectory_no_session_evidence(trajectory)
    # A provider billing/auth wall is not the agent's result: it is the run's infrastructure. The
    # orchestrator stops the whole run on this classification, so the adapter records it with the
    # rest of the instance's evidence (#1131).
    infra_failure = instance_infra_failure(
        run_dir / "trajectory.jsonl", run_dir / "lunate.log"
    )
    if infra_failure is None:
        # A signal exit with no exit-code file and no patch is a container killed while the arm
        # was still working, not an arm result: name the signal (#1242). A recorded terminal event
        # keeps its own classification (#1205).
        infra_failure = signal_failure(
            exit_code=lunate_exit,
            exit_file_present=exit_file_present,
            has_patch=patch_present,
            terminal_event=session_evidence.get("terminal_event"),
            source="exit",
        )
    if infra_failure is None:
        # No trajectory or no run_started/usage at all is a session that never began, not an arm
        # result: classify it as infrastructure so the summary counts it apart (#1205).
        infra_failure = no_session_failure(**session_evidence)
    # The build's own version string carries the commit it was published from, so a run's numbers
    # can be traced to the tool that produced them (#1166). `--version` prints the version first and
    # the resolved home after it, so the build is the first line; a binary that prints nothing
    # leaves the record absent rather than failing the instance.
    version_lines = _read_text(run_dir / "lunate-version.txt").strip().splitlines()
    lunate_version = (version_lines[0].strip() if version_lines else "") or None
    collector_log = _read_text(run_dir / "collector.log")
    collector_failure = None
    collector_traceback = None
    if collector_exit not in (None, 0):
        collector_traceback = collector_log.strip() or None
        detail = next(
            (line.strip() for line in reversed(collector_log.splitlines()) if line.strip()),
            None,
        )
        collector_failure = f"patch collector failed (exit {collector_exit})"
        if detail:
            collector_failure += f": {detail}"
    failure = collector_failure
    if infra_failure is not None:
        failure = infra_failure_text(infra_failure)
    return {
        "instanceId": instance_id,
        "image": image,
        "startedAt": started,
        "finishedAt": utc_now(),
        "exitCode": lunate_exit,
        "hasExitCodeFile": exit_file_present,
        "completed": lunate_exit == 0 and collector_failure is None,
        "patchPath": f"{instance_id}/patch.diff",
        "trajectoryPath": f"{instance_id}/trajectory.jsonl",
        "hasPatch": patch_present and collector_failure is None,
        "hasTrajectory": trajectory.is_file() and trajectory.stat().st_size > 0,
        "lunateVersion": lunate_version,
        "collectorExitCode": collector_exit,
        "collectorTraceback": collector_traceback,
        "failure": failure,
        "infraFailure": infra_failure,
        "container": name,
        "containerClientExit": client_code,
    }


def _read_int(path: Path) -> int | None:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def write_predictions(run_root: Path, results: list[dict], model: str) -> Path:
    path = run_root / "predictions.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for result in results:
            instance_id = result["instanceId"]
            patch_path = run_root / result["patchPath"]
            patch = (
                patch_path.read_text(encoding="utf-8", errors="replace")
                if result.get("hasPatch") and patch_path.is_file()
                else ""
            )
            record = {
                "instance_id": instance_id,
                "model_name_or_path": model,
                "model_patch": patch,
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def evaluation_command(args, predictions: Path, dataset: Path, ids: list[str]) -> list[str]:
    return [
        args.eval_python,
        "-m",
        "swebench.harness.run_evaluation",
        "--dataset_name",
        str(dataset),
        "--split",
        args.split,
        "--instance_ids",
        *ids,
        "--predictions_path",
        str(predictions),
        "--max_workers",
        str(args.max_workers),
        "--run_id",
        args.run_id,
        "--timeout",
        str(args.timeout),
    ]


def evaluate(args, run_root: Path, predictions: Path, dataset: Path, ids: list[str]) -> dict:
    command = evaluation_command(args, predictions, dataset, ids)
    result = subprocess.run(command, capture_output=True, text=True, check=False, cwd=run_root)
    (run_root / "evaluation.log").write_text(
        result.stdout + result.stderr, encoding="utf-8", newline="\n"
    )
    record = {
        "requested": True,
        "command": command,
        "exitCode": result.returncode,
        "logPath": "evaluation.log",
        "reportPaths": {},
        "resultsPath": None,
    }
    reports = sorted(run_root.rglob("report.json"), key=lambda item: item.stat().st_mtime)
    summaries = sorted(
        (
            path
            for pattern in (f"*.{args.run_id}.json", f"{args.run_id}.*.json")
            for path in run_root.glob(pattern)
            if path.name not in ("run.json", "dataset.json", "official-results.json")
        ),
        key=lambda item: item.stat().st_mtime,
    )
    legacy_results = sorted(
        run_root.rglob("results.json"), key=lambda item: item.stat().st_mtime
    )
    chosen_summary = summaries[-1] if summaries else (legacy_results[-1] if legacy_results else None)
    if chosen_summary is not None:
        destination = run_root / "official-results.json"
        destination.write_bytes(chosen_summary.read_bytes())
        record["resultsPath"] = "official-results.json"
    for instance_id in ids:
        matching = [report for report in reports if report.parent.name == instance_id]
        if not matching:
            matching = [report for report in reports if instance_id in str(report)]
        if not matching:
            continue
        destination = run_root / instance_id / "official-report.json"
        destination.write_bytes(matching[-1].read_bytes())
        record["reportPaths"][instance_id] = f"{instance_id}/official-report.json"
        try:
            report = json.loads(destination.read_text(encoding="utf-8"))
            entry = report.get(instance_id, {})
            if "resolved" in entry:
                print(
                    f"official evaluation: {instance_id} resolved={entry['resolved']}",
                    file=sys.stderr,
                )
        except (OSError, json.JSONDecodeError):
            pass
    return record
