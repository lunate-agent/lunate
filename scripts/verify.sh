#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "${SCRIPT_DIR}/lib.sh"
. "${SCRIPT_DIR}/test-parallel.sh"

cd "${SCRIPT_DIR}/.."

VERIFY_START_EPOCH="$(date +%s)"

# Which gate to run. `full` is the whole thing (build, publish, both test passes, install/tool
# roundtrips, formatting, public API); `docs` is the prose profile, and it deliberately runs no
# build and no test; `platform` is the platform-independent half of `full` — formatting, docs,
# public API and the OpenSpec tree — so the OS legs stop paying for it on every machine and one
# Linux job proves it once. The three are a closed set: a typo must fail here rather than quietly
# run the longest gate or, worse, the shortest one.
#
# --shard i/n (default 1/1) partitions the test projects of lunate.slnx across n legs by recorded
# weight (see scripts/test-parallel.sh and scripts/verify-shard-weights.tsv): the unit is one project,
# both culture passes run in the same shard, and projects are placed largest-first, so no leg carries
# a whole slow suite beside four light ones and every project is in exactly one shard.
# Shard 1 also runs the non-test steps, shards > 1 run the build they need plus their slice of both
# test passes only. CI sharding: the `verify` matrix jobs in .github/workflows/ci.yml pass one --shard
# each, and every shard must be green.
# The platform-independent steps are skipped in a CI OS leg (VERIFY_SKIP_PLATFORM_CHECKS=1),
# because the `platform` job in ci.yml owns them there; locally the default still runs them.
PROFILE="full"
SHARD_I=1
SHARD_N=1
while [ $# -gt 0 ]; do
  case "$1" in
    --profile)
      PROFILE="${2:-}"
      shift 2
      ;;
    --profile=*)
      PROFILE="${1#*=}"
      shift
      ;;
    --shard)
      if [ $# -lt 2 ]; then
        echo "verify: --shard requires a value (usage: --shard <i>/<n>)" >&2
        exit 2
      fi
      shard_parsed="$(shard_spec_parse "$2")" || exit 2
      SHARD_I="${shard_parsed%% *}"
      SHARD_N="${shard_parsed#* }"
      shift 2
      ;;
    --shard=*)
      shard_parsed="$(shard_spec_parse "${1#--shard=}")" || exit 2
      SHARD_I="${shard_parsed%% *}"
      SHARD_N="${shard_parsed#* }"
      shift
      ;;
    *)
      echo "verify: unknown argument '$1' (usage: verify.sh [--profile docs|full|platform] [--shard <i>/<n>])" >&2
      exit 2
      ;;
  esac
done
case "$PROFILE" in
  docs | full | platform) ;;
  *)
    echo "verify: unknown profile '$PROFILE' (expected docs, full or platform)" >&2
    exit 2
    ;;
esac

BUDGET_MS="${BUDGET_MS:-150}"
# Whether a budget breach fails this leg. macOS shared runners are bimodal: the floor is ~80-240 ms
# when the machine is quiet and ~310-330 ms when it is not, which no single budget separates from a
# real regression. The leg still measures and prints (and uploads) the number; enforcement belongs to
# a leg that does nothing else, which is what `perf (macos-latest)` in ci.yml exists for.
STARTUP_BUDGET_ENFORCE="${STARTUP_BUDGET_ENFORCE:-1}"
CONFIGURATION="${CONFIGURATION:-Release}"
PUBLISH_DIR="artifacts/publish"

# Slots per test pass. The two culture passes run beside each other, so the
# machine sees at most 2 x JOBS test processes (4 by default) instead of the
# unbounded fan-out of a solution-wide test run.
JOBS="${LUNATE_VERIFY_JOBS:-0}"
case "$JOBS" in
  '' | *[!0-9]*)
    echo "verify: LUNATE_VERIFY_JOBS must be a positive integer" >&2
    exit 1
    ;;
esac
if [ "$JOBS" -lt 0 ]; then
  echo "verify: LUNATE_VERIFY_JOBS must be zero or a positive integer" >&2
  exit 1
fi

# Assemblies that spawn processes or manipulate process-wide state keep a
# serial lane inside a pass; see scripts/test-parallel.sh for the measurement
# that backs the choice. The compile tests spawn the published single-file
# binary and restore a reference pack with it, so they own their lane too.
SERIAL_TEST_PROJECTS="Lunate.Coding.Tests Lunate.Coding.Process.Tests Lunate.Agent.Tests Lunate.Extensibility.Compile.Tests"

# English-first gate output: pin the dotnet CLI / test-runner UI language so
# localized toolchain text never leaks into logs on non-English machines. Only
# UI strings are pinned — the de-AT pass below still sets the TEST culture via
# LANG, and the product itself must behave identically under any machine culture.
export DOTNET_CLI_UI_LANGUAGE="${DOTNET_CLI_UI_LANGUAGE:-en}"
export MSBUILDDISABLENODEREUSE=1

RID="${RID:-$(detect_rid verify)}"
BINARY="${PUBLISH_DIR}/${RID}/lunate"
if [ "${RID#win}" != "$RID" ]; then
  BINARY="${BINARY}.exe"
fi

# Every step reports its own duration, so the gate's wall time can be attributed (and the shard
# work measured before/after) without reading runner logs line by line.
STEP_NAME=""
STEP_START=0
report_step() {
  if [ -n "$STEP_NAME" ]; then
    printf -- '--- %s: %ss\n' "$STEP_NAME" "$(( $(date +%s) - STEP_START ))"
  fi
}
step() {
  report_step
  STEP_NAME="$1"
  STEP_START="$(date +%s)"
  printf '\n==> %s\n' "$1"
}

# Runs a test pass and fails when it executed zero tests: a discovery
# regression (runner or argument drift) must never look green in CI. The MTP
# summary line is "total: N"; a missing or zero count is a failure.
#
# Output goes to a file and is printed when the command ends — not through a
# pipe. `tee` ends only at EOF, and EOF needs every writer of the pipe to
# close; build workers (MSBuild node reuse, the compiler server) inherit the
# pipe and can outlive the command by design, stalling the step for minutes on
# Windows CI (probe-verified: VBCSCompiler alone held a captured pass open for
# 3m16s). A file has no such dependency: the step ends when the command ends.
# One retry, recorded — the flake budget. A test that fails once and passes on the immediate retry
# does not block the merge; it is written to the ledger (the weekly flake batch fixes them, worst
# first). A failure that repeats is a real failure and fails the gate as before.
#
# The ledger reads the pass's own output through strip_ansi, for the same reason the check run does: on
# GitHub Actions the runner colors the failing line, and a ledger that named "unknown" for every CI flake
# is a batch nobody can fix (#954).
record_flake() {
  local label="$1" output="$2"
  local ledger="${LUNATE_FLAKE_LEDGER:-${GITHUB_WORKSPACE:-$PWD}/.artifacts/flake-ledger.jsonl}"
  local first
  first="$(strip_ansi < "$output" |
    grep -m1 -E '^[[:space:]]*(failed|xunit\.v3[^ ]* failed|\[FAIL\])' |
    sed -e 's/^[[:space:]]*//' -e 's/^failed[[:space:]]*//' || true)"
  mkdir -p "$(dirname "$ledger")"
  python3 - "$ledger" "$label" "$first" <<'PY'
