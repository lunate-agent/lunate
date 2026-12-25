# Doc-search — does `semantic_search` help on prose?

The code benchmark decides whether the optional `semantic_search` tool helps an agent find a
function; this eval asks the question the tool was built for: can an agent find a requirement, a
decision or a documented fact when the answer is prose in `openspec/specs/`, `adr/` or `docs/`?

The question set is fixed, the arms are fixed, and a run's summary carries both, so a number
can always be read against the configuration that produced it.

## The question set

[`eval/doc-search/questions.json`](../../../eval/doc-search/questions.json) holds 25 questions
across the three documentation homes. Every entry names the repository-relative file and the heading
of the section that answers it, and every question is phrased differently from that heading — a
question that copies its section's words would measure substring search, not semantic search. A
test asserts the set's size, its unique ids, that every named file exists, that every named heading
exists in that file, and that no question contains its heading verbatim.

Questions are answered with the file path and the section heading, so the harness scores the
user-visible outcome rather than the trajectory: an arm is resolved on a question only when the
final answer names both. How the file was found — `grep`, `read` or `semantic_search` — is not
scored directly; the `semantic_search` call count is measured beside it.

## The five arms

[`eval/doc-search/run.json`](../../../eval/doc-search/run.json) names the budget model and the arms
as data:

| Arm | `semantic_search` | Hint names | Difference |
| --- | --- | --- | --- |
| `tool-off` | off | — | No prepared `LUNATE_HOME`; the product as it ships. |
| `tool-off-grep-hint` | off | `grep` | The same configuration, plus a prompt hint to locate the answer with `grep`/`find` first. |
| `tool-off-small-class` | off | — | The same configuration, plus a prepared home that sets the chat profile's `promptClass` to `small`, so the product composes its own small-class overlay (the locator line) and nothing is added to the question. |
| `tool-on` | on | — | A prepared home whose `tools.extra` names the tool and whose `usages.embeddings` binds `openrouter/openai/text-embedding-3-small`. |
| `tool-on-hint` | on | `semantic_search` | The same home, plus a prompt hint to locate the answer with `semantic_search` first. |

The grep-hint arm is the control that makes the hinted arm's result attributable: it carries the
same kind of instruction as `tool-on-hint` — locate the relevant file first, then read it — but it
points at the locators every arm already has, so a `tool-on-hint` win over `tool-off` is only the
tool's when it also beats `tool-off-grep-hint`. A definition may omit it; `tool-off`, `tool-on` and
`tool-on-hint` are required, and no other arm id is accepted.

The small-class arm answers a different question: whether the same instruction carries its gain from
the **product's** prompt instead of from a per-run hint. It is the only arm that carries a
`promptClass`, its prepared home names that class and no tool, and it runs with no hint text at all.
Read it against `tool-off` (the base prompt) for the gain, and beside `tool-off-grep-hint` (the same
instruction in the question) to see whether the prompt-carried line holds it. A class arm without its
class, a class outside `frontier`/`standard`/`small`, and a `promptClass` on any other arm are
definition errors.

A hint is judged by what it points at, not by the arm's tool state. A hint must name exactly one
locator: `semantic_search`, or `grep`/`find`. An off arm may carry a grep hint, because those tools
are always available to it; an off arm may not carry a hint that points at `semantic_search`,
because the arm does not offer the tool; and an arm whose role carries no hint may not add one. A
hint that names neither locator, or both, is a definition error, and the loader stops before the
first question naming the arm. The summary records the locator each arm's hint names — beside the
arm and in every question row — so the per-question flips off → grep-hint → semantic-hint read from
one summary.

## The `-p` print-overlay pair

ADR-0048 decision 6 gates the `-p` mode overlay against the base it composes on. The doc-search half
expresses that pair as a second definition kind: two arms named `base` and `overlay`. `base` runs
with no prepared home; `overlay` runs with a home whose only settings file is
`{"schemaVersion": 2, "printOverlay": true}` — the same home the SWE-bench twin's
`print_overlay_home_files` writes. Both arms name `semanticSearch` off, carry no hint, prompt class
or embeddings model, pass the definition's chat model as `--model` (the home names no profile), and
run no preflight. Only the row differs, so a question the overlay arm resolves and base does not is
the overlay's gain, and one base resolves and overlay does not is its loss.

A definition is either the semantic comparison or the pair, never both. The loader refuses a pair
that names only one of its two arms, a mixed definition, `printOverlay: true` on `base` or on a
semantic arm, a non-boolean row, or an arm id outside the seven. A definition still names one chat
model and one credential, so the gate's four-arm/two-model set is two definitions, one per model;
run each with its own `--run-id`:

```json
"models": [
  {"arm": "base", "tier": "frontier", "id": "<chat-model>", "credential": "<KEY>",
   "semanticSearch": "off"},
  {"arm": "overlay", "tier": "frontier", "id": "<chat-model>", "credential": "<KEY>",
   "semanticSearch": "off", "printOverlay": true}
]
```

