"""The prose doc-search eval: the committed set, its definition, and the four-arm harness.

The harness is ``scripts/eval/doc_search.py``. These tests need neither credentials nor a live
model: the arms drive a fake Lunate binary that writes the same JSON event lines print mode
writes.
"""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

import doc_search  # noqa: E402
from swebench_run_support import semantic_search_home_files  # noqa: E402

DOC_SEARCH = REPOSITORY / "eval" / "doc-search"
QUESTIONS = DOC_SEARCH / "questions.json"
DEFINITION = DOC_SEARCH / "run.json"
MODEL = "opencode-go/deepseek-v4.1-flash"
EMBEDDINGS = "openrouter/openai/text-embedding-3-small"
HINT = (
    "Locate the answer with semantic_search first: search for the concept in the question, "
    "then read the file and section it returns. Do not answer from memory."
)
GREP_HINT = (
    "Locate the relevant file first with grep before answering: search for a distinctive phrase "
    "from the question, then read the file and section it returns. Do not answer from memory."
)
SMALL_CLASS = "small"

FAKE_LUNATE = '''\
#!{python}
import json
import os
import sys
from pathlib import Path

prompt = sys.argv[-1]
probe = "--no-session" in sys.argv
tool_list_probe = probe and "__semantic_search_preflight_probe__" in sys.argv
search_probe = probe and "--json" in sys.argv


def flag_value(argv, flag):
    for index, value in enumerate(argv):
        if value == flag and index + 1 < len(argv):
            return argv[index + 1]
        if value.startswith(flag + "="):
            return value.split("=", 1)[1]
    return None


def composed_tools(argv):
    # The product's launch flag replaces the home's tools.extra list wholesale, so a probe that
    # passes --extra-tools adds the tool itself instead of reading the prepared home.
    override = flag_value(argv, "--extra-tools")
    if override is not None:
        return [name.strip() for name in override.split(",") if name.strip()]
    home = os.environ.get("LUNATE_HOME")
    if not home:
        return []
    settings = Path(home) / "settings.json"
    if not settings.is_file():
        return []
    document = json.loads(settings.read_text(encoding="utf-8"))
    tools = document.get("tools") or {{}}
    return tools.get("extra") or []


if os.environ.get("FAKE_DOC_LOG"):
    with (Path(os.environ["FAKE_DOC_LOG"]) / "calls.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(dict(home=os.environ.get("LUNATE_HOME", ""), prompt=prompt,
                                  argv=sys.argv[1:])) + "\\n")

refusal = (
    "lunate: semantic_search is enabled in 'tools.extra' but the embeddings profile "
    "'embeddings' is unavailable (Profile 'embeddings' has invalid 'apiFamily'); fix the "
    "profile or remove 'semantic_search' from 'tools.extra'."
)
if os.environ.get("FAKE_DOC_PREFLIGHT_REFUSAL") and probe:
    print(refusal, file=sys.stderr)

if probe and not tool_list_probe and not search_probe:
    default_exit = "2" if os.environ.get("FAKE_DOC_PREFLIGHT_REFUSAL") else "0"
    sys.exit(int(os.environ.get("FAKE_DOC_BINDING_EXIT", default_exit)))
if tool_list_probe:
    tools = os.environ.get("FAKE_DOC_TOOLS")
    if tools is None:
        tools = ", ".join(["read", "write", *composed_tools(sys.argv[1:])])
    print(
        "lunate: --tools names unknown tools: '__semantic_search_preflight_probe__'; "
        f"available: {{tools}}",
        file=sys.stderr,
    )
    sys.exit(2)
if search_probe:
    events = [
        dict(type="tool_call_start", callId="p1", toolName="semantic_search"),
        dict(type="tool_call_args", callId="p1", args='{{"query":"semantic search preflight"}}'),
        dict(type="tool_call_end", callId="p1"),
    ]
    transport = os.environ.get("FAKE_DOC_SEARCH_TRANSPORT")
    dropped = False
    if transport:
        home = Path(os.environ.get("LUNATE_HOME", "no-home"))
        marker = Path(os.environ["FAKE_DOC_LOG"]) / ("transport-" + home.name)
        dropped = transport == "always" or not marker.exists()
        if dropped:
            marker.write_text("1", encoding="utf-8")
    if dropped:
        print("lunate: the search attempt failed on the transport", file=sys.stderr)
        output = (
            "semantic_search could not embed 'semantic search preflight' with the embeddings "
            "profile 'embeddings' (model 'openai/text-embedding-3-small'): An error occurred "
            "while sending the request.. Check 'usages.embeddings' and the provider credential, "
            "then retry; 'grep' still works for an exact string."
        )
        is_error = True
    elif os.environ.get("FAKE_DOC_SEARCH_ERROR"):
        output = os.environ["FAKE_DOC_SEARCH_ERROR"]
        is_error = True
    elif os.environ.get("FAKE_DOC_SEARCH_EMPTY"):
        output = "No indexed files match 'semantic search preflight'"
        is_error = False
    else:
        output = "query: semantic search preflight\\n1. README.md:1-3  a hit"
        is_error = False
    if os.environ.get("FAKE_DOC_SEARCH_NO_CALL"):
        events = []
    else:
        events.append(
            dict(type="tool_call_result", callId="p1", output=output, isError=is_error)
        )
    events += [
        dict(type="text_message_start", messageId="p1"),
        dict(type="text_message_content", messageId="p1", text="DONE"),
        dict(type="text_message_end", messageId="p1"),
        dict(type="run_finished", stopReason="stop"),
    ]
    for event in events:
        print(json.dumps(event))
    sys.exit(0)

questions = json.loads(Path(os.environ["FAKE_DOC_QUESTIONS"]).read_text())["questions"]
entry = next((question for question in questions if question["question"] in prompt), None)
mode = os.environ.get("FAKE_DOC_MODE", "right")
answer = ""
if entry is not None:
    if mode == "right":
        answer = entry["file"] + "\\n" + entry["section"]
    elif mode == "partial":
        answer = entry["file"]

cost = float(os.environ.get("FAKE_DOC_COST", "0.01"))
print(json.dumps(dict(type="usage_updated", modelId="fake/chat", costUsd=cost,
                      usage=dict(inputTokenCount=100, outputTokenCount=10))))
# A home alone is not the tool: a class arm's home sets a prompt class and names no tool, so the
# search call follows the composed tool set, exactly as the product would offer it.
if "semantic_search" in composed_tools(sys.argv[1:]):
    print(json.dumps(dict(type="tool_call_start", toolName="semantic_search")))
print(json.dumps(dict(type="text_message_start", messageId="m1")))
print(json.dumps(dict(type="text_message_content", messageId="m1", text=answer)))
print(json.dumps(dict(type="text_message_end", messageId="m1")))
print(json.dumps(dict(type="run_finished", stopReason="stop")))
'''