import datetime, json, platform, sys
path, label, first = sys.argv[1:4]
entry = {
    "date": datetime.date.today().isoformat(),
    "leg": platform.system().lower(),
    "step": label,
    "test": first or "unknown",
}
with open(path, "a", encoding="utf-8") as handle:
    handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
PY
  echo "FLAKE: ${label} — passed on retry: ${first:-unknown test}"
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "- flake: ${label} (${first:-unknown test}) passed on retry" >> "$GITHUB_STEP_SUMMARY"
  fi
}

# Every gate run writes the wall time of each test project it ran, beside the shard's own record, so a
# later change refreshes scripts/verify-shard-weights.tsv from a real run instead of estimating it
# (#789). `VERIFY_TIMING_PASS` names the culture pass for the call.
#
# A recorder failure is a visible warning, never a red gate: timings are telemetry, not a product
# check, so a run whose recorder breaks must still be green. The warning carries what failed and what
# happens next — the partition keeps planning from scripts/verify-shard-weights.tsv, whose rows are
# the last known weights this run did not manage to refresh — and it goes to the job log and, on CI,
# to the step summary where a reader looks first (#789).
record_project_times() {
  local log="$1" pass="$2" warning
  if ! bash "${SCRIPT_DIR}/shard-weights.sh" record \
    --rid "$RID" \
    --shard "$SHARD_I" \
    --shard-count "$SHARD_N" \
    --pass "$pass" <"$log"; then
    warning="verify: could not record the ${pass} pass's per-project wall times - the shard plan keeps the last known weights from scripts/verify-shard-weights.tsv"
    echo "$warning" >&2
    if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
      echo "- ${warning}" >>"$GITHUB_STEP_SUMMARY"
    fi
  fi
  return 0
}

# `VERIFY_TIMING_PASS` is set only around the two pass commands. A pass that fails still ran its
# projects, so its recorder runs on the failure branch too rather than being lost to the exit (#789).
record_project_times_if_configured() {
  if [ -n "${VERIFY_TIMING_PASS:-}" ]; then
    record_project_times "$1" "$VERIFY_TIMING_PASS"
  fi
}

run_tests() {
  local label="$1"
  shift
  local output first_output status total attempt=1
  output="$(mktemp "${VERIFY_TMP_ROOT}/out.XXXXXX")"
  first_output="$(mktemp "${VERIFY_TMP_ROOT}/first.XXXXXX")"
  while :; do
    set +e
    "$@" > "$output" 2>&1
    status=$?
    set -e
    total="$(grep -oE 'total: [0-9]+' "$output" | tail -n 1 | grep -oE '[0-9]+' || true)"
    if [ "$status" -eq 0 ] && [ -n "$total" ] && [ "$total" -gt 0 ]; then
      break
    fi
    if [ "$attempt" -eq 1 ]; then
      echo "verify: ${label} failed once (exit ${status}) — retrying once under the flake budget" >&2
      cp "$output" "$first_output"
      tail -n 15 "$output" >&2 || true
      attempt=2
      continue
    fi
    cat "$output"
    record_project_times_if_configured "$output"
    if [ "$status" -ne 0 ]; then
      # The names go out before the exit, so the run's check run carries the test the leg failed on and
      # not only the step (see report_failed_tests in lib.sh). #942's step report is already in the EXIT
      # trap by then; this is the other half of the same triage. The first attempt's output goes with the
      # final one -- a first attempt that failed on a test and a retry that printed none still names the
      # test -- and the pass's own exit status goes with them: a pass that named no test at all is
      # attributed by its modules and its verdict, not by the gate's exit 1 (#951).
      report_failed_tests "$label" "$status" "$output" "$first_output"
      rm -f "$output"
      echo "verify: ${label} failed twice in a row (exit ${status}) — not a flake" >&2
      exit 1
    fi
    rm -f "$output"
    echo "verify: ${label} executed zero tests — test discovery regression?" >&2
    exit 1
  done
  cat "$output"
  if [ "$attempt" -eq 2 ]; then
    record_flake "$label" "$first_output"
  fi
  record_project_times_if_configured "$output"
  rm -f "$output" "$first_output"
}

# The pooled runner writes one log per (project, culture pass) instead of one pass log: concatenate
# this pass's logs in queue order so the same parser sees every project the pass ran, whether it passed,
# failed, or produced no result at all (#789).
record_pooled_project_times() {
  local dir="$1" order="$2" pass="$3" combined item index log
  combined="$(mktemp "${VERIFY_TMP_ROOT}/pooled.XXXXXX")"
  while IFS= read -r item; do
    index="${item%%:*}"
    log="${dir}/${index}.log"
    if [ -f "$log" ]; then
      cat "$log" >>"$combined"
    fi
  done < <(verify_test_queue "$order" | verify_shard_queue "$pass")
  record_project_times "$combined" "$pass"
  rm -f "$combined"
}

VERIFY_TMP_ROOT=""

# One scratch root per run, created and registered at top level — never inside a
# command substitution. The old design registered each dir from inside
# `verify_tmp` called via `$(...)`, so the registration happened in a subshell
# and the cleanup never saw the dirs: every run leaked its ~0.7 GB staging dirs
# even on success. verify_tmp now hands out subdirs inside this root.
VERIFY_TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/lunate-verify.XXXXXX")"

# Stale scratch sweep: a hard-killed run (timeout kill, closed terminal —
# anything that bypasses the traps below) can leave a lunate-verify.* root
# behind; remove ones older than 4 hours. A live gate run never lasts that
# long, and the name-prefix is ours by attribution. (Older anonymous tmp.*
# leftovers from before the prefix existed are swept by the Mac Mini's
# tmp-leak guard.)
find "${TMPDIR:-/tmp}" -maxdepth 1 -type d -name 'lunate-verify.*' -mmin +240 -exec rm -rf {} + 2>/dev/null || true

verify_tmp() {
  local dir
  dir="$(mktemp -d "${VERIFY_TMP_ROOT}/scratch.XXXXXX")"
  printf '%s\n' "$dir"
}

# A path that crosses into a native Windows process — a nuget.config value, LUNATE_HOME — has to
# be written the way Windows sees it: MSYS rewrites command arguments, never file contents or the
# environment, so a `/tmp/...` value points the CLI at C:\tmp and at a feed that is not there.
native_path() {
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -m "$1"
  else
    printf '%s\n' "$1"
  fi
}

# A feed path is written into an XML attribute of the nuget.config files the roundtrips hand
# `dotnet restore`, and a temp path may carry `&` (Windows allows it in a profile path) or `<`
# (valid on Unix): raw, the file is malformed XML and the restore fails before it can prove
# anything (#936). This is XML attribute encoding of the five characters an attribute may not
# carry raw, `&` first so the entities the others write survive. Character by character rather
# than a pattern substitution, because bash 5.2 expands an unquoted `&` in a replacement and bash
# 3.2 (macOS) does not. Parity with ConvertTo-XmlAttribute in scripts/verify.ps1.
xml_attribute() {
  local value="$1"
  local escaped=""
  local character
  local index
  for ((index = 0; index < ${#value}; index++)); do
    character="${value:index:1}"
    case "$character" in
      '&') escaped+='&amp;' ;;
      '<') escaped+='&lt;' ;;
      '>') escaped+='&gt;' ;;
      '"') escaped+='&quot;' ;;
      "'") escaped+='&apos;' ;;
      *) escaped+="$character" ;;
    esac
  done
  printf '%s' "$escaped"
}

