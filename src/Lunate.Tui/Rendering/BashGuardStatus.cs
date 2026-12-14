namespace Lunate.Tui;

/// <summary>The one probe result a guard resolution reports.</summary>
internal enum GuardProbeState
{
    NotRun,
    Success,
    Failure,
}

/// <summary>The resolved bash-guard fact shared by the context command and welcome header.</summary>
internal sealed record BashGuardStatus(string Mechanism, GuardProbeState ProbeState, bool Enabled)
{
    internal static BashGuardStatus Disabled { get; } =
        new("none", GuardProbeState.NotRun, Enabled: false);

    /// <summary>The probe state's wire and text spelling; the enum is the only representation.</summary>
    internal string ProbeText =>
        ProbeState switch
        {
            GuardProbeState.NotRun => "not run",
            GuardProbeState.Success => "success",
            GuardProbeState.Failure => "failure",
            _ => throw new ArgumentOutOfRangeException(nameof(ProbeState), ProbeState, null),
        };

    internal string ContextText =>
        Enabled
            ? $"bash guard: {Mechanism}; probe: {ProbeText}"
            : "bash guard: none; probe: not run; disabled";

    internal string HeaderText(bool unicode) =>
        Enabled
            ? $"bash guard {Mechanism}{Separator(unicode)}probe {ProbeText}"
            : $"bash guard disabled{Separator(unicode)}none{Separator(unicode)}probe not run";

    private static string Separator(bool unicode) => unicode ? " · " : " - ";
}
