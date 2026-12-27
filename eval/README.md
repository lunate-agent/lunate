# Eval suite

The task suite is the scoreboard for real quality (T-17): small coding tasks with a check script each, driven by `lunate -p --json --yolo`. Results land in `results.csv`, one row per suite run; the T-35 head-to-head uses the same tasks and rows.

## Task format

Each task is a directory under `tasks/`:

| File | Purpose |
| --- | --- |
| `task.md` | The prompt handed to the agent verbatim (`"$(cat task.md)"`). |
| `check.sh` | Runs inside the task's working copy with `bash`; exit 0 = pass, anything else = fail. |
| `repo/` | The fixture files copied into a fresh temp workdir before the run. |

The fixtures are intentionally flawed: the agent's job is to make `check.sh` pass. Fixture projects set their own `TargetFramework`; `tasks/Directory.Build.props` is an empty stub that stops MSBuild's walk-up, so the repository's warnings-as-errors settings do not apply. `eval/` is excluded from CSharpier, is not part of `lunate.slnx`, and is out of every repository gate.

Check scripts use no live APIs and need no network, except `csharp-failing-test`: its `dotnet test` restores `xunit.v3` from NuGet on a cold cache (warm caches run offline). C# tasks use `dotnet test`, `dotnet run` or `dotnet build`; the Python task uses `python3 -m unittest` (stdlib only, no pytest). A fixture must fail its check before the fix and pass after it.

## Running the suite

```bash
dotnet build src/Lunate.Coding -c Release
scripts/eval.sh --model <exact-model-id> --phase 3
```

The same runner drives the T-35 head-to-head with `--tool`:

```bash
scripts/eval.sh --tool claude --phase 5
scripts/eval.sh --tool opencode --model opencode-go/deepseek-v4.1-flash --phase 5
scripts/eval.sh --tool pi --model deepseek/deepseek-v4.1-flash --phase 5
scripts/eval.sh --tool tau --model deepseek/deepseek-v4.1-flash --phase 5
```

Head-to-head setup: `claude` needs the **C# LSP plugin** (`claude plugin install csharp-lsp`, official directory) plus the `csharp-ls` language server on `PATH` (`dotnet tool install --global csharp-ls`); `opencode` uses its built-in C# LSP (csharp-ls) as shipped. Both are invoked headlessly (`claude -p … --output-format json --dangerously-skip-permissions`, `opencode run --format json --auto`). `pi` (npm `@earendil-works/pi-coding-agent` — *not* the unrelated `@badlogic/pi` vLLM deploy tool) and `tau` (the Python port of pi, `uv tool install tau-ai` — *not* the unrelated `dpc/tau` Unix-process agent) both run via OpenRouter with `OPENROUTER_API_KEY`: `pi -p --mode json --no-session --provider openrouter --model <id>` and `tau -p --mode json --provider openrouter --model <id>`. tau ships a model catalog that may lack newer ids — a minimal user overlay (`~/.tau/catalog.toml`) adds them (models lists union on merge). The claude model is whatever the CLI is configured with — it is read from the run's own JSON, not from `--model`.

| Option | Meaning |
| --- | --- |
| `--model <id>` | Required for `lunate` (exported as `LUNATE_MODEL`), `opencode` (passed as `-m`), `pi` and `tau` (passed as `--model`); ignored for `claude` (the row records the model the CLI reported). |
| `--tool <name>` | Which tool to run: `lunate` (default), `claude`, `opencode`, `pi` or `tau`. |
| `--filter <task>` | Run one task by directory name. |
| `--phase <n>` | The `phase` column value (default `3`). |
| `--lunate-bin <path>` | The build to run; a `.dll` is invoked via `dotnet` (default `src/Lunate.Coding/bin/Release/net11.0/lunate.dll`). |
| `--keep` | Keep every task working copy, also on pass. |

Per task the runner makes a fresh `mktemp -d`, copies `repo/`, runs the selected tool there with stdout in `events.jsonl` and stderr in `run.log`, then runs `check.sh` in the same copy. Working copies are kept on failure (the path is printed) and removed on pass. `LUNATE_EVAL_RESULTS=<path>` overrides the results file (used by the offline stub proof).

Metrics come from the tool's own output: `steps` = model calls (`usage_updated` events for lunate, `num_turns` for claude, `step_finish` events for opencode, `turn_end` events for pi/tau), `total_tokens` = the summed token traffic (claude: input + cache creation + cache read + output; pi/tau: the per-turn `totalTokens`, falling back to input + output + cache read + cache write), `seconds` = wall clock of the agent run, `edit_tiers` = the distinct `matchTier` values of `edit` tool results (lunate only; `n/a` for the other tools, which have no tier concept).

## SWE-bench Verified adapter

`scripts/eval/swebench.py` runs Lunate's print mode inside the official SWE-bench Verified
instance images and hands the resulting patch to the official evaluation. It is the entry point
for the published SWE-bench number; it does not score anything itself.

Prerequisites, once per machine:

```bash
docker version                                  # a reachable daemon
python3 -m pip install swebench                 # the official evaluation package
dotnet publish src/Lunate.Coding -c Release -r linux-x64 --self-contained true \
  -p:PublishSingleFile=true -o artifacts/linux-x64
export OPENROUTER_API_KEY=...                   # or the provider variable for your model
```

A one-instance dry run, which is the quickest way to debug the adapter:

```bash
python3 scripts/eval/swebench.py --dry-run \
  --instance astropy__astropy-12907 \
  --model deepseek/deepseek-v4.1-flash \
  --lunate-bin artifacts/linux-x64/lunate
```

The dry run defaults to `--evaluate never`. Add `--evaluate always` to hand the single patch to
the official harness, or omit `--dry-run` for a run whose `--evaluate` default is `auto`. The
adapter invokes `python -m swebench.harness.run_evaluation` with a local `dataset.json` built from
the selected official records, so the evaluation sees exactly the instances that were run.

