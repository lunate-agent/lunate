namespace Lunate.Coding;

/// <summary>
/// The <c>--json</c> companion of a startup warning. Every notice goes to stderr; while this sink is
/// open — from the first composition step until the harness is ready — a warning is also written to
/// the event stream as one <c>warning</c> line, so a machine consumer of <c>-p --json</c> sees what a
/// person sees. The line is a host notice, not a run event: it is written before <c>run_started</c>
/// and carries no run id. Closing the sink keeps a notice emitted during the run on stderr only,
/// because the event it concerns is already in the stream.
/// </summary>
internal sealed class PrintStartupWarnings(TextWriter? stream, TimeProvider? timeProvider = null)
{
    private readonly TimeProvider _timeProvider = timeProvider ?? TimeProvider.System;
    private bool _open = true;

    /// <summary>Writes the one warning line for a warning notice, while the run has not started.</summary>
    internal void Write(UserNotice notice)
    {
        if (stream is null || !_open || notice.Level != NoticeLevel.Warning)
        {
            return;
        }

        // One JSON object per line, canonically '\n'-terminated, like every other stream line.
        stream.Write(
            PrintEventJson.SerializeStartupWarning(
                notice.Message,
                _timeProvider.GetUtcNow().ToUniversalTime()
            )
        );
        stream.Write('\n');
    }

    /// <summary>Closes the sink when the run is about to start.</summary>
    internal void Close() => _open = false;
}
