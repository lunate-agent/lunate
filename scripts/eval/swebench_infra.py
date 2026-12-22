"""The infrastructure failures an instance's own evidence records.

The harness owns a run's spend and its host, so a provider that refuses to serve, or an instance
that ends with no session at all, is an infrastructure failure rather than an instance that failed
to produce a patch. Nothing here changes what the product does: Lunate already ends a run on a
401/402 without retrying, and a container that never starts a session leaves no trajectory events.
The classification reads the evidence the adapter already keeps — the trajectory's ``run_error``
events, the run's ``lunate: Run failed:`` stderr line and whether a session started — and never a
tool's output, so a test suite that prints a 402 cannot stop a run.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

RUN_FAILED = "Run failed:"
NO_SESSION = "no_session"
RUN_STARTED = "run_started"
# A recorded terminal event means the run itself classified the end: a rate limit, model error or
# budget stop keeps its existing classification, never the no-session one (#1205).
TERMINAL_EVENTS = ("run_error", "run_finished", "time_limit_reached", "cost_limit_reached")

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


def no_session_failure(trajectory: Path, steps: int) -> dict | None:
    """The classification for an instance that ended with no session, or None.

    Only a zero-step instance whose own stream records neither a started run nor a terminal event
    counts: no trajectory at all, or one with no ``run_started`` and no ``run_error`` or limit
    event. A trajectory that records ``run_started``, or a recorded ``run_error`` or limit event,
    keeps its existing classification so a started session or a rate limit is never read as a host
    loss.
    """
    if steps != 0:
        return None
    events = _trajectory_events(trajectory)
    if any(event.get("type") == RUN_STARTED for event in events):
        return None
    if any(event.get("type") in TERMINAL_EVENTS for event in events):
        return None
    return {
        "kind": NO_SESSION,
        "status": None,
        "message": "instance ended with no session (0 steps)",
        "source": "trajectory",
    }


def trajectory_steps(trajectory: Path) -> int:
    """How many ``usage_updated`` records a trajectory carries: one model call each."""
    return sum(1 for event in _trajectory_events(trajectory) if event.get("type") == "usage_updated")


def infra_failure_text(failure: dict) -> str:
    """The row's failure text: a provider wall or the missing session, never `exit 1`."""
    if failure.get("kind") == NO_SESSION:
        return f"no session: {failure.get('message') or 'instance ended with no session'}"
    return f"provider {failure['kind']} error: {failure['message']}"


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


def _trajectory_events(trajectory: Path) -> list[dict]:
    """The parsed trajectory events, in stream order; a bad line is skipped."""
    try:
        text = trajectory.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    events = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def _run_error_messages(trajectory: Path) -> list[str]:
    """The ``message`` of each ``run_error`` event, in stream order; a bad line is skipped."""
    return [
        str(event.get("message") or "")
        for event in _trajectory_events(trajectory)
        if event.get("type") == "run_error"
    ]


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
