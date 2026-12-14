using Lunate.Ai;
using Lunate.Tui;

namespace Lunate.Coding;

/// <summary>
/// The run-environment facts of <c>lunate doctor</c>: the bash guard a run would resolve, the tools
/// a print run is offered and the home the CLI bound. All three are reported values, never a
/// required path, so none of them decides the report's health.
/// </summary>
internal static partial class DoctorFacts
{
    internal const string NoShellNotice =
        "the bash guard was not resolved: no shell was found to wrap";

    /// <summary>
    /// The variable that supplied the state root, or null for the default profile root. A state
    /// path injected by a seam has no process environment of its own, so the lookup decides the
    /// spelling there.
    /// </summary>
    internal static string? HomeVariable(DoctorSeams seams, Func<string, string?> environment)
    {
        if (seams.StatePath is null)
        {
            return LunateHome.IsConfigured ? LunateHome.Variable : null;
        }

        return Empty(environment(LunateHome.Variable)) is null ? null : LunateHome.Variable;
    }

    /// <summary>
    /// Resolves the guard the way a session does — settings flag, guard targets, shell and working
    /// directory — and keeps the notice the run would print verbatim. A disabled guard is never
    /// probed; an unavailable one is a reported fact, not a problem.
    /// </summary>
    internal static DoctorGuard GuardFact(AgentSettings? settings, DoctorSeams seams)
    {
        if (settings is { BashGuard: false })
        {
            return DoctorGuard.Disabled;
        }

        try
        {
            GuardTarget target = seams.BashGuardTarget ?? GuardTarget.Resolve();
            if ((seams.Shell ?? new ShellResolver().Resolve()) is not { } shell)
            {
                return Unresolved(NoShellNotice);
            }

            var guard = new BashGuard(target, seams.BashGuardProbe ?? GuardProbe.Current);
            GuardCommand command = guard.Wrap(
                shell,
                seams.WorkingDirectory ?? Environment.CurrentDirectory
            );
            return new DoctorGuard(guard.Status, command.Notice);
        }
        catch (Exception exception) when (exception is not OperationCanceledException)
        {
            return Unresolved(
                FormattableString.Invariant($"the bash guard was not resolved: {exception.Message}")
            );
        }
    }

    private static DoctorGuard Unresolved(string notice) =>
        new(new BashGuardStatus("none", GuardProbeState.NotRun, Enabled: true), notice);
}
