# Run evidence — 1153-edit-rate

This directory holds the next-run measurement the edit-tool change asks for (#1146, #1153): the
failed-edit rate of the new edit tool on `eval/swebench/frontier.json`'s Lunate arm. The run used
the `linux-x64` single-file build of this branch, the official `swebench/*` instance images on
`linux/amd64`, and the image's own `/testbed`; each instance's patch went through the official
`swebench.harness.run_evaluation`.

The sample is the first four instances of the 27-instance subset — `astropy__astropy-12907`,
`django__django-11095`, `django__django-11211` and `django__django-11477` — not the full 27. It
measures the edit tool, not the 27-instance comparison: the arm resolved 3 of 4 and spent $0.0402
of the $7.50 cap, and those figures stay a sample, not a claim about the whole subset. The baseline
arm was not run: mini-swe-agent records no edit-call stream, so its rate is `unknown` by contract,
and it would not add to the measurement.

## The measured rate

| Instance | Edit steps | Failed edit steps | Resolved |
| --- | --- | --- | --- |
| `astropy__astropy-12907` | 2 | 0 | yes |
| `django__django-11095` | 5 | 1 | yes |
| `django__django-11211` | 5 | 1 | yes (`exit 2` after the fix) |
| `django__django-11477` | 8 | 2 | no |
| **Total** | **20** | **4** | **3/4** |

**Failed edit steps over edit steps: 4/20 (20.0%).** The reference line this run is read against,
#1139's 25-instance overlap, stood at 30/117 (26.0%). The per-instance rows and their trajectories
are committed beside this file; `summary.json` / `summary.md` are the orchestrator's own report and
print the pair in the `Failed edits` column.

## How it was run

```
dotnet publish src/Lunate.Coding -c Release -r linux-x64 --self-contained true \
  -p:PublishSingleFile=true -o <publish-dir>

OPENCODE_GO_API_KEY=<credential> \
python3 scripts/eval/swebench_run.py \
  --config eval/swebench/frontier.json \
  --arm lunate \
  --limit 4 \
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
| `lunate/semantic-search-off-<instance>/<instance>/patch.diff` | The working-tree patch the official harness scored. |
| `lunate/semantic-search-off-<instance>/logs/run_evaluation/` | The official report, test output and instance log. |
