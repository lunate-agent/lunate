#!/usr/bin/env pwsh
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
Set-StrictMode -Version Latest

. (Join-Path $PSScriptRoot 'verify-test-runner.ps1')

# Every step reports its own duration, so the gate's wall time can be attributed without reading the
# log line by line (parity with `step`/`report_step` in scripts/verify.sh). The last step's name and
# start are also what the failed-step report in the finally block uses: an `exit` or a `throw` leaves
# only that block still knowing which step the run was in.
$script:StepName = ''
$script:StepStart = Get-Date
$script:GateStatus = 0

function Start-Step {
    param([string]$Name)

    if ($script:StepName) {
        $elapsed = [long]((Get-Date) - $script:StepStart).TotalSeconds
        Write-Host ('--- {0}: {1}s' -f $script:StepName, $elapsed)
    }
    $script:StepName = $Name
    $script:StepStart = Get-Date
    Write-Host "`n==> $Name"
}

Push-Location (Join-Path $PSScriptRoot '..')
try {
    $budgetMs = if ($env:BUDGET_MS) { [int]$env:BUDGET_MS } else { 150 }
    $configuration = if ($env:CONFIGURATION) { $env:CONFIGURATION } else { 'Release' }
    $publishDir = 'artifacts/publish'

    # English-first gate output: pin the dotnet CLI / test-runner UI language
    # (parity with scripts/verify.sh). Only UI strings are pinned, never cultures.
    if (-not $env:DOTNET_CLI_UI_LANGUAGE) { $env:DOTNET_CLI_UI_LANGUAGE = 'en' }
    $env:MSBUILDDISABLENODEREUSE = '1'

    # Stale scratch sweep (parity with scripts/verify.sh): a hard-killed run can
    # leave a lunate-verify-* dir in the temp path; remove ones older than 4
    # hours (a live gate run never lasts that long).
    Get-ChildItem -Path ([System.IO.Path]::GetTempPath()) -Directory -Filter 'lunate-verify-*' -ErrorAction SilentlyContinue |
        Where-Object { $_.LastWriteTime -lt (Get-Date).AddHours(-4) } |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

    # The gate is the FLOOR, the fastest of the runs, with the median reported beside it
    # (ADR-0005 addendum, 2026-10-25): interference on a shared runner only ever adds
    # time, so the fastest run estimates the binary and the median estimates the machine.
    function Measure-Startup {
        param($Bin, $File)
        Write-Host "verify: benchmarking: $Bin --version"
        hyperfine --warmup 3 --runs 20 --export-json $File "$Bin --version" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'verify: hyperfine failed' }
        # Two JSON shapes are in the wild (hyperfine 2.x writes the statistics under
        # .results[].summary.time_wall_clock, 1.x writes .min/.median at the top level), and
        # StrictMode makes a missing property an error — ask the object which properties it
        # has instead of assuming either. A shape that fits neither throws: a gate that cannot
        # read its measurement must fail, never pass with an empty one.
        $result = (Get-Content $File -Raw | ConvertFrom-Json).results[0]
        $wall = if ($result.PSObject.Properties['summary']) {
            $result.summary.time_wall_clock
        } else {
            $result
        }
        $floor = if ($wall.PSObject.Properties['min']) {
            $wall.min
        } elseif ($result.PSObject.Properties['times']) {
            ($result.times | Measure-Object -Minimum).Minimum
        } else {
            $null
        }
        $median = if ($wall.PSObject.Properties['median']) {
            $wall.median
        } elseif ($result.PSObject.Properties['median']) {
            $result.median
        } else {
            $null
        }
        if ($null -eq $floor -or $null -eq $median) {
            throw 'verify: the hyperfine JSON carries no wall-clock timing'
        }
        return [pscustomobject]@{
            Floor  = [math]::Round($floor * 1000)
            Median = [math]::Round($median * 1000)
        }
    }

    # Git Bash is the bash Windows has, and the runner does not always put it on PATH: its own
    # `shell: bash` resolves the executable from the Git installation, so do the same.
    function Resolve-Bash {
        $onPath = Get-Command bash -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($onPath) { return $onPath.Source }
        foreach ($root in @($env:ProgramFiles, ${env:ProgramFiles(x86)})) {
            if (-not $root) { continue }
            $candidate = Join-Path $root 'Git/bin/bash.exe'
            if (Test-Path $candidate) { return $candidate }
        }
        throw 'verify: bash is required to run scripts/check-package-metadata.sh; install Git Bash (Windows) or run the bash gate'
    }

    # A feed path is written into an XML attribute of the nuget.config files the roundtrips hand
    # `dotnet restore`, and a temp path may carry `&` (Windows allows it in a profile path) or `<`
    # (valid on Unix): raw, the file is malformed XML and the restore fails before it can prove
    # anything (#936). This is XML attribute encoding of the five characters an attribute may not
    # carry raw, `&` first so the entities the others write survive. Parity with xml_attribute in
    # scripts/verify.sh.
    function ConvertTo-XmlAttribute {
        param([string]$Value)
        return $Value.Replace('&', '&amp;').Replace('<', '&lt;').Replace('>', '&gt;').Replace('"', '&quot;').Replace("'", '&apos;')
    }

    # Fails when the packed .nupkg cannot render a complete feed page (licence, readme,
    # repository). The rule lives in one script so bash and PowerShell cannot disagree about what
    # "complete metadata" means: 0.1.0 shipped with "License missing" and "Readme missing", and an
    # inline copy here read the intermediate nuspec in obj/, which pack writes differently on
    # Windows — the Windows legs went red for a package that was fine (PR #235).
    function Assert-PackageMetadata {
        param([string]$Package, [string]$PackageId, [switch]$Prerelease)
        if (-not (Test-Path $Package)) {
            throw "verify: no package at $Package (dotnet pack writes <id>.<version>.nupkg to the -o directory)"
        }
        # Git Bash reads a native path in its own dialect best.
        $native = ($Package -replace '\\', '/')
        $checkArgs = @($native, '--id', $PackageId)
        if ($Prerelease) { $checkArgs += '--prerelease' }
        & (Resolve-Bash) (Join-Path $PSScriptRoot 'check-package-metadata.sh') @checkArgs
        if ($LASTEXITCODE -ne 0) {
            throw "verify: $Package does not carry the package metadata a feed page needs"
        }
    }

    if (-not $env:RID) {
        $arch = switch ([System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()) {
            'X64' { 'x64' }
            'Arm64' { 'arm64' }
            default { throw "verify: unsupported architecture: $_; set RID explicitly, for example RID=win-x64" }
        }
        $env:RID = "win-$arch"
    }

    Start-Step 'tools'
    # CSharpier is pinned in .config/dotnet-tools.json; restore makes it available locally.
    dotnet tool restore
    if ($LASTEXITCODE -ne 0) {
        throw 'verify: dotnet tool restore failed; run it from the repository root to install CSharpier (pinned in .config/dotnet-tools.json)'
    }
    dotnet csharpier --version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'verify: csharpier not found; install it with: dotnet tool restore' }

    Start-Step 'build'
    dotnet build lunate.slnx -c $configuration --nologo
    if ($LASTEXITCODE -ne 0) { throw 'verify: build failed' }

    Start-Step 'provider runtime assets'
    # Providers are compile-private to Lunate.Ai, but their runtime assets must reach
    # the app output or provider construction fails at run time.
    foreach ($assembly in @('Anthropic', 'OpenAI', 'Microsoft.Extensions.AI')) {
        $asset = "src/Lunate.Coding/bin/$configuration/net11.0/${assembly}.dll"
        if (-not (Test-Path $asset)) {
            throw "verify: ${assembly}.dll is missing from the Lunate.Coding build output"
        }
    }

    # Publish and measure the startup budget BEFORE the test suite: the same gate, taken
    # on a quiet machine. Measured after fifteen minutes of tests, the median is reading
    # the runner's thermal and scheduler state, not the product (ADR-0005 keeps the budget).
    $binary = Join-Path (Join-Path $publishDir $env:RID) 'lunate.exe'
    # ADR-0008: release builds are single file + ReadyToRun WITHOUT compression
    # (compression crashed on macOS and costs startup time; archives are
    # compressed instead). Kept aligned with scripts/verify.sh and release.yml.
    Start-Step "publish ($env:RID)"
    dotnet publish src/Lunate.Coding/Lunate.Coding.csproj `
        -c $configuration `
        -r $env:RID `
        --self-contained true `
        -p:PublishSingleFile=true `
        -p:PublishReadyToRun=true `
        -o (Join-Path $publishDir $env:RID) `
        --nologo
    if ($LASTEXITCODE -ne 0) { throw 'verify: publish failed' }

    Start-Step 'startup budget'
    $resultsFile = 'artifacts/perf.json'
    New-Item -ItemType Directory -Force -Path (Split-Path $resultsFile) | Out-Null
    # hyperfine runs commands through cmd.exe on Windows, which cannot execute quoted
    # relative paths; pass the absolute Windows path instead.
    $binaryFull = (Resolve-Path $binary).Path
    & $binaryFull --version | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "verify: binary failed to run: $binaryFull" }

    $startup = Measure-Startup -Bin $binaryFull -File $resultsFile
    Write-Host "startup: floor $($startup.Floor) ms (median $($startup.Median) ms, budget $budgetMs ms)"
    # Noise policy (ADR-0005, mirrors scripts/perf.sh): a single budget miss re-runs
    # the measurement once before failing, so a shared-runner noise burst does not
    # redden the gate while a material regression still misses both attempts.
    if ($startup.Floor -gt $budgetMs) {
        Write-Host "startup floor $($startup.Floor) ms exceeds budget $budgetMs ms; re-running once (noise policy)"
        $startup = Measure-Startup -Bin $binaryFull -File $resultsFile
        Write-Host "startup: floor $($startup.Floor) ms (median $($startup.Median) ms, budget $budgetMs ms; retry)"
    }
    if ($startup.Floor -gt $budgetMs) {
        Write-Error "startup budget exceeded: fastest of 20 runs $($startup.Floor) ms > $budgetMs ms (median $($startup.Median) ms)" -ErrorAction Continue
        $script:GateStatus = 1
        exit 1
    }

    Start-Step 'test'
    # The Category=Perf budget check is excluded from the main pass and runs as
    # its own step below, so the pass stays fast and the budget is still enforced.
    Invoke-Tests -Label 'test' -TestArgs @('test', '--solution', 'lunate.slnx', '-c', $configuration, '--filter-not-trait', 'Category=Perf')

    Start-Step 'path index budget'
    Invoke-Tests -Label 'path index budget' -TestArgs @('test', '--project', 'tests/Lunate.Coding.Tests/Lunate.Coding.Tests.csproj', '-c', $configuration, '--no-build', '--filter-trait', 'Category=Perf')

    Start-Step 'write verifier budget'
    Invoke-Tests -Label 'write verifier budget' -TestArgs @('test', '--project', 'tests/Lunate.Roslyn.Tests/Lunate.Roslyn.Tests.csproj', '-c', $configuration, '--no-build', '--filter-trait', 'Category=Perf')

    Start-Step 'install script (fixture release)'
    $version = [regex]::Match((Get-Content Directory.Build.props -Raw), '<Version>(.*?)</Version>').Groups[1].Value
    if (-not $version) { throw 'verify: cannot read <Version> from Directory.Build.props' }

    $installTmp = Join-Path ([System.IO.Path]::GetTempPath()) ('lunate-verify-install-' + [guid]::NewGuid().ToString('N'))
    $fixture = Join-Path $installTmp 'fixture'
    $latestDir = Join-Path $fixture 'latest/download'
    $pinnedDir = Join-Path $fixture "download/v$version"
    $prefix = Join-Path $installTmp 'prefix'
    $prefixFlags = Join-Path $installTmp 'prefix-flags'
    New-Item -ItemType Directory -Force -Path $latestDir, $pinnedDir, $prefix, $prefixFlags | Out-Null
    # The fixture installs append GUID temp dirs to the user PATH; snapshot it so
    # the finally block restores it instead of leaving dangling entries behind.
    $userPathBefore = [Environment]::GetEnvironmentVariable('Path', 'User')
    try {
        $zipName = 'lunate-win-x64.zip'
        $zip = Join-Path $latestDir $zipName
        Compress-Archive -Path (Join-Path $publishDir "$env:RID/lunate.exe") -DestinationPath $zip
        $hash = (Get-FileHash -Algorithm SHA256 -Path $zip).Hash.ToLowerInvariant()
        $sumsLine = "$hash  $zipName"
        Set-Content -Path (Join-Path $latestDir 'SHA256SUMS') -Value $sumsLine -Encoding ascii
        Copy-Item -Path $zip -Destination (Join-Path $pinnedDir $zipName)
        Set-Content -Path (Join-Path $pinnedDir 'SHA256SUMS') -Value $sumsLine -Encoding ascii

        # (a) Default install: the environment supplies only the releases base.
        $env:LUNATE_INSTALL_BASE_URL = 'file:///' + ($fixture -replace '\\', '/')
        $env:LUNATE_INSTALL_PREFIX = $prefix
        Remove-Item Env:LUNATE_INSTALL_VERSION -ErrorAction SilentlyContinue
        & ./install.ps1
        $published = & $binaryFull --version
        $installed = & (Join-Path $prefix 'lunate.exe') --version
        if ($installed -ne $published) {
            throw "verify: installed lunate reports $installed, expected $published"
        }

        # (b) -Version/-Prefix must drive the composed URL and the target directory.
        Remove-Item Env:LUNATE_INSTALL_PREFIX -ErrorAction SilentlyContinue
        & ./install.ps1 -Version "v$version" -Prefix $prefixFlags
        $installedFlags = & (Join-Path $prefixFlags 'lunate.exe') --version
        if ($installedFlags -ne $published) {
            throw "verify: installed lunate reports $installedFlags (flags), expected $published"
        }

        # (c) A tag with no release directory must fail even though latest/ exists:
        # the tag participates in the URL the script composes.
        $badTag = $false
        try {
            & ./install.ps1 -Version 'v9.9.9' -Prefix (Join-Path $installTmp 'prefix-bad-tag')
        }
        catch { $badTag = $true }
        if (-not $badTag) { throw 'verify: install.ps1 installed a nonexistent version v9.9.9 from the fixture' }

        $badFixture = Join-Path $installTmp 'bad-fixture'
        Copy-Item -Recurse -Path $fixture -Destination $badFixture
        [System.IO.File]::AppendAllText((Join-Path $badFixture "latest/download/$zipName"), 'corrupt')
        $badPrefix = Join-Path $installTmp 'bad-prefix'
        New-Item -ItemType Directory -Force -Path $badPrefix | Out-Null
        $env:LUNATE_INSTALL_BASE_URL = 'file:///' + ($badFixture -replace '\\', '/')
        $env:LUNATE_INSTALL_PREFIX = $badPrefix
        $aborted = $false
        try { & ./install.ps1 } catch { $aborted = $true }
        if (-not $aborted) { throw 'verify: install.ps1 accepted a checksum mismatch' }
        if (Test-Path (Join-Path $badPrefix 'lunate.exe')) {
            throw 'verify: install.ps1 left a partial install after a checksum mismatch'
        }

        # Architecture: ARM64 (either variable) is refused; the WOW64 edge
        # (32-bit PowerShell on x64) must install.
        $previousArch = $env:PROCESSOR_ARCHITECTURE
        $previousArchW6432 = $env:PROCESSOR_ARCHITEW6432
        try {
            $env:PROCESSOR_ARCHITECTURE = 'ARM64'
            $env:PROCESSOR_ARCHITEW6432 = 'ARM64'
            $refusal = ''
            try { & ./install.ps1 } catch { $refusal = $_.Exception.Message }
            if ($refusal -notmatch 'win-x64') {
                throw "verify: install.ps1 did not refuse ARM64: $refusal"
            }

            $env:LUNATE_INSTALL_BASE_URL = 'file:///' + ($fixture -replace '\\', '/')
            $env:PROCESSOR_ARCHITECTURE = 'x86'
            $env:PROCESSOR_ARCHITEW6432 = 'AMD64'
            # The trailing slash must match the existing PATH entry from (a):
            # no duplicate entry, no false 'added to PATH' hint.
            & ./install.ps1 -Prefix ($prefix + '/')
            $wow64 = & (Join-Path $prefix 'lunate.exe') --version
            if ($wow64 -ne $published) {
                throw "verify: WOW64 install reports $wow64, expected $published"
            }
        }
        finally {
            $env:PROCESSOR_ARCHITECTURE = $previousArch
            if ($null -eq $previousArchW6432) {
                Remove-Item Env:PROCESSOR_ARCHITEW6432 -ErrorAction SilentlyContinue
            }
            else {
                $env:PROCESSOR_ARCHITEW6432 = $previousArchW6432
            }
        }

        $entries = @(([Environment]::GetEnvironmentVariable('Path', 'User')) -split ';')
        $normalizedPrefix = ($prefix -replace '/', '\').TrimEnd('\')
        $pathMatches = @($entries | Where-Object { $_.Trim().Replace('/', '\').TrimEnd('\') -ieq $normalizedPrefix })
        if ($pathMatches.Count -ne 1) {
            throw "verify: the user PATH holds $($pathMatches.Count) entries for $prefix; expected 1 (separators normalize)"
        }
    }
    finally {
        [Environment]::SetEnvironmentVariable('Path', $userPathBefore, 'User')
        Remove-Item Env:LUNATE_INSTALL_BASE_URL -ErrorAction SilentlyContinue
        Remove-Item Env:LUNATE_INSTALL_PREFIX -ErrorAction SilentlyContinue
        Remove-Item Env:LUNATE_INSTALL_VERSION -ErrorAction SilentlyContinue
        Remove-Item -Recurse -Force -Path $installTmp -ErrorAction SilentlyContinue
    }

    Start-Step 'tool package roundtrip'
    $toolTmp = Join-Path ([System.IO.Path]::GetTempPath()) ('lunate-verify-tool-' + [guid]::NewGuid().ToString('N'))
    $feed = Join-Path $toolTmp 'feed'
    $toolPath = Join-Path $toolTmp 'tools'
    New-Item -ItemType Directory -Force -Path $feed | Out-Null
    try {
        dotnet pack src/Lunate.Coding/Lunate.Coding.csproj -c $configuration -o $feed --nologo
        if ($LASTEXITCODE -ne 0) { throw 'verify: dotnet pack failed' }
        Assert-PackageMetadata -Package (Join-Path $feed "lunate.$version.nupkg") -PackageId 'lunate'
        dotnet tool install --tool-path $toolPath --add-source $feed lunate --version $version
        if ($LASTEXITCODE -ne 0) { throw 'verify: dotnet tool install failed' }
        $toolVersion = & (Join-Path $toolPath 'lunate.exe') --version
        if (($toolVersion -split '\+')[0] -ne $version) {
            throw "verify: tool roundtrip reports $toolVersion, expected $version"
        }
    }
    finally {
        Remove-Item -Recurse -Force -Path $toolTmp -ErrorAction SilentlyContinue
    }

    Start-Step 'extension package roundtrip'
    # The release ships an extension package beside the tool, so the bundle `dotnet pack` writes is a
    # product artifact, not a test fixture. Pack the sample, install it from a folder feed with the
    # published binary, verify the record and uninstall — the same cycle the release smoke runs
    # against nuget.org, so a layout change fails on every commit instead of at a tag.
    $packageTmp = Join-Path ([System.IO.Path]::GetTempPath()) ('lunate-verify-package-' + [guid]::NewGuid().ToString('N'))
    $packageFeed = Join-Path $packageTmp 'feed'
    # Both land in XML attributes of the configuration below, so both are attribute-escaped first.
    $packageFeedXml = ConvertTo-XmlAttribute ($packageFeed -replace '\\', '/')
    $packagePackagesXml = ConvertTo-XmlAttribute ((Join-Path $packageTmp 'packages') -replace '\\', '/')
    $packageTree = Join-Path $packageTmp 'worktree'
    $packageHome = Join-Path $packageTmp 'home'
    New-Item -ItemType Directory -Force -Path $packageFeed, $packageTree, $packageHome | Out-Null
    try {
        dotnet pack extensions/subagents/SubagentsExtension/SubagentsExtension.csproj -c $configuration -o $packageFeed --nologo
        if ($LASTEXITCODE -ne 0) { throw 'verify: dotnet pack of the extension sample failed' }
        Assert-PackageMetadata `
            -Package (Join-Path $packageFeed "Lunate.Extensions.Subagents.$version.nupkg") `
            -PackageId 'Lunate.Extensions.Subagents'
        $nugetConfig = @"
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="local" value="$($packageFeedXml)" />
  </packageSources>
  <config>
    <add key="globalPackagesFolder" value="$($packagePackagesXml)" />
  </config>
</configuration>
"@
        Set-Content -Path (Join-Path $packageTree 'nuget.config') -Value $nugetConfig -Encoding utf8
        $package = 'Lunate.Extensions.Subagents'
        # $binary is relative to the repository root, and the cycle below runs from $packageTree
        # so the folder feed's nuget.config is found: resolve it first, or cmd cannot find the exe.
        $packageBinary = (Resolve-Path $binary).Path
        Push-Location $packageTree
        try {
            $env:LUNATE_HOME = $packageHome
            & $packageBinary install "$package@$version"
            if ($LASTEXITCODE -ne 0) { throw 'verify: lunate install of the extension sample failed' }
            & $packageBinary packages --verify
            if ($LASTEXITCODE -ne 0) { throw 'verify: lunate packages --verify failed for the extension sample' }
            & $packageBinary uninstall $package
            if ($LASTEXITCODE -ne 0) { throw 'verify: lunate uninstall of the extension sample failed' }
            if (Test-Path (Join-Path $packageHome 'extensions/subagents')) {
                throw 'verify: the extension package roundtrip left the extension behind'
            }
            if (Get-ChildItem -Path $packageHome -Filter install.json -Recurse -ErrorAction SilentlyContinue) {
                throw 'verify: the extension package roundtrip left an install record behind'
            }
        }
        finally {
            Pop-Location
            Remove-Item Env:LUNATE_HOME -ErrorAction SilentlyContinue
        }
    }
    finally {
        Remove-Item -Recurse -Force -Path $packageTmp -ErrorAction SilentlyContinue
    }

    Start-Step 'contract package roundtrip'
    # The extension contract ships beside the tool (#237), on the same tag and no looser: the five
    # SDK packages are checked by the same metadata script (the preview pair under the prerelease
    # flag), then the template's NuGet shape is proven against this feed — the packages nuget.org
    # serves after the next tag, exercised on every commit where they exist only in dist/.
    # Parity with scripts/verify.sh's contract package roundtrip; the rule set lives in one
    # script so bash and PowerShell cannot disagree.
    $contractTmp = Join-Path ([System.IO.Path]::GetTempPath()) ('lunate-verify-contract-' + [guid]::NewGuid().ToString('N'))
    $contractFeed = Join-Path $contractTmp 'feed'
    New-Item -ItemType Directory -Force -Path $contractFeed | Out-Null
    try {
        foreach ($contractProject in @(
            'src/Lunate.Contracts/Lunate.Contracts.csproj',
            'src/Lunate.Decisions.Model/Lunate.Decisions.Model.csproj',
            'src/Lunate.Extensibility.Abstractions/Lunate.Extensibility.Abstractions.csproj',
            'src/Lunate.Agent/Lunate.Agent.csproj',
            'src/Lunate.Extensibility.Testing/Lunate.Extensibility.Testing.csproj'
        )) {
            dotnet pack $contractProject -c $configuration -o $contractFeed --nologo -nodeReuse:false
            if ($LASTEXITCODE -ne 0) { throw "verify: dotnet pack failed for $contractProject" }
        }
        # The contract trio carries the API version plus the tag's prerelease suffix, the preview pair
        # the product version while it is a prerelease and <version>-preview.1 otherwise. The csprojs
        # hold $(ContractVersion) and $(PreviewVersion), so this derives from Directory.Build.props —
        # the same rule scripts/release-versions.sh runs for the bash gate and the pack-only job.
        $propsXml = Get-Content 'Directory.Build.props' -Raw
        $productVersion = [regex]::Match($propsXml, '<Version>([^<]+)</Version>').Groups[1].Value
        $apiVersion = [regex]::Match($propsXml, '<ContractApiVersion>([^<]+)</ContractApiVersion>').Groups[1].Value
        if (-not $productVersion -or -not $apiVersion) {
            throw 'verify: cannot read <Version> and <ContractApiVersion> from Directory.Build.props'
        }
        $dash = $productVersion.IndexOf('-')
        $suffix = if ($dash -ge 0) { $productVersion.Substring($dash) } else { '' }
        $contractVersion = "$apiVersion$suffix"
        $previewVersion = if ($dash -ge 0) { $productVersion } else { "$productVersion-preview.1" }
        Assert-PackageMetadata -Package (Join-Path $contractFeed "Lunate.Contracts.$contractVersion.nupkg") -PackageId 'Lunate.Contracts'
        Assert-PackageMetadata -Package (Join-Path $contractFeed "Lunate.Decisions.Model.$contractVersion.nupkg") -PackageId 'Lunate.Decisions.Model'
        Assert-PackageMetadata -Package (Join-Path $contractFeed "Lunate.Extensibility.Abstractions.$contractVersion.nupkg") -PackageId 'Lunate.Extensibility.Abstractions'
        Assert-PackageMetadata -Package (Join-Path $contractFeed "Lunate.Agent.$previewVersion.nupkg") -PackageId 'Lunate.Agent' -Prerelease
        Assert-PackageMetadata -Package (Join-Path $contractFeed "Lunate.Extensibility.Testing.$previewVersion.nupkg") -PackageId 'Lunate.Extensibility.Testing' -Prerelease
        # Restore and build the child extension directly too: the test project's after-build target
        # invokes it as a second project, whose assets file would otherwise still describe the
        # earlier in-repository ProjectReference shape.
        #
        # The packages carry the version the release publishes, and a feed serves that version from
        # the moment the release is out — so a machine's global packages folder can already hold a
        # copy of the same id and version whose content is an earlier commit's, and NuGet binds an
        # installed copy before it asks any source. The macOS leg of run 44012040507 did exactly
        # that (#932): the template built against the published 1.16.0 contract instead of this
        # checkout's union and failed on the switch the union closes (CS8509). So the roundtrip
        # restores into a packages folder of its own for this run; what is proven here is this
        # checkout's shape, never a cache's.
        #
        # The sources are a configuration file of the roundtrip's own rather than `--source`/
        # `--packages` flags, for the same reason: a release also serves the contract on nuget.org
        # under the same id and version, and "the local feed is asked first" is an ordering rule, not
        # a guarantee — the source that answers is the source that provides the package, and on a
        # runner whose own NuGet cache is warm that can be the released copy (#936).
        # `packageSourceMapping` makes the packed feed the only source `Lunate.*` may come from, so
        # ordering, the HTTP cache and the runner's machine-wide NuGet configuration cannot decide
        # which shape the gate proved. nuget.org stays, for the test SDK the template's test project
        # needs. `--configfile` also means the machine's own configuration is not read at all, and
        # `--no-restore` on the builds keeps the assets file the restores wrote. Parity with
        # scripts/verify.sh.
        $templatePackages = Join-Path $contractTmp 'packages'
        $contractConfig = Join-Path $contractTmp 'nuget.config'
        # The feed path becomes an XML attribute below: a temp directory may hold `&` or `<`, and the
        # raw path makes the configuration malformed XML, which fails the restore before it proves
        # anything. The raw path stays for pack and the metadata checks.
        $contractFeedXml = ConvertTo-XmlAttribute ($contractFeed -replace '\\', '/')
        $configXml = @"
<?xml version="1.0" encoding="utf-8"?>
<configuration>
  <packageSources>
    <clear />
    <add key="packed" value="$($contractFeedXml)" />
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
"@
        Set-Content -Path $contractConfig -Value $configXml -Encoding utf8NoBOM
        dotnet restore templates/extension/TemplateExtension/TemplateExtension.csproj -p:LunateUseNuGetContracts=true --configfile "$contractConfig" --packages "$templatePackages" --nologo -nodeReuse:false
        if ($LASTEXITCODE -ne 0) { throw 'verify: contract feed restore of the template extension failed' }
        dotnet build templates/extension/TemplateExtension/TemplateExtension.csproj -c $configuration -p:LunateUseNuGetContracts=true --no-restore --nologo -nodeReuse:false
        if ($LASTEXITCODE -ne 0) { throw 'verify: the template NuGet build failed' }
        dotnet restore templates/extension/TemplateExtension.Tests/TemplateExtension.Tests.csproj -p:LunateUseNuGetContracts=true --configfile "$contractConfig" --packages "$templatePackages" --nologo -nodeReuse:false
        if ($LASTEXITCODE -ne 0) { throw 'verify: contract feed restore of the template failed' }
        dotnet build templates/extension/TemplateExtension.Tests/TemplateExtension.Tests.csproj -c $configuration -p:LunateUseNuGetContracts=true --no-restore --nologo -nodeReuse:false
        if ($LASTEXITCODE -ne 0) { throw 'verify: the template NuGet build failed' }
    }
    finally {
        Remove-Item -Recurse -Force -Path $contractTmp -ErrorAction SilentlyContinue
    }

    # Formatting, docs lint and the public-API diff are source-identical on every OS. CI runs
    # them once in the `platform` job; an OS leg sets VERIFY_SKIP_PLATFORM_CHECKS=1 so it does not
    # pay for a second copy (#435). A local Windows run keeps the full gate.
    if ($env:VERIFY_SKIP_PLATFORM_CHECKS -ne '1') {
        Start-Step 'format'
        # CSharpier owns formatting; dotnet format keeps style and analyzer duties.
        dotnet csharpier check .
        if ($LASTEXITCODE -ne 0) { throw 'verify: format check failed (dotnet csharpier check .)' }

        dotnet format style lunate.slnx --verify-no-changes --no-restore
        if ($LASTEXITCODE -ne 0) { throw 'verify: style check failed' }

        dotnet format analyzers lunate.slnx --verify-no-changes --no-restore
        if ($LASTEXITCODE -ne 0) { throw 'verify: analyzers check failed' }

        Start-Step 'docs lint'
        if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
            throw 'verify: Node.js is required for the documentation lint step; install Node.js (npx runs the pinned markdownlint-cli2)'
        }
        npx --yes markdownlint-cli2@0.23.3
        if ($LASTEXITCODE -ne 0) { throw 'verify: documentation lint failed' }

        Start-Step 'public API'
        # Compare against the merge base with origin/main, then main, then HEAD
        # (working tree only) when neither exists.
        $base = git merge-base HEAD origin/main 2>$null
        if ($LASTEXITCODE -ne 0) {
            $base = git merge-base HEAD main 2>$null
        }
        if ($LASTEXITCODE -ne 0) {
            $base = 'HEAD'
            [Console]::Error.WriteLine('note: no main ref found; comparing the working tree only')
        }
        # Edits and deletions of existing Shipped files fail; a newly added
        # tracking file is the bootstrap path and does not trip the gate.
        git diff --exit-code --diff-filter=MD $base -- '*PublicAPI.Shipped.txt'
        if ($LASTEXITCODE -ne 0) { throw "verify: PublicAPI.Shipped.txt changed relative to $base" }
    }

    Write-Host 'verify: OK'
}
catch {
    # A throw everywhere else in the gate: the report below names the step it happened in, and the
    # status is what pwsh returns for an uncaught error.
    $script:GateStatus = 1
    throw
}
finally {
    # First, because the rest of this handler is bookkeeping: a red leg must name the step it stopped
    # in before anything that could fail or be slow runs (see Write-FailedStep in
    # scripts/verify-test-runner.ps1, the twin of report_failed_step in scripts/lib.sh).
    $elapsed = [long]((Get-Date) - $script:StepStart).TotalSeconds
    Write-FailedStep -Step $script:StepName -Status $script:GateStatus -ElapsedSeconds $elapsed
    Pop-Location
}
