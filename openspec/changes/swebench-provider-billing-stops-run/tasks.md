## 1. Tests first

- [ ] 1.1 Add `swebench_infra` tests: a `run_error` carrying `HTTP 402` classifies as `billing`
      with status 402 and the provider's message; a `lunate: Run failed: HTTP 401 …` log line
      classifies as `auth`; a rate limit, a model error and a 402 inside a tool result classify as
      none.
- [ ] 1.2 Add `swebench_budget` tests over a local stub payload: OpenRouter credits become
      `remainingUsd` and `$2.46` is below a `$3.00` cap; the refusal names both numbers; an
      opencode-go usage payload with rolling/weekly/monthly percent and `resetsAt` becomes the
      binding window's remaining percent and reset time; an exhausted quota refuses; a non-200
      answers with its own error.
- [ ] 1.3 Add the acceptance test: a three-instance sample whose first instance's trajectory is a
      stubbed `Run failed: HTTP 402`, run through `swebench_run.main` with a fake adapter, exits
      nonzero, `summary.json` carries the top-level `infraFailure` and the pre-flight's `remaining`,
      `summary.md` prints it, and only the first instance has a row.
- [ ] 1.4 Add a `run_arm` test that an in-flight instance finishes, the next instance is not started
      and the arm keeps its attempted/sample counts; and a `render_markdown` test for the
      infrastructure line.
- [ ] 1.5 Add a `main` test that a stubbed balance below the cap refuses before any instance and
      names both numbers; and a definition test that the pinned `run.json` names the card's two
      endpoints.
- [ ] 1.6 Add an adapter test: an instance whose trajectory records the 402 is marked with an
      `infraFailure` in `run.json`, and a multi-instance selection starts no further container.

## 2. Classification and balance

- [ ] 2.1 Add `scripts/eval/swebench_infra.py` with `classify_infra_failure(message)` and
      `instance_infra_failure(trajectory, log)`.
- [ ] 2.2 Add `scripts/eval/swebench_budget.py` with the credits/quota parsers, the balance request
      over a `fetch` seam, and `balance_refusal(record, cap)`.
- [ ] 2.3 Validate the definition's `providerBalance` table and name the two card endpoints in
      `eval/swebench/run.json`.

## 3. The run stops

- [ ] 3.1 Add `preflight_balance` to `swebench_run.py`, call it from `main` before the first
      instance and record its result under the run tree and on the arm files.
- [ ] 3.2 Record the adapter's per-instance `infraFailure`, print it, and stop its selection after
      one.
- [ ] 3.3 Carry the failure through `read_lunate_row`, the `run_arm` loop, the arm summary and
      `merge`, replacing `exit 1`/`empty patch` on the row.
- [ ] 3.4 Render the top-level infrastructure failure and the unchecked-balance record in
      `summary.md`.

## 4. Docs and gates

- [ ] 4.1 Document the balance pre-flight and the infrastructure stop in `eval/README.md`.
- [ ] 4.2 Run the touched test classes, `openspec validate swebench-provider-billing-stops-run
      --strict`, and `dotnet csharpier check .`.
- [ ] 4.3 Add the change line to `changes/<pr>.md` and archive the change as the last commit.