verify_cleanup() {
  if [ -n "$VERIFY_TMP_ROOT" ] && [ -d "$VERIFY_TMP_ROOT" ]; then
    rm -rf "$VERIFY_TMP_ROOT"
  fi
  VERIFY_TMP_ROOT=""
}

# The shard's wall time lands in the run summary and in a tiny artifact, so a later shard-count
# change can see which leg is the pole without reading every runner log. A failed shard records
# too: the pole matters most on the red run. Timing is observability, not a gate condition, so a
# recorder problem is warned about instead of replacing the gate's own exit status.
record_wall_time() {
  local status="$1" seconds primary=""
  local -a primary_arg=()
  seconds=$(( $(date +%s) - VERIFY_START_EPOCH ))
  # Shard 1 owns the non-test steps, so its test phase is only part of its wall time. Recording the
  # rest is what lets the partition give that leg a `#primary` weight instead of pretending the
  # publish, the budgets and the roundtrips are free (#789).
  if [ "$SHARD_I" -eq 1 ] && [ -n "${VERIFY_TEST_SECONDS:-}" ] && [ "$seconds" -gt "$VERIFY_TEST_SECONDS" ]; then
    primary=$(( seconds - VERIFY_TEST_SECONDS ))
    primary_arg=(--primary "$primary")
  fi
  bash "${SCRIPT_DIR}/shard-timing.sh" record \
    --rid "$RID" \
    --shard "$SHARD_I" \
    --shard-count "$SHARD_N" \
    --profile "$PROFILE" \
    --seconds "$seconds" \
    --status "$status" \
    ${primary_arg[@]+"${primary_arg[@]}"} \
    --summary "${GITHUB_STEP_SUMMARY:-}" ||
    echo "verify: could not record the shard wall time" >&2
}

verify_exit() {
  local status=$?
  # First, because the rest of this handler is bookkeeping: a red leg must name the step it stopped
  # in before anything that could fail or be slow runs (see report_failed_step in lib.sh).
  report_failed_step "$STEP_NAME" "$status" "$(( $(date +%s) - STEP_START ))"
  record_wall_time "$status"
  verify_cleanup
  return "$status"
}

# The EXIT trap does the cleanup and records the wall time; route signals into a plain exit so a
# killed run still fires it. Without these, TERM/INT/HUP terminate bash without the EXIT trap and
# leave the full install-staging dir behind (~0.7 GB per run).
trap verify_exit EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# The docs profile: prose only. No build, no publish, no tests and no startup measurement, so a
# docs or proposal pull request cannot go red on a flake in the suite it never runs. What prose can
# break is (a) the generated regions drifting from the code they mirror, (b) the docs tree becoming
# a build input or a test's subject, (c) broken links, anchors, redirects or navigation, (d) ADR
# numbering and status, (e) Markdown lint, and (f) the OpenSpec tree.
# `openspec validate` dominates the wall clock.
docs_profile() {
  step "tools"
  if ! command -v python3 >/dev/null 2>&1; then
    echo "verify: python3 is required for the docs profile (scripts/docs-sync and scripts/docs-check); install Python 3 and re-run" >&2
    exit 1
  fi
  if ! command -v node >/dev/null 2>&1; then
    echo "verify: node is required for the documentation lint step; install Node.js (npx runs the pinned markdownlint-cli2)" >&2
    exit 1
  fi
  if ! command -v openspec >/dev/null 2>&1; then
    echo "verify: the openspec CLI is required for the docs profile; install the pinned version with: npm install -g @fission-ai/openspec@1.14.0" >&2
    exit 1
  fi

  step "generated docs regions"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_published_release.py"
  python3 "${SCRIPT_DIR}/docs-sync" --check --base "$(release_base)"

  step "docs links and navigation"
  python3 "${SCRIPT_DIR}/docs-check" --self-test
  python3 "${SCRIPT_DIR}/docs-check" --check

  step "ADR numbering"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_adr_numbers.py"
  python3 "${SCRIPT_DIR}/check-adr-numbers.py"

  step "ADR status records"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_adr_status.py"
  python3 "${SCRIPT_DIR}/check-adr-status.py"

  step "agent scratch paths"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_scratch_paths.py"
  python3 "${SCRIPT_DIR}/check-scratch-paths.py" --base "${GITHUB_BASE_SHA:-origin/main}"

  step "spec changes are archived"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_spec_archive.py"
  python3 "${SCRIPT_DIR}/check-spec-archive.py" --base "${GITHUB_BASE_SHA:-origin/main}"

  step "the cheap tree checks also run on main"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_tree_checks.py"

  step "changelog fragments"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_changelog_assemble.py"
  python3 "${SCRIPT_DIR}/changelog-assemble" --self-test
  python3 "${SCRIPT_DIR}/../tests/scripts/test_changelog_guard.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_release_workflow.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_release_contract.py"

  step "swebench adapter"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_adapter.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_adapter_preflight.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_collector_preflight.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_run.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_arms.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_budget.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_infra.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_pricing.py"

  # The prose doc-search eval's question set and three-arm harness are pure Python and drive a fake
  # Lunate binary, so the docs profile can run them beside the SWE-bench adapter's (#1063).
  step "doc-search eval"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_doc_search.py"

  # A run whose red jobs never acquired a runner is retried once instead of being filed as a code
  # failure: the workflow wiring and the reporter's deferral decision (#923). A red that ran is rerun
  # once before it is filed, by a workflow whose decision is the capacity decision's complement (#1072).
  step "the runner-capacity retry"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_ci_capacity_retry.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_ci_flake_retry.py"
  bash "${SCRIPT_DIR}/nightly-issue.sh" --self-test

  step "the Linux package feed"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_ci_apt_feed.py"

  step "docs are not build inputs"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_no_docs_references.py"
  bash "${SCRIPT_DIR}/no-docs-references.sh"

  step "docs lint"
  npx --yes markdownlint-cli2@0.23.3

  step "openspec"
  openspec validate --all --strict

  step "openspec skills are generated"
  bash "${SCRIPT_DIR}/check-openspec-skills.sh"

  echo "verify: OK (docs profile)"
}

if [ "$PROFILE" = "docs" ]; then
  docs_profile
  exit 0
fi

# The release version, exactly as release.yml gates the tag against it.
product_version() {
  sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' Directory.Build.props
}

sha256_file() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{ print $1 }'
  else
    shasum -a 256 "$1" | awk '{ print $1 }'
  fi
}

# The revision the two release-state checks are held to: the change's own base, not the world's. A
# release is published minutes before the channel pull request that carries its manifests and README
# line merges, so a tree that predates the release must not be red for it (#1174). CI passes
# GITHUB_BASE_SHA; origin/main is what every other --base check in this script uses, and a local run
# on a branch keeps it. The nightly passes none: a channel update that was never merged is still red
# within a day, which is the tree that keeps that window honest.
#
# A base has to be a revision the change did not itself produce. On `main` -- and on any manual
# dispatch of `main`, which supplies no `before` or pull request base -- the fallback `origin/main`
# is the checked-out head, so comparing the tree with it would see nothing moved and tolerate a
# channel update that never landed. GITHUB_BASE_STRICT=1 marks a ref's first push, which has no
# range before it. Both are the same verdict: when no readable base distinct from HEAD is known, the
# checks run strict. The rule lives here, once, so an event added later cannot bring the fallback
# back.
release_base() {
  if [ "${GITHUB_EVENT_NAME:-}" = "schedule" ] || [ "${GITHUB_BASE_STRICT:-0}" = "1" ]; then
    echo ""
    return
  fi
  local base="${GITHUB_BASE_SHA:-origin/main}"
  local base_sha head_sha
  base_sha="$(git rev-parse --verify --quiet "${base}^{commit}" 2>/dev/null || true)"
  head_sha="$(git rev-parse --verify --quiet "HEAD^{commit}" 2>/dev/null || true)"
  if [ -z "${base_sha}" ] || [ "${base_sha}" = "${head_sha}" ]; then
    echo ""
    return
  fi
  echo "${base}"
}

