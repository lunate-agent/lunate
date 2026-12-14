#!/usr/bin/env python3
"""Run the five prose doc-search arms on the fixed question set.

The SWE-bench orchestrator (``scripts/eval/swebench_run.py``) decides the code case; this harness
decides the prose case: questions whose answers are a requirement, a decision or a doc section in
this repository. It runs one question set under five arms — ``semantic_search`` off, off with an
explicit hint to locate with ``grep``/``find`` first, off with the product's ``small`` prompt class
carrying that instruction in the composed prompt, on, and on with an explicit hint to locate with
the tool first — and records, per question and per arm, whether the expected file and section were
found, the steps, the input and output tokens, the spend and the ``semantic_search`` call count.

The configuration is data in ``eval/doc-search/run.json``, and the summary embeds it, so the numbers
travel with the arms, model ids, embeddings model, hint, prompt class and cap that produced them. A
hint is read by what it points at: an off arm may carry a grep hint, a hint that points at
``semantic_search`` needs the tool on, and the summary records the locator each arm's hint names.
The class arm's prepared home sets a prompt class and nothing else, so its instruction is the one
the product ships rather than one the harness writes into the question.

Examples:
  python3 scripts/eval/doc_search.py --lunate-bin artifacts/linux-x64/lunate --run-id <run-id>
  python3 scripts/eval/doc_search.py --limit 1 --lunate-bin <fake> --run-id smoke
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from swebench_run_support import (  # noqa: E402
    arm_chat_model,
    arm_credential_for,
    arm_credentials,
    arm_id,
    arm_print_overlay,
    embeddings_model_id,
    load_presets,
    preset_entry_fields,
    print_overlay_home_files,
    provider_preset,
    semantic_search_home_files,
    semantic_search_preflight_command,
    semantic_search_probe_command,
    semantic_search_tool_list_command,
    trajectory_totals,
)
from swebench_support import (  # noqa: E402
    semantic_search_probe_failure,
    semantic_search_refusal,
    semantic_search_tool_list_failure,
    semantic_search_transport_failure,
)

REPOSITORY = Path(__file__).resolve().parents[2]
DOC_SEARCH_DIR = REPOSITORY / "eval" / "doc-search"
DEFAULT_LUNATE = REPOSITORY / "src" / "Lunate.Coding" / "bin" / "Release" / "net11.0" / "lunate.dll"
SEMANTIC_LOCATOR = "semantic_search"
GREP_LOCATOR = "grep"
# The arms a definition may name, and the locator each arm's hint names (None: no hint). The
# locator is what the hint points at, so an off arm may carry a grep hint while a hint that points
# at semantic_search needs the arm's tool on.
ARM_HINTS: dict[str, str | None] = {
    "tool-off": None,
    "tool-off-grep-hint": GREP_LOCATOR,
    "tool-off-small-class": None,
    "tool-on": None,
    "tool-on-hint": SEMANTIC_LOCATOR,
}
# The arms whose prepared home sets a prompt class instead of a tool: the locator instruction then
# travels in the product's composed system prompt, not in the question text (#1111).
ARM_CLASSES: dict[str, str] = {"tool-off-small-class": "small"}
PROMPT_CLASSES = ("frontier", "standard", "small")
ARM_NAMES = tuple(ARM_HINTS)
# The print-overlay pair the `-p` gate measures: the base arm and the arm whose prepared home turns
# the product's `printOverlay` row on. It is a second definition kind, not a sixth semantic arm.
OVERLAY_ARM_NAMES = ("base", "overlay")
PRINT_OVERLAY_ARM = "overlay"
ALL_ARM_NAMES = (*ARM_NAMES, *OVERLAY_ARM_NAMES)
REQUIRED_ARM_NAMES = ("tool-off", "tool-on", "tool-on-hint")
HINT_ARM_NAMES = tuple(name for name, locator in ARM_HINTS.items() if locator)
PREFLIGHT_TIMEOUT_SECONDS = 120
SEARCH_PREFLIGHT_TIMEOUT_SECONDS = 180
# One retry after a short backoff when the probe never reached the embeddings endpoint. The wait
# matches the repository's other bounded-retry first wait (scripts/published_release.py, #1085).
SEARCH_PREFLIGHT_ATTEMPTS = 2
SEARCH_PREFLIGHT_BACKOFF_SECONDS = 2.0


class PreflightError(RuntimeError):
    """An on arm that cannot offer semantic_search; the sample must not start."""


def write_text_lf(path: Path, text: str) -> None:
    """Lunate-owned output is LF and UTF-8 without a BOM, wherever the run happens."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", default=str(DOC_SEARCH_DIR / "run.json"))
    parser.add_argument("--questions", help="override the definition's question set")
    parser.add_argument("--lunate-bin", default=str(DEFAULT_LUNATE))
    parser.add_argument("--work-dir", default=str(DOC_SEARCH_DIR / "runs"))
    parser.add_argument(
        "--run-id", default="doc-search-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    )
    parser.add_argument("--limit", type=int, help="run only the first N questions (smoke runs)")
    return parser.parse_args(argv)


def load_definition(path: Path) -> dict:
    definition = json.loads(path.read_text(encoding="utf-8"))
    validate_definition(definition)
    return definition


def validate_definition(definition: dict) -> None:
    """Refuse a malformed definition instead of running an arm the comparison cannot use."""
    if not definition.get("questionSet"):
        raise ValueError("run.json must name its questionSet")
    if not definition.get("answerInstruction"):
        raise ValueError("run.json must name the answerInstruction")
    limits = definition.get("limits") or {}
    if not isinstance(limits.get("maxCostUsd"), (int, float)) or limits["maxCostUsd"] <= 0:
        raise ValueError("run.json must record a positive maxCostUsd")
    models = definition.get("models") or []
    ids = [arm_id(model) for model in models]
    unknown = [name for name in ids if name not in ALL_ARM_NAMES]
    if unknown:
        raise ValueError(
            "run.json may name only the arms "
            + ", ".join(ALL_ARM_NAMES)
            + "; got "
            + ", ".join(unknown)
        )
    if len(set(ids)) != len(ids):
        raise ValueError("run.json names an arm twice")
    if any(name in OVERLAY_ARM_NAMES for name in ids):
        validate_overlay_pair(models, ids)
        return
    validate_semantic_arms(models, ids)


def validate_one_chat_model(models: list[dict]) -> None:
    """Every arm of one definition runs one model with one credential.

    The gate's two-model set is therefore two definitions, one per model, which is how the prepared
    #1154 configs are written: an arm id may not repeat, so two models in one definition could not
    name their pairs.
    """
    chat_models = {arm_chat_model(model) for model in models}
    credentials = {model.get("credential") for model in models}
    if len(chat_models) != 1 or len(credentials) != 1:
        raise ValueError(
            "every arm must run the same chat model with the same credential; a paired set on two "
            "models is two definitions"
        )


def validate_overlay_pair(models: list[dict], ids: list[str]) -> None:
    """The `base`/`overlay` pair: the `-p` row and nothing else differs between the two arms."""
    missing = [name for name in OVERLAY_ARM_NAMES if name not in ids]
    if missing:
        raise ValueError(
            "run.json must name the arms base and overlay together; missing "
            + ", ".join(missing)
        )
    extra = [name for name in ids if name not in OVERLAY_ARM_NAMES]
    if extra:
        raise ValueError(
            "the print-overlay pair names only the arms base and overlay; got "
            + ", ".join(extra)
        )
    validate_one_chat_model(models)
    for model in models:
        name = arm_id(model)
        if model.get("semanticSearch") != "off":
            raise ValueError(
                f"arm '{name}' must name semanticSearch 'off'; the pair measures the print "
                "overlay alone"
            )
        for field in ("embeddings", "hint", "promptClass"):
            if model.get(field) is not None:
                raise ValueError(
                    f"arm '{name}' is a print-overlay arm and cannot name {field}; only "
                    "printOverlay differs between base and overlay"
                )
        validate_print_overlay_row(name, model.get("printOverlay"))


def validate_print_overlay_row(name: str, value: object) -> None:
    """Only the overlay arm turns the row on, and it must name it as a boolean."""
    if value is not None and not isinstance(value, bool):
        raise ValueError(f"arm '{name}' names printOverlay '{value}'; use true or false")
    if name == PRINT_OVERLAY_ARM:
        if value is not True:
            raise ValueError("the overlay arm must carry printOverlay: true")
        return
    if value:
        raise ValueError(
            f"arm '{name}' carries printOverlay: true; only the overlay arm turns the row on"
        )


def validate_semantic_arms(models: list[dict], ids: list[str]) -> None:
    """The five semantic arms: the tool, the hint and the class as data."""
    missing = [name for name in REQUIRED_ARM_NAMES if name not in ids]
    if missing:
        raise ValueError(
            "run.json must name the arms tool-off, tool-on and tool-on-hint and may add "
            "tool-off-grep-hint and tool-off-small-class; missing " + ", ".join(missing)
        )
    validate_one_chat_model(models)
    by_arm = {arm_id(model): model for model in models}
    for name, model in by_arm.items():
        if model.get("printOverlay") is not None:
            raise ValueError(
                f"arm '{name}' names printOverlay; it is the overlay arm's row, so use the base "
                "and overlay pair"
            )
        state = model.get("semanticSearch")
        if state not in ("on", "off"):
            raise ValueError(f"arm '{name}' must name semanticSearch 'on' or 'off'")
        hint = (model.get("hint") or "").strip()
        if state == "off":
            if model.get("embeddings") is not None:
                raise ValueError(f"arm '{name}' is off but names an embeddings model")
            if SEMANTIC_LOCATOR in hint.lower():
                raise ValueError(
                    f"arm '{name}' is off, so its hint cannot point at semantic_search; an off "
                    "arm's hint names grep or find"
                )
        else:
            embeddings = model.get("embeddings")
            if not isinstance(embeddings, dict) or not embeddings.get("id"):
                raise ValueError(f"arm '{name}' is on but names no embeddings model")
            if not embeddings.get("credential"):
                raise ValueError(f"arm '{name}' must name the embeddings credential variable")
        validate_hint(name, hint)
        validate_prompt_class(name, model.get("promptClass"))
    on = {
        name: embeddings_model_id(model)
        for name, model in by_arm.items()
        if model.get("semanticSearch") == "on"
    }
    if len(set(on.values())) != 1:
        raise ValueError("the two on arms must name the same embeddings model")


def hint_locators(hint: str) -> list[str]:
    """Every locator a hint's own text names, in a fixed order."""
    text = hint.lower()
    found: list[str] = []
    if SEMANTIC_LOCATOR in text:
        found.append(SEMANTIC_LOCATOR)
    if GREP_LOCATOR in text or "find" in text:
        found.append(GREP_LOCATOR)
    return found


def hint_locator(hint: str) -> str | None:
    """The one locator a hint names, or None when it names none or more than one."""
    found = hint_locators(hint)
    return found[0] if len(found) == 1 else None


def validate_hint(name: str, hint: str) -> None:
    """A hint names exactly the locator its arm's role carries, and only a hint arm has one.

    The rule is about what the hint points at, not about the arm's tool state: ``grep`` and ``find``
    are available to every arm, so the off arm's grep hint is allowed, while a hint that names
    ``semantic_search`` needs the tool the arm actually offers (#1089).
    """
    expected = ARM_HINTS[name]
    if not hint:
        if expected is not None:
            raise ValueError(f"the {name} arm must carry its hint text")
        return
    if expected is None:
        raise ValueError(
            f"arm '{name}' carries hint text but is not a hint arm; only "
            + ", ".join(f"'{arm}'" for arm in HINT_ARM_NAMES)
            + " do"
        )
    named = hint_locators(hint)
    if not named:
        raise ValueError(
            f"arm '{name}' carries a hint that names no locator; name '{expected}' so the summary "
            "records what the hint points at"
        )
    if len(named) > 1:
        raise ValueError(
            f"arm '{name}' carries a hint that names two locators ("
            + ", ".join(named)
            + "); a hint names exactly one"
        )
    if named[0] != expected:
        raise ValueError(
            f"arm '{name}' carries a hint that points at {named[0]}; its hint must name {expected}"
        )


def prompt_class(model: dict) -> str | None:
    """The prompt class an arm's prepared home sets, or None when the arm carries none."""
    value = model.get("promptClass")
    return value if isinstance(value, str) and value else None


def validate_prompt_class(name: str, value: object) -> None:
    """Only the class arm carries a class, and it must name one the product ships.

    The class lives on the profile the arm's prepared home configures, so an arm without a home
    for it would run with the base prompt and quietly measure nothing.
    """
    expected = ARM_CLASSES.get(name)
    if expected is None:
        if value is not None:
            raise ValueError(
                f"arm '{name}' names a promptClass but is not a class arm; only "
                + ", ".join(f"'{arm}'" for arm in ARM_CLASSES)
                + " do"
            )
        return
    if value not in PROMPT_CLASSES:
        raise ValueError(
            f"arm '{name}' must name its promptClass, one of "
            + ", ".join(PROMPT_CLASSES)
            + f"; got {value!r}"
        )


def class_home_files(model: dict, presets: dict[str, dict] | None = None) -> dict[str, dict]:
    """The prepared home a class arm runs with: the chat profile's class and nothing else.

    The home configures the chat usage, so the arm is launched **without** ``--model`` and the
    product runs the profile the home names — the only way a class reaches the composed prompt,
    because a profile name may not contain ``/`` and so cannot be the model id. The home names no
    ``tools.extra`` and no ``usages.embeddings``, so the arm runs with the same tool set as
    ``tool-off``; the provider entry is the preset's own endpoints with the arm's credential as an
    ``env:`` reference, and the model is the definition's own chat model.
    """
    prompt_class_value = prompt_class(model)
    if prompt_class_value is None:
        raise ValueError("only a class arm carries a prepared home")
    chat = arm_chat_model(model)
    kind = provider_preset(chat)
    presets = load_presets() if presets is None else presets
    preset = presets.get(kind)
    if preset is None:
        raise ValueError(f"model '{chat}' names provider '{kind}', which is not a preset")
    entry: dict = {
        "name": f"bench-{kind}",
        "kind": kind,
        "credentialReference": f"env:{arm_credential_for(model, 'chat')}",
    }
    entry.update(preset_entry_fields(preset))
    return {
        "settings.json": {
            "schemaVersion": 2,
            "profiles": {
                "bench-chat": {
                    "provider": entry["name"],
                    "model": chat,
                    "promptClass": prompt_class_value,
                }
            },
            "usages": {"chat": "bench-chat"},
        },
        "providers.json": {"schemaVersion": 1, "providers": [entry]},
    }


def arm_home_files(model: dict) -> dict[str, dict] | None:
    """The prepared home an arm runs with, or None when it runs with no home at all."""
    if model.get("semanticSearch") == "on":
        return semantic_search_home_files(model)
    if prompt_class(model):
        return class_home_files(model)
    if arm_print_overlay(model):
        return print_overlay_home_files(model)
    return None


def load_questions(definition: dict, path: Path | None = None) -> list[dict]:
    question_path = path or resolve(definition["questionSet"])
    document = json.loads(question_path.read_text(encoding="utf-8"))
    questions = document.get("questions") or []
    if not questions:
        raise ValueError(f"{question_path} names no questions")
    seen: set[str] = set()
    for entry in questions:
        for field in ("id", "file", "section", "question"):
            if not isinstance(entry.get(field), str) or not entry[field]:
                raise ValueError(f"a question is missing '{field}' in {question_path}")
        if entry["id"] in seen:
            raise ValueError(f"duplicate question id '{entry['id']}'")
        if entry["section"].strip().lower() in entry["question"].strip().lower():
            raise ValueError(
                f"question '{entry['id']}' repeats its section heading; phrase it differently"
            )
        seen.add(entry["id"])
    return questions


def resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else REPOSITORY / path


def missing_credentials(definition: dict, environ: dict | None = None) -> list[str]:
    environ = os.environ if environ is None else environ
    names: list[str] = []
    for model in definition["models"]:
        for name in arm_credentials(model):
            if name and not environ.get(name) and name not in names:
                names.append(name)
    return names


def prompt_for(definition: dict, model: dict, question: dict) -> str:
    hint = (model.get("hint") or "").strip()
    instruction = definition["answerInstruction"].strip()
    return "\n\n".join(part for part in (hint, question["question"].strip(), instruction) if part)


def final_answer(events: list[dict]) -> str:
    """The text of the last assistant message with content — the same answer print mode prints."""
    messages: dict[str, list[str]] = {}
    for event in events:
        if event.get("type") == "text_message_content" and event.get("text"):
            messages.setdefault(str(event.get("messageId")), []).append(event["text"])
    for text in reversed(list(messages.values())):
        joined = "".join(text).strip()
        if joined:
            return joined
    return ""


def answer_found(answer: str, question: dict) -> tuple[bool, bool]:
    """Whether the answer names the expected file and the expected section heading."""
    normalized = answer.replace("\\", "/").lower()
    file_found = question["file"].lower() in normalized
    section_found = question["section"].lower() in normalized
    return file_found, section_found


def run_question(
    definition: dict,
    model: dict,
    question: dict,
    question_dir: Path,
    remaining: float,
    environ: dict,
    timeout: int,
    lunate: list[str],
) -> dict:
    question_dir.mkdir(parents=True, exist_ok=True)
    prompt = prompt_for(definition, model, question)
    command = [*lunate, "-p", "--json", "--yolo"]
    if not prompt_class(model):
        # A class arm's home configures the chat usage, so its model comes from the profile the
        # home names; every other arm names the definition's model on the command line.
        command += ["--model", arm_chat_model(model)]
    if remaining > 0:
        command += ["--max-cost", format(remaining, ".6f")]
    command.append(prompt)
    started = datetime.now(timezone.utc)
    try:
        completed = subprocess.run(
            command,
            cwd=REPOSITORY,
            env=environ,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        stdout, stderr_text, exit_code = completed.stdout, completed.stderr, completed.returncode
    except subprocess.TimeoutExpired as expired:
        stdout = expired.stdout or ""
        stderr_text = (expired.stderr or "") + f"\n[timeout after {timeout}s]\n"
        exit_code = None
    finished = datetime.now(timezone.utc)
    seconds = round((finished - started).total_seconds(), 3)
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    if isinstance(stderr_text, bytes):
        stderr_text = stderr_text.decode("utf-8", errors="replace")
    write_text_lf(question_dir / "trajectory.jsonl", stdout)
    write_text_lf(question_dir / "stderr.log", stderr_text)

    events: list[dict] = []
    for line in stdout.splitlines():
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    answer = final_answer(events)
    write_text_lf(question_dir / "answer.txt", answer + ("\n" if answer else ""))
    totals = trajectory_totals(
        question_dir / "trajectory.jsonl", embeddings_model=embeddings_model_id(model)
    )
    file_found, section_found = answer_found(answer, question)
    priced = totals["uncostedRecords"] == 0
    record = {
        "id": question["id"],
        "file": question["file"],
        "section": question["section"],
        "arm": arm_id(model),
        "hint": model.get("hint"),
        "hintLocator": hint_locator(model.get("hint") or ""),
        "promptClass": prompt_class(model),
        "printOverlay": arm_print_overlay(model),
        "fileFound": file_found,
        "sectionFound": section_found,
        "resolved": file_found and section_found,
        "steps": totals["steps"],
        "inputTokens": totals["inputTokens"],
        "outputTokens": totals["outputTokens"],
        "spendUsd": totals["costUsd"] if priced else None,
        "semanticSearchCalls": totals["semanticSearchCalls"],
        "seconds": seconds,
        "exitCode": exit_code,
        "limit": totals["limit"],
        "workDir": relative(question_dir),
    }
    write_text_lf(question_dir / "record.json", json.dumps(record, indent=2) + "\n")
    return record


def lunate_command(path: str) -> list[str]:
    """A self-contained binary runs itself; a framework-dependent ``.dll`` runs through dotnet."""
    return ["dotnet", path] if path.endswith(".dll") else [path]


def relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPOSITORY))
    except ValueError:
        return str(path)


