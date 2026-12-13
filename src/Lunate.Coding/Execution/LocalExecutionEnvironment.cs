using Lunate.Extensibility.Abstractions;

namespace Lunate.Coding;

/// <summary>
/// Local execution: the only <see cref="IExecutionEnvironment"/> today. A command is mapped
/// unchanged, spawned through the existing <see cref="ChildProcess"/> path, and cancelled with the
/// existing children-first process-tree kill. Output caps, timeouts, the line pump, environment
/// policy and exit codes are deliberately unchanged.
/// </summary>
internal sealed partial class LocalExecutionEnvironment : IExecutionEnvironment
{
    /// <summary>The default per-stream output cap when the request does not set one.</summary>
    private const int DefaultOutputCapBytes = 1_048_576;

    /// <summary>
    /// How long a run keeps draining a child's captured pipes after the root process exited before
    /// it ends what the command left behind. A command that backgrounds a child and exits leaves
    /// that child holding the pipes' write ends, so end-of-file arrives only when the child ends —
    /// a wait the run never bounded from the root's side (#1155). It is one window, not one that
    /// every read extends: a descendant that keeps writing is as unbounded as one that only holds
    /// the pipe, and the call ends it either way.
    /// </summary>
    private static readonly TimeSpan StreamDrainGrace = TimeSpan.FromSeconds(5);

    internal static LocalExecutionEnvironment Instance { get; } = new();

    private LocalExecutionEnvironment() { }

    public string Description => "local";

    public ExecutionCommand Map(ExecutionCommand command)
    {
        ArgumentNullException.ThrowIfNull(command);
        return command;
    }

    public ValueTask CancelAsync(IExecutionProcess process)
    {
        ArgumentNullException.ThrowIfNull(process);
        return process.CancelAsync();
    }

    public async Task<ProcessRunResult> RunAsync(
        ProcessRunRequest request,
        CancellationToken cancellationToken
    ) => await RunAsync(request, cancellationToken, afterCancel: null).ConfigureAwait(false);

