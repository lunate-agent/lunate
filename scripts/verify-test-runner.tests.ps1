$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

. (Join-Path $PSScriptRoot 'verify-test-runner.ps1')
. (Join-Path $PSScriptRoot 'package-metadata.ps1')

$temp = Join-Path ([System.IO.Path]::GetTempPath()) ('lunate-verify-tests-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $temp | Out-Null
$fakeRunner = Join-Path $temp 'fake-runner.ps1'
$pwsh = (Get-Command pwsh -CommandType Application).Source
$names = @(
    'LUNATE_FLAKE_LEDGER',
    'GITHUB_STEP_SUMMARY',
    'VERIFY_TEST_MODE',
    'VERIFY_TEST_COUNTER'
)
$previous = @{}
foreach ($name in $names) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    # The failing line is colored the way the runner writes it on GitHub Actions (`GITHUB_ACTIONS=true`
    # colors a redirected stream too), so the ledger's name pins the strip and not only the pattern (#954).
    @'
$mode = $env:VERIFY_TEST_MODE
$counter = $env:VERIFY_TEST_COUNTER
$attempt = if (Test-Path $counter) { [int](Get-Content $counter -Raw) + 1 } else { 1 }
Set-Content -Path $counter -Value $attempt -NoNewline
if ($mode -eq 'retry' -and $attempt -eq 1) {
    Write-Output "$([char]27)[31mfailed$([char]27)[m Lunate.Coding.Tests.FakeFailure"
    Write-Output 'total: 1'
    exit 1
}
if ($mode -eq 'always-fail') {
    Write-Output "$([char]27)[31mfailed$([char]27)[m Lunate.Coding.Tests.FakeFailure"
    Write-Output 'total: 1'
    exit 1
}
Write-Output 'total: 1'
exit 0
'@ | Set-Content -Path $fakeRunner -Encoding utf8NoBOM

    $env:LUNATE_FLAKE_LEDGER = Join-Path $temp 'flake-ledger.jsonl'
    $env:GITHUB_STEP_SUMMARY = Join-Path $temp 'summary.md'
    $env:VERIFY_TEST_MODE = 'retry'
    $env:VERIFY_TEST_COUNTER = Join-Path $temp 'retry-count'
    Invoke-Tests -Label 'self-test retry' -RunnerPath $pwsh -TestArgs @(
        '-NoProfile',
        '-File',
        ('"{0}"' -f $fakeRunner)
    )
    if ([int](Get-Content $env:VERIFY_TEST_COUNTER -Raw) -ne 2) {
        throw 'verify test runner self-test: a passing retry must run exactly twice'
    }
    $entry = Get-Content $env:LUNATE_FLAKE_LEDGER | ConvertFrom-Json
    if ($entry.step -ne 'self-test retry' -or $entry.test -notmatch 'FakeFailure') {
        throw 'verify test runner self-test: the passing retry was not recorded'
    }
    if ((Get-Content $env:GITHUB_STEP_SUMMARY -Raw) -notmatch 'passed on retry') {
        throw 'verify test runner self-test: the passing retry was not summarized'
    }

    $env:VERIFY_TEST_MODE = 'always-fail'
    $env:VERIFY_TEST_COUNTER = Join-Path $temp 'failure-count'
    $failedTwice = $false
    try {
        Invoke-Tests -Label 'self-test persistent failure' -RunnerPath $pwsh -TestArgs @(
            '-NoProfile',
            '-File',
            ('"{0}"' -f $fakeRunner)
        )
    }
    catch {
        $failedTwice = $_.Exception.Message -match 'failed twice in a row'
    }
    if (-not $failedTwice) {
        throw 'verify test runner self-test: a repeated failure must fail the gate'
    }
    if ([int](Get-Content $env:VERIFY_TEST_COUNTER -Raw) -ne 2) {
        throw 'verify test runner self-test: a persistent failure must run exactly twice'
    }
    if (@(Get-Content $env:LUNATE_FLAKE_LEDGER).Count -ne 1) {
        throw 'verify test runner self-test: a persistent failure must not be recorded as a flake'
    }

    # The step report (parity with report_failed_step in scripts/lib.sh): a red verify-powershell leg
    # must name the step it stopped in, because the job's log on a public run needs an account and the
    # check run's annotations do not (#1143). The report is exercised as verify.ps1 calls it, and the
    # wiring is read from the two scripts as text -- the way tests/scripts/test_verify_step_report.py
    # pins the bash gate.
    $stepSummary = Join-Path $temp 'step-summary.md'
    $env:GITHUB_STEP_SUMMARY = $stepSummary
    $stepReport = Write-FailedStep -Step 'self-test' -Status 1 -ElapsedSeconds 7 6>&1 | Out-String
    if ($stepReport -notmatch [regex]::Escape('::error::verify: the self-test step failed (exit 1, 7s)')) {
        throw "verify test runner self-test: a failed step was not annotated: $stepReport"
    }
    if ((Get-Content $stepSummary -Raw) -notmatch [regex]::Escape('- failed step: self-test (exit 1, 7s)')) {
        throw 'verify test runner self-test: a failed step was not summarized'
    }
    $greenReport = Write-FailedStep -Step 'self-test' -Status 0 -ElapsedSeconds 7 6>&1 | Out-String
    if ($greenReport.Trim()) {
        throw 'verify test runner self-test: a green run must not report a failed step'
    }

    # The failing-test report, #948's other half: a pass that failed twice names its test in the check
    # run, and a pass that named no test at all is attributed by its module and the verdict it ended
    # with -- the shape this card's leg would have carried if the twin had reported it.
    $testSummary = Join-Path $temp 'test-summary.md'
    $env:GITHUB_STEP_SUMMARY = $testSummary
    $firstAttempt = @(
        "$([char]27)[31mfailed$([char]27)[m Lunate.Coding.Tests.FirstFailure (7ms)",
        'total: 1'
    )
    $testReport = Write-FailedTests -Label 'self-test pass' -Status 1 -Lines @('error: the test host crashed') -FirstLines $firstAttempt 6>&1 | Out-String
    if ($testReport -notmatch [regex]::Escape('::error::verify: self-test pass: Lunate.Coding.Tests.FirstFailure failed')) {
        throw "verify test runner self-test: a failing test was not annotated: $testReport"
    }
    if ($testReport -match 'named no failing test') {
        throw 'verify test runner self-test: a named test must not be reported as an unnamed pass'
    }
    if ((Get-Content $testSummary -Raw) -notmatch [regex]::Escape('- failing test: Lunate.Coding.Tests.FirstFailure (self-test pass)')) {
        throw 'verify test runner self-test: a failing test was not summarized'
    }

    # A pass whose session aborted names no test: its module line and the verdict are the attribution
    # a reader of the check run gets, with the runner's path cut back to the file name.
    $unnamedSummary = Join-Path $temp 'unnamed-summary.md'
    $env:GITHUB_STEP_SUMMARY = $unnamedSummary
    $unnamed = @(
        'C:\runner\artifacts\bin\Lunate.Coding.Tests\release_net11.0\Lunate.Coding.Tests.dll (net11.0) failed with 1 error(s) [+0/x1/?0] (12s)',
        'Test run completed with non-success exit code: 1. See: https://aka.ms/testplatform'
    )
    $unnamedReport = Write-FailedTests -Label 'self-test pass' -Status 1 -Lines $unnamed 6>&1 | Out-String
    if ($unnamedReport -notmatch [regex]::Escape('::error::verify: self-test pass: Lunate.Coding.Tests.dll (net11.0) failed with 1 error(s) [+0/x1/?0] (12s)')) {
        throw "verify test runner self-test: a failing module was not annotated: $unnamedReport"
    }
    if ($unnamedReport -notmatch [regex]::Escape('it ended with: Test run completed with non-success exit code: 1.')) {
        throw "verify test runner self-test: the pass verdict was not annotated: $unnamedReport"
    }
    if ($unnamedReport -match 'https://aka.ms') {
        throw 'verify test runner self-test: the verdict kept its documentation link'
    }

    $gate = Get-Content (Join-Path $PSScriptRoot 'verify.ps1') -Raw
    if ($gate -notmatch [regex]::Escape('Write-FailedStep -Step $script:StepName') -or $gate -notmatch [regex]::Escape("Start-Step 'test'")) {
        throw 'verify test runner self-test: scripts/verify.ps1 does not report the step it failed in'
    }

    # The package check the gate runs, and its archive read (#1143). `unzip` is not on the Windows
    # runner's Git Bash, and the gate asked for it through scripts/check-package-metadata.sh: the
    # package `dotnet pack` had just written came out as one that "does not carry the package metadata
    # a feed page needs". The read is System.IO.Compression.ZipFile now, and a package nothing could
    # open says so instead. The fixtures are real archives written by the same API, so the self-test
    # needs no zip tool either.
    $packages = Join-Path $temp 'packages'
    $completeSource = Join-Path $temp 'complete-source'
    $incompleteSource = Join-Path $temp 'incomplete-source'
    New-Item -ItemType Directory -Force -Path $packages, $completeSource, $incompleteSource | Out-Null
    @'
<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2013/05/nuspec.xsd">
  <metadata>
    <id>lunate</id>
    <version>0.1.0</version>
    <license type="expression">MIT</license>
    <readme>README.md</readme>
    <icon>lunate-logo-dark.png</icon>
    <repository type="git" url="https://github.com/lunate-agent/lunate" commit="0123456" />
  </metadata>
</package>
'@ | Set-Content -Path (Join-Path $completeSource 'lunate.nuspec') -Encoding utf8NoBOM
    Set-Content -Path (Join-Path $completeSource 'README.md') -Value '# lunate' -Encoding utf8NoBOM
    Set-Content -Path (Join-Path $completeSource 'lunate-logo-dark.png') -Value 'png' -Encoding utf8NoBOM
    $complete = Join-Path $packages 'complete.nupkg'
    [System.IO.Compression.ZipFile]::CreateFromDirectory($completeSource, $complete)

    # A complete package passes: the read found the nuspec and the check found nothing to report.
    Assert-PackageMetadata -Package $complete -PackageId 'lunate'

    # A declared readme that is not packed is the metadata failure, and its message says the archive
    # was read -- that is the sentence the missing-tool misdiagnosis used to share.
    Copy-Item -Path (Join-Path $completeSource 'lunate.nuspec') -Destination $incompleteSource
    Copy-Item -Path (Join-Path $completeSource 'lunate-logo-dark.png') -Destination $incompleteSource
    $incomplete = Join-Path $packages 'incomplete.nupkg'
    [System.IO.Compression.ZipFile]::CreateFromDirectory($incompleteSource, $incomplete)
    $metadataFailure = ''
    try {
        Assert-PackageMetadata -Package $incomplete -PackageId 'lunate'
    }
    catch {
        $metadataFailure = $_.Exception.Message
    }
    if ($metadataFailure -notmatch 'does not carry the package metadata') {
        throw "verify package metadata self-test: a package without its readme passed or was not named: $metadataFailure"
    }
    if ($metadataFailure -match 'cannot read') {
        throw "verify package metadata self-test: a package that was read was reported as unreadable: $metadataFailure"
    }

    # An archive nothing can open is a read failure that names the API, never "does not carry the
    # package metadata a feed page needs" -- the misdiagnosis this card was filed on.
    $unreadable = Join-Path $packages 'unreadable.nupkg'
    Set-Content -Path $unreadable -Value 'not a package archive' -Encoding utf8NoBOM
    $readFailure = ''
    try {
        Assert-PackageMetadata -Package $unreadable -PackageId 'lunate'
    }
    catch {
        $readFailure = $_.Exception.Message
    }
    if ($readFailure -notmatch 'cannot read') {
        throw "verify package metadata self-test: an unreadable archive did not name the read failure: $readFailure"
    }
    if ($readFailure -notmatch [regex]::Escape('System.IO.Compression.ZipFile')) {
        throw "verify package metadata self-test: the read failure does not name the API that failed: $readFailure"
    }
    if ($readFailure -match 'does not carry the package metadata') {
        throw "verify package metadata self-test: an unreadable archive was reported as bad metadata (#1143): $readFailure"
    }

    # The gate reads packages through that file; a second copy of the check in verify.ps1 is how the
    # two halves drift apart.
    if ($gate -notmatch [regex]::Escape("'package-metadata.ps1'")) {
        throw 'verify package metadata self-test: scripts/verify.ps1 does not read packages through scripts/package-metadata.ps1'
    }
    if ($gate -match 'function Assert-PackageMetadata') {
        throw 'verify package metadata self-test: scripts/verify.ps1 defines its own package-metadata check again'
    }

    # The incomplete package above makes scripts/check-package-metadata.sh exit 1, which the assertion
    # above expects, and a native command sets `$LASTEXITCODE` in the session, so that expected failure
    # outlives the script.
    # GitHub Actions' `pwsh` shell ends every step with `if ((Test-Path -LiteralPath
    # variable:\LASTEXITCODE)) { exit $LASTEXITCODE }` (actions/runner, ScriptHandlerHelpers.cs), so a
    # self-test that deliberately runs a failing check reddened the step with every assertion green and
    # nothing naming one: the `PowerShell test-runner self-tests` step of run 48894070291, at attempt 1
    # and again at attempt 2 (#1149). So assert the value the fixture leaves behind -- the exit code,
    # not the metadata message, which is the assertion above -- then clear it, so a green run leaves the
    # wrapper a zero exit code. A real failure still reports the shell's exit status, because its throw
    # happens before the clear.
    if (-not (Test-Path -LiteralPath variable:\LASTEXITCODE) -or $LASTEXITCODE -eq 0) {
        throw 'verify test runner self-test: the incomplete-package fixture must leave the shell a failing exit code'
    }
    $global:LASTEXITCODE = 0

    Write-Host 'verify: PowerShell test-runner self-tests passed'
}
catch {
    # The red this card was filed on was readable only as "Process completed with exit code 1": a
    # step's log needs an account, its `::error::` annotations do not. The next red self-test names the
    # assertion that failed, the way scripts/lib.sh's report_failed_step names a bash gate's step.
    $detail = $_.Exception.Message -replace '%', '%25' -replace "`r", '%0D' -replace "`n", '%0A'
    Write-Host "::error::verify: the PowerShell test-runner self-test failed: $detail"
    throw
}
finally {
    foreach ($name in $names) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
    Remove-Item -Recurse -Force -Path $temp -ErrorAction SilentlyContinue
}
