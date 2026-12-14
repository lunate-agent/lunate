namespace Lunate.Coding;

/// <summary>One <c>bash_output</c> read: the unread text, the state and the result's error flag.</summary>
internal sealed record BashJobRead(string Output, int? ExitCode, BashJobOutcome Outcome)
{
    /// <summary>
    /// Whether the read is an error result. A timeout is always an error; an ended job is one when
    /// its exit code is non-zero. The value is derived, so it cannot contradict the outcome.
    /// </summary>
    internal bool IsError =>
        Outcome == BashJobOutcome.TimedOut || ExitCode is { } code && code != 0;
}

/// <summary>The one terminal state a background job read reports.</summary>
internal enum BashJobOutcome
{
    Running,
    Exited,
    TimedOut,
    Killed,
}
