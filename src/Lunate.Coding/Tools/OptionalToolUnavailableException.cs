namespace Lunate.Coding;

/// <summary>
/// An optional tool the user named explicitly cannot be offered: the name was a request, so the
/// startup fails with the reason instead of a run that silently lacks the tool. The message says
/// what failed and what to do next.
/// </summary>
internal sealed class OptionalToolUnavailableException : Exception
{
    internal OptionalToolUnavailableException(string message)
        : base(message) { }

    internal OptionalToolUnavailableException(string message, Exception innerException)
        : base(message, innerException) { }
}
