using System.Runtime.InteropServices;
using Lunate.Ai;
using Lunate.Tui;

namespace Lunate.Coding;

/// <summary>
/// The injectable facts of <c>lunate doctor</c>; production leaves every value null. The paths
/// name a state root and derive the files beneath it, so a test can report on a directory it owns
/// without moving the process's own <c>LUNATE_HOME</c>.
/// </summary>
internal sealed record DoctorSeams
{
    public string? StatePath { get; init; }

    public string? SettingsPath { get; init; }

    public string? AuthPath { get; init; }

    public string? ProviderStorePath { get; init; }

    public string? ModelsPath { get; init; }

    public string? UpdateCheckCachePath { get; init; }

    public Func<string, string?>? Environment { get; init; }

    public string? ProcessPath { get; init; }

    public string? BaseDirectory { get; init; }

    public bool? IsWindows { get; init; }

    public string? OsDescription { get; init; }

    public Architecture? Architecture { get; init; }

    public bool? IsInteractive { get; init; }

    public int? Columns { get; init; }

    public Func<string, bool>? ExecutableAvailable { get; init; }

    public Func<DateTimeOffset>? Clock { get; init; }

    public string? Version { get; init; }

    // The run-environment seams: the guard's targets, probe and shell, and the directory its
    // Landlock rules are anchored to. Production leaves them null.
    public GuardTarget? BashGuardTarget { get; init; }

    public GuardProbe? BashGuardProbe { get; init; }

    public ResolvedShell? Shell { get; init; }

    public string? WorkingDirectory { get; init; }
}

internal sealed record DoctorPath(string Path, bool Exists);

/// <summary>
/// The credential fact: exactly absent, or present with where it came from. The union is closed,
/// so no other state can be constructed or serialized (spec: doctor reports present or absent).
/// </summary>
internal union DoctorCredential(CredentialAbsent, CredentialPresent)
{
    internal static DoctorCredential Absent { get; } = new CredentialAbsent();
}

/// <summary>The credential is not present in the run's environment or store.</summary>
internal sealed record CredentialAbsent;

/// <summary>The credential is present; <c>Source</c> names where it came from.</summary>
internal sealed record CredentialPresent(string Source);

internal sealed record DoctorContainerEngines(bool Docker, bool Podman, string? Selected);

/// <summary>The state root the CLI bound and the variable that supplied it, null for the default.</summary>
internal sealed record DoctorHome(string Path, string? Variable);

/// <summary>The guard state a run would resolve here, with the notice it would print.</summary>
internal sealed record DoctorGuard(BashGuardStatus Status, string? Notice)
{
    internal static DoctorGuard Disabled { get; } = new(BashGuardStatus.Disabled, null);
}

/// <summary>A configured tool the run would not register, with the reason the run gives.</summary>
internal sealed record DoctorToolRefusal(string Name, string Reason);

/// <summary>The offered tool names plus the configured names the run cannot register here.</summary>
internal sealed record DoctorToolPlan(
    IReadOnlyList<string> Offered,
    IReadOnlyList<DoctorToolRefusal> NotOffered
);

/// <summary>
/// The resolved model fact and the sources a usage resolves against. A null <see cref="Catalog"/> means
/// the sources could not be read, and <see cref="Error"/> names why; the tool list then reports every
/// configured usage-backed tool as not offered instead of guessing.
/// </summary>
internal sealed record DoctorModelSources(
    string? Provider,
    string? Model,
    DoctorCredential Credential,
    IReadOnlyList<ProviderEntry> Providers,
    ModelCatalog? Catalog,
    string? Error,
    Func<ResolvedModelProfile, string?>? UsageCredentialReason = null
)
{
    internal static DoctorModelSources None { get; } =
        new(null, null, DoctorCredential.Absent, [], null, null);
}

internal sealed record DoctorTerminal(
    bool Interactive,
    string Color,
    bool Unicode,
    string? Term,
    int Columns
);

internal sealed record DoctorUpdateCheck(
    DateTimeOffset? CheckedAt,
    string? LatestVersion,
    string? ChangelogUrl,
    bool Fresh
);