    public Task<StartedBackgroundProcess> StartBackgroundAsync(
        ProcessRunRequest request,
        CancellationToken cancellationToken
    )
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentException.ThrowIfNullOrWhiteSpace(request.FileName);
        ArgumentNullException.ThrowIfNull(request.Arguments);
        ArgumentException.ThrowIfNullOrWhiteSpace(request.WorkingDirectory);
        cancellationToken.ThrowIfCancellationRequested();
        IExecutionProcess child = ChildProcess.Start(MapRequest(request));
        return Task.FromResult(new StartedBackgroundProcess(child));
    }

    /// <summary>
    /// The batch run with an environment's extra cancel step: after the host-side children-first
    /// tree kill, <paramref name="afterCancel"/> runs. A container environment passes the
    /// container-side process-group kill there, so the one place a cancel happens stays in this
    /// runner instead of being duplicated (output caps, timeouts and the line pump included).
    /// </summary>
    internal async Task<ProcessRunResult> RunAsync(
        ProcessRunRequest request,
        CancellationToken cancellationToken,
        Func<Task>? afterCancel
    )
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentException.ThrowIfNullOrWhiteSpace(request.FileName);
        ArgumentNullException.ThrowIfNull(request.Arguments);
        ArgumentException.ThrowIfNullOrWhiteSpace(request.WorkingDirectory);
        cancellationToken.ThrowIfCancellationRequested();

        int cap = request.OutputCapBytes is { } requestedCap and > 0
            ? requestedCap
            : DefaultOutputCapBytes;
        ProcessRunRequest effective = MapRequest(request);
        using IExecutionProcess child = ChildProcess.Start(effective);
        using var timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
        if (request.Timeout is { } timeout)
        {
            timeoutCts.CancelAfter(timeout);
        }

        if (request.LineHandler is null)
        {
            child.StandardInput?.Close();
        }

        Task<(string Text, bool Capped)> stdoutTask = request.LineHandler is { } handler
            ? LocalProcessStreams.PumpLinesAsync(
                child.StandardOutput,
                child.StandardInput!,
                handler,
                cap,
                timeoutCts.Token
            )
            : LocalProcessStreams.ReadBoundedAsync(
                child.StandardOutput.BaseStream,
                cap,
                CancellationToken.None
            );
        Task<(string Text, bool Capped)> stderrTask = LocalProcessStreams.ReadBoundedAsync(
            child.StandardError.BaseStream,
            cap,
            CancellationToken.None
        );

        int exitCode;
        try
        {
            exitCode = await child.WaitForExitAsync(timeoutCts.Token).ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            (string stdout, string stderr, bool stdoutCapped, bool stderrCapped) =
                await EndTreeAsync(child, afterCancel, stdoutTask, stderrTask)
                    .ConfigureAwait(false);
            return new ProcessRunResult(null, stdout, stderr, TimedOut: true)
            {
                StdoutCapped = stdoutCapped,
                StderrCapped = stderrCapped,
            };
        }
        catch (OperationCanceledException)
        {
            await EndTreeAsync(child, afterCancel, stdoutTask, stderrTask).ConfigureAwait(false);
            throw;
        }

        // The root exiting does not close the captured pipes: a backgrounded descendant holds
        // their write ends, so the pumps reach end-of-file when it ends, not when the command does.
        // The drain therefore stays under the run's own timeout and cancellation — the kill the
        // caller asked for is the kill that ends this call — and a descendant that outlives the
        // root without closing the pipes is terminated here instead of awaited for as long as it
        // lives (#1155).
        try
        {
            await Task.WhenAll(stdoutTask, stderrTask)
                .WaitAsync(StreamDrainGrace, timeoutCts.Token)
                .ConfigureAwait(false);
        }
        catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
        {
            (string stdout, string stderr, bool stdoutCapped, bool stderrCapped) =
                await EndTreeAsync(child, afterCancel, stdoutTask, stderrTask)
                    .ConfigureAwait(false);
            return new ProcessRunResult(null, stdout, stderr, TimedOut: true)
            {
                StdoutCapped = stdoutCapped,
                StderrCapped = stderrCapped,
            };
        }
        catch (OperationCanceledException)
        {
            await EndTreeAsync(child, afterCancel, stdoutTask, stderrTask).ConfigureAwait(false);
            throw;
        }
        catch (TimeoutException)
        {
            // The root is reaped and something it started still holds the pipes: end the tree, keep
            // the output the root wrote, and report the root's own exit code — the command did run
            // to completion, its leftovers did not outlive the call.
            (string stdout, string stderr, bool stdoutCapped, bool stderrCapped) =
                await EndTreeAsync(child, afterCancel, stdoutTask, stderrTask)
                    .ConfigureAwait(false);
            return new ProcessRunResult(exitCode, stdout, stderr, TimedOut: false)
            {
                StdoutCapped = stdoutCapped,
                StderrCapped = stderrCapped,
            };
        }

        (string outText, bool outCapped) = await stdoutTask.ConfigureAwait(false);
        (string errText, bool errCapped) = await stderrTask.ConfigureAwait(false);
        return new ProcessRunResult(exitCode, outText, errText, TimedOut: false)
        {
            StdoutCapped = outCapped,
            StderrCapped = errCapped,
        };
    }

    /// <summary>
    /// Ends a run's process tree and reaps what its streams already hold: the environment's cancel
    /// (the host tree kill), then its extra cancel step, then a bounded read of the pumps. The
    /// bounded read is what keeps a descendant that escaped the kill from holding the call open.
    /// </summary>
    private async Task<(
        string Stdout,
        string Stderr,
        bool StdoutCapped,
        bool StderrCapped
    )> EndTreeAsync(
        IExecutionProcess child,
        Func<Task>? afterCancel,
        Task<(string Text, bool Capped)> stdoutTask,
        Task<(string Text, bool Capped)> stderrTask
    )
    {
        await CancelAsync(child).ConfigureAwait(false);
        await AfterCancelAsync(afterCancel).ConfigureAwait(false);
        return await LocalProcessStreams.DrainAsync(stdoutTask, stderrTask).ConfigureAwait(false);
    }

    /// <summary>Runs the environment's extra cancel step; the host tree kill already happened.</summary>
    private static async Task AfterCancelAsync(Func<Task>? afterCancel)
    {
        if (afterCancel is not null)
        {
            await afterCancel().ConfigureAwait(false);
        }
    }

    private ProcessRunRequest MapRequest(ProcessRunRequest request)
    {
        ExecutionCommand mapped = Map(
            new ExecutionCommand(
                request.FileName,
                request.Arguments,
                request.WorkingDirectory,
                request.Environment,
                request.ExtraEnvironment
            )
        );
        return request with
        {
            FileName = mapped.Executable,
            Arguments = mapped.Arguments,
            WorkingDirectory = mapped.WorkingDirectory,
            Environment = mapped.Environment,
            ExtraEnvironment = mapped.ExtraEnvironment,
        };
    }
}