# The steps that do not depend on the operating system: packaging files, formatting, the generated
# docs regions, the link/navigation check, the guard that the docs tree is not a build input or a
# test's subject, markdownlint, the two agent-hygiene checks, the public
# API and — when the caller installed it — the OpenSpec tree. CI runs them once in the `platform`
# job; an OS leg skips them
# (VERIFY_SKIP_PLATFORM_CHECKS=1) because a second copy on every runner is cost, not depth. A local
# `verify.sh` run keeps the old behaviour and runs them as part of the full gate.
platform_checks() {
  local include_openspec="${1:-0}"

  step "packaging files"
  # Channel manifests carry the release archives' SHA-256 values, which exist only after
  # the tag. They legitimately stay at the previous stable release on a release pull
  # request; the post-tag channel PR moves them to the new release. The guard below
  # compares them with the newest *published* stable release and that release's
  # SHA256SUMS -- a tag whose release never attached assets is skipped, the same
  # definition docs-sync uses -- or, when the change did not move packaging/ against its
  # base, with the release the manifests name (`release_base`, #1174).
  for packaging_file in \
    packaging/homebrew/lunate.rb \
    packaging/scoop/lunate.json \
    packaging/winget/wdaniel1993.lunate.yaml \
    packaging/winget/wdaniel1993.lunate.locale.en-US.yaml \
    packaging/winget/wdaniel1993.lunate.installer.yaml; do
    if [ ! -f "$packaging_file" ]; then
      echo "verify: missing packaging file: ${packaging_file}" >&2
      exit 1
    fi
  done

  # The install roundtrip in the full profile sets LUNATE_INSTALL_BASE_URL to a local fixture, so it
  # proves the seam and never the default. The base a plain `sh install.sh` / `irm | iex` call falls back
  # to is the distribution spec's contract, so the two installers and the spec are compared here (#1165).
  step "install contract"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_install_contract.py"

  step "channel manifest guard self-test"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_published_release.py"
  python3 "${SCRIPT_DIR}/check-channel-manifests.py" --self-test

  # The base both release-state checks are held to is supplied by the job that runs this profile: on
  # a push to `main` `origin/main` is the pushed head, so a diff against it would prove nothing
  # (#1174).
  step "the release-state checks are held to the change's base"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_verify_base.py"

  step "channel manifests"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_fill_release_hashes.py"
  python3 "${SCRIPT_DIR}/check-channel-manifests.py" --root "$PWD" --base "$(release_base)"

  step "published channel version guard"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_channel_version.py"

  step "format"
  # CSharpier owns formatting; dotnet format keeps style and analyzer duties.
  dotnet csharpier check .
  dotnet format style lunate.slnx --verify-no-changes --no-restore
  dotnet format analyzers lunate.slnx --verify-no-changes --no-restore

  step "generated docs regions"
  python3 "${SCRIPT_DIR}/docs-sync" --check --base "$(release_base)"

  step "docs links and navigation"
  python3 "${SCRIPT_DIR}/docs-check" --self-test
  python3 "${SCRIPT_DIR}/docs-check" --check

  # A code pull request never runs the docs profile, and the docs tree becoming a test's subject came
  # from exactly such a pull request (#929), so the platform checks run the guard too.
  step "docs are not build inputs"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_no_docs_references.py"
  bash "${SCRIPT_DIR}/no-docs-references.sh"

  step "docs lint"
  if ! command -v node >/dev/null 2>&1; then
    echo "verify: node is required for the documentation lint step; install Node.js (npx runs the pinned markdownlint-cli2)" >&2
    exit 1
  fi
  npx --yes markdownlint-cli2@0.23.3

  # The ADR status check and both agent-hygiene checks run in the full profile too: a code pull
  # request can edit an ADR or close the bypasses (#241/#313) without ever running the docs profile.
  step "ADR status records"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_adr_status.py"
  python3 "${SCRIPT_DIR}/check-adr-status.py"

  step "agent scratch paths"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_scratch_paths.py"
  python3 "${SCRIPT_DIR}/check-scratch-paths.py" --base "${GITHUB_BASE_SHA:-origin/main}"

  step "spec changes are archived"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_spec_archive.py"
  python3 "${SCRIPT_DIR}/check-spec-archive.py" --base "${GITHUB_BASE_SHA:-origin/main}"

  # The wiring test for .github/workflows/tree-checks.yml: the cheap checks must run on every push
  # to main too, because a docs-only push skips the matrix and a check cannot fail there.
  step "the cheap tree checks also run on main"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_tree_checks.py"

  step "changelog fragments"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_changelog_assemble.py"
  python3 "${SCRIPT_DIR}/changelog-assemble" --self-test
  python3 "${SCRIPT_DIR}/../tests/scripts/test_changelog_guard.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_release_workflow.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_release_contract.py"

  # The wiring test for .github/workflows/ci-capacity-retry.yml and the reporter's deferral: a run whose
  # legs never acquired a runner is retried once instead of being filed as a code failure (#923).
  step "the runner-capacity retry"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_ci_capacity_retry.py"
  # And the flake half (#1072): a red run that ran is rerun once before it is filed, by a workflow whose
  # decision is the capacity decision's complement, so the two can never double-retry a run.
  step "the flake rerun before filing"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_ci_flake_retry.py"
  bash "${SCRIPT_DIR}/nightly-issue.sh" --self-test

  # The hosted image's Microsoft feed 403s before the Ubuntu archive is read (#1194); both apt
  # workflows drop the feed first.
  step "the Linux package feed"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_ci_apt_feed.py"

  step "swebench adapter"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_adapter.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_adapter_preflight.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_collector_preflight.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_run.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_arms.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_budget.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_infra.py"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_swebench_pricing.py"

  step "doc-search eval"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_doc_search.py"

  # The template roundtrip restores into a packages folder of its own, and this pins that plus the
  # restore behaviour it exists for (#932). It runs here rather than in the docs profile because it
  # restores a real package: the platform job is the one that has the SDK.
  step "the template roundtrip's packages folder"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_verify_contract_roundtrip.py"

  # A red leg names the step it failed in (#942): the job's log needs an account, the check run's
  # annotations do not, and a card that says only "Process completed with exit code 1" cannot be
  # triaged. The gate's own output is the only place that knows which step was running.
  step "a red leg names its failing step"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_verify_step_report.py"

  # Every test path records the per-project wall times the shard weights read: a pass that failed twice
  # and the opt-in pooled runner used to exit before the recorder (#789).
  step "every test path records its projects"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_verify_project_recording.py"

  # The same reader for the startup budget: a red `perf (macos-latest)` named only the step, while the
  # floor, median and budget it failed on were in the log (#950).
  step "a red startup budget names its measurement"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_perf_report.py"

  # The dedicated perf leg's gate is the relative regression against the previous release measured
  # beside the head; the absolute budget is information. Both the comparison and its report are pinned
  # here (#1077).
  step "the startup gate compares against the previous release"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_perf_comparison.py"
  # The job has to keep handing the comparison its reference; without it `perf.sh` is the absolute gate
  # again, silently.
  python3 "${SCRIPT_DIR}/../tests/scripts/test_perf_workflow.py"

  # And the same reader for the gate's own self-tests: a red `Gate self-tests` on macOS named only the
  # step, so the check that failed could not be read from the check run (#1058).
  step "a red gate self-test names its check"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_gate_self_test_report.py"

  # The shard-weight recorder's self-test ran under the macOS runner's trailing-slash `TMPDIR`, which
  # made every fixture path differ from `PWD` by a `//` and reddened the macOS gate alone (#1058).
  step "the shard-weight recorder survives the macOS TMPDIR"
  python3 "${SCRIPT_DIR}/../tests/scripts/test_shard_weights.py"

  step "public API"
  if ! check_shipped_api_unchanged; then
    exit 1
  fi

  if [ "$include_openspec" = "1" ]; then
    step "openspec"
    if ! command -v openspec >/dev/null 2>&1; then
      echo "verify: the openspec CLI is required for the platform profile; install the pinned version with: npm install -g @fission-ai/openspec@1.14.0" >&2
      exit 1
    fi
    openspec validate --all --strict

    step "openspec skills are generated"
    bash "${SCRIPT_DIR}/check-openspec-skills.sh"
  fi
}