| Option | Meaning |
| --- | --- |
| `--instance <id>` | Instance id to run; repeat for more than one. Required unless `--dry-run` selects it. |
| `--dry-run` | Run exactly one instance; evaluation defaults to `never`. |
| `--model <id>` | Exact Lunate model id, passed to `lunate -p --model`. |
| `--lunate-bin <path>` | Self-contained `linux-x64` single-file Lunate executable. A non-ELF file is refused with the publish command. |
| `--dataset-file <path>` | Local SWE-bench JSON array or JSONL records; use this for offline and reproducible runs. |
| `--dataset-name <name>` | Official dataset name when no local file is given (default `SWE-bench/SWE-bench_Verified`). |
| `--split <split>` | Dataset split (default `test`). |
| `--output-dir <dir>` | Parent of the run directories (default `eval/runs/swebench`, ignored by git). |
| `--run-id <id>` | Run directory name (default a UTC timestamp). An existing non-empty directory is refused. |
| `--arm <id>` | Arm identity used in the container name (default: the `--run-id`). The orchestrator passes the arm's own name. |
| `--evaluate <auto\|always\|never>` | `auto` outside a dry run, `never` inside it. `always` evaluates even when a patch is empty. |
| `--env <name>` | Provider credential variable to forward by name; repeatable. Without it the known provider variables that are set are forwarded. |
| `--timeout <seconds>` | Container and official test timeout (default `1800`). |
| `--max-cost <usd>` | Pass `--max-cost` to Lunate inside the container so one instance cannot spend past this amount. |
| `--max-time <seconds>` | Pass `--max-time` to Lunate inside the container so one instance cannot run past this wall clock. |
| `--max-steps <n>` | Pass `--max-steps` to Lunate inside the container so one run cannot exceed `n` model calls. |
| `--lunate-home <dir>` | Copy `<dir>/settings.json` and `<dir>/providers.json`, plus an optional `<dir>/models.json` user catalog, into the run's `LUNATE_HOME`, so an arm can enable optional tools and bind usages. Credentials stay environment-only. |
| `--framing <path>` | Prompt template whose text wraps the instance's problem statement, which replaces its `{{problem_statement}}` placeholder. HTML comments are stripped, so the template's equivalence note is not sent to the model. Without it the prompt is the bare issue text, exactly as before. A missing file or a template without the placeholder is a usage error before any container starts. |
| `--tools <list>` | Comma-separated tool names passed to Lunate's own `--tools` selection inside the image, so the arm runs with exactly that tool set. Without it Lunate composes its full set. |
| `--preflight` | Run the three semantic-search probes in the one `--instance` image with the prepared home: the binding refusal probe, the composed tool-list probe, and one real search. Write each log and exit nonzero on the first failure, including the search's own error or empty result. The sample prompt, patch and prediction are not produced. |
| `--collector-preflight` | Read each `--instance` image's `python3` version in that image and execute the patch collector once in a container of each distinct version, against the image's `/testbed`; write `collector-preflight.json` and exit nonzero naming the version, the image and the instance when one cannot run it. No model, Lunate binary, home or credential is needed, and no patch or prediction is produced. The orchestrator runs this over the whole sample before it spends. |
| `--max-workers <n>` | Official-evaluation workers (default `1`). |
| `--eval-python <path>` | Interpreter that can import the official `swebench` package (default: this Python). |
| `--docker <path>` | Docker client (default `docker`). |
| `--keep` | Keep the instance container for debugging instead of `--rm`. |

Each run writes `eval/runs/swebench/<run-id>/`:

| Path | Contents |
| --- | --- |
| `run.json` | Run id, model, dataset, the framing file and tool selection the instance ran with, the shared step ceiling `maxSteps`, forwarded environment variable *names*, per-instance exit code and whether its `exit-code` file was written (`hasExitCodeFile`), relative artifact paths, the build each instance ran as `lunateVersion`, a collector failure and its traceback when the patch collector failed, an `infraFailure` when the instance hit a provider billing/auth wall, ended with no session (`kind: "no_session"`) or was killed mid-run by a signal (`kind: "killed"`, naming the signal), official evaluation command and exit code, redaction count, and the selection's own provider `infraFailure`. |
| `predictions.jsonl` | The official prediction schema: `instance_id`, `model_name_or_path`, `model_patch`. |
| `dataset.json` | The selected official instance records, passed to the official evaluation. |
| `evaluation.log` | Combined stdout/stderr of the official harness. |
| `official-results.json` | The official run summary, when the harness produced it. |
| `<instance-id>/trajectory.jsonl` | The unmodified `lunate -p --json` event stream. |
| `<instance-id>/patch.diff` | Baseline-aware `git diff HEAD --binary` from the image's `/testbed`. |
| `<instance-id>/lunate.log` | Lunate diagnostics (stderr). |
| `<instance-id>/lunate-version.txt` | What the binary's own `--version` printed, probed before the agent ran: the first line is the build (`0.9.0+<commit>`), and the line after it the home it resolved. A binary that printed nothing leaves the file empty and the instance's `lunateVersion` absent. |
| `<instance-id>/exit-code` | Lunate's semantic exit code. |
| `<instance-id>/collector.log` | The patch collector's stdout and stderr. |
| `<instance-id>/collector-exit-code` | The patch collector's exit code; a nonzero value is a collector failure, not an empty patch. |
| `<instance-id>/official-report.json` | The official per-instance report, when produced. |
| `lunate-home/` | `settings.json` and `providers.json`, plus an optional `models.json`, copied from `--lunate-home` when that flag is passed. |
| `preflight/<instance-id>/` | The `--preflight` probe script, each probe's output, log and Lunate exit code, the Docker log, and `preflight-container.json` recording the pre-flight container name, its recorded container id and whether this invocation owned it; no trajectory or patch. |
| `preflight/collector/` | The run's collector preflight: `preflight.json` (the sample and the versions that passed), the adapter's `collector-preflight.json`, and per image the pull log and, for an executed version, the collector source, its log, exit code and the diff it wrote. |
| `preflight/balance/` | The run's provider balance pre-flight: `balance.json` with one record per provider — the endpoint, what remained, the reset time, and `checked: false` with the reason when no endpoint or credential was available. |
| `preflight/endpoint/` | The run's local-endpoint pre-flight: `endpoint.json` with each local arm's endpoint and whether it answered before the first instance, and the infrastructure-failure reason when it did not. |
| `preflight/pricing/` | The run's price pre-flight: `pricing.json` with one record per model the definition names — its arm, its role, its model id, the baseline alias it runs as, the lane rates and where they came from (`definition`, `catalog` or `registry`; no record is written for a model the pre-flight refused). |
| `preflight/containers/` | The run's container-name pre-flight: `containers.json` naming each arm and instance, its run or pre-flight container name, the container id when a stale container already holds that name, `stale` for each hit, and the collision records and failure if any computed names were equal after truncation. |

Credentials are environment-only. The adapter forwards each selected variable with `docker run -e
NAME` so the value never appears in the adapter's process arguments or in `run.json`; after the run
it scans the trajectory, logs, patch, predictions and report and replaces any occurrence of a
forwarded value with `[REDACTED:<NAME>]`.

The adapter pins `--platform linux/amd64` and needs a Docker host that can run the official x86_64 images (native or emulated). It does not build
images: it uses the image named by the dataset, or derives the official
`swebench/sweb.eval.x86_64.<id with __ -> _1776_>` name for older records, and pulls it when absent.
It sets `DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1` because the official images ship no libicu, and
it keeps crash core dumps out of the patch.

### The patch collector

The collector is written for Python 3.6, the oldest interpreter the official images ship: an
annotation is evaluated when its function is defined there, so the collector's byte-typed return type
is a string, and it names `stdout`/`stderr` pipes because `subprocess.run(capture_output=...)` is 3.7.
A nonzero collector exit is recorded as `patch collector failed`
with its traceback on the instance row, its prediction is empty, and no official evaluation is
requested for it, so a harness bug cannot be read as an agent's empty patch. The collector's own
`collector.log` and `collector-exit-code` stay beside the diff as evidence.

The collector check parses the source as Python 3.6 syntax and rejects the forms 3.6 fails where it
counts: `from __future__ import annotations`, an annotation that evaluates a PEP 585 subscript or a
PEP 604 union, a module-level PEP 585 subscript, and the 3.7 `subprocess` keywords. It needs no 3.6
interpreter, so the gate enforces the floor on every run. The CI gate also installs a Python 3.8 --
the oldest interpreter a standalone build exists for -- and executes the collector with it over a
repository holding an edit, a new file and a crash dump; it also runs the collector's pre-#1091
annotation form, whose `TypeError` proves the interpreter is really old. The executing check takes a
3.6 interpreter (`LUNATE_PYTHON36` or `python3.6`) when the host has one, and a host without one
keeps the executed 3.8 check.

