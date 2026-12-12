# Run evidence — 1153-edit-rate

This directory holds the next-run measurement the edit-tool change asks for (#1146, #1153): the
failed-edit rate of the new edit tool on `eval/swebench/frontier.json`'s Lunate arm. The run used the
`linux-x64` single-file build of this branch, the official `swebench/*` instance images on
`linux/amd64`, and the image's own `/testbed`; each instance's patch went through the official
`swebench.harness.run_evaluation`.

## The build this measured

Every instance's `run.json` records the build it ran as `lunateVersion`, and each instance
directory carries the same string in `lunate-version.txt`, written by that binary's own `--version`
inside the image before the agent started. All four instances record
`0.9.0+674addf54d14fa7c282c78d67f8fb5da51748f84`: the branch head the binary was published from.
The `--version` text is the informational version the build stamps from the commit it was compiled
from (`src/Lunate.Coding/Cli/ProductVersion.cs`), so the measurement names the implementation that
produced it rather than relying on the reader to trust a note. No `src/` file changed after that
commit — `git diff --stat 674addf5..HEAD -- src/` is empty — and the commits after it carry the
harness change that records this version and the documentation that reads it.

An earlier version of this directory held a run whose binary predated the change: its trajectories
still reproached the model with the old refused tier and carried no excerpt, so it measured the
former tool. That run was replaced by this one, which is what the review asked for.

## The measured rate

| Instance | Edit steps | Failed edit steps | Resolved |
| --- | --- | --- | --- |
| `astropy__astropy-12907` | 2 | 0 | yes |
| `django__django-11095` | 7 | 0 | yes |
| `django__django-11211` | 6 | 1 | yes |
| `django__django-11477` | 5 | 2 | no |
| **Total** | **20** | **3** | **3/4** |

**Failed edit steps over edit steps: 3/20 (15.0%).** The reference line this run is read against,
#1139's 25-instance overlap, stood at 30/117 (26.0%). `summary.json` / `summary.md` are the
orchestrator's own report and print the pair in the `Failed edits` column.

The sample is four of the 27 instances — `astropy__astropy-12907`, `django__django-11095`,
`django__django-11211` and `django__django-11477`, the four this measurement covers — not the full
27 and not a prefix of it. Four instances cannot resolve a difference of a few points: the same four
instances were measured repeatedly on this build and the pair moved over `5/17`, `6/28`, `9/20` and
this run's `3/20` on model nondeterminism alone, so `15.0%` is this run's number, not a claim that
the rate fell below the reference. Its 3/4 resolved and $0.0252 spend are a sample too, as is its
102 steps. The baseline arm was not run: mini-swe-agent records no edit-call stream, so its rate is
`unknown` by contract.

## How it was run

```
dotnet publish src/Lunate.Coding -c Release -r linux-x64 --self-contained true \
  -p:PublishSingleFile=true -o <publish-dir>

OPENCODE_GO_API_KEY=<credential> \
python3 scripts/eval/swebench_run.py \
  --config <four-instance config> \
  --arm lunate \
  --lunate-bin <publish-dir>/lunate \
  --docker <podman-remote-wrapper> \
  --eval-python <venv-with-swebench>/bin/python \
  --work-dir <scratch-work> \
  --summary-dir <scratch-summary> \
  --run-id 1153-edit-rate
```

The wrapper forwards to an already-running Podman machine:
`podman --remote --url unix://<machine-api.sock> "$@"`. The credential was passed through as the
arm's `OPENCODE_GO_API_KEY`; no credential is stored in this tree.

## Layout

| Path | Contents |
| --- | --- |
| `summary.json`, `summary.md` | The combined four-instance report, including `editSteps` and `failedEditSteps`. |
| `lunate/semantic-search-off-<instance>/` | That instance's arm directory: `official-results.json`, `predictions.jsonl`, `run.json`, `evaluation.log` and the committed per-instance evidence. |
| `lunate/semantic-search-off-<instance>/<instance>/trajectory.jsonl` | The run's event stream, the same stream the phase split and the failed-edit rate are read from. |
| `lunate/semantic-search-off-<instance>/<instance>/lunate-version.txt` | The build that instance ran, as its binary printed it for `--version`. |
| `lunate/semantic-search-off-<instance>/<instance>/patch.diff` | The working-tree patch the official harness scored. |
| `lunate/semantic-search-off-<instance>/logs/run_evaluation/` | The official report, test output and instance log. |