# The platform profile: exactly the checks above, on one Linux runner. It needs a restore (not a
# build) for `dotnet format --no-restore` and the pinned tool set for CSharpier.
platform_profile() {
  step "tools"
  if ! command -v python3 >/dev/null 2>&1; then
    echo "verify: python3 is required for the platform profile (scripts/docs-sync and scripts/docs-check)" >&2
    exit 1
  fi
  if ! dotnet tool restore; then
    echo "verify: dotnet tool restore failed; CSharpier is pinned in .config/dotnet-tools.json" >&2
    exit 1
  fi
  platform_checks 1
  report_step
  echo "verify: OK (platform profile)"
}

# The steps every non-test gate duty belongs to: tools, build, publish and the startup
# budget. Shard 1 owns them; shards > 1 skip them (they run only the build they need plus
# their slice of the test phase), because publishing, budget measuring and the install/tool
# roundtrips are lane work, and a second copy of each proof is noise, not depth.
verify_primary_before_tests() {
  step "tools"
  # CSharpier is pinned in .config/dotnet-tools.json; restore makes it available locally.
  if ! dotnet tool restore; then
    echo "verify: dotnet tool restore failed; run it from the repository root to install CSharpier (pinned in .config/dotnet-tools.json)" >&2
    exit 1
  fi
  if ! dotnet csharpier --version >/dev/null 2>&1; then
    echo "verify: csharpier not found; install it with: dotnet tool restore" >&2
    exit 1
  fi

  step "build"
  dotnet build lunate.slnx -c "$CONFIGURATION" --nologo

  step "provider runtime assets"
  # Providers are compile-private to Lunate.Ai, but their runtime assets must reach
  # the app output or provider construction fails at run time.
  for assembly in Anthropic OpenAI Microsoft.Extensions.AI; do
    if [ ! -f "src/Lunate.Coding/bin/${CONFIGURATION}/net11.0/${assembly}.dll" ]; then
      echo "verify: ${assembly}.dll is missing from the Lunate.Coding build output" >&2
      exit 1
    fi
  done

  # Publish and measure the startup budget BEFORE the test suite: the same gate, taken on a
  # quiet machine. Measured after fifteen minutes of tests, the 300 ms median is reading the
  # runner's thermal and scheduler state, not the product (ADR-0005 keeps the budget itself).
  step "publish (${RID})"
  dotnet publish src/Lunate.Coding/Lunate.Coding.csproj \
    -c "$CONFIGURATION" \
    -r "$RID" \
    --self-contained true \
    -p:PublishSingleFile=true \
    -p:PublishReadyToRun=true \
    -o "${PUBLISH_DIR}/${RID}" \
    --nologo

  step "startup budget"
  # The budget is passed through with whether this leg enforces it: perf.sh annotates a breach only
  # when the breach fails the step, and a measuring-but-not-enforcing leg must stay annotation-free.
  if ! BUDGET_MS="$BUDGET_MS" STARTUP_BUDGET_ENFORCE="$STARTUP_BUDGET_ENFORCE" "${SCRIPT_DIR}/perf.sh" "$BINARY"; then
    if [ "$STARTUP_BUDGET_ENFORCE" = "1" ]; then
      exit 1
    fi
    echo "startup: measured but not enforced on this leg (STARTUP_BUDGET_ENFORCE=0)"
  fi
}