The source check cannot see a form its deny list does not name, and the source is not the thing that
runs: the image's `python3` is. So the run executes the collector on the interpreters it is about to
meet, before it spends. Before the first sample instance, `swebench_run.py` asks the adapter for a
`--collector-preflight` over the whole sample. The adapter reads each image's `python3` version in that
image and executes the collector once in a container of each distinct `major.minor` version, against
the image's own `/testbed` with an empty baseline. A clean testbed can yield an empty diff, so the
collector's exit 0 is the pass. A version that cannot run the collector, or an image whose version
cannot be read, stops the run before the first instance: the message names the version (or the image),
the instance it was read from and the container's own output, and no instance, patch or prediction is
written. The record and the evidence land under `preflight/collector/` in the run tree, and a
`--resume` over the same sample reuses a recorded pass instead of probing every image again. The
preflight pulls each sample image once and removes an image it pulled after the probe, so it does not
hold the whole sample on disk; it makes no model call.

### ProgramBench is out of scope

ProgramBench is deliberately not covered by this adapter. Its inference images provide a compiled
binary and documentation rather than a git `/testbed`, and its submission is a `submission.tar.gz`
of the whole generated codebase evaluated by `programbench eval`; a SWE-bench patch has no place in
that handoff. A second adapter for ProgramBench, if wanted, is a separate change against the
official `programbench` CLI.

### The three-arm comparison sample

The arms ask whether the gap to mini-swe-agent is what the agent is told to do rather than the step
limit. mini-swe-agent ships a SWE-bench task template — workflow, boundaries and a hard stop — while
a bare Lunate arm gets only the issue text, so the comparison is two framed arms against that off
control:

| Arm | Tool | Framing | Tools | Model |
| --- | --- | --- | --- | --- |
| `framed` | lunate | `framings/swebench-task-template.md` | all | `opencode-go/deepseek-v4.1-flash` |
| `framed-minimal` | lunate | the same template | `read,write,edit,bash` | `opencode-go/deepseek-v4.1-flash` |
| `off-fresh` | lunate | none, the bare issue | all | `opencode-go/deepseek-v4.1-flash` |

The framing is a committed file, not harness prose: `eval/swebench/framings/swebench-task-template.md`
carries a comment naming mini-swe-agent 2.4.6's
`minisweagent/config/benchmarks/swebench.yaml` as the template it is equivalent to, and the file
itself states that template's five-step workflow, its modify/do-not-modify boundaries and its stop.
The one deliberate difference is the submission command: Lunate has no in-session submit, and the
harness collects the working-tree diff itself, so the baseline's stop is stated as a stop. The
adapter substitutes the issue for the file's `{{problem_statement}}`; a template without that
placeholder is refused, because its prompt would drop the issue.

The arms are data in `eval/swebench/run.json`: each names its `tool` (`lunate`, `mini-swe-agent`
or `freehand`), its `tier`, its model id and the credential variable that serves it, and a Lunate
arm names `semanticSearch` (`on` or `off`). A Lunate arm may also name its `framing` — a path
relative to the definition — its `tools`, the exact list it gives the product's own `--tools`
flag, and its `promptClass` (`frontier`, `standard` or `small`), which writes the class into a
prepared home's chat profile; a baseline arm may name none of them, because those are Lunate's
prompt, flag and profile setting. An `on`
arm also names the embeddings model and that model's credential (`OPENROUTER_API_KEY` for
`openrouter/openai/text-embedding-3-small`); an `off` arm names neither, and a `mini-swe-agent` arm
cannot enable a Lunate tool. The definition loader refuses a malformed arm instead of skipping it, a
baseline arm whose model no Lunate arm runs, an empty or repeated tool name, and a decision arm that
names any tool but `lunate` — mini-swe-agent has no decision layer to run it.

The `off-fresh` arm is the off arm of `fifty-instance-off-baseline`, configuration unchanged: no
framing, all tools, no prepared home. It is rerun in the same run so its numbers differ from
`fifty-instance-off-baseline` by #1088's collector fix alone, and the framed pair is read against
that control rather than against a pre-fix arm. `run.json` still records the committed baseline
(`fifty-instance-baseline-3`: mini-swe-agent 2.4.6, the `opencode_go/…` alias, the price registry)
whose 24/27 the run is compared with; it runs no baseline arm of its own.

The orchestrator turns an `on` arm into a prepared home in the run tree
(`<run>/lunate-home/semantic-search-on/settings.json`, `providers.json` and, when needed,
`models.json`): `tools.extra` names the tool, `usages.embeddings` is bound to the embeddings profile,
and no chat profile is written because the chat model still comes from `--model`. The off arms run
with no home at all. As in a decision
arm's home, the provider entry is the preset's endpoints, models URL and headers with
`credentialReference: "env:<variable>"`, so the value stays in the environment and the arm's
`credential` fields drive the `--env` forwarding. Every family URL is derived from the preset: when
the preset names its default family only through `baseUrl` while also declaring another family, the
entry carries both `baseUrls.openai-chat` and that other family. A pinned embeddings model the
embedded catalog does not list — the OpenRouter route is one — gets a schema-2 user `models.json`
overlay under the same provider, with its wire id and embeddings capability, so the profile resolves
through the product's normal user-catalog path. The index the tool builds is cached under
`LUNATE_HOME`, inside the per-instance run directory; `runs/.gitignore` keeps that cache out of a
committed run.