def run_preflight_command(
    command: list[str], environ: dict, timeout: int
) -> tuple[str, str, int | None]:
    """Run one preflight process, keeping partial output when its own wall clock stops it."""
    try:
        completed = subprocess.run(
            command,
            cwd=REPOSITORY,
            env=environ,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return completed.stdout, completed.stderr, completed.returncode
    except subprocess.TimeoutExpired as expired:
        stdout = expired.stdout or ""
        stderr_text = expired.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")
        if isinstance(stderr_text, bytes):
            stderr_text = stderr_text.decode("utf-8", errors="replace")
        return stdout, stderr_text, None


def preflight_arm(
    model: dict, environ: dict, lunate: list[str], preflight_dir: Path
) -> None:
    """Prove the binding, the composed tool list and one real search before any question.

    The binding probe uses the plain print path: a short session composes the home's tool set and
    the startup's refusal of an un-bindable on arm, exit 2 and the ``tools.extra`` line, reads the
    same on stderr as it does in the JSON path. The tool-list probe composes the same session and
    makes the product print the composed names before any model call. The search probe uses the
    JSON path so the harness can see the tool's result and pass its own error or empty result to
    the operator.
    Neither the tool-list nor the search probe passes a tool-selection flag: the composed set is
    the prepared home's, the same one the questions run with, because ``--extra-tools`` would add
    ``semantic_search`` itself (#1083 review).
    """
    preflight_dir.mkdir(parents=True, exist_ok=True)

    stdout, stderr_text, exit_code = run_preflight_command(
        semantic_search_preflight_command(lunate, model), environ, PREFLIGHT_TIMEOUT_SECONDS
    )
    write_text_lf(preflight_dir / "binding.out", stdout)
    write_text_lf(preflight_dir / "binding.log", stderr_text)
    refusal = semantic_search_refusal(stderr_text)
    if refusal:
        raise PreflightError(
            f"arm '{arm_id(model)}' ran with semantic_search on, but its home did not bind the "
            f"embeddings profile: {refusal}"
        )
    if exit_code not in (0, 3, 4):
        detail = (stderr_text or "").strip().splitlines()
        reason = detail[-1] if detail else "no stderr"
        raise PreflightError(
            f"arm '{arm_id(model)}' preflight session exited {exit_code} without composing the "
            f"tool set: {reason}"
        )

    stdout, stderr_text, _ = run_preflight_command(
        semantic_search_tool_list_command(lunate, model), environ, PREFLIGHT_TIMEOUT_SECONDS
    )
    write_text_lf(preflight_dir / "tool-list.out", stdout)
    write_text_lf(preflight_dir / "tool-list.log", stderr_text)
    failure = semantic_search_tool_list_failure(stderr_text)
    if failure:
        raise PreflightError(
            f"arm '{arm_id(model)}' semantic_search preflight failed: {failure}"
        )

    run_search_probe(model, environ, lunate, preflight_dir)


def run_search_probe(
    model: dict, environ: dict, lunate: list[str], preflight_dir: Path
) -> None:
    """One real search, retried once on a transport failure, with every attempt kept on disk.

    A transport failure never reached the embeddings endpoint: one flaky call says nothing about
    the home, so it is retried after a short backoff. Every other failure — the startup refusal, a
    provider or model rejection, an input-length or chunk-limit 400, a missing tool, a probe that
    makes no call and an empty result — is decided on the attempt that produced it.

    Each attempt writes its own trajectory and log, beside the decisive ``search.jsonl``, and
    ``search-attempts.json`` records whether each attempt was a transport failure, its exit code,
    its own output and the backoff that followed it, so a blip and a defect read differently
    (#1087). A stop names the attempt that failed and repeats an earlier attempt's reason.
    """
    arm = arm_id(model)
    attempts: list[dict] = []
    for number in range(1, SEARCH_PREFLIGHT_ATTEMPTS + 1):
        stdout, stderr_text, exit_code = run_preflight_command(
            semantic_search_probe_command(lunate, model), environ, SEARCH_PREFLIGHT_TIMEOUT_SECONDS
        )
        write_text_lf(preflight_dir / f"search-attempt-{number}.jsonl", stdout)
        write_text_lf(preflight_dir / f"search-attempt-{number}.log", stderr_text)
        write_text_lf(preflight_dir / "search.jsonl", stdout)
        write_text_lf(preflight_dir / "search.log", stderr_text)
        refusal = semantic_search_refusal(stderr_text)
        if refusal:
            attempts.append(
                _attempt_record(number, "refusal", False, exit_code, refusal)
            )
            write_search_attempts(preflight_dir, attempts)
            raise PreflightError(
                f"arm '{arm}' ran with semantic_search on, but its home did not bind the "
                f"embeddings profile on attempt {number} of {SEARCH_PREFLIGHT_ATTEMPTS}: "
                f"{refusal}{_earlier_attempt(attempts)}"
            )
        failure = semantic_search_probe_failure(stdout)
        if failure is None:
            attempts.append(_attempt_record(number, "passed", False, exit_code, None))
            write_search_attempts(preflight_dir, attempts)
            if number > 1:
                print(
                    f"doc-search: arm '{arm}' semantic_search preflight passed on attempt "
                    f"{number} of {SEARCH_PREFLIGHT_ATTEMPTS} after a transport retry "
                    f"(attempt {number - 1} of {SEARCH_PREFLIGHT_ATTEMPTS}: "
                    f"{attempts[-2]['reason']})",
                    file=sys.stderr,
                )
            return
        record = _attempt_record(
            number,
            "failed",
            semantic_search_transport_failure(failure),
            exit_code,
            failure,
        )
        attempts.append(record)
        if record["transport"] and number < SEARCH_PREFLIGHT_ATTEMPTS:
            record["backoffSeconds"] = SEARCH_PREFLIGHT_BACKOFF_SECONDS
            write_search_attempts(preflight_dir, attempts)
            print(
                f"doc-search: arm '{arm}' semantic_search preflight attempt {number} of "
                f"{SEARCH_PREFLIGHT_ATTEMPTS} failed with a transport error: {failure}; "
                f"retrying in {SEARCH_PREFLIGHT_BACKOFF_SECONDS:g}s",
                file=sys.stderr,
            )
            time.sleep(SEARCH_PREFLIGHT_BACKOFF_SECONDS)
            continue
        write_search_attempts(preflight_dir, attempts)
        exit_suffix = "" if exit_code in (0, 3, 4) else f" (probe exit {exit_code})"
        raise PreflightError(
            f"arm '{arm}' semantic_search preflight failed on attempt {number} of "
            f"{SEARCH_PREFLIGHT_ATTEMPTS}: {failure}{exit_suffix}{_earlier_attempt(attempts)}"
        )


def _earlier_attempt(attempts: list[dict]) -> str:
    """The first attempt's own reason when the decisive attempt was a retry, or empty."""
    if len(attempts) < 2:
        return ""
    return (
        f" (attempt 1 of {SEARCH_PREFLIGHT_ATTEMPTS} failed with a transport error: "
        f"{attempts[0]['reason']})"
    )


def _attempt_record(
    number: int, outcome: str, transport: bool, exit_code: int | None, reason: str | None
) -> dict:
    """One search attempt as the attempts record reports it."""
    return {
        "attempt": number,
        "outcome": outcome,
        "transport": transport,
        "exitCode": exit_code,
        "reason": reason,
    }


def write_search_attempts(preflight_dir: Path, attempts: list[dict]) -> None:
    write_text_lf(
        preflight_dir / "search-attempts.json", json.dumps(attempts, indent=2) + "\n"
    )


def prepare_on_arm(
    model: dict, run_dir: Path, environ: dict, lunate: list[str]
) -> None:
    """Write an on arm's home and prove it offers the tool before any arm's sample starts."""
    home = run_dir / "lunate-home" / arm_id(model)
    arm_env = dict(environ)
    arm_env.pop("LUNATE_HOME", None)
    for name, contents in semantic_search_home_files(model).items():
        write_text_lf(home / name, json.dumps(contents, indent=2) + "\n")
    arm_env["LUNATE_HOME"] = str(home)
    preflight_arm(model, arm_env, lunate, run_dir / "preflight" / arm_id(model))


def run_arm(
    definition: dict,
    model: dict,
    questions: list[dict],
    run_dir: Path,
    remaining: float,
    environ: dict,
    timeout: int,
    lunate: list[str],
) -> tuple[list[dict], float, bool]:
    """Runs one arm until its questions or the shared cap are spent."""
    home = run_dir / "lunate-home" / arm_id(model)
    arm_env = dict(environ)
    arm_env.pop("LUNATE_HOME", None)
    home_files = arm_home_files(model)
    if home_files is not None:
        for name, contents in home_files.items():
            write_text_lf(home / name, json.dumps(contents, indent=2) + "\n")
        arm_env["LUNATE_HOME"] = str(home)

    rows: list[dict] = []
    spent = 0.0
    for question in questions:
        if remaining <= 0:
            return rows, spent, True
        row = run_question(
            definition,
            model,
            question,
            run_dir / "questions" / arm_id(model) / question["id"],
            remaining,
            arm_env,
            timeout,
            lunate,
        )
        rows.append(row)
        if row["spendUsd"] is None:
            return rows, spent, True
        spent += row["spendUsd"]
        remaining = max(0.0, remaining - row["spendUsd"])
    return rows, spent, False


def summarize_arm(model: dict, rows: list[dict]) -> dict:
    spend = None if any(row["spendUsd"] is None for row in rows) else round(
        sum(row["spendUsd"] for row in rows), 6
    )
    resolved = sum(1 for row in rows if row["resolved"])
    return {
        "armId": arm_id(model),
        "model": arm_chat_model(model),
        "semanticSearch": model.get("semanticSearch"),
        "embeddings": embeddings_model_id(model),
        "hint": model.get("hint"),
        "hintLocator": hint_locator(model.get("hint") or ""),
        "promptClass": prompt_class(model),
        "printOverlay": arm_print_overlay(model),
        "questions": len(rows),
        "resolved": resolved,
        "spendUsd": spend,
        "steps": sum(row["steps"] for row in rows),
        "inputTokens": sum(row["inputTokens"] for row in rows),
        "outputTokens": sum(row["outputTokens"] for row in rows),
        "semanticSearchCalls": sum(row["semanticSearchCalls"] for row in rows),
        "costPerResolvedUsd": (
            None if spend is None or resolved == 0 else round(spend / resolved, 6)
        ),
        "instances": rows,
    }


def render_markdown(summary: dict) -> str:
    lines = [
        f"# Doc-search — `semantic_search` on prose — {summary['runId']}",
        "",
        f"Question set: `{summary['questionSet']}` ({summary['total']} questions).",
        f"Cost cap: ${summary['maxCostUsd']:.2f}; reported spend: "
        + (f"${summary['totalSpendUsd']:.4f}." if summary["totalSpendUsd"] is not None else "unknown.")
        + (" The cap stopped the run." if summary["capReached"] else ""),
        "",
        "| Arm | Model | Tool | Hint | Class | Overlay | Resolved | Spend | Steps | In / out tokens | Search calls | $/resolved |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for arm in summary["arms"]:
        spend = "unknown" if arm["spendUsd"] is None else f"${arm['spendUsd']:.4f}"
        per = "unknown" if arm["costPerResolvedUsd"] is None else f"${arm['costPerResolvedUsd']:.4f}"
        lines.append(
            f"| `{arm['armId']}` | `{arm['model']}` | {arm['semanticSearch']} | "
            f"{arm['hintLocator'] or 'none'} | {arm['promptClass'] or 'default'} | "
            f"{'on' if arm['printOverlay'] else 'off'} | "
            f"{arm['resolved']}/{arm['questions']} | {spend} | {arm['steps']} | "
            f"{arm['inputTokens']} / {arm['outputTokens']} | {arm['semanticSearchCalls']} | {per} |"
        )
    lines += ["", "## Per question", ""]
    lines.append(
        "| Question | Arm | Hint | Class | Overlay | File | Section | Steps | In / out | Spend | Search |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for arm in summary["arms"]:
        for row in arm["instances"]:
            found = f"{row['file']} / {row['section']}" if row["resolved"] else "not found"
            spend = "unknown" if row["spendUsd"] is None else f"${row['spendUsd']:.4f}"
            lines.append(
                f"| `{row['id']}` | `{row['arm']}` | {row['hintLocator'] or 'none'} | "
                f"{row['promptClass'] or 'default'} | {'on' if row['printOverlay'] else 'off'} | "
                f"{found} | "
                f"{row['steps']} | {row['inputTokens']} / {row['outputTokens']} | {spend} | "
                f"{row['semanticSearchCalls']} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    definition = load_definition(Path(args.config))
    questions_path = Path(args.questions) if args.questions else None
    questions = load_questions(definition, questions_path)
    if args.limit is not None:
        questions = questions[: max(0, args.limit)]
    timeout = int(definition.get("questionTimeoutSeconds", 600))
    cap = float(definition["limits"]["maxCostUsd"])

    missing = missing_credentials(definition)
    if missing:
        print(
            "doc-search: missing credential environment variable(s): "
            + ", ".join(missing)
            + "; export them and retry",
            file=sys.stderr,
        )
        return 2
    lunate = lunate_command(args.lunate_bin)
    if not Path(args.lunate_bin).exists():
        print(f"doc-search: the Lunate binary '{args.lunate_bin}' does not exist", file=sys.stderr)
        return 2

    run_dir = Path(args.work_dir) / args.run_id
    if run_dir.exists() and any(run_dir.iterdir()):
        print(f"doc-search: the run directory '{run_dir}' is not empty", file=sys.stderr)
        return 2

    for model in definition["models"]:
        if model.get("semanticSearch") != "on":
            continue
        try:
            prepare_on_arm(model, run_dir, dict(os.environ), lunate)
        except PreflightError as error:
            print(f"doc-search: {error}", file=sys.stderr)
            return 1

    remaining = cap
    cap_reached = False
    arms: list[dict] = []
    for model in definition["models"]:
        rows, spent, stopped = run_arm(
            definition,
            model,
            questions,
            run_dir,
            remaining,
            dict(os.environ),
            timeout,
            lunate,
        )
        remaining = max(0.0, remaining - spent)
        cap_reached |= stopped
        arms.append(summarize_arm(model, rows))
        if stopped and remaining > 0:
            # An unpriced row: the run cannot say what it spent, so it stops like the cap stop.
            break
        if remaining <= 0:
            cap_reached = True

    total_spend = None
    if not any(arm["spendUsd"] is None for arm in arms):
        total_spend = round(sum(arm["spendUsd"] for arm in arms), 6)
    summary = {
        "schemaVersion": 1,
        "runId": args.run_id,
        "questionSet": definition["questionSet"],
        "answerInstruction": definition["answerInstruction"],
        "total": len(questions),
        "maxCostUsd": cap,
        "totalSpendUsd": total_spend,
        "capReached": cap_reached,
        "arms": arms,
        "definition": {
            "questionSet": definition["questionSet"],
            "answerInstruction": definition["answerInstruction"],
            "limits": definition["limits"],
            "models": definition["models"],
        },
    }
    write_text_lf(run_dir / "summary.json", json.dumps(summary, indent=2) + "\n")
    write_text_lf(run_dir / "summary.md", render_markdown(summary))
    print(str(run_dir / "summary.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
