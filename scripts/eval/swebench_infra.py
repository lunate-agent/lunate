"""The provider billing/auth wall an instance's own evidence records.

The harness owns a run's spend, so a provider that refuses to serve is an infrastructure
failure, not an instance that failed to produce a patch. Nothing here changes what the product
does: Lunate already ends a run on a 401/402 without retrying, and the card's defect is that the
harness read that end as an ordinary failed instance. The classification therefore reads the
evidence the adapter already keeps — the trajectory's ``run_error`` events and the run's
``lunate: Run failed:`` stderr line — and never a tool's output, so a test suite that prints a 402
cannot stop a run.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

RUN_FAILED = "Run failed:"

# The card names 401 and 402: a 401 is the credential, a 402 is the balance. A 429 stays the
# product's transient retry and is deliberately not here.
STATUS = re.compile(r"\bHTTP[/ ]?(401|402)\b")

BILLING_MARKERS = (
    "insufficient credits",
    "insufficient_quota",
    "exceed your available credits",
    "credit balance is too low",
    "quota exceeded",
    "exceeded your current quota",
    "payment required",
    "out of credits",
    "billing",
)

AUTH_MARKERS = (
    "unauthorized",
    "invalid api key",
    "incorrect api key",
    "authentication",
    "no auth credentials",
)


def classify_infra_failure(message: object) -> dict | None:
    """``kind``, ``status`` and the provider's message for one run error, or None.

    The message must be the run's own failure, never a tool result: the caller passes the
    ``run_error`` event's message or the ``lunate: Run failed:`` line. A status wins over prose, so
    a 402 whose body says "unauthorized" is still billing; a message with neither a card status nor
    a quota/auth phrase keeps its existing classification.
    """
    if not isinstance(message, str) or not message.strip():
        return None
    text = message.strip()
    if text.startswith(RUN_FAILED):
        text = text[len(RUN_FAILED) :].strip()
    match = STATUS.search(text)
    status = int(match.group(1)) if match else None
    kind = "billing" if status == 402 else "auth" if status == 401 else None
    if kind is None:
        lowered = text.lower()
        if any(marker in lowered for marker in BILLING_MARKERS):
            kind = "billing"
        elif any(marker in lowered for marker in AUTH_MARKERS):
            kind = "auth"
    if kind is None:
        return None
    return {"kind": kind, "status": status, "message": text}


def instance_infra_failure(trajectory: Path, log: Path) -> dict | None:
    """The first provider billing/auth wall the instance's trajectory or log records."""
    for message in _run_error_messages(trajectory):
        failure = classify_infra_failure(message)
        if failure is not None:
            return {**failure, "source": "trajectory"}
    for message in _run_failed_lines(log):
        failure = classify_infra_failure(message)
        if failure is not None:
            return {**failure, "source": "log"}
    return None


def _run_error_messages(trajectory: Path) -> list[str]:
    """The ``message`` of each ``run_error`` event, in stream order; a bad line is skipped."""
    try:
        text = trajectory.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    messages = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("type") == "run_error":
            messages.append(str(event.get("message") or ""))
    return messages


def _run_failed_lines(log: Path) -> list[str]:
    """The part after ``Run failed:`` on each stderr line that carries it."""
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines = []
    for line in text.splitlines():
        if RUN_FAILED not in line:
            continue
        lines.append(line.split(RUN_FAILED, 1)[1])
    return lines
