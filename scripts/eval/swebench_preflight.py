"""The semantic-search preflight container for the SWE-bench adapter.

The preflight composes three sessions with the prepared home in the instance's official image:
a plain-print binding probe, a plain-print tool-list probe, and one real search through the JSON
path. None of the three passes a tool-selection flag, so the tool set is exactly the prepared
home's composition — the same one the sample runs with; ``--extra-tools`` would add
``semantic_search`` itself and hide a home that does not enable it (#1083 review). The sample
prompt is never run and no patch or prediction is made. Each probe keeps its own output, log and
exit code under the preflight directory.
"""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from swebench_execution import container_name, ensure_image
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


def run_preflight(args, instance: dict, run_dir: Path, forwarded: dict[str, str]) -> dict:
    """Run the three probes in the instance image and keep each log, output and exit code."""
    instance_id = str(instance["instance_id"])
    image = instance_image(instance)
    ensure_image(args, image, run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "preflight.sh").write_text(CONTAINER_SCRIPT, encoding="utf-8", newline="\n")
    name = container_name(instance_id, f"{args.run_id}-preflight")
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
    for variable in forwarded:
        command += ["--env", variable]
    command += ["--entrypoint", "/bin/bash", image, "-lc", "bash /lunate-run/preflight.sh"]
    started = utc_now()
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=args.timeout
        )
        client_code = result.returncode
        docker_stderr = result.stderr
    except subprocess.TimeoutExpired:
        run_command([args.docker, "kill", name], timeout=60)
        client_code = 124
        docker_stderr = f"preflight container exceeded {args.timeout}s and was killed"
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
        "containerClientExit": client_code,
        "probes": probes,
    }