def headings(path: Path) -> list[str]:
    found = []
    fence = None
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if stripped[:3] in ("```", "~~~"):
            fence = None if fence == stripped[:3] else (fence or stripped[:3])
            continue
        if fence:
            continue
        match = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if match:
            found.append(match.group(2))
    return found


def three_arms() -> list[dict]:
    return [
        {
            "arm": "tool-off",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "off",
        },
        {
            "arm": "tool-on",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "on",
            "embeddings": {"id": EMBEDDINGS, "credential": "EMBED_KEY"},
        },
        {
            "arm": "tool-on-hint",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "on",
            "embeddings": {"id": EMBEDDINGS, "credential": "EMBED_KEY"},
            "hint": HINT,
        },
    ]


def four_arms() -> list[dict]:
    """The three arms plus the grep-hint control, in the committed order."""
    off, on, on_hint = three_arms()
    return [
        off,
        {
            "arm": "tool-off-grep-hint",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "off",
            "hint": GREP_HINT,
        },
        on,
        on_hint,
    ]


def five_arms() -> list[dict]:
    """The four arms plus the small-class arm, in the committed order."""
    off, grep_hint, on, on_hint = four_arms()
    return [
        off,
        grep_hint,
        {
            "arm": "tool-off-small-class",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "off",
            "promptClass": SMALL_CLASS,
        },
        on,
        on_hint,
    ]


def overlay_pair() -> list[dict]:
    """The `-p` gate's pair: the base arm with no home and the overlay arm with the row."""
    return [
        {
            "arm": "base",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "off",
        },
        {
            "arm": "overlay",
            "tier": "budget",
            "id": MODEL,
            "credential": "CHAT_KEY",
            "semanticSearch": "off",
            "printOverlay": True,
        },
    ]


def definition(arms: list[dict] | None = None, cap: float = 2.0) -> dict:
    return {
        "schemaVersion": 1,
        "questionSet": "eval/doc-search/questions.json",
        "answerInstruction": "Answer with the repository-relative file and the section heading.",
        "limits": {"maxCostUsd": cap},
        "questionTimeoutSeconds": 60,
        "models": arms or three_arms_default(),
    }


def three_arms_default() -> list[dict]:
    return three_arms()


