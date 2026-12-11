# GitHub Actions makes the test runner color its output even into a redirected file -- `\x1b[31mfailed\x1b[m
# <test>` -- and a ledger read without stripping them records "unknown" for every flake on CI. The bash
# twin strips the same sequences (`strip_ansi` in scripts/lib.sh) before it reads them (#954).
function Remove-Ansi {
    param([string]$Line)

    $escape = [char]27
    return ($Line -replace "$escape\[[0-9;?]*[A-Za-z]", '')
}

# One retry mirrors scripts/verify.sh: record a transient pass, but fail a repeated test or
# discovery failure. The runner-path seam lets the Windows self-test exercise both outcomes.
function Add-VerifyFlake {
    param(
        [string]$Label,
        [string[]]$Lines
    )

    $first = $Lines | ForEach-Object { Remove-Ansi ([string]$_) } | Where-Object {
        [string]$_ -match '^\s*(failed|xunit\.v3[^ ]* failed|\[FAIL\])'
    } | Select-Object -First 1
    $test = if ($first) {
        ([string]$first -replace '^\s*failed\s*', '').Trim()
    }
    else {
        'unknown'
    }
    $ledger = if ($env:LUNATE_FLAKE_LEDGER) {
        $env:LUNATE_FLAKE_LEDGER
    }
    else {
        Join-Path (Get-Location).Path '.artifacts/flake-ledger.jsonl'
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $ledger) | Out-Null
    $leg = if ($env:RUNNER_OS) { $env:RUNNER_OS.ToLowerInvariant() } else { 'windows' }
    $entry = [ordered]@{
        date = [DateTime]::UtcNow.ToString('yyyy-MM-dd', [System.Globalization.CultureInfo]::InvariantCulture)
        leg  = $leg
        step = $Label
        test = $test
    }
    Add-Content -Path $ledger -Value ($entry | ConvertTo-Json -Compress) -Encoding utf8
    Write-Host "FLAKE: $Label — passed on retry: $test"
    if ($env:GITHUB_STEP_SUMMARY) {
        Add-Content -Path $env:GITHUB_STEP_SUMMARY -Value "- flake: ${Label} (${test}) passed on retry" -Encoding utf8
    }
}

# Names the step a failed gate run stopped in, for a reader who has only the run's check run.
#
# A red run on `main` is triaged from the API, not from a log: GitHub answers "Sign in to view logs"
# on the job page of a public run, while a step's `::error::` line is always in the check run's
# annotations. `scripts/verify.sh` has reported this since #942 (`report_failed_step` in
# scripts/lib.sh); the PowerShell twin printed its steps and named no failing one, so a red
# `verify-powershell (windows)` leg carried nothing but "Process completed with exit code 1" and
# could not be triaged at all (#1143). Status 0 -- a green run, or a failure before any step --
# reports nothing.
function Write-FailedStep {
    param(
        [string]$Step,
        [int]$Status,
        [long]$ElapsedSeconds
    )

    if (-not $Step -or $Status -eq 0) {
        return
    }
    Write-Host ('::error::verify: the {0} step failed (exit {1}, {2}s)' -f $Step, $Status, $ElapsedSeconds)
    if ($env:GITHUB_STEP_SUMMARY) {
        Add-Content -Path $env:GITHUB_STEP_SUMMARY -Encoding utf8 -Value ('- failed step: {0} (exit {1}, {2}s)' -f $Step, $Status, $ElapsedSeconds)
    }
}

# The verdict a red pass printed when it named no test: every Microsoft.Testing.Platform run ends
# with `Test run completed with non-success exit code: N. <reason>`, and a pass that never got that
# far -- a host that crashed, a module that never started -- points at its cause with an `error:`
# line. The exit-code link the line ends with is dropped: it is the same URL on every red. Parity
# with `failed_pass_verdict` in scripts/lib.sh.
function Find-FailedPassVerdict {
    param([string[]]$Lines)

    foreach ($line in @($Lines)) {
        $stripped = (Remove-Ansi ([string]$line)).Trim()
        if ($stripped -match '^(error:|Test run completed with non-success exit code:)') {
            return ($stripped -replace '\s+See: https?://\S+$', '')
        }
    }
    return ''
}