Before the first sample instance of an `on` arm, the orchestrator asks the adapter for a
`--preflight`: three probes in the first instance image with that home. The collector preflight runs
before both, once for the sample and whatever its arms (see [The patch collector](#the-patch-collector)). The binding probe uses plain
print and a short wall-clock limit: a home whose `usages.embeddings` cannot bind makes the product
refuse the startup (`semantic_search is enabled in 'tools.extra' but ...`, exit 2) instead of running
without the tool, and the probe reports that line. The tool-list probe composes the same session and
asks the product to print its available tool names; `semantic_search` must be in that list. The
search probe runs through the JSON path with a bounded prompt that asks for one real
`semantic_search` call in `/testbed`; it must return at least one hit. Neither probe passes a
tool-selection flag — no `--tools` list and no `--extra-tools` — because that launch flag replaces the
home's `tools.extra` list: the list they read and the tool they may call are the prepared home's own,
the same composition the sample runs with, so a home that binds embeddings but does not enable the
tool fails the preflight instead of being masked. The refusal line, or a nonzero exit that composed no
session, a missing tool, a call that never happens, the tool's own error (including an embeddings
`HTTP 400`) or an empty result stops the orchestrator before any instance row, naming the arm and the
failure. A binding probe that composed its tool set and then ended by its limit still advances to the
tool-list and search probes; the probes are not instance rows.

A sample container name is `lunate-swebench-<instance-head>-<hash>`: a readable head of the
instance id plus a fixed-width ten-hex-character SHA-256 digest of the full instance id, arm and
model. The digest is always retained while the readable head is shortened to fit the engine's
63-character limit, so no two arms or instances of an invocation can compute the same name. The
same (instance, arm, model) always computes the same name. The pre-flight container's name uses
the same rule with a `lunate-preflight-` prefix, distinct from the sample containers'
`lunate-swebench-` prefix within the retained portion, so it cannot equal a run's container name.
The pre-flight never removes or kills a container by name: it inspects its own name first, leaves
any existing container untouched and reports its name and container id, starts its own container
with a recorded container id, and kills only that recorded id if the probes time out.

`--arm all` runs every arm the definition names — the pinned definition's three Lunate arms, and no
baseline arm — on the one pinned sample:

```bash
export OPENCODE_GO_API_KEY=...
python3 scripts/eval/swebench_run.py --arm all \
  --lunate-bin artifacts/linux-x64/lunate --run-id <run-id>
```

The #1094 sample's committed results are in
[`runs/framed-arms-1094/`](runs/framed-arms-1094/) and its collector rerun in
[`runs/framed-arms-1094-affected/`](runs/framed-arms-1094-affected/). The three #860 arms are committed
beside them: [`runs/fifty-instance-off-baseline/`](runs/fifty-instance-off-baseline/),
[`runs/fifty-instance-on-2/`](runs/fifty-instance-on-2/) and
[`runs/fifty-instance-baseline-3/`](runs/fifty-instance-baseline-3/). The views in
[`views.md`](runs/framed-arms-1094/views.md) are computed from all five runs' committed per-instance
rows. **The combined view is the headline:** each Lunate arm on all 50 with #1105's rerun rows
substituted for the instances it lost to the collector defect, and the same rows on the 27 the baseline
attempted, beside the baseline. The all-50 and baseline-27 views as each run ran, the clean 16 no Lunate
arm lost and the 15 collector-affected instances before and after the #1105 fix stay as cross-checks.
The off and on runs' per-instance predictions and official reports are committed; the baseline's were
not retained, so its README names the two artifacts that survive and its 27 rows share that one
`workDir`. Limit hits are recomputed as `steps == 50`, because the harness's per-row `limit` field is
null in every row. `semantic_search` stays an
opt-in tool, off by default: it was called 0 times in 50 by both SWE-bench arms, and on the
doc-search prose eval its hint beat a plain grep hint by 2 of 25 questions (17 vs 15), a hint effect
rather than a reason to switch the default.

Every `env:` credential the prepared home names is forwarded, not only the chat model's, so the
embedding provider resolves inside the container — a home that names a variable that is not set stops
the run instead of silently dropping the tool. Every instance row records resolved, spend, steps,
input and output tokens, wall time, `semanticSearchCalls`, `embeddingCalls`, the `framing` and the
`tools` it ran with; every arm records its own name, the sum of its rows' search calls, its framing
and tool selection, `spendPerResolved` and `stepsPerResolved` (with `costPerResolvedUsd` carrying
the same value as `spendPerResolved`). A `semantic_search` call is
counted from the `tool_call_start` event that names the tool, so a call inside a step never becomes a
step, and an embeddings usage record is not an agent step either. An arm that runs a non-chat usage
model — a decision model or an embeddings model — is priced from the per-record prices on its usage
events, so the on arm's embedding tokens are charged at the embeddings model's own rate; one unpriced
record makes the instance unpriced. The comparison itself needs Docker with the official images and
live provider credentials.

The baseline arm is the one arm an external tool drives: mini-swe-agent runs each instance in a
container by shelling out to the `docker` CLI itself (`DockerEnvironmentConfig.executable`, default
`docker`, overridden by `MSWEA_DOCKER_EXECUTABLE`). The runner's `--docker` value only reaches its own
`docker pull`/`rmi` calls, so the orchestrator passes it to the arm as `MSWEA_DOCKER_EXECUTABLE` too —
a host whose engine is podman runs the arm with `--docker podman` and no shim. A mini-swe-agent older
than that variable, or a run that leaves `--docker` at `docker` on a podman-only host, needs a
`docker`→`podman` shim on `PATH` before the arm starts:

```bash
mkdir -p ~/.local/bin && ln -sf "$(command -v podman)" ~/.local/bin/docker
export PATH="$HOME/.local/bin:$PATH"
```

Without one the arm fails every instance with `FileNotFoundError: 'docker'` before its first model
call.

### The baseline arm's model alias

mini-swe-agent prices each call through LiteLLM, and LiteLLM bills a **provider-stated** `usage.cost`
before it consults the price map. OpenCode Go states what it charged the prepaid balance in
`usage.cost` — zero inside the plan — so a baseline that names the model as `openai/…` prices every
call at 0, and mini-swe-agent's `cost > 0` guard aborts the instance (`Cost must be > 0.0, got 0.0`).
The arm's alias is therefore `opencode_go/deepseek-v4.1-flash`: LiteLLM treats `opencode_go` as a
provider billed from the price map, so the model is priced from the run's registry instead. The arm
forwards `OPENCODE_GO_API_KEY` under its own name for that provider (and the OpenAI-shaped pair, so
the endpoint is unchanged), and `litellm-models.json` prices `opencode_go/…` at the rate the Lunate
arms' catalog charges the same model — 0.15 / 0.60 / 0.003 per million input / output / cache-read
tokens — so the arms' spend and cost per resolved instance are comparable. Registering the
model under the alias's own provider key is what makes the price apply; an entry keyed by another
provider does not.

### The FreeHand baseline arm

FreeHand (github.com/microsoft/FreeHand, MIT) is a second external baseline beside
mini-swe-agent, on the same instances and models. A definition names it with `"tool": "freehand"`
and the same model id and credential as a Lunate arm; `--arm baseline` runs every non-Lunate arm
(mini-swe-agent and FreeHand), and `--arm freehand` runs only FreeHand. Its committed config is
`eval/swebench/freehand.json`, pinned to FreeHand commit
`e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), with `provider: "openai-chat"`, the
opencode-go OpenAI-compatible `api_base` (`https://opencode.ai/inference/go/openai/v1`),
`api_key_env: "OPENCODE_GO_API_KEY"`, `stream: false`, `prompt_cache_key: false` and
`workdir: "/testbed"`.

FreeHand has no sandbox of its own and no edit tool, so the arm runs only inside the eval
container. The harness downloads the pinned commit once per run, stages FreeHand's session-dir
shape (`src/`, `prompt.md`, `config.json`, `task.md`, `transcript.json`, `log/`, `.state/`) into
the instance's run directory, mounts it into the task image and invokes
`FREEHAND_SESSION=/freehand-session bash /freehand-session/src/run.sh` through the container's
launcher; FreeHand is never executed on the host. The patch is collected externally as a
`git diff HEAD --binary` of `/testbed` by the same Python 3.6-compatible collector the adapter
uses, because FreeHand reports no patch of its own.

The pinned FreeHand v0.1.6 runtime has no configurable request headers, and the opencode-go
OpenAI-compatible endpoint requires `x-opencode-session`. Staging therefore patches the
per-session copy of `src/providers.py` (never the cached pinned source) so its `_post` request
builder merges `config.json`'s `request_headers`, and writes `x-opencode-session` with a value
derived from the run id, arm id and instance id — never a hard-coded constant. No manual step on
the run host is needed.

The per-instance result is read from `.state/meta.json`. A `done` status (the model replied
without a tool call) is a completed run; `max_turns`, `max_cost_usd`, `context_full` and `error`
are failures with the reason preserved. A missing or unreadable `meta.json` is a `no_session`
infrastructure failure, not an ordinary failed instance; a container killed by a signal with no
`exit-code` file and no patch is the same host loss and is classified `killed` naming the signal.
A provider rejection recorded in the arm's own `meta.json` or `log/stderr.log` — the opencode-go
HTTP 400 `MissingSessionID` for a missing `x-opencode-session` header — is a `rejected`
infrastructure failure naming the provider and its error, not an arm result.

The harness reads FreeHand's own session meta and `log/stderr.log` into the row it keeps for every
arm: FreeHand's `turn` count becomes `steps`, its cumulative `input_tokens`/`output_tokens` become
`inputTokens`/`outputTokens`, and its `cost_usd` becomes `spendUsd` (a positive cost parsed from
the log is the fallback when meta has none). A field the session cannot report stays null rather
than zero, and `decisionSteps`, `semanticSearchCalls`, phases and edit-step counts remain FreeHand's
own zero or null values. A missing or unreadable `meta.json` and a session whose own meta and log
report zero turns are classified as `no_session` through the shared rule, so a genuinely empty
FreeHand session is still an infrastructure failure, while a resolved row with its own turns and
tokens is an arm result and contributes its steps to steps-per-resolved. The arm's spend is
`meta.json`'s `cost_usd` field, so no API-price table entry is needed for it and the price
pre-flight accepts the arm without a registry price.

### The local-model arm

A definition may point a Lunate arm at an OpenAI-compatible endpoint on the local network instead
of a hosted provider, so open models can be measured with no API cost. The committed
`eval/swebench/local.json` is the config for Lemonade on Wall-E serving `qwen4`: its arm names
`id: "openai/qwen4"`, `baseUrl: "http://wall-e:8000/api/v1"`, `apiFamily: "openai-chat"` and
`contextWindow: 131072`, and carries no `credential` field. The endpoint URL and model id live only
in that config (and the model's registry entry), and the declared window is used because a local
server does not always advertise one for sizes and compaction.

The orchestrator validates a local arm by its endpoint, API family and positive context window, and
refuses a local arm that carries a credential field. It prepares the arm's home as `settings.json`
plus a schema-2 `models.json` entry carrying the endpoint, wire id, API family, declared context
window, tool support and zero pricing, with no credential reference; the product then reaches the
foreign endpoint through its existing no-real-key path. The adapter also allows such a home to run
with no forwarded credential. `eval/swebench/litellm-models.json` carries the local model id with
zero cost lanes, so the price pre-flight accepts it and the report charges its tokens at zero while
still reporting tokens and steps.

Before the first instance starts, the orchestrator probes each local endpoint with a short HTTP GET
and records the result under `preflight/endpoint/endpoint.json`. Any HTTP response counts as
reachable; a connection refusal, DNS failure or timeout stops the run nonzero as an infrastructure
failure naming the arm and endpoint, starts no instance and writes no instance row or summary. Run
the local arm with:

```bash
python3 scripts/eval/swebench_run.py --config eval/swebench/local.json --arm lunate \
  --lunate-bin artifacts/linux-x64/lunate --run-id <run-id>
```

### The decision arm

A run definition may name a decision arm: a `main` chat model with a `decision` model advising it.
Its whole configuration is the arm entry, so the numbers travel with the settings they were produced
under:

```json
{
  "tier": "decision",
  "main": { "id": "opencode-go/deepseek-v4.1-flash", "credential": "OPENCODE_GO_API_KEY" },
  "decision": { "id": "opencode-go/glm-5.3-flash", "credential": "OPENCODE_GO_API_KEY" },
  "decisionLayer": "on",
  "note": "The decision layer runs the main model with the decision model advising on routing and stops. Committed with the run so the configuration travels with the numbers."
}
```

The orchestrator turns that entry into the arm's `LUNATE_HOME` instead of asking for a prepared
directory: it writes `<work-dir>/<run-id>/lunate-home/decision/settings.json` and `providers.json`,
with one profile per model and, for `decisionLayer: "on"`, the `decisions` block — the decision
profile with the two consumers the arm's note declares, routing and the approval gate, both in
shadow. The decision model therefore advises on routing and on stops: it records what it would have
done for a routed selection and for an approval ask, the main model stays the chat model, and the
ordinary approval flow answers every ask, because only `enforce` changes execution (an enforcing
gate fails closed on a deny under `--yolo`, which would measure the gate rather than the agent).
The `providers.json` entry is
built from the repository's preset table (`src/Lunate.Ai/providers.json`) — endpoints, models URL
and headers — because a profile resolves only against a configured provider, and the in-image home
starts with an empty provider store. Its `credentialReference` is `env:<the arm's credential>`:
the credential appears as a variable name only, and the arm's `credential` fields also drive the
`--env` forwarding, so the value never enters the run definition. The home is copied into each
instance's run directory, so a committed run carries the exact settings that produced it. The
baseline has no decision arm: mini-swe-agent has no decision layer.

Every instance row records resolved, spend, steps, `decisionSteps` and wall time (`seconds`), and
every arm records `spendPerResolved` and `stepsPerResolved` — its spend and steps divided by its
resolved count over the same non-infrastructure-failure rows, undefined (`null` in `summary.json`,
`undefined` in `summary.md`) when the arm resolved nothing, with `costPerResolvedUsd` carrying the
same value as `spendPerResolved`. `steps` counts the chat model's calls only, so a
decision call never inflates the arm's step count against a single-model arm. A decision arm's spend
is the sum of its per-record prices — a role the definition prices at that entry's rate, every other
role at the price the product stamped on its usage events — so the main and decision models are each
charged at their own rate; one unpriced record makes the instance unpriced.

```bash
python3 scripts/eval/swebench_run.py --arm all --lunate-bin artifacts/linux-x64/lunate \
  --mini-extra mini-extra --run-id <run-id>
```

That one command runs every arm the definition names — the pinned definition's three framed Lunate
arms and no baseline arm — and the baseline pass records no arm for a definition that names none, on
the one pinned sample under the definition's one cap; reaching it stops the run and the summary
reports the spend and the limit stop. For the pinned definition the same run is `--arm lunate`
followed by `--arm merge`:

### Every price is resolved before the run spends

The cap only means something for a model the harness can price. Run `1044-frontier-baseline`
(2026-12-09) named `openrouter/anthropic/claude-opus-5.5` for its mini-swe-agent arm without pricing
it in the registry the arm bills from: every baseline row came back unpriced, and the orchestrator
reported the accounting stop as `capReached: true` against `$1.3356` of priced rows. Before the first
instance, `swebench_run.py` therefore resolves a price for every model the definition names — each
Lunate arm's chat model, a decision arm's decision model, each baseline arm's alias, and a
`semantic_search` on arm's embeddings model — and exits 1 naming the arm and the model when one has
no price. It covers the whole definition whatever `--arm` selects: a baseline-only pass over a
definition with an unpriceable Lunate arm is still broken configuration, and the merge pass spends
nothing and skips the check. It is offline and writes `preflight/pricing/pricing.json`, so a run tree
says what each model was charged at and from where.

A model's price resolves in this order:

1. A `pricing` entry on the arm in `run.json` (the lane shape the catalog uses — US dollars per
   million `input`, `output`, `cacheRead` and `cacheWrite` tokens; `input` and `output` required); a
   decision arm's chat model is the one its `main` entry names, so an entry there is the chat price.
2. The embedded catalog `src/Lunate.Ai/models.json` for a Lunate model, or the registry the
   definition names for a baseline alias (`baseline.priceRegistry`, relative to `run.json`,
   defaulting to `eval/swebench/litellm-models.json`). A local arm whose model the catalog does
   not carry resolves from that same registry, where an all-zero entry is its zero price.

A baseline arm's `pricing` entry is its alias's pin: the orchestrator writes the registry LiteLLM
reads as the committed registry plus that entry, beside the arm's trajectory
(`<run-id>/baseline/litellm-models.json`), so a route the committed registry does not carry — the
opencode-go route a frontier run takes — is priced by the definition instead of by luck. A
`pricing` entry is also the rate the run accounts at, not only the rate the pre-flight reads: an
arm's chat model, a decision arm's decision model and a semantic-search arm's embeddings model are
charged at that entry from their own usage records' token lanes, so a model the definition prices
cannot pass the pre-flight and then record as unpriced. A row that also carries the arm's own
cost-limit event is still charged at that rate, because the cap is compared against the rate the
pre-flight accepted; the event's own spend stands only where no role the definition prices has a
record to charge. A `semantic_search` on arm's embeddings model
is priced the same way: an aggregator id such as `openrouter/openai/text-embedding-3-small` resolves
from its own `pricing` entry or the catalog entry its provider overlay copies
(`text-embedding-3-small`), the overlay the arm's prepared home carries states that rate, and an
embeddings model that resolves no price refuses the run by name. Within a run, a role the definition
does not price keeps the price the product stamps on its records, and a usage record no price covers
still makes that instance unpriced. An entry should price every lane its model bills — `cacheRead`
and `cacheWrite` as well as `input` and `output` — because a record that uses a lane the entry omits
is unpriced, exactly as the product treats a catalog entry that omits it.

### The provider's balance and a billing wall

The run's cap bounds what the harness spends; it says nothing about whether the provider can serve
that spend. Run `1044-frontier-baseline` started with `$2.46` left of a `$60` balance, spent its cap
on `HTTP 402` refusals and wrote a completed summary: 14 instances with 0 steps and `exit 1`, all of
them the same wall. Two checks close that gap, and neither is a product change.

**Before the first instance**, `swebench_run.py` also checks the container name each arm and
instance will use — Lunate sample containers, FreeHand sample containers and semantic-search
pre-flight containers — against the container engine (`preflight/containers/containers.json`).
Every name carries the readable instance head and the fixed-width hash of the full instance, arm
and model, stable for the same tuple and distinct across the run's arms and instances, so a name
found in the engine is a real stale container: it stops the run nonzero naming the container name,
its container id, the arm and the instance, before any sample instance starts or any image is
pulled for one. Any computed collision, including a pre-flight name equal to a run name, still
stops the run before anything starts with both names in the message; the check is report-only and
never removes, stops or kills a container. A clean host passes and starts the sample. The record
lists every checked instance, whether the name is a run or pre-flight name, and its computed
name.

**Before the first instance**, `swebench_run.py` asks each provider the run's arms spend with for its
remaining balance or quota, with the arm's own credential by name. The endpoint is data in the run
definition (`providerBalance`): OpenRouter's `GET https://openrouter.ai/api/v1/credits`, a dollar
balance (`total_credits - total_usage`), and opencode-go's
`GET https://opencode.ai/inference/go/v1/usage`, a percentage per rolling/weekly/monthly window with
`resetsAt`. When the remaining balance is below the run's cap the run exits 1 before any image is
pulled or instance started, naming the provider, the remaining amount and the cap (and the reset
time when the provider states one). A percentage quota cannot be compared with a dollar cap, so an
exhausted window refuses and its record says the comparison was not possible; a window that states
money is compared like a balance. A provider the definition names no endpoint for, or whose
credential variable is unset, is recorded as `checked: false` with the reason — never claimed as
verified. A configured endpoint that cannot answer stops the run with the endpoint and the request's
own error: a run that cannot certify its balance is the run this check exists to stop. The record is
`preflight/balance/balance.json`; the summary carries the same records and prints them.

**During the run**, each instance's own evidence decides whether a failure is the agent's or the
host's: a `run_error` in `trajectory.jsonl` or the `lunate: Run failed:` line in `lunate.log`
that names `HTTP 401` (kind `auth`), `HTTP 402` (kind `billing`) or a provider quota/billing message
(kind `billing`) is an infrastructure failure, not an instance that produced no patch. An instance
that ends with no session — its run never started: no trajectory or `run_started`, no model call
and no terminal run error or limit event — is an infrastructure failure with kind `no_session`.
One classification function decides no-session for every path (the adapter's row classifier, the
summary fallback and the baseline arm), so a recorded terminal event or a completed baseline run is
never no-session. The adapter and orchestrator record it on its row, the arm summary counts it
apart from `resolved` and `unresolved` in `infrastructureFailureCount` and names it in
`infrastructureFailures`, it is excluded from the arm's resolved count, and `summary.md` names it.
An instance whose run exited by signal (`128 + signal`, such as 137 for SIGKILL, or any
signal) with no `exit-code` file and no patch is an infrastructure failure with kind `killed`,
naming the signal both by its number and its conventional name (`SIGKILL` for 9); the adapter,
orchestrator, baseline and FreeHand paths all use one signal classifier, and the adapter records
`hasExitCodeFile` on its instance record. A written `exit-code` file means the arm answered, even
when the code is a failure or signal-shaped, and a patch means it answered too. The signal rule
runs before no-session so a killed container names the signal, while a zero-step instance that
never started and had no signal exit remains `no_session` (#1205). Its row and
`infrastructureFailures` entry carry `kind: "killed"`, `signal` and `signalNumber`, and
`summary.md` names the signal. A recorded rate limit or budget stop keeps its existing
classification. A run holding an infrastructure failure reports `complete: false` and
`failed: true`, prints that it is incomplete, and exits nonzero, so a host-side hold is not
released as finished while the set is incomplete. The paired print-overlay gate refuses a set that
holds an infrastructure failure: its verdict is `incomplete`, no gain or loss is reported, and the
gate section names the missing instances and the arm that held each. Tool output
and the rest of the log are not evidence: a test suite that prints a 402 cannot stop a run. The
instance's row carries the provider's message instead of `exit 1` or `empty patch`, the arm stops
after the instance in flight — no further instance starts, so the rest of the sample leaves no
0-step rows — and the run exits 1. A `--arm all` run starts no baseline arm after that wall: the
wall is the run's, not one arm's, so nothing behind it spends on it. `summary.json` carries the
failure at the top level as
`infraFailure: {kind, status, message, remaining, provider, arm, instanceId}`, where `remaining` is
the balance the pre-flight read before spending, and `summary.md` prints it beside the short-arm
line. The arm is still short of the sample, so the attempted/sample counts stay as they were. The
adapter records the same classification on its instance record, prints it and stops its own
`--instance` selection after one. Rate limits and model errors keep their current classification;
a 429 stays the product's transient retry.

## Published SWE-bench run

The current run definition is pinned in `eval/swebench/`:

| File | Contents |
| --- | --- |
| `instances.txt` | The fixed 100-instance sample: every 5th id in lexicographic order of the 500-instance Verified test split (indices 0, 5, …, 495), a superset of the prior 50-instance sample and the 27 instances the #1154 runs compared, with the rule in its header. |
| `run.json` | The dataset, split and selection rule; the three arms (`framed`, `framed-minimal`, `off-fresh`) with their tool, tier, model, credential, framing file and tool selection; one run cost cap (US$3.00); the timeout, the evaluation worker count, the providers' balance endpoints (`providerBalance`), and the committed baseline's version, alias and price registry. |
| `frontier.json` | The frontier comparison's definition, in the shape of `run.json`: the #1044 Lunate arm `semantic-search-off` and the mini-swe-agent baseline on `opencode-go/gpt-6-luna`, over the 27-instance sample the run's evidence records (`runs/1044-frontier-luna/instances.txt`), with `providerBalance` for opencode-go (its quota endpoint) and the baseline alias's price pinned in the definition. |
| `print-overlay.json` | The `-p` overlay's ADR-0048 gate, in the shape of `run.json`: four Lunate arms — the `printOverlay` row on and off, each on `opencode-go/gpt-6-luna` and on the budget model `opencode-go/deepseek-v4.1-flash` — over the 27-instance sample `runs/1044-frontier-luna/instances.txt` names, under one $7.50 cap, with the opencode-go quota endpoint, `semanticSearch: "off"` on every arm, and the `1044-frontier-framed` line (16 of 24 at 479 steps, with its per-phase steps) as the `reference` the report prints. |
| `litellm-models.json` | The baseline models' token prices, under the provider key the arm runs as (`opencode_go/…`), because LiteLLM's own catalog bills or prices these ids differently, and the local model's zero-price entry. |
| `local.json` | The local-model arm's definition: the Wall-E Lemonade endpoint (`openai-chat`), the `openai/qwen4` model id, the declared context window, no credential, and the 100-instance sample under one cap. |
| `mini-swe-agent.yaml` | The `x-opencode-session` header the arm pins, so the OpenCode Go gateway sees the run's own session id rather than one LiteLLM generates. |
| `freehand.json` | The FreeHand baseline arm's committed config, pinned to commit `e4bfb390e25f8eba3b4c84c55d342aa4ec1b617c` (v0.1.6), with `provider: "openai-chat"` and the opencode-go OpenAI-compatible `api_base`. |
| `m1.json` | The M1 run definition over the committed 100-instance `instances.txt`: eight arms — Lunate base, Lunate `small`-class overlay, mini-swe-agent and FreeHand, each on `opencode-go/gpt-6-luna` and the budget model `opencode-go/deepseek-v4.1-flash` — under one shared `limits` block (50-step ceiling, $7.50 cost cap, 1800s wall limit and instance timeout). |

### The M1 run definition

`eval/swebench/m1.json` declares every arm M1 (#1214) measures over `eval/swebench/instances.txt`
(the committed 100): Lunate base, Lunate with the product's `small`-class overlay,
`mini-swe-agent` and FreeHand, each on `opencode-go/gpt-6-luna` and on the budget model
`opencode-go/deepseek-v4.1-flash`. Run all eight arms and merge the summary with:

```bash
python3 scripts/eval/swebench_run.py --config eval/swebench/m1.json --arm all \
  --lunate-bin artifacts/linux-x64/lunate --run-id <run-id>
```

The `limits` block states the one limit set every arm resolves: `maxSteps: 50`, `maxCostUsd: 7.5`,
`maxTimeSeconds: 1800` and `instanceTimeoutSeconds: 1800`. The step ceiling reaches Lunate as
`--max-steps`, `mini-swe-agent` as `agent.step_limit`, and FreeHand as its effective `max_turns`
— overriding any value in the pin or upstream default (such as 1000), so an arm cannot measure a
larger step budget than the one it is compared against. Existing definitions keep their top-level
`instanceTimeoutSeconds` and `baseline.stepLimit`/`costLimitUsd` fallbacks.

A Lunate arm may name `promptClass` (`frontier`, `standard` or `small`). The orchestrator writes
that class into the arm's prepared home as `profiles.bench-chat.promptClass` with `usages.chat`
bound to the profile, so the `small` overlay is the product's own prompt setting and not a
harness framing or hint: the `lunate-small-class-*` arms differ from their base counterparts in
nothing else. The class travels in the arm summary and each instance row beside `framing` and
`printOverlay`. Both FreeHand arms take their commit and version from the single pin in
`eval/swebench/freehand.json`; `m1.json` carries no duplicate copy of either.

The committed `summary.json` and `summary.md` are the record of the five-instance run
`rerun-624-bosgame-2` made under the previous definition; that definition is kept with its evidence
under `runs/rerun-624-bosgame-2/definition/`, so the numbers can still be read against the
definition that produced them. A run of the pinned 100-instance definition writes its own summary
and its evidence under `runs/<run-id>/`.

The #1044 frontier comparison ran from a config on the run host, outside this repository, which
named no `providerBalance`: its pre-flight recorded the allowance as unchecked and the run started
without one. `frontier.json` is that comparison's definition committed here, so a repeat run passes
it — the run host's launch wrapper names `--config eval/swebench/frontier.json` (or its config
carries the same `providerBalance` block) in place of the config it used — and the pre-flight reads
the opencode-go quota before the first instance, recording `checked: true` with the binding window
and its `resetsAt`. That is the one step this repository cannot carry: the wrapper lives on the run
host, so the next frontier run's launch has to point it at the committed file. Against a canned
quota body the committed definition records and prints, in the run tree and on stderr before the
first instance:

    swebench-run: provider balance for 'opencode-go': 5% of the rolling quota remaining at https://opencode.ai/inference/go/v1/usage resets at 2026-12-10T09:00:00Z against the $7.50 cap

`tests/scripts/test_swebench_run.py` reads exactly that from the file as committed, never a copy
with a rewritten endpoint, in
`SwebenchRunProviderFailureTests.test_the_committed_frontier_definition_records_the_quota_it_reads`;
the same definition with its endpoint removed and its opencode-go arms kept is
`test_the_frontier_definition_without_its_endpoint_is_recorded_unchecked`, which asserts
`checked: false` with the reason in the summary and the log. The definition's baseline arm pins
`opencode-go/gpt-6-luna`'s rate because the committed registry carries no
`opencode_go/` entry for it, so the price pre-flight passes and the balance pre-flight is reached.

Run the framed comparison and write the summary (the three arms need only the chat credential,
because none of them uses a prepared home):

```bash
dotnet publish src/Lunate.Coding -c Release -r linux-x64 --self-contained true \
  -p:PublishSingleFile=true -o artifacts/linux-x64
export OPENCODE_GO_API_KEY=...
python3 scripts/eval/swebench_run.py --arm lunate \
  --lunate-bin artifacts/linux-x64/lunate --run-id <run-id>
python3 scripts/eval/swebench_run.py --arm merge --run-id <run-id>
```

The print overlay's gate has its own definition, `eval/swebench/print-overlay.json`: the same
27-instance sample, the four Lunate arms above under one cap, and `1044-frontier-framed` as the
`reference`. One pass runs all four arms and writes their rows, the per-phase step and token report,
the paired gains and losses against each unframed arm and the pair's verdict into the run's
`summary.json` and `summary.md` under `runs/<run-id>/`:

```bash
python3 scripts/eval/swebench_run.py --config eval/swebench/print-overlay.json --arm lunate \
  --lunate-bin artifacts/linux-x64/lunate --run-id <run-id>
```

`--arm all` runs every arm the definition names and then the baseline arms it names (none in the
pinned definition), and merges; a definition that names a `mini-swe-agent` arm also needs
`--mini-extra mini-extra`. `--arm lunate` and `--arm baseline` can also be run and merged
separately (for example when one resumes after an interruption): they write `<run-id>.lunate.json`
and `<run-id>.baseline.json`, and `--arm merge` writes the committed `summary.json` and
`summary.md`. `--resume` reuses a completed Lunate instance run.

The orchestrator passes the run's remaining budget to each Lunate invocation as `--max-cost`, runs
mini-swe-agent on the same subset and model with its own cost limit, and takes every
resolved count from `swebench.harness.run_evaluation`. The summary records each arm's resolved
count, spend, steps, wall time, framing and tool selection, and spend and steps per resolved
instance, and each instance row's own resolved
verdict, spend, steps, tokens, search calls, framing, tools and `seconds`. When an instance's spend cannot be priced in either arm,
the run stops and the summary reports that instance as unpriced and the run total as unknown —
never the cap or a number above it. An unpriced row is never cap exhaustion: `capReached` is true only
when priced spend actually reached the cap, and the summary carries `pricedSpendUsd`, the
`unpricedInstances` and `capBasis` (`priced rows only` or `all rows priced`), which `summary.md` prints
beside the cap line. A mini-swe-agent trajectory whose `instance_cost` is missing or
non-positive is unpriced, not zero spend. Every arm's total is the number of instances it
attempted — one summary row per attempt — and the runner compares each arm's attempt count with the
sample it selected. mini-swe-agent runs one instance per invocation, so the official harness writes
one `*.<run-id>.json` per instance with `dataset_instances: 1`; the baseline arm sums those reports
across the arm instead of reading one of them, because a single report can only ever say one. It
selects them by the arm's whole run id (`<arm-prefix>-<instance>`), so a report from an arm whose id
starts with another's — `baseline-budget-plus` beside `baseline-budget` — is never counted in the
other arm's sum. When
any arm attempted fewer instances than the sample — a cost or unpriced-instance stop leaves an arm
short — the runner exits 1, `summary.json` records `failed: true` with the `shortArms`, each arm
carries `attempted`, `sampleSize`, `failed` and its `shortfall`, and `summary.md` marks the row
`failed (n of N)` and names the failed arms. A run where every arm attempted every selected
instance exits 0; the sample is the selected subset, so a `--limit` smoke run is complete when every
arm attempts those instances. The committed `eval/swebench/summary.json` and
`summary.md` are the evidence, and each instance row's `workDir` points at the committed evidence
under `eval/swebench/runs/<run-id>/`: that instance's `predictions.jsonl` and, when it submitted a
patch, the official `report.json`. The orchestrator's default `--work-dir` is
`eval/swebench/runs`, so a new run's links resolve in a checkout; trajectories and logs stay out of
git (`.gitignore` there), the predictions and official per-instance reports are committed
deliberately.

A paired overlay run reports where its steps went. `summary.md` adds an `In / out tokens` column and
an `Explore / edit / verify / after-fix` step split to each arm's row, a `Steps and tokens by phase`
table carrying each phase's steps and token lanes, and — when two of the definition's arms differ
only in the `printOverlay` row — an `ADR-0048 gate` section. The phase split is read from the run's
own event stream (`scripts/eval/swebench_phases.py`): a step is one model call; a step that issued
`edit` or `write` is `edit`; a step after the run's first edit that ran a test command is `verify`;
the steps before that first edit are `explore`, where a test run is the reproduction the workflow
asks for first rather than a verification; and the steps left after it are `after-fix`. The four
counts therefore add up to the arm's steps. The gate pairs an on arm with the off arm of the same
model and tier, compares only the instances both arms ran, counts what the on arm gained and lost,
and passes a pair only with at least three gains and no more than one loss (ADR-0048 decision 6); a
short or failed arm leaves its pair without a verdict. Beside each pair's gained and lost counts
the report carries a paired McNemar result over the shared instances: the two-sided exact binomial
p-value below 25 discordant pairs and the continuity-corrected chi-square p-value at 25 or more.
When one arm ran fewer instances than the other, the test uses only the intersection and the report
names the omitted instances. A definition may name the `reference` line
the comparison is read against — its name, resolved count, steps and phase steps — and the report
prints it there, because a `-p` overlay is measured against the unframed arm while the line it
reproduces (`1044-frontier-framed` for the print overlay) is the reference, never the base. Every
print-mode arm runs the mode's four work tools, so the on and off arms differ only in the overlay
section the row selects; the tool limit is not a second variable.

The same report measures the edit tool's own refusals: a `Failed edits` column beside each arm's
steps prints the arm's failed edit steps over its edit steps, and `summary.json` carries the pair as
`editSteps` and `failedEditSteps`. A step counts once as an edit step when it issued `edit` or
`write` — the same step the `edit` phase counts, so the denominator is that phase's count — and
once as a failed edit step when every one of those calls returned an error: a step that issued a
refused edit and an applied one is an edit step, not a failed one. The counts are read from the same
event stream as the phase split: a `tool_call_start` naming `edit`/`write` opens the call and the
`tool_call_result` whose `isError` is set closes it as a failure. A malformed edit call whose
arguments were repaired carries the repaired JSON in `tool_call_args` and a non-error result, so it
counts as a normal successful edit step; one whose arguments could not be repaired keeps the raw
fragment and an error result, so it counts as a failed edit step. An arm whose rows carry no
edit-step counts (mini-swe-agent) reports the rate as `unknown`, never as zero, exactly like its
token lanes. A merge pass carries the arm's recorded counts through unchanged, so a run tree written
before the column existed renders `unknown` (issue #1146). The measured rate is read from the next
run's summary, per arm, beside its step totals; no run data is committed here.

A run's numbers are only evidence if they name the build that produced them. Each instance's script
probes `/opt/lunate/lunate --version` before the agent starts, into `<instance-id>/lunate-version.txt`,
and the instance's `run.json` entry records that output's first line as `lunateVersion` — the
build's own version string, which carries the commit it was published from. A probe that printed
nothing leaves the record absent and never fails the instance. `summary.md` prints the recorded
build in a `Build` column, beside the expected head the run recorded — the checkout's `HEAD` when
the run started, or the commit `--expect-head <commit>` named — as `summary.json`'s `expectedHead`.
An arm whose build names another commit is flagged in the report, and an arm that recorded none
reads `absent`, never as a match: a build is the expected head only when every row recorded one that
names it. A mismatched build does not fail the run — the rows are real numbers from another binary,
and the flag is where that is read. `--arm merge` re-reads the head from the arm files, so a later
merge still speaks about the build the run measured rather than the checkout re-merging it.

On an arm64 host running the official `linux/amd64` images under QEMU, export
`DOTNET_EnableWriteXorExecute=0`; the adapter sets invariant globalization itself because the
images have no ICU.

## The prose doc-search eval

`semantic_search` was called zero times on SWE-bench code instances (#1028); the prose case is
measured separately, with questions whose answers are a requirement in `openspec/specs/`, a decision
in `adr/` or a section of `docs/`.

- The set is [`eval/doc-search/questions.json`](doc-search/questions.json): 25 questions, each with
the repository-relative file and the section heading that answers it, phrased differently from the
heading. A test asserts every question names a file and section that exist.
- The arms are data in [`eval/doc-search/run.json`](doc-search/run.json): `tool-off`,
`tool-off-grep-hint` (the same configuration plus a prompt hint to locate with `grep`/`find` first),
`tool-off-small-class` (the same configuration plus a prepared home that sets the chat profile's
`promptClass` to `small`, so the product's own small-class overlay carries the locator line),
`tool-on` (a prepared `LUNATE_HOME` enabling the tool and binding `usages.embeddings`) and
`tool-on-hint` (the same home plus a prompt hint to locate with `semantic_search` first), all on the
budget model, under one US$2.00 cap. A hint is read by what it points at — an off arm may carry a
grep hint, a hint that points at `semantic_search` needs the tool on — and the summary records the
locator each arm's hint names and the prompt class it ran with.
- `scripts/eval/doc_search.py` runs every arm on every question in this checkout and writes each
question's answer and record plus `summary.json` / `summary.md` to
`eval/doc-search/runs/<run-id>/`. Per question and per arm it records the right file/section, steps,
input/output tokens, spend and `semantic_search` calls. Only the summary and the answers are meant
to be committed; the index cache and raw trajectories are ignored.

The command and the measurement fields are documented in
[`docs/dev/eval/doc-search.md`](../docs/dev/eval/doc-search.md).

## Row schema

`results.csv` header (committed once): `date,phase,tool,model,tasks,passed,pass_rate,steps,total_tokens,seconds,edit_tiers,notes`.

One row per suite run: ISO date (UTC), phase, tool (`lunate`, `claude` or `opencode`), the exact model id (for claude, the model the CLI reported), task and pass counts, `pass_rate` with three decimals, summed steps/tokens/seconds, the distinct edit tiers (`;`-separated, `none` when no edit ran, `n/a` for tools without a tier concept), and `notes` naming failed tasks. Rows are written with Python's `csv` module, so quoting is exact and the decimals are invariant.