# Both test passes (machine culture and de-AT) over this shard's projects.
# `--shard 1/1` keeps the gate the way it has always run it: the solution-wide
# `dotnet test` builds nothing twice and needs no options.
#
# A shard > 1 cannot pass `--solution`: the MTP module mode replaces it and
# forbids the build arguments with it, so the shard selects its own slice of
# built assemblies through `--test-modules` instead — the same fan-out of
# module processes a solution-wide run gets, minus the modules owned by the
# other shards. Both culture passes use this shard's project list, because the
# partition keeps every project whole (#789). `dotnet test --test-modules` does not build, so a shard > 1
# runs its own build step first (a fresh CI workspace has nothing built; see
# the dispatch at the bottom), while a local shard-2-plus run consumes the
# build its shard-1 run left behind.
verify_test_phase() {
  step "test"
  # The Category=Perf budget check is excluded here (and from the culture pass) and
  # runs as its own step below, so the main passes stay fast and the budget is
  # still enforced by the gate.
  #
  # The two culture passes are independent processes with independent
  # environments, so they run at the same time instead of back to back. Each has
  # its own bounded pool (LUNATE_VERIFY_JOBS, default 2); a serial assembly owns
  # every slot of its pass. Output is still printed per assembly and in solution
  # order by verify_check_test_pass. `--no-build` is safe because the build step
  # above built every test project, and the missing-assembly check proves it.
  # The pooled path is opt-in (LUNATE_VERIFY_JOBS=2 or more): it overlaps the two culture
  # passes and bounds each pass's pool, which is ~2 minutes faster locally but leans on the
  # runner harder. CI keeps the solution-wide run below, which is what the gate has always
  # used; three timing-sensitive suites proved flaky under the pooled load on the Windows
  # runner (see the PR), so the default stays the proven path.
  local test_start
  test_start="$(date +%s)"
  if [ "$JOBS" -eq 0 ]; then
    if [ "$SHARD_N" -gt 1 ]; then
      # The partition keeps every project whole, so both culture passes run the same
      # project list in this shard (#789).
      shard_modules_default="$(verify_shard_modules default)"
      shard_modules_deat="$(verify_shard_modules de-at)"
      VERIFY_TIMING_PASS=default run_tests "test" \
        dotnet test --test-modules "$shard_modules_default" --filter-not-trait Category=Perf --nologo
      step "test (de-AT culture)"
      # Non-English culture pass (S-5 finding). Effective on macOS/Linux; Windows
      # runners keep the OS culture (LANG is not honored there).
      VERIFY_TIMING_PASS=de-at LANG=de_AT.UTF-8 LC_ALL=de_AT.UTF-8 run_tests "test (de-AT culture)" \
        dotnet test --test-modules "$shard_modules_deat" --filter-not-trait Category=Perf --nologo
    else
      VERIFY_TIMING_PASS=default run_tests "test" dotnet test --solution lunate.slnx -c "$CONFIGURATION" --filter-not-trait Category=Perf
      step "test (de-AT culture)"
      VERIFY_TIMING_PASS=de-at LANG=de_AT.UTF-8 LC_ALL=de_AT.UTF-8 run_tests "test (de-AT culture)" dotnet test --solution lunate.slnx -c "$CONFIGURATION" --no-build --filter-not-trait Category=Perf
    fi
  else
    test_missing=""
    while IFS= read -r project; do
      assembly="${project%/*}/bin/${CONFIGURATION}/net11.0/$(basename "$project" .csproj).dll"
      if [ ! -f "$assembly" ]; then
        test_missing="${test_missing} ${assembly}"
      fi
    done < <(verify_test_projects)
    if [ -n "$test_missing" ]; then
      echo "verify: test assemblies missing from the ${CONFIGURATION} build:${test_missing}" >&2
      echo "verify: run the build step first (dotnet build lunate.slnx -c ${CONFIGURATION})" >&2
      exit 1
    fi

    test_queue=()
    while IFS= read -r item; do
      test_queue+=("$item")
    done < <(verify_test_queue serial-first | verify_shard_queue default)
    culture_queue=()
    while IFS= read -r item; do
      culture_queue+=("$item")
    done < <(verify_test_queue serial-last | verify_shard_queue de-at)
    if [ "${#test_queue[@]}" -eq 0 ]; then
      if [ "$SHARD_N" -gt 1 ]; then
        echo "verify: shard ${SHARD_I}/${SHARD_N} owns zero test projects — reachable shards only" >&2
      else
        echo "verify: no test projects found in lunate.slnx — test discovery regression?" >&2
      fi
      exit 1
    fi

    test_root="${VERIFY_TMP_ROOT}/test-phase"
    default_dir="${test_root}/default"
    culture_dir="${test_root}/de-AT"
    VERIFY_TEST_FAILURES=0
    (verify_run_test_pass "$default_dir" "${test_queue[@]}") &
    default_pid=$!
    (LANG=de_AT.UTF-8 LC_ALL=de_AT.UTF-8 verify_run_test_pass "$culture_dir" "${culture_queue[@]}") &
    culture_pid=$!

    default_rc=0
    culture_rc=0
    wait "$default_pid" || default_rc=$?
    wait "$culture_pid" || culture_rc=$?

    verify_check_test_pass "$default_dir" "test" serial-first default
    record_pooled_project_times "$default_dir" serial-first default

    step "test (de-AT culture)"
    # Non-English culture pass (S-5 finding). Effective on macOS/Linux; Windows
    # runners keep the OS culture (LANG is not honored there).
    verify_check_test_pass "$culture_dir" "test (de-AT culture)" serial-last de-at
    record_pooled_project_times "$culture_dir" serial-last de-at

    if [ "$default_rc" -ne 0 ] || [ "$culture_rc" -ne 0 ]; then
      echo "verify: the test phase runner failed (default ${default_rc}, de-AT ${culture_rc})" >&2
      exit 1
    fi
    if [ "$VERIFY_TEST_FAILURES" -ne 0 ]; then
      exit 1
    fi
  fi
  # The share of this leg's wall time the non-test steps took is recorded for shard 1 (see
  # record_wall_time) and becomes the partition's `#primary` weight.
  VERIFY_TEST_SECONDS=$(( $(date +%s) - test_start ))
}

# The steps that prove the artifact and the hygiene, once per commit: the two Perf
# trait budgets, the install/tool/extension roundtrips against the published binary,
# packaging files, formatting, docs and public-API checks. Shard 1 owns them — they
# are stakeholder-visible gates, not test volume, and no test is lost to the split
# because the Category=Perf trait excludes them from the test phase of every shard.
verify_primary_after_tests() {
  step "path index budget"
  run_tests "path index budget" dotnet test --project tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj -c "$CONFIGURATION" --no-build --filter-trait Category=Perf

  step "write verifier budget"
  run_tests "write verifier budget" dotnet test --project tests/Lunate.Roslyn.Tests/Lunate.Roslyn.Tests.csproj -c "$CONFIGURATION" --no-build --filter-trait Category=Perf

  step "runnable docs examples"
  python3 "${SCRIPT_DIR}/docs-check" --run --binary "$BINARY"

  step "install script (fixture release)"
  version="$(product_version)"
  if [ -z "$version" ]; then
    echo "verify: cannot read <Version> from Directory.Build.props" >&2
    exit 1
  fi
  install_tmp="$(verify_tmp)"

  if [ "${RID#win}" != "$RID" ]; then
    # The Windows bash (Git Bash) must be refused: Windows installs via install.ps1.
    refusal_log="${install_tmp}/refusal.log"
    if sh install.sh >"$refusal_log" 2>&1; then
      echo "verify: install.sh must refuse Windows platforms (use install.ps1), but it exited 0" >&2
      exit 1
    fi
    if ! grep -q 'install.ps1' "$refusal_log"; then
      echo "verify: install.sh refusal does not point at install.ps1:" >&2
      cat "$refusal_log" >&2
      exit 1
    fi
  else
    fixture="${install_tmp}/fixture"
    prefix="${install_tmp}/prefix"
    prefix_flags="${install_tmp}/prefix-flags"
    bad_fixture="${install_tmp}/bad-fixture"
    bad_prefix="${install_tmp}/bad-prefix"
    log="${install_tmp}/install.log"
    mkdir -p "${fixture}/latest/download" "${fixture}/download/v${version}" \
      "$prefix" "$prefix_flags" "${bad_fixture}/latest/download" "$bad_prefix"

    install_asset="lunate-${RID}.tar.gz"
    tar -czf "${fixture}/latest/download/${install_asset}" -C "${PUBLISH_DIR}/${RID}" lunate
    printf '%s  %s\n' "$(sha256_file "${fixture}/latest/download/${install_asset}")" "$install_asset" \
      >"${fixture}/latest/download/SHA256SUMS"
    cp "${fixture}/latest/download/${install_asset}" "${fixture}/download/v${version}/${install_asset}"
    cp "${fixture}/latest/download/SHA256SUMS" "${fixture}/download/v${version}/SHA256SUMS"
  
    # (a) Default install: the environment supplies only the releases base.
    if ! LUNATE_INSTALL_BASE_URL="file://${fixture}" LUNATE_INSTALL_PREFIX="$prefix" \
      LUNATE_INSTALL_VERSION= sh install.sh >"$log" 2>&1; then
      echo "verify: install.sh failed against the fixture release:" >&2
      cat "$log" >&2
      exit 1
    fi
    installed="$("${prefix}/lunate" --version)"
    published="$("${BINARY}" --version)"
    if [ "$installed" != "$published" ]; then
      echo "verify: installed lunate reports ${installed}, expected ${published}" >&2
      exit 1
    fi
  
    # (b) --version/--prefix must drive the composed URL and the target directory.
    if ! LUNATE_INSTALL_BASE_URL="file://${fixture}" LUNATE_INSTALL_PREFIX= \
      sh install.sh --version "v${version}" --prefix "$prefix_flags" >"$log" 2>&1; then
      echo "verify: install.sh failed with --version/--prefix against the fixture release:" >&2
      cat "$log" >&2
      exit 1
    fi
    installed_flags="$("${prefix_flags}/lunate" --version)"
    if [ "$installed_flags" != "$published" ]; then
      echo "verify: installed lunate reports ${installed_flags}, expected ${published}" >&2
      exit 1
    fi
  
    # (c) A tag with no release directory must fail even though latest/ exists:
    # the tag participates in the URL the script composes.
    if LUNATE_INSTALL_BASE_URL="file://${fixture}" LUNATE_INSTALL_PREFIX= \
      sh install.sh --version v9.9.9 --prefix "${install_tmp}/prefix-bad-tag" >"$log" 2>&1; then
      echo "verify: install.sh installed a nonexistent version v9.9.9 from the fixture" >&2
      exit 1
    fi
    if ! grep -q 'failed to download' "$log"; then
      echo "verify: install.sh did not fail on the nonexistent version download:" >&2
      cat "$log" >&2
      exit 1
    fi
  
    cp -R "${fixture}/." "$bad_fixture/"
    printf 'corrupt\n' >>"${bad_fixture}/latest/download/${install_asset}"
    if LUNATE_INSTALL_BASE_URL="file://${bad_fixture}" LUNATE_INSTALL_PREFIX="$bad_prefix" \
      LUNATE_INSTALL_VERSION= sh install.sh >"$log" 2>&1; then
      echo "verify: install.sh accepted a checksum mismatch" >&2
      exit 1
    fi
    if [ -e "${bad_prefix}/lunate" ]; then
      echo "verify: install.sh left a partial install after a checksum mismatch" >&2
      exit 1
    fi
    if ! grep -q 'checksum mismatch' "$log"; then
      echo "verify: install.sh mismatch error does not mention the checksum:" >&2
      cat "$log" >&2
      exit 1
    fi
  
    # An unsupported platform must be refused before anything is downloaded.
    fakebin="${install_tmp}/fakebin"
    mkdir -p "$fakebin"
    cat >"${fakebin}/uname" <<'SHIM'
#!/bin/sh
case "$1" in
  -m) printf 'x86_64\n' ;;
  *) printf 'Darwin\n' ;;
