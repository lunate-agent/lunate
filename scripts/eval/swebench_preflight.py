"""The semantic-search preflight container for the SWE-bench adapter.

The preflight composes one session with the prepared home in the instance's official image, using
plain print mode so the product's "not offered" warning is visible. A short wall-clock limit stops
the probe after tool composition; the sample prompt is never run and no patch or prediction is made.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from swebench_execution import container_name, ensure_image
from swebench_process import utc_now
from swebench_run_support import PREFLIGHT_MAX_TIME, PREFLIGHT_PROMPT
from swebench_support import instance_image, run_command

CONTAINER_SCRIPT = f"""\
set -u
export LUNATE_HOME=/lunate-run/lunate-home
/opt/lunate/lunate -p --yolo --no-session --model "$LUNATE_MODEL" \
    --max-time {PREFLIGHT_MAX_TIME} "{PREFLIGHT_PROMPT}" \\
    > /lunate-run/preflight.out 2> /lunate-run/preflight.log
code=$?
echo "$code" > /lunate-run/preflight-exit-code
exit 0
"""


def run_preflight(args, instance: dict, run_dir: Path, forwarded: dict[str, str]) -> dict:
    """Run one plain-print probe in the instance image and keep its log and exit code."""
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
    try:
        lunate_exit = int((run_dir / "preflight-exit-code").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        lunate_exit = client_code
    return {
        "instanceId": instance_id,
        "image": image,
        "startedAt": started,
        "finishedAt": utc_now(),
        "exitCode": lunate_exit,
        "logPath": "preflight.log",
        "container": name,
        "containerClientExit": client_code,
    }
