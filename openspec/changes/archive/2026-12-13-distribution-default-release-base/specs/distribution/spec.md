## MODIFIED Requirements

### Requirement: Install script (sh)

The repository SHALL provide `install.sh` for macOS and Linux: it detects the platform (`Darwin`+`arm64` → `osx-arm64`, `Linux`+`x86_64` → `linux-x64`), downloads the matching release archive and `SHA256SUMS` (latest, or the tag given via `--version` / `LUNATE_INSTALL_VERSION`), verifies the archive's SHA-256 before extracting, installs the `lunate` binary into `$HOME/.local/bin` (or `--prefix` / `LUNATE_INSTALL_PREFIX`), and prints the installed version plus a PATH hint when the directory is not on `PATH`. `LUNATE_INSTALL_BASE_URL` SHALL override the releases base (`https://github.com/lunate-agent/lunate/releases` — the canonical repository — by default) and the script SHALL compose `latest/download/<asset>` or `download/<tag>/<asset>` from it (the test seam; `file://` URLs SHALL work). Unsupported platforms SHALL be refused with a message pointing Windows users at `install.ps1`, and the script SHALL never require `sudo` or leave a partial install behind.

#### Scenario: A supported platform installs from a release

- **GIVEN** a release containing the platform's archive and `SHA256SUMS`
- **WHEN** `install.sh` runs against it
- **THEN** the checksum is verified, `lunate` is installed into the target directory, is executable, and the installed version is printed

#### Scenario: A checksum mismatch aborts

- **GIVEN** an archive whose bytes do not match `SHA256SUMS`
- **WHEN** `install.sh` runs
- **THEN** it exits non-zero with a clear error and installs nothing

#### Scenario: An unsupported platform is refused

- **GIVEN** a platform outside the map (for example macOS on x86_64, or a non-Unix shell)
- **WHEN** `install.sh` runs
- **THEN** it exits non-zero naming the platform, and Windows is pointed at `install.ps1`

#### Scenario: Version and prefix flags are honoured

- **GIVEN** `--version` and `--prefix` arguments
- **WHEN** `install.sh` runs
- **THEN** the download composes that tag into the URL and the binary lands in that directory

#### Scenario: No override means the canonical releases base

- **GIVEN** a run with `LUNATE_INSTALL_BASE_URL` unset
- **WHEN** `install.sh` composes its download URLs
- **THEN** it composes `https://github.com/lunate-agent/lunate/releases/latest/download/<asset>` for the latest release, or `https://github.com/lunate-agent/lunate/releases/download/<tag>/<asset>` for the tag it was given

### Requirement: Install script (PowerShell)

The repository SHALL provide `install.ps1` for Windows: on x86_64 it downloads `lunate-win-x64.zip` and `SHA256SUMS` (same seams as `install.sh`, settable via environment variables so `irm | iex` works without parameters), verifies the SHA-256 with `Get-FileHash`, expands into `%LOCALAPPDATA%\Programs\lunate`, adds that directory to the user `PATH` when missing, and prints the installed version plus a restart-shell hint. Its default releases base SHALL be the same canonical repository as `install.sh`,
`https://github.com/lunate-agent/lunate/releases`, and `LUNATE_INSTALL_BASE_URL` SHALL override it. Unsupported architectures SHALL be refused, and it SHALL make no machine-wide changes.

#### Scenario: Windows installs from a release

- **GIVEN** a release containing the zip and `SHA256SUMS`
- **WHEN** `install.ps1` runs
- **THEN** the checksum is verified, `lunate.exe` is installed, runs, and the user `PATH` contains the install directory

#### Scenario: A checksum mismatch aborts

- **GIVEN** a zip whose bytes do not match `SHA256SUMS`
- **WHEN** `install.ps1` runs
- **THEN** it exits non-zero with a clear error and installs nothing

#### Scenario: No override means the canonical releases base

- **GIVEN** a run with `LUNATE_INSTALL_BASE_URL` unset
- **WHEN** `install.ps1` composes its download URLs
- **THEN** it composes `https://github.com/lunate-agent/lunate/releases/latest/download/<asset>` for the latest release, or `https://github.com/lunate-agent/lunate/releases/download/<tag>/<asset>` for the tag it was given

## ADDED Requirements

### Requirement: Both installers and the spec name one release base

The default releases base named by this capability SHALL be the canonical repository's releases page,
`https://github.com/lunate-agent/lunate/releases`, in `install.sh`, in `install.ps1` and in this spec alike,
so a user's plain `sh install.sh` and `irm | iex` install fetches the release the project actually publishes
and the documented default cannot drift from the one the scripts carry. The gate SHALL check the three
against each other from the files, with no network access.

#### Scenario: The default is one URL in all three places

- **GIVEN** `install.sh`, `install.ps1` and this capability's spec
- **WHEN** the gate's install-contract check reads them
- **THEN** the releases base each installer falls back to without `LUNATE_INSTALL_BASE_URL`, and the base this spec names as the default, are `https://github.com/lunate-agent/lunate/releases`, and the check fails naming the file that disagrees when one of them differs

#### Scenario: The override still wins

- **GIVEN** a run with `LUNATE_INSTALL_BASE_URL` set to a local fixture
- **WHEN** either installer composes its download URLs
- **THEN** the fixture base is used instead of the canonical default, so the gate's roundtrips keep working offline
