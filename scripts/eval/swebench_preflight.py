"""The semantic-search preflight container for the SWE-bench adapter.

The preflight composes three sessions with the prepared home in the instance's official image:
a plain-print binding probe, a plain-print tool-list probe, and one real search through the JSON
path. None of the three passes a tool-selection flag, so the tool set is exactly the prepared
home's composition — the same one the sample runs with; ``--extra-tools`` would add
``semantic_search`` itself and hide a home that does not enable it (#1083 review). The sample
prompt is never run and no patch or prediction is made. Each probe keeps its own output, log and
exit code under the preflight directory.

The preflight container name is provably distinct from a sample container name after truncation,
and the preflight never removes or kills a container by name: it leaves an existing container under
its name untouched and reports it, and clears only the container id it recorded from its own
creation.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path

from swebench_containers import ContainerPreflightError, inspect_container
from swebench_execution import container_name, ensure_image, preflight_container_name
from swebench_process import utc_now
from swebench_run_support import (
    PREFLIGHT_MAX_TIME,
    PREFLIGHT_PROMPT,
    SEARCH_PREFLIGHT_MAX_STEPS,
    SEARCH_PREFLIGHT_MAX_TIME,
    SEARCH_PREFLIGHT_PROMPT,
    TOOL_LIST_PROBE,
)
from swebench_support import instance_image, run_command

PROBES = ("binding", "tools", "search")


def probe_script(name: str, arguments: list[str], prompt: str) -> str:
    """One probe line: the product command, its stdout and stderr, and its own exit code."""
    command = [
        "/opt/lunate/lunate",
        "--model",
        '"$LUNATE_MODEL"',
        "-p",
        "--yolo",
        "--no-session",
        *arguments,
        shlex.quote(prompt),
    ]
    return (
        f"{' '.join(command)} > /lunate-run/preflight-{name}.out "
        f"2> /lunate-run/preflight-{name}.log\n"
        f'echo "$?" > /lunate-run/preflight-{name}-exit-code\n'
    )


CONTAINER_SCRIPT = (
    "\n".join(
        [
            "set -u",
            "export LUNATE_HOME=/lunate-run/lunate-home",
            "",
            probe_script(
                "binding", ["--max-time", PREFLIGHT_MAX_TIME], PREFLIGHT_PROMPT
            ),
            probe_script(
                "tools",
                [
                    "--max-time",
                    PREFLIGHT_MAX_TIME,
                    "--tools",
                    TOOL_LIST_PROBE,
                ],
                PREFLIGHT_PROMPT,
            ),
            probe_script(
                "search",
                [
                    "--json",
                    "--max-time",
                    SEARCH_PREFLIGHT_MAX_TIME,
                    "--max-steps",
                    SEARCH_PREFLIGHT_MAX_STEPS,
                ],
                SEARCH_PREFLIGHT_PROMPT,
            ),
            "exit 0",
        ]
    )
    + "\n"
)


def read_exit_code(run_dir: Path, name: str, fallback: int) -> int:
    try:
        return int((run_dir / f"preflight-{name}-exit-code").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return fallback


def read_container_id(cidfile: Path) -> str | None:
    try:
        value = cidfile.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def write_container_report(
    run_dir: Path,
    name: str,
    run_name: str,
    container_id: str | None,
    owned: bool,
    conflict: str | None = None,
) -> None:
    record = {
        "name": name,
        "runContainerName": run_name,
        "containerId": container_id,
        "owned": owned,
        "conflict": conflict,
    }
    (run_dir / "preflight-container.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def conflict_result(
    instance_id: str,
    image: str,
    name: str,
    started: str,
    conflict: str,
    container_id: str | None = None,
) -> dict:
    probes = {
        probe: {
            "exitCode": None,
            "logPath": f"preflight-{probe}.log",
            "outputPath": f"preflight-{probe}.out",
        }
        for probe in PROBES
    }
    return {
        "instanceId": instance_id,
        "image": image,
        "startedAt": started,
        "finishedAt": utc_now(),
        "exitCode": None,
        "logPath": probes["binding"]["logPath"],
        "container": name,
        "containerId": container_id,
        "containerClientExit": None,
        "containerConflict": conflict,
        "probes": probes,
    }


def run_preflight(args, instance: dict, run_dir: Path, forwarded: dict[str, str]) -> dict:
    """Run the three probes in the instance image and keep each log, output and exit code."""
    instance_id = str(instance["instance_id"])
    image = instance_image(instance)
    ensure_image(args, image, run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "preflight.sh").write_text(CONTAINER_SCRIPT, encoding="utf-8", newline="\n")
    name = preflight_container_name(instance_id, args.arm, args.model)
    run_name = container_name(instance_id, args.arm, args.model)
    started = utc_now()
    if name == run_name:
        conflict = (
            f"pre-flight container name '{name}' collides with run container name "
            f"'{run_name}' for instance '{instance_id}'"
        )
        write_container_report(run_dir, name, run_name, None, False, conflict)
        (run_dir / "preflight-docker.log").write_text(
            conflict + "\n", encoding="utf-8", newline="\n"
        )
        return conflict_result(instance_id, image, name, started, conflict)
    try:
        existing_id, detail = inspect_container(
            args.docker,
            name,
            run_dir,
            run_dir / "preflight-container-inspect.log",
        )
    except ContainerPreflightError as error:
        conflict = str(error)
        write_container_report(run_dir, name, run_name, None, False, conflict)
        (run_dir / "preflight-docker.log").write_text(
            conflict + "\n", encoding="utf-8", newline="\n"
        )
        return conflict_result(instance_id, image, name, started, conflict)
    if existing_id is not None:
        conflict = (
            f"pre-flight container '{name}' (container id {existing_id}) already exists; it was "
            "not created by this invocation, so it is left untouched; remove it before the "
            "preflight"
        )
        write_container_report(run_dir, name, run_name, existing_id, False, conflict)
        (run_dir / "preflight-docker.log").write_text(
            (detail + "\n" if detail else "") + conflict + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return conflict_result(
            instance_id, image, name, started, conflict, container_id=existing_id
        )
    cidfile = run_dir / "preflight-container.id"
    try:
        cidfile.unlink()
    except FileNotFoundError:
        pass
    command = [args.docker, "run", "--cidfile", str(cidfile)]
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
    for variable in forwarded:
        command += ["--env", variable]
    command += ["--entrypoint", "/bin/bash", image, "-lc", "bash /lunate-run/preflight.sh"]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=args.timeout
        )
        client_code = result.returncode
        docker_stderr = result.stderr
    except subprocess.TimeoutExpired:
        created_id = read_container_id(cidfile)
        if created_id:
            run_command([args.docker, "kill", created_id], timeout=60)
            docker_stderr = (
                f"preflight container {created_id} exceeded {args.timeout}s and was killed"
            )
        else:
            docker_stderr = (
                f"preflight container exceeded {args.timeout}s and no created id was recorded; "
                "nothing was killed"
            )
        client_code = 124
    container_id = read_container_id(cidfile)
    write_container_report(run_dir, name, run_name, container_id, True)
    (run_dir / "preflight-docker.log").write_text(
        docker_stderr, encoding="utf-8", newline="\n"
    )
    probes = {
        probe: {
            "exitCode": read_exit_code(run_dir, probe, client_code),
            "logPath": f"preflight-{probe}.log",
            "outputPath": f"preflight-{probe}.out",
        }
        for probe in PROBES
    }
    return {
        "instanceId": instance_id,
        "image": image,
        "startedAt": started,
        "finishedAt": utc_now(),
        "exitCode": probes["binding"]["exitCode"],
        "logPath": probes["binding"]["logPath"],
        "container": name,
        "containerId": container_id,
        "containerClientExit": client_code,
        "probes": probes,
    }
