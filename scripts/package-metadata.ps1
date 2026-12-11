# The package-metadata half of the PowerShell gate, in a file of its own so the twin's self-test can
# exercise it: inside scripts/verify.ps1 the check could only be reached after a build, a publish and
# a perf measurement, and its archive read is exactly the part that went untested (#1143).
Set-StrictMode -Version Latest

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

# Reads a packed package into <Destination> with the archive API .NET already carries.
#
# `unzip` is not on a Windows runner's Git Bash, and this gate asked for it: the package `dotnet pack`
# had just written came out of the check as "does not carry the package metadata a feed page needs",
# which was a misdiagnosis of a package nothing had opened (#1143, run 48674555639). A package that
# cannot be read is a read failure, and the error says which API failed and on which file -- never
# that the metadata is incomplete.
function Expand-PackageArchive {
    param(
        [string]$Package,
        [string]$Destination
    )

    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    try {
        [System.IO.Compression.ZipFile]::ExtractToDirectory($Package, $Destination)
    }
    catch {
        $reason = if ($_.Exception.InnerException) { $_.Exception.InnerException.Message } else { $_.Exception.Message }
        throw "verify: cannot read ${Package} as a package archive: System.IO.Compression.ZipFile failed: ${reason} -- the package is the problem, not the metadata in it"
    }
}

# Fails when the packed .nupkg cannot render a complete feed page (licence, readme, repository). The
# rule lives in one script so bash and PowerShell cannot disagree about what "complete metadata"
# means: 0.1.0 shipped with "License missing" and "Readme missing", and an inline copy here read the
# intermediate nuspec in obj/, which pack writes differently on Windows — the Windows legs went red
# for a package that was fine (PR #235). Only the read is this side's: the script is handed the
# unpacked package, so it needs no archive tool of its own.
function Assert-PackageMetadata {
    param(
        [string]$Package,
        [string]$PackageId,
        [switch]$Prerelease
    )

    if (-not (Test-Path $Package -PathType Leaf)) {
        throw "verify: no package at $Package (dotnet pack writes <id>.<version>.nupkg to the -o directory)"
    }
    # Git Bash reads a native path in its own dialect best.
    $work = Join-Path ([System.IO.Path]::GetTempPath()) ('lunate-verify-metadata-' + [guid]::NewGuid().ToString('N'))
    try {
        Expand-PackageArchive -Package $Package -Destination $work
        $checkArgs = @(($work -replace '\\', '/'), '--id', $PackageId)
        if ($Prerelease) { $checkArgs += '--prerelease' }
        # A package the check rejects exits nonzero with its own message on stderr: that is a verdict,
        # not a PowerShell error to throw on before this can report it.
        $PSNativeCommandUseErrorActionPreference = $false
        & (Resolve-Bash) (Join-Path $PSScriptRoot 'check-package-metadata.sh') @checkArgs
        if ($LASTEXITCODE -ne 0) {
            throw "verify: $Package does not carry the package metadata a feed page needs (its archive was read; the check's message above names what is missing)"
        }
    }
    finally {
        Remove-Item -Recurse -Force -Path $work -ErrorAction SilentlyContinue
    }
}