esac
SHIM
    chmod +x "${fakebin}/uname"
    if PATH="${fakebin}:${PATH}" LUNATE_INSTALL_BASE_URL="file://${fixture}" \
      sh install.sh >"$log" 2>&1; then
      echo "verify: install.sh accepted macOS on x86_64" >&2
      exit 1
    fi
    if ! grep -q 'install.ps1' "$log"; then
      echo "verify: install.sh refusal does not point Windows users at install.ps1:" >&2
      cat "$log" >&2
      exit 1
    fi
  fi

  step "tool package roundtrip"
  tool_tmp="$(verify_tmp)"
  dotnet pack src/Lunate.Coding/Lunate.Coding.csproj -c "$CONFIGURATION" -o "${tool_tmp}/feed" --nologo
  # The feed page is a product surface: 0.1.0 shipped with "License missing" and "Readme missing",
  # so the package `pack` just wrote has to declare a licence, carry the readme it names, and link
  # the repository. The check reads the .nupkg, not the intermediate nuspec in obj/, because the
  # archive is what the feed receives. Same check for the extension package below.
  "${SCRIPT_DIR}/check-package-metadata.sh" "${tool_tmp}/feed/lunate.${version}.nupkg" --id lunate
  dotnet tool install --tool-path "${tool_tmp}/tools" --add-source "${tool_tmp}/feed" lunate --version "$version"
  tool_bin="${tool_tmp}/tools/lunate"
  if [ "${RID#win}" != "$RID" ]; then
    tool_bin="${tool_bin}.exe"
  fi
  tool_version="$("$tool_bin" --version)"
  if [ "${tool_version%%+*}" != "$version" ]; then
    echo "verify: tool roundtrip reports ${tool_version}, expected ${version}" >&2
    exit 1
  fi
  
  step "extension package roundtrip"
  # The release ships an extension package beside the tool, so the bundle `dotnet pack` writes —
  # lunate.package.json at the root, the extension under extension/, no lib/ — is a product artifact,
  # not a test fixture. Pack the sample, then install it from a folder feed with the published binary
  # exactly as the release smoke installs it from nuget.org: version pin, record, verification,
  # uninstall. The smoke proves the feed; this proves the artifact on every commit, on every OS.
  package_tmp="$(verify_tmp)"
  package_id="Lunate.Extensions.Subagents"
  repo_root="$(pwd)"
  binary="$(cd "$(dirname "$BINARY")" && pwd)/$(basename "$BINARY")"
  # The feed and the store are read by the native binary, so both are written in its dialect:
  # Pack also gets the native feed, so bash and the CLI agree on one directory.
  feed="$(native_path "${package_tmp}/feed")"
  store="$(native_path "${package_tmp}/home")"
  # Both land in XML attributes of the configuration below, so both are attribute-escaped first.
  feed_xml="$(xml_attribute "${feed}")"
  packages_xml="$(xml_attribute "$(native_path "${package_tmp}/packages")")"
  dotnet pack extensions/subagents/SubagentsExtension/SubagentsExtension.csproj \
    -c "$CONFIGURATION" -o "$feed" --nologo
  # The extension's feed page is part of the release too, and its metadata must survive changes to
  # the tool's: this is the same contract, asserted on the package the release ships.
  "${SCRIPT_DIR}/check-package-metadata.sh" \
    "${feed}/Lunate.Extensions.Subagents.${version}.nupkg" --id Lunate.Extensions.Subagents
  mkdir -p "${package_tmp}/worktree"
  cat >"${package_tmp}/worktree/nuget.config" <<XML
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="local" value="${feed_xml}" />
  </packageSources>
  <config>
    <add key="globalPackagesFolder" value="${packages_xml}" />
  </config>
