"""The patch-collector preflight: one execution per Python version the sample meets.

The adapter writes the same collector file into every instance image, and the official images do not
ship one interpreter: the oldest ship ``python3`` 3.6, others 3.8. A collector that parses on one and
raises on another loses the patch the model wrote (#1105), so this mode reads each sample image's
``python3`` version in that image and executes the collector once per distinct version before the
sample spends. It makes no model call and writes no instance row, patch or prediction.
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path

from swebench_execution import PATCH_COLLECTOR, ensure_image
from swebench_process import safe
from swebench_support import (
    AdapterError,
    check_docker,
    fail,
    instance_image,
    load_dataset,
    run_command,
    select_instances,
)

VERSION_SNIPPET = "import sys; print('%d.%d.%d' % sys.version_info[:3])"
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
RECORD_NAME = "collector-preflight.json"


def python_version(args, image: str, instance_id: str) -> str:
    """The ``python3`` version an image runs, read in that image."""
    result = run_command(
        [
            args.docker,
            "run",
            "--rm",
            "--platform",
            "linux/amd64",
            "--entrypoint",
            "/bin/bash",
            image,
            "-lc",
            "python3 -c " + shlex.quote(VERSION_SNIPPET),
        ],
        timeout=args.timeout,
    )
    version = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""
    if result.returncode != 0 or not VERSION_PATTERN.match(version):
        detail = (result.stderr or result.stdout).strip() or f"exit {result.returncode}"
        fail(
            f"could not read the python3 version of image '{image}' (instance "
            f"'{instance_id}'): {detail}; the image must run python3 for the patch "
            "collector to work"
        )
    return version


def execute_collector(
    args, image: str, instance_id: str, version: str, directory: Path
) -> dict:
    """Execute the collector against the image's ``/testbed`` and keep its evidence.

    The testbed is the image's own, unmodified repository, so the patch may be empty; the pass
    condition is the collector's exit 0, which shows the interpreter defined its functions and
    wrote the destination.
    """
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "python-version").write_text(version + "\n", encoding="utf-8", newline="\n")
    (directory / "collect_patch.py").write_text(PATCH_COLLECTOR, encoding="utf-8", newline="\n")
    (directory / "baseline-untracked.txt").write_text("", encoding="utf-8", newline="\n")
    script = (
        "cd /testbed || exit 90\n"
        "python3 /lunate-run/collect_patch.py /testbed /lunate-run/baseline-untracked.txt "
        "/lunate-run/patch.diff > /lunate-run/collector.log 2>&1\n"
        'echo "$?" > /lunate-run/collector-exit-code\n'
    )
    result = run_command(
        [
            args.docker,
            "run",
            "--rm",
            "--platform",
            "linux/amd64",
            "--workdir",
            "/testbed",
            "--volume",
            f"{directory}:/lunate-run",
            "--entrypoint",
            "/bin/bash",
            image,
            "-lc",
            script,
        ],
        timeout=args.timeout,
    )
    if not (directory / "collector.log").is_file():
        # A container that never started leaves no collector log; keep Docker's own words.
        (directory / "collector.log").write_text(
            result.stdout + result.stderr, encoding="utf-8", newline="\n"
        )
    output = _read_text(directory / "collector.log")
    exit_code = _read_int(directory / "collector-exit-code")
    patch = directory / "patch.diff"
    if exit_code is None:
        exit_code = result.returncode
    if exit_code != 0:
        detail = next(
            (line.strip() for line in reversed(output.splitlines()) if line.strip()),
            f"the container exited {result.returncode}",
        )
        fail(
            f"the patch collector does not run on Python {version} (image '{image}', instance "
            f"'{instance_id}'): {detail}"
        )
    return {
        "version": version,
        "instanceId": instance_id,
        "image": image,
        "exitCode": exit_code,
        "patchBytes": patch.stat().st_size if patch.is_file() else 0,
        "logPath": str((directory / "collector.log").relative_to(directory.parent.parent)),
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


def image_present(args, image: str) -> bool:
    result = run_command([args.docker, "image", "inspect", image], timeout=60)
    return result.returncode == 0


def run_preflight(args, selected: list[dict], run_root: Path) -> dict:
    """Probe every sample image and execute the collector once per distinct version."""
    record = {
        "requested": True,
        "versions": [],
        "images": [],
        "failure": None,
    }
    versions: dict[str, dict] = {}
    try:
        for instance in selected:
            instance_id = str(instance["instance_id"])
            image = instance_image(instance)
            directory = run_root / "images" / safe(instance_id)
            directory.mkdir(parents=True, exist_ok=True)
            present = image_present(args, image)
            ensure_image(args, image, directory)
            try:
                version = python_version(args, image, instance_id)
                record["images"].append(
                    {"instanceId": instance_id, "image": image, "version": version}
                )
                major_minor = ".".join(version.split(".")[:2])
                if major_minor in versions:
                    continue
                outcome = execute_collector(args, image, instance_id, version, directory)
                outcome["python"] = major_minor
                versions[major_minor] = outcome
                record["versions"] = list(versions.values())
            finally:
                # The preflight pulled the image to read its interpreter; holding every sample
                # image before the first instance would fill the disk, so only an image that was
                # already present stays for the sample.
                if not present:
                    run_command([args.docker, "rmi", "-f", image], timeout=60)
    except AdapterError as error:
        record["failure"] = str(error)
        raise
    finally:
        (run_root / RECORD_NAME).write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    return record


def execute(args) -> int:
    """The adapter's ``--collector-preflight`` mode: preflight the sample and write the record."""
    check_docker(args)
    records = load_dataset(args)
    selected = select_instances(records, args.instance)
    selected = [
        record
        if record.get("image") or record.get("docker_image")
        else {**record, "image": instance_image(record)}
        for record in selected
    ]
    args.run_id = args.run_id or "collector-preflight-" + datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%SZ"
    )
    run_root = Path(args.output_dir).resolve() / args.run_id
    if run_root.exists() and any(run_root.iterdir()):
        raise AdapterError(f"run directory '{run_root}' already exists; pass a different --run-id")
    run_root.mkdir(parents=True, exist_ok=True)
    record = run_preflight(args, selected, run_root)
    versions = ", ".join(
        f"{entry['version']} (instance '{entry['instanceId']}')" for entry in record["versions"]
    )
    print(
        f"patch collector preflight passed on {versions}: {run_root / RECORD_NAME}",
        file=sys.stderr,
    )
    return 0