# The tests a failing pass named, one per line, in the order the runner printed them: the `failed
# Namespace.Type.Method (7ms)` line, with its duration stripped, plus the `[FAIL]` and `xunit.v3 ...
# failed` shapes. Anything else -- a build or restore failure, a module that never started -- names
# no test. Both attempts are read, final first: a first attempt that failed on a test and a retry
# that printed none still names the test (#951). Parity with `failed_test_names` in scripts/lib.sh.
function Get-FailedTestNames {
    param([string[]]$Lines)

    $names = [System.Collections.Generic.List[string]]::new()
    foreach ($line in @($Lines)) {
        $stripped = Remove-Ansi ([string]$line)
        if ($stripped -notmatch '^\s*(failed|xunit\.v3[^ ]* failed|\[FAIL\])\s+') {
            continue
        }
        $name = (
            $stripped.Trim() -replace '^(failed|xunit\.v3[^ ]* failed|\[FAIL\])\s+', '' -replace '\s+\(.*\)$', ''
        ).TrimEnd()
        if ($name -and -not $names.Contains($name)) {
            $names.Add($name)
        }
    }
    return $names
}

# The failing modules of a red pass, one per line: the `.../Lunate.Coding.Tests.dll (net11.0)
# failed with 1 error(s) [+2949/x0/?1] (6m 28s 855ms)` line `dotnet test` writes per module, cut
# back to the file name so a check run carries no runner path. A module whose session aborted or
# crashed has no failing test to name, and this line is then the whole attribution its output holds.
# Parity with `failed_modules` in scripts/lib.sh, whose sed cuts a MSYS `/` path; this twin reads a
# native Windows path, so both separators end the directory part.
function Get-FailedModules {
    param([string[]]$Lines)

    $modules = [System.Collections.Generic.List[string]]::new()
    foreach ($line in @($Lines)) {
        $stripped = (Remove-Ansi ([string]$line)).Trim()
        if ($stripped -notmatch '\.dll \([^)]*\) failed with ') {
            continue
        }
        # The directory part ends at the last separator before the `.dll`, never at one of the
        # counters after it (`failed with 1 error(s) [+0/x1/?0]`), which carry slashes of their own.
        $name = $stripped
        $dll = $stripped.IndexOf('.dll (', [System.StringComparison]::Ordinal)
        if ($dll -gt 0) {
            $directory = $stripped.Substring(0, $dll)
            $name = $stripped.Substring($directory.LastIndexOfAny([char[]]@('/', '\')) + 1)
        }
        if ($name -and -not $modules.Contains($name)) {
            $modules.Add($name)
        }
    }
    return $modules
}

# Names the failing tests of a red pass in the run's check run, for the same reader and the same
# reason as Write-FailedStep: a job's log on a public run needs an account, a step's `::error::`
# line does not. #948 added this for the bash gate; the twin kept only the flake ledger, so a red
# `verify-powershell` leg whose test step failed twice named no test either. At most five names and
# three modules: a step that failed sixteen tests must not bury the annotation that names the step.
function Write-FailedTests {
    param(
        [string]$Label,
        [int]$Status,
        [string[]]$Lines = @(),
        [string[]]$FirstLines = @()
    )

    if (-not $Label) {
        return
    }
    $read = @($Lines) + @($FirstLines)
    $names = @(Get-FailedTestNames -Lines $read)
    $listed = 0
    foreach ($name in $names) {
        Write-Host ('::error::verify: {0}: {1} failed' -f $Label, $name)
        if ($env:GITHUB_STEP_SUMMARY) {
            Add-Content -Path $env:GITHUB_STEP_SUMMARY -Encoding utf8 -Value ('- failing test: {0} ({1})' -f $name, $Label)
        }
        $listed++
        if ($listed -ge 5) {
            break
        }
    }
    if ($listed -gt 0) {
        return
    }

    $modules = @(Get-FailedModules -Lines $read)
    $listed = 0
    foreach ($module in $modules) {
        Write-Host ('::error::verify: {0}: {1}' -f $Label, $module)
        if ($env:GITHUB_STEP_SUMMARY) {
            Add-Content -Path $env:GITHUB_STEP_SUMMARY -Encoding utf8 -Value ('- failing module: {0} ({1})' -f $module, $Label)
        }
        $listed++
        if ($listed -ge 3) {
            break
        }
    }

    $verdict = Find-FailedPassVerdict -Lines $Lines
    if (-not $verdict) {
        $verdict = Find-FailedPassVerdict -Lines $FirstLines
    }
    if ($verdict) {
        Write-Host ('::error::verify: {0}: the pass named no failing test (exit {1}); it ended with: {2}' -f $Label, $Status, $verdict)
        if ($env:GITHUB_STEP_SUMMARY) {
            Add-Content -Path $env:GITHUB_STEP_SUMMARY -Encoding utf8 -Value ('- failed pass: {0} named no failing test (exit {1}): {2}' -f $Label, $Status, $verdict)
        }
    }
    elseif ($listed -eq 0) {
        Write-Host ('::error::verify: {0}: the pass named no failing test and printed no verdict (exit {1})' -f $Label, $Status)
        if ($env:GITHUB_STEP_SUMMARY) {
            Add-Content -Path $env:GITHUB_STEP_SUMMARY -Encoding utf8 -Value ('- failed pass: {0} named no failing test and printed no verdict (exit {1})' -f $Label, $Status)
        }
    }
}

function Invoke-Tests {
    param(
        [string]$Label,
        [string[]]$TestArgs,
        [string]$RunnerPath = 'dotnet'
    )

    $attempt = 1
    $firstLines = @()
    while ($attempt -le 2) {
        $outFile = [System.IO.Path]::GetTempFileName()
        $errFile = [System.IO.Path]::GetTempFileName()
        try {
            $proc = Start-Process -FilePath $RunnerPath -ArgumentList $TestArgs -NoNewWindow -PassThru `
                -RedirectStandardOutput $outFile -RedirectStandardError $errFile
            $proc.WaitForExit()
            $exit = $proc.ExitCode
            $lines = @(Get-Content $outFile) + @(Get-Content $errFile)
            $lines | ForEach-Object { Write-Host $_ }

            $total = $null
            foreach ($line in $lines) {
                if ([string]$line -match 'total: (\d+)') { $total = [int]$Matches[1] }
            }
            if ($exit -eq 0 -and $null -ne $total -and $total -gt 0) {
                if ($attempt -eq 2) { Add-VerifyFlake -Label $Label -Lines $firstLines }
                return
            }

            if ($attempt -eq 1) {
                $firstLines = $lines
                $reason = if ($exit -ne 0) {
                    [string]::Format(
                        [System.Globalization.CultureInfo]::InvariantCulture,
                        '{0} failed once (exit {1})',
                        $Label,
                        $exit
                    )
                }
                else {
                    "$Label executed zero tests"
                }
                Write-Host "verify: $reason — retrying once under the flake budget"
                $attempt = 2
                continue
            }

            if ($exit -ne 0) {
                # The names go out before the throw, so the run's check run carries the test the leg
                # failed on and not only the step (see Write-FailedTests above).
                Write-FailedTests -Label $Label -Status $exit -Lines $lines -FirstLines $firstLines
                throw [string]::Format(
                    [System.Globalization.CultureInfo]::InvariantCulture,
                    'verify: {0} failed twice in a row (exit {1}) — not a flake',
                    $Label,
                    $exit
                )
            }
            throw "verify: $Label executed zero tests after retry — test discovery regression?"
        }
        finally {
            Remove-Item $outFile, $errFile -ErrorAction SilentlyContinue
        }
    }
}