class DocSearchQuestionSetTests(unittest.TestCase):
    """The committed set: size, ids, and that every answer location exists."""

    def setUp(self) -> None:
        self.questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))["questions"]

    def test_the_set_has_the_cards_size_and_unique_ids(self):
        self.assertGreaterEqual(len(self.questions), 20)
        self.assertLessEqual(len(self.questions), 30)
        ids = [question["id"] for question in self.questions]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_question_names_a_file_and_section_that_exist(self):
        for question in self.questions:
            with self.subTest(question=question["id"]):
                path = REPOSITORY / question["file"]
                self.assertTrue(path.is_file(), f"{question['file']} does not exist")
                self.assertIn(question["section"], headings(path))

    def test_questions_are_phrased_differently_from_their_headings(self):
        for question in self.questions:
            with self.subTest(question=question["id"]):
                self.assertNotEqual(
                    question["question"].strip().lower(), question["section"].strip().lower()
                )
                self.assertNotIn(question["section"].lower(), question["question"].lower())

    def test_the_loader_refuses_a_question_that_copies_its_heading(self):
        document = {
            "questions": [
                {
                    "id": "copied",
                    "file": "adr/0003-loop-own-vs-maf-harness.md",
                    "section": "Decision",
                    "question": "What is the Decision here?",
                }
            ]
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "questions.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            with self.assertRaises(ValueError) as raised:
                doc_search.load_questions({"questionSet": "unused"}, path)
        self.assertIn("repeats its section heading", str(raised.exception))

    def test_the_answers_live_in_specs_adrs_and_docs(self):
        roots = {question["file"].split("/", 1)[0] for question in self.questions}
        self.assertEqual(roots, {"openspec", "adr", "docs"})


class DocSearchDefinitionTests(unittest.TestCase):
    def load(self, document: dict) -> dict:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            return doc_search.load_definition(path)

    def assert_refused(self, document: dict, expected: str) -> None:
        with self.assertRaises(ValueError) as raised:
            self.load(document)
        self.assertIn(expected, str(raised.exception))

    def test_the_committed_definition_names_the_five_arms_and_the_cap(self):
        loaded = doc_search.load_definition(DEFINITION)
        by_arm = {model["arm"]: model for model in loaded["models"]}
        self.assertEqual(
            sorted(by_arm),
            [
                "tool-off",
                "tool-off-grep-hint",
                "tool-off-small-class",
                "tool-on",
                "tool-on-hint",
            ],
        )
        self.assertEqual({model["id"] for model in loaded["models"]}, {MODEL})
        self.assertEqual(by_arm["tool-off"]["semanticSearch"], "off")
        self.assertNotIn("embeddings", by_arm["tool-off"])
        self.assertNotIn("hint", by_arm["tool-off"])
        self.assertEqual(by_arm["tool-off-grep-hint"]["semanticSearch"], "off")
        self.assertNotIn("embeddings", by_arm["tool-off-grep-hint"])
        self.assertEqual(
            doc_search.hint_locator(by_arm["tool-off-grep-hint"]["hint"]), "grep"
        )
        self.assertNotIn("semantic_search", by_arm["tool-off-grep-hint"]["hint"])
        self.assertEqual(by_arm["tool-off-small-class"]["semanticSearch"], "off")
        self.assertEqual(by_arm["tool-off-small-class"]["promptClass"], SMALL_CLASS)
        self.assertNotIn("embeddings", by_arm["tool-off-small-class"])
        self.assertNotIn("hint", by_arm["tool-off-small-class"])
        self.assertEqual(by_arm["tool-on"]["embeddings"]["id"], EMBEDDINGS)
        self.assertEqual(by_arm["tool-on-hint"]["embeddings"]["id"], EMBEDDINGS)
        self.assertEqual(
            doc_search.hint_locator(by_arm["tool-on-hint"]["hint"]), "semantic_search"
        )
        self.assertNotIn("hint", by_arm["tool-on"])
        self.assertEqual(loaded["limits"]["maxCostUsd"], 2.0)

    def test_the_five_arm_definition_carries_the_class_only_on_the_class_arm(self):
        loaded = self.load(definition(five_arms()))
        by_arm = {model["arm"]: model for model in loaded["models"]}

        self.assertEqual(by_arm["tool-off-small-class"]["promptClass"], SMALL_CLASS)
        for arm in ("tool-off", "tool-off-grep-hint", "tool-on", "tool-on-hint"):
            self.assertNotIn("promptClass", by_arm[arm])

    def test_a_class_arm_without_a_class_is_refused(self):
        broken = five_arms()
        broken[2].pop("promptClass")
        self.assert_refused(definition(broken), "must name its promptClass")

    def test_a_class_outside_the_three_is_refused(self):
        broken = five_arms()
        broken[2]["promptClass"] = "tiny"
        self.assert_refused(definition(broken), "must name its promptClass")

    def test_a_prompt_class_on_an_arm_without_one_is_refused(self):
        broken = five_arms()
        broken[0]["promptClass"] = SMALL_CLASS
        self.assert_refused(definition(broken), "is not a class arm")

    def test_the_three_arm_definition_still_validates_unchanged(self):
        loaded = self.load(definition(three_arms()))

        self.assertEqual(
            [model["arm"] for model in loaded["models"]],
            ["tool-off", "tool-on", "tool-on-hint"],
        )

    def test_a_hint_on_an_off_arm_is_accepted_and_records_its_locator(self):
        loaded = self.load(definition(four_arms()))
        by_arm = {model["arm"]: model for model in loaded["models"]}

        self.assertEqual(by_arm["tool-off-grep-hint"]["hint"], GREP_HINT)
        self.assertEqual(doc_search.hint_locator(GREP_HINT), "grep")

    def test_the_committed_on_arms_bind_the_openrouter_route(self):
        loaded = doc_search.load_definition(DEFINITION)
        by_arm = {model["arm"]: model for model in loaded["models"]}
        for arm in ("tool-on", "tool-on-hint"):
            self.assertEqual(
                by_arm[arm]["embeddings"],
                {"id": EMBEDDINGS, "credential": "OPENROUTER_API_KEY"},
            )
        home = semantic_search_home_files(by_arm["tool-on"])
        entry = home["providers.json"]["providers"][0]
        self.assertEqual(entry["kind"], "openrouter")
        self.assertEqual(entry["credentialReference"], "env:OPENROUTER_API_KEY")
        self.assertEqual(entry["headers"]["X-Title"], "Lunate")
        self.assertEqual(
            "https://openrouter.ai/api/v1", entry["baseUrls"]["openai-chat"]
        )
        self.assertEqual(
            "https://openrouter.ai/api/v1/systemone", entry["baseUrls"]["systemone"]
        )
        overlay = home["models.json"]["models"][0]
        self.assertEqual(
            "openrouter/openai/text-embedding-3-small", overlay["id"]
        )
        self.assertEqual("openai-chat", overlay["apiFamily"])

    def test_a_missing_arm_is_refused(self):
        self.assert_refused(definition(three_arms()[:2]), "must name the arms")

    def test_an_on_arm_without_an_embeddings_model_is_refused(self):
        broken = three_arms()
        del broken[1]["embeddings"]
        self.assert_refused(definition(broken), "names no embeddings model")

    def test_an_off_arm_with_an_embeddings_model_is_refused(self):
        broken = three_arms()
        broken[0]["embeddings"] = {"id": EMBEDDINGS, "credential": "EMBED_KEY"}
        self.assert_refused(definition(broken), "is off but names an embeddings model")

    def test_no_positive_cap_is_refused(self):
        self.assert_refused(definition(cap=0), "positive maxCostUsd")

    def test_a_hint_arm_without_hint_text_is_refused(self):
        broken = three_arms()
        del broken[2]["hint"]
        self.assert_refused(definition(broken), "must carry its hint text")

    def test_an_off_arm_with_a_semantic_hint_is_refused(self):
        broken = four_arms()
        broken[1]["hint"] = HINT
        self.assert_refused(
            definition(broken), "is off, so its hint cannot point at semantic_search"
        )

    def test_a_hint_that_names_no_locator_is_refused(self):
        broken = four_arms()
        broken[1]["hint"] = "Read the file that answers the question before answering."
        self.assert_refused(definition(broken), "names no locator")

    def test_a_semantic_hint_that_names_no_locator_is_refused(self):
        broken = four_arms()
        broken[3]["hint"] = "Read the file that answers the question before answering."
        self.assert_refused(definition(broken), "names no locator")

    def test_a_hint_that_names_two_locators_is_refused(self):
        broken = four_arms()
        broken[3]["hint"] = "Locate the file with grep or semantic_search before answering."
        self.assert_refused(definition(broken), "names two locators")

    def test_a_semantic_hint_arm_naming_grep_is_refused(self):
        broken = four_arms()
        broken[3]["hint"] = GREP_HINT
        self.assert_refused(definition(broken), "its hint must name semantic_search")

    def test_a_hint_on_an_arm_without_one_is_refused(self):
        broken = four_arms()
        broken[2]["hint"] = GREP_HINT
        self.assert_refused(definition(broken), "is not a hint arm")

    def test_an_arm_outside_the_four_is_refused(self):
        broken = four_arms()
        broken.append(
            {
                "arm": "tool-on-grep-hint",
                "tier": "budget",
                "id": MODEL,
                "credential": "CHAT_KEY",
                "semanticSearch": "on",
                "embeddings": {"id": EMBEDDINGS, "credential": "EMBED_KEY"},
                "hint": GREP_HINT,
            }
        )
        self.assert_refused(definition(broken), "may name only the arms")

    def test_the_print_overlay_pair_validates_and_its_overlay_home_is_the_row(self):
        loaded = self.load(definition(overlay_pair()))
        by_arm = {model["arm"]: model for model in loaded["models"]}

        self.assertEqual(sorted(by_arm), ["base", "overlay"])
        self.assertNotIn("printOverlay", by_arm["base"])
        self.assertTrue(by_arm["overlay"]["printOverlay"])
        self.assertIsNone(doc_search.arm_home_files(by_arm["base"]))
        self.assertEqual(
            {"settings.json": {"schemaVersion": 2, "printOverlay": True}},
            doc_search.arm_home_files(by_arm["overlay"]),
        )

    def test_the_pair_still_refuses_an_unknown_arm_id(self):
        broken = overlay_pair()
        broken.append(
            {
                "arm": "overlay-high",
                "tier": "budget",
                "id": MODEL,
                "credential": "CHAT_KEY",
                "semanticSearch": "off",
            }
        )
        self.assert_refused(definition(broken), "may name only the arms")

    def test_a_pair_without_its_base_is_refused(self):
        self.assert_refused(
            definition(overlay_pair()[1:]), "must name the arms base and overlay"
        )

    def test_a_pair_mixed_with_the_semantic_arms_is_refused(self):
        mixed = [*five_arms(), *overlay_pair()]
        self.assert_refused(
            definition(mixed), "names only the arms base and overlay"
        )

    def test_the_overlay_row_on_a_semantic_arm_is_refused(self):
        broken = five_arms()
        broken[0]["printOverlay"] = True
        self.assert_refused(definition(broken), "use the base and overlay pair")

    def test_the_base_arm_cannot_turn_the_row_on(self):
        broken = overlay_pair()
        broken[0]["printOverlay"] = True
        self.assert_refused(definition(broken), "only the overlay arm turns the row on")

    def test_a_non_boolean_print_overlay_is_refused(self):
        broken = overlay_pair()
        broken[1]["printOverlay"] = "yes"
        self.assert_refused(definition(broken), "use true or false")

    def test_an_overlay_arm_carries_no_hint_class_or_embeddings(self):
        for field, value in (
            ("hint", GREP_HINT),
            ("promptClass", SMALL_CLASS),
            ("embeddings", {"id": EMBEDDINGS, "credential": "EMBED_KEY"}),
        ):
            broken = overlay_pair()
            broken[1][field] = value
            self.assert_refused(definition(broken), "print-overlay arm and cannot name")

    def test_the_two_model_gate_is_two_one_model_definitions(self):
        frontier = "opencode-go/frontier"
        frontier_pair = overlay_pair()
        for arm in frontier_pair:
            arm["id"] = frontier
        budget_pair = overlay_pair()

        self.assertEqual(
            [model["id"] for model in self.load(definition(frontier_pair))["models"]],
            [frontier, frontier],
        )
        self.assertEqual(
            [model["id"] for model in self.load(definition(budget_pair))["models"]],
            [MODEL, MODEL],
        )

        mixed = overlay_pair()
        mixed[1]["id"] = frontier
        self.assert_refused(
            definition(mixed), "a paired set on two models is two definitions"
        )


class DocSearchHarnessTests(unittest.TestCase):
    """The arm runs, with a fake Lunate writing print-mode's JSON lines."""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.fake = self.root / "lunate"
        self.fake.write_text(FAKE_LUNATE.format(python=sys.executable), encoding="utf-8")
        self.fake.chmod(0o755)
        self.questions = {
            "schemaVersion": 1,
            "questions": [
                {
                    "id": "first",
                    "file": "docs/dev/architecture.md",
                    "section": "The event path",
                    "question": "How does an event reach the terminal?",
                },
                {
                    "id": "second",
                    "file": "adr/0003-loop-own-vs-maf-harness.md",
                    "section": "Why the tool loop must be ours",
                    "question": "Why is the tool loop ours?",
                },
            ],
        }
        self.questions_path = self.root / "questions.json"
        self.questions_path.write_text(json.dumps(self.questions), encoding="utf-8")
        self.config_path = self.root / "run.json"
        self.config_path.write_text(json.dumps(definition()), encoding="utf-8")

    def tearDown(self) -> None:
        self.directory.cleanup()

    def execute(self, **overrides: object) -> tuple[int, Path]:
        work_dir = self.root / "runs"
        run_dir = work_dir / "test-run"
        environment = {
            "CHAT_KEY": "chat-secret",
            "EMBED_KEY": "embed-secret",
            "FAKE_DOC_QUESTIONS": str(self.questions_path),
            "FAKE_DOC_LOG": str(self.root),
        }
        environment.update(overrides)
        with (
            patch.dict(os.environ, environment, clear=False),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            code = doc_search.main(
                [
                    "--config",
                    str(self.config_path),
                    "--questions",
                    str(self.questions_path),
                    "--lunate-bin",
                    str(self.fake),
                    "--work-dir",
                    str(work_dir),
                    "--run-id",
                    "test-run",
                ]
            )
        return code, run_dir

    def calls(self) -> list[dict]:
        path = self.root / "calls.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def summary(self, run_dir: Path) -> dict:
        return json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))

    def test_the_three_arms_differ_only_in_the_home_and_the_hint(self):
        code, run_dir = self.execute()

        self.assertEqual(code, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 12)
        questions = [call for call in calls if "--no-session" not in call["argv"]]
        preflights = [call for call in calls if "--no-session" in call["argv"]]
        self.assertEqual(len(questions), 6)
        self.assertEqual(len(preflights), 6)
        self.assertTrue(all("--no-session" in call["argv"] for call in preflights))
        with_home = [call for call in calls if call["home"]]
        self.assertEqual(len(with_home), 10)
        self.assertEqual(len([call for call in calls if not call["home"]]), 2)
        hinted = [call for call in calls if HINT in call["prompt"]]
        self.assertEqual(len(hinted), 2)
        self.assertTrue(all(call["home"].endswith("tool-on-hint") for call in hinted))

        for call in calls:
            self.assertIn("--model", call["argv"])
            self.assertEqual(call["argv"][call["argv"].index("--model") + 1], MODEL)

        summary = self.summary(run_dir)
        self.assertEqual(summary["total"], 2)
        self.assertEqual(summary["maxCostUsd"], 2.0)
        by_arm = {arm["armId"]: arm for arm in summary["arms"]}
        self.assertEqual(by_arm["tool-off"]["semanticSearchCalls"], 0)
        self.assertEqual(by_arm["tool-on"]["semanticSearchCalls"], 2)
        self.assertEqual(by_arm["tool-on-hint"]["semanticSearchCalls"], 2)
        self.assertEqual(by_arm["tool-off"]["resolved"], 2)
        self.assertEqual(by_arm["tool-off"]["steps"], 2)
        self.assertEqual(by_arm["tool-off"]["inputTokens"], 200)
        self.assertEqual(by_arm["tool-off"]["outputTokens"], 20)
        self.assertEqual(by_arm["tool-off"]["spendUsd"], 0.02)
        self.assertEqual(by_arm["tool-off"]["costPerResolvedUsd"], 0.01)
        self.assertIn("definition", summary)
        self.assertEqual(
            [model["arm"] for model in summary["definition"]["models"]],
            ["tool-off", "tool-on", "tool-on-hint"],
        )

    def test_the_grep_hint_arm_runs_off_with_its_hint_and_no_preflight(self):
        self.config_path.write_text(json.dumps(definition(four_arms())), encoding="utf-8")

        code, run_dir = self.execute()

        self.assertEqual(code, 0)
        calls = self.calls()
        # Four arms over two questions, and three probes for each of the two on arms.
        self.assertEqual(len(calls), 14)
        questions = [call for call in calls if "--no-session" not in call["argv"]]
        self.assertEqual(len(questions), 8)
        grep_arm = [call for call in questions if GREP_HINT in call["prompt"]]
        self.assertEqual(len(grep_arm), 2)
        # The off arm carries no prepared home, and so no preflight of its own.
        self.assertTrue(all(call["home"] == "" for call in grep_arm))
        for call in grep_arm:
            self.assertEqual(call["argv"][call["argv"].index("--model") + 1], MODEL)
        self.assertEqual(len(self.search_probes()), 2)

        summary = self.summary(run_dir)
        by_arm = {arm["armId"]: arm for arm in summary["arms"]}
        self.assertEqual(
            list(by_arm),
            ["tool-off", "tool-off-grep-hint", "tool-on", "tool-on-hint"],
        )
        grep = by_arm["tool-off-grep-hint"]
        self.assertEqual(grep["semanticSearch"], "off")
        self.assertEqual(grep["hint"], GREP_HINT)
        self.assertEqual(grep["hintLocator"], "grep")
        self.assertEqual(grep["resolved"], 2)
        self.assertEqual(grep["semanticSearchCalls"], 0)
        self.assertEqual(by_arm["tool-on-hint"]["hintLocator"], "semantic_search")
        self.assertIsNone(by_arm["tool-off"]["hintLocator"])
        for arm in summary["arms"]:
            for row in arm["instances"]:
                self.assertEqual(row["hint"], arm["hint"])
                self.assertEqual(row["hintLocator"], arm["hintLocator"])
        rendered = (run_dir / "summary.md").read_text(encoding="utf-8")
        self.assertIn("| Hint |", rendered)
        self.assertIn("| `tool-off-grep-hint` | `" + MODEL + "` | off | grep |", rendered)

    def test_the_class_arm_runs_the_small_class_with_no_hint_and_no_preflight(self):
        self.config_path.write_text(json.dumps(definition(five_arms())), encoding="utf-8")

        code, run_dir = self.execute()

        self.assertEqual(code, 0)
        calls = self.calls()
        # Five arms over two questions, and three probes for each of the two on arms.
        self.assertEqual(len(calls), 16)
        questions = [call for call in calls if "--no-session" not in call["argv"]]
        self.assertEqual(len(questions), 10)
        class_calls = [
            call
            for call in questions
            if call["home"].endswith("tool-off-small-class")
        ]
        self.assertEqual(len(class_calls), 2)
        # The instruction is the product's, not the harness's: the question carries no hint.
        for call in class_calls:
            self.assertNotIn(GREP_HINT, call["prompt"])
            self.assertNotIn(HINT, call["prompt"])
            # The home's chat usage is the model selection, so the arm passes no --model: the
            # class reaches the prompt through the profile the home configures.
            self.assertNotIn("--model", call["argv"])
        home = json.loads(
            (Path(class_calls[0]["home"]) / "settings.json").read_text(encoding="utf-8")
        )
        profile = home["profiles"][home["usages"]["chat"]]
        self.assertEqual(profile["promptClass"], SMALL_CLASS)
        self.assertEqual(profile["model"], MODEL)
        self.assertNotIn("tools", home)
        self.assertNotIn("embeddings", home["usages"])
        self.assertEqual(len(self.search_probes()), 2)

        summary = self.summary(run_dir)
        by_arm = {arm["armId"]: arm for arm in summary["arms"]}
        small = by_arm["tool-off-small-class"]
        self.assertEqual(small["semanticSearch"], "off")
        self.assertEqual(small["promptClass"], SMALL_CLASS)
        self.assertIsNone(small["hint"])
        self.assertIsNone(small["hintLocator"])
        self.assertEqual(small["semanticSearchCalls"], 0)
        self.assertIsNone(by_arm["tool-off"]["promptClass"])
        for arm in summary["arms"]:
            for row in arm["instances"]:
                self.assertEqual(row["promptClass"], arm["promptClass"])
        rendered = (run_dir / "summary.md").read_text(encoding="utf-8")
        self.assertIn("| Class |", rendered)
        self.assertIn("| none | small |", rendered)

    def test_the_print_overlay_pair_runs_the_row_with_no_preflight(self):
        self.config_path.write_text(json.dumps(definition(overlay_pair())), encoding="utf-8")

        code, run_dir = self.execute()

        self.assertEqual(code, 0)
        calls = self.calls()
        # Two arms over two questions, and no probe: neither arm offers semantic_search.
        self.assertEqual(len(calls), 4)
        self.assertTrue(all("--no-session" not in call["argv"] for call in calls))
        base_calls = [call for call in calls if not call["home"]]
        overlay_calls = [call for call in calls if call["home"].endswith("overlay")]
        self.assertEqual(len(base_calls), 2)
        self.assertEqual(len(overlay_calls), 2)
        for call in calls:
            self.assertEqual(call["argv"][call["argv"].index("--model") + 1], MODEL)
        home = json.loads(
            (Path(overlay_calls[0]["home"]) / "settings.json").read_text(encoding="utf-8")
        )
        self.assertEqual({"schemaVersion": 2, "printOverlay": True}, home)

        summary = self.summary(run_dir)
        by_arm = {arm["armId"]: arm for arm in summary["arms"]}
        self.assertFalse(by_arm["base"]["printOverlay"])
        self.assertTrue(by_arm["overlay"]["printOverlay"])
        self.assertEqual(by_arm["overlay"]["semanticSearchCalls"], 0)
        self.assertEqual(by_arm["overlay"]["resolved"], 2)
        for arm in summary["arms"]:
            for row in arm["instances"]:
                self.assertEqual(row["printOverlay"], arm["printOverlay"])
        rendered = (run_dir / "summary.md").read_text(encoding="utf-8")
        self.assertIn("| Overlay |", rendered)
        self.assertIn("| `overlay` | `" + MODEL + "` | off | none | default | on |", rendered)

    def test_every_question_passes_the_arms_declared_chat_model(self):
        other = "opencode-go/other-budget-model"
        arms = three_arms()
        for arm in arms:
            arm["id"] = other
        self.config_path.write_text(json.dumps(definition(arms)), encoding="utf-8")

        code, _ = self.execute()

        self.assertEqual(code, 0)
        calls = self.calls()
        self.assertEqual(len(calls), 12)
        for call in calls:
            self.assertIn("--model", call["argv"])
            self.assertEqual(call["argv"][call["argv"].index("--model") + 1], other)

    def test_a_found_file_without_the_section_is_unresolved(self):
        code, run_dir = self.execute(FAKE_DOC_MODE="partial")

        self.assertEqual(code, 0)
        summary = self.summary(run_dir)
        for arm in summary["arms"]:
            for row in arm["instances"]:
                self.assertTrue(row["fileFound"])
                self.assertFalse(row["sectionFound"])
                self.assertFalse(row["resolved"])
            self.assertEqual(arm["resolved"], 0)
            self.assertIsNone(arm["costPerResolvedUsd"])

    def test_the_cap_stops_the_run_and_reports_the_spend(self):
        self.config_path.write_text(json.dumps(definition(cap=0.01)), encoding="utf-8")
        code, run_dir = self.execute(FAKE_DOC_COST="0.01")

        self.assertEqual(code, 0)
        summary = self.summary(run_dir)
        rows = [row for arm in summary["arms"] for row in arm["instances"]]
        self.assertEqual(len(rows), 1)
        self.assertTrue(summary["capReached"])
        self.assertEqual(summary["totalSpendUsd"], 0.01)

    def test_the_preflights_compose_the_home_tool_set_without_forcing_the_tool(self):
        code, _ = self.execute()

        self.assertEqual(code, 0)
        preflights = [call for call in self.calls() if "--no-session" in call["argv"]]
        self.assertEqual(len(preflights), 6)
        for call in preflights:
            argv = call["argv"]
            self.assertNotIn("--extra-tools", argv)
            self.assertNotIn("--no-tools", argv)
            filters = [argv[index + 1] for index, value in enumerate(argv) if value == "--tools"]
            # Only the tool-list probe narrows the registry, and only to an unknown name so the
            # product prints the list it composed from the home; the search probe selects nothing.
            self.assertLessEqual(len(filters), 1, argv)
            for name in filters:
                self.assertEqual("__semantic_search_preflight_probe__", name)

    def test_a_home_that_does_not_declare_the_tool_fails_before_the_first_question(self):
        def home_without_the_tool(model, presets=None):
            files = semantic_search_home_files(model, presets)
            files["settings.json"]["tools"] = {"extra": []}
            return files

        stderr = io.StringIO()
        with (
            patch.object(doc_search, "semantic_search_home_files", home_without_the_tool),
            contextlib.redirect_stderr(stderr),
        ):
            code, run_dir = self.execute()

        self.assertEqual(code, 1)
        self.assertIn("not in the first session's tool list", stderr.getvalue())
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())

    def test_a_refused_on_arm_fails_before_the_first_question(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code, run_dir = self.execute(FAKE_DOC_PREFLIGHT_REFUSAL="1")

        self.assertEqual(code, 1)
        self.assertIn("did not bind the embeddings profile", stderr.getvalue())
        self.assertIn("tools.extra", stderr.getvalue())
        calls = self.calls()
        self.assertTrue(calls)
        self.assertTrue(all("--json" not in call["argv"] for call in calls))
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())

    def test_a_tool_list_without_semantic_search_fails_before_the_first_question(self):
        code, run_dir = self.execute(FAKE_DOC_TOOLS="read, write")

        self.assertEqual(code, 1)
        self.assertTrue(
            all("--json" not in call["argv"] for call in self.calls())
        )
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())

    def search_probes(self) -> list[dict]:
        return [
            call
            for call in self.calls()
            if "--no-session" in call["argv"] and "--json" in call["argv"]
        ]

    def attempts(self, run_dir: Path, arm: str = "tool-on") -> list[dict]:
        path = run_dir / "preflight" / arm / "search-attempts.json"
        return json.loads(path.read_text(encoding="utf-8"))

    @contextlib.contextmanager
    def counting_sleep(self):
        """Count only the harness's backoff, never the stdlib's own ``time.sleep``."""
        with patch.object(doc_search, "time") as clock:
            yield clock.sleep

    def test_counting_sleep_leaves_the_stdlibs_own_sleep_alone(self):
        with self.counting_sleep() as sleep:
            time.sleep(0)
            self.assertEqual(sleep.call_count, 0)

    def test_a_transport_failure_is_retried_once_and_both_attempts_are_recorded(self):
        stderr = io.StringIO()
        with (
            self.counting_sleep() as sleep,
            contextlib.redirect_stderr(stderr),
        ):
            code, run_dir = self.execute(FAKE_DOC_SEARCH_TRANSPORT="once")

        self.assertEqual(code, 0)
        # One retry per on arm, each after the short backoff.
        self.assertEqual(sleep.call_count, 2)
        for slept in sleep.call_args_list:
            self.assertEqual(slept.args, (doc_search.SEARCH_PREFLIGHT_BACKOFF_SECONDS,))
        self.assertEqual(len(self.search_probes()), 4)
        self.assertIn("retry", stderr.getvalue())
        # One line per retried arm, and the arm continues onto its questions rather than stopping.
        self.assertEqual(stderr.getvalue().count("after a transport retry"), 2)
        self.assertEqual(self.summary(run_dir)["total"], 2)
        self.assertTrue((run_dir / "questions" / "tool-on").is_dir())
        for arm in ("tool-on", "tool-on-hint"):
            attempts = self.attempts(run_dir, arm)
            self.assertEqual([entry["outcome"] for entry in attempts], ["failed", "passed"])
            self.assertTrue(attempts[0]["transport"])
            self.assertIn("An error occurred while sending the request", attempts[0]["reason"])
            self.assertEqual(
                attempts[0]["backoffSeconds"], doc_search.SEARCH_PREFLIGHT_BACKOFF_SECONDS
            )
            self.assertFalse(attempts[1]["transport"])
            self.assertNotIn("backoffSeconds", attempts[1])
            preflight = run_dir / "preflight" / arm
            self.assertTrue((preflight / "search-attempt-1.jsonl").is_file())
            self.assertTrue((preflight / "search-attempt-2.jsonl").is_file())
            self.assertIn('"isError": true', (preflight / "search-attempt-1.jsonl").read_text())
            self.assertIn("README.md:1-3", (preflight / "search.jsonl").read_text())
            # Each attempt keeps its own log, and the pair beside the attempts is the decisive one.
            self.assertIn(
                "failed on the transport",
                (preflight / "search-attempt-1.log").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                (preflight / "search.jsonl").read_text(encoding="utf-8"),
                (preflight / "search-attempt-2.jsonl").read_text(encoding="utf-8"),
            )
            self.assertEqual(
                (preflight / "search.log").read_text(encoding="utf-8"),
                (preflight / "search-attempt-2.log").read_text(encoding="utf-8"),
            )

    def test_a_transport_failure_on_both_attempts_stops_with_both_attempts(self):
        stderr = io.StringIO()
        with (
            self.counting_sleep() as sleep,
            contextlib.redirect_stderr(stderr),
        ):
            code, run_dir = self.execute(FAKE_DOC_SEARCH_TRANSPORT="always")

        self.assertEqual(code, 1)
        self.assertEqual(sleep.call_count, 1)
        text = stderr.getvalue()
        self.assertIn("arm 'tool-on'", text)
        self.assertIn("attempt 1 of 2", text)
        self.assertIn("attempt 2 of 2", text)
        self.assertIn("An error occurred while sending the request", text)
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())
        attempts = self.attempts(run_dir)
        self.assertEqual(len(attempts), 2)
        self.assertTrue(all(entry["transport"] for entry in attempts))

    def test_a_chunk_limit_400_is_not_retried(self):
        message = (
            "semantic_search could not embed 'semantic search preflight' with the embeddings "
            "profile 'embeddings': HTTP 400 This model's maximum context length is 8192 tokens"
        )
        stderr = io.StringIO()
        with (
            self.counting_sleep() as sleep,
            contextlib.redirect_stderr(stderr),
        ):
            code, run_dir = self.execute(FAKE_DOC_SEARCH_ERROR=message)

        self.assertEqual(code, 1)
        self.assertEqual(sleep.call_count, 0)
        self.assertIn("attempt 1 of 2", stderr.getvalue())
        self.assertIn("maximum context length", stderr.getvalue())
        self.assertEqual(len(self.search_probes()), 1)
        attempts = self.attempts(run_dir)
        self.assertEqual(len(attempts), 1)
        self.assertFalse(attempts[0]["transport"])
        self.assertFalse(
            (run_dir / "preflight" / "tool-on" / "search-attempt-2.jsonl").exists()
        )

    def test_a_non_transport_failure_after_a_retry_stops_with_that_attempt(self):
        message = (
            "semantic_search could not embed 'semantic search preflight' with the embeddings "
            "profile 'embeddings': HTTP 400 This model's maximum context length is 8192 tokens"
        )
        stderr = io.StringIO()
        with (
            self.counting_sleep() as sleep,
            contextlib.redirect_stderr(stderr),
        ):
            code, run_dir = self.execute(
                FAKE_DOC_SEARCH_TRANSPORT="once", FAKE_DOC_SEARCH_ERROR=message
            )

        self.assertEqual(code, 1)
        self.assertEqual(sleep.call_count, 1)
        text = stderr.getvalue()
        self.assertIn("attempt 1 of 2", text)
        self.assertIn("attempt 2 of 2", text)
        self.assertIn("An error occurred while sending the request", text)
        self.assertIn("maximum context length", text)
        attempts = self.attempts(run_dir)
        self.assertEqual([entry["transport"] for entry in attempts], [True, False])
        self.assertFalse((run_dir / "questions").exists())

    def test_a_search_error_stops_the_run_with_its_own_message(self):
        message = (
            "semantic_search could not embed 'semantic search preflight' with the embeddings "
            "profile 'embeddings': HTTP 400 bad request"
        )
        stderr = io.StringIO()
        with (
            self.counting_sleep() as sleep,
            contextlib.redirect_stderr(stderr),
        ):
            code, run_dir = self.execute(FAKE_DOC_SEARCH_ERROR=message)

        self.assertEqual(code, 1)
        self.assertEqual(sleep.call_count, 0)
        self.assertIn("HTTP 400", stderr.getvalue())
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())

    def test_an_empty_search_result_fails_before_the_first_question(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code, run_dir = self.execute(FAKE_DOC_SEARCH_EMPTY="1")

        self.assertEqual(code, 1)
        self.assertIn("No indexed files match", stderr.getvalue())
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())

    def test_a_probe_that_never_calls_the_tool_fails_before_the_first_question(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code, run_dir = self.execute(FAKE_DOC_SEARCH_NO_CALL="1")

        self.assertEqual(code, 1)
        self.assertIn("did not call semantic_search", stderr.getvalue())
        self.assertFalse((run_dir / "summary.json").exists())
        self.assertFalse((run_dir / "questions").exists())

    def test_a_missing_credential_refuses_before_any_question(self):
        with (
            patch.dict(os.environ, {"CHAT_KEY": "chat-secret", "EMBED_KEY": ""}, clear=False),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code = doc_search.main(
                [
                    "--config",
                    str(self.config_path),
                    "--questions",
                    str(self.questions_path),
                    "--lunate-bin",
                    str(self.fake),
                    "--work-dir",
                    str(self.root / "runs"),
                    "--run-id",
                    "refused",
                ]
            )

        self.assertEqual(code, 2)
        self.assertFalse((self.root / "runs" / "refused").exists())
        self.assertFalse((self.root / "calls.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
