using System.IO;
using Lunate.Extensibility.Abstractions;

namespace Lunate.Coding;

/// <summary>
/// One child process started with captured standard streams and no terminal. A tool-call child
/// must never own the terminal: its stdin is at end-of-file and it runs in its own session with no
/// controlling terminal, so it cannot open <c>/dev/tty</c> and reconfigure Lunate's raw mode.
/// </summary>
internal abstract class ChildProcess : IExecutionProcess
{
    /// <summary>The child's process id, for the tree kill.</summary>
    public abstract int Id { get; }

    public abstract StreamReader StandardOutput { get; }

    public abstract StreamReader StandardError { get; }

    /// <summary>The child's stdin writer; null when stdin is already at end-of-file.</summary>
    public abstract StreamWriter? StandardInput { get; }

    /// <summary>
    /// Waits for the child to exit and returns its exit code — on POSIX <c>128 + signal</c> when a
    /// signal ended it, the shell's own convention (#1156).
    /// </summary>
    public abstract Task<int> WaitForExitAsync(CancellationToken cancellationToken);

    /// <summary>Kills the whole process tree and reaps the child.</summary>
    public abstract Task KillTreeAsync();

    /// <summary>The local environment's cancel hook: the existing tree kill.</summary>
    public ValueTask CancelAsync() => new(KillTreeAsync());

    public abstract void Dispose();

    /// <summary>
    /// Starts the child. <paramref name="passthrough"/> is the tool-process pass-through list its
    /// environment is built with; null reads the process-wide configured list. A test hands the
    /// list it asserts on in through this seam instead of depending on what the process holds at
    /// the moment of the spawn.
    /// </summary>
    public static ChildProcess Start(
        ProcessRunRequest request,
        IReadOnlyList<string>? passthrough = null
    ) =>
        OperatingSystem.IsWindows()
            ? WindowsChildProcess.Spawn(request, passthrough)
            : UnixChildProcess.Spawn(request, passthrough);

    /// <summary>
    /// The tool child's environment: the builder's <see cref="ChildEnvironmentPolicy.Inherited"/>
    /// policy — the caller's replacement when one is given, otherwise the caller's own
    /// environment — with <see cref="ProcessRunRequest.ExtraEnvironment"/> applied on top,
    /// <see cref="CredentialVariables"/> and the builder's credential-shape rule withheld from
    /// everything inherited, and the <see cref="ToolEnvironmentPassthrough.Names">user's pass-through
    /// names</see> re-admitted after those denies.
    /// </summary>
    /// <remarks>
    /// The bash tool is the user's shell, so the user's own environment is what it must see. What it
    /// must not see is a credential: a model-chosen command reading the user's provider key, or the
    /// <c>GITHUB_TOKEN</c> Lunate never resolved, out of the environment is the leak the bash guard's
    /// <c>auth.json</c> read-deny closes for files. The credential-shape rule lives in the builder
    /// (ADR-0036); this method names only the policy and the names, and the builder keeps git's
    /// environment configuration whole among them (ADR-0038). <paramref name="passthrough"/> is
    /// the caller's list when it states one, otherwise the process-wide configured list is read here,
    /// where the policy is built — never at a spawn site. <c>ChildEnvironmentGuardTests</c> pins all
    /// of it.
    /// </remarks>
    internal static IReadOnlyDictionary<string, string> BuildEnvironment(
        ProcessRunRequest request,
        IReadOnlyList<string>? passthrough = null
    )
    {
        ArgumentNullException.ThrowIfNull(request);
        return EnvironmentScrubber.Build(
            ChildEnvironmentPolicy.Inherited,
            set: request.ExtraEnvironment,
            passthrough: passthrough ?? ToolEnvironmentPassthrough.Names,
            strip: CredentialVariables.All,
            inherited: request.Environment
        );
    }
}