/// <summary>One read-only view of the facts a bug report starts with.</summary>
internal sealed record DoctorReport(
    string Version,
    string Os,
    string Architecture,
    string InstallChannel,
    DoctorPath Config,
    DoctorPath State,
    DoctorHome Home,
    string? Provider,
    string? Model,
    DoctorCredential Credential,
    DoctorContainerEngines ContainerEngines,
    DoctorGuard BashGuard,
    IReadOnlyList<string> Tools,
    IReadOnlyList<DoctorToolRefusal> ToolsNotOffered,
    DoctorTerminal Terminal,
    DoctorUpdateCheck UpdateCheck,
    IReadOnlyList<string> Problems
)
{
    internal bool Healthy => Problems.Count == 0;

    /// <summary>
    /// Collects every fact without a provider request, container start or update-check request.
    /// Only the required paths and a readable settings file decide <see cref="Problems"/>; an
    /// optional fact such as an engine, cache, model, guard or tool list stays a report value.
    /// </summary>
    internal static DoctorReport Collect(DoctorSeams seams)
    {
        ArgumentNullException.ThrowIfNull(seams);
        Func<string, string?> environment = seams.Environment
            ?? System.Environment.GetEnvironmentVariable;
        bool isWindows = seams.IsWindows ?? OperatingSystem.IsWindows();
        var problems = new List<string>();

        string statePath = DoctorFacts.StatePath(seams, environment, problems);
        string settingsPath = seams.SettingsPath ?? Path.Combine(statePath, "settings.json");
        string authPath = seams.AuthPath ?? Path.Combine(statePath, "auth.json");
        string providerStorePath = seams.ProviderStorePath
            ?? Path.Combine(statePath, "providers.json");
        string updateCheckPath = seams.UpdateCheckCachePath
            ?? Path.Combine(statePath, "update-check.json");

        var state = new DoctorPath(statePath, Directory.Exists(statePath));
        var config = new DoctorPath(settingsPath, File.Exists(settingsPath));
        if (!state.Exists)
        {
            problems.Add(FormattableString.Invariant($"state path {statePath} is missing"));
        }

        if (!config.Exists)
        {
            problems.Add(FormattableString.Invariant($"config path {settingsPath} is missing"));
        }

        AgentSettings? settings = DoctorFacts.ReadSettings(settingsPath, environment, problems);
        DoctorModelSources model = DoctorFacts.ResolveModel(
            settings,
            authPath,
            providerStorePath,
            seams.ModelsPath,
            environment
        );
        DoctorToolPlan tools = DoctorTools.Plan(settings, model);

        bool interactive = seams.IsInteractive ?? DoctorFacts.IsInteractive(environment);
        TerminalCapabilities capabilities = TerminalCapabilities.Detect(
            interactive,
            isWindows,
            environment
        );
        int columns = seams.Columns ?? (interactive ? DoctorFacts.ConsoleWidth() : 0);

        return new DoctorReport(
            Version: seams.Version ?? ProductVersion.Informational,
            Os: seams.OsDescription ?? RuntimeInformation.OSDescription,
            Architecture: (seams.Architecture ?? RuntimeInformation.OSArchitecture).ToString(),
            InstallChannel: InstallChannelDetector.Detect(
                seams.ProcessPath,
                seams.BaseDirectory ?? AppContext.BaseDirectory
            ),
            Config: config,
            State: state,
            Home: new DoctorHome(statePath, DoctorFacts.HomeVariable(seams, environment)),
            Provider: model.Provider,
            Model: model.Model,
            Credential: model.Credential,
            ContainerEngines: DoctorFacts.ContainerEngineFact(
                settings,
                isWindows,
                environment,
                seams.ExecutableAvailable
            ),
            BashGuard: DoctorFacts.GuardFact(settings, seams),
            Tools: tools.Offered,
            ToolsNotOffered: tools.NotOffered,
            Terminal: new DoctorTerminal(
                interactive,
                DoctorFacts.ColorName(capabilities.Color),
                capabilities.Unicode,
                DoctorFacts.Empty(environment("TERM")),
                columns
            ),
            UpdateCheck: DoctorFacts.UpdateCheckFact(
                updateCheckPath,
                (seams.Clock ?? (() => DateTimeOffset.UtcNow))()
            ),
            Problems: problems
        );
    }
}
