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
PROVIDER_REJECTION = "rejected"
KILLED = "killed"
RUN_STARTED = "run_started"
# A recorded terminal event means the run itself classified the end: a rate limit, model error or
# budget stop keeps its existing classification, never the no-session one (#1205).
TERMINAL_EVENTS = ("run_error", "run_finished", "time_limit_reached", "cost_limit_reached")

# The shell convention for a command a signal ended: 128 + the signal number. The eval containers
# are Linux, and the common signals keep their Linux numbering in the fallback table.
SIGNAL_EXIT_BASE = 128
SIGNAL_MAX = 64
SIGNAL_NAMES = {
    1: "SIGHUP",
    2: "SIGINT",
    3: "SIGQUIT",
    4: "SIGILL",
    5: "SIGTRAP",
    6: "SIGABRT",
    7: "SIGBUS",
    8: "SIGFPE",
    9: "SIGKILL",
    10: "SIGUSR1",
    11: "SIGSEGV",
    12: "SIGUSR2",
    13: "SIGPIPE",
    14: "SIGALRM",
    15: "SIGTERM",
    16: "SIGSTKFLT",
    17: "SIGCHLD",
    18: "SIGCONT",
    19: "SIGSTOP",
    20: "SIGTSTP",
    21: "SIGTTIN",
    22: "SIGTTOU",
    23: "SIGURG",
    24: "SIGXCPU",
    25: "SIGXFSZ",
    26: "SIGVTALRM",
    27: "SIGPROF",
    28: "SIGWINCH",
    29: "SIGIO",
    30: "SIGPWR",
    31: "SIGSYS",
}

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


def classify_provider_rejection(message: object) -> dict | None:
    """A provider refusing a call for a missing session header, named with its own error, or None.

    The opencode-go OpenAI-compatible endpoint answers HTTP 400 ``MissingSessionID`` when
    ``x-opencode-session`` is absent. That is the provider's rejection, not the arm's result.
    """
    if not isinstance(message, str) or not message.strip():
        return None
    for line in message.splitlines():
        text = line.strip()
        lowered = text.lower()
        if "missingsessionid" not in lowered and "missing x-opencode-session" not in lowered:
            continue
        match = re.search(r"\bHTTP[/ ]?(\d{3})\b", text)
        status = int(match.group(1)) if match else 400
        return {"kind": PROVIDER_REJECTION, "status": status, "message": text}
    return None


def classify_infra_failure(message: object) -> dict | None:
    """``kind``, ``status`` and the provider's message for one run error, or None.

    The message must be the run's own failure, never a tool result: the caller passes the
    ``run_error`` event's message or the ``lunate: Run failed:`` line. A status wins over prose, so
    a 402 whose body says "unauthorized" is still billing; a provider session-header rejection is
    ``rejected``; a message with none of those keeps its existing classification.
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
        rejection = classify_provider_rejection(text)
        if rejection is not None:
            return rejection
        lowered = text.lower()
        if any(marker in lowered for marker in BILLING_MARKERS):
            kind = "billing"
        elif any(marker in lowered for marker in AUTH_MARKERS):
            kind = "auth"
    if kind is None:
        return None
    return {"kind": kind, "status": status, "message": text}


def signal_number(exit_code: object) -> int | None:
    """The signal number a shell-convention exit code names, or None for a normal exit."""
    if isinstance(exit_code, bool) or not isinstance(exit_code, int):
        return None
    if SIGNAL_EXIT_BASE < exit_code <= SIGNAL_EXIT_BASE + SIGNAL_MAX:
        return exit_code - SIGNAL_EXIT_BASE
    return None


def signal_name(number: int) -> str:
    """The conventional name of a signal number (``SIGKILL`` for 9), never its bare number."""
    return SIGNAL_NAMES.get(number, f"SIG{number}")


def signal_failure(
    *,
    exit_code: object,
    exit_file_present: object = False,
    has_patch: object = False,
    terminal_event: object = None,
    source: str = "exit",
) -> dict | None:
    """A run killed by a signal before writing exit-code or a patch, or None.

    An arm killed mid-run leaves a signal exit (128 + signal, e.g. 137 for SIGKILL), no
    ``exit-code`` file and no patch: the run script never answered. A recorded terminal event
    means the run itself classified its end, so it keeps that classification and is never a
    signal kill (#1205, #1242). A written ``exit-code`` file or a patch means the arm answered,
    even if the code in the file is a failure or itself signal-shaped (#1242).
    """
    if terminal_event in TERMINAL_EVENTS:
        return None
    number = signal_number(exit_code)
    if number is None or exit_file_present or has_patch:
        return None
    name = signal_name(number)
    return {
        "kind": KILLED,
        "signal": name,
        "signalNumber": number,
        "exitCode": exit_code,
        "status": None,
        "message": (
            f"arm killed by signal {number} ({name}) before writing an exit-code file or a patch"
        ),
        "source": source,
    }


def no_session_failure(
    *,
    steps: object,
    run_started: object = False,
    terminal_event: object = None,
    limit: object = None,
    completed: object = False,
    source: str = "trajectory",
) -> dict | None:
    """The one classification for an instance that ended with no session, or None.

    Every path that can conclude "no session" — the adapter's run classifier, the orchestrator's
    row reading and summary fallback, and the baseline arm — calls this function; no path keeps
    its own rule. An instance is no-session only when its run never started: zero model calls, no
    ``run_started`` event, no terminal event or limit record, and not a completed baseline run. A
    recorded terminal event or a completed baseline run is never no-session.
    """
    if completed or run_started:
        return None
    if terminal_event in TERMINAL_EVENTS:
        return None
    if isinstance(limit, dict) and limit:
        return None
    if isinstance(steps, bool) or not isinstance(steps, int) or steps != 0:
        return None
    return {
        "kind": NO_SESSION,
        "status": None,
        "message": "instance ended with no session (0 steps)",
        "source": source,
    }


def trajectory_no_session_evidence(trajectory: Path) -> dict:
    """The session evidence one trajectory event stream records for no-session classification."""
    events = _trajectory_events(trajectory)
    terminal_event = next(
        (event.get("type") for event in events if event.get("type") in TERMINAL_EVENTS),
        None,
    )
    return {
        "steps": sum(1 for event in events if event.get("type") == "usage_updated"),
        "run_started": any(event.get("type") == RUN_STARTED for event in events),
        "terminal_event": terminal_event,
    }


def trajectory_steps(trajectory: Path) -> int:
    """How many ``usage_updated`` records a trajectory carries: one model call each."""
    return trajectory_no_session_evidence(trajectory)["steps"]


def infra_failure_text(failure: dict) -> str:
    """The row's failure text: a provider wall, a signal kill or the missing session, never `exit 1`."""
    if failure.get("kind") == NO_SESSION:
        return f"no session: {failure.get('message') or 'instance ended with no session'}"
    if failure.get("kind") == KILLED:
        return f"infrastructure failure: {failure.get('message') or 'arm killed by a signal'}"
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
