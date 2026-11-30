## 1. Tests first

- [x] 1.1 Add a test that the pinned baseline command runs an alias whose provider LiteLLM bills from
      its price map (`opencode_go`), and that `eval/swebench/litellm-models.json` prices exactly that
      alias under the same provider key — so a command and a registry cannot drift apart.
- [x] 1.2 Add a test that the registry's per-token input, output and cache-read rates for the
      baseline's model equal the rates the Lunate arms' catalog charges for `opencode-go/…`, and that
      every registry key of that model carries the same rates.
- [x] 1.3 Add a test that the baseline environment forwards `OPENCODE_GO_API_KEY` under its own name
      (the `opencode_go` provider's credential) and passes the run's `--docker` engine as
      `MSWEA_DOCKER_EXECUTABLE`, while `MSWEA_COST_TRACKING` stays `default`.
- [x] 1.4 Keep the short-arm failure and aggregation tests green: an unpriced baseline row still stops
      the arm, the run exits 1 and the summary records the shortfall, while a complete arm exits 0.

## 2. The arm's price

- [x] 2.1 Add `opencode_go/deepseek-v4.1-flash` to `eval/swebench/litellm-models.json` at the Lunate
      catalog's rates (`litellm_provider: opencode_go`), leaving the existing keys at the same rates.
- [x] 2.2 Change the pinned baseline's model alias in `eval/swebench/run.json` to
      `opencode_go/deepseek-v4.1-flash` and forward `OPENCODE_GO_API_KEY` under its own name.
- [x] 2.3 Record in `baseline_command()` why the alias names `opencode_go`: LiteLLM bills a
      provider-stated `usage.cost` before the price map, OpenCode Go's is the plan's zero charge, and
      mini-swe-agent aborts an instance whose call cost is not positive.

## 3. The arm's container engine

- [x] 3.1 Pass the run's engine (`--docker`) to mini-swe-agent as `MSWEA_DOCKER_EXECUTABLE` in
      `baseline_environment()`, keeping `MSWEA_COST_TRACKING=default`.
- [x] 3.2 Update the session-header comment in `eval/swebench/mini-swe-agent.yaml` to match the
      `opencode_go` provider.

## 4. Docs and gates

- [x] 4.1 State the `docker` shim requirement and the `MSWEA_DOCKER_EXECUTABLE` route in
      `eval/README.md`, next to the arm command, and explain the `opencode_go` alias and its registry
      price.
- [x] 4.2 Run the touched test classes, `openspec validate --all --strict` and
      `dotnet csharpier check .`.
- [x] 4.3 Add the change line to `changes/1076.md` and archive the change as the last commit.