</configuration>
XML
  cd "${package_tmp}/worktree"
  LUNATE_HOME="$store" "$binary" install "${package_id}@${version}"
  LUNATE_HOME="$store" "$binary" packages --verify
  LUNATE_HOME="$store" "$binary" uninstall "$package_id"
  # The assertions look at the scratch directory through bash, where it is still a POSIX path.
  if [ -e "${package_tmp}/home/extensions/subagents" ]; then
    echo "verify: the extension package roundtrip left ${package_tmp}/home/extensions/subagents behind" >&2
    exit 1
  fi
  if [ -n "$(find "${package_tmp}/home" -name install.json 2>/dev/null)" ]; then
    echo "verify: the extension package roundtrip left an install record behind" >&2
    exit 1
  fi
  cd "$repo_root"

  step "contract package roundtrip"
  # The extension contract ships beside the tool (#237), on the same tag and no looser: the five SDK
  # packages are checked by the same metadata script (the preview pair under --prerelease), and the
  # template's NuGet shape is proven against this feed — the packages nuget.org serves after the
  # next tag, exercised on every commit where they exist only in dist/.
  contract_tmp="$(verify_tmp)"
  contract_feed="$(native_path "${contract_tmp}/feed")"
  for contract_project in \
    src/Lunate.Contracts/Lunate.Contracts.csproj \
    src/Lunate.Decisions.Model/Lunate.Decisions.Model.csproj \
    src/Lunate.Extensibility.Abstractions/Lunate.Extensibility.Abstractions.csproj \
    src/Lunate.Agent/Lunate.Agent.csproj \
    src/Lunate.Extensibility.Testing/Lunate.Extensibility.Testing.csproj
  do
    dotnet pack "$contract_project" -c "$CONFIGURATION" -o "$contract_feed" --nologo -nodeReuse:false
  done
  # The contract trio carries the API version plus the tag's prerelease suffix, the preview pair the
  # product version while it is a prerelease and <version>-preview.1 otherwise — never a constant,
  # and never readable from the csproj, where these are $(ContractVersion) and $(PreviewVersion).
  # One derivation (`scripts/release-versions.sh`) decides both here and in the pack-only job.
  repo_version="$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' "${SCRIPT_DIR}/../Directory.Build.props")"
  while IFS='=' read -r key value; do printf -v "derived_${key}" '%s' "${value}"; done \
    < <(bash "${SCRIPT_DIR}/release-versions.sh" "v${repo_version}")
  contract_version="${derived_CONTRACTS}"
  preview_version="${derived_PREVIEW}"
  "${SCRIPT_DIR}/check-package-metadata.sh" \
    "${contract_feed}/Lunate.Contracts.${contract_version}.nupkg" --id Lunate.Contracts
  "${SCRIPT_DIR}/check-package-metadata.sh" \
    "${contract_feed}/Lunate.Decisions.Model.${contract_version}.nupkg" --id Lunate.Decisions.Model
  "${SCRIPT_DIR}/check-package-metadata.sh" \
    "${contract_feed}/Lunate.Extensibility.Abstractions.${contract_version}.nupkg" --id Lunate.Extensibility.Abstractions
  "${SCRIPT_DIR}/check-package-metadata.sh" \
    "${contract_feed}/Lunate.Agent.${preview_version}.nupkg" --id Lunate.Agent --prerelease
  "${SCRIPT_DIR}/check-package-metadata.sh" \
    "${contract_feed}/Lunate.Extensibility.Testing.${preview_version}.nupkg" --id Lunate.Extensibility.Testing --prerelease
  # The template in NuGet mode binds the contract packages: restore pulls them from the folder feed
  # the step just packed, build compiles the extension against them, and the test project builds the
  # extension the consumer way (it carries the switch to its child itself). Restore the child as well
  # as the test project: the test's after-build target invokes a second project, whose assets file
  # would otherwise still describe the earlier in-repository ProjectReference shape.
  #
  # The packages carry the version the release publishes, and a feed serves that version from the
  # moment the release is out — so a machine's global packages folder can already hold a copy of the
  # same id and version whose content is an earlier commit's, and NuGet binds an installed copy
  # before it asks any source. The macOS leg of run 44012040507 did exactly that (#932): the template
  # built against the published 1.16.0 contract instead of this checkout's union and failed on the
  # switch the union closes (CS8509). So the roundtrip restores into a packages folder of its own
  # for this run; what is proven here is this checkout's shape, never a cache's.
  #
  # The sources are a configuration file of the roundtrip's own rather than `--source` flags, because
  # a release also serves the contract on nuget.org under the same id and version, and "the packed
  # feed is asked first" is an ordering rule, not a guarantee: the source that answers is the source
  # that provides the package, and on a runner whose own NuGet cache is warm that can be the released
  # copy. `verify (windows-latest, 1/4)`, `(2/4)` and `verify-powershell (windows)` of run
  # 44033633019 did exactly that (#937, #936). `packageSourceMapping` makes the packed feed the only
  # source `Lunate.*` may come from, so ordering, the HTTP cache and the machine's own NuGet
  # configuration cannot decide which shape the gate proved. nuget.org stays, for the test SDK the
  # template's test project needs. `--configfile` also keeps the machine's configuration out of the
  # run, and `--no-restore` on the builds keeps the assets file the restores wrote.
  template_packages="$(native_path "${contract_tmp}/packages")"
  contract_config="$(native_path "${contract_tmp}/nuget.config")"
  # The feed path becomes an XML attribute below: a temp directory may hold `&` or `<`, and the raw
  # path makes the configuration malformed XML, which fails the restore before it proves anything.
  # The raw path stays for pack and the metadata checks (#936).
  contract_feed_xml="$(xml_attribute "${contract_feed}")"
  cat >"$contract_config" <<XML
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="packed" value="${contract_feed_xml}" />
    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
  </packageSources>
  <packageSourceMapping>
    <packageSource key="packed">
      <package pattern="Lunate.*" />
    </packageSource>
    <packageSource key="nuget.org">
      <package pattern="*" />
    </packageSource>
  </packageSourceMapping>
</configuration>
XML
  dotnet restore templates/extension/TemplateExtension/TemplateExtension.csproj \
    -p:LunateUseNuGetContracts=true \
    --configfile "$contract_config" \
    --packages "$template_packages" --nologo -nodeReuse:false
  dotnet build templates/extension/TemplateExtension/TemplateExtension.csproj \
    -c "$CONFIGURATION" -p:LunateUseNuGetContracts=true \
    --no-restore --nologo -nodeReuse:false
  dotnet restore templates/extension/TemplateExtension.Tests/TemplateExtension.Tests.csproj \
    -p:LunateUseNuGetContracts=true \
    --configfile "$contract_config" \
    --packages "$template_packages" --nologo -nodeReuse:false
  dotnet build templates/extension/TemplateExtension.Tests/TemplateExtension.Tests.csproj \
    -c "$CONFIGURATION" \
    -p:LunateUseNuGetContracts=true --no-restore --nologo -nodeReuse:false

  # The platform-independent half of the gate is owned by the `platform` job in CI. A local run
  # (no environment flag) still executes it here, once, so `verify.sh` alone remains the gate.
  if [ "${VERIFY_SKIP_PLATFORM_CHECKS:-0}" = "1" ]; then
    echo "verify: platform-independent checks run in the platform job; skipping them on this leg"
  else
    platform_checks 0
  fi
}

# Dispatch. Shard 1 runs the whole gate over its slice of the test projects;
# shards > 1 skip the non-test steps (see verify_primary_before_tests) and run only
# the build they need plus their slice of the test phase. A fresh CI runner
# workspace has nothing built, so a shard > 1 builds in place rather than
# importing a shared build artifact: the restore cache makes that build the
# cheapest self-contained option (a one- to three-minute rebuild against the
# cache, versus minutes of upload and download for roughly a gigabyte of
# binaries), and every shard stays order-independent.
# The platform profile runs before the shard dispatch: one Linux job's work, no shard, no build,
# no publish.
if [ "$PROFILE" = "platform" ]; then
  platform_profile
  exit 0
fi

if [ "$SHARD_I" -eq 1 ]; then
  verify_primary_before_tests
else
  step "build"
  dotnet build lunate.slnx -c "$CONFIGURATION" --nologo
fi

verify_test_phase

if [ "$SHARD_I" -eq 1 ]; then
  verify_primary_after_tests
fi

report_step
if [ "$SHARD_I" -eq 1 ]; then
  echo "verify: OK"
else
  echo "verify: OK (shard ${SHARD_I}/${SHARD_N})"
fi