The summary records `printOverlay` per question and per arm and prints an `Overlay` column in both
tables, so one question's base and overlay rows read side by side.

The on arms bind `openrouter/openai/text-embedding-3-small` over OpenRouter — the route the #1028
code comparison used — so the two runs are comparable and no Google key is needed. The generated
provider entry takes every family URL from the repository preset, including `openai-chat` when the
preset's default URL lives in its `baseUrl` shorthand beside System One. Because the embedded
models.dev catalog does not list OpenRouter's embedding route, the home also carries a schema-2 user
`models.json` overlay under the OpenRouter provider; the product resolves the profile from those
three files exactly as it would from a user's own home.

All five arms run the same chat model (`opencode-go/deepseek-v4.1-flash`) and the same question
set; they differ only in the tool state and the hint. One cost cap, US$2.00, bounds the run. The
harness at [`scripts/eval/doc_search.py`](../../../scripts/eval/doc_search.py) passes each
arm's declared chat model as `--model`, refuses a definition with a missing required arm, an arm
outside the seven, a duplicate arm, an on arm without an embeddings model, an off arm with one, a
hint that names no single locator or one its arm does not offer, or no positive cap, and refuses to
start when a credential variable its arms name is not set.

Before any question runs, each on arm gets three probes with its prepared home. The binding probe
uses a short wall-clock limit and plain print: a home whose `usages.embeddings` cannot bind makes the
product refuse the startup (`semantic_search is enabled in 'tools.extra' but ...`, exit 2) rather
than run without the tool, and the probe reports that line. The refusal line, or a nonzero exit that
composed no session, stops the harness before the first question, naming the arm and the reason and
writing no question artifacts. The tool-list probe composes the same session and reads the product's
available tool names before any model call; `semantic_search` must be in that list. The search probe
runs through the JSON path and must make one real `semantic_search` call in this repository that
returns at least one hit. Neither probe passes a tool-selection flag: no `--tools` list and no
`--extra-tools`, because the launch flag replaces the home's `tools.extra` list, so both see the
prepared home's own composition — the one the questions run with. A home that binds embeddings but
does not enable the tool therefore fails the preflight. A missing tool, a call that never happens,
the tool's own error or an empty result stops the harness before the first question with that
message, except for a transport failure. When the search never reached the embeddings endpoint — the
product's `An error occurred while sending the request.`, a dropped or refused connection, a
name-resolution or TLS handshake failure, a client timeout — the harness runs that one probe once
more after a two-second backoff. A status failure, the startup refusal, a provider or model
rejection, an input-length or chunk-limit `HTTP 400`, a missing tool, a probe with no call and an
empty result are not retried, so a configuration defect still stops the run at once. Each attempt
writes `search-attempt-<n>.jsonl` and `.log` under the preflight directory; `search.jsonl` and
`search.log` keep the decisive attempt, and `search-attempts.json` records per attempt whether it was
a transport failure, its exit code, its own output and the backoff that followed it. A stop names
the attempt that failed out of the two, carries that attempt's own output and repeats an earlier
attempt's reason; a retry that passes prints one line and the arm continues. A binding probe that
composed its tool set and then ended by its limit still advances to the other two probes, and the
off arms run no probe. The preflight is not a question row.

```bash
dotnet build src/Lunate.Coding -c Release
export OPENCODE_GO_API_KEY=... OPENROUTER_API_KEY=...
python3 scripts/eval/doc_search.py --lunate-bin src/Lunate.Coding/bin/Release/net11.0/lunate.dll \
  --run-id <run-id>
```

The run happens in this checkout, not in a container: the questions are about this repository, and
the tool's index cache is written under the run's own `LUNATE_HOME`. A run writes
`eval/doc-search/runs/<run-id>/summary.json` and `summary.md`, each on arm's preflight probes under
`preflight/<arm>/` (the binding and tool-list logs, and every search attempt), plus each question's
`answer.txt`, `record.json`, trajectory and stderr log. The index cache and the raw trajectories are
kept out of git; the summary and the answers are the evidence a results card commits.

## What a summary records

Per question and per arm: the arm id, its hint text and the locator that hint names, whether the
expected file and section were found, steps, input and output tokens, spend, `semantic_search`
calls, wall time and the exit code. A step is a chat-model usage
record; a `semantic_search` call is a `tool_call_start` event naming the tool, so a tool call inside
a step never becomes a step. Per arm: its id, its hint text and locator, resolved count, spend,
steps, summed tokens, summed search calls and cost per resolved question; `summary.md` renders the
locator in a `Hint` column of both the arm table and the per-question table, so a question's rows
for all five arms read side by side, each carrying its hint locator and the prompt class it ran
with. A question whose usage record carries no price makes
the run unpriced and stops it, and reaching the cap stops it with the spend and the limit stop
recorded.

The measurements are the input to #981's rule. Removal of `semantic_search` waits for both this
prose comparison and the SWE-bench code run on the fixed 100-instance sample (grown from #860's
50); a summary that shows no improvement in either case is the evidence for taking the tool out.
